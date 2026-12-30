"""Cấu hình log của webapp — gọi MỘT lần từ `app/main.py`, thay cho `logging.basicConfig` cũ.

Hai đích ghi, cùng một định dạng:
  · stderr — `docker compose logs backend` đọc ở đây, nhưng chỉ giữ từ lần tạo lại container gần nhất;
  · file xoay vòng `LOG_DIR/app.log` — sống qua deploy nhờ volume `./src/backend/data/logs`. Đây là lý do
    file này tồn tại: trước đợt này mỗi lần deploy là mất sạch bằng chứng của lỗi vừa xảy ra.

Mỗi dòng mang `rid=` — mã request do `app/middleware.py` cấp. Lỗi 500 trả mã này cho người dùng
("mã tra cứu …"), nên một ảnh chụp màn hình là đủ để `grep` ra mọi dòng của đúng request đó.

| Env              | Mặc định        | Ý nghĩa                                                         |
|------------------|-----------------|-----------------------------------------------------------------|
| LOG_LEVEL        | INFO            | logger `app.*`                                                  |
| LOG_LEVEL_LIBS   | WARNING         | mọi logger khác (httpx, google_genai, asyncpg…) qua logger gốc  |
| LOG_DIR          | <backend>/data/logs | rỗng = không ghi file (test)                                |
| LOG_FILE_MAX_MB  | 10              | cỡ một file trước khi xoay                                      |
| LOG_FILE_BACKUPS | 10              | số file cũ giữ lại ⇒ tối đa ~110MB                              |
"""

import logging
import os
import sys
from contextvars import ContextVar
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .config import BACKEND_DIR

# Mã request của lượt đang chạy. `app/middleware.py` đặt, filter dưới đây đọc. Ngoài request (scheduler,
# lifespan) thì là "-".
request_id_var: ContextVar[str] = ContextVar("request_id", default="-")

# Exception handler gắn cờ này lên exception nó đã ghi kèm traceback. uvicorn sẽ ghi lại đúng exception
# đó lần nữa (ServerErrorMiddleware re-raise sau khi gửi response), mà bản của uvicorn KHÔNG có rid ⇒
# bỏ bản đó đi, giữ một traceback duy nhất có rid.
LOGGED_MARK = "_logged_with_request_id"

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s rid=%(request_id)s | %(message)s"

# Đánh dấu handler do file này gắn, để gọi lại `setup_logging()` chỉ thay đúng chúng — không gỡ handler
# của người khác (pytest gắn handler bắt log vào logger gốc trong lúc chạy test).
_OWNED = "_somethink_handler"


class _RequestIdFilter(logging.Filter):
    """Gắn `record.request_id` cho MỌI bản ghi. Đặt trên handler chứ không trên logger: filter của logger
    không chạy với bản ghi lan lên từ logger con."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


class _DropLoggedExceptions(logging.Filter):
    """Gắn trên logger `uvicorn.error`: bỏ dòng "Exception in ASGI application" khi exception handler đã
    ghi exception đó. Lỗi xảy ra SAU khi đã gửi header thì handler không chạy, cờ không có, và dòng của
    uvicorn vẫn được giữ — lúc đó nó là bản ghi duy nhất."""

    def filter(self, record: logging.LogRecord) -> bool:
        exc = record.exc_info[1] if record.exc_info else None
        return not getattr(exc, LOGGED_MARK, False)


class _StderrHandler(logging.StreamHandler):
    """Đọc `sys.stderr` lúc GHI chứ không giữ object lúc tạo (cùng cách `logging.lastResort` làm). pytest
    thay `sys.stderr` theo từng test rồi đóng bản cũ; giữ bản cũ thì mọi dòng log sau đó in ra
    "--- Logging error --- ValueError: I/O operation on closed file"."""

    def __init__(self) -> None:
        logging.Handler.__init__(self)

    @property
    def stream(self):
        return sys.stderr


def _level(name: str, default: str) -> int:
    value = (os.getenv(name) or default).strip().upper()
    level = logging.getLevelName(value)
    return level if isinstance(level, int) else logging.getLevelName(default)


def setup_logging() -> None:
    root = logging.getLogger()
    for h in [h for h in root.handlers if getattr(h, _OWNED, False)]:
        root.removeHandler(h)
        h.close()

    formatter = logging.Formatter(LOG_FORMAT)
    rid_filter = _RequestIdFilter()

    def own(handler: logging.Handler) -> None:
        handler.setFormatter(formatter)
        handler.addFilter(rid_filter)
        setattr(handler, _OWNED, True)
        root.addHandler(handler)

    own(_StderrHandler())

    file_error = None
    log_dir = os.getenv("LOG_DIR", str(BACKEND_DIR / "data" / "logs")).strip()
    if log_dir:
        try:
            Path(log_dir).mkdir(parents=True, exist_ok=True)
            own(RotatingFileHandler(
                Path(log_dir) / "app.log",
                maxBytes=int(os.getenv("LOG_FILE_MAX_MB", "10")) * 1024 * 1024,
                backupCount=int(os.getenv("LOG_FILE_BACKUPS", "10")),
                encoding="utf-8",
            ))
        except OSError as e:
            # Không ghi được file (thường do thư mục mount chưa chown cho uid 10001) thì vẫn khởi động,
            # chỉ còn stderr. Báo ra log để không ai tưởng file đang được ghi.
            file_error = e

    root.setLevel(_level("LOG_LEVEL_LIBS", "WARNING"))
    logging.getLogger("app").setLevel(_level("LOG_LEVEL", "INFO"))

    # uvicorn tự cấu hình log TRƯỚC khi import app (handler riêng, không lan lên gốc). Gỡ handler của nó
    # để dòng khởi động và traceback của uvicorn cũng vào file, cùng định dạng có rid.
    uvicorn = logging.getLogger("uvicorn")
    uvicorn.handlers.clear()
    uvicorn.propagate = True
    uvicorn_error = logging.getLogger("uvicorn.error")
    if not any(isinstance(f, _DropLoggedExceptions) for f in uvicorn_error.filters):
        uvicorn_error.addFilter(_DropLoggedExceptions())
    # Access log của uvicorn TẮT: `app/middleware.py` ghi dòng thay thế có rid, độ trễ và người dùng.
    # Không handler + không lan ⇒ `hasHandlers()` sai ⇒ uvicorn bỏ qua luôn bước định dạng dòng.
    access = logging.getLogger("uvicorn.access")
    access.handlers.clear()
    access.propagate = False

    if file_error is not None:
        logging.getLogger("app.logging").warning(
            "logging.file_disabled dir=%s: %s — chỉ còn log ra stderr", log_dir, file_error
        )
