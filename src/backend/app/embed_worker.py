"""
Embed worker (pha 2) — điền `document_chunks.embedding` bằng gemini-embedding-001.

Logic dùng chung cho CẢ scripts/embed_chunks.py (CLI đa tài liệu: dry-run, batch, báo cáo) LẪN
app/chunk_embed_trigger.py (đơn tài liệu, tự động ngay sau chunk) — chuyển từ scripts/embed_chunks.py
sang đây cùng lý do app/chunking.py: scripts/ import TỪ app/, không bao giờ ngược lại.

Hàng đợi = chunk `WHERE embedding IS NULL` (do pha chunk sinh ra với embedding để NULL). Gọi Gemini
theo LÔ (batch, gom xuyên doc trừ khi lọc theo 1 doc_id) → ghi vector `vector(768)` + `token_count` +
`embedded_at`. Sau mỗi lần chạy roll-up `documents.embed_status` theo trạng thái DB (mọi chunk có
vector → 'done'; còn NULL → 'failed').

Vì sao tách khỏi pha chunk (docs/RAG.md, migration 030 "chunk truoc, embed sau"): chunk tất định + miễn
phí + soi được; embed tốn tiền API + không hoàn tác. Re-chunk 1 doc → chunk mới sinh embedding NULL →
lần chạy sau tự nhặt lại = cơ chế RE-EMBED.

Idempotent + resume: chunk đã có vector bị loại khỏi hàng đợi; chạy lại chỉ làm phần còn thiếu/lỗi.
Ghi vector bằng text literal '[…]' + cast $n::vector (không cần package pgvector của python).

Nhận POOL (không phải 1 connection giữ xuyên suốt): pool này san sẻ với request HTTP đang chạy khi gọi
từ app/chunk_embed_trigger.py, khác connection riêng của CLI cũ — acquire/release NGẮN quanh từng thao
tác DB, không giữ connection xuyên network call Gemini hay khoảng `sleep` giữa các lô.
"""

import asyncio
import logging
from typing import Callable, NamedTuple, Optional
from uuid import UUID

import asyncpg

from . import ai_usage, llm_pool
from .embedding import EMBED_MODEL, embed_documents, vec_literal

logger = logging.getLogger("app.embed_worker")

# Chờ trước lần chạy thang thứ hai của một lô. Thang của `llm_pool` (bên trong `embed_documents`) đã
# chờ 2s và thử lại; embed nền không có ai đứng chờ nên được thêm đúng một nấc dài hơn.
EMBED_RETRY_WAIT_S = 5.0


async def _embed_with_retry(texts: list[str]):
    """embed_documents, chạy lại MỘT lần sau 5s nếu Google lỗi tạm thời (OVERLOAD / SERVER_ERROR).

    RATE_LIMIT không chờ: quota hồi theo phút, 5s không chữa được. Lỗi khác → propagate. Tối đa 8
    lời gọi Gemini mỗi lô (2 lần thang × 4 lượt); 503 liên tục với 1 key là 4 lượt, chờ 2 + 5 + 2s.
    Trả list[EmbedResult] hoặc None nếu thiếu GEMINI_API_KEY."""
    try:
        return await embed_documents(texts)
    except llm_pool.LlmFailure as e:
        if e.kind not in (llm_pool.OVERLOAD, llm_pool.SERVER_ERROR):
            raise
        logger.warning("embed_worker.thu_lai_lo loai=%s cho_s=%g", e.kind, EMBED_RETRY_WAIT_S)
    await asyncio.sleep(EMBED_RETRY_WAIT_S)
    return await embed_documents(texts)


async def _rollup_embed_status(pool: asyncpg.Pool, seen: list) -> tuple[int, int]:
    """Cập nhật documents.embed_status cho các doc đã đụng tới, suy TỪ trạng thái DB (idempotent, độc
    lập ranh giới lô). Trả (số doc done, số doc failed)."""
    if not seen:
        return 0, 0
    async with pool.acquire() as conn:
        done = await conn.execute(
            """
            UPDATE documents d SET embed_status = 'done'
            WHERE d.id = ANY($1::uuid[])
              AND NOT EXISTS (SELECT 1 FROM document_chunks c
                              WHERE c.document_id = d.id AND c.embedding IS NULL)
            """,
            seen,
        )
        failed = await conn.execute(
            """
            UPDATE documents d SET embed_status = 'failed'
            WHERE d.id = ANY($1::uuid[])
              AND EXISTS (SELECT 1 FROM document_chunks c
                          WHERE c.document_id = d.id AND c.embedding IS NULL)
            """,
            seen,
        )
    # asyncpg trả chuỗi "UPDATE <n>" → tách số cuối.
    return int(done.split()[-1]), int(failed.split()[-1])


class EmbedSummary(NamedTuple):
    total: int
    embedded: int
    errors: int
    truncated: list[tuple[str, str]]   # (chunk_id, doc_id)
    failed: list[tuple[str, str, str]]  # (chunk_id, doc_id, lý do)
    docs_done: int
    docs_failed: int


async def embed_pending(
    pool: asyncpg.Pool,
    *,
    doc_id: Optional[UUID] = None,
    batch: int = 32,
    limit: Optional[int] = None,
    sleep: float = 0.2,
    on_progress: Callable[[str], None] = lambda _msg: None,
) -> EmbedSummary:
    """Nhặt hàng đợi (embedding IS NULL, lọc theo doc_id nếu có), gọi Gemini theo lô, ghi vector, rồi
    rollup embed_status. on_progress: hook tuỳ chọn cho log real-time mỗi lô (CLI truyền `log`; trigger
    bỏ mặc định — chỉ cần EmbedSummary sau khi xong, không cần streaming per-batch)."""
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT id, document_id, content
            FROM document_chunks
            WHERE embedding IS NULL
              AND ($1::uuid IS NULL OR document_id = $1)
            ORDER BY document_id, chunk_index
            """,
            doc_id,
        )
    if limit is not None:
        rows = rows[:limit]

    seen = list({r["document_id"] for r in rows})
    if doc_id is not None and doc_id not in seen:
        # Tài liệu có 0 chunk pending (vd mọi cụm bị đánh dấu bỏ ở pha chunk — kết quả HỢP LỆ, không
        # phải lỗi) → hàng đợi rỗng cho riêng doc này. Vẫn phải rollup, nếu không embed_status kẹt ở
        # 'processing' vĩnh viễn dù chunk đã xong xuôi.
        seen.append(doc_id)

    total = len(rows)
    on_progress(f"Chunk chờ embed (embedding IS NULL): {total} / {len(seen)} tài liệu")

    if not rows:
        docs_done, docs_failed = await _rollup_embed_status(pool, seen)
        return EmbedSummary(0, 0, 0, [], [], docs_done, docs_failed)

    embedded = errors = 0
    failed: list[tuple[str, str, str]] = []
    truncated: list[tuple[str, str]] = []
    n_batches = (total + batch - 1) // batch

    for bi in range(n_batches):
        chunk_batch = rows[bi * batch : (bi + 1) * batch]
        texts = [r["content"] for r in chunk_batch]
        if bi > 0 and sleep:
            await asyncio.sleep(sleep)

        try:
            results = await _embed_with_retry(texts)
        except Exception as e:  # noqa: BLE001
            errors += len(chunk_batch)
            for r in chunk_batch:
                failed.append((str(r["id"]), str(r["document_id"]), f"lỗi embed: {e}"))
            on_progress(f"  [lô {bi + 1}/{n_batches}] ✗ LỖI: {e} — {len(chunk_batch)} chunk giữ NULL")
            continue

        if results is None:
            on_progress("  ✗ embed=None (thiếu GEMINI_API_KEY?) — DỪNG (chunk còn lại giữ NULL).")
            break

        # Ghi sổ TRƯỚC bước ghi vector: Google đã tính tiền lô này dù UPDATE bên dưới có hỏng.
        await ai_usage.record_embedding(
            pool, EMBED_MODEL, ai_usage.embedding_rows((r["document_id"], r["content"]) for r in chunk_batch)
        )

        updates = []
        for r, res in zip(chunk_batch, results):
            updates.append((vec_literal(res.values), res.token_count, r["id"]))
            if res.truncated:
                truncated.append((str(r["id"]), str(r["document_id"])))

        try:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.executemany(
                        "UPDATE document_chunks SET embedding = $1::vector, token_count = $2, "
                        "embedded_at = now() WHERE id = $3",
                        updates,
                    )
            embedded += len(updates)
            on_progress(f"  [lô {bi + 1}/{n_batches}] ✓ {len(updates)} chunk (đã embed {embedded}/{total})")
        except Exception as e:  # noqa: BLE001
            errors += len(chunk_batch)
            for r in chunk_batch:
                failed.append((str(r["id"]), str(r["document_id"]), f"lỗi ghi DB: {e}"))
            on_progress(f"  [lô {bi + 1}/{n_batches}] ✗ LỖI ghi DB: {e} — {len(chunk_batch)} chunk giữ NULL")

    docs_done, docs_failed = await _rollup_embed_status(pool, seen)
    return EmbedSummary(total, embedded, errors, truncated, failed, docs_done, docs_failed)
