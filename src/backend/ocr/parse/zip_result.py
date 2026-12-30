"""
Giải nén ZIP kết quả MinerU → `ParsedDoc` (markdown + list[Block] + số đo chẩn đoán).
ZIP thường chứa: full.md, *_content_list.json (có bbox+page_idx), layout.json, *_origin.pdf, *_model.json, images/...
Ta cần full.md (markdown sẵn), content_list.json (blocks có bbox cho bước phân loại chữ tay), và
layout.json (bbox toạ độ THẬT — nguyên liệu duy nhất đo được trang có bị xoay hay không, xem
`text_aspect_median`).
"""
from __future__ import annotations

import io
import json
import statistics
import zipfile
from typing import Any, Optional

from pypdf import PdfReader, PdfWriter

from ..client.models import Block, ParsedDoc

# Block không phải chữ thì hình dạng hộp nói lên chuyện khác (ảnh vuông, bảng rộng) — loại khỏi phép đo.
_NON_TEXT_TYPES = frozenset({"image", "chart", "table"})
# Dưới ngần này thì trung vị quá nhiễu để kết luận gì; thà trả None còn hơn báo bừa.
_MIN_SAMPLE = 3


def _pick(names: list[str], *, endswith: str, prefer: str) -> Optional[str]:
    cands = [n for n in names if n.lower().endswith(endswith.lower())]
    if not cands:
        return None
    for n in cands:
        if prefer.lower() in n.lower():
            return n
    return cands[0]


def text_aspect_median(layout: dict[str, Any]) -> Optional[float]:
    """
    Trung vị w/h của bbox block TEXT trong layout.json. Dùng để phát hiện TRANG BỊ XOAY 90°:
    trang dựng đứng thì dòng chữ rộng hơn cao (kho hiện tại: 3.88–16.20), xoay 90° thì tỉ lệ bị
    nghịch đảo (< 0.35). Xem migration 036 + docs/RAG.md gotcha #21.

    ⚠ CHỈ nhận layout.json. bbox trong content_list.json (và trong document_content.blocks sinh ra
    từ nó) đã chuẩn hoá 0–1000 theo TỪNG TRỤC riêng ⇒ w/h bị nhân với H/W của trang, hệ số đổi theo
    từng tài liệu và không có kích thước trang lưu kèm để gỡ ngược. Đo nhầm nguồn là sai ~2×.

    None = không đủ mẫu (< 3 block text) hoặc không có block text nào.
    """
    ratios: list[float] = []
    for page in layout.get("pdf_info") or []:
        for blk in page.get("para_blocks") or []:
            if blk.get("type") in _NON_TEXT_TYPES:
                continue
            bbox = blk.get("bbox")
            if not bbox or len(bbox) != 4:
                continue
            w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
            if w <= 0 or h <= 0:
                continue
            ratios.append(w / h)
    return statistics.median(ratios) if len(ratios) >= _MIN_SAMPLE else None


def parse_zip(blob: bytes) -> ParsedDoc:
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        names = zf.namelist()
        md_name = _pick(names, endswith=".md", prefer="full.md")
        cl_name = _pick(names, endswith="_content_list.json", prefer="content_list")
        lay_name = _pick(names, endswith="layout.json", prefer="layout")
        markdown = zf.read(md_name).decode("utf-8") if md_name else ""
        blocks: list[Block] = []
        if cl_name:
            raw = json.loads(zf.read(cl_name).decode("utf-8"))
            blocks = [Block.model_validate(x) for x in raw]
        aspect = (
            text_aspect_median(json.loads(zf.read(lay_name).decode("utf-8")))
            if lay_name
            else None
        )
    page_count = (max((b.page_idx for b in blocks), default=-1) + 1) if blocks else 0
    return ParsedDoc(
        markdown=markdown, blocks=blocks, page_count=page_count, text_aspect_median=aspect
    )


def merge_part_zips(blobs: list[bytes]) -> bytes:
    """
    Gộp N ZIP kết quả MinerU (mỗi ZIP là 1 phần bị ocr/split.py tách trước khi gửi) thành 1 ZIP tổng
    hợp hợp lệ — đưa qua ĐÚNG parse_zip() ở trên, không đổi, nên text_aspect_median/--backfill-aspect/
    mọi thứ downstream tự động đúng trên bản gộp.

    page_idx trong content_list.json được cộng dồn theo SỐ TRANG THẬT đọc từ *_origin.pdf mỗi phần
    (KHÔNG lấy từ ranh giới đã cắt lúc submit ở ocr/split.py) — app/routes/ocr.py::get_page() render
    theo INDEX VỊ TRÍ THẬT trong origin.pdf đã gộp, nên nếu MinerU trả về một phần với số trang khác
    số trang đã gửi, offset phải khớp thực tế đó chứ không phải giả định lúc tách — sai thì bbox/trang
    hiển thị lệch ở mọi phần sau, âm thầm không có exception. Đằng nào cũng phải mở origin.pdf từng
    phần để gộp nên lấy số trang thật không tốn thêm gì.

    content_list.json nối RAW dict (KHÔNG qua Block.model_validate/model_dump) — model_dump(exclude_none=True)
    sẽ âm thầm làm mất field có giá trị null thật, khác "field không tồn tại".

    Bỏ hẳn *_model.json — không nơi nào trong backend đọc file này.
    """
    md_parts: list[str] = []
    blocks: list[dict] = []
    pdf_info: list[Any] = []
    images: dict[str, bytes] = {}
    writer = PdfWriter()
    page_offset = 0

    for blob in blobs:
        with zipfile.ZipFile(io.BytesIO(blob)) as zf:
            names = zf.namelist()
            md_name = _pick(names, endswith=".md", prefer="full.md")
            cl_name = _pick(names, endswith="_content_list.json", prefer="content_list")
            lay_name = _pick(names, endswith="layout.json", prefer="layout")
            origin_name = _pick(names, endswith="_origin.pdf", prefer="origin")

            if md_name:
                md_parts.append(zf.read(md_name).decode("utf-8"))

            for name in names:
                if name.startswith("images/") and not name.endswith("/"):
                    images[name] = zf.read(name)

            part_pages = 0
            if origin_name:
                reader = PdfReader(io.BytesIO(zf.read(origin_name)))
                for page in reader.pages:
                    writer.add_page(page)
                part_pages = len(reader.pages)

            if cl_name:
                raw = json.loads(zf.read(cl_name).decode("utf-8"))
                for entry in raw:
                    entry = dict(entry)
                    entry["page_idx"] = entry.get("page_idx", 0) + page_offset
                    blocks.append(entry)

            if lay_name:
                layout = json.loads(zf.read(lay_name).decode("utf-8"))
                pdf_info.extend(layout.get("pdf_info") or [])

        page_offset += part_pages

    origin_buf = io.BytesIO()
    writer.write(origin_buf)

    out_buf = io.BytesIO()
    with zipfile.ZipFile(out_buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("full.md", "\n\n".join(md_parts))
        zf.writestr("merged_content_list.json", json.dumps(blocks, ensure_ascii=False))
        zf.writestr("layout.json", json.dumps({"pdf_info": pdf_info}, ensure_ascii=False))
        zf.writestr("merged_origin.pdf", origin_buf.getvalue())
        for name, data in images.items():
            zf.writestr(name, data)
    return out_buf.getvalue()
