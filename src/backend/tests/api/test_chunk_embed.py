"""
Chunk + embed tự động ngay sau admin sign-off (app/chunk_embed_trigger.py, routes/ocr.py::signoff +
enqueue_chunk_embed). Sai ở đây = tài liệu đã duyệt xong mà KHÔNG BAO GIỜ vào RAG (kẹt âm thầm), hoặc
2 lượt trigger (signoff / nút thủ công / quét dọn-sót) cùng lúc gọi Gemini cho cùng 1 tài liệu.

Endpoint cần admin (require_admin ở cấp router, xem routes/ocr.py). DB trắng → phải tự seed document +
content + ranh giới bài + sign-off.
"""

import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app import chunk_embed_trigger


@pytest.fixture(autouse=True)
def _rl_reset():
    from app.ratelimit import _buckets

    _buckets.clear()
    yield
    _buckets.clear()


async def _seed_gated_doc(conn, admin_id, *, doc_type: str = "exam") -> uuid.UUID:
    """Tài liệu đã OCR + tách bài (document_bai_boundaries) + sign-off tươi — đã qua cổng chunk+embed."""
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    blocks = json.dumps([
        {"type": "text", "text": "Câu 1. Tính tích phân", "page_idx": 0},
        {"type": "text", "text": "Câu 2. Chứng minh", "page_idx": 0},
    ])
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name, image_path) "
        "VALUES ($1, $2, $3, 'done', 'gated.pdf', 'exam/gated.pdf')",
        doc_id, course_id, doc_type,
    )
    await conn.execute(
        "INSERT INTO document_content (document_id, blocks, page_count, markdown, model_version, source) "
        "VALUES ($1, $2::jsonb, 1, 'Câu 1...', 'test', 'test')",
        doc_id, blocks,
    )
    blocks_hash = await conn.fetchval(
        "SELECT md5(blocks::text) FROM document_content WHERE document_id = $1", doc_id
    )
    await conn.execute(
        "UPDATE document_content SET reviewed_at = now(), reviewed_by = $2, reviewed_blocks_hash = $3 "
        "WHERE document_id = $1",
        doc_id, admin_id, blocks_hash,
    )
    await conn.execute(
        """
        INSERT INTO document_bai_boundaries
            (document_id, block_index, insert_id, label, section, source, dropped, blocks_hash, created_by)
        VALUES
            ($1, 0, NULL, 'Câu 1', NULL, 'manual', false, $2, $3),
            ($1, 1, NULL, 'Câu 2', NULL, 'manual', false, $2, $3)
        """,
        doc_id, blocks_hash, admin_id,
    )
    return doc_id


async def _teardown_doc(conn, doc_id: uuid.UUID) -> None:
    await conn.execute("DELETE FROM document_chunks WHERE document_id = $1", doc_id)
    await conn.execute("DELETE FROM document_bai_boundaries WHERE document_id = $1", doc_id)
    await conn.execute("DELETE FROM document_content WHERE document_id = $1", doc_id)
    await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


@pytest.fixture
async def gated_exam_doc(conn, admin_in_db):
    doc_id = await _seed_gated_doc(conn, admin_in_db)
    try:
        yield doc_id
    finally:
        await _teardown_doc(conn, doc_id)


@pytest.fixture
def fake_embeddings(monkeypatch):
    """Embedding giả để lượt chạy thật đi hết tới 'done' — GEMINI_API_KEY trong compose test cố ý rỗng.
    Sổ ai_usage cũng thay: dòng sổ gắn document_id sẽ sống sót qua teardown (FK là SET NULL)."""
    from app import ai_usage, embed_worker
    from app.embedding import EMBED_DIM, EmbedResult

    async def fake_embed_documents(texts):
        return [EmbedResult([1.0] + [0.0] * (EMBED_DIM - 1), 10, False) for _ in texts]

    async def fake_record_embedding(pool, model, rows):
        return None

    monkeypatch.setattr(embed_worker, "embed_documents", fake_embed_documents)
    monkeypatch.setattr(ai_usage, "record_embedding", fake_record_embedding)


# ── signoff() bắn trigger ───────────────────────────────────────────────────


async def test_signoff_kich_hoat_trigger_nen(client, admin_headers, conn, admin_in_db, monkeypatch):
    """POST /signoff không chỉ ghi reviewed_at mà còn kích hoạt chunk+embed nền ngay (app/
    chunk_embed_trigger.py). httpx.ASGITransport chạy xong BackgroundTasks trước khi trả response."""
    import app.routes.ocr as ocr_route

    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    blocks = json.dumps([{"type": "text", "text": "Câu 1. Tính tích phân", "page_idx": 0}])
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name) "
        "VALUES ($1, $2, 'exam', 'done', 'sign.pdf')",
        doc_id, course_id,
    )
    await conn.execute(
        "INSERT INTO document_content (document_id, blocks, page_count, markdown, model_version, source) "
        "VALUES ($1, $2::jsonb, 1, 'Câu 1...', 'test', 'test')",
        doc_id, blocks,
    )
    blocks_hash = await conn.fetchval(
        "SELECT md5(blocks::text) FROM document_content WHERE document_id = $1", doc_id
    )

    calls = []

    async def fake_trigger(document_id):
        calls.append(document_id)

    monkeypatch.setattr(ocr_route.chunk_embed_trigger, "trigger_process_safe", fake_trigger)

    try:
        r = await client.post(
            f"/api/ocr/{doc_id}/signoff", headers=admin_headers, json={"blocks_hash": blocks_hash}
        )
        assert r.status_code == 200
        assert calls == [doc_id]
    finally:
        await _teardown_doc(conn, doc_id)


# ── claim_and_process ────────────────────────────────────────────────────────


async def test_claim_and_process_bo_qua_tai_lieu_dang_xu_ly(client, conn, gated_exam_doc, monkeypatch):
    """embed_status đang 'processing' claim CÒN TƯƠI (< 45 phút) → claim mới KHÔNG được nhận,
    KHÔNG gọi chunk_document. Preset trực tiếp bằng SQL thay vì asyncio.gather (rút kinh nghiệm test
    OCR bị flaky vì thứ tự xen kẽ giữa các await/acquire không tất định)."""
    await conn.execute(
        "UPDATE documents SET embed_status = 'processing', embed_claimed_at = now() WHERE id = $1",
        gated_exam_doc,
    )

    calls = []

    async def fake_chunk_document(conn_, doc_id):
        calls.append(doc_id)
        raise AssertionError("không được gọi")

    monkeypatch.setattr(chunk_embed_trigger, "chunk_document", fake_chunk_document)

    await chunk_embed_trigger.claim_and_process(gated_exam_doc)

    assert calls == []
    status = await conn.fetchval("SELECT embed_status FROM documents WHERE id = $1", gated_exam_doc)
    assert status == "processing"


async def test_claim_and_process_tu_choi_khi_chua_signoff(client, conn, admin_in_db):
    """embed_status='pending' nhưng document_content.reviewed_at IS NULL (chưa sign-off) → claim
    KHÔNG được nhận, dù cột embed_status đang ở trạng thái 'claim được' theo nghĩa đen."""
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    blocks = json.dumps([{"type": "text", "text": "Câu 1", "page_idx": 0}])
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name) "
        "VALUES ($1, $2, 'exam', 'done', 'unsigned.pdf')",
        doc_id, course_id,
    )
    await conn.execute(
        "INSERT INTO document_content (document_id, blocks, page_count, markdown, model_version, source) "
        "VALUES ($1, $2::jsonb, 1, 'Câu 1', 'test', 'test')",
        doc_id, blocks,
    )
    try:
        await chunk_embed_trigger.claim_and_process(doc_id)
        status = await conn.fetchval("SELECT embed_status FROM documents WHERE id = $1", doc_id)
        assert status == "pending"
    finally:
        await _teardown_doc(conn, doc_id)


async def test_claim_and_process_tu_choi_khi_hash_da_cu(client, conn, gated_exam_doc):
    """Sign-off từng hợp lệ nhưng blocks đã đổi sau đó (re-OCR) → reviewed_blocks_hash lệch hash hiện
    hành → claim KHÔNG được nhận (đúng phần re-check bắt buộc trong câu claim, an toàn cho đường gọi
    từ quét dọn-sót — không có ngữ cảnh gì về trạng thái hiện tại)."""
    await conn.execute(
        "UPDATE document_content SET blocks = $2::jsonb WHERE document_id = $1",
        gated_exam_doc,
        json.dumps([{"type": "text", "text": "Nội dung MỚI sau re-OCR", "page_idx": 0}]),
    )
    await chunk_embed_trigger.claim_and_process(gated_exam_doc)
    status = await conn.fetchval("SELECT embed_status FROM documents WHERE id = $1", gated_exam_doc)
    assert status == "pending"


async def test_claim_and_process_nhan_lai_processing_ket_qua_han(client, conn, gated_exam_doc, monkeypatch):
    """embed_status='processing' nhưng embed_claimed_at đã quá STALE_CLAIM_AFTER (task nền chết giữa
    chừng) → claim PHẢI nhận lại được, không kẹt vĩnh viễn."""
    stale_at = datetime.now(timezone.utc) - chunk_embed_trigger.STALE_CLAIM_AFTER - timedelta(minutes=1)
    await conn.execute(
        "UPDATE documents SET embed_status = 'processing', embed_claimed_at = $2 WHERE id = $1",
        gated_exam_doc, stale_at,
    )

    calls = []

    async def fake_chunk_document(conn_, doc_id):
        calls.append(doc_id)
        raise RuntimeError("dừng sớm — chỉ cần xác nhận claim đã nhận, không cần chunk thật chạy hết")

    monkeypatch.setattr(chunk_embed_trigger, "chunk_document", fake_chunk_document)

    await chunk_embed_trigger.claim_and_process(gated_exam_doc)

    assert calls == [gated_exam_doc]
    status = await conn.fetchval("SELECT embed_status FROM documents WHERE id = $1", gated_exam_doc)
    assert status == "failed"  # chunk_document giả lập lỗi → claim_and_process đánh dấu failed


async def test_claim_and_process_thieu_gemini_key_thanh_failed(client, conn, gated_exam_doc):
    """MINERU... không liên quan ở đây — GEMINI_API_KEY rỗng (mặc định docker-compose.test.yml, ép
    mọi test lỡ gọi thật phải hỏng ngay) → chunk chạy xong (document_chunks có row), embed dừng ở
    embed_documents trả None, rollup tự đánh dấu embed_status='failed'. KHÔNG raise ra ngoài."""
    await chunk_embed_trigger.claim_and_process(gated_exam_doc)

    status = await conn.fetchval("SELECT embed_status FROM documents WHERE id = $1", gated_exam_doc)
    assert status == "failed"

    rows = await conn.fetch(
        "SELECT embedding FROM document_chunks WHERE document_id = $1", gated_exam_doc
    )
    assert len(rows) == 2  # 2 ranh giới bài đã seed → 2 chunk
    assert all(r["embedding"] is None for r in rows)


async def test_claim_and_process_khong_co_ranh_gioi_thanh_failed(client, conn, admin_in_db):
    """Tài liệu đã sign-off nhưng CHƯA tách bài (0 ranh giới trong document_bai_boundaries) →
    NoBoundariesError → embed_status='failed', không phải kẹt vô thời hạn ở 'processing'."""
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    blocks = json.dumps([{"type": "text", "text": "Câu 1", "page_idx": 0}])
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name) "
        "VALUES ($1, $2, 'exam', 'done', 'no_bai.pdf')",
        doc_id, course_id,
    )
    await conn.execute(
        "INSERT INTO document_content (document_id, blocks, page_count, markdown, model_version, source) "
        "VALUES ($1, $2::jsonb, 1, 'Câu 1', 'test', 'test')",
        doc_id, blocks,
    )
    await conn.execute(
        "UPDATE document_content SET reviewed_at = now(), reviewed_by = $2, "
        "reviewed_blocks_hash = md5(blocks::text) WHERE document_id = $1",
        doc_id, admin_in_db,
    )
    try:
        await chunk_embed_trigger.claim_and_process(doc_id)
        status = await conn.fetchval("SELECT embed_status FROM documents WHERE id = $1", doc_id)
        assert status == "failed"
    finally:
        await _teardown_doc(conn, doc_id)


# ── POST /{id}/chunk-embed (nút "Chunk + Embed ngay") ───────────────────────


async def test_enqueue_chunk_embed_can_signoff_tuoi(client, admin_headers, conn, admin_in_db):
    """Chưa sign-off → 409 rõ ràng, KHÔNG trả 202-rồi-no-op-âm-thầm."""
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name) "
        "VALUES ($1, $2, 'exam', 'done', 'unsigned2.pdf')",
        doc_id, course_id,
    )
    await conn.execute(
        "INSERT INTO document_content (document_id, blocks, page_count, markdown, model_version, source) "
        "VALUES ($1, $2::jsonb, 1, 'x', 'test', 'test')",
        doc_id, json.dumps([{"type": "text", "text": "x", "page_idx": 0}]),
    )
    try:
        r = await client.post(f"/api/ocr/{doc_id}/chunk-embed", headers=admin_headers)
        assert r.status_code == 409
    finally:
        await _teardown_doc(conn, doc_id)


async def test_enqueue_chunk_embed_tu_choi_doc_type_chua_ho_tro(
    client, admin_headers, conn, admin_in_db, monkeypatch,
):
    """Loại tài liệu KHÔNG thuộc CHUNK_DOC_TYPES → 409 rõ ràng thay vì 202-rồi-no-op-âm-thầm.

    Từ khi 'book' vào CHUNK_DOC_TYPES (bộ cắt trần+chồng lấn cho mục dài, migration 053) không còn
    doc_type thật nào trong REVIEW_DOC_TYPES để tái hiện ca này — giả lập bằng cách rút gọn
    CHUNK_DOC_TYPES ngay trong test, vẫn đúng cơ chế van đang kiểm.
    """
    from app import chunking

    monkeypatch.setattr(chunking, "CHUNK_DOC_TYPES", ["exam"])
    doc_id = await _seed_gated_doc(conn, admin_in_db, doc_type="book")
    try:
        r = await client.post(f"/api/ocr/{doc_id}/chunk-embed", headers=admin_headers)
        assert r.status_code == 409
    finally:
        await _teardown_doc(conn, doc_id)


async def test_enqueue_chunk_embed_kich_hoat_trigger_nen(client, admin_headers, gated_exam_doc, monkeypatch):
    """Đã sign-off → 202 + embed_status='pending' + trigger nền được gọi."""
    import app.routes.ocr as ocr_route

    calls = []

    async def fake_trigger(document_id):
        calls.append(document_id)

    monkeypatch.setattr(ocr_route.chunk_embed_trigger, "trigger_process_safe", fake_trigger)

    r = await client.post(f"/api/ocr/{gated_exam_doc}/chunk-embed", headers=admin_headers)
    assert r.status_code == 202
    assert r.json()["embed_status"] == "pending"
    assert calls == [gated_exam_doc]


async def test_enqueue_chunk_embed_does_not_override_a_running_claim(
    client, admin_headers, conn, gated_exam_doc, monkeypatch,
):
    """Nút "Chunk + Embed ngay" bấm lúc một lượt đang chạy: trước 17/09/2026 nút đặt thẳng 'pending', giật
    claim của lượt đó, rồi trigger của nút claim được ngay ⇒ hai lượt cùng embed một tài liệu. Nay nút chỉ
    ghi yêu cầu; lượt đang chạy tự chạy thêm khi xong."""
    import app.routes.ocr as ocr_route

    await conn.execute(
        "UPDATE documents SET embed_status = 'processing', embed_claimed_at = now() WHERE id = $1",
        gated_exam_doc,
    )
    calls = []

    async def fake_trigger(document_id):
        calls.append(document_id)

    monkeypatch.setattr(ocr_route.chunk_embed_trigger, "trigger_process_safe", fake_trigger)

    r = await client.post(f"/api/ocr/{gated_exam_doc}/chunk-embed", headers=admin_headers)
    assert r.status_code == 202
    assert r.json()["embed_status"] == "processing"
    doc = await conn.fetchrow(
        "SELECT embed_status, embed_requested_at FROM documents WHERE id = $1", gated_exam_doc
    )
    assert doc["embed_status"] == "processing"
    assert doc["embed_requested_at"] is not None
    assert calls == [gated_exam_doc]


# ── Chunk lại tài liệu đã embed (chốt 17/09/2026) ────────────────────────────


async def test_signoff_on_an_embedded_document_requests_a_rechunk(
    client, admin_headers, conn, gated_exam_doc, monkeypatch, fake_embeddings,
):
    """🚨 Lỗ hổng gốc: tài liệu đã 'done', admin sửa duyệt rồi ký lại ⇒ claim chỉ nhận pending/failed nên
    KHÔNG lượt nào chunk lại, chatbot trả lời mãi bằng bản cũ. Ký lại phải đưa về 'pending', và lượt chạy
    sau đó phải ghi chunk mang nội dung vừa sửa."""
    import app.routes.ocr as ocr_route

    # Lần ký đầu: chunk + embed thật tới 'done'.
    await chunk_embed_trigger.claim_and_process(gated_exam_doc)
    assert await conn.fetchval(
        "SELECT embed_status FROM documents WHERE id = $1", gated_exam_doc
    ) == "done"

    calls = []

    async def fake_trigger(document_id):
        calls.append(document_id)

    monkeypatch.setattr(ocr_route.chunk_embed_trigger, "trigger_process_safe", fake_trigger)

    blocks_hash = await conn.fetchval(
        "SELECT md5(blocks::text) FROM document_content WHERE document_id = $1", gated_exam_doc
    )
    edit = await client.put(
        f"/api/ocr/{gated_exam_doc}/reviews",
        headers=admin_headers,
        json={
            "blocks_hash": blocks_hash,
            "items": [{"block_index": 1, "verdict": "replace",
                       "replacement_text": "Câu 2. Chứng minh bất đẳng thức REVISED_MARKER"}],
        },
    )
    assert edit.status_code == 200
    assert edit.json()["signoff_voided"] is True

    r = await client.post(
        f"/api/ocr/{gated_exam_doc}/signoff", headers=admin_headers, json={"blocks_hash": blocks_hash}
    )
    assert r.status_code == 200
    assert calls == [gated_exam_doc]
    doc = await conn.fetchrow(
        "SELECT embed_status, embed_requested_at FROM documents WHERE id = $1", gated_exam_doc
    )
    assert doc["embed_status"] == "pending"
    assert doc["embed_requested_at"] is not None

    await chunk_embed_trigger.claim_and_process(gated_exam_doc)

    rows = await conn.fetch(
        "SELECT content, embedding FROM document_chunks WHERE document_id = $1 ORDER BY chunk_index",
        gated_exam_doc,
    )
    assert len(rows) == 2
    assert "REVISED_MARKER" in rows[1]["content"]
    assert all(row["embedding"] is not None for row in rows)
    assert await conn.fetchval(
        "SELECT embed_status FROM documents WHERE id = $1", gated_exam_doc
    ) == "done"


async def test_request_during_a_run_triggers_one_more_pass(client, conn, gated_exam_doc, monkeypatch):
    """Admin ký lại đúng lúc lượt đầu đang chạy: lượt đó có thể đã đọc nội dung cũ, nên phải tự chạy
    thêm đúng một lượt — không nhiều hơn, vì mỗi lượt là một lần embed cả tài liệu."""
    from app import chunking

    real_chunk_document = chunking.chunk_document
    calls = []
    statuses_after_request = []

    async def chunk_with_request(conn_, doc_id):
        calls.append(doc_id)
        if len(calls) == 1:
            statuses_after_request.append(await chunk_embed_trigger.request_rechunk(conn, doc_id))
        return await real_chunk_document(conn_, doc_id)

    monkeypatch.setattr(chunk_embed_trigger, "chunk_document", chunk_with_request)

    await chunk_embed_trigger.claim_and_process(gated_exam_doc)

    assert statuses_after_request == ["processing"]
    assert calls == [gated_exam_doc, gated_exam_doc]


async def test_request_leaves_a_running_claim_alone(client, conn, gated_exam_doc):
    """Claim còn tươi ⇒ chỉ ghi mốc yêu cầu, giữ 'processing' (đặt 'pending' là mở cửa cho lượt thứ
    hai chạy song song). Claim đã kẹt quá hạn, hoặc tài liệu đang nghỉ ⇒ về 'pending'."""
    await conn.execute(
        "UPDATE documents SET embed_status = 'processing', embed_claimed_at = now() WHERE id = $1",
        gated_exam_doc,
    )
    assert await chunk_embed_trigger.request_rechunk(conn, gated_exam_doc) == "processing"
    doc = await conn.fetchrow(
        "SELECT embed_status, embed_claimed_at, embed_requested_at FROM documents WHERE id = $1",
        gated_exam_doc,
    )
    assert doc["embed_status"] == "processing"
    assert doc["embed_requested_at"] > doc["embed_claimed_at"]

    stale_at = datetime.now(timezone.utc) - chunk_embed_trigger.STALE_CLAIM_AFTER - timedelta(minutes=1)
    await conn.execute(
        "UPDATE documents SET embed_claimed_at = $2 WHERE id = $1", gated_exam_doc, stale_at
    )
    assert await chunk_embed_trigger.request_rechunk(conn, gated_exam_doc) == "pending"

    await conn.execute("UPDATE documents SET embed_status = 'done' WHERE id = $1", gated_exam_doc)
    assert await chunk_embed_trigger.request_rechunk(conn, gated_exam_doc) == "pending"


async def test_chunk_write_skips_when_blocks_changed_mid_run(client, conn, gated_exam_doc, monkeypatch):
    """OCR lại xong đúng lúc lượt chunk đã đọc mà chưa ghi: ghi tiếp là chunk của bản OCR cũ sống lại sau
    khi save_content đã xoá. Lượt đó phải bỏ ghi, không đụng chunk hiện có, và về 'pending' chứ không
    báo 'failed' (không có lỗi nào để admin sửa)."""
    from app import chunking

    await chunking.chunk_document(conn, gated_exam_doc)
    before = await conn.fetch(
        "SELECT id, content FROM document_chunks WHERE document_id = $1 ORDER BY chunk_index",
        gated_exam_doc,
    )
    assert len(before) == 2

    real_load_doc = chunking.load_doc

    async def load_then_reocr(conn_, doc_id, doc_type):
        loaded = await real_load_doc(conn_, doc_id, doc_type)
        await conn.execute(
            "UPDATE document_content SET blocks = $2::jsonb WHERE document_id = $1",
            doc_id, json.dumps([{"type": "text", "text": "Câu 1. Bản OCR mới", "page_idx": 0}]),
        )
        return loaded

    monkeypatch.setattr(chunking, "load_doc", load_then_reocr)

    await chunk_embed_trigger.claim_and_process(gated_exam_doc)

    after = await conn.fetch(
        "SELECT id, content FROM document_chunks WHERE document_id = $1 ORDER BY chunk_index",
        gated_exam_doc,
    )
    assert [dict(r) for r in after] == [dict(r) for r in before]
    assert await conn.fetchval(
        "SELECT embed_status FROM documents WHERE id = $1", gated_exam_doc
    ) == "pending"


# ── book: trần MUC_TRAN + chồng lấn MUC_CHONG_LAN (migration 053) ───────────


async def _seed_book_cap_doc(conn, admin_id) -> uuid.UUID:
    """Tài liệu 'book' với 1 mục vượt MUC_TRAN — ranh giới lấy TRỰC TIẾP từ detect_muc (không chép
    tay), để test này bắt được lỗi nối dây thật (SELECT continuation / _build_chunks / _chunk_row),
    không chỉ logic thuần đã khoá riêng ở test_blocks.py/test_chunking.py."""
    from app.blocks import detect_muc, effective_items

    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    # Đánh dấu OVERLAP_MARKER_XYZ ở item CUỐI của mảnh 1 (block 2) — đây là item _overlap_head sẽ mượn
    # sang mảnh 2, nên chuỗi này phải xuất hiện ở CẢ HAI chunk sau khi ghi DB. Cắt trần rơi đúng sau
    # block 2 (tổng 3 item đầu ~2.645 ký tự ≤ MUC_TRAN=3.500, cộng thêm block 3 thì vượt).
    blocks = [
        {"type": "text", "text": "Chương 9 Không gian vécto", "text_level": 1, "page_idx": 0},
        {"type": "text", "text": "A" * 1300, "page_idx": 0},
        {"type": "text", "text": "B" * 1300 + " OVERLAP_MARKER_XYZ", "page_idx": 0},
        {"type": "text", "text": "C" * 1300, "page_idx": 0},
        {"type": "text", "text": "D" * 500, "page_idx": 0},
    ]
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name) "
        "VALUES ($1, $2, 'book', 'done', 'book_cap.pdf')",
        doc_id, course_id,
    )
    await conn.execute(
        "INSERT INTO document_content (document_id, blocks, page_count, markdown, model_version, source) "
        "VALUES ($1, $2::jsonb, 1, 'x', 'test', 'test')",
        doc_id, json.dumps(blocks),
    )
    blocks_hash = await conn.fetchval(
        "SELECT md5(blocks::text) FROM document_content WHERE document_id = $1", doc_id
    )
    await conn.execute(
        "UPDATE document_content SET reviewed_at = now(), reviewed_by = $2, reviewed_blocks_hash = $3 "
        "WHERE document_id = $1",
        doc_id, admin_id, blocks_hash,
    )
    items = effective_items(blocks, {}, {}, "book")
    boundaries = detect_muc(items)
    for b in boundaries:
        await conn.execute(
            """
            INSERT INTO document_bai_boundaries
                (document_id, block_index, insert_id, label, section, source, dropped, continuation,
                 blocks_hash, created_by)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
            """,
            doc_id, b["block_index"], b["insert_id"], b["label"], b["section"], b["source"],
            b["dropped"], b["continuation"], blocks_hash, admin_id,
        )
    return doc_id


async def test_book_tran_cat_va_chong_lan_qua_chunk_document(conn, admin_in_db):
    """E2E qua chunk_document() thật (DB thật) — 1 mục 3.921 ký tự (> MUC_TRAN=3.500) tách thành 2
    chunk, chunk 2 mang lại đúng đuôi ~300 ký tự của chunk 1 (đánh dấu bằng 1 chuỗi soi được)."""
    from app.chunking import chunk_document

    doc_id = await _seed_book_cap_doc(conn, admin_in_db)
    try:
        outcome = await chunk_document(conn, doc_id)
        assert len(outcome.chunks) == 2

        rows = await conn.fetch(
            "SELECT chunk_index, content, metadata FROM document_chunks "
            "WHERE document_id = $1 ORDER BY chunk_index",
            doc_id,
        )
        assert len(rows) == 2
        assert "OVERLAP_MARKER_XYZ" in rows[0]["content"]
        assert "OVERLAP_MARKER_XYZ" in rows[1]["content"]  # chồng lấn nhân đôi thật, qua DB round-trip

        meta0 = json.loads(rows[0]["metadata"])
        meta1 = json.loads(rows[1]["metadata"])
        assert set(meta0["block_indexes"]) & set(meta1["block_indexes"])
    finally:
        await _teardown_doc(conn, doc_id)
