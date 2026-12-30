"""
Module dedup.py: phát hiện đề thi trùng lặp (khác lần chụp/scan) qua so khớp OCR toàn văn.

Phần thuần (normalize/shingles/jaccard) không cần DB. Phần cụm (gop_cum/tach_khoi_cum/
find_best_duplicate/cluster_document) cần seed documents + document_content thật (giống fixture
exam_doc ở test_ocr_routes.py) vì query tự join course-pool + document_ocr — không mock được mà vẫn
kiểm đúng SQL.
"""

import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.dedup import (
    MIN_SHINGLES,
    SUSPECT_THRESHOLD,
    cluster_document,
    find_best_duplicate,
    gop_cum,
    jaccard,
    normalize_for_match,
    shingles,
    tach_khoi_cum,
)
from app.link_key import link_key
from scripts import backfill_duplicate_signal

# 24 từ — đủ vượt MIN_SHINGLES=15 với k=8 (24-8+1=17 shingle).
_DE_GOC = (
    "Câu một tính tích phân của hàm số mũ trên đoạn từ không đến một dùng phương pháp "
    "đổi biến rồi kết luận giá trị cuối cùng chính xác"
)
_DE_KHAC = (
    "Bài hai chứng minh dãy số hội tụ bằng định nghĩa epsilon rồi tìm giới hạn của dãy "
    "khi số hạng tiến ra vô cùng theo quy tắc kẹp"
)


# ── normalize_for_match ──────────────────────────────────────────────────────


def test_normalize_boc_ky_hieu_markdown():
    """Ký hiệu định dạng MinerU (#, |, *, `, $) phải bị bóc — không được tính là 'chữ' khi so khớp,
    kẻo 2 đề khác nội dung nhưng cùng nhiều bảng/công thức bị đẩy similarity ảo lên."""
    raw = "# Câu 1 | x*y | `code` | $x^2$"
    out = normalize_for_match(raw)
    assert "#" not in out and "|" not in out and "*" not in out and "`" not in out and "$" not in out


def test_normalize_bo_dau_va_lowercase():
    """Tái dùng norm_text: bỏ dấu tiếng Việt + lowercase — 2 lần OCR có thể lệch hoa/thường."""
    assert normalize_for_match("CÂU HỎI") == normalize_for_match("câu hỏi")


# ── shingles ──────────────────────────────────────────────────────────────────


def test_shingles_qua_ngan_tra_rong():
    """Văn bản ngắn hơn k từ → tập rỗng, không lỗi index."""
    assert shingles("một hai ba", k=8) == set()


def test_shingles_so_luong_dung():
    """N từ, k=8 → đúng N-k+1 shingle (cửa sổ trượt chuẩn)."""
    text = " ".join(f"tu{i}" for i in range(10))
    result = shingles(text, k=8)
    assert len(result) == 10 - 8 + 1


# ── jaccard ───────────────────────────────────────────────────────────────────


def test_jaccard_giong_het():
    s = {"a b c", "b c d"}
    assert jaccard(s, s) == 1.0


def test_jaccard_khac_hoan_toan():
    assert jaccard({"a b c"}, {"x y z"}) == 0.0


def test_jaccard_mot_ben_rong():
    """Một bên rỗng → 0.0 (KHÔNG chia 0/0) — văn bản rỗng không được coi là 'giống' văn bản có nội dung."""
    assert jaccard(set(), {"a b c"}) == 0.0
    assert jaccard(set(), set()) == 0.0


# ── find_best_duplicate / cluster_document (cần DB) ──────────────────────────


@pytest.fixture
async def two_exam_docs(conn):
    """2 document 'exam' cùng course, đã OCR xong — id trả về theo thứ tự (đề_giống_gốc, đề_khác_hẳn).
    doc_a mang _DE_GOC; doc_b (giống hệt _DE_GOC) và doc_c (_DE_KHAC) được tạo trong từng test cụ thể
    vì mỗi test cần seed khác nhau — fixture này chỉ trả course_id + doc_a để tái dùng."""
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_a = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name) "
        "VALUES ($1, $2, 'exam', 'done', 'de_a.pdf')",
        doc_a, course_id,
    )
    await conn.execute(
        "INSERT INTO document_content (document_id, blocks, page_count, markdown, model_version, source) "
        "VALUES ($1, $2::jsonb, 1, $3, 'test', 'test')",
        doc_a, json.dumps([]), _DE_GOC,
    )
    ids = [doc_a]
    try:
        yield course_id, doc_a, ids
    finally:
        for doc_id in ids:
            await conn.execute("DELETE FROM document_ocr WHERE document_id = $1", doc_id)
            await conn.execute("DELETE FROM document_content WHERE document_id = $1", doc_id)
            await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


async def _seed_exam_doc(conn, course_id, markdown: str, *, uploaded_at=None, deleted_at=None,
                         unapproved_at=None, effective_text=None, content_hash=None) -> uuid.UUID:
    """3 tham số keyword thêm ở Đợt 10 để dựng ứng viên nhánh (B) — mọi caller cũ gọi 3 tham số vị trí
    vẫn ra đúng tài liệu sống như trước. Đặt bằng UPDATE riêng thay vì nhét vào INSERT để câu INSERT
    giữ nguyên hình dạng, dễ đối chiếu với các fixture seed khác.

    `effective_text` (Đợt 12) là bản SAU KHI admin dọn OCR — ghi thẳng vào cột thay vì đi qua
    app/effective_text.py, để test ở đây chỉ nói về phép so, không kéo theo cả bộ nạp blocks."""
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name) "
        "VALUES ($1, $2, 'exam', 'done', 'de.pdf')",
        doc_id, course_id,
    )
    if (uploaded_at is not None or deleted_at is not None or unapproved_at is not None
            or content_hash is not None):
        await conn.execute(
            "UPDATE documents SET uploaded_at = COALESCE($2, uploaded_at), deleted_at = $3, "
            "unapproved_at = $4, content_hash = COALESCE($5, content_hash) WHERE id = $1",
            doc_id, uploaded_at, deleted_at, unapproved_at, content_hash,
        )
    await conn.execute(
        "INSERT INTO document_content (document_id, blocks, page_count, markdown, model_version, "
        "source, effective_text) VALUES ($1, $2::jsonb, 1, $3, 'test', 'test', $4)",
        doc_id, json.dumps([]), markdown, effective_text,
    )
    return doc_id


async def test_find_best_duplicate_tim_thay_ban_giong_het(conn, two_exam_docs):
    """2 đề markdown giống hệt (mô phỏng 2 lần chụp cùng 1 tờ, MinerU đọc ra y hệt) → match, score=1.0."""
    course_id, doc_a, ids = two_exam_docs
    doc_b = await _seed_exam_doc(conn, course_id, _DE_GOC)
    ids.append(doc_b)

    match = await find_best_duplicate(conn, doc_b)
    assert match is not None
    dup_id, score = match
    assert dup_id == doc_a
    assert score == 1.0


async def test_find_best_duplicate_khac_han_khong_match(conn, two_exam_docs):
    """2 đề nội dung hoàn toàn khác nhau → không match (điểm dưới SUSPECT_THRESHOLD)."""
    course_id, doc_a, ids = two_exam_docs
    doc_c = await _seed_exam_doc(conn, course_id, _DE_KHAC)
    ids.append(doc_c)

    assert await find_best_duplicate(conn, doc_c) is None


async def test_find_best_duplicate_van_ban_qua_ngan_khong_so(conn, two_exam_docs):
    """Văn bản của chính document_id dưới MIN_SHINGLES (OCR rỗng/hỏng, dù ngẫu nhiên giống 1 phần đề
    khác) → không so sánh, trả None. Đây là lá chắn học từ thất bại của ocr_fingerprint."""
    course_id, doc_a, ids = two_exam_docs
    doc_short = await _seed_exam_doc(conn, course_id, "câu một hai ba")  # 4 từ, dưới ngưỡng
    ids.append(doc_short)

    assert await find_best_duplicate(conn, doc_short) is None


async def test_ung_vien_la_moi_thanh_vien_khong_chi_dau_cum(conn, two_exam_docs):
    """🚨 ĐẢO NGƯỢC test cũ (`..._bo_qua_ban_da_la_ban_trung`), có chủ ý. Trước Đợt 12.5 câu ứng viên
    còn vị từ `o2.duplicate_of_document_id IS NULL` để giữ bất biến "mỗi cụm sâu 1 cấp"; nay bất biến
    đó do chính lược đồ giữ, nên vị từ chỉ còn tác hại.

    Lý do ĐO ĐƯỢC: cùng một chuỗi byte, MinerU đọc lệch một dòng thì điểm rơi từ 1,0 xuống 0,9621.
    Nếu bản đọc lệch đang làm đầu cụm thì bản sinh đôi hoàn hảo bị đem so với nó và mất điểm oan.
    Test này dựng đúng hình đó: doc_b là bản khớp 1,0 nhưng ĐANG ĐI THEO doc_a."""
    course_id, doc_a, ids = two_exam_docs
    doc_b = await _seed_exam_doc(conn, course_id, _DE_GOC)
    ids.append(doc_b)
    await conn.execute("UPDATE documents SET duplicate_group_id = $2 WHERE id = $1", doc_b, doc_a)

    # doc_a bị "đọc lệch": bớt đi mấy từ cuối nên không còn khớp tuyệt đối với doc_d.
    await conn.execute(
        "UPDATE document_content SET markdown = $2 WHERE document_id = $1",
        doc_a, " ".join(_DE_GOC.split()[:-3]),
    )

    doc_d = await _seed_exam_doc(conn, course_id, _DE_GOC)
    ids.append(doc_d)

    match = await find_best_duplicate(conn, doc_d)
    assert match is not None
    dup_id, score = match
    assert dup_id == doc_b   # thành viên ĐANG ĐI THEO, không phải đầu cụm
    assert score == 1.0


async def test_cluster_document_upsert_khi_chua_co_document_ocr_row(conn, two_exam_docs):
    """document_ocr chưa có row cho document_id này (auto-label lúc upload có thể đã lỗi/bỏ qua) —
    cluster_document phải INSERT được, không được âm thầm mất vì UPDATE 0 dòng."""
    course_id, doc_a, ids = two_exam_docs
    doc_b = await _seed_exam_doc(conn, course_id, _DE_GOC)
    ids.append(doc_b)

    assert await conn.fetchval(
        "SELECT 1 FROM document_ocr WHERE document_id = $1", doc_b
    ) is None

    await cluster_document(conn, doc_b)

    row = await conn.fetchrow(
        "SELECT matched_document_id, duplicate_score, is_duplicate_suspect "
        "FROM document_ocr WHERE document_id = $1",
        doc_b,
    )
    assert row is not None
    assert row["matched_document_id"] == doc_a
    assert row["duplicate_score"] == 1.0
    assert row["is_duplicate_suspect"] is True
    # Và quan trọng hơn cả: NHÃN CỤM, không phải con trỏ. doc_a nộp trước nên nó làm đầu cụm.
    assert await conn.fetchval(
        "SELECT duplicate_group_id FROM documents WHERE id = $1", doc_b
    ) == doc_a


async def test_cluster_document_khong_ghi_khi_khong_match(conn, two_exam_docs):
    """Không tìm thấy match → không tạo row document_ocr mới (tránh rác), và vẫn là cụm một mình."""
    course_id, doc_a, ids = two_exam_docs
    doc_c = await _seed_exam_doc(conn, course_id, _DE_KHAC)
    ids.append(doc_c)

    await cluster_document(conn, doc_c)

    assert await conn.fetchval(
        "SELECT 1 FROM document_ocr WHERE document_id = $1", doc_c
    ) is None
    assert await conn.fetchval(
        "SELECT duplicate_group_id FROM documents WHERE id = $1", doc_c
    ) == doc_c


def test_suspect_threshold_va_min_shingles_hop_le():
    """Hằng số cấu hình phải nằm trong khoảng hợp lệ — sai giá trị (vd âm, >1) là lỗi cấu hình rõ ràng."""
    assert 0.0 < SUSPECT_THRESHOLD <= 1.0
    assert MIN_SHINGLES > 0


# ── Vùng ứng viên: tài liệu ĐÃ GỠ (Đợt 10, 29/08/2026) ───────────────────────
#
# Đợt 9 cho admin huỷ duyệt (đặt deleted_at + thu hồi grant), nhưng vùng so khớp khi đó chỉ có tài
# liệu còn sống — nên kẻ vừa bị bắt chỉ cần CHỤP LẠI tờ đề rồi đăng lại là thoát. Sáu test dưới đây
# khoá đúng ranh giới của nhánh (B): nhận cái gì, và quan trọng hơn, TỪ CHỐI cái gì.

_MOT_NGAY = timedelta(days=1)


async def _lam_grant(conn, doc_id, user_id, *, revoked: bool = False) -> None:
    """Ghi một dòng contribution_reward_grants cho `doc_id` — mô phỏng tài liệu ĐÃ TỪNG ĐƯỢC THƯỞNG.

    Ghi thẳng vào bảng chứ không đi qua `ghi_quyet_dinh_thuong`: hàm đó lọc cổng (approved + còn sống
    + có người đăng) mà ở đây ta chỉ cần đúng SỰ HIỆN DIỆN của dòng grant, thứ duy nhất nhánh (B) đọc.
    Dòng này cố ý mang tier/reason kiểu CŨ để cũng kiêm luôn việc kiểm dữ liệu lịch sử vẫn đọc được
    sau khi local_064 bỏ NOT NULL của hai cột đó."""
    await conn.execute(
        "INSERT INTO contribution_reward_grants "
        "(document_id, user_id, tier, reason, granted_tokens, revoked_at) "
        "VALUES ($1, $2, 'full', 'new_complete_metadata', 50000, $3)",
        doc_id, user_id, datetime.now(timezone.utc) if revoked else None,
    )


async def test_ung_vien_da_go_co_dau_unapproved_van_duoc_so_khop(conn, two_exam_docs):
    """ĐƯỜNG CHÍNH của Đợt 10: bản bị admin huỷ duyệt vẫn nằm trong vùng so khớp.

    `unapproved_at` (migration 063) là dấu "từng được xuất bản rồi bị rút xuống" — thiếu nó thì bản
    chụp lại không bị gắn cờ và được thưởng full lần nữa."""
    course_id, doc_a, ids = two_exam_docs
    da_go = await _seed_exam_doc(
        conn, course_id, _DE_GOC,
        uploaded_at=datetime.now(timezone.utc) - _MOT_NGAY,
        deleted_at=datetime.now(timezone.utc),
        unapproved_at=datetime.now(timezone.utc),
    )
    ids.append(da_go)

    match = await find_best_duplicate(conn, doc_a)
    assert match is not None
    assert match[0] == da_go
    assert match[1] == 1.0


async def test_ung_vien_da_go_co_grant_da_thu_hoi_van_duoc_so_khop(conn, two_exam_docs, user_in_db):
    """Lưới đỡ cho grant có TRƯỚC migration 063: chỉ cần TỪNG có dòng grant là đủ, không cần dấu mới.

    `revoked_at` khác NULL vẫn tính — grant bị thu hồi chính là dấu hiệu tài liệu này đã tốn tiền của
    hệ thống, chứ không phải lý do để quên nó đi."""
    course_id, doc_a, ids = two_exam_docs
    da_go = await _seed_exam_doc(
        conn, course_id, _DE_GOC,
        uploaded_at=datetime.now(timezone.utc) - _MOT_NGAY,
        deleted_at=datetime.now(timezone.utc),
    )
    ids.append(da_go)
    await _lam_grant(conn, da_go, user_in_db, revoked=True)

    match = await find_best_duplicate(conn, doc_a)
    assert match is not None
    assert match[0] == da_go


async def test_ung_vien_da_go_khong_dau_gi_van_bi_loai(conn, two_exam_docs):
    """ĐỐI CHỨNG QUAN TRỌNG NHẤT — ca lành mạnh phải được tha.

    Người đăng bản chụp mờ, tự gỡ, chụp lại rõ hơn rồi đăng lại: bản mờ chưa từng được duyệt, chưa
    từng được thưởng, nên KHÔNG có dấu nào và phải nằm ngoài vùng so khớp. Nếu test này đỏ thì ta
    đang phạt 0 token đúng người làm điều tử tế — đó là lý do Đợt 10 không bỏ hẳn `deleted_at IS NULL`."""
    course_id, doc_a, ids = two_exam_docs
    da_go = await _seed_exam_doc(
        conn, course_id, _DE_GOC,
        uploaded_at=datetime.now(timezone.utc) - _MOT_NGAY,
        deleted_at=datetime.now(timezone.utc),
    )
    ids.append(da_go)

    assert await find_best_duplicate(conn, doc_a) is None


async def test_ung_vien_da_go_dang_sau_thi_bi_loai(conn, two_exam_docs):
    """Con trỏ trùng lặp KHÔNG được chỉ ngược thời gian.

    Nút "Chạy OCR ngay" re-OCR được cả tài liệu 'done' (routes/ocr.py::enqueue_ocr), và mỗi lần OCR
    xong đều gọi lại cluster_document. Không có ràng buộc `d2.uploaded_at < $3` thì một tài
    liệu LÀNH, ĐĂNG TRƯỚC, bị re-OCR vì lý do không liên quan sẽ bị gắn là bản trùng của thứ admin vừa
    gỡ vì gian lận — công cụ chống gian lận chỉ vào nạn nhân, và không có endpoint nào gỡ cờ đó."""
    course_id, doc_a, ids = two_exam_docs
    da_go = await _seed_exam_doc(
        conn, course_id, _DE_GOC,
        uploaded_at=datetime.now(timezone.utc) + _MOT_NGAY,   # đăng SAU doc_a
        deleted_at=datetime.now(timezone.utc),
        unapproved_at=datetime.now(timezone.utc),
    )
    ids.append(da_go)

    assert await find_best_duplicate(conn, doc_a) is None


async def test_ung_vien_da_go_khac_mon_van_duoc_so_khop(conn, two_exam_docs):
    """Nhánh (B) KHÔNG khoanh course-pool (quyết định người dùng 29/08/2026).

    Khoanh thì kẻ vừa bị hạ chỉ cần chọn môn khác trong dropdown là thoát, tức cả tính năng thành hình
    thức. Đường hash cũng không cứu được: nó khớp content_hash, mà ảnh chụp lại thì
    hash đã khác."""
    course_id, doc_a, ids = two_exam_docs
    mon_khac = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) <> 'g-gt1' ORDER BY id LIMIT 1"
    )
    assert mon_khac is not None and mon_khac != course_id
    da_go = await _seed_exam_doc(
        conn, mon_khac, _DE_GOC,
        uploaded_at=datetime.now(timezone.utc) - _MOT_NGAY,
        deleted_at=datetime.now(timezone.utc),
        unapproved_at=datetime.now(timezone.utc),
    )
    ids.append(da_go)

    match = await find_best_duplicate(conn, doc_a)
    assert match is not None
    assert match[0] == da_go


async def test_ung_vien_con_song_khac_mon_van_bi_loai(conn, two_exam_docs):
    """ĐỐI CHỨNG cho test trên: nhánh (A) — tài liệu CÒN SỐNG — vẫn khoanh theo course-pool như cũ.

    Đợt 10 chỉ bỏ khoanh môn cho nhánh đã gỡ (tập rất nhỏ, chỉ các ca đã bị hạ). Nếu test này đỏ thì
    ta đã vô tình mở phạm vi cho TOÀN BỘ kho sống — chi phí Jaccard tăng theo bình phương và hai đề
    khác môn cùng dạng bài dễ báo trùng nhầm."""
    course_id, doc_a, ids = two_exam_docs
    mon_khac = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) <> 'g-gt1' ORDER BY id LIMIT 1"
    )
    con_song = await _seed_exam_doc(conn, mon_khac, _DE_GOC)
    ids.append(con_song)

    assert await find_best_duplicate(conn, doc_a) is None


# ── Đợt 12 (10/09/2026): đầu vào thứ hai + tôn trọng quyết định tay ──────────
#
# Trước đợt này dedup chỉ so `document_content.markdown` — bản MinerU nhả ra, mà công dọn OCR của
# admin thì nằm ở document_block_reviews/inserts và KHÔNG đụng vào markdown. Nên vòng bù trừ mà
# nghiệp vụ trông đợi ("đề chụp xấu thoát lưới → bị coi là đề mới → admin vào dọn → so lại thì lộ ra
# bản trùng") chưa từng khép được. Sáu test dưới đây khoá cả hai nửa: phép so mới, và cái chốt giữ
# cho phép so đó không đè lên quyết định của người.


async def test_bat_duoc_nho_ban_da_don_du_ban_tho_lech(conn, two_exam_docs):
    """🚨 ĐƯỜNG CHÍNH CỦA ĐỢT 12. Bản thô của đề chụp xấu KHÁC HẲN bản gốc (MinerU đọc ra rác), nhưng
    sau khi admin dọn thì hai bản hiệu lực khớp nhau — phải bắt được.

    Đây đúng là ca mà cả đợt sinh ra để cứu: không có phép so thứ hai thì đề này được tính là đề mới
    và ăn trọn 50.000 token."""
    course_id, doc_a, ids = two_exam_docs
    await conn.execute(
        "UPDATE document_content SET effective_text = $2 WHERE document_id = $1", doc_a, _DE_GOC
    )
    chup_xau = await _seed_exam_doc(conn, course_id, _DE_KHAC, effective_text=_DE_GOC)
    ids.append(chup_xau)

    match = await find_best_duplicate(conn, chup_xau)
    assert match is not None
    assert match[0] == doc_a
    assert match[1] == 1.0


async def test_van_bat_duoc_bang_ban_tho_du_ban_da_don_lech(conn, two_exam_docs):
    """ĐỐI CHỨNG NGƯỢC: lấy MAX chứ không THAY THẾ.

    Hai bản thô khớp nhau nhưng admin đã dọn hai bên theo hai hướng khác nhau (vd cắt bớt phần thừa ở
    một bên). Bỏ phép thô đi là mất luôn mọi cặp đã bắt được trước Đợt 12."""
    course_id, doc_a, ids = two_exam_docs
    await conn.execute(
        "UPDATE document_content SET effective_text = $2 WHERE document_id = $1", doc_a, _DE_KHAC
    )
    doc_b = await _seed_exam_doc(conn, course_id, _DE_GOC, effective_text="ngắn quá")
    ids.append(doc_b)

    match = await find_best_duplicate(conn, doc_b)
    assert match is not None
    assert match[0] == doc_a
    assert match[1] == 1.0


async def test_chi_mot_ben_da_don_thi_lui_ve_phep_tho(conn, two_exam_docs):
    """Bản gốc là hàng nhập bằng script, chưa ai ký duyệt OCR nên KHÔNG có văn bản hiệu lực.

    Phép hiệu lực không có cặp để so ⇒ về 0 ⇒ `max` lùi về phép thô. Bản thô lệch thì vẫn trượt —
    đây là lỗ hổng CÓ Ý THỨC của đợt này (kho cũ bẩn-với-bẩn vẫn vô hình), khoá lại để không ai tưởng
    nó đã kín."""
    course_id, doc_a, ids = two_exam_docs   # doc_a: effective_text = NULL
    chup_xau = await _seed_exam_doc(conn, course_id, _DE_KHAC, effective_text=_DE_GOC)
    ids.append(chup_xau)

    assert await find_best_duplicate(conn, chup_xau) is None


async def test_ban_tho_qua_ngan_van_so_duoc_bang_ban_da_don(conn, two_exam_docs):
    """MIN_SHINGLES áp cho TỪNG PHÉP, không cho cặp tài liệu.

    Ảnh mờ tới mức MinerU chỉ ra vài chữ (dưới ngưỡng, phép thô bị loại) nhưng admin gõ lại đủ bài.
    Gộp ngưỡng lại là xoá đúng cái ca mà Đợt 12 sinh ra để cứu."""
    course_id, doc_a, ids = two_exam_docs
    await conn.execute(
        "UPDATE document_content SET effective_text = $2 WHERE document_id = $1", doc_a, _DE_GOC
    )
    mo_tit = await _seed_exam_doc(conn, course_id, "câu một", effective_text=_DE_GOC)
    ids.append(mo_tit)

    match = await find_best_duplicate(conn, mo_tit)
    assert match is not None
    assert match[0] == doc_a


async def test_record_khong_ghi_de_len_quyet_dinh_cua_admin(conn, two_exam_docs):
    """🚨 CHỐT CHẶN CỦA CẢ ĐỢT. `duplicate_decided_at` khác NULL ⇒ hàm ra ngay, kể cả khi kết luận của
    admin là con trỏ RỖNG và máy thì đang thấy một bản trùng khít 100%.

    Đợt 11 mở đường gỡ cờ đầu tiên của hệ thống; Đợt 12 thêm một lời gọi so trùng ở
    routes/ocr.py::signoff. Test này đỏ nghĩa là cú gỡ tay của admin bị máy gắn lại ngay lần duyệt OCR
    kế tiếp, âm thầm — tức Đợt 12 tự tay đóng lại đúng cái cửa Đợt 11 vừa mở."""
    course_id, doc_a, ids = two_exam_docs
    doc_b = await _seed_exam_doc(conn, course_id, _DE_GOC)
    ids.append(doc_b)
    await conn.execute(
        "INSERT INTO document_ocr (document_id, matched_document_id, is_duplicate_suspect, "
        "duplicate_decided_at) VALUES ($1, NULL, false, now())",
        doc_b,
    )

    await cluster_document(conn, doc_b)

    row = await conn.fetchrow(
        "SELECT matched_document_id, is_duplicate_suspect FROM document_ocr WHERE document_id = $1",
        doc_b,
    )
    assert row["matched_document_id"] is None
    assert row["is_duplicate_suspect"] is False
    assert await conn.fetchval(
        "SELECT duplicate_group_id FROM documents WHERE id = $1", doc_b
    ) == doc_b


async def test_record_go_co_do_may_dat_khi_khong_con_khop(conn, two_exam_docs):
    """CHIỀU GỠ (Đợt 12). Trước đợt này hàm chỉ biết ghi thêm, nên một tài liệu bị gắn cờ từ bản OCR
    thô tồi mang cờ đó cả sau khi admin dọn sạch và nó hết giống bản kia.

    An toàn vì quyết định tay đã bị chặn ở phép kiểm trên: chỉ cờ DO MÁY ĐẶT mới bị gỡ ở đây."""
    course_id, doc_a, ids = two_exam_docs
    doc_c = await _seed_exam_doc(conn, course_id, _DE_KHAC)
    ids.append(doc_c)
    await conn.execute(
        "INSERT INTO document_ocr (document_id, matched_document_id, duplicate_score, "
        "is_duplicate_suspect) VALUES ($1, $2, 0.9, true)",
        doc_c, doc_a,
    )
    await conn.execute("UPDATE documents SET duplicate_group_id = $2 WHERE id = $1", doc_c, doc_a)

    await cluster_document(conn, doc_c)

    row = await conn.fetchrow(
        "SELECT matched_document_id, duplicate_score, is_duplicate_suspect "
        "FROM document_ocr WHERE document_id = $1",
        doc_c,
    )
    assert row["matched_document_id"] is None
    assert row["duplicate_score"] is None
    assert row["is_duplicate_suspect"] is False
    assert await conn.fetchval(
        "SELECT duplicate_group_id FROM documents WHERE id = $1", doc_c
    ) == doc_c


# ── Cụm trùng lặp (Đợt 12.5, 11/09/2026) ─────────────────────────────────────
#
# Nhãn cụm thay con trỏ cha: mọi thành viên mang CÙNG một nhãn, và nhãn luôn bằng id của ĐẦU CỤM
# (bản nộp sớm nhất, hoà thì id nhỏ hơn). Tám test dưới đây khoá đúng ba tính chất mà con trỏ cũ
# không có: tất định, kéo theo cả cụm, và không biểu diễn được tầng thứ hai.


async def test_cum_mac_dinh_la_chinh_no(conn, two_exam_docs):
    """Trigger `set_duplicate_group_default` (migration 066) phủ MỌI chỗ INSERT — 41 câu trên 17 tệp,
    phần lớn là test. Không chỗ nào phải nhớ gán tay."""
    _course_id, doc_a, _ids = two_exam_docs
    assert await conn.fetchval(
        "SELECT duplicate_group_id FROM documents WHERE id = $1", doc_a
    ) == doc_a


async def test_gop_cum_tat_dinh_khong_phu_thuoc_thu_tu(conn, two_exam_docs):
    """Gộp A trước B và B trước A ra CÙNG một nhãn. Đây là tính chất cứu ca hai tiến trình gộp đồng
    thời, và là lý do backfill chạy lại lần hai ra y hệt lần đầu."""
    course_id, doc_a, ids = two_exam_docs
    som = await _seed_exam_doc(conn, course_id, _DE_GOC,
                               uploaded_at=datetime.now(timezone.utc) - _MOT_NGAY)
    muon = await _seed_exam_doc(conn, course_id, _DE_GOC)
    ids += [som, muon]

    assert await gop_cum(conn, som, muon) == som
    # Tách ra rồi gộp lại theo thứ tự ngược — phải ra y hệt.
    await tach_khoi_cum(conn, muon)
    assert await gop_cum(conn, muon, som) == som


async def test_gop_cum_hoa_moc_thi_id_nho_hon_thang(conn, two_exam_docs):
    """Hai bản cùng `uploaded_at` (kho nhập bằng script hay làm vậy) ⇒ tie-break bằng id. Thiếu vế
    này thì "tất định" chỉ đúng cho tới lần đầu tiên hai mốc bằng nhau."""
    course_id, doc_a, ids = two_exam_docs
    moc = datetime.now(timezone.utc) - _MOT_NGAY
    x = await _seed_exam_doc(conn, course_id, _DE_GOC, uploaded_at=moc)
    y = await _seed_exam_doc(conn, course_id, _DE_GOC, uploaded_at=moc)
    ids += [x, y]

    assert await gop_cum(conn, x, y) == min(x, y)


async def test_gop_cum_keo_theo_ca_thanh_vien(conn, two_exam_docs):
    """🚨 TÍNH CHẤT TRUNG TÂM. Gộp là MỘT câu UPDATE theo NHÃN, không theo đề — nên cụm {A, A1, A2}
    gộp vào {B} thì A1 A2 đi theo trọn vẹn trong đúng một lượt ghi.

    Con trỏ cũ chỉ đổi được đúng một hàng, nên phần còn lại của cụm ở lại phía sau và sinh tầng thứ
    hai. Test này đỏ nghĩa là bệnh đó quay lại."""
    course_id, doc_a, ids = two_exam_docs
    bay_gio = datetime.now(timezone.utc)
    a = await _seed_exam_doc(conn, course_id, _DE_GOC, uploaded_at=bay_gio - _MOT_NGAY)
    a1 = await _seed_exam_doc(conn, course_id, _DE_GOC, uploaded_at=bay_gio)
    a2 = await _seed_exam_doc(conn, course_id, _DE_GOC, uploaded_at=bay_gio)
    b = await _seed_exam_doc(conn, course_id, _DE_GOC, uploaded_at=bay_gio - 2 * _MOT_NGAY)
    ids += [a, a1, a2, b]

    await gop_cum(conn, a, a1)
    await gop_cum(conn, a, a2)
    assert await gop_cum(conn, a, b) == b   # b nộp sớm nhất ⇒ b làm đầu cụm

    for doc_id in (a, a1, a2, b):
        assert await conn.fetchval(
            "SELECT duplicate_group_id FROM documents WHERE id = $1", doc_id
        ) == b


async def test_tach_dau_cum_thi_phan_con_lai_bau_lai_dau(conn, two_exam_docs):
    """Đầu cụm rời đi ⇒ phần còn lại BẦU LẠI ĐẦU (bản sớm thứ nhì), KHÔNG vỡ cụm: những bản kia đã
    được xác nhận là trùng NHAU, và việc đầu cụm rời đi không nói gì về quan hệ giữa chúng.

    Đây là quyết định nghiệp vụ có chủ ý, không phải luật tự nhiên — xem docstring `tach_khoi_cum`."""
    course_id, doc_a, ids = two_exam_docs
    bay_gio = datetime.now(timezone.utc)
    dau = await _seed_exam_doc(conn, course_id, _DE_GOC, uploaded_at=bay_gio - 2 * _MOT_NGAY)
    giua = await _seed_exam_doc(conn, course_id, _DE_GOC, uploaded_at=bay_gio - _MOT_NGAY)
    cuoi = await _seed_exam_doc(conn, course_id, _DE_GOC, uploaded_at=bay_gio)
    ids += [dau, giua, cuoi]
    await gop_cum(conn, dau, giua)
    await gop_cum(conn, dau, cuoi)

    await tach_khoi_cum(conn, dau)

    assert await conn.fetchval("SELECT duplicate_group_id FROM documents WHERE id = $1", dau) == dau
    assert await conn.fetchval("SELECT duplicate_group_id FROM documents WHERE id = $1", giua) == giua
    assert await conn.fetchval("SELECT duplicate_group_id FROM documents WHERE id = $1", cuoi) == giua


async def test_hash_tao_cum_khi_chua_co_van_ban_ocr(conn, two_exam_docs):
    """🚨 ĐƯỜNG VÀO CỤM THỨ NHẤT. Trùng khít TỪNG BYTE tạo cụm THẲNG — không điểm, không ngưỡng, và
    chạy được TRƯỚC khi OCR xong vì `content_hash` có ngay lúc upload.

    Đo trên kho thật (10/09/2026): 4/4 cặp vượt ngưỡng đều trùng hash, 0 cặp khác hash từng vượt —
    tức tới giờ đây mới là đường bắt được mọi cụm.

    Bước hash KHÔNG ghi `duplicate_score`: trùng byte không đi qua phép đo nào, và chính chỗ TRỐNG đó
    là cách panel biết không được vẽ phần trăm."""
    course_id, doc_a, ids = two_exam_docs
    bam = "f" * 64
    await conn.execute("UPDATE documents SET content_hash = $2 WHERE id = $1", doc_a, bam)

    # Tài liệu MỚI, chưa OCR, chưa có document_content — chỉ có mã băm.
    doc_moi = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name, content_hash) "
        "VALUES ($1, $2, 'exam', 'pending', 'chua_ocr.pdf', $3)",
        doc_moi, course_id, bam,
    )
    ids.append(doc_moi)

    await cluster_document(conn, doc_moi)

    assert await conn.fetchval(
        "SELECT duplicate_group_id FROM documents WHERE id = $1", doc_moi
    ) == doc_a
    assert await conn.fetchval(
        "SELECT duplicate_score FROM document_ocr WHERE document_id = $1", doc_moi
    ) is None


async def test_hash_tao_cum_khong_khoanh_theo_mon(conn, two_exam_docs):
    """Không khoanh course-pool, cố ý: đăng lại sang môn khác vẫn phải lộ. Khoanh thì kẻ vừa bị bắt
    chỉ cần chọn môn khác trong dropdown là thoát, tức cả tính năng thành hình thức."""
    course_id, doc_a, ids = two_exam_docs
    mon_khac = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) <> 'g-gt1' ORDER BY id LIMIT 1"
    )
    bam = "e" * 64
    await conn.execute("UPDATE documents SET content_hash = $2 WHERE id = $1", doc_a, bam)

    doc_moi = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name, content_hash) "
        "VALUES ($1, $2, 'exam', 'pending', 'mon_khac.pdf', $3)",
        doc_moi, mon_khac, bam,
    )
    ids.append(doc_moi)

    await cluster_document(conn, doc_moi)

    assert await conn.fetchval(
        "SELECT duplicate_group_id FROM documents WHERE id = $1", doc_moi
    ) == doc_a


async def test_dau_nguoi_quyet_khoa_co_trung_khong_chu_khong_khoa_ten_cum(conn, two_exam_docs):
    """🚨 CA C4, thứ mà con trỏ cũ đóng băng vĩnh viễn. `duplicate_decided_at` khoá câu "đề này có
    trùng hay không" — `cluster_document` không tự đổi cụm của nó nữa. Nhưng nó KHÔNG khoá câu "cụm
    của nó tên gì": một cú `gop_cum` ở nơi khác vẫn kéo nó đi, vì gộp viết theo NHÃN.

    Nếu không thế thì một cụm ba người có một thành viên admin đã ký sẽ vĩnh viễn không gộp được vào
    cụm lớn hơn, và dữ liệu tách làm hai mảnh không ai nối lại được."""
    course_id, doc_a, ids = two_exam_docs
    bay_gio = datetime.now(timezone.utc)
    da_ky = await _seed_exam_doc(conn, course_id, _DE_GOC, uploaded_at=bay_gio)
    som_hon = await _seed_exam_doc(conn, course_id, _DE_KHAC,
                                   uploaded_at=bay_gio - 3 * _MOT_NGAY)
    ids += [da_ky, som_hon]
    await conn.execute(
        "INSERT INTO document_ocr (document_id, matched_document_id, is_duplicate_suspect, "
        "duplicate_decided_at) VALUES ($1, NULL, false, now())",
        da_ky,
    )

    # Máy chạy lại: KHÔNG được tự kéo nó vào cụm của doc_a dù hai bản giống hệt.
    await cluster_document(conn, da_ky)
    assert await conn.fetchval(
        "SELECT duplicate_group_id FROM documents WHERE id = $1", da_ky
    ) == da_ky

    # Nhưng một cú gộp từ nơi khác thì vẫn kéo được.
    await gop_cum(conn, da_ky, som_hon)
    assert await conn.fetchval(
        "SELECT duplicate_group_id FROM documents WHERE id = $1", da_ky
    ) == som_hon
    # …và lượt so trùng kế tiếp phải LÀM TƯƠI cờ nghi trùng theo cụm mới, không đứng yên.
    await cluster_document(conn, da_ky)
    assert await conn.fetchval(
        "SELECT is_duplicate_suspect FROM document_ocr WHERE document_id = $1", da_ky
    ) is True


# ── Đợt 19: khoá link ─────────────────────────────────────────────────────────


async def _seed_link(conn, course_id, url: str, *, uploaded_at, deleted: bool = False) -> uuid.UUID:
    """Một link đúng như routes/documents.py::upload_document ghi: không tệp, không content_hash, khoá
    tính bằng chính `link_key`."""
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, url, url_key, file_name, uploaded_at, deleted_at) "
        "VALUES ($1, $2, 'link', $3, $4, 'link', $5, $6)",
        doc_id, course_id, url, link_key(url), uploaded_at, uploaded_at if deleted else None,
    )
    return doc_id


async def test_same_link_key_forms_a_cluster(conn, two_exam_docs):
    """🚨 ĐƯỜNG VÀO CỤM THỨ HAI. Link không có tệp nên không có mã băm; trước Đợt 19 dev đã có 3 lần đăng
    lại đúng một đường chia sẻ mà không phép so nào bắt được.

    Cùng luật với bước hash: bản cũ ĐÃ GỠ và nằm ở MÔN KHÁC vẫn phải lộ, và không có phép đo nào để ghi
    `duplicate_score`."""
    course_id, _doc_a, ids = two_exam_docs
    mon_khac = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) <> 'g-gt1' ORDER BY id LIMIT 1"
    )
    bay_gio = datetime.now(timezone.utc)
    file_id = "1" + uuid.uuid4().hex   # mã riêng mỗi lượt: DB test sống qua nhiều lượt chạy
    cu = await _seed_link(conn, mon_khac, f"https://drive.google.com/file/d/{file_id}/view?usp=sharing",
                          uploaded_at=bay_gio - _MOT_NGAY, deleted=True)
    moi = await _seed_link(conn, course_id, f"https://drive.google.com/file/d/{file_id}/view?usp=drive_link",
                           uploaded_at=bay_gio)
    ids += [cu, moi]

    await cluster_document(conn, moi)

    assert await conn.fetchval("SELECT duplicate_group_id FROM documents WHERE id = $1", moi) == cu
    o = await conn.fetchrow(
        "SELECT duplicate_score, is_duplicate_suspect FROM document_ocr WHERE document_id = $1", moi
    )
    assert o["duplicate_score"] is None
    assert o["is_duplicate_suspect"] is True

    # Chạy lại (backfill, hay một đường gọi thứ hai) KHÔNG được tách cụm: khớp khoá link là "có khớp".
    await cluster_document(conn, moi)
    assert await conn.fetchval("SELECT duplicate_group_id FROM documents WHERE id = $1", moi) == cu


async def test_link_root_and_subpage_stay_apart(conn, two_exam_docs):
    """Trang chủ và trang con là hai khoá — máy không gộp, admin gộp tay bằng nút + nếu cần. Không khớp gì
    thì cũng không sinh dòng document_ocr rác."""
    course_id, _doc_a, ids = two_exam_docs
    bay_gio = datetime.now(timezone.utc)
    host = f"https://{uuid.uuid4().hex}.example.edu.vn"
    goc = await _seed_link(conn, course_id, f"{host}/", uploaded_at=bay_gio - _MOT_NGAY)
    con = await _seed_link(conn, course_id, f"{host}/subjects/mat2407-toi-uu-hoa", uploaded_at=bay_gio)
    ids += [goc, con]

    await cluster_document(conn, con)

    assert await conn.fetchval("SELECT duplicate_group_id FROM documents WHERE id = $1", con) == con
    assert await conn.fetchval("SELECT count(*) FROM document_ocr WHERE document_id = $1", con) == 0


# ── Đợt 19.1: backfill chỉ gộp trùng byte ─────────────────────────────────────


async def test_hash_only_backfill_merges_byte_twins_left_apart(conn, two_exam_docs):
    """`--hash-only` gộp các tệp trùng từng byte đang nằm ở hai cụm — ca có thật trên prod: tài liệu đăng
    trước 11/09/2026 chỉ vào cụm khi OCR xong, mà OCR lỗi thì nằm lẻ mãi — và KHÔNG chạy lượt Jaccard.

    `doc_a` của fixture giống hệt văn bản nhưng không có mã băm: chỉ lượt Jaccard mới gộp được nó, nên nó
    còn đứng một mình là bằng chứng lượt đó không chạy."""
    course_id, doc_a, ids = two_exam_docs
    bam = uuid.uuid4().hex * 2   # 64 ký tự, riêng mỗi lượt: DB test sống qua nhiều lượt chạy
    bay_gio = datetime.now(timezone.utc)
    som = await _seed_exam_doc(conn, course_id, _DE_GOC, uploaded_at=bay_gio - _MOT_NGAY, content_hash=bam)
    muon = await _seed_exam_doc(conn, course_id, _DE_GOC, uploaded_at=bay_gio, content_hash=bam)
    ids += [som, muon]

    await backfill_duplicate_signal._write_mode(conn, reset=False, hash_only=True)

    for doc_id, nhan in ((som, som), (muon, som), (doc_a, doc_a)):
        assert await conn.fetchval(
            "SELECT duplicate_group_id FROM documents WHERE id = $1", doc_id
        ) == nhan
