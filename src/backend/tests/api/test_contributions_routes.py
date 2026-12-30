"""
GET /api/me/contributions — người đóng góp đọc quyết định của admin về tài liệu của MÌNH (Đợt 13).

Ba lưới chặn đắt nhất trong file này, mất cái nào cũng không có gì báo lỗi:
  1. `deleted_at` CỐ Ý không bị lọc. Một lần refactor "cho nhất quán với documents.py" là tài liệu bị
     từ chối lại biến mất không một lời — đúng cái lỗ mà cả đợt sinh ra để vá.
  2. Tài liệu ĐANG CHỜ không được mang theo nhãn hay con số nào (H3).
  3. Nhãn đọc từ BẢN CHỤP trong sổ, không tính lại — admin sửa metadata sau khi cấp tiền không được
     làm đổi lời giải thích đã trao cho người đóng góp.
"""

import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app import reward_rubric
from tests.conftest import ADMIN_EMAIL, ADMIN_ID, USER_ID

NGUOI_KHAC = "00000000-0000-0000-0000-0000000000ff"


async def _xoa_tai_lieu_cua(conn, uid) -> None:
    """Dọn mọi thứ treo vào tài liệu của một người, theo đúng thứ tự khoá ngoại."""
    await conn.execute(
        "DELETE FROM document_ocr WHERE document_id IN "
        "(SELECT id FROM documents WHERE uploaded_by = $1)", uid)
    await conn.execute("DELETE FROM contribution_reward_grants WHERE user_id = $1", uid)
    await conn.execute("DELETE FROM documents WHERE uploaded_by = $1", uid)


@pytest.fixture(autouse=True)
async def don_kho(conn, user_in_db, admin_in_db):
    """Xoá sạch tài liệu của người dùng test sau MỖI test.

    Khác nếp `cleanup_docs` (chép từng id vào một danh sách) của test_admin_routes.py: cả file này
    đọc DANH SÁCH TOÀN BỘ tài liệu của một người, nên một dòng sót lại từ test trước là test sau đếm
    nhầm — kiểu hỏng phụ thuộc thứ tự chạy, khó lần nhất.

    🚨 Phụ thuộc `user_in_db` KHÔNG phải để lấy giá trị mà để ÉP THỨ TỰ TEARDOWN: fixture autouse dựng
    trước fixture được yêu cầu tường minh, nên dọn sau — mà `user_in_db` lại xoá `users`, và
    `documents.uploaded_by` có khoá ngoại RESTRICT về đó. Không có dòng này thì teardown ném
    ForeignKeyViolationError trên mọi test có seed tài liệu.

    `admin_in_db` ở đây vì `contribution_reward_grants.granted_by` trỏ về `users`: sổ thưởng nào cũng
    cần một người đã quyết, dù endpoint này không đọc cột đó.
    """
    yield
    await _xoa_tai_lieu_cua(conn, uuid.UUID(USER_ID))


@pytest.fixture
async def nguoi_khac(conn):
    """Một người đóng góp KHÁC — chốt chặn rằng danh sách không rò tài liệu của người ngoài.

    Tự dọn tài liệu của mình chứ không nhờ `don_kho`: fixture này dựng SAU nên dọn TRƯỚC, mà xoá user
    khi tài liệu còn treo là vướng đúng khoá ngoại `fk_uploaded_by`."""
    uid = uuid.UUID(NGUOI_KHAC)
    await conn.execute(
        "INSERT INTO users (id, email, display_name, email_verified) "
        "VALUES ($1, 'khac@test.local', 'Người khác', true) ON CONFLICT (id) DO NOTHING", uid)
    try:
        yield uid
    finally:
        await _xoa_tai_lieu_cua(conn, uid)
        await conn.execute("DELETE FROM users WHERE id = $1", uid)


async def _seed_doc(
    conn, *, doc_type: str = "exam", uploaded_by: str | None = USER_ID,
    approval_status: str = "pending", deleted: bool = False, unapproved: bool = False,
    ly_do: str | None = None, file_name: str = "de.pdf", tre_phut: int = 0,
) -> uuid.UUID:
    """Một dòng `documents` đủ để endpoint dựng thẻ. Tối giản có chủ đích: endpoint này KHÔNG đọc
    document_ocr, nên không seed bảng đó — seed thừa là che mất việc nó thật sự không được đọc.

    `tre_phut` đẩy `uploaded_at` lùi lại để test thứ tự sắp xếp có mốc xác định."""
    course_id = await conn.fetchval("SELECT id FROM courses ORDER BY id LIMIT 1")
    doc_id = uuid.uuid4()
    moc = datetime.now(timezone.utc) - timedelta(minutes=tre_phut)
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, file_name, image_path, uploaded_by, "
        "uploaded_at, approval_status, approval_reviewed_at, approval_reject_reason, deleted_at, "
        "unapproved_at) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)",
        doc_id, course_id, doc_type, file_name, f"uploads/{doc_id}.pdf",
        uuid.UUID(uploaded_by) if uploaded_by else None, moc, approval_status,
        moc if approval_status != "pending" else None, ly_do,
        moc if (deleted or unapproved or approval_status == "rejected") else None,
        moc if unapproved else None,
    )
    return doc_id


async def _cap_thuong(
    conn, doc_id, *, tokens: int = 50000, tags=("moi",), message: str | None = None,
    user_id: str = USER_ID, thu_hoi: str | None = None,
) -> None:
    """Ghi thẳng một dòng sổ, KHÔNG đi qua route duyệt — để test đọc độc lập với đường quyết định.

    `suggested_tokens`/`score` được ghi CÓ CHỦ ĐÍCH dù endpoint không trả về: chúng là mồi cho test
    `test_khong_ro_ri_muc_de_xuat_va_diem`."""
    await conn.execute(
        "INSERT INTO contribution_reward_grants (document_id, user_id, granted_tokens, "
        "suggested_tokens, score, tags, approval_message, granted_by, revoked_at, revoked_reason) "
        "VALUES ($1, $2, $3, 44000, 0.8800, $4::jsonb, $5, $6, $7, $8)",
        doc_id, uuid.UUID(user_id), tokens, json.dumps(sorted(tags)), message,
        uuid.UUID(ADMIN_ID), datetime.now(timezone.utc) if thu_hoi else None, thu_hoi,
    )


async def _lay(client, headers) -> dict:
    r = await client.get("/api/me/contributions", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def _the(body, doc_id) -> dict:
    khop = [t for t in body["tai_lieu"] if t["id"] == str(doc_id)]
    assert khop, f"không thấy tài liệu {doc_id} trong danh sách"
    return khop[0]


# ── Quyền truy cập ────────────────────────────────────────────────────────────

async def test_khach_bi_chan(client):
    """Không token → 401. Trang này kể trạng thái duyệt và tiền, không có bản công khai."""
    r = await client.get("/api/me/contributions")
    assert r.status_code in (401, 403)


async def test_chi_thay_tai_lieu_cua_minh(client, user_headers, user_in_db, nguoi_khac, conn):
    """Vị từ `uploaded_by = $1` là thứ DUY NHẤT giữ cho việc không lọc `deleted_at` an toàn."""
    cua_toi = await _seed_doc(conn)
    cua_nguoi_khac = await _seed_doc(conn, uploaded_by=NGUOI_KHAC, approval_status="rejected",
                                     ly_do="Lý do của người khác")

    body = await _lay(client, user_headers)
    assert [t["id"] for t in body["tai_lieu"]] == [str(cua_toi)]
    assert "Lý do của người khác" not in json.dumps(body, ensure_ascii=False)
    assert str(cua_nguoi_khac) not in json.dumps(body)


# ── Trạng thái: năm mã, và thứ tự xét ─────────────────────────────────────────

async def test_tai_lieu_bi_tu_choi_van_hien_kem_ly_do(client, user_headers, user_in_db, conn):
    """🚨 LƯỚI CHẶN CHÍNH CỦA ĐỢT. `reject_document` đặt `deleted_at`; lọc cột đó ở đây là tài liệu
    biến mất không một lời, đúng hiện trạng mà đợt này sinh ra để vá."""
    doc = await _seed_doc(conn, approval_status="rejected", ly_do="Ảnh mờ quá, chụp lại giúp mình.")

    the = _the(await _lay(client, user_headers), doc)
    assert the["trang_thai"] == "tu_choi"
    assert the["ly_do_tu_choi"] == "Ảnh mờ quá, chụp lại giúp mình."


async def test_phan_biet_tu_choi_voi_go_sau_duyet(client, user_headers, user_in_db, conn):
    """`unapproved_at` là thứ DUY NHẤT tách hai ca: cả hai đều ghi rejected + approval_reject_reason
    (xem migration 063). Nhập một là người từng được duyệt bị nói thành chưa bao giờ được duyệt."""
    tu_choi = await _seed_doc(conn, approval_status="rejected", ly_do="Không phải đề HUS")
    bi_ha = await _seed_doc(conn, approval_status="rejected", unapproved=True, ly_do="Phát hiện chế đề")

    body = await _lay(client, user_headers)
    assert _the(body, tu_choi)["trang_thai"] == "tu_choi"
    assert _the(body, bi_ha)["trang_thai"] == "da_go_sau_duyet"
    assert _the(body, bi_ha)["ly_do_tu_choi"] == "Phát hiện chế đề"


async def test_chinh_chu_go_thi_khong_doc_thanh_bi_tu_choi(client, user_headers, user_in_db, conn):
    """Cả hai đường đều ghi `deleted_at`. Xét sai thứ tự là đổ lỗi cho người đăng một việc họ không
    làm — kho dev đang có 2 dòng đúng hình dạng này."""
    doc = await _seed_doc(conn, deleted=True)

    the = _the(await _lay(client, user_headers), doc)
    assert the["trang_thai"] == "ban_tu_go"
    assert the["ly_do_tu_choi"] is None


async def test_cho_duyet_va_da_duyet(client, user_headers, user_in_db, conn):
    cho = await _seed_doc(conn)
    duyet = await _seed_doc(conn, approval_status="approved")

    body = await _lay(client, user_headers)
    assert _the(body, cho)["trang_thai"] == "cho_duyet"
    assert _the(body, cho)["quyet_dinh_luc"] is None
    assert _the(body, duyet)["trang_thai"] == "da_duyet"
    assert _the(body, duyet)["quyet_dinh_luc"] is not None


# ── H3: đang chờ thì không rò gì ──────────────────────────────────────────────

async def test_tai_lieu_cho_duyet_khong_mang_danh_gia_nao(client, user_headers, user_in_db, conn):
    """H3: người đóng góp chỉ thấy đánh giá SAU KHI admin duyệt. Endpoint không đọc document_ocr và
    không tính nhãn, nên tài liệu đang chờ KHÔNG CÓ GÌ để rò — test này khoá lại tính chất đó."""
    doc = await _seed_doc(conn)

    the = _the(await _lay(client, user_headers), doc)
    assert "thuong" not in the
    assert "nhan" not in json.dumps(the, ensure_ascii=False)


async def test_khong_ro_ri_muc_de_xuat_va_diem(client, user_headers, user_in_db, conn):
    """Quyết định 11/09/2026: chỉ hiện mức THỰC CẤP. Sổ có sẵn `suggested_tokens = 44000` và
    `score = 0.88`; cả hai không được xuất hiện ở bất kỳ đâu trong payload."""
    doc = await _seed_doc(conn, approval_status="approved")
    await _cap_thuong(conn, doc, tokens=30000)

    body = await _lay(client, user_headers)
    assert _the(body, doc)["thuong"]["tong_da_cap"] == 30000
    # Soi theo TÊN KHOÁ chứ không theo giá trị: mốc thời gian ISO có microsecond nên một phép so
    # chuỗi trên con số (vd "44000") sẽ đỏ ngẫu nhiên vài lần một ngàn lượt chạy.
    tho = json.dumps(body, ensure_ascii=False)
    for cam in ("suggested", "score", "duplicate", "de_xuat", "diem"):
        assert cam not in tho, cam


# ── Khối thưởng ───────────────────────────────────────────────────────────────

async def test_da_duyet_nhung_chua_tung_co_quyet_dinh_thuong(client, user_headers, user_in_db, conn):
    """VẮNG `thuong` khác hẳn `tong_da_cap = 0`: ca đầu là chương trình chưa chạm tới tài liệu
    (25/26 tài liệu người thật trong kho), ca sau là admin đã xem và quyết cấp 0."""
    doc = await _seed_doc(conn, approval_status="approved")

    assert "thuong" not in _the(await _lay(client, user_headers), doc)


async def test_quyet_dinh_cap_0_van_hien_thanh_khoi_thuong(client, user_headers, user_in_db, conn):
    doc = await _seed_doc(conn, approval_status="approved")
    await _cap_thuong(conn, doc, tokens=0, tags=("khong_phai_de_that",), message="Đề cương, không phải đề thi.")

    the = _the(await _lay(client, user_headers), doc)
    assert the["thuong"]["tong_da_cap"] == 0
    assert the["thuong"]["luot"][0]["message"] == "Đề cương, không phải đề thi."


async def test_nhieu_luot_quyet_thi_cong_don_va_xep_cu_truoc(client, user_headers, user_in_db, conn):
    """Từ Đợt 11 một tài liệu có nhiều dòng phần chênh. Gộp bằng JOIN sẽ nhân bản dòng tài liệu."""
    doc = await _seed_doc(conn, approval_status="approved")
    await _cap_thuong(conn, doc, tokens=10000, tags=("trung_trong_24h",))
    await _cap_thuong(conn, doc, tokens=15000, tags=("moi",), message="Cấp thêm sau khi bản gốc bị gỡ.")

    body = await _lay(client, user_headers)
    assert len([t for t in body["tai_lieu"] if t["id"] == str(doc)]) == 1
    the = _the(body, doc)
    assert the["thuong"]["tong_da_cap"] == 25000
    assert [l["tokens"] for l in the["thuong"]["luot"]] == [10000, 15000]


async def test_khoan_da_thu_hoi_khong_cong_vao_tong_nhung_van_hien(client, user_headers, user_in_db, conn):
    """Quyết định 11/09/2026: số dư của họ đã tụt rồi, để im là tệ hơn nói ra.

    🚨 `ly_do_thu_hoi` PHẢI còn trong payload dù trùng nguyên văn `ly_do_tu_choi`. Thẻ không in lại câu
    đó là việc của view (profile/rewardBlock.ts); xoá nó ở đây là mất dấu vết duy nhất khi tài liệu
    được khôi phục sau kháng nghị và `ly_do_tu_choi` thôi được trả về.

    Khoản thu hồi hiện TRÊN THẺ, không có tổng cấp trang (bỏ 13/09/2026): tổng trọn đời chỉ nuôi một dải
    báo không bao giờ tắt, và sai sau kháng nghị thắng."""
    doc = await _seed_doc(conn, approval_status="rejected", unapproved=True, ly_do="Phát hiện chế đề")
    await _cap_thuong(conn, doc, tokens=50000, thu_hoi="Phát hiện chế đề")

    body = await _lay(client, user_headers)
    assert body["tong"]["token_da_nhan"] == 0
    assert "token_da_thu_hoi" not in body["tong"]

    the = _the(body, doc)
    assert the["thuong"]["tong_da_cap"] == 0
    assert the["thuong"]["da_thu_hoi"] == 50000
    assert the["thuong"]["luot"][0]["da_thu_hoi"] is True
    assert the["thuong"]["luot"][0]["ly_do_thu_hoi"] == "Phát hiện chế đề"


async def test_luot_0_token_bi_thu_hoi_khong_tinh_vao_da_thu_hoi(client, user_headers, user_in_db, conn):
    """Nhãn chặn ⇒ cấp 0 ⇒ huỷ duyệt thu hồi MỌI dòng còn hiệu lực, kể cả dòng 0 token đó.

    Frontend chọn tiêu đề "Đã thu hồi N token" theo TỔNG `da_thu_hoi`, không theo cờ của lượt. Tổng mà
    đếm cả dòng này (hay đổi sang đếm số lượt) là thẻ in "Đã thu hồi 0 token"."""
    doc = await _seed_doc(conn, approval_status="rejected", unapproved=True, ly_do="Không phải đề thật")
    await _cap_thuong(conn, doc, tokens=0, tags=("trung_ngoai_24h",), thu_hoi="Không phải đề thật")

    the = _the(await _lay(client, user_headers), doc)
    assert the["thuong"]["tong_da_cap"] == 0
    assert the["thuong"]["da_thu_hoi"] == 0
    assert the["thuong"]["luot"][0]["da_thu_hoi"] is True


# ── Nhãn ──────────────────────────────────────────────────────────────────────

async def test_nhan_doc_tu_ban_chup_khong_tinh_lai(client, user_headers, user_in_db, conn):
    """🚨 Admin sửa metadata SAU khi đã cấp tiền (lượt 11/09/2026) thì nhãn gợi ý đổi. Nếu endpoint
    tính lại, lời giải thích sẽ trôi khỏi số tiền đã trả. Ở đây metadata đủ và đúng, nhưng bản chụp
    nói thiếu — bản chụp phải thắng."""
    doc = await _seed_doc(conn, approval_status="approved")
    await _cap_thuong(conn, doc, tags=("moi", "thieu_truong_bat_buoc"))
    await conn.execute(
        "INSERT INTO document_ocr (document_id, academic_year_user, semester_user, exam_type_user) "
        "VALUES ($1, '2025-2026', 'Học kỳ I', 'Cuối kỳ')",
        doc,
    )

    nhan = _the(await _lay(client, user_headers), doc)["thuong"]["luot"][0]["nhan"]
    assert [n["key"] for n in nhan] == ["moi", "thieu_truong_bat_buoc"]


async def test_nhan_kem_cau_chu_va_anh_huong(client, user_headers, user_in_db, conn):
    """Người đóng góp phải đọc được câu tiếng Việt, không phải mã máy."""
    doc = await _seed_doc(conn, approval_status="approved")
    await _cap_thuong(conn, doc, tokens=0, tags=("trung_ngoai_24h",))

    nhan = _the(await _lay(client, user_headers), doc)["thuong"]["luot"][0]["nhan"][0]
    assert nhan["nhan"] and nhan["nhan"] != "trung_ngoai_24h"
    assert nhan["anh_huong"] == "chan"


async def test_book_grant_labels_use_book_wording(client, user_headers, user_in_db, conn):
    """Đợt 19: nhãn của giáo trình đọc bằng câu chữ và THỨ TỰ của thang giáo trình (sổ lưu mã đã sắp
    theo bảng chữ cái). Lượt quyết có nhãn nghĩa là quyết sau Đợt 19, nên thẻ kiện được."""
    doc = await _seed_doc(conn, doc_type="book", approval_status="approved")
    await _cap_thuong(conn, doc, tokens=10000,
                      tags=("chia_nho_bat_thuong", "ban_ro_du_trang", "chua_co_trong_kho"))

    the = _the(await _lay(client, user_headers), doc)
    nhan = the["thuong"]["luot"][0]["nhan"]
    assert [n["key"] for n in nhan] == ["chua_co_trong_kho", "ban_ro_du_trang", "chia_nho_bat_thuong"]
    assert [n["nhan"] for n in nhan] == [
        "Tài liệu mới", "Bản tài liệu rõ, đủ trang", "Tài liệu bị chia nhỏ hơn mức cần thiết",
    ]
    assert [n["anh_huong"] for n in nhan] == ["tang", "tang", "giam"]
    assert the["appeal"]["can_send"] is True


async def test_nhan_khong_ke_ra_nhung_tag_tai_lieu_khong_nhan(client, user_headers, user_in_db, conn):
    """Quyết định 11/09/2026: chỉ hiện nhãn ĐÃ CHỐT. In cả danh sách cáo buộc mà người ta *không* bị
    là tệ hơn, không phải minh bạch hơn."""
    doc = await _seed_doc(conn, approval_status="approved")
    await _cap_thuong(conn, doc, tags=("moi",))

    nhan = _the(await _lay(client, user_headers), doc)["thuong"]["luot"][0]["nhan"]
    assert [n["key"] for n in nhan] == ["moi"]


# ── Hình dạng danh sách ───────────────────────────────────────────────────────

async def test_liet_ke_moi_loai_tai_lieu(client, user_headers, user_in_db, conn):
    """Quyết định 11/09/2026: thưởng chỉ có ở đề thi, nhưng trạng thái duyệt thì loại nào cũng có.
    Lọc theo `exam` là giấu mất hơn một phần ba đóng góp của người thật."""
    for loai in ("exam", "book", "slides", "note", "link"):
        await _seed_doc(conn, doc_type=loai, approval_status="approved")

    body = await _lay(client, user_headers)
    assert {t["doc_type"] for t in body["tai_lieu"]} == {"exam", "book", "slides", "note", "link"}


async def test_moi_nhat_len_dau_va_khoi_tong(client, user_headers, user_in_db, conn):
    cu = await _seed_doc(conn, approval_status="approved", tre_phut=120)
    moi = await _seed_doc(conn, tre_phut=1)
    await _cap_thuong(conn, cu, tokens=20000)

    body = await _lay(client, user_headers)
    assert [t["id"] for t in body["tai_lieu"]] == [str(moi), str(cu)]
    assert body["tong"]["so_tai_lieu"] == 2
    assert body["tong"]["so_da_duyet"] == 1
    assert body["tong"]["token_da_nhan"] == 20000


async def test_tra_link_tep_goc_cho_ca_tai_lieu_da_go(client, user_headers, user_in_db, conn):
    """`/files` là StaticFiles, không hỏi DB, nên tài liệu bị từ chối vẫn mở được — đúng thứ cần cho
    những thẻ phải giải thích nhất."""
    doc = await _seed_doc(conn, approval_status="rejected", ly_do="Trùng đề")

    assert _the(await _lay(client, user_headers), doc)["image_url"].startswith("/files/")


async def test_danh_sach_rong_khong_gay(client, user_headers, user_in_db):
    body = await _lay(client, user_headers)
    assert body["tai_lieu"] == []
    assert body["tong"]["so_tai_lieu"] == 0
    assert body["tong"]["token_da_nhan"] == 0


# ── Kháng nghị (Đợt 14) ───────────────────────────────────────────────────────
# Thư gửi "ADMIN Somethink" từ một thẻ. Phía admin (trả lời, chấp nhận) nằm ở test_admin_routes.py; ở
# đây câu trả lời được ghi thẳng vào DB để test đọc độc lập với đường quyết định.

_SUBJECT = "Đề của tôi không trùng với đề nào"
_BODY = "Đề của tôi là mã đề 123, kỳ 2 năm học 2025-2026, khác hẳn các đề đang có trong kho."


async def _send(client, headers, doc_id, subject: str = _SUBJECT, body: str = _BODY):
    return await client.post(
        f"/api/me/contributions/{doc_id}/appeal", headers=headers,
        json={"subject": subject, "body": body},
    )


async def _letters_of(conn, uid: str = USER_ID) -> int:
    return await conn.fetchval(
        "SELECT count(*) FROM document_appeals a JOIN documents d ON d.id = a.document_id "
        "WHERE d.uploaded_by = $1", uuid.UUID(uid))


async def test_appeal_requires_login(client, conn, user_in_db):
    doc = await _seed_doc(conn, approval_status="rejected", ly_do="Ảnh mờ")
    r = await client.post(f"/api/me/contributions/{doc}/appeal", json={"subject": _SUBJECT, "body": _BODY})
    assert r.status_code in (401, 403)
    assert await _letters_of(conn) == 0


async def test_cannot_appeal_someone_elses_document(client, user_headers, user_in_db, nguoi_khac, conn):
    """404 y hệt id bịa — không lộ rằng tài liệu có thật, và không ghi thư nào vào tài liệu người khác."""
    doc = await _seed_doc(conn, uploaded_by=NGUOI_KHAC, approval_status="rejected", ly_do="Lý do")
    r = await _send(client, user_headers, doc)
    assert r.status_code == 404
    assert await conn.fetchval("SELECT count(*) FROM document_appeals WHERE document_id = $1", doc) == 0


async def test_appeal_stores_the_card_as_snapshot(client, user_headers, user_in_db, conn):
    """Snapshot là NGUYÊN THẺ người dùng đang thấy, dựng bằng CÙNG hàm với GET. Vì thế nó không thể
    mang mức đề xuất, điểm hay con trỏ bản trùng — dù sổ có đủ cả ba (`_cap_thuong` ghi sẵn làm mồi)."""
    doc = await _seed_doc(conn, approval_status="rejected", unapproved=True, ly_do="Phát hiện chế đề")
    await _cap_thuong(conn, doc, tokens=50000, thu_hoi="Phát hiện chế đề")
    the = _the(await _lay(client, user_headers), doc)
    assert the["appeal"] == {"can_send": True, "letters": []}

    r = await _send(client, user_headers, doc, subject=f"  {_SUBJECT}  ", body=f"\n{_BODY}\n")
    assert r.status_code == 200, r.text
    assert r.json() == {"ok": True}

    row = await conn.fetchrow(
        "SELECT decision_at, subject, body, snapshot, outcome, reply, answered_at "
        "FROM document_appeals WHERE document_id = $1", doc)
    assert (row["subject"], row["body"]) == (_SUBJECT, _BODY)   # đã strip
    assert json.loads(row["snapshot"]) == {k: v for k, v in the.items() if k != "appeal"}
    for cam in ("suggested_tokens", "score", "duplicate_of_document_id"):
        assert cam not in row["snapshot"]
    assert row["decision_at"] == await conn.fetchval(
        "SELECT approval_reviewed_at FROM documents WHERE id = $1", doc)
    assert (row["outcome"], row["reply"], row["answered_at"]) == (None, None, None)


async def test_sending_does_not_change_the_document(client, user_headers, user_in_db, conn):
    """Gửi thư KHÔNG đổi trạng thái tài liệu — chỉ quyết định của admin mới đổi (chốt 13/09/2026)."""
    doc = await _seed_doc(conn, approval_status="rejected", ly_do="Ảnh mờ")
    cot = ("SELECT approval_status, approval_reviewed_at, approval_reject_reason, deleted_at, unapproved_at "
           "FROM documents WHERE id = $1")
    truoc = dict(await conn.fetchrow(cot, doc))
    assert (await _send(client, user_headers, doc)).status_code == 200
    assert dict(await conn.fetchrow(cot, doc)) == truoc


async def test_blocked_states_return_409_and_write_nothing(client, user_headers, user_in_db, conn):
    """Bốn ca KHÔNG kiện được, mỗi ca một lý do đã chốt: đang chờ (chưa có quyết định), đã trọn trần
    (không còn gì để cấp), giáo trình duyệt TRƯỚC Đợt 19 — sổ không nhãn, khi đó chỉ đề thi có thưởng —
    và đã duyệt mà không có sổ (chương trình không hồi tố — kiện là chắc thua)."""
    cho = await _seed_doc(conn, file_name="cho.pdf")
    tran = await _seed_doc(conn, approval_status="approved", file_name="tran.pdf")
    await _cap_thuong(conn, tran, tokens=reward_rubric.MAX_TOKENS)
    sach = await _seed_doc(conn, doc_type="book", approval_status="approved", file_name="sach.pdf")
    await _cap_thuong(conn, sach, tokens=0, tags=())
    kho_cu = await _seed_doc(conn, approval_status="approved", file_name="cu.pdf")

    body = await _lay(client, user_headers)
    for doc in (cho, tran, sach, kho_cu):
        assert _the(body, doc)["appeal"]["can_send"] is False
        r = await _send(client, user_headers, doc)
        assert r.status_code == 409
        assert r.json()["detail"] == "Tài liệu ở trạng thái này không kháng nghị được."
    assert await _letters_of(conn) == 0


async def test_self_removed_document_is_not_appealable(client, user_headers, user_in_db, conn):
    """"Bạn đã ngừng chia sẻ" là việc của chính người đăng, không phải một phán quyết."""
    doc = await _seed_doc(conn, deleted=True)
    assert _the(await _lay(client, user_headers), doc)["appeal"]["can_send"] is False
    assert (await _send(client, user_headers, doc)).status_code == 409


async def test_approved_exam_below_cap_can_appeal(client, user_headers, user_in_db, conn):
    """Kể cả 0 token vì nhãn trùng — đúng ca H2 "bị gắn trùng oan"."""
    doc = await _seed_doc(conn, approval_status="approved")
    await _cap_thuong(conn, doc, tokens=0, tags=("trung_ngoai_24h",))
    assert _the(await _lay(client, user_headers), doc)["appeal"]["can_send"] is True
    assert (await _send(client, user_headers, doc)).status_code == 200


async def test_second_letter_while_one_is_open_is_409(client, user_headers, user_in_db, conn):
    doc = await _seed_doc(conn, approval_status="rejected", ly_do="Ảnh mờ")
    assert (await _send(client, user_headers, doc)).status_code == 200

    the = _the(await _lay(client, user_headers), doc)
    assert the["appeal"]["can_send"] is False
    assert [x["outcome"] for x in the["appeal"]["letters"]] == [None]

    r = await _send(client, user_headers, doc, subject="Gửi lại lần hai")
    assert r.status_code == 409
    assert r.json()["detail"] == "Tài liệu này đang có một kháng nghị chờ ADMIN Somethink trả lời."
    assert await _letters_of(conn) == 1


async def test_same_decision_cannot_be_appealed_twice_but_a_new_one_can(
    client, user_headers, user_in_db, conn,
):
    """Khoá quyết định là `approval_reviewed_at`. Admin giữ nguyên thì hết đường kiện quyết định đó; một
    quyết định MỚI (duyệt lại sau khi chấp nhận kháng nghị) ghi mốc mới và kiện được thêm một lần."""
    doc = await _seed_doc(conn, approval_status="approved")
    await _cap_thuong(conn, doc, tokens=20000)
    assert (await _send(client, user_headers, doc)).status_code == 200
    await conn.execute(
        "UPDATE document_appeals SET outcome = 'upheld', reply = 'Giữ nguyên mức cũ.', answered_at = now() "
        "WHERE document_id = $1", doc)

    assert _the(await _lay(client, user_headers), doc)["appeal"]["can_send"] is False
    r = await _send(client, user_headers, doc)
    assert r.status_code == 409
    assert r.json()["detail"] == "Quyết định này đã được kháng nghị một lần."

    await conn.execute("UPDATE documents SET approval_reviewed_at = now() WHERE id = $1", doc)
    assert _the(await _lay(client, user_headers), doc)["appeal"]["can_send"] is True
    assert (await _send(client, user_headers, doc)).status_code == 200
    assert await _letters_of(conn) == 2


@pytest.mark.parametrize("subject, body, detail", [
    ("", _BODY, "Cần nhập tiêu đề."),
    ("   ", _BODY, "Cần nhập tiêu đề."),
    ("a" * 151, _BODY, "Tiêu đề tối đa 150 ký tự."),
    (_SUBJECT, "Quá ngắn", "Nội dung cần ít nhất 50 ký tự."),
    (_SUBJECT, " " * 80, "Nội dung cần ít nhất 50 ký tự."),
    (_SUBJECT, "x" * 5001, "Nội dung tối đa 5.000 ký tự."),
])
async def test_letter_validation_returns_400_with_a_sentence(
    client, user_headers, user_in_db, conn, subject, body, detail,
):
    """`detail` là CHUỖI tiếng Việt — giao diện in thẳng nó ra trong khung soạn."""
    doc = await _seed_doc(conn, approval_status="rejected", ly_do="Ảnh mờ")
    r = await _send(client, user_headers, doc, subject=subject, body=body)
    assert r.status_code == 400
    assert r.json()["detail"] == detail
    assert await _letters_of(conn) == 0


async def test_card_shows_the_reply_but_never_which_admin_answered(
    client, user_headers, user_in_db, admin_in_db, conn,
):
    """Thư trả lời ký "ADMIN Somethink". Payload không bao giờ mang `answered_by` — cùng nếp trang này
    chưa từng cho biết admin nào quyết."""
    doc = await _seed_doc(conn, approval_status="rejected", ly_do="Ảnh mờ")
    assert (await _send(client, user_headers, doc)).status_code == 200
    await conn.execute(
        "UPDATE document_appeals SET outcome = 'upheld', reply = 'Trang 2 vẫn mờ, bạn chụp lại nhé.', "
        "answered_at = now(), answered_by = $2 WHERE document_id = $1",
        doc, uuid.UUID(ADMIN_ID))

    body = await _lay(client, user_headers)
    letters = _the(body, doc)["appeal"]["letters"]
    assert len(letters) == 1
    assert set(letters[0]) == {"subject", "body", "sent_at", "outcome", "reply", "replied_at"}
    assert letters[0]["outcome"] == "upheld"
    assert letters[0]["reply"] == "Trang 2 vẫn mờ, bạn chụp lại nhé."
    assert letters[0]["replied_at"] is not None

    dump = json.dumps(body, ensure_ascii=False)
    assert ADMIN_ID not in dump and ADMIN_EMAIL not in dump
    assert "answered_by" not in dump and "snapshot" not in dump
