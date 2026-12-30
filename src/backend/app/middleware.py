"""Lớp ngoài cùng của app: mã request, access log, header an toàn cho /files/, và trang lỗi 500.

Middleware ASGI THUẦN chứ không `@app.middleware("http")` (tức `BaseHTTPMiddleware`) như `_file_safety`
cũ. `BaseHTTPMiddleware` chạy app trong một task riêng và đệm luồng response qua một hàng đợi: client
ngắt giữa chừng thì nó ném `RuntimeError: No response returned` — một lỗi 500 do chính middleware đẻ
ra, đúng nghi phạm hàng đầu của "500 khi đông người". Ở đây chỉ bọc hàm `send`, không đệm gì, nên
stream NDJSON của /api/chat đi qua y như không có lớp này.

Mã request (`rid`) nằm ở HAI nơi, cố ý:
  · `request_id_var` (ContextVar) — filter log đọc, để mọi dòng log trong request mang `rid=`;
  · `scope["state"]["request_id"]` — exception handler đọc. Handler chạy ở `ServerErrorMiddleware`, NGOÀI
    lớp này, khi ContextVar đã được trả về giá trị cũ.
"""

import logging
import os
import re
import time
import uuid

from starlette.datastructures import MutableHeaders
from starlette.requests import Request
from starlette.responses import JSONResponse

from .logging_setup import LOGGED_MARK, request_id_var

access_logger = logging.getLogger("app.access")
error_logger = logging.getLogger("app.error")

# Thời gian tới header response vượt ngưỡng này thì dòng access log lên WARNING. Với /api/chat, header đi
# ra SAU bước hiểu câu hỏi + embed + truy hồi, nên con số này đo đúng phần người dùng ngồi chờ trắng.
SLOW_REQUEST_MS = int(os.getenv("SLOW_REQUEST_MS", "3000"))

# Đuôi tệp được phép XEM inline trong trình duyệt (an toàn vì không chứa/thực thi script).
# Mọi đuôi khác phục vụ ở /files/ (docx, pptx, zip, .py, .html, .svg…) → ép TẢI XUỐNG, tránh
# stored-XSS khi mở tệp người dùng tải lên (vd .html/.svg chạy script trong origin của trang).
INLINE_FILE_EXTS = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".gif"}

# `X-Request-ID` client gửi lên chỉ được nhận khi đúng dạng này. Giá trị này đi thẳng vào log: nhận
# nguyên văn là cho phép chèn xuống dòng và giả một dòng log khác.
_VALID_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")


def _incoming_request_id(scope) -> str | None:
    for name, value in scope.get("headers") or ():
        if name == b"x-request-id":
            rid = value.decode("latin-1")
            return rid if _VALID_REQUEST_ID.fullmatch(rid) else None
    return None


class RequestContextMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        rid = _incoming_request_id(scope) or uuid.uuid4().hex[:12]
        # `request.state` của Starlette đọc/ghi chính dict này ⇒ `auth.get_current_user` đặt `user_id` vào
        # đó và dòng access log bên dưới đọc ra được.
        state = scope.setdefault("state", {})
        state["request_id"] = rid
        path = scope.get("path", "")
        force_download = (path.startswith("/files/")
                          and os.path.splitext(path)[1].lower() not in INLINE_FILE_EXTS)

        t0 = time.perf_counter()
        status = None
        ttfb_ms = None
        error = None

        async def send_wrapper(message):
            nonlocal status, ttfb_ms
            if message["type"] == "http.response.start":
                status = message["status"]
                ttfb_ms = int((time.perf_counter() - t0) * 1000)
                message.setdefault("headers", [])
                headers = MutableHeaders(scope=message)
                # Chống MIME-sniffing cho mọi response (gồm /files/ phục vụ file người dùng tải lên).
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Request-ID"] = rid
                # Tệp tải lên không-xem-được → octet-stream + attachment để trình duyệt tải xuống, không render.
                if force_download:
                    headers["Content-Type"] = "application/octet-stream"
                    headers["Content-Disposition"] = "attachment"
            await send(message)

        token = request_id_var.set(rid)
        try:
            await self.app(scope, receive, send_wrapper)
        except BaseException as e:
            error = type(e).__name__
            # Chưa gửi header ⇒ exception handler ở lớp ngoài sẽ trả 500. Bị huỷ (client đi mất) thì
            # không ai trả gì cả ⇒ để status trống.
            if status is None and isinstance(e, Exception):
                status = 500
            raise
        finally:
            total_ms = int((time.perf_counter() - t0) * 1000)
            slow = ttfb_ms is not None and ttfb_ms > SLOW_REQUEST_MS
            level = logging.WARNING if slow or (status or 0) >= 500 else logging.INFO
            # Chỉ path, KHÔNG query string: vài link (xác nhận email, đặt lại mật khẩu) chở token ở đó.
            access_logger.log(
                level, "%s %s %s ttfb_ms=%s total_ms=%d user=%s%s",
                scope.get("method", "-"), path, status or "-", ttfb_ms if ttfb_ms is not None else "-",
                total_ms, state.get("user_id") or "-", f" error={error}" if error else "",
            )
            request_id_var.reset(token)


async def internal_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Mọi exception chưa ai bắt (trước khi gửi header) ⇒ JSON 500 kèm mã tra cứu.

    `detail` hiện thẳng lên màn hình (frontend `buildApiError` đọc trường này), nên người dùng chụp màn
    hình là đủ mã để tìm dòng log. Response text trơn "Internal Server Error" mặc định thì không.

    🚨 RETURN, không raise: `ServerErrorMiddleware` của Starlette tự gửi response này rồi tự re-raise để
    uvicorn biết. Raise ở đây là mất response.
    ⚠ Handler nằm NGOÀI CORSMiddleware ⇒ dev khác origin chỉ thấy "Failed to fetch". Prod cùng origin
    nên không sao.
    """
    rid = request.scope.get("state", {}).get("request_id") or uuid.uuid4().hex[:12]
    token = request_id_var.set(rid)
    try:
        error_logger.error("unhandled %s %s", request.method, request.url.path, exc_info=exc)
    finally:
        request_id_var.reset(token)
    try:
        setattr(exc, LOGGED_MARK, True)
    except (AttributeError, TypeError):
        pass  # exception không nhận thuộc tính mới ⇒ chịu một traceback lặp từ uvicorn
    return JSONResponse(
        {"detail": f"Lỗi máy chủ (mã tra cứu {rid})."},
        status_code=500,
        # Response này đi thẳng ra ngoài, không qua `send_wrapper` ⇒ tự gắn lại hai header của lớp trên.
        headers={"X-Request-ID": rid, "X-Content-Type-Options": "nosniff"},
    )
