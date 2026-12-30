"""
Thang chấm điểm đóng góp (app/reward_rubric.py) — THUẦN, không chạm DB, không fixture.

Đây là lưới chặn cho phần đắt nhất của Đợt 11: cùng một hàm nuôi CẢ đường xem trước trên panel duyệt
LẪN con số ghi vào sổ lúc cấp thật. Sai ở đây là panel hứa một đằng cấp một nẻo.
"""

import re
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app import reward_rubric as rr
from app.academic_year import ky_cua, nam_hoc_cua

_MOC = datetime(2026, 9, 9, 10, 0, tzinfo=timezone.utc)

# Mức cao nhất của mọi trục cần tick. Từ Đợt 17 trục OCR là nhãn admin chọn như trục chất lượng, nên
# "đề mới hoàn hảo" phải mang cả nhãn đó — thiếu nó là `tinh_diem` báo chưa chấm xong.
FULL_MARKS = {"moi", "ro_rang", "ocr_gan_nhu_khong_sua"}


# ── Hai mốc neo lịch sử ───────────────────────────────────────────────────────
# Bản .docx chốt nghiệp vụ nêu đúng hai con số. Bộ trọng số nào cũng phải tái tạo được cả hai, nếu
# không thì đó là một thang điểm KHÁC chứ không phải cách viết lại thang cũ.


def test_moc_de_moi_hoan_hao_ra_tran():
    """Đề mới, ảnh rõ ràng, OCR gần như không phải sửa, metadata sạch → đúng trần 50.000."""
    diem, _ = rr.tinh_diem(FULL_MARKS)
    assert diem == 1.0
    assert rr.quy_ra_token(diem) == rr.MAX_TOKENS


def test_moc_trung_trong_24h_anh_dep_ra_mot_phan_nam():
    """Trùng trong cửa sổ 24h, ảnh vẫn đẹp → 10.000.

    Bản trùng mất TRẮNG trục OCR (không phải duyệt OCR nên không có công sửa nào để chấm) chứ không
    phải "chưa chấm xong" — chính chi tiết đó làm con số ra đúng một phần năm trần."""
    diem, _ = rr.tinh_diem({"trung_trong_24h", "ro_rang"})
    assert diem == pytest.approx(0.20)
    assert rr.quy_ra_token(diem) == 10_000


def test_trong_so_bon_truc_cong_lai_bang_mot():
    """Điều kiện để mốc trần đạt tới được. Lệch tổng là mọi tài liệu tốt hoặc không bao giờ chạm
    50.000, hoặc chạm quá sớm rồi bị `min(diem, 1)` cắt phẳng thành giống hệt nhau."""
    assert rr.W_DO_MOI + rr.W_CHAT_LUONG + rr.W_OCR + rr.W_METADATA == pytest.approx(1.0)


# ── Bộ chặn ───────────────────────────────────────────────────────────────────


def test_trung_ngoai_24h_ra_0_chu_khong_ra_10000():
    """🚨 Test QUAN TRỌNG NHẤT của file này.

    Bản rubric trong .docx viết "trùng ngoài 24h = 0" như một dòng của trục độ mới. Đặt nó ở đó thì
    tài liệu VẪN ăn điểm trục chất lượng + metadata và ra đúng 10.000 — y hệt bản trùng TRONG cửa sổ,
    tức cửa sổ 24h mất sạch ý nghĩa. Nó phải là bộ chặn nhân toàn bộ với 0.

    Từ 10/09/2026 nhãn này HIỆN ở trục độ mới (nó là một trong ba đáp án loại trừ nhau của câu hỏi
    đó) nhưng CHẶN từ `TAGS_CHAN`. Assert thứ ba dưới đây là lưới chống đúng nước "dọn cho gọn" —
    thấy nó nằm trong trục rồi rút khỏi `TAGS_CHAN` là mở lại nguyên vẹn cái bẫy trên."""
    diem, _ = rr.tinh_diem({"trung_ngoai_24h", "ro_rang"})
    assert diem == 0.0
    assert rr.quy_ra_token(diem) == 0
    assert "trung_ngoai_24h" in rr.TAGS_CHAN


def test_truc_do_moi_chao_du_ba_dap_an():
    """Ba trạng thái loại trừ nhau phải đứng CHUNG một trục 'chọn một'.

    Tách đáp án thứ ba sang trục khác là luật loại trừ của panel (chỉ với tới các ô cùng trục) không
    còn với tới nó: bỏ tick là hàng độ mới rỗng thay vì chuyển trạng thái, và admin bật được đồng
    thời "đề mới" lẫn "trùng ngoài 24h"."""
    do_moi = next(t for t in rr.TAG_CATALOG if t["key"] == rr.TRUC_DO_MOI)
    assert do_moi["kieu"] == "chon_mot"
    assert {t["key"] for t in do_moi["tags"]} == {"moi", "trung_trong_24h", "trung_ngoai_24h"}


def test_truc_chan_chi_con_ket_luan_cua_nguoi():
    """Trục "Chặn thưởng" không còn nhãn nào máy tự tick. Trộn một phép ĐO vào hàng buộc tội khiến
    trạng thái bình thường của một bản trùng trông như án phạt đã tuyên."""
    chan = next(t for t in rr.TAG_CATALOG if t["key"] == rr.TRUC_CHAN)
    ma_may_tick = {t["key"] for t in chan["tags"]} & rr.TAGS_TRUNG
    assert ma_may_tick == set()
    # Nhưng bộ chặn vẫn kể đủ cả năm — trục chỉ là chỗ hiển thị.
    assert {t["key"] for t in chan["tags"]} | {"trung_ngoai_24h"} == rr.TAGS_CHAN


@pytest.mark.parametrize("tag", sorted(rr.TAGS_CHAN))
def test_moi_bo_chan_deu_thang_moi_diem_khac(tag):
    """Kể cả khi mọi trục khác đều tối đa."""
    diem, breakdown = rr.tinh_diem(FULL_MARKS | {tag})
    assert diem == 0.0
    assert breakdown["chan"] == [tag]


def test_bo_chan_khong_doi_hoi_cham_xong_cac_truc_khac():
    """Admin tick "đề tự chế" là ra 0 ngay — không bắt họ tick nốt trục chất lượng chỉ để nghe lại
    một câu trả lời đã biết."""
    diem, _ = rr.tinh_diem({"khong_phai_de_that"})
    assert diem == 0.0


# ── "Chưa chấm xong" khác hẳn "0 điểm" ────────────────────────────────────────


def test_chua_tick_truc_chat_luong_thi_chua_co_de_xuat():
    diem, breakdown = rr.tinh_diem({"moi", "ocr_gan_nhu_khong_sua"})
    assert diem is None
    assert rr.quy_ra_token(diem) is None
    assert rr.TRUC_CHAT_LUONG in breakdown["thieu"]


def test_missing_ocr_label_means_no_suggestion():
    """Trục OCR chưa ai tick thì chưa chấm xong — y như trục chất lượng, KHÔNG phải 0 điểm."""
    diem, breakdown = rr.tinh_diem({"moi", "ro_rang"})
    assert diem is None
    assert breakdown["thieu"] == [rr.TRUC_OCR]


def test_ban_trung_khong_can_sign_off_van_cham_duoc():
    """Đối chứng cho test trên: nhãn trùng biến trục OCR thành 0 chứ không phải 'thiếu' — bản trùng
    không duyệt OCR nên cũng không cần nhãn OCR."""
    diem, breakdown = rr.tinh_diem({"trung_trong_24h", "ro_rang"})
    assert breakdown["thieu"] == []
    assert breakdown[rr.TRUC_OCR]["diem"] == 0.0
    assert diem is not None


def test_duplicate_ignores_ocr_label():
    """Admin tick một mức OCR RỒI mới gắn tài liệu vào cụm trùng: nhãn đó không được kéo bản trùng lên
    quá mốc 10.000. routes/admin.py::_ap_tag_do_moi còn bỏ hẳn nhãn trước khi tính; đây là lưới thứ
    hai, ngay trong công thức."""
    diem, breakdown = rr.tinh_diem({"trung_trong_24h", "ro_rang", "ocr_gan_nhu_khong_sua"})
    assert breakdown[rr.TRUC_OCR]["diem"] == 0.0
    assert diem == pytest.approx(0.20)
    assert rr.quy_ra_token(diem) == 10_000


# ── Từng trục ─────────────────────────────────────────────────────────────────


def test_de_cu_nhan_doi_truc_do_moi():
    day_du, _ = rr.tinh_diem(FULL_MARKS)
    de_cu, breakdown = rr.tinh_diem(FULL_MARKS | {"de_cu"})
    assert breakdown[rr.TRUC_DO_MOI]["diem"] == 0.5
    assert de_cu == pytest.approx(day_du - rr.W_DO_MOI / 2)


def test_ocr_axis_is_three_admin_picked_levels():
    """Đợt 17: trục OCR hết là phép đo — admin tự chọn một trong ba mức sau khi duyệt xong nội dung.

    `TAGS_OCR` phải khớp catalog: routes/admin.py bỏ đúng tập này khỏi tag của bản trùng, lệch một mã
    là mã đó lọt vào sổ thưởng."""
    ocr = next(t for t in rr.TAG_CATALOG if t["key"] == rr.TRUC_OCR)
    assert ocr["kieu"] == "chon_mot"
    assert ocr["ai_tick"] == "admin"
    assert {t["key"]: t["diem"] for t in ocr["tags"]} == {
        "ocr_gan_nhu_khong_sua": 1.0, "ocr_sua_it": 0.5, "ocr_sua_nhieu": 0.0,
    }
    assert {t["key"] for t in ocr["tags"]} == rr.TAGS_OCR


def test_ocr_middle_level_costs_half_the_axis():
    full, _ = rr.tinh_diem(FULL_MARKS)
    middle, breakdown = rr.tinh_diem((FULL_MARKS - {"ocr_gan_nhu_khong_sua"}) | {"ocr_sua_it"})
    assert breakdown[rr.TRUC_OCR]["diem"] == 0.5
    assert middle == pytest.approx(full - rr.W_OCR / 2)


def test_metadata_mac_dinh_day_du_roi_tru_dan():
    """Bỏ trống một trường ĐƯỢC PHÉP trống không sinh tag nào ⇒ trục metadata vẫn đầy điểm. Quyết
    định người dùng 09/09/2026: rất có thể thông tin đó không có trên tờ đề."""
    _, sach = rr.tinh_diem(FULL_MARKS)
    assert sach[rr.TRUC_METADATA]["diem"] == 1.0

    _, thieu = rr.tinh_diem(FULL_MARKS | {"thieu_truong_bat_buoc"})
    assert thieu[rr.TRUC_METADATA]["diem"] == 0.0

    _, sai = rr.tinh_diem(FULL_MARKS | {"sai_dinh_dang"})
    assert sai[rr.TRUC_METADATA]["diem"] == pytest.approx(0.3)


def test_metadata_khong_bao_gio_am():
    _, b = rr.tinh_diem(FULL_MARKS | {"thieu_truong_bat_buoc", "ky_chua_dien_ra"})
    assert b[rr.TRUC_METADATA]["diem"] == 0.0


def test_da_doi_goi_y_ai_khong_tinh_diem():
    """Nhãn chỉ để admin đối chiếu — người dùng sửa gợi ý của Gemini không phải là lỗi."""
    khong, _ = rr.tinh_diem(FULL_MARKS)
    co, _ = rr.tinh_diem(FULL_MARKS | {"da_doi_goi_y_ai"})
    assert co == khong


def test_da_doi_goi_y_ai_la_ghi_chu_chu_khong_phai_o_tick():
    """Nhãn trọng số 0 mà bày thành ô bấm giữa ba ô trừ điểm thật thì trông như một nút chấm điểm,
    trong khi panel đã in sẵn ngay dưới đó dòng "Người đăng đã đổi: …" kèm TÊN TỪNG TRƯỜNG.

    Vẫn phải nằm trong `MOI_TAG`: `routes/admin.py::_tags_goi_y` tick nhãn này, còn `_kiem_tags` trả
    400 với mã lạ — rút hẳn khỏi catalog là mọi lần xem trước của tài liệu có người đăng sửa metadata
    đều gãy."""
    assert "da_doi_goi_y_ai" in rr.MOI_TAG
    assert "da_doi_goi_y_ai" not in rr._TRA_TAG
    assert "da_doi_goi_y_ai" in rr._TRA_GHI_CHU

    metadata = next(t for t in rr.TAG_CATALOG if t["key"] == rr.TRUC_METADATA)
    assert "da_doi_goi_y_ai" not in {t["key"] for t in metadata["tags"]}


def test_moi_truc_deu_co_du_ba_danh_sach_nhan():
    """Panel map thẳng `tags`/`bo_nghia`; thiếu `ghi_chu` ở một trục là vòng dựng bảng tra ném
    KeyError ngay lúc import, còn thiếu ở payload là FE nổ khi map."""
    for truc in rr.TAG_CATALOG:
        assert {"tags", "bo_nghia", "ghi_chu"} <= set(truc)


def test_tick_nhieu_tag_cung_truc_thi_lay_diem_thap_nhat():
    """Client hỏng hoặc admin nghịch — cần một luật XÁC ĐỊNH thay cho thứ tự ngẫu nhiên của set, và
    phía thấp là phía an toàn."""
    _, b = rr.tinh_diem(FULL_MARKS | {"cat_cup_thieu_trang"})
    assert b[rr.TRUC_CHAT_LUONG]["diem"] == 0.0


# ── Quy ra token ──────────────────────────────────────────────────────────────


def test_lam_tron_xuong_boi_so_nghin():
    assert rr.quy_ra_token(0.5) == 25_000
    # 0,3337 × 50.000 = 16.685 → xuống 16.000, không phải lên 17.000.
    assert rr.quy_ra_token(0.3337) == 16_000


def test_duoi_mot_nghin_ra_0():
    """Không sinh khoản thưởng tượng trưng — vài trăm token không đủ một lượt hỏi, chỉ làm rác sổ."""
    assert rr.quy_ra_token(0.01) == 0


def test_diem_vuot_1_bi_cat_ve_tran():
    assert rr.quy_ra_token(1.5) == rr.MAX_TOKENS


def test_diem_none_ra_none():
    assert rr.quy_ra_token(None) is None


# ── tags_tu_tin_hieu ──────────────────────────────────────────────────────────


def _tags(**kw):
    tham_so = {
        "dau_cum_id": None,
        "dau_cum_uploaded_at": None,
        "uploaded_at": _MOC,
        "academic_year_val": nam_hoc_cua(_MOC.date()),
        "semester": ky_cua(_MOC.date()),
        "exam_type": "Giữa kỳ",
    }
    tham_so.update(kw)
    return rr.tags_tu_tin_hieu(**tham_so)


def test_khong_bi_gan_co_trung_thi_tick_moi():
    """`dau_cum_id` là None nghĩa là "tôi LÀ đầu cụm, hoặc cụm chỉ có một mình tôi" (Đợt 12.5) —
    caller tính bằng `None if duplicate_group_id == id else duplicate_group_id`."""
    assert _tags() == {"moi"}


def test_trung_trong_cua_so():
    goc = _MOC - timedelta(hours=rr.REWARD_DUPLICATE_WINDOW_HOURS - 1)
    assert _tags(dau_cum_id=uuid.uuid4(), dau_cum_uploaded_at=goc) == {"trung_trong_24h"}


def test_trung_ngoai_cua_so():
    goc = _MOC - timedelta(hours=rr.REWARD_DUPLICATE_WINDOW_HOURS + 1)
    assert _tags(dau_cum_id=uuid.uuid4(), dau_cum_uploaded_at=goc) == {"trung_ngoai_24h"}


def test_trung_ma_mat_ban_goc_van_la_trung_ngoai_cua_so():
    """Đầu cụm biến mất ⇒ không chứng minh được là trong cửa sổ. KHÔNG được rơi về nhánh 'moi':
    trùng vẫn là trùng."""
    assert _tags(dau_cum_id=uuid.uuid4(), dau_cum_uploaded_at=None) == {"trung_ngoai_24h"}


@pytest.mark.parametrize("truong", ["academic_year_val", "semester", "exam_type"])
def test_bo_trong_truong_bat_buoc(truong):
    assert _tags(**{truong: None}) == {"moi", "thieu_truong_bat_buoc"}


def test_bo_trong_cat_luon_cac_phep_kiem_sau():
    """Thiếu trường thì không kiểm định dạng nữa — một tài liệu không mang cùng lúc 'bỏ trống' và
    'gõ sai', mà chồng hai lần trừ điểm lên một sự việc là phạt hai lần."""
    tags = _tags(semester=None, exam_type="giua_ky")
    assert tags == {"moi", "thieu_truong_bat_buoc"}


@pytest.mark.parametrize("lech", [
    {"semester": "HK1"},
    {"exam_type": "giua_ky"},
    {"academic_year_val": "2025"},
    {"academic_year_val": "2025-2027"},
])
def test_sai_dinh_dang(lech):
    assert "sai_dinh_dang" in _tags(**lech)


def test_nam_hoc_qua_cu_ra_de_cu_chu_khong_phai_loi():
    tags = _tags(academic_year_val="2005-2006", semester="Học kỳ I")
    assert tags == {"moi", "de_cu"}


def test_ky_chua_dien_ra():
    nam_sau = int(nam_hoc_cua(_MOC.date()).split("-")[0]) + 1
    tags = _tags(academic_year_val=f"{nam_sau}-{nam_sau + 1}")
    assert "ky_chua_dien_ra" in tags


def test_khong_tu_tick_khong_phai_hus():
    """school_match đo ra 'unclear' trên 18/101 đề thật — tự tick là tự nhân số oan lên. Nó ở lại
    làm nhãn cảnh báo, admin nhìn rồi quyết (quyết định người dùng 09/09/2026)."""
    assert "khong_phai_hus" not in _tags()


def test_khong_tu_tick_truc_chat_luong():
    """Không tín hiệu nào của hệ thống nhìn được cái ảnh."""
    assert not (_tags() & {"ro_rang", "doc_duoc_nhung_kem", "cat_cup_thieu_trang"})


def test_signals_never_tick_ocr_axis():
    """Máy chưa có gợi ý nào đủ tin cho trục OCR — phép đo công sửa cũ đã bị bỏ vì đo sai (Đợt 17)."""
    for lech in ({}, {"dau_cum_id": uuid.uuid4(), "dau_cum_uploaded_at": _MOC}, {"semester": None}):
        assert not (_tags(**lech) & rr.TAGS_OCR)


def test_moi_tag_may_tick_deu_co_trong_catalog():
    """Lưới chặn lỗi gõ: một mã tag không có trong TAG_CATALOG sẽ âm thầm không tính điểm gì."""
    for lech in ({}, {"academic_year_val": "2005-2006"}, {"semester": "HK1"}, {"semester": None}):
        assert _tags(**lech) <= rr.MOI_TAG


# ── Câu chữ cho người đóng góp (Đợt 13) ───────────────────────────────────────
# Trang "Đóng góp của tôi" in thẳng từ `_TRA_NGUOI_DONG_GOP`. Nhóm test này là lưới chặn cho hai
# kiểu hỏng KHÔNG có gì báo lỗi: thêm nhãn mà quên viết câu, và `anh_huong` lệch khỏi điểm thật.


def test_moi_tag_deu_co_cau_chu_cho_nguoi_dong_gop():
    """Thiếu một câu là người đóng góp đọc được mã máy. Vòng dựng bảng đã ném lúc import, test này
    chốt lại để lỗi hiện ra ở đây chứ không ở giữa một lượt duyệt."""
    for ma in rr.MOI_TAG:
        muc = rr._TRA_NGUOI_DONG_GOP[ma]
        assert muc["nhan"] and muc["nhan"] != ma, ma


def test_anh_huong_suy_dung_tu_catalog():
    """🚨 `trung_trong_24h` có điểm 0,0 nhưng KHÔNG phải 'khong' — nó xoá trắng trục nặng nhất."""
    assert rr._TRA_NGUOI_DONG_GOP["trung_ngoai_24h"]["anh_huong"] == "chan"
    assert rr._TRA_NGUOI_DONG_GOP["trung_trong_24h"]["anh_huong"] == "giam"
    assert rr._TRA_NGUOI_DONG_GOP["moi"]["anh_huong"] == "tang"
    assert rr._TRA_NGUOI_DONG_GOP["ro_rang"]["anh_huong"] == "tang"
    assert rr._TRA_NGUOI_DONG_GOP["de_cu"]["anh_huong"] == "giam"
    assert rr._TRA_NGUOI_DONG_GOP["thieu_truong_bat_buoc"]["anh_huong"] == "giam"
    assert rr._TRA_NGUOI_DONG_GOP["da_doi_goi_y_ai"]["anh_huong"] == "khong"
    assert rr._TRA_NGUOI_DONG_GOP["ocr_gan_nhu_khong_sua"]["anh_huong"] == "tang"
    assert rr._TRA_NGUOI_DONG_GOP["ocr_sua_it"]["anh_huong"] == "giam"
    assert rr._TRA_NGUOI_DONG_GOP["ocr_sua_nhieu"]["anh_huong"] == "giam"


def test_contributor_wording_never_mentions_ocr():
    """Người đóng góp không biết bước OCR là gì, và thứ họ chỉnh được là tấm ảnh — nên câu chữ cho họ
    nói "nội dung nạp vào AI", không nói "OCR" (quyết định người dùng 15/09/2026)."""
    for ma, muc in rr._TRA_NGUOI_DONG_GOP.items():
        assert "OCR" not in f"{muc['nhan']} {muc['mo_ta'] or ''}".upper(), ma


def test_moi_tag_chan_deu_mang_anh_huong_chan():
    """Năm nhãn chặn nằm ở HAI trục khác nhau (`trung_ngoai_24h` ở trục độ mới). Suy theo trục là
    sót đúng cái nhãn hay gặp nhất."""
    for ma in rr.TAGS_CHAN:
        assert rr._TRA_NGUOI_DONG_GOP[ma]["anh_huong"] == "chan", ma


def test_nhan_cho_nguoi_dong_gop_giu_thu_tu_catalog():
    """Sổ thưởng lưu tag đã `sorted()` theo mã — in theo thứ tự đó là trộn lẫn bốn trục."""
    ra = rr.nhan_cho_nguoi_dong_gop(sorted(["ngoai_pham_vi_thuong", "moi", "sai_dinh_dang"]))
    assert [m["key"] for m in ra] == ["moi", "sai_dinh_dang", "ngoai_pham_vi_thuong"]


def test_nhan_la_van_hien_nguyen_ma():
    """Nhãn từ một phiên bản catalog cũ ĐÃ ĐI CÙNG TIỀN. Nuốt im lặng là nó biến mất khỏi lời giải
    thích mà không ai biết."""
    ra = rr.nhan_cho_nguoi_dong_gop(["moi", "tag_khong_con_ton_tai"])
    assert [m["key"] for m in ra] == ["moi", "tag_khong_con_ton_tai"]
    assert ra[1]["nhan"] == "tag_khong_con_ton_tai"
    assert ra[1]["mo_ta"] is None


def test_nhan_cho_nguoi_dong_gop_tra_ban_sao():
    """Nơi gọi ghép thêm khoá vào payload không được sửa bảng dùng chung của cả tiến trình."""
    rr.nhan_cho_nguoi_dong_gop(["moi"])[0]["nhan"] = "xxx"
    assert rr._TRA_NGUOI_DONG_GOP["moi"]["nhan"] == "Đề mới"


# ── Đợt 19: giáo trình, slides, notes/code, link ──────────────────────────────
# Thang đề thi ở trên không đổi một dòng; nhóm dưới đây khoá thang của các loại mới và bộ bảng dùng chung.

NEW_TYPES = ("book", "slides", "note", "link")
MATERIAL_TYPES = ("book", "slides")
PERSONAL_TYPES = ("note", "link")


def _tokens(doc_type, tags):
    diem, breakdown = rr.score_tags(doc_type, tags)
    return rr.suggested_tokens(doc_type, diem), breakdown


@pytest.mark.parametrize("doc_type", MATERIAL_TYPES)
def test_material_clear_new_part_gets_the_type_cap(doc_type):
    """Một phần giáo trình/slides chưa có trong kho, rõ, đủ trang ⇒ trọn trần của loại, không phải trần
    đề thi."""
    tokens, _ = _tokens(doc_type, {"chua_co_trong_kho", "ban_ro_du_trang"})
    assert tokens == rr.BOOK_SLIDES_MAX_TOKENS == rr.max_tokens(doc_type)
    assert tokens < rr.MAX_TOKENS


@pytest.mark.parametrize("quality, expected", [
    ("ban_ro_du_trang", 20_000),
    ("ban_doc_duoc_nhung_kem", 15_000),
    ("ban_cat_cup_thieu_trang", 10_000),
])
def test_material_quality_levels(quality, expected):
    tokens, _ = _tokens("book", {"chua_co_trong_kho", quality})
    assert tokens == expected


@pytest.mark.parametrize("quality, expected", [
    ("ban_ro_du_trang", 10_000),
    ("ban_doc_duoc_nhung_kem", 7_000),
    ("ban_cat_cup_thieu_trang", 5_000),
])
def test_material_split_tag_scales_the_whole_score(quality, expected):
    """"Chia nhỏ bất thường" nhân CẢ điểm, không chỉ trục chất lượng — nhân một trục thì bản rõ nhưng bị
    cắt vụn vẫn còn ba phần tư mức, đủ để việc cắt nhỏ vẫn có lời."""
    tokens, breakdown = _tokens("slides", {"chua_co_trong_kho", quality, "chia_nho_bat_thuong"})
    assert tokens == expected
    assert breakdown[rr.AXIS_REDUCTION] == {"he_so": rr.BOOK_SLIDES_SPLIT_FACTOR}


def test_material_needs_quality_before_suggesting():
    """Máy không nhìn được bản tài liệu ⇒ panel vừa mở chưa có mức đề xuất, và nêu đích danh trục thiếu."""
    diem, breakdown = rr.score_tags("book", {"chua_co_trong_kho"})
    assert diem is None
    assert rr.suggested_tokens("book", diem) is None
    assert breakdown["thieu"] == [rr.TRUC_CHAT_LUONG]


def test_material_weights_sum_to_one():
    assert rr.BOOK_SLIDES_W_DO_MOI + rr.BOOK_SLIDES_W_CHAT_LUONG == pytest.approx(1.0)


@pytest.mark.parametrize("doc_type", NEW_TYPES)
def test_already_in_library_blocks_every_new_type(doc_type):
    """Bản đăng sau trong cụm ⇒ 0, kể cả khi admin chọn mức cao nhất của mọi trục."""
    best = {"ban_ro_du_trang"} if doc_type in MATERIAL_TYPES else {"gia_tri_cao"}
    diem, breakdown = rr.score_tags(doc_type, {"da_co_trong_kho"} | best)
    assert diem == 0.0
    assert rr.suggested_tokens(doc_type, diem) == 0
    assert breakdown["chan"] == ["da_co_trong_kho"]
    assert "da_co_trong_kho" in rr.blocking_tags(doc_type)


def test_freshness_has_no_24h_window_outside_exams():
    """Quyết định 17/09/2026: loại mới không có cửa sổ 24h. Đầu cụm đăng trước một phút cũng là "đã có
    trong kho" — còn đề thi thì vẫn đo cửa sổ như cũ."""
    head = uuid.uuid4()
    moments = (_MOC - timedelta(minutes=1), _MOC - timedelta(days=30), None)
    for doc_type in NEW_TYPES:
        assert rr.freshness_tag(doc_type, None, None, _MOC) == "chua_co_trong_kho"
        for head_at in moments:
            assert rr.freshness_tag(doc_type, head, head_at, _MOC) == "da_co_trong_kho"
    assert rr.freshness_tag("exam", head, _MOC - timedelta(minutes=1), _MOC) == "trung_trong_24h"
    assert rr.freshness_tag("other", head, _MOC, _MOC) is None


def test_suggested_tags_for_new_types_are_only_freshness():
    """Không tín hiệu nào của hệ thống nhìn được chất lượng hay mức hữu ích — máy chỉ tick độ mới."""
    assert rr.suggested_tags("link", dau_cum_id=None, dau_cum_uploaded_at=None, uploaded_at=_MOC) == {
        "chua_co_trong_kho"
    }
    assert rr.suggested_tags("other", dau_cum_id=None, dau_cum_uploaded_at=None, uploaded_at=_MOC) == set()


@pytest.mark.parametrize("doc_type", PERSONAL_TYPES)
@pytest.mark.parametrize("value, expected", [
    ("gia_tri_cao", 10_000),
    ("gia_tri_vua", 5_000),
    ("gia_tri_thap", 2_000),
])
def test_personal_value_levels(doc_type, value, expected):
    tokens, breakdown = _tokens(doc_type, {"chua_co_trong_kho", value})
    assert tokens == expected
    # Độ mới trọng số 0: nó chỉ còn để chặn bản đã có trong kho, không cộng điểm.
    assert breakdown[rr.TRUC_DO_MOI]["gop"] == 0.0


@pytest.mark.parametrize("doc_type", PERSONAL_TYPES)
def test_personal_needs_a_value_level(doc_type):
    diem, breakdown = rr.score_tags(doc_type, {"chua_co_trong_kho"})
    assert diem is None
    assert breakdown["thieu"] == [rr.AXIS_VALUE]


def test_link_unreachable_blocks_and_notes_do_not_offer_it():
    diem, breakdown = rr.score_tags("link", {"chua_co_trong_kho", "gia_tri_cao", "link_khong_mo_duoc"})
    assert diem == 0.0
    assert breakdown["chan"] == ["link_khong_mo_duoc"]
    assert "link_khong_mo_duoc" not in rr.valid_tags("note")
    assert "link_khong_mo_duoc" not in rr.blocking_tags("note")


def test_valid_tags_are_per_doc_type():
    """Nhãn đề thi không hợp lệ trên giáo trình và ngược lại — `_kiem_tags` trả 400 theo đúng tập này."""
    assert "ro_rang" in rr.valid_tags("exam") and "ro_rang" not in rr.valid_tags("book")
    assert "ban_ro_du_trang" in rr.valid_tags("slides") and "ban_ro_du_trang" not in rr.valid_tags("exam")
    assert "gia_tri_cao" in rr.valid_tags("note") and "gia_tri_cao" not in rr.valid_tags("book")
    assert rr.valid_tags("book") == rr.valid_tags("slides")
    assert rr.valid_tags("exam") == rr.MOI_TAG
    # Nhãn dùng chung hợp lệ ở mọi loại có nó.
    for doc_type in ("exam", *NEW_TYPES):
        assert "ngoai_pham_vi_thuong" in rr.valid_tags(doc_type)
    assert rr.valid_tags("other") == frozenset()


def test_max_tokens_per_doc_type():
    assert rr.max_tokens("exam") == rr.MAX_TOKENS
    assert rr.max_tokens("book") == rr.max_tokens("slides") == rr.BOOK_SLIDES_MAX_TOKENS == 20_000
    assert rr.max_tokens("note") == rr.max_tokens("link") == rr.NOTE_LINK_MAX_TOKENS == 10_000
    # Loại chưa có thang giữ trần cũ, và không có mức đề xuất nào.
    assert rr.max_tokens("other") == rr.MAX_TOKENS
    assert rr.score_tags("other", {"ngoai_pham_vi_thuong"}) == (None, {})
    assert rr.suggested_tokens("other", 1.0) is None


def test_exam_goes_through_the_unchanged_exam_scale():
    """Bộ điều phối theo loại không được đổi một con số nào của đề thi."""
    assert rr.score_tags("exam", FULL_MARKS) == rr.tinh_diem(FULL_MARKS)
    assert rr.suggested_tokens("exam", 1.0) == rr.quy_ra_token(1.0) == rr.MAX_TOKENS
    assert rr.freshness_tags("exam") == frozenset(rr.TAGS_DO_MOI)


def _catalog_tags(catalog):
    for truc in catalog:
        for muc in (*truc["tags"], *truc["bo_nghia"], *truc["ghi_chu"]):
            yield truc, muc


def test_every_catalog_tag_has_contributor_wording():
    for doc_type, catalog in rr.CATALOG_BY_DOC_TYPE.items():
        for _truc, muc in _catalog_tags(catalog):
            entry = rr._TRA_NGUOI_DONG_GOP[muc["key"]]
            assert entry["nhan"] and entry["nhan"] != muc["key"], (doc_type, muc["key"])


def test_shared_tags_are_one_definition():
    """🚨 Sổ thưởng chỉ lưu mã. Một mã mang hai định nghĩa ở hai catalog thì trang người đóng góp dịch
    đúng một trong hai — và không ai biết là cái nào. Vòng dựng bảng đã chặn lúc import; test này khoá
    cả hai tính chất: cùng đối tượng, và một mã chặn thì chặn ở mọi loại có nó."""
    seen: dict = {}
    for doc_type, catalog in rr.CATALOG_BY_DOC_TYPE.items():
        for _truc, muc in _catalog_tags(catalog):
            if muc["key"] in seen:
                assert seen[muc["key"]] is muc, muc["key"]
            seen[muc["key"]] = muc
            if muc["key"] in rr.ALL_BLOCKING_TAGS:
                assert muc["key"] in rr.blocking_tags(doc_type), (doc_type, muc["key"])
    exam_blocking_axis = next(t for t in rr.TAG_CATALOG if t["key"] == rr.TRUC_CHAN)
    assert any(muc is rr.TAG_OUT_OF_REWARD_SCOPE for muc in exam_blocking_axis["tags"])


def test_registry_rejects_two_definitions_for_one_code(monkeypatch):
    monkeypatch.setattr(rr, "_TRA_NGUOI_DONG_GOP", dict(rr._TRA_NGUOI_DONG_GOP))
    monkeypatch.setattr(rr, "_DEFINITION_BY_KEY", dict(rr._DEFINITION_BY_KEY))
    monkeypatch.setattr(rr, "_THU_TU_TAG", list(rr._THU_TU_TAG))
    copy = dict(rr.TAG_NOT_STUDY_MATERIAL)
    with pytest.raises(RuntimeError, match="hai định nghĩa"):
        rr._index_catalog([rr._blocking_axis(copy)], generic=True)


def test_new_contributor_wording_mentions_no_ai_or_numbers():
    """Người đóng góp không biết OCR/chatbot là gì, và trang hướng dẫn cố ý không in con số nào (quyết
    định 17/09/2026) — câu chữ của nhãn mới cũng vậy."""
    exam_keys = {muc["key"] for _truc, muc in _catalog_tags(rr.TAG_CATALOG)}
    new_keys = {
        muc["key"]
        for doc_type in NEW_TYPES
        for _truc, muc in _catalog_tags(rr.CATALOG_BY_DOC_TYPE[doc_type])
    } - exam_keys
    assert new_keys
    for key in new_keys:
        entry = rr._TRA_NGUOI_DONG_GOP[key]
        text = f"{entry['nhan']} {entry['mo_ta'] or ''}"
        # "AI" phân biệt hoa/thường: "ai" viết thường là một từ tiếng Việt.
        assert not re.search(r"AI", text), key
        assert not re.search(r"ocr|chatbot|gemini", text, re.IGNORECASE), key
        assert not any(ch.isdigit() for ch in text), key


def test_contributor_labels_follow_the_doc_type_catalog_order():
    """`ngoai_pham_vi_thuong` đứng hàng chặn của đề thi, tức TRƯỚC mọi mã mới trong thứ tự gộp. Xếp một
    giáo trình theo thứ tự đó là nhãn chặn nhảy lên trước trục độ mới."""
    tags = sorted(["ngoai_pham_vi_thuong", "chia_nho_bat_thuong", "ban_ro_du_trang", "chua_co_trong_kho"])
    assert [m["key"] for m in rr.nhan_cho_nguoi_dong_gop(tags, "book")] == [
        "chua_co_trong_kho", "ban_ro_du_trang", "chia_nho_bat_thuong", "ngoai_pham_vi_thuong",
    ]
    link = rr.nhan_cho_nguoi_dong_gop(sorted(["link_khong_mo_duoc", "da_co_trong_kho"]), "link")
    assert [m["key"] for m in link] == ["da_co_trong_kho", "link_khong_mo_duoc"]
    assert link[0]["anh_huong"] == "chan"
    # Mặc định vẫn là thứ tự đề thi — mọi lời gọi cũ không đổi.
    assert rr.nhan_cho_nguoi_dong_gop(["ngoai_pham_vi_thuong", "moi"]) == rr.nhan_cho_nguoi_dong_gop(
        ["ngoai_pham_vi_thuong", "moi"], "exam"
    )
