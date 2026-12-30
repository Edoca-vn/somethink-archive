"""
API đính kèm PDF trong chat Trợ giảng (Plan B). Luật dữ liệu và các trần ở `app/chat_attachments.py`.

🚨 KHAI QUYỀN Ở TỪNG ENDPOINT, như cảnh báo đầu `routes/chat.py`: router không có dependency chung, nên endpoint
nào quên `Depends(get_current_user)` là mở cho cả khách. Mọi đường ở đây chỉ dành cho CHỦ file:
  · POST   /chat/attachments                   — lưu file (chưa có hội thoại thì tạo), 202 rồi xử lý nền
                                                 (`app/attachment_pipeline.py`); trùng file thì 200, không xử lý lại.
  · GET    /chat/attachments?conversation_id=  — file chưa xoá của một hội thoại, cũ trước (giao diện poll).
  · GET    /chat/attachments/{id}              — chi tiết + `stats`.
  · GET    /chat/attachments/{id}/file         — tải `original.pdf`.
  · DELETE /chat/attachments/{id}              — xoá MỀM.
Không phải của mình / đã xoá / nằm trong hội thoại đã xoá / id rác ⇒ cùng một câu 404, giống hội thoại.

Lỗi trả `detail = {"code", "message"}` (bảng mã ở `chat_attachments.AttachError`), giao diện xử lý theo `code`.
Riêng 401 của `get_current_user` và 429 của `ratelimit.enforce` vẫn là `detail` dạng chuỗi như mọi route khác.

Upload KHÔNG chặn sớm theo `Content-Length`: FastAPI đọc xong body multipart rồi mới gọi handler, nên chặn ở đây
chẳng sớm hơn gì. Chặn sớm thật là Caddy (`request_body max_size 25MB`, chỉ prod).
"""

import logging
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse

from .. import attachment_pipeline, chat_attachments
from ..auth import get_current_user
from ..db import get_pool
from ..ratelimit import enforce

logger = logging.getLogger("app.routes.chat_attachments")

router = APIRouter(prefix="/chat/attachments")

# Xô RAM, mất khi restart (chấp nhận). Upload tính cả lượt hỏng để gửi rác liên tục cũng không đốt CPU mở PDF mãi,
# giống `demo-ocr-try`. Trần thật về số file là trần ngày, đếm từ DB ở `chat_attachments`.
UPLOADS_PER_HOUR = 60
CALLS_PER_HOUR = 600


def _http(e: chat_attachments.AttachError) -> HTTPException:
    return HTTPException(e.status, detail={"code": e.code, "message": e.message})


def _not_found(message: str = "Không tìm thấy file.") -> HTTPException:
    return HTTPException(404, detail={"code": "not_found", "message": message})


@router.post("", status_code=202)
async def upload_attachment(
    response: Response,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    conversation_id: Optional[str] = Form(None),
    user: dict = Depends(get_current_user),
):
    """Lưu một PDF → `{conversation_id, attachment, duplicate}`. Không gửi `conversation_id` thì tạo hội thoại mới
    tên = tên file. Response trả ngay với `uploaded`; giao diện poll tới `ready` hoặc `failed`."""
    enforce(f"chatattach-up:{user['sub']}", UPLOADS_PER_HOUR, 3600)
    data = await file.read(chat_attachments.max_bytes() + 1)
    try:
        # Kiểm file TRƯỚC khi lấy connection: file hỏng không giữ chỗ trong pool trong lúc mở PDF.
        page_count = await chat_attachments.validate_pdf(data)
        async with get_pool().acquire() as conn:
            dong, trung = await chat_attachments.create(
                conn, user["sub"], conversation_id or None,
                chat_attachments.clean_file_name(file.filename), data, page_count,
            )
    except chat_attachments.AttachError as e:
        raise _http(e)
    if trung:
        response.status_code = 200
    else:
        background_tasks.add_task(attachment_pipeline.process_safe, dong["id"])
    return {"conversation_id": dong["conversation_id"], "attachment": dong, "duplicate": trung}


@router.get("")
async def list_attachments(conversation_id: str, user: dict = Depends(get_current_user)):
    enforce(f"chatattach:{user['sub']}", CALLS_PER_HOUR, 3600)
    async with get_pool().acquire() as conn:
        ds = await chat_attachments.list_for_conversation(conn, user["sub"], conversation_id)
    if ds is None:
        raise _not_found("Không tìm thấy hội thoại.")
    return {"attachments": ds}


@router.get("/{attachment_id}")
async def get_attachment(attachment_id: str, user: dict = Depends(get_current_user)):
    enforce(f"chatattach:{user['sub']}", CALLS_PER_HOUR, 3600)
    async with get_pool().acquire() as conn:
        dong = await chat_attachments.get_owned(conn, user["sub"], attachment_id)
    if dong is None:
        raise _not_found()
    return {"attachment": dong}


@router.get("/{attachment_id}/file")
async def download_attachment(attachment_id: str, user: dict = Depends(get_current_user)):
    enforce(f"chatattach:{user['sub']}", CALLS_PER_HOUR, 3600)
    async with get_pool().acquire() as conn:
        tim = await chat_attachments.original_path(conn, user["sub"], attachment_id)
    if tim is None:
        raise _not_found()
    path, ten = tim
    if not path.is_file():
        # `create` ghi file trước khi commit, nên dòng còn mà file mất là sự cố phía máy chủ, không phải lỗi người dùng.
        logger.error("chat_attach.file_missing: %s", path)
        raise _not_found()
    return FileResponse(
        path, media_type="application/pdf", filename=ten, content_disposition_type="inline",
        headers={"Cache-Control": "private"},
    )


@router.delete("/{attachment_id}")
async def delete_attachment(attachment_id: str, user: dict = Depends(get_current_user)):
    """Xoá MỀM. Không trả lại lượt trong ngày hay dung lượng, xem docstring đầu `app/chat_attachments.py`."""
    enforce(f"chatattach:{user['sub']}", CALLS_PER_HOUR, 3600)
    async with get_pool().acquire() as conn:
        if not await chat_attachments.soft_delete(conn, user["sub"], attachment_id):
            raise _not_found()
    return {"ok": True}
