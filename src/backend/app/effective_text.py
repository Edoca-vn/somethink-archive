"""
Văn bản HIỆU LỰC của một tài liệu — bản blocks thô của MinerU SAU KHI đã áp công sửa của admin
(document_block_reviews migration 031 ⊕ document_block_inserts 032), dựng sẵn thành một chuỗi và cất
ở `document_content.effective_text` (migration 065).

VÌ SAO PHẢI CÓ. app/dedup.py so `document_content.markdown` — bản MinerU nhả ra, và KHÔNG endpoint
nào ghi lại nó. Admin dọn OCR bao nhiêu thì công đó cũng nằm ở hai bảng review/insert, markdown không
đổi một byte. Nên vòng bù trừ mà nghiệp vụ trông đợi ("đề chụp xấu thoát lưới → bị coi là đề mới →
admin vào dọn OCR → so trùng lại → lộ ra bản trùng") chưa từng chạy được, ở CẢ HAI khâu: không có
lời gọi so trùng lúc ký duyệt, và kể cả thêm lời gọi thì đầu vào vẫn là bản thô cũ.

MỐC CHỐT LÀ LÚC KÝ, không phải lúc ghi review. Từ 17/09/2026 mọi đường sửa của trang duyệt
(`routes/ocr.py::put_reviews` và các bạn) tự HUỶ chữ ký đang có, nên sửa sau khi ký là phải ký lại,
và lần ký lại đó chốt văn bản mới. Lấy mốc ký làm neo là đúng nếp của cổng chặn phê duyệt
(`contribution_reward.chua_du_dieu_kien`, đọc trạng thái sign-off) và của chatbot (chunk dựng lại mỗi lần
ký): cùng một câu hỏi "bản nào là bản admin đã nhận trách nhiệm", thì phải có cùng một câu trả lời.

KHÔNG có bộ nạp riêng ở đây: `chunking.load_doc` đã nạp blocks + reviews + inserts kèm lọc non-stale
theo `blocks_hash` và đã gọi `blocks.effective_items`. Một bản sao thứ hai của phép lọc đó sẽ trôi ra
khỏi bản gốc rồi so trùng và chatbot đọc hai văn bản khác nhau của cùng một tài liệu.
"""
import logging
from typing import Optional
from uuid import UUID

import asyncpg

from . import dedup
from .chunking import load_doc
from .db import get_pool

logger = logging.getLogger("app.effective_text")


async def build(conn: asyncpg.Connection, document_id: UUID) -> Optional[str]:
    """Văn bản hiệu lực hiện hành của `document_id`, hoặc None khi chưa có kết quả OCR để dựng.

    Nối `text` của các item theo ĐÚNG THỨ TỰ ĐỌC mà `blocks.effective_items` trả về (block bị
    verdict='remove' hoặc mang nhãn rác đã bị loại ở đó). Ngăn cách bằng '\\n' — dedup chuẩn hoá
    khoảng trắng ngay sau đó nên ký tự ngăn cách không ảnh hưởng điểm số, nhưng giữ dòng thì log và
    debug bằng mắt còn đọc được."""
    row = await conn.fetchrow(
        "SELECT doc_type FROM documents WHERE id = $1", document_id
    )
    if row is None:
        return None
    has_blocks = await conn.fetchval(
        "SELECT 1 FROM document_content WHERE document_id = $1 AND blocks IS NOT NULL", document_id
    )
    if not has_blocks:
        return None

    items, _boundaries, _blocks_hash = await load_doc(conn, document_id, row["doc_type"])
    return "\n".join(it["text"] for it in items if it.get("text"))


async def refresh(conn: asyncpg.Connection, document_id: UUID) -> Optional[str]:
    """Dựng lại văn bản hiệu lực rồi ghi vào document_content. Trả chính chuỗi vừa ghi (None nếu chưa
    dựng được — khi đó KHÔNG ghi gì, để lần ký trước không bị xoá bởi một lần gọi lỡ tay)."""
    text = await build(conn, document_id)
    if text is None:
        return None
    await conn.execute(
        "UPDATE document_content SET effective_text = $2, effective_text_at = now() "
        "WHERE document_id = $1",
        document_id, text,
    )
    return text


async def refresh_and_rematch_safe(document_id: UUID) -> None:
    """Hậu-ký: chốt văn bản hiệu lực rồi so trùng lại. Dùng cho FastAPI BackgroundTasks nên KHÔNG BAO
    GIỜ raise ra ngoài.

    HAI try/except TÁCH RỜI, đúng nếp `ocr_trigger.claim_and_run`: chữ ký đã ghi vào DB rồi, một lỗi
    ở đây không được phép kéo theo thứ gì. Và tách hai khối để lỗi lúc dựng văn bản không nuốt luôn
    lượt so trùng (so trùng vẫn chạy được trên bản thô như trước đợt này)."""
    pool = get_pool()
    try:
        async with pool.acquire() as conn:
            await refresh(conn, document_id)
    except Exception:
        logger.exception(
            "effective_text.refresh document_id=%s: lỗi khi dựng văn bản hiệu lực (bỏ qua)", document_id
        )

    try:
        async with pool.acquire() as conn:
            await dedup.cluster_document(conn, document_id)
    except Exception:
        logger.exception(
            "effective_text.rematch document_id=%s: lỗi khi so trùng lại (bỏ qua)", document_id
        )
