"""
Luật kháng nghị (app/appeals.py) — THUẦN, không chạm DB, không fixture.

Hai lưới chặn đắt nhất ở đây, mất cái nào cũng không có gì báo lỗi:
  1. Ma trận ca được kiện. Nới một ô là hàng đợi admin đầy thư không thể thắng (đã duyệt mà không có
     sổ); siết một ô là người bị gắn trùng oan — đúng ca H2 — mất đường cãi.
  2. Thứ tự xét: thư đang mở đứng đầu, rồi mới tới trạng thái, rồi mới tới "quyết định đã kiện".
"""

from datetime import datetime, timedelta, timezone

import pytest

from app import appeals
from app import reward_rubric as rr

_DECISION = datetime(2026, 9, 13, 8, 0, tzinfo=timezone.utc)
_DOC_TYPES = ("exam", "book", "slides", "note", "link", "other")


def _card(
    status: str, doc_type: str = "exam", tokens: int | None = None, labels: tuple[str, ...] | None = None,
) -> dict:
    """Thẻ tối giản đúng hình dạng routes/contributions.py::_build_card. `tokens=None` ⇒ VẮNG khối
    thưởng (chương trình chưa từng chạm tới), khác hẳn `tokens=0`.

    `labels` là mã nhãn của lượt quyết MỚI NHẤT (Đợt 19): `None` ⇒ khối thưởng không có lượt nào, `()` ⇒
    có lượt nhưng không nhãn — đúng hình dạng một lượt duyệt loại khác đề thi trước Đợt 19."""
    card = {"trang_thai": status, "doc_type": doc_type}
    if tokens is not None:
        rounds = [] if labels is None else [{"tokens": tokens, "nhan": [{"key": k} for k in labels]}]
        card["thuong"] = {"tong_da_cap": tokens, "da_thu_hoi": 0, "luot": rounds}
    return card


def _letter(decision_at=_DECISION, answered: bool = True) -> dict:
    return {"decision_at": decision_at, "answered_at": _DECISION + timedelta(hours=1) if answered else None}


# ── Ma trận ca được kiện ──────────────────────────────────────────────────────


@pytest.mark.parametrize("doc_type", _DOC_TYPES)
@pytest.mark.parametrize("status", ["tu_choi", "da_go_sau_duyet"])
def test_rejected_and_removed_are_appealable_for_every_doc_type(status, doc_type):
    """Được vào thư viện hay không là chuyện như nhau với mọi loại tài liệu (chốt 13/09/2026)."""
    assert appeals.blocked_reason(_card(status, doc_type), _DECISION, []) is None


@pytest.mark.parametrize("tokens", [0, 20000, rr.MAX_TOKENS - 1000])
def test_approved_exam_below_cap_is_appealable(tokens):
    """Kể cả 0 token — ca nhãn chặn kéo cả mức đề xuất lẫn mức thực cấp về 0, đúng ca H2."""
    assert appeals.blocked_reason(_card("da_duyet", "exam", tokens), _DECISION, []) is None


def test_approved_exam_at_cap_is_not_appealable():
    """Trọn trần thì không còn gì để cấp thêm."""
    card = _card("da_duyet", "exam", rr.MAX_TOKENS)
    assert appeals.blocked_reason(card, _DECISION, []) == "not_appealable"


def test_approved_exam_without_ledger_is_not_appealable():
    """🚨 Vắng khối thưởng ≠ được cấp 0: duyệt trước chương trình thưởng, không có quyết định thưởng
    nào để kiện. Đỏ = hàng đợi admin đầy thư về 25/26 tài liệu kho cũ mà câu trả lời là cố định."""
    assert appeals.blocked_reason(_card("da_duyet", "exam"), _DECISION, []) == "not_appealable"


def test_approved_non_exam_is_not_appealable():
    """Loại `other` chưa có thang (Đợt 19 chỉ mở cho giáo trình, slides, notes/code, link) — không có gì
    để đối chiếu, kể cả khi sổ có một dòng mang nhãn."""
    card = _card("da_duyet", "other", 0, labels=("ngoai_pham_vi_thuong",))
    assert appeals.blocked_reason(card, _DECISION, []) == "not_appealable"


_NEW_TYPES = ("book", "slides", "note", "link")


@pytest.mark.parametrize("doc_type", _NEW_TYPES)
def test_approved_new_types_below_their_cap_are_appealable(doc_type):
    """Đợt 19: giáo trình/slides/notes/link đã duyệt kiện được như đề thi — kể cả 0 token vì bị gắn "đã
    có trong kho", đúng ca H2 của các loại mới."""
    for tokens, labels in ((0, ("da_co_trong_kho",)), (rr.max_tokens(doc_type) - 1000, ("chua_co_trong_kho",))):
        card = _card("da_duyet", doc_type, tokens, labels=labels)
        assert appeals.blocked_reason(card, _DECISION, []) is None, (doc_type, tokens)


@pytest.mark.parametrize("doc_type", _NEW_TYPES)
def test_approved_new_types_at_their_cap_are_not(doc_type):
    """Trần là trần CỦA LOẠI: một giáo trình được 20.000 đã trọn trần, dù còn xa mốc 50.000 của đề thi."""
    card = _card("da_duyet", doc_type, rr.max_tokens(doc_type), labels=("chua_co_trong_kho",))
    assert rr.max_tokens(doc_type) < rr.MAX_TOKENS
    assert appeals.blocked_reason(card, _DECISION, []) == "not_appealable"


@pytest.mark.parametrize("doc_type", _NEW_TYPES)
@pytest.mark.parametrize("labels", [(), None])
def test_decision_made_before_dot19_is_not_appealable(doc_type, labels):
    """🚨 Không hồi tố. Lượt duyệt trước Đợt 19 của loại khác đề thi ghi sổ KHÔNG nhãn — khi đó các loại
    này chưa có thang, và trang hướng dẫn nói chỉ đề thi có thưởng. Kiện lúc này là chắc thua.

    `None` (khối thưởng không có lượt nào) phải ra cùng kết quả, không được ném IndexError."""
    card = _card("da_duyet", doc_type, 0, labels=labels)
    assert appeals.blocked_reason(card, _DECISION, []) == "not_appealable"


@pytest.mark.parametrize("status", ["cho_duyet", "ban_tu_go"])
def test_pending_and_self_removed_are_not_appealable(status):
    """Chưa có quyết định (H3), hoặc là việc của chính người đăng."""
    assert appeals.blocked_reason(_card(status, "exam", 20000), _DECISION, []) == "not_appealable"


def test_missing_decision_time_is_not_appealable():
    """Không có mốc quyết định thì không có khoá cho luật "mỗi quyết định một lần"."""
    assert appeals.blocked_reason(_card("tu_choi"), None, []) == "not_appealable"


# ── Hai luật chống lặp ────────────────────────────────────────────────────────


def test_open_letter_blocks_a_second_one():
    card = _card("tu_choi")
    assert appeals.blocked_reason(card, _DECISION, [_letter(answered=False)]) == "open_letter"


def test_open_letter_wins_over_a_decision_that_changed_meanwhile():
    """Admin huỷ duyệt một đề đang bị kiện: người dùng phải nghe "đang có thư chờ", không phải "trạng
    thái này không kiện được" hay "đã kiện rồi"."""
    card = _card("ban_tu_go")
    letters = [_letter(answered=False)]
    assert appeals.blocked_reason(card, _DECISION + timedelta(days=1), letters) == "open_letter"


def test_same_decision_cannot_be_appealed_twice():
    card = _card("da_duyet", "exam", 20000)
    assert appeals.blocked_reason(card, _DECISION, [_letter()]) == "decision_already_appealed"


def test_a_new_decision_reopens_the_appeal():
    """Chấp nhận kháng nghị đặt `approval_reviewed_at` về NULL; lần duyệt lại ghi mốc mới ⇒ kiện tiếp
    được một lần nữa."""
    card = _card("da_duyet", "exam", 30000)
    assert appeals.blocked_reason(card, _DECISION + timedelta(days=2), [_letter()]) is None


# ── Độ dài thư ────────────────────────────────────────────────────────────────


def test_subject_is_required_and_capped():
    body = "x" * appeals.BODY_MIN_CHARS
    assert appeals.letter_problem("", body) is not None
    assert appeals.letter_problem("a", body) is None
    assert appeals.letter_problem("a" * appeals.SUBJECT_MAX_CHARS, body) is None
    assert appeals.letter_problem("a" * (appeals.SUBJECT_MAX_CHARS + 1), body) is not None


def test_body_has_a_minimum_and_a_maximum():
    assert appeals.letter_problem("Tiêu đề", "x" * (appeals.BODY_MIN_CHARS - 1)) is not None
    assert appeals.letter_problem("Tiêu đề", "x" * appeals.BODY_MIN_CHARS) is None
    assert appeals.letter_problem("Tiêu đề", "x" * appeals.BODY_MAX_CHARS) is None
    assert appeals.letter_problem("Tiêu đề", "x" * (appeals.BODY_MAX_CHARS + 1)) is not None


def test_length_counts_vietnamese_characters_as_one():
    """Đếm theo code point, khớp `char_length` của CHECK trong migration 068 — "ệ" dựng sẵn là MỘT ký
    tự chứ không phải hai hay ba byte."""
    assert appeals.letter_problem("ệ" * appeals.SUBJECT_MAX_CHARS, "ệ" * appeals.BODY_MIN_CHARS) is None


def test_messages_are_vietnamese_sentences():
    """Câu lỗi đi thẳng ra giao diện qua `detail`, nên phải là một câu người đọc được."""
    assert appeals.letter_problem("Tiêu đề", "ngắn") == "Nội dung cần ít nhất 50 ký tự."
    assert appeals.letter_problem("Tiêu đề", "x" * 5001) == "Nội dung tối đa 5.000 ký tự."
    assert set(appeals.BLOCKED_MESSAGES) == {"open_letter", "not_appealable", "decision_already_appealed"}
