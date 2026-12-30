from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from . import attachment_pipeline, chunk_embed_scheduler, document_reader, ocr_scheduler
from .chat_attachments import warn_if_storage_not_writable
from .config import CORS_ORIGINS, JWT_SECRET, UPLOADS_DIR
from .db import init_pool, close_pool
from .logging_setup import setup_logging
from .middleware import RequestContextMiddleware, internal_error_handler
from .routes import auth, catalog, contributions, documents, admin, ocr, chat, chat_attachments, demo, document_ai

# Logger gốc ở WARNING (chặn ồn từ thư viện), `app.*` ở INFO, ghi ra stderr + file xoay vòng có `rid=`.
# Chỉnh bằng env, xem docstring app/logging_setup.py.
setup_logging()

# Giá trị JWT_SECRET không an toàn → từ chối khởi động (tránh deploy với secret mặc định/giả mạo token).
_INSECURE_JWT_SECRETS = {"", "change-me-in-production"}


@asynccontextmanager
async def lifespan(_: FastAPI):
    if JWT_SECRET in _INSECURE_JWT_SECRETS:
        raise RuntimeError(
            "JWT_SECRET chưa được đặt hoặc còn là giá trị mặc định. "
            "Đặt JWT_SECRET trong .env bằng một chuỗi bí mật ngẫu nhiên trước khi chạy."
        )
    warn_if_storage_not_writable()
    await init_pool()
    ocr_tasks = ocr_scheduler.start()
    chunk_embed_tasks = chunk_embed_scheduler.start()
    attachment_tasks = attachment_pipeline.start()
    document_read_tasks = document_reader.start()
    yield
    await document_reader.stop(document_read_tasks)
    await attachment_pipeline.stop(attachment_tasks)
    await chunk_embed_scheduler.stop(chunk_embed_tasks)
    await ocr_scheduler.stop(ocr_tasks)
    await close_pool()


app = FastAPI(title="Some think API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Thêm SAU CORSMiddleware ⇒ nằm ngoài cùng (middleware thêm sau cùng là lớp ngoài cùng), để access log
# đo trọn request và mọi response — kể cả response CORS tự trả cho preflight — đều mang X-Request-ID.
# Nó cũng thay `_file_safety` cũ: nosniff + ép tải tệp không-xem-được ở /files/.
app.add_middleware(RequestContextMiddleware)
app.add_exception_handler(Exception, internal_error_handler)

app.include_router(auth.router)
app.include_router(catalog.router,       prefix="/api")
app.include_router(documents.router,     prefix="/api")
app.include_router(contributions.router, prefix="/api")
app.include_router(admin.router,         prefix="/api")
app.include_router(ocr.router,           prefix="/api")
app.include_router(chat.router,          prefix="/api")
app.include_router(chat_attachments.router, prefix="/api")
app.include_router(demo.router,          prefix="/api")
app.include_router(document_ai.router,   prefix="/api")

app.mount("/files", StaticFiles(directory=UPLOADS_DIR), name="files")


@app.get("/health")
async def health():
    return {"status": "ok"}
