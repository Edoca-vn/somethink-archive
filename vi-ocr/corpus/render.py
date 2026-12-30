"""Render trang của origin.pdf ở đúng độ phân giải gốc rồi cắt vùng của từng block.

Độ phân giải lấy theo DPI gốc của ảnh chiếm trang: ảnh chụp 200 DPI, scan từ 87 tới 346 DPI, trần
400. Trang chữ vector render ở 200 DPI. Nhờ vậy ảnh cắt giữ đúng pixel gốc: không phóng to rồi bịa
chi tiết, cũng không thu nhỏ làm mất nét.

Hai cái bẫy, đo 21/09/2026 trên 87 trang có ảnh phủ kín:
- PdfPage.render(scale=...) tính cạnh ảnh ra bằng ceil(cạnh trang × scale), dùng một scale chung cho
  hai trục, trong khi kích thước trang ghi trong PDF đã bị làm tròn. Kết quả: ảnh ra lệch ảnh gốc
  1 px ở 74/87 trang, và cả trang bị nội suy lại. Nên ở đây render bằng FPDF_RenderPageBitmap, vào
  đúng số pixel tính riêng cho từng trục.
- Dù đúng kích thước, bộ co giãn ảnh của PDFium vẫn dịch nội dung ở 4/87 trang: 10–30% pixel bị đổi,
  có pixel đổi tới 239/255. Nên trang chỉ gồm đúng một ảnh JPEG phủ kín thì giải mã thẳng ảnh đó,
  không vẽ qua PDFium.
"""
import math

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

from corpus.source import dominant_image

VECTOR_DPI = 200
MAX_DPI = 400
# Nới khung 3 pt mỗi phía, khoảng 8 px ở 200 DPI. Bằng mức nới lúc soi thử 16 block.
PAD_PT = 3


def raster_scale(px_size, bounds) -> tuple[float, float]:
    """Số pixel ảnh trên mỗi pt, theo trục ngang và trục dọc của trang.

    Chọn cách ghép trục cho hai tỉ lệ gần nhau nhất, để đúng cả khi ảnh được đặt xoay 90°.
    """
    (px_w, px_h), (left, bottom, right, top) = px_size, bounds
    w, h = right - left, top - bottom
    straight, turned = (px_w / w, px_h / h), (px_h / w, px_w / h)
    return min(straight, turned, key=lambda s: abs(math.log(s[0] / s[1])))


def page_geometry(page) -> tuple[int, int, int]:
    """Trả (rộng px, cao px, DPI ghi vào dữ liệu) của ảnh trang."""
    w_pt, h_pt = page.get_size()
    img = dominant_image(page)
    if img is None:
        sx = sy = VECTOR_DPI / 72
    else:
        sx, sy = raster_scale(img.get_px_size(), img.get_bounds())
        dpi = math.sqrt(sx * sy) * 72
        if dpi > MAX_DPI:
            sx, sy = sx * MAX_DPI / dpi, sy * MAX_DPI / dpi
    return round(w_pt * sx), round(h_pt * sy), round(math.sqrt(sx * sy) * 72)


def render_page(page, width: int, height: int):
    """Render trang vào đúng width × height px. Định dạng, nền và cờ như mặc định của PdfPage.render."""
    if page.get_rotation():
        raise ValueError("trang có /Rotate: chưa hỗ trợ (bản xuất 21/09/2026 không có trang nào như vậy)")
    bitmap = pdfium.PdfBitmap.new_native(width, height, pdfium_c.FPDFBitmap_BGR)
    bitmap.fill_rect((255, 255, 255, 255), 0, 0, width, height)
    pdfium_c.FPDF_RenderPageBitmap(bitmap, page, 0, 0, width, height, 0, pdfium_c.FPDF_ANNOT)
    return bitmap.to_pil().convert("RGB")


def native_image(page, width: int, height: int):
    """Ảnh gốc giải mã thẳng từ PDF khi trang chỉ gồm đúng một ảnh JPEG phủ kín trang. Không thì None.

    Chỉ làm khi chắc chắn không có gì khác vẽ lên trang: một đối tượng duy nhất, JPEG hệ màu RGB hoặc
    xám, đặt khít trang và đúng số pixel. Mọi trường hợp khác (mặt nạ, watermark, scan đặt lệch) để
    PDFium render.
    """
    objs = list(page.get_objects())
    if len(objs) != 1 or objs[0].type != pdfium_c.FPDF_PAGEOBJ_IMAGE:
        return None
    img = objs[0]
    if img.get_px_size() != (width, height) or img.get_filters() != ["DCTDecode"]:
        return None
    if img.get_metadata().colorspace not in (pdfium_c.FPDF_COLORSPACE_DEVICERGB, pdfium_c.FPDF_COLORSPACE_DEVICEGRAY):
        return None
    left, bottom, right, top = img.get_bounds()
    w_pt, h_pt = page.get_size()
    if max(abs(left), abs(bottom), abs(right - w_pt), abs(top - h_pt)) > 0.5:
        return None
    return img.get_bitmap(render=False).to_pil().convert("RGB")


def page_image(page):
    """Trả (ảnh trang RGB, DPI, có phải ảnh gốc giải mã thẳng không)."""
    width, height, dpi = page_geometry(page)
    img = native_image(page, width, height)
    if img is not None:
        return img, dpi, True
    return render_page(page, width, height), dpi, False


def _ceil_div(a: int, b: int) -> int:
    return -(-a // b)


def bbox_to_px(bbox, width: int, height: int) -> tuple[int, int, int, int]:
    """Đổi bbox thang 0–1000 ra khung pixel trên ảnh trang.

    MinerU tính bbox = int(tọa độ × 1000 / cạnh trang), tức đã bỏ phần lẻ. Nên cạnh trái và cạnh trên
    giữ b, còn cạnh phải và cạnh dưới lấy b + 1, để khung chắc chắn bao trọn vùng gốc.
    """
    x0, y0, x1, y1 = (int(v) for v in bbox)
    return (x0 * width // 1000, y0 * height // 1000,
            min(width, _ceil_div((x1 + 1) * width, 1000)), min(height, _ceil_div((y1 + 1) * height, 1000)))


def px_to_bbox(box_px, width: int, height: int) -> tuple[int, int, int, int]:
    """Đổi ngược khung pixel ra bbox thang 0–1000, dùng cho khung sửa tay trong công cụ soát.

    Cạnh trái và cạnh trên lấy sàn, cạnh phải và cạnh dưới lấy trần rồi trừ 1 (bbox_to_px cộng lại 1).
    Nhờ vậy bbox_to_px của kết quả luôn bao trọn khung, và mỗi cạnh dư ra không quá một bước lưới
    (cạnh trang / 1000 px, làm tròn lên).
    """
    x0, y0, x1, y1 = (int(v) for v in box_px)
    return (x0 * 1000 // width, y0 * 1000 // height,
            _ceil_div(x1 * 1000, width) - 1, _ceil_div(y1 * 1000, height) - 1)


def pad_px(dpi: int, pad_pt: float = PAD_PT) -> int:
    return round(pad_pt * dpi / 72)


def crop_box(bbox_px, pad: int, width: int, height: int) -> tuple[tuple[int, int, int, int], bool]:
    """Nới khung thêm `pad` px mỗi phía rồi kẹp trong trang. Trả (khung, khung có chạm mép trang không)."""
    x0, y0, x1, y1 = bbox_px
    padded = (x0 - pad, y0 - pad, x1 + pad, y1 + pad)
    box = (max(0, padded[0]), max(0, padded[1]), min(width, padded[2]), min(height, padded[3]))
    return box, box != padded
