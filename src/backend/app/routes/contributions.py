"""Người đóng góp đọc quyết định của admin về CHÍNH tài liệu của mình (Đợt 13, 11/09/2026).

Đợt 11 ghi vào sổ đủ vật chứng (mức thực cấp, bộ nhãn, approval message) và Đợt 12 chốt cụm trùng —
nhưng cả hai chỉ dựng phía admin. Tín hiệu duy nhất người đóng góp từng nhận được là một dòng
"+N token vừa được cấp" ở thanh bên trang chat, gộp 12 giờ, không kèm tài liệu nào và không lý do.
Tệ hơn: tài liệu bị TỪ CHỐI thì biến mất không một lời, vì `reject_document` đặt `deleted_at` và mọi
chỗ liệt kê đều lọc cột đó — trong khi lý do từ chối là trường BẮT BUỘC và đã nằm sẵn trong DB.

Đợt 13 dựng module này là một lượt THUẦN ĐỌC: không migration, không bảng mới. Từ Đợt 14 (13/09/2026)
nó có thêm ĐÚNG MỘT đường ghi — người đóng góp gửi thư kháng nghị từ một thẻ (`send_appeal`, luật ở
app/appeals.py). Đường đọc vẫn không ghi gì.

══ H3 ĐƯỢC THI HÀNH BẰNG HÌNH DẠNG TRUY VẤN, KHÔNG BẰNG MỘT CÂU `if` ═══════════════════════════════
Bản nghiệp vụ (H3): *"người dùng sẽ và chỉ có thể nhìn thấy các đánh giá từ admin SAU KHI admin
duyệt"* — báo sớm lúc còn đang nghi chỉ làm người ta bất mãn mà chưa kháng nghị được.

Cách chắc chắn nhất là endpoint KHÔNG CÓ KHẢ NĂNG rò tín hiệu sớm, chứ không phải nhớ viết một câu
lọc ở cuối:
  · 🚨 KHÔNG chạm `document_ocr`, KHÔNG đọc `documents.duplicate_group_id`, KHÔNG gọi
    `reward_rubric.tinh_diem` hay `admin._tags_goi_y`. Nhãn CHỈ đến từ cột `tags` của sổ thưởng.
  · Sổ thưởng chỉ có dòng khi `contribution_reward._GATE_SQL` đã thấy `approval_status = 'approved'`,
    nên tài liệu đang chờ duyệt KHÔNG CÓ GÌ để rò. Nó chỉ mang đúng chữ "đang chờ".
  · 🚨 ĐỌC BẢN CHỤP, KHÔNG TÍNH LẠI. `contribution_reward_grants.tags` cố ý chụp lại lúc chi tiền
    (migration 064) và từ lượt trước admin sửa được metadata SAU khi đã cấp — tính lại là để lời
    giải thích trôi khỏi số tiền đã trả.
  · 🚨 KHÔNG GỌI TÊN BẢN TRÙNG. Sổ có `duplicate_of_document_id`; câu SQL dưới đây không select nó.
    "Trùng với tài liệu của X" là chỉ mặt một người đóng góp khác.
"""
import json
import logging
from typing import Optional
from urllib.parse import quote

import asyncpg
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from uuid import UUID

from .. import appeals, reward_rubric
from ..auth import get_current_user
from ..db import get_pool

logger = logging.getLogger("app.contributions")

router = APIRouter(prefix="/me")

# 🚨 CỐ Ý KHÔNG LỌC `deleted_at`. Đây là nơi DUY NHẤT trong hệ thống đọc tài liệu đã gỡ cho một người
# dùng thường, và chính nó là lý do đợt này tồn tại: lọc cột đó là tài liệu bị từ chối lại biến mất
# không một lời, đúng cái lỗ cần vá. An toàn vì vị từ `uploaded_by = $1` giới hạn mọi dòng trả về
# vào đúng tài liệu của người đang hỏi.
#
# KHÔNG phân trang: đo lúc viết, người đóng góp nhiều nhất đang có 8 tài liệu. Đây là một giả định
# ĐO ĐƯỢC, không phải sơ suất — vượt vài trăm thì thêm cursor theo `uploaded_at`.
_TAI_LIEU_SELECT = """
SELECT d.id, d.doc_type, d.file_name, d.url, d.image_path, d.description,
       d.group_id, d.part_order, d.uploaded_at,
       d.approval_status, d.approval_reviewed_at, d.approval_reject_reason,
       d.deleted_at, d.unapproved_at,
       c.id AS course_id, c.name AS course_name, c.code AS course_code
  FROM documents d
  LEFT JOIN courses c ON c.id = d.course_id
 WHERE d.uploaded_by = $1
"""
_TAI_LIEU_SQL = _TAI_LIEU_SELECT + " ORDER BY d.uploaded_at DESC"

# MỘT tài liệu, CÙNG vị từ `uploaded_by` (Đợt 14). Đường gửi kháng nghị dựng lại đúng thẻ người dùng
# đang thấy để chụp snapshot, và chính vị từ đó trả 404 cho tài liệu của người khác.
_ONE_DOCUMENT_SQL = _TAI_LIEU_SELECT + "   AND d.id = $2"

# Lọc theo `user_id` (không phải `document_id IN (…)`) để đi đúng idx_reward_grants_user.
#
# 🚨 KHÔNG select `suggested_tokens`, `score`, `duplicate_of_document_id`. Không phải quên:
#   · mức đề xuất và điểm — quyết định 11/09/2026, chỉ hiện mức THỰC CẤP. In mức đề xuất bên cạnh là
#     mời tranh luận về một con số nội bộ. Từ Đợt 14 còn nặng hơn: snapshot của thư kháng nghị chụp
#     đúng thẻ dựng từ câu này, nên select thêm ở đây là rò thẳng vào bảng document_appeals.
#   · con trỏ bản trùng — xem ghi chú "không gọi tên bản trùng" ở đầu file.
# Không select thì không rò được, kể cả khi ai đó sau này đổi cách dựng payload.
_SO_THUONG_SELECT = """
SELECT document_id, granted_tokens, tags, approval_message, granted_at,
       revoked_at, revoked_reason
  FROM contribution_reward_grants
 WHERE user_id = $1
"""
_SO_THUONG_SQL = _SO_THUONG_SELECT + " ORDER BY granted_at ASC"
_GRANTS_OF_DOCUMENT_SQL = _SO_THUONG_SELECT + "   AND document_id = $2 ORDER BY granted_at ASC"

# Thư kháng nghị của người đang hỏi (Đợt 14), cũ trước mới sau.
#
# 🚨 KHÔNG select `answered_by`. Thư trả lời ký "ADMIN Somethink" — tên admin thật không bao giờ tới tay
# người đóng góp, cùng nếp trang này chưa từng cho biết admin nào quyết (không select
# `approval_reviewed_by`, `granted_by`, `revoked_by`). Cũng không select `snapshot`: đó là thẻ họ đã
# thấy rồi.
_LETTERS_SQL = """
SELECT a.document_id, a.decision_at, a.subject, a.body, a.created_at,
       a.outcome, a.reply, a.answered_at
  FROM document_appeals a
  JOIN documents d ON d.id = a.document_id
 WHERE d.uploaded_by = $1
 ORDER BY a.created_at ASC
"""

_LETTERS_OF_DOCUMENT_SQL = """
SELECT decision_at, answered_at FROM document_appeals WHERE document_id = $1
"""

_INSERT_LETTER_SQL = """
INSERT INTO document_appeals (document_id, decision_at, subject, body, snapshot)
VALUES ($1, $2, $3, $4, $5::jsonb)
"""


def _trang_thai(r) -> str:
    """Mã trạng thái mà người đóng góp đọc. Backend quyết mã, frontend chỉ tra bảng — cùng nếp
    `LY_DO_TRUOT` ở approval-tab.tsx: câu chữ đổi được mà không phải deploy lại cả hai bên.

    🚨 THỨ TỰ XÉT LÀ MỘT PHẦN CỦA LUẬT: hành động của admin thắng hành động của người đăng. Cả hai
    đường đều ghi `deleted_at`, nên xét `deleted_at` trước là tài liệu bị từ chối hiện thành "bạn tự
    gỡ" — đổ lỗi cho người đăng về một việc họ không làm.

    `unapproved_at` là thứ duy nhất phân biệt "đã vào thư viện rồi bị rút xuống" với "bị từ chối ngay
    từ đầu": `reject_document` và `unapprove_document` ghi CÙNG bộ cột approval_* (xem migration 063).
    """
    if r["approval_status"] == "rejected":
        return "da_go_sau_duyet" if r["unapproved_at"] is not None else "tu_choi"
    if r["deleted_at"] is not None:
        return "ban_tu_go"
    return "da_duyet" if r["approval_status"] == "approved" else "cho_duyet"


def _mot_luot(g, doc_type: str) -> dict:
    """Một lượt quyết trong sổ. Từ Đợt 11 một tài liệu có NHIỀU dòng (mỗi dòng là phần chênh), nên
    đây là danh sách chứ không phải một bản ghi.

    Nhãn xếp theo thang của CHÍNH loại tài liệu đó (Đợt 19) — nhãn dùng chung như "nằm ngoài phạm vi
    thưởng" không được nhảy lên trước trục độ mới của một giáo trình."""
    # asyncpg trả JSONB dạng str → parse về list; NULL giữ nguyên nghĩa "không có nhãn nào".
    raw = g["tags"]
    tags = json.loads(raw) if isinstance(raw, str) else (raw or [])
    return {
        "tokens": g["granted_tokens"],
        "luc": g["granted_at"].isoformat(),
        "message": g["approval_message"],
        "nhan": reward_rubric.nhan_cho_nguoi_dong_gop(tags, doc_type),
        "da_thu_hoi": g["revoked_at"] is not None,
        "ly_do_thu_hoi": g["revoked_reason"],
    }


def _khoi_thuong(luot_so: list, doc_type: str) -> Optional[dict]:
    """Khối thưởng của một tài liệu, hoặc None khi CHƯA CÓ DÒNG SỔ NÀO.

    🚨 None và `tong_da_cap = 0` là HAI CHUYỆN KHÁC NHAU, frontend phải nói hai câu khác nhau:
      · None  = chương trình thưởng chưa từng chạm tới tài liệu này (25/26 tài liệu người thật đã
                duyệt trong kho hôm nay — migration 056 cố ý không hồi tố).
      · 0     = đã có lượt quyết thật, và bản thân nó lại có HAI nghĩa (sửa 13/09/2026):
                (a) admin QUYẾT cấp 0. Message KHÔNG phải lúc nào cũng có: nhãn chặn kéo mức đề xuất
                    về 0, cấp 0 là khớp đề xuất nên luật message bắt buộc không kích hoạt.
                (b) đã cấp rồi bị THU HỒI hết — `da_thu_hoi > 0`. Đọc 0 theo nghĩa (a) là in "không có
                    thưởng" ngay trên dòng "đã thu hồi 50.000 token".
      Huỷ duyệt thu hồi cả dòng 0 token, nên phân biệt (a)/(b) bằng TỔNG `da_thu_hoi`, không bằng cờ
      `da_thu_hoi` của từng lượt.

    `ly_do_thu_hoi` cố ý giữ nguyên kể cả khi trùng nguyên văn `ly_do_tu_choi` (huỷ duyệt ghi cùng một
    câu vào cả hai cột). Hai thứ khác vòng đời: lý do cấp tài liệu chỉ được trả khi tài liệu còn đang bị
    gỡ, còn lý do trên dòng sổ thì mãi mãi. Không in lại là việc của view (profile/rewardBlock.ts).
    """
    if not luot_so:
        return None
    return {
        "tong_da_cap": sum(g["granted_tokens"] for g in luot_so if g["revoked_at"] is None),
        "da_thu_hoi": sum(g["granted_tokens"] for g in luot_so if g["revoked_at"] is not None),
        "luot": [_mot_luot(g, doc_type) for g in luot_so],
    }


def _build_card(r, grants: list) -> dict:
    """MỘT thẻ tài liệu đúng như người đóng góp đọc — dùng CHUNG cho danh sách và cho ảnh chụp lúc gửi
    kháng nghị (Đợt 14).

    Hai đường cùng một hàm nên snapshot KHÔNG THỂ chứa thứ người dùng không được thấy: H3 và luật
    "không gọi tên bản trùng" đi theo hình dạng dữ liệu, không theo trí nhớ của người viết route."""
    trang_thai = _trang_thai(r)
    thuong = _khoi_thuong(grants, r["doc_type"])
    card = {
        "id":          str(r["id"]),
        "doc_type":    r["doc_type"],
        "file_name":   r["file_name"],
        "description": r["description"],
        "url":         r["url"],
        # Tệp gốc phục vụ qua StaticFiles, KHÔNG qua DB, nên tài liệu đã gỡ vẫn mở được — đúng
        # điều cần cho những thẻ phải giải thích nhất. Cố ý KHÔNG link sang /documents/{id}:
        # endpoint đó lọc `deleted_at` nên sẽ 404 ngay trên tài liệu bị từ chối.
        "image_url":   ("/files/" + quote(r["image_path"], safe="/")) if r["image_path"] else None,
        "group_id":    str(r["group_id"]) if r["group_id"] else None,
        "part_order":  r["part_order"],
        "uploaded_at": r["uploaded_at"].isoformat(),
        "course": {"id": r["course_id"], "name": r["course_name"], "code": r["course_code"]}
                  if r["course_id"] else None,
        "trang_thai": trang_thai,
        "quyet_dinh_luc": r["approval_reviewed_at"].isoformat() if r["approval_reviewed_at"] else None,
        "ly_do_tu_choi": r["approval_reject_reason"]
                         if trang_thai in ("tu_choi", "da_go_sau_duyet") else None,
    }
    if thuong is not None:
        card["thuong"] = thuong
    return card


def _letter_for_contributor(a) -> dict:
    """Một thư như người gửi đọc lại: thư của họ, và câu trả lời ký "ADMIN Somethink" nếu đã có."""
    return {
        "subject": a["subject"],
        "body": a["body"],
        "sent_at": a["created_at"].isoformat(),
        "outcome": a["outcome"],
        "reply": a["reply"],
        "replied_at": a["answered_at"].isoformat() if a["answered_at"] else None,
    }


@router.get("/contributions")
async def my_contributions(user: dict = Depends(get_current_user)):
    """Tài liệu của người đang đăng nhập, kèm quyết định duyệt và quyết định thưởng.

    Ba câu truy vấn rồi gộp trong Python, KHÔNG phải một câu JOIN: từ Đợt 11 một tài liệu có nhiều
    dòng sổ (và từ Đợt 14 nhiều thư), JOIN thẳng sẽ nhân bản dòng tài liệu mà không có gì báo lỗi (đúng
    cái bẫy migration 064 đã ghi lại cho `list_approval_documents`)."""
    uid = UUID(user["sub"])
    pool = get_pool()
    async with pool.acquire() as conn:
        docs = await conn.fetch(_TAI_LIEU_SQL, uid)
        grants = await conn.fetch(_SO_THUONG_SQL, uid)
        letters = await conn.fetch(_LETTERS_SQL, uid)

    theo_tai_lieu: dict = {}
    for g in grants:
        theo_tai_lieu.setdefault(g["document_id"], []).append(g)

    letters_by_document: dict = {}
    for a in letters:
        letters_by_document.setdefault(a["document_id"], []).append(a)

    items = []
    for r in docs:
        item = _build_card(r, theo_tai_lieu.get(r["id"], []))
        doc_letters = letters_by_document.get(r["id"], [])
        # Tính TRƯỚC khi gắn khối `appeal`: luật đọc đúng cái thẻ mà snapshot sẽ chụp.
        item["appeal"] = {
            "can_send": appeals.blocked_reason(item, r["approval_reviewed_at"], doc_letters) is None,
            "letters": [_letter_for_contributor(a) for a in doc_letters],
        }
        items.append(item)

    return {
        "tai_lieu": items,
        # 🚨 CỐ Ý KHÔNG CÓ TỔNG THU HỒI (bỏ 13/09/2026), đừng thêm lại. Mỗi khoản thu hồi đã hiện trên đúng
        # thẻ của nó (`thuong.da_thu_hoi`). Một tổng trọn đời chỉ nuôi được một dải báo đỏ không bao giờ
        # tắt, và dải đó sai ngay khi kháng nghị thắng: khoản cũ vẫn "đã thu hồi" dù người ta đã được cấp lại.
        "tong": {
            "so_tai_lieu":  len(items),
            "so_da_duyet":  sum(1 for i in items if i["trang_thai"] == "da_duyet"),
            "token_da_nhan": sum(i["thuong"]["tong_da_cap"] for i in items if "thuong" in i),
        },
    }


class AppealBody(BaseModel):
    """Đúng HAI trường. 🚨 Cố ý KHÔNG có trường người nhận: thư luôn tới "ADMIN Somethink", nên không ai
    nhắm được vào một admin cụ thể — khoá ở giao diện thôi thì một request tự dựng vẫn đi được."""
    subject: str
    body: str


@router.post("/contributions/{document_id}/appeal")
async def send_appeal(document_id: UUID, payload: AppealBody, user: dict = Depends(get_current_user)):
    """Người đóng góp gửi MỘT thư kháng nghị về quyết định đang hiện trên thẻ (Đợt 14).

    Gửi thư KHÔNG đổi trạng thái tài liệu — chỉ quyết định của admin mới đổi (routes/admin.py::
    answer_appeal). Thứ duy nhất hệ thống làm thay người gửi là chụp lại thẻ họ đang thấy.

    Hai luật chống lặp nằm ở unique index của migration 068; `appeals.blocked_reason` chỉ để trả lời
    trước bằng một câu tử tế. Hai cú bấm Gửi đua nhau vẫn đụng index — bắt lại thành 409."""
    subject, body = payload.subject.strip(), payload.body.strip()
    problem = appeals.letter_problem(subject, body)
    if problem:
        raise HTTPException(400, problem)

    uid = UUID(user["sub"])
    pool = get_pool()
    async with pool.acquire() as conn:
        r = await conn.fetchrow(_ONE_DOCUMENT_SQL, uid, document_id)
        if r is None:
            # Không phân biệt "không có" với "của người khác" — không lộ sự tồn tại.
            raise HTTPException(404, "Không tìm thấy tài liệu")
        grants = await conn.fetch(_GRANTS_OF_DOCUMENT_SQL, uid, document_id)
        letters = await conn.fetch(_LETTERS_OF_DOCUMENT_SQL, document_id)

        card = _build_card(r, grants)
        code = appeals.blocked_reason(card, r["approval_reviewed_at"], letters)
        if code is not None:
            raise HTTPException(409, appeals.BLOCKED_MESSAGES[code])

        try:
            await conn.execute(
                _INSERT_LETTER_SQL,
                document_id, r["approval_reviewed_at"], subject, body,
                json.dumps(card, ensure_ascii=False),
            )
        except asyncpg.UniqueViolationError as exc:
            code = (
                "decision_already_appealed"
                if exc.constraint_name == "uq_document_appeals_decision" else "open_letter"
            )
            raise HTTPException(409, appeals.BLOCKED_MESSAGES[code])

    logger.info("appeal.sent document_id=%s by=%s", document_id, uid)
    return {"ok": True}
