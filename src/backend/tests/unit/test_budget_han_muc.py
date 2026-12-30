"""
Phép tính hạn mức CÒN LẠI — phần thuần của `app/budget.py`, không cần DB.

🚨 Viết lại toàn bộ (21/08/2026) theo thiết kế MỚI: hạn mức cá nhân đổi từ NGÀY sang KỲ HỌC, gộp
vào+ra thành MỘT số (`ky`), và KHO thưởng điểm-đóng-góp giờ tiêu TRƯỚC + miễn trừ hẳn trần CHUNG (đảo
ngược thiết kế cũ). Không còn % hay `con_lai`/`rang_buoc` — 2 con số tuyệt đối `ky`/`thuong` thay thế.

Bốn nhóm ca dưới đây khoá đúng luật mới (xem docstring `_buc_tranh`):
  · kho rút được hôm nay > 0  ⇒  qua_han LUÔN None, bất kể `chung`/`ky` đang ở đâu;
  · kho không gánh được  ⇒  rơi về đúng luật cũ: trần chung xét trước, rồi mới tới free-kỳ;
  · `cong_luot`/`tinh_kho_tru` trừ kho TRƯỚC, chỉ phần dư (nếu kho không đủ) mới tính vào free-kỳ;
  · `rut_gon` không để token thô của `chung` rò xuống người dùng thường.

🚨 BỔ SUNG 28/08/2026 — TRẦN RÚT KHO THEO NGÀY. Tham số thứ 3 của `_buc_tranh` đổi từ `int` (số dư) sang
dict `{"so_du", "da_rut_hom_nay"}`, và ràng buộc thật sự giờ là `con_hom_nay = min(so_du, trần ngày - đã
rút)`. Hai đại lượng phải test tách nhau: "hết sạch kho" và "còn kho nhưng hết suất hôm nay" đi vào cùng
một nhánh chặn nhưng là hai tình huống nghiệp vụ khác hẳn (xem `ly_do_nguoi_doc`).
"""

from datetime import date

import pytest

from app import budget

TRAN_CHUNG = {"tran_vao": 10_000, "tran_ra": 4_000}
TRAN_KY = 1_000


def _chung(vao=0, ra=0) -> dict:
    return {"vao": vao, "ra": ra, **TRAN_CHUNG}


def _ky(da_dung=0, tran=TRAN_KY) -> dict:
    return {"da_dung": da_dung, "tran": tran}


def _kho(so_du=0, da_rut=0) -> dict:
    """Đối số thứ 3 của `_buc_tranh`. `da_rut` = đã rút từ kho TRONG HÔM NAY (không phải tổng cả đời)."""
    return {"so_du": so_du, "da_rut_hom_nay": da_rut}


ADMIN = {"khong_gioi_han": True, "qua_han": None, "ky": None, "thuong": None, "chung": None}


# ── `qua_han`: luật MỚI — kho trước, chung/free-kỳ chỉ xét khi kho cạn ───────────────────────────


def test_kho_duong_luon_qua_bat_ke_chung_va_ky_the_nao():
    """🚨 Bất biến cốt lõi của thiết kế mới: còn kho là CHẠY, không kiểm gì khác — kể cả khi CẢ trần
    chung LẪN free-kỳ đều đã cạn sẵn."""
    bt = budget._buc_tranh(_chung(vao=10_000, ra=4_000), _ky(da_dung=1_000), _kho(1))
    assert bt["qua_han"] is None


def test_kho_bang_0_thi_chung_can_bao_chung():
    bt = budget._buc_tranh(_chung(vao=10_000), _ky(), _kho())
    assert bt["qua_han"] == "chung"


def test_kho_bang_0_thi_free_ky_can_bao_nguoi():
    bt = budget._buc_tranh(_chung(), _ky(da_dung=1_000), _kho())
    assert bt["qua_han"] == "nguoi"


def test_kho_bang_0_chung_va_free_ky_deu_con_thi_khong_bi_chan():
    bt = budget._buc_tranh(_chung(vao=100), _ky(da_dung=500), _kho())
    assert bt["qua_han"] is None


def test_chung_xet_truoc_free_ky_khi_ca_hai_deu_can():
    """Cạn cả hai, nhưng người dùng cần biết đúng lý do — "cả hệ hết hạn" không phải "riêng bạn"."""
    bt = budget._buc_tranh(_chung(vao=10_000), _ky(da_dung=1_000), _kho())
    assert bt["qua_han"] == "chung"


def test_qua_han_o_dung_bien_da_dung_bang_tran_free_ky():
    """🚨 Ca BIÊN: dùng ĐÚNG BẰNG trần thì bị chặn, thiếu một token thì không."""
    assert budget._buc_tranh(_chung(), _ky(da_dung=1_000), _kho())["qua_han"] == "nguoi"
    assert budget._buc_tranh(_chung(), _ky(da_dung=999), _kho())["qua_han"] is None


def test_qua_han_o_dung_bien_trane_chung():
    assert budget._buc_tranh(_chung(vao=10_000), _ky(), _kho())["qua_han"] == "chung"
    assert budget._buc_tranh(_chung(vao=9_999), _ky(), _kho())["qua_han"] is None


def test_tran_ky_bang_0_la_tat_han_duong_sinh():
    """`CHAT_BUDGET_TERM_USER=0` ⇒ chặn ngay từ đầu (chưa hỏi câu nào), không ném lỗi."""
    bt = budget._buc_tranh(_chung(), _ky(da_dung=0, tran=0), _kho())
    assert bt["qua_han"] == "nguoi"


# ── hình dạng trả về của `_buc_tranh`: `ky`/`thuong`, không còn %/`con_lai`/`rang_buoc` ───────────


def test_buc_tranh_tra_dung_ky_con_lai_va_tran():
    bt = budget._buc_tranh(_chung(), _ky(da_dung=300, tran=1_000), _kho())
    assert bt["ky"] == {"da_dung": 300, "con_lai": 700, "tran": 1_000}


def test_buc_tranh_ky_con_lai_khong_am_khi_da_vuot_tran():
    """Lượt cuối được phép vượt trần đúng một lượt (xem `kiem_tra`) — `con_lai` không được ra số âm."""
    bt = budget._buc_tranh(_chung(), _ky(da_dung=1_500, tran=1_000), _kho())
    assert bt["ky"]["con_lai"] == 0


def test_buc_tranh_tra_dung_so_du_kho():
    assert budget._buc_tranh(_chung(), _ky(), _kho(5_000))["thuong"] == {
        "so_du": 5_000,
        "da_rut_hom_nay": 0,
        "con_hom_nay": 5_000,          # số dư (5k) < trần ngày ⇒ chính số dư là ràng buộc
        "tran_ngay": budget.TRAN_KHO_NGAY,
    }


# ── TRẦN RÚT KHO THEO NGÀY (28/08/2026) ─────────────────────────────────────────────────────────


def test_con_kho_nhung_het_suat_ngay_thi_roi_ve_luat_free_ky():
    """🚨 Ca trung tâm của đợt này: kho ĐẦY nhưng đã rút hết suất hôm nay ⇒ không còn được miễn trừ, phải
    rơi về đúng luật của người không có kho (trần chung xét trước)."""
    kho = _kho(so_du=1_000_000, da_rut=budget.TRAN_KHO_NGAY)
    assert budget._buc_tranh(_chung(vao=10_000), _ky(), kho)["qua_han"] == "chung"
    assert budget._buc_tranh(_chung(), _ky(da_dung=1_000), kho)["qua_han"] == "nguoi"
    # …và vẫn chạy được nếu free-kỳ + trần chung đều còn: hết suất kho KHÔNG phải một trạng thái chặn.
    assert budget._buc_tranh(_chung(), _ky(), kho)["qua_han"] is None


def test_con_hom_nay_lay_rang_buoc_chat_hon_trong_hai_cai():
    """`con_hom_nay = min(số dư, trần ngày - đã rút)` — bên nào nhỏ hơn thì bên đó bó."""
    # số dư nhỏ hơn phần suất còn lại ⇒ số dư bó
    assert budget._buc_tranh(_chung(), _ky(), _kho(so_du=300))["thuong"]["con_hom_nay"] == 300
    # suất còn lại nhỏ hơn số dư ⇒ suất bó
    kho = _kho(so_du=1_000_000, da_rut=budget.TRAN_KHO_NGAY - 700)
    assert budget._buc_tranh(_chung(), _ky(), kho)["thuong"]["con_hom_nay"] == 700


def test_so_du_hien_ra_van_la_so_du_that_khong_bi_tran_ngay_cat():
    """🚨 `rut_gon` đẩy nguyên khối này xuống sidebar. Nhét số đã bị trần cắt vào `so_du` sẽ hiện
    'Kho đóng góp: 700' cho người thật sự có 1.000.000."""
    kho = _kho(so_du=1_000_000, da_rut=budget.TRAN_KHO_NGAY - 700)
    thuong = budget._buc_tranh(_chung(), _ky(), kho)["thuong"]
    assert thuong["so_du"] == 1_000_000
    assert thuong["da_rut_hom_nay"] == budget.TRAN_KHO_NGAY - 700


def test_suat_ngay_o_dung_bien():
    """Ca BIÊN: còn đúng 1 token suất thì vẫn chạy; rút đúng bằng trần thì hết."""
    con_mot = _kho(so_du=1_000_000, da_rut=budget.TRAN_KHO_NGAY - 1)
    assert budget._buc_tranh(_chung(vao=10_000), _ky(da_dung=1_000), con_mot)["qua_han"] is None
    het = _kho(so_du=1_000_000, da_rut=budget.TRAN_KHO_NGAY)
    assert budget._buc_tranh(_chung(vao=10_000), _ky(da_dung=1_000), het)["qua_han"] == "chung"


def test_da_rut_vuot_tran_khong_lam_con_hom_nay_am():
    """Lượt cuối được phép vượt trần đúng một lượt (xem `kiem_tra`) ⇒ `da_rut` có thể > trần."""
    kho = _kho(so_du=1_000_000, da_rut=budget.TRAN_KHO_NGAY + 5_000)
    assert budget._buc_tranh(_chung(), _ky(), kho)["thuong"]["con_hom_nay"] == 0


def test_negative_reward_balance_falls_back_to_the_free_quota_rule():
    """Đợt 18.2: kho âm (nợ do thưởng bị thu hồi) KHÔNG phải trạng thái chặn mới — không rút được gì từ
    kho, lượt rơi về đúng luật của người không có kho, và `so_du` âm đi nguyên xuống chứ không kẹp về 0."""
    kho = _kho(so_du=-30_000)
    bt = budget._buc_tranh(_chung(), _ky(da_dung=500), kho)
    assert bt["qua_han"] is None
    assert bt["thuong"]["con_hom_nay"] == 0
    assert bt["thuong"]["so_du"] == -30_000
    assert budget.tinh_kho_tru(bt, 800, 200) == 0
    assert budget._buc_tranh(_chung(), _ky(da_dung=TRAN_KY), kho)["qua_han"] == "nguoi"


def test_tinh_kho_tru_bi_tran_ngay_bo_chu_khong_phai_so_du():
    """Kho còn 1.000.000 nhưng suất ngày chỉ còn 5.000 ⇒ lượt 9.000 chỉ được kho gánh 5.000."""
    hm = budget._buc_tranh(_chung(), _ky(), _kho(so_du=1_000_000, da_rut=budget.TRAN_KHO_NGAY - 5_000))
    assert budget.tinh_kho_tru(hm, 8_000, 1_000) == 5_000


def test_cong_luot_het_suat_ngay_thi_phan_du_roi_xuong_free_ky():
    """Cùng ca trên, nhìn từ phía `cong_luot`: 4.000 còn lại phải rơi xuống free-kỳ, và HAI sổ kho phải
    đi ngược chiều nhau (số dư giảm, đã-rút tăng) đúng cùng một lượng."""
    truoc = budget._buc_tranh(
        _chung(), _ky(da_dung=200), _kho(so_du=1_000_000, da_rut=budget.TRAN_KHO_NGAY - 5_000)
    )
    sau = budget.cong_luot(truoc, 8_000, 1_000)   # tổng 9.000, kho chỉ gánh được 5.000
    assert sau["thuong"]["so_du"] == 995_000
    assert sau["thuong"]["da_rut_hom_nay"] == budget.TRAN_KHO_NGAY
    assert sau["thuong"]["con_hom_nay"] == 0
    assert sau["ky"]["da_dung"] == 4_200          # 200 + (9.000 - 5.000 kho đã gánh)


# ── `ly_do_nguoi_doc`: "hết suất hôm nay" KHÁC "hết sạch kho" ────────────────────────────────────


def test_ly_do_noi_dung_ve_suat_ngay_khi_kho_van_con_tien():
    """🚨 Không được nói 'đã dùng hết ... kho thưởng của mình' với người còn nguyên số dư — họ sẽ tưởng
    phần thưởng bốc hơi. Phải nói ra tin tốt: nửa đêm có suất mới."""
    hm = budget._buc_tranh(_chung(), _ky(da_dung=1_000), _kho(500_000, da_rut=budget.TRAN_KHO_NGAY))
    cau = budget.ly_do_nguoi_doc(hm["qua_han"], hm)
    assert "nửa đêm" in cau
    assert "500.000" in cau
    assert "hết hạn mức miễn phí và kho thưởng" not in cau


def test_ly_do_giu_nguyen_cau_cu_khi_kho_thuc_su_can():
    hm = budget._buc_tranh(_chung(), _ky(da_dung=1_000), _kho())
    assert "hết hạn mức miễn phí và kho thưởng" in budget.ly_do_nguoi_doc(hm["qua_han"], hm)


def test_ly_do_khong_co_hm_van_chay_duoc():
    """Chữ ký cũ `ly_do_nguoi_doc(qua_han)` vẫn phải dùng được — `hm` là tham số TÙY CHỌN."""
    assert "hệ thống" in budget.ly_do_nguoi_doc("chung")
    assert "đầu kỳ sau" in budget.ly_do_nguoi_doc("nguoi")


# ── `cong_luot`: trừ kho TRƯỚC, chỉ phần dư mới tính vào free-kỳ ─────────────────────────────────


def test_cong_luot_kho_du_thi_tru_het_vao_kho_khong_dung_toi_free_ky():
    truoc = budget._buc_tranh(_chung(vao=100), _ky(da_dung=200), _kho(500))
    sau = budget.cong_luot(truoc, 60, 40)   # tổng 100, kho đủ
    assert sau["thuong"]["so_du"] == 400
    assert sau["ky"]["da_dung"] == 200       # free-kỳ KHÔNG suy suyển


def test_cong_luot_kho_khong_du_thi_phan_du_roi_xuong_free_ky():
    truoc = budget._buc_tranh(_chung(), _ky(da_dung=200), _kho(30))
    sau = budget.cong_luot(truoc, 60, 40)   # tổng 100, kho chỉ có 30
    assert sau["thuong"]["so_du"] == 0
    assert sau["ky"]["da_dung"] == 270       # 200 + (100 - 30 đã được kho gánh)


def test_cong_luot_kho_bang_0_thi_tat_ca_tinh_vao_free_ky():
    truoc = budget._buc_tranh(_chung(), _ky(da_dung=200), _kho())
    sau = budget.cong_luot(truoc, 60, 40)
    assert sau["thuong"]["so_du"] == 0
    assert sau["ky"]["da_dung"] == 300


def test_cong_luot_van_cong_ca_chung_du_dang_tieu_tu_kho():
    """Trần chung vẫn phải được cộng dồn đúng — dù lượt này miễn trừ trần chung nhờ còn kho, số liệu
    vận hành (`GET /chat/budget`, admin) không được phép sai lệch."""
    truoc = budget._buc_tranh(_chung(vao=100, ra=10), _ky(), _kho(500))
    sau = budget.cong_luot(truoc, 60, 40)
    assert (sau["chung"]["vao"], sau["chung"]["ra"]) == (160, 50)


def test_cong_luot_co_the_lat_sang_qua_han_nguoi_khi_kho_can_va_free_ky_day():
    truoc = budget._buc_tranh(_chung(), _ky(da_dung=950, tran=1_000), _kho(30))
    assert truoc["qua_han"] is None    # còn kho ⇒ chưa chặn
    sau = budget.cong_luot(truoc, 100, 0)   # tổng 100 > kho 30 ⇒ 70 rơi xuống free-kỳ, free-kỳ vượt trần
    assert sau["thuong"]["so_du"] == 0
    assert sau["qua_han"] == "nguoi"


def test_cong_luot_khong_dung_toi_admin():
    """Admin không có sổ nào để cộng (`ky`/`chung`/`thuong` đều None) — phải trả nguyên, không nổ."""
    assert budget.cong_luot(ADMIN, 9_999, 9_999) == ADMIN


# ── `tinh_kho_tru`: kho hấp thụ từ ĐẦU, không còn khái niệm "chỉ phần vượt trần" ─────────────────


def test_tinh_kho_tru_kho_du_thi_tru_ca_luot():
    hm = budget._buc_tranh(_chung(), _ky(), _kho(5_000))
    assert budget.tinh_kho_tru(hm, 60, 40) == 100


def test_tinh_kho_tru_khong_vuot_so_du_kho():
    hm = budget._buc_tranh(_chung(), _ky(), _kho(30))
    assert budget.tinh_kho_tru(hm, 60, 40) == 30


def test_tinh_kho_tru_kho_bang_0_luon_tra_0():
    hm = budget._buc_tranh(_chung(), _ky(), _kho())
    assert budget.tinh_kho_tru(hm, 999, 999) == 0


def test_tinh_kho_tru_admin_luon_0():
    assert budget.tinh_kho_tru(ADMIN, 999_999, 999_999) == 0


# ── `rut_gon`: chỉ 2 số của CHÍNH người này, không rò `chung` ────────────────────────────────────


def test_rut_gon_khong_de_chung_ro_xuong_nguoi_dung():
    g = budget.rut_gon(budget._buc_tranh(_chung(vao=123), _ky(da_dung=456), _kho()))
    assert set(g) == {"khong_gioi_han", "ky", "thuong"}
    assert g["ky"] == {"con_lai": 1_000 - 456, "tran": 1_000}


def test_rut_gon_cho_admin_khong_co_ky_lan_thuong():
    assert budget.rut_gon(ADMIN) == {"khong_gioi_han": True, "ky": None, "thuong": None}


# ── `dau_ky`/`ky_ke_tiep`: thuần, chỉ đụng lịch ──────────────────────────────────────────────────


@pytest.mark.parametrize("hom_nay, ky_mong_doi", [
    (date(2026, 1, 1), date(2026, 1, 1)),     # đầu kỳ 1
    (date(2026, 7, 25), date(2026, 1, 1)),    # ngày cuối kỳ 1
    (date(2026, 7, 26), date(2026, 7, 26)),   # ngày đầu kỳ 2
    (date(2026, 12, 31), date(2026, 7, 26)),  # ngày cuối kỳ 2
])
def test_dau_ky_dung_bien(hom_nay, ky_mong_doi):
    assert budget.dau_ky(hom_nay) == ky_mong_doi


@pytest.mark.parametrize("hom_nay, ke_tiep_mong_doi", [
    (date(2026, 1, 1), date(2026, 7, 26)),
    (date(2026, 7, 25), date(2026, 7, 26)),
    (date(2026, 7, 26), date(2027, 1, 1)),
    (date(2026, 12, 31), date(2027, 1, 1)),
])
def test_ky_ke_tiep_dung_bien(hom_nay, ke_tiep_mong_doi):
    assert budget.ky_ke_tiep(hom_nay) == ke_tiep_mong_doi
