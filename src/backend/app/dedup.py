"""
So khớp văn bản OCR để phát hiện đề thi trùng lặp (khác lần chụp/scan cùng 1 tờ đề) — xem
migrations/local_049_exam_duplicate_signal.sql, local_066_duplicate_cluster.sql và
app/ocr_trigger.py::claim_and_run (nơi gọi cluster_document ngay sau khi OCR toàn văn ghi xong).

CỤM, KHÔNG PHẢI CON TRỎ (Đợt 12.5, 11/09/2026). Quan hệ trùng lặp nằm ở documents.duplicate_group_id:
mọi thành viên của một cụm mang CÙNG một nhãn, và nhãn đó luôn bằng id của ĐẦU CỤM (thành viên nộp
sớm nhất, hoà thì id nhỏ hơn). Ba hệ quả, mỗi cái xoá một bệnh của con trỏ cũ:
  · Không có tầng thứ hai vì lược đồ không biểu diễn được tầng thứ hai.
  · Chiều suy từ DỮ LIỆU (mốc nộp) chứ không từ thứ tự dòng lúc quét ứng viên.
  · Gộp là MỘT câu UPDATE theo nhãn, nên nó kéo theo cả những thành viên đang đi theo — không có
    cách nào bỏ sót một nhánh.
`document_ocr.matched_document_id` còn lại thuần BẰNG CHỨNG ("phép so đã đối chiếu tôi với đề nào"),
KHÔNG được đọc để suy ra quan hệ cụm.

BA ĐƯỜNG VÀO CỤM. Trùng khít TỪNG BYTE (documents.content_hash) tạo cụm THẲNG — không điểm, không
ngưỡng, không cần admin bấm, chạy được ngay lúc upload trước cả khi OCR xong, áp cho MỌI doc_type và
KHÔNG khoanh theo môn (đăng lại sang môn khác vẫn phải lộ). Trùng KHOÁ LINK (documents.url_key, Đợt 19)
là đường thứ hai, cùng luật với hash — link không có tệp nên không có mã băm, và khoá do app/link_key.py
tính là thứ duy nhất nhận ra một link đăng lại. Jaccard là đường thứ ba, chỉ cho 'exam'.
Đo trên kho thật 10/09/2026: 4/4 cặp vượt ngưỡng đều trùng hash, 0 cặp khác hash từng vượt ngưỡng —
nên tới giờ hash mới là thứ bắt được mọi cụm, còn Jaccard vẫn đang chờ ca đầu tiên của riêng nó.

Phép so Jaccard chỉ có nghĩa cho doc_type='exam' (loại duy nhất được OCR toàn văn ngay lúc upload —
book/slides dồn vào batch cuối ngày, xem app/ocr_scheduler.py). So khớp bằng Jaccard trên tập k-shingle TỪ (word
n-gram), KHÔNG dùng embedding ngữ nghĩa: đây là trùng lặp CHỮ (2 lần chụp cùng 1 tờ đề thật) chứ không
phải trùng Ý — embedding dễ báo nhầm 2 đề khác năm nhưng cùng dạng bài (vd cùng ra bài giới hạn/đạo hàm).

Lá chắn quan trọng nhất: MIN_SHINGLES. Học trực tiếp từ thất bại của ocr_fingerprint (migration 009),
vốn bị ngưng dùng để auto-ẩn vì "hay ẩn nhầm khi metadata OCR mỏng" — so khớp trên dữ liệu thưa/rỗng dễ
collide giả. Văn bản dưới ngưỡng này KHÔNG được đưa vào so sánh, ở CẢ HAI chiều.

HAI ĐẦU VÀO, LẤY SỐ CAO HƠN (Đợt 12, 10/09/2026): bản THÔ của MinerU (`document_content.markdown`) và
bản HIỆU LỰC sau khi admin dọn (`document_content.effective_text`, xem app/effective_text.py). Trước
đợt này chỉ có bản thô, nên vòng bù trừ mà nghiệp vụ trông đợi — đề chụp xấu thoát lưới, bị coi là đề
mới, admin vào dọn OCR, rồi so lại thì lộ ra bản trùng — chưa từng chạy được: công dọn của admin nằm ở
document_block_reviews/inserts và không đụng một byte nào vào markdown. Lấy MAX chứ không thay thế:
một trong hai bên có thể chưa từng được dọn (kho nhập bằng script), và bỏ phép thô đi là mất luôn mọi
cặp đã bắt được từ trước.

SUSPECT_THRESHOLD hiện là giá trị TẠM. Trước khi coi tính năng "xong", phải chạy
scripts/backfill_duplicate_signal.py --report-only trên corpus thật, soi bằng mắt phân bố điểm, rồi mới
chốt số chính thức — xem mục Calibration trong plan kỹ thuật. 🚨 Thêm phép so thứ hai sẽ ĐẨY phân bố
điểm lên (max của hai số không bao giờ nhỏ hơn số cũ), nên điểm đo trước Đợt 12 không so thẳng được
với điểm đo sau.
"""
import logging
import re
from typing import Optional
from uuid import UUID

import asyncpg

from .db import get_pool
from .labeling import norm_text

logger = logging.getLogger("app.dedup")

SHINGLE_K = 8            # số từ liên tiếp mỗi shingle
MIN_SHINGLES = 15        # ~22 từ — văn bản dưới ngưỡng này bị loại khỏi so sánh (cả 2 chiều)
SUSPECT_THRESHOLD = 0.5  # TẠM — xem mục Calibration trong plan trước khi chốt số chính thức

# Khoá advisory DÙNG CHUNG cho MỌI đường ghi cụm (so trùng tự động, quyết định của admin, script
# backfill). Xem `khoa_cum` cho lý do vì sao quy tắc chọn đầu cụm tất định vẫn chưa đủ.
_KHOA_CUM = 0x64656475705F636C

# Ký hiệu định dạng Markdown/MinerU (heading #, bảng |, in đậm *, code `, LaTeX $/$$) — bóc trước khi
# chuẩn hoá, tránh 2 đề khác nội dung nhưng cùng nhiều bảng/công thức bị đẩy similarity ảo lên vì trùng
# ký hiệu định dạng chứ không phải trùng chữ thật.
_MD_NOISE_RE = re.compile(r"[#|*`$]")


def normalize_for_match(markdown: str) -> str:
    """Chuẩn hoá markdown OCR để so khớp: bóc ký hiệu định dạng rồi tái dùng norm_text (bỏ dấu tiếng
    Việt, lowercase, gộp khoảng trắng — app/labeling.py, cùng phép chuẩn hoá dùng cho fingerprint())."""
    stripped = _MD_NOISE_RE.sub(" ", markdown or "")
    return norm_text(stripped)


def shingles(text: str, k: int = SHINGLE_K) -> set[str]:
    """Tập k-shingle từ (cửa sổ trượt k từ liên tiếp, nối bằng khoảng trắng). Văn bản ngắn hơn k từ
    → tập rỗng."""
    words = text.split()
    if len(words) < k:
        return set()
    return {" ".join(words[i:i + k]) for i in range(len(words) - k + 1)}


def jaccard(a: set[str], b: set[str]) -> float:
    """|a ∩ b| / |a ∪ b|. Một trong hai rỗng → 0.0 (không so sánh được, không phải "trùng tuyệt đối")."""
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _diem_mot_phep(a: set[str], b: set[str]) -> float:
    """Điểm của MỘT phép so, đã áp lá chắn MIN_SHINGLES cho CẢ HAI phía.

    Ngưỡng áp cho từng phép RIÊNG chứ không cho cặp tài liệu: một đề chụp xấu có thể có bản thô quá
    mỏng để tin (→ phép thô bỏ qua) nhưng bản hiệu lực do admin gõ lại thì đủ dài (→ phép hiệu lực
    vẫn chạy). Gộp ngưỡng lại là xoá đúng cái ca mà Đợt 12 sinh ra để cứu.

    Bên thiếu văn bản (chưa dọn, chưa OCR) rơi vào đây với tập rỗng và trả 0.0 — nên `max` của hai
    phép tự động lùi về phép còn lại, không cần nhánh if riêng."""
    if len(a) < MIN_SHINGLES or len(b) < MIN_SHINGLES:
        return 0.0
    return jaccard(a, b)


# ── Ghi cụm: BA hàm dưới đây là NƠI DUY NHẤT được phép sửa documents.duplicate_group_id ──────────


async def khoa_cum(conn: asyncpg.Connection) -> None:
    """Lấy khoá gộp cụm. PHẢI nằm trong một transaction — pg_advisory_xact_lock tự nhả lúc
    commit/rollback, nên không có đường rò khoá kể cả khi request ném lỗi giữa chừng.

    Quy tắc chọn đầu cụm là TẤT ĐỊNH (sớm nhất theo uploaded_at, hoà thì id nhỏ hơn), nên hai tiến
    trình gộp CÙNG MỘT CẶP cụm sẽ ra cùng một đáp án và không cần khoá. Ca ba cụm thì không: ở mức
    `read committed`, tiến trình đang chuyển cụm A sang Z KHÔNG nhìn thấy những dòng mà tiến trình
    kia sắp chuyển tới A, và kết quả là một nhãn trỏ vào đề đã thôi làm đầu cụm. Một khoá DÙNG CHUNG
    cho mọi đường ghi là cách rẻ nhất đóng ca đó: số lần gộp cực thấp (chỉ khi thật sự tìm ra bản
    trùng), nên hàng đợi ở đây không phải chỗ nghẽn.

    🚨 KHÔNG gọi trong đường request của người dùng thường (upload): xem
    routes/documents.py::upload_document, chỗ này chạy ở background task."""
    await conn.execute("SELECT pg_advisory_xact_lock($1)", _KHOA_CUM)


async def gop_cum(conn: asyncpg.Connection, nhan_a: UUID, nhan_b: UUID) -> UUID:
    """Gộp hai cụm, trả NHÃN SỐNG SÓT = id của đề nộp sớm nhất trong hợp hai cụm.

    MỘT câu UPDATE theo NHÃN, không theo đề: nó quét cả đề lẫn mọi thành viên đang mang nhãn đó, nên
    một cụm ba người bị kéo đi trọn vẹn trong đúng một lượt ghi. Đây là chỗ bệnh "chuỗi nhiều tầng"
    của con trỏ cũ chết hẳn — sau câu này không tồn tại dòng nào mang nhãn cũ nữa.

    Tất định: đáp án chỉ phụ thuộc DỮ LIỆU (mốc nộp), không phụ thuộc thứ tự chạy — gộp A trước B hay
    B trước A đều ra một nhãn, và backfill chạy lại lần thứ hai ra y hệt lần đầu."""
    if nhan_a == nhan_b:
        return nhan_a
    nhan_moi = await conn.fetchval(
        "SELECT id FROM documents WHERE duplicate_group_id = ANY($1::uuid[]) "
        "ORDER BY uploaded_at ASC, id ASC LIMIT 1",
        [nhan_a, nhan_b],
    )
    if nhan_moi is None:
        # Cả hai nhãn đều không còn dòng nào mang (chỉ xảy ra với nhãn đã cũ trong một vòng lặp gộp
        # nhiều bước) — không có gì để gộp.
        return nhan_a
    await conn.execute(
        "UPDATE documents SET duplicate_group_id = $1 "
        " WHERE duplicate_group_id = ANY($2::uuid[]) AND duplicate_group_id <> $1",
        nhan_moi, [nhan_a, nhan_b],
    )
    return nhan_moi


async def tach_khoi_cum(conn: asyncpg.Connection, document_id: UUID) -> None:
    """Trả một đề về cụm một mình.

    Đề đang ĐI THEO ⇒ chỉ mình nó rời đi, cụm cũ không đổi đầu.

    Đề đang LÀM ĐẦU CỤM ⇒ phần còn lại BẦU LẠI ĐẦU (đề nộp sớm thứ nhì), chứ KHÔNG vỡ cụm: những bản
    kia đã được xác nhận là trùng NHAU, và việc đầu cụm rời đi không nói gì về quan hệ giữa chúng.
    Đây là một quyết định nghiệp vụ có chủ ý, không phải luật tự nhiên — muốn vỡ hẳn cụm thì phải nói
    rõ, và đó là một lượt khác."""
    nhan = await conn.fetchval("SELECT duplicate_group_id FROM documents WHERE id = $1", document_id)
    if nhan is None:
        return
    if nhan != document_id:
        await conn.execute("UPDATE documents SET duplicate_group_id = id WHERE id = $1", document_id)
        return

    dau_moi = await conn.fetchval(
        "SELECT id FROM documents WHERE duplicate_group_id = $1 AND id <> $1 "
        "ORDER BY uploaded_at ASC, id ASC LIMIT 1",
        document_id,
    )
    if dau_moi is None:
        return   # cụm chỉ có mình tôi — vốn đã là cụm một mình, không có gì để tách
    await conn.execute(
        "UPDATE documents SET duplicate_group_id = $2 WHERE duplicate_group_id = $1 AND id <> $1",
        document_id, dau_moi,
    )


async def _nhan_cua(conn: asyncpg.Connection, document_id: UUID) -> Optional[UUID]:
    return await conn.fetchval("SELECT duplicate_group_id FROM documents WHERE id = $1", document_id)


async def find_best_duplicate(conn: asyncpg.Connection, document_id: UUID) -> Optional[tuple[UUID, float]]:
    """Tìm đề 'exam' giống văn bản OCR nhất với `document_id`, trong đám ứng viên đã OCR xong.

    🚨 ỨNG VIÊN LÀ MỌI THÀNH VIÊN, không chỉ đầu cụm (Đợt 12.5). Trước đợt này câu dưới còn vị từ
    `o2.duplicate_of_document_id IS NULL` để giữ bất biến "mỗi cụm sâu 1 cấp" — nay bất biến đó do
    chính lược đồ giữ, nên vị từ chỉ còn tác hại. Lý do ĐO ĐƯỢC: cùng một chuỗi byte, MinerU đọc lệch
    một dòng thì điểm rơi từ 1,0 xuống 0,9621; nếu bản đọc lệch đang làm đầu cụm thì bản sinh đôi
    hoàn hảo bị đem so với nó và mất điểm oan, trong khi bản khớp 1,0 nằm ngay trong cụm mà không
    được nhìn tới.

    Vùng ứng viên có HAI nhánh, cố ý không cùng phạm vi (xem câu SQL bên dưới cho lý do từng nhánh):
      (A) tài liệu CÒN SỐNG, khoanh theo course-pool (COALESCE(sync_group, id), khớp scope content_hash
          dedup ở routes/documents.py::list_documents) — hành vi có từ đầu, không đổi.
      (B) tài liệu ĐÃ BỊ GỠ nhưng TỪNG ĐƯỢC XUẤT BẢN, KHÔNG khoanh môn, và chỉ nhận bản đăng TRƯỚC.

    Mỗi ứng viên được chấm HAI lần — thô với thô, hiệu lực với hiệu lực — rồi lấy số cao hơn (xem
    docstring đầu tệp và `_diem_mot_phep`).

    Trả (id, score) nếu điểm cao nhất vượt SUSPECT_THRESHOLD; None nếu không có ứng viên nào đạt, hoặc
    CẢ HAI bản văn của chính `document_id` đều dưới MIN_SHINGLES (quá ngắn để so sánh đáng tin)."""
    row = await conn.fetchrow(
        """
        SELECT d.course_id, d.uploaded_at, dc.markdown, dc.effective_text
          FROM documents d
          JOIN document_content dc ON dc.document_id = d.id
         WHERE d.id = $1 AND d.doc_type = 'exam'
        """,
        document_id,
    )
    if row is None:
        return None

    my_raw = shingles(normalize_for_match(row["markdown"]))
    my_eff = shingles(normalize_for_match(row["effective_text"]))
    if len(my_raw) < MIN_SHINGLES and len(my_eff) < MIN_SHINGLES:
        return None

    # 🚨 Nhánh (B) là ĐỢT 10 (29/08/2026). Đợt 9 cho admin huỷ duyệt (đặt deleted_at + thu hồi grant),
    # nhưng vùng so khớp khi đó chỉ có tài liệu còn sống — nên kẻ vừa bị bắt chỉ cần CHỤP LẠI tờ đề
    # (khác byte ⇒ khác content_hash ⇒ đường hash ở bước 3 cũng không thấy) rồi đăng lại là được
    # thưởng lần nữa. Ba chi tiết dưới đây, mỗi cái chặn một đường lách — đừng gỡ cái nào:
    #
    #   · EXISTS chứ không LEFT JOIN (đổi ở Đợt 11, 09/09/2026): bản JOIN cũ AN TOÀN VỀ SỐ DÒNG NHỜ
    #     `document_id UUID NOT NULL UNIQUE` của local_056, mà ràng buộc đó đã bị gỡ ở local_064 —
    #     một tài liệu nay có nhiều dòng grant cộng dồn, và LEFT JOIN sẽ nhân bản ứng viên lên bấy
    #     nhiêu lần rồi tính Jaccard thừa, âm thầm. Ghi chú EPLAIN ANALYZE cũ ("EXISTS bị planner
    #     biến thành hashed SubPlan + Seq Scan, chậm hơn") NAY HẾT HIỆU LỰC vì nó đo trên chính cái
    #     index unique vừa mất; idx_reward_grants_document (local_064) là index thay thế.
    #
    #   · `d2.uploaded_at < $3` chỉ ở nhánh (B): nút "Chạy OCR ngay" re-OCR được cả tài liệu 'done'
    #     (routes/ocr.py::enqueue_ocr), và TỪ ĐỢT 12 còn thêm một đường chạy lại nữa — mỗi cú ký duyệt
    #     OCR (routes/ocr.py::signoff) cũng gọi lại cluster_document. Không có ràng buộc này
    #     thì một tài liệu LÀNH, ĐĂNG TRƯỚC, bị chạy lại vì lý do không liên quan sẽ bị gắn là bản
    #     trùng của thứ admin vừa gỡ vì gian lận — công cụ chống gian lận chỉ vào nạn nhân. Đợt 12 có
    #     thêm đường gỡ tự động và nút x của admin, nhưng cả hai đều là dọn HẬU QUẢ; ràng buộc này mới
    #     là thứ chặn nó xảy ra. Nhánh (A) cũng thiếu ràng buộc này, nhưng đó là lỗi CÓ SẴN: sửa sẽ
    #     lật cờ trên tài liệu hiện có, để đợt riêng.
    #
    #   · Nhánh (B) KHÔNG khoanh course-pool (quyết định người dùng 29/08/2026): khoanh thì kẻ vừa bị
    #     bắt chỉ cần chọn môn khác trong dropdown là thoát, tức cả tính năng thành hình thức. Số dòng
    #     nhánh này rất nhỏ (chỉ tài liệu đã bị hạ) nên chi phí Jaccard không đáng kể.
    #
    # `unapproved_at IS NOT NULL` (migration 063) là vị từ CHÍNH; nhánh grant là lưới đỡ cho grant có
    # TRƯỚC khi thêm cột. KHÔNG thêm `granted_tokens > 0` vào nhánh đó: từ Đợt 11 một quyết định
    # "0 token" CŨNG là một dòng sổ, và ở đây ta hỏi "tài liệu này từng qua tay admin chưa", không
    # phải "người đăng có được tiền không".
    candidates = await conn.fetch(
        """
        SELECT dc2.document_id, dc2.markdown, dc2.effective_text
          FROM documents d2
          JOIN document_content dc2 ON dc2.document_id = d2.id
         WHERE d2.doc_type = 'exam'
           AND d2.content_ocr_status = 'done' AND d2.id <> $1
           AND (
             (d2.deleted_at IS NULL
              AND d2.course_id IN (
                SELECT c2.id FROM courses c2
                 WHERE COALESCE(c2.sync_group, c2.id) =
                       (SELECT COALESCE(c.sync_group, c.id) FROM courses c WHERE c.id = $2)
              ))
             OR (d2.deleted_at IS NOT NULL
                 AND d2.uploaded_at < $3
                 AND (d2.unapproved_at IS NOT NULL
                      OR EXISTS (SELECT 1 FROM contribution_reward_grants g2
                                  WHERE g2.document_id = d2.id)))
           )
        """,
        document_id, row["course_id"], row["uploaded_at"],
    )

    best_id: Optional[UUID] = None
    best_score = 0.0
    for cand in candidates:
        score = max(
            _diem_mot_phep(my_raw, shingles(normalize_for_match(cand["markdown"]))),
            _diem_mot_phep(my_eff, shingles(normalize_for_match(cand["effective_text"]))),
        )
        if score > best_score:
            best_id, best_score = cand["document_id"], score

    if best_id is not None and best_score >= SUSPECT_THRESHOLD:
        return best_id, best_score
    return None


async def _log_neu_ban_da_duyet(conn: asyncpg.Connection, document_id: UUID, cu, moi) -> None:
    """Một DÒNG LOG RIÊNG khi NHÃN CỤM đổi trên tài liệu ĐÃ DUYỆT.

    Từ Đợt 12, so trùng chạy lại mỗi lần ký duyệt OCR — kể cả trên tài liệu đã vào thư viện và đã
    được trả tiền. Quyết định đã chốt: nhãn thì cập nhật, TIỀN THÌ KHÔNG tính lại (sổ thưởng
    append-only, không có đường hạ mức — xem app/contribution_reward.py). Nghĩa là sau lượt chạy này
    nhãn và khoản đã cấp có thể không còn khớp nhau, và dòng log này là BẰNG CHỨNG DUY NHẤT còn lại
    về việc đó — thứ mà đường kháng nghị của Đợt 14 sẽ cần để dựng lại chuyện đã xảy ra."""
    if cu == moi:
        return
    da_duyet = await conn.fetchval(
        "SELECT 1 FROM documents WHERE id = $1 AND approval_status = 'approved'", document_id
    )
    if da_duyet:
        logger.warning(
            "dedup.doi_con_tro_tren_ban_da_duyet document_id=%s cu=%s moi=%s — nhãn đã đổi, "
            "khoản đã cấp KHÔNG tính lại",
            document_id, cu, moi,
        )


async def cluster_document(conn: asyncpg.Connection, document_id: UUID) -> None:
    """Xếp một tài liệu vào đúng cụm trùng lặp của nó, rồi ghi lại BẰNG CHỨNG của phép so.

    BẢY BƯỚC, đúng thứ tự này, tất cả trong MỘT transaction:

      1. Lấy khoá gộp cụm (`khoa_cum`).
      2. Đọc dấu người quyết. `duplicate_decided_at` khác NULL ⇒ BỎ QUA bước 3-6, chỉ làm tươi lại
         cờ nghi trùng rồi ra. Dấu đó khoá câu "đề này có trùng hay không", KHÔNG khoá câu "cụm của
         nó tên gì" — một cú gộp cụm ở nơi khác vẫn kéo được nó đi, vì `gop_cum` viết theo NHÃN. Con
         trỏ cũ đóng băng vĩnh viễn cả hai câu, và đó là chỗ nó sai.
      3. HASH: mọi tài liệu cùng content_hash đều vào chung cụm. Không điểm, không ngưỡng, không lọc
         deleted_at, không khoanh môn, không phân biệt doc_type.
      4. KHOÁ LINK (Đợt 19): mọi tài liệu cùng url_key vào chung cụm — đúng luật của bước hash.
      5. JACCARD (chỉ 'exam', chỉ khi đã có document_content): gộp với cụm của bản khớp nhất.
      6. CHIỀU TÁCH: không khớp gì ở cả ba bước mà đang ĐI THEO một cụm do máy đặt ⇒ tách ra. Chỉ
         khi đang đi theo — đang LÀM ĐẦU một cụm có người theo thì việc tôi không tìm ra ai không nói
         gì về những bản đã tự gắn vào tôi.
      7. Ghi bằng chứng vào document_ocr.

    🚨 Bước hash và bước khoá link KHÔNG ghi `duplicate_score`. Hai bước đó không đi qua phép đo nào,
    nên mọi con số ở đó đều là số bịa — và chính chỗ TRỐNG đó là cách panel biết không được vẽ phần
    trăm. Đo trên kho
    thật: hai tệp giống hệt từng byte vẫn có thể chỉ đạt 0,9621 vì MinerU đọc cùng chuỗi byte ra hai
    kết quả khác nhau; in "96% giống" cho một cặp trùng khít là nói sai.

    UPSERT chứ không UPDATE: document_ocr chỉ có row khi auto-label lúc upload thành công (has_meta ở
    routes/documents.py) — đề OCR xong nhưng chưa có row (vd Gemini lỗi lúc upload) vẫn phải ghi được
    tín hiệu, không được âm thầm mất vì UPDATE 0 dòng."""
    async with conn.transaction():
        await khoa_cum(conn)

        row = await conn.fetchrow(
            """
            SELECT d.content_hash, d.url_key, d.doc_type, d.duplicate_group_id, o.duplicate_decided_at,
                   (o.document_id IS NOT NULL) AS co_row_ocr
              FROM documents d
              LEFT JOIN document_ocr o ON o.document_id = d.id
             WHERE d.id = $1
            """,
            document_id,
        )
        if row is None:
            return
        nhan_cu = row["duplicate_group_id"]

        # 🚨 DẤU NGƯỜI QUYẾT THẮNG PHÉP SO (Đợt 12). Đợt 11 vừa mở đường gỡ cờ đầu tiên của hệ thống,
        # còn Đợt 12 lại thêm một lời gọi hàm này ở routes/ocr.py::signoff — thiếu chốt chặn này thì
        # cú quyết tay của admin bị máy ghi đè ngay lần ký duyệt OCR kế tiếp, âm thầm.
        if row["duplicate_decided_at"] is not None:
            await conn.execute(
                "UPDATE document_ocr SET is_duplicate_suspect = $2 WHERE document_id = $1",
                document_id, nhan_cu != document_id,
            )
            return

        nhan = nhan_cu
        co_khop = False

        # 3. TRÙNG KHÍT TỪNG BYTE. Đọc nhãn HIỆN TẠI của từng bản (không cache lại từ câu trên): mỗi
        # vòng lặp `gop_cum` có thể vừa dán nhãn mới lên chính những dòng này.
        if row["content_hash"]:
            ban_sao = await conn.fetch(
                "SELECT id FROM documents WHERE content_hash = $1 AND id <> $2 ORDER BY uploaded_at, id",
                row["content_hash"], document_id,
            )
            for ban in ban_sao:
                nhan_ban = await _nhan_cua(conn, ban["id"])
                if nhan_ban is not None:
                    nhan = await gop_cum(conn, nhan, nhan_ban)
                    co_khop = True

        # 4. CÙNG KHOÁ LINK (Đợt 19). Cùng luật với bước hash, cùng lý do: một link đăng lại sau khi bị
        # từ chối hay tự gỡ, hay đăng sang môn khác, vẫn phải lộ. Khoá do app/link_key.py chuẩn hoá bảo
        # thủ (trang chủ và trang con là hai khoá), nên không có phép đo nào để in và nút tách cụm tắt.
        if row["url_key"]:
            cung_link = await conn.fetch(
                "SELECT id FROM documents WHERE url_key = $1 AND id <> $2 ORDER BY uploaded_at, id",
                row["url_key"], document_id,
            )
            for ban in cung_link:
                nhan_ban = await _nhan_cua(conn, ban["id"])
                if nhan_ban is not None:
                    nhan = await gop_cum(conn, nhan, nhan_ban)
                    co_khop = True

        # 5. JACCARD — `find_best_duplicate` tự trả None cho tài liệu không phải 'exam' hoặc chưa có
        # document_content, nên không cần nhánh if riêng ở đây.
        match = await find_best_duplicate(conn, document_id)
        if match is not None:
            dup_id, _score = match
            nhan_dich = await _nhan_cua(conn, dup_id)
            if nhan_dich is not None:
                nhan = await gop_cum(conn, nhan, nhan_dich)
            co_khop = True

        # 6. CHIỀU TÁCH (mở ở Đợt 12, giữ nguyên tinh thần). Trước đó hàm này chỉ biết ghi thêm, nên
        # một đề bị gắn cờ từ bản OCR thô tồi sẽ mang cờ đó cả sau khi admin dọn sạch và nó hết giống
        # bản kia. An toàn vì quyết định tay đã ra khỏi hàm ở trên: chỉ cờ DO MÁY ĐẶT mới bị gỡ.
        if not co_khop and nhan != document_id:
            await tach_khoi_cum(conn, document_id)
            nhan = document_id
            logger.info("dedup.tach_khoi_cum_tu_dong document_id=%s cu=%s", document_id, nhan_cu)

        # 7. BẰNG CHỨNG. `matched_document_id`/`duplicate_score` chỉ nói phép so đã đối chiếu tôi với
        # đề nào và ra bao nhiêu; danh tính cụm nằm ở documents.duplicate_group_id, không ở đây.
        #
        # Không khớp gì, không ở trong cụm nào, mà cũng CHƯA có dòng document_ocr ⇒ ra luôn. Ghi một
        # dòng toàn NULL cho mọi tài liệu là rác: document_ocr là bảng tín hiệu, "chưa có dòng" đã là
        # câu trả lời đúng. Có dòng sẵn thì vẫn phải ghi — đó là CHIỀU GỠ, nơi cờ do máy đặt trước đó
        # được dọn đi.
        if match is None and nhan == document_id and not row["co_row_ocr"]:
            return

        dup_id, score = match if match is not None else (None, None)
        await conn.execute(
            """
            INSERT INTO document_ocr (document_id, matched_document_id, duplicate_score, is_duplicate_suspect)
            VALUES ($1, $2, $3, $4)
            ON CONFLICT (document_id) DO UPDATE SET
              matched_document_id  = EXCLUDED.matched_document_id,
              duplicate_score      = EXCLUDED.duplicate_score,
              is_duplicate_suspect = EXCLUDED.is_duplicate_suspect
            """,
            document_id, dup_id, score, nhan != document_id,
        )
        await _log_neu_ban_da_duyet(conn, document_id, nhan_cu, nhan)


async def cluster_document_safe(document_id: UUID) -> None:
    """Wrapper an toàn cho FastAPI BackgroundTasks: KHÔNG BAO GIỜ raise ra ngoài — cùng pattern với
    ocr_trigger.trigger_ocr_safe và mailer.send_verification_email_safe.

    Đây là đường mà cụm HASH và cụm KHOÁ LINK hình thành ngay lúc upload, độc lập với việc OCR có chạy
    hay có lỗi (xem routes/documents.py::upload_document)."""
    try:
        pool = get_pool()
        async with pool.acquire() as conn:
            await cluster_document(conn, document_id)
    except Exception:
        logger.exception("dedup.cluster_document_safe document_id=%s: lỗi ngoài dự kiến (đã bị nuốt)",
                         document_id)
