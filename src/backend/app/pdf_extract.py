"""
Các bước THUẦN của việc đọc chữ một PDF: lớp chữ từng trang, chọn trang gửi vision, ghép trang, thống kê. Dùng
chung cho file đính kèm chat (`attachment_pipeline`, Plan B) và bản đọc tài liệu của panel Hỏi AI
(`document_reader`). Không đụng DB, không gọi Gemini.

Trần ký tự và trần trang vision là THAM SỐ BẮT BUỘC, không đọc hằng của một nơi gọi nào: hai đường có trần riêng
(env `ATTACH_*` và `DOC_READ_*`). Nơi gọi đọc hằng của mình lúc gọi, nên test monkeypatch hằng ở module nơi gọi
vẫn có tác dụng.
"""

import json

from . import attachment_text, pdf_render, pdf_vision

SKIP_REASONS = ("vision_file_cap", "vision_user_day", "vision_global_day", "vision_failed", "vision_truncated",
                "over_char_cap")
_QUOTA_REASONS = ("vision_file_cap", "vision_user_day", "vision_global_day")


def read_text_layer(data: bytes) -> list[dict]:
    pages = []
    for i, raw in enumerate(pdf_render.extract_text_layer(data), start=1):
        text, n_chars, garbage = attachment_text.clean_page_text(raw)
        pages.append({"page": i, "ok": attachment_text.page_ok(n_chars, garbage), "chars": n_chars,
                      "garbage": round(garbage, 4), "text": text})
    return pages


def pick_vision_pages(text_layer: list[dict], skipped: dict[str, list[int]], *, max_chars: int,
                      max_pages: int) -> list[int]:
    """Trang không đạt, theo thứ tự trang. Trang nằm sau điểm chữ text layer cộng dồn đã chạm `max_chars` thì không
    gửi (`over_char_cap`: có đọc cũng bị cắt khi ghép). Lấy tối đa `max_pages` trang đầu, phần vượt là
    `vision_file_cap`."""
    total = 0
    wanted: list[int] = []
    for p in text_layer:
        if p["ok"]:
            total += len(p["text"])
        elif total >= max_chars:
            skipped["over_char_cap"].append(p["page"])
        else:
            wanted.append(p["page"])
    skipped["vision_file_cap"] += wanted[max_pages:]
    return wanted[:max_pages]


def merge(text_layer: list[dict], vision_pages: dict[int, str], *,
          max_chars: int) -> tuple[list[tuple[int, str, str]], bool]:
    """Mỗi trang lấy text layer nếu đạt, không thì chữ vision, không có gì thì bỏ. Cắt ở `max_chars` (ở ranh giới
    dòng nếu được) → (trang cho chunker, có bị cắt không)."""
    out: list[tuple[int, str, str]] = []
    total = 0
    for p in text_layer:
        if p["ok"]:
            text, source = p["text"], "text_layer"
        else:
            text, source = (vision_pages.get(p["page"]) or "").strip(), "vision"
        if not text:
            continue
        left = max_chars - total
        if len(text) > left:
            cut = text.rfind("\n", 0, left)
            text = text[:cut if cut > 0 else left].rstrip()
            if text:
                out.append((p["page"], text, source))
            return out, True
        out.append((p["page"], text, source))
        total += len(text)
    return out, False


def merged_md(pages: list[tuple[int, str, str]]) -> str:
    return "\n\n".join(f"{pdf_vision.marker(n)}\n{text}" for n, text, _ in pages) + "\n"


def new_stats(n_pages: int) -> dict:
    return {
        "pages": n_pages, "pages_text_layer": 0, "pages_vision": 0, "pages_skipped": 0,
        "skipped": {r: [] for r in SKIP_REASONS},
        "truncated": False, "total_chars": 0, "n_chunks": 0, "vision_models": [], "error": None,
    }


def note_merge(stats: dict, pages: list[tuple[int, str, str]], truncated: bool) -> None:
    """Ghi kết quả ghép trang vào `stats`."""
    stats["truncated"] = truncated
    stats["pages_text_layer"] = sum(1 for _, _, s in pages if s == "text_layer")
    stats["pages_vision"] = sum(1 for _, _, s in pages if s == "vision")
    stats["total_chars"] = sum(len(t) for _, t, _ in pages)


def stats_columns(stats: dict) -> tuple:
    """(pages_text_layer, pages_vision, pages_skipped, total_chars, n_chunks, stats JSON) cho bảng phiên bản trích.
    Tính lại `pages_skipped` từ danh sách lý do."""
    stats["pages_skipped"] = sum(len(v) for v in stats["skipped"].values())
    return (stats["pages_text_layer"], stats["pages_vision"], stats["pages_skipped"], stats["total_chars"],
            stats["n_chunks"], json.dumps(stats, ensure_ascii=False))


def no_text_code(skipped: dict[str, list[int]]) -> str:
    """Mã lỗi khi không ra chunk nào: vì trần vision, vì vision hỏng, hay vì file thật sự không có chữ."""
    if any(skipped[r] for r in _QUOTA_REASONS):
        return "no_text_and_vision_quota"
    if skipped["vision_failed"] or skipped["vision_truncated"]:
        return "extract_failed"
    return "no_text"
