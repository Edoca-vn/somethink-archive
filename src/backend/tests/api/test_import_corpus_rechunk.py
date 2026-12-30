"""
`scripts/import_corpus.py::_ghi_mot_de` — phần chunk của lượt nhập gói corpus (chốt 17/09/2026).

Gói không mang chunk: chunk dựng lại từ lớp duyệt vừa nhập. Hai điều phải giữ:
  - bản OCR trong gói KHÁC bản đang có ở đây ⇒ chunk cũ bị xoá ngay, cùng luật với OCR lại; để lại là
    chatbot trả lời bằng một văn bản không còn nữa;
  - MỌI đề nhập đều được xếp chunk + embed lại, kể cả khi bản OCR y hệt (lớp duyệt có thể đã khác).

Gói dựng bằng chính `corpus_bundle.select_sql`/`row_to_entry` từ một đề seed trên DB test, nên đi đúng
đường xuất thật chứ không chép tay định dạng.
"""

import json
import uuid

import pytest

from scripts.corpus_bundle import BOUNDARIES, CONTENT, INSERTS, REVIEWS, md5_text, row_to_entry, select_sql
from scripts.import_corpus import _ghi_mot_de
from tests.conftest import ADMIN_EMAIL

_BLOCKS = [
    {"type": "text", "text": "Câu 1. Tính tích phân", "page_idx": 0},
    {"type": "text", "text": "Câu 2. Chứng minh", "page_idx": 0},
]


@pytest.fixture
async def embedded_exam(conn, admin_in_db):
    """Đề đã ký, đã tách bài, đã chunk + embed ('done', 1 chunk) — bản đang có ở máy nhận."""
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name, image_path, embed_status) "
        "VALUES ($1, $2, 'exam', 'done', 'import.pdf', $3, 'done')",
        doc_id, course_id, f"exam/import-{doc_id}.pdf",
    )
    await conn.execute(
        "INSERT INTO document_content (document_id, blocks, page_count, markdown, model_version, source, "
        "reviewed_at, reviewed_by, reviewed_blocks_hash) "
        "VALUES ($1, $2::jsonb, 1, 'Câu 1', 'test', 'test', now(), $3, md5($2::jsonb::text))",
        doc_id, json.dumps(_BLOCKS), admin_in_db,
    )
    await conn.execute(
        """
        INSERT INTO document_bai_boundaries (document_id, block_index, label, source, blocks_hash, created_by)
        SELECT $1, i, 'Câu ' || (i + 1), 'manual', md5(dc.blocks::text), $2
        FROM document_content dc, generate_series(0, 1) AS i
        WHERE dc.document_id = $1
        """,
        doc_id, admin_in_db,
    )
    await conn.execute(
        "INSERT INTO document_chunks (document_id, course_id, doc_type, chunk_index, content, metadata) "
        "VALUES ($1, 'g-gt1', 'exam', 0, 'Câu 1. Tính tích phân', '{}'::jsonb)",
        doc_id,
    )
    try:
        yield doc_id
    finally:
        await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


async def _export(conn, doc_id, admin_id) -> dict:
    """Mục gói của một đề, dựng đúng như scripts/export_corpus.py dựng."""
    email_of = {admin_id: ADMIN_EMAIL}
    content = await conn.fetchrow(select_sql(CONTENT), [doc_id])
    doc = {
        "image_path": f"exam/import-{doc_id}.pdf",
        "blocks_hash": md5_text(content["blocks"]),
        "content": row_to_entry(CONTENT, content, email_of),
    }
    for key, spec in (("reviews", REVIEWS), ("inserts", INSERTS), ("boundaries", BOUNDARIES)):
        doc[key] = [row_to_entry(spec, row, email_of) for row in await conn.fetch(select_sql(spec), [doc_id])]
    return doc


async def _chunk_state(conn, doc_id) -> tuple[int, str, object]:
    n_chunks = await conn.fetchval("SELECT count(*) FROM document_chunks WHERE document_id = $1", doc_id)
    doc = await conn.fetchrow("SELECT embed_status, embed_requested_at FROM documents WHERE id = $1", doc_id)
    return n_chunks, doc["embed_status"], doc["embed_requested_at"]


async def test_import_with_changed_blocks_drops_old_chunks(conn, admin_in_db, embedded_exam):
    doc = await _export(conn, embedded_exam, admin_in_db)
    # Bên gửi đã OCR lại: text jsonb thô dựng bằng Postgres để md5 hai đầu khớp nhau (xem corpus_bundle).
    new_blocks = await conn.fetchval(
        "SELECT $1::jsonb::text",
        json.dumps([{"type": "text", "text": "Câu 1. Tính giới hạn", "page_idx": 0}, _BLOCKS[1]]),
    )
    new_hash = md5_text(new_blocks)
    doc["content"]["blocks"] = new_blocks
    doc["content"]["reviewed_blocks_hash"] = new_hash
    doc["blocks_hash"] = new_hash
    for boundary in doc["boundaries"]:
        boundary["blocks_hash"] = new_hash

    await _ghi_mot_de(conn, doc, embedded_exam, {ADMIN_EMAIL: admin_in_db})

    n_chunks, embed_status, requested_at = await _chunk_state(conn, embedded_exam)
    assert n_chunks == 0
    assert embed_status == "pending"
    assert requested_at is not None


async def test_import_with_identical_blocks_keeps_chunks_and_requests_a_rechunk(conn, admin_in_db, embedded_exam):
    doc = await _export(conn, embedded_exam, admin_in_db)

    await _ghi_mot_de(conn, doc, embedded_exam, {ADMIN_EMAIL: admin_in_db})

    n_chunks, embed_status, requested_at = await _chunk_state(conn, embedded_exam)
    assert n_chunks == 1
    assert embed_status == "pending"
    assert requested_at is not None
