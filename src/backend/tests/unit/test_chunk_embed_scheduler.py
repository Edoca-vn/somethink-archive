"""
`_fetch_candidates` — câu SELECT của quét dọn-sót chunk+embed (app/chunk_embed_scheduler.py). Khác
app/ocr_scheduler.py (chỉ có test thuần cho `seconds_until_next_batch` vì SQL của nó tái dùng
ocr.store.fetch_pending đã có test riêng): câu SELECT ở đây là MỚI, cần test có DB thật — sai ở đây thì
quét dọn-sót hoặc bỏ sót tài liệu kẹt, hoặc nhặt nhầm tài liệu đang xử lý dở, gây gọi Gemini trùng lặp.
"""

import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app import chunk_embed_trigger
from app.chunk_embed_scheduler import _fetch_candidates


async def _seed_doc(conn, *, embed_status: str, embed_claimed_at=None) -> uuid.UUID:
    """Tài liệu exam đã sign-off (hash tươi) với embed_status/embed_claimed_at tuỳ chọn — đủ điều kiện
    cho _fetch_candidates ngoại trừ đúng cột đang test."""
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    blocks = json.dumps([{"type": "text", "text": "Câu 1", "page_idx": 0}])
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name, "
        "embed_status, embed_claimed_at) VALUES ($1, $2, 'exam', 'done', 'sched.pdf', $3, $4)",
        doc_id, course_id, embed_status, embed_claimed_at,
    )
    await conn.execute(
        "INSERT INTO document_content (document_id, blocks, page_count, markdown, model_version, source) "
        "VALUES ($1, $2::jsonb, 1, 'Câu 1', 'test', 'test')",
        doc_id, blocks,
    )
    await conn.execute(
        "UPDATE document_content SET reviewed_at = now(), reviewed_blocks_hash = md5(blocks::text) "
        "WHERE document_id = $1",
        doc_id,
    )
    return doc_id


async def _teardown(conn, doc_id: uuid.UUID) -> None:
    await conn.execute("DELETE FROM document_content WHERE document_id = $1", doc_id)
    await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


async def test_fetch_candidates_nhat_pending_va_processing_ket_qua_han(conn):
    pending_id = await _seed_doc(conn, embed_status="pending")
    fresh_processing_id = await _seed_doc(
        conn, embed_status="processing", embed_claimed_at=datetime.now(timezone.utc)
    )
    stale_processing_id = await _seed_doc(
        conn,
        embed_status="processing",
        embed_claimed_at=datetime.now(timezone.utc) - chunk_embed_trigger.STALE_CLAIM_AFTER - timedelta(minutes=1),
    )
    try:
        rows = await _fetch_candidates(conn)
        ids = {r["id"] for r in rows}
        assert pending_id in ids
        assert stale_processing_id in ids
        assert fresh_processing_id not in ids
    finally:
        await _teardown(conn, pending_id)
        await _teardown(conn, fresh_processing_id)
        await _teardown(conn, stale_processing_id)


async def test_fetch_candidates_bo_qua_chua_signoff(conn):
    """embed_status='pending' nhưng document_content.reviewed_at IS NULL (chưa sign-off) → không nhặt."""
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name) "
        "VALUES ($1, $2, 'exam', 'done', 'unsigned.pdf')",
        doc_id, course_id,
    )
    await conn.execute(
        "INSERT INTO document_content (document_id, blocks, page_count, markdown, model_version, source) "
        "VALUES ($1, $2::jsonb, 1, 'Câu 1', 'test', 'test')",
        doc_id, json.dumps([{"type": "text", "text": "Câu 1", "page_idx": 0}]),
    )
    try:
        rows = await _fetch_candidates(conn)
        assert doc_id not in {r["id"] for r in rows}
    finally:
        await _teardown(conn, doc_id)
