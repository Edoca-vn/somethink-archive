"""
Đính kèm PDF trong chat Trợ giảng (Plan B): lưu file gốc và giữ các trần.
Theo nếp `app/conversations.py`, luật dữ liệu sống cạnh câu SQL thi hành nó; `routes/chat_attachments.py` chỉ
lo HTTP.

Một file đi qua đây theo thứ tự: route đọc tối đa `max_bytes() + 1` byte → `validate_pdf` (kích thước, chữ ký,
mật khẩu, số trang; chưa đụng DB) → `create` (một transaction: khoá theo người, kiểm chủ hội thoại, trùng file,
các trần, ghi `original.pdf`, INSERT `status='uploaded'`). Trích, chunk, embed chạy nền ở `app/attachment_pipeline.py`
(B3): `uploaded → extracting → embedding → ready | failed`, mã lỗi xử lý ở `PROCESS_ERRORS`.

🚨 KHÔNG CÓ XOÁ CỨNG. `soft_delete` chỉ đặt `deleted_at`, file trên đĩa giữ nguyên. Vì thế trần dung lượng là
trần TRỌN ĐỜI, và cả nó lẫn trần ngày đều đếm luôn file đã xoá: không đếm thì xoá rồi gửi lại là lách được cả hai.
"""

import asyncio
import hashlib
import logging
import os
import re
import shutil
import unicodedata
import uuid
from pathlib import Path
from typing import Optional

import pypdfium2 as pdfium

from . import conversations, pdf_render, pdf_vision
from .budget import MUI_GIO
from .config import CHAT_UPLOADS_DIR

logger = logging.getLogger("app.chat_attachments")

# Các trần, đổi qua env (khai ở CẢ HAI compose). `or` để biến có mặt mà rỗng cũng về mặc định.
# Route và test đọc qua thuộc tính module (`chat_attachments.MAX_PAGES`), đừng `from … import`: test monkeypatch ở đây.
MAX_MB = int(os.getenv("ATTACH_MAX_MB") or "20")                             # Caddy `max_size 25MB` phải luôn lớn hơn
MAX_PAGES = int(os.getenv("ATTACH_MAX_PAGES") or "150")
MAX_FILES_PER_CONV = int(os.getenv("ATTACH_MAX_FILES_PER_CONV") or "5")      # chỉ đếm file chưa xoá
UPLOADS_PER_USER_DAY = int(os.getenv("ATTACH_UPLOADS_PER_USER_DAY") or "20")  # tính cả file đã xoá; ngày theo giờ VN
STORAGE_PER_USER_MB = int(os.getenv("ATTACH_STORAGE_PER_USER_MB") or "500")   # TRỌN ĐỜI, tính cả file đã xoá

MAX_FILE_NAME = 200
ORIGINAL_NAME = "original.pdf"
_MB = 1024 * 1024
_KHOANG_TRANG = re.compile(r"\s+")


class AttachError(Exception):
    """Lỗi người dùng thấy được. Route đổi thành `HTTPException(status, detail={"code", "message"})`: giao diện
    xử lý theo `code`, còn `message` đã có sẵn số trần thật.

    Bảng mã: not_pdf 415 · too_large 413 · encrypted 422 · too_many_pages 422 · too_many_files 409 ·
    daily_limit 429 · storage_limit 409 · not_found 404.
    """

    def __init__(self, code: str, status: int, message: str):
        super().__init__(message)
        self.code = code
        self.status = status
        self.message = message


def max_bytes() -> int:
    return MAX_MB * _MB


def clean_file_name(raw: Optional[str]) -> str:
    """Tên file trình duyệt gửi lên → dạng lưu. KHÔNG đáng tin: chỉ để hiện và đặt tên hội thoại; trên đĩa file
    luôn tên `original.pdf`.

    Bỏ phần thư mục (trình duyệt cũ gửi cả đường dẫn Windows). Chuẩn hoá NFC: macOS/iOS gửi tên ở dạng NFD (chữ
    và dấu tách rời), để nguyên thì cùng một tên thành hai chuỗi khác nhau. Gộp khoảng trắng, bỏ ký tự điều khiển
    (NUL làm Postgres ném lỗi), cắt ở `MAX_FILE_NAME`.
    """
    ten = (raw or "").replace("\\", "/").rsplit("/", 1)[-1]
    ten = _KHOANG_TRANG.sub(" ", unicodedata.normalize("NFC", ten))
    ten = "".join(ch for ch in ten if unicodedata.category(ch) != "Cc").strip()
    return ten[:MAX_FILE_NAME] or "tai-lieu.pdf"


async def validate_pdf(data: bytes) -> int:
    """Kiểm một file vừa nhận, chưa đụng DB → số trang. Lỗi → AttachError.

    Route đọc tối đa `max_bytes() + 1` byte, nên dài hơn `max_bytes()` nghĩa là file vượt trần.
    Tự kiểm chữ ký `%PDF-` chứ không dùng `documents._sniff_ok`: hàm đó nhận cả ảnh.
    """
    if len(data) > max_bytes():
        raise AttachError("too_large", 413, f"File vượt quá {MAX_MB} MB.")
    if not data.startswith(b"%PDF-"):
        raise AttachError("not_pdf", 415, "Chỉ nhận file PDF.")
    try:
        so_trang = await asyncio.to_thread(pdf_render.count_pages, data)
    except pdf_render.EncryptedPdf:
        raise AttachError("encrypted", 422, "PDF có mật khẩu. Gỡ mật khẩu rồi gửi lại.")
    except (pdfium.PdfiumError, ValueError):
        raise AttachError("not_pdf", 415, "File PDF bị hỏng hoặc không có trang nào.")
    if so_trang > MAX_PAGES:
        raise AttachError("too_many_pages", 422, f"PDF có {so_trang} trang, vượt quá {MAX_PAGES} trang.")
    return so_trang


# Mốc đầu ngày giờ VN: đúng công thức `budget._DAU_NGAY`, xem khối 🚨 BẪY MÚI GIỜ ở `app/budget.py`.
_DAU_NGAY = f"date_trunc('day', now() AT TIME ZONE '{MUI_GIO}') AT TIME ZONE '{MUI_GIO}'"

# Khoá theo NGƯỜI, giữ tới hết transaction (khuôn `conversations._KHOA_GHIM_SQL`). Theo người chứ không theo hội
# thoại: hội thoại nào cũng của đúng một người nên khoá này đã bao trần số file mỗi hội thoại, lại chặn được hai
# upload song song (hai tab, hai hội thoại) cùng đếm thấy còn chỗ ở trần ngày hoặc trần dung lượng.
_KHOA_SQL = "SELECT pg_advisory_xact_lock(hashtextextended('chat_attach:' || $1::text, 0))"

# Một lượt quét trên index (user_id, created_at). Hai cột sau đếm CẢ file đã xoá, xem docstring đầu file.
_DEM_SQL = f"""
SELECT
  count(*) FILTER (WHERE conversation_id = $2 AND deleted_at IS NULL)::int AS trong_hoi_thoai,
  count(*) FILTER (WHERE created_at >= {_DAU_NGAY})::int AS hom_nay,
  coalesce(sum(size_bytes), 0)::bigint AS tong_byte
FROM chat_attachments
WHERE user_id = $1
"""

# File của CHÍNH MÌNH, chưa xoá, trong hội thoại cũng chưa xoá. Hội thoại đã xoá thì file trong đó coi như không
# còn: cùng một câu trả lời 404 như `conversations.kiem_chu`, không phân biệt được từ bên ngoài.
# `stats` lấy từ phiên bản trích đang dùng (B3); chưa trích thì null.
_DOC_SQL = """
SELECT a.id, a.conversation_id, a.file_name, a.size_bytes, a.page_count, a.status, a.error_code,
       a.created_at, a.storage_dir, e.stats
FROM chat_attachments a
JOIN chat_conversations c ON c.id = a.conversation_id AND c.deleted_at IS NULL
LEFT JOIN chat_attachment_extractions e ON e.id = a.active_extraction_id
WHERE a.user_id = $1 AND a.deleted_at IS NULL
"""

_THEM_SQL = """
INSERT INTO chat_attachments
  (id, conversation_id, user_id, file_name, size_bytes, sha256, page_count, status, storage_dir)
VALUES ($1, $2, $3, $4, $5, $6, $7, 'uploaded', $8)
"""

_XOA_SQL = """
UPDATE chat_attachments a SET deleted_at = now(), updated_at = now()
FROM chat_conversations c
WHERE a.id = $2 AND a.user_id = $1 AND a.deleted_at IS NULL
  AND c.id = a.conversation_id AND c.deleted_at IS NULL
"""


# Mã lỗi `attachment_pipeline` ghi vào `error_code` khi file thành `failed`. Không tự thử lại: người dùng xoá rồi
# gửi lại, và lần gửi đó tính vào trần ngày.
PROCESS_ERRORS = ("no_text_and_vision_quota", "extract_failed", "no_text", "embed_failed")


def _process_error_message(code: Optional[str]) -> Optional[str]:
    """Câu báo cho `error_code` của bước xử lý nền. Số trần đọc lúc gọi, để đổi env là câu báo đổi theo."""
    if code is None:
        return None
    messages = {
        "no_text_and_vision_quota": (
            "File là bản scan nhưng hôm nay đã hết lượt đọc trang scan (mỗi người "
            f"{pdf_vision.PAGES_PER_USER_DAY} trang mỗi ngày). Xoá file rồi gửi lại vào ngày mai."
        ),
        "extract_failed": "Không đọc được nội dung file. Xoá file rồi gửi lại sau ít phút.",
        "no_text": "File không có chữ nào để đọc, có thể toàn trang trắng.",
        "embed_failed": "Đã đọc được file nhưng chưa lưu được để tra cứu. Xoá file rồi gửi lại sau ít phút.",
    }
    return messages.get(code, "Xử lý file không thành công. Xoá file rồi gửi lại sau ít phút.")


def _dong(r) -> dict:
    """Dòng DB → hình dạng `attachment` của API. Không lộ `storage_dir`."""
    return {
        "id": r["id"],
        "conversation_id": r["conversation_id"],
        "file_name": r["file_name"],
        "size_bytes": r["size_bytes"],
        "page_count": r["page_count"],
        "status": r["status"],
        "error_code": r["error_code"],
        "error_message": _process_error_message(r["error_code"]),
        "stats": conversations._jsonb(r["stats"]),
        "created_at": r["created_at"],
    }


def _uuid(raw: str) -> Optional[uuid.UUID]:
    try:
        return uuid.UUID(raw)
    except (ValueError, AttributeError, TypeError):
        return None


def _ghi_goc(thu_muc: Path, data: bytes) -> None:
    thu_muc.mkdir(parents=True)
    (thu_muc / ORIGINAL_NAME).write_bytes(data)


async def create(conn, user_id: str, conversation_id: Optional[str], file_name: str, data: bytes,
                 page_count: int) -> tuple[dict, bool]:
    """Lưu một file đã qua `validate_pdf` → (attachment, duplicate). Lỗi → AttachError, và khi đó không để lại gì:
    không dòng, không file, không hội thoại rỗng.

    `conversation_id` None ⇒ tạo hội thoại mới tên = tên file (`title_source='file'`).
    Trùng sha256 với file chưa xoá trong cùng hội thoại ⇒ trả bản cũ, `duplicate=True`, không tính vào trần nào.
    Kiểm trước các trần, để hội thoại đã đủ file mà gửi lại đúng file đó vẫn không bị báo lỗi.

    File ghi xuống đĩa TRƯỚC khi transaction commit: dòng nào đã commit thì luôn có file đủ. Đổi lại, lỗi xảy ra
    sau lúc ghi (kể cả lúc commit) phải tự xoá thư mục vừa tạo.
    """
    uid = uuid.UUID(user_id)
    sha = await asyncio.to_thread(lambda: hashlib.sha256(data).hexdigest())
    thu_muc: Optional[Path] = None
    try:
        async with conn.transaction():
            await conn.execute(_KHOA_SQL, str(uid))
            if conversation_id is None:
                cid = await conversations.tao(conn, user_id, file_name, title_source="file")
            else:
                cid = await conversations.kiem_chu(conn, conversation_id, user_id)
                if cid is None:
                    raise AttachError("not_found", 404, "Không tìm thấy hội thoại.")
                cu = await conn.fetchrow(_DOC_SQL + "  AND a.conversation_id = $2 AND a.sha256 = $3", uid, cid, sha)
                if cu is not None:
                    return _dong(cu), True

            dem = await conn.fetchrow(_DEM_SQL, uid, cid)
            if dem["trong_hoi_thoai"] >= MAX_FILES_PER_CONV:
                raise AttachError(
                    "too_many_files", 409,
                    f"Mỗi hội thoại đính kèm tối đa {MAX_FILES_PER_CONV} file. Xoá bớt file cũ rồi gửi lại.",
                )
            if dem["hom_nay"] >= UPLOADS_PER_USER_DAY:
                raise AttachError(
                    "daily_limit", 429,
                    f"Hôm nay bạn đã gửi đủ {UPLOADS_PER_USER_DAY} file (tính cả file đã xoá). Mai gửi tiếp nhé.",
                )
            if dem["tong_byte"] + len(data) > STORAGE_PER_USER_MB * _MB:
                raise AttachError(
                    "storage_limit", 409,
                    f"Bạn đã dùng hết {STORAGE_PER_USER_MB} MB lưu file đính kèm. Xoá file không trả lại dung "
                    "lượng; cần thêm thì liên hệ admin.",
                )

            att_id = uuid.uuid4()
            storage_dir = f"{uid}/{att_id}"
            thu_muc = CHAT_UPLOADS_DIR / storage_dir
            await asyncio.to_thread(_ghi_goc, thu_muc, data)
            await conn.execute(_THEM_SQL, att_id, cid, uid, file_name, len(data), sha, page_count, storage_dir)
            moi = await conn.fetchrow(_DOC_SQL + "  AND a.id = $2", uid, att_id)
    except BaseException:
        if thu_muc is not None:
            shutil.rmtree(thu_muc, ignore_errors=True)
        raise
    return _dong(moi), False


async def list_for_conversation(conn, user_id: str, conversation_id: str) -> Optional[list[dict]]:
    """File chưa xoá của một hội thoại, cũ trước. None ⇔ hội thoại không phải của mình, đã xoá, hoặc id rác."""
    cid = await conversations.kiem_chu(conn, conversation_id, user_id)
    if cid is None:
        return None
    rows = await conn.fetch(
        _DOC_SQL + "  AND a.conversation_id = $2 ORDER BY a.created_at, a.id", uuid.UUID(user_id), cid,
    )
    return [_dong(r) for r in rows]


async def _tim(conn, user_id: str, attachment_id: str):
    aid = _uuid(attachment_id)
    if aid is None:
        return None
    return await conn.fetchrow(_DOC_SQL + "  AND a.id = $2", uuid.UUID(user_id), aid)


async def get_owned(conn, user_id: str, attachment_id: str) -> Optional[dict]:
    """Một file của chính mình → attachment, hoặc None (404)."""
    r = await _tim(conn, user_id, attachment_id)
    return _dong(r) if r is not None else None


async def original_path(conn, user_id: str, attachment_id: str) -> Optional[tuple[Path, str]]:
    """(đường dẫn `original.pdf`, tên file người dùng đặt), hoặc None (404). Cùng điều kiện với `get_owned`."""
    r = await _tim(conn, user_id, attachment_id)
    if r is None:
        return None
    return CHAT_UPLOADS_DIR / r["storage_dir"] / ORIGINAL_NAME, r["file_name"]


async def soft_delete(conn, user_id: str, attachment_id: str) -> bool:
    """Xoá MỀM một file của chính mình. False ⇔ 404, kể cả xoá lần hai. Không đụng file trên đĩa."""
    aid = _uuid(attachment_id)
    if aid is None:
        return False
    kq = await conn.execute(_XOA_SQL, uuid.UUID(user_id), aid)
    return kq.endswith(" 1")


def warn_if_storage_not_writable() -> None:
    """Gọi lúc khởi động. Thư mục mount do Docker tự tạo thì thuộc root, còn backend chạy uid 10001 ⇒ mọi upload
    hỏng 500. Đúng bẫy chown này đã làm upload tài liệu hỏng âm thầm (11–17/09/2026), nên báo ngay lúc khởi động
    thay vì đợi người dùng đầu tiên gặp. Sửa: `chown -R 10001:10001` thư mục đó."""
    if not os.access(CHAT_UPLOADS_DIR, os.W_OK | os.X_OK):
        logger.error("chat_attach.storage_not_writable: %s", CHAT_UPLOADS_DIR)
