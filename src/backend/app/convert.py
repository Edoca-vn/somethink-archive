"""
Chuyển đổi tài liệu office (DOCX, PPTX…) sang PDF qua Gotenberg để AI đọc bìa/trang đầu.

Gotenberg là service sidecar (không lộ ra host). Nếu GOTENBERG_URL rỗng hoặc convert lỗi
→ trả None để nơi gọi suy biến êm (tệp vẫn upload được, chỉ là không auto-fill).
"""

from pathlib import Path

import httpx

from .config import GOTENBERG_URL

# MIME theo đuôi tệp office (LibreOffice của Gotenberg nhận cả DOCX lẫn PPTX qua cùng route).
_OFFICE_MIME = {
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}


async def office_to_pdf(raw: bytes, filename: str) -> "bytes | None":
    """Convert bytes tài liệu office (DOCX/PPTX) → bytes PDF. None nếu chưa cấu hình Gotenberg
    hoặc convert thất bại. MIME suy theo đuôi tệp; đuôi lạ → mặc định DOCX."""
    if not GOTENBERG_URL:
        return None
    ext = Path(filename or "").suffix.lower()
    mime = _OFFICE_MIME.get(ext, _OFFICE_MIME[".docx"])
    url = GOTENBERG_URL.rstrip("/") + "/forms/libreoffice/convert"
    files = {"files": (filename or "document.docx", raw, mime)}
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(url, files=files)
            resp.raise_for_status()
            return resp.content
    except Exception as exc:  # mạng/timeout/Gotenberg lỗi → để caller điền tay
        print(f"[convert] Office→PDF thất bại: {exc}")
        return None
