"""
Tách PDF quá khổ trước khi gửi MinerU (giới hạn cứng 200MB/200 trang mỗi file, xem README.md).
Cắt CỤC BỘ bằng pypdf tại ranh giới TRANG — không mất/méo nội dung gì thêm so với hiện trạng: MinerU
vốn đã xử lý độc lập từng trang, một trang rơi vào "phần 2" thay vì "phần 1" không khác gì ranh giới
trang tự nhiên trong 1 file. Gộp lại thành 1 ParsedDoc sau khi OCR nằm ở ocr/parse/zip_result.py.
"""
from __future__ import annotations

import io

from pypdf import PdfReader, PdfWriter

# Trần thật của MinerU (README.md). Vượt ngưỡng này mới cần tách.
MINERU_MAX_PAGES = 200
# Số trang tối đa mỗi phần khi tách — lề 10 trang dưới MINERU_MAX_PAGES. Số trang là thuộc tính cấu
# trúc xác định của PDF (pypdf và MinerU đếm ra cùng một số), không mơ hồ như lề dung lượng, nên
# không cần lề rộng hơn.
SPLIT_PAGES_PER_PART = 190


def pdf_page_count(data: bytes) -> int:
    return len(PdfReader(io.BytesIO(data)).pages)


def split_pdf(data: bytes, pages_per_part: int = SPLIT_PAGES_PER_PART) -> list[bytes]:
    """Cắt PDF thành nhiều phần liên tiếp, mỗi phần tối đa `pages_per_part` trang, giữ nguyên thứ tự."""
    reader = PdfReader(io.BytesIO(data))
    pages = reader.pages
    parts: list[bytes] = []
    for start in range(0, len(pages), pages_per_part):
        writer = PdfWriter()
        for page in pages[start : start + pages_per_part]:
            writer.add_page(page)
        buf = io.BytesIO()
        writer.write(buf)
        parts.append(buf.getvalue())
    return parts
