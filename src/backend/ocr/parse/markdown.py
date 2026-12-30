"""
Dựng markdown cuối từ list[Block].

Mặc định pipeline dùng thẳng `full.md` của MinerU (passthrough). Hàm `build_markdown` ở đây dùng KHI
đã lọc bớt block (vd loại block chữ viết tay) — dựng lại markdown từ các block còn giữ. Tối giản:
heading theo `text_level`, công thức bọc `$$`, còn lại là đoạn văn.
"""
from __future__ import annotations

from ..client.models import Block


def build_markdown(blocks: list[Block]) -> str:
    lines: list[str] = []
    for b in blocks:
        text = (b.text or "").strip()
        if not text:
            continue
        if b.type == "equation":
            lines.append(f"$$\n{text}\n$$")
        elif b.text_level and b.text_level >= 1:
            lines.append(f"{'#' * min(b.text_level + 1, 6)} {text}")
        else:
            lines.append(text)
    return "\n\n".join(lines)
