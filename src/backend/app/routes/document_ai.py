"""
Panel "Hỏi AI" trên trang xem tài liệu /documents/{id} (migration 093). Đường RIÊNG, không đi qua /api/chat.

    GET  /api/documents/{id}/ai        khách lẫn người đăng nhập · trạng thái bản đọc + tóm tắt/câu gợi ý đã cache.
                                       KHÔNG BAO GIỜ kích hoạt đọc: vào trang (kể cả bot) không tốn đồng nào.
    POST /api/documents/{id}/ai/read   đăng nhập · panel vừa mở: tạo bản đọc nếu chưa có (lười), sinh tóm tắt nếu
                                       chưa có. Idempotent, gọi lại bao nhiêu lần cũng được.
    POST /api/documents/{id}/ai/chat   đăng nhập · một lượt hỏi, stream NDJSON (`app/document_chat.py`). Mọi phép kiểm
                                       chạy TRƯỚC khi stream, để lỗi còn ra đúng mã HTTP.
    GET  /api/documents/{id}/ai/conversation
                                       đăng nhập · cuộc gần nhất của chính mình trên tài liệu này, để panel mở lại.

Tài liệu đã xoá mềm ⇒ 404. Không lọc trạng thái duyệt, giống `GET /api/documents/{id}`: ai xem được trang thì
hỏi được. 👍/👎 của lượt tài liệu đi qua `POST /api/chat/feedback` như /chat.
"""

import uuid
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from .. import document_chat, document_reader, document_study
from ..auth import get_current_user, get_optional_user
from ..db import get_pool
from ..ratelimit import enforce

router = APIRouter()

_DOC_SQL = """
SELECT d.id, d.doc_type, d.file_name, d.description, d.image_path, c.name AS course_name
FROM documents d LEFT JOIN courses c ON c.id = d.course_id
WHERE d.id = $1 AND d.deleted_at IS NULL
"""


async def _doc(conn, document_id: uuid.UUID):
    doc = await conn.fetchrow(_DOC_SQL, document_id)
    if doc is None:
        raise HTTPException(404, "Không tìm thấy tài liệu")
    return doc


@router.get("/documents/{document_id}/ai")
async def get_document_ai(document_id: uuid.UUID, user: Optional[dict] = Depends(get_optional_user)):
    async with get_pool().acquire() as conn:
        doc = await _doc(conn, document_id)
        return {
            "read": await document_reader.read_state(conn, doc),
            "study": await document_study.study_state(conn, document_id),
        }


@router.post("/documents/{document_id}/ai/read")
async def request_document_read(document_id: uuid.UUID, background: BackgroundTasks,
                                user: dict = Depends(get_current_user)):
    user_id = uuid.UUID(user["sub"])
    async with get_pool().acquire() as conn:
        doc = await _doc(conn, document_id)
        read, run = await document_reader.request_read(conn, doc, user_id)
        study = await document_study.study_state(conn, document_id)
    if run:
        # Đọc xong `process_safe` tự sinh tóm tắt.
        background.add_task(document_reader.process_safe, document_id)
    elif read["status"] == "ready" and document_study.needs_study(study):
        background.add_task(document_study.ensure_study_safe, document_id, user_id)
    return {"read": read, "study": study}


class DocumentChatBody(BaseModel):
    query: str
    # None ⇒ cuộc mới (nút ✎ trên panel). Hội thoại của người khác, của tài liệu khác, của /chat hay đã xoá ⇒ 404.
    conversation_id: Optional[str] = None


@router.post("/documents/{document_id}/ai/chat")
async def document_ai_chat(document_id: uuid.UUID, body: DocumentChatBody, user: dict = Depends(get_current_user)):
    q = document_chat.clean_query(body.query)
    async with get_pool().acquire() as conn:
        doc = dict(await _doc(conn, document_id))
    turn = await document_chat.prepare_turn(doc, user, q, body.conversation_id)
    return StreamingResponse(document_chat.stream_turn(turn), media_type="application/x-ndjson")


@router.get("/documents/{document_id}/ai/conversation")
async def get_document_ai_conversation(document_id: uuid.UUID, user: dict = Depends(get_current_user)):
    # Cùng xô với các đường đọc hội thoại của /chat.
    enforce(f"chatconv:{user['sub']}", 300, 3600)
    async with get_pool().acquire() as conn:
        await _doc(conn, document_id)
        return await document_chat.load_conversation(conn, uuid.UUID(user["sub"]), document_id)
