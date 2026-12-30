"""
ocr/parse/zip_result.py::merge_part_zips: gộp N ZIP kết quả MinerU (mỗi ZIP là 1 phần bị ocr/split.py
tách trước khi gửi) thành 1 ZIP hợp lệ, đưa qua ĐÚNG parse_zip() không đổi. Repo chưa có fixture ZIP
MinerU giả sẵn nào — helper _make_part_zip() dựng từ đầu, không cần DB.
"""

import io
import json
import zipfile

from pypdf import PdfReader, PdfWriter

from ocr.parse.zip_result import merge_part_zips, parse_zip


def _make_origin_pdf(n_pages: int) -> bytes:
    writer = PdfWriter()
    for _ in range(n_pages):
        writer.add_blank_page(width=100, height=100)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _make_part_zip(
    *,
    markdown: str,
    blocks: list[dict],
    origin_pages: int,
    images: dict[str, bytes] | None = None,
) -> bytes:
    """Mirror hình dạng ZIP thật của MinerU (xem ocr/README.md): full.md, *_content_list.json,
    layout.json, *_origin.pdf, images/. Tên file cố ý khác nhau giữa các phần (giống thực tế MinerU
    đặt tên theo file gốc) để bảo đảm test đi qua đúng _pick(), không phải trùng tên tình cờ."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("full.md", markdown)
        zf.writestr("part_content_list.json", json.dumps(blocks, ensure_ascii=False))
        zf.writestr("layout.json", json.dumps({"pdf_info": []}, ensure_ascii=False))
        zf.writestr("part_origin.pdf", _make_origin_pdf(origin_pages))
        for name, data in (images or {}).items():
            zf.writestr(f"images/{name}", data)
    return buf.getvalue()


def test_merge_noi_markdown_va_cong_offset_page_idx():
    part1 = _make_part_zip(
        markdown="phần 1",
        blocks=[
            {"type": "text", "text": "a", "page_idx": 0},
            {"type": "text", "text": "b", "page_idx": 1},
        ],
        origin_pages=2,
    )
    part2 = _make_part_zip(
        markdown="phần 2",
        blocks=[{"type": "text", "text": "c", "page_idx": 0}],
        origin_pages=1,
    )

    merged = parse_zip(merge_part_zips([part1, part2]))

    assert merged.markdown == "phần 1\n\nphần 2"
    assert [b.page_idx for b in merged.blocks] == [0, 1, 2]
    assert merged.page_count == 3


def test_merge_hop_tap_images_ca_2_phan():
    part1 = _make_part_zip(markdown="a", blocks=[], origin_pages=1, images={"h1.png": b"AAA"})
    part2 = _make_part_zip(markdown="b", blocks=[], origin_pages=1, images={"h2.png": b"BBB"})

    with zipfile.ZipFile(io.BytesIO(merge_part_zips([part1, part2]))) as zf:
        names = zf.namelist()
    assert "images/h1.png" in names
    assert "images/h2.png" in names


def test_merge_origin_pdf_co_dung_tong_so_trang():
    part1 = _make_part_zip(markdown="a", blocks=[], origin_pages=3)
    part2 = _make_part_zip(markdown="b", blocks=[], origin_pages=2)

    with zipfile.ZipFile(io.BytesIO(merge_part_zips([part1, part2]))) as zf:
        origin_name = next(n for n in zf.namelist() if n.endswith("_origin.pdf"))
        reader = PdfReader(io.BytesIO(zf.read(origin_name)))
    assert len(reader.pages) == 5


def test_merge_offset_lay_tu_so_trang_that_cua_origin_pdf_khong_lay_tu_content_list():
    """Ca cốt lõi: content_list phần 1 khai page_idx=4 (ngụ ý 5 'trang'), nhưng origin.pdf THẬT của
    phần 1 chỉ có 2 trang (MinerU xử lý khác dự kiến). Offset cho phần 2 phải theo SỐ TRANG THẬT (2),
    không theo max(page_idx)+1 của content_list (5) — vì get_page() render theo index vị trí thật
    trong origin.pdf đã gộp."""
    part1 = _make_part_zip(
        markdown="phần 1",
        blocks=[{"type": "text", "text": "x", "page_idx": 4}],
        origin_pages=2,
    )
    part2 = _make_part_zip(
        markdown="phần 2",
        blocks=[{"type": "text", "text": "y", "page_idx": 0}],
        origin_pages=1,
    )

    merged = parse_zip(merge_part_zips([part1, part2]))

    part2_block = next(b for b in merged.blocks if b.text == "y")
    assert part2_block.page_idx == 2
