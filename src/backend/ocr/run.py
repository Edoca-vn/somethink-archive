"""
CLI module OCR toàn văn → Markdown (MinerU cloud VLM).

  Ad-hoc 1 file:   python -m ocr.run "<path ảnh/pdf>" [--save]
  Hàng đợi từ DB:  python -m ocr.run --queue [--doc-type T] [--limit N] [--path-prefix P] [--dry-run] [--retry-failed]
  Đo lại chẩn đoán: python -m ocr.run --backfill-aspect      (đọc ZIP đã lưu, KHÔNG gọi API)

Queue mode: mỗi tài liệu OCR xong được ghi DB (document_content) + dump bản sao
<document_id>.md/.blocks.json và manifest.jsonl vào OCR_DUMP_DIR (mặc định src/ocr/data/dumps) —
phục vụ label chữ in/tay sau này.

Hàng đợi mặc định CHỈ lấy doc_type='exam'; loại khác phải gọi tên tường minh (`--doc-type book`).
Lý do nằm ở docstring `store.fetch_pending` — tóm tắt: MinerU tính tiền theo TRANG và một giáo trình
nặng gấp ~77 lần một đề thi.

Chạy TRONG thư mục src/ocr (để 'ocr' là package import được), sau khi đã tạo .env.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path
from uuid import UUID

# Console Windows mặc định cp1252 → không in được tiếng Việt/ký hiệu (✓ ✗ →). Ép UTF-8.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    except (AttributeError, ValueError):
        pass

from . import config, store  # noqa: E402
from .client.models import FileResult
from .parse.zip_result import parse_zip
from .pipeline import make_client, ocr_paths


# Khớp CHECK doc_type của migration local_018_documents_slides_doctype.sql. Kiểm ở đây chỉ để một cú
# gõ nhầm ('books') báo lỗi ngay thay vì trả "0 tài liệu" — một con số 0 trông y hệt "đã OCR hết rồi",
# và đó là kiểu nhầm khiến người ta chạy lại lệnh vài lần trước khi nghi ngờ chính tả.
_DOC_TYPES_HOP_LE = {"exam", "book", "note", "link", "slides", "other"}


def _parse_doc_types(raw: str) -> list[str]:
    """'book' hoặc 'exam,book' → danh sách đã trim. Loại lạ → ValueError kèm danh sách hợp lệ."""
    types = [t.strip() for t in (raw or "").split(",") if t.strip()]
    if not types:
        raise ValueError("--doc-type rỗng")
    la = [t for t in types if t not in _DOC_TYPES_HOP_LE]
    if la:
        raise ValueError(
            f"doc_type không hợp lệ: {', '.join(la)}. Hợp lệ: {', '.join(sorted(_DOC_TYPES_HOP_LE))}"
        )
    return types


def _ts() -> str:
    return time.strftime("%H:%M:%S")


def log(msg: str) -> None:
    print(msg, flush=True)


def _progress(results: list[FileResult]) -> None:
    log("  [" + _ts() + "] " + ", ".join(f"{r.file_name}:{r.state}" for r in results))


def _dump_parsed(parsed, stem: str, out_dir: Path) -> Path:
    """Ghi <stem>.md + <stem>.blocks.json vào out_dir. Trả đường dẫn file .md."""
    out_dir.mkdir(parents=True, exist_ok=True)
    md_path = out_dir / f"{stem}.md"
    md_path.write_text(parsed.markdown, encoding="utf-8")
    (out_dir / f"{stem}.blocks.json").write_text(
        json.dumps(
            [b.model_dump(exclude_none=True) for b in parsed.blocks],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return md_path


def _append_manifest(out_dir: Path, entry: dict) -> None:
    """Nối 1 dòng JSON vào manifest.jsonl — map document_id ↔ ảnh gốc cho tool label sau."""
    with (out_dir / "manifest.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


async def _run_files(paths_with_ids: list[tuple[str, str]], *, save: bool) -> None:
    client = make_client()
    out = await ocr_paths(
        paths_with_ids,
        client=client,
        on_progress=_progress,
        zip_dir=config.OUTPUT_DIR if save else None,
    )
    for _data_id, (fr, parsed) in out.items():
        if parsed is None:
            log(f"✗ {fr.file_name}: {fr.state} {fr.err_msg}")
            continue
        log(f"✓ {fr.file_name}: {parsed.page_count} trang, {len(parsed.blocks)} block")
        if save:
            md_path = _dump_parsed(parsed, Path(fr.file_name).stem, config.OUTPUT_DIR)
            log(f"  ↳ đã lưu {md_path}")


async def _run_queue(args: argparse.Namespace) -> None:
    doc_types = args.doc_types
    conn = await store.connect()
    try:
        rows = await store.fetch_pending(
            conn,
            limit=args.limit,
            path_prefix=args.path_prefix,
            include_failed=args.retry_failed,
            doc_types=doc_types,
        )
        total = len(rows)
        log(
            f"[{_ts()}] Tài liệu chờ OCR toàn văn [{','.join(doc_types)}]: {total}"
            + (" (gồm cả failed)" if args.retry_failed else "")
        )
        if args.dry_run or total == 0:
            return
        client = make_client()
        ok = fail = 0
        for i, row in enumerate(rows, 1):
            doc_id, image_path = row["id"], row["image_path"]
            path = config.UPLOADS_DIR / image_path
            log(f"[{i}/{total}] {_ts()} {image_path}")
            if not path.is_file():
                log(f"  ✗ thiếu file: {path}")
                await store.mark_failed(conn, doc_id)
                fail += 1
                continue
            try:
                out = await ocr_paths(
                    [(str(doc_id), path)],
                    client=client,
                    on_progress=_progress,
                    zip_dir=config.ZIP_DIR,  # giữ nguyên ZIP (ảnh crop + origin.pdf) cho duyệt block
                )
                fr, parsed = out[str(doc_id)]
                if parsed is None:
                    await store.mark_failed(conn, doc_id)
                    fail += 1
                    log(f"  ✗ {fr.state} {fr.err_msg}")
                    continue
                await store.save_content(
                    conn, doc_id, parsed, model_version=config.MINERU_MODEL_VERSION
                )
                # Dump bản sao ra đĩa để label chữ in/tay sau (nguồn chân lý vẫn là DB).
                _dump_parsed(parsed, str(doc_id), config.DUMP_DIR)
                _append_manifest(
                    config.DUMP_DIR,
                    {
                        "document_id": str(doc_id),
                        "image_path": image_path,
                        "page_count": parsed.page_count,
                        "block_count": len(parsed.blocks),
                        "dumped_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    },
                )
                ok += 1
                log(f"  ✓ ghi document_content + dump {config.DUMP_DIR / (str(doc_id) + '.md')}")
            except Exception as e:  # noqa: BLE001
                await store.mark_failed(conn, doc_id)
                fail += 1
                log(f"  ✗ lỗi: {e}")
        log(f"\n===== TỔNG KẾT =====  OK={ok}  Lỗi={fail}  / {total}")
    finally:
        await conn.close()


async def _run_backfill_aspect(args: argparse.Namespace) -> None:
    """
    Điền document_content.text_aspect_median cho các đề đã OCR từ trước migration 036, bằng cách đọc
    lại ZIP đã lưu trong OCR_ZIP_DIR. KHÔNG gọi API (miễn phí), idempotent, chạy lại bao nhiêu lần
    cũng được. Đề chưa có row document_content thì bỏ qua — không có gì để gắn số vào.
    """
    zips = sorted(config.ZIP_DIR.glob("*.zip"))
    log(f"[{_ts()}] ZIP tìm thấy trong {config.ZIP_DIR}: {len(zips)}")
    if args.dry_run or not zips:
        return
    conn = await store.connect()
    try:
        ok = skipped = failed = 0
        for zp in zips:
            try:
                doc_id = UUID(zp.stem)
            except ValueError:
                log(f"  · bỏ qua {zp.name} (tên không phải document_id)")
                skipped += 1
                continue
            try:
                value = parse_zip(zp.read_bytes()).text_aspect_median
            except Exception as e:  # noqa: BLE001
                log(f"  ✗ {zp.name}: {e}")
                failed += 1
                continue
            if await store.save_text_aspect(conn, doc_id, value):
                ok += 1
            else:
                skipped += 1
        log(f"\n===== TỔNG KẾT =====  ghi={ok}  bỏ qua={skipped}  lỗi={failed}  / {len(zips)}")
    finally:
        await conn.close()


def main() -> None:
    ap = argparse.ArgumentParser(description="OCR toàn văn → Markdown (MinerU cloud VLM)")
    ap.add_argument("path", nargs="?", help="Đường dẫn 1 file để OCR ad-hoc")
    ap.add_argument("--save", action="store_true", help="Lưu markdown + blocks ra OCR_OUTPUT_DIR")
    ap.add_argument("--queue", action="store_true", help="Xử lý hàng đợi content_ocr_status='pending' từ DB")
    ap.add_argument(
        "--doc-type",
        default="exam",
        help="(queue) loại tài liệu, phân cách phẩy. MẶC ĐỊNH 'exam' — dùng 'book' cho giáo trình",
    )
    ap.add_argument("--limit", type=int, default=None, help="(queue) số tài liệu tối đa")
    ap.add_argument("--path-prefix", default=None, help="(queue) chỉ tài liệu có image_path bắt đầu bằng tiền tố này")
    ap.add_argument("--dry-run", action="store_true", help="(queue|backfill-aspect) chỉ đếm, không gọi API / không ghi DB")
    ap.add_argument("--retry-failed", action="store_true", help="(queue) nhặt lại cả tài liệu content_ocr_status='failed'")
    ap.add_argument(
        "--backfill-aspect",
        action="store_true",
        help="Đo lại text_aspect_median từ ZIP đã lưu cho đề OCR trước migration 036 (không gọi API)",
    )
    args = ap.parse_args()

    if args.backfill_aspect:
        asyncio.run(_run_backfill_aspect(args))
    elif args.queue:
        # Kiểm TRƯỚC khi mở kết nối DB: sai chính tả loại tài liệu thì báo lỗi dùng lệnh (exit 2),
        # không phải traceback giữa chừng.
        try:
            args.doc_types = _parse_doc_types(args.doc_type)
        except ValueError as e:
            ap.error(str(e))
        asyncio.run(_run_queue(args))
    elif args.path:
        asyncio.run(_run_files([(Path(args.path).stem, args.path)], save=args.save))
    else:
        ap.error("Cần <path> (ad-hoc) hoặc --queue (DB).")


if __name__ == "__main__":
    main()
