"""
Routes admin: GET /admin/stats — thống kê tổng quan cho trang quản trị.
Routes admin/approval: gate 'admin xác nhận tay' cho việc tính điểm đóng góp sau này (CHƯA làm ở đây,
chỉ ghi trạng thái duyệt — xem migration local_055, app/routes/admin.py).

Endpoint chạy nhiều subquery trên bảng users + documents. Sai = số liệu admin nhìn thấy lệch,
hoặc tệ hơn: endpoint crash vì query SQL lỗi trên DB trắng.
"""

import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app import budget, contribution_reward, dedup, reward_rubric
from app.academic_year import ky_cua, nam_hoc_cua
from app.link_key import link_key

from tests.conftest import ADMIN_ID, USER_ID

# Mức cao nhất của trục OCR. Từ Đợt 17 trục này là nhãn admin chọn, nên mọi ca kỳ vọng đủ điểm phải gửi
# kèm nó — thiếu nó thì mức đề xuất là None, và một lỗi 400 có thể đến từ luật "chưa có mức đề xuất"
# thay vì từ đúng luật mà test định khoá.
OCR_BEST = "ocr_gan_nhu_khong_sua"


async def test_stats_khong_co_token(client):
    """Không token → 401. Lộ thống kê cho khách = rủi ro thông tin."""
    r = await client.get("/api/admin/stats")
    assert r.status_code in (401, 403)


async def test_stats_user_thuong_bi_chan(client, user_headers):
    """User thường → 403 (require_admin chặn). Qua = ai cũng xem được thống kê."""
    r = await client.get("/api/admin/stats", headers=user_headers)
    assert r.status_code == 403


async def test_stats_admin_tra_du_truong(client, admin_headers):
    """Admin → 200 + response có ĐỦ các key FE cần. Thiếu key = FE crash."""
    r = await client.get("/api/admin/stats", headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    expected_keys = {
        "total_users",
        "new_users_this_month",
        "total_documents",
        "new_documents_this_month",
        "contributors",
        "user_distribution",
        "doc_distribution",
        "monthly",
        "top_contributors",
    }
    assert expected_keys.issubset(body.keys()), f"Thiếu key: {expected_keys - body.keys()}"
    # Trên DB trắng, số liệu phải ≥ 0 (không crash, không trả NULL)
    assert body["total_users"] >= 0
    assert body["total_documents"] >= 0
    assert isinstance(body["monthly"], list)
    assert isinstance(body["top_contributors"], list)


async def test_stats_doc_distribution_du_loai(client, admin_headers):
    """doc_distribution phải có đủ mọi loại tài liệu chuẩn — FE render biểu đồ theo key."""
    r = await client.get("/api/admin/stats", headers=admin_headers)
    dist = r.json()["doc_distribution"]
    for dt in ("exam", "book", "slides", "note", "link", "other"):
        assert dt in dist, f"Thiếu loại '{dt}' trong doc_distribution"
        assert isinstance(dist[dt], int)


async def test_stats_dem_nguoi_dung_va_nguoi_dong_gop_moi(client, admin_headers, conn, cleanup_docs):
    """Thêm một người dùng và một tài liệu họ đăng ⇒ tổng người dùng, người mới trong tháng, người đóng góp
    và mốc tháng hiện tại đều tăng đúng 1, và họ có mặt trong top người đóng góp."""
    truoc = (await client.get("/api/admin/stats", headers=admin_headers)).json()

    uid = uuid.uuid4()
    await conn.execute(
        "INSERT INTO users (id, email, display_name, email_verified) "
        "VALUES ($1, 'thong-ke@test.local', 'Người Thống Kê', true)",
        uid,
    )
    try:
        doc_id = await _seed_doc(conn, doc_type="book", metadata={"title": "Sách test"})
        cleanup_docs.append(doc_id)
        await conn.execute("UPDATE documents SET uploaded_by = $2 WHERE id = $1", doc_id, uid)

        sau = (await client.get("/api/admin/stats", headers=admin_headers)).json()
        for key in ("total_users", "new_users_this_month", "contributors", "total_documents"):
            assert sau[key] == truoc[key] + 1, key
        assert sau["monthly"][-1]["users"] == truoc["monthly"][-1]["users"] + 1
        assert [m["users"] for m in sau["monthly"][:-1]] == [m["users"] for m in truoc["monthly"][:-1]]
        assert str(uid) in {c["id"] for c in sau["top_contributors"]}
    finally:
        await conn.execute("UPDATE documents SET uploaded_by = NULL WHERE uploaded_by = $1", uid)
        await conn.execute("DELETE FROM users WHERE id = $1", uid)


# ── /admin/approval/* ────────────────────────────────────────────────────────


async def _seed_doc(conn, *, doc_type: str = "exam", metadata: dict | None = None) -> uuid.UUID:
    """Tài liệu tối giản (KHÔNG OCR/content) — đủ để test riêng cổng approval_status."""
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, file_name, metadata) "
        "VALUES ($1, $2, $3, 'de.pdf', $4::jsonb)",
        doc_id, course_id, doc_type, json.dumps(metadata) if metadata is not None else None,
    )
    return doc_id


@pytest.fixture
async def cleanup_docs(conn):
    ids: list[uuid.UUID] = []
    try:
        yield ids
    finally:
        for doc_id in ids:
            await conn.execute("DELETE FROM contribution_reward_grants WHERE document_id = $1", doc_id)
            await conn.execute("DELETE FROM document_ocr WHERE document_id = $1", doc_id)
            await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


async def test_approval_list_khong_co_token(client):
    r = await client.get("/api/admin/approval/documents")
    assert r.status_code in (401, 403)


async def test_approval_list_user_thuong_bi_chan(client, user_headers):
    r = await client.get("/api/admin/approval/documents", headers=user_headers)
    assert r.status_code == 403


async def test_approval_list_mac_dinh_pending(client, admin_headers, admin_in_db, conn, cleanup_docs):
    """Tài liệu mới seed mặc định 'pending' (DEFAULT cột approval_status, migration local_055) — phải
    xuất hiện trong danh sách chờ duyệt mà không cần set gì thêm."""
    doc_id = await _seed_doc(conn, doc_type="book", metadata={"autofill": {}, "title": "Sách test"})
    cleanup_docs.append(doc_id)

    r = await client.get("/api/admin/approval/documents", headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    ids = {d["id"] for d in body["documents"]}
    assert str(doc_id) in ids
    doc = next(d for d in body["documents"] if d["id"] == str(doc_id))
    assert doc["doc_type"] == "book"
    assert doc["metadata"]["title"] == "Sách test"
    assert "autofill" not in doc["metadata"]
    assert body["counts"]["pending"] >= 1


async def test_approval_list_status_khong_hop_le(client, admin_headers):
    r = await client.get("/api/admin/approval/documents?status=huh", headers=admin_headers)
    assert r.status_code == 400


async def test_approval_approve_thanh_cong(client, admin_headers, admin_in_db, conn, cleanup_docs):
    """Đường chính. Body rỗng ⇒ duyệt mà KHÔNG cấp đồng nào — từ Đợt 11 duyệt không còn tự động đồng
    nghĩa với chi tiền."""
    doc_id = await _seed_doc(conn, doc_type="exam")
    cleanup_docs.append(doc_id)
    await _sign_off_ocr(conn, doc_id)

    r = await client.post(f"/api/admin/approval/{doc_id}/approve", headers=admin_headers)
    assert r.status_code == 200

    row = await conn.fetchrow(
        "SELECT approval_status, approval_reviewed_by, approval_reviewed_at FROM documents WHERE id = $1",
        doc_id,
    )
    assert row["approval_status"] == "approved"
    assert str(row["approval_reviewed_by"]) == ADMIN_ID
    assert row["approval_reviewed_at"] is not None


async def test_approval_approve_lan_hai_tra_404(client, admin_headers, admin_in_db, conn, cleanup_docs):
    """Đã duyệt rồi mà bấm duyệt lần nữa → 404 (WHERE approval_status='pending' không khớp) — chặn
    ghi đè âm thầm approval_reviewed_by/at của lần duyệt đầu."""
    doc_id = await _seed_doc(conn, doc_type="book", metadata={"title": "Sách test"})
    cleanup_docs.append(doc_id)

    r1 = await client.post(f"/api/admin/approval/{doc_id}/approve", headers=admin_headers)
    assert r1.status_code == 200
    r2 = await client.post(f"/api/admin/approval/{doc_id}/approve", headers=admin_headers)
    assert r2.status_code == 404


async def test_approval_reject_thieu_ly_do_tra_400(client, admin_headers, admin_in_db, conn, cleanup_docs):
    doc_id = await _seed_doc(conn, doc_type="exam")
    cleanup_docs.append(doc_id)

    r = await client.post(
        f"/api/admin/approval/{doc_id}/reject", headers=admin_headers, json={"reason": "   "}
    )
    assert r.status_code == 400


async def test_approval_reject_an_luon_khoi_danh_sach_cong_khai(
    client, admin_headers, admin_in_db, conn, cleanup_docs
):
    """Từ chối phải: (1) lưu đúng lý do, (2) set deleted_at — và vì list_documents (trang công khai)
    đã lọc deleted_at IS NULL từ trước, tài liệu bị từ chối phải biến mất khỏi đó NGAY, không cần sửa
    gì thêm ở routes/documents.py."""
    doc_id = await _seed_doc(conn, doc_type="book", metadata={"title": "Sách spam"})
    cleanup_docs.append(doc_id)
    course_id = await conn.fetchval("SELECT course_id FROM documents WHERE id = $1", doc_id)

    r = await client.post(
        f"/api/admin/approval/{doc_id}/reject",
        headers=admin_headers,
        json={"reason": "Không đúng tài liệu của trường"},
    )
    assert r.status_code == 200

    row = await conn.fetchrow(
        "SELECT approval_status, approval_reject_reason, deleted_at FROM documents WHERE id = $1",
        doc_id,
    )
    assert row["approval_status"] == "rejected"
    assert row["approval_reject_reason"] == "Không đúng tài liệu của trường"
    assert row["deleted_at"] is not None

    listed = await client.get(f"/api/courses/{course_id}/documents", headers=admin_headers)
    assert listed.status_code == 200
    assert str(doc_id) not in {d["id"] for d in listed.json()}


async def test_approval_list_kem_duplicate_va_school_match(
    client, admin_headers, admin_in_db, conn, cleanup_docs
):
    """Tài liệu 'exam' có sẵn tín hiệu dedup/school_match (document_ocr) phải được trả kèm trong danh
    sách phê duyệt — mục đích chính là để admin thấy 2 cờ này ngay lúc quyết định, không phải nhảy
    sang tab 'Duyệt OCR'."""
    doc_id = await _seed_doc(conn, doc_type="exam")
    cleanup_docs.append(doc_id)
    await conn.execute(
        "INSERT INTO document_ocr (document_id, school_match, school_match_score, school_header_snippet) "
        "VALUES ($1, 'other', 0.1, 'ĐẠI HỌC BÁCH KHOA')",
        doc_id,
    )

    r = await client.get("/api/admin/approval/documents", headers=admin_headers)
    doc = next(d for d in r.json()["documents"] if d["id"] == str(doc_id))
    assert doc["school_match"]["result"] == "other"
    assert doc["school_match"]["snippet"] == "ĐẠI HỌC BÁCH KHOA"


# ── khối "Thưởng dự kiến" trên panel duyệt ───────────────────────────────────
#
# Vì sao có: bấm "Phê duyệt" một exam đủ điều kiện là CHI 50.000 token thật cho người đăng ngay trong
# cùng request (app/routes/admin.py::approve_document). Khối này cho admin thấy khoản chi TRƯỚC khi bấm.


async def _seed_exam_thuong(
    conn, *, approval_status: str = "pending", content_ocr_status: str = "done",
    school_match: str | None = "hus", content_hash: str | None = None,
    uploaded_by: str | None = USER_ID, da_go: bool = False,
) -> uuid.UUID:
    """Exam ĐỦ GIÀU để endpoint dựng được khối `thuong` — khác `_seed_doc` ở trên (tối giản, không OCR,
    không người đăng). Mặc định đạt mọi điều kiện, mỗi test chỉ override chỗ mình cần lệch.

    `academic_year`/`semester` TỰ TÍNH theo ngày nộp chứ không hardcode: cửa sổ năm học hợp lệ trôi
    theo thời gian, hardcode sẽ tự hỏng sau vài năm (cùng lý do như `_seed_exam` bên unit test)."""
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    moc = datetime.now(timezone.utc)
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, file_name, uploaded_by, uploaded_at, "
        "approval_status, content_ocr_status, content_hash, deleted_at) "
        "VALUES ($1, $2, 'exam', 'de.pdf', $3, $4, $5, $6, $7, $8)",
        doc_id, course_id, uuid.UUID(uploaded_by) if uploaded_by else None, moc,
        approval_status, content_ocr_status, content_hash, moc if da_go else None,
    )
    await conn.execute(
        "INSERT INTO document_ocr (document_id, school_match, academic_year_user, semester_user, "
        "exam_type_user) VALUES ($1, $2, $3, $4, 'Giữa kỳ')",
        doc_id, school_match, nam_hoc_cua(moc.date()), ky_cua(moc.date()),
    )
    return doc_id


async def _vao_cum(conn, doc_id, dau_cum) -> None:
    """Đặt `doc_id` vào cụm trùng của `dau_cum` — thay cho cú UPDATE con trỏ mà các test trước Đợt
    12.5 dùng. Ghi thẳng nhãn thay vì gọi `dedup.gop_cum` vì các test này chỉ cần DỰNG HÌNH đầu vào,
    không kiểm phép gộp (phần đó đã có đủ ở tests/unit/test_dedup.py)."""
    await conn.execute("UPDATE documents SET duplicate_group_id = $2 WHERE id = $1", doc_id, dau_cum)


async def _cap_thuong(conn, doc_id, tokens: int = reward_rubric.MAX_TOKENS) -> None:
    """Ghi thẳng một dòng sổ, KHÔNG đi qua route — để test đọc/thu hồi độc lập với đường quyết định."""
    await conn.execute(
        "INSERT INTO contribution_reward_grants (document_id, user_id, granted_tokens, suggested_tokens) "
        "VALUES ($1, $2, $3, $3)",
        doc_id, uuid.UUID(USER_ID), tokens,
    )


async def _sign_off_ocr(conn, doc_id) -> None:
    """Cho tài liệu một kết quả OCR đã được admin xác nhận duyệt xong — điều kiện BẮT BUỘC để phê
    duyệt một đề thi từ Đợt 11 (trừ khi nó mang nhãn trùng)."""
    await conn.execute(
        "INSERT INTO document_content (document_id, blocks, page_count, markdown, model_version, source) "
        "VALUES ($1, $2::jsonb, 1, 'md', 'test', 'test') ON CONFLICT (document_id) DO NOTHING",
        doc_id, json.dumps([{"type": "text", "text": "x" * 100}]),
    )
    await conn.execute(
        "UPDATE document_content SET reviewed_at = now(), reviewed_by = $2, "
        "reviewed_blocks_hash = md5(blocks::text) WHERE document_id = $1",
        doc_id, uuid.UUID(ADMIN_ID),
    )


async def _lay_doc(client, admin_headers, doc_id, status: str = "pending") -> dict:
    r = await client.get(f"/api/admin/approval/documents?status={status}", headers=admin_headers)
    assert r.status_code == 200
    return next(d for d in r.json()["documents"] if d["id"] == str(doc_id))


async def test_thuong_du_kien_chua_day_du_khi_chua_tick_truc_chat_luong(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Trục "chất lượng tài liệu" chỉ admin nhìn ảnh mới tick được, nên panel vừa mở KHÔNG có mức đề
    xuất — cố ý, để nó không hiện một con số giả vờ đầy đủ."""
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)

    t = (await _lay_doc(client, admin_headers, doc_id))["thuong"]
    # `da_doi_goi_y_ai` đi kèm vì fixture ghi metadata vào lớp _user — nhãn đó trọng số 0.
    assert "moi" in t["tags_goi_y"]
    assert t["du_kien"]["score"] is None
    assert t["du_kien"]["tokens"] is None
    assert t["da_cap"] is None


async def test_thuong_chan_duyet_khi_chua_sign_off_ocr(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)

    t = (await _lay_doc(client, admin_headers, doc_id))["thuong"]
    assert t["ocr_signoff"] == "chua_ocr"
    assert t["chan_duyet"] == ["ocr_chua_xong"]


async def test_signed_off_exam_is_unblocked_but_waits_for_admin_labels(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Duyệt OCR xong ⇒ hết chặn phê duyệt. Nhưng từ Đợt 17 sign-off KHÔNG sinh ra điểm trục 3 nữa:
    máy không tick trục chất lượng lẫn trục OCR, nên panel vừa mở vẫn chờ admin chọn cả hai."""
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)
    await _sign_off_ocr(conn, doc_id)

    t = (await _lay_doc(client, admin_headers, doc_id))["thuong"]
    assert t["ocr_signoff"] == "xong"
    assert t["chan_duyet"] == []
    assert t["du_kien"]["score"] is None
    assert t["du_kien"]["breakdown"]["thieu"] == ["chat_luong", "ocr"]
    assert "diem_ocr" not in t["du_kien"]


async def test_thuong_school_match_unclear_khong_con_chan_gi(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Đợt 11 hạ school_match xuống làm NHÃN. Nó đo ra 'unclear' trên 18/101 đề thật — để nó chặn
    tiền là phạt oan có hệ thống. Nhãn `school_match` vẫn còn nguyên để admin nhìn."""
    doc_id = await _seed_exam_thuong(conn, school_match="unclear")
    cleanup_docs.append(doc_id)
    await _sign_off_ocr(conn, doc_id)

    doc = await _lay_doc(client, admin_headers, doc_id)
    assert doc["school_match"]["result"] == "unclear"
    assert doc["thuong"]["chua_du_dieu_kien"] == []


async def test_thuong_ban_trung_khong_bi_chan_duyet_ocr(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """🚨 Bản trùng không cần duyệt OCR — chatbot không cần cùng một đề hai lần trong vector database.
    Đây là chỗ nối hai tab vốn không liên quan gì nhau."""
    goc = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(goc)
    moi = await _seed_exam_thuong(conn)
    cleanup_docs.append(moi)
    await _vao_cum(conn, moi, goc)

    t = (await _lay_doc(client, admin_headers, moi))["thuong"]
    assert "trung_trong_24h" in t["tags_goi_y"]
    assert t["chan_duyet"] == []
    assert t["du_kien"]["score"] is None      # vẫn chờ admin tick trục chất lượng


async def test_thuong_lo_truong_nguoi_dang_da_sua_goi_y_ai(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """`*_user IS NOT NULL` đúng bằng "người dùng đã đổi gợi ý của Gemini" — lớp _user chỉ được ghi
    khi giá trị KHÁC lớp _ocr. Nhãn không tính điểm, chỉ trỏ chỗ cần đối chiếu."""
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)

    t = (await _lay_doc(client, admin_headers, doc_id))["thuong"]
    assert "da_doi_goi_y_ai" in t["tags_goi_y"]
    assert set(t["truong_da_doi"]) == {"academic_year", "semester", "exam_type"}


async def test_thuong_da_duyet_thi_hien_so_THAT_chu_khong_hien_du_kien(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Tab 'approved': đã có quyết định thật nên dự đoán là vô nghĩa — phải hiện số đã cấp THẬT."""
    doc_id = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(doc_id)
    await _cap_thuong(conn, doc_id)

    t = (await _lay_doc(client, admin_headers, doc_id, status="approved"))["thuong"]
    assert t["da_cap"]["tong_ghi_so"] == reward_rubric.MAX_TOKENS
    assert t["da_cap"]["con_hieu_luc"] == reward_rubric.MAX_TOKENS
    assert t["da_cap"]["so_luot"] == 1
    assert t["du_kien"] is None


async def test_thuong_cong_don_nhieu_luot_quyet(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Sổ nay cộng dồn — panel phải hiện TỔNG, và kèm lịch sử từng lượt cho Đợt 14 đối chứng."""
    doc_id = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(doc_id)
    await _cap_thuong(conn, doc_id, 10_000)
    await _cap_thuong(conn, doc_id, 20_000)

    t = (await _lay_doc(client, admin_headers, doc_id, status="approved"))["thuong"]
    assert t["da_cap"]["tong_ghi_so"] == 30_000
    assert t["da_cap"]["so_luot"] == 2
    assert len(t["da_cap"]["lich_su"]) == 2


async def test_thuong_lo_ban_trung_tep_da_go_va_da_tung_thuong(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """🚨 Ca farm: đăng đề → được thưởng → TỰ GỠ → đăng lại đúng tệp đó.

    Phép so Jaccard KHÔNG nhận mọi bản đã gỡ làm ứng viên, nên vòng này chỉ lộ ra qua MÃ BĂM. Từ Đợt
    12.5 mã băm không còn là một báo cáo đứng ngoài nữa: nó TẠO CỤM thẳng, và `qua_hash` là thứ nói
    cho panel biết hàng này vào cụm bằng đường nào. Test này xanh = mục tiêu của đợt đạt."""
    h = "hash-" + uuid.uuid4().hex
    cu = await _seed_exam_thuong(conn, approval_status="approved", content_hash=h, da_go=True)
    cleanup_docs.append(cu)
    await _cap_thuong(conn, cu)

    moi = await _seed_exam_thuong(conn, content_hash=h)
    cleanup_docs.append(moi)
    # Đúng đường mà routes/documents.py::upload_document chạy ở nền ngay sau khi ghi tệp.
    await dedup.cluster_document(conn, moi)

    doc = await _lay_doc(client, admin_headers, moi)
    trung = doc["thuong"]["cum_trung"]["members"]
    assert len(trung) == 1
    assert trung[0]["id"] == str(cu)
    assert trung[0]["qua_hash"] is True
    # Trùng byte KHÔNG có phép đo nào — panel phải vẽ nhãn, không vẽ phần trăm.
    assert trung[0]["score"] is None
    assert trung[0]["da_go"] is True
    assert trung[0]["da_tung_thuong"] is True
    # Đã gỡ nhưng TỪNG XUẤT BẢN ⇒ vẫn làm mốc độ mới (Đợt 19.1): vòng farm không thoát được bằng cách tự
    # gỡ. Hai bản seed cách nhau vài mili giây nên mốc cho ra "trùng trong 24h", không phải "Đề mới".
    assert trung[0]["khong_tinh_do_moi"] is False
    assert "trung_trong_24h" in doc["thuong"]["tags_goi_y"]
    # Và nút "Tách khỏi cụm" phải TẮT: không có cờ nào để xoá khi hai tệp giống nhau từng byte.
    assert doc["thuong"]["cum_trung"]["co_ban_trung_byte"] is True


async def test_thuong_khong_tu_liet_ke_chinh_minh_vao_cum(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Cụm một mình ⇒ danh sách thành viên rỗng. Mọi tài liệu đều mang nhãn cụm (NOT NULL, mặc định
    bằng chính id nó), nên quên loại chính nó ra là MỌI tài liệu đều báo trùng."""
    doc_id = await _seed_exam_thuong(conn, content_hash="hash-" + uuid.uuid4().hex)
    cleanup_docs.append(doc_id)
    await dedup.cluster_document(conn, doc_id)

    cum = (await _lay_doc(client, admin_headers, doc_id))["thuong"]["cum_trung"]
    assert cum["members"] == []
    assert cum["toi_la_dau_cum"] is True


async def test_thuong_co_ca_o_loai_khac_nhung_chua_co_muc_de_xuat(
    client, admin_headers, admin_in_db, conn, cleanup_docs
):
    """Đợt 11 mở TẦNG CƠ CHẾ cho mọi loại tài liệu; Đợt 19 mở TẦNG GỢI Ý cho giáo trình, slides,
    notes/code và link. Giáo trình vừa mở panel đã có nhãn độ mới máy tick, nhưng CHƯA có mức đề xuất vì
    trục chất lượng bản tài liệu chỉ admin chọn được. Riêng `other` vẫn chưa có thang: `du_kien` null."""
    sach = await _seed_doc(conn, doc_type="book", metadata={"title": "Sách test"})
    khac = await _seed_doc(conn, doc_type="other")
    cleanup_docs += [sach, khac]

    t = (await _lay_doc(client, admin_headers, sach))["thuong"]
    assert t["tags_goi_y"] == ["chua_co_trong_kho"]
    assert t["truong_da_doi"] == []
    assert t["du_kien"]["tokens"] is None
    assert t["du_kien"]["breakdown"]["thieu"] == ["chat_luong"]
    assert t["chan_duyet"] == []      # loại không có hàng đợi OCR thì không bị luật OCR chặn

    t = (await _lay_doc(client, admin_headers, khac))["thuong"]
    assert t is not None
    assert t["du_kien"] is None
    assert t["tags_goi_y"] == []


async def test_nhieu_grant_tren_mot_tai_lieu_khong_nhan_ban_so_dong(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """🚨 Test này ĐẢO NGHĨA ở Đợt 11. Trước đây nó khoá "một tài liệu chỉ có một dòng grant" — nhờ
    UNIQUE(document_id) — và LEFT JOIN thẳng là an toàn. local_064 đã bỏ ràng buộc đó, nên nay hai
    dòng trên một tài liệu là HỢP LỆ và việc phải khoá là điều ngược lại: danh sách duyệt KHÔNG được
    nhân đôi dòng theo số lượt quyết."""
    doc_id = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(doc_id)
    await _cap_thuong(conn, doc_id, 10_000)
    await _cap_thuong(conn, doc_id, 20_000)

    r = await client.get("/api/admin/approval/documents?status=approved", headers=admin_headers)
    assert sum(1 for d in r.json()["documents"] if d["id"] == str(doc_id)) == 1


async def test_unapprove_thu_hoi_MOI_dong_va_cong_lai(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """`RETURNING granted_tokens` cũ chỉ trả về một dòng — admin sẽ thấy con số thu hồi nhỏ hơn sự
    thật mà không có gì báo sai."""
    doc_id = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(doc_id)
    await _cap_thuong(conn, doc_id, 10_000)
    await _cap_thuong(conn, doc_id, 20_000)

    r = await client.post(
        f"/api/admin/approval/{doc_id}/unapprove", json={"reason": "Gian lận"}, headers=admin_headers
    )
    assert r.status_code == 200
    assert r.json()["thu_hoi_ghi_so"] == 30_000
    con_lai = await conn.fetchval(
        "SELECT count(*) FROM contribution_reward_grants WHERE document_id = $1 AND revoked_at IS NULL",
        doc_id,
    )
    assert con_lai == 0


# -- POST /admin/approval/{id}/unapprove -- huy duyet + thu hoi grant (Dot 9, 28/08/2026) ----------
# Trước đợt này `approval_status` rời 'approved' là KHÔNG có đường nào, và sau Đợt 8 thì đề thi đã
# duyệt cũng không ai gỡ được. Mỗi test dưới đây khoá đúng một quyết định nghiệp vụ đã chốt.

async def test_unapprove_user_thuong_bi_chan(client, user_headers):
    r = await client.post(
        f"/api/admin/approval/{uuid.uuid4()}/unapprove", json={"reason": "x"}, headers=user_headers
    )
    assert r.status_code == 403


async def test_unapprove_ha_tai_lieu_va_thu_hoi_grant(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Đường chính: tài liệu về 'rejected' + bị ẩn, grant có dấu thu hồi, kho về đúng mức trước khi cấp."""
    doc_id = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(doc_id)
    truoc = await budget.kho_con_lai(conn, USER_ID)
    await _cap_thuong(conn, doc_id)
    assert await budget.kho_con_lai(conn, USER_ID) == truoc + reward_rubric.MAX_TOKENS

    r = await client.post(
        f"/api/admin/approval/{doc_id}/unapprove", json={"reason": "Đề copy của người khác"},
        headers=admin_headers,
    )
    assert r.status_code == 200
    assert r.json()["thu_hoi_ghi_so"] == reward_rubric.MAX_TOKENS

    doc = await conn.fetchrow(
        "SELECT approval_status, deleted_at, approval_reject_reason, approval_reviewed_by "
        "FROM documents WHERE id = $1", doc_id,
    )
    assert doc["approval_status"] == "rejected"
    assert doc["deleted_at"] is not None
    assert doc["approval_reject_reason"] == "Đề copy của người khác"
    assert str(doc["approval_reviewed_by"]) == ADMIN_ID

    grant = await conn.fetchrow(
        "SELECT granted_tokens, revoked_at, revoked_by, revoked_reason "
        "FROM contribution_reward_grants WHERE document_id = $1", doc_id,
    )
    # KHÔNG xoá dòng, KHÔNG sửa granted_tokens — sổ chỉ ghi thêm.
    assert grant["granted_tokens"] == reward_rubric.MAX_TOKENS
    assert grant["revoked_at"] is not None
    assert str(grant["revoked_by"]) == ADMIN_ID
    assert grant["revoked_reason"] == "Đề copy của người khác"

    assert await budget.kho_con_lai(conn, USER_ID) == truoc


async def test_unapprove_turns_spent_reward_into_debt(
    client, admin_headers, admin_in_db, user_headers, user_in_db, conn, cleanup_docs
):
    """Đợt 18.2 (thay quyết định (a) 28/08/2026): thu hồi ĐUỔI THEO token đã tiêu.

    Phần chưa tiêu biến mất, phần đã tiêu thành nợ — số dư kho âm ngay sau khi huỷ duyệt — và lần đọc hạn
    mức kế tiếp của người đăng trừ nợ đó vào miễn phí kỳ còn trống."""
    assert await budget.kho_con_lai(conn, USER_ID) == 0, "kho phải sạch trước test này"
    assert (await budget.da_dung_ky(conn, USER_ID))["da_dung"] == 0, "miễn phí kỳ phải sạch trước test này"
    doc_id = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(doc_id)
    await _cap_thuong(conn, doc_id)

    da_tieu = reward_rubric.MAX_TOKENS * 3 // 5
    answer_id = uuid.uuid4()
    try:
        # Phải có lượt chat đi kèm dòng tiêu kho: miễn phí kỳ đã dùng = token chat − phần kho gánh, nên một
        # dòng tiêu kho trơ trọi kéo con số đó âm rồi bị kẹp về 0, nuốt mất phần trả nợ.
        await conn.execute(
            "INSERT INTO chat_answers (id, user_id, query, used_vector, mode, prompt_tokens) "
            "VALUES ($1, $2, 'test', false, 'generate', $3)",
            answer_id, uuid.UUID(USER_ID), da_tieu,
        )
        await budget.ghi_kho_tru(conn, USER_ID, answer_id, da_tieu)
        assert await budget.kho_con_lai(conn, USER_ID) == reward_rubric.MAX_TOKENS - da_tieu

        r = await client.post(
            f"/api/admin/approval/{doc_id}/unapprove", json={"reason": "Duyệt nhầm"},
            headers=admin_headers,
        )
        assert r.status_code == 200
        assert r.json()["thu_hoi_ghi_so"] == reward_rubric.MAX_TOKENS
        assert await budget.kho_con_lai(conn, USER_ID) == -da_tieu

        han_muc = (await client.get("/api/chat/budget/me", headers=user_headers)).json()
        assert han_muc["thuong"]["so_du"] == 0
        assert han_muc["ky"]["con_lai"] == budget.NGAN_SACH_NGUOI_KY - da_tieu
    finally:
        await conn.execute("DELETE FROM reward_debt_repayments WHERE user_id = $1", uuid.UUID(USER_ID))
        await conn.execute("DELETE FROM contribution_reward_spend WHERE user_id = $1", uuid.UUID(USER_ID))
        await conn.execute("DELETE FROM chat_answers WHERE id = $1", answer_id)


async def test_unapprove_tai_lieu_pending_thi_404(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Chỉ chạy trên 'approved'. Tài liệu chờ duyệt đã có nút Từ chối riêng."""
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)

    r = await client.post(
        f"/api/admin/approval/{doc_id}/unapprove", json={"reason": "x"}, headers=admin_headers
    )
    assert r.status_code == 404
    assert await conn.fetchval("SELECT approval_status FROM documents WHERE id = $1", doc_id) == "pending"


async def test_unapprove_thieu_ly_do_thi_400(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Lý do bắt buộc, cùng khuôn reject_document — nó được ghi vào cả hai bảng nên không được rỗng."""
    doc_id = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(doc_id)

    r = await client.post(
        f"/api/admin/approval/{doc_id}/unapprove", json={"reason": "   "}, headers=admin_headers
    )
    assert r.status_code == 400
    assert await conn.fetchval("SELECT approval_status FROM documents WHERE id = $1", doc_id) == "approved"


async def test_unapprove_hai_lan_thi_lan_hai_404(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Bấm lại không được thu hồi chồng — `revoked_at` phải giữ nguyên mốc lần đầu."""
    doc_id = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(doc_id)
    await _cap_thuong(conn, doc_id)

    r1 = await client.post(
        f"/api/admin/approval/{doc_id}/unapprove", json={"reason": "lần 1"}, headers=admin_headers
    )
    assert r1.status_code == 200
    moc_dau = await conn.fetchval(
        "SELECT revoked_at FROM contribution_reward_grants WHERE document_id = $1", doc_id
    )

    r2 = await client.post(
        f"/api/admin/approval/{doc_id}/unapprove", json={"reason": "lần 2"}, headers=admin_headers
    )
    assert r2.status_code == 404
    assert await conn.fetchval(
        "SELECT revoked_at FROM contribution_reward_grants WHERE document_id = $1", doc_id
    ) == moc_dau


async def test_unapprove_tai_lieu_chua_tung_thuong_van_thanh_cong(
    client, admin_headers, admin_in_db, conn, cleanup_docs
):
    """Không có grant để thu hồi là HỢP LỆ, không phải lỗi: giáo trình/note không có khái niệm thưởng."""
    doc_id = await _seed_doc(conn, doc_type="book", metadata={"title": "Sách test"})
    cleanup_docs.append(doc_id)
    await conn.execute("UPDATE documents SET approval_status = 'approved' WHERE id = $1", doc_id)

    r = await client.post(
        f"/api/admin/approval/{doc_id}/unapprove", json={"reason": "Sai bản quyền"},
        headers=admin_headers,
    )
    assert r.status_code == 200
    assert r.json()["thu_hoi_ghi_so"] == 0
    assert await conn.fetchval("SELECT approval_status FROM documents WHERE id = $1", doc_id) == "rejected"


async def test_unapprove_giu_moc_go_goc(client, admin_headers, admin_in_db, conn, cleanup_docs):
    """Tài liệu chủ đã tự gỡ TRƯỚC đó: huỷ duyệt không được ghi đè `deleted_at` bằng mốc mới."""
    doc_id = await _seed_doc(conn, doc_type="book", metadata={"title": "Sách test"})
    cleanup_docs.append(doc_id)
    moc_go = await conn.fetchval(
        "UPDATE documents SET approval_status = 'approved', deleted_at = now() - interval '3 days' "
        "WHERE id = $1 RETURNING deleted_at", doc_id,
    )

    r = await client.post(
        f"/api/admin/approval/{doc_id}/unapprove", json={"reason": "x"}, headers=admin_headers
    )
    assert r.status_code == 200
    assert await conn.fetchval("SELECT deleted_at FROM documents WHERE id = $1", doc_id) == moc_go


async def test_unapprove_panel_hien_da_thu_hoi(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Panel không được nói dối: sau thu hồi, tab 'rejected' phải lộ `revoked_at`, nếu không admin vẫn
    đọc thành 'đã cấp 50.000 token' cho một khoản không còn giá trị."""
    doc_id = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(doc_id)
    await _cap_thuong(conn, doc_id)
    da_cap_truoc = (await _lay_doc(client, admin_headers, doc_id, "approved"))["thuong"]["da_cap"]
    assert da_cap_truoc["co_thu_hoi"] is False
    assert da_cap_truoc["con_hieu_luc"] == reward_rubric.MAX_TOKENS

    r = await client.post(
        f"/api/admin/approval/{doc_id}/unapprove", json={"reason": "Gian lận"}, headers=admin_headers
    )
    assert r.status_code == 200

    da_cap = (await _lay_doc(client, admin_headers, doc_id, "rejected"))["thuong"]["da_cap"]
    assert da_cap["co_thu_hoi"] is True
    assert da_cap["con_hieu_luc"] == 0
    # Số GHI SỔ giữ nguyên, chỉ thêm dấu thu hồi — sổ chỉ ghi thêm, không ghi đè.
    assert da_cap["tong_ghi_so"] == reward_rubric.MAX_TOKENS


async def test_cum_trung_lo_ca_co_thuong_da_thu_hoi(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """`da_tung_thuong` giữ nghĩa LỊCH SỬ (đã từng được cấp) kể cả sau thu hồi — cảnh báo 'duyệt tiếp là
    thưởng lần nữa cho cùng một tệp' vẫn đúng. `thuong_da_thu_hoi` là cờ riêng để khỏi đọc nhầm."""
    h = "hash-" + uuid.uuid4().hex
    cu = await _seed_exam_thuong(conn, approval_status="approved", content_hash=h)
    cleanup_docs.append(cu)
    await _cap_thuong(conn, cu)
    moi = await _seed_exam_thuong(conn, content_hash=h)
    cleanup_docs.append(moi)

    r = await client.post(
        f"/api/admin/approval/{cu}/unapprove", json={"reason": "Gian lận"}, headers=admin_headers
    )
    assert r.status_code == 200
    await dedup.cluster_document(conn, moi)

    trung = (await _lay_doc(client, admin_headers, moi))["thuong"]["cum_trung"]["members"]
    ban_cu = next(x for x in trung if x["id"] == str(cu))
    assert ban_cu["da_tung_thuong"] is True
    assert ban_cu["thuong_da_thu_hoi"] is True


# ── Đợt 10 (29/08/2026): dấu unapproved_at + cờ of_da_go trên khối `duplicate` ─────────────────
#
# Huỷ duyệt phải để lại DẤU, nếu không app/dedup.py quên mất tài liệu vừa bị hạ và bản chụp lại được
# thưởng lần nữa. Và khối `duplicate` phải nói ra bản gốc đã bị gỡ, vì từ đợt này nó mới là khối hay
# trỏ vào tài liệu không còn nằm trong danh sách nào.


async def test_unapprove_dong_dau_unapproved_at(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Dấu "từng được xuất bản rồi bị rút xuống" — vị từ chính của nhánh (B) trong dedup.

    KHÔNG suy ra được từ approval_status='rejected': reject_document (pending → rejected) ghi đúng bộ
    cột đó, mà ca đó ("ảnh mờ quá, chụp lại đi") là ca lành phải được tha."""
    doc_id = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(doc_id)
    assert await conn.fetchval("SELECT unapproved_at FROM documents WHERE id = $1", doc_id) is None

    r = await client.post(
        f"/api/admin/approval/{doc_id}/unapprove", json={"reason": "Gian lận"}, headers=admin_headers
    )
    assert r.status_code == 200
    assert await conn.fetchval("SELECT unapproved_at FROM documents WHERE id = $1", doc_id) is not None


async def test_reject_khong_dong_dau_unapproved_at(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """ĐỐI CHỨNG: từ chối một tài liệu đang CHỜ DUYỆT không được đóng dấu.

    Nếu dấu này cũng bật ở đây thì ca "admin bảo chụp lại rõ hơn" sẽ bị dedup bắt trùng và người đăng
    nhận 0 token — đúng lớp oan mà Đợt 10 cố ý bảo vệ."""
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)

    r = await client.post(
        f"/api/admin/approval/{doc_id}/reject", json={"reason": "Ảnh mờ, chụp lại giúp"},
        headers=admin_headers,
    )
    assert r.status_code == 200
    doc = await conn.fetchrow(
        "SELECT approval_status, deleted_at, unapproved_at FROM documents WHERE id = $1", doc_id
    )
    assert doc["approval_status"] == "rejected"
    assert doc["deleted_at"] is not None          # vẫn bị ẩn như cũ
    assert doc["unapproved_at"] is None           # nhưng KHÔNG mang dấu


async def test_unapprove_hai_lan_giu_dau_lan_dau(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """COALESCE giữ mốc đầu tiên, cùng nếp với deleted_at."""
    doc_id = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(doc_id)

    assert (await client.post(
        f"/api/admin/approval/{doc_id}/unapprove", json={"reason": "lần 1"}, headers=admin_headers
    )).status_code == 200
    moc_dau = await conn.fetchval("SELECT unapproved_at FROM documents WHERE id = $1", doc_id)

    assert (await client.post(
        f"/api/admin/approval/{doc_id}/unapprove", json={"reason": "lần 2"}, headers=admin_headers
    )).status_code == 404
    assert await conn.fetchval("SELECT unapproved_at FROM documents WHERE id = $1", doc_id) == moc_dau


async def test_panel_duyet_lo_ban_goc_da_bi_go(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """`da_go`: thành viên bị nêu tên có thể KHÔNG nằm trong danh sách nào (mọi tab đều lọc
    deleted_at).

    Thiếu cờ này thì admin được bảo đi đối chiếu với một tệp không tìm thấy ở đâu cả, rồi kết luận
    nhầm là dữ liệu hỏng.

    Cũng khoá luôn quy tắc vẽ phần trăm: `matched_document_id` của tài liệu đang mở trỏ ĐÚNG vào bản
    này ⇒ được in điểm. Hai bản không trùng byte nên không có nhãn hash."""
    goc = await _seed_exam_thuong(conn, approval_status="approved", da_go=True)
    cleanup_docs.append(goc)
    moi = await _seed_exam_thuong(conn)
    cleanup_docs.append(moi)
    await conn.execute(
        "UPDATE document_ocr SET matched_document_id = $2, duplicate_score = 0.91, "
        "is_duplicate_suspect = true WHERE document_id = $1",
        moi, goc,
    )
    await _vao_cum(conn, moi, goc)

    members = (await _lay_doc(client, admin_headers, moi))["thuong"]["cum_trung"]["members"]
    assert len(members) == 1
    assert members[0]["id"] == str(goc)
    assert members[0]["da_go"] is True
    assert members[0]["qua_hash"] is False
    assert members[0]["score"] == pytest.approx(0.91)


async def test_panel_duyet_ban_goc_con_song_thi_khong_bao_da_go(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """ĐỐI CHỨNG cho test trên — cờ phải phản ánh sự thật, không phải luôn bật."""
    goc = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(goc)
    moi = await _seed_exam_thuong(conn)
    cleanup_docs.append(moi)
    await conn.execute(
        "UPDATE document_ocr SET matched_document_id = $2, duplicate_score = 0.91, "
        "is_duplicate_suspect = true WHERE document_id = $1",
        moi, goc,
    )
    await _vao_cum(conn, moi, goc)

    members = (await _lay_doc(client, admin_headers, moi))["thuong"]["cum_trung"]["members"]
    assert members[0]["da_go"] is False


# ── Đợt 11 (09/09/2026): admin cầm quyền quyết thưởng ─────────────────────────
#
# Cú lật của đợt: trước đây một cú bấm "Phê duyệt" vừa đưa tài liệu vào thư viện VỪA tự chi 50.000
# token theo cây quyết định cứng. Mỗi test dưới đây khoá đúng một mảnh của cơ chế mới.


async def test_rubric_tra_du_bon_truc_va_tran(client, admin_headers):
    """FE dựng panel TỪ ĐÂY, không giữ bản sao — trọng số còn là số tạm và sẽ chỉnh bằng .env.

    Từ Đợt 19 thang đi theo loại tài liệu. Loại vắng khỏi `theo_loai` (`other`) là loại chưa có thang."""
    r = await client.get("/api/admin/approval/reward-rubric", headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert set(body["theo_loai"]) == {"exam", "book", "slides", "note", "link"}
    khoa = {t["key"] for t in body["theo_loai"]["exam"]["truc"]}
    assert {"do_moi", "chat_luong", "ocr", "metadata", "chan"} <= khoa
    assert body["theo_loai"]["exam"]["tran_tokens"] == reward_rubric.MAX_TOKENS
    assert body["theo_loai"]["book"]["tran_tokens"] == reward_rubric.BOOK_SLIDES_MAX_TOKENS
    assert body["theo_loai"]["link"]["tran_tokens"] == reward_rubric.NOTE_LINK_MAX_TOKENS
    assert {t["key"] for t in body["theo_loai"]["book"]["truc"]} == {"do_moi", "chat_luong", "giam", "chan"}
    assert body["tran_mac_dinh"] == reward_rubric.MAX_TOKENS
    assert body["ma_chan_duyet"] == list(contribution_reward.MA_CHAN_DUYET)


async def test_rubric_tra_tags_chan_de_fe_to_mau_theo_ban_chat(client, admin_headers):
    """Bộ chặn KHÔNG suy ra được từ cấu trúc trục: `trung_ngoai_24h` hiện ở trục độ mới nhưng chặn y
    như bốn nhãn ở trục "Chặn thưởng". Không trả tập này thì FE lại phải giữ bản sao từ vựng, đúng
    thứ mà endpoint rubric sinh ra để tránh."""
    r = await client.get("/api/admin/approval/reward-rubric", headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    # Hợp của mọi loại (Đợt 19): `da_co_trong_kho` cũng đứng ở trục độ mới mà vẫn chặn.
    assert set(body["tags_chan"]) == reward_rubric.ALL_BLOCKING_TAGS
    assert reward_rubric.TAGS_CHAN <= set(body["tags_chan"])

    do_moi = next(t for t in body["theo_loai"]["exam"]["truc"] if t["key"] == "do_moi")
    assert "trung_ngoai_24h" in {t["key"] for t in do_moi["tags"]}
    do_moi_sach = next(t for t in body["theo_loai"]["book"]["truc"] if t["key"] == "do_moi")
    assert "da_co_trong_kho" in {t["key"] for t in do_moi_sach["tags"]} & set(body["tags_chan"])


async def test_rubric_returns_duplicate_tags_and_admin_picked_ocr_axis(client, admin_headers):
    """FE khoá ba ô trục OCR khi tài liệu là bản trùng — tập nhãn trùng phải đến từ đây, không từ một
    bản sao từ vựng ở FE. Và trục OCR giờ là ba ô admin chọn, không còn là con số máy đo."""
    r = await client.get("/api/admin/approval/reward-rubric", headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert set(body["tags_trung"]) == reward_rubric.TAGS_TRUNG

    ocr = next(t for t in body["theo_loai"]["exam"]["truc"] if t["key"] == "ocr")
    assert ocr["kieu"] == "chon_mot"
    assert ocr["ai_tick"] == "admin"
    assert {t["key"] for t in ocr["tags"]} == reward_rubric.TAGS_OCR


async def test_rubric_user_thuong_bi_chan(client, user_headers):
    r = await client.get("/api/admin/approval/reward-rubric", headers=user_headers)
    assert r.status_code == 403


async def test_preview_tinh_o_backend(client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs):
    """🚨 Công thức chỉ được sống ở MỘT chỗ. Hai bản sao sẽ trôi ra khỏi nhau rồi panel hứa một đằng
    cấp một nẻo — đúng cái bẫy mà đường cấp cũ đã tránh được."""
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)
    await _sign_off_ocr(conn, doc_id)

    r = await client.post(
        f"/api/admin/approval/{doc_id}/reward-preview",
        json={"tags": ["moi", "ro_rang", OCR_BEST]}, headers=admin_headers,
    )
    assert r.status_code == 200
    assert r.json()["score"] == 1.0
    assert r.json()["suggested_tokens"] == reward_rubric.MAX_TOKENS


async def test_preview_doi_tag_thi_doi_so(client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs):
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)
    await _sign_off_ocr(conn, doc_id)

    async def _xem(tags):
        r = await client.post(
            f"/api/admin/approval/{doc_id}/reward-preview", json={"tags": tags}, headers=admin_headers
        )
        return r.json()["suggested_tokens"]

    cao = await _xem(["moi", "ro_rang", OCR_BEST])
    assert cao == reward_rubric.MAX_TOKENS
    assert await _xem(["moi", "cat_cup_thieu_trang", OCR_BEST]) < cao
    sua_it = await _xem(["moi", "ro_rang", "ocr_sua_it"])
    assert await _xem(["moi", "ro_rang", "ocr_sua_nhieu"]) < sua_it < cao
    assert await _xem(["moi", "ro_rang", "khong_phai_de_that"]) == 0


async def test_preview_tag_la_thi_400(client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs):
    """Nuốt mã lạ thì một lỗi gõ ở FE âm thầm biến thành 'không tick gì', tức hạ điểm người đóng góp
    mà không ai biết."""
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)

    r = await client.post(
        f"/api/admin/approval/{doc_id}/reward-preview",
        json={"tags": ["moi", "tag_bia_dat"]}, headers=admin_headers,
    )
    assert r.status_code == 400


async def test_approve_ghi_ca_muc_de_xuat_lan_muc_thuc_cap(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)
    await _sign_off_ocr(conn, doc_id)

    r = await client.post(
        f"/api/admin/approval/{doc_id}/approve", headers=admin_headers,
        json={"tags": ["moi", "ro_rang", OCR_BEST], "granted_tokens": reward_rubric.MAX_TOKENS},
    )
    assert r.status_code == 200
    assert r.json()["suggested_tokens"] == reward_rubric.MAX_TOKENS

    dong = await conn.fetchrow(
        "SELECT granted_tokens, suggested_tokens, score, tags, granted_by "
        "FROM contribution_reward_grants WHERE document_id = $1", doc_id,
    )
    assert dong["granted_tokens"] == reward_rubric.MAX_TOKENS
    assert dong["suggested_tokens"] == reward_rubric.MAX_TOKENS
    assert float(dong["score"]) == 1.0
    assert json.loads(dong["tags"]) == ["moi", OCR_BEST, "ro_rang"]
    assert str(dong["granted_by"]) == ADMIN_ID


async def test_approve_khong_nhan_muc_de_xuat_do_client_gui(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """🚨 Gửi kèm `suggested_tokens` giả là né được luật bắt buộc giải thích. Backend tính lại từ
    `tags`, và trường lạ trong body bị bỏ qua."""
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)
    await _sign_off_ocr(conn, doc_id)

    r = await client.post(
        f"/api/admin/approval/{doc_id}/approve", headers=admin_headers,
        json={"tags": ["moi", "ro_rang", OCR_BEST], "granted_tokens": 1000, "suggested_tokens": 1000},
    )
    assert r.status_code == 400
    assert await conn.fetchval(
        "SELECT approval_status FROM documents WHERE id = $1", doc_id
    ) == "pending", "400 phải cuốn theo cả cú duyệt — cùng một transaction"


async def test_approve_bat_buoc_giai_thich_khi_lech_muc_de_xuat(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)
    await _sign_off_ocr(conn, doc_id)
    duong_dan = f"/api/admin/approval/{doc_id}/approve"

    thieu = await client.post(
        duong_dan, headers=admin_headers,
        json={"tags": ["moi", "ro_rang", OCR_BEST], "granted_tokens": 20000},
    )
    assert thieu.status_code == 400

    co = await client.post(
        duong_dan, headers=admin_headers,
        json={"tags": ["moi", "ro_rang", OCR_BEST], "granted_tokens": 20000,
              "approval_message": "Đề trùng phần lớn với một đề đã có"},
    )
    assert co.status_code == 200
    assert await conn.fetchval(
        "SELECT approval_message FROM contribution_reward_grants WHERE document_id = $1", doc_id
    ) == "Đề trùng phần lớn với một đề đã có"


async def test_preview_tinh_lai_chan_duyet_theo_con_tro_dang_chon(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """🚨 Danh sách tính `chan_duyet` MỘT LẦN bằng tag máy tick sẵn, mà nhãn trùng lại là lối thoát
    của luật "đề thi phải duyệt OCR trước khi phê duyệt".

    Từ Đợt 12, thứ bật/tắt lối thoát đó là CỤM TRÙNG chứ không còn là ô tick (trục độ mới nay suy ra
    từ cụm). Admin bấm "Tách khỏi cụm" ⇒ luật OCR bật lại NGAY trong cùng lượt xem trước. Không trả
    con số mới ở đây thì FE vẫn cầm con số cũ, nút Phê duyệt sáng lên rồi ăn thẳng một lỗi 400 mà
    admin không hiểu vì sao."""
    goc = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(goc)
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)
    await _vao_cum(conn, doc_id, goc)
    duong_dan = f"/api/admin/approval/{doc_id}/reward-preview"

    # Chưa sign-off OCR, NHƯNG đang nằm trong một cụm trùng ⇒ được miễn, không chặn.
    co_trung = await client.post(duong_dan, json={"tags": ["ro_rang"]}, headers=admin_headers)
    assert co_trung.status_code == 200
    assert co_trung.json()["chan_duyet"] == []

    # Tách khỏi cụm ⇒ luật OCR bật lại NGAY trong cùng lượt xem trước.
    khong_trung = await client.post(
        duong_dan, json={"tags": ["ro_rang"], "duplicate_of": None}, headers=admin_headers,
    )
    assert khong_trung.status_code == 200
    # Fixture chưa có `document_content` nên trạng thái là 'chua_ocr' — mã nào cũng được, điều test
    # khoá là luật OCR BẬT LẠI ngay khi tài liệu rời cụm.
    assert khong_trung.json()["chan_duyet"] == ["ocr_chua_xong"]

    # 🚨 CHỐT CHẶN CHO `_thu_gop_cum`: xem trước KHÔNG ĐƯỢC GHI. `dedup.gop_cum`/`tach_khoi_cum` là
    # câu UPDATE, nên một cú xem trước gọi nhầm sang hàm chốt là âm thầm sửa dữ liệu trong khi
    # endpoint hứa "không ghi gì". Thiếu test này thì lỗi đó không có gì bắt được.
    assert await conn.fetchval(
        "SELECT duplicate_group_id FROM documents WHERE id = $1", doc_id
    ) == goc


async def test_approve_chua_cham_xong_ma_van_chi_tien_thi_phai_giai_thich(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """🚨 Lỗ này để hở là luật "cấp lệch phải ghi lý do" tự thủng.

    Chưa tick trục chất lượng ⇒ `de_xuat` là None ⇒ điều kiện `de_xuat is not None` của luật kia luôn
    sai ⇒ admin cấp trọn trần mà không phải viết một chữ nào. Trước 10/09/2026 lỗ này bị chính cái
    khoá nút ở FE che mất; gỡ khoá đó ra là nó lộ thẳng lên giao diện."""
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)
    await _sign_off_ocr(conn, doc_id)
    duong_dan = f"/api/admin/approval/{doc_id}/approve"

    # Chỉ có nhãn độ mới, KHÔNG có nhãn chất lượng ⇒ chưa chấm xong.
    thieu = await client.post(
        duong_dan, headers=admin_headers,
        json={"tags": ["moi"], "granted_tokens": reward_rubric.MAX_TOKENS},
    )
    assert thieu.status_code == 400

    co = await client.post(
        duong_dan, headers=admin_headers,
        json={"tags": ["moi"], "granted_tokens": reward_rubric.MAX_TOKENS,
              "approval_message": "Ảnh mờ chưa chấm được nhưng đề hiếm, cấp trước"},
    )
    assert co.status_code == 200


async def test_approve_chua_cham_xong_ma_khong_chi_tien_thi_van_duyet_duoc(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Từ Đợt 11 bấm Phê duyệt KHÔNG còn là chi tiền, nên "máy chưa tính nổi mức đề xuất" không phải
    lý do cấm duyệt. Cấp 0 đồng thì cũng không có gì để giải thích."""
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)
    await _sign_off_ocr(conn, doc_id)

    r = await client.post(
        f"/api/admin/approval/{doc_id}/approve", headers=admin_headers, json={"tags": ["moi"]},
    )
    assert r.status_code == 200
    assert await conn.fetchval(
        "SELECT approval_status FROM documents WHERE id = $1", doc_id
    ) == "approved"


async def test_approve_dung_muc_de_xuat_thi_khong_doi_giai_thich(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)
    await _sign_off_ocr(conn, doc_id)

    r = await client.post(
        f"/api/admin/approval/{doc_id}/approve", headers=admin_headers,
        json={"tags": ["moi", "ro_rang", OCR_BEST], "granted_tokens": reward_rubric.MAX_TOKENS},
    )
    assert r.status_code == 200


async def test_approve_without_ocr_label_needs_a_message(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Đợt 17: sign-off xong KHÔNG còn tự cho trục 3 một con số. Admin tick đủ độ mới + chất lượng mà
    quên chọn mức OCR thì vẫn là "chưa chấm xong" — cấp trọn trần lúc đó phải ghi lý do, y như khi
    thiếu trục chất lượng."""
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)
    await _sign_off_ocr(conn, doc_id)

    r = await client.post(
        f"/api/admin/approval/{doc_id}/approve", headers=admin_headers,
        json={"tags": ["moi", "ro_rang"], "granted_tokens": reward_rubric.MAX_TOKENS},
    )
    assert r.status_code == 400
    assert "Chưa có mức đề xuất" in r.json()["detail"]
    assert await conn.fetchval(
        "SELECT approval_status FROM documents WHERE id = $1", doc_id
    ) == "pending"


async def test_approve_loai_chua_co_de_xuat_thi_khong_doi_giai_thich(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Loại `other` chưa có thang ⇒ không có gì để lệch ⇒ không đòi message. Từ Đợt 19 giáo trình/slides/
    notes/link đã có thang và chịu luật đó — xem `test_book_off_suggestion_needs_a_message`."""
    doc_id = await _seed_doc(conn, doc_type="other")
    cleanup_docs.append(doc_id)
    await conn.execute(
        "UPDATE documents SET uploaded_by = $2 WHERE id = $1", doc_id, uuid.UUID(USER_ID)
    )

    r = await client.post(
        f"/api/admin/approval/{doc_id}/approve", headers=admin_headers,
        json={"granted_tokens": 25000},
    )
    assert r.status_code == 200
    assert await conn.fetchval(
        "SELECT granted_tokens FROM contribution_reward_grants WHERE document_id = $1", doc_id
    ) == 25000


async def test_approve_vuot_tran_thi_400(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Sổ append-only và không có đường hạ mức, nên trần là lưới DUY NHẤT chặn lỗi gõ thừa số 0."""
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)
    await _sign_off_ocr(conn, doc_id)

    r = await client.post(
        f"/api/admin/approval/{doc_id}/approve", headers=admin_headers,
        json={"tags": ["moi", "ro_rang"], "granted_tokens": reward_rubric.MAX_TOKENS * 10,
              "approval_message": "gõ nhầm"},
    )
    assert r.status_code == 400
    assert await conn.fetchval(
        "SELECT approval_status FROM documents WHERE id = $1", doc_id
    ) == "pending"


async def test_approve_chan_khi_chua_sign_off_ocr(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)

    r = await client.post(
        f"/api/admin/approval/{doc_id}/approve", headers=admin_headers,
        json={"tags": ["moi", "ro_rang"], "granted_tokens": 0},
    )
    assert r.status_code == 400
    assert await conn.fetchval(
        "SELECT approval_status FROM documents WHERE id = $1", doc_id
    ) == "pending"


async def test_stale_signoff_still_blocks_approval(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Ký duyệt OCR xong rồi nội dung đổi (OCR lại) ⇒ chữ ký hết hiệu lực, phê duyệt bị chặn lại.

    Trước Đợt 17 ca 'stale' còn một lưới ở tests/unit/test_ocr_quality.py, qua phép đo điểm OCR. Phép đo
    đã bị xoá cùng file test đó, nên lưới đặt lại đúng vào đường đang chặn thật — kể cả khi admin đã
    chọn đủ nhãn."""
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)
    await _sign_off_ocr(conn, doc_id)
    await conn.execute(
        "UPDATE document_content SET blocks = $2::jsonb WHERE document_id = $1",
        doc_id, json.dumps([{"type": "text", "text": "Nội dung MỚI sau khi OCR lại"}]),
    )

    t = (await _lay_doc(client, admin_headers, doc_id))["thuong"]
    assert t["ocr_signoff"] == "stale"
    assert t["chan_duyet"] == ["ocr_chua_sign_off"]

    r = await client.post(
        f"/api/admin/approval/{doc_id}/approve", headers=admin_headers,
        json={"tags": ["moi", "ro_rang", OCR_BEST], "granted_tokens": reward_rubric.MAX_TOKENS},
    )
    assert r.status_code == 400
    assert await conn.fetchval(
        "SELECT approval_status FROM documents WHERE id = $1", doc_id
    ) == "pending"


async def test_approve_khong_chan_ban_trung_du_chua_ocr(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Thủ tục đã chốt: admin lướt xuống xem có nghi trùng không TRƯỚC; trùng thì khỏi duyệt OCR."""
    goc = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(goc)
    moi = await _seed_exam_thuong(conn)
    cleanup_docs.append(moi)
    await _vao_cum(conn, moi, goc)

    r = await client.post(
        f"/api/admin/approval/{moi}/approve", headers=admin_headers,
        json={"tags": ["trung_trong_24h", "ro_rang"], "granted_tokens": 10000},
    )
    assert r.status_code == 200


async def test_duplicate_drops_ocr_label_from_preview_and_ledger(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """🚨 Đợt 17: admin chọn mức OCR RỒI mới gắn tài liệu vào cụm trùng. Bản trùng không duyệt OCR, nên
    nhãn đó là lời nhận xét về một bước chưa hề xảy ra — backend phải bỏ nó ở CẢ xem trước lẫn sổ
    thưởng. Để lọt vào sổ là thẻ người đóng góp in "nội dung nạp vào AI gần như nguyên vẹn" cho một
    đề không hề được nạp."""
    goc = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(goc)
    moi = await _seed_exam_thuong(conn)
    cleanup_docs.append(moi)
    await _vao_cum(conn, moi, goc)

    xem = await client.post(
        f"/api/admin/approval/{moi}/reward-preview", headers=admin_headers,
        json={"tags": ["ro_rang", OCR_BEST]},
    )
    assert xem.status_code == 200
    assert xem.json()["tags"] == ["ro_rang", "trung_trong_24h"]
    assert xem.json()["suggested_tokens"] == 10000

    r = await client.post(
        f"/api/admin/approval/{moi}/approve", headers=admin_headers,
        json={"tags": ["ro_rang", OCR_BEST], "granted_tokens": 10000},
    )
    assert r.status_code == 200, r.text
    assert json.loads(await conn.fetchval(
        "SELECT tags FROM contribution_reward_grants WHERE document_id = $1", moi
    )) == ["ro_rang", "trung_trong_24h"]


async def test_tach_khoi_cum_thi_ve_cum_mot_minh(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """🚨 ĐƯỜNG GỠ CỜ TRÙNG — so trùng tự động trước Đợt 12 chỉ biết ghi thêm, nên một tài liệu bị
    gắn nhầm mang cờ đó vĩnh viễn (ghi nhận từ Đợt 10).

    Từ Đợt 12 lối gỡ là nút "Tách khỏi cụm" (`duplicate_of: null`), không còn là bỏ tick nhãn độ mới
    — trục đó nay suy ra từ chính cụm. Tách cũng bật lại luật OCR, nên tài liệu phải sign-off xong
    mới duyệt được.

    `duplicate_decided_at` phải được ghi CẢ Ở CHIỀU TÁCH: rời cụm cũng là một kết luận, và không có
    dấu thì lần ký duyệt OCR kế tiếp sẽ gộp lại ngay.

    🚨 `matched_document_id` CỐ Ý KHÔNG BỊ XOÁ. Nó là BẰNG CHỨNG ("phép so đã đối chiếu tôi với đề
    nào, ra bao nhiêu"), một sự thật lịch sử mà quyết định của admin không làm sai đi. Danh tính cụm
    nằm ở `documents.duplicate_group_id`, và panel chỉ đọc bằng chứng cho những bản CÒN trong cụm."""
    goc = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(goc)
    moi = await _seed_exam_thuong(conn)
    cleanup_docs.append(moi)
    await conn.execute(
        "UPDATE document_ocr SET matched_document_id = $2, duplicate_score = 0.9, "
        "is_duplicate_suspect = true WHERE document_id = $1", moi, goc,
    )
    await _vao_cum(conn, moi, goc)
    await _sign_off_ocr(conn, moi)

    r = await client.post(
        f"/api/admin/approval/{moi}/approve", headers=admin_headers,
        json={"tags": ["ro_rang", OCR_BEST], "granted_tokens": reward_rubric.MAX_TOKENS,
              "duplicate_of": None},
    )
    assert r.status_code == 200
    assert r.json()["duplicate_group_id"] == str(moi)
    assert "moi" in r.json()["tags"]
    # Rời cụm ⇒ hết là bản trùng ⇒ nhãn OCR admin đã chọn phải được GIỮ, không bị bỏ như lúc còn trùng.
    assert OCR_BEST in r.json()["tags"]

    assert await conn.fetchval(
        "SELECT duplicate_group_id FROM documents WHERE id = $1", moi
    ) == moi
    o = await conn.fetchrow(
        "SELECT matched_document_id, is_duplicate_suspect, duplicate_decided_by, "
        "duplicate_decided_at FROM document_ocr WHERE document_id = $1", moi,
    )
    assert o["is_duplicate_suspect"] is False
    assert o["matched_document_id"] == goc
    assert str(o["duplicate_decided_by"]) == ADMIN_ID
    assert o["duplicate_decided_at"] is not None


async def test_khong_dung_vao_danh_sach_thi_giu_nguyen_cum_va_khong_dong_dau(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """ĐỐI CHỨNG: lượt duyệt KHÔNG gửi `duplicate_of` là admin không đụng vào danh sách trùng.

    Cụm giữ nguyên, và `duplicate_decided_at` phải VẪN RỖNG — đóng dấu ở đây là mọi tài liệu vừa
    duyệt đều vĩnh viễn nằm ngoài tầm của lượt so trùng tự động sau này."""
    goc = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(goc)
    moi = await _seed_exam_thuong(conn)
    cleanup_docs.append(moi)
    await _vao_cum(conn, moi, goc)

    r = await client.post(
        f"/api/admin/approval/{moi}/approve", headers=admin_headers,
        json={"tags": ["ro_rang"], "granted_tokens": 10000},
    )
    assert r.status_code == 200
    assert await conn.fetchval(
        "SELECT duplicate_group_id FROM documents WHERE id = $1", moi
    ) == goc
    assert await conn.fetchval(
        "SELECT duplicate_decided_at FROM document_ocr WHERE document_id = $1", moi
    ) is None


# ── Đợt 12 (10/09/2026): admin gắn tay đề trùng bằng UUID ────────────────────
#
# Danh sách "Tài liệu trùng" thôi làm bản báo cáo của máy và trở thành chỗ admin XÁC NHẬN. Kéo theo
# đó, trục "Độ mới" hết là ô tick: nó suy ra từ CỤM. Bảy test dưới đây khoá cả hai nửa — cú gộp hợp
# lệ, và ba phép kiểm chặn những cú gộp sẽ làm hỏng dữ liệu.
#
# 🚨 Đợt 12.5 BỎ phép kiểm thứ tư ("đề đó nộp SAU tài liệu này"): chiều nay là hệ quả của dữ liệu,
# không phải của thao tác — xem `test_gan_de_nop_sau_van_thanh_cong_va_ban_som_lam_dau_cum`.


async def _doi_uploaded_at(conn, doc_id, moc) -> None:
    await conn.execute("UPDATE documents SET uploaded_at = $2 WHERE id = $1", doc_id, moc)


async def test_gan_tay_de_trung_ghi_con_tro_va_dau_nguoi_quyet(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """🚨 NỬA CÒN THIẾU CỦA ĐỢT 11. Trước đợt này admin tick được `trung_trong_24h` và điểm đổi ngay,
    nhưng quan hệ trùng vẫn rỗng — hệ thống ghi một đằng, chấm một nẻo.

    Bản gốc nộp cách 3 ngày ⇒ nó làm ĐẦU CỤM, và cửa sổ 24h đo với nó ⇒ NGOÀI cửa sổ ⇒ nhãn chặn ⇒
    đề xuất về 0."""
    goc = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(goc)
    moi = await _seed_exam_thuong(conn)
    cleanup_docs.append(moi)
    await _doi_uploaded_at(conn, goc, datetime.now(timezone.utc) - timedelta(days=3))

    r = await client.post(
        f"/api/admin/approval/{moi}/approve", headers=admin_headers,
        json={"tags": ["ro_rang"], "granted_tokens": 0, "duplicate_of": str(goc)},
    )
    assert r.status_code == 200
    assert r.json()["duplicate_group_id"] == str(goc)
    assert "trung_ngoai_24h" in r.json()["tags"]
    assert r.json()["suggested_tokens"] == 0

    assert await conn.fetchval(
        "SELECT duplicate_group_id FROM documents WHERE id = $1", moi
    ) == goc
    o = await conn.fetchrow(
        "SELECT is_duplicate_suspect, duplicate_decided_by FROM document_ocr WHERE document_id = $1",
        moi,
    )
    assert o["is_duplicate_suspect"] is True
    assert str(o["duplicate_decided_by"]) == ADMIN_ID


async def test_gan_tay_trong_cua_so_24h_ra_muc_10000(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Bản gốc nộp sát trước ⇒ TRONG cửa sổ ⇒ mốc lịch sử 10.000 token (ảnh rõ, không cần duyệt OCR)."""
    goc = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(goc)
    moi = await _seed_exam_thuong(conn)
    cleanup_docs.append(moi)
    await _doi_uploaded_at(conn, goc, datetime.now(timezone.utc) - timedelta(hours=2))

    r = await client.post(
        f"/api/admin/approval/{moi}/reward-preview", headers=admin_headers,
        json={"tags": ["ro_rang"], "duplicate_of": str(goc)},
    )
    assert r.status_code == 200
    body = r.json()
    assert "trung_trong_24h" in body["tags"]
    assert body["suggested_tokens"] == 10000
    members = body["cum_trung"]["members"]
    assert [m["id"] for m in members] == [str(goc)]
    # Admin gắn tay thì không có phép đo nào — chỗ TRỐNG đó chính là thứ nói ra rằng hàng này là kết
    # luận của người, không phải của máy.
    assert members[0]["score"] is None
    assert members[0]["qua_hash"] is False
    # `goc` nộp trước nên nó làm đầu cụm; tài liệu đang mở thì không.
    assert members[0]["la_dau_cum"] is True
    assert body["cum_trung"]["toi_la_dau_cum"] is False


async def test_gan_de_nop_sau_van_thanh_cong_va_ban_som_lam_dau_cum(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """🚨 ĐẢO NGƯỢC test cũ (`test_gan_de_nop_sau_thi_bi_chan`), có chủ ý.

    Con trỏ cũ bắt admin tự chọn chiều, nên dán mã một đề nộp SAU là một lỗi 400 kèm câu chỉ họ sang
    panel của chính đề kia. Với cụm thì chiều là HỆ QUẢ CỦA DỮ LIỆU: `gop_cum` luôn lấy bản nộp sớm
    nhất làm đầu cụm, nên dán mã BẤT KỲ thành viên nào cũng ra đúng một kết quả.

    Đây là cải thiện thật cho admin, không phải nới lỏng — trước đó họ bị chặn rồi bị sai đi làm đúng
    cái việc mà máy tự làm được."""
    moi = await _seed_exam_thuong(conn)
    cleanup_docs.append(moi)
    nop_sau = await _seed_exam_thuong(conn)
    cleanup_docs.append(nop_sau)
    await _doi_uploaded_at(conn, nop_sau, datetime.now(timezone.utc) + timedelta(days=1))

    r = await client.post(
        f"/api/admin/approval/{moi}/reward-preview", headers=admin_headers,
        json={"tags": ["ro_rang"], "duplicate_of": str(nop_sau)},
    )
    assert r.status_code == 200
    body = r.json()
    # `moi` nộp TRƯỚC ⇒ chính nó làm đầu cụm, và trục độ mới của nó vẫn là "Đề mới".
    assert body["cum_trung"]["toi_la_dau_cum"] is True
    assert [m["id"] for m in body["cum_trung"]["members"]] == [str(nop_sau)]
    assert "moi" in body["tags"]


async def test_gan_chinh_no_thi_bi_chan(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)

    r = await client.post(
        f"/api/admin/approval/{doc_id}/reward-preview", headers=admin_headers,
        json={"tags": ["ro_rang"], "duplicate_of": str(doc_id)},
    )
    assert r.status_code == 400


async def test_gan_ma_khong_ton_tai_thi_bi_chan(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)

    r = await client.post(
        f"/api/admin/approval/{doc_id}/reward-preview", headers=admin_headers,
        json={"tags": ["ro_rang"], "duplicate_of": str(uuid.uuid4())},
    )
    assert r.status_code == 400


async def test_gan_ma_mot_thanh_vien_bat_ky_thi_vao_ca_cum(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Admin dán mã một thành viên GIỮA cụm chứ không phải bản gốc — hệ thống gộp vào CẢ CỤM, và đầu
    cụm vẫn là bản nộp sớm nhất.

    Con trỏ cũ phải "lần về đầu cụm" bằng một vòng lặp có trần (`_MAX_LAN_VE_DAU_CUM`) để giữ bất
    biến "mỗi cụm sâu đúng 1 cấp". Nay không còn đường nào để lần: nhãn LÀ đầu cụm."""
    dau_cum = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(dau_cum)
    giua = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(giua)
    moi = await _seed_exam_thuong(conn)
    cleanup_docs.append(moi)
    await _doi_uploaded_at(conn, dau_cum, datetime.now(timezone.utc) - timedelta(days=3))
    await _doi_uploaded_at(conn, giua, datetime.now(timezone.utc) - timedelta(days=2))
    await _vao_cum(conn, giua, dau_cum)

    r = await client.post(
        f"/api/admin/approval/{moi}/reward-preview", headers=admin_headers,
        json={"tags": ["ro_rang"], "duplicate_of": str(giua)},
    )
    assert r.status_code == 200
    body = r.json()
    # CẢ HAI thành viên hiện ra, không chỉ mỗi bản gốc — đó là thứ con trỏ cũ không diễn được.
    assert {m["id"] for m in body["cum_trung"]["members"]} == {str(dau_cum), str(giua)}
    assert [m["id"] for m in body["cum_trung"]["members"] if m["la_dau_cum"]] == [str(dau_cum)]
    # Cửa sổ 24h đo với ĐẦU CỤM (3 ngày trước), không với mắt xích giữa.
    assert "trung_ngoai_24h" in body["tags"]


async def test_gan_vao_ban_da_o_san_trong_cum_thi_bi_chan(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Đề kia ĐÃ nằm trong cụm của tài liệu đang mở ⇒ không có gì để gộp. Trả "xong" cho một thao tác
    không xảy ra gì là nói dối: admin sẽ tưởng mình vừa sửa được điều gì đó."""
    goc = await _seed_exam_thuong(conn)
    cleanup_docs.append(goc)
    ban_trung = await _seed_exam_thuong(conn)
    cleanup_docs.append(ban_trung)
    await _vao_cum(conn, ban_trung, goc)

    r = await client.post(
        f"/api/admin/approval/{goc}/reward-preview", headers=admin_headers,
        json={"tags": ["ro_rang"], "duplicate_of": str(ban_trung)},
    )
    assert r.status_code == 400
    assert "đã nằm sẵn" in r.json()["detail"]


async def test_backend_thang_khi_client_gui_nhan_do_moi_mau_thuan_con_tro(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """🚨 Client gửi "Đề mới" trong khi tài liệu đang nằm trong một cụm trùng — backend BỎ nhãn đó và
    tính lại từ cụm.

    Cùng lý do đã có với mức đề xuất: nhận thẳng nhãn của client là mở một đường lách. Từ Đợt 12 trục
    độ mới không còn ô tick nào, nên một mã độ mới gửi lên mà lệch cụm chỉ có thể là client cũ hoặc
    lời gọi tay."""
    goc = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(goc)
    moi = await _seed_exam_thuong(conn)
    cleanup_docs.append(moi)
    await _vao_cum(conn, moi, goc)

    r = await client.post(
        f"/api/admin/approval/{moi}/reward-preview", headers=admin_headers,
        json={"tags": ["moi", "ro_rang"]},
    )
    assert r.status_code == 200
    body = r.json()
    assert "moi" not in body["tags"]
    assert "trung_trong_24h" in body["tags"]
    # Trọn trần chỉ dành cho đề mới thật; bản trùng trong cửa sổ là 10.000.
    assert body["suggested_tokens"] == 10000


async def test_approve_khong_ro_nguoi_dang_thi_khong_cap_duoc_tien(
    client, admin_headers, admin_in_db, conn, cleanup_docs
):
    """99/116 tài liệu trong kho là bản import bằng script. Duyệt thì vẫn phải duyệt được — chặn hẳn
    là tạo một ngõ cụt không có đường ra — nhưng không có ai để nhận tiền."""
    doc_id = await _seed_doc(conn, doc_type="book", metadata={"title": "Sách test"})
    cleanup_docs.append(doc_id)

    # Có lý do kèm theo: từ Đợt 19 giáo trình có thang, nên thiếu lý do thì 400 sẽ đến từ luật "chưa có
    # mức đề xuất" chứ không từ đúng luật test này khoá.
    hong = await client.post(
        f"/api/admin/approval/{doc_id}/approve", headers=admin_headers,
        json={"granted_tokens": 10000, "approval_message": "Chương hay, cấp trước"},
    )
    assert hong.status_code == 400
    assert "Không rõ người đăng" in hong.json()["detail"]

    ok = await client.post(
        f"/api/admin/approval/{doc_id}/approve", headers=admin_headers, json={"granted_tokens": 0}
    )
    assert ok.status_code == 200
    assert await conn.fetchval(
        "SELECT count(*) FROM contribution_reward_grants WHERE document_id = $1", doc_id
    ) == 0


async def test_panel_duyet_bao_khong_ro_nguoi_dang(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Danh sách duyệt gắn mã `khong_ro_nguoi_dang` (không chặn nút duyệt) cho tài liệu không người đăng;
    xem trước thưởng ra cùng mã. Tài liệu có người đăng thì không có mã nào."""
    khong_ro = await _seed_doc(conn, doc_type="book", metadata={"title": "Sách không người đăng"})
    co_nguoi = await _seed_doc(conn, doc_type="book", metadata={"title": "Sách có người đăng"})
    cleanup_docs.extend([khong_ro, co_nguoi])
    await conn.execute("UPDATE documents SET uploaded_by = $2 WHERE id = $1", co_nguoi, user_in_db)

    doc_khong_ro = await _lay_doc(client, admin_headers, khong_ro)
    assert doc_khong_ro["uploaded_by"] is None
    assert doc_khong_ro["thuong"]["chua_du_dieu_kien"] == ["khong_ro_nguoi_dang"]
    assert doc_khong_ro["thuong"]["chan_duyet"] == []
    doc_co_nguoi = await _lay_doc(client, admin_headers, co_nguoi)
    assert doc_co_nguoi["uploaded_by"]["name"] == "Test User"
    assert doc_co_nguoi["thuong"]["chua_du_dieu_kien"] == []

    r = await client.post(
        f"/api/admin/approval/{khong_ro}/reward-preview", json={"tags": []}, headers=admin_headers
    )
    assert r.status_code == 200
    assert r.json()["chua_du_dieu_kien"] == ["khong_ro_nguoi_dang"]


async def test_approve_khong_ha_duoc_muc_da_cap(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Sổ chỉ ghi thêm và mỗi dòng là phần chênh (CHECK granted_tokens >= 0) — hạ mức không có cách
    nào biểu diễn được, nên phải chặn bằng một câu trả lời tử tế thay vì để nó nổ ở tầng DB."""
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)
    await _sign_off_ocr(conn, doc_id)
    await _cap_thuong(conn, doc_id, 30000)

    r = await client.post(
        f"/api/admin/approval/{doc_id}/approve", headers=admin_headers,
        json={"tags": ["moi", "ro_rang"], "granted_tokens": 10000, "approval_message": "hạ xuống"},
    )
    assert r.status_code == 400
    assert await conn.fetchval(
        "SELECT approval_status FROM documents WHERE id = $1", doc_id
    ) == "pending"


# ── PATCH/DELETE /admin/documents/{id}/metadata (lớp admin, migration 067) ────


def _du_bay_truong(**over) -> dict:
    """Thân request ĐỦ BẢY trường. Endpoint cố ý đòi đủ: cổng `metadata_edited_at` che cả bảy cùng
    lúc, nên gửi thiếu một trường là ngầm xoá trường đó."""
    body = {
        "subject_name": "Giải tích 1", "academic_year": "2023-2024", "semester": "Học kỳ I",
        "exam_type": "Cuối kỳ", "exam_code": "132", "duration_min": 90, "student_track": "Chuẩn",
    }
    body.update(over)
    return body


async def _metadata_tu_panel(client, admin_headers, doc_id, status="pending") -> dict:
    r = await client.get(f"/api/admin/approval/documents?status={status}", headers=admin_headers)
    assert r.status_code == 200
    for d in r.json()["documents"]:
        if d["id"] == str(doc_id):
            return d
    raise AssertionError(f"không thấy tài liệu {doc_id} trong tab {status}")


async def test_sua_metadata_user_thuong_bi_chan(client, user_headers, admin_in_db, user_in_db, conn, cleanup_docs):
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)
    r = await client.patch(f"/api/admin/documents/{doc_id}/metadata",
                           json=_du_bay_truong(), headers=user_headers)
    assert r.status_code == 403


async def test_sua_metadata_doi_gia_tri_hieu_luc(client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs):
    """Giá trị admin chốt phải là thứ panel duyệt đọc ra — nếu không thì nút Lưu không làm gì cả."""
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)
    r = await client.patch(f"/api/admin/documents/{doc_id}/metadata",
                           json=_du_bay_truong(exam_code="XYZ"), headers=admin_headers)
    assert r.status_code == 200, r.text

    doc = await _metadata_tu_panel(client, admin_headers, doc_id)
    assert doc["metadata"]["exam_code"] == "XYZ"
    assert doc["metadata"]["exam_type"] == "Cuối kỳ"      # seed để 'Giữa kỳ' ở lớp _user
    assert doc["metadata_edited_at"] is not None


async def test_sua_metadata_KHONG_bat_nhan_nguoi_dang_doi(client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs):
    """🚨 Chốt chặn quyết định "lớp thứ ba": admin sửa KHÔNG được ghi vào `{f}_user`.

    `truong_da_doi`/`da_doi_goi_y_ai` định nghĩa "NGƯỜI ĐĂNG đã đổi gợi ý AI" đúng bằng
    `{f}_user IS NOT NULL`. Ghi nhầm tầng là panel buộc tội người đăng sửa trường họ chưa đụng."""
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)
    await conn.execute(
        "UPDATE document_ocr SET academic_year_user = NULL, semester_user = NULL, "
        "exam_type_user = NULL WHERE document_id = $1", doc_id
    )
    truoc = await _metadata_tu_panel(client, admin_headers, doc_id)
    assert truoc["thuong"]["truong_da_doi"] == []

    r = await client.patch(f"/api/admin/documents/{doc_id}/metadata",
                           json=_du_bay_truong(), headers=admin_headers)
    assert r.status_code == 200

    sau = await _metadata_tu_panel(client, admin_headers, doc_id)
    assert sau["thuong"]["truong_da_doi"] == []
    assert "da_doi_goi_y_ai" not in sau["thuong"]["tags_goi_y"]
    con_tro_user = await conn.fetchrow(
        "SELECT exam_type_user, exam_code_user FROM document_ocr WHERE document_id = $1", doc_id
    )
    assert con_tro_user["exam_type_user"] is None
    assert con_tro_user["exam_code_user"] is None


async def test_xoa_mot_truong_khong_roi_nguoc_ve_lop_duoi(client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs):
    """🚨 Chốt chặn cho CỔNG CHUNG. Với COALESCE ba tầng, xoá ô rồi lưu là giá trị cũ hiện lại."""
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)
    r = await client.patch(f"/api/admin/documents/{doc_id}/metadata",
                           json=_du_bay_truong(exam_code=""), headers=admin_headers)
    assert r.status_code == 200

    doc = await _metadata_tu_panel(client, admin_headers, doc_id)
    assert doc["metadata"]["exam_code"] is None


async def test_xoa_truong_bat_buoc_gan_lai_nhan_thieu(client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs):
    """Nhãn trục metadata phải DÍNH theo dữ liệu — đó là cả lý do tồn tại của lượt này."""
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)

    r = await client.patch(f"/api/admin/documents/{doc_id}/metadata",
                           json=_du_bay_truong(semester=None), headers=admin_headers)
    assert r.status_code == 200
    assert "thieu_truong_bat_buoc" in r.json()["tags_goi_y"]
    doc = await _metadata_tu_panel(client, admin_headers, doc_id)
    assert "thieu_truong_bat_buoc" in doc["thuong"]["tags_goi_y"]

    r = await client.patch(f"/api/admin/documents/{doc_id}/metadata",
                           json=_du_bay_truong(), headers=admin_headers)
    assert r.status_code == 200
    assert "thieu_truong_bat_buoc" not in r.json()["tags_goi_y"]


async def test_sai_enum_tra_400_voi_detail_la_chuoi(client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs):
    """400 tự viết, KHÔNG để pydantic ném 422: `detail` dạng mảng thì FE dựng câu lỗi không nổi."""
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)
    r = await client.patch(f"/api/admin/documents/{doc_id}/metadata",
                           json=_du_bay_truong(semester="HK1"), headers=admin_headers)
    assert r.status_code == 400
    assert isinstance(r.json()["detail"], str)


async def test_chuan_hoa_cach_viet_enum_va_nam_hoc(client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs):
    """Kho đang có 'Cuối Kỳ' lẫn 'Cuối kỳ' và '2023 - 2024' lẫn '2023-2024'; chuỗi lệch làm bộ lọc
    truy hồi âm thầm rụng tài liệu. Mỗi lượt admin lưu phải là một lượt dọn."""
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)
    r = await client.patch(
        f"/api/admin/documents/{doc_id}/metadata",
        json=_du_bay_truong(exam_type="cuối KỲ", academic_year="2023 - 2024"),
        headers=admin_headers,
    )
    assert r.status_code == 200
    doc = await _metadata_tu_panel(client, admin_headers, doc_id)
    assert doc["metadata"]["exam_type"] == "Cuối kỳ"
    assert doc["metadata"]["academic_year"] == "2023-2024"


async def test_nam_hoc_ngoai_cua_so_van_khai_duoc(client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs):
    """🚨 Cửa sổ 5 năm là luật CHẤM ĐIỂM (nhãn `de_cu`), không phải luật hợp lệ. Chặn ở endpoint là
    admin không khai nổi sự thật của một đề năm 2019 — đúng phần kho cần dọn nhất."""
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)
    r = await client.patch(f"/api/admin/documents/{doc_id}/metadata",
                           json=_du_bay_truong(academic_year="2015-2016"), headers=admin_headers)
    assert r.status_code == 200, r.text
    assert "de_cu" in r.json()["tags_goi_y"]


async def test_sua_duoc_tren_tai_lieu_da_duyet_va_khong_dong_them_tien(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Nhãn thì cập nhật, TIỀN THÌ KHÔNG tính lại — sổ append-only, và nó đã chụp metadata lúc chi."""
    doc_id = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(doc_id)
    await _cap_thuong(conn, doc_id, 50000)
    truoc = await conn.fetchval(
        "SELECT count(*) FROM contribution_reward_grants WHERE document_id = $1", doc_id
    )

    r = await client.patch(f"/api/admin/documents/{doc_id}/metadata",
                           json=_du_bay_truong(), headers=admin_headers)
    assert r.status_code == 200
    doc = await _metadata_tu_panel(client, admin_headers, doc_id, status="approved")
    assert doc["metadata"]["exam_code"] == "132"
    sau = await conn.fetchval(
        "SELECT count(*) FROM contribution_reward_grants WHERE document_id = $1", doc_id
    )
    assert sau == truoc


async def test_hoan_tac_tra_ve_gia_tri_goc(client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs):
    """Cổng che CẢ BẢY trường vĩnh viễn ⇒ phải có đường lùi, không thì một lần bấm nhầm là đóng băng."""
    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)
    goc = await conn.fetchval(
        "SELECT exam_type_user FROM document_ocr WHERE document_id = $1", doc_id
    )

    await client.patch(f"/api/admin/documents/{doc_id}/metadata",
                       json=_du_bay_truong(), headers=admin_headers)
    r = await client.delete(f"/api/admin/documents/{doc_id}/metadata", headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["metadata"]["exam_type"] == goc

    doc = await _metadata_tu_panel(client, admin_headers, doc_id)
    assert doc["metadata"]["exam_type"] == goc
    assert doc["metadata_edited_at"] is None


async def test_sua_metadata_loai_khac_exam_bi_chan(client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs):
    doc_id = await _seed_doc(conn, doc_type="book")
    cleanup_docs.append(doc_id)
    r = await client.patch(f"/api/admin/documents/{doc_id}/metadata",
                           json=_du_bay_truong(), headers=admin_headers)
    assert r.status_code == 400


async def test_sua_metadata_id_khong_co_tra_404(client, admin_headers):
    r = await client.patch(f"/api/admin/documents/{uuid.uuid4()}/metadata",
                           json=_du_bay_truong(), headers=admin_headers)
    assert r.status_code == 404


async def test_sua_metadata_tao_dong_ocr_neu_chua_co(client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs):
    """Đề chưa từng có dòng document_ocr (labeling hỏng lúc upload) vẫn phải sửa được — nếu không,
    đúng những đề metadata tệ nhất lại là những đề khoá cứng."""
    doc_id = await _seed_doc(conn, doc_type="exam")
    cleanup_docs.append(doc_id)
    assert await conn.fetchval(
        "SELECT count(*) FROM document_ocr WHERE document_id = $1", doc_id
    ) == 0

    r = await client.patch(f"/api/admin/documents/{doc_id}/metadata",
                           json=_du_bay_truong(), headers=admin_headers)
    assert r.status_code == 200
    assert await conn.fetchval(
        "SELECT exam_code_admin FROM document_ocr WHERE document_id = $1", doc_id
    ) == "132"


async def test_metadata_edit_on_an_embedded_exam_requests_a_rechunk(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs, monkeypatch
):
    """🚨 Dòng ngữ cảnh đầu mỗi chunk (`chunking._context_prefix`) chụp kỳ thi, năm học, mã đề lúc chunk, và
    AI đọc nguyên dòng đó khi trả lời. Sửa hay hoàn tác metadata của đề đã embed mà không chunk lại là
    chatbot tiếp tục nói theo nhãn cũ (chốt 17/09/2026)."""
    from app.routes import admin as admin_route

    doc_id = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc_id)
    await conn.execute(
        "INSERT INTO document_content (document_id, blocks, page_count, markdown, model_version, source, "
        "reviewed_at, reviewed_by, reviewed_blocks_hash) "
        "VALUES ($1, $2::jsonb, 1, 'Câu 1', 'test', 'test', now(), $3, md5($2::jsonb::text))",
        doc_id, json.dumps([{"type": "text", "text": "Câu 1. Tính tích phân", "page_idx": 0}]), admin_in_db,
    )
    await conn.execute("UPDATE documents SET embed_status = 'done' WHERE id = $1", doc_id)

    calls = []

    async def fake_trigger(document_id):
        calls.append(document_id)

    monkeypatch.setattr(admin_route.chunk_embed_trigger, "trigger_process_safe", fake_trigger)

    r = await client.patch(f"/api/admin/documents/{doc_id}/metadata",
                           json=_du_bay_truong(exam_code="XYZ"), headers=admin_headers)
    assert r.status_code == 200, r.text
    assert calls == [doc_id]
    doc = await conn.fetchrow("SELECT embed_status, embed_requested_at FROM documents WHERE id = $1", doc_id)
    assert doc["embed_status"] == "pending"
    assert doc["embed_requested_at"] is not None

    await conn.execute("UPDATE documents SET embed_status = 'done' WHERE id = $1", doc_id)
    r = await client.delete(f"/api/admin/documents/{doc_id}/metadata", headers=admin_headers)
    assert r.status_code == 200, r.text
    assert calls == [doc_id, doc_id]
    assert await conn.fetchval("SELECT embed_status FROM documents WHERE id = $1", doc_id) == "pending"


# ── Kháng nghị (Đợt 14) — hộp thư + trả lời ─────────────────────────────────────
# Phía người gửi đã có test riêng ở test_contributions_routes.py; ở đây thư được ghi thẳng vào DB để
# test phía admin độc lập với đường gửi.

_DOC_STATE_SQL = (
    "SELECT approval_status, approval_reviewed_by, approval_reviewed_at, approval_reject_reason, "
    "deleted_at, unapproved_at FROM documents WHERE id = $1"
)


async def _mark_decided(conn, doc_id, reason: str | None = None) -> None:
    """Đóng mốc quyết định như ba route quyết vẫn làm — `_seed_exam_thuong` không ghi cột này."""
    await conn.execute(
        "UPDATE documents SET approval_reviewed_at = now(), approval_reviewed_by = $2, "
        "approval_reject_reason = $3 WHERE id = $1",
        doc_id, uuid.UUID(ADMIN_ID), reason,
    )


async def _open_letter(conn, doc_id, *, subject: str = "Đề của tôi không trùng", snapshot=None) -> uuid.UUID:
    decision_at = await conn.fetchval("SELECT approval_reviewed_at FROM documents WHERE id = $1", doc_id)
    return await conn.fetchval(
        "INSERT INTO document_appeals (document_id, decision_at, subject, body, snapshot) "
        "VALUES ($1, $2, $3, $4, $5::jsonb) RETURNING id",
        doc_id, decision_at, subject, "Nội dung thư đủ dài để qua ràng buộc năm mươi ký tự của bảng.",
        json.dumps(snapshot or {"trang_thai": "tu_choi"}),
    )


async def _answer(client, headers, doc_id, outcome: str, reply: str = "Đã xem lại tài liệu của bạn."):
    return await client.post(
        f"/api/admin/approval/{doc_id}/appeal/answer", headers=headers,
        json={"outcome": outcome, "reply": reply},
    )


async def test_answer_appeal_requires_admin(client, user_headers):
    r = await client.post(
        f"/api/admin/approval/{uuid.uuid4()}/appeal/answer", headers=user_headers,
        json={"outcome": "upheld", "reply": "x"},
    )
    assert r.status_code == 403


async def test_appeal_view_lists_open_letters_across_statuses(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Hộp thư gom thư ĐANG MỞ bất kể trạng thái duyệt, kèm số đếm; thư đã trả lời không nằm đó."""
    tu_choi = await _seed_exam_thuong(conn, approval_status="rejected", da_go=True)
    da_duyet = await _seed_exam_thuong(conn, approval_status="approved")
    da_tra_loi = await _seed_exam_thuong(conn, approval_status="approved")
    khong_thu = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.extend([tu_choi, da_duyet, da_tra_loi, khong_thu])
    await _mark_decided(conn, tu_choi, "Ảnh mờ")
    for d in (da_duyet, da_tra_loi, khong_thu):
        await _mark_decided(conn, d)
    await _open_letter(conn, tu_choi, subject="Ảnh đọc được mà", snapshot={"trang_thai": "tu_choi", "ly_do_tu_choi": "Ảnh mờ"})
    await _open_letter(conn, da_duyet)
    await _open_letter(conn, da_tra_loi)
    await conn.execute(
        "UPDATE document_appeals SET outcome = 'upheld', reply = 'Giữ nguyên.', answered_at = now() "
        "WHERE document_id = $1", da_tra_loi)

    r = await client.get("/api/admin/approval/documents?status=appeal", headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    ids = [d["id"] for d in body["documents"]]
    assert sorted(ids) == sorted([str(tu_choi), str(da_duyet)])
    assert body["counts"]["appeal"] == 2

    doc = next(d for d in body["documents"] if d["id"] == str(tu_choi))
    assert len(doc["appeals"]) == 1
    thu = doc["appeals"][0]
    assert thu["subject"] == "Ảnh đọc được mà"
    assert thu["outcome"] is None and thu["reply"] is None and thu["replied_by"] is None
    assert thu["snapshot"] == {"trang_thai": "tu_choi", "ly_do_tu_choi": "Ảnh mờ"}

    # Thư đã trả lời vẫn đi theo tài liệu ở view trạng thái của nó.
    cu = await _lay_doc(client, admin_headers, da_tra_loi, "approved")
    assert [a["outcome"] for a in cu["appeals"]] == ["upheld"]


async def test_uphold_keeps_the_document_and_closes_the_letter(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    doc = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(doc)
    await _cap_thuong(conn, doc, 20_000)
    await _mark_decided(conn, doc)
    await _open_letter(conn, doc)
    truoc = dict(await conn.fetchrow(_DOC_STATE_SQL, doc))

    r = await _answer(client, admin_headers, doc, "upheld", reply="  Ảnh trang 2 vẫn mờ.  ")
    assert r.status_code == 200, r.text
    assert dict(await conn.fetchrow(_DOC_STATE_SQL, doc)) == truoc
    assert await contribution_reward.tong_da_cap(conn, doc) == 20_000

    thu = await conn.fetchrow(
        "SELECT outcome, reply, answered_by, answered_at FROM document_appeals WHERE document_id = $1", doc)
    assert thu["outcome"] == "upheld"
    assert thu["reply"] == "Ảnh trang 2 vẫn mờ."
    assert str(thu["answered_by"]) == ADMIN_ID
    assert thu["answered_at"] is not None

    # Hết thư mở ⇒ trả lời lần nữa (kể cả đổi ý sang chấp nhận) là 404, không ghi đè.
    assert (await _answer(client, admin_headers, doc, "accepted")).status_code == 404
    assert await conn.fetchval("SELECT approval_status FROM documents WHERE id = $1", doc) == "approved"


async def test_accept_rejected_document_returns_it_to_the_queue_and_the_library(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Chấp nhận ⇒ về hàng chờ VÀ hiện lại trong thư viện ngay: tài liệu chờ duyệt vốn vẫn hiển thị,
    duyệt chỉ là cờ nền cho việc tính thưởng. Mọi mốc của quyết định cũ về NULL."""
    doc = await _seed_exam_thuong(conn)
    cleanup_docs.append(doc)
    r = await client.post(
        f"/api/admin/approval/{doc}/reject", json={"reason": "Ảnh mờ"}, headers=admin_headers)
    assert r.status_code == 200
    await _open_letter(conn, doc)
    course_id = await conn.fetchval("SELECT course_id FROM documents WHERE id = $1", doc)

    r = await _answer(client, admin_headers, doc, "accepted")
    assert r.status_code == 200, r.text
    assert r.json() == {"ok": True, "outcome": "accepted"}

    row = await conn.fetchrow(_DOC_STATE_SQL, doc)
    assert row["approval_status"] == "pending"
    assert row["approval_reviewed_by"] is None and row["approval_reviewed_at"] is None
    assert row["approval_reject_reason"] is None and row["deleted_at"] is None
    assert row["unapproved_at"] is None   # chưa từng được xuất bản thì không có dấu nào để giữ

    listed = await client.get(f"/api/courses/{course_id}/documents")
    assert str(doc) in {d["id"] for d in listed.json()}

    cho = await _lay_doc(client, admin_headers, doc, "pending")
    assert [a["outcome"] for a in cho["appeals"]] == ["accepted"]


async def test_accept_removed_document_then_reapprove_grants_again(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Bị gỡ sau duyệt → kháng nghị thắng → duyệt lại: cấp lại ĐỦ mức (dòng đã thu hồi không tính là "đã
    cấp"), dòng cũ vẫn nằm trong sổ làm lịch sử, và dấu "từng xuất bản" được giữ."""
    doc = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(doc)
    await _cap_thuong(conn, doc, 50_000)
    await _sign_off_ocr(conn, doc)
    r = await client.post(
        f"/api/admin/approval/{doc}/unapprove", json={"reason": "Nghi chế đề"}, headers=admin_headers)
    assert r.status_code == 200
    await _open_letter(conn, doc, snapshot={"trang_thai": "da_go_sau_duyet"})

    assert (await _answer(client, admin_headers, doc, "accepted")).status_code == 200
    row = await conn.fetchrow(_DOC_STATE_SQL, doc)
    assert row["approval_status"] == "pending" and row["deleted_at"] is None
    assert row["unapproved_at"] is not None

    r = await client.post(
        f"/api/admin/approval/{doc}/approve", headers=admin_headers,
        json={"tags": [], "granted_tokens": 30_000, "approval_message": "Đã xác minh đây là đề thật."},
    )
    assert r.status_code == 200, r.text
    so = await conn.fetch(
        "SELECT granted_tokens, revoked_at IS NOT NULL AS da_thu_hoi FROM contribution_reward_grants "
        "WHERE document_id = $1 ORDER BY granted_at", doc)
    assert [(g["granted_tokens"], g["da_thu_hoi"]) for g in so] == [(50_000, True), (30_000, False)]


async def test_accept_approved_exam_keeps_the_live_grant_and_blocks_lowering(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Đề đã duyệt 20.000 về hàng chờ vẫn GIỮ 20.000 còn hiệu lực — panel báo đúng số đó, và luật
    "không hạ mức đã cấp" tự áp khi duyệt lại."""
    doc = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(doc)
    await _cap_thuong(conn, doc, 20_000)
    await _sign_off_ocr(conn, doc)
    await _mark_decided(conn, doc)
    await _open_letter(conn, doc, snapshot={"trang_thai": "da_duyet"})

    assert (await _answer(client, admin_headers, doc, "accepted")).status_code == 200
    assert await conn.fetchval("SELECT approval_status FROM documents WHERE id = $1", doc) == "pending"
    assert await contribution_reward.tong_da_cap(conn, doc) == 20_000
    panel = await _lay_doc(client, admin_headers, doc, "pending")
    assert panel["thuong"]["da_cap"]["con_hieu_luc"] == 20_000

    ha = await client.post(
        f"/api/admin/approval/{doc}/approve", headers=admin_headers,
        json={"tags": [], "granted_tokens": 10_000, "approval_message": "Hạ mức"},
    )
    assert ha.status_code == 400
    len_ = await client.post(
        f"/api/admin/approval/{doc}/approve", headers=admin_headers,
        json={"tags": [], "granted_tokens": 35_000, "approval_message": "Ảnh không mờ như lượt trước."},
    )
    assert len_.status_code == 200, len_.text
    assert await contribution_reward.tong_da_cap(conn, doc) == 35_000


async def test_rejecting_a_requeued_document_revokes_its_live_grants(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """'pending' đang mang thưởng là trạng thái chưa từng tồn tại trước Đợt 14. Từ chối nó phải làm đúng
    hai việc của huỷ duyệt: thu hồi, và đóng dấu "từng được xuất bản". Đỏ = lọt tiền cho tài liệu đã gỡ."""
    doc = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(doc)
    await _cap_thuong(conn, doc, 20_000)
    await _mark_decided(conn, doc)
    await _open_letter(conn, doc, snapshot={"trang_thai": "da_duyet"})
    assert (await _answer(client, admin_headers, doc, "accepted")).status_code == 200

    r = await client.post(
        f"/api/admin/approval/{doc}/reject", json={"reason": "Xem lại thì đúng là đề thử"},
        headers=admin_headers,
    )
    assert r.status_code == 200
    assert r.json() == {"ok": True, "thu_hoi_ghi_so": 20_000}

    row = await conn.fetchrow(_DOC_STATE_SQL, doc)
    assert row["approval_status"] == "rejected"
    assert row["deleted_at"] is not None and row["unapproved_at"] is not None
    assert await contribution_reward.tong_da_cap(conn, doc) == 0
    assert await conn.fetchval(
        "SELECT revoked_reason FROM contribution_reward_grants WHERE document_id = $1", doc
    ) == "Xem lại thì đúng là đề thử"


async def test_answer_needs_a_reply_and_a_known_outcome(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    doc = await _seed_exam_thuong(conn, approval_status="rejected", da_go=True)
    cleanup_docs.append(doc)
    await _mark_decided(conn, doc, "Ảnh mờ")
    await _open_letter(conn, doc)

    r = await _answer(client, admin_headers, doc, "upheld", reply="   ")
    assert r.status_code == 400 and isinstance(r.json()["detail"], str)
    r = await _answer(client, admin_headers, doc, "maybe")
    assert r.status_code == 400 and isinstance(r.json()["detail"], str)
    assert await conn.fetchval("SELECT answered_at FROM document_appeals WHERE document_id = $1", doc) is None
    assert await conn.fetchval("SELECT approval_status FROM documents WHERE id = $1", doc) == "rejected"


async def test_answer_without_an_open_letter_is_404(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    doc = await _seed_exam_thuong(conn, approval_status="approved")
    cleanup_docs.append(doc)
    assert (await _answer(client, admin_headers, doc, "accepted")).status_code == 404
    assert await conn.fetchval("SELECT approval_status FROM documents WHERE id = $1", doc) == "approved"


# ── Đợt 19 (17/09/2026): thang cho giáo trình, slides, notes/code, link ──────
#
# Thang đề thi không đổi (mọi test ở trên giữ nguyên). Nhóm dưới đây khoá phần mới: nhãn và trần theo loại,
# luật bắt ghi lý do áp cho mọi loại có thang, và danh sách trùng mở cho mọi loại — chỉ gộp cùng loại.


async def _seed_material(
    conn, doc_type: str = "book", *, approval_status: str = "pending", content_hash: str | None = None,
    url: str | None = None, uploaded_at: datetime | None = None, removed: bool = False,
) -> uuid.UUID:
    """Giáo trình/slides/notes/link CÓ người đăng — đủ để panel dựng khối thưởng và ghi sổ. Link mang
    khoá tính bằng chính `link_key`, đúng như đường upload ghi. Bị từ chối thì đã gỡ, như `reject_document`;
    `removed` là chủ tự gỡ (documents.py::delete_document chỉ ghi `deleted_at`)."""
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    moc = uploaded_at or datetime.now(timezone.utc)
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, file_name, url, url_key, uploaded_by, uploaded_at, "
        "approval_status, content_hash, deleted_at) VALUES ($1, $2, $3, 'tai_lieu', $4, $5, $6, $7, $8, $9, $10)",
        doc_id, course_id, doc_type, url, link_key(url), uuid.UUID(USER_ID), moc, approval_status,
        content_hash, moc if approval_status == "rejected" or removed else None,
    )
    return doc_id


async def test_book_preview_uses_the_book_catalog(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Giáo trình chấm bằng thang của giáo trình: độ mới máy tick + chất lượng bản tài liệu, trần mỗi phần
    20.000, và "chia nhỏ bất thường" nhân cả điểm. Không có trục OCR nên không có gì chặn phê duyệt."""
    doc_id = await _seed_material(conn, "book")
    cleanup_docs.append(doc_id)
    duong_dan = f"/api/admin/approval/{doc_id}/reward-preview"

    r = await client.post(duong_dan, json={"tags": ["ban_ro_du_trang"]}, headers=admin_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["tags"] == ["ban_ro_du_trang", "chua_co_trong_kho"]
    assert body["score"] == 1.0
    assert body["suggested_tokens"] == reward_rubric.BOOK_SLIDES_MAX_TOKENS
    assert body["chan_duyet"] == []
    assert body["cum_trung"] == {
        "members": [], "toi_la_dau_cum": True, "tinh_la_ban_dau": True,
        "co_ban_trung_byte": False, "co_ban_trung_link": False,
    }

    chia_nho = await client.post(
        duong_dan, json={"tags": ["ban_ro_du_trang", "chia_nho_bat_thuong"]}, headers=admin_headers
    )
    assert chia_nho.json()["suggested_tokens"] == 10_000


async def test_exam_tags_are_rejected_on_a_book(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Nhãn đề thi là mã lạ với thang giáo trình. Nhận nó là ghi vào sổ một lời nhận xét mà trang người
    đóng góp dịch theo nghĩa của đề thi ("ảnh rõ", "nội dung nạp vào AI")."""
    doc_id = await _seed_material(conn, "book")
    cleanup_docs.append(doc_id)

    xem = await client.post(
        f"/api/admin/approval/{doc_id}/reward-preview", json={"tags": ["ro_rang"]}, headers=admin_headers
    )
    assert xem.status_code == 400
    assert "ro_rang" in xem.json()["detail"]

    duyet = await client.post(
        f"/api/admin/approval/{doc_id}/approve", headers=admin_headers,
        json={"tags": ["ocr_gan_nhu_khong_sua"], "granted_tokens": 0},
    )
    assert duyet.status_code == 400
    assert await conn.fetchval("SELECT approval_status FROM documents WHERE id = $1", doc_id) == "pending"


async def test_book_off_suggestion_needs_a_message(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Luật bắt ghi lý do (Đợt 11) nay áp cho giáo trình: cấp lệch mức đề xuất, hoặc cấp khi chưa chấm
    xong, đều phải để lại căn cứ cho kháng nghị."""
    doc_id = await _seed_material(conn, "book")
    cleanup_docs.append(doc_id)
    duong_dan = f"/api/admin/approval/{doc_id}/approve"

    lech = await client.post(
        duong_dan, headers=admin_headers, json={"tags": ["ban_doc_duoc_nhung_kem"], "granted_tokens": 20000}
    )
    assert lech.status_code == 400
    assert "phải ghi lý do" in lech.json()["detail"]

    chua_cham = await client.post(duong_dan, headers=admin_headers, json={"tags": [], "granted_tokens": 5000})
    assert chua_cham.status_code == 400
    assert "Chưa có mức đề xuất" in chua_cham.json()["detail"]

    ok = await client.post(
        duong_dan, headers=admin_headers,
        json={"tags": ["ban_doc_duoc_nhung_kem"], "granted_tokens": 20000,
              "approval_message": "Bản quét hơi mờ nhưng là chương hiếm"},
    )
    assert ok.status_code == 200, ok.text
    dong = await conn.fetchrow(
        "SELECT granted_tokens, suggested_tokens, tags FROM contribution_reward_grants WHERE document_id = $1",
        doc_id,
    )
    assert (dong["granted_tokens"], dong["suggested_tokens"]) == (20000, 15000)
    assert json.loads(dong["tags"]) == ["ban_doc_duoc_nhung_kem", "chua_co_trong_kho"]


async def test_link_value_level_is_the_suggestion(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Link chưa có trong kho: mức thưởng nằm trọn ở mức hữu ích admin chọn. Cấp đúng mức đó thì không
    phải ghi lý do."""
    doc_id = await _seed_material(conn, "link", url=f"https://drive.google.com/drive/folders/1{uuid.uuid4().hex}")
    cleanup_docs.append(doc_id)

    r = await client.post(
        f"/api/admin/approval/{doc_id}/approve", headers=admin_headers,
        json={"tags": ["gia_tri_vua"], "granted_tokens": 5000},
    )
    assert r.status_code == 200, r.text
    assert r.json()["suggested_tokens"] == 5000
    dong = await conn.fetchrow(
        "SELECT suggested_tokens, tags FROM contribution_reward_grants WHERE document_id = $1", doc_id
    )
    assert dong["suggested_tokens"] == 5000
    assert json.loads(dong["tags"]) == ["chua_co_trong_kho", "gia_tri_vua"]


async def test_grant_above_the_type_cap_is_rejected(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Trần của LOẠI là trần cứng của ô "Thực cấp" — sổ append-only nên đây là lưới duy nhất chặn gõ thừa
    một số 0. 25.000 hợp lệ với đề thi nhưng vượt trần một phần giáo trình."""
    sach = await _seed_material(conn, "book")
    link = await _seed_material(conn, "link", url=f"https://example.com/{uuid.uuid4().hex}")
    cleanup_docs += [sach, link]

    r = await client.post(
        f"/api/admin/approval/{sach}/approve", headers=admin_headers,
        json={"tags": ["ban_ro_du_trang"], "granted_tokens": 25000, "approval_message": "gõ nhầm"},
    )
    assert r.status_code == 400
    assert f"{reward_rubric.BOOK_SLIDES_MAX_TOKENS:,}" in r.json()["detail"]

    r = await client.post(
        f"/api/admin/approval/{link}/approve", headers=admin_headers,
        json={"tags": ["gia_tri_cao"], "granted_tokens": reward_rubric.NOTE_LINK_MAX_TOKENS + 1000,
              "approval_message": "gõ nhầm"},
    )
    assert r.status_code == 400
    for doc_id in (sach, link):
        assert await conn.fetchval("SELECT approval_status FROM documents WHERE id = $1", doc_id) == "pending"


async def test_book_in_a_cluster_is_suggested_zero(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Trùng tệp với một giáo trình đăng TRƯỚC là "đã có trong kho", chặn. Không có cửa sổ 24h: bản kia
    chỉ trước hai giờ, mà với đề thi thế là "trùng trong 24h" còn 10.000.

    Bản trước là bản CÒN SỐNG đang chờ duyệt. Trước Đợt 19.1 nó là một bản bị từ chối — từ đợt đó bản gỡ
    khi chưa từng xuất bản không còn tính (xem `test_unpublished_removed_copy_does_not_count_as_in_library`)."""
    bam = "hash-" + uuid.uuid4().hex
    cu = await _seed_material(conn, "book", content_hash=bam,
                              uploaded_at=datetime.now(timezone.utc) - timedelta(hours=2))
    moi = await _seed_material(conn, "book", content_hash=bam)
    cleanup_docs += [cu, moi]
    await dedup.cluster_document(conn, moi)

    t = (await _lay_doc(client, admin_headers, moi))["thuong"]
    assert t["tags_goi_y"] == ["da_co_trong_kho"]
    assert t["du_kien"]["tokens"] == 0
    assert [m["id"] for m in t["cum_trung"]["members"]] == [str(cu)]
    assert t["cum_trung"]["members"][0]["qua_hash"] is True

    r = await client.post(
        f"/api/admin/approval/{moi}/reward-preview", json={"tags": ["ban_ro_du_trang"]}, headers=admin_headers
    )
    assert r.json()["suggested_tokens"] == 0
    assert r.json()["breakdown"]["chan"] == ["da_co_trong_kho"]


async def test_books_can_be_merged_only_with_books(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Nút + mở cho mọi loại (Đợt 19): admin gộp tay hai phần giáo trình đăng hai lần mà không trùng tệp.
    Nhưng CHỈ cùng loại — độ mới của một giáo trình không đo được bằng một đề thi."""
    goc = await _seed_material(conn, "book", approval_status="approved",
                               uploaded_at=datetime.now(timezone.utc) - timedelta(days=3))
    moi = await _seed_material(conn, "book")
    de = await _seed_exam_thuong(conn)
    cleanup_docs += [goc, moi, de]
    xem = f"/api/admin/approval/{moi}/reward-preview"

    khac_loai = await client.post(
        xem, json={"tags": ["ban_ro_du_trang"], "duplicate_of": str(de)}, headers=admin_headers
    )
    assert khac_loai.status_code == 400
    assert khac_loai.json()["detail"] == "Không tìm thấy tài liệu cùng loại có mã này."
    nguoc_lai = await client.post(
        f"/api/admin/approval/{de}/reward-preview", json={"tags": [], "duplicate_of": str(goc)},
        headers=admin_headers,
    )
    assert nguoc_lai.status_code == 400

    thu = await client.post(xem, json={"tags": ["ban_ro_du_trang"], "duplicate_of": str(goc)}, headers=admin_headers)
    assert thu.status_code == 200, thu.text
    assert "da_co_trong_kho" in thu.json()["tags"]
    assert thu.json()["suggested_tokens"] == 0
    members = thu.json()["cum_trung"]["members"]
    assert [m["id"] for m in members] == [str(goc)]
    assert (members[0]["qua_hash"], members[0]["qua_link"], members[0]["score"]) == (False, False, None)
    # Xem trước KHÔNG ghi gì.
    assert await conn.fetchval("SELECT duplicate_group_id FROM documents WHERE id = $1", moi) == moi

    r = await client.post(
        f"/api/admin/approval/{moi}/approve", headers=admin_headers,
        json={"tags": ["ban_ro_du_trang"], "granted_tokens": 0, "duplicate_of": str(goc)},
    )
    assert r.status_code == 200, r.text
    assert r.json()["duplicate_group_id"] == str(goc)
    assert await conn.fetchval("SELECT duplicate_group_id FROM documents WHERE id = $1", moi) == goc
    assert str(await conn.fetchval(
        "SELECT duplicate_decided_by FROM document_ocr WHERE document_id = $1", moi
    )) == ADMIN_ID


async def test_link_cluster_member_carries_url_and_blocks_split(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Link không có tệp để mở: hàng trong danh sách trùng mở chính đường link. Vào cụm bằng khoá link thì
    không có phép đo nào để in, và nút "Tách khỏi cụm" tắt — lượt so kế tiếp sẽ gộp lại ngay."""
    ma = "1" + uuid.uuid4().hex
    url_cu = f"https://drive.google.com/file/d/{ma}/view?usp=sharing"
    cu = await _seed_material(conn, "link", approval_status="approved", url=url_cu,
                              uploaded_at=datetime.now(timezone.utc) - timedelta(days=1))
    moi = await _seed_material(conn, "link", url=f"https://drive.google.com/file/d/{ma}/view?usp=drive_link")
    cleanup_docs += [cu, moi]
    await dedup.cluster_document(conn, moi)

    t = (await _lay_doc(client, admin_headers, moi))["thuong"]
    member = t["cum_trung"]["members"][0]
    assert member["id"] == str(cu)
    assert member["url"] == url_cu
    assert member["image_url"] is None
    assert (member["qua_link"], member["qua_hash"], member["score"]) == (True, False, None)
    assert t["cum_trung"]["co_ban_trung_link"] is True
    assert t["tags_goi_y"] == ["da_co_trong_kho"]

    r = await client.post(
        f"/api/admin/approval/{moi}/reward-preview", json={"tags": ["gia_tri_cao"]}, headers=admin_headers
    )
    assert r.status_code == 200, r.text
    assert r.json()["suggested_tokens"] == 0
    assert r.json()["cum_trung"]["co_ban_trung_link"] is True


# ── Đợt 19.1 (18/09/2026): mốc độ mới bỏ qua bản đã gỡ khi chưa từng xuất bản ─────
#
# Ca thật trên prod: một người đăng rồi gỡ từng chương giáo trình, người khác đăng lại đúng các tệp đó.
# Không lúc nào hai bản cùng sống, kho chưa từng có chương nào — mà luật Đợt 19 chấm bản sau "đã có trong
# kho", đề xuất 0. Cụm GIỮ NGUYÊN: bản đã gỡ vẫn là thành viên, vẫn làm đầu cụm, nút Tách vẫn tắt vì trùng
# byte. Chỉ câu hỏi độ mới đổi: mốc là bản SỚM NHẤT nộp trước mà còn sống hoặc từng xuất bản.


@pytest.mark.parametrize(
    "cach_go", [{"removed": True}, {"approval_status": "rejected"}], ids=["chu_tu_go", "bi_tu_choi"]
)
async def test_unpublished_removed_copy_does_not_count_as_in_library(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs, cach_go
):
    """Bản trước đã gỡ khi chưa từng được duyệt — chủ tự gỡ lúc chờ, hoặc bị từ chối ngay — thì kho chưa
    từng có tài liệu này: bản sau "Chưa có trong kho", đủ mức. Bản kia vẫn làm đầu cụm; panel đánh dấu
    nó không tính, và nói rõ tài liệu đang mở vẫn là bản đăng đầu tiên."""
    bam = "hash-" + uuid.uuid4().hex
    cu = await _seed_material(conn, "book", content_hash=bam,
                              uploaded_at=datetime.now(timezone.utc) - timedelta(minutes=10), **cach_go)
    moi = await _seed_material(conn, "book", content_hash=bam)
    cleanup_docs += [cu, moi]
    await dedup.cluster_document(conn, moi)

    t = (await _lay_doc(client, admin_headers, moi))["thuong"]
    assert t["tags_goi_y"] == ["chua_co_trong_kho"]
    cum = t["cum_trung"]
    assert [(m["id"], m["la_dau_cum"], m["da_go"], m["khong_tinh_do_moi"]) for m in cum["members"]] == [
        (str(cu), True, True, True)
    ]
    assert (cum["toi_la_dau_cum"], cum["tinh_la_ban_dau"], cum["co_ban_trung_byte"]) == (False, True, True)

    r = await client.post(
        f"/api/admin/approval/{moi}/reward-preview", json={"tags": ["ban_ro_du_trang"]}, headers=admin_headers
    )
    assert r.status_code == 200, r.text
    assert r.json()["tags"] == ["ban_ro_du_trang", "chua_co_trong_kho"]
    assert r.json()["suggested_tokens"] == reward_rubric.BOOK_SLIDES_MAX_TOKENS
    assert r.json()["cum_trung"]["tinh_la_ban_dau"] is True


@pytest.mark.parametrize("cach_go", ["duyet_roi_tu_go", "bi_huy_duyet", "chi_con_dong_so"])
async def test_removed_after_publication_still_counts(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs, cach_go
):
    """ĐỐI CHỨNG: bản đã từng nằm trong kho rồi mới gỡ thì kho ĐÃ có tài liệu này — bản sau vẫn "Đã có
    trong kho". Mỗi ca giữ bằng đúng một vế của vị từ "từng xuất bản":
      · duyệt rồi chủ tự gỡ, không dòng sổ nào (giáo trình duyệt trước Đợt 11) — vế `approved`;
      · bị huỷ duyệt — vế `unapproved_at`;
      · bị từ chối mà chỉ còn dòng sổ làm chứng (sổ có từ trước cột `unapproved_at`) — vế dòng sổ."""
    bam = "hash-" + uuid.uuid4().hex
    cu = await _seed_material(
        conn, "book", approval_status="rejected" if cach_go == "chi_con_dong_so" else "approved",
        content_hash=bam, uploaded_at=datetime.now(timezone.utc) - timedelta(days=30),
        removed=cach_go == "duyet_roi_tu_go",
    )
    moi = await _seed_material(conn, "book", content_hash=bam)
    cleanup_docs += [cu, moi]
    if cach_go == "bi_huy_duyet":
        r = await client.post(
            f"/api/admin/approval/{cu}/unapprove", json={"reason": "Sai môn"}, headers=admin_headers
        )
        assert r.status_code == 200
    if cach_go == "chi_con_dong_so":
        await _cap_thuong(conn, cu, 0)
    await dedup.cluster_document(conn, moi)

    t = (await _lay_doc(client, admin_headers, moi))["thuong"]
    assert t["tags_goi_y"] == ["da_co_trong_kho"]
    assert t["du_kien"]["tokens"] == 0
    cum = t["cum_trung"]
    assert [(m["id"], m["da_go"], m["khong_tinh_do_moi"]) for m in cum["members"]] == [(str(cu), True, False)]
    assert cum["tinh_la_ban_dau"] is False


async def test_exam_window_is_measured_from_the_first_counted_copy(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Đề thi: cửa sổ 24h đo từ MỐC ĐỘ MỚI, không từ đầu cụm. X (chủ tự gỡ lúc chờ, 30 giờ trước) vẫn làm
    đầu cụm nhưng không làm mốc: Y (2 giờ trước) mới là bản đầu tiên của kho, nên Y là "Đề mới", còn Z
    nộp sau Y hai giờ là "trùng trong 24h" — đo từ X thì Z đã ra "ngoài 24h" và mất trắng."""
    bam = "hash-" + uuid.uuid4().hex
    x = await _seed_exam_thuong(conn, content_hash=bam, da_go=True)
    y = await _seed_exam_thuong(conn, content_hash=bam)
    z = await _seed_exam_thuong(conn, content_hash=bam)
    cleanup_docs += [x, y, z]
    bay_gio = datetime.now(timezone.utc)
    await _doi_uploaded_at(conn, x, bay_gio - timedelta(hours=30))
    await _doi_uploaded_at(conn, y, bay_gio - timedelta(hours=2))
    await dedup.cluster_document(conn, z)
    assert await conn.fetchval("SELECT duplicate_group_id FROM documents WHERE id = $1", z) == x

    ty = (await _lay_doc(client, admin_headers, y))["thuong"]
    assert "moi" in ty["tags_goi_y"]
    assert ty["cum_trung"]["tinh_la_ban_dau"] is True
    tz = (await _lay_doc(client, admin_headers, z))["thuong"]
    assert "trung_trong_24h" in tz["tags_goi_y"]
    assert "trung_ngoai_24h" not in tz["tags_goi_y"]
    assert tz["cum_trung"]["tinh_la_ban_dau"] is False

    r = await client.post(
        f"/api/admin/approval/{z}/reward-preview", json={"tags": ["ro_rang"]}, headers=admin_headers
    )
    assert r.status_code == 200, r.text
    assert r.json()["tags"] == ["ro_rang", "trung_trong_24h"]
    assert r.json()["suggested_tokens"] == 10000


async def test_merge_with_an_unpublished_copy_keeps_the_document_new(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Admin bấm + gộp giáo trình đang duyệt vào một bản chủ đã gỡ lúc chờ: cụm đổi — bản kia nộp trước nên
    làm đầu cụm — nhưng độ mới thì không, ở CẢ xem trước lẫn phê duyệt, và sổ ghi đủ mức."""
    cu = await _seed_material(conn, "book", removed=True,
                              uploaded_at=datetime.now(timezone.utc) - timedelta(days=1))
    moi = await _seed_material(conn, "book")
    cleanup_docs += [cu, moi]
    ma_moi = ["ban_ro_du_trang", "chua_co_trong_kho"]

    xem = await client.post(
        f"/api/admin/approval/{moi}/reward-preview", headers=admin_headers,
        json={"tags": ["ban_ro_du_trang"], "duplicate_of": str(cu)},
    )
    assert xem.status_code == 200, xem.text
    assert xem.json()["tags"] == ma_moi
    assert xem.json()["suggested_tokens"] == reward_rubric.BOOK_SLIDES_MAX_TOKENS
    cum = xem.json()["cum_trung"]
    assert [(m["id"], m["la_dau_cum"], m["khong_tinh_do_moi"]) for m in cum["members"]] == [(str(cu), True, True)]
    assert (cum["toi_la_dau_cum"], cum["tinh_la_ban_dau"]) == (False, True)

    r = await client.post(
        f"/api/admin/approval/{moi}/approve", headers=admin_headers,
        json={"tags": ["ban_ro_du_trang"], "granted_tokens": reward_rubric.BOOK_SLIDES_MAX_TOKENS,
              "duplicate_of": str(cu)},
    )
    assert r.status_code == 200, r.text
    assert r.json()["duplicate_group_id"] == str(cu)
    assert r.json()["tags"] == ma_moi
    dong = await conn.fetchrow(
        "SELECT granted_tokens, suggested_tokens, tags FROM contribution_reward_grants WHERE document_id = $1", moi
    )
    assert (dong["granted_tokens"], dong["suggested_tokens"]) == (
        reward_rubric.BOOK_SLIDES_MAX_TOKENS, reward_rubric.BOOK_SLIDES_MAX_TOKENS
    )
    assert json.loads(dong["tags"]) == ma_moi


async def test_pending_tab_hides_uploads_their_owner_removed(
    client, admin_headers, admin_in_db, user_in_db, conn, cleanup_docs
):
    """Bản chủ đã tự gỡ lúc chờ duyệt thì không còn gì để duyệt: nó biến khỏi hàng chờ lẫn số đếm, và cả
    hai nút quyết đều 404. Duyệt nó là biến nó thành bản "từng xuất bản", kéo mọi bản đăng sau về "đã có
    trong kho"; từ chối nó là ghi đè mốc gỡ và đổi dòng người đóng góp đang thấy."""
    truoc = (await client.get("/api/admin/approval/documents", headers=admin_headers)).json()["counts"]["pending"]
    doc_id = await _seed_material(conn, "book", removed=True)
    cleanup_docs.append(doc_id)
    trang_thai = dict(await conn.fetchrow(_DOC_STATE_SQL, doc_id))

    body = (await client.get("/api/admin/approval/documents", headers=admin_headers)).json()
    assert str(doc_id) not in {d["id"] for d in body["documents"]}
    assert body["counts"]["pending"] == truoc

    duyet = await client.post(
        f"/api/admin/approval/{doc_id}/approve", headers=admin_headers, json={"tags": [], "granted_tokens": 0}
    )
    assert duyet.status_code == 404
    tu_choi = await client.post(
        f"/api/admin/approval/{doc_id}/reject", headers=admin_headers, json={"reason": "Trùng"}
    )
    assert tu_choi.status_code == 404
    assert dict(await conn.fetchrow(_DOC_STATE_SQL, doc_id)) == trang_thai
