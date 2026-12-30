"""
Quét dọn-sót cho chunk+embed — 1 vòng lặp asyncio khởi động cùng vòng đời backend (app/main.py::lifespan).
Bắt các tài liệu đã sign-off (hash còn tươi) mà embed_status vẫn 'pending'/'failed', hoặc 'processing'
đã kẹt quá STALE_CLAIM_AFTER (task nền chết giữa chừng — vd backend restart lúc đang embed 1 cuốn sách
dày nhiều lô Gemini).

KHÔNG có vòng batch cuối ngày như app/ocr_scheduler.py: OCR tách book/slides ra batch cuối ngày để né
giành slot ưu tiên cao (giới hạn thật) của MinerU; ở đây không có trần chi tiêu/quota cần né (quyết định
đã chốt), nên mọi loại tài liệu đều cascade ngay, chỉ cần 1 lớp bắt-sót.

Gọi app.chunk_embed_trigger.claim_and_process() — không tự chạy chunk/embed trực tiếp ở đây.
"""
import asyncio
import logging

from . import chunk_embed_trigger
from .chunking import CHUNK_DOC_TYPES
from .db import get_pool

logger = logging.getLogger("app.chunk_embed.scheduler")


async def _fetch_candidates(conn) -> list:
    """Tài liệu đủ điều kiện chunk+embed: đã sign-off + hash tươi + loại thuộc CHUNK_DOC_TYPES, VÀ
    (embed_status pending/failed HOẶC 'processing' quá STALE_CLAIM_AFTER)."""
    return await conn.fetch(
        """
        SELECT d.id
        FROM documents d
        JOIN document_content dc ON dc.document_id = d.id
        WHERE d.deleted_at IS NULL
          AND d.doc_type = ANY($1::text[])
          AND dc.reviewed_at IS NOT NULL
          AND dc.reviewed_blocks_hash = md5(dc.blocks::text)
          AND (
                d.embed_status IN ('pending', 'failed')
                OR (d.embed_status = 'processing' AND d.embed_claimed_at < now() - $2::interval)
              )
        ORDER BY dc.reviewed_at
        """,
        CHUNK_DOC_TYPES,
        chunk_embed_trigger.STALE_CLAIM_AFTER,
    )


async def sweep_pending() -> None:
    pool = get_pool()
    async with pool.acquire() as conn:
        rows = await _fetch_candidates(conn)
    if not rows:
        return
    logger.info("chunk_embed.sweep_pending: %d tài liệu", len(rows))
    for row in rows:
        await chunk_embed_trigger.claim_and_process(row["id"])


async def run_backstop_loop() -> None:
    while True:
        await asyncio.sleep(chunk_embed_trigger.STALE_CLAIM_AFTER.total_seconds())
        try:
            await sweep_pending()
        except Exception:
            logger.exception("chunk_embed.run_backstop_loop: lỗi 1 vòng quét (tiếp tục vòng sau)")


def start() -> list[asyncio.Task]:
    return [asyncio.create_task(run_backstop_loop(), name="chunk-embed-backstop-loop")]


async def stop(tasks: list[asyncio.Task]) -> None:
    """Huỷ + CHỜ task nền dừng hẳn — thiếu bước chờ này, event loop tắt trong lúc task còn dở dang có
    thể phát cảnh báo 'Task was destroyed but it is pending' (cùng lý do ocr_scheduler.py::stop)."""
    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
