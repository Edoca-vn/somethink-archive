"""
Kho thưởng điểm-đóng-góp trong app/budget.py — `kho_con_lai`/`ghi_kho_tru`: 2 hàm CHẠM DB thật
(khác `_buc_tranh`/`tinh_kho_tru`, đã có test THUẦN ở test_budget_han_muc.py, không cần DB).

Cần seed `contribution_reward_grants`/`_spend` thật vì đây chính là sổ cái mà `tinh_han_muc()` đọc —
không mock được mà vẫn kiểm đúng SQL. Bỏ qua gate của `app/contribution_reward.py` (đã test riêng ở
test_contribution_reward.py) — ở đây chỉ cần MỘT document hợp lệ để thoả FK, cấp thưởng thẳng bằng SQL.
"""

import uuid

import pytest

from app import budget
from tests.conftest import USER_EMAIL, USER_ID


async def _seed_document(conn) -> uuid.UUID:
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, file_name, uploaded_by) "
        "VALUES ($1, $2, 'exam', 'de.pdf', $3)",
        doc_id, course_id, uuid.UUID(USER_ID),
    )
    return doc_id


async def _grant(conn, document_id, tokens: int) -> None:
    await conn.execute(
        "INSERT INTO contribution_reward_grants "
        "(document_id, user_id, tier, reason, granted_tokens) "
        "VALUES ($1, $2, 'full', 'new_complete_metadata', $3)",
        document_id, uuid.UUID(USER_ID), tokens,
    )


@pytest.fixture
async def cleanup(conn):
    doc_ids: list[uuid.UUID] = []
    try:
        yield doc_ids
    finally:
        await conn.execute("DELETE FROM contribution_reward_spend WHERE user_id = $1", uuid.UUID(USER_ID))
        for doc_id in doc_ids:
            await conn.execute("DELETE FROM contribution_reward_grants WHERE document_id = $1", doc_id)
            await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


async def test_kho_con_lai_khong_ai_thuong_thi_0(conn, user_in_db):
    assert await budget.kho_con_lai(conn, USER_ID) == 0


async def test_kho_con_lai_cong_don_nhieu_lan_cap(conn, user_in_db, cleanup):
    doc_a = await _seed_document(conn)
    cleanup.append(doc_a)
    doc_b = await _seed_document(conn)
    cleanup.append(doc_b)
    await _grant(conn, doc_a, 500_000)
    await _grant(conn, doc_b, 10_000)

    assert await budget.kho_con_lai(conn, USER_ID) == 510_000


async def test_ghi_kho_tru_giam_dung_so_du(conn, user_in_db, cleanup):
    doc_id = await _seed_document(conn)
    cleanup.append(doc_id)
    await _grant(conn, doc_id, 500_000)

    await budget.ghi_kho_tru(conn, USER_ID, None, 1_500)

    assert await budget.kho_con_lai(conn, USER_ID) == 498_500


async def test_ghi_kho_tru_khong_ghi_khi_so_token_khong_duong():
    """`so_token <= 0` phải no-op TRƯỚC khi chạm SQL — bảng có CHECK(so_token > 0), nên nếu hàm
    không tự chặn sớm thì lệnh ghi 0 sẽ vỡ constraint. Không cần DB thật để kiểm đường tắt sớm này
    (conn=None chưa từng bị đụng tới nếu hàm chặn đúng chỗ)."""
    await budget.ghi_kho_tru(None, USER_ID, None, 0)
    await budget.ghi_kho_tru(None, USER_ID, None, -5)


async def test_tinh_han_muc_doc_dung_kho_that_tu_db(conn, user_in_db, cleanup):
    """Tích hợp: `tinh_han_muc()` phải đọc đúng kho thật qua `kho_con_lai()`, không chỉ `_buc_tranh`
    thuần (đã test riêng, không cần DB, ở test_budget_han_muc.py)."""
    doc_id = await _seed_document(conn)
    cleanup.append(doc_id)
    await _grant(conn, doc_id, 500_000)

    hm = await budget.tinh_han_muc(conn, {"sub": USER_ID, "email": USER_EMAIL})

    assert hm["thuong"]["so_du"] == 500_000


# ── `da_rut_kho_hom_nay`: sổ RÚT TRONG NGÀY, khác hẳn `kho_con_lai` (tổng cả đời) ────────────────


async def _tieu(conn, so_token: int, *, tre_gio: int = 0) -> None:
    """Ghi 1 dòng tiêu kho, lùi `tre_gio` giờ so với BÂY GIỜ. Phải ghi `created_at` tay chứ không dùng
    DEFAULT now() — chính cột đó là thứ đang đi test."""
    await conn.execute(
        "INSERT INTO contribution_reward_spend (user_id, so_token, created_at) "
        "VALUES ($1, $2, now() - make_interval(hours => $3::int))",
        uuid.UUID(USER_ID), so_token, tre_gio,
    )


async def test_da_rut_kho_hom_nay_khong_ai_tieu_thi_0(conn, user_in_db):
    assert await budget.da_rut_kho_hom_nay(conn, USER_ID) == 0


async def test_da_rut_kho_hom_nay_cong_don_nhieu_luot(conn, user_in_db, cleanup):
    await _tieu(conn, 1_500)
    await _tieu(conn, 2_500)

    assert await budget.da_rut_kho_hom_nay(conn, USER_ID) == 4_000


async def test_da_rut_kho_hom_nay_bo_qua_luot_cua_hom_truoc(conn, user_in_db, cleanup):
    """🚨 Trần là theo NGÀY (giờ VN): lượt hôm qua KHÔNG được tính, nếu không thì suất ngày không bao
    giờ đặt lại. 30 giờ trước chắc chắn nằm ngoài mọi ca biên nửa đêm."""
    await _tieu(conn, 9_000, tre_gio=30)
    await _tieu(conn, 1_000)

    assert await budget.da_rut_kho_hom_nay(conn, USER_ID) == 1_000


async def test_tinh_han_muc_doc_dung_ca_bon_so_kho(conn, user_in_db, cleanup):
    """Tích hợp: `so_du` phải là TỔNG cả đời, `da_rut_hom_nay` chỉ HÔM NAY — hai truy vấn khác nhau, dễ
    nối nhầm vào cùng một sổ."""
    doc_id = await _seed_document(conn)
    cleanup.append(doc_id)
    await _grant(conn, doc_id, 500_000)
    await _tieu(conn, 4_000, tre_gio=30)   # hôm qua: trừ số dư nhưng KHÔNG chiếm suất hôm nay
    await _tieu(conn, 1_000)

    thuong = (await budget.tinh_han_muc(conn, {"sub": USER_ID, "email": USER_EMAIL}))["thuong"]

    assert thuong["so_du"] == 495_000            # 500k - 4k - 1k, không lọc thời gian
    assert thuong["da_rut_hom_nay"] == 1_000     # chỉ dòng hôm nay
    assert thuong["con_hom_nay"] == budget.TRAN_KHO_NGAY - 1_000
