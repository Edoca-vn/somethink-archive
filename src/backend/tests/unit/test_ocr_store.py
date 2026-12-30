"""
`ocr/store.py::save_content` — ghi kết quả OCR, kể cả OCR lại một tài liệu đã chunk (chốt 17/09/2026).

Bốn câu truy hồi của chatbot không kiểm chữ ký, nên chặn ở đường GHI: bản OCR mới khác bản cũ thì chunk
cũ phải biến mất ngay trong cùng transaction, không đợi ai duyệt lại. Bản y hệt thì không được đụng gì:
99 đề đã curate tay mà lỡ OCR lại ra đúng bản cũ không được rơi khỏi chatbot hay mất chữ ký.
"""

import uuid

import pytest

from ocr import store
from ocr.client.models import Block, ParsedDoc


def _parsed(*texts: str) -> ParsedDoc:
    return ParsedDoc(
        markdown="\n\n".join(texts),
        blocks=[Block(type="text", text=t, page_idx=0) for t in texts],
        page_count=1,
    )


@pytest.fixture
async def embedded_exam(conn, admin_in_db):
    """Đề đã OCR, đã ký, đã chunk + embed xong ('done', 1 chunk)."""
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name) "
        "VALUES ($1, $2, 'exam', 'processing', 'reocr.pdf')",
        doc_id, course_id,
    )
    await store.save_content(conn, doc_id, _parsed("Câu 1. Tính tích phân", "Câu 2. Chứng minh"), model_version="test")
    await conn.execute(
        "UPDATE document_content SET reviewed_at = now(), reviewed_by = $2, "
        "reviewed_blocks_hash = md5(blocks::text) WHERE document_id = $1",
        doc_id, admin_in_db,
    )
    await conn.execute(
        "INSERT INTO document_chunks (document_id, course_id, doc_type, chunk_index, content, metadata) "
        "VALUES ($1, 'g-gt1', 'exam', 0, 'Câu 1. Tính tích phân', '{}'::jsonb)",
        doc_id,
    )
    await conn.execute("UPDATE documents SET embed_status = 'done' WHERE id = $1", doc_id)
    try:
        yield doc_id
    finally:
        await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


async def test_reocr_with_new_blocks_drops_old_chunks(conn, embedded_exam):
    await store.save_content(
        conn, embedded_exam, _parsed("Câu 1. Tính giới hạn", "Câu 2. Chứng minh"), model_version="test"
    )

    assert await conn.fetchval(
        "SELECT count(*) FROM document_chunks WHERE document_id = $1", embedded_exam
    ) == 0
    doc = await conn.fetchrow(
        "SELECT embed_status, embed_claimed_at, content_ocr_status FROM documents WHERE id = $1", embedded_exam
    )
    assert doc["embed_status"] == "pending"
    assert doc["embed_claimed_at"] is None
    assert doc["content_ocr_status"] == "done"
    assert await conn.fetchval(
        "SELECT reviewed_at FROM document_content WHERE document_id = $1", embedded_exam
    ) is None


async def test_reocr_with_identical_blocks_keeps_chunks_and_signoff(conn, embedded_exam):
    await store.save_content(
        conn, embedded_exam, _parsed("Câu 1. Tính tích phân", "Câu 2. Chứng minh"), model_version="test"
    )

    assert await conn.fetchval(
        "SELECT count(*) FROM document_chunks WHERE document_id = $1", embedded_exam
    ) == 1
    assert await conn.fetchval(
        "SELECT embed_status FROM documents WHERE id = $1", embedded_exam
    ) == "done"
    assert await conn.fetchval(
        "SELECT reviewed_at FROM document_content WHERE document_id = $1", embedded_exam
    ) is not None
