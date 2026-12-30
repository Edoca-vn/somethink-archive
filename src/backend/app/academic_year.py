"""
Lịch NĂM HỌC (HUS) — dùng để chấm metadata đề thi có hợp thời không khi tính thưởng đóng góp
(app/reward_rubric.py) và để dựng danh sách chọn cho form đóng góp (app/routes/catalog.py).

🚨 KHÔNG PHẢI `app/budget.py::dau_ky`. Hai khái niệm trùng tên, khác hẳn nhau — gộp nhầm sẽ sai âm thầm:

    budget.dau_ky   → KỲ NGÂN SÁCH, 2 kỳ, cắt theo DƯƠNG LỊCH (01/01-25/07, 26/07-31/12).
                      Phục vụ hạn mức chat, không liên quan lịch học.
    module này      → NĂM HỌC, 3 kỳ, năm học N-(N+1) chạy 26/08/N → 25/08/(N+1).

Thuần — không đụng DB, không đọc `now()` ngoài `_hom_nay_vn()`. Mọi hàm nhận `ngay` tường minh để test
được bằng ngày biên (25/08, 26/08, 31/12, 01/01, 01/07, 02/07), đúng nếp `budget.dau_ky`.

Vì sao cửa sổ N năm thay vì cho nhập tự do: xem business_documentation.md, mục "Ràng buộc metadata khi
tính thưởng". Tóm tắt — chặn khai năm vô lý để ăn tier full, đồng thời giữ kho RAG sạch.
"""
import os
import re
from datetime import date, datetime
from typing import Optional
from zoneinfo import ZoneInfo

from .budget import MUI_GIO

# Tên kỳ — PHẢI khớp từng ký tự với labeling.SEMESTERS (nguồn gốc của enum) và với
# frontend/src/app/components/courseMatch.ts::SEMESTERS. So khớp thực tế đi qua norm_text() nên hoa/
# thường/dấu không thành vấn đề, nhưng giữ y hệt để đọc code đỡ phải đoán.
KY_I = "Học kỳ I"
KY_II = "Học kỳ II"
KY_HE = "Học kỳ hè"

# Enum kỳ học — nguồn gốc phía backend. Sống ở đây chứ không ở labeling.py (nơi giữ EXAM_TYPES) vì
# module này vốn đã phải đặt tên từng kỳ cho lịch; tách ra hai nơi sẽ có ngày lệch nhau.
SEMESTERS = [KY_I, KY_II, KY_HE]

# Ngày/tháng biên của từng kỳ trong năm học N-(N+1). "+1" nghĩa là rơi sang năm dương lịch sau.
#   Học kỳ I : 26/08/N        → 31/12/N
#   Học kỳ II: 01/01/(N+1)    → 01/07/(N+1)
#   Học kỳ hè: 02/07/(N+1)    → 25/08/(N+1)
NGAY_BAT_DAU_NAM_HOC = (8, 26)  # (tháng, ngày) — cũng là biên "hết năm học cũ" ở ngày liền trước

# Số năm học gần nhất được coi là đề "còn mới". Đo trên dữ liệu thật trong repo (08/2026): cửa sổ 5
# năm (2022-2023…2026-2027) phủ 1.482/1.534 ≈ 96,6% phân bố năm học hiện có. Env-hoá đúng nếp
# NGAN_SACH_*/CONTRIB_REWARD_* — nâng/hạ là sửa .env rồi restart, không phải deploy lại code.
SO_NAM_HOC = int(os.getenv("CONTRIB_ACADEMIC_YEAR_WINDOW", "5"))

# Năm học đầy đủ dạng '2026-2027', hai năm liền kề. Dùng cho CẢ validate lẫn bóc số năm.
_NAM_HOC_RE = re.compile(r"^(\d{4})-(\d{4})$")


def hom_nay_vn() -> date:
    """Hôm nay theo giờ VN — cùng mốc múi giờ với app/budget.py (`MUI_GIO`), để hai hệ không bao giờ
    lệch nhau một ngày quanh nửa đêm.

    Điểm DUY NHẤT trong module đọc đồng hồ; mọi hàm khác nhận `ngay` tường minh để test được bằng ngày
    biên cố định."""
    return datetime.now(ZoneInfo(MUI_GIO)).date()


def nam_bat_dau(nam_hoc: str) -> Optional[int]:
    """'2026-2027' → 2026. Sai định dạng, hoặc hai năm không liền kề ('2025-2027') → None.

    Đây cũng là chỗ DUY NHẤT kiểm định dạng năm học — mọi nơi khác gọi hàm này rồi kiểm None, thay vì
    tự viết lại regex."""
    if not nam_hoc:
        return None
    m = _NAM_HOC_RE.match(nam_hoc.strip())
    if m is None:
        return None
    dau, cuoi = int(m.group(1)), int(m.group(2))
    return dau if cuoi == dau + 1 else None


def nam_hoc_cua(ngay: date) -> str:
    """Năm học chứa `ngay` → '2026-2027'. Mốc chuyển là 26/08: 25/08/2026 còn thuộc 2025-2026, sang
    26/08/2026 đã là 2026-2027."""
    thang_ngay = (ngay.month, ngay.day)
    nam = ngay.year if thang_ngay >= NGAY_BAT_DAU_NAM_HOC else ngay.year - 1
    return f"{nam}-{nam + 1}"


def ky_cua(ngay: date) -> str:
    """Kỳ học chứa `ngay`. Ba khoảng phủ kín cả năm nên luôn trả về một kỳ thật, không có None."""
    thang_ngay = (ngay.month, ngay.day)
    if thang_ngay >= NGAY_BAT_DAU_NAM_HOC:      # 26/08 → 31/12
        return KY_I
    if thang_ngay <= (7, 1):                     # 01/01 → 01/07
        return KY_II
    return KY_HE                                 # 02/07 → 25/08


def dau_ky_hoc(ngay: date) -> date:
    """Ngày bắt đầu KỲ HỌC chứa `ngay`.

    🚨 Đừng nhầm với `budget.dau_ky` (kỳ NGÂN SÁCH, biên 01/01 và 26/07). Ở đây là biên HỌC VỤ."""
    thang_ngay = (ngay.month, ngay.day)
    if thang_ngay >= NGAY_BAT_DAU_NAM_HOC:      # Học kỳ I
        return date(ngay.year, *NGAY_BAT_DAU_NAM_HOC)
    if thang_ngay <= (7, 1):                     # Học kỳ II
        return date(ngay.year, 1, 1)
    return date(ngay.year, 7, 2)                 # Học kỳ hè


def cac_nam_hoc_hop_le(ngay: date, n: int = SO_NAM_HOC) -> list[str]:
    """`n` năm học gần nhất tính tới `ngay`, MỚI NHẤT ĐỨNG TRƯỚC (thứ tự hiện trên dropdown).

    Tính THUẦN TỪ LỊCH, cố ý KHÔNG lấy từ thống kê kho: năm học mới luôn bắt đầu với 0 tài liệu, nếu
    danh sách sinh từ dữ liệu đã có thì năm mới không bao giờ có cửa xuất hiện — chưa ai đăng được vì
    không có lựa chọn, không có lựa chọn vì chưa ai đăng."""
    nam_dau = int(nam_hoc_cua(ngay).split("-")[0])
    return [f"{y}-{y + 1}" for y in range(nam_dau, nam_dau - n, -1)]


def cac_ky_da_dien_ra(nam_hoc: str, ngay: date) -> list[str]:
    """Các kỳ của `nam_hoc` đã BẮT ĐẦU tính tới `ngay` (thứ tự học vụ: I → II → hè).

    Năm học đã qua hẳn → cả 3 kỳ. Năm học hiện tại → cắt ở kỳ đang diễn ra: đang Học kỳ I thì không thể
    có đề Học kỳ II của cùng năm học đó. Năm học tương lai / sai định dạng → rỗng."""
    dau = nam_bat_dau(nam_hoc)
    if dau is None:
        return []

    nam_hien_tai = nam_bat_dau(nam_hoc_cua(ngay))
    if nam_hien_tai is None or dau > nam_hien_tai:   # năm học chưa tới
        return []
    if dau < nam_hien_tai:                            # năm học đã qua hẳn
        return [KY_I, KY_II, KY_HE]

    ky = ky_cua(ngay)
    if ky == KY_I:
        return [KY_I]
    if ky == KY_II:
        return [KY_I, KY_II]
    return [KY_I, KY_II, KY_HE]


# ── Hai CẬN, tách rời (Đợt 11, 09/09/2026) ───────────────────────────────────
# Trước đợt này chỉ có một hàm `hop_le()` gộp cả hai cận vào một `bool`. Thang thưởng mới cần chúng
# thành hai NHÃN riêng, phạt khác nhau hẳn: "đề cũ" chỉ hạ nửa điểm trục độ mới (kho đề cũ vẫn có
# giá trị), còn "kỳ chưa diễn ra" là lỗi metadata thật sự. Gộp chung thì không nói được điều đó.


def trong_cua_so_nam(nam_hoc: Optional[str], ngay: date) -> bool:
    """CẬN DƯỚI — năm học có nằm trong `SO_NAM_HOC` năm gần nhất tính tới `ngay` không.

    Ngoài cửa sổ KHÔNG phải lỗi: đề cũ vẫn đăng được bình thường và vẫn được thưởng, chỉ ít hơn (nhãn
    `de_cu` ở app/reward_rubric.py). Xem business_documentation.md, mục "Ràng buộc metadata khi tính
    thưởng"."""
    if nam_hoc is None:
        return False
    return nam_hoc.strip() in cac_nam_hoc_hop_le(ngay)


def ky_da_dien_ra(nam_hoc: Optional[str], ky: Optional[str], ngay: date) -> bool:
    """CẬN TRÊN — cặp (năm học, kỳ) đã thật sự xảy ra tính tới `ngay` chưa.

    Không chặn cận dưới: đề của 2005-2006 vẫn 'đã diễn ra'. Người gọi ghép hai hàm nếu cần cả hai.

    So khớp tên kỳ qua norm_text để 'Học kỳ 1' / 'HỌC KỲ I' không bị đánh trượt vì hoa-thường-dấu.
    Import cục bộ để giữ chiều phụ thuộc một phía: labeling không cần academic_year, nhưng
    reward_rubric kéo cả hai."""
    from .labeling import norm_text

    if nam_hoc is None or ky is None:
        return False
    ky_chuan = norm_text(ky)
    return any(ky_chuan == norm_text(k) for k in cac_ky_da_dien_ra(nam_hoc.strip(), ngay))
