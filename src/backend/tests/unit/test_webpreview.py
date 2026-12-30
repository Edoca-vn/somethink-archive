"""
Module webpreview.py: đọc og:title/og:description cho link ngoài Drive.

Test thuần — KHÔNG gọi mạng thật (codebase chưa có tiền lệ mock httpx ở mức unit test). Chỉ kiểm tra 2
hàm nội bộ không I/O: parse HTML (_extract_meta) và chặn IP nội bộ (_is_blocked_ip).
"""

from app.webpreview import DESCRIPTION_MAX_CHARS, TITLE_MAX_CHARS, _extract_meta, _is_blocked_ip


def test_extract_meta_uu_tien_og_tag():
    """og:title/og:description có ưu tiên hơn <title>/meta description khi cả hai cùng tồn tại."""
    html = """
    <html><head>
      <title>Tiêu đề fallback</title>
      <meta name="description" content="Mô tả fallback">
      <meta property="og:title" content="Tiêu đề OG">
      <meta property="og:description" content="Mô tả OG">
    </head><body>...</body></html>
    """
    preview = _extract_meta(html)
    assert preview.title == "Tiêu đề OG"
    assert preview.description == "Mô tả OG"


def test_extract_meta_thu_tu_attribute_nguoc():
    """content= đứng TRƯỚC property= (thứ tự attribute ngược) vẫn đọc đúng — không phụ thuộc thứ tự."""
    html = '<html><head><meta content="Đảo thứ tự" property="og:title"></head></html>'
    preview = _extract_meta(html)
    assert preview.title == "Đảo thứ tự"


def test_extract_meta_fallback_khong_co_og():
    """Không có og:tag nào → rơi về <title> và meta name=description."""
    html = """
    <html><head>
      <title>Chỉ có tiêu đề thường</title>
      <meta name="description" content="Chỉ có mô tả thường">
    </head></html>
    """
    preview = _extract_meta(html)
    assert preview.title == "Chỉ có tiêu đề thường"
    assert preview.description == "Chỉ có mô tả thường"


def test_extract_meta_rong():
    """HTML không có title/meta description nào → cả 2 field None (không lỗi)."""
    preview = _extract_meta("<html><head></head><body>Không có gì</body></html>")
    assert preview.title is None
    assert preview.description is None


def test_extract_meta_cat_do_dai():
    """Mô tả/tiêu đề dài hơn cap → cắt đúng độ dài đã chốt (200 ký tự)."""
    long_title = "T" * (TITLE_MAX_CHARS + 50)
    long_desc = "D" * (DESCRIPTION_MAX_CHARS + 50)
    html = f'<html><head><meta property="og:title" content="{long_title}"><meta property="og:description" content="{long_desc}"></head></html>'
    preview = _extract_meta(html)
    assert preview.title is not None and len(preview.title) == TITLE_MAX_CHARS
    assert preview.description is not None and len(preview.description) == DESCRIPTION_MAX_CHARS


def test_is_blocked_ip_chan_noi_bo():
    for ip in ("127.0.0.1", "169.254.169.254", "10.0.0.1", "192.168.1.1", "172.16.0.5", "::1", "not-an-ip"):
        assert _is_blocked_ip(ip), f"{ip} phải bị chặn"


def test_is_blocked_ip_cho_qua_public():
    assert not _is_blocked_ip("8.8.8.8")
