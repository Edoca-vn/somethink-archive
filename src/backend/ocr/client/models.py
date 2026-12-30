"""
Kiểu dữ liệu cho kết quả MinerU. `Block` giữ `bbox` + `page_idx` — nguyên liệu cho bước phân loại
chữ in / chữ viết tay sau này (crop ảnh gốc theo bbox rồi phân loại).
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict


class Block(BaseModel):
    # 1 phần tử trong content_list.json của MinerU. Cho phép field lạ (schema có thể mở rộng theo bản).
    model_config = ConfigDict(extra="allow")

    type: str                              # 'text' | 'image' | 'table' | 'equation' | ...
    text: Optional[str] = None
    bbox: Optional[list[float]] = None     # [x0, y0, x1, y1]; vài loại block có thể thiếu
    page_idx: int = 0
    text_level: Optional[int] = None       # 1/2 = tiêu đề


class FileResult(BaseModel):
    # 1 phần tử trong data.extract_result[] khi poll batch.
    model_config = ConfigDict(extra="allow")

    file_name: str
    state: str                             # pending | running | converting | done | failed
    full_zip_url: Optional[str] = None
    err_msg: Optional[str] = ""
    data_id: Optional[str] = None


class ParsedDoc(BaseModel):
    markdown: str
    blocks: list[Block]
    page_count: int
    # Trung vị w/h bbox block text, đo từ layout.json (KHÔNG phải bbox chuẩn hoá của content_list).
    # < 0.35 ⇒ nghi trang bị xoay 90°. None = dưới 3 block text. Xem parse/zip_result.py.
    text_aspect_median: Optional[float] = None
