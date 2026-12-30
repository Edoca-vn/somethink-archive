"""
Sổ thưởng điểm-đóng-góp (app/contribution_reward.py) sau cú lật Đợt 11: module này THÔI QUYẾT ĐỊNH,
chỉ còn cổng an toàn cuối cùng + phép ghi sổ cộng dồn.

Cần seed documents + document_ocr thật (giống test_dedup.py/test_school_check.py) vì cổng tự join —
không mock được mà vẫn kiểm đúng SQL.

Cây quyết định nay nằm ở app/reward_rubric.py, có bộ test riêng (test_reward_rubric.py) chạy không
cần DB.
"""

import uuid
from datetime import datetime, timezone

import pytest

from app import contribution_reward, ocr_quality
from app.academic_year import ky_cua, nam_hoc_cua
from app.contribution_reward import ghi_quyet_dinh_thuong, tong_da_cap

from tests.conftest import ADMIN_ID, USER_ID

_TU_TINH = object()


async def _seed_exam(
    conn,
    *,
    uploaded_at: datetime | None = None,
    approval_status: str = "approved",
    academic_year=_TU_TINH,
    semester=_TU_TINH,
    exam_type: str | None = "Giữa kỳ",
    uploaded_by: str | None = USER_ID,
    da_go: bool = False,
) -> uuid.UUID:
    """Exam mặc định qua ĐỦ cổng ghi sổ (approved / còn sống / có người đăng) — mỗi test override
    đúng tham số mình cần lệch.

    `academic_year`/`semester` mặc định TỰ TÍNH từ ngày nộp thay vì hardcode: cửa sổ năm học hợp lệ
    trôi theo thời gian (app/academic_year.py::SO_NAM_HOC), hardcode '2025-2026' sẽ tự hỏng sau vài năm."""
    moc = uploaded_at or datetime.now(timezone.utc)
    if academic_year is _TU_TINH:
        academic_year = nam_hoc_cua(moc.date())
    if semester is _TU_TINH:
        semester = ky_cua(moc.date())

    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, file_name, uploaded_by, uploaded_at, "
        "approval_status, content_ocr_status, deleted_at) "
        "VALUES ($1, $2, 'exam', 'de.pdf', $3, $4, $5, 'done', $6)",
        doc_id, course_id, uuid.UUID(uploaded_by) if uploaded_by else None, moc,
        approval_status, moc if da_go else None,
    )
    await conn.execute(
        "INSERT INTO document_ocr (document_id, school_match, academic_year_user, semester_user, "
        "exam_type_user) VALUES ($1, 'hus', $2, $3, $4)",
        doc_id, academic_year, semester, exam_type,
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


async def _ghi(conn, doc_id, tokens: int, **kw):
    tham_so = {
        "granted_tokens": tokens,
        "suggested_tokens": tokens,
        "score": 1.0,
        "tags": ["moi", "ro_rang"],
        "approval_message": None,
        "granted_by": uuid.UUID(ADMIN_ID),
    }
    tham_so.update(kw)
    return await ghi_quyet_dinh_thuong(conn, doc_id, **tham_so)


async def _cac_dong(conn, doc_id):
    return await conn.fetch(
        "SELECT granted_tokens, suggested_tokens, score, tags, approval_message, granted_by, "
        "       tier, reason, academic_year "
        "FROM contribution_reward_grants WHERE document_id = $1 ORDER BY granted_at, granted_tokens",
        doc_id,
    )


# ── Cổng ghi sổ ───────────────────────────────────────────────────────────────
# Ba điều kiện CỨNG còn lại. Ba điều kiện cũ (doc_type='exam', school_match='hus',
# content_ocr_status='done') đã bỏ có chủ ý — xem chú thích ở `_GATE_SQL`.


async def test_chua_duyet_thi_khong_ghi_so(conn, user_in_db, admin_in_db, cleanup_docs):
    doc_id = await _seed_exam(conn, approval_status="pending")
    cleanup_docs.append(doc_id)

    assert await _ghi(conn, doc_id, 50_000) is None
    assert await _cac_dong(conn, doc_id) == []


async def test_da_go_thi_khong_ghi_so(conn, user_in_db, admin_in_db, cleanup_docs):
    doc_id = await _seed_exam(conn, da_go=True)
    cleanup_docs.append(doc_id)

    assert await _ghi(conn, doc_id, 50_000) is None


async def test_khong_ro_nguoi_dang_thi_khong_ghi_so(conn, admin_in_db, cleanup_docs):
    """99/116 tài liệu trong kho là bản import bằng script, `uploaded_by` NULL — sổ cần một người nhận."""
    doc_id = await _seed_exam(conn, uploaded_by=None)
    cleanup_docs.append(doc_id)

    assert await _ghi(conn, doc_id, 50_000) is None


async def test_khong_con_doi_hoi_school_match_hus(conn, user_in_db, admin_in_db, cleanup_docs):
    """Tín hiệu school_match xuống làm NHÃN cảnh báo (Đợt 11) — nó đo ra 'unclear' trên 18/101 đề
    thật, để nó chặn tiền là phạt oan có hệ thống."""
    doc_id = await _seed_exam(conn)
    cleanup_docs.append(doc_id)
    await conn.execute(
        "UPDATE document_ocr SET school_match = 'other' WHERE document_id = $1", doc_id
    )

    assert await _ghi(conn, doc_id, 50_000) == 50_000


async def test_khong_con_doi_hoi_doc_type_exam(conn, user_in_db, admin_in_db, cleanup_docs):
    """Tầng CƠ CHẾ mở cho mọi loại tài liệu từ Đợt 11 (tầng gợi ý thì vẫn riêng exam)."""
    doc_id = await _seed_exam(conn)
    cleanup_docs.append(doc_id)
    await conn.execute("UPDATE documents SET doc_type = 'book' WHERE id = $1", doc_id)

    assert await _ghi(conn, doc_id, 50_000) == 50_000


# ── Ghi sổ ────────────────────────────────────────────────────────────────────


async def test_ghi_du_ca_hai_dai_luong(conn, user_in_db, admin_in_db, cleanup_docs):
    """Mức đề xuất và mức thực cấp phải nằm cạnh nhau trên cùng một dòng — chênh lệch giữa chúng cộng
    với approval message là toàn bộ vật chứng cho kháng nghị (Đợt 14)."""
    doc_id = await _seed_exam(conn)
    cleanup_docs.append(doc_id)

    await _ghi(conn, doc_id, 30_000, suggested_tokens=50_000, score=1.0,
               approval_message="Ảnh mờ nửa trang cuối")

    (dong,) = await _cac_dong(conn, doc_id)
    assert dong["granted_tokens"] == 30_000
    assert dong["suggested_tokens"] == 50_000
    assert float(dong["score"]) == 1.0
    assert dong["approval_message"] == "Ảnh mờ nửa trang cuối"
    assert str(dong["granted_by"]) == ADMIN_ID
    assert dong["academic_year"] == nam_hoc_cua(datetime.now(timezone.utc).date())


async def test_tags_duoc_chup_lai_chu_khong_tinh_lai(conn, user_in_db, admin_in_db, cleanup_docs):
    """Tín hiệu đầu vào (dedup, metadata, số đo OCR) đều đổi được sau lưng, mà tiền thì đã chi."""
    doc_id = await _seed_exam(conn)
    cleanup_docs.append(doc_id)

    await _ghi(conn, doc_id, 10_000, tags=["ro_rang", "trung_trong_24h"])

    (dong,) = await _cac_dong(conn, doc_id)
    assert dong["tags"] == '["ro_rang", "trung_trong_24h"]'


async def test_tier_va_reason_de_trong_o_dong_moi(conn, user_in_db, admin_in_db, cleanup_docs):
    """Hai cột đó là từ vựng của cây quyết định CŨ. Giữ cột để đọc lịch sử, nhưng dòng mới kể chuyện
    bằng tags/score/suggested_tokens."""
    doc_id = await _seed_exam(conn)
    cleanup_docs.append(doc_id)
    await _ghi(conn, doc_id, 50_000)

    (dong,) = await _cac_dong(conn, doc_id)
    assert dong["tier"] is None and dong["reason"] is None


async def test_quyet_0_token_van_ghi_mot_dong(conn, user_in_db, admin_in_db, cleanup_docs):
    """"Không thưởng" cũng là một quyết định, và approval message của nó là căn cứ đối chứng."""
    doc_id = await _seed_exam(conn)
    cleanup_docs.append(doc_id)

    assert await _ghi(conn, doc_id, 0, suggested_tokens=50_000,
                      approval_message="Nghi đề tự chế") == 0
    (dong,) = await _cac_dong(conn, doc_id)
    assert dong["granted_tokens"] == 0
    assert dong["approval_message"] == "Nghi đề tự chế"


# ── Cộng dồn nhiều lượt (chỗ chứa cho Đợt 12/16) ──────────────────────────────


async def test_hai_luot_cap_thi_ghi_phan_chenh(conn, user_in_db, admin_in_db, cleanup_docs):
    """🚨 Bất biến "một document = một dòng grant" ĐÃ MẤT (local_064). Mỗi lượt quyết là một dòng
    PHẦN CHÊNH, để mọi phép `sum(granted_tokens)` sẵn có vẫn đúng mà không phải sửa gì."""
    doc_id = await _seed_exam(conn)
    cleanup_docs.append(doc_id)

    assert await _ghi(conn, doc_id, 10_000) == 10_000
    assert await _ghi(conn, doc_id, 30_000) == 20_000

    dong = await _cac_dong(conn, doc_id)
    assert [d["granted_tokens"] for d in dong] == [10_000, 20_000]
    assert await tong_da_cap(conn, doc_id) == 30_000


async def test_quyet_lai_dung_muc_cu_thi_ghi_dong_0(conn, user_in_db, admin_in_db, cleanup_docs):
    doc_id = await _seed_exam(conn)
    cleanup_docs.append(doc_id)

    await _ghi(conn, doc_id, 20_000)
    assert await _ghi(conn, doc_id, 20_000) == 0
    assert await tong_da_cap(conn, doc_id) == 20_000
    assert len(await _cac_dong(conn, doc_id)) == 2


async def test_ha_muc_da_cap_thi_no(conn, user_in_db, admin_in_db, cleanup_docs):
    """Lưới THỨ HAI. Lưới thứ nhất là câu trả lời 400 tử tế ở route (test_admin_routes.py)."""
    doc_id = await _seed_exam(conn)
    cleanup_docs.append(doc_id)
    await _ghi(conn, doc_id, 30_000)

    with pytest.raises(ValueError):
        await _ghi(conn, doc_id, 10_000)
    assert await tong_da_cap(conn, doc_id) == 30_000


async def test_khoan_da_thu_hoi_khong_tinh_la_da_cap(conn, user_in_db, admin_in_db, cleanup_docs):
    """Nếu tính, thì sau khi thu hồi ta không cấp lại được cho tài liệu đó nữa — mà ca "huỷ duyệt
    nhầm rồi duyệt lại" là ca có thật (Đợt 12/16)."""
    doc_id = await _seed_exam(conn)
    cleanup_docs.append(doc_id)
    await _ghi(conn, doc_id, 30_000)
    await conn.execute(
        "UPDATE contribution_reward_grants SET revoked_at = now() WHERE document_id = $1", doc_id
    )

    assert await tong_da_cap(conn, doc_id) == 0
    assert await _ghi(conn, doc_id, 10_000) == 10_000


async def test_tong_da_cap_khong_co_dong_nao_ra_0(conn, user_in_db, cleanup_docs):
    doc_id = await _seed_exam(conn)
    cleanup_docs.append(doc_id)
    assert await tong_da_cap(conn, doc_id) == 0


# ── chua_du_dieu_kien / bi_chan_duyet (THUẦN) ─────────────────────────────────


def _dk(**kw):
    tham_so = {
        "doc_type": "exam", "deleted_at": None, "uploaded_by": uuid.uuid4(),
        "ocr_signoff": ocr_quality.XONG, "co_tag_trung": False,
    }
    tham_so.update(kw)
    return contribution_reward.chua_du_dieu_kien(**tham_so)


def test_dieu_kien_du_thi_rong():
    assert _dk() == []


@pytest.mark.parametrize("lech, ma", [
    ({"deleted_at": datetime.now(timezone.utc)}, "da_go"),
    ({"uploaded_by": None}, "khong_ro_nguoi_dang"),
    ({"ocr_signoff": ocr_quality.CHUA_OCR}, "ocr_chua_xong"),
    ({"ocr_signoff": ocr_quality.CHUA_SIGN_OFF}, "ocr_chua_sign_off"),
    ({"ocr_signoff": ocr_quality.STALE}, "ocr_chua_sign_off"),
])
def test_dieu_kien_thieu_ra_dung_ma(lech, ma):
    assert _dk(**lech) == [ma]


def test_dieu_kien_thieu_nhieu_thi_liet_ke_het():
    """KHÔNG dừng ở lỗi đầu tiên — admin cần thấy hết để biết còn phải sửa những gì."""
    assert _dk(uploaded_by=None, ocr_signoff=ocr_quality.CHUA_OCR) == [
        "khong_ro_nguoi_dang", "ocr_chua_xong",
    ]


def test_ban_trung_khong_bi_doi_duyet_ocr():
    """🚨 Chatbot không cần cùng một đề hai lần trong vector database, nên bắt admin duyệt OCR bản
    trùng là bắt làm một việc vô ích rồi mới cho từ chối thưởng. Đây cũng chính là chỗ nối hai tab
    vốn không liên quan gì nhau (quyết định người dùng 09/09/2026)."""
    assert _dk(ocr_signoff=ocr_quality.CHUA_OCR, co_tag_trung=True) == []


@pytest.mark.parametrize("doc_type", ["book", "slides", "note", "link", "other"])
def test_loai_khac_khong_bi_chan_vi_ocr(doc_type):
    """🚨 note/link/other KHÔNG nằm trong lượt quét OCR nào — `content_ocr_status` của chúng ở
    'pending' vĩnh viễn. Áp luật OCR cho mọi loại là khoá cứng không duyệt được. Giáo trình/slides chỉ
    được quét lúc 23:00 giờ VN nên cũng sẽ bị giam tới đêm."""
    assert _dk(doc_type=doc_type, ocr_signoff=ocr_quality.CHUA_OCR) == []


def test_chi_ma_ocr_moi_chan_nut_duyet():
    """`khong_ro_nguoi_dang` KHÔNG chặn: tài liệu import bằng script sẽ vĩnh viễn không duyệt được,
    một ngõ cụt không có đường ra. Nó chỉ có nghĩa "duyệt được, nhưng không có ai để thưởng"."""
    assert contribution_reward.bi_chan_duyet(["khong_ro_nguoi_dang", "da_go"]) == []
    assert contribution_reward.bi_chan_duyet(["ocr_chua_xong"]) == ["ocr_chua_xong"]


def test_co_y_khong_kiem_approval_status():
    """🚨 Hàm phục vụ panel duyệt, nơi tài liệu còn đang 'pending' — chính cái admin sắp bấm. Kiểm
    approval_status ở đây thì MỌI dòng trong hàng chờ đều báo "chưa đủ điều kiện", vô nghĩa. Chữ ký
    không có tham số đó là bằng chứng thi hành được của quyết định này."""
    import inspect
    assert "approval_status" not in inspect.signature(
        contribution_reward.chua_du_dieu_kien
    ).parameters
