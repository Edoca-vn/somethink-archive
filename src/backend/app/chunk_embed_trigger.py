"""
Kích hoạt chunk + embed NGAY TRONG tiến trình backend, ngay sau khi admin sign-off — thay cho việc gõ
tay `python -m scripts.chunk_documents` rồi `python -m scripts.embed_chunks`. claim_and_process() là
điểm chạy chunk+embed DUY NHẤT cho mọi đường: sign-off tức thời (routes/ocr.py::signoff), nút "Chunk +
Embed ngay" (routes/ocr.py::enqueue_chunk_embed), sửa metadata đề thi (routes/admin.py) và quét dọn-sót
(app/chunk_embed_scheduler.py) — nhờ vậy race giữa các đường gọi chỉ cần chặn đúng 1 chỗ.

CHUNK LẠI TÀI LIỆU ĐÃ EMBED (chốt 17/09/2026). Claim chỉ nhận 'pending'/'failed', nên đường nào muốn
chunk lại một tài liệu đang 'done' phải gọi `request_rechunk` trước khi bắn trigger. Hàm đó ghi
`documents.embed_requested_at` (migration 071) và KHÔNG đè lên lượt đang chạy: lượt đó, chạy xong, thấy
có yêu cầu mới hơn mốc claim của mình thì tự chạy thêm (tối đa MAX_PASSES lượt liền), vì nội dung có thể
đã đổi sau lúc nó đọc. Hết lượt mà vẫn còn yêu cầu thì để 'pending' cho quét dọn-sót.
"""
import logging
from datetime import datetime, timedelta
from typing import Optional
from uuid import UUID

from .chunking import CHUNK_DOC_TYPES, StaleBlocksError, chunk_document
from .embed_worker import embed_pending
from .db import get_pool

logger = logging.getLogger("app.chunk_embed")

# Ngưỡng "processing kẹt bao lâu thì coi là bị bỏ rơi" (backend chết giữa chừng, vd đang embed 1 cuốn
# sách dày nhiều lô Gemini) — dùng CHUNG cho cả điều kiện claim ở đây LẪN chu kỳ sweep của
# app/chunk_embed_scheduler.py, để 2 con số không thể lệch nhau.
STALE_CLAIM_AFTER = timedelta(minutes=45)

# Số lượt chạy liền tối đa trong MỘT lần gọi claim_and_process. Mỗi lượt thêm là một lần embed cả tài
# liệu, nên có trần: admin bấm xác nhận liên tục cũng chỉ tốn tối đa chừng này lượt, phần còn lại quét
# dọn-sót nhận sau.
MAX_PASSES = 3

_CLAIM_SQL = """
UPDATE documents d SET embed_status = 'processing', embed_claimed_at = now()
FROM document_content dc
WHERE d.id = $1
  AND dc.document_id = d.id
  AND d.deleted_at IS NULL
  AND d.doc_type = ANY($2::text[])
  AND dc.reviewed_at IS NOT NULL
  AND dc.reviewed_blocks_hash = md5(dc.blocks::text)
  AND (
        d.embed_status IN ('pending', 'failed')
        OR (d.embed_status = 'processing' AND d.embed_claimed_at < now() - $3::interval)
      )
RETURNING d.embed_claimed_at
"""


async def request_rechunk(conn, document_id: UUID) -> Optional[str]:
    """
    Xếp tài liệu vào hàng chunk + embed lại. Trả embed_status sau khi ghi (None nếu không có tài liệu).

    Không tự bắn task: người gọi thêm `trigger_process_safe` vào BackgroundTasks, sau khi transaction của
    mình đã commit. Gọi được trong transaction của người gọi (signoff ghi chữ ký và yêu cầu cùng lúc).

    - Lượt đang chạy còn tươi (claim < STALE_CLAIM_AFTER) → giữ 'processing', chỉ ghi mốc yêu cầu; lượt
      đó tự chạy thêm khi xong (xem claim_and_process).
    - Mọi trạng thái khác → 'pending'. Tài liệu chưa ký hoặc chữ ký đã cũ thì claim tự bỏ qua; lần xác
      nhận sau sẽ chunk.

    `clock_timestamp()` chứ không `now()`: trong transaction dài, `now()` là lúc transaction bắt đầu và có
    thể sớm hơn mốc claim của lượt đang chạy ⇒ lượt đó tưởng không có yêu cầu mới.
    """
    return await conn.fetchval(
        """
        UPDATE documents
           SET embed_requested_at = clock_timestamp(),
               embed_status = CASE
                   WHEN embed_status = 'processing' AND embed_claimed_at >= now() - $2::interval
                   THEN 'processing'
                   ELSE 'pending'
               END
         WHERE id = $1
        RETURNING embed_status
        """,
        document_id, STALE_CLAIM_AFTER,
    )


async def _mark_failed(document_id: UUID) -> None:
    pool = get_pool()
    async with pool.acquire() as conn:
        await conn.execute("UPDATE documents SET embed_status = 'failed' WHERE id = $1", document_id)


async def _log_embeds_today(conn) -> None:
    """Log tổng chunk/token đã embed hôm nay (giờ VN) — chỉ quan sát, KHÔNG chặn gì (không có trần chi
    tiêu Gemini cho embed, xem quyết định trong plan)."""
    row = await conn.fetchrow(
        """
        SELECT count(*)::bigint AS n_chunks, coalesce(sum(token_count), 0)::bigint AS n_tokens
        FROM document_chunks
        WHERE embedded_at >= date_trunc('day', now() AT TIME ZONE 'Asia/Ho_Chi_Minh')
                             AT TIME ZONE 'Asia/Ho_Chi_Minh'
        """
    )
    logger.info("chunk_embed.embeds_today chunks=%d tokens=%d", row["n_chunks"], row["n_tokens"])


async def _claim(document_id: UUID) -> Optional[datetime]:
    """Claim atomic, re-check cổng sign-off ngay trong câu UPDATE. Trả mốc claim, None nếu không trúng."""
    pool = get_pool()
    async with pool.acquire() as conn:
        return await conn.fetchval(_CLAIM_SQL, document_id, CHUNK_DOC_TYPES, STALE_CLAIM_AFTER)


async def _requeue_if_requested_since(document_id: UUID, claimed_at: datetime) -> bool:
    """Có yêu cầu chunk lại MỚI HƠN mốc claim của lượt vừa chạy → trả về 'pending' để claim lại.

    Bỏ qua nếu một lượt khác đang giữ 'processing' (vd quét dọn-sót đã nhận lại vì lượt này chạy quá
    STALE_CLAIM_AFTER): lượt đó đọc nội dung sau yêu cầu rồi."""
    pool = get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            UPDATE documents SET embed_status = 'pending'
            WHERE id = $1 AND embed_requested_at > $2 AND embed_status <> 'processing'
            RETURNING id
            """,
            document_id, claimed_at,
        )
    return row is not None


async def _run_once(document_id: UUID, claimed_at: datetime) -> None:
    """Một lượt chunk rồi embed cho tài liệu vừa claim. Không raise: lỗi → 'failed', bản OCR đổi giữa
    chừng → trả về 'pending'."""
    pool = get_pool()
    try:
        async with pool.acquire() as conn:
            outcome = await chunk_document(conn, document_id)
    except StaleBlocksError:
        # Nhánh bình thường của race với OCR lại: chữ ký đã mất theo bản OCR cũ, đánh 'failed' là báo
        # lỗi giả trên badge. Chỉ nhả claim của CHÍNH lượt này (save_content thường đã nhả sẵn).
        logger.info(
            "chunk_embed.claim_and_process document_id=%s: bản OCR đổi trong lúc chunk — bỏ ghi, về pending",
            document_id,
        )
        async with pool.acquire() as conn:
            await conn.execute(
                "UPDATE documents SET embed_status = 'pending', embed_claimed_at = NULL "
                "WHERE id = $1 AND embed_status = 'processing' AND embed_claimed_at = $2",
                document_id, claimed_at,
            )
        return
    except Exception:
        logger.exception(
            "chunk_embed.claim_and_process document_id=%s: lỗi ở bước chunk — đánh dấu failed",
            document_id,
        )
        await _mark_failed(document_id)
        return
    logger.info(
        "chunk_embed.claim_and_process document_id=%s: chunk xong (%d chunk, %d cụm bỏ, %d ranh giới mồ côi)",
        document_id, len(outcome.chunks), len(outcome.dropped_groups), outcome.orphan_boundaries,
    )

    try:
        summary = await embed_pending(pool, doc_id=document_id)
    except Exception:
        logger.exception(
            "chunk_embed.claim_and_process document_id=%s: lỗi ở bước embed — đánh dấu failed",
            document_id,
        )
        await _mark_failed(document_id)
        return
    logger.info(
        "chunk_embed.claim_and_process document_id=%s: embed %d/%d chunk (docs_failed=%d)",
        document_id, summary.embedded, summary.total, summary.docs_failed,
    )

    # Ngoài try/except chính — cùng lý do ocr_trigger.py: lỗi ở log quan sát không được đè kết quả vừa ghi.
    try:
        async with pool.acquire() as conn:
            await _log_embeds_today(conn)
    except Exception:
        logger.exception(
            "chunk_embed.claim_and_process document_id=%s: lỗi khi log embed/ngày (bỏ qua)", document_id
        )


async def claim_and_process(document_id: UUID) -> None:
    """
    Nhận chunk+embed 1 tài liệu nếu đã qua cổng sign-off (còn tươi) VÀ chưa ai xử lý (claim atomic
    pending/failed/processing-kẹt-quá-hạn -> processing). Điều kiện sign-off được re-check NGAY TRONG
    câu UPDATE — hàm này phải an toàn khi gọi từ quét dọn-sót (không có ngữ cảnh gì về trạng thái hiện
    tại của tài liệu), không chỉ ngay sau signoff.

    Không trúng claim (đã có người xử lý, chưa qua cổng sign-off, hoặc hash đã cũ) -> no-op, KHÔNG lỗi
    — nhánh bình thường của race, không phải sự cố.

    Chạy xong một lượt mà có `request_rechunk` mới hơn mốc claim → claim lại và chạy thêm, tối đa
    MAX_PASSES lượt (xem docstring đầu module). Lượt thêm vẫn đi qua cổng sign-off như lượt đầu.
    """
    for n_pass in range(1, MAX_PASSES + 1):
        claimed_at = await _claim(document_id)
        if claimed_at is None:
            if n_pass == 1:
                logger.debug(
                    "chunk_embed.claim_and_process document_id=%s: đã có người xử lý/chưa qua cổng — bỏ qua",
                    document_id,
                )
            return

        await _run_once(document_id, claimed_at)

        if not await _requeue_if_requested_since(document_id, claimed_at):
            return
        if n_pass == MAX_PASSES:
            logger.info(
                "chunk_embed.claim_and_process document_id=%s: vẫn còn yêu cầu sau %d lượt — để pending cho quét dọn-sót",
                document_id, MAX_PASSES,
            )
            return
        logger.info(
            "chunk_embed.claim_and_process document_id=%s: có yêu cầu chunk lại trong lúc chạy — chạy thêm lượt %d",
            document_id, n_pass + 1,
        )


async def trigger_process_safe(document_id: UUID) -> None:
    """Wrapper an toàn cho FastAPI BackgroundTasks: KHÔNG BAO GIỜ raise ra ngoài, cùng pattern
    ocr_trigger.trigger_ocr_safe."""
    try:
        await claim_and_process(document_id)
    except Exception:
        logger.exception(
            "chunk_embed.trigger_process_safe document_id=%s: lỗi ngoài dự kiến (đã bị nuốt)", document_id
        )
