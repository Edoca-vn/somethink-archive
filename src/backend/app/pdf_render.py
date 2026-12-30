"""
Render trang PDF → ảnh: pane ảnh gốc ở trang admin duyệt block, ảnh xem trước trên Bảng tin, ảnh từng
trang ở /documents/:id trên máy cảm ứng (page_sizes + render_page_jpeg), trang 1 của PDF khách tải
lên ở trang demo OCR (render_first_page), và với PDF người dùng đính kèm trong chat: đếm trang
(count_pages), đọc lớp chữ (extract_text_layer), render trang scan gửi vision (render_pages_jpeg).

ĐỪNG GỠ LOCK TRONG FILE NÀY. pdfium (qua pypdfium2) KHÔNG an toàn đa luồng: handle tài liệu lẫn
biến mã lỗi đều là toàn cục trong tiến trình. Route sync / `to_thread` của FastAPI chạy trên
threadpool hàng chục luồng, còn trình duyệt mở tới 6 kết nối song song một origin — nên trang duyệt
một quyển giáo trình 92 trang bắn thừa đủ request chồng nhau để pdfium giẫm lên chính nó.

Triệu chứng đo được trước khi có lock (giáo trình 92 trang, file PDF hoàn toàn lành):
  · 168/284 request /api/ocr/<id>/page/<n> trả HTTP 500 `PdfiumError: Data format error`
  · một lần báo `Failed to load document (PDFium: Success)` — thất bại với lý do "Thành công",
    tức mã lỗi toàn cục bị luồng khác ghi đè giữa lúc đọc. Không còn cách giải thích nào khác.
  · 12 trang, mỗi mức chạy tiến trình riêng: 1 luồng → 0 lỗi · 2 → 0 lỗi · 4 → HỎNG HEAP, tiến
    trình bị glibc giết (`malloc(): unaligned tcache chunk detected`) · 6 → 4 lỗi.

⇒ MỌI lời gọi pdfium trong backend phải đi qua module này và phải nằm trong `_LOCK`. Thêm lời gọi
thứ hai ở nơi khác là lỗi quay lại y nguyên. (`scripts/rotate_source.py` và `scripts/crop_block.py`
là CLI một luồng, tiến trình riêng — không liên quan.)

Cái lock lấy đi thông lượng, nên hai thứ được cố ý để NGOÀI nó: đọc/giải nén ZIP (37 ms, chỉ chạy
khi cache trượt) và mã hoá JPEG (18 ms, PIL thuần). Chỉ ~22 ms render là xếp hàng thật.
Đo lại sau khi sửa: 24 trang / 6 luồng → 0 lỗi, ~25 ms/trang (cả quyển 92 trang ≈ 2,3 s).
"""
import io
import threading
from collections import OrderedDict
from typing import Callable, Hashable, Optional

import pypdfium2 as pdfium
from PIL import Image

_LOCK = threading.Lock()

# LRU thủ công, KHÔNG dùng functools.lru_cache: lru_cache đẩy object ra khỏi cache LẶNG LẼ rồi để
# GC gọi FPDF_CloseDocument ở luồng bất kỳ, ngoài lock — đúng lại cái race vừa sửa, chỉ hiếm và khó
# tái hiện hơn nhiều. Ở đây tự đóng, trong lock.
_CACHE: "OrderedDict[Hashable, pdfium.PdfDocument]" = OrderedDict()
# Admin thường chỉ mở 1 tài liệu; 4 đủ để lật qua lại giữa vài tài liệu mà không thrash. Mỗi mục giữ
# nguyên bộ đệm PDF (giáo trình ~0,6 MB) — pdfium nạp lười nên không phình theo số trang.
_CACHE_MAX = 4


class PageOutOfRange(Exception):
    """page_idx ngoài phạm vi. Mang theo số trang để nơi gọi dựng thông điệp 404."""

    def __init__(self, so_trang: int):
        super().__init__(f"page_idx ngoài phạm vi (0..{so_trang - 1})")
        self.so_trang = so_trang


class EncryptedPdf(Exception):
    """PDF cần mật khẩu mới mở được."""


def _lay_doc(key: Hashable, nap_bytes: Callable[[], bytes]) -> pdfium.PdfDocument:
    """Lấy PdfDocument từ cache, trượt thì nạp. CHỈ được gọi khi ĐANG giữ `_LOCK`."""
    doc = _CACHE.get(key)
    if doc is not None:
        _CACHE.move_to_end(key)
        return doc
    doc = pdfium.PdfDocument(nap_bytes())
    _CACHE[key] = doc
    while len(_CACHE) > _CACHE_MAX:
        _, cu = _CACHE.popitem(last=False)
        cu.close()  # đóng TAY, trong lock — xem chú thích ở _CACHE
    return doc


def render_page_jpeg(
    key: Hashable,
    nap_bytes: Callable[[], bytes],
    page_idx: int,
    width: int,
    quality: int = 90,
) -> bytes:
    """
    Ảnh JPEG của 1 trang, rộng `width` px, giữ nguyên tỉ lệ trang (UI overlay bbox theo %).

    `key` định danh PHIÊN BẢN tài liệu — nơi gọi phải nhét dấu đổi file vào (mtime/size của ZIP),
    để re-OCR tự làm cache hết hiệu lực thay vì phục vụ trang của bản cũ.
    `nap_bytes` CHỈ chạy khi cache trượt, nên một quyển sách chỉ giải nén ZIP đúng một lần.

    Ném PageOutOfRange nếu page_idx vượt số trang.
    """
    with _LOCK:
        doc = _lay_doc(key, nap_bytes)
        so_trang = len(doc)
        if not 0 <= page_idx < so_trang:
            raise PageOutOfRange(so_trang)
        page = doc[page_idx]
        try:
            bitmap = page.render(scale=width / page.get_size()[0])
            try:
                # to_pil().convert("RGB") cho ảnh ĐỘC LẬP với bộ nhớ pdfium (đã kiểm: md5 pixel giữ
                # nguyên sau khi close bitmap/page/doc) — nhờ đó mã hoá JPEG mới ra ngoài lock được.
                img = bitmap.to_pil().convert("RGB")
            finally:
                bitmap.close()
        finally:
            # Đóng TAY, trong lock. Để refcount tự lo thì FPDF_ClosePage chạy SAU khi thoát `with`,
            # tức NGOÀI lock — vẫn là race, chỉ hiếm hơn. `doc` thì không đóng: nó nằm trong cache.
            page.close()

    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality)
    return buf.getvalue()


def page_sizes(key: Hashable, nap_bytes: Callable[[], bytes]) -> list[tuple[float, float]]:
    """
    Kích thước (rộng, cao) theo point của từng trang — FE giữ sẵn chỗ cho ảnh từng trang trước khi
    ảnh tải về. Cùng cache với render_page_jpeg nên gọi bằng cùng `key` thì không nạp file lần hai.

    get_page_size đọc thẳng từ tài liệu, không nạp trang — quyển 92 trang vẫn chỉ tốn vài ms trong lock.
    """
    with _LOCK:
        doc = _lay_doc(key, nap_bytes)
        return [tuple(doc.get_page_size(i)) for i in range(len(doc))]


def render_first_page(data: bytes, max_edge: int) -> tuple[Image.Image, int]:
    """
    Trang 1 của một PDF khách tải lên (trang demo OCR) → (ảnh RGB có cạnh dài `max_edge` px, số trang).

    KHÔNG đi qua cache: file dùng một lần rồi bỏ, để trong cache chỉ đẩy tài liệu admin đang duyệt ra
    ngoài. Tính tỉ lệ theo cạnh dài của trang nên trang khổ ngang hay dài bất thường cũng không vượt
    `max_edge`.

    PDF hỏng hoặc có mật khẩu → pdfium.PdfiumError; PDF không có trang, trang kích thước 0 → ValueError.
    """
    with _LOCK:
        doc = pdfium.PdfDocument(data)
        try:
            so_trang = len(doc)
            if so_trang == 0:
                raise ValueError("PDF không có trang nào")
            page = doc[0]
            try:
                w, h = page.get_size()
                if min(w, h) <= 0:
                    raise ValueError(f"Trang 1 có kích thước {w}x{h}")
                bitmap = page.render(scale=max_edge / max(w, h))
                try:
                    img = bitmap.to_pil().convert("RGB")
                finally:
                    bitmap.close()
            finally:
                page.close()
        finally:
            doc.close()
    return img, so_trang


def count_pages(data: bytes) -> int:
    """
    Số trang của một PDF người dùng đính kèm trong chat. Không qua cache, cùng lý do `render_first_page`.

    Có mật khẩu → EncryptedPdf. pypdfium2 4.x không đưa mã lỗi ra ngoài, nên phải đọc thông điệp: đã thử,
    nó là `Failed to load document (PDFium: Incorrect password error).` PDF chỉ có mật khẩu chủ (mật khẩu
    người dùng rỗng) vẫn mở được, nên tính là PDF thường.
    PDF hỏng → pdfium.PdfiumError; không có trang nào → ValueError.
    """
    with _LOCK:
        try:
            doc = pdfium.PdfDocument(data)
        except pdfium.PdfiumError as e:
            if "password" in str(e).lower():
                raise EncryptedPdf(str(e)) from e
            raise
        try:
            so_trang = len(doc)
        finally:
            doc.close()
    if so_trang == 0:
        raise ValueError("PDF không có trang nào")
    return so_trang


def extract_text_layer(data: bytes) -> list[str]:
    """Chữ thô của từng trang một PDF đính kèm trong chat, theo thứ tự trang. Chưa làm sạch: xem
    `app/attachment_text.py`.

    Không qua cache, cùng lý do `render_first_page`. Giữ `_LOCK` THEO TỪNG TRANG chứ không suốt file: một file
    150 trang giữ khoá liền một mạch thì trang duyệt OCR của admin đứng chờ chừng ấy. Doc mở xuyên nhiều lần
    lấy khoá là an toàn, `_CACHE` vẫn làm đúng như vậy; chỉ cần mọi lời gọi pdfium nằm trong khoá.

    `get_text_bounded()` chứ không `get_text_range()`: bản 4.30 tự chuyển cái sau sang cái trước, gọi thẳng cho
    khỏi phụ thuộc chuyện đó. Ký tự ngoài BMP (chữ nghiêng toán U+1D400…) ra nguyên vẹn.
    """
    with _LOCK:
        doc = pdfium.PdfDocument(data)
    try:
        with _LOCK:
            so_trang = len(doc)
        out: list[str] = []
        for i in range(so_trang):
            with _LOCK:
                page = doc[i]
                try:
                    textpage = page.get_textpage()
                    try:
                        out.append(textpage.get_text_bounded())
                    finally:
                        textpage.close()
                finally:
                    page.close()
        return out
    finally:
        with _LOCK:
            doc.close()


def render_pages_jpeg(data: bytes, page_indexes: list[int], long_edge: int, quality: int) -> list[Optional[bytes]]:
    """Ảnh JPEG các trang `page_indexes` (đánh từ 0) của một PDF đính kèm, cạnh dài `long_edge` px → gửi vision.

    Cùng khuôn `extract_text_layer`: doc riêng, khoá theo từng trang. Render trong khoá, mã hoá JPEG ngoài khoá
    như `render_page_jpeg`. Trang kích thước 0 → None ở vị trí đó.
    """
    with _LOCK:
        doc = pdfium.PdfDocument(data)
    try:
        out: list[Optional[bytes]] = []
        for i in page_indexes:
            img = None
            with _LOCK:
                page = doc[i]
                try:
                    w, h = page.get_size()
                    if min(w, h) > 0:
                        bitmap = page.render(scale=long_edge / max(w, h))
                        try:
                            img = bitmap.to_pil().convert("RGB")
                        finally:
                            bitmap.close()
                finally:
                    page.close()
            if img is None:
                out.append(None)
                continue
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=quality)
            out.append(buf.getvalue())
        return out
    finally:
        with _LOCK:
            doc.close()
