import json
import logging
from typing import Optional
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel

from .. import academic_year, appeals, billing, chunk_embed_trigger, contribution_reward, dedup, labeling, reward_rubric
from ..auth import require_admin
from ..db import get_pool
from ..labeling import DUAL_FIELDS, hieu_luc_sql, norm_text

logger = logging.getLogger("app.admin")

# Mọi route admin tự động yêu cầu admin (require_admin ở cấp router): khách → 401, người dùng thường → 403.
router = APIRouter(prefix="/admin", dependencies=[Depends(require_admin)])

# Các loại tài liệu thực tế (khớp CHECK doc_type). Loại lạ (nếu có) gộp vào 'other'.
_DOC_TYPES = ("exam", "book", "slides", "note", "link", "other")


@router.get("/stats")
async def admin_stats():
    """Số liệu cho tab 'Tổng quan & Thống kê'. Đếm THÔ mọi bản ghi (không khử trùng content_hash)."""
    pool = get_pool()
    async with pool.acquire() as conn:
        total_users = await conn.fetchval("SELECT COUNT(*)::int FROM users")
        new_users_this_month = await conn.fetchval(
            "SELECT COUNT(*)::int FROM users WHERE created_at >= date_trunc('month', now())"
        )
        total_documents = await conn.fetchval("SELECT COUNT(*)::int FROM documents")
        new_documents_this_month = await conn.fetchval(
            "SELECT COUNT(*)::int FROM documents WHERE uploaded_at >= date_trunc('month', now())"
        )
        # Người đóng góp = số user phân biệt từng đăng ít nhất 1 tài liệu (COUNT DISTINCT tự bỏ bản ghi cũ
        # uploaded_by NULL).
        contributors = await conn.fetchval("SELECT COUNT(DISTINCT uploaded_by)::int FROM documents")

        # Phân bố theo loại tài liệu (mặc định 0 cho loại chưa có bản ghi).
        dist_rows = await conn.fetch("SELECT doc_type, COUNT(*)::int AS c FROM documents GROUP BY doc_type")
        doc_distribution = {t: 0 for t in _DOC_TYPES}
        for r in dist_rows:
            key = r["doc_type"] if r["doc_type"] in doc_distribution else "other"
            doc_distribution[key] += r["c"]

        # Tăng trưởng LŨY KẾ 12 tháng gần nhất: mỗi mốc đếm cộng dồn tới hết tháng đó (< đầu tháng kế).
        monthly_rows = await conn.fetch(
            """
            WITH months AS (
              SELECT generate_series(
                date_trunc('month', now()) - interval '11 months',
                date_trunc('month', now()),
                interval '1 month'
              ) AS m
            )
            SELECT
              'T' || to_char(m, 'FMMM')  AS month,
              to_char(m, 'MM/YYYY')      AS period,
              (SELECT COUNT(*)::int FROM users u
                 WHERE u.created_at < m + interval '1 month')                            AS users,
              (SELECT COUNT(*)::int FROM documents d
                 WHERE d.uploaded_at < m + interval '1 month' AND d.doc_type = 'exam')   AS exam,
              (SELECT COUNT(*)::int FROM documents d
                 WHERE d.uploaded_at < m + interval '1 month' AND d.doc_type = 'book')   AS book,
              (SELECT COUNT(*)::int FROM documents d
                 WHERE d.uploaded_at < m + interval '1 month' AND d.doc_type = 'slides') AS slides,
              (SELECT COUNT(*)::int FROM documents d
                 WHERE d.uploaded_at < m + interval '1 month' AND d.doc_type = 'note')   AS note,
              (SELECT COUNT(*)::int FROM documents d
                 WHERE d.uploaded_at < m + interval '1 month' AND d.doc_type = 'link')   AS link
            FROM months
            ORDER BY m
            """
        )

        # Top 10 người đóng góp theo số tài liệu đã đăng.
        top_rows = await conn.fetch(
            """
            SELECT u.id, u.display_name, u.alias, u.email, u.avatar_url,
                   COUNT(d.id)::int AS count
              FROM documents d
              JOIN users u ON u.id = d.uploaded_by
             GROUP BY u.id
             ORDER BY count DESC, u.display_name
             LIMIT 10
            """
        )

    top_contributors = [
        {
            "id": str(r["id"]),
            "name": r["display_name"],
            # username phụ: ưu tiên bí danh người tự đặt, rỗng thì phần trước @ của email.
            "username": (
                r["alias"].strip()
                if r["alias"] and r["alias"].strip()
                else (r["email"].split("@", 1)[0] if r["email"] else "")
            ),
            "avatar": r["avatar_url"],
            "count": r["count"],
        }
        for r in top_rows
    ]

    return {
        "total_users": total_users,
        "new_users_this_month": new_users_this_month,
        "total_documents": total_documents,
        "new_documents_this_month": new_documents_this_month,
        "contributors": contributors,
        "user_distribution": {
            "contributed": contributors,
            "not_contributed": max(total_users - contributors, 0),
        },
        "doc_distribution": doc_distribution,
        "monthly": [dict(r) for r in monthly_rows],
        "top_contributors": top_contributors,
    }


@router.get("/billing")
async def billing_report(term: Optional[str] = None):
    """Tab "Quota & Chi phí" (Đợt 18) — CHỈ ĐỌC ba sổ token. `term` = ngày đầu kỳ ngân sách
    (YYYY-MM-DD), bỏ trống là kỳ hiện tại. Định nghĩa từng con số nằm ở app/billing.py."""
    today = billing.today_vn()
    try:
        term_start = billing.parse_term(term, today)
    except ValueError as e:
        raise HTTPException(400, str(e))
    async with get_pool().acquire() as conn:
        return await billing.build_report(conn, term_start, today)


# ── Khối "Thưởng" trên panel duyệt (Đợt 11, 09/09/2026) ───────────────────────────────
# Trước Đợt 11 khối này chỉ BÁO TRƯỚC một khoản chi mà backend sắp tự quyết. Nay chính nó là chỗ
# admin RA QUYẾT ĐỊNH: bốn trục nhãn, mức đề xuất do app/reward_rubric.py tính, mức thực cấp do admin
# gõ. Backend vẫn là nơi tính con số đề xuất — xem `reward_preview` bên dưới.
#
# 🚨 MỘT câu duy nhất cho cả cụm (Đợt 12.5). Trước đợt này panel dựng danh sách trùng từ BA nguồn
# rời — `trung_hash` (trùng byte), `duplicate` (con trỏ Jaccard) và `duplicate_nguoc` (chiều ngược) —
# rồi FE tự gộp lại trong đầu. Đó chính là thứ người dùng báo: trong một cụm ba tệp giống hệt nhau
# chỉ một hàng có nút gỡ, vì hàng kia đến từ đường hash còn hàng này đến từ đường OCR. Nay quan hệ
# nằm ở documents.duplicate_group_id nên chỉ còn một câu, và cụm KHÔNG CÓ CHIỀU.
#
# 🚨 KHÔNG lọc deleted_at — CHÍNH CHỖ ĐÓ là điểm mù cần soi: vòng "đăng bản nháp → tự gỡ → đăng lại"
# không đi qua lưới nào khác. Không khoanh theo môn/bộ: đăng lại sang môn khác vẫn phải lộ.
#
# 🚨 EXISTS chứ không LEFT JOIN (Đợt 11): local_064 đã bỏ UNIQUE(document_id), một tài liệu nay có
# nhiều dòng grant cộng dồn và JOIN sẽ nhân bản danh sách thành viên.
#
# `image_path` (Đợt 12): mỗi hàng trong panel là một LINK mở tab mới sang tệp gốc. Admin xác minh hai
# đề có phải cùng một tờ hay không bằng cách nhìn HAI FILE RAW, không phải bằng cách đọc văn bản OCR
# — OCR chỉ là phương tiện để máy nghi ngờ. `/files` là mount tĩnh trần, KHÔNG lọc `deleted_at`, nên
# tệp của bản đã gỡ mềm vẫn mở được bình thường.
#
# `qua_hash` quyết định panel có được vẽ phần trăm hay không: thành viên vào cụm bằng mã băm KHÔNG có
# phép đo nào, và con số Jaccard ở đó từng nói sai (0,9621 trên hai tệp giống hệt từng byte, vì
# MinerU đọc cùng chuỗi byte ra hai kết quả khác nhau).
#
# `url` + `url_key` (Đợt 19): thành viên là link thì không có tệp để mở — hàng đó mở chính đường link,
# và `qua_link` nói nó vào cụm vì cùng khoá link (app/link_key.py), cũng không có phép đo nào.
#
# `counts_for_freshness` (Đợt 19.1): bản này có được làm MỐC ĐỘ MỚI cho các bản đăng sau nó hay không —
# xem `_freshness_anchor`. Được tính khi CÒN SỐNG, hoặc khi TỪNG XUẤT BẢN: đã duyệt, mang dấu
# `unapproved_at`, hoặc có dòng sổ bất kỳ (vị từ "từng xuất bản" của `reject_document`, cũng là vị từ
# nhánh (B) của dedup.find_best_duplicate). Bị loại là bản ĐÃ GỠ KHI CHƯA TỪNG XUẤT BẢN: chủ tự gỡ lúc
# chờ duyệt, hoặc bị từ chối khi đang chờ. Ca thật trên prod (18/09/2026): một người đăng rồi gỡ từng
# chương giáo trình, người khác đăng lại đúng các tệp đó — không lúc nào hai bản cùng sống, kho chưa
# từng có chương nào, mà luật cũ vẫn chấm bản sau là "đã có trong kho", đề xuất 0.
# 🚨 Vế `approved` KHÔNG thừa: giáo trình duyệt trước Đợt 11 không có dòng sổ nào, và chủ vẫn tự gỡ
# được nó (documents.py::_SELF_REMOVAL_LOCK_SQL chỉ khoá đề thi đã duyệt) — bản đó từng nằm trong kho.
_COT_THANH_VIEN_CUM = """
       d.id, d.file_name, d.approval_status, d.image_path, d.content_hash, d.url, d.url_key,
       d.duplicate_group_id, d.uploaded_at,
       (d.deleted_at IS NOT NULL)     AS da_go,
       (d.id = d.duplicate_group_id)  AS la_dau_cum,
       (d.deleted_at IS NULL OR d.approval_status = 'approved' OR d.unapproved_at IS NOT NULL
        OR EXISTS (SELECT 1 FROM contribution_reward_grants g WHERE g.document_id = d.id))
                                      AS counts_for_freshness,
       o.matched_document_id, o.duplicate_score,
       -- `da_tung_thuong` giữ NGHĨA LỊCH SỬ (đã từng được cấp TIỀN), KỂ CẢ khi khoản đó sau này bị thu
       -- hồi: cảnh báo "duyệt tiếp là thưởng lần nữa cho cùng một tệp" vẫn đúng. `thuong_da_thu_hoi`
       -- (Đợt 9) là cờ RIÊNG để panel không bị đọc thành "người đó đang giữ tiền".
       -- `granted_tokens > 0` (Đợt 11): từ nay một quyết định "0 token" cũng là một dòng sổ, mà nó là
       -- lời từ chối thưởng — đếm nó vào đây thì cảnh báo sẽ bật cho đúng cái ca admin vừa chặn.
       EXISTS (SELECT 1 FROM contribution_reward_grants g
                WHERE g.document_id = d.id AND g.granted_tokens > 0)          AS da_tung_thuong,
       EXISTS (SELECT 1 FROM contribution_reward_grants g
                WHERE g.document_id = d.id AND g.granted_tokens > 0
                  AND g.revoked_at IS NOT NULL)                               AS thuong_da_thu_hoi
"""

# 🚨 HAI NHÁNH OR, cố ý, để cả hai đều đi được index. `idx_documents_duplicate_group` (migration 066)
# là index BỘ PHẬN, chỉ phủ thành viên ĐANG ĐI THEO (duplicate_group_id <> id) — đại đa số dòng là
# cụm một mình và không ai tra chúng qua nhãn. Nhánh thứ hai gom nốt ĐẦU CỤM qua khoá chính. Viết
# gộp thành `duplicate_group_id = ANY(...)` trần thì planner không chứng minh được vị từ bộ phận và
# rơi xuống quét bảng.
_THANH_VIEN_CUM_SQL = f"""
SELECT {_COT_THANH_VIEN_CUM}
  FROM documents d
  LEFT JOIN document_ocr o ON o.document_id = d.id
 WHERE (d.duplicate_group_id = ANY($1::uuid[]) AND d.duplicate_group_id <> d.id)
    OR d.id = ANY($1::uuid[])
 ORDER BY d.uploaded_at, d.id
"""


# Trạng thái duyệt OCR của một tài liệu, dựng thẳng trong SQL — cùng ba nhánh mà routes/ocr.py dùng
# cho cột `review_rank`/`signoff_stale` của tab Duyệt OCR. Hai chỗ phải kể CÙNG một câu chuyện, nếu
# không admin bị chặn ở tab này vì một lý do mà tab kia bảo là đã xong.
_OCR_SIGNOFF_SQL = """
       CASE
         WHEN dc.blocks IS NULL              THEN 'chua_ocr'
         WHEN dc.reviewed_at IS NULL         THEN 'chua_sign_off'
         WHEN dc.reviewed_blocks_hash IS DISTINCT FROM md5(dc.blocks::text) THEN 'stale'
         ELSE 'xong'
       END AS ocr_signoff
"""

# Một tài liệu cho đường QUYẾT ĐỊNH (preview + approve) — đủ mọi tín hiệu để dựng lại tag gợi ý và
# chấm điểm, trong đúng MỘT câu.
_DOC_QUYET_SQL = f"""
SELECT d.id, d.doc_type, d.uploaded_by, d.uploaded_at, d.deleted_at, d.approval_status,
       {hieu_luc_sql("o", ("academic_year", "semester", "exam_type"))},
       -- Lớp `_user` thô: `_tags_goi_y` đọc nó để biết NGƯỜI ĐĂNG đã đổi trường nào (nhãn
       -- `da_doi_goi_y_ai`). Nhờ có nó, cùng một hàm chạy được cho cả danh sách duyệt lẫn
       -- đường một-tài-liệu, không phải hai bản sao của cùng phép tính.
       {", ".join(f"o.{f}_user AS user_{f}" for f in DUAL_FIELDS)},
       d.content_hash, d.url_key, d.duplicate_group_id,
       o.matched_document_id, o.duplicate_score, o.duplicate_decided_at,
       {_OCR_SIGNOFF_SQL}
  FROM documents d
  LEFT JOIN document_ocr o ON o.document_id = d.id
  LEFT JOIN document_content dc ON dc.document_id = d.id
 WHERE d.id = $1
"""


def _file_url(image_path: Optional[str]) -> Optional[str]:
    """Đường mở tệp gốc — đúng công thức mà list_feed (routes/documents.py) và khối tài liệu chính của
    endpoint này đã dùng. Gom lại một chỗ vì từ Đợt 12 có tới ba khối cần nó (tài liệu đang duyệt,
    danh sách trùng hash, con trỏ trùng)."""
    return ("/files/" + quote(image_path, safe="/")) if image_path else None


def _freshness_anchor(doc_id, uploaded_at, members):
    """MỐC ĐỘ MỚI của một tài liệu (Đợt 19.1): thành viên SỚM NHẤT trong cụm vừa đăng trước nó, vừa
    được tính (`counts_for_freshness`). None ⇒ nó là bản đăng đầu tiên.

    Khác ĐẦU CỤM, có chủ ý. Đầu cụm là danh tính cụm, luôn là bản nộp sớm nhất kể cả khi bản đó đã gỡ
    lúc chưa từng xuất bản. Độ mới thì hỏi "kho đã từng có tài liệu này chưa" — một bản chưa ai duyệt
    rồi bị gỡ thì chưa từng nằm trong kho. Cửa sổ 24h của đề thi cũng đo từ mốc này, không từ đầu cụm.

    `members` phải xếp theo `(uploaded_at, id)` như `_THANH_VIEN_CUM_SQL`. So bằng cặp
    `(uploaded_at, str(id))`: chuỗi UUID chuẩn xếp đúng thứ tự byte của Postgres, nên hai bản nộp cùng
    một micro giây vẫn xếp y như câu SQL."""
    me = (uploaded_at, str(doc_id))
    for m in members:
        if (m["uploaded_at"], str(m["id"])) >= me:
            return None
        if m["counts_for_freshness"]:
            return m
    return None


def _freshness_code(row, members) -> Optional[str]:
    """Mã trục độ mới của `row` trong cụm `members`, qua đúng hàm mà tag gợi ý dùng — cho hai đường
    quyết định (xem trước, phê duyệt). Đề thi đo cửa sổ 24h từ mốc độ mới, loại mới chỉ hỏi có mốc hay
    không (Đợt 19), loại `other` ⇒ None.

    🚨 `members` phải là cụm SAU cú gộp/tách đang xét, không phải cụm cũ trong `row`: gộp vào một cụm
    khác là đổi luôn mốc, và một bản trùng nộp cách đó nửa năm vẫn ra 'trong 24h' nếu đo với mốc cũ."""
    anchor = _freshness_anchor(row["id"], row["uploaded_at"], members)
    return reward_rubric.freshness_tag(
        row["doc_type"],
        anchor["id"] if anchor else None,
        anchor["uploaded_at"] if anchor else None,
        row["uploaded_at"],
    )


def _khoi_cum_tu_rows(r, thanh_vien) -> dict:
    """Khối `cum_trung` cho MỘT tài liệu: mọi thành viên khác trong cụm của nó, đã kèm đủ cờ để panel
    vẽ bằng đúng MỘT nhánh render.

    🚨 QUY TẮC VẼ PHẦN TRĂM, và đây là chỗ dễ nói sai nhất. Con số chỉ được in khi có một PHÉP ĐO
    THẬT giữa ĐÚNG CẶP đang hiển thị:
      · vào cụm bằng mã băm ⇒ KHÔNG số. Trùng byte không đi qua phép đo nào, và số Jaccard ở đó từng
        nói sai — 0,9621 trên hai tệp giống hệt từng byte, vì MinerU đọc cùng chuỗi byte ra hai kết
        quả khác nhau. Panel gắn nhãn "trùng khít từng byte", nhãn đó nói mạnh hơn mọi con số.
      · vào cụm bằng khoá link (Đợt 19) ⇒ KHÔNG số, cùng lý do.
      · tôi đã so với chính bản này (`matched_document_id` của tôi trỏ vào nó) ⇒ in điểm của tôi;
      · bản này đã so với chính tôi ⇒ in điểm của nó;
      · còn lại ⇒ KHÔNG số. Cùng cụm không có nghĩa là đã có ai đo cặp này — hai bản có thể vào chung
        cụm qua một thành viên thứ ba, và mượn điểm của cặp khác là in ra một con số chưa ai tính."""
    ds = []
    for m in thanh_vien:
        if m["id"] == r["id"]:
            continue
        qua_hash = m["content_hash"] is not None and m["content_hash"] == r["content_hash"]
        qua_link = m["url_key"] is not None and m["url_key"] == r["url_key"]
        if qua_hash or qua_link:
            score = None
        elif r["matched_document_id"] == m["id"]:
            score = r["duplicate_score"]
        elif m["matched_document_id"] == r["id"]:
            score = m["duplicate_score"]
        else:
            score = None
        ds.append({
            "id": str(m["id"]),
            "file_name": m["file_name"],
            "approval_status": m["approval_status"],
            "da_go": m["da_go"],
            "la_dau_cum": m["la_dau_cum"],
            # Đợt 19.1: đã gỡ khi chưa từng xuất bản — vẫn là thành viên (huy hiệu "Nghi trùng", nút
            # Tách vẫn theo nó), nhưng không làm mốc độ mới cho ai. Xem `_freshness_anchor`.
            "khong_tinh_do_moi": not m["counts_for_freshness"],
            "qua_hash": qua_hash,
            "qua_link": qua_link,
            "score": score,
            "da_tung_thuong": m["da_tung_thuong"],
            "thuong_da_thu_hoi": m["thuong_da_thu_hoi"],
            "image_url": _file_url(m["image_path"]),
            "url": m["url"],
        })
    return {
        "members": ds,
        "toi_la_dau_cum": r["duplicate_group_id"] == r["id"],
        # Không có mốc độ mới ⇒ tài liệu đang mở tính là bản đăng đầu tiên (Đợt 19.1), kể cả khi nó không
        # làm đầu cụm: mọi bản nộp trước nó đều đã gỡ khi chưa từng xuất bản. Panel đọc cờ này để giải
        # thích vì sao một bản đứng sau đầu cụm vẫn "Chưa có trong kho".
        "tinh_la_ban_dau": _freshness_anchor(r["id"], r["uploaded_at"], thanh_vien) is None,
        # Có bản trùng byte trong cụm ⇒ nút "Tách khỏi cụm" phải TẮT: trùng khít từng byte là sự thật
        # tính thẳng từ mã băm hai tệp, không có cờ nào để xoá và lượt so kế tiếp sẽ gộp lại ngay.
        "co_ban_trung_byte": any(x["qua_hash"] for x in ds),
        # Cùng lý do cho khoá link (Đợt 19): hai đường link cùng khoá là sự thật tính từ chính URL.
        "co_ban_trung_link": any(x["qua_link"] for x in ds),
    }


def _tags_goi_y(r, anchor) -> tuple[list[str], list[str]]:
    """(tag máy tick sẵn, tên các trường người đăng đã sửa đè lên gợi ý AI).

    Đề thi: độ mới, metadata, và `da_doi_goi_y_ai`. Giáo trình/slides/notes/link (Đợt 19): CHỈ nhãn độ
    mới — không tín hiệu nào nhìn được chất lượng bản tài liệu hay mức hữu ích — và không có trường nào
    để "đã đổi". Loại `other`: rỗng.

    `anchor` là mốc độ mới của `r` (`_freshness_anchor`), None khi `r` là bản đăng đầu tiên.

    `*_user IS NOT NULL` đúng bằng "người dùng đã đổi gợi ý của Gemini": lớp _user chỉ được ghi khi
    giá trị KHÁC lớp _ocr (xem routes/documents.py::upload_document). Nhãn này KHÔNG tính điểm — nó
    chỉ trỏ cho admin chỗ cần đối chiếu với tờ đề."""
    tags = reward_rubric.suggested_tags(
        r["doc_type"],
        dau_cum_id=anchor["id"] if anchor else None,
        dau_cum_uploaded_at=anchor["uploaded_at"] if anchor else None,
        uploaded_at=r["uploaded_at"],
        academic_year_val=r["academic_year"],
        semester=r["semester"],
        exam_type=r["exam_type"],
    )
    if r["doc_type"] != "exam":
        return sorted(tags), []
    truong_da_doi = [f for f in DUAL_FIELDS if r[f"user_{f}"] is not None]
    if truong_da_doi:
        tags.add("da_doi_goi_y_ai")
    return sorted(tags), truong_da_doi


async def _khoi_thuong(conn, rows, status: str) -> dict:
    """{document_id: khối `thuong`} cho MỌI doc_type.

    Đợt 11 mở TẦNG CƠ CHẾ (sổ cộng dồn, mức thực cấp, approval message, không hạ mức) cho mọi loại tài
    liệu; Đợt 19 mở TẦNG GỢI Ý (nhãn máy tick, mức đề xuất) cho giáo trình, slides, notes/code và link,
    mỗi loại theo thang của nó (app/reward_rubric.py::CATALOG_BY_DOC_TYPE). Riêng `other` vẫn trả
    `du_kien: null` — "chưa có thang", và luật "bắt buộc giải thích khi lệch" không đòi hỏi gì ở nó.

    `du_kien` chỉ tính cho tab 'pending' — đó cũng là thứ chặn chi phí: tab 'approved' có hàng trăm
    dòng và với chúng `da_cap` (số THẬT đã cấp) mới là sự thật, dự đoán là vô nghĩa."""
    nhan = sorted({r["duplicate_group_id"] for r in rows})
    theo_nhan: dict = {}
    if nhan:
        for t in await conn.fetch(_THANH_VIEN_CUM_SQL, nhan):
            theo_nhan.setdefault(t["duplicate_group_id"], []).append(t)

    ket = {}
    for r in rows:
        thanh_vien = theo_nhan.get(r["duplicate_group_id"], [])
        tags_goi_y, truong_da_doi = _tags_goi_y(
            r, _freshness_anchor(r["id"], r["uploaded_at"], thanh_vien)
        )

        co_tag_trung = bool(set(tags_goi_y) & reward_rubric.TAGS_TRUNG)
        thieu = contribution_reward.chua_du_dieu_kien(
            doc_type=r["doc_type"],
            deleted_at=r["deleted_at"],
            uploaded_by=r["uploaded_by_id"],
            ocr_signoff=r["ocr_signoff"],
            co_tag_trung=co_tag_trung,
        )

        du_kien = None
        if r["doc_type"] in reward_rubric.DOC_TYPES_CO_DE_XUAT and status == "pending":
            diem, breakdown = reward_rubric.score_tags(r["doc_type"], tags_goi_y)
            du_kien = {
                "score": diem,
                "tokens": reward_rubric.suggested_tokens(r["doc_type"], diem),
                "breakdown": breakdown,
            }

        # Nhiều dòng grant cộng dồn (local_064) ⇒ khối này là TỔNG, không phải một dòng. `tong_ghi_so`
        # gồm cả khoản đã thu hồi (nghĩa lịch sử), `con_hieu_luc` là số người đăng đang thật sự giữ.
        ket[r["id"]] = {
            "da_cap": (
                {
                    "tong_ghi_so": r["tong_ghi_so"],
                    "con_hieu_luc": r["con_hieu_luc"],
                    "so_luot": r["so_luot"],
                    "co_thu_hoi": r["co_thu_hoi"],
                    "lan_cuoi_at": r["lan_cuoi_at"].isoformat() if r["lan_cuoi_at"] else None,
                    "lich_su": json.loads(r["lich_su"]) if r["lich_su"] else [],
                }
                if r["so_luot"] else None
            ),
            "du_kien": du_kien,
            "tags_goi_y": tags_goi_y,
            "truong_da_doi": truong_da_doi,
            "ocr_signoff": r["ocr_signoff"],
            "chua_du_dieu_kien": thieu,
            "chan_duyet": contribution_reward.bi_chan_duyet(thieu),
            "cum_trung": _khoi_cum_tu_rows(r, thanh_vien),
        }
    return ket


class RejectApprovalBody(BaseModel):
    reason: str


# Mọi thư kháng nghị của các tài liệu đang liệt kê (Đợt 14), cũ trước mới sau. MỘT câu cho cả trang —
# tab 'approved' có hàng trăm dòng, hỏi từng tài liệu là hàng trăm vòng khứ hồi.
_APPEALS_OF_DOCUMENTS_SQL = """
SELECT a.id, a.document_id, a.subject, a.body, a.snapshot, a.created_at,
       a.outcome, a.reply, a.answered_at, u.display_name AS answered_by_name
  FROM document_appeals a
  LEFT JOIN users u ON u.id = a.answered_by
 WHERE a.document_id = ANY($1::uuid[])
 ORDER BY a.created_at ASC
"""


def _appeal_for_admin(a) -> dict:
    """Một thư như admin đọc: thư, THẺ người gửi đã thấy lúc gửi, và câu trả lời nếu đã có.

    Khác bản cho người đóng góp (routes/contributions.py::_letter_for_contributor) đúng hai trường:
    `snapshot` (admin phải đọc thư cạnh đúng quyết định bị kiện, không phải trạng thái hiện tại) và
    `replied_by` (tên admin thật — chỉ admin thấy; người đóng góp chỉ thấy "ADMIN Somethink")."""
    raw = a["snapshot"]
    return {
        "id": str(a["id"]),
        "subject": a["subject"],
        "body": a["body"],
        "snapshot": json.loads(raw) if isinstance(raw, str) else raw,
        "sent_at": a["created_at"].isoformat(),
        "outcome": a["outcome"],
        "reply": a["reply"],
        "replied_at": a["answered_at"].isoformat() if a["answered_at"] else None,
        "replied_by": a["answered_by_name"],
    }


@router.get("/approval/documents")
async def list_approval_documents(status: str = "pending"):
    """Danh sách tài liệu cho tab 'Phê duyệt Tài liệu' — gate 'admin xác nhận tay' cho việc tính điểm
    đóng góp sau này (CHƯA làm ở đây, chỉ ghi trạng thái duyệt — xem migration local_055).

    Metadata theo đúng 2 nhánh đã dùng ở routes/documents.py (dòng ~452-470): 'exam' đọc document_ocr
    2 lớp (COALESCE user, ocr theo DUAL_FIELDS); loại khác đọc documents.metadata (bỏ khoá 'autofill').
    Kèm duplicate/school_match (chỉ có ở 'exam') để admin thấy 2 cờ này ngay lúc quyết định — đúng cột
    đã dùng ở routes/ocr.py::list_ocr_documents.

    Cũng kèm description/image_url/url/course (chốt 24/08/2026, đúng công thức list_feed ở
    routes/documents.py:340-352/587-602) — trước đây thiếu hẳn nên admin duyệt mà không mở được file/
    link thật để kiểm tra, cũng không biết tài liệu đang đăng vào môn nào.

    `status='appeal'` (Đợt 14) là HỘP THƯ KHÁNG NGHỊ: tài liệu có thư đang mở, BẤT KỂ trạng thái duyệt —
    đề đã duyệt, bị từ chối hay bị gỡ nằm chung một chỗ, thư mở cũ nhất lên đầu. Mọi view đều kèm
    `appeals[]` (cả thư đã trả lời), để tài liệu về hàng chờ sau khi được chấp nhận vẫn mang theo lý do
    nó quay về."""
    if status not in ("pending", "approved", "rejected", "appeal"):
        raise HTTPException(400, "status không hợp lệ")

    if status == "appeal":
        where_sql = (
            "EXISTS (SELECT 1 FROM document_appeals a "
            "WHERE a.document_id = d.id AND a.answered_at IS NULL)"
        )
        # Scalar subquery an toàn: uq_document_appeals_open bảo đảm mỗi tài liệu ≤ 1 thư đang mở.
        order_sql = (
            "(SELECT a.created_at FROM document_appeals a "
            "WHERE a.document_id = d.id AND a.answered_at IS NULL) ASC"
        )
        args: tuple = ()
    else:
        where_sql, order_sql, args = "d.approval_status = $1", "d.uploaded_at ASC", (status,)
        # Hàng chờ ẨN bản CHỦ ĐÃ TỰ GỠ (Đợt 19.1). 'pending' mà có deleted_at chỉ sinh ra từ đúng một
        # đường: người đăng rút bài lúc đang chờ — từ chối thì đổi luôn status, kháng nghị được chấp nhận
        # thì xoá deleted_at. Bản đó không còn gì để duyệt, và `approve_document`/`reject_document` cũng
        # chặn nó. Nó vẫn nằm trong cụm: panel của bản đăng sau vẫn liệt kê nó, kèm cờ `da_go`.
        if status == "pending":
            where_sql += " AND d.deleted_at IS NULL"

    pool = get_pool()
    # Giá trị HIỆU LỰC (lớp admin che user che ocr) + lớp `_user` thô. Lớp thô còn cần vì
    # `truong_da_doi` định nghĩa "người đăng đã đổi gợi ý AI" đúng bằng `{f}_user IS NOT NULL`,
    # và lớp admin KHÔNG được phép làm nhãn đó bật lên.
    dual_cols = hieu_luc_sql("o") + ", " + ", ".join(f"o.{f}_user AS user_{f}" for f in DUAL_FIELDS)
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"""
            SELECT d.id, d.doc_type, d.file_name, d.uploaded_at, d.metadata,
                   d.course_id, d.image_path, d.url, d.description,
                   d.uploaded_by AS uploaded_by_id, d.content_hash, d.url_key, d.content_ocr_status, d.deleted_at,
                   c.name AS course_name, c.code AS course_code,
                   u.display_name, u.alias, u.email,
                   o.metadata_edited_at, mu.display_name AS metadata_edited_by_name,
                   {dual_cols},
                   d.duplicate_group_id, o.matched_document_id, o.duplicate_score,
                   o.duplicate_decided_at,
                   o.school_match, o.school_match_score, o.school_header_snippet,
                   {_OCR_SIGNOFF_SQL},
                   gg.tong_ghi_so, gg.con_hieu_luc, gg.so_luot, gg.co_thu_hoi, gg.lan_cuoi_at,
                   gg.lich_su
              FROM documents d
              JOIN courses c ON c.id = d.course_id
              LEFT JOIN users u ON u.id = d.uploaded_by
              LEFT JOIN document_ocr o ON o.document_id = d.id
              -- PHẢI đứng sau `document_ocr o`: một JOIN chỉ tham chiếu được bảng đã có trước nó.
              LEFT JOIN users mu ON mu.id = o.metadata_edited_by
              LEFT JOIN document_content dc ON dc.document_id = d.id
              -- 🚨 LATERAL GOM chứ không LEFT JOIN thẳng: local_064 đã bỏ UNIQUE(document_id), nên
              -- một tài liệu có nhiều lượt quyết và JOIN thẳng sẽ nhân đôi dòng trong danh sách duyệt
              -- mà không có gì báo lỗi. Đây là chỗ hồi quy dễ xảy ra nhất của cả đợt.
              LEFT JOIN LATERAL (
                SELECT coalesce(sum(g.granted_tokens), 0)::int AS tong_ghi_so,
                       coalesce(sum(g.granted_tokens) FILTER (WHERE g.revoked_at IS NULL), 0)::int
                         AS con_hieu_luc,
                       count(*)::int                           AS so_luot,
                       bool_or(g.revoked_at IS NOT NULL)       AS co_thu_hoi,
                       max(g.granted_at)                       AS lan_cuoi_at,
                       jsonb_agg(jsonb_build_object(
                         'granted_tokens',   g.granted_tokens,
                         'suggested_tokens', g.suggested_tokens,
                         'score',            g.score,
                         'tags',             g.tags,
                         'approval_message', g.approval_message,
                         'tier',             g.tier,
                         'reason',           g.reason,
                         'granted_at',       g.granted_at,
                         'revoked_at',       g.revoked_at
                       ) ORDER BY g.granted_at) AS lich_su
                FROM contribution_reward_grants g
                WHERE g.document_id = d.id
              ) gg ON true
             WHERE {where_sql}
             ORDER BY {order_sql}
            """,
            *args,
        )
        # KHÔNG lọc deleted_at cho cả câu: tài liệu 'rejected' LUÔN có deleted_at (chính reject là cái
        # set nó) — lọc deleted_at IS NULL ở đây sẽ khiến nhánh status='rejected' luôn rỗng. Riêng số
        # 'pending' lọc, cho khớp với danh sách ở trên (Đợt 19.1: ẩn bản chủ đã tự gỡ).
        counts_row = await conn.fetchrow(
            "SELECT count(*) FILTER (WHERE approval_status = 'pending' AND deleted_at IS NULL)::int "
            "         AS pending, "
            "       count(*) FILTER (WHERE approval_status = 'approved')::int AS approved, "
            "       count(*) FILTER (WHERE approval_status = 'rejected')::int AS rejected, "
            "       (SELECT count(*) FROM document_appeals WHERE answered_at IS NULL)::int AS appeal "
            "FROM documents"
        )
        thuong = await _khoi_thuong(conn, rows, status)
        appeals_by_document: dict = {}
        for a in await conn.fetch(_APPEALS_OF_DOCUMENTS_SQL, [r["id"] for r in rows]):
            appeals_by_document.setdefault(a["document_id"], []).append(_appeal_for_admin(a))

    documents = []
    for r in rows:
        if r["doc_type"] == "exam":
            metadata = {f: r[f] for f in DUAL_FIELDS}
        else:
            raw_meta = r["metadata"]
            meta = json.loads(raw_meta) if isinstance(raw_meta, str) else (raw_meta or {})
            metadata = {k: v for k, v in (meta or {}).items() if k != "autofill"}

        documents.append({
            "id": str(r["id"]),
            "doc_type": r["doc_type"],
            "file_name": r["file_name"],
            "uploaded_by": (
                {
                    "name": r["display_name"],
                    "username": (
                        r["alias"].strip() if r["alias"] and r["alias"].strip()
                        else (r["email"].split("@", 1)[0] if r["email"] else "")
                    ),
                }
                if r["display_name"] is not None else None
            ),
            "uploaded_at": r["uploaded_at"].isoformat(),
            "metadata": metadata,
            "description": r["description"],
            "image_url": _file_url(r["image_path"]),
            "url": r["url"],
            "course": {"id": r["course_id"], "name": r["course_name"], "code": r["course_code"]},
            "metadata_edited_by": r["metadata_edited_by_name"],
            "metadata_edited_at": (
                r["metadata_edited_at"].isoformat() if r["metadata_edited_at"] else None
            ),
            "school_match": (
                {
                    "result": r["school_match"],
                    "score": r["school_match_score"],
                    "snippet": r["school_header_snippet"],
                }
                if r["doc_type"] == "exam" and r["school_match"] is not None else None
            ),
            "thuong": thuong.get(r["id"]),
            "appeals": appeals_by_document.get(r["id"], []),
        })

    return {"documents": documents, "counts": dict(counts_row)}


class MetadataBody(BaseModel):
    """Bảy trường metadata của một đề thi — ĐỦ BẢY, không phải chỉ trường vừa đổi.

    Lớp admin bật/tắt bằng một cổng chung `metadata_edited_at` (migration 067) nên nó che cả bảy
    trường cùng lúc; gửi thiếu một trường là ngầm xoá trường đó."""
    subject_name: Optional[str] = None
    academic_year: Optional[str] = None
    semester: Optional[str] = None
    exam_type: Optional[str] = None
    exam_code: Optional[str] = None
    duration_min: Optional[int] = None
    student_track: Optional[str] = None


def _chuoi_sach(v: Optional[str]) -> Optional[str]:
    """Cắt khoảng trắng; rỗng ⇒ NULL. Cổng chung đã mang nghĩa "admin nói trường này trống", nên
    không cần phân biệt chuỗi rỗng với NULL."""
    if v is None:
        return None
    v = v.strip()
    return v or None


def _khop_enum(gia_tri: Optional[str], enum: list, ten: str) -> Optional[str]:
    """Trả về CÁCH VIẾT CHUẨN của enum, hoặc 400. Chuẩn hoá chứ không chỉ kiểm: kho đang có cả
    'Cuối Kỳ' lẫn 'Cuối kỳ' và 9 biến thể học kỳ, mà chuỗi lệch thì bộ lọc truy hồi âm thầm rụng
    tài liệu — mỗi lượt admin lưu là một lượt dọn."""
    if gia_tri is None:
        return None
    for chuan in enum:
        if norm_text(gia_tri) == norm_text(chuan):
            return chuan
    raise HTTPException(400, f"{ten} phải là một trong: {', '.join(enum)}.")


def _chuan_hoa_metadata(m: dict) -> dict:
    """Kiểm ĐỊNH DẠNG + ENUM rồi trả bản đã chuẩn hoá. Tự raise 400 chứ không để pydantic ném 422 —
    `detail` dạng mảng của pydantic thì frontend dựng câu lỗi không nổi (xem approval-tab.tsx).

    🚨 KHÔNG kiểm `trong_cua_so_nam` hay `ky_da_dien_ra` ở đây. Hai luật đó là luật CHẤM ĐIỂM (nhãn
    `de_cu`, `ky_chua_dien_ra` ở reward_rubric), không phải luật hợp lệ. Chặn ở đây thì admin không
    khai nổi sự thật của một đề năm 2019 — mà đó đúng là phần kho cần dọn nhất."""
    m = dict(m)
    m["exam_type"] = _khop_enum(m["exam_type"], labeling.EXAM_TYPES, "Loại đề")
    m["semester"] = _khop_enum(m["semester"], academic_year.SEMESTERS, "Học kỳ")
    if m["academic_year"] is not None:
        # Bỏ khoảng trắng và gạch dài TRƯỚC khi kiểm — kho đang có cả '2023 - 2024'. Đúng phép chuẩn
        # hoá mà chat.py::_N_YEAR làm lúc truy vấn; làm ở đây thì lần lưu này dọn luôn dữ liệu.
        m["academic_year"] = m["academic_year"].replace(" ", "").replace("–", "-").replace("—", "-")
        nam = academic_year.nam_bat_dau(m["academic_year"])
        if nam is None:
            raise HTTPException(400, "Năm học phải có dạng 2023-2024 (hai năm liền nhau).")
        m["academic_year"] = f"{nam}-{nam + 1}"   # bỏ '2023 - 2024' và gạch dài, cùng lý do trên
    if m["duration_min"] is not None and m["duration_min"] <= 0:
        raise HTTPException(400, "Thời gian làm bài phải là số phút dương.")
    return m


async def _tags_sau_khi_sua(conn, document_id: UUID) -> list[str]:
    """Nhãn máy tick sẵn, tính lại NGAY sau khi ghi — panel duyệt không được hiện nhãn cũ. Chỉ đề thi
    mới có metadata để sửa (`_phai_la_exam` chặn trước). Mốc độ mới tra từ cụm, đúng như danh sách duyệt
    — lệch nhau thì một lần lưu metadata đổi luôn trục độ mới trên panel."""
    r = await conn.fetchrow(_DOC_QUYET_SQL, document_id)
    if r is None or r["doc_type"] != "exam":
        return []
    thanh_vien = await conn.fetch(_THANH_VIEN_CUM_SQL, [r["duplicate_group_id"]])
    tags, _ = _tags_goi_y(r, _freshness_anchor(r["id"], r["uploaded_at"], thanh_vien))
    return tags


async def _dau_nguoi_sua(conn, document_id: UUID) -> dict:
    """Dấu người sửa, đọc lại sau khi ghi. Trả luôn ở response thay vì để panel tải lại cả danh sách:
    `load()` ở frontend mở đầu bằng `setDocs(null)` nên nó đóng modal đang mở ngay dưới tay admin."""
    r = await conn.fetchrow(
        "SELECT o.metadata_edited_at, u.display_name "
        "  FROM document_ocr o LEFT JOIN users u ON u.id = o.metadata_edited_by "
        " WHERE o.document_id = $1",
        document_id,
    )
    at = r["metadata_edited_at"] if r else None
    return {
        "metadata_edited_at": at.isoformat() if at else None,
        "metadata_edited_by": r["display_name"] if r else None,
    }


_METADATA_SET_SQL = ", ".join(f"{f}_admin = ${i + 3}" for i, f in enumerate(DUAL_FIELDS))
_METADATA_INSERT_SQL = f"""
INSERT INTO document_ocr (document_id, metadata_edited_by, metadata_edited_at,
                          {", ".join(f"{f}_admin" for f in DUAL_FIELDS)})
VALUES ($1, $2, now(), {", ".join(f"${i + 3}" for i in range(len(DUAL_FIELDS)))})
ON CONFLICT (document_id) DO UPDATE
   SET metadata_edited_by = $2, metadata_edited_at = now(), {_METADATA_SET_SQL}
"""

_METADATA_RESET_SQL = f"""
UPDATE document_ocr
   SET metadata_edited_by = NULL, metadata_edited_at = NULL,
       {", ".join(f"{f}_admin = NULL" for f in DUAL_FIELDS)}
 WHERE document_id = $1
"""


async def _phai_la_exam(conn, document_id: UUID) -> None:
    doc_type = await conn.fetchval(
        "SELECT doc_type FROM documents WHERE id = $1 AND deleted_at IS NULL", document_id
    )
    if doc_type is None:
        raise HTTPException(404, "Không tìm thấy tài liệu")
    if doc_type != "exam":
        raise HTTPException(400, "Chỉ sửa được metadata của đề thi.")


@router.patch("/documents/{document_id}/metadata")
async def set_document_metadata(
    document_id: UUID,
    body: MetadataBody,
    background_tasks: BackgroundTasks,
    user: dict = Depends(require_admin),
):
    """Admin chốt tay metadata của một đề thi — LỚP THỨ BA, xem migration 067.

    Không giới hạn theo `approval_status`: kho hiện có 99 đề đã ký từ đợt nhập cũ và đó đúng là phần
    metadata bẩn nhất (loại đề `Cuối Kỳ` lẫn `Cuối kỳ`, 9 biến thể học kỳ), khoá theo trạng thái là
    khoá luôn phần cần dọn. Tiền đã cấp KHÔNG tính lại — sổ `contribution_reward_grants` là
    append-only và đã CHỤP LẠI ba trường này tại thời điểm chi (migration 056); nhãn và mức đề xuất
    thì cập nhật ngay.

    Chunk cũng cập nhật (chốt 17/09/2026): dòng ngữ cảnh đầu mỗi chunk (`chunking._context_prefix`) chụp
    kỳ thi, năm học, mã đề lúc chunk, và AI đọc nguyên dòng đó khi trả lời. Ghi xong là
    `request_rechunk` + trigger nền; đề chưa ký hoặc chưa OCR thì claim tự bỏ qua, lần xác nhận sau chunk.

    🚨 KHÔNG ghi vào lớp `{f}_user`. Lớp đó mang nghĩa "NGƯỜI ĐĂNG đã đổi gợi ý AI" và nuôi nhãn
    `da_doi_goi_y_ai` — admin ghi vào đó là panel buộc tội người đăng sửa một trường họ chưa đụng."""
    m = body.model_dump()
    for f in DUAL_FIELDS:
        if f != "duration_min":
            m[f] = _chuoi_sach(m[f])
    m = _chuan_hoa_metadata(m)

    pool = get_pool()
    async with pool.acquire() as conn:
        await _phai_la_exam(conn, document_id)
        cu = await conn.fetchrow(_DOC_QUYET_SQL, document_id)
        await conn.execute(
            _METADATA_INSERT_SQL, document_id, UUID(user["sub"]), *[m[f] for f in DUAL_FIELDS]
        )
        await chunk_embed_trigger.request_rechunk(conn, document_id)
        tags = await _tags_sau_khi_sua(conn, document_id)
        dau = await _dau_nguoi_sua(conn, document_id)
    background_tasks.add_task(chunk_embed_trigger.trigger_process_safe, document_id)

    # Chỉ giữ giá trị mới nhất, không có bảng lịch sử ⇒ dòng log này là vết duy nhất còn lại.
    doi = [f for f in ("academic_year", "semester", "exam_type") if cu and cu[f] != m[f]]
    logger.info(
        "admin.sua_metadata document_id=%s truong_cham_diem_doi=%s by=%s",
        document_id, ",".join(doi) or "-", user["sub"],
    )
    return {"ok": True, "metadata": m, "tags_goi_y": tags, **dau}


@router.delete("/documents/{document_id}/metadata")
async def reset_document_metadata(
    document_id: UUID, background_tasks: BackgroundTasks, user: dict = Depends(require_admin)
):
    """Gỡ lớp admin, trả tài liệu về đúng giá trị Gemini/người đăng.

    Cần thiết vì cổng `metadata_edited_at` che CẢ BẢY trường vĩnh viễn — không có đường này thì một
    lần bấm nhầm là đóng băng metadata mãi mãi. Chunk lại như khi sửa (xem `set_document_metadata`)."""
    pool = get_pool()
    async with pool.acquire() as conn:
        await _phai_la_exam(conn, document_id)
        await conn.execute(_METADATA_RESET_SQL, document_id)
        await chunk_embed_trigger.request_rechunk(conn, document_id)
        tags = await _tags_sau_khi_sua(conn, document_id)
        goc = await conn.fetchrow(
            f"SELECT {hieu_luc_sql('o')} FROM document_ocr o WHERE o.document_id = $1", document_id
        )
    background_tasks.add_task(chunk_embed_trigger.trigger_process_safe, document_id)
    logger.info("admin.hoan_tac_metadata document_id=%s by=%s", document_id, user["sub"])
    return {
        "ok": True,
        "metadata": {f: (goc[f] if goc else None) for f in DUAL_FIELDS},
        "tags_goi_y": tags,
        "metadata_edited_at": None,
        "metadata_edited_by": None,
    }


@router.get("/approval/reward-rubric")
async def reward_rubric_catalog():
    """Định nghĩa thang chấm điểm — NGUỒN DUY NHẤT cho panel duyệt (Đợt 11).

    Frontend dựng các trục và từng ô tick TỪ ĐÂY, không giữ bản sao. Trọng số và danh sách tag còn là
    số tạm, sẽ hiệu chỉnh sau khi chạy thật; bản sao ở FE nghĩa là mỗi lần chỉnh phải deploy lại cả
    hai bên và có một khoảng thời gian hai bên nói hai chuyện khác nhau.

    Từ Đợt 19 thang đi THEO LOẠI TÀI LIỆU: `theo_loai[doc_type] = {truc, tran_tokens}`. Loại không có
    khoá trong đó (`other`) là loại chưa có thang — panel không vẽ khối đánh giá, trần là `tran_mac_dinh`."""
    return {
        "theo_loai": {
            doc_type: {"truc": catalog, "tran_tokens": reward_rubric.max_tokens(doc_type)}
            for doc_type, catalog in reward_rubric.CATALOG_BY_DOC_TYPE.items()
        },
        "tran_mac_dinh": reward_rubric.MAX_TOKENS,
        "ma_chan_duyet": list(contribution_reward.MA_CHAN_DUYET),
        # Mã của các nhãn CHẶN, tách khỏi cấu trúc trục (10/09/2026). FE tô màu cảnh báo theo tập này
        # chứ không theo trục nữa: từ đợt này `trung_ngoai_24h` hiện ở trục độ mới — nó là một trong
        # ba đáp án loại trừ nhau của câu hỏi đó — nhưng vẫn chặn như bốn nhãn ở trục "Chặn thưởng".
        # Hợp của mọi loại (Đợt 19) — an toàn vì mã chặn ở loại này thì chặn ở mọi loại có nó.
        "tags_chan": sorted(reward_rubric.ALL_BLOCKING_TAGS),
        # Mã của các nhãn TRÙNG (Đợt 17). FE khoá ba ô trục OCR theo tập này: bản trùng không duyệt OCR
        # nên trục đó tính 0 điểm, và backend bỏ luôn nhãn OCR khỏi bộ tag (xem `_ap_tag_do_moi`).
        "tags_trung": sorted(reward_rubric.TAGS_TRUNG),
    }


class RewardPreviewBody(BaseModel):
    """`duplicate_of` VẮNG MẶT và `duplicate_of = null` là HAI CHUYỆN KHÁC NHAU (Đợt 12), phân biệt
    bằng `model_fields_set` của pydantic v2 — xem `_chot_cum`.

    🚨 FE chỉ được gửi trường này khi admin THẬT SỰ bấm + hoặc x. Gửi kèm mọi lượt (kể cả khi chỉ echo
    lại con trỏ đang có) là mỗi cú phê duyệt đều đóng dấu người quyết, và tài liệu đó vĩnh viễn nằm
    ngoài tầm của lượt so trùng tự động."""
    tags: list[str] = []
    duplicate_of: Optional[UUID] = None


async def _chot_cum(conn, row, body) -> tuple[Optional[UUID], bool]:
    """(NHÃN CỤM sau cùng, admin có vừa quyết chuyện này không). GHI THẬT — chỉ gọi trong transaction
    của `approve_document`, đường xem trước dùng `_thu_gop_cum`.

    KHÔNG gửi `duplicate_of` ⇒ giữ nguyên cụm đang có, không đóng dấu gì — đó là lượt phê duyệt mà
    admin không đụng vào danh sách trùng, và kết luận của máy vẫn được phép đổi ở những lượt so trùng
    sau. Gửi `null` ⇒ admin bấm "Tách khỏi cụm". Gửi UUID ⇒ admin bấm + rồi dán mã.

    BA phép kiểm, giảm từ bốn (Đợt 12.5):
      1. đích tồn tại và CÙNG LOẠI với tài liệu đang duyệt (Đợt 19 mở danh sách trùng cho mọi loại) —
         độ mới của một giáo trình không đo được bằng một đề thi, và cụm lẫn loại thì hai thang chấm
         đọc cùng một đầu cụm theo hai luật khác nhau;
      2. không phải chính nó;
      3. không phải một thành viên đã ở SẴN trong cụm của tôi — không có gì để gộp, và trả lời "xong"
         cho một thao tác không xảy ra gì là nói dối.

    🚨 BỎ HẲN hai phép kiểm cũ, cả hai đều là hệ quả của hình dạng con trỏ chứ không của nghiệp vụ:
      · "lần về đầu cụm" (`_MAX_LAN_VE_DAU_CUM`) — không còn đường nào để lần, nhãn LÀ đầu cụm;
      · lỗi 400 "đề đó nộp SAU tài liệu này nên không thể là bản gốc" — chiều nay do DỮ LIỆU quyết
        (`gop_cum` chọn bản nộp sớm nhất), nên admin dán mã BẤT KỲ thành viên nào cũng ra đúng một
        kết quả. Đây là cải thiện thật cho admin: trước đó họ bị chặn rồi bị chỉ sang panel của đề
        kia, để làm đúng cái việc mà máy tự làm được."""
    if "duplicate_of" not in body.model_fields_set:
        return row["duplicate_group_id"], False

    await dedup.khoa_cum(conn)

    if body.duplicate_of is None:
        await dedup.tach_khoi_cum(conn, row["id"])
        return row["id"], True

    dich = await _dich_gop_cum(conn, row, body.duplicate_of)
    return await dedup.gop_cum(conn, row["duplicate_group_id"], dich["duplicate_group_id"]), True


async def _dich_gop_cum(conn, row, duplicate_of: UUID):
    """Tài liệu admin dán mã để gộp cụm, sau BA phép kiểm của `_chot_cum`. Dùng chung cho đường chốt và
    đường xem trước — admin phải thấy CÙNG một lỗi ngay lúc dán mã, không phải lúc bấm Phê duyệt."""
    dich = await conn.fetchrow(
        "SELECT id, doc_type, duplicate_group_id FROM documents WHERE id = $1", duplicate_of
    )
    if dich is None or dich["doc_type"] != row["doc_type"]:
        raise HTTPException(400, "Không tìm thấy tài liệu cùng loại có mã này.")
    if dich["id"] == row["id"]:
        raise HTTPException(400, "Không gắn tài liệu trùng với chính nó được.")
    if dich["duplicate_group_id"] == row["duplicate_group_id"]:
        raise HTTPException(400, "Tài liệu đó đã nằm sẵn trong cụm trùng của tài liệu này.")
    return dich


async def _thu_gop_cum(conn, row, body) -> tuple[Optional[UUID], bool, list]:
    """Bản THUẦN ĐỌC của `_chot_cum`, cho đường xem trước.

    🚨 VÌ SAO PHẢI CÓ HÀM RIÊNG. `reward_preview` là "thử trước khi chốt" và tuyệt đối KHÔNG được ghi.
    Trước Đợt 12.5 nó an toàn miễn phí, vì `_chot_con_tro_trung` chỉ đọc rồi trả về một UUID — cú ghi
    nằm mãi trong `approve_document`. Với cụm thì `gop_cum` LÀ một câu UPDATE, nên gọi thẳng hàm chốt
    ở đây là mỗi cú admin dán mã để XEM đã âm thầm sửa dữ liệu của người khác.

    Cũng KHÔNG lấy `khoa_cum`: đó là khoá toàn cục, và đường xem trước chạy mỗi 300ms theo phím admin
    gõ. Câu trả lời có thể cũ đi vài giây — chấp nhận được, vì `approve_document` tính lại từ đầu
    trong transaction của nó.

    Ba phép kiểm giữ y nguyên `_chot_cum` (admin phải thấy lỗi NGAY lúc dán mã, không phải lúc bấm
    Phê duyệt), chỉ khác chỗ nhãn được TÍNH RA thay vì ghi xuống.

    Trả thêm DANH SÁCH NHÃN cần quét để dựng danh sách thành viên. Chưa ghi gì nên hai cụm vẫn mang
    hai nhãn khác nhau — hỏi mỗi nhãn sống sót thì panel chỉ thấy nửa cụm, và cú gộp trông như không
    có tác dụng gì. Nhánh tách trả danh sách RỖNG: sau một cú tách thật, tài liệu đứng một mình."""
    if "duplicate_of" not in body.model_fields_set:
        return row["duplicate_group_id"], False, [row["duplicate_group_id"]]
    if body.duplicate_of is None:
        return row["id"], True, []

    dich = await _dich_gop_cum(conn, row, body.duplicate_of)

    # Đúng phép chọn đầu cụm của `dedup.gop_cum`, nhưng không ghi gì.
    nhan_ds = [row["duplicate_group_id"], dich["duplicate_group_id"]]
    nhan = await conn.fetchval(
        "SELECT id FROM documents WHERE duplicate_group_id = ANY($1::uuid[]) "
        "ORDER BY uploaded_at ASC, id ASC LIMIT 1",
        nhan_ds,
    )
    return nhan or row["duplicate_group_id"], True, nhan_ds


def _ap_tag_do_moi(tags: list[str], ma: str, doc_type: str) -> list[str]:
    """Thay các mã độ mới do client gửi bằng mã suy từ cụm trùng — và với bản trùng ĐỀ THI, bỏ luôn nhãn
    OCR. Bộ mã độ mới là của loại tài liệu đó (`reward_rubric.freshness_tags`).

    🚨 Cùng lý do đã ghi ở `_tinh_de_xuat` với mức đề xuất: nhận thẳng số/nhãn của client là mở một
    đường lách. Ở đây nó cụ thể hơn — độ mới KHÔNG còn là ô tick từ Đợt 12, danh sách "Tài liệu
    trùng" mới là chỗ điều khiển duy nhất, nên một mã độ mới gửi lên mà lệch cụm chỉ có thể là client
    cũ hoặc lời gọi tay.

    Nhãn OCR (Đợt 17): bản trùng không duyệt OCR, nên không có công sửa nào để nhận xét. Admin tick một
    mức OCR RỒI mới bấm + gắn vào cụm thì nhãn đó vẫn nằm trong bộ tag gửi lên — `tinh_diem` vẫn cho trục
    này 0, nhưng để lại thì sổ thưởng và thẻ người đóng góp in một câu về nội dung nạp vào AI cho một
    bước chưa hề xảy ra. Cả xem trước lẫn phê duyệt đều đi qua đây, nên đây là chỗ chặn DUY NHẤT."""
    bo = set(reward_rubric.freshness_tags(doc_type))
    if ma in reward_rubric.TAGS_TRUNG:
        bo |= reward_rubric.TAGS_OCR
    return sorted((set(tags) - bo) | {ma})


def _khoi_cum(row, nhan: Optional[UUID], thanh_vien) -> dict:
    """Khối `cum_trung` cho nhãn vừa tính — cùng hình dạng mà `list_approval_documents` trả về, để
    panel vẽ bằng đúng một nhánh render.

    `thanh_vien` đọc lại từ DB thay vì suy từ `row`: sau một cú gộp, danh sách gồm cả những bản mà tôi
    chưa từng nhìn thấy (cụm bên kia có thể đã có ba người). Đây chính là thứ mà con trỏ cũ không
    diễn được — nó chỉ trả về đúng MỘT bản gốc. Caller quét theo MỌI nhãn cần quét, không phải mỗi
    nhãn sống sót: đường xem trước chưa ghi gì nên hai cụm vẫn đang mang hai nhãn (xem `_thu_gop_cum`).

    Mọi loại tài liệu (Đợt 19) — trước đợt này loại khác đề thi nhận về một cụm rỗng dựng sẵn."""
    gia = {
        "id": row["id"], "uploaded_at": row["uploaded_at"],
        "content_hash": row["content_hash"], "url_key": row["url_key"],
        "matched_document_id": row["matched_document_id"], "duplicate_score": row["duplicate_score"],
        "duplicate_group_id": nhan,
    }
    return _khoi_cum_tu_rows(gia, thanh_vien)


def _kiem_tags(tags: list[str], doc_type: str) -> list[str]:
    """Chuẩn hoá + chặn mã lạ THEO LOẠI TÀI LIỆU. Nuốt mã lạ thì một lỗi gõ ở FE sẽ âm thầm biến thành
    'không tick gì', tức là hạ điểm người đóng góp mà không ai biết.

    Theo loại (Đợt 19): nhãn đề thi gửi lên cho một giáo trình là mã lạ với thang của giáo trình — nhận
    nó là ghi vào sổ một lời nhận xét mà trang người đóng góp dịch theo nghĩa của đề thi."""
    la = sorted(set(tags))
    hop_le = reward_rubric.valid_tags(doc_type)
    khong_biet = [t for t in la if t not in hop_le]
    if khong_biet:
        raise HTTPException(400, f"Tag không hợp lệ: {', '.join(khong_biet)}")
    return la


def _tinh_de_xuat(row, tags: list[str]) -> tuple[Optional[float], Optional[int], dict]:
    """(điểm, mức đề xuất, breakdown) cho MỘT tài liệu với BỘ TAG ĐANG TICK.

    🚨 Tính ở BACKEND, không ở frontend, và dùng đúng hàm mà đường cấp thật dùng. Hai bản sao công
    thức sẽ trôi ra khỏi nhau rồi panel hứa một đằng cấp một nẻo — đúng cái bẫy mà `quyet_dinh_thuong`
    cũ đã tránh được và không có lý do gì để mở lại.

    `tags` truyền vào đây phải là bộ tag ĐÃ QUA `_ap_tag_do_moi` (cả hai caller đều làm việc đó trước
    khi gọi) — trục độ mới nay suy từ con trỏ trùng chứ không nhận từ client, và bản trùng đã rụng
    nhãn OCR.

    Loại chưa có tầng gợi ý (`other`) → (None, None, {}). Chưa chấm xong (một trục admin chọn chưa
    tick, hoặc trục OCR chưa tick mà đề thi không mang nhãn trùng) → điểm None, đề xuất None."""
    doc_type = row["doc_type"]
    if doc_type not in reward_rubric.DOC_TYPES_CO_DE_XUAT:
        return None, None, {}
    diem, breakdown = reward_rubric.score_tags(doc_type, tags)
    return diem, reward_rubric.suggested_tokens(doc_type, diem), breakdown


@router.post("/approval/{document_id}/reward-preview")
async def reward_preview(document_id: UUID, body: RewardPreviewBody):
    """Xem trước mức đề xuất khi admin tick/bỏ tick nhãn — không ghi gì.

    🚨 Trả LUÔN điều kiện chặn duyệt tính theo BỘ TAG ĐANG TICK. Danh sách tài liệu tính `chan_duyet`
    một lần bằng tag MÁY tick sẵn, mà nhãn trùng lại là lối thoát của luật "phải duyệt OCR trước" —
    nên admin bỏ tick nghi trùng là luật đó bật lại ở backend trong khi con số ở FE vẫn đứng yên, và
    nút Phê duyệt sáng lên để rồi ăn một lỗi 400. Cùng một hàm, cùng một bộ tag, hai bên hết lệch.

    Từ Đợt 12 endpoint này cũng là chỗ THỬ một cụm trùng trước khi chốt: FE gửi `duplicate_of` ngay
    lúc admin bấm + / Tách khỏi cụm, ăn mọi phép kiểm (mã lạ, tự gắn vào mình, đã ở sẵn trong cụm) và
    thấy mức đề xuất mới, mà chưa ghi gì vào DB. `cum_trung` trả về là DANH SÁCH THÀNH VIÊN sau khi
    gộp — dán mã bất kỳ ai trong cụm cũng nhận lại đúng cụm đó, và panel vẽ theo cái này chứ không
    theo mã đã dán.

    🚨 ĐI QUA `_thu_gop_cum`, KHÔNG QUA `_chot_cum`. Hàm chốt gọi `dedup.gop_cum`, mà đó là một câu
    UPDATE — một cú xem trước gọi nhầm sang đó là âm thầm sửa dữ liệu trong khi hứa "không ghi gì"."""
    pool = get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(_DOC_QUYET_SQL, document_id)
        if row is None:
            raise HTTPException(404, "Không tìm thấy tài liệu")
        # Kiểm nhãn SAU khi đọc tài liệu: bộ mã hợp lệ là của loại tài liệu đó (Đợt 19).
        tags = _kiem_tags(body.tags, row["doc_type"])
        nhan, _do_admin, nhan_ds = await _thu_gop_cum(conn, row, body)
        # Cụm SAU cú gộp/tách đang thử, đọc MỘT lần cho cả trục độ mới lẫn danh sách trả về.
        thanh_vien = await conn.fetch(_THANH_VIEN_CUM_SQL, nhan_ds)
        ma_do_moi = _freshness_code(row, thanh_vien)
        if ma_do_moi is not None:
            tags = _ap_tag_do_moi(tags, ma_do_moi, row["doc_type"])
        diem, de_xuat, breakdown = _tinh_de_xuat(row, tags)
        khoi_cum = _khoi_cum(row, nhan, thanh_vien)
    thieu = contribution_reward.chua_du_dieu_kien(
        doc_type=row["doc_type"],
        deleted_at=row["deleted_at"],
        uploaded_by=row["uploaded_by"],
        ocr_signoff=row["ocr_signoff"],
        co_tag_trung=bool(set(tags) & reward_rubric.TAGS_TRUNG),
    )
    return {
        "score": diem,
        "suggested_tokens": de_xuat,
        "breakdown": breakdown,
        "ocr_signoff": row["ocr_signoff"],
        "chua_du_dieu_kien": thieu,
        "chan_duyet": contribution_reward.bi_chan_duyet(thieu),
        "tags": tags,
        "cum_trung": khoi_cum,
    }


class ApproveBody(BaseModel):
    """Quyết định thưởng đi KÈM cú bấm duyệt. Mọi trường có mặc định để tài liệu không thuộc tầng gợi
    ý (và mọi lời gọi cũ) vẫn duyệt được mà không cấp đồng nào — đúng tinh thần của đợt: duyệt không
    còn tự động đồng nghĩa với chi tiền.

    `duplicate_of` theo đúng luật vắng-mặt/null của `RewardPreviewBody`."""
    tags: list[str] = []
    granted_tokens: int = 0
    approval_message: Optional[str] = None
    duplicate_of: Optional[UUID] = None


@router.post("/approval/{document_id}/approve")
async def approve_document(
    document_id: UUID, body: Optional[ApproveBody] = None, user: dict = Depends(require_admin)
):
    """Duyệt tài liệu VÀ ghi quyết định thưởng, trong MỘT transaction.

    Mọi phép kiểm nằm TRONG transaction: một lỗi 400 phải cuốn theo cả cú duyệt, nếu không admin sẽ có
    tài liệu đã vào thư viện kèm một thông báo lỗi và không biết mình đang ở đâu.

    🚨 KHÔNG nhận mức đề xuất do client gửi lên — tính lại từ `tags` ở backend. Nhận số của client thì
    chỉ cần gửi `suggested_tokens` giả là né được luật bắt buộc giải thích khi lệch."""
    body = body or ApproveBody()
    message = (body.approval_message or "").strip()

    pool = get_pool()
    async with pool.acquire() as conn:
        async with conn.transaction():
            # `deleted_at IS NULL` (Đợt 19.1): bản chủ đã tự gỡ lúc chờ duyệt thì không duyệt được nữa.
            # Duyệt nó là biến nó thành bản "từng xuất bản" (`approved`), tức kéo mọi bản đăng sau về
            # "đã có trong kho" — cho một tài liệu mà chính người đăng đã rút.
            row = await conn.fetchrow(
                _DOC_QUYET_SQL + " AND d.approval_status = 'pending' AND d.deleted_at IS NULL", document_id
            )
            if row is None:
                raise HTTPException(404, "Không tìm thấy tài liệu đang chờ duyệt")

            # Nhãn hợp lệ và trần đều là của LOẠI tài liệu (Đợt 19), nên cả hai phép kiểm phải đứng sau
            # câu đọc. Trần theo loại là lưới DUY NHẤT chặn gõ thừa một số 0 — trần chung 50.000 thì một
            # giáo trình gõ nhầm 50.000 vẫn lọt.
            tags = _kiem_tags(body.tags, row["doc_type"])
            tran = reward_rubric.max_tokens(row["doc_type"])
            if body.granted_tokens < 0 or body.granted_tokens > tran:
                raise HTTPException(400, f"Mức thưởng phải nằm trong 0…{tran:,} token.")

            # 🚨 ĐỢT 12 ĐẢO NGUỒN SỰ THẬT của trục độ mới. Trước đợt này nhãn trùng lấy từ BỘ TAG
            # ADMIN GỬI, vì bỏ tick chính là cách duy nhất để nói "đây không phải bản trùng". Nay
            # danh sách "Tài liệu trùng" (nút + / nút Tách khỏi cụm) mới là chỗ điều khiển, còn ba ô
            # độ mới chỉ còn để HIỂN THỊ — nên nhãn phải suy từ CỤM VỪA CHỐT. Giữ cả hai đường là để
            # lại một tài liệu vừa nằm trong cụm vừa mang nhãn "Đề mới", và luật "bản trùng khỏi duyệt
            # OCR" thì nghe theo cái nào cũng sai.
            nhan, do_admin_quyet = await _chot_cum(conn, row, body)
            # Cụm đọc SAU khi `_chot_cum` đã ghi, trong cùng transaction: mốc độ mới là của cụm mới.
            ma_do_moi = _freshness_code(row, await conn.fetch(_THANH_VIEN_CUM_SQL, [nhan]))
            if ma_do_moi is not None:
                tags = _ap_tag_do_moi(tags, ma_do_moi, row["doc_type"])
            co_tag_trung = bool(set(tags) & reward_rubric.TAGS_TRUNG)
            chan = contribution_reward.bi_chan_duyet(
                contribution_reward.chua_du_dieu_kien(
                    doc_type=row["doc_type"], deleted_at=row["deleted_at"],
                    uploaded_by=row["uploaded_by"], ocr_signoff=row["ocr_signoff"],
                    co_tag_trung=co_tag_trung,
                )
            )
            if chan:
                raise HTTPException(400, "Chưa duyệt xong nội dung OCR của tài liệu này.")

            diem, de_xuat, _ = _tinh_de_xuat(row, tags)
            if de_xuat is not None and body.granted_tokens != de_xuat and not message:
                raise HTTPException(
                    400,
                    f"Cấp {body.granted_tokens:,} token trong khi hệ thống đề xuất {de_xuat:,} — "
                    "phải ghi lý do.",
                )
            # CÓ thang chấm mà CHƯA chấm xong, vẫn chi tiền ⇒ phải giải thích. Thiếu luật này là luật
            # trên tự thủng: `de_xuat is None` làm điều kiện của nó luôn sai, và admin cấp trọn trần
            # mà không để lại một chữ nào làm căn cứ đối chứng cho kháng nghị (Đợt 14). Trước
            # 10/09/2026 lỗ này bị chính cái khoá nút ở FE che mất.
            #
            # 🚨 CÓ ĐIỀU KIỆN LOẠI TÀI LIỆU. Từ Đợt 19 mọi loại có thang đều chịu luật này; riêng `other`
            # chưa có thang nên KHÔNG bao giờ có mức để so — đòi giải thích ở đó là bắt admin viết một
            # câu vô nghĩa cho mọi lượt duyệt (xem
            # `test_approve_loai_chua_co_de_xuat_thi_khong_doi_giai_thich`).
            if (
                row["doc_type"] in reward_rubric.DOC_TYPES_CO_DE_XUAT
                and de_xuat is None
                and body.granted_tokens > 0
                and not message
            ):
                raise HTTPException(
                    400,
                    f"Chưa có mức đề xuất để đối chiếu — cấp {body.granted_tokens:,} token thì phải "
                    "ghi lý do.",
                )
            if body.granted_tokens > 0 and row["uploaded_by"] is None:
                raise HTTPException(400, "Không rõ người đăng nên không cấp thưởng được.")

            da_cap = await contribution_reward.tong_da_cap(conn, document_id)
            if body.granted_tokens < da_cap:
                raise HTTPException(
                    400,
                    f"Không hạ được mức đã cấp: tài liệu này đã được {da_cap:,} token.",
                )

            await conn.execute(
                "UPDATE documents SET approval_status = 'approved', approval_reviewed_by = $2, "
                "approval_reviewed_at = now() WHERE id = $1",
                document_id, UUID(user["sub"]),
            )

            # DẤU NGƯỜI QUYẾT. Cú gộp/tách cụm ĐÃ chạy bên trong `_chot_cum` ở trên, trong đúng
            # transaction này; chỗ này chỉ còn đóng dấu.
            #
            # 🚨 `duplicate_decided_at` là thứ giữ cho quyết định này SỐNG SÓT. routes/ocr.py::signoff
            # gọi lại `dedup.cluster_document` mỗi lần ký duyệt OCR — không có dấu, cú quyết tay của
            # admin bị máy ghi đè ngay lần kế tiếp, âm thầm. Dấu đóng cho CẢ chiều tách (tách ra cũng
            # là một kết luận), và chỉ đóng khi admin THẬT SỰ đụng vào danh sách: lượt duyệt không
            # đụng gì thì kết luận của máy vẫn được phép đổi về sau.
            #
            # 🚨 Dấu này khoá câu "đề này có trùng hay không", KHÔNG khoá câu "cụm của nó tên gì" —
            # một cú gộp cụm ở nơi khác vẫn kéo được nó đi, vì `gop_cum` viết theo NHÃN. Con trỏ cũ
            # đóng băng cả hai câu, và đó là chỗ nó sai.
            #
            # UPSERT chứ không UPDATE: admin quyết được cả tài liệu chưa có dòng document_ocr nào
            # (auto-label lúc upload có thể đã lỗi) — cùng lý do đã ghi ở dedup.cluster_document.
            if do_admin_quyet:
                await conn.execute(
                    """
                    INSERT INTO document_ocr (document_id, is_duplicate_suspect,
                                              duplicate_decided_by, duplicate_decided_at)
                    VALUES ($1, $2, $3, now())
                    ON CONFLICT (document_id) DO UPDATE SET
                      is_duplicate_suspect = EXCLUDED.is_duplicate_suspect,
                      duplicate_decided_by = EXCLUDED.duplicate_decided_by,
                      duplicate_decided_at = EXCLUDED.duplicate_decided_at
                    """,
                    document_id, nhan != document_id, UUID(user["sub"]),
                )
                logger.info(
                    "reward.chot_cum_trung document_id=%s cu=%s moi=%s by=%s",
                    document_id, row["duplicate_group_id"], nhan, user["sub"],
                )

            chenh = None
            if row["uploaded_by"] is not None:
                chenh = await contribution_reward.ghi_quyet_dinh_thuong(
                    conn, document_id,
                    granted_tokens=body.granted_tokens,
                    suggested_tokens=de_xuat,
                    score=diem,
                    tags=tags,
                    approval_message=message or None,
                    granted_by=UUID(user["sub"]),
                )

    return {
        "ok": True,
        "granted_tokens": body.granted_tokens,
        "suggested_tokens": de_xuat,
        "score": diem,
        "chenh": chenh,
        # Bộ tag THẬT đã vào sổ (trục độ mới có thể khác cái client gửi — xem `_ap_tag_do_moi`) và
        # nhãn cụm sau khi gộp/tách.
        "tags": tags,
        "duplicate_group_id": str(nhan) if nhan is not None else None,
    }


@router.post("/approval/{document_id}/reject")
async def reject_document(document_id: UUID, body: RejectApprovalBody, user: dict = Depends(require_admin)):
    """Từ chối → ẨN LUÔN (deleted_at = now()), tái dùng đúng cơ chế soft-delete của
    routes/documents.py::delete_document — đã xác nhận deleted_at IS NULL được lọc ở mọi nơi truy hồi/
    liệt kê (routes/chat.py, routes/documents.py::list_documents), nên không cần sửa gì thêm nơi khác.

    🚨 ĐỢT 14: 'pending' KHÔNG CÒN đồng nghĩa "chưa từng được thưởng". Chấp nhận kháng nghị trên một đề
    ĐÃ DUYỆT đưa nó về hàng chờ mà GIỮ NGUYÊN các dòng sổ còn hiệu lực (`answer_appeal`). Từ chối một tài
    liệu như thế là rút xuống một thứ từng được xuất bản, nên nó phải làm đúng hai việc của huỷ duyệt:
      · thu hồi mọi dòng còn hiệu lực — thiếu là để lọt tiền cho tài liệu đã bị gỡ;
      · đóng dấu `unapproved_at` — dedup nhánh (B) và mã `da_go_sau_duyet` đều đọc dấu này.
    Vị từ "từng được xuất bản" là CÓ DÒNG SỔ BẤT KỲ (sổ chỉ có dòng khi tài liệu đã 'approved'). Tài
    liệu chưa từng duyệt thì y như cũ: không dấu, không gì để thu — ca "ảnh mờ, chụp lại đi" vẫn được
    tha (xem test_reject_khong_dong_dau_unapproved_at).

    `deleted_at IS NULL` (Đợt 19.1): bản chủ đã tự gỡ lúc chờ duyệt thì không còn gì để từ chối. Từ chối
    nó là ghi đè mốc gỡ, và đổi dòng người đóng góp đang thấy từ "ngừng chia sẻ" thành "không được
    duyệt" (routes/contributions.py::_trang_thai)."""
    reason = body.reason.strip()
    if not reason:
        raise HTTPException(400, "Cần nhập lý do từ chối")

    pool = get_pool()
    async with pool.acquire() as conn:
        async with conn.transaction():
            result = await conn.execute(
                "UPDATE documents SET approval_status = 'rejected', approval_reviewed_by = $2, "
                "approval_reviewed_at = now(), approval_reject_reason = $3, deleted_at = now(), "
                "unapproved_at = CASE WHEN EXISTS (SELECT 1 FROM contribution_reward_grants g "
                "                                   WHERE g.document_id = documents.id) "
                "                     THEN COALESCE(unapproved_at, now()) ELSE unapproved_at END "
                "WHERE id = $1 AND approval_status = 'pending' AND deleted_at IS NULL",
                document_id, UUID(user["sub"]), reason,
            )
            if result == "UPDATE 0":
                raise HTTPException(404, "Không tìm thấy tài liệu đang chờ duyệt")
            tokens = await contribution_reward.revoke_active_grants(
                conn, document_id, revoked_by=UUID(user["sub"]), reason=reason
            )

    if tokens:
        logger.info(
            "reward.revoked document_id=%s tokens=%s by=%s via=reject", document_id, tokens, user["sub"]
        )
    return {"ok": True, "thu_hoi_ghi_so": tokens}


class UnapproveBody(BaseModel):
    reason: str


@router.post("/approval/{document_id}/unapprove")
async def unapprove_document(document_id: UUID, body: UnapproveBody, user: dict = Depends(require_admin)):
    """HỦY DUYỆT một tài liệu đã 'approved' + THU HỒI grant thưởng của nó, trong MỘT thao tác (Đợt 9,
    28/08/2026). Trước đợt này `approval_status` rời 'approved' là không có đường nào — cả `approve_document`
    lẫn `reject_document` đều lọc `= 'pending'` — nên admin bấm nhầm hay phát hiện gian lận muộn đều phải
    vào DB tay. Đợt 8 còn siết thêm: đề thi đã duyệt thì chủ cũng không tự gỡ được, tức KHÔNG AI gỡ được.
    Đây là đường gỡ duy nhất qua giao diện cho tài liệu đã duyệt.

    Đích là 'rejected' (kèm deleted_at) chứ không phải 'pending'. Từ Đợt 14 có ĐÚNG MỘT đường về: người
    đăng kháng nghị và admin chấp nhận (`answer_appeal`) — không có nút "hoàn tác" riêng. Thiếu thư kháng
    nghị thì vẫn một chiều như cũ.

    Hai lệnh ghi nằm trong MỘT transaction — khác `reject_document` (một câu, không cần). Thu hồi grant
    xong mà hạ tài liệu hỏng là lấy tiền của người ta trong khi tệp vẫn sống.

    `thu_hoi_ghi_so` là tổng `granted_tokens` vừa thu hồi, và từ Đợt 18.2 (17/09/2026) cũng là số thu về
    thật: phần người đăng ĐÃ TIÊU thành nợ thay vì được tha (xem app/budget.py::settle_reward_debt). Cấp
    50k, tiêu 30k, thu hồi ⇒ trả về 50.000, số dư kho từ 20.000 xuống −30.000."""
    reason = body.reason.strip()
    if not reason:
        raise HTTPException(400, "Cần nhập lý do huỷ duyệt")

    pool = get_pool()
    async with pool.acquire() as conn:
        async with conn.transaction():
            # deleted_at = COALESCE(...): giữ MỐC GỠ GỐC nếu chủ đã tự gỡ trước đó (giáo trình/note vẫn gỡ
            # được sau Đợt 8) — không ghi đè lịch sử bằng thời điểm huỷ duyệt.
            #
            # `unapproved_at` (Đợt 10, migration 063) là DẤU "từng được xuất bản rồi bị rút xuống", và
            # app/dedup.py đọc nó để giữ tài liệu này trong vùng so khớp SAU KHI bị gỡ — nếu không, kẻ
            # vừa bị hạ chỉ cần chụp lại tờ đề rồi đăng lại là được thưởng lần nữa. KHÔNG suy ra dấu
            # này từ approval_status='rejected' được: reject_document (pending → rejected) ghi đúng bộ
            # cột đó, mà ca đó ("ảnh mờ quá, chụp lại đi") là ca lành phải được tha.
            result = await conn.execute(
                "UPDATE documents SET approval_status = 'rejected', approval_reviewed_by = $2, "
                "approval_reviewed_at = now(), approval_reject_reason = $3, "
                "deleted_at = COALESCE(deleted_at, now()), "
                "unapproved_at = COALESCE(unapproved_at, now()) "
                "WHERE id = $1 AND approval_status = 'approved'",
                document_id, UUID(user["sub"]), reason,
            )
            if result == "UPDATE 0":
                raise HTTPException(404, "Không tìm thấy tài liệu đã duyệt")

            # Mọi dòng còn hiệu lực, CỘNG lại — xem docstring `revoke_active_grants` (chung với
            # reject_document từ Đợt 14). Câu trên đã chặn bấm hai lần; `revoked_at IS NULL` trong đó là
            # lưới thứ hai.
            tokens = await contribution_reward.revoke_active_grants(
                conn, document_id, revoked_by=UUID(user["sub"]), reason=reason
            )

    logger.info(
        "reward.revoked document_id=%s tokens=%s by=%s", document_id, tokens or 0, user["sub"]
    )
    return {"ok": True, "thu_hoi_ghi_so": int(tokens or 0)}


class AnswerAppealBody(BaseModel):
    outcome: str
    reply: str


# Chấp nhận kháng nghị ⇒ tài liệu về HÀNG CHỜ, cho MỌI ca (chốt với người dùng 13/09/2026): bị từ chối,
# bị gỡ sau duyệt, hay đề đã duyệt mà người đăng cho là cấp thấp. Admin duyệt lại bằng ĐÚNG panel duyệt
# hiện có — nhãn, cụm trùng (ca H2 cần nút "Tách khỏi cụm"), mức token, luật không hạ mức — thay vì một
# đường cấp tiền thứ hai phải giữ cho khớp với đường đầu.
#
#   · `approval_reviewed_*` và `approval_reject_reason` về NULL: tài liệu chờ duyệt thì chưa có quyết
#     định nào. Mốc cũ không mất — nó nằm trong `document_appeals.decision_at` và snapshot. Lần duyệt
#     lại ghi mốc MỚI, tức một quyết định mới kiện được thêm một lần.
#   · `deleted_at` về NULL: tài liệu HIỆN LẠI trong thư viện ngay. Đúng ý — duyệt chỉ là cờ nền cho việc
#     tính thưởng, tài liệu chờ duyệt vốn vẫn hiển thị (chốt 20/08/2026), và chấp nhận nghĩa là admin
#     đồng ý lần gỡ trước là sai.
#   · GIỮ `unapproved_at`: vết "từng được xuất bản rồi bị rút xuống" cho dedup nhánh (B) và mã trạng thái.
#   · KHÔNG đụng sổ thưởng. Dòng đã thu hồi là lịch sử; dòng còn hiệu lực vẫn tính, nên "không hạ mức đã
#     cấp" tự áp khi duyệt lại. 🚨 Hệ quả: 'pending' nay có thể đang MANG THƯỞNG — hai chỗ vá đi kèm là
#     `reject_document` (thu hồi) và documents.py::_SELF_REMOVAL_LOCK_SQL (không tự gỡ được).
_REQUEUE_SQL = """
UPDATE documents
   SET approval_status = 'pending', approval_reviewed_by = NULL, approval_reviewed_at = NULL,
       approval_reject_reason = NULL, deleted_at = NULL
 WHERE id = $1 AND approval_status IN ('approved', 'rejected')
"""


@router.post("/approval/{document_id}/appeal/answer")
async def answer_appeal(document_id: UUID, body: AnswerAppealBody, user: dict = Depends(require_admin)):
    """Trả lời thư kháng nghị đang mở của một tài liệu (Đợt 14): `upheld` giữ nguyên quyết định,
    `accepted` đưa tài liệu về hàng chờ (xem `_REQUEUE_SQL`).

    Câu trả lời BẮT BUỘC cho cả hai kết quả và hiện trên thẻ của người đóng góp dưới tên "ADMIN
    Somethink" — một kết quả trần không kèm lời nào là thứ người ta không đọc được.

    Mọi bước trong MỘT transaction, thư được khoá `FOR UPDATE`: hai admin bấm cùng lúc thì người sau
    nhận 404 chứ không ghi đè câu trả lời của người trước."""
    if body.outcome not in appeals.OUTCOMES:
        raise HTTPException(400, "Kết quả kháng nghị không hợp lệ.")
    reply = body.reply.strip()
    if not reply:
        raise HTTPException(400, "Cần nhập câu trả lời cho người đóng góp.")
    if len(reply) > appeals.REPLY_MAX_CHARS:
        raise HTTPException(400, f"Câu trả lời tối đa {appeals.REPLY_MAX_CHARS:,} ký tự.".replace(",", "."))

    pool = get_pool()
    async with pool.acquire() as conn:
        async with conn.transaction():
            letter_id = await conn.fetchval(
                "SELECT id FROM document_appeals WHERE document_id = $1 AND answered_at IS NULL FOR UPDATE",
                document_id,
            )
            if letter_id is None:
                raise HTTPException(404, "Tài liệu này không có kháng nghị nào đang chờ trả lời.")

            if body.outcome == "accepted":
                result = await conn.execute(_REQUEUE_SQL, document_id)
                if result == "UPDATE 0":
                    raise HTTPException(
                        409, "Tài liệu đang chờ duyệt — không có quyết định nào để chấp nhận kháng nghị."
                    )

            await conn.execute(
                "UPDATE document_appeals SET outcome = $2, reply = $3, answered_by = $4, answered_at = now() "
                "WHERE id = $1",
                letter_id, body.outcome, reply, UUID(user["sub"]),
            )

    logger.info("appeal.answered document_id=%s outcome=%s by=%s", document_id, body.outcome, user["sub"])
    return {"ok": True, "outcome": body.outcome}
