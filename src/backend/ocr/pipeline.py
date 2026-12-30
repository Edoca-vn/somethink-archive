"""
Điều phối OCR: gọi MinerU cloud (VLM) → parse ZIP → (tùy chọn) lọc block chữ tay → markdown + blocks.

Mặc định classifier = PassthroughClassifier (giữ hết) nên đầu ra = full.md của MinerU (CHƯA lọc).
Khi có model phân loại thật, bật nhánh trong `apply_classifier` (crop theo bbox → phân loại → giữ 'print').
"""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Callable, Optional

from . import config
from .classify.base import Classifier, PassthroughClassifier
from .client.mineru_api import MineruClient
from .client.models import FileResult, ParsedDoc
from .parse.markdown import build_markdown
from .parse.zip_result import merge_part_zips, parse_zip
from .split import MINERU_MAX_PAGES, pdf_page_count, split_pdf

logger = logging.getLogger("ocr.pipeline")

# docx/pptx không đếm được số trang/slide cục bộ (không có dependency python-docx/python-pptx trong
# repo) nên KHÔNG tự tách — chỉ cảnh báo log theo dung lượng, một suy đoán chứ không phải đếm thật.
DOCX_PPTX_WARN_BYTES = 20 * 1024 * 1024


def make_client() -> MineruClient:
    """Tạo MineruClient từ config (.env)."""
    return MineruClient(
        token=config.MINERU_API_TOKEN,
        base_url=config.MINERU_BASE_URL,
        model_version=config.MINERU_MODEL_VERSION,
        is_ocr=config.MINERU_IS_OCR,
        enable_formula=config.MINERU_ENABLE_FORMULA,
        enable_table=config.MINERU_ENABLE_TABLE,
        language=config.MINERU_LANGUAGE,
        poll_timeout=config.MINERU_POLL_TIMEOUT,
        poll_interval=config.MINERU_POLL_INTERVAL,
    )


def _expand_for_submission(
    paths: list[tuple[str, "str | Path"]]
) -> tuple[list[tuple[str, bytes, str]], dict[str, int]]:
    """
    Đọc từng file + tách PDF quá MINERU_MAX_PAGES thành nhiều phần (ocr/split.py), gắn data_id tổng
    hợp '<original_id>__part{i:03d}' — file khác (PDF nhỏ, ảnh, docx, pptx) giữ nguyên 1 phần, hành vi
    y hệt trước khi có bộ tách. Trả (files gửi MinerU, original_page_count theo original_id — chỉ có
    key cho tài liệu bị tách, dùng để đối chiếu sau khi gộp).
    """
    files: list[tuple[str, bytes, str]] = []
    original_page_counts: dict[str, int] = {}
    for data_id, p in paths:
        path = Path(p)
        data = path.read_bytes()
        original_id = str(data_id)
        ext = path.suffix.lower()

        if ext == ".pdf":
            try:
                n_pages = pdf_page_count(data)
            except Exception:
                logger.warning("ocr.split document=%s: không đọc được số trang PDF — gửi nguyên file", original_id)
                n_pages = None
            if n_pages is not None and n_pages > MINERU_MAX_PAGES:
                original_page_counts[original_id] = n_pages
                parts = split_pdf(data)
                logger.info(
                    "ocr.split document=%s: %d trang > %d, tách %d phần",
                    original_id, n_pages, MINERU_MAX_PAGES, len(parts),
                )
                for i, part in enumerate(parts):
                    files.append((f"{path.stem}_part{i:03d}{ext}", part, f"{original_id}__part{i:03d}"))
                continue
        elif ext in (".docx", ".pptx") and len(data) > DOCX_PPTX_WARN_BYTES:
            logger.warning(
                "ocr.split document=%s: %s (%.1fMB) không đếm được số trang/slide cục bộ — "
                "MinerU có thể từ chối nếu vượt 200 trang/slide, admin cần tự tách file thủ công nếu xảy ra",
                original_id, ext, len(data) / (1024 * 1024),
            )

        files.append((path.name, data, original_id))
    return files, original_page_counts


def _split_part_id(data_id: str) -> tuple[str, Optional[int]]:
    """'<id>__part003' → ('<id>', 3); id không bị tách → (id, None)."""
    if "__part" in data_id:
        original, _, suffix = data_id.rpartition("__part")
        if suffix.isdigit():
            return original, int(suffix)
    return data_id, None


def _merge_results(
    original_id: str, parts: list[tuple[FileResult, Optional[bytes]]]
) -> tuple[FileResult, Optional[bytes]]:
    """
    Gộp N phần (đã sort theo thứ tự tách) của 1 tài liệu bị ocr/split.py cắt thành 1 (FileResult, blob).
    Bất kỳ phần nào lỗi/không có blob → coi CẢ tài liệu failed — document_content chỉ tồn tại ở mức cả
    tài liệu (xem app/ocr_trigger.py::claim_and_run), retry nghĩa là tách lại + gửi lại TOÀN BỘ, không
    có persist per-part để resume dở dang.
    """
    file_name = parts[0][0].file_name
    failed = [(i, fr) for i, (fr, blob) in enumerate(parts, 1) if fr.state != "done" or not blob]
    if failed:
        detail = "; ".join(f"phần {i}/{len(parts)}: {fr.state} {fr.err_msg}" for i, fr in failed)
        return (
            FileResult(
                file_name=file_name,
                state="failed",
                data_id=original_id,
                err_msg=f"{len(failed)}/{len(parts)} phần lỗi khi OCR tài liệu đã tách — {detail}",
            ),
            None,
        )
    blobs = [blob for _fr, blob in parts if blob is not None]
    merged_blob = merge_part_zips(blobs)
    return FileResult(file_name=file_name, state="done", data_id=original_id), merged_blob


def _write_zip_and_parse(
    zip_dir: Optional[Path], fr: FileResult, blob: Optional[bytes]
) -> Optional[ParsedDoc]:
    if zip_dir is not None and blob:
        zip_dir.mkdir(parents=True, exist_ok=True)
        stem = fr.data_id or Path(fr.file_name).stem
        (zip_dir / f"{stem}.zip").write_bytes(blob)
    return parse_zip(blob) if blob else None


async def ocr_paths(
    paths: list[tuple[str, "str | Path"]],
    *,
    client: Optional[MineruClient] = None,
    on_progress: Optional[Callable[[list[FileResult]], None]] = None,
    zip_dir: Optional[Path] = None,
) -> dict[str, tuple[FileResult, Optional[ParsedDoc]]]:
    """
    OCR nhiều file trong 1 batch MinerU.
    paths: list[(data_id, path)] — data_id là chuỗi do caller đặt (thường là document_id).
    zip_dir: nếu đặt → lưu NGUYÊN ZIP kết quả thành <data_id>.zip (giữ images/ crop + origin.pdf
    cho bước admin duyệt block; re-OCR ghi đè). Ghi TRƯỚC khi parse để parse lỗi vẫn còn ZIP debug.
    Trả dict[data_id -> (FileResult, ParsedDoc|None)]. ParsedDoc None nếu file lỗi/không done.

    PDF quá MINERU_MAX_PAGES (ocr/split.py) được tách thành nhiều phần TRƯỚC khi gửi, gửi chung 1
    batch, rồi GỘP LẠI ở đây trước khi trả — caller (app/ocr_trigger.py, ocr/run.py) không cần biết gì
    đã xảy ra, luôn nhận đúng 1 entry theo data_id GỐC dù tài liệu có bị tách hay không.

    Đọc/ghi file + parse ZIP đều đồng bộ và chặn — bọc asyncio.to_thread để không đứng hình event
    loop khi gọi từ backend (nhiều request khác đang chạy chung); vô hại với CLI ad-hoc (asyncio.run
    có event loop riêng cho một mình nó).
    """
    client = client or make_client()
    files, original_page_counts = await asyncio.to_thread(_expand_for_submission, paths)
    results = await client.run_batch(files, on_progress=on_progress)

    grouped: dict[str, list[tuple[Optional[int], FileResult, Optional[bytes]]]] = {}
    for fr, blob in results:
        original_id, part_idx = _split_part_id(fr.data_id or fr.file_name)
        grouped.setdefault(original_id, []).append((part_idx, fr, blob))

    out: dict[str, tuple[FileResult, Optional[ParsedDoc]]] = {}
    for original_id, entries in grouped.items():
        entries.sort(key=lambda e: (e[0] is None, e[0]))
        if len(entries) == 1 and entries[0][0] is None:
            _idx, fr, blob = entries[0]
        else:
            fr, blob = _merge_results(original_id, [(f, b) for _i, f, b in entries])

        parsed = await asyncio.to_thread(_write_zip_and_parse, zip_dir, fr, blob)

        expected_pages = original_page_counts.get(original_id)
        if parsed is not None and expected_pages is not None and parsed.page_count != expected_pages:
            logger.warning(
                "ocr.split document=%s: số trang sau gộp (%d) lệch số trang gốc (%d) — "
                "MinerU có thể đã xử lý khác dự kiến ở 1 phần",
                original_id, parsed.page_count, expected_pages,
            )

        out[original_id] = (fr, parsed)
    return out


async def ocr_image_bytes(
    name: str, data: bytes, client: MineruClient
) -> tuple[FileResult, Optional[ParsedDoc]]:
    """
    OCR 1 ảnh đang nằm trong RAM — dành cho trang demo công khai (app/demo_ocr.py). KHÁC ocr_paths ở
    chỗ không đọc file, không tách PDF, KHÔNG ghi ZIP ra đĩa: ảnh demo không phải tài liệu, không có id
    để đặt tên zip, và không được để lại dấu vết gì trên máy chủ.
    ParsedDoc None nếu MinerU báo lỗi hoặc không trả ZIP.
    """
    results = await client.run_batch([(name, data, "demo")])
    if not results:
        return FileResult(file_name=name, state="failed", err_msg="MinerU không trả kết quả nào"), None
    fr, blob = results[0]
    parsed = await asyncio.to_thread(parse_zip, blob) if fr.state == "done" and blob else None
    return fr, parsed


def apply_classifier(
    parsed: ParsedDoc,
    image_path: Optional[Path],
    classifier: Classifier,
) -> ParsedDoc:
    """
    Lọc bỏ block chữ viết tay dựa trên bbox + classifier, rồi dựng lại markdown.
    Passthrough (mặc định) → trả nguyên (chưa lọc). Bật logic thật khi có model:
      với mỗi block có bbox → crop image_path theo bbox → classifier.classify → giữ block 'print'.
    """
    if isinstance(classifier, PassthroughClassifier) or image_path is None:
        return parsed
    # TODO(bàn sau): mở ảnh gốc (PIL), crop theo b.bbox, gọi classifier, giữ 'print'.
    kept = [b for b in parsed.blocks]  # placeholder — chưa lọc
    return ParsedDoc(
        markdown=build_markdown(kept), blocks=kept, page_count=parsed.page_count
    )
