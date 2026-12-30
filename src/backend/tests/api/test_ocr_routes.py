"""
Routes OCR: hàng đợi OCR + duyệt block + signoff.

Tài liệu phải qua OCR → duyệt → signoff trước khi chunker cắt chunk cho RAG. Sai ở đây =
corpus SAI một cách im lặng (admin duyệt một thứ, chunker nạp thứ khác), hoặc pipeline kẹt
(enqueue không chuyển trạng thái, signoff không đánh dấu).

Endpoint cần admin (require_admin ở cấp router). DB trắng → phải tự seed document + content.
"""

import json
import uuid

import pytest

_ADMIN_ID = "00000000-0000-0000-0000-000000000001"
_ADMIN_EMAIL = "admin@test.local"


# ── Fixture cục bộ ─────────────────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def _rl_reset():
    """Reset rate-limit state giữa các test."""
    from app.ratelimit import _buckets

    _buckets.clear()
    yield
    _buckets.clear()


@pytest.fixture
async def exam_doc(conn):
    """Tài liệu exam đã OCR xong (có document_content với blocks)."""
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    blocks = json.dumps([
        {"type": "text", "text": "Câu 1. Tính tích phân", "page_idx": 0},
        {"type": "text", "text": "Câu 2. Chứng minh", "page_idx": 0},
        {"type": "page_number", "text": "1", "page_idx": 0},
    ])
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name) "
        "VALUES ($1, $2, 'exam', 'done', 'test_ocr.pdf')",
        doc_id,
        course_id,
    )
    await conn.execute(
        "INSERT INTO document_content (document_id, blocks, page_count, markdown, model_version, source) "
        "VALUES ($1, $2::jsonb, 1, 'Câu 1...', 'test', 'test')",
        doc_id,
        blocks,
    )
    try:
        yield doc_id
    finally:
        await conn.execute("DELETE FROM document_block_reviews WHERE document_id = $1", doc_id)
        await conn.execute("DELETE FROM document_block_inserts WHERE document_id = $1", doc_id)
        await conn.execute("DELETE FROM document_bai_boundaries WHERE document_id = $1", doc_id)
        await conn.execute("DELETE FROM document_content WHERE document_id = $1", doc_id)
        await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


@pytest.fixture
async def exam_doc_no_ocr(conn):
    """Tài liệu exam CHƯA có OCR (content_ocr_status=null, không có document_content)."""
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, file_name, image_path) "
        "VALUES ($1, $2, 'exam', 'no_ocr.pdf', 'exam/no_ocr.pdf')",
        doc_id,
        course_id,
    )
    try:
        yield doc_id
    finally:
        await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


@pytest.fixture
async def slides_doc(conn):
    """Bộ slide đã OCR xong: 1 tiêu đề + 1 nội dung + 1 block `footer` (thanh chân trang Beamer)."""
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    blocks = json.dumps([
        {"type": "header", "text": "Backpropagation", "page_idx": 0},
        {"type": "text", "text": "Gradient lan ngược qua từng lớp", "page_idx": 0},
        {"type": "footer", "text": "MACHINE LEARNING - HUS 2021", "page_idx": 0},
    ])
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name) "
        "VALUES ($1, $2, 'slides', 'done', 'test_slides.pdf')",
        doc_id,
        course_id,
    )
    await conn.execute(
        "INSERT INTO document_content (document_id, blocks, page_count, markdown, model_version, source) "
        "VALUES ($1, $2::jsonb, 1, 'Backpropagation...', 'test', 'test')",
        doc_id,
        blocks,
    )
    try:
        yield doc_id
    finally:
        await conn.execute("DELETE FROM document_block_reviews WHERE document_id = $1", doc_id)
        await conn.execute("DELETE FROM document_block_inserts WHERE document_id = $1", doc_id)
        await conn.execute("DELETE FROM document_bai_boundaries WHERE document_id = $1", doc_id)
        await conn.execute("DELETE FROM document_content WHERE document_id = $1", doc_id)
        await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


# ── Tests: Enqueue OCR ────────────────────────────────────────────────────────


async def test_enqueue_ocr(client, admin_headers, exam_doc_no_ocr):
    """POST /api/ocr/{id}/run → 202, status chuyển 'pending'. Sai = worker không nhặt tài liệu."""
    r = await client.post(f"/api/ocr/{exam_doc_no_ocr}/run", headers=admin_headers)
    assert r.status_code == 202
    assert r.json()["content_ocr_status"] == "pending"


async def test_enqueue_doc_khong_ton_tai(client, admin_headers):
    """id bịa → 404. Trả 200 = ghi status cho document ma."""
    r = await client.post(f"/api/ocr/{uuid.uuid4()}/run", headers=admin_headers)
    assert r.status_code == 404


async def test_enqueue_can_admin(client):
    """Không token → 401/403. Qua = ai cũng đẩy tài liệu vào hàng đợi OCR."""
    r = await client.post(f"/api/ocr/{uuid.uuid4()}/run")
    assert r.status_code in (401, 403)


async def test_enqueue_ocr_kich_hoat_trigger_nen(client, admin_headers, exam_doc_no_ocr, monkeypatch):
    """POST /run không chỉ đặt 'pending' mà còn kích hoạt OCR nền ngay (app/ocr_trigger.py) — đây
    chính là nút 'Chạy OCR ngay' của admin. httpx.ASGITransport chạy xong BackgroundTasks trước khi
    trả response, nên gọi xong là kiểm tra được ngay, không cần chờ/poll."""
    import app.routes.ocr as ocr_route

    calls = []

    async def fake_trigger(document_id):
        calls.append(document_id)

    monkeypatch.setattr(ocr_route.ocr_trigger, "trigger_ocr_safe", fake_trigger)

    r = await client.post(f"/api/ocr/{exam_doc_no_ocr}/run", headers=admin_headers)
    assert r.status_code == 202
    assert calls == [exam_doc_no_ocr]


# ── Tests: app/ocr_trigger.py (claim atomic + gọi MinerU) ──────────────────────


async def test_claim_and_run_thieu_token_thanh_failed(client, conn, exam_doc_no_ocr):
    """MINERU_API_TOKEN rỗng (mặc định docker-compose.test.yml, ép mọi test lỡ gọi thật phải hỏng
    ngay) → claim_and_run tự chối ngay ở bước dựng client, kết thúc 'failed', KHÔNG raise ra ngoài."""
    from app.ocr_trigger import claim_and_run

    await claim_and_run(exam_doc_no_ocr)
    status = await conn.fetchval(
        "SELECT content_ocr_status FROM documents WHERE id = $1", exam_doc_no_ocr
    )
    assert status == "failed"


async def test_claim_and_run_bo_qua_tai_lieu_dang_duoc_xu_ly(client, conn, exam_doc_no_ocr, monkeypatch):
    """Tài liệu đang ở 'processing' (một lượt claim khác chưa xong — upload tức thời/quét nền/nút
    thủ công có thể cùng nhắm 1 tài liệu) → claim_and_run KHÔNG được claim, không gọi MinerU, không
    đụng vào status. Kiểm trực tiếp điều kiện WHERE của claim thay vì asyncio.gather 2 lượt thật —
    thứ tự xen kẽ của 2 task đó không tất định (nhiều điểm await/acquire xen giữa claim và mark_failed),
    nên không phải cách kiểm chặn race đáng tin cậy."""
    from app import ocr_trigger

    await conn.execute(
        "UPDATE documents SET content_ocr_status = 'processing' WHERE id = $1", exam_doc_no_ocr
    )

    calls = []

    async def fake_ocr_paths(paths, **kwargs):
        calls.append(paths)

    monkeypatch.setattr(ocr_trigger, "ocr_paths", fake_ocr_paths)

    await ocr_trigger.claim_and_run(exam_doc_no_ocr)

    assert calls == []
    status = await conn.fetchval(
        "SELECT content_ocr_status FROM documents WHERE id = $1", exam_doc_no_ocr
    )
    assert status == "processing"


# ── Tests: List documents ─────────────────────────────────────────────────────


async def test_list_documents(client, admin_headers, exam_doc):
    """GET /api/ocr/documents → danh sách có tài liệu đã seed."""
    r = await client.get("/api/ocr/documents", headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert "documents" in body
    ids = [d["id"] for d in body["documents"]]
    assert str(exam_doc) in ids


# ── Tests: Get review ─────────────────────────────────────────────────────────


async def test_get_review(client, admin_headers, exam_doc):
    """GET /api/ocr/{id}/review → blocks + blocks_hash + bai_suggestions."""
    r = await client.get(f"/api/ocr/{exam_doc}/review", headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert "blocks" in body
    assert len(body["blocks"]) == 3  # 2 text + 1 page_number
    assert "blocks_hash" in body
    assert isinstance(body["bai_suggestions"], list)
    # detect_bai phải dò ra "Câu 1" và "Câu 2"
    labels = [b["label"] for b in body["bai_suggestions"] if not b.get("dropped")]
    assert any("Câu 1" in l for l in labels)
    assert any("Câu 2" in l for l in labels)


async def test_get_review_doc_chua_ocr(client, admin_headers, exam_doc_no_ocr):
    """Document chưa có kết quả OCR → 404 rõ ràng. Crash = admin bối rối."""
    r = await client.get(f"/api/ocr/{exam_doc_no_ocr}/review", headers=admin_headers)
    assert r.status_code == 404

async def test_review_de_thi_khong_co_block_mac_dinh_bo(client, admin_headers, exam_doc):
    """Đề thi KHÔNG thuộc RAC_DOC_TYPES: block `page_number` của fixture vẫn là nội dung bình thường.

    Rỗng ở đây là cổng chặn: 99 đề đã curate tay bằng cơ chế cụm `dropped`, mở mặc định cho đề là
    chunk lại cả kho, mà 1 đề còn hồi quy vì ranh giới bỏ của nó neo đúng vào một page_number.
    """
    r = await client.get(f"/api/ocr/{exam_doc}/review", headers=admin_headers)
    assert r.json()["default_removed_blocks"] == []


async def test_review_slide_bao_block_mac_dinh_bo(client, admin_headers, slides_doc):
    """Slide: block `footer` chưa ai duyệt → server báo index để trang duyệt vẽ y như đang 'Bỏ'.

    Trang duyệt tính lại bằng danh sách này chứ không tự đoán theo nhãn, nên UI không thể nói khác
    chunker — cả hai cùng đi qua app/blocks.py::is_rac.
    """
    r = await client.get(f"/api/ocr/{slides_doc}/review", headers=admin_headers)
    assert r.json()["default_removed_blocks"] == [2]


async def test_giu_block_mac_dinh_bo_thi_luu_row_keep(
    client, admin_headers, slides_doc, conn, admin_in_db
):
    """🚨 Nút "Giữ" trên block mặc-định-bỏ phải LƯU LẠI, không được xoá row.

    verdict rỗng vốn = xoá row; với block mặc-định-bỏ thì xoá là rơi về mặc định, tức admin bấm
    "Giữ" xong tải lại trang là block tối lại — đúng ca MinerU gán nhầm nội dung chính thành
    'footer' mà cơ chế này sinh ra để cứu.
    """
    review = await client.get(f"/api/ocr/{slides_doc}/review", headers=admin_headers)
    blocks_hash = review.json()["blocks_hash"]

    r = await client.put(
        f"/api/ocr/{slides_doc}/reviews",
        headers=admin_headers,
        json={
            "blocks_hash": blocks_hash,
            "items": [{
                "block_index": 2,
                "verdict": None,
                "reason": None,
                "replacement_text": None,
                "override_text_level": None,
            }],
        },
    )
    assert r.status_code == 200
    assert r.json()["updated"] == 1
    assert r.json()["deleted"] == 0

    verdict = await conn.fetchval(
        "SELECT verdict FROM document_block_reviews WHERE document_id = $1 AND block_index = 2",
        slides_doc,
    )
    assert verdict == "keep"

    # Có row = admin đã nói ⇒ mặc định tắt hẳn, kể cả sau khi tải lại trang.
    again = await client.get(f"/api/ocr/{slides_doc}/review", headers=admin_headers)
    assert again.json()["default_removed_blocks"] == []


# ── Tests: Get OCR status ─────────────────────────────────────────────────────


async def test_get_ocr_status(client, admin_headers, exam_doc):
    """GET /api/ocr/{id} → trả content_ocr_status + nội dung markdown."""
    r = await client.get(f"/api/ocr/{exam_doc}", headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["content_ocr_status"] == "done"
    assert body["content"] is not None
    assert body["content"]["markdown"] is not None


async def test_get_ocr_doc_khong_ton_tai(client, admin_headers):
    """id bịa → 404."""
    r = await client.get(f"/api/ocr/{uuid.uuid4()}", headers=admin_headers)
    assert r.status_code == 404


# ── Tests: Signoff ─────────────────────────────────────────────────────────────


@pytest.fixture
async def admin_in_db(conn):
    """Admin user thật trong DB — signoff ghi reviewed_by FK vào users."""
    uid = uuid.UUID(_ADMIN_ID)
    await conn.execute(
        "INSERT INTO users (id, email, display_name, email_verified) "
        "VALUES ($1, $2, 'Admin', true) ON CONFLICT (id) DO NOTHING",
        uid, _ADMIN_EMAIL,
    )
    try:
        yield uid
    finally:
        await conn.execute("DELETE FROM users WHERE id = $1", uid)


async def test_signoff(client, admin_headers, exam_doc, conn, admin_in_db):
    """POST /api/ocr/{id}/signoff → đánh dấu đã duyệt. Sai = chunker không biết tài liệu đã duyệt."""
    # Lấy blocks_hash hiện tại
    review_resp = await client.get(f"/api/ocr/{exam_doc}/review", headers=admin_headers)
    blocks_hash = review_resp.json()["blocks_hash"]

    r = await client.post(
        f"/api/ocr/{exam_doc}/signoff",
        headers=admin_headers,
        json={"blocks_hash": blocks_hash},
    )
    assert r.status_code == 200

    # Xác nhận reviewed_at đã được set trong DB
    row = await conn.fetchrow(
        "SELECT reviewed_at FROM document_content WHERE document_id = $1", exam_doc
    )
    assert row["reviewed_at"] is not None


async def test_signoff_chot_van_ban_hieu_luc(client, admin_headers, exam_doc, conn, admin_in_db):
    """🚨 MẮT XÍCH CUỐI của vòng bù trừ (Đợt 12). Ký duyệt xong phải CHỐT văn bản hiệu lực rồi so
    trùng lại — trước đợt này không có lời gọi nào ở đây, nên vòng "đề chụp xấu thoát lưới → admin
    dọn OCR → so lại thì lộ ra bản trùng" chưa từng khép.

    Chữ admin gõ đè phải có mặt trong `effective_text`, còn `markdown` thì đứng yên: đó chính là lý
    do so trùng cần một đầu vào thứ hai. Chạy trong BackgroundTasks nên httpx/ASGI đã đợi xong khi
    response về tới đây."""
    review_resp = await client.get(f"/api/ocr/{exam_doc}/review", headers=admin_headers)
    blocks_hash = review_resp.json()["blocks_hash"]
    rv = await client.put(
        f"/api/ocr/{exam_doc}/reviews",
        headers=admin_headers,
        json={
            "blocks_hash": blocks_hash,
            "items": [{"block_index": 0, "verdict": "replace",
                       "replacement_text": "Câu 1. Tính giới hạn của dãy"}],
        },
    )
    assert rv.status_code == 200

    r = await client.post(
        f"/api/ocr/{exam_doc}/signoff", headers=admin_headers, json={"blocks_hash": blocks_hash}
    )
    assert r.status_code == 200

    row = await conn.fetchrow(
        "SELECT markdown, effective_text, effective_text_at FROM document_content WHERE document_id = $1",
        exam_doc,
    )
    assert row["effective_text_at"] is not None
    assert "Tính giới hạn của dãy" in row["effective_text"]
    assert "Tính giới hạn của dãy" not in row["markdown"]


async def _send_edit(client, headers, edit: str, doc_id, blocks_hash: str, insert_id):
    """Một lần sửa qua đúng endpoint mà trang duyệt gọi."""
    if edit == "put_reviews":
        return await client.put(f"/api/ocr/{doc_id}/reviews", headers=headers, json={
            "blocks_hash": blocks_hash,
            "items": [{"block_index": 2, "verdict": "remove", "reason": "not_content"}],
        })
    if edit == "put_bai":
        return await client.put(f"/api/ocr/{doc_id}/bai", headers=headers, json={
            "blocks_hash": blocks_hash,
            "boundaries": [{"block_index": 0, "label": "Câu 1"}, {"block_index": 1, "label": "Câu 2"}],
        })
    if edit == "create_insert":
        return await client.post(f"/api/ocr/{doc_id}/inserts", headers=headers, json={
            "blocks_hash": blocks_hash, "after_block_index": 1, "text": "Câu 3. Bổ sung",
        })
    if edit == "update_insert":
        return await client.patch(f"/api/ocr/{doc_id}/inserts/{insert_id}", headers=headers, json={
            "text": "Câu 3. Sửa lại", "text_level": None,
        })
    return await client.delete(f"/api/ocr/{doc_id}/inserts/{insert_id}", headers=headers)


@pytest.mark.parametrize("edit", ["put_reviews", "put_bai", "create_insert", "update_insert", "delete_insert"])
async def test_edits_void_the_signoff(client, admin_headers, exam_doc, conn, admin_in_db, edit):
    """🚨 Chữ ký chỉ băm blocks gốc của MinerU, nên trước 17/09/2026 sửa sau khi ký vẫn để trang báo
    "Đã xác nhận" trên một nội dung admin chưa hề xác nhận — và không có nút nào để ký lại. Mọi đường sửa
    phải huỷ chữ ký, nhưng KHÔNG đụng chunk: chatbot giữ bản đã xác nhận trước cho tới lần xác nhận sau."""
    blocks_hash = await conn.fetchval(
        "SELECT md5(blocks::text) FROM document_content WHERE document_id = $1", exam_doc
    )
    insert_ids = [
        await conn.fetchval(
            "INSERT INTO document_block_inserts (document_id, after_block_index, text, blocks_hash, created_by) "
            "VALUES ($1, 1, $2, $3, $4) RETURNING id",
            exam_doc, f"Câu {n}. Chèn tay", blocks_hash, admin_in_db,
        )
        for n in (3, 4)
    ]
    await conn.execute(
        "UPDATE document_content SET reviewed_at = now(), reviewed_by = $2, reviewed_blocks_hash = $3 "
        "WHERE document_id = $1",
        exam_doc, admin_in_db, blocks_hash,
    )
    await conn.execute(
        "INSERT INTO document_chunks (document_id, course_id, doc_type, chunk_index, content, metadata) "
        "VALUES ($1, 'g-gt1', 'exam', 0, 'Câu 1. Tính tích phân', '{}'::jsonb)",
        exam_doc,
    )
    try:
        r = await _send_edit(client, admin_headers, edit, exam_doc, blocks_hash, insert_ids[0])
        assert r.status_code < 300, r.text
        assert r.json()["signoff_voided"] is True
        assert await conn.fetchval(
            "SELECT reviewed_at FROM document_content WHERE document_id = $1", exam_doc
        ) is None
        assert await conn.fetchval(
            "SELECT count(*) FROM document_chunks WHERE document_id = $1", exam_doc
        ) == 1

        # Chưa ký thì không có gì để huỷ. Xoá block chèn phải dùng block thứ hai: block đầu đã mất.
        again_id = insert_ids[1] if edit == "delete_insert" else insert_ids[0]
        again = await _send_edit(client, admin_headers, edit, exam_doc, blocks_hash, again_id)
        assert again.status_code < 300, again.text
        assert again.json()["signoff_voided"] is False
    finally:
        await conn.execute("DELETE FROM document_chunks WHERE document_id = $1", exam_doc)


# ── Tests: ranh giới BÀI (PUT /bai) ──────────────────────────────────────────


async def test_put_bai_luu_continuation(client, admin_headers, exam_doc, admin_in_db):
    """PUT /bai lưu + GET /review trả lại đúng cờ continuation (migration 053, dùng cho chồng lấn
    sách) — dù test này seed qua tài liệu exam, cờ chỉ là 1 cột bool cơ học, không phụ thuộc doc_type."""
    r = await client.get(f"/api/ocr/{exam_doc}/review", headers=admin_headers)
    blocks_hash = r.json()["blocks_hash"]

    payload = {
        "blocks_hash": blocks_hash,
        "boundaries": [
            {"block_index": 0, "insert_id": None, "label": "Câu 1", "section": None,
             "source": "manual", "dropped": False, "continuation": False},
            {"block_index": 1, "insert_id": None, "label": "Câu 1 (2)", "section": None,
             "source": "auto", "dropped": False, "continuation": True},
        ],
    }
    r = await client.put(f"/api/ocr/{exam_doc}/bai", headers=admin_headers, json=payload)
    assert r.status_code == 200

    r2 = await client.get(f"/api/ocr/{exam_doc}/review", headers=admin_headers)
    saved = {b["block_index"]: b["continuation"] for b in r2.json()["boundaries"]}
    assert saved == {0: False, 1: True}
