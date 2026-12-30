"""
Module academic_year.py: lịch NĂM HỌC dùng để chấm metadata đề thi khi tính thưởng.

Thuần, không đụng DB — test bằng NGÀY CỐ ĐỊNH ở đúng các biên (25/08, 26/08, 31/12, 01/01, 01/07,
02/07), đúng nếp test của budget.dau_ky. Không dùng date.today() ở đâu: mọi khẳng định phải đúng mãi mãi,
không phụ thuộc hôm chạy test là ngày nào.
"""

from datetime import date

import pytest

from app.academic_year import (
    KY_HE,
    KY_I,
    KY_II,
    cac_ky_da_dien_ra,
    cac_nam_hoc_hop_le,
    dau_ky_hoc,
    ky_cua,
    ky_da_dien_ra,
    nam_bat_dau,
    nam_hoc_cua,
    trong_cua_so_nam,
)


# ── biên năm học: mốc chuyển là 26/08 ────────────────────────────────────────


@pytest.mark.parametrize(
    "ngay, mong_doi",
    [
        (date(2026, 8, 25), "2025-2026"),   # ngày cuối cùng của năm học cũ
        (date(2026, 8, 26), "2026-2027"),   # ngày đầu tiên của năm học mới
        (date(2026, 12, 31), "2026-2027"),  # cuối năm dương lịch, vẫn năm học đó
        (date(2027, 1, 1), "2026-2027"),    # sang năm dương lịch mới, VẪN năm học đó
        (date(2027, 7, 1), "2026-2027"),
        (date(2027, 8, 25), "2026-2027"),   # ngày cuối cùng của năm học
        (date(2027, 8, 26), "2027-2028"),
    ],
)
def test_nam_hoc_cua_dung_o_bien(ngay, mong_doi):
    assert nam_hoc_cua(ngay) == mong_doi


# ── biên kỳ học ──────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "ngay, mong_doi",
    [
        (date(2026, 8, 26), KY_I),    # Học kỳ I: 26/08 → 31/12
        (date(2026, 12, 31), KY_I),
        (date(2027, 1, 1), KY_II),    # Học kỳ II: 01/01 → 01/07
        (date(2027, 7, 1), KY_II),
        (date(2027, 7, 2), KY_HE),    # Học kỳ hè: 02/07 → 25/08
        (date(2027, 8, 25), KY_HE),
    ],
)
def test_ky_cua_dung_o_bien(ngay, mong_doi):
    assert ky_cua(ngay) == mong_doi


@pytest.mark.parametrize(
    "ngay, mong_doi",
    [
        (date(2026, 8, 26), date(2026, 8, 26)),
        (date(2026, 12, 31), date(2026, 8, 26)),
        (date(2027, 1, 1), date(2027, 1, 1)),
        (date(2027, 7, 1), date(2027, 1, 1)),
        (date(2027, 7, 2), date(2027, 7, 2)),
        (date(2027, 8, 25), date(2027, 7, 2)),
    ],
)
def test_dau_ky_hoc_dung_o_bien(ngay, mong_doi):
    assert dau_ky_hoc(ngay) == mong_doi


# ── định dạng năm học ────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "gia_tri, mong_doi",
    [
        ("2026-2027", 2026),
        ("  2026-2027  ", 2026),
        ("2025-2027", None),   # hai năm không liền kề
        ("2027-2026", None),   # ngược thứ tự
        ("2026", None),
        ("2026-27", None),
        ("abcd-efgh", None),
        ("", None),
        (None, None),
    ],
)
def test_nam_bat_dau(gia_tri, mong_doi):
    assert nam_bat_dau(gia_tri) == mong_doi


# ── cửa sổ N năm ─────────────────────────────────────────────────────────────


def test_cac_nam_hoc_hop_le_dung_so_luong_va_thu_tu():
    ds = cac_nam_hoc_hop_le(date(2026, 9, 1), n=5)
    assert ds == ["2026-2027", "2025-2026", "2024-2025", "2023-2024", "2022-2023"]


def test_cua_so_cuon_theo_moc_26_08():
    """Trước 26/08 và sau 26/08 phải cho hai cửa sổ lệch nhau đúng 1 năm."""
    assert cac_nam_hoc_hop_le(date(2026, 8, 25), n=3) == ["2025-2026", "2024-2025", "2023-2024"]
    assert cac_nam_hoc_hop_le(date(2026, 8, 26), n=3) == ["2026-2027", "2025-2026", "2024-2025"]


# ── kỳ đã diễn ra ────────────────────────────────────────────────────────────


def test_nam_hoc_da_qua_thi_ca_3_ky_deu_tinh():
    assert cac_ky_da_dien_ra("2024-2025", date(2026, 9, 1)) == [KY_I, KY_II, KY_HE]


@pytest.mark.parametrize(
    "ngay, mong_doi",
    [
        (date(2026, 9, 1), [KY_I]),                 # đang Học kỳ I → chưa có kỳ II
        (date(2027, 3, 1), [KY_I, KY_II]),          # đang Học kỳ II → chưa có kỳ hè
        (date(2027, 7, 10), [KY_I, KY_II, KY_HE]),  # đang Học kỳ hè → đủ cả 3
    ],
)
def test_nam_hoc_hien_tai_cat_o_ky_dang_dien_ra(ngay, mong_doi):
    assert cac_ky_da_dien_ra("2026-2027", ngay) == mong_doi


def test_nam_hoc_tuong_lai_khong_co_ky_nao():
    assert cac_ky_da_dien_ra("2030-2031", date(2026, 9, 1)) == []


def test_nam_hoc_sai_dinh_dang_khong_co_ky_nao():
    assert cac_ky_da_dien_ra("2026", date(2026, 9, 1)) == []


# ── Hai cận, TÁCH RỜI (Đợt 11) ───────────────────────────────────────────────
# Trước đợt này là một hàm `hop_le()` gộp cả hai. Thang thưởng mới phạt chúng khác hẳn nhau — "đề cũ"
# chỉ hạ nửa điểm trục độ mới, "kỳ chưa diễn ra" là lỗi metadata — nên gộp lại thì không nói được.


def test_trong_cua_so_nam_chi_kiem_can_duoi():
    ngay = date(2026, 9, 1)  # Học kỳ I, năm học 2026-2027

    assert trong_cua_so_nam("2026-2027", ngay) is True
    assert trong_cua_so_nam("2022-2023", ngay) is True        # đúng biên cửa sổ 5 năm
    assert trong_cua_so_nam("2015-2016", ngay) is False       # quá cũ
    assert trong_cua_so_nam("2027-2028", ngay) is False       # chưa tới
    assert trong_cua_so_nam("2026", ngay) is False            # sai định dạng
    assert trong_cua_so_nam(None, ngay) is False


def test_ky_da_dien_ra_chi_kiem_can_tren():
    ngay = date(2026, 9, 1)

    assert ky_da_dien_ra("2026-2027", KY_I, ngay) is True
    assert ky_da_dien_ra("2025-2026", KY_HE, ngay) is True    # năm học đã qua → đủ 3 kỳ

    assert ky_da_dien_ra("2026-2027", KY_II, ngay) is False   # kỳ chưa diễn ra
    assert ky_da_dien_ra("2027-2028", KY_I, ngay) is False    # năm học chưa tới
    assert ky_da_dien_ra("2026", KY_I, ngay) is False         # sai định dạng
    assert ky_da_dien_ra(None, KY_I, ngay) is False
    assert ky_da_dien_ra("2026-2027", None, ngay) is False


def test_ky_da_dien_ra_khong_chan_can_duoi():
    """ĐỐI CHỨNG: đề của 2005-2006 vẫn "đã diễn ra". Hai cận độc lập — hàm cũ gộp chung trả False ở
    đây, và đó chính là chỗ không phân biệt được "đề cũ" với "khai kỳ vô lý"."""
    assert ky_da_dien_ra("2005-2006", KY_I, date(2026, 9, 1)) is True


def test_ky_da_dien_ra_bo_qua_hoa_thuong_va_dau():
    """Tên kỳ so khớp qua norm_text — 'HỌC KỲ I' / 'hoc ky i' vẫn phải khớp, tránh đánh trượt oan vì
    Gemini trả về khác hoa-thường."""
    ngay = date(2026, 9, 1)
    assert ky_da_dien_ra("2026-2027", "HỌC KỲ I", ngay) is True
    assert ky_da_dien_ra("2026-2027", "hoc ky i", ngay) is True
    assert ky_da_dien_ra("2026-2027", "  Học kỳ I  ", ngay) is True
