"""Kháng nghị (Đợt 14, 13/09/2026) — luật DÙNG CHUNG cho người đóng góp (routes/contributions.py) và
admin (routes/admin.py). Thuần: không đụng DB, không ném HTTPException — route tự chọn mã lỗi.

Người đóng góp tự viết một lá thư gửi "ADMIN Somethink" (tiêu đề + nội dung, không đính kèm), từ đúng
thẻ tài liệu có quyết định họ cho là sai. Hệ thống không làm hộ việc lập luận — nó chỉ chụp lại thẻ
lúc gửi để admin đọc thư cạnh đúng quyết định bị kiện.

══ CA NÀO KIỆN ĐƯỢC (chốt với người dùng 13/09/2026, mở rộng ở Đợt 19 ngày 17/09/2026) ══════════════
  · `tu_choi`, `da_go_sau_duyet` — MỌI loại tài liệu: được vào thư viện hay không là chuyện như nhau.
  · `da_duyet` + loại CÓ THANG (đề thi, giáo trình, slides, notes/code, link) + ĐÃ CÓ dòng sổ + tổng còn
    hiệu lực DƯỚI trần CỦA LOẠI ĐÓ — kể cả ca về 0 vì nhãn chặn, tức đúng ca H2 "bị gắn trùng oan".
    Loại khác đề thi còn phải thêm: lượt quyết mới nhất CÓ NHÃN (xem dưới).
KHÔNG kiện được:
  · `cho_duyet` (chưa có quyết định), `ban_tu_go` (việc của chính người đăng);
  · đã duyệt mà KHÔNG có dòng sổ — duyệt trước Đợt 11, chương trình không hồi tố nên kiện là chắc thua.
    Tập này đóng: từ Đợt 11 lượt duyệt nào cũng ghi một dòng, kể cả 0 token;
  · loại khác đề thi mà lượt quyết mới nhất KHÔNG có nhãn — quyết TRƯỚC Đợt 19, khi các loại đó chưa có
    thang và trang hướng dẫn còn nói chỉ đề thi có thưởng. Không hồi tố, cùng tinh thần ca trên. Tập này
    cũng đóng: từ Đợt 19 lượt duyệt loại có thang nào cũng mang ít nhất nhãn độ mới;
  · loại `other` đã duyệt — chưa có thang, không có gì để đối chiếu;
  · tài liệu đã được trọn trần của loại — không còn gì để cấp thêm.

══ HAI LUẬT CHỐNG LẶP ═══════════════════════════════════════════════════════════════════════════════
  · Mỗi tài liệu chỉ MỘT thư đang mở.
  · Mỗi quyết định chỉ kiện MỘT lần. Khoá quyết định là `documents.approval_reviewed_at`; chấp nhận
    kháng nghị đặt nó về NULL nên lần duyệt lại là một quyết định mới, kiện tiếp được.
Có hai luật này thì số thư một người gửi được không bao giờ vượt số quyết định bất lợi admin đã đưa
ra cho họ — không cần giới hạn tần suất. Migration 068 khoá cả hai bằng unique index; hàm dưới đây chỉ
để trả lời trước bằng một câu tử tế.
"""
from typing import Iterable, Mapping, Optional

from . import reward_rubric

SUBJECT_MAX_CHARS = 150
BODY_MIN_CHARS = 50
BODY_MAX_CHARS = 5000
REPLY_MAX_CHARS = 5000

OUTCOMES = ("upheld", "accepted")

# Mã chặn → câu 409 cho người đóng góp. Mã ổn định, câu đổi được.
BLOCKED_MESSAGES = {
    "open_letter": "Tài liệu này đang có một kháng nghị chờ ADMIN Somethink trả lời.",
    "not_appealable": "Tài liệu ở trạng thái này không kháng nghị được.",
    "decision_already_appealed": "Quyết định này đã được kháng nghị một lần.",
}


def letter_problem(subject: str, body: str) -> Optional[str]:
    """Câu lỗi cho một lá thư, hoặc None nếu gửi được.

    🚨 Nhận giá trị ĐÃ `.strip()`. Đếm `len()` theo code point — khớp `char_length` trong CHECK của
    migration 068, nên câu 400 ở đây và ràng buộc DB không bao giờ nói hai chuyện khác nhau."""
    if not subject:
        return "Cần nhập tiêu đề."
    if len(subject) > SUBJECT_MAX_CHARS:
        return f"Tiêu đề tối đa {SUBJECT_MAX_CHARS} ký tự."
    if len(body) < BODY_MIN_CHARS:
        return f"Nội dung cần ít nhất {BODY_MIN_CHARS} ký tự."
    if len(body) > BODY_MAX_CHARS:
        return f"Nội dung tối đa {BODY_MAX_CHARS:,} ký tự.".replace(",", ".")
    return None


def _decision_is_appealable(card: Mapping) -> bool:
    status = card["trang_thai"]
    if status in ("tu_choi", "da_go_sau_duyet"):
        return True
    doc_type = card["doc_type"]
    if status != "da_duyet" or doc_type not in reward_rubric.DOC_TYPES_CO_DE_XUAT:
        return False
    # 🚨 VẮNG khối thưởng ≠ được cấp 0 (xem routes/contributions.py::_khoi_thuong). Vắng là tài liệu
    # duyệt trước chương trình thưởng — không có quyết định thưởng nào để kiện.
    reward = card.get("thuong")
    if reward is None:
        return False
    # Thẻ chỉ mang nhãn đã dịch, không mang mốc ghi sổ — "lượt quyết mới nhất có nhãn" là cách đọc được
    # từ chính cái thẻ người gửi thấy để biết lượt đó quyết sau Đợt 19. `luot` xếp cũ trước mới sau.
    if doc_type != "exam":
        rounds = reward.get("luot") or []
        if not rounds or not rounds[-1]["nhan"]:
            return False
    return reward["tong_da_cap"] < reward_rubric.max_tokens(doc_type)


def blocked_reason(card: Mapping, decision_at, letters: Iterable[Mapping]) -> Optional[str]:
    """Mã chặn gửi thư cho một thẻ, hoặc None nếu gửi được.

    `card` là thẻ do routes/contributions.py::_build_card dựng — CHƯA gắn khối `appeal`. `letters` là
    các thư cũ của tài liệu, mỗi thư có `decision_at` và `answered_at`.

    🚨 THỨ TỰ XÉT LÀ MỘT PHẦN CỦA LUẬT: thư đang mở đứng đầu. Admin có thể đổi quyết định trong lúc thư
    còn chờ (huỷ duyệt một đề đang bị kiện chẳng hạn) — khi đó người dùng phải được nghe "đang có thư
    chờ trả lời", không phải "trạng thái này không kiện được"."""
    letters = list(letters)
    if any(letter["answered_at"] is None for letter in letters):
        return "open_letter"
    if decision_at is None or not _decision_is_appealable(card):
        return "not_appealable"
    if any(letter["decision_at"] == decision_at for letter in letters):
        return "decision_already_appealed"
    return None
