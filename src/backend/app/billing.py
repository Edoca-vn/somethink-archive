"""
Tab "Quota & Chi phí" của admin (Đợt 18, 16/09/2026) — CHỈ ĐỌC các sổ token, không ghi gì.

Năm sổ nguồn:
  · `chat_answers`               — token vào/ra của bước sinh và bước viết lại câu hỏi, model, tài khoản,
                                   lượt bị trần chặn (`error = 'budget:chung' | 'budget:nguoi'`).
  · `contribution_reward_grants` — mỗi lượt quyết thưởng: PHẦN CHÊNH đã cấp, mức đề xuất, ai cấp, thu hồi.
  · `contribution_reward_spend`  — mỗi lần trừ kho, gắn `answer_id` của lượt chat đã tiêu (ghi cùng
                                   transaction với dòng `chat_answers`, xem routes/chat.py::_ghi_log).
  · `reward_debt_repayments`     — phần miễn phí kỳ đã giữ lại để trả nợ thu hồi (Đợt 18.2, xem
                                   budget.settle_reward_debt). Cộng vào CẢ số dư kho lẫn miễn phí kỳ đã dùng.
  · `ai_usage`                   — lượt gọi Gemini NGOÀI chat (Đợt 18.1, xem app/ai_usage.py): gắn nhãn lúc
                                   upload, embed chunk tài liệu, và từ Plan B đọc trang scan + embed PDF đính
                                   kèm chat. Ở tab này chỉ đo; nơi DUY NHẤT dùng nó làm trần là trần trang
                                   vision mỗi ngày (app/pdf_vision.py), không liên quan quota token.

🚨 Số ở đây phải nói CÙNG một câu với phép chặn ở app/budget.py: số dư kho là `_KHO_CON_LAI_SQL` (âm thì
hiện thành "Còn phải trừ"), miễn phí kỳ đã dùng là `_DA_DUNG_KY_SQL` (khoá lại ở
tests/api/test_admin_billing.py). Đổi luật ở budget.py thì đổi ở đây — tab hiện một đằng, cổng chặn một
nẻo là đúng cái lỗi Đợt 10/08/2026 đã đi đóng.

"Kỳ" là KỲ NGÂN SÁCH của `budget.dau_ky` (01/01–25/07, 26/07–31/12), KHÔNG phải kỳ năm học của
app/academic_year.py. Lượt cấp tính vào kỳ theo `granted_at`, thu hồi theo `revoked_at`, lượt tiêu và
lượt chat theo `created_at`; mọi mốc cắt ở nửa đêm giờ VN.

USD là ƯỚC TÍNH theo bảng giá trong env (`GEMINI_PRICES`, `EMBED_PRICE_INPUT`), KHÔNG phải hoá đơn Google.
Ba mức chính xác khác nhau:
  · chat, gắn nhãn và đọc trang scan PDF đính kèm — đúng số token Google trả;
  · embedding — Developer API không trả số token (app/embedding.py), nên quy từ số KÝ TỰ theo
    `EMBED_CHARS_PER_TOKEN`. Chunk tài liệu và chunk PDF đính kèm lấy ký tự từ `ai_usage`; câu hỏi chat tính lại từ
    `chat_answers` (lượt `used_vector`), nên đếm được cả thời gian trước khi có sổ `ai_usage`.
Cố ý KHÔNG đo: tìm kiếm trên Bảng tin (mỗi lượt một câu ngắn, không đáng kể), `POST /api/chat/search` của
admin và lượt chạy eval (evals/ dùng chung GEMINI_API_KEY).
Token suy nghĩ (thinking) không có trong sổ chat (`candidates_token_count` không gồm chúng). Hiện đúng vì
`answering.THINKING_BUDGET = 0`; bật thinking lên là USD ở đây hụt mà không báo gì — có test canh. Sổ
`ai_usage` thì ghi riêng thinking và tính theo giá đầu ra.

Admin phân loại theo `ADMIN_EMAILS` HIỆN TẠI (`auth.is_admin_email`), không theo lúc phát sinh: tài khoản
thêm vào danh sách admin sau này kéo cả lịch sử sang phía admin. Admin không bị chặn và không bao giờ
tiêu kho (`budget.tinh_kho_tru` trả 0), nên bị tách khỏi mọi tổng quỹ.
"""

import os
from datetime import date, datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

from . import budget, query_rewrite
from .auth import is_admin_email
from .embedding import EMBED_MODEL

# USD / 1 triệu token (vào, ra) theo ai.google.dev ngày 16/09/2026 — Paid tier, prompt ≤ 200k token.
# Env-hoá để Google đổi giá thì sửa .env rồi `up -d backend`, không phải deploy lại code. Đổi model ở
# answering.py/query_rewrite.py mà quên thêm giá ở đây thì tests/unit/test_billing.py đỏ.
GEMINI_PRICES: dict[str, tuple[float, float]] = {
    "gemini-2.5-flash": (
        float(os.getenv("GEMINI_PRICE_FLASH_INPUT", "0.30")),
        float(os.getenv("GEMINI_PRICE_FLASH_OUTPUT", "2.50")),
    ),
    "gemini-2.5-flash-lite": (
        float(os.getenv("GEMINI_PRICE_FLASH_LITE_INPUT", "0.10")),
        float(os.getenv("GEMINI_PRICE_FLASH_LITE_OUTPUT", "0.40")),
    ),
}

# Model lạ (hoặc NULL) mà có token sinh: tính theo giá CAO NHẤT từng chiều và gắn cờ, thà ước dư còn hơn
# lặng lẽ tính 0 đồng.
_HIGHEST_PRICE = (
    max(p[0] for p in GEMINI_PRICES.values()),
    max(p[1] for p in GEMINI_PRICES.values()),
)

# Dòng sổ KHÔNG ghi model của bước viết lại câu hỏi — nó luôn là `query_rewrite.MODEL`.
_REWRITE_PRICE = GEMINI_PRICES.get(query_rewrite.MODEL, _HIGHEST_PRICE)

# USD / 1 triệu token vào của `embedding.EMBED_MODEL`. Trang giá ai.google.dev ngày 16/09/2026 KHÔNG còn
# dòng gemini-embedding-001 (chỉ còn gemini-embedding-2, 0,20); 0,15 là giá niêm yết cũ của 001. Đối chiếu
# với hoá đơn Google Cloud rồi sửa env nếu lệch.
EMBED_PRICE_INPUT = float(os.getenv("GEMINI_PRICE_EMBEDDING_INPUT", "0.15"))

# Ký tự / token của gemini-embedding-001 trên tiếng Việt. Đo 16/09/2026 bằng countTokens trên 12 chunk đề
# thi: 3.979 ký tự / 1.722 token. Văn xuôi giáo trình có thể khác — đo lại khi kho có chunk giáo trình.
# Sổ lưu KÝ TỰ, nên đổi số này không phải sửa dữ liệu.
EMBED_CHARS_PER_TOKEN = 2.31

# Cửa sổ biểu đồ token chat theo ngày, TÍNH CẢ hôm nay. Không theo kỳ đang chọn.
DAILY_WINDOW_DAYS = 30

_TZ = budget.MUI_GIO


# ── Kỳ ngân sách ──────────────────────────────────────────────────────────────


def today_vn() -> date:
    return datetime.now(ZoneInfo(_TZ)).date()


def term_end(start: date) -> date:
    """Mốc cuối KHÔNG bao gồm của kỳ bắt đầu ở `start` (= ngày đầu kỳ kế tiếp)."""
    return budget.ky_ke_tiep(start)


def term_label(start: date) -> str:
    return f"Kỳ {1 if start.month == 1 else 2}/{start.year}"


def parse_term(raw: Optional[str], today: date) -> date:
    """`?term=` → ngày đầu kỳ. Rỗng ⇒ kỳ hiện tại. Sai thì `ValueError` kèm câu hiện thẳng cho admin."""
    current = budget.dau_ky(today)
    if not raw:
        return current
    try:
        start = date.fromisoformat(raw)
    except ValueError:
        raise ValueError("Kỳ phải là ngày đầu kỳ dạng YYYY-MM-DD.") from None
    if budget.dau_ky(start) != start:
        raise ValueError("Kỳ ngân sách chỉ bắt đầu ngày 01/01 hoặc 26/07.")
    if start > current:
        raise ValueError("Kỳ này chưa bắt đầu.")
    return start


def list_terms(first_day: Optional[date], today: date) -> list[date]:
    """Các kỳ từ kỳ chứa ngày có dữ liệu đầu tiên tới kỳ hiện tại, MỚI NHẤT TRƯỚC."""
    current = budget.dau_ky(today)
    start = budget.dau_ky(first_day) if first_day and first_day <= today else current
    terms = []
    while start <= current:
        terms.append(start)
        start = term_end(start)
    return terms[::-1]


def free_quota_start(start: date) -> Optional[date]:
    """Mốc bắt đầu đếm miễn phí kỳ của kỳ `start` — cùng luật `budget.moc_dau_ky_hieu_luc`.

    None ⇒ kỳ đó đã hết trước `NGAY_TRIEN_KHAI_KY`, tức chưa từng có hạn mức theo kỳ (thời trần ngày cũ).
    """
    moc = max(start, budget.NGAY_TRIEN_KHAI_KY)
    return moc if moc < term_end(start) else None


# ── Giá ───────────────────────────────────────────────────────────────────────


def turn_cost(
    model: Optional[str],
    gen_in: Optional[int],
    gen_out: Optional[int],
    rw_in: Optional[int],
    rw_out: Optional[int],
) -> tuple[float, bool]:
    """USD ước tính của một lượt (hoặc một nhóm lượt cùng model — hàm tuyến tính nên cộng dồn được).

    → (usd, priced). `priced=False` khi có token sinh mà model không có trong `GEMINI_PRICES`.
    """
    gen_in, gen_out, rw_in, rw_out = gen_in or 0, gen_out or 0, rw_in or 0, rw_out or 0
    price = GEMINI_PRICES.get(model) if model else None
    priced = price is not None or gen_in + gen_out == 0
    p_in, p_out = price or _HIGHEST_PRICE
    r_in, r_out = _REWRITE_PRICE
    usd = (gen_in * p_in + gen_out * p_out + rw_in * r_in + rw_out * r_out) / 1_000_000
    return usd, priced


# ── Quỹ thưởng ────────────────────────────────────────────────────────────────


def account_position(granted_live: int, spent: int, repaid: int) -> tuple[int, int]:
    """(số dư, còn phải trừ) của một tài khoản — đúng luật `budget._KHO_CON_LAI_SQL`.

    Sổ tiêu không gắn với lần cấp nào, nên khi một lần cấp bị thu hồi, phần đã tiêu trừ vào các lần cấp
    còn hiệu lực trước; chỉ phần vượt quá tất cả chúng mới thành nợ (Đợt 18.2). `repaid` là phần miễn phí
    kỳ đã giữ lại để trả nợ. Hai số không bao giờ cùng dương: kho âm thì số dư là 0.
    """
    net = granted_live - spent + repaid
    return max(0, net), max(0, -net)


def summarize_fund(accounts: list[dict]) -> dict:
    """Tổng quỹ thưởng, CHỈ tài khoản không phải admin. Luôn đúng đẳng thức
    `granted − revoked − spent + repaid = balance − debt` (test khoá lại)."""
    users = [a for a in accounts if not a["is_admin"]]
    admins = [a for a in accounts if a["is_admin"]]

    def total(key: str, rows: list[dict]) -> int:
        return sum(a[key] for a in rows)

    return {
        "term": {
            "granted": total("granted_term", users),
            "revoked": total("revoked_term", users),
            "spent": total("spent_term", users),
            "repaid": total("repaid_term", users),
        },
        "total": {
            key: total(key, users) for key in ("granted", "revoked", "spent", "repaid", "debt", "balance")
        },
        # Kho miễn trừ trần chung, nên đây là lượng token có thể chảy ra NGOÀI trần chung trong một ngày
        # nếu mọi người có kho cùng rút hết suất.
        "max_daily_draw": sum(min(a["balance"], budget.TRAN_KHO_NGAY) for a in users),
        "accounts_with_balance": sum(1 for a in users if a["balance"] > 0),
        "admin_accounts": {"count": len(admins), "balance": total("balance", admins)},
    }


def summarize_decisions(rows: list) -> dict:
    """Lệch giữa mức admin quyết và mức hệ thống đề xuất, trên các lượt quyết trong kỳ.

    Mỗi dòng cần `suggested_tokens` và `total_after` — TỔNG tài liệu mang lại ngay sau lượt quyết đó.
    So `total_after` chứ không so `granted_tokens`: sổ ghi PHẦN CHÊNH, còn đề xuất là mức cho CẢ tài liệu.
    """
    above = {"count": 0, "tokens": 0}
    below = {"count": 0, "tokens": 0}
    with_suggestion = 0
    for r in rows:
        if r["suggested_tokens"] is None:
            continue
        with_suggestion += 1
        diff = int(r["total_after"]) - int(r["suggested_tokens"])
        if diff > 0:
            above["count"] += 1
            above["tokens"] += diff
        elif diff < 0:
            below["count"] += 1
            below["tokens"] -= diff
    return {"count": len(rows), "with_suggestion": with_suggestion, "above": above, "below": below}


# ── Token chat theo ngày ──────────────────────────────────────────────────────


def _unpriced_sort_key(model: Optional[str]) -> tuple:
    return (model is None, model or "")


def summarize_days(rows: list, today: date) -> dict:
    """Chia token chat `DAILY_WINDOW_DAYS` ngày gần nhất theo nguồn trả: miễn phí kỳ / kho thưởng / admin.

    Mỗi dòng là MỘT lượt: `day`, `model`, `error`, 4 cột token, `email`, `reward_tokens` (phần kho gánh).
      · lượt của admin → cả lượt vào `admin`;
      · lượt khác → `reward` = phần kho gánh (chặn ≤ tổng lượt), `free` = phần còn lại. Lượt không còn tài
        khoản (user đã xoá) rơi vào đây và sổ tiêu của họ đã xoá theo, nên tính cả lượt là miễn phí;
      · USD của lượt chia cho hai nguồn theo tỉ lệ token.
    Lượt bị trần chặn chỉ ĐẾM (`blocked`), token của chúng là 0.
    """
    first = today - timedelta(days=DAILY_WINDOW_DAYS - 1)
    days = {
        first + timedelta(days=i): {
            "date": (first + timedelta(days=i)).isoformat(),
            "free": 0, "reward": 0, "admin": 0,
            "usd": {"free": 0.0, "reward": 0.0, "admin": 0.0},
            "blocked": {"system": 0, "account": 0},
        }
        for i in range(DAILY_WINDOW_DAYS)
    }
    usd_total = 0.0
    tokens_total = 0
    unpriced: set = set()
    for r in rows:
        day = days.get(r["day"])
        if day is None:
            continue
        if r["error"] == "budget:chung":
            day["blocked"]["system"] += 1
        elif r["error"] == "budget:nguoi":
            day["blocked"]["account"] += 1

        gen_in, gen_out = r["prompt_tokens"] or 0, r["output_tokens"] or 0
        rw_in, rw_out = r["rewrite_prompt_tokens"] or 0, r["rewrite_output_tokens"] or 0
        tokens = gen_in + gen_out + rw_in + rw_out
        if tokens == 0:
            continue
        usd, priced = turn_cost(r["model"], gen_in, gen_out, rw_in, rw_out)
        if not priced:
            unpriced.add(r["model"])
        usd_total += usd
        tokens_total += tokens

        if is_admin_email(r["email"]):
            day["admin"] += tokens
            day["usd"]["admin"] += usd
            continue
        reward = min(int(r["reward_tokens"] or 0), tokens)
        day["reward"] += reward
        day["free"] += tokens - reward
        day["usd"]["reward"] += usd * reward / tokens
        day["usd"]["free"] += usd * (tokens - reward) / tokens

    ordered = [days[d] for d in sorted(days)]
    for day in ordered:
        day["usd"] = {k: round(v, 6) for k, v in day["usd"].items()}
    return {
        "days": ordered,
        "usd": usd_total,
        "tokens": tokens_total,
        "unpriced_models": sorted(unpriced, key=_unpriced_sort_key),
    }


# ── Gọi Gemini ngoài chat (sổ ai_usage) ───────────────────────────────────────

# Thứ tự dòng gắn nhãn theo tab upload. Loại lạ xếp sau, dòng không rõ loại (NULL) xếp cuối.
_LABEL_DOC_TYPE_ORDER = ("exam", "book", "slides", "note", "link", "other")

_LABEL_KINDS = ("label", "pick_course")
# PDF đính kèm chat (Plan B): đọc trang scan bằng vision + embed chunk của file. Cộng thành nhóm tiền riêng
# `attachment_usd`, KHÔNG vào `embed_usd`: hai khoản này lớn lên theo số file người dùng gửi, không theo kho tài liệu.
_ATTACHMENT_KINDS = ("extract_chat_attachment", "embed_chat_attachment")
# Panel Hỏi AI trên trang tài liệu (migration 093): đọc trang scan, embed chunk của bản đọc riêng, sinh tóm tắt +
# câu gợi ý. Nhóm tiền riêng `document_ai_usd`, cùng lý do `attachment_usd`: lớn lên theo số tài liệu được mở panel.
# Lượt HỎI trên panel nằm ở `chat_answers` như /chat, nên đã ở trong chi phí chat.
_DOCUMENT_AI_KINDS = ("extract_document_read", "embed_document_read", "document_study")
# Thứ tự các dòng sinh không phải gắn nhãn; loại lạ xếp sau cùng.
_GENERATION_KIND_ORDER = ("pick_course", "extract_chat_attachment", "extract_document_read", "document_study")


def estimate_embed_tokens(chars: Optional[int]) -> int:
    """Token embed ƯỚC TÍNH từ số ký tự (xem `EMBED_CHARS_PER_TOKEN`)."""
    return round((chars or 0) / EMBED_CHARS_PER_TOKEN)


def embed_cost(chars: Optional[int]) -> float:
    """USD ước tính của một lượng ký tự đem embed — nhân từ đúng số token đang hiển thị."""
    return estimate_embed_tokens(chars) * EMBED_PRICE_INPUT / 1_000_000


def generation_cost(model: Optional[str], input_tokens, output_tokens, thinking_tokens) -> tuple[float, bool]:
    """USD của lượt sinh ngoài chat. Thinking tính theo giá ĐẦU RA, như Google tính."""
    return turn_cost(model, input_tokens, (output_tokens or 0) + (thinking_tokens or 0), 0, 0)


def _usage_row_order(key: tuple) -> tuple:
    kind, doc_type = key
    if kind != "label":
        if kind in _GENERATION_KIND_ORDER:
            return (1, _GENERATION_KIND_ORDER.index(kind), "")
        return (1, len(_GENERATION_KIND_ORDER), kind or "")
    if doc_type in _LABEL_DOC_TYPE_ORDER:
        return (0, _LABEL_DOC_TYPE_ORDER.index(doc_type), "")
    return (0, len(_LABEL_DOC_TYPE_ORDER) + (doc_type is None), doc_type or "")


def summarize_other_usage(generation_rows: list, embed_row, chat_query_row, attachment_embed_row,
                          document_read_embed_row=None) -> dict:
    """Bảng "Gọi Gemini ngoài chat" của một khoảng ngày.

    `generation_rows`: các nhóm (purpose, doc_type, model) của sổ `ai_usage`, kèm `calls` và ba cột token; gồm cả
    lượt vision `extract_chat_attachment`. `embed_row` / `attachment_embed_row`: `items`, `chars` của các dòng
    `embed_document` / `embed_chat_attachment`. `chat_query_row`: `queries`, `chars` của các lượt chat `used_vector`
    (gồm cả lượt hỏi trên panel tài liệu). `document_read_embed_row`: `items`, `chars` của `embed_document_read`.
      · lượt sinh tính tiền theo model của từng nhóm; model lạ lấy giá cao nhất và gắn cờ, y như chat;
      · các nhóm cùng (purpose, doc_type) gộp thành MỘT dòng: lượt dự phòng flash nằm chung dòng flash-lite;
      · bốn dòng embed là ƯỚC TÍNH (`estimated`): token quy từ ký tự, không có token ra;
      · dòng không có lượt nào bị bỏ.
    Bốn nhóm tiền: gắn nhãn (`label_usd`), PDF đính kèm (`attachment_usd`), đọc tài liệu cho panel Hỏi AI
    (`document_ai_usd`), embed còn lại (`embed_usd`).
    """
    merged: dict[tuple, dict] = {}
    unpriced: set = set()
    for r in generation_rows:
        usd, priced = generation_cost(r["model"], r["input_tokens"], r["output_tokens"], r["thinking_tokens"])
        if not priced:
            unpriced.add(r["model"])
        key = (r["purpose"], r["doc_type"] if r["purpose"] == "label" else None)
        row = merged.setdefault(key, {
            "kind": key[0], "doc_type": key[1], "calls": 0,
            "input_tokens": 0, "output_tokens": 0, "thinking_tokens": 0, "usd": 0.0, "estimated": False,
        })
        row["calls"] += int(r["calls"])
        row["input_tokens"] += int(r["input_tokens"] or 0)
        row["output_tokens"] += int(r["output_tokens"] or 0)
        row["thinking_tokens"] += int(r["thinking_tokens"] or 0)
        row["usd"] += usd

    rows = [merged[key] for key in sorted(merged, key=_usage_row_order)]
    for kind, calls, chars in (
        ("embed_document", embed_row["items"], embed_row["chars"]),
        ("embed_chat_query", chat_query_row["queries"], chat_query_row["chars"]),
        ("embed_chat_attachment", attachment_embed_row["items"], attachment_embed_row["chars"]),
        ("embed_document_read", (document_read_embed_row or {}).get("items"),
         (document_read_embed_row or {}).get("chars")),
    ):
        rows.append({
            "kind": kind, "doc_type": None, "calls": int(calls or 0),
            "input_tokens": estimate_embed_tokens(chars), "output_tokens": None, "thinking_tokens": None,
            "usd": embed_cost(chars), "estimated": True,
        })

    rows = [r for r in rows if r["calls"] > 0]
    label_usd = sum(r["usd"] for r in rows if r["kind"] in _LABEL_KINDS)
    attachment_usd = sum(r["usd"] for r in rows if r["kind"] in _ATTACHMENT_KINDS)
    document_ai_usd = sum(r["usd"] for r in rows if r["kind"] in _DOCUMENT_AI_KINDS)
    embed_usd = sum(r["usd"] for r in rows if r["kind"] not in _LABEL_KINDS + _ATTACHMENT_KINDS + _DOCUMENT_AI_KINDS)
    for r in rows:
        r["usd"] = round(r["usd"], 6)
    return {
        "rows": rows,
        "label_usd": round(label_usd, 6),
        "embed_usd": round(embed_usd, 6),
        "attachment_usd": round(attachment_usd, 6),
        "document_ai_usd": round(document_ai_usd, 6),
        "tokens": sum(r["input_tokens"] + (r["output_tokens"] or 0) + (r["thinking_tokens"] or 0) for r in rows),
        "thinking_tokens": sum(r["thinking_tokens"] or 0 for r in rows),
        "unpriced_models": sorted(unpriced, key=_unpriced_sort_key),
    }


def label_cost_by_account(rows: list) -> dict:
    """USD gắn nhãn (kể cả chọn môn) theo tài khoản, từ các nhóm (user_id, model) — cùng luật giá bảng trên."""
    costs: dict = {}
    for r in rows:
        usd, _ = generation_cost(r["model"], r["input_tokens"], r["output_tokens"], r["thinking_tokens"])
        costs[r["user_id"]] = costs.get(r["user_id"], 0.0) + usd
    return costs


# ── Truy vấn ──────────────────────────────────────────────────────────────────


def _vn_midnight(param: str) -> str:
    """Tham số DATE → timestamptz lúc 00:00 giờ VN của ngày đó.

    🚨 BẮT BUỘC có `::timestamp` ở giữa (đo 16/09/2026 trên db chạy `TimeZone = UTC`). Viết tắt
    `$1::date AT TIME ZONE '…'` thì Postgres ép date sang timestamptz — kiểu ưu tiên — theo giờ PHIÊN,
    rồi AT TIME ZONE trả về giờ treo tường KHÔNG múi; so với cột timestamptz nó lại bị hiểu theo UTC.
    Kết quả: '2026-07-26' thành 07:00 UTC = 14:00 giờ VN, lệch 14 tiếng mà không báo lỗi gì.
    """
    return f"{param}::date::timestamp AT TIME ZONE '{_TZ}'"


def _between(column: str, lo: str, hi: str) -> str:
    """`column` nằm trong [lo, hi) với lo/hi là tham số DATE, cắt ở nửa đêm giờ VN."""
    return f"{column} >= {_vn_midnight(lo)} AND {column} < {_vn_midnight(hi)}"


_TOKENS = ("coalesce(prompt_tokens, 0) + coalesce(output_tokens, 0) "
           "+ coalesce(rewrite_prompt_tokens, 0) + coalesce(rewrite_output_tokens, 0)")

_FIRST_DAY_SQL = f"""
SELECT (least((SELECT min(created_at) FROM chat_answers),
              (SELECT min(granted_at) FROM contribution_reward_grants),
              (SELECT min(created_at) FROM ai_usage)) AT TIME ZONE '{_TZ}')::date
"""

# $1 đầu kỳ · $2 đầu kỳ kế (không gồm) · $3 mốc miễn phí kỳ hoặc NULL.
# Lấy mọi tài khoản TỪNG có dòng cấp hoặc dòng tiêu (tổng luỹ kế phải đủ, dù kỳ đang chọn là kỳ nào),
# cộng tài khoản có token chat hoặc lượt gắn nhãn trong kỳ — người chỉ upload mà chưa chat vẫn hiện.
_ACCOUNTS_SQL = f"""
WITH cap AS (
  SELECT user_id,
         sum(granted_tokens)::bigint                                                   AS granted_all,
         coalesce(sum(granted_tokens) FILTER (WHERE revoked_at IS NULL), 0)::bigint    AS granted_live,
         coalesce(sum(granted_tokens) FILTER (WHERE revoked_at IS NOT NULL), 0)::bigint AS revoked_all,
         coalesce(sum(granted_tokens) FILTER (WHERE {_between('granted_at', '$1', '$2')}), 0)::bigint
                                                                                       AS granted_term,
         coalesce(sum(granted_tokens) FILTER (WHERE {_between('revoked_at', '$1', '$2')}), 0)::bigint
                                                                                       AS revoked_term,
         count(DISTINCT document_id) FILTER (WHERE revoked_at IS NULL AND granted_tokens > 0)
                                                                                       AS rewarded_documents
    FROM contribution_reward_grants
   GROUP BY user_id
),
tieu AS (
  SELECT user_id,
         sum(so_token)::bigint                                                             AS spent_all,
         coalesce(sum(so_token) FILTER (WHERE {_between('created_at', '$1', '$2')}), 0)::bigint AS spent_term,
         coalesce(sum(so_token) FILTER (WHERE $3::date IS NOT NULL
                                          AND {_between('created_at', '$3', '$2')}), 0)::bigint
                                                                                           AS spent_free_window
    FROM contribution_reward_spend
   GROUP BY user_id
),
repay AS (
  SELECT user_id,
         sum(tokens)::bigint                                          AS repaid_all,
         coalesce(sum(tokens) FILTER (WHERE term_start = $1::date), 0)::bigint AS repaid_term
    FROM reward_debt_repayments
   GROUP BY user_id
),
chat AS (
  SELECT user_id,
         sum({_TOKENS})::bigint AS chat_term,
         coalesce(sum({_TOKENS}) FILTER (WHERE $3::date IS NOT NULL
                                           AND created_at >= {_vn_midnight('$3')}), 0)::bigint
                                AS chat_free_window
    FROM chat_answers
   WHERE user_id IS NOT NULL AND {_between('created_at', '$1', '$2')}
   GROUP BY user_id
),
ai AS (
  SELECT user_id, count(*)::bigint AS label_calls_term
    FROM ai_usage
   WHERE user_id IS NOT NULL AND purpose IN ('label', 'pick_course')
     AND {_between('created_at', '$1', '$2')}
   GROUP BY user_id
)
SELECT u.id, u.email, u.display_name, u.created_at,
       coalesce(cap.granted_all, 0)          AS granted_all,
       coalesce(cap.granted_live, 0)         AS granted_live,
       coalesce(cap.revoked_all, 0)          AS revoked_all,
       coalesce(cap.granted_term, 0)         AS granted_term,
       coalesce(cap.revoked_term, 0)         AS revoked_term,
       coalesce(cap.rewarded_documents, 0)   AS rewarded_documents,
       coalesce(tieu.spent_all, 0)           AS spent_all,
       coalesce(tieu.spent_term, 0)          AS spent_term,
       coalesce(tieu.spent_free_window, 0)   AS spent_free_window,
       coalesce(repay.repaid_all, 0)         AS repaid_all,
       coalesce(repay.repaid_term, 0)        AS repaid_term,
       coalesce(chat.chat_term, 0)           AS chat_term,
       coalesce(chat.chat_free_window, 0)    AS chat_free_window,
       coalesce(ai.label_calls_term, 0)      AS label_calls_term
  FROM users u
  LEFT JOIN cap   ON cap.user_id   = u.id
  LEFT JOIN tieu  ON tieu.user_id  = u.id
  LEFT JOIN repay ON repay.user_id = u.id
  LEFT JOIN chat  ON chat.user_id  = u.id
  LEFT JOIN ai   ON ai.user_id   = u.id
 WHERE cap.user_id IS NOT NULL OR tieu.user_id IS NOT NULL OR coalesce(chat.chat_term, 0) > 0
    OR ai.user_id IS NOT NULL
"""

# Lượt quyết của ADMIN (`granted_by` NOT NULL; NULL là cấp tự động trước Đợt 11) trong kỳ.
# `total_after` dựng lại tổng còn hiệu lực của tài liệu NGAY SAU lượt quyết: các dòng cùng tài liệu đã
# ghi tới lúc đó và chưa bị thu hồi tại lúc đó — đúng phép `contribution_reward.tong_da_cap` tại thời điểm ấy.
_DECISIONS_SQL = f"""
SELECT g.suggested_tokens,
       (SELECT coalesce(sum(o.granted_tokens), 0)
          FROM contribution_reward_grants o
         WHERE o.document_id = g.document_id
           AND o.granted_at <= g.granted_at
           AND (o.revoked_at IS NULL OR o.revoked_at > g.granted_at))::bigint AS total_after
  FROM contribution_reward_grants g
 WHERE g.granted_by IS NOT NULL AND {_between('g.granted_at', '$1', '$2')}
"""

# $1 ngày đầu cửa sổ. Mỗi lượt một dòng; phần kho gánh nối qua `answer_id`.
_TURNS_SQL = f"""
SELECT (a.created_at AT TIME ZONE '{_TZ}')::date AS day,
       a.model, a.error,
       a.prompt_tokens, a.output_tokens, a.rewrite_prompt_tokens, a.rewrite_output_tokens,
       u.email,
       s.so_token AS reward_tokens
  FROM chat_answers a
  LEFT JOIN users u ON u.id = a.user_id
  LEFT JOIN (SELECT answer_id, sum(so_token)::bigint AS so_token
               FROM contribution_reward_spend
              WHERE answer_id IS NOT NULL
              GROUP BY answer_id) s ON s.answer_id = a.id
 WHERE a.created_at >= {_vn_midnight('$1')}
"""

_TERM_COST_SQL = f"""
SELECT model,
       coalesce(sum(prompt_tokens), 0)::bigint         AS gen_in,
       coalesce(sum(output_tokens), 0)::bigint         AS gen_out,
       coalesce(sum(rewrite_prompt_tokens), 0)::bigint AS rw_in,
       coalesce(sum(rewrite_output_tokens), 0)::bigint AS rw_out
  FROM chat_answers
 WHERE {_between('created_at', '$1', '$2')}
 GROUP BY model
"""

# ── Sổ ai_usage · $1 đầu khoảng · $2 cuối khoảng (không gồm) ──

_AI_GENERATION_SQL = f"""
SELECT purpose, doc_type, model,
       count(*)::bigint                          AS calls,
       coalesce(sum(input_tokens), 0)::bigint    AS input_tokens,
       coalesce(sum(output_tokens), 0)::bigint   AS output_tokens,
       coalesce(sum(thinking_tokens), 0)::bigint AS thinking_tokens
  FROM ai_usage
 WHERE purpose NOT IN ('embed_document', 'embed_chat_attachment', 'embed_document_read')
   AND {_between('created_at', '$1', '$2')}
 GROUP BY purpose, doc_type, model
"""

_AI_EMBED_SQL = f"""
SELECT coalesce(sum(items), 0)::bigint       AS items,
       coalesce(sum(input_chars), 0)::bigint AS chars
  FROM ai_usage
 WHERE purpose = 'embed_document' AND {_between('created_at', '$1', '$2')}
"""

_AI_ATTACH_EMBED_SQL = f"""
SELECT coalesce(sum(items), 0)::bigint       AS items,
       coalesce(sum(input_chars), 0)::bigint AS chars
  FROM ai_usage
 WHERE purpose = 'embed_chat_attachment' AND {_between('created_at', '$1', '$2')}
"""

_AI_DOC_READ_EMBED_SQL = f"""
SELECT coalesce(sum(items), 0)::bigint       AS items,
       coalesce(sum(input_chars), 0)::bigint AS chars
  FROM ai_usage
 WHERE purpose = 'embed_document_read' AND {_between('created_at', '$1', '$2')}
"""

# Câu thật sự đem đi embed là câu tìm kiếm sau bước hiểu câu hỏi (`vl["query"]`, routes/chat.py), lưu ở
# `query_rewritten` khi khác câu gõ; NULL nghĩa là hai câu như nhau. Lượt bị hạ cấp vì trần vẫn đã embed
# (`used_vector` = true), nên vẫn đếm.
_CHAT_QUERY_EMBED_SQL = f"""
SELECT count(*)::bigint AS queries,
       coalesce(sum(char_length(coalesce(query_rewritten, query))), 0)::bigint AS chars
  FROM chat_answers
 WHERE used_vector AND {_between('created_at', '$1', '$2')}
"""

# Ngày (giờ VN) của dòng sổ đầu tiên: trước ngày này gắn nhãn và embed tài liệu chưa được đo.
_AI_TRACKED_SINCE_SQL = f"SELECT (min(created_at) AT TIME ZONE '{_TZ}')::date FROM ai_usage"

# Tách theo model vì giá khác nhau; `label_cost_by_account` cộng lại theo tài khoản.
_ACCOUNT_LABEL_COST_SQL = f"""
SELECT user_id, model,
       coalesce(sum(input_tokens), 0)::bigint    AS input_tokens,
       coalesce(sum(output_tokens), 0)::bigint   AS output_tokens,
       coalesce(sum(thinking_tokens), 0)::bigint AS thinking_tokens
  FROM ai_usage
 WHERE user_id IS NOT NULL AND purpose IN ('label', 'pick_course')
   AND {_between('created_at', '$1', '$2')}
 GROUP BY user_id, model
"""


async def _other_usage(conn, lo: date, hi: date) -> dict:
    """`summarize_other_usage` cho khoảng [lo, hi)."""
    return summarize_other_usage(
        await conn.fetch(_AI_GENERATION_SQL, lo, hi),
        await conn.fetchrow(_AI_EMBED_SQL, lo, hi),
        await conn.fetchrow(_CHAT_QUERY_EMBED_SQL, lo, hi),
        await conn.fetchrow(_AI_ATTACH_EMBED_SQL, lo, hi),
        await conn.fetchrow(_AI_DOC_READ_EMBED_SQL, lo, hi),
    )


def _account(r, free_start: Optional[date], label_usd: float) -> dict:
    is_admin = is_admin_email(r["email"])
    balance, debt = account_position(int(r["granted_live"]), int(r["spent_all"]), int(r["repaid_all"]))
    free_used = None
    if not is_admin and free_start is not None:
        free_used = max(0, int(r["chat_free_window"]) - int(r["spent_free_window"]) + int(r["repaid_term"]))
    return {
        "id": str(r["id"]),
        "email": r["email"],
        "name": r["display_name"],
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "is_admin": is_admin,
        "rewarded_documents": int(r["rewarded_documents"]),
        "granted": int(r["granted_all"]),
        "revoked": int(r["revoked_all"]),
        "spent": int(r["spent_all"]),
        "repaid": int(r["repaid_all"]),
        "debt": debt,
        "balance": balance,
        "granted_term": int(r["granted_term"]),
        "revoked_term": int(r["revoked_term"]),
        "spent_term": int(r["spent_term"]),
        "repaid_term": int(r["repaid_term"]),
        "chat_tokens_term": int(r["chat_term"]),
        "free_used": free_used,
        "label_calls_term": int(r["label_calls_term"]),
        "label_usd_term": round(label_usd, 6),
    }


def _account_order(a: dict) -> tuple:
    """Người thường trước (số dư → đã cấp → token chat trong kỳ, đều giảm dần → email), admin sau cùng."""
    return (a["is_admin"], -a["balance"], -a["granted"], -a["chat_tokens_term"], a["email"] or "")


def _to_usd(tokens: int, avg_usd_per_million: Optional[float]) -> Optional[float]:
    if avg_usd_per_million is None:
        return None
    return round(tokens * avg_usd_per_million / 1_000_000, 6)


async def build_report(conn, term_start: date, today: date) -> dict:
    """Ráp toàn bộ response của `GET /api/admin/billing` cho kỳ bắt đầu ở `term_start`."""
    end = term_end(term_start)
    free_start = free_quota_start(term_start)
    window_start = today - timedelta(days=DAILY_WINDOW_DAYS - 1)

    first_day = await conn.fetchval(_FIRST_DAY_SQL)
    account_rows = await conn.fetch(_ACCOUNTS_SQL, term_start, end, free_start)
    label_cost_rows = await conn.fetch(_ACCOUNT_LABEL_COST_SQL, term_start, end)
    decision_rows = await conn.fetch(_DECISIONS_SQL, term_start, end)
    turn_rows = await conn.fetch(_TURNS_SQL, window_start)
    term_cost_rows = await conn.fetch(_TERM_COST_SQL, term_start, end)
    today_usage = await budget.da_dung(conn, None)
    other_term = await _other_usage(conn, term_start, end)
    other_window = await _other_usage(conn, window_start, today + timedelta(days=1))
    tracked_since = await conn.fetchval(_AI_TRACKED_SINCE_SQL)

    label_costs = label_cost_by_account(label_cost_rows)
    accounts = sorted(
        (_account(r, free_start, label_costs.get(r["id"], 0.0)) for r in account_rows), key=_account_order,
    )
    fund = summarize_fund(accounts)
    days = summarize_days(turn_rows, today)

    term_usd = 0.0
    term_tokens = 0
    unpriced = {*days["unpriced_models"], *other_term["unpriced_models"], *other_window["unpriced_models"]}
    for r in term_cost_rows:
        usd, priced = turn_cost(r["model"], r["gen_in"], r["gen_out"], r["rw_in"], r["rw_out"])
        term_usd += usd
        term_tokens += int(r["gen_in"] + r["gen_out"] + r["rw_in"] + r["rw_out"])
        if not priced:
            unpriced.add(r["model"])

    # Giá bình quân của MỘT triệu token quota (vào + ra + viết lại tính ngang nhau, đúng như trần đếm):
    # lấy theo 30 ngày cho sát hỗn hợp model hiện tại; 30 ngày trống thì lấy theo kỳ; vẫn trống thì None.
    if days["tokens"] > 0:
        avg = days["usd"] / days["tokens"] * 1_000_000
    elif term_tokens > 0:
        avg = term_usd / term_tokens * 1_000_000
    else:
        avg = None

    terms = list_terms(first_day, today)
    if term_start not in terms:
        terms = sorted([*terms, term_start], reverse=True)

    return {
        "term": {
            "start": term_start.isoformat(),
            "end": (end - timedelta(days=1)).isoformat(),   # ngày cuối kỳ, TÍNH CẢ ngày đó
            "label": term_label(term_start),
            "free_quota_from": free_start.isoformat() if free_start else None,
        },
        "terms": [{"start": t.isoformat(), "label": term_label(t)} for t in terms],
        "limits": {
            "daily_input": budget.NGAN_SACH_CHUNG_VAO,
            "daily_output": budget.NGAN_SACH_CHUNG_RA,
            "term_free_quota": budget.NGAN_SACH_NGUOI_KY,
            "daily_reward_draw": budget.TRAN_KHO_NGAY,
        },
        "prices": {
            "per_million": {m: {"input": p[0], "output": p[1]} for m, p in GEMINI_PRICES.items()},
            "rewrite_model": query_rewrite.MODEL,
            "embedding": {
                "model": EMBED_MODEL, "input": EMBED_PRICE_INPUT, "chars_per_token": EMBED_CHARS_PER_TOKEN,
            },
            "avg_usd_per_million": None if avg is None else round(avg, 6),
            "unpriced_models": sorted(unpriced, key=_unpriced_sort_key),
        },
        # CHỈ chat. Phần ngoài chat nằm ở `other_usage`; giá bình quân ở trên cũng chỉ tính trên chat vì
        # nó quy token QUOTA ra USD.
        "cost": {
            "term_usd": round(term_usd, 6),
            "term_tokens": term_tokens,
            "last_30_days_usd": round(days["usd"], 6),
            "last_30_days_tokens": days["tokens"],
        },
        "other_usage": {
            "tracked_since": tracked_since.isoformat() if tracked_since else None,
            "term": {k: other_term[k] for k in ("rows", "label_usd", "embed_usd", "attachment_usd",
                                                 "document_ai_usd", "tokens", "thinking_tokens")},
            "last_30_days": {k: other_window[k] for k in ("label_usd", "embed_usd", "attachment_usd",
                                                         "document_ai_usd", "tokens")},
        },
        "fund": {
            "term": fund["term"],
            "total": {**fund["total"], "balance_usd": _to_usd(fund["total"]["balance"], avg)},
            "max_daily_draw": fund["max_daily_draw"],
            "max_daily_draw_usd": _to_usd(fund["max_daily_draw"], avg),
            "accounts_with_balance": fund["accounts_with_balance"],
            "admin_accounts": fund["admin_accounts"],
            "decisions": summarize_decisions(decision_rows),
        },
        "usage": {
            "days": days["days"],
            "today": {"input": today_usage["vao"], "output": today_usage["ra"]},
        },
        "accounts": accounts,
    }
