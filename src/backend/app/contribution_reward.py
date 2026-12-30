"""
SỔ THƯỞNG điểm-đóng-góp — ghi lại QUYẾT ĐỊNH CỦA ADMIN (xem migrations/local_056 cho ranh giới
nghiệp vụ 2 bảng: cấp vs tiêu, và local_064 cho cú lật của Đợt 11).

🚨 ĐỢT 11 (09/09/2026) ĐẢO CHIỀU MODULE NÀY. Trước đây nó tự cấp thưởng: `try_grant_for_document`
được gọi từ HAI đường độc lập (`ocr_trigger.claim_and_run` và `admin.approve_document`), cây quyết
định cứng nằm ngay trong file, và `UNIQUE(document_id)` + `ON CONFLICT DO NOTHING` là thứ giữ cho hai
đường đó không cấp hai lần. Cả ba thứ đã bị gỡ:

  · KHÔNG còn đường tự cấp nào. Token chỉ rời kho khi admin bấm duyệt VÀ gõ một con số.
  · Cây quyết định chuyển sang app/reward_rubric.py (thang điểm bốn trục) — ở đó là GỢI Ý, không phải
    phán quyết.
  · UNIQUE(document_id) đã bỏ: mỗi lượt quyết là MỘT DÒNG phần chênh, cộng dồn. Bất biến "một document
    có đúng một dòng grant" KHÔNG CÒN — xem danh sách nơi từng dựa vào nó trong local_064.

Còn lại ở đây đúng hai việc: cổng an toàn cuối cùng trước khi ghi sổ, và phép đọc sổ.
"""
import json
import logging
from decimal import Decimal
from typing import Optional
from uuid import UUID

import asyncpg

from . import ocr_quality
from .labeling import hieu_luc_sql

logger = logging.getLogger("app.reward")

# Loại tài liệu bị CHẶN PHÊ DUYỆT khi chưa duyệt xong OCR.
#
# 🚨 CHỈ 'exam'. Áp cho mọi loại là khoá cứng không duyệt được: `note`/`link`/`other` không nằm trong
# lượt quét OCR nào (xem app/ocr_scheduler.py) nên `content_ocr_status` của chúng ở 'pending' VĨNH
# VIỄN; còn giáo trình/slides chỉ được quét lúc 23:00 giờ VN nên luật đó sẽ giam hàng chờ tới đêm.
DOC_TYPES_CHAN_KHI_CHUA_OCR = ("exam",)

# Mã nào trong `chua_du_dieu_kien()` thật sự CHẶN nút Phê duyệt. Các mã còn lại chỉ là lời cảnh báo
# "duyệt thì duyệt được, nhưng không có ai để thưởng" — chặn luôn thì tài liệu import bằng script
# (uploaded_by NULL) sẽ vĩnh viễn không duyệt được, một ngõ cụt không có đường ra.
MA_CHAN_DUYET = ("ocr_chua_xong", "ocr_chua_sign_off")

# Cổng an toàn CUỐI CÙNG trước khi ghi một dòng thưởng. Đã co lại còn đúng các điều kiện CỨNG:
#   · deleted_at IS NULL        — không trả tiền cho tài liệu đã bị gỡ
#   · approval_status='approved'— tiền chỉ đi cùng quyết định duyệt
#   · uploaded_by IS NOT NULL   — sổ cần một người nhận (user_id NOT NULL)
#
# Ba điều kiện CŨ đã bỏ và lý do, để không ai "khôi phục cho chắc":
#   · doc_type='exam'           — tầng cơ chế nay mở cho mọi loại tài liệu (tầng GỢI Ý mở thêm ở Đợt 19).
#   · school_match='hus'        — xuống làm nhãn cảnh báo. Nó đo ra 'unclear' trên 18/101 đề thật;
#                                 để nó chặn tiền là phạt oan có hệ thống.
#   · content_ocr_status='done' — đã chặn ở tầng nút bấm (xem `chua_du_dieu_kien`), chặn lần nữa ở đây
#                                 chỉ tạo ra ca "admin bấm xong mà không có gì xảy ra, không báo gì".
_GATE_SQL = f"""
SELECT d.uploaded_by, d.uploaded_at, d.doc_type,
       {hieu_luc_sql("o", ("academic_year", "semester", "exam_type"))},
       -- 🚨 ĐẦU CỤM, không phải `document_ocr.matched_document_id` (Đợt 12.5). Cột
       -- contribution_reward_grants.duplicate_of_document_id là ẢNH CHỤP SỔ SÁCH lúc chi tiền, nên nó
       -- phải ghi DANH TÍNH ("bản gốc mà tài liệu này trùng vào"), còn `matched_document_id` chỉ là
       -- bằng chứng của phép so và có thể trỏ vào một bản ngang hàng chứ không phải bản gốc.
       (CASE WHEN d.duplicate_group_id = d.id THEN NULL ELSE d.duplicate_group_id END)
         AS duplicate_of_document_id
  FROM documents d
  LEFT JOIN document_ocr o ON o.document_id = d.id
 WHERE d.id = $1
   AND d.deleted_at IS NULL
   AND d.approval_status = 'approved'
   AND d.uploaded_by IS NOT NULL
"""

# Tổng CÒN HIỆU LỰC của một tài liệu — nền để tính phần chênh và để chặn hạ mức.
# `revoked_at IS NULL`: khoản đã thu hồi không tính là "đã cấp", nếu không thì sau khi thu hồi ta lại
# không cấp lại được cho tài liệu đó (mà ca đó có thật: huỷ duyệt nhầm rồi duyệt lại — Đợt 12/16).
_TONG_DA_CAP_SQL = """
SELECT coalesce(sum(granted_tokens), 0)::int
  FROM contribution_reward_grants
 WHERE document_id = $1 AND revoked_at IS NULL
"""

_INSERT_SQL = """
INSERT INTO contribution_reward_grants
  (document_id, user_id, granted_tokens, suggested_tokens, score, tags, approval_message,
   granted_by, duplicate_of_document_id, academic_year, semester, exam_type)
VALUES ($1, $2, $3, $4, $5, $6::jsonb, $7, $8, $9, $10, $11, $12)
RETURNING id
"""


# Thu hồi MỌI dòng còn hiệu lực của một tài liệu và CỘNG lại số ghi sổ — xem `revoke_active_grants`.
_REVOKE_ACTIVE_SQL = """
WITH thu_hoi AS (
  UPDATE contribution_reward_grants
     SET revoked_at = now(), revoked_by = $2, revoked_reason = $3
   WHERE document_id = $1 AND revoked_at IS NULL
  RETURNING granted_tokens
)
SELECT coalesce(sum(granted_tokens), 0)::int FROM thu_hoi
"""


async def revoke_active_grants(
    conn: asyncpg.Connection, document_id: UUID, *, revoked_by: UUID, reason: str
) -> int:
    """Thu hồi MỌI dòng sổ còn hiệu lực của một tài liệu; trả TỔNG GHI SỔ vừa thu hồi.

    Gọi TRONG transaction của route — thu hồi xong mà hạ tài liệu hỏng là lấy tiền của người ta trong
    khi tệp vẫn sống. Hai nơi gọi: `unapprove_document` (Đợt 9) và `reject_document` (Đợt 14 — chấp
    nhận kháng nghị có thể để lại một tài liệu 'pending' đang mang thưởng).

    `revoked_at IS NULL` ⇒ bấm hai lần không thu hồi chồng. KHÔNG có dòng nào khớp là HỢP LỆ, không
    phải lỗi: tài liệu có thể chưa từng được quyết thưởng.

    🚨 Từ Đợt 11 một tài liệu có NHIỀU dòng cộng dồn, nên câu UPDATE chạm mọi dòng còn hiệu lực và phải
    CỘNG chúng lại. `RETURNING granted_tokens` trần chỉ trả về dòng đầu tiên — admin sẽ thấy con số thu
    hồi nhỏ hơn sự thật mà không có gì báo sai.

    Số trả về là số thu hồi thật (Đợt 18.2): phần người đăng đã tiêu thành NỢ — số dư kho âm, trừ vào lần
    cấp sau rồi vào free-kỳ (xem app/budget.py::settle_reward_debt)."""
    return int(await conn.fetchval(_REVOKE_ACTIVE_SQL, document_id, revoked_by, reason) or 0)


async def tong_da_cap(conn: asyncpg.Connection, document_id: UUID) -> int:
    """Token CÒN HIỆU LỰC mà tài liệu này đã mang lại cho người đăng, cộng dồn mọi lượt quyết."""
    return int(await conn.fetchval(_TONG_DA_CAP_SQL, document_id) or 0)


def chua_du_dieu_kien(
    *, doc_type: str, deleted_at, uploaded_by, ocr_signoff: Optional[str], co_tag_trung: bool,
) -> list[str]:
    """Những điều kiện tài liệu này CHƯA đạt, dưới dạng MÃ ổn định (FE lo câu chữ, đúng nếp
    `duplicate`/`school_match`). Rỗng ⇒ duyệt và thưởng đều thông.

    Không phải mã nào cũng chặn nút — xem `MA_CHAN_DUYET`.

    🚨 CỐ Ý bỏ `approval_status` khỏi danh sách kiểm: hàm này phục vụ panel duyệt, nơi tài liệu còn
    đang 'pending' — chính cái admin sắp bấm. Kiểm nó ở đây thì mọi dòng trong hàng chờ đều báo "chưa
    đủ điều kiện", vô nghĩa.

    `co_tag_trung` là lối thoát CÓ CHỦ Ý cho luật OCR: bản trùng không cần duyệt OCR (chatbot không
    cần cùng một đề hai lần trong vector database), nên bắt admin duyệt OCR nó là bắt làm một việc vô
    ích rồi mới cho từ chối thưởng. Đây cũng chính là chỗ nối hai tab vốn không liên quan gì nhau."""
    thieu = []
    if deleted_at is not None:
        thieu.append("da_go")
    if uploaded_by is None:
        thieu.append("khong_ro_nguoi_dang")
    if doc_type in DOC_TYPES_CHAN_KHI_CHUA_OCR and not co_tag_trung:
        if ocr_signoff == ocr_quality.CHUA_OCR:
            thieu.append("ocr_chua_xong")
        elif ocr_signoff in (ocr_quality.CHUA_SIGN_OFF, ocr_quality.STALE):
            thieu.append("ocr_chua_sign_off")
    return thieu


def bi_chan_duyet(ma: list[str]) -> list[str]:
    """Lọc ra những mã thật sự chặn nút Phê duyệt. Backend và FE dùng CHUNG hàm ý này (FE đọc
    `MA_CHAN_DUYET` qua API `/approval/reward-rubric`) để hai bên không lệch nhau."""
    return [m for m in ma if m in MA_CHAN_DUYET]


async def ghi_quyet_dinh_thuong(
    conn: asyncpg.Connection,
    document_id: UUID,
    *,
    granted_tokens: int,
    suggested_tokens: Optional[int],
    score: Optional[float],
    tags: list[str],
    approval_message: Optional[str],
    granted_by: UUID,
) -> Optional[int]:
    """Ghi MỘT dòng sổ cho lượt quyết này. Trả về phần chênh đã ghi, hoặc None nếu tài liệu không qua
    `_GATE_SQL` (chưa duyệt / đã gỡ / không rõ người đăng — ba ca đều KHÔNG được có tiền).

    `granted_tokens` là TỔNG mà admin muốn tài liệu này mang lại, không phải phần thêm. Dòng ghi vào
    sổ là PHẦN CHÊNH so với tổng đã cấp, để `sum(granted_tokens)` ở app/budget.py::_KHO_CON_LAI_SQL
    (và mọi phép cộng khác) vẫn đúng mà không phải sửa gì.

    Chênh ÂM là lỗi lập trình, không phải ca nghiệp vụ: "không hạ mức đã cấp" phải chặn ở route với
    một câu trả lời 400 tử tế. Ở đây chỉ là lưới thứ hai.

    Chênh BẰNG 0 vẫn ghi: quyết định "0 token" của admin là một quyết định, và approval message của
    nó là căn cứ đối chứng cho kháng nghị (Đợt 14). Sổ chỉ ghi thêm, không ghi đè."""
    row = await conn.fetchrow(_GATE_SQL, document_id)
    if row is None:
        logger.info("reward.bo_qua document_id=%s: không qua gate ghi sổ", document_id)
        return None

    da_cap = await tong_da_cap(conn, document_id)
    chenh = granted_tokens - da_cap
    if chenh < 0:
        raise ValueError(
            f"không hạ được mức đã cấp: document_id={document_id} đã cấp {da_cap}, "
            f"yêu cầu {granted_tokens}"
        )

    # `score` là cột NUMERIC — asyncpg đòi Decimal, đưa float vào sẽ ném DataError ngay lúc ghi tiền.
    await conn.fetchrow(
        _INSERT_SQL,
        document_id, row["uploaded_by"], chenh, suggested_tokens,
        None if score is None else Decimal(str(score)),
        json.dumps(sorted(tags), ensure_ascii=False), approval_message, granted_by,
        row["duplicate_of_document_id"], row["academic_year"], row["semester"], row["exam_type"],
    )
    logger.info(
        "reward.granted document_id=%s chenh=%d tong=%d de_xuat=%s by=%s",
        document_id, chenh, granted_tokens, suggested_tokens, granted_by,
    )
    return chenh
