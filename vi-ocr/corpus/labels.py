"""Nhãn OCR của từng block. Luật chọn chữ chép từ Somethink: src/backend/app/blocks.py @ d4e33af.

Chỉ chép luật chọn chữ của `block_item` và hàm `strip_code_fence`. KHÔNG chép `effective_items`,
vì hàm đó phục vụ RAG: nó bỏ hẳn block admin để "Bỏ" và chèn thêm block tay không có bbox. OCR thì
cần mọi vùng có bbox, kể cả block bị bỏ vì "không phải nội dung", vì chữ trong ảnh vẫn là chữ thật.
Nên block bị bỏ vẫn được xuất, lấy chữ MinerU làm nhãn, và mang theo lý do bỏ để lọc về sau.
"""
import re
from typing import NamedTuple

TEXT_TYPES = ("text", "header", "footer", "page_number", "page_footnote", "aside_text")
# table, image, chart không xuất ở v1: không có chữ, hoặc nhãn là HTML bảng (giai đoạn 4 mới cần).
EXPORT_TYPES = TEXT_TYPES + ("equation", "code")
LABEL_SOURCES = ("mineru", "admin_keep", "admin_replace", "mineru_removed")

# Chép nguyên văn blocks.py:69.
_FENCE_RE = re.compile(r"\A```[^\n]*\n(.*?)\n?```\Z", re.DOTALL)


def strip_code_fence(body: str) -> str:
    """```lang\\n…\\n``` → phần thân (blocks.py:72). Không khớp mẫu thì trả nguyên chuỗi đã strip."""
    s = (body or "").strip()
    m = _FENCE_RE.match(s)
    return m.group(1).strip() if m else s


def mineru_text(block: dict) -> str:
    """Chữ MinerU đọc được cho block.

    Khác `block_text` của Somethink ở một chỗ: không ghép caption vào block code. Caption là một vùng
    riêng trong layout của MinerU, không chắc nằm trong bbox của phần thân code.
    """
    if block.get("type") == "code":
        return strip_code_fence(block.get("code_body") or "")
    return block.get("text") or ""


class BlockLabel(NamedTuple):
    label: str
    source: str                     # một trong LABEL_SOURCES
    remove_reason: str | None       # chỉ có khi source = mineru_removed
    text_mineru: str


def block_label(block: dict, review) -> BlockLabel:
    """Luật của block_item (blocks.py:240): 'replace' có chữ thì lấy chữ admin, còn lại lấy chữ MinerU."""
    text = mineru_text(block)
    if review is None:
        return BlockLabel(text, "mineru", None, text)
    if review.verdict == "remove":
        return BlockLabel(text, "mineru_removed", review.reason, text)
    if review.verdict == "replace" and review.replacement_text:
        return BlockLabel(review.replacement_text, "admin_replace", None, text)
    # 'keep', hoặc 'replace' mà để trống chữ: Somethink dùng chữ MinerU, và admin đã xem qua block.
    return BlockLabel(text, "admin_keep", None, text)
