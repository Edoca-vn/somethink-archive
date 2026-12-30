"""
ocr/split.py: tách PDF quá MINERU_MAX_PAGES thành nhiều phần cục bộ (pypdf) trước khi gửi MinerU.
Test thuần, không cần DB.
"""

import io

from pypdf import PdfReader, PdfWriter

from ocr.split import MINERU_MAX_PAGES, SPLIT_PAGES_PER_PART, pdf_page_count, split_pdf


def _make_pdf(widths: list[int]) -> bytes:
    """1 trang/phần tử — width khác nhau để làm dấu vết thứ tự trang."""
    writer = PdfWriter()
    for w in widths:
        writer.add_blank_page(width=w, height=100)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_pdf_page_count():
    assert pdf_page_count(_make_pdf([100] * 7)) == 7


def test_constants_khop_gioi_han_that_cua_mineru():
    assert MINERU_MAX_PAGES == 200
    assert SPLIT_PAGES_PER_PART < MINERU_MAX_PAGES


def test_split_pdf_duoi_nguong_tra_dung_1_phan():
    data = _make_pdf([100] * 10)
    parts = split_pdf(data, pages_per_part=190)
    assert len(parts) == 1
    assert pdf_page_count(parts[0]) == 10


def test_split_pdf_cat_dung_ranh_gioi_trang():
    data = _make_pdf([100] * 450)
    parts = split_pdf(data, pages_per_part=190)
    assert [pdf_page_count(p) for p in parts] == [190, 190, 70]


def test_split_pdf_giu_dung_thu_tu_trang():
    widths = [100 + i for i in range(9)]
    data = _make_pdf(widths)
    parts = split_pdf(data, pages_per_part=4)
    assert len(parts) == 3  # 4, 4, 1

    got: list[int] = []
    for part in parts:
        reader = PdfReader(io.BytesIO(part))
        got.extend(int(page.mediabox.width) for page in reader.pages)
    assert got == widths
