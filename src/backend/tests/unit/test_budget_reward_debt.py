"""
Nợ thu hồi thưởng (Đợt 18.2) trong app/budget.py — `kho_con_lai` âm và `settle_reward_debt`, gọi qua
`tinh_han_muc`. Chạm DB thật vì luật nằm ở chính các câu SQL đọc sổ, theo nếp test_budget_reward_bank.py.

🚨 Mỗi dòng tiêu kho phải đi kèm lượt chat của nó (`_turn`), như routes/chat.py::_ghi_log ghi thật: miễn phí
kỳ đã dùng = token chat trong kỳ − phần kho gánh trong kỳ, nên một dòng tiêu kho trơ trọi kéo con số đó âm
rồi bị kẹp về 0 — và nuốt mất phần trả nợ mà test đang muốn kiểm.
"""

import asyncio
import uuid

import asyncpg
import pytest

from app import budget
from app.config import DATABASE_URL
from tests.conftest import ADMIN_EMAIL, ADMIN_ID, USER_EMAIL, USER_ID

USER = {"sub": USER_ID, "email": USER_EMAIL}
TEST_USERS = [uuid.UUID(USER_ID), uuid.UUID(ADMIN_ID)]


@pytest.fixture(autouse=True)
def _term_quota(monkeypatch):
    """Ghim trần miễn phí kỳ để các con số trong test đọc được bằng mắt."""
    monkeypatch.setattr(budget, "NGAN_SACH_NGUOI_KY", 45_000)


@pytest.fixture
async def cleanup(conn):
    """Sổ sạch trước và sau mỗi test. Khai SAU `user_in_db`/`admin_in_db` trong chữ ký test: tài liệu phải
    xoá trước người đăng (`documents.uploaded_by` không có ON DELETE)."""

    async def clean():
        for table in ("reward_debt_repayments", "contribution_reward_spend", "chat_answers",
                      "contribution_reward_grants"):
            await conn.execute(f"DELETE FROM {table} WHERE user_id = ANY($1::uuid[])", TEST_USERS)

    doc_ids: list[uuid.UUID] = []
    await clean()
    try:
        yield doc_ids
    finally:
        await clean()
        for doc_id in doc_ids:
            await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


async def _document(conn, doc_ids, uploader: str = USER_ID) -> uuid.UUID:
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, file_name, uploaded_by) "
        "VALUES ($1, $2, 'exam', 'de.pdf', $3)",
        doc_id, course_id, uuid.UUID(uploader),
    )
    doc_ids.append(doc_id)
    return doc_id


async def _grant(conn, document_id, tokens: int, *, user_id: str = USER_ID) -> uuid.UUID:
    return await conn.fetchval(
        "INSERT INTO contribution_reward_grants (document_id, user_id, granted_tokens) "
        "VALUES ($1, $2, $3) RETURNING id",
        document_id, uuid.UUID(user_id), tokens,
    )


async def _revoke(conn, grant_id) -> None:
    await conn.execute(
        "UPDATE contribution_reward_grants SET revoked_at = now(), revoked_reason = 'test' WHERE id = $1",
        grant_id,
    )


async def _turn(conn, tokens: int, *, spend: int = 0, user_id: str = USER_ID) -> None:
    """Một lượt chat `tokens` token; `spend` > 0 thì kho gánh chừng đó, ghi như routes/chat.py::_ghi_log."""
    answer_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO chat_answers (id, user_id, query, used_vector, mode, prompt_tokens) "
        "VALUES ($1, $2, 'test', false, 'generate', $3)",
        answer_id, uuid.UUID(user_id), tokens,
    )
    await budget.ghi_kho_tru(conn, user_id, answer_id, spend)


async def _repayments(conn, user_id: str = USER_ID) -> list[tuple]:
    rows = await conn.fetch(
        "SELECT term_start, tokens FROM reward_debt_repayments WHERE user_id = $1 "
        "ORDER BY term_start, created_at",
        uuid.UUID(user_id),
    )
    return [(r["term_start"], r["tokens"]) for r in rows]


async def _debt_of(conn, doc_ids, *, granted: int, spent: int, user_id: str = USER_ID) -> None:
    """Cấp `granted`, tiêu `spent` từ kho, rồi thu hồi ⇒ nợ đúng `spent`."""
    grant_id = await _grant(conn, await _document(conn, doc_ids, user_id), granted, user_id=user_id)
    await _turn(conn, spent, spend=spent, user_id=user_id)
    await _revoke(conn, grant_id)


def _this_term():
    return budget.dau_ky(budget._hom_nay_vn())


async def test_revoked_spend_turns_the_balance_negative(conn, user_in_db, cleanup):
    await _debt_of(conn, cleanup, granted=50_000, spent=30_000)

    assert await budget.kho_con_lai(conn, USER_ID) == -30_000
    assert await _repayments(conn) == []


async def test_reading_the_quota_moves_debt_into_the_current_term(conn, user_in_db, cleanup):
    """Nợ 50k, miễn phí kỳ đã dùng 30k/45k ⇒ kỳ này chỉ trừ được 15k, 35k còn treo và người đó hết lượt."""
    await _debt_of(conn, cleanup, granted=50_000, spent=50_000)
    await _turn(conn, 30_000)

    hm = await budget.tinh_han_muc(conn, USER)

    assert await _repayments(conn) == [(_this_term(), 15_000)]
    assert hm["thuong"]["so_du"] == -35_000
    assert hm["ky"]["con_lai"] == 0
    assert hm["qua_han"] == "nguoi"


async def test_settlement_runs_once(conn, user_in_db, cleanup):
    await _debt_of(conn, cleanup, granted=50_000, spent=30_000)

    first = await budget.tinh_han_muc(conn, USER)
    second = await budget.tinh_han_muc(conn, USER)

    assert await _repayments(conn) == [(_this_term(), 30_000)]
    assert (second["thuong"]["so_du"], second["ky"]["con_lai"]) == (0, 15_000)
    assert (first["thuong"], first["ky"]) == (second["thuong"], second["ky"])


async def test_remaining_debt_comes_out_of_the_next_term_up_to_its_quota(conn, user_in_db, cleanup, monkeypatch):
    """Nợ 60k: kỳ này trừ trọn 45k, kỳ sau trừ nốt 15k — mỗi kỳ tối đa trọn hạn mức kỳ."""
    await _debt_of(conn, cleanup, granted=60_000, spent=60_000)
    this_term = _this_term()

    hm = await budget.tinh_han_muc(conn, USER)
    assert (hm["thuong"]["so_du"], hm["ky"]["con_lai"]) == (-15_000, 0)

    next_term = budget.ky_ke_tiep(budget._hom_nay_vn())
    monkeypatch.setattr(budget, "_hom_nay_vn", lambda: next_term)
    hm = await budget.tinh_han_muc(conn, USER)

    assert await _repayments(conn) == [(this_term, 45_000), (next_term, 15_000)]
    assert (hm["thuong"]["so_du"], hm["ky"]["con_lai"]) == (0, 30_000)


async def test_a_new_grant_pays_the_debt_before_the_free_quota(conn, user_in_db, cleanup):
    await _debt_of(conn, cleanup, granted=50_000, spent=30_000)
    await _grant(conn, await _document(conn, cleanup), 50_000)

    hm = await budget.tinh_han_muc(conn, USER)

    assert (hm["thuong"]["so_du"], hm["ky"]["con_lai"]) == (20_000, 45_000)
    assert await _repayments(conn) == []


async def test_concurrent_reads_settle_once(conn, user_in_db, cleanup, monkeypatch):
    """Hai lần đọc hạn mức cùng lúc (hai tab, hai lượt hỏi) cùng thấy kho âm. Khoá theo người bắt lần sau
    đọc lại khi lần trước đã ghi xong, nên nợ chỉ bị trừ một lần.

    Để hai lượt chạy tự do thì lượt đầu thường ghi xong trước khi lượt sau kịp đọc, và test xanh cả khi bỏ
    khoá (đã thử 17/09/2026). Vì thế `da_dung_ky` — bước ngay sau lúc đọc nợ — đợi lượt kia tới cùng chỗ,
    tối đa 1 giây. Không khoá thì cả hai cùng mang số nợ cũ vào bước ghi; có khoá thì lượt sau còn kẹt ở
    khoá, lượt đầu hết giờ đợi, ghi xong, rồi lượt sau đọc lại thấy hết nợ."""
    await _debt_of(conn, cleanup, granted=50_000, spent=30_000)

    real_da_dung_ky = budget.da_dung_ky
    both_arrived = asyncio.Event()
    arrivals = 0

    async def da_dung_ky_meeting_point(c, user_id):
        nonlocal arrivals
        arrivals += 1
        if arrivals >= 2:
            both_arrived.set()
        try:
            await asyncio.wait_for(both_arrived.wait(), timeout=1)
        except asyncio.TimeoutError:
            pass
        return await real_da_dung_ky(c, user_id)

    monkeypatch.setattr(budget, "da_dung_ky", da_dung_ky_meeting_point)

    other = await asyncpg.connect(DATABASE_URL)
    try:
        await asyncio.gather(budget.tinh_han_muc(conn, USER), budget.tinh_han_muc(other, USER))
    finally:
        await other.close()

    assert await _repayments(conn) == [(_this_term(), 30_000)]


async def test_admins_never_settle(conn, admin_in_db, cleanup):
    """Admin không bị chặn nên không đọc sổ nào — kho âm của admin cũng không bị trừ vào đâu."""
    await _debt_of(conn, cleanup, granted=50_000, spent=30_000, user_id=ADMIN_ID)

    hm = await budget.tinh_han_muc(conn, {"sub": ADMIN_ID, "email": ADMIN_EMAIL})

    assert hm["khong_gioi_han"] is True
    assert await _repayments(conn, ADMIN_ID) == []
    assert await budget.kho_con_lai(conn, ADMIN_ID) == -30_000
