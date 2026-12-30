"""
Plan B, B3a — lớp chữ của PDF đính kèm: `pdf_render.extract_text_layer` / `render_pages_jpeg` và luật làm sạch ở
`app/attachment_text.py`. Số đo đứng sau từng ngưỡng nằm ở docstring đầu `attachment_text.py`.
"""

from app import pdf_render
from app.attachment_text import TEXT_PAGE_MAX_GARBAGE, TEXT_PAGE_MIN_CHARS, clean_page_text, page_ok
from tests.pdf_samples import text_pdf


# ── clean_page_text ──────────────────────────────────────────────────────────────────────────────


def test_gach_noi_mem_noi_lien_chu():
    """pdfium trả `\\x02` cho gạch nối mềm cuối dòng, có khi kèm luôn xuống dòng."""
    assert clean_page_text("hyper\x02\r\nboloid")[0] == "hyperboloid"
    assert clean_page_text("hyper\x02boloid")[0] == "hyperboloid"


def test_xuong_dong_windows_ve_unix():
    assert clean_page_text("dòng một\r\ndòng hai\rdòng ba")[0] == "dòng một\ndòng hai\ndòng ba"


def test_rac_bi_dem_roi_bo():
    raw = "ab�\x0c\x12cd"     # 4 rác, 4 chữ thật
    text, n_chars, garbage = clean_page_text(raw)
    assert text == "abcd"
    assert n_chars == 4
    assert garbage == 0.5


def test_tab_va_xuong_dong_khong_phai_rac():
    text, _, garbage = clean_page_text("a\tb\nc")
    assert text == "a\tb\nc"
    assert garbage == 0.0


def test_chu_nghieng_toan_ve_chu_thuong():
    """Word xuất 𝑥 (U+1D465), và ℎ (U+210E) cho chữ h vì khối U+1D400 chừa trống đúng chỗ đó."""
    text, n_chars, _ = clean_page_text("𝑓(𝑥) = 𝑥 + ℎ + 𝜋")
    assert text == "f(x) = x + h + π"
    assert n_chars == len("f(x)=x+h+π")


def test_nfkc_chi_trong_khoi_chu_toan():
    """NFKC cả trang sẽ đổi luôn ½, ², ﬁ của văn bản thường."""
    assert clean_page_text("½ x² ﬁ")[0] == "½ x² ﬁ"


def test_ky_tu_ngoai_bmp_khong_bi_tach_doi():
    """Một ký tự toán ngoài BMP không được thành hai nửa surrogate (tức rác) sau khi làm sạch."""
    text, _, garbage = clean_page_text("𝐀𝐁")
    assert text == "AB"
    assert garbage == 0.0


def test_bo_khoang_trang_cuoi_dong_va_gop_dong_trong():
    assert clean_page_text("  a  \n\n\n\n b \t\n")[0] == "a\n\n b"


def test_trang_rong():
    assert clean_page_text("") == ("", 0, 0.0)
    assert clean_page_text("   \r\n  ") == ("", 0, 0.0)


# ── page_ok ──────────────────────────────────────────────────────────────────────────────────────


def test_nguong_so_ky_tu():
    assert not page_ok(TEXT_PAGE_MIN_CHARS - 1, 0.0)
    assert page_ok(TEXT_PAGE_MIN_CHARS, 0.0)


def test_nguong_rac():
    assert page_ok(500, TEXT_PAGE_MAX_GARBAGE)
    assert not page_ok(500, TEXT_PAGE_MAX_GARBAGE + 0.01)


# ── pdf_render trên PDF thật ─────────────────────────────────────────────────────────────────────


def test_extract_text_layer_pdf_lai():
    """Trang có chữ, trang trắng (như trang scan) và trang chỉ có tiêu đề: đủ số trang, đúng thứ tự."""
    data = text_pdf([
        ["Chương 1. Giới thiệu", "Cho hàm số 𝑓(𝑥) = 𝑥² + 1, tính đạo hàm tại mọi điểm."],
        [],
        ["GIẢI"],
    ])

    pages = pdf_render.extract_text_layer(data)

    assert len(pages) == 3
    sach = [clean_page_text(p) for p in pages]
    assert sach[0][0] == "Chương 1. Giới thiệu\nCho hàm số f(x) = x² + 1, tính đạo hàm tại mọi điểm."
    assert page_ok(sach[0][1], sach[0][2])
    assert sach[1] == ("", 0, 0.0)
    assert sach[2][0] == "GIẢI" and not page_ok(sach[2][1], sach[2][2])


def test_render_pages_jpeg_dung_trang_dung_co():
    from io import BytesIO

    from PIL import Image

    data = text_pdf([["một"], [], ["ba"]])

    imgs = pdf_render.render_pages_jpeg(data, [1, 2], 800, 80)

    assert len(imgs) == 2
    for raw in imgs:
        assert raw[:2] == b"\xff\xd8"
        with Image.open(BytesIO(raw)) as im:
            assert max(im.size) == 800        # trang 600x800 point ⇒ cạnh dài đúng 800 px
