"""
`GET /api/admin/billing` — tab "Quota & Chi phí" (Đợt 18). Phần thuần ở tests/unit/test_billing.py.

🚨 Lưới quan trọng nhất của file này là `test_account_row_matches_reward_bank_and_free_quota`: số trên tab
phải BẰNG ĐÚNG số mà cổng chặn ở app/budget.py đang dùng. Hai phép tính viết ở hai nơi, nên chỉ có test
đọc cả hai trên cùng một sổ mới bắt được lúc chúng lệch nhau.

Mọi thứ seed thẳng bằng SQL theo nếp tests/unit/test_budget_reward_bank.py — không đi qua luồng duyệt,
vì cái cần kiểm là phép ĐỌC sổ chứ không phải phép ghi.
"""

import uuid

import pytest

from app import billing, budget, labeling
from app.embedding import EMBED_MODEL
from tests.conftest import ADMIN_ID, USER_EMAIL, USER_ID

URL = "/api/admin/billing"


@pytest.fixture(autouse=True)
async def _clean_ledgers(conn):
    """Báo cáo đọc TOÀN BỘ sổ, nên rác của test khác làm lệch mọi tổng — dọn cả trước lẫn sau."""

    async def clean():
        await conn.execute("DELETE FROM ai_usage")
        await conn.execute("DELETE FROM reward_debt_repayments")
        await conn.execute("DELETE FROM contribution_reward_spend")
        await conn.execute("DELETE FROM contribution_reward_grants")
        await conn.execute("DELETE FROM chat_answers")
        await conn.execute("DELETE FROM chat_conversations")

    await clean()
    yield
    await clean()


@pytest.fixture
async def docs(conn):
    """Tài liệu để thoả khoá ngoại của sổ thưởng. Phải khai SAU `user_in_db`/`admin_in_db` trong chữ ký
    test: `documents.uploaded_by` không có ON DELETE, nên tài liệu phải xoá trước người đăng."""
    created: list[uuid.UUID] = []
    yield created
    for doc_id in created:
        await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


async def _document(conn, docs, uploader: str = USER_ID) -> uuid.UUID:
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, file_name, uploaded_by) "
        "VALUES ($1, $2, 'exam', 'de.pdf', $3)",
        doc_id, course_id, uuid.UUID(uploader),
    )
    docs.append(doc_id)
    return doc_id


async def _grant(conn, document_id, tokens: int, *, user_id: str = USER_ID, at: str = None,
                 suggested: int = None, granted_by: str = None) -> uuid.UUID:
    """`at` là timestamptz dạng chữ (kèm múi giờ); bỏ trống là bây giờ."""
    return await conn.fetchval(
        "INSERT INTO contribution_reward_grants "
        "(document_id, user_id, granted_tokens, suggested_tokens, granted_by, granted_at) "
        "VALUES ($1, $2, $3, $4, $5, coalesce($6::text::timestamptz, now())) RETURNING id",
        document_id, uuid.UUID(user_id), tokens, suggested,
        uuid.UUID(granted_by) if granted_by else None, at,
    )


async def _revoke(conn, grant_id, *, at: str = None) -> None:
    await conn.execute(
        "UPDATE contribution_reward_grants SET revoked_at = coalesce($2::text::timestamptz, now()), "
        "revoked_reason = 'test' WHERE id = $1",
        grant_id, at,
    )


async def _turn(conn, user_id, *, model="gemini-2.5-flash", gen_in=0, gen_out=0, rw_in=0, rw_out=0,
                error=None, spend: int = 0, used_vector: bool = False, query: str = "billing test",
                query_rewritten: str = None) -> uuid.UUID:
    """Một lượt chat; `spend` > 0 thì ghi kèm dòng tiêu kho gắn `answer_id`, như routes/chat.py::_ghi_log."""
    answer_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO chat_answers (id, user_id, query, used_vector, mode, model, prompt_tokens, "
        "output_tokens, rewrite_prompt_tokens, rewrite_output_tokens, error, query_rewritten) "
        "VALUES ($1, $2, $3, $4, 'generate', $5, $6, $7, $8, $9, $10, $11)",
        answer_id, uuid.UUID(user_id) if user_id else None, query, used_vector, model,
        gen_in, gen_out, rw_in, rw_out, error, query_rewritten,
    )
    if spend:
        await budget.ghi_kho_tru(conn, uuid.UUID(user_id), answer_id, spend)
    return answer_id


async def _usage(conn, purpose: str, *, model: str, doc_type: str = None, user_id: str = None,
                 input_tokens: int = None, output_tokens: int = None, thinking_tokens: int = None,
                 items: int = None, input_chars: int = None, at: str = None) -> None:
    """Một dòng sổ `ai_usage`, đúng hình dạng app/ai_usage.py ghi. `at` như ở `_grant`."""
    await conn.execute(
        "INSERT INTO ai_usage (purpose, doc_type, model, user_id, input_tokens, output_tokens, "
        "thinking_tokens, items, input_chars, created_at) "
        "VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, coalesce($10::text::timestamptz, now()))",
        purpose, doc_type, model, uuid.UUID(user_id) if user_id else None,
        input_tokens, output_tokens, thinking_tokens, items, input_chars, at,
    )


def _row(report: dict, user_id: str) -> dict:
    return next(a for a in report["accounts"] if a["id"] == user_id)


async def _report(client, headers, term: str = None) -> dict:
    res = await client.get(URL, headers=headers, params={"term": term} if term else None)
    assert res.status_code == 200, res.text
    return res.json()


async def test_billing_is_admin_only(client, user_headers):
    assert (await client.get(URL)).status_code == 401
    assert (await client.get(URL, headers=user_headers)).status_code == 403


async def test_account_row_matches_reward_bank_and_free_quota(client, conn, admin_headers, user_in_db, docs):
    """Số dư phải bằng `budget.kho_con_lai`, miễn phí kỳ phải bằng `budget.da_dung_ky` — tab hiện lệch
    cổng chặn là admin đọc một hệ khác với hệ đang chạy."""
    await _grant(conn, await _document(conn, docs), 50_000)
    await _grant(conn, await _document(conn, docs), 10_000)
    await _turn(conn, USER_ID, gen_in=6_000, gen_out=1_500, spend=7_500)   # kho gánh trọn
    await _turn(conn, USER_ID, gen_in=3_000, gen_out=500)                  # miễn phí kỳ

    row = _row(await _report(client, admin_headers), USER_ID)

    assert row["balance"] == await budget.kho_con_lai(conn, USER_ID) == 52_500
    assert row["free_used"] == (await budget.da_dung_ky(conn, USER_ID))["da_dung"] == 3_500
    assert (row["granted"], row["spent"], row["rewarded_documents"]) == (60_000, 7_500, 2)
    assert row["chat_tokens_term"] == 11_000
    assert row["is_admin"] is False


async def test_revoked_spend_is_debt_until_repaid(client, conn, admin_headers, user_in_db, docs):
    """Đợt 18.2: thu hồi sau khi đã tiêu là NỢ — số dư kho âm, tab tách thành "Còn phải trừ". Sau khi lần đọc
    hạn mức của người đó trừ nợ vào miễn phí kỳ, cả số dư lẫn miễn phí kỳ vẫn phải khớp đúng `budget`."""
    grant_id = await _grant(conn, await _document(conn, docs), 50_000)
    await _turn(conn, USER_ID, gen_in=25_000, gen_out=5_000, spend=30_000)
    await _revoke(conn, grant_id)

    report = await _report(client, admin_headers)
    row = _row(report, USER_ID)
    assert (row["granted"], row["revoked"], row["spent"]) == (50_000, 50_000, 30_000)
    assert (row["balance"], row["debt"], row["repaid"]) == (0, 30_000, 0)
    assert row["balance"] - row["debt"] == await budget.kho_con_lai(conn, USER_ID)
    total = report["fund"]["total"]
    assert total["granted"] - total["revoked"] - total["spent"] + total["repaid"] == total["balance"] - total["debt"]

    await budget.tinh_han_muc(conn, {"sub": USER_ID, "email": USER_EMAIL})

    report = await _report(client, admin_headers)
    row = _row(report, USER_ID)
    assert (row["balance"], row["debt"], row["repaid"], row["repaid_term"]) == (0, 0, 30_000, 30_000)
    assert row["free_used"] == (await budget.da_dung_ky(conn, USER_ID))["da_dung"] == 30_000
    assert report["fund"]["term"]["repaid"] == 30_000

    # Trả hết nợ rồi mới được cấp lại (ví dụ kháng nghị thắng): lần cấp mới vào kho nguyên vẹn.
    await _grant(conn, await _document(conn, docs), 50_000)
    row = _row(await _report(client, admin_headers), USER_ID)
    assert (row["balance"], row["debt"]) == (50_000, 0)
    assert row["balance"] == await budget.kho_con_lai(conn, USER_ID)


async def test_term_boundary_uses_vietnam_midnight(client, conn, admin_headers, user_in_db, docs):
    """23:59 và 00:00 giờ VN đêm 25→26/07 cùng rơi vào ngày 25/07 theo UTC — cắt kỳ theo UTC sẽ dồn cả hai
    vào Kỳ 1."""
    await _grant(conn, await _document(conn, docs), 10_000, at="2026-07-25 23:59:00+07")
    await _grant(conn, await _document(conn, docs), 20_000, at="2026-07-26 00:00:00+07")

    first = await _report(client, admin_headers, "2026-01-01")
    second = await _report(client, admin_headers, "2026-07-26")

    assert _row(first, USER_ID)["granted_term"] == first["fund"]["term"]["granted"] == 10_000
    assert _row(second, USER_ID)["granted_term"] == second["fund"]["term"]["granted"] == 20_000
    assert first["term"] == {"start": "2026-01-01", "end": "2026-07-25", "label": "Kỳ 1/2026",
                             "free_quota_from": None}
    assert second["term"]["end"] == "2026-12-31"


async def test_decision_compares_total_after_decision_not_row_difference(
    client, conn, admin_headers, user_in_db, docs
):
    """Sổ ghi PHẦN CHÊNH, đề xuất là mức CẢ tài liệu. So dòng chênh với đề xuất thì lượt nâng 30k → 50k
    (đề xuất 50k) thành "thấp hơn 30.000" — sai hẳn chiều."""
    raised = await _document(conn, docs)
    await _grant(conn, raised, 30_000, suggested=50_000, granted_by=ADMIN_ID, at="2026-08-01 09:00:00+07")
    await _grant(conn, raised, 20_000, suggested=50_000, granted_by=ADMIN_ID, at="2026-08-02 09:00:00+07")

    regranted = await _document(conn, docs)
    first = await _grant(conn, regranted, 50_000, suggested=50_000, granted_by=ADMIN_ID,
                         at="2026-08-03 09:00:00+07")
    await _revoke(conn, first, at="2026-08-04 09:00:00+07")
    await _grant(conn, regranted, 30_000, suggested=40_000, granted_by=ADMIN_ID, at="2026-08-05 09:00:00+07")

    await _grant(conn, await _document(conn, docs), 5_000, suggested=0, granted_by=ADMIN_ID,
                 at="2026-08-06 09:00:00+07")
    await _grant(conn, await _document(conn, docs), 50_000, at="2026-08-07 09:00:00+07")   # cấp tự động cũ

    decisions = (await _report(client, admin_headers, "2026-07-26"))["fund"]["decisions"]

    # 30k/50k thấp 20k · 50k/50k khớp · 50k/50k khớp · 30k/40k thấp 10k (dòng đã thu hồi không cộng) · 5k/0 cao 5k
    assert decisions == {
        "count": 5,
        "with_suggestion": 5,
        "above": {"count": 1, "tokens": 5_000},
        "below": {"count": 2, "tokens": 30_000},
    }


async def test_daily_usage_splits_free_reward_admin_and_counts_blocked(
    client, conn, admin_headers, user_in_db, docs
):
    await _grant(conn, await _document(conn, docs), 50_000)
    await _turn(conn, USER_ID, gen_in=8_000, gen_out=2_000, spend=4_000)
    await _turn(conn, ADMIN_ID, gen_in=1_000)
    await _turn(conn, USER_ID, model=None, error="budget:chung")
    await _turn(conn, USER_ID, model=None, error="budget:nguoi")

    report = await _report(client, admin_headers)
    days = report["usage"]["days"]
    today = days[-1]

    assert len(days) == 30
    assert (today["free"], today["reward"], today["admin"]) == (6_000, 4_000, 1_000)
    assert today["blocked"] == {"system": 1, "account": 1}
    assert report["usage"]["today"] == {"input": 9_000, "output": 2_000}
    assert report["cost"]["last_30_days_tokens"] == report["cost"]["term_tokens"] == 11_000
    assert report["prices"]["unpriced_models"] == []


async def test_admin_accounts_stay_out_of_fund_totals(client, conn, admin_headers, user_in_db, docs):
    """Admin không bị chặn và không tiêu kho, nên số dư của họ không phải khoản nợ nào của quỹ."""
    await _grant(conn, await _document(conn, docs, uploader=ADMIN_ID), 51_000, user_id=ADMIN_ID)
    await _grant(conn, await _document(conn, docs), 10_000)

    report = await _report(client, admin_headers)
    fund = report["fund"]

    assert fund["total"]["granted"] == fund["total"]["balance"] == 10_000
    assert fund["max_daily_draw"] == 10_000
    assert fund["admin_accounts"] == {"count": 1, "balance": 51_000}
    assert [a["id"] for a in report["accounts"]] == [USER_ID, ADMIN_ID]
    admin_row = report["accounts"][-1]
    assert admin_row["is_admin"] is True
    assert admin_row["free_used"] is None


async def test_other_usage_reports_labeling_and_estimated_embedding(client, conn, admin_headers, user_in_db):
    lite, flash = labeling.MODEL, labeling.FALLBACK_MODEL
    await _usage(conn, "label", doc_type="exam", model=lite, user_id=USER_ID, input_tokens=3_100, output_tokens=250)
    await _usage(conn, "label", doc_type="exam", model=flash, user_id=USER_ID, input_tokens=3_100,
                 output_tokens=250, thinking_tokens=900)
    await _usage(conn, "pick_course", model=lite, user_id=USER_ID, input_tokens=750, output_tokens=60)
    await _usage(conn, "embed_document", model=EMBED_MODEL, items=12, input_chars=2_310)
    # Câu gõ ngắn nhưng câu đem đi embed (sau bước hiểu câu hỏi) dài 231 ký tự: phải đếm câu sau.
    await _turn(conn, USER_ID, used_vector=True, query="ngắn", query_rewritten="x" * 231)
    await _turn(conn, USER_ID)   # used_vector = false: không gọi embed

    report = await _report(client, admin_headers)
    other = report["other_usage"]
    rows = {(r["kind"], r["doc_type"]): r for r in other["term"]["rows"]}

    assert list(rows) == [
        ("label", "exam"), ("pick_course", None), ("embed_document", None), ("embed_chat_query", None),
    ]
    exam = rows[("label", "exam")]
    assert (exam["calls"], exam["input_tokens"], exam["output_tokens"], exam["thinking_tokens"]) == (
        2, 6_200, 500, 900,
    )
    assert (rows[("embed_document", None)]["calls"], rows[("embed_document", None)]["input_tokens"]) == (12, 1_000)
    chat_query = rows[("embed_chat_query", None)]
    assert (chat_query["calls"], chat_query["input_tokens"], chat_query["estimated"]) == (1, 100, True)

    assert other["term"]["thinking_tokens"] == 900
    assert other["tracked_since"] == billing.today_vn().isoformat()
    assert other["last_30_days"] == {
        k: other["term"][k] for k in ("label_usd", "embed_usd", "attachment_usd", "document_ai_usd", "tokens")
    }
    assert other["term"]["attachment_usd"] == 0
    assert report["prices"]["embedding"] == {
        "model": EMBED_MODEL, "input": billing.EMBED_PRICE_INPUT, "chars_per_token": billing.EMBED_CHARS_PER_TOKEN,
    }
    assert report["prices"]["unpriced_models"] == []
    # `cost` vẫn CHỈ là chat: hai lượt chat ở trên không có token sinh nào.
    assert report["cost"]["term_tokens"] == 0


async def test_other_usage_is_empty_before_the_ledger_has_rows(client, admin_headers):
    other = (await _report(client, admin_headers))["other_usage"]
    assert other["tracked_since"] is None
    assert other["term"] == {
        "rows": [], "label_usd": 0, "embed_usd": 0, "attachment_usd": 0, "document_ai_usd": 0, "tokens": 0,
        "thinking_tokens": 0,
    }


async def test_other_usage_reports_chat_attachments(client, conn, admin_headers, user_in_db):
    """Plan B: lượt vision đọc trang scan đi theo token thật, embed chunk file theo ký tự; cả hai vào `attachment_usd`."""
    lite = labeling.MODEL
    await _usage(conn, "extract_chat_attachment", model=lite, user_id=USER_ID, input_tokens=5_000,
                 output_tokens=1_200, items=4)
    await _usage(conn, "embed_chat_attachment", model=EMBED_MODEL, user_id=USER_ID, items=9, input_chars=4_620)
    await _usage(conn, "embed_document", model=EMBED_MODEL, items=12, input_chars=2_310)

    other = (await _report(client, admin_headers))["other_usage"]["term"]
    rows = {r["kind"]: r for r in other["rows"]}

    assert list(rows) == ["extract_chat_attachment", "embed_document", "embed_chat_attachment"]
    assert (rows["extract_chat_attachment"]["calls"], rows["extract_chat_attachment"]["input_tokens"]) == (1, 5_000)
    assert (rows["embed_chat_attachment"]["calls"], rows["embed_chat_attachment"]["input_tokens"]) == (9, 2_000)
    assert other["attachment_usd"] == pytest.approx(
        rows["extract_chat_attachment"]["usd"] + rows["embed_chat_attachment"]["usd"], abs=1e-6,
    )
    assert other["embed_usd"] == rows["embed_document"]["usd"]


async def test_other_usage_reports_document_ai(client, conn, admin_headers, user_in_db):
    """Migration 093: vision + embed của bản đọc tài liệu và lượt sinh tóm tắt vào `document_ai_usd`."""
    lite = labeling.MODEL
    await _usage(conn, "extract_document_read", model=lite, user_id=USER_ID, input_tokens=4_000,
                 output_tokens=900, items=1)
    await _usage(conn, "document_study", model=lite, user_id=USER_ID, input_tokens=6_000, output_tokens=300)
    await _usage(conn, "embed_document_read", model=EMBED_MODEL, user_id=USER_ID, items=7, input_chars=4_620)

    other = (await _report(client, admin_headers))["other_usage"]["term"]
    rows = {r["kind"]: r for r in other["rows"]}

    assert list(rows) == ["extract_document_read", "document_study", "embed_document_read"]
    assert (rows["embed_document_read"]["calls"], rows["embed_document_read"]["input_tokens"]) == (7, 2_000)
    assert other["document_ai_usd"] == pytest.approx(sum(r["usd"] for r in rows.values()), abs=1e-6)
    assert other["embed_usd"] == 0 and other["attachment_usd"] == 0


async def test_label_calls_column_counts_upload_calls_in_term(client, conn, admin_headers, user_in_db):
    """Người chỉ upload (chưa chat, chưa được cấp gì) vẫn có dòng ở bảng C. Đếm cả chọn môn, không đếm
    embed; lượt thuộc kỳ trước không tính vào kỳ này — cắt ở nửa đêm giờ VN như mọi sổ khác."""
    lite, flash = labeling.MODEL, labeling.FALLBACK_MODEL
    await _usage(conn, "label", doc_type="exam", model=lite, user_id=USER_ID, input_tokens=3_100,
                 output_tokens=250, at="2026-07-25 23:59:00+07")
    await _usage(conn, "label", doc_type="book", model=lite, user_id=USER_ID, input_tokens=2_800,
                 output_tokens=300, at="2026-07-26 00:00:00+07")
    await _usage(conn, "label", doc_type="book", model=flash, user_id=USER_ID, input_tokens=2_800,
                 output_tokens=300, thinking_tokens=500, at="2026-08-01 10:00:00+07")
    await _usage(conn, "pick_course", model=lite, user_id=USER_ID, input_tokens=750, output_tokens=60,
                 at="2026-08-01 10:01:00+07")
    await _usage(conn, "embed_document", model=EMBED_MODEL, items=3, input_chars=900, at="2026-08-01 10:02:00+07")

    second = _row(await _report(client, admin_headers, "2026-07-26"), USER_ID)
    first = _row(await _report(client, admin_headers, "2026-01-01"), USER_ID)

    assert (second["label_calls_term"], second["chat_tokens_term"], second["granted"]) == (3, 0, 0)
    lite_in, lite_out = billing.GEMINI_PRICES[lite]
    flash_in, flash_out = billing.GEMINI_PRICES[flash]
    expected = (2_800 * lite_in + 300 * lite_out + 2_800 * flash_in + (300 + 500) * flash_out
                + 750 * lite_in + 60 * lite_out) / 1_000_000
    assert second["label_usd_term"] == pytest.approx(expected, abs=1e-6)
    assert first["label_calls_term"] == 1


async def test_invalid_term_returns_400(client, admin_headers):
    for term in ("2026-07-27", "khong-phai-ngay", "2099-01-01"):
        res = await client.get(URL, headers=admin_headers, params={"term": term})
        assert res.status_code == 400, term
        assert res.json()["detail"]
