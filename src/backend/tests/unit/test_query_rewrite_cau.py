"""
Câu ĐEM ĐI TRUY HỒI do server dựng (`app/query_rewrite._dung_cau_tim`).

Vì sao đáng có file riêng: tới 13/08/2026 câu này do MODEL viết (`standalone_query`). Cổng xuất xứ
đã chặn được ô lọc bịa xuống SQL, nhưng câu văn thì vẫn mang nguyên metadata bịa đi ba nơi khác —
embed, lời nhắc sinh, và dòng hiển thị. Đo cùng một câu hỏi trên local và prod: cổng loại đủ 5/5 ô ở
cả hai, `filters` RỖNG ở cả hai, 10 nguồn như nhau — mà prod chỉ dẫn 1 nguồn còn local dẫn 5, vì
model prod đọc thấy bộ lọc bịa còn sót trong câu rồi tự lọc lần thứ hai trong đầu nó.

Ba nhóm ca dưới đây khoá đúng chỗ đó:
  · metadata model bịa KHÔNG được có mặt trong câu, dù model có điền ô đến mấy;
  · phần `semantic` vẫn phải ghép được, GIỮ NGUYÊN DẤU tiếng Việt;
  · đầu vào rác không được làm hỏng một lượt hỏi.

Hàm này thuần tuý (chỉ cần `Catalog`), nên bộ này miễn phí và chạy được mỗi commit — khác
`evals/rewrite_cases.py` vốn gọi Gemini thật.
"""

import pytest

from app.query_parse import build_catalog
from app.query_rewrite import _dung_cau_tim


@pytest.fixture
async def catalog(conn):
    """Danh mục môn thật, dựng từ `courses` như đúng cách app làm lúc chạy."""
    rows = await conn.fetch("SELECT code, name, COALESCE(sync_group, id) AS key FROM courses")
    return build_catalog(rows)


# ── Metadata bịa không được lọt vào câu ──────────────────────────────────────────────────────────


async def test_bo_sach_nam_o_model_bia_ra(catalog):
    """🚨 Ca hồi quy CHÍNH — chép nguyên lượt 2 của hội thoại `cc55ee18` (13/08/2026).

    Người dùng chỉ gõ một câu về nội dung. Model điền đủ 5 ô, trong đó `exam_code="2"` thu hẹp tới
    đúng MỘT mã đề của MỘT đề thi. Cổng xuất xứ loại cả 5 (không ô nào có trong câu gõ, `prev_filters`
    rỗng vì lượt trước `skipped`), nhưng bản cũ vẫn embed và vẫn đưa vào lời nhắc câu
    "…trong đề Giải tích 2 giữa kỳ năm học 2023-2024 học kỳ I mã đề 2".
    """
    query = "cho tôi những bài tính giới hạn của hàm nhiều biến"
    slots = {
        "course": "Giải tích 2",
        "exam_type": "Giữa kỳ",
        "academic_year": "2023-2024",
        "semester": "I",
        "exam_code": "2",
        "semantic": "tính giới hạn của hàm nhiều biến",
    }

    cau = _dung_cau_tim(query, slots, catalog)

    assert cau == query, "câu gõ đã chứa đủ nội dung ⇒ không ghép gì thêm"
    for rac in ("2023-2024", "Giữa kỳ", "học kỳ", "mã đề", "Giải tích 2"):
        assert rac not in cau, f"{rac!r} là metadata model bịa, không được đi embed"


async def test_o_loc_that_cung_khong_vao_cau(catalog):
    """Ô lọc ĐÚNG cũng không được nhét vào câu — chúng thuộc về `filters`, không thuộc về text.

    Đây là chỗ dễ nghĩ ngược nhất: "ô này có xuất xứ thật thì cho vào câu cũng chẳng sao". Có sao:
    câu là thứ đi embed, và một câu nhồi metadata kéo vector về đúng vài tài liệu khớp mặt chữ thay
    vì khớp NỘI DUNG — trong khi việc lọc theo mặt chữ đã có SQL làm, chính xác hơn hẳn.
    """
    cau = _dung_cau_tim(
        "còn năm ngoái thì sao?",
        {"course": "Giải tích 3", "exam_type": "Giữa kỳ", "academic_year": "2022-2023"},
        catalog,
    )

    assert cau == "còn năm ngoái thì sao?"


# ── Ghép `semantic` — nhánh cứu các câu trỏ ngược ────────────────────────────────────────────────


async def test_ghep_semantic_khi_cau_go_tu_no_vo_nghia(catalog):
    """Ca `y-dau-tien` của `evals/rewrite_cases.py`, lý do nhánh ghép phải tồn tại.

    "giải thích rõ ý đầu tiên của bạn hơn xem nào?" đem đi embed thì khớp với đúng con số không —
    đó là gotcha #23 (embed một cụm chỉ trỏ). `semantic` là toàn bộ thứ cứu được lượt này.
    """
    cau = _dung_cau_tim(
        "giải thích rõ ý đầu tiên của bạn hơn xem nào?",
        {"semantic": "phát biểu công thức Green ở câu 1c"},
        catalog,
    )

    assert "công thức Green ở câu 1c" in cau
    assert cau.startswith("giải thích rõ ý đầu tiên")


async def test_ghep_xong_van_con_nguyen_dau_tieng_viet(catalog):
    """🚨 Canh đúng cái bẫy khiến bản vá này dễ bị "đơn giản hoá" thành hỏng.

    `ParsedQuery.semantic` trông như thứ nên dùng ở đây, nhưng nó được dựng bằng `" ".join(rest)`
    trên chuỗi ĐÃ qua `norm_q()` — bỏ dấu, thường hoá, gộp y↔i, bỏ stopword. Ghép nó vào là embed
    một túi token không dấu (chất lượng vector tụt) và hiện lên giao diện thì trông như lỗi font.
    Test này đỏ ngay khi ai đó đổi sang `parsed.semantic`; không có nó thì mọi test khác vẫn xanh.
    """
    cau = _dung_cau_tim("cái đó là gì", {"semantic": "định lý Stokes và mặt định hướng"}, catalog)

    assert "định lý Stokes và mặt định hướng" in cau
    assert "dinh li stokes" not in cau


async def test_khong_ghep_lai_noi_dung_da_co_san(catalog):
    """So bằng `norm_q` nên khác dấu/hoa thường vẫn tính là đã có — tránh câu lặp hai lần một ý."""
    cau = _dung_cau_tim("Phát Biểu Công Thức Green", {"semantic": "phát biểu công thức green"},
                        catalog)

    assert cau == "Phát Biểu Công Thức Green"


# ── Đầu vào rác: bước phụ không được giết một lượt hỏi ───────────────────────────────────────────


@pytest.mark.parametrize("slots", [
    {},                        # model bỏ trống hết
    {"semantic": ""},          # chuỗi rỗng
    {"semantic": "   "},       # toàn khoảng trắng
    {"semantic": None},        # null tường minh
    {"course": "Giải tích 2"},  # có ô lọc, không có semantic
    None,                      # không phải dict
    "rác",                     # càng không phải dict
])
async def test_semantic_thieu_hoac_rac_thi_tra_lai_cau_go(catalog, slots):
    assert _dung_cau_tim("đề cuối kỳ Giải tích 1", slots, catalog) == "đề cuối kỳ Giải tích 1"


async def test_semantic_qua_dai_thi_bo_ghep_chu_khong_no(catalog):
    """`_lam_sach_cau` trả None khi vượt `MAX_QUERY_CHARS` ⇒ phải lùi về câu gõ, không trả None."""
    cau = _dung_cau_tim("hỏi gì đó", {"semantic": "x" * 5000}, catalog)

    assert cau == "hỏi gì đó"


async def test_boc_marker_cite_model_tu_bia_trong_semantic(catalog):
    """Marker `[^n]` lọt vào câu embed là rác thuần tuý — số của lượt cũ, vô nghĩa với kho."""
    cau = _dung_cau_tim("cái đó là gì", {"semantic": "công thức Green [^2] và ứng dụng"}, catalog)

    assert "[^2]" not in cau
    assert "công thức Green" in cau
