"""
Lưu hội thoại chatbot vĩnh viễn (nhóm F1, 06/08/2026) — bảng `chat_conversations`, migration 043.

Vì sao module riêng chứ không nhét vào route, theo đúng nếp `app/budget.py`: quy tắc quan trọng nhất
của F1 là một quy tắc về DỮ LIỆU, không phải về HTTP, nên nó phải sống cạnh câu SQL thi hành nó.

🚨 QUY TẮC ĐÓ: XOÁ HỘI THOẠI KHÔNG BAO GIỜ ĐƯỢC HOÀN LẠI TRẦN CHI TIÊU.
`budget.da_dung()` cộng token bằng `sum(...) FROM chat_answers WHERE created_at >= đầu ngày` — tức sổ
cái CHÍNH LÀ cái trần. Nếu đường xoá đụng tới `chat_answers` thì mở ra: hỏi tới khi chạm trần → xoá
hội thoại → sổ cái tụt về 0 → hỏi tiếp, vô hạn. Không cảnh báo, không log, và là thao tác MỘT NÚT
BẤM. Càng đúng hơn khi hệ điểm-đóng-góp ra đời: lúc đó xoá hội thoại chính là in điểm.
⇒ `xoa_mem()` chỉ đặt `deleted_at`. Và khoá ngoại `chat_answers.conversation_id` là `ON DELETE SET
NULL` để ngay cả một lệnh DELETE gõ tay cũng không giết được dòng chi phí (xem migration 043).

⚠ LƯU VĨNH VIỄN ≠ NHỚ VĨNH VIỄN, nhưng ranh giới đã dịch (14/08/2026). Phần VĂN BẢN vẫn y như F1:
model chỉ thấy `answering.MAX_HISTORY_TURNS = 4` lượt gần nhất, do CLIENT gửi kèm. Phần TÀI LIỆU thì
khác — `routes/chat.py::_doc_luot_truoc` nay đọc ngược `chat_answers` theo `conversation_id` để mang
đề của lượt trước sang lượt sau. Bảng này vì thế thôi chỉ là thứ NGƯỜI đọc lại được; nó là bộ nhớ tài
liệu của cả hội thoại. Xem `chat_answers.cite_map` (migration 046).

Từ migration 093 bảng còn chứa hội thoại của panel Hỏi AI trên trang tài liệu (`document_id` khác NULL, tạo ở
`app/document_chat.py`). Mọi câu SQL ở đây lọc `document_id IS NULL`: /chat không liệt kê, không sửa, không xoá,
không gửi tiếp được chúng.
"""

import json
import logging
import re
import unicodedata
import uuid
from typing import Optional

logger = logging.getLogger("app.conversations")

# Đủ đọc trong một thanh bên hẹp; cắt ở đây chứ không để giao diện tự lo. Tên đặt tay cũng chịu đúng trần
# này — đổi thì đổi cả CONVERSATION_TITLE_MAX (lib/api.ts).
MAX_TITLE = 80
MAX_DANH_SACH = 50      # số hội thoại tối đa một lần đọc — đổi thì đổi cả CONVERSATION_PAGE_SIZE (lib/api.ts)
MAX_LUOT = 200          # số lượt tối đa dựng lại cho MỘT hội thoại — xem docstring `luot_cua`
MAX_GHIM = 10           # số cuộc ghim tối đa mỗi người — đổi thì đổi cả MAX_PINNED (lib/api.ts)

_KHOANG_TRANG = re.compile(r"\s+")


def dat_ten(cau_hoi: str) -> str:
    """Tiêu đề hội thoại = câu hỏi đầu tiên, gộp khoảng trắng, cắt ≤ `MAX_TITLE`.

    🚨 CỐ Ý KHÔNG nhờ model đặt tên. Mỗi hội thoại mới sẽ tốn thêm một lệnh gọi Gemini, mà lệnh đó
    tính vào đúng cái trần chi tiêu F1 đang đi bảo vệ — trả tiền để đặt tên cho thứ người dùng đọc
    một lần rồi thôi. Miễn phí và tất định thì hơn; muốn đẹp hơn thì đổi đúng hàm này.

    Câu rỗng gần như không thể xảy ra (`_lam_sach` ở route đã chặn), nhưng `title` là NOT NULL nên
    vẫn phải có đường lui.
    """
    gon = _KHOANG_TRANG.sub(" ", (cau_hoi or "").strip())
    if not gon:
        return "Hội thoại mới"
    return gon if len(gon) <= MAX_TITLE else gon[: MAX_TITLE - 1].rstrip() + "…"


def chuan_hoa_ten(raw: Optional[str]) -> Optional[str]:
    """Tên người dùng tự đặt → dạng lưu, hoặc None nếu không nhận.

    Gộp khoảng trắng bằng đúng `_KHOANG_TRANG` của `dat_ten` để tên đặt tay và tên tự động cùng một dạng.
    Nhưng KHÔNG cắt như `dat_ten`: gõ quá `MAX_TITLE` thì báo lỗi, đừng âm thầm bỏ phần người dùng đã gõ
    (giao diện đã chặn ở đúng số đó).

    None khi rỗng, dài hơn `MAX_TITLE`, hoặc còn ký tự điều khiển: NUL làm Postgres ném lỗi (thành 500),
    các ký tự khác thì vô hình trên thanh bên.
    """
    gon = _KHOANG_TRANG.sub(" ", raw or "").strip()
    if not gon or len(gon) > MAX_TITLE:
        return None
    if any(unicodedata.category(ch) == "Cc" for ch in gon):
        return None
    return gon


async def tao(conn, user_id: str, cau_hoi: str, *, title_source: str = "question",
              document_id: Optional[uuid.UUID] = None) -> uuid.UUID:
    """Tạo hội thoại mới cho lượt hỏi đầu tiên. Trả về id.

    Gọi TRƯỚC khi stream để `conversation_id` kịp đi trong event `filters` (event đầu tiên) — người
    dùng ngắt giữa chừng thì lượt dở vẫn phải gắn đúng chỗ, mà lúc đó `done` không bao giờ tới.

    Hệ quả: một lượt hỏng ngay từ đầu sẽ để lại hội thoại RỖNG. Không dọn, và cũng không cần job dọn:
    `danh_sach()` chỉ hiện hội thoại có ≥1 lượt nên nó vô hình.

    Gửi file đính kèm khi chưa có hội thoại cũng tạo hội thoại ở đây, với `cau_hoi` là tên file và
    `title_source='file'` (migration 074): lượt hỏi đầu tiên sẽ đổi tên theo câu hỏi.

    `document_id` khác None = hội thoại của panel Hỏi AI trên trang tài liệu (migration 093, `app/document_chat.py`).
    Mọi hàm khác của module này lọc `document_id IS NULL`, nên /chat không bao giờ thấy hội thoại đó.
    """
    return await conn.fetchval(
        "INSERT INTO chat_conversations (user_id, title, title_source, document_id) "
        "VALUES ($1, $2, $3, $4) RETURNING id",
        uuid.UUID(user_id), dat_ten(cau_hoi), title_source, document_id,
    )


async def retitle_from_question(conn, conv_id: uuid.UUID, cau_hoi: str) -> bool:
    """Hội thoại tạo lúc gửi file (`title_source = 'file'`, tên tạm là tên file) lấy tên theo câu hỏi đầu tiên.

    → True nếu vừa đổi. Điều kiện nằm trong chính câu UPDATE nên chỉ đổi đúng MỘT lần, kể cả hai lượt chạy song
    song: lượt sau thấy `title_source = 'question'` và không đụng gì. Gọi ở `routes/chat.py::chat_answer`.
    """
    kq = await conn.execute(
        "UPDATE chat_conversations SET title = $2, title_source = 'question' "
        "WHERE id = $1 AND title_source = 'file'",
        conv_id, dat_ten(cau_hoi),
    )
    return kq.endswith(" 1")


async def kiem_chu(conn, conv_id: str, user_id: str) -> Optional[uuid.UUID]:
    """Hội thoại này có phải của người đó, và còn sống không → UUID hợp lệ, hoặc None.

    Gộp ba phép kiểm vào một vì cả ba đều dẫn tới CÙNG một câu trả lời 404: id rác, hội thoại của
    người khác, hội thoại đã xoá mềm. Trả 403 cho ca thứ hai là xác nhận với người hỏi rằng cái id họ
    đoán có thật — 404 không nói gì cả.

    Hội thoại gắn tài liệu (migration 093) cũng ra None: /chat không gửi tiếp, không đọc, không đính kèm file vào
    nó. Panel tài liệu kiểm quyền bằng hàm riêng (`document_chat.check_conversation`).
    """
    try:
        cid = uuid.UUID(conv_id)
    except (ValueError, AttributeError, TypeError):
        return None
    co = await conn.fetchval(
        "SELECT 1 FROM chat_conversations "
        "WHERE id = $1 AND user_id = $2 AND deleted_at IS NULL AND document_id IS NULL",
        cid, uuid.UUID(user_id),
    )
    return cid if co else None


# `EXISTS` (không phải JOIN + GROUP BY) để hội thoại RỖNG tự vô hình mà không cần job dọn nào.
# `so_luot`/`luot_cuoi` lấy bằng LATERAL trên cùng index `chat_answers_conv_idx`.
# Không có cột `updated_at` — xem lý do ở migration 043: cột đó phải ghi trong `_ghi_log`, mà hàm ấy
# nuốt mọi lỗi có chủ ý, nên ghi hụt một lần là danh sách xếp sai vĩnh viễn trong im lặng.
#
# Phần chung của danh sách, nhóm ghim và dòng trả về sau PATCH: cả ba cùng một điều kiện hiện (của mình,
# chưa xoá, có ≥1 lượt) và cùng một hình dạng, nên giao diện thay dòng nào vào đâu cũng khớp.
_CUOC_SQL = """
SELECT c.id, c.title, c.created_at, c.pinned_at, s.so_luot, s.luot_cuoi
FROM chat_conversations c
JOIN LATERAL (
  SELECT count(*)::int AS so_luot, max(a.created_at) AS luot_cuoi
  FROM chat_answers a WHERE a.conversation_id = c.id
) s ON s.so_luot > 0
WHERE c.user_id = $1 AND c.deleted_at IS NULL AND c.document_id IS NULL
"""

_DANH_SACH_SQL = _CUOC_SQL + """
  AND ($2::timestamptz IS NULL OR s.luot_cuoi < $2)
ORDER BY s.luot_cuoi DESC
LIMIT $3
"""

_GHIM_SQL = _CUOC_SQL + """
  AND c.pinned_at IS NOT NULL
ORDER BY c.pinned_at DESC
LIMIT $2
"""

_MOT_CUOC_SQL = _CUOC_SQL + """
  AND c.id = $2
"""


def _dong(r) -> dict:
    return {
        "id": str(r["id"]),
        "title": r["title"],
        "created_at": r["created_at"].isoformat(),
        "so_luot": r["so_luot"],
        "luot_cuoi": r["luot_cuoi"].isoformat(),
        "pinned_at": r["pinned_at"].isoformat() if r["pinned_at"] else None,
    }


async def danh_sach(conn, user_id: str, limit: int = MAX_DANH_SACH, before=None) -> list[dict]:
    """Hội thoại của một người, mới nhất trước. `before` = con trỏ trên `luot_cuoi`.

    Xếp theo LƯỢT CUỐI chứ không theo `created_at`: hội thoại tạo tuần trước mà vừa hỏi tiếp sáng nay
    thì phải nằm trên cùng — đó mới là thứ người dùng đang tìm.

    Cuộc đang ghim VẪN có mặt ở đây, đúng chỗ theo `luot_cuoi`; giao diện tự bỏ chúng khỏi nhóm thời gian.
    """
    rows = await conn.fetch(
        _DANH_SACH_SQL, uuid.UUID(user_id), before, max(1, min(int(limit), MAX_DANH_SACH))
    )
    return [_dong(r) for r in rows]


async def da_ghim(conn, user_id: str) -> list[dict]:
    """Các cuộc đang ghim của một người, ghim sau đứng trên, tối đa `MAX_GHIM`.

    Trả RIÊNG chứ không trộn vào `danh_sach()`: con trỏ "Xem thêm" là `luot_cuoi` của cuộc CUỐI trong
    danh sách, trộn một cuộc ghim cũ vào đó là nhảy cóc qua mọi cuộc ở giữa. Đi riêng thì một cuộc ghim
    cũ hơn cả trang đầu vẫn hiện trong nhóm "Đã ghim".
    """
    rows = await conn.fetch(_GHIM_SQL, uuid.UUID(user_id), MAX_GHIM)
    return [_dong(r) for r in rows]


# `mode`/`used_vector`/`error` đi kèm để giao diện dựng lại ĐÚNG thứ người dùng đã thấy: lượt bị trần
# chặn (mode='list' + used_vector=true + error LIKE 'budget:%') hiện nguồn mà không có câu trả lời,
# khác hẳn lượt `list` thật (câu thuần metadata). Suy từ mỗi `answer IS NULL` là gộp nhầm hai ca.
#
# `filters` (bộ lọc ĐÃ GIẢI của lượt đó) không phải để hiện — nó đi ngược lên client rồi quay lại làm
# `prev_filters` cho câu hỏi TIẾP THEO trong hội thoại vừa mở lại. Thiếu nó thì "năm ngoái" không còn
# gì để suy ra 2022-2023 nữa và truy hồi trượt TRONG IM LẶNG (`query_rewrite.hieu_cau_hoi_tiep`).
#
# LEFT JOIN phản hồi của CHÍNH người đang đọc: mở lại cuộc cũ mà 👍/👎 trắng trơn trên câu mình đã
# chấm thì giao diện đang nói dối. `chat_feedback` là con trỏ MỀM (không FK — migration 042) nên
# JOIN trên `answer_id` là đúng đường duy nhất; `created_by` để phản hồi người khác không lọt sang.
_LUOT_SQL = """
SELECT a.id, a.query, a.answer, a.citations, a.dropped, a.source_ids, a.context_ids,
       a.filters, a.relaxed, a.context_chunks, a.cite_map, a.mode, a.used_vector, a.error,
       a.model, a.created_at, a.attachment_chunks, a.attachment_cite_map,
       f.sentiment, f.reasons, f.comment
FROM chat_answers a
LEFT JOIN chat_feedback f ON f.answer_id = a.id AND f.created_by = $2
WHERE a.conversation_id = $1
ORDER BY a.created_at
LIMIT $3
"""


def _jsonb(v):
    """Cột jsonb → dict/list Python.

    🚨 `app/db.py` KHÔNG đặt `set_type_codec` cho jsonb, nên asyncpg trả về **chuỗi**. Đường ghi không
    lộ chuyện này (nó `json.dumps` rồi ép `::jsonb`), nên chỗ duy nhất cắn là đường ĐỌC — và cắn im
    lặng: `filters` thành một chuỗi JSON thì client vẫn nhận được "một cái gì đó" ở đúng khoá đó.
    """
    if v is None or isinstance(v, (dict, list)):
        return v
    try:
        return json.loads(v)
    except (ValueError, TypeError):
        logger.warning("conversations.jsonb_hong: %.80s", v)
        return None


def _budget(error: Optional[str]) -> Optional[str]:
    """`'budget:chung'` → `'chung'`; mọi giá trị `error` khác → None.

    Cùng bảng mã với event `filters.budget` của lượt đang chạy, để giao diện chỉ phải hiểu MỘT hình
    dạng cho cả lượt mới lẫn lượt đọc lại từ lịch sử.
    """
    if error and error.startswith("budget:"):
        return error[len("budget:"):] or None
    return None


async def luot_cua(conn, conv_id: uuid.UUID, user_id: str) -> list[dict]:
    """Các lượt của một hội thoại, cũ → mới. Nguồn chưa được dựng lại (xem `routes/chat.py`).

    KHÔNG lọc lượt hỏng: lượt bị trần chặn, lượt `client_disconnected`, lượt `list` — tất cả đều là
    thứ người dùng ĐÃ THẤY, nên tất cả đều thuộc về hội thoại. Lọc bớt là để lịch sử nói dối.

    `MAX_LUOT` là chốt chặn, không phải phân trang: trần chi tiêu cho ~4-8 lượt sinh/người/ngày nên
    một hội thoại chạm 200 lượt là chuyện bất thường đáng đi xem, không phải chuyện cần cuộn tiếp.

    `user_id` CHỈ dùng để lọc phản hồi 👍/👎 của chính người đó — quyền đọc hội thoại đã được
    `kiem_chu()` xét xong trước khi gọi hàm này, đừng nhầm hai việc.
    """
    rows = await conn.fetch(_LUOT_SQL, conv_id, uuid.UUID(user_id), MAX_LUOT)
    return [
        {
            "answer_id": str(r["id"]),
            "query": r["query"],
            "answer": r["answer"],
            "citations": list(r["citations"]),
            "dropped": list(r["dropped"]),
            "source_ids": [str(x) for x in r["source_ids"]],
            "context_ids": [str(x) for x in r["context_ids"]],
            "filters": _jsonb(r["filters"]),
            # 🚨 Phải đi CÙNG `filters`, không được bỏ lại. Giao diện hiện bộ lọc thành chip; thiếu
            # `relaxed` thì mở lại một cuộc cũ sẽ hiện "Học kỳ I" như thể nó đang có hiệu lực, trong
            # khi thang nới lỏng đã bỏ nó từ lúc hỏi. Đó đúng là kiểu nói dối mà đợt này đi chữa.
            "relaxed": list(r["relaxed"]),
            # Tiêu thụ bởi `routes/chat.py::doc_hoi_thoai` để dựng `sources`, rồi `pop` khỏi payload —
            # client nhận đoạn trích trong từng thẻ nguồn, không nhận thêm một bản thứ hai ở đây.
            "context_chunks": _jsonb(r["context_chunks"]),
            # Cùng đường đi và cùng lý do `pop`: nó là bảng tra để dựng `cite_index`, không phải dữ
            # liệu giao diện. NULL ⇒ lượt trước migration 046 ⇒ dựng số theo vị trí trong context_ids.
            "cite_map": _jsonb(r["cite_map"]),
            # File đính kèm (Plan B, migration 076): cùng đường đi và cùng lý do `pop` với hai khoá trên. Route
            # dựng `attachment_sources` từ đây.
            "attachment_chunks": _jsonb(r["attachment_chunks"]),
            "attachment_cite_map": _jsonb(r["attachment_cite_map"]),
            "mode": r["mode"],
            "used_vector": r["used_vector"],
            # Chỉ phơi phần "vì sao lượt này không trọn vẹn" mà người dùng cần biết. Thông điệp
            # exception thô (`ValueError: …`) là chuyện nội bộ, không đẩy ra client.
            "budget": _budget(r["error"]),
            "ngat_giua_chung": r["error"] == "client_disconnected",
            "model": r["model"],
            "created_at": r["created_at"].isoformat(),
            # None = chưa chấm. Backend upsert theo (answer_id, created_by) nên đổi ý được — giao diện
            # phải hiện đúng trạng thái đã chấm, nếu không người dùng bấm lại và tưởng vừa chấm lần đầu.
            "feedback": {
                "sentiment": r["sentiment"],
                "reasons": list(r["reasons"] or []),
                "comment": r["comment"],
            } if r["sentiment"] else None,
        }
        for r in rows
    ]


async def xoa_mem(conn, conv_id: str, user_id: str) -> bool:
    """Xoá hội thoại khỏi tầm mắt người dùng. → True nếu có gì để xoá.

    🚨 CHỈ đặt `deleted_at`. TUYỆT ĐỐI không `DELETE FROM chat_answers` ở đây, và cũng đừng "dọn dẹp"
    chúng bằng một job chạy đêm — xem khối 🚨 ở đầu file. Người dùng mất quyền đọc lại; sổ cái vẫn
    nhớ họ đã tiêu bao nhiêu.

    Một câu UPDATE làm luôn cả ba việc (kiểm quyền, kiểm còn sống, kiểm luỹ đẳng) — theo đúng khuôn
    `routes/documents.py::delete_document`. Xoá lại lần hai trả False chứ không lỗi.
    """
    try:
        cid = uuid.UUID(conv_id)
    except (ValueError, AttributeError, TypeError):
        return False
    kq = await conn.execute(
        "UPDATE chat_conversations SET deleted_at = now() "
        "WHERE id = $1 AND user_id = $2 AND deleted_at IS NULL AND document_id IS NULL",
        cid, uuid.UUID(user_id),
    )
    return kq.endswith(" 1")


class HetChoGhim(Exception):
    """Đã ghim đủ `MAX_GHIM` cuộc — route trả 409."""


# Khoá theo từng người, giữ tới hết transaction, theo khuôn `budget._LOCK_REWARD_DEBT_SQL`: hai lần ghim
# cùng lúc (hai tab) không được cùng đếm thấy 9 rồi cùng ghi thành 11.
_KHOA_GHIM_SQL = "SELECT pg_advisory_xact_lock(hashtextextended('chat_pin:' || $1::text, 0))"

_KHOA_CUOC_SQL = """
SELECT c.pinned_at FROM chat_conversations c
WHERE c.id = $1 AND c.user_id = $2 AND c.deleted_at IS NULL AND c.document_id IS NULL
  AND EXISTS (SELECT 1 FROM chat_answers a WHERE a.conversation_id = c.id)
FOR UPDATE
"""

_DEM_GHIM_SQL = """
SELECT count(*) FROM chat_conversations
WHERE user_id = $1 AND deleted_at IS NULL AND pinned_at IS NOT NULL
"""


async def sua(conn, conv_id: str, user_id: str, *, title: Optional[str] = None,
              pinned: Optional[bool] = None) -> Optional[dict]:
    """Đổi tên và/hoặc ghim, bỏ ghim một hội thoại → dòng mới (cùng hình dạng `danh_sach`), hoặc None.

    None ⇔ 404, cùng các ca với `kiem_chu` cộng thêm hội thoại RỖNG: danh sách không hiện thì không sửa
    được. `title` phải đã qua `chuan_hoa_ten`; None = không đổi tên.

    Ghim lại một cuộc đang ghim giữ nguyên mốc cũ (luỹ đẳng: bấm hai lần không nhảy lên đầu nhóm). Ghim
    cuộc mới khi đã đủ `MAX_GHIM` ⇒ `HetChoGhim`, và cả transaction lùi lại, kể cả phần đổi tên.
    Bỏ ghim không cần khoá: nó chỉ làm số cuộc ghim giảm đi.

    Đây là đường ghi DUY NHẤT vào `title` sau lúc tạo: hỏi tiếp không đặt lại tên (xem `tao`). Ngoại lệ
    duy nhất (migration 074): hội thoại tạo từ file đính kèm (`title_source = 'file'`, tên tạm là tên file)
    được đổi tên theo câu hỏi ĐẦU TIÊN, một lần (`retitle_from_question`).
    """
    try:
        cid = uuid.UUID(conv_id)
    except (ValueError, AttributeError, TypeError):
        return None
    uid = uuid.UUID(user_id)
    async with conn.transaction():
        if pinned:
            await conn.execute(_KHOA_GHIM_SQL, str(uid))
        cuoc = await conn.fetchrow(_KHOA_CUOC_SQL, cid, uid)
        if cuoc is None:
            return None
        if title is not None:
            await conn.execute("UPDATE chat_conversations SET title = $2 WHERE id = $1", cid, title)
        if pinned and cuoc["pinned_at"] is None:
            if await conn.fetchval(_DEM_GHIM_SQL, uid) >= MAX_GHIM:
                raise HetChoGhim()
            await conn.execute("UPDATE chat_conversations SET pinned_at = now() WHERE id = $1", cid)
        elif pinned is False:
            await conn.execute("UPDATE chat_conversations SET pinned_at = NULL WHERE id = $1", cid)
        return _dong(await conn.fetchrow(_MOT_CUOC_SQL, uid, cid))
