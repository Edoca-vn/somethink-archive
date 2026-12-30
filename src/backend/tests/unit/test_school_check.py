"""
Module school_check.py: tín hiệu "đề có header nhận diện được trường không" (chỉ 'exam').

Phần thuần (_containment/_extract_header_text) không cần DB. Phần classify_school/record_school_check
cần seed documents + document_content thật (giống test_dedup.py) vì query tự join document_ocr — không
mock được mà vẫn kiểm đúng SQL.
"""

import json
import uuid

import pytest

from app.school_check import (
    FALLBACK_BLOCK_COUNT,
    HUS_ANCHORS,
    MATCH_THRESHOLD,
    MIN_MATCH_RUN,
    _containment,
    _extract_header_text,
    _fallback_header_text,
    classify_school,
    record_school_check,
)
from app.dedup import normalize_for_match

_HUS_HEADER_TEXT = "ĐẠI HỌC QUỐC GIA HÀ NỘI\nTRƯỜNG ĐẠI HỌC KHOA HỌC TỰ NHIÊN"
_HUS_HEADER_BLOCKS = [
    {"type": "header", "text": _HUS_HEADER_TEXT},
    {"type": "text", "text": "Câu 1. Tính đạo hàm của hàm số f(x) = x^2 tại x = 1."},
]
_NO_HEADER_BLOCKS = [
    {"type": "text", "text": "Câu 1. Tính đạo hàm của hàm số f(x) = x^2 tại x = 1."},
    {"type": "text", "text": "Câu 2. Tìm giới hạn của dãy số."},
]
_OTHER_SCHOOL_HEADER_BLOCKS = [
    {"type": "header", "text": "ĐẠI HỌC BÁCH KHOA HÀ NỘI\nĐỀ THI KẾT THÚC HỌC PHẦN"},
    {"type": "text", "text": "Câu 1. Tính đạo hàm của hàm số f(x) = x^2 tại x = 1."},
]


# ── _containment ──────────────────────────────────────────────────────────────


def test_containment_giong_het():
    assert _containment("khoa hoc tu nhien", "khoa hoc tu nhien") == 1.0


def test_containment_khac_hoan_toan():
    """SequenceMatcher không phải 0 tuyệt đối trên văn bản tiếng Việt bất kỳ (nhiều âm tiết ngắn trùng
    ngẫu nhiên) — cái cần đúng là vẫn nằm RÕ dưới MATCH_THRESHOLD, không phải bằng 0."""
    score = _containment("khoa hoc tu nhien", "mot noi dung hoan toan khong lien quan gi ca")
    assert score < MATCH_THRESHOLD - 0.2


def test_containment_ben_rong():
    assert _containment("khoa hoc tu nhien", "") == 0.0


def test_containment_chiu_loi_ocr_nhe():
    """2 ca lỗi OCR THẬT đã đo trên corpus (08/2026) — "NHIÊN"→"NIHÊN", "KHOA"→"KHOL" — containment
    ratio vẫn phải đạt MATCH_THRESHOLD (đây là lý do đổi từ substring cứng sang containment ratio, xem
    module docstring của school_check.py)."""
    ca_1 = normalize_for_match("TRƯỜNG ĐH KHOA HỌC TỰ NIHÊN")
    ca_2 = normalize_for_match("TRƯỜNG DII KHOL HỌC TỰ NHIÊN")
    for norm in (ca_1, ca_2):
        best = max(_containment(a, norm) for a in HUS_ANCHORS)
        assert best >= MATCH_THRESHOLD, f"{norm!r} chỉ đạt {best}"


# ── _extract_header_text ────────────────────────────────────────────────────


def test_extract_header_text_loc_dung_loai():
    """Chỉ lấy text của block header 'tự nhiên' (type='header' hoặc text_level∈{1,2}), bỏ qua block
    type='text' thường — đúng góp ý đã chốt lúc bàn luận: không quét toàn văn, tránh câu hỏi trong thân
    đề tự nhắc tên trường khác bị hiểu nhầm thành header."""
    out = _extract_header_text(_HUS_HEADER_BLOCKS)
    assert "ĐẠI HỌC QUỐC GIA" in out
    assert "đạo hàm" not in out


def test_extract_header_text_text_level():
    """text_level∈{1,2} cũng được coi là header 'tự nhiên', không chỉ type='header' — khớp
    is_natural_header() ở app/blocks.py."""
    blocks = [{"type": "text", "text_level": 1, "text": "TRƯỜNG ĐẠI HỌC KHOA HỌC TỰ NHIÊN"}]
    assert "KHOA HỌC TỰ NHIÊN" in _extract_header_text(blocks)


def test_extract_header_text_khong_co_header():
    assert _extract_header_text(_NO_HEADER_BLOCKS) == ""


# ── classify_school / record_school_check (cần DB) ──────────────────────────


@pytest.fixture
async def exam_course_id(conn):
    return await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )


async def _seed_doc(conn, course_id, blocks: list, doc_type: str = "exam", status: str = "done") -> uuid.UUID:
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name) "
        "VALUES ($1, $2, $3, $4, 'de.pdf')",
        doc_id, course_id, doc_type, status,
    )
    await conn.execute(
        "INSERT INTO document_content (document_id, blocks, page_count, markdown, model_version, source) "
        "VALUES ($1, $2::jsonb, 1, 'placeholder', 'test', 'test')",
        doc_id, json.dumps(blocks),
    )
    return doc_id


@pytest.fixture
async def cleanup_docs(conn):
    ids: list[uuid.UUID] = []
    try:
        yield ids
    finally:
        for doc_id in ids:
            await conn.execute("DELETE FROM document_ocr WHERE document_id = $1", doc_id)
            await conn.execute("DELETE FROM document_content WHERE document_id = $1", doc_id)
            await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


async def test_classify_school_hus(conn, exam_course_id, cleanup_docs):
    doc_id = await _seed_doc(conn, exam_course_id, _HUS_HEADER_BLOCKS)
    cleanup_docs.append(doc_id)

    result = await classify_school(conn, doc_id)
    assert result is not None
    label, score, snippet = result
    assert label == "hus"
    assert score >= MATCH_THRESHOLD
    assert "KHOA HỌC TỰ NHIÊN" in snippet


async def test_classify_school_truong_khac(conn, exam_course_id, cleanup_docs):
    doc_id = await _seed_doc(conn, exam_course_id, _OTHER_SCHOOL_HEADER_BLOCKS)
    cleanup_docs.append(doc_id)

    result = await classify_school(conn, doc_id)
    assert result is not None
    label, _score, snippet = result
    assert label == "other"
    assert "BÁCH KHOA" in snippet


async def test_classify_school_khong_co_header(conn, exam_course_id, cleanup_docs):
    """~27-39% đề HUS thật đo được không có block header nhận dạng được (ảnh chụp thiếu đầu trang) —
    PHẢI ra 'unclear', không phải None và không phải 'other' (xem Context trong plan kỹ thuật).

    Từ Đợt 7: không có block header thì cửa sổ DỰ PHÒNG đọc 2 block đầu, nên score/snippet KHÔNG còn
    None nữa — đã có văn bản để chấm. Nhãn vẫn phải là 'unclear' vì 2 block đó là thân đề thuần.
    Đường (None, None) nay chỉ còn cho tài liệu KHÔNG CÓ BLOCK NÀO — xem test riêng bên dưới."""
    doc_id = await _seed_doc(conn, exam_course_id, _NO_HEADER_BLOCKS)
    cleanup_docs.append(doc_id)

    label, score, snippet = await classify_school(conn, doc_id)
    assert label == "unclear"
    assert score is not None and score < MATCH_THRESHOLD
    assert snippet is not None and "đạo hàm" in snippet


async def test_classify_school_khac_doc_type_tra_none(conn, exam_course_id, cleanup_docs):
    """doc_type != 'exam' → chưa đủ điều kiện xét, trả None (KHÁC 'unclear' — 'unclear' nghĩa là ĐÃ
    xét mà không thấy header, None nghĩa là CHƯA xét)."""
    doc_id = await _seed_doc(conn, exam_course_id, _HUS_HEADER_BLOCKS, doc_type="book")
    cleanup_docs.append(doc_id)

    assert await classify_school(conn, doc_id) is None


async def test_classify_school_chua_ocr_xong_tra_none(conn, exam_course_id, cleanup_docs):
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name) "
        "VALUES ($1, $2, 'exam', 'pending', 'de.pdf')",
        doc_id, exam_course_id,
    )
    cleanup_docs.append(doc_id)

    assert await classify_school(conn, doc_id) is None


async def test_record_school_check_upsert_khi_chua_co_document_ocr_row(conn, exam_course_id, cleanup_docs):
    """document_ocr chưa có row cho document_id này — record_school_check phải INSERT được, không được
    âm thầm mất vì UPDATE 0 dòng (cùng lý do dedup.cluster_document dùng UPSERT)."""
    doc_id = await _seed_doc(conn, exam_course_id, _HUS_HEADER_BLOCKS)
    cleanup_docs.append(doc_id)

    assert await conn.fetchval(
        "SELECT 1 FROM document_ocr WHERE document_id = $1", doc_id
    ) is None

    await record_school_check(conn, doc_id)

    row = await conn.fetchrow(
        "SELECT school_match, school_match_score, school_header_snippet "
        "FROM document_ocr WHERE document_id = $1",
        doc_id,
    )
    assert row is not None
    assert row["school_match"] == "hus"
    assert row["school_match_score"] >= MATCH_THRESHOLD
    assert row["school_header_snippet"] is not None


async def test_record_school_check_ghi_de_khi_goi_lai(conn, exam_course_id, cleanup_docs):
    """Gọi record_school_check 2 lần liên tiếp (mô phỏng re-OCR) — UPSERT phải ghi đè đúng, không lỗi
    trùng khoá document_id (UNIQUE)."""
    doc_id = await _seed_doc(conn, exam_course_id, _NO_HEADER_BLOCKS)
    cleanup_docs.append(doc_id)

    await record_school_check(conn, doc_id)
    await record_school_check(conn, doc_id)

    row = await conn.fetchrow(
        "SELECT school_match FROM document_ocr WHERE document_id = $1", doc_id
    )
    assert row["school_match"] == "unclear"


# ── Chống nhiễu: vụn ký tự KHÔNG phải bằng chứng (Đợt 7) ────────────────────

# Văn xuôi THẬT lấy từ corpus (đề "Không rõ nguồn gốc", block 0). Không có tên trường nào, nhưng phép
# đo CŨ (cộng cả đoạn khớp 1 ký tự) cho nó tròn 1.000 — tức nếu nới cửa sổ quét mà không sửa phép đo
# thì đề này được cấp 50.000 token oan. Đây là ca mẫu, giữ nguyên văn để test không trôi khỏi thực tế.
_VAN_XUOI_NHIEU = (
    "-1: Một máy bay có 4 bộ phận A, B, C, D với tầm quan trọng khác nhau. Máy bay sẽ rơi khi có 1 "
    "viên trúng vào A hoặc vào B, 2 viên trúng C và 3 viên trúng D. Các bộ phận A, B, C, D lần lượt "
    "chiếm 10%, 15%, 30%, 45% diện tích của máy bay. Tìm xác suất để máy bay rơi nếu:"
)

# Header THẬT của đề "Cuối kì khoa ngoài (2023-2024)" — dương tính giả ĐANG tồn tại trước Đợt 7: nó
# mang nhãn 'hus' với điểm 0.826 dù không có chữ "trường" nào, thuần bằng vụn ký tự trùng ngẫu nhiên.
_HEADER_KHONG_NEU_TRUONG = (
    "Mã môn học: MAT1091 ĐỀ THI KẾT THỨC HỌC KỸ\nHỌC KỸ I 2023-2024\n"
    "——oOo—— Môn thi: Giải tích 1\nSố tín chỉ: 3 Thời gian: 90 phút"
)


def test_containment_bo_qua_vun_ky_tu():
    """Văn xuôi không liên quan PHẢI trượt ngưỡng. Trước Đợt 7 chuỗi này đạt tròn 1.000 — xem mục
    "Đợt 7" ở module docstring của school_check.py. Nếu test này đỏ, gần như chắc chắn ai đó vừa hạ
    MIN_MATCH_RUN về 1; đừng "sửa" test, hãy đọc lại lý do."""
    norm = normalize_for_match(_VAN_XUOI_NHIEU)
    best = max(_containment(a, norm) for a in HUS_ANCHORS)
    assert best < MATCH_THRESHOLD, f"văn xuôi thuần vẫn đạt {best}"


def test_containment_header_khong_neu_truong_thi_truot():
    """Header thật nhưng KHÔNG nêu tên trường ⇒ không được là 'hus'. Đây chính là dương tính giả đang
    tồn tại trước Đợt 7 (0.826), test này khoá nó lại."""
    norm = normalize_for_match(_HEADER_KHONG_NEU_TRUONG)
    best = max(_containment(a, norm) for a in HUS_ANCHORS)
    assert best < MATCH_THRESHOLD, f"header không nêu trường vẫn đạt {best}"


# ── _fallback_header_text ───────────────────────────────────────────────────


def test_fallback_chi_doc_dung_so_block_dau():
    """Cửa sổ dự phòng phải HẸP — đọc quá vài block đầu là rơi vào thân đề, nơi phép đo mất tác dụng
    phân biệt (xem số đo ở module docstring)."""
    blocks = [{"type": "text", "text": f"khoi {i}"} for i in range(10)]
    out = _fallback_header_text(blocks)
    assert "khoi 0" in out
    assert f"khoi {FALLBACK_BLOCK_COUNT}" not in out


async def test_classify_school_masthead_bi_mineru_gan_nham_type_text(conn, exam_course_id, cleanup_docs):
    """🚨 Chính ca đã báo lỗi: masthead in rõ ở đầu trang nhưng MinerU xếp là type='text' không
    text_level (masthead hai cột), nên trước Đợt 7 bộ so khớp CHƯA TỪNG CHẠY và đề ra 'unclear'.
    Dùng đúng text OCR thật, GIỮ NGUYÊN lỗi chính tả "TRUỒNG" — nó là một phần của ca."""
    blocks = [
        {"type": "text", "text": "TRUỒNG ĐẠI HỌC KHOA HỌC TỰ NHIÊN Khoa Toán-Cơ-Tin học"},
        {"type": "text", "text": "ĐỀ KIỂM TRA CUỐI KÌ Môn thi: Tối ưu hóa Thời gian làm bài: 90 phút"},
    ]
    doc_id = await _seed_doc(conn, exam_course_id, blocks)
    cleanup_docs.append(doc_id)

    label, score, snippet = await classify_school(conn, doc_id)
    assert label == "hus"
    assert score >= MATCH_THRESHOLD
    assert "KHOA HỌC TỰ NHIÊN" in snippet


async def test_classify_school_co_header_that_thi_khong_doc_than_de(conn, exam_course_id, cleanup_docs):
    """Có block header ⇒ header đó là câu trả lời CUỐI CÙNG, kể cả khi nó không nêu trường. Không được
    rơi sang cửa sổ dự phòng để "vớt" tên trường ở thân đề — đó đúng là thứ module này hứa không làm
    (câu hỏi trong đề thoải mái nhắc tên trường, xem docstring đầu file)."""
    blocks = [
        {"type": "header", "text": "ĐỀ THI GIỮA KÌ"},
        {"type": "text", "text": "Câu 1. TRƯỜNG ĐẠI HỌC KHOA HỌC TỰ NHIÊN có 5000 sinh viên. Tính..."},
    ]
    doc_id = await _seed_doc(conn, exam_course_id, blocks)
    cleanup_docs.append(doc_id)

    label, _score, snippet = await classify_school(conn, doc_id)
    assert label == "unclear", "đã đọc sang thân đề — cửa sổ dự phòng bị gọi sai chỗ"
    assert "sinh viên" not in snippet


async def test_classify_school_khong_co_block_nao_tra_none_none(conn, exam_course_id, cleanup_docs):
    """Tài liệu OCR ra RỖNG (không block nào) vẫn phải giữ đường (score=None, snippet=None) — đó là
    cách phân biệt "không có gì để đọc" với "đã đọc mà không thấy trường"."""
    doc_id = await _seed_doc(conn, exam_course_id, [])
    cleanup_docs.append(doc_id)

    assert await classify_school(conn, doc_id) == ("unclear", None, None)


def test_containment_doan_ngan_hon_min_match_run_khong_duoc_tinh():
    """Khoá đúng LUẬT (không khoá con số): mẩu khớp ngắn hơn MIN_MATCH_RUN không được góp điểm. Dựng
    text từ chính các mẩu của anchor, xen ký tự lạ để không mẩu nào đủ dài — phép đo cũ cộng hết cả
    những mẩu này nên cho điểm gần tối đa."""
    anchor = "khoa hoc tu nhien"
    buoc = MIN_MATCH_RUN - 1
    vun = "z".join(anchor[i:i + buoc] for i in range(0, len(anchor), buoc))
    assert _containment(anchor, vun) == 0.0


# Corpus có 0 đề trường khác ⇒ không đo được chiều "âm" trên dữ liệu thật. Tập âm dựng tay bằng tên
# các trường VN khác, kèm điểm ĐO ĐƯỢC dưới phép đo CŨ để thấy đợt này sửa được gì.
_TRUONG_KHAC = [
    ("TRƯỜNG ĐẠI HỌC SƯ PHẠM HÀ NỘI", 0.783),      # cũ 0.783 ⇒ TỪNG bị gắn 'hus'
    ("TRƯỜNG ĐẠI HỌC BÁCH KHOA HÀ NỘI", 0.750),    # cũ 0.750 ⇒ TỪNG bị gắn 'hus'
    ("TRƯỜNG ĐẠI HỌC XÂY DỰNG HÀ NỘI", 0.739),
    ("TRƯỜNG ĐẠI HỌC KINH TẾ QUỐC DÂN", 0.688),
    ("TRƯỜNG ĐẠI HỌC Y HÀ NỘI", 0.652),
    ("HỌC VIỆN KỸ THUẬT QUÂN SỰ", 0.412),
]


@pytest.mark.parametrize("ten_truong, diem_phep_do_cu", _TRUONG_KHAC)
def test_containment_truong_khac_khong_duoc_dat_nguong(ten_truong, diem_phep_do_cu):
    """Tên trường VN khác PHẢI trượt ngưỡng. Hai ca đầu là hồi quy thật: dưới phép đo cũ chúng đạt
    0.783/0.750 ⇒ đề của Sư phạm hay Bách Khoa nộp vào đây từng được gắn 'hus' và cấp token.

    KHÔNG khoá con số mới (nó sẽ đổi nếu chỉnh HUS_ANCHORS) — chỉ khoá điều PHẢI đúng: dưới ngưỡng."""
    norm = normalize_for_match(ten_truong)
    best = max(_containment(a, norm) for a in HUS_ANCHORS)
    assert best < MATCH_THRESHOLD, f"{ten_truong} đạt {best:.3f} (phép đo cũ: {diem_phep_do_cu})"
