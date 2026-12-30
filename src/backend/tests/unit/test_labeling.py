"""
Module labeling.py: phần THUẦN của _prepare_bytes — tính tỉ lệ khung hình trang 1 (_page_ratio_hint)
làm tín hiệu bổ sung giúp Gemini phân biệt book (thường khổ dọc) vs slides (thường khổ ngang) khi điền
predicted_doc_type. Không cần GEMINI_API_KEY (không gọi mạng).

Cộng thêm hieu_luc_mot/hieu_luc_sql (migration 067) — biểu thức SQL của giá trị metadata hiệu lực.
Nó là NGUỒN DUY NHẤT cho 7 tệp, nên sai một ký tự ở đây là 7 truy vấn cùng đọc sai trong im lặng.
"""

import io

from PIL import Image
from pypdf import PdfWriter

from app.labeling import DUAL_FIELDS, _page_ratio_hint, _prepare_bytes, hieu_luc_mot, hieu_luc_sql


# ── _page_ratio_hint ─────────────────────────────────────────────────────────


def test_ratio_hint_khong_hop_le_tra_none():
    assert _page_ratio_hint(0, 100) is None
    assert _page_ratio_hint(100, 0) is None
    assert _page_ratio_hint(-10, 100) is None


def test_ratio_hint_kho_doc():
    hint = _page_ratio_hint(210, 297)  # A4 dọc
    assert hint is not None
    assert "DỌC" in hint


def test_ratio_hint_kho_ngang():
    hint = _page_ratio_hint(1280, 720)  # slide 16:9
    assert hint is not None
    assert "NGANG" in hint


def test_ratio_hint_gan_vuong():
    hint = _page_ratio_hint(100, 102)
    assert hint is not None
    assert "VUÔNG" in hint


# ── _prepare_bytes (PDF) ──────────────────────────────────────────────────────


def _make_pdf(width: float, height: float, pages: int = 1) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=width, height=height)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_prepare_bytes_pdf_1_trang_kho_doc():
    raw = _make_pdf(595, 842)  # A4 dọc (point)
    data, mime, ratio_hint = _prepare_bytes(raw, ".pdf")
    assert mime == "application/pdf"
    assert data == raw  # 1 trang → giữ nguyên, không cắt
    assert ratio_hint is not None and "DỌC" in ratio_hint


def test_prepare_bytes_pdf_nhieu_trang_van_tra_ratio_cua_trang_1():
    raw = _make_pdf(1280, 720, pages=3)  # slide khổ ngang, nhiều trang → bị cắt còn 1 trang
    data, mime, ratio_hint = _prepare_bytes(raw, ".pdf")
    assert mime == "application/pdf"
    assert data != raw  # đã cắt còn 1 trang
    assert ratio_hint is not None and "NGANG" in ratio_hint


def test_prepare_bytes_pdf_hong_khong_loi_khong_hint():
    data, mime, ratio_hint = _prepare_bytes(b"not a real pdf", ".pdf")
    assert mime == "application/pdf"
    assert data == b"not a real pdf"
    assert ratio_hint is None


# ── _prepare_bytes (ảnh) ──────────────────────────────────────────────────────


def _make_image(width: int, height: int) -> bytes:
    im = Image.new("RGB", (width, height), color="white")
    buf = io.BytesIO()
    im.save(buf, format="JPEG")
    return buf.getvalue()


def test_prepare_bytes_anh_kho_ngang():
    raw = _make_image(1600, 900)
    data, mime, ratio_hint = _prepare_bytes(raw, ".jpg")
    assert mime == "image/jpeg"
    assert ratio_hint is not None and "NGANG" in ratio_hint


def test_prepare_bytes_anh_kho_doc():
    raw = _make_image(900, 1600)
    data, mime, ratio_hint = _prepare_bytes(raw, ".jpg")
    assert mime == "image/jpeg"
    assert ratio_hint is not None and "DỌC" in ratio_hint


# ── hieu_luc_mot / hieu_luc_sql (migration 067) ───────────────────────────────


def test_hieu_luc_mot_xep_dung_thu_tu_ba_lop():
    """Lớp admin che user che ocr, và bật/tắt bằng cổng chung metadata_edited_at."""
    bieu_thuc = hieu_luc_mot("exam_type")
    assert bieu_thuc == (
        "CASE WHEN o.metadata_edited_at IS NOT NULL THEN o.exam_type_admin "
        "ELSE COALESCE(o.exam_type_user, o.exam_type_ocr) END"
    )


def test_hieu_luc_mot_doi_duoc_bi_danh_bang():
    """Có truy vấn đặt bí danh khác 'o' — biểu thức phải đi theo, không hardcode."""
    assert hieu_luc_mot("semester", "ocr").startswith("CASE WHEN ocr.metadata_edited_at")


def test_hieu_luc_sql_du_bay_truong_va_dat_bi_danh():
    sql = hieu_luc_sql("o")
    for f in DUAL_FIELDS:
        assert f"o.{f}_admin" in sql
        assert f"AS {f}" in sql
    assert sql.count("CASE WHEN") == len(DUAL_FIELDS)


def test_hieu_luc_sql_nhan_tap_con():
    """Cổng thưởng chỉ cần 3 trường, chunking cần 5 — tập con không được kéo theo trường thừa."""
    sql = hieu_luc_sql("o", ("academic_year", "semester", "exam_type"))
    assert sql.count("CASE WHEN") == 3
    assert "exam_code" not in sql


def test_hieu_luc_khong_con_doc_hai_lop():
    """🚨 COALESCE HAI lớp là hình dạng TRƯỚC migration 067. Còn sót = lớp admin bị bỏ qua, im lặng."""
    sql = hieu_luc_sql("o")
    assert "COALESCE(o.exam_type_user, o.exam_type_ocr) END" in sql   # chỉ ở nhánh ELSE
    assert not sql.startswith("COALESCE")
