"""
Routes documents: list, delete, create-group — quản lý tài liệu theo môn.

Upload (POST multipart) KHÔNG test trong đây vì cần file thật và drive mock phức tạp — phạm vi
bản bàn giao (hermetic, không service). Thay vào đó test các endpoint JSON thuần: list, delete,
create-group, cùng với kiểm tra phân quyền.
"""

import datetime
import json
import logging
import uuid

import pytest

from app.embedding import EMBED_DIM, vec_literal


# ── Fixture cục bộ ─────────────────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def _rl_reset():
    """Reset rate-limit state + cache embedding câu tìm kiếm giữa các test (cả hai đều module-scope,
    sống ngoài vòng đời request nên rò rỉ giữa các test nếu không dọn)."""
    from app.ratelimit import _buckets
    from app.routes.documents import _embed_cache

    _buckets.clear()
    _embed_cache.clear()
    yield
    _buckets.clear()
    _embed_cache.clear()


_USER_ID = "00000000-0000-0000-0000-000000000002"
_USER_EMAIL = "user@test.local"


@pytest.fixture
def owner_headers(user_in_db):
    """Token user thường — để test chủ sở hữu tài liệu. Phụ thuộc `user_in_db` để đảm bảo `_USER_ID`
    có mặt thật trong bảng `users` (từ khi có `token_version`, migration 058: get_current_user tra
    DB mỗi request, token ký cho user không tồn tại trong DB sẽ bị 401).

    Cố ý PHỤ THUỘC `user_in_db` thay vì tự insert/xoá riêng: khi test dùng cả `owner_headers` lẫn
    `seed_doc` (vốn cũng phụ thuộc `user_in_db`), pytest cache chung 1 instance và đảm bảo `users`
    chỉ bị xoá SAU khi `documents.uploaded_by` trỏ vào nó đã được `seed_doc` dọn xong — tự insert/xoá
    riêng sẽ đua race về thứ tự teardown, gây ForeignKeyViolationError lúc xoá.
    """
    from app.auth import create_token

    token = create_token(_USER_ID, _USER_EMAIL, "Doc Owner", None)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def user_in_db(conn):
    """User thật trong DB — cần cho uploaded_by FK. `owner_headers` phụ thuộc fixture này để đảm
    bảo user tồn tại (xem docstring ở đó)."""
    uid = uuid.UUID(_USER_ID)
    await conn.execute(
        "INSERT INTO users (id, email, display_name, email_verified) "
        "VALUES ($1, $2, 'Doc Owner', true) ON CONFLICT (id) DO NOTHING",
        uid,
        _USER_EMAIL,
    )
    try:
        yield uid
    finally:
        await conn.execute("DELETE FROM users WHERE id = $1", uid)


@pytest.fixture
async def course_id(conn):
    """course_id hợp lệ (g-gt1) — dùng làm tham số cho list/upload."""
    cid = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    assert cid, "DB không có course g-gt1 — migration chưa chạy?"
    return cid


@pytest.fixture
async def seed_doc(conn, course_id, user_in_db):
    """Tài liệu exam đã upload (không file thật, chỉ DB record)."""
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, file_name, uploaded_by) "
        "VALUES ($1, $2, 'exam', 'test_doc.pdf', $3)",
        doc_id,
        course_id,
        user_in_db,
    )
    try:
        yield doc_id
    finally:
        await conn.execute("DELETE FROM document_groups WHERE created_by = $1", user_in_db)
        await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


# ── List documents ─────────────────────────────────────────────────────────────


async def test_list_documents_public(client, course_id, seed_doc):
    """GET /api/courses/{course_id}/documents không cần token → 200. FE hiện danh sách tài liệu."""
    r = await client.get(f"/api/courses/{course_id}/documents")
    assert r.status_code == 200
    docs = r.json()
    assert isinstance(docs, list)
    ids = [d["id"] for d in docs]
    assert str(seed_doc) in ids


async def test_list_documents_du_truong(client, course_id, seed_doc):
    """Mỗi document phải có đủ trường FE cần render. Thiếu key = FE crash."""
    r = await client.get(f"/api/courses/{course_id}/documents")
    doc = next(d for d in r.json() if d["id"] == str(seed_doc))
    required = {"id", "doc_type", "file_name", "description", "image_url", "url",
                "uploaded_at", "ocr", "is_mine", "contributors",
                "upvotes", "downvotes", "my_vote"}
    assert required.issubset(doc.keys()), f"Thiếu: {required - doc.keys()}"
async def test_list_documents_tra_approval_status(client, course_id, seed_doc):
    """FE ẩn nút gỡ trên đề đã duyệt dựa đúng vào trường này (CourseModal::DocRow). Thiếu = nút hiện
    lại và người dùng bấm vào một cổng chắc chắn trả 409."""
    r = await client.get(f"/api/courses/{course_id}/documents")
    doc = next(d for d in r.json() if d["id"] == str(seed_doc))
    assert doc["approval_status"] == "pending"


async def test_list_documents_is_mine_khach(client, course_id, seed_doc):
    """Không token → is_mine=False cho mọi doc. Lệch = khách thấy nút xoá bịa."""
    r = await client.get(f"/api/courses/{course_id}/documents")
    doc = next(d for d in r.json() if d["id"] == str(seed_doc))
    assert doc["is_mine"] is False


async def test_list_documents_is_mine_chu(client, course_id, seed_doc, owner_headers):
    """Chủ sở hữu → is_mine=True. Sai = không thấy nút xoá tài liệu mình đăng."""
    r = await client.get(f"/api/courses/{course_id}/documents", headers=owner_headers)
    doc = next(d for d in r.json() if d["id"] == str(seed_doc))
    assert doc["is_mine"] is True


async def test_list_documents_course_khong_ton_tai(client):
    """course_id bịa → 200 + list rỗng (không phải 404). FE render trang trống."""
    r = await client.get("/api/courses/nonexistent-course/documents")
    assert r.status_code == 200
    assert r.json() == []


# ── Delete document ────────────────────────────────────────────────────────────


async def test_delete_chu_so_huu(client, owner_headers, seed_doc):
    """Chủ sở hữu xoá → 200. Sai = không ai gỡ được tài liệu mình đăng."""
    r = await client.delete(f"/api/documents/{seed_doc}", headers=owner_headers)
    assert r.status_code == 200
    assert r.json()["ok"] is True


async def test_delete_khong_phai_chu(client, admin_headers, seed_doc):
    """Admin (nhưng không phải uploaded_by) → 404. Qua = ai cũng xoá được tài liệu."""
    r = await client.delete(f"/api/documents/{seed_doc}", headers=admin_headers)
    assert r.status_code == 404


async def test_delete_khong_co_token(client, seed_doc):
    """Không token → 401. Qua = khách xoá tài liệu."""
    r = await client.delete(f"/api/documents/{seed_doc}")
    assert r.status_code == 401


async def test_delete_doc_khong_ton_tai(client, owner_headers):
    """id bịa → 404 (không lộ tồn tại)."""
    r = await client.delete(f"/api/documents/{uuid.uuid4()}", headers=owner_headers)
    assert r.status_code == 404


async def test_delete_de_thi_da_duyet_bi_chan(client, conn, owner_headers, seed_doc):
    """Đề thi ĐÃ DUYỆT → 409, deleted_at phải còn NULL. Qua = mở lại vòng "đăng → được thưởng → tự gỡ
    → đăng lại": app/dedup.py chỉ so với tài liệu còn sống nên bản đăng lại không bị gắn trùng và
    được cấp thưởng lần nữa cho đúng một tệp."""
    await conn.execute("UPDATE documents SET approval_status = 'approved' WHERE id = $1", seed_doc)
    r = await client.delete(f"/api/documents/{seed_doc}", headers=owner_headers)
    assert r.status_code == 409
    con_song = await conn.fetchval("SELECT deleted_at IS NULL FROM documents WHERE id = $1", seed_doc)
    assert con_song is True


async def test_delete_de_thi_da_duyet_nguoi_la_van_404(client, conn, admin_headers, seed_doc):
    """Không phải chủ → 404 y hệt id bịa, KHÔNG phải 409. Qua = endpoint lộ cho người ngoài rằng
    "tài liệu này có thật và đã được duyệt"."""
    await conn.execute("UPDATE documents SET approval_status = 'approved' WHERE id = $1", seed_doc)
    r = await client.delete(f"/api/documents/{seed_doc}", headers=admin_headers)
    assert r.status_code == 404


async def test_delete_giao_trinh_da_duyet_van_go_duoc(client, conn, owner_headers, seed_doc):
    """Vế "đã duyệt" của khoá CHỈ áp cho 'exam'. Giáo trình đã duyệt mà KHÔNG mang thưởng vẫn rút được —
    từ Đợt 19 giáo trình có thưởng, nhưng khoá bám vào khoản thưởng còn hiệu lực chứ không vào trạng thái
    duyệt (xem `test_delete_rewarded_book_is_locked`). Đỏ = đã âm thầm khoá mọi tài liệu đã duyệt."""
    await conn.execute(
        "UPDATE documents SET doc_type = 'book', approval_status = 'approved' WHERE id = $1", seed_doc
    )
    r = await client.delete(f"/api/documents/{seed_doc}", headers=owner_headers)
    assert r.status_code == 200
    da_go = await conn.fetchval("SELECT deleted_at IS NOT NULL FROM documents WHERE id = $1", seed_doc)
    assert da_go is True


async def test_delete_de_thi_cho_duyet_van_go_duoc(client, conn, owner_headers, seed_doc):
    """Đề CHƯA duyệt vẫn rút được, và deleted_at được đặt thật (test_delete_chu_so_huu ở trên chỉ soi
    mã 200). Đỏ = người đăng mất quyền rút bài khi còn đang chờ duyệt — lúc đó chưa ai được thưởng
    nên không có lý do chặn."""
    trang_thai = await conn.fetchval("SELECT approval_status FROM documents WHERE id = $1", seed_doc)
    assert trang_thai == "pending"  # DEFAULT của cột; đổi thì mấy test trên mất ý nghĩa
    r = await client.delete(f"/api/documents/{seed_doc}", headers=owner_headers)
    assert r.status_code == 200
    da_go = await conn.fetchval("SELECT deleted_at IS NOT NULL FROM documents WHERE id = $1", seed_doc)
    assert da_go is True


async def _grant(conn, doc_id, owner, *, tokens: int, revoked: bool = False) -> None:
    """Một dòng sổ thưởng ghi thẳng — người quyết là chính chủ cho gọn khoá ngoại; route gỡ không đọc
    cột đó. Xoá tài liệu là dòng sổ đi theo (ON DELETE CASCADE)."""
    await conn.execute(
        "INSERT INTO contribution_reward_grants (document_id, user_id, granted_tokens, tags, granted_by, "
        "revoked_at, revoked_reason) VALUES ($1, $2, $3, '[]'::jsonb, $2, "
        "CASE WHEN $4 THEN now() END, CASE WHEN $4 THEN 'thu hồi' END)",
        doc_id, owner, tokens, revoked,
    )


async def test_delete_de_thi_cho_duyet_dang_mang_thuong_bi_chan(client, conn, owner_headers, seed_doc, user_in_db):
    """Đợt 14: chấp nhận kháng nghị đưa đề ĐÃ DUYỆT về 'pending' mà giữ nguyên thưởng còn hiệu lực.
    Qua = cửa kháng nghị mở lại vòng "được thưởng → tự gỡ" mà Đợt 8 đã khoá."""
    await _grant(conn, seed_doc, user_in_db, tokens=20000)
    r = await client.delete(f"/api/documents/{seed_doc}", headers=owner_headers)
    assert r.status_code == 409
    assert "đang mang thưởng" in r.json()["detail"]
    con_song = await conn.fetchval("SELECT deleted_at IS NULL FROM documents WHERE id = $1", seed_doc)
    assert con_song is True


async def test_delete_de_thi_cho_duyet_chi_co_thuong_da_thu_hoi_hoac_0_van_go_duoc(
    client, conn, owner_headers, seed_doc, user_in_db,
):
    """Khoá chỉ bám thưởng CÒN HIỆU LỰC và lớn hơn 0 — ca bị gỡ sau duyệt được khôi phục (mọi dòng đã
    thu hồi) hay ca cấp 0 thì người đăng không giữ đồng nào, không có gì để lách."""
    await _grant(conn, seed_doc, user_in_db, tokens=50000, revoked=True)
    await _grant(conn, seed_doc, user_in_db, tokens=0)
    r = await client.delete(f"/api/documents/{seed_doc}", headers=owner_headers)
    assert r.status_code == 200
    da_go = await conn.fetchval("SELECT deleted_at IS NOT NULL FROM documents WHERE id = $1", seed_doc)
    assert da_go is True


async def test_delete_rewarded_book_is_locked(client, conn, owner_headers, admin_headers, seed_doc, user_in_db):
    """Đợt 19: giáo trình/slides/notes/link cũng có thưởng, nên vòng "được thưởng → tự gỡ → đăng lại" mở
    ra cho cả chúng. Khoá bám vào khoản thưởng CÒN HIỆU LỰC, dù tài liệu thuộc loại nào.

    🚨 Người lạ vẫn phải nhận 404 chứ không phải 409. Nhánh dò 409 ghép vị từ khoá sau `uploaded_by = $2`
    bằng AND không ngoặc — hằng `_SELF_REMOVAL_LOCK_SQL` thiếu cặp ngoặc ngoài là vế OR thoát ra, và
    endpoint lộ với người ngoài rằng tài liệu có thật và đang mang thưởng."""
    await conn.execute(
        "UPDATE documents SET doc_type = 'book', approval_status = 'approved' WHERE id = $1", seed_doc
    )
    await _grant(conn, seed_doc, user_in_db, tokens=20000)

    r = await client.delete(f"/api/documents/{seed_doc}", headers=owner_headers)
    assert r.status_code == 409
    assert "đang mang thưởng" in r.json()["detail"]
    assert await conn.fetchval("SELECT deleted_at IS NULL FROM documents WHERE id = $1", seed_doc) is True

    nguoi_la = await client.delete(f"/api/documents/{seed_doc}", headers=admin_headers)
    assert nguoi_la.status_code == 404


# ── Upload link (Đợt 19) ───────────────────────────────────────────────────────


async def test_link_upload_stores_the_url_key(client, conn, owner_headers, course_id, user_in_db):
    """Link không có tệp nên không có content_hash — `url_key` là thứ duy nhất nhận ra một link đăng lại.
    Đường upload ghi khoá ngay, và lượt xếp cụm nền gộp bản đăng lại vào cụm của bản đầu."""
    ma = "1" + uuid.uuid4().hex
    ids: list = []
    try:
        for usp in ("sharing", "drive_link"):
            r = await client.post(
                "/api/documents", headers=owner_headers,
                data={"course_id": course_id, "doc_type": "link", "title": f"Link {usp}",
                      "url": f"https://drive.google.com/file/d/{ma}/view?usp={usp}"},
            )
            assert r.status_code == 200, r.text
            ids.append(uuid.UUID(r.json()["id"]))

        rows = {
            row["id"]: row
            for row in await conn.fetch(
                "SELECT id, url_key, duplicate_group_id FROM documents WHERE id = ANY($1::uuid[])", ids
            )
        }
        assert {row["url_key"] for row in rows.values()} == {f"google:{ma}"}
        assert rows[ids[1]]["duplicate_group_id"] == ids[0]
    finally:
        await conn.execute("DELETE FROM document_ocr WHERE document_id = ANY($1::uuid[])", ids)
        await conn.execute("DELETE FROM documents WHERE id = ANY($1::uuid[])", ids)


# ── Vote document ──────────────────────────────────────────────────────────────


@pytest.fixture
async def dup_doc(conn, course_id, admin_in_db, seed_doc):
    """Bản trùng content_hash với seed_doc, đăng bởi người khác (admin) — để test thứ tự theo điểm ròng."""
    await conn.execute("UPDATE documents SET content_hash = 'dup-hash-vote-test' WHERE id = $1", seed_doc)
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, file_name, uploaded_by, content_hash) "
        "VALUES ($1, $2, 'exam', 'dup_doc.pdf', $3, 'dup-hash-vote-test')",
        doc_id, course_id, admin_in_db,
    )
    try:
        yield doc_id
    finally:
        await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


async def test_vote_len_thanh_cong(client, admin_headers, admin_in_db, seed_doc):
    """Người khác (không phải chủ) bình chọn 👍 lần đầu → 200, upvotes=1, my_vote='up'."""
    r = await client.post(f"/api/documents/{seed_doc}/vote", json={"vote": "up"}, headers=admin_headers)
    assert r.status_code == 200
    assert r.json() == {"upvotes": 1, "downvotes": 0, "my_vote": "up"}


async def test_vote_bam_lai_go_phieu(client, admin_headers, admin_in_db, seed_doc):
    """Bấm lại ĐÚNG chiều đang chọn → gỡ phiếu (về trung lập), không phải lỗi."""
    await client.post(f"/api/documents/{seed_doc}/vote", json={"vote": "up"}, headers=admin_headers)
    r = await client.post(f"/api/documents/{seed_doc}/vote", json={"vote": "up"}, headers=admin_headers)
    assert r.status_code == 200
    assert r.json() == {"upvotes": 0, "downvotes": 0, "my_vote": None}


async def test_vote_doi_chieu(client, admin_headers, admin_in_db, seed_doc):
    """Bấm chiều còn lại → đổi phiếu (upsert), không cộng dồn cả hai."""
    await client.post(f"/api/documents/{seed_doc}/vote", json={"vote": "up"}, headers=admin_headers)
    r = await client.post(f"/api/documents/{seed_doc}/vote", json={"vote": "down"}, headers=admin_headers)
    assert r.status_code == 200
    assert r.json() == {"upvotes": 0, "downvotes": 1, "my_vote": "down"}


async def test_vote_tu_binh_chon_thanh_cong(client, owner_headers, seed_doc):
    """Chủ sở hữu tự bình chọn tài liệu của mình → nay được phép (200), tính vào upvotes công khai
    bình thường. Điểm dùng để xếp bản đại diện thì loại riêng (xem
    test_dedup_khong_tinh_tu_vote_vao_diem)."""
    r = await client.post(f"/api/documents/{seed_doc}/vote", json={"vote": "up"}, headers=owner_headers)
    assert r.status_code == 200
    assert r.json() == {"upvotes": 1, "downvotes": 0, "my_vote": "up"}


async def test_vote_khong_co_token(client, seed_doc):
    """Không token → 401."""
    r = await client.post(f"/api/documents/{seed_doc}/vote", json={"vote": "up"})
    assert r.status_code == 401


async def test_vote_doc_khong_ton_tai(client, admin_headers, admin_in_db):
    """document_id bịa → 404."""
    r = await client.post(f"/api/documents/{uuid.uuid4()}/vote", json={"vote": "up"}, headers=admin_headers)
    assert r.status_code == 404


async def test_vote_gia_tri_sai(client, admin_headers, admin_in_db, seed_doc):
    """vote khác 'up'/'down' → 400."""
    r = await client.post(f"/api/documents/{seed_doc}/vote", json={"vote": "meh"}, headers=admin_headers)
    assert r.status_code == 400


async def test_list_khach_thay_ban_diem_cao_hon(client, course_id, seed_doc, dup_doc, owner_headers):
    """Khách (không phải người đăng bản nào) → thấy bản có điểm ròng cao hơn, không phải bản đăng
    sớm hơn. Phiếu do chủ seed_doc bấm (không phải chủ dup_doc → không phải tự vote)."""
    r = await client.post(f"/api/documents/{dup_doc}/vote", json={"vote": "up"}, headers=owner_headers)
    assert r.status_code == 200
    r = await client.get(f"/api/courses/{course_id}/documents")
    ids = [d["id"] for d in r.json()]
    assert str(dup_doc) in ids
    assert str(seed_doc) not in ids


async def test_list_chu_van_thay_ban_cua_minh_du_diem_thap_hon(client, course_id, seed_doc, dup_doc, owner_headers):
    """Người đăng seed_doc vẫn thấy bản CỦA MÌNH dù dup_doc có điểm ròng cao hơn — CASE WHEN
    uploaded_by = viewer đứng TRƯỚC điểm ròng trong ORDER BY nên không bị điểm số ghi đè."""
    r = await client.post(f"/api/documents/{dup_doc}/vote", json={"vote": "up"}, headers=owner_headers)
    assert r.status_code == 200
    r = await client.get(f"/api/courses/{course_id}/documents", headers=owner_headers)
    ids = [d["id"] for d in r.json()]
    assert str(seed_doc) in ids
    assert str(dup_doc) not in ids


async def test_dedup_khong_tinh_tu_vote_vao_diem(client, conn, course_id, seed_doc, dup_doc, owner_headers):
    """Tự vote KHÔNG được tính vào điểm ròng chọn bản đại diện. dup_doc đăng sớm hơn seed_doc và không
    có phiếu nào; chủ seed_doc tự bình chọn 👍 bài của chính mình. Loại tự vote → 2 bản hoà điểm ròng
    (0-0) → tie-break 'đăng sớm nhất' chọn dup_doc. Nếu code lỡ tính tự vote vào điểm ròng, seed_doc sẽ
    thắng sai (1 > 0) dù đăng sau — test này bắt đúng lỗi đó."""
    await conn.execute(
        "UPDATE documents SET uploaded_at = uploaded_at - interval '1 hour' WHERE id = $1", dup_doc
    )
    r = await client.post(f"/api/documents/{seed_doc}/vote", json={"vote": "up"}, headers=owner_headers)
    assert r.status_code == 200
    r = await client.get(f"/api/courses/{course_id}/documents")
    ids = [d["id"] for d in r.json()]
    assert str(dup_doc) in ids
    assert str(seed_doc) not in ids


# ── Create document group ─────────────────────────────────────────────────────


async def test_create_group_thanh_cong(client, owner_headers, course_id, user_in_db, conn):
    """Tạo bộ (book/slides/note) → 200 + trả id. Sai = không tạo được bộ nhiều phần."""
    r = await client.post(
        "/api/document-groups",
        json={"course_id": course_id, "title": "Giáo trình Test", "doc_type": "book"},
        headers=owner_headers,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["title"] == "Giáo trình Test"
    assert body["doc_type"] == "book"
    assert body["part_count"] == 0
    # Cleanup
    await conn.execute("DELETE FROM document_groups WHERE id = $1", uuid.UUID(body["id"]))


async def test_create_group_khong_co_token(client, course_id):
    """Không token → 401."""
    r = await client.post(
        "/api/document-groups",
        json={"course_id": course_id, "title": "Test", "doc_type": "book"},
    )
    assert r.status_code == 401


async def test_create_group_ten_rong(client, owner_headers, course_id, user_in_db):
    """Tên bộ rỗng → 400. Qua = bộ không tên, sidebar hỏng."""
    r = await client.post(
        "/api/document-groups",
        json={"course_id": course_id, "title": "   ", "doc_type": "book"},
        headers=owner_headers,
    )
    assert r.status_code == 400


async def test_create_group_loai_sai(client, owner_headers, course_id, user_in_db):
    """doc_type không hợp lệ (exam) → 400. Exam không phải bộ nhiều phần."""
    r = await client.post(
        "/api/document-groups",
        json={"course_id": course_id, "title": "Test", "doc_type": "exam"},
        headers=owner_headers,
    )
    assert r.status_code == 400


async def test_create_group_course_khong_ton_tai(client, owner_headers, user_in_db):
    """course_id bịa → 400. Qua = bộ gắn vào môn ma."""
    r = await client.post(
        "/api/document-groups",
        json={"course_id": "fake-course", "title": "Test", "doc_type": "book"},
        headers=owner_headers,
    )
    assert r.status_code == 400


# ── Bảng tin (feed toàn hệ thống) ─────────────────────────────────────────────


@pytest.fixture
async def feed_docs(conn, course_id, user_in_db):
    """3 tài liệu khác doc_type (exam/book/link), uploaded_at cách nhau rõ ràng (mới nhất → cũ nhất
    là ids[2] → ids[1] → ids[0]) để test thứ tự + phân trang xác định, không lệ thuộc thời gian insert."""
    base = datetime.datetime.now(datetime.timezone.utc)
    ids = [uuid.uuid4() for _ in range(3)]
    doc_types = ["exam", "book", "link"]
    for i, (doc_id, dt) in enumerate(zip(ids, doc_types)):
        await conn.execute(
            "INSERT INTO documents (id, course_id, doc_type, file_name, url, uploaded_by, uploaded_at) "
            "VALUES ($1, $2, $3, $4, $5, $6, $7)",
            doc_id, course_id, dt,
            None if dt == "link" else f"feed_test_{i}.pdf",
            "https://drive.google.com/x" if dt == "link" else None,
            user_in_db,
            base - datetime.timedelta(minutes=(2 - i)),
        )
    try:
        yield ids
    finally:
        await conn.execute("DELETE FROM documents WHERE id = ANY($1::uuid[])", ids)


async def test_feed_khong_can_token(client, feed_docs):
    """GET /api/documents/feed không cần token → 200. Bảng tin công khai cho khách."""
    r = await client.get("/api/documents/feed")
    assert r.status_code == 200
    ids = [d["id"] for d in r.json()["documents"]]
    assert str(feed_docs[0]) in ids


async def test_feed_du_truong(client, feed_docs):
    """Mỗi bài đăng phải có đủ trường FE cần render, kể cả course/faculty lồng bên trong (feed
    không có URL môn học ngầm định như trang môn nên phải mang theo)."""
    r = await client.get("/api/documents/feed")
    doc = next(d for d in r.json()["documents"] if d["id"] == str(feed_docs[0]))
    required = {"id", "doc_type", "file_name", "description", "image_url", "url",
                "uploaded_at", "is_mine", "contributors", "upvotes", "downvotes",
                "my_vote", "course", "faculty"}
    assert required.issubset(doc.keys()), f"Thiếu: {required - doc.keys()}"
    assert doc["course"].keys() == {"id", "name", "code"}
    assert doc["faculty"].keys() == {"id", "name", "short_name", "section"}
    assert doc["faculty"]["section"] == "khoa"


async def test_feed_gom_moi_doc_type(client, feed_docs):
    """exam/book/link đều lên feed — không lọc theo doc_type."""
    r = await client.get("/api/documents/feed")
    by_id = {d["id"]: d for d in r.json()["documents"]}
    assert by_id[str(feed_docs[0])]["doc_type"] == "exam"
    assert by_id[str(feed_docs[1])]["doc_type"] == "book"
    assert by_id[str(feed_docs[2])]["doc_type"] == "link"


async def test_feed_thu_tu_moi_nhat_truoc(client, feed_docs):
    """Sắp uploaded_at giảm dần — bài mới nhất (ids[2]) đứng trước bài cũ nhất (ids[0])."""
    r = await client.get("/api/documents/feed?limit=48")
    ids = [d["id"] for d in r.json()["documents"]]
    assert ids.index(str(feed_docs[2])) < ids.index(str(feed_docs[1])) < ids.index(str(feed_docs[0]))


async def test_feed_gom_pending(client, conn, feed_docs):
    """approval_status mặc định 'pending' (DB trắng, chưa admin duyệt gì) vẫn lên feed ngay —
    khớp hành vi list_documents (không lọc theo approval_status)."""
    status = await conn.fetchval("SELECT approval_status FROM documents WHERE id = $1", feed_docs[0])
    assert status == "pending"
    r = await client.get("/api/documents/feed")
    ids = [d["id"] for d in r.json()["documents"]]
    assert str(feed_docs[0]) in ids


async def test_feed_khong_gom_da_xoa(client, conn, feed_docs):
    """Tài liệu đã soft-delete (deleted_at) → biến mất khỏi feed."""
    await conn.execute("UPDATE documents SET deleted_at = now() WHERE id = $1", feed_docs[0])
    r = await client.get("/api/documents/feed")
    ids = [d["id"] for d in r.json()["documents"]]
    assert str(feed_docs[0]) not in ids


async def test_feed_cursor_phan_trang(client, feed_docs):
    """limit=2: trang 1 có 2 bài mới nhất + next_cursor, trang 2 (dùng cursor đó) có bài còn lại —
    không trùng/thiếu, total chỉ có ở trang đầu, has_more phản ánh đúng còn bài hay hết."""
    r1 = await client.get("/api/documents/feed?limit=2")
    body1 = r1.json()
    assert len(body1["documents"]) == 2
    assert body1["has_more"] is True
    assert body1["next_cursor"] is not None
    assert body1["total"] >= 3

    r2 = await client.get("/api/documents/feed", params={"limit": 2, "cursor": body1["next_cursor"]})
    body2 = r2.json()
    assert body2["total"] is None  # chỉ tính ở lần load đầu (không cursor)

    ids_p1 = {d["id"] for d in body1["documents"]}
    ids_p2 = {d["id"] for d in body2["documents"]}
    assert ids_p1.isdisjoint(ids_p2)
    assert str(feed_docs[2]) in ids_p1  # bài mới nhất chắc chắn ở trang 1
    assert str(feed_docs[0]) in (ids_p1 | ids_p2)  # bài cũ nhất trong 3 bài chắc chắn xuất hiện đâu đó


async def test_feed_cursor_sai(client, feed_docs):
    """cursor không parse được (thiếu dấu | / timestamp hỏng / uuid hỏng) → 400, không 500."""
    r = await client.get("/api/documents/feed?cursor=abc")
    assert r.status_code == 400


async def test_feed_vote_fields(client, admin_headers, admin_in_db, feed_docs):
    """upvotes/downvotes/my_vote trên feed phản ánh đúng document_votes, giống list_documents."""
    r = await client.post(f"/api/documents/{feed_docs[0]}/vote", json={"vote": "up"}, headers=admin_headers)
    assert r.status_code == 200
    r = await client.get("/api/documents/feed", headers=admin_headers)
    doc = next(d for d in r.json()["documents"] if d["id"] == str(feed_docs[0]))
    assert doc["upvotes"] == 1
    assert doc["downvotes"] == 0
    assert doc["my_vote"] == "up"


# ── Bảng tin: tìm kiếm (param `q`) ────────────────────────────────────────────
# course_id (fixture) = 'g-gt1' → tên môn 'Giải tích 1', mã 'MAT1041' (migration 002 seed) — dùng để
# test khớp không dấu trên tên môn mà không cần tạo dữ liệu riêng.


async def test_feed_search_khong_dau(client, feed_docs):
    """Gõ không dấu ('giai tich') vẫn khớp môn 'Giải tích 1' (unaccent) — cả 3 feed_docs cùng môn này
    đều phải xuất hiện."""
    r = await client.get("/api/documents/feed", params={"q": "giai tich"})
    assert r.status_code == 200
    ids = {d["id"] for d in r.json()["documents"]}
    assert {str(i) for i in feed_docs}.issubset(ids)


async def test_feed_search_theo_ten_tai_lieu(client, feed_docs):
    """Query khớp riêng file_name (không khớp tên/mã môn) → chỉ đúng tài liệu đó, không kéo theo tài
    liệu khác cùng môn."""
    r = await client.get("/api/documents/feed", params={"q": "feed_test_1"})
    ids = {d["id"] for d in r.json()["documents"]}
    assert ids == {str(feed_docs[1])}


async def test_feed_search_khong_khop_tra_rong(client, feed_docs):
    """Query không khớp gì → documents rỗng, has_more False, total 0 (không phải null)."""
    r = await client.get("/api/documents/feed", params={"q": "khongtontaitukhoanay123"})
    body = r.json()
    assert body["documents"] == []
    assert body["has_more"] is False
    assert body["total"] == 0


async def test_feed_search_duoi_2_ky_tu_bo_qua(client, feed_docs):
    """q chỉ 1 ký tự → coi như chưa tìm, trả feed bình thường (total khớp feed không có q)."""
    r_plain = await client.get("/api/documents/feed")
    r_short_q = await client.get("/api/documents/feed", params={"q": "a"})
    assert r_short_q.json()["total"] == r_plain.json()["total"]


async def test_feed_search_ky_tu_dac_biet_khong_loi(client, feed_docs):
    """Query chứa ký tự đặc biệt của LIKE (%, _) không được làm vỡ query (500) hay hiểu nhầm thành
    wildcard khớp bừa — 'st_1' phải khớp ĐÚNG tài liệu có '_' thật trong tên ('feed_test_1'), không
    khớp thêm 'feed_test_0' (nếu escape sai, '_' sẽ khớp bất kỳ 1 ký tự nào ở vị trí đó)."""
    r = await client.get("/api/documents/feed", params={"q": "st_1"})
    assert r.status_code == 200
    ids = {d["id"] for d in r.json()["documents"]}
    assert ids == {str(feed_docs[1])}

    r_percent = await client.get("/api/documents/feed", params={"q": "50%"})
    assert r_percent.status_code == 200
    assert r_percent.json()["documents"] == []


async def test_feed_search_offset_phan_trang(client, feed_docs):
    """limit=1: trang 1 trả 1 kết quả + next_cursor là số nguyên dạng chuỗi (offset, khác 'ts|uuid' của
    feed thường); trang 2 (dùng cursor đó) ra tài liệu KHÁC, total chỉ có ở trang đầu."""
    r1 = await client.get("/api/documents/feed", params={"q": "giai tich", "limit": 1})
    body1 = r1.json()
    assert len(body1["documents"]) == 1
    assert body1["has_more"] is True
    assert body1["next_cursor"] == "1"
    assert body1["total"] is not None

    r2 = await client.get("/api/documents/feed", params={"q": "giai tich", "limit": 1, "cursor": "1"})
    body2 = r2.json()
    assert body2["total"] is None
    assert body1["documents"][0]["id"] != body2["documents"][0]["id"]


async def test_feed_search_cursor_sai(client, feed_docs):
    """Chế độ search: cursor không phải số nguyên → 400, không 500 (khác định dạng 'ts|uuid' của feed
    thường nên phải decode riêng — xem _decode_search_offset)."""
    r = await client.get("/api/documents/feed", params={"q": "giai tich", "cursor": "abc"})
    assert r.status_code == 400


# ── Bảng tin: tìm kiếm NGỮ NGHĨA (vector) ─────────────────────────────────────
# embed_query bị thay bằng hàm giả ở mọi ca — GEMINI_API_KEY trong compose test để rỗng, nên nếu có
# đường nào lọt xuống gọi API thật thì test hỏng ngay chứ không âm thầm đốt tiền (giống test_chat_search.py).

VEC_A = [0.0] * EMBED_DIM
VEC_A[0] = 1.0  # vector đơn vị cố định — giá trị không quan trọng, chỉ cần TRÙNG với chunk đã chèn


@pytest.fixture
async def chunked_doc(conn, course_id, user_in_db):
    """1 đề đã 'chunk+embed' cùng môn với course_id/feed_docs — file_name KHÔNG chứa từ khoá ngữ nghĩa
    nào (chỉ document_chunks.content mới có) để phân biệt rạch ròi khớp NGỮ NGHĨA khỏi khớp CHỮ."""
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, file_name, uploaded_by) "
        "VALUES ($1, $2, 'exam', 'de_thi_nam_2024.pdf', $3)",
        doc_id, course_id, user_in_db,
    )
    await conn.execute(
        "INSERT INTO document_chunks (document_id, course_id, doc_type, chunk_index, content, embedding, metadata) "
        # course_id ở đây là KHOÁ GỘP COALESCE(sync_group, id) (RAG.md §10.12) — 'g-gt1', KHÔNG phải
        # documents.course_id; _FEED_SEARCH_SQL không lọc theo cột này nên giá trị không ảnh hưởng test.
        "VALUES ($1, 'g-gt1', 'exam', 0, 'noi dung ve dao ham cua ham hop', $2::vector, '{}'::jsonb)",
        doc_id, vec_literal(VEC_A),
    )
    try:
        yield doc_id
    finally:
        await conn.execute("DELETE FROM document_chunks WHERE document_id = $1", doc_id)
        await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


@pytest.fixture
def gia_lap_embed_feed(monkeypatch):
    """Đếm số lần embed_query() thật sự được gọi qua /documents/feed — hàm giả LUÔN trả VEC_A (giá trị
    câu hỏi không quan trọng ở đây, chỉ cần biết kênh vector có chạy/được cache hay không)."""
    goi = []

    async def _fake(q):
        goi.append(q)
        return VEC_A

    monkeypatch.setattr("app.routes.documents.embed_query", _fake)
    return goi


@pytest.fixture
def gia_lap_embed_loi(monkeypatch):
    """embed_query giả LUÔN ném lỗi — mô phỏng Gemini quá tải/mất mạng."""
    async def _fake(q):
        raise RuntimeError("Gemini quá tải (giả lập)")

    monkeypatch.setattr("app.routes.documents.embed_query", _fake)


async def test_feed_search_ngu_nghia_khong_khop_chu(client, chunked_doc, gia_lap_embed_feed):
    """Câu tìm không khớp CHỮ nào (không có trong file_name/description/tên môn/mã môn/tên khoa) nhưng
    khớp VECTOR (embed giả trả VEC_A, trùng hướng với chunk đã chèn) → tài liệu vẫn xuất hiện — đây là
    khác biệt cốt lõi so với v1 (lexical-only)."""
    r = await client.get("/api/documents/feed", params={"q": "cau hoi khong khop chu nao ca"})
    assert r.status_code == 200
    ids = {d["id"] for d in r.json()["documents"]}
    assert str(chunked_doc) in ids
    assert gia_lap_embed_feed  # embed_query đã thực sự được gọi


async def test_feed_search_ca_2_kenh_xep_hang_cao_hon(client, feed_docs, chunked_doc, gia_lap_embed_feed):
    """Tài liệu khớp CẢ lexical (tên môn 'Giải tích 1') lẫn vector (embed giả luôn trả VEC_A, trùng
    khít embedding đã chèn → similarity=1.0, tối đa) phải xếp TRƯỚC tài liệu chỉ khớp lexical."""
    r = await client.get("/api/documents/feed", params={"q": "giai tich", "limit": 48})
    ids = [d["id"] for d in r.json()["documents"]]
    assert ids.index(str(chunked_doc)) < ids.index(str(feed_docs[0]))


async def test_feed_search_embed_loi_van_ra_ket_qua_lexical(client, feed_docs, gia_lap_embed_loi):
    """embed_query lỗi (Gemini quá tải/mất mạng) → search vẫn 200, vẫn ra đúng kết quả lexical như v1
    cũ — không lỗi 500, không mất chức năng tìm kiếm."""
    r = await client.get("/api/documents/feed", params={"q": "giai tich"})
    assert r.status_code == 200
    ids = {d["id"] for d in r.json()["documents"]}
    assert {str(i) for i in feed_docs}.issubset(ids)


async def test_feed_search_vuot_rate_limit_degrade_em(client, feed_docs, gia_lap_embed_feed, monkeypatch, caplog):
    """Vượt rate-limit công khai theo IP (60 lần/giờ) → KHÔNG trả 429 ra client, chỉ lặng lẽ rơi về
    lexical-only (giống hệt hành vi khi thiếu GEMINI_API_KEY/Gemini quá tải) — Bảng tin luôn tìm được.
    Log phải gắn tag RIÊNG (feed_search.embed_rate_limited) — không lẫn với feed_search.embed_failed
    (lỗi API Gemini thật) hay feed_search.embed_dispatch (đã thật sự gọi Gemini)."""
    monkeypatch.setattr("app.routes.documents._client_ip", lambda request: "test-ip-ratelimit")
    from app.ratelimit import enforce
    for _ in range(60):
        enforce("feedsearch:test-ip-ratelimit", 60, 3600)  # lấp đầy hạn mức trước khi gọi thật

    with caplog.at_level(logging.INFO, logger="app.gemini"):
        r = await client.get("/api/documents/feed", params={"q": "giai tich"})
    assert r.status_code == 200
    ids = {d["id"] for d in r.json()["documents"]}
    assert {str(i) for i in feed_docs}.issubset(ids)
    assert gia_lap_embed_feed == []  # đã hết hạn mức → embed_query KHÔNG được gọi

    tags = [r.message for r in caplog.records]
    assert any("feed_search.embed_rate_limited" in t for t in tags)
    assert not any("feed_search.embed_dispatch" in t or "feed_search.embed_failed" in t for t in tags)


async def test_feed_search_cache_embed_mot_lan(client, feed_docs, gia_lap_embed_feed):
    """2 lần gọi liên tiếp CÙNG q (mô phỏng cuộn 'load more' trong cùng 1 phiên tìm — xem
    useFeed.loadMore) → embed_query chỉ thực sự được gọi ĐÚNG 1 LẦN, lần sau ăn cache. limit=1 với
    q='giai tich' (khớp cả 3 feed_docs) đảm bảo trang 1 còn next_cursor để gọi trang 2."""
    q = "giai tich"
    r1 = await client.get("/api/documents/feed", params={"q": q, "limit": 1})
    assert r1.status_code == 200
    assert r1.json()["next_cursor"] is not None
    r2 = await client.get("/api/documents/feed", params={"q": q, "limit": 1, "cursor": r1.json()["next_cursor"]})
    assert r2.status_code == 200
    assert len(gia_lap_embed_feed) == 1


async def test_feed_search_log_embed_dispatch(client, feed_docs, gia_lap_embed_feed, caplog):
    """Mỗi lần embed_query() thực sự được gọi (cache miss, tốn tiền Gemini thật) phải để lại 1 dòng log
    grep được — quan sát cho vấn đề gõ dở gọi embed nhiều lần (xem business_documentation.md). Cache hit
    (lần gọi thứ 2 cùng q) KHÔNG được bắn thêm dòng log nào."""
    q = "giai tich"
    with caplog.at_level(logging.INFO, logger="app.gemini"):
        r1 = await client.get("/api/documents/feed", params={"q": q})
        assert r1.status_code == 200
        r2 = await client.get("/api/documents/feed", params={"q": q})
        assert r2.status_code == 200

    dispatch_logs = [r for r in caplog.records if "feed_search.embed_dispatch" in r.message]
    assert len(dispatch_logs) == 1
    assert len(gia_lap_embed_feed) == 1


# ── Chi tiết 1 tài liệu (trang /documents/:id) ────────────────────────────────


async def test_document_detail_du_truong(client, feed_docs):
    """GET /api/documents/{id} không cần token, trả đúng hình dạng 1 phần tử feed (course/faculty
    lồng bên trong) — FE tái dùng thẳng type RawFeedDocument cho trang chi tiết."""
    r = await client.get(f"/api/documents/{feed_docs[0]}")
    assert r.status_code == 200
    doc = r.json()["document"]
    required = {"id", "doc_type", "file_name", "description", "image_url", "url",
                "uploaded_at", "is_mine", "contributors", "upvotes", "downvotes",
                "my_vote", "course", "faculty"}
    assert required.issubset(doc.keys()), f"Thiếu: {required - doc.keys()}"
    assert doc["id"] == str(feed_docs[0])
    assert doc["doc_type"] == "exam"
    assert doc["course"].keys() == {"id", "name", "code"}
    assert doc["faculty"].keys() == {"id", "name", "short_name", "section"}
    assert doc["faculty"]["section"] == "khoa"


async def test_document_detail_khong_ton_tai(client):
    """id không tồn tại → 404, không 500."""
    r = await client.get(f"/api/documents/{uuid.uuid4()}")
    assert r.status_code == 404


async def test_document_detail_da_xoa(client, conn, feed_docs):
    """Tài liệu đã soft-delete → 404, giống hành vi biến mất khỏi feed."""
    await conn.execute("UPDATE documents SET deleted_at = now() WHERE id = $1", feed_docs[0])
    r = await client.get(f"/api/documents/{feed_docs[0]}")
    assert r.status_code == 404


async def test_document_detail_is_mine_theo_viewer(client, owner_headers, feed_docs):
    """is_mine=true khi viewer là người đăng (owner_headers ứng với user_in_db == uploaded_by của
    feed_docs), false khi khách (không token)."""
    r_owner = await client.get(f"/api/documents/{feed_docs[0]}", headers=owner_headers)
    assert r_owner.json()["document"]["is_mine"] is True

    r_guest = await client.get(f"/api/documents/{feed_docs[0]}")
    assert r_guest.json()["document"]["is_mine"] is False


async def test_document_detail_vote_fields(client, admin_headers, admin_in_db, feed_docs):
    """upvotes/downvotes/my_vote phản ánh đúng document_votes theo viewer, giống list_feed."""
    r = await client.post(f"/api/documents/{feed_docs[0]}/vote", json={"vote": "up"}, headers=admin_headers)
    assert r.status_code == 200

    r_admin = await client.get(f"/api/documents/{feed_docs[0]}", headers=admin_headers)
    doc_admin = r_admin.json()["document"]
    assert doc_admin["upvotes"] == 1
    assert doc_admin["my_vote"] == "up"

    r_guest = await client.get(f"/api/documents/{feed_docs[0]}")
    assert r_guest.json()["document"]["my_vote"] is None


# ── Thumbnail PDF ────────────────────────────────────────────────────────────


def _minimal_pdf_bytes(page_count: int = 1) -> bytes:
    """PDF `page_count` trang 200x200, hợp lệ tối thiểu (không thư viện ngoài) — đủ để pdfium render.
    Offset xref tính đúng bằng tay (không hard-code) để khỏi lệ thuộc trình đọc PDF khoan dung xref sai."""
    kids = " ".join(f"{3 + i} 0 R" for i in range(page_count))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {page_count} >>".encode(),
    ] + [b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Resources << >> >>"] * page_count
    body = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(body))
        body += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref_offset = len(body)
    body += f"xref\n0 {len(objects) + 1}\n".encode()
    body += b"0000000000 65535 f \n"
    for off in offsets:
        body += f"{off:010d} 00000 n \n".encode()
    body += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF".encode()
    return bytes(body)


async def _pdf_doc_on_disk(conn, course_id, user_in_db, page_count: int):
    """Tài liệu PDF với file THẬT trên đĩa (dưới UPLOADS_DIR, container test không mount data/uploads
    thật của dev — xem docker-compose.test.yml) — riêng cho test /thumbnail và /pages vì các endpoint
    đó đọc bytes thật để dựng ảnh qua pdfium, khác mọi test khác trong file (chỉ cần DB record)."""
    from app.config import UPLOADS_DIR

    rel_dir = "test_thumb"
    (UPLOADS_DIR / rel_dir).mkdir(parents=True, exist_ok=True)
    rel_path = f"{rel_dir}/{uuid.uuid4()}.pdf"
    abs_path = UPLOADS_DIR / rel_path
    abs_path.write_bytes(_minimal_pdf_bytes(page_count))

    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, file_name, image_path, uploaded_by) "
        "VALUES ($1, $2, 'exam', 'test_thumb.pdf', $3, $4)",
        doc_id, course_id, rel_path, user_in_db,
    )
    try:
        yield doc_id
    finally:
        await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)
        abs_path.unlink(missing_ok=True)


@pytest.fixture
async def seed_pdf_doc(conn, course_id, user_in_db):
    async for doc_id in _pdf_doc_on_disk(conn, course_id, user_in_db, 1):
        yield doc_id


@pytest.fixture
async def seed_two_page_pdf_doc(conn, course_id, user_in_db):
    async for doc_id in _pdf_doc_on_disk(conn, course_id, user_in_db, 2):
        yield doc_id


async def test_thumbnail_render_thanh_cong(client, seed_pdf_doc):
    """PDF thật trên đĩa → 200, image/jpeg, có bytes."""
    r = await client.get(f"/api/documents/{seed_pdf_doc}/thumbnail")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/jpeg"
    assert len(r.content) > 100
    assert r.content[:2] == b"\xff\xd8"  # magic bytes JPEG


async def test_thumbnail_khong_ton_tai(client):
    """document_id không tồn tại → 404, không phải 500."""
    r = await client.get(f"/api/documents/{uuid.uuid4()}/thumbnail")
    assert r.status_code == 404


async def test_thumbnail_da_xoa(client, conn, seed_pdf_doc):
    """Tài liệu đã soft-delete → 404, giống mọi nơi khác lọc deleted_at."""
    await conn.execute("UPDATE documents SET deleted_at = now() WHERE id = $1", seed_pdf_doc)
    r = await client.get(f"/api/documents/{seed_pdf_doc}/thumbnail")
    assert r.status_code == 404


async def test_thumbnail_khong_phai_pdf(client, course_id, user_in_db, conn):
    """image_path không phải .pdf (vd .jpg) → 404, không đụng tới đĩa."""
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, file_name, image_path, uploaded_by) "
        "VALUES ($1, $2, 'exam', 'test.jpg', 'somewhere/test.jpg', $3)",
        doc_id, course_id, user_in_db,
    )
    try:
        r = await client.get(f"/api/documents/{doc_id}/thumbnail")
        assert r.status_code == 404
    finally:
        await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


async def test_thumbnail_file_mat_tren_dia(client, course_id, user_in_db, conn):
    """image_path .pdf hợp lệ trong DB nhưng file không có trên đĩa → 404, không phải 500
    (FileNotFoundError phải được bắt, không để lộ ra ngoài)."""
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, file_name, image_path, uploaded_by) "
        "VALUES ($1, $2, 'exam', 'ghost.pdf', 'test_thumb/khong-ton-tai.pdf', $3)",
        doc_id, course_id, user_in_db,
    )
    try:
        r = await client.get(f"/api/documents/{doc_id}/thumbnail")
        assert r.status_code == 404
    finally:
        await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


# ── Ảnh từng trang PDF (/documents/:id trên máy cảm ứng) ──────────────────────
# Phần chọn file (tồn tại, chưa xoá, đuôi .pdf, có trên đĩa) dùng chung với /thumbnail qua
# _uploaded_pdf_source — test file mất trên đĩa ở trên đã phủ nhánh đó, ở đây không lặp lại.


async def test_pages_tra_kich_thuoc_tung_trang(client, seed_two_page_pdf_doc):
    """PDF 2 trang → 2 mục, đúng MediaBox 200x200 (point), có header cache như ảnh."""
    r = await client.get(f"/api/documents/{seed_two_page_pdf_doc}/pages")
    assert r.status_code == 200
    assert r.json() == {"pages": [{"width": 200, "height": 200}, {"width": 200, "height": 200}]}
    assert r.headers["cache-control"] == "public, max-age=3600"


async def test_page_image_trang_cuoi(client, seed_two_page_pdf_doc):
    """page_idx đếm từ 0: trang 2/2 là /pages/1 → JPEG."""
    r = await client.get(f"/api/documents/{seed_two_page_pdf_doc}/pages/1?w=400")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/jpeg"
    assert r.content[:2] == b"\xff\xd8"


async def test_page_image_ngoai_pham_vi(client, seed_two_page_pdf_doc):
    """page_idx bằng số trang → 404 (không phải 500)."""
    r = await client.get(f"/api/documents/{seed_two_page_pdf_doc}/pages/2")
    assert r.status_code == 404


async def test_pages_da_xoa(client, conn, seed_two_page_pdf_doc):
    """Tài liệu đã soft-delete → 404 ở cả danh sách trang lẫn ảnh trang."""
    await conn.execute("UPDATE documents SET deleted_at = now() WHERE id = $1", seed_two_page_pdf_doc)
    assert (await client.get(f"/api/documents/{seed_two_page_pdf_doc}/pages")).status_code == 404
    assert (await client.get(f"/api/documents/{seed_two_page_pdf_doc}/pages/0")).status_code == 404


async def test_pages_khong_phai_pdf(client, course_id, user_in_db, conn):
    """image_path không phải .pdf → 404 ở cả hai endpoint."""
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, file_name, image_path, uploaded_by) "
        "VALUES ($1, $2, 'exam', 'test.jpg', 'somewhere/test.jpg', $3)",
        doc_id, course_id, user_in_db,
    )
    try:
        assert (await client.get(f"/api/documents/{doc_id}/pages")).status_code == 404
        assert (await client.get(f"/api/documents/{doc_id}/pages/0")).status_code == 404
    finally:
        await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


# ── Kho tài liệu theo khoa (migration 079) ─────────────────────────────────────
# Môn xstk: khoa phụ trách toan-co-tin, có trong khung các ngành Hóa ⇒ học ở cả hoa-hoc, nên có hai kho:
# kho Toán và kho Hóa. Khoa vat-ly không học môn này.


@pytest.fixture
async def faculty_docs(conn):
    """6 tài liệu trên xstk chèn thẳng DB (đi qua trigger 079), kèm khoa mong đợi:
    người đăng khoa Hóa → hoa-hoc; chưa có khoa (tài khoản Google) → khoa phụ trách; khoa Vật lí
    (không học môn này) → khoa phụ trách; note đăng dưới bí danh → vẫn khoa người đăng (bí danh chỉ che
    tên, không che khoa); khoa gửi lên có học môn → giữ dù khác khoa người đăng; khoa gửi lên không học
    môn → bỏ, rơi về khoa người đăng."""
    users = {name: uuid.uuid4() for name in ("hoa", "none", "vatly")}
    for name, faculty in (("hoa", "hoa-hoc"), ("none", None), ("vatly", "vat-ly")):
        await conn.execute(
            "INSERT INTO users (id, email, display_name, faculty_id, email_verified) "
            "VALUES ($1, $2, $3, $4, true)",
            users[name], f"fac-{name}@test.local", f"Fac {name}", faculty,
        )
    cases = [
        ("hoa", "exam", None, None, "hoa-hoc"),
        ("none", "exam", None, None, "toan-co-tin"),
        ("vatly", "exam", None, None, "toan-co-tin"),
        ("hoa", "note", {"as_alias": True, "alias_name": "Ẩn danh"}, None, "hoa-hoc"),
        ("none", "exam", None, "hoa-hoc", "hoa-hoc"),
        ("hoa", "exam", None, "vat-ly", "hoa-hoc"),
    ]
    expected = {}
    for i, (name, doc_type, metadata, requested, faculty) in enumerate(cases):
        doc_id = uuid.uuid4()
        await conn.execute(
            "INSERT INTO documents (id, course_id, doc_type, file_name, uploaded_by, metadata, faculty_id) "
            "VALUES ($1, 'xstk', $2, $3, $4, $5::jsonb, $6)",
            doc_id, doc_type, f"faculty_case_{i}.pdf", users[name],
            json.dumps(metadata) if metadata else None, requested,
        )
        expected[str(doc_id)] = faculty
    try:
        yield users, expected
    finally:
        await conn.execute("DELETE FROM documents WHERE id = ANY($1::uuid[])", [uuid.UUID(d) for d in expected])
        await conn.execute("DELETE FROM documents WHERE uploaded_by = ANY($1::uuid[])", list(users.values()))
        await conn.execute("DELETE FROM document_groups WHERE created_by = ANY($1::uuid[])", list(users.values()))
        await conn.execute("DELETE FROM users WHERE id = ANY($1::uuid[])", list(users.values()))


async def test_trigger_khoa_cua_tai_lieu(conn, faculty_docs):
    """Trigger 079 quyết khoa lúc chèn, kể cả INSERT không biết cột faculty_id (test, script import)."""
    _, expected = faculty_docs
    rows = await conn.fetch(
        "SELECT id, faculty_id FROM documents WHERE id = ANY($1::uuid[])", [uuid.UUID(d) for d in expected]
    )
    assert {str(r["id"]): r["faculty_id"] for r in rows} == expected


async def test_list_documents_theo_kho_khoa(client, faculty_docs):
    """Trang môn chỉ trả kho của khoa đang xem; khoa không học môn hoặc không truyền ⇒ kho khoa phụ trách."""
    _, expected = faculty_docs

    async def pool(params):
        docs = (await client.get("/api/courses/xstk/documents", params=params)).json()
        assert all("faculty" not in d for d in docs)
        return {d["id"] for d in docs if d["id"] in expected}

    hoa = {d for d, f in expected.items() if f == "hoa-hoc"}
    toan = {d for d, f in expected.items() if f == "toan-co-tin"}
    assert hoa and toan
    assert await pool({"faculty": "hoa-hoc"}) == hoa
    assert await pool({"faculty": "toan-co-tin"}) == toan
    assert await pool({}) == toan
    assert await pool({"faculty": "vat-ly"}) == toan


async def test_feed_khoa_cua_tai_lieu(client, faculty_docs):
    """Bảng tin ghi 'Tên môn · Khoa' theo cột khoa của tài liệu, không theo khoa phụ trách của môn."""
    _, expected = faculty_docs
    docs = (await client.get("/api/documents/feed?limit=48")).json()["documents"]
    got = {d["id"]: d["faculty"]["id"] for d in docs if d["id"] in expected}
    assert got == expected


async def test_document_detail_khoa_cua_tai_lieu(client, faculty_docs):
    """Trang chi tiết đọc cùng cột với Bảng tin."""
    _, expected = faculty_docs
    for doc_id, faculty in expected.items():
        doc = (await client.get(f"/api/documents/{doc_id}")).json()["document"]
        assert doc["faculty"]["id"] == faculty, doc_id


async def test_feed_search_khop_ten_khoa_cua_tai_lieu(client, faculty_docs):
    """Tìm theo tên khoa trên Bảng tin so với khoa của tài liệu: 'Vật lí' không ra tài liệu của người
    khoa Vật lí trên môn khoa đó không học (tài liệu nằm ở kho Toán)."""
    _, expected = faculty_docs
    r = await client.get("/api/documents/feed", params={"q": "Vật lí", "limit": 48})
    body = r.json()
    ids = {d["id"] for d in body["documents"]}
    assert not ids & expected.keys()
    assert body["total"] == len(body["documents"])

    r = await client.get("/api/documents/feed", params={"q": "Hóa học", "limit": 48})
    ids = {d["id"] for d in r.json()["documents"]}
    assert {d for d, f in expected.items() if f == "hoa-hoc"} <= ids


async def test_document_groups_theo_kho_khoa(client, conn, faculty_docs):
    """Bộ mang khoa theo cùng luật với tài liệu lẻ (theo người tạo bộ); trang môn chỉ liệt kê bộ của kho
    đang xem; phần trong bộ theo khoa của bộ, bỏ qua khoa gửi lên."""
    users, _ = faculty_docs
    group_ids = {}
    for name in ("hoa", "vatly"):
        group_ids[name] = await conn.fetchval(
            "INSERT INTO document_groups (course_id, doc_type, title, created_by) "
            "VALUES ('xstk', 'book', $1, $2) RETURNING id",
            f"Bộ của {name}", users[name],
        )
    faculties = dict(await conn.fetch(
        "SELECT id, faculty_id FROM document_groups WHERE id = ANY($1::uuid[])", list(group_ids.values())
    ))
    assert faculties[group_ids["hoa"]] == "hoa-hoc"
    assert faculties[group_ids["vatly"]] == "toan-co-tin"

    async def listed(params):
        groups = (await client.get("/api/courses/xstk/document-groups", params=params)).json()
        assert all("faculty" not in g for g in groups)
        return {g["id"] for g in groups} & {str(g) for g in group_ids.values()}

    assert await listed({"faculty": "hoa-hoc"}) == {str(group_ids["hoa"])}
    assert await listed({}) == {str(group_ids["vatly"])}

    part_faculty = await conn.fetchval(
        "INSERT INTO documents (course_id, doc_type, file_name, uploaded_by, group_id, part_order, faculty_id) "
        "VALUES ('xstk', 'book', 'phan-1.pdf', $1, $2, 1, 'toan-co-tin') RETURNING faculty_id",
        users["none"], group_ids["hoa"],
    )
    assert part_faculty == "hoa-hoc"


async def _post_link(client, headers, faculty_id, title="Đề cương XSTK"):
    data = {"course_id": "xstk", "doc_type": "link", "url": "https://example.com/de-cuong-xstk", "title": title}
    if faculty_id is not None:
        data["faculty_id"] = faculty_id
    r = await client.post("/api/documents", data=data, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


async def test_upload_chon_kho_khoa(client, conn, owner_headers):
    """Form gửi khoa có học môn ⇒ đăng vào kho đó; khoa không học môn ⇒ người đăng chưa có khoa nên rơi
    về khoa phụ trách."""
    try:
        hoa = await _post_link(client, owner_headers, "hoa-hoc")
        assert hoa["faculty_id"] == "hoa-hoc"
        stray = await _post_link(client, owner_headers, "vat-ly", title="Link lạc khoa")
        assert stray["faculty_id"] == "toan-co-tin"

        hoa_ids = {d["id"] for d in (await client.get("/api/courses/xstk/documents", params={"faculty": "hoa-hoc"})).json()}
        toan_ids = {d["id"] for d in (await client.get("/api/courses/xstk/documents")).json()}
        assert hoa["id"] in hoa_ids and hoa["id"] not in toan_ids
        assert stray["id"] in toan_ids and stray["id"] not in hoa_ids
    finally:
        await conn.execute("DELETE FROM documents WHERE uploaded_by = $1 AND course_id = 'xstk'", uuid.UUID(_USER_ID))


async def test_upload_cung_link_hai_kho(client, conn, owner_headers):
    """Cùng một tài liệu đăng ở hai kho: hiện ở cả hai, tên không bị đánh số vì kho kia; thưởng vẫn tính là
    trùng (cùng cụm, dedup.py không xét khoa). Đăng lần nữa trong cùng kho thì mới đánh số ' (1)'."""
    try:
        hoa = await _post_link(client, owner_headers, "hoa-hoc")
        toan = await _post_link(client, owner_headers, "toan-co-tin")
        assert hoa["file_name"] == toan["file_name"] == "Đề cương XSTK"

        for faculty, doc in (("hoa-hoc", hoa), ("toan-co-tin", toan)):
            ids = {d["id"] for d in (await client.get("/api/courses/xstk/documents", params={"faculty": faculty})).json()}
            assert doc["id"] in ids

        groups = dict(await conn.fetch(
            "SELECT id, duplicate_group_id FROM documents WHERE id = ANY($1::uuid[])",
            [uuid.UUID(hoa["id"]), uuid.UUID(toan["id"])],
        ))
        assert len(set(groups.values())) == 1

        again = await _post_link(client, owner_headers, "hoa-hoc")
        assert again["file_name"] == "Đề cương XSTK (1)"
    finally:
        await conn.execute("DELETE FROM documents WHERE uploaded_by = $1 AND course_id = 'xstk'", uuid.UUID(_USER_ID))


async def test_create_group_chon_kho_khoa(client, conn, owner_headers):
    """Tạo bộ kèm khoa: khoa có học môn ⇒ giữ; không học ⇒ người tạo chưa có khoa nên về khoa phụ trách."""
    try:
        for requested, faculty in (("hoa-hoc", "hoa-hoc"), ("vat-ly", "toan-co-tin"), (None, "toan-co-tin")):
            r = await client.post(
                "/api/document-groups",
                json={"course_id": "xstk", "title": f"Bộ {requested}", "doc_type": "book", "faculty_id": requested},
                headers=owner_headers,
            )
            assert r.status_code == 200, r.text
            assert r.json()["faculty_id"] == faculty, requested
    finally:
        await conn.execute("DELETE FROM document_groups WHERE created_by = $1 AND course_id = 'xstk'", uuid.UUID(_USER_ID))


# ── Môn ẩn "Ngoài danh mục" (migration 089) ───────────────────────────────────


@pytest.fixture
async def outside_doc(conn, user_in_db):
    """Đề nằm ở môn ẩn 'Ngoài danh mục' — chỉ script nạp/admin đặt được (ghi thẳng DB như script nạp),
    kèm tên môn in trên đề ở metadata.display_subject."""
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, file_name, metadata, uploaded_by) "
        "VALUES ($1, 'ngoai-danh-muc', 'exam', 'Đa dạng sinh học - outside_test.pdf', $2::jsonb, $3)",
        doc_id, json.dumps({"display_subject": "Đa dạng sinh học"}), user_in_db,
    )
    try:
        yield doc_id
    finally:
        await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


async def test_feed_hien_de_mon_an(client, outside_doc):
    """Đề ngoài danh mục vẫn lên Bảng tin; faculty.section = 'an' để FE hiện tên môn in trên đề thay vì nút
    mở kho môn (không có kho nào để mở)."""
    docs = {d["id"]: d for d in (await client.get("/api/documents/feed")).json()["documents"]}
    doc = docs[str(outside_doc)]
    assert doc["faculty"]["section"] == "an"
    assert doc["course"]["id"] == "ngoai-danh-muc"
    assert doc["metadata"]["display_subject"] == "Đa dạng sinh học"


async def test_feed_search_tim_thay_de_mon_an(client, outside_doc):
    """Tìm theo tên môn in trên đề (nằm trong tên tệp) ra đề ngoài danh mục, kèm section 'an'."""
    r = await client.get("/api/documents/feed", params={"q": "da dang sinh hoc"})
    docs = {d["id"]: d for d in r.json()["documents"]}
    assert docs[str(outside_doc)]["faculty"]["section"] == "an"


async def test_document_detail_de_mon_an(client, outside_doc):
    """Trang chi tiết mở được đề ngoài danh mục, cùng section 'an' như Bảng tin."""
    r = await client.get(f"/api/documents/{outside_doc}")
    assert r.status_code == 200
    assert r.json()["document"]["faculty"]["section"] == "an"


async def test_upload_vao_mon_an_bi_chan(client, conn, owner_headers, user_in_db):
    """Người dùng không đăng được vào môn ẩn: báo như môn không tồn tại, không ghi dòng nào."""
    r = await client.post(
        "/api/documents", headers=owner_headers,
        data={"course_id": "ngoai-danh-muc", "doc_type": "link", "title": "Link ngoài danh mục",
              "url": "https://drive.google.com/file/d/1outsidecatalogtest/view"},
    )
    assert r.status_code == 400
    assert r.json()["detail"] == "Môn học không tồn tại."
    assert not await conn.fetchval(
        "SELECT 1 FROM documents WHERE course_id = 'ngoai-danh-muc' AND uploaded_by = $1", user_in_db
    )


async def test_create_group_vao_mon_an_bi_chan(client, owner_headers, user_in_db):
    """Tạo bộ ở môn ẩn → 400, cùng lỗi như course_id bịa."""
    r = await client.post(
        "/api/document-groups",
        json={"course_id": "ngoai-danh-muc", "title": "Bộ ngoài danh mục", "doc_type": "book"},
        headers=owner_headers,
    )
    assert r.status_code == 400
    assert r.json()["detail"] == "Môn học không tồn tại."
