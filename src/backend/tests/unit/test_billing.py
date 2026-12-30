"""
Tab "Quota & Chi phí" (app/billing.py, Đợt 18) — phần THUẦN: kỳ ngân sách, giá, quỹ thưởng, token theo
ngày. Không chạm DB; phần SQL và phép khớp với cổng chặn ở tests/api/test_admin_billing.py.

Hai lưới quan trọng nhất ở đây không kiểm phép tính mà kiểm GIẢ ĐỊNH của phép tính: model nào cũng có
giá, và sổ token phủ đủ phần Google tính tiền. Hỏng một trong hai thì USD trên tab sai mà không báo gì.
"""

from datetime import date, timedelta

import pytest

from app import answering, billing, budget, labeling, query_rewrite
from tests.conftest import ADMIN_EMAIL, USER_EMAIL

TODAY = date(2026, 9, 16)


# ── Giả định của bảng giá ─────────────────────────────────────────────────────


def test_every_chat_model_has_a_price():
    """Đổi model ở answering.py/query_rewrite.py mà quên thêm giá thì lượt đó bị tính theo giá cao nhất
    và gắn cờ — đỏ ở đây trước khi tới tay admin."""
    for model in (answering.MODEL, answering.FALLBACK_MODEL, query_rewrite.MODEL):
        assert model in billing.GEMINI_PRICES, f"{model} chưa có giá trong billing.GEMINI_PRICES"


def test_generation_does_not_think_so_ledger_covers_billed_output():
    """Sổ ghi `candidates_token_count`, không gồm token suy nghĩ — mà Google tính tiền cả chúng. Bật
    thinking thì USD trên tab hụt âm thầm: đọc docstring app/billing.py rồi mới sửa test này."""
    assert answering.THINKING_BUDGET == 0


def test_labeling_models_have_a_price():
    """Gắn nhãn chạy flash-lite, dự phòng flash: thiếu giá thì bảng ngoài chat tính theo giá cao nhất."""
    for model in (labeling.MODEL, labeling.FALLBACK_MODEL):
        assert model in billing.GEMINI_PRICES, f"{model} chưa có giá trong billing.GEMINI_PRICES"


# ── Kỳ ngân sách ──────────────────────────────────────────────────────────────


def test_terms_run_from_first_data_to_today():
    assert billing.list_terms(date(2025, 12, 31), TODAY) == [
        date(2026, 7, 26), date(2026, 1, 1), date(2025, 7, 26),
    ]
    assert billing.list_terms(date(2026, 7, 26), TODAY) == [date(2026, 7, 26)]
    assert billing.list_terms(None, TODAY) == [date(2026, 7, 26)]
    assert billing.term_label(date(2026, 1, 1)) == "Kỳ 1/2026"
    assert billing.term_label(date(2026, 7, 26)) == "Kỳ 2/2026"


def test_parse_term_rejects_bad_start_and_future_terms():
    assert billing.parse_term(None, TODAY) == date(2026, 7, 26)
    assert billing.parse_term("", TODAY) == date(2026, 7, 26)
    assert billing.parse_term("2026-01-01", TODAY) == date(2026, 1, 1)
    for raw in ("2026-07-27", "khong-phai-ngay", "2027-01-01"):
        with pytest.raises(ValueError):
            billing.parse_term(raw, TODAY)


def test_free_quota_window_starts_at_cutover(monkeypatch):
    """Không hồi tố (app/budget.py, mục 5): kỳ đã hết trước mốc triển khai thì không có hạn mức kỳ."""
    monkeypatch.setattr(budget, "NGAY_TRIEN_KHAI_KY", date(2026, 8, 21))
    assert billing.free_quota_start(date(2026, 1, 1)) is None
    assert billing.free_quota_start(date(2026, 7, 26)) == date(2026, 8, 21)
    assert billing.free_quota_start(date(2027, 1, 1)) == date(2027, 1, 1)


# ── Giá ───────────────────────────────────────────────────────────────────────


def test_turn_cost_prices_rewrite_with_rewrite_model():
    """Dòng sổ không ghi model của bước viết lại: token viết lại luôn theo giá `query_rewrite.MODEL`,
    kể cả khi bước sinh chạy model khác, và kể cả lượt không sinh (model NULL)."""
    flash_in, _ = billing.GEMINI_PRICES["gemini-2.5-flash"]
    rw_in, rw_out = billing.GEMINI_PRICES[query_rewrite.MODEL]

    usd, priced = billing.turn_cost("gemini-2.5-flash", 1_000_000, 0, 1_000_000, 1_000_000)
    assert priced
    assert usd == pytest.approx(flash_in + rw_in + rw_out)

    usd, priced = billing.turn_cost(None, None, None, 500_000, None)
    assert priced
    assert usd == pytest.approx(rw_in / 2)


def test_unknown_model_uses_highest_price_and_is_flagged():
    highest_in = max(p[0] for p in billing.GEMINI_PRICES.values())
    highest_out = max(p[1] for p in billing.GEMINI_PRICES.values())

    usd, priced = billing.turn_cost("gemini-9-ultra", 1_000_000, 1_000_000, 0, 0)
    assert not priced
    assert usd == pytest.approx(highest_in + highest_out)

    _, priced = billing.turn_cost(None, 10, 0, 0, 0)
    assert not priced

    # Không có token sinh thì model lạ chẳng làm sai con số nào — không gắn cờ.
    assert billing.turn_cost("gemini-9-ultra", 0, 0, 0, 0) == (0.0, True)


# ── Quỹ thưởng ────────────────────────────────────────────────────────────────


def test_balance_and_debt_follow_reward_bank_rule():
    assert billing.account_position(50_000, 20_000, 0) == (30_000, 0)
    assert billing.account_position(0, 30_000, 0) == (0, 30_000)            # thu hồi sau khi đã tiêu ⇒ nợ
    assert billing.account_position(50_000, 60_000, 0) == (0, 10_000)       # tiêu trừ vào lần cấp còn hiệu lực trước
    assert billing.account_position(0, 30_000, 15_000) == (0, 15_000)       # đã trừ một phần vào miễn phí kỳ
    assert billing.account_position(50_000, 30_000, 30_000) == (50_000, 0)  # trả hết nợ, rồi được cấp lại
    assert billing.account_position(0, 0, 0) == (0, 0)


def _account(granted=0, revoked=0, spent=0, repaid=0, *, is_admin=False, granted_term=0, revoked_term=0,
             spent_term=0, repaid_term=0):
    balance, debt = billing.account_position(granted - revoked, spent, repaid)
    return {
        "is_admin": is_admin, "granted": granted, "revoked": revoked, "spent": spent,
        "repaid": repaid, "debt": debt, "balance": balance,
        "granted_term": granted_term, "revoked_term": revoked_term, "spent_term": spent_term,
        "repaid_term": repaid_term,
    }


def test_fund_totals_reconcile_and_exclude_admins():
    fund = billing.summarize_fund([
        _account(100_000, 50_000, 80_000, 20_000,
                 granted_term=50_000, revoked_term=50_000, spent_term=80_000, repaid_term=20_000),
        _account(50_000, 0, 10_000, granted_term=50_000, spent_term=10_000),
        _account(51_000, is_admin=True, granted_term=51_000),
    ])

    total = fund["total"]
    assert total == {
        "granted": 150_000, "revoked": 50_000, "spent": 90_000, "repaid": 20_000, "debt": 10_000, "balance": 40_000,
    }
    assert total["granted"] - total["revoked"] - total["spent"] + total["repaid"] == total["balance"] - total["debt"]
    assert fund["term"] == {"granted": 100_000, "revoked": 50_000, "spent": 90_000, "repaid": 20_000}
    assert fund["admin_accounts"] == {"count": 1, "balance": 51_000}


def test_max_daily_draw_caps_each_account_at_daily_limit():
    """Kho miễn trừ trần chung nên sức rút một ngày là Σ min(số dư, trần rút ngày) — một tài khoản số dư
    lớn không kéo con số này vượt đúng một suất ngày."""
    fund = billing.summarize_fund([
        _account(500_000),
        _account(20_000),
        _account(10_000, 10_000),               # đã thu hồi hết, số dư 0
        _account(900_000, is_admin=True),       # admin không tiêu kho
    ])
    assert fund["max_daily_draw"] == budget.TRAN_KHO_NGAY + min(20_000, budget.TRAN_KHO_NGAY)
    assert fund["accounts_with_balance"] == 2


def test_decisions_split_above_and_below_suggestion():
    summary = billing.summarize_decisions([
        {"suggested_tokens": 50_000, "total_after": 30_000},   # thấp hơn 20.000
        {"suggested_tokens": 10_000, "total_after": 25_000},   # cao hơn 15.000
        {"suggested_tokens": 0, "total_after": 1_000},         # cao hơn 1.000
        {"suggested_tokens": 40_000, "total_after": 40_000},   # khớp
        {"suggested_tokens": None, "total_after": 5_000},      # loại chưa có thang gợi ý
    ])
    assert summary == {
        "count": 5,
        "with_suggestion": 4,
        "above": {"count": 2, "tokens": 16_000},
        "below": {"count": 1, "tokens": 20_000},
    }


# ── Token chat theo ngày ──────────────────────────────────────────────────────


def _turn(day, model=None, *, gen_in=0, gen_out=0, rw_in=0, rw_out=0, email=USER_EMAIL, reward=None, error=None):
    return {
        "day": day, "model": model, "error": error,
        "prompt_tokens": gen_in, "output_tokens": gen_out,
        "rewrite_prompt_tokens": rw_in, "rewrite_output_tokens": rw_out,
        "email": email, "reward_tokens": reward,
    }


def test_days_split_reward_share_and_fill_missing_days():
    flash = "gemini-2.5-flash"
    out = billing.summarize_days([
        _turn(TODAY, flash, gen_in=8_000, gen_out=2_000, reward=4_000),
        _turn(TODAY, flash, gen_in=1_000, reward=5_000),                  # kho ghi dư ⇒ chặn ở tổng lượt
        _turn(TODAY, flash, gen_in=1_000, email=ADMIN_EMAIL),
        _turn(TODAY, error="budget:chung"),
        _turn(TODAY, error="budget:nguoi"),
        _turn(TODAY - timedelta(days=2), rw_in=500, email=None),          # tài khoản đã xoá
        _turn(TODAY - timedelta(days=30), flash, gen_in=9_999),           # ngoài cửa sổ
    ], TODAY)

    assert len(out["days"]) == billing.DAILY_WINDOW_DAYS
    assert out["days"][0]["date"] == (TODAY - timedelta(days=29)).isoformat()
    assert out["days"][-1]["date"] == TODAY.isoformat()

    today = out["days"][-1]
    assert (today["free"], today["reward"], today["admin"]) == (6_000, 5_000, 1_000)
    assert today["blocked"] == {"system": 1, "account": 1}
    assert out["days"][-3]["free"] == 500
    assert out["days"][0] == {
        "date": out["days"][0]["date"], "free": 0, "reward": 0, "admin": 0,
        "usd": {"free": 0.0, "reward": 0.0, "admin": 0.0}, "blocked": {"system": 0, "account": 0},
    }

    shared, _ = billing.turn_cost(flash, 8_000, 2_000, 0, 0)
    capped, _ = billing.turn_cost(flash, 1_000, 0, 0, 0)
    assert today["usd"]["reward"] == pytest.approx(shared * 0.4 + capped, abs=1e-6)
    assert today["usd"]["free"] == pytest.approx(shared * 0.6, abs=1e-6)
    assert out["tokens"] == 10_000 + 1_000 + 1_000 + 500
    assert out["unpriced_models"] == []


# ── Gọi Gemini ngoài chat ─────────────────────────────────────────────────────


def test_embed_tokens_are_estimated_from_chars():
    """Sổ lưu ký tự; token và USD suy ra lúc đọc theo `EMBED_CHARS_PER_TOKEN`."""
    assert billing.estimate_embed_tokens(231) == 100
    assert billing.estimate_embed_tokens(0) == billing.estimate_embed_tokens(None) == 0
    assert billing.embed_cost(2_310_000) == pytest.approx(billing.EMBED_PRICE_INPUT)


def _generation(purpose, doc_type, model, *, calls, input_tokens, output_tokens, thinking_tokens=0):
    return {
        "purpose": purpose, "doc_type": doc_type, "model": model, "calls": calls,
        "input_tokens": input_tokens, "output_tokens": output_tokens, "thinking_tokens": thinking_tokens,
    }


def test_other_usage_bills_thinking_as_output_and_orders_rows():
    lite, flash = labeling.MODEL, labeling.FALLBACK_MODEL
    out = billing.summarize_other_usage(
        [
            _generation("pick_course", None, lite, calls=2, input_tokens=1_500, output_tokens=100),
            _generation("label", "link", lite, calls=1, input_tokens=1_600, output_tokens=200),
            _generation("label", "exam", flash, calls=1, input_tokens=3_000, output_tokens=300,
                        thinking_tokens=1_200),
            _generation("label", "exam", lite, calls=3, input_tokens=9_000, output_tokens=750),
            _generation("label", None, "gemini-9-ultra", calls=1, input_tokens=1_000, output_tokens=0),
        ],
        {"items": 455, "chars": 168_000},
        {"queries": 0, "chars": 0},
        {"items": 0, "chars": 0},
    )

    # Theo tab upload, loại không rõ cuối nhóm gắn nhãn; dòng câu hỏi chat không có lượt nào thì bỏ.
    assert [(r["kind"], r["doc_type"]) for r in out["rows"]] == [
        ("label", "exam"), ("label", "link"), ("label", None), ("pick_course", None), ("embed_document", None),
    ]

    # Lượt dự phòng flash gộp chung dòng với flash-lite, mỗi phần tính theo giá model của nó.
    exam = out["rows"][0]
    assert (exam["calls"], exam["input_tokens"], exam["output_tokens"], exam["thinking_tokens"]) == (
        4, 12_000, 1_050, 1_200,
    )
    lite_in, lite_out = billing.GEMINI_PRICES[lite]
    flash_in, flash_out = billing.GEMINI_PRICES[flash]
    exam_usd = (9_000 * lite_in + 750 * lite_out + 3_000 * flash_in + (300 + 1_200) * flash_out) / 1_000_000
    assert exam["usd"] == pytest.approx(exam_usd, abs=1e-6)
    assert exam["estimated"] is False

    embed = out["rows"][-1]
    assert (embed["calls"], embed["input_tokens"], embed["output_tokens"], embed["estimated"]) == (
        455, 72_727, None, True,
    )
    assert embed["usd"] == pytest.approx(72_727 * billing.EMBED_PRICE_INPUT / 1_000_000, abs=1e-6)

    label_rows = out["rows"][:4]
    assert out["label_usd"] == pytest.approx(sum(r["usd"] for r in label_rows), abs=1e-6)
    assert out["embed_usd"] == embed["usd"]
    assert out["thinking_tokens"] == 1_200
    assert out["tokens"] == (12_000 + 1_050 + 1_200) + (1_600 + 200) + 1_000 + (1_500 + 100) + 72_727
    assert out["unpriced_models"] == ["gemini-9-ultra"]
    assert out["attachment_usd"] == 0


def test_other_usage_puts_chat_attachments_in_their_own_bucket():
    """Vision đọc trang scan và embed chunk của PDF đính kèm (Plan B) cộng vào `attachment_usd`, không vào
    `embed_usd`: hai khoản này lớn lên theo số file người dùng gửi, không theo kho tài liệu."""
    lite = labeling.MODEL
    out = billing.summarize_other_usage(
        [
            _generation("extract_chat_attachment", None, lite, calls=3, input_tokens=9_000, output_tokens=2_400),
            _generation("pick_course", None, lite, calls=1, input_tokens=700, output_tokens=50),
        ],
        {"items": 10, "chars": 2_310},
        {"queries": 0, "chars": 0},
        {"items": 40, "chars": 23_100},
    )

    assert [r["kind"] for r in out["rows"]] == [
        "pick_course", "extract_chat_attachment", "embed_document", "embed_chat_attachment",
    ]
    rows = {r["kind"]: r for r in out["rows"]}
    vision = rows["extract_chat_attachment"]
    lite_in, lite_out = billing.GEMINI_PRICES[lite]
    assert vision["usd"] == pytest.approx((9_000 * lite_in + 2_400 * lite_out) / 1_000_000, abs=1e-6)
    assert vision["estimated"] is False
    attach_embed = rows["embed_chat_attachment"]
    assert (attach_embed["calls"], attach_embed["input_tokens"], attach_embed["estimated"]) == (40, 10_000, True)

    assert out["attachment_usd"] == pytest.approx(vision["usd"] + attach_embed["usd"], abs=1e-6)
    assert out["embed_usd"] == rows["embed_document"]["usd"]
    assert out["label_usd"] == rows["pick_course"]["usd"]


def test_other_usage_puts_document_ai_in_its_own_bucket():
    """Panel Hỏi AI trên trang tài liệu (migration 093): vision bản đọc, embed bản đọc và lượt sinh tóm tắt cộng vào
    `document_ai_usd`, không vào `embed_usd` hay `attachment_usd`."""
    lite = labeling.MODEL
    out = billing.summarize_other_usage(
        [
            _generation("document_study", None, lite, calls=2, input_tokens=8_000, output_tokens=400),
            _generation("extract_document_read", None, lite, calls=5, input_tokens=15_000, output_tokens=4_000),
            _generation("extract_chat_attachment", None, lite, calls=1, input_tokens=3_000, output_tokens=800),
        ],
        {"items": 10, "chars": 2_310},
        {"queries": 0, "chars": 0},
        {"items": 0, "chars": 0},
        {"items": 30, "chars": 46_200},
    )

    assert [r["kind"] for r in out["rows"]] == [
        "extract_chat_attachment", "extract_document_read", "document_study", "embed_document",
        "embed_document_read",
    ]
    rows = {r["kind"]: r for r in out["rows"]}
    read_embed = rows["embed_document_read"]
    assert (read_embed["calls"], read_embed["input_tokens"], read_embed["estimated"]) == (30, 20_000, True)

    assert out["document_ai_usd"] == pytest.approx(
        rows["document_study"]["usd"] + rows["extract_document_read"]["usd"] + read_embed["usd"], abs=1e-6,
    )
    assert out["attachment_usd"] == rows["extract_chat_attachment"]["usd"]
    assert out["embed_usd"] == rows["embed_document"]["usd"]


def test_other_usage_without_document_read_row_keeps_the_old_shape():
    out = billing.summarize_other_usage([], {"items": 0, "chars": 0}, {"queries": 0, "chars": 0},
                                        {"items": 0, "chars": 0})
    assert out["rows"] == [] and out["document_ai_usd"] == 0
