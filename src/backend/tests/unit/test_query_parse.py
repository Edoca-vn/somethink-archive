"""
Lưới hồi quy cho parser câu hỏi (GĐ1b) — chuyển từ `scripts/check_query_parse.py`.

Parser là thứ dễ vỡ nhất của 1b: khớp nhầm tên môn = lọc sạch kết quả một cách IM LẶNG, không
lỗi, không log. Chạy trên danh mục môn THẬT (215 môn do migration dựng lên trong DB test), nên
một migration thêm môn mới mà làm hỏng parser sẽ lộ ra ở đây — trước khi deploy.

Khác bản script cũ ở một điểm: mỗi ca là một test riêng nhờ `parametrize`, nên khi hỏng thì thấy
ngay ca nào chứ không phải đọc một bảng tổng kết.
"""

import pytest

from app import query_parse
from app.query_parse import parse_query

# (câu hỏi, kỳ vọng). Khóa vắng mặt trong kỳ vọng ⇒ phải là None. 'semantic' mặc định False.
#   course = khoá gộp COALESCE(sync_group, id); semantic = còn phần dư ngữ nghĩa hay không.
CASES: list[tuple[str, dict]] = [
    # ── Hai ca GĐ1a trả SAI — 1b phải tách đúng bộ lọc ──────────────────────────────────────────
    ("đề thi giữa kỳ Giải tích 1",              {"course": "g-gt1", "exam_type": "Giữa kỳ"}),
    ("phương trình vi phân",                    {"course": "g-ptvp"}),

    # ── Hồi quy GĐ1a: câu hỏi NỘI DUNG phải KHÔNG tách được bộ lọc nào ──────────────────────────
    ("tính định thức của ma trận cấp 3",        {"semantic": True}),
    ("cho X ~ B(3; 0.5), tính kỳ vọng và phương sai", {"semantic": True}),
    (r"$\int_0^1 x^2\,dx$",                     {"semantic": True}),
    ("không gian hạch Nul(A)",                  {"semantic": True}),
    ("Dùng phương pháp khử Gauss để giải hệ phương trình", {"semantic": True}),
    ("khoảng tin cậy cho trung bình của tổng thể", {"semantic": True}),

    # ── Chốt chặn dương tính giả (môn tên ngắn / "để" ≠ "đề") ───────────────────────────────────
    ("tính tổ hợp chập k của n",                {"semantic": True}),   # KHÔNG được khớp môn 'Tổ hợp'
    ("để tính đạo hàm của hàm số",              {"semantic": True}),   # 'để'→'de' không phải mã đề

    # ── Tách đủ 5 trường ────────────────────────────────────────────────────────────────────────
    ("đề cuối kỳ Xác suất thống kê 2023-2024",  {"course": "g-xstk", "exam_type": "Cuối kỳ",
                                                 "year": "2023-2024"}),
    ("đề 2 đại số tuyến tính học kỳ II",        {"course": "g-dstt", "sem": "II", "code": "2"}),
    ("mã đề 3 xác suất thống kê",               {"course": "g-xstk", "code": "3"}),
    ("đề thi Giải tích 1 học kỳ hè",            {"course": "g-gt1", "sem": "HE"}),
    ("đề giữa kỳ Giải tích 1 năm 2025-2026",    {"course": "g-gt1", "exam_type": "Giữa kỳ",
                                                 "year": "2025-2026"}),
    ("đề cuối kỳ giải tích 1 2023 - 2024",      {"course": "g-gt1", "exam_type": "Cuối kỳ",
                                                 "year": "2023-2024"}),
    ("đề thi năm 2023",                         {"year": "2023%"}),
    ("đề thi cuối kỳ",                          {"exam_type": "Cuối kỳ"}),   # không có môn

    # ── Mã môn thắng tuyệt đối ──────────────────────────────────────────────────────────────────
    ("MAT1101 giữa kỳ",                         {"course": "g-xstk", "exam_type": "Giữa kỳ"}),
    ("đề thi MAT1044",                          {"course": "g-dstt"}),

    # ── Biến thể chính tả / thiếu dấu phải cho CÙNG kết quả ─────────────────────────────────────
    ("de thi giua ki giai tich 1",              {"course": "g-gt1", "exam_type": "Giữa kỳ"}),
    ("Đề thi giữa kì Giải tích 1",              {"course": "g-gt1", "exam_type": "Giữa kỳ"}),
    ("ĐỀ THI CUỐI KỲ ĐẠI SỐ TUYẾN TÍNH",        {"course": "g-dstt", "exam_type": "Cuối kỳ"}),

    # ── Ý định tài liệu qua từ khoá, không qua loại đề ──────────────────────────────────────────
    ("giáo trình đại số tuyến tính",            {"course": "g-dstt"}),
    ("điều khiển tối ưu",                       {"course": "g-dktoiuu"}),
    ("tài liệu Giải tích 2",                    {"course": "g-gt2"}),

    # ── Câu vừa có bộ lọc vừa có nội dung → phải giữ CẢ HAI ─────────────────────────────────────
    ("đề cuối kỳ đại số tuyến tính có bài tính định thức",
     {"course": "g-dstt", "exam_type": "Cuối kỳ", "semantic": True}),

    # ── Rỗng ────────────────────────────────────────────────────────────────────────────────────
    ("   ",                                     {}),
]

_FIELDS = [
    ("course", lambda p: p.course_key),
    ("exam_type", lambda p: p.exam_type),
    ("year", lambda p: p.year_pattern),
    ("sem", lambda p: p.semester_key),
    ("code", lambda p: p.exam_code),
]


@pytest.fixture
async def catalog(conn, monkeypatch):
    """Danh mục môn thật, nạp bằng chính `load_catalog` app dùng lúc chạy (bỏ cache tiến trình)."""
    monkeypatch.setattr(query_parse, "_CATALOG", None)
    return await query_parse.load_catalog(conn)


@pytest.mark.parametrize("q,exp", CASES, ids=[c[0].strip() or "(rỗng)" for c in CASES])
async def test_tach_bo_loc(q, exp, catalog):
    p = parse_query(q, catalog)

    got = {name: get(p) for name, get in _FIELDS}
    want = {name: exp.get(name) for name, _ in _FIELDS}
    assert got == want

    # `semantic` là chuỗi phần dư nên chỉ so CÓ/KHÔNG, không so nội dung.
    assert (p.semantic is not None) == bool(exp.get("semantic")), f"phần dư: {p.semantic!r}"


async def test_catalog_bo_mon_khoa_an(catalog):
    """Môn 'Ngoài danh mục' (khoa ẩn, migration 089) không có chunk: khớp câu hỏi vào nó là lọc sạch kết
    quả mà không báo lỗi, nên parser không được biết tới nó."""
    assert "khac" not in catalog.by_code
    assert all(e.key != "ngoai-danh-muc" for e in catalog.by_len)
    assert parse_query("đề ngoài danh mục", catalog).course_key is None


# ── Môn sinh đôi: cùng tên, khác khoá gộp, ở các khoa khác nhau ──────────────────────────────────────

_SINH_DOI_ROWS = [
    {"code": "PHY3638", "name": "Học máy", "key": "phy3638", "faculties": ["vat-ly"]},
    {"code": "MAT3533", "name": "Học máy", "key": "mat3533", "faculties": ["toan-co-tin"]},
    # Hai mã cùng một khoá (bí danh) — không phải sinh đôi.
    {"code": "MAT1041", "name": "Giải tích 1", "key": "g-gt1", "faculties": ["toan-co-tin"]},
    {"code": "MAT2302", "name": "Giải tích 1", "key": "g-gt1", "faculties": ["vat-ly"]},
]


def test_sinh_doi_phu_moi_khoa_theo_thu_tu_co_dinh():
    for rows in (_SINH_DOI_ROWS, list(reversed(_SINH_DOI_ROWS))):
        p = parse_query("đề thi Học máy", query_parse.build_catalog(rows))
        assert p.course_keys == ("mat3533", "phy3638")
        assert (p.course_key, p.course_code) == ("mat3533", "MAT3533")
        assert p.khoa_uu_tien is False


def test_ma_mon_va_bi_danh_chi_mot_khoa():
    cat = query_parse.build_catalog(_SINH_DOI_ROWS)
    assert parse_query("đề thi PHY3638", cat).course_keys == ("phy3638",)
    assert parse_query("đề thi Giải tích 1", cat).course_keys == ("g-gt1",)
    assert parse_query("tính định thức của ma trận", cat).course_keys == ()


def test_giai_slots_cung_bo_khoa():
    cat = query_parse.build_catalog(_SINH_DOI_ROWS)
    assert query_parse.giai_slots({"course": "Học máy"}, cat).course_keys == ("mat3533", "phy3638")


def test_uu_tien_khoa_nguoi_hoi():
    cat = query_parse.build_catalog(_SINH_DOI_ROWS)
    p = parse_query("đề thi Học máy", cat)

    ly = query_parse.uu_tien_khoa(p, cat, "vat-ly")
    assert ly.course_keys == ("phy3638", "mat3533")
    assert (ly.course_key, ly.course_code, ly.khoa_uu_tien) == ("phy3638", "PHY3638", True)

    toan = query_parse.uu_tien_khoa(p, cat, "toan-co-tin")
    assert toan.course_keys == ("mat3533", "phy3638") and toan.khoa_uu_tien

    # Không có khoa, hoặc khoa không học khoá nào ⇒ giữ nguyên, phạm vi tìm không hẹp lại.
    assert query_parse.uu_tien_khoa(p, cat, None) is p
    assert query_parse.uu_tien_khoa(p, cat, "hoa-hoc") is p
    # Môn không sinh đôi ⇒ giữ nguyên.
    gt1 = parse_query("đề thi Giải tích 1", cat)
    assert query_parse.uu_tien_khoa(gt1, cat, "vat-ly") is gt1


async def test_sinh_doi_tren_danh_muc_that(catalog):
    """'Hóa học hữu cơ': CHE1081 (Môi trường, Sinh học) và CHE1129 (Hóa học). Đo 16/10/2026 trên dev:
    tài liệu chỉ nằm ở CHE1081, nên chọn bừa một khoá là có thể trả 'kho chưa có'."""
    p = parse_query("đề thi Hóa học hữu cơ", catalog)
    assert p.course_keys == ("che1081", "che1129")
    assert query_parse.uu_tien_khoa(p, catalog, "sinh-hoc").course_keys[0] == "che1081"
    assert query_parse.uu_tien_khoa(p, catalog, "hoa-hoc").course_keys[0] == "che1129"


def test_xep_khoa_truoc_chi_doi_thu_tu():
    from app.routes.chat import _xep_khoa_truoc

    sources = [{"id": "a"}, {"id": "b"}, {"id": "c"}, {"id": "d"}]
    rows = [{"id": "a", "course_key": "phy3638"}, {"id": "b", "course_key": "mat3533"},
            {"id": "c", "course_key": "phy3638"}, {"id": "d", "course_key": "mat3533"}]
    assert [s["id"] for s in _xep_khoa_truoc(sources, rows, "mat3533")] == ["b", "d", "a", "c"]
    assert [s["id"] for s in _xep_khoa_truoc(sources, rows, "phy3638")] == ["a", "c", "b", "d"]
