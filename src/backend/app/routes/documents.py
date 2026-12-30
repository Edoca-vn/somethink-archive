import asyncio
import hashlib
import json
import logging
import re
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional
from urllib.parse import quote, urlparse

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response, StreamingResponse
from PIL import Image
from pydantic import BaseModel

from .. import ai_usage, dedup, drive, llm_pool, ocr_trigger, pdf_render, webpreview
from ..auth import get_current_user, get_optional_user
from ..config import UPLOADS_DIR
from ..convert import office_to_pdf
from ..db import get_pool
from ..embedding import embed_query, vec_literal
from ..link_key import link_key
from ..labeling import (
    DUAL_FIELDS,
    LABEL_MODELS,
    BookLabel,
    ExamLabel,
    extract_clue_text,
    fingerprint,
    hieu_luc_sql,
    label_book_bytes,
    label_bytes,
    label_link_bytes,
    label_link_text,
    label_note_bytes,
    label_note_text,
    norm_text,
    pick_course,
)
from ..ratelimit import enforce

# Quan sát gắn nhãn: grep "gemini." trong log backend; từng lượt thử lại nằm ở "llm_pool.retry".
logger = logging.getLogger("app.gemini")

router = APIRouter()

ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".webp", ".pdf", ".docx", ".pptx"}
SOURCE_KINDS = {"published", "self_authored"}  # nguồn của giáo trình
MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # trần mặc định 20MB mỗi tệp
# Trần riêng theo loại (sách/slides nhiều ảnh + zip/notebook code thường nặng hơn đề thi) — khớp đúng
# trần dung lượng thật của MinerU (200MB/file, xem ocr/README.md). Số trang PDF vượt trần MinerU tự
# được ocr/split.py tách trước khi gửi (xem ocr/pipeline.py::ocr_paths); `note` không đi qua OCR toàn
# văn (app/ocr_scheduler.py chỉ sweep exam/book/slides) nên trần của note chỉ là nới chỗ lưu trữ, độc
# lập với cơ chế tách. Loại không liệt kê → MAX_UPLOAD_BYTES.
MAX_UPLOAD_BYTES_BY_TYPE = {"book": 200 * 1024 * 1024, "slides": 200 * 1024 * 1024, "note": 200 * 1024 * 1024}

# Các loại tài liệu (khớp CHECK trong migration 014/018). 'link' không kèm tệp; còn lại bắt buộc có tệp.
ALLOWED_DOC_TYPES = {"exam", "book", "note", "link", "slides", "other"}
FILE_DOC_TYPES = {"exam", "book", "note", "slides", "other"}
# Loại con của 'link' (lưu ở metadata.type): bài tập lớn Drive (cây CÓ báo cáo HỌC THUẬT) vs tài liệu tự
# tổng hợp vs 'other' (link ngoài Drive, không auto-fill). 'web' là giá trị CŨ (đã bỏ crawl web) — giữ để
# render bản ghi cũ, không nhận upload mới.
LINK_TYPES = {"drive_btl", "self_compiled", "other"}


def _link_type(clues, label) -> str:
    """Loại con của link suy TỪ NỘI DUNG: 'drive_btl' CHỈ khi cây có file báo cáo VÀ báo cáo là HỌC THUẬT
    (bài tập lớn/tiểu luận/báo cáo môn học). Báo cáo loại khác (tài chính, nghiệp vụ, IELTS…) → 'self_compiled'.
    Không có LLM (label None) → giữ mặc định theo cấu trúc (có báo cáo = BTL) để không hồi quy khi Gemini lỗi."""
    if not clues.has_report:
        return "self_compiled"
    if label is None or label.is_academic_report:
        return "drive_btl"
    return "self_compiled"
MAX_LINK_AUTHORS = 20      # số tác giả tối đa lưu cho 1 link
MAX_AUTHOR_LEN = 100       # độ dài tối đa mỗi tên tác giả
MAX_MULTI_COURSES = 12     # số môn tối đa khi tài liệu tự tổng hợp gắn nhiều môn
MAX_AUTOFILL_BYTES = 8 * 1024  # trần JSON snapshot auto-fill (~8KB) — chống phình metadata

# Loại Notes/Code nhận MỌI định dạng tệp (.py/.ipynb/.zip/.cpp…) vì ta chỉ LƯU (không thực thi) và phục
# vụ ép tải xuống (xem middleware ở main.py) → không bị stored-XSS. Bỏ qua allowlist đuôi + magic-byte
# cho loại này; đuôi tệp được làm sạch trước khi lưu.
ANY_EXT_DOC_TYPES = {"note"}
# Loại Notes/Code: phần là Ghi chép môn học hay Code thực hành (lưu ở metadata.note_kind từng phần).
NOTE_KINDS = {"lecture_note", "practice_code"}
# Đuôi tệp note đi đường VISION khi auto-fill (Gemini đọc thẳng trang đầu/ảnh). Đuôi khác (code/notebook)
# đi đường TEXT (trích vài dòng/cell đầu); zip/nhị phân thì bỏ auto-fill.
NOTE_VISION_EXTS = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".gif"}
# Đuôi tệp hợp lệ để lưu xuống đĩa: dấu chấm + 1–12 ký tự chữ/số. Lệch → bỏ đuôi (lưu không đuôi).
SAFE_EXT_RE = re.compile(r"^\.[A-Za-z0-9]{1,12}$")


def _max_bytes(doc_type: str) -> int:
    return MAX_UPLOAD_BYTES_BY_TYPE.get(doc_type, MAX_UPLOAD_BYTES)

# Cột đơn (1 lớp) của document_ocr trả về cùng giá trị OCR.
SINGLE_OCR_COLS = ["course_code", "credits", "confidence"]
# Khóa trong object "ocr" của response: các trường hiệu lực + cột đơn.
OCR_KEYS = DUAL_FIELDS + SINGLE_OCR_COLS
# Biểu thức SELECT cho các trường nhiều lớp — admin che user che ocr, xem labeling.hieu_luc_sql.
_DUAL_SELECT = hieu_luc_sql("o")
# Tên cột nhiều lớp (đã alias trong _DUAL_SELECT) để chọn lại ở ngoài CTE gộp trùng.
_DUAL_NAMES = ", ".join(DUAL_FIELDS)


def _sniff_ok(raw: bytes, ext: str = "") -> bool:
    """Kiểm magic-byte: nội dung phải đúng họ tệp cho phép (không chỉ tin vào đuôi file).
    DOCX/PPTX là tệp ZIP (PK) → chỉ chấp nhận chữ ký PK khi đuôi là .docx/.pptx."""
    if ext in (".docx", ".pptx"):
        return raw[:2] == b"PK"                           # DOCX/PPTX = ZIP
    return (
        raw[:3] == b"\xff\xd8\xff"                       # JPEG
        or raw[:8] == b"\x89PNG\r\n\x1a\n"               # PNG
        or (raw[:4] == b"RIFF" and raw[8:12] == b"WEBP")  # WEBP
        or raw[:5] == b"%PDF-"                            # PDF
    )


def _parse_label(raw: Optional[str]) -> Optional[ExamLabel]:
    """Parse JSON nhãn từ client. Lỗi → None (không fail upload)."""
    if not raw:
        return None
    try:
        return ExamLabel.model_validate_json(raw)
    except Exception as exc:
        print(f"[upload] bỏ qua nhãn không hợp lệ: {exc}")
        return None


def _parse_authors(raw: Optional[str]) -> list[str]:
    """Parse mảng tác giả (chuỗi JSON) từ FE cho loại 'link': strip, bỏ rỗng, cắt số lượng + độ dài. Lỗi → []."""
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except Exception:
        return []
    if not isinstance(data, list):
        return []
    out: list[str] = []
    for a in data:
        if isinstance(a, str):
            s = a.strip()[:MAX_AUTHOR_LEN]
            if s:
                out.append(s)
        if len(out) >= MAX_LINK_AUTHORS:
            break
    return out


def _merge_authors(primary: list[str], extra: list[str]) -> list[str]:
    """Nối 2 danh sách tác giả giữ thứ tự (primary trước), khử trùng không phân biệt HOA/thường, cắt MAX_LINK_AUTHORS.
    Dùng để gộp chủ sở hữu Drive (primary) với tác giả LLM đọc từ báo cáo (extra)."""
    out: list[str] = []
    seen: set = set()
    for a in [*(primary or []), *(extra or [])]:
        s = (a or "").strip()
        key = s.casefold()
        if s and key not in seen:
            seen.add(key)
            out.append(s)
        if len(out) >= MAX_LINK_AUTHORS:
            break
    return out


def _parse_code_list(raw: Optional[str]) -> list[str]:
    """Parse mảng mã môn anh em (JSON) cho link tự tổng hợp nhiều môn: strip, khử trùng, cắt số lượng. Lỗi → []."""
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except Exception:
        return []
    if not isinstance(data, list):
        return []
    out: list[str] = []
    for c in data:
        if isinstance(c, str):
            s = c.strip()[:32]
            if s and s not in out:
                out.append(s)
        if len(out) >= MAX_MULTI_COURSES:
            break
    return out


def _parse_autofill(raw: Optional[str]) -> Optional[dict]:
    """Parse snapshot AI auto-fill (chuỗi JSON object) để LƯU KÈM giá trị user sửa — lớp 2 cho link/bộ,
    song song lớp ocr/user của đề thi. Chỉ nhận object; rỗng/lỗi/không phải dict/quá lớn → None (không fail upload)."""
    if not raw or len(raw) > MAX_AUTOFILL_BYTES:
        return None
    try:
        data = json.loads(raw)
    except Exception:
        return None
    return data if isinstance(data, dict) else None


@router.get("/courses/{course_id}/documents")
async def list_documents(
    course_id: str,
    faculty: Optional[str] = Query(None, max_length=64),
    user: Optional[dict] = Depends(get_optional_user),
):
    # Kho tài liệu = (nhóm môn sync_group, document_faculty(môn, khoa đang xem)) — migration 079. Mỗi
    # khoa có học môn có một kho riêng; khoa không học môn (hoặc không truyền) rơi về kho khoa phụ trách.
    # Auto-ẩn theo content_hash (trùng khít từng byte — bằng chứng cứng), NHƯNG chỉ trong cùng
    # (doc_type, group_id): mỗi nhóm hiện 1 bản, ưu tiên bản của người xem (người đăng luôn thấy bản
    # của mình); nếu không thì bản có điểm ròng vote cao hơn (upvotes - downvotes, LOẠI tự vote của
    # chính chủ tài liệu — người đăng tự vote bài mình không được phép tự đẩy bản của mình lên làm đại
    # diện); bằng điểm thì bản đăng sớm nhất. Khử trùng có khoanh vùng để bản trùng nằm ở 2 bộ khác nhau
    # (hoặc 2 loại tài liệu khác nhau) KHÔNG ẩn lẫn nhau — chỉ gộp khi cùng bộ/cùng loại.
    # content_hash NULL → không gộp. Trùng "mềm" (khác lần chụp cùng một đề) KHÔNG có cơ chế phát hiện.
    viewer = uuid.UUID(user["sub"]) if user else None
    pool = get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"""
            WITH ranked AS (
              SELECT
                d.id, d.image_path, d.url, d.doc_type, d.description, d.metadata,
                d.file_name, d.ocr_status, d.approval_status, d.uploaded_at, d.group_id, d.part_order,
                {_DUAL_SELECT},
                o.course_code, o.credits, o.confidence,
                jsonb_agg(jsonb_build_object(
                  'id', d.uploaded_by,
                  -- Đăng dưới bí danh (note): hiện bí danh đã snapshot, KHÔNG hiện tên/ảnh Google.
                  'name', CASE WHEN d.metadata->>'as_alias' = 'true' THEN d.metadata->>'alias_name' ELSE u.display_name END,
                  'avatar', CASE WHEN d.metadata->>'as_alias' = 'true' THEN NULL ELSE u.avatar_url END,
                  'at', d.uploaded_at))
                  OVER (PARTITION BY COALESCE(d.content_hash, d.id::text), d.doc_type, COALESCE(d.group_id::text, '')) AS contributors,
                ($2::uuid IS NOT NULL AND d.uploaded_by = $2::uuid) AS is_mine,
                v.upvotes, v.downvotes, v.my_vote,
                ROW_NUMBER() OVER (
                  PARTITION BY COALESCE(d.content_hash, d.id::text), d.doc_type, COALESCE(d.group_id::text, '')
                  ORDER BY
                    CASE WHEN $2::uuid IS NOT NULL AND d.uploaded_by = $2::uuid THEN 0 ELSE 1 END,
                    v.net_score_no_self DESC,
                    d.uploaded_at ASC,
                    d.id ASC
                ) AS _rn
              FROM documents d
              LEFT JOIN document_ocr o ON o.document_id = d.id
              LEFT JOIN users u ON u.id = d.uploaded_by
              -- LATERAL (không phải CTE aggregate riêng): chỉ quét đúng document_id đang xét, không
              -- gộp toàn bảng document_votes mỗi lần gọi. Luôn trả đúng 1 dòng/document (COUNT trên 0
              -- dòng con vẫn ra 0, không NULL) nên upvotes/downvotes không cần COALESCE. UNIQUE
              -- (document_id, created_by) đảm bảo tối đa 1 dòng khớp created_by=viewer nên MAX(...)
              -- FILTER chỉ là "giá trị đó hoặc NULL", không phải aggregate thật.
              -- net_score_no_self: điểm ròng CHỈ dùng để xếp hạng bản đại diện (_rn ở trên) — loại vote
              -- của chính chủ tài liệu (dv.created_by = d.uploaded_by) để người đăng không tự đẩy bản
              -- của mình lên bằng tự vote. upvotes/downvotes trả về FE vẫn đếm đủ (kể cả tự vote), không
              -- đổi số công khai hiển thị. IS DISTINCT FROM để an toàn khi uploaded_by NULL.
              LEFT JOIN LATERAL (
                SELECT
                  COUNT(*) FILTER (WHERE dv.vote = 'up')   AS upvotes,
                  COUNT(*) FILTER (WHERE dv.vote = 'down') AS downvotes,
                  COUNT(*) FILTER (WHERE dv.vote = 'up'   AND dv.created_by IS DISTINCT FROM d.uploaded_by) -
                  COUNT(*) FILTER (WHERE dv.vote = 'down' AND dv.created_by IS DISTINCT FROM d.uploaded_by)
                    AS net_score_no_self,
                  CASE WHEN $2::uuid IS NOT NULL
                    THEN MAX(dv.vote) FILTER (WHERE dv.created_by = $2::uuid)
                  END AS my_vote
                FROM document_votes dv
                WHERE dv.document_id = d.id
              ) v ON true
              WHERE d.deleted_at IS NULL
                AND d.course_id IN (
                SELECT c2.id FROM courses c2
                WHERE COALESCE(c2.sync_group, c2.id) =
                      (SELECT COALESCE(c.sync_group, c.id) FROM courses c WHERE c.id = $1)
              )
                AND d.faculty_id = document_faculty($1, $3)
            )
            SELECT
              id, image_path, url, doc_type, description, metadata,
              file_name, ocr_status, approval_status, uploaded_at, group_id, part_order,
              {_DUAL_NAMES},
              course_code, credits, confidence, is_mine,
              contributors, upvotes, downvotes, my_vote
            FROM ranked
            WHERE _rn = 1
            ORDER BY uploaded_at DESC
            """,
            course_id, viewer, faculty,
        )

    result = []
    for r in rows:
        ocr = None
        if any(r[k] is not None for k in OCR_KEYS):
            ocr = {k: r[k] for k in OCR_KEYS}
        # asyncpg trả JSONB dạng str → parse về object; None giữ None.
        raw_meta = r["metadata"]
        metadata = json.loads(raw_meta) if isinstance(raw_meta, str) else raw_meta
        # Người đã gửi bản trùng cứng (cùng content_hash). Gom trùng theo id người dùng (KHÔNG
        # theo tên — hai tài khoản trùng tên vẫn là 2 người), giữ bản đăng sớm nhất, sắp theo
        # thời gian tăng dần để thứ tự avatar ổn định.
        raw_contribs = r["contributors"]
        contribs = json.loads(raw_contribs) if isinstance(raw_contribs, str) else (raw_contribs or [])
        seen_contribs: dict[str, dict] = {}
        for c in sorted(contribs, key=lambda x: x.get("at") or ""):
            key = c.get("id") or "__unknown__"
            if key not in seen_contribs:
                seen_contribs[key] = {"id": c.get("id"), "name": c.get("name"), "avatar": c.get("avatar")}
        result.append({
            "id":                   str(r["id"]),
            "doc_type":             r["doc_type"],
            "file_name":            r["file_name"],
            "description":          r["description"],
            "metadata":             metadata,
            "group_id":             str(r["group_id"]) if r["group_id"] else None,
            "part_order":           r["part_order"],
            # File-based → URL phục vụ tệp; loại 'link' không có tệp → image_url=null, dùng `url`.
            "image_url":            ("/files/" + quote(r["image_path"], safe="/")) if r["image_path"] else None,
            "url":                  r["url"],
            "ocr_status":           r["ocr_status"],
            # FE dùng để ẩn nút "ngừng chia sẻ" trên đề thi đã duyệt (CourseModal::DocRow). Chỗ
            # CHẶN THẬT vẫn là DELETE /documents/{id} — đây chỉ để khỏi mời người dùng bấm hụt.
            "approval_status":      r["approval_status"],
            "uploaded_at":          r["uploaded_at"].isoformat(),
            "ocr":                  ocr,
            "is_mine":              bool(r["is_mine"]),
            "contributors":         list(seen_contribs.values()),
            "upvotes":              r["upvotes"],
            "downvotes":            r["downvotes"],
            "my_vote":              r["my_vote"],
        })
    return result


# Bảng tin: tài liệu mới nhất TOÀN hệ thống (mọi Khoa, mọi loại), không lọc approval_status (khớp
# list_documents ở trên — chỉ deleted_at IS NULL mới ẩn; admin từ chối đã tự set deleted_at nên bài bị
# từ chối tự biến mất). Không join document_ocr (giữ nhẹ, feed không cần metadata OCR chi tiết), không
# dedupe content_hash / gộp document_group — mỗi dòng documents là 1 bài đăng độc lập trên feed.
#
# Cursor (keyset) pagination, KHÔNG dùng OFFSET: Bảng tin là feed sống (ai cũng đăng được bất kỳ lúc
# nào), OFFSET đếm theo vị trí nên lệch dòng khi có bài mới chen vào giữa 2 lần load (bài lặp/mất khi
# cuộn) — xem local_059_documents_feed_index.sql. Tie-break bằng `id` (không chỉ uploaded_at) vì đăng
# link nhiều môn cùng lúc (uploadLink multiCourse) chèn nhiều dòng cùng uploaded_at trong 1 request.
_FEED_SQL = """
SELECT
  d.id, d.doc_type, d.file_name, d.description, d.metadata,
  d.group_id, d.part_order, d.image_path, d.url, d.ocr_status,
  d.uploaded_at, d.uploaded_by, d.course_id,
  c.name AS course_name, c.code AS course_code,
  f.id AS faculty_id, f.name AS faculty_name, f.short_name AS faculty_short_name, f.section AS faculty_section,
  CASE WHEN d.metadata->>'as_alias' = 'true' THEN d.metadata->>'alias_name' ELSE u.display_name END AS contributor_name,
  CASE WHEN d.metadata->>'as_alias' = 'true' THEN NULL ELSE u.avatar_url END AS contributor_avatar,
  ($1::uuid IS NOT NULL AND d.uploaded_by = $1::uuid) AS is_mine,
  v.upvotes, v.downvotes, v.my_vote
FROM documents d
JOIN courses c ON c.id = d.course_id
JOIN faculties f ON f.id = d.faculty_id
LEFT JOIN users u ON u.id = d.uploaded_by
LEFT JOIN LATERAL (
  SELECT
    COUNT(*) FILTER (WHERE dv.vote = 'up')   AS upvotes,
    COUNT(*) FILTER (WHERE dv.vote = 'down') AS downvotes,
    CASE WHEN $1::uuid IS NOT NULL
      THEN MAX(dv.vote) FILTER (WHERE dv.created_by = $1::uuid)
    END AS my_vote
  FROM document_votes dv
  WHERE dv.document_id = d.id
) v ON true
WHERE d.deleted_at IS NULL
  AND ($2::timestamptz IS NULL OR (d.uploaded_at, d.id) < ($2::timestamptz, $3::uuid))
ORDER BY d.uploaded_at DESC, d.id DESC
LIMIT $4
"""


def _decode_feed_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        ts_raw, id_raw = cursor.split("|", 1)
        return datetime.fromisoformat(ts_raw), uuid.UUID(id_raw)
    except ValueError:
        raise HTTPException(400, "cursor không hợp lệ.")


_LIKE_META_RE = re.compile(r"([\\%_])")


def _escape_like(raw: str) -> str:
    """Escape ký tự đặc biệt của LIKE/ILIKE (%, _, và dấu \\) trước khi nhét vào pattern '%...%' —
    tránh người dùng gõ '50%' hay 'intro_' bị hiểu nhầm thành wildcard."""
    return _LIKE_META_RE.sub(r"\\\1", raw)


def _decode_search_offset(cursor: str) -> int:
    """Chế độ tìm kiếm dùng OFFSET thuần (không phải keyset) — xem ghi chú ở _FEED_SEARCH_SQL. Chuỗi
    cursor lúc này là số nguyên thuần (vd '12'), khác hẳn định dạng 'ts|uuid' của feed thường —
    list_feed() chỉ gọi hàm này khi có `q`, và FE luôn reset cursor về null mỗi khi `q` đổi (xem
    useFeed) nên không có đường nào lẫn 2 định dạng cursor với nhau."""
    try:
        offset = int(cursor)
        if offset < 0:
            raise ValueError
        return offset
    except ValueError:
        raise HTTPException(400, "cursor không hợp lệ.")


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


# Loại tài liệu đã được chunking.py hỗ trợ (CHUNK_DOC_TYPES) — CỐ Ý không dùng chat.py::CORPUS_DOC_TYPES
# (= ["exam"] — hằng số đó chưa cập nhật theo sau khi book/slides được hỗ trợ 20/08/2026). Chọn rộng
# ngay từ đầu: ngày nào các tài liệu book/slides đang chờ admin ký duyệt OCR được xử lý xong, semantic
# search ở đây tự thấy chúng mà không cần sửa dòng code nào.
VECTOR_DOC_TYPES = ["exam", "book", "slides"]
VECTOR_CANDIDATE_CHUNKS = 60  # núm recall — copy nguyên từ chat.py::CANDIDATE_CHUNKS (đã qua eval)

# Cache embedding câu tìm kiếm trong RAM — "load more" cùng phiên gọi lại list_feed với q y hệt (xem
# useFeed.loadMore), không cache thì mỗi trang cuộn tốn thêm 1 lần gọi Gemini + 1 suất rate-limit cho
# ĐÚNG một câu đã embed rồi ở trang trước. TTL ngắn + cap kích thước vì đây chỉ để đỡ trong 1 phiên
# cuộn, không phải cache dài hạn. Giá trị None (embed hỏng/quá tải) CŨNG được cache — tránh dội lại
# Gemini nhiều lần cho một câu đang hỏng, và giữ hành vi ổn định xuyên suốt 1 phiên cuộn.
_EMBED_CACHE_TTL_S = 300
_EMBED_CACHE_MAX = 500
_EMBED_MISS = object()
_embed_cache: dict[str, tuple[float, Optional[list[float]]]] = {}


def _embed_cache_get(q_raw: str):
    entry = _embed_cache.get(q_raw)
    if not entry:
        return _EMBED_MISS
    expires_at, vec = entry
    if time.monotonic() >= expires_at:
        _embed_cache.pop(q_raw, None)
        return _EMBED_MISS
    return vec


def _embed_cache_put(q_raw: str, vec: Optional[list[float]]) -> None:
    if len(_embed_cache) >= _EMBED_CACHE_MAX:
        _embed_cache.clear()  # cap đơn giản: quá đầy thì xoá sạch, không cần LRU ở quy mô này
    _embed_cache[q_raw] = (time.monotonic() + _EMBED_CACHE_TTL_S, vec)


async def _embed_query_cached(q_raw: str, request: Request) -> Optional[list[float]]:
    """Embed câu tìm kiếm cho search ngữ nghĩa trên Bảng tin — KHÔNG BAO GIỜ ném lỗi. Mọi nhánh hỏng
    (vượt rate-limit công khai, thiếu GEMINI_API_KEY, Gemini quá tải, lỗi mạng) đều degrade êm về None
    — list_feed() hiểu None là "chạy tiếp bằng lexical thôi", search vẫn 200 chứ không lỗi.

    Rate-limit theo IP (không theo user — Bảng tin public, không bắt đăng nhập): 60 lần/giờ, đúng khuôn
    routes/auth.py::_client_ip + ratelimit.enforce() đã dùng cho các endpoint public khác."""
    cached = _embed_cache_get(q_raw)
    if cached is not _EMBED_MISS:
        return cached

    try:
        enforce(f"feedsearch:{_client_ip(request)}", 60, 3600)
    except HTTPException:
        # vượt rate-limit — không báo lỗi ra ngoài, rơi về lexical-only. Tag riêng
        # feed_search.embed_rate_limited (khác feed_search.embed_failed) để phân biệt "bị chặn vì quá
        # 60 lượt/giờ" với "Gemini/mạng thật sự lỗi" khi soát log.
        logger.info("feed_search.embed_rate_limited ip=%s", _client_ip(request))
        return None

    try:
        logger.info("feed_search.embed_dispatch ip=%s len=%d q=%r", _client_ip(request), len(q_raw), q_raw)
        vec = await embed_query(q_raw)
    except Exception as e:
        logger.warning("feed_search.embed_failed: %s", e)
        vec = None

    _embed_cache_put(q_raw, vec)
    return vec


# Sibling của _FEED_SQL — CÙNG SELECT/FROM/JOIN (course/faculty/contributor/vote), khác WHERE (ILIKE
# không dấu trên 6 cột lexical, HOẶC khớp ngữ nghĩa qua CTE vec_best) + thêm cột `rank` (GREATEST cả
# similarity lexical lẫn cosine similarity vector) để ORDER BY theo độ khớp, không phải uploaded_at.
# OFFSET thay vì keyset: kết quả tìm kiếm là một phiên làm việc ngắn, không phải dòng thời gian sống
# như Bảng tin chính (xem ghi chú keyset ở trên _FEED_SQL) — ít khả năng có bài mới chen vào giữa 2 lần
# cuộn CÙNG một câu tìm kiếm, đánh đổi chấp nhận được để đổi lấy pagination đơn giản.
#
# vec_best: gộp document_chunks về TÀI LIỆU (mỗi doc giữ chunk khớp nhất) — idiom học từ
# chat.py::_VEC_SQL. $6 (vec_lit) CÓ THỂ NULL khi embed degrade (xem _embed_query_cached) — CTE tự rỗng
# lúc đó (WHERE $6::vector IS NOT NULL chặn ngay), không cần 2 câu SQL riêng cho 2 trường hợp. Không có
# ngưỡng cosine tuyệt đối nào ở đây (docs/RAG.md gotcha #11: điểm cosine bị đội bởi tiền tố ngữ cảnh
# trong mỗi chunk, không tồn tại ngưỡng cắt đáng tin) — vector chỉ là MỘT tín hiệu xếp hạng cộng thêm
# vào GREATEST(...), không dùng để ẩn/lọc kết quả.
#
# TÁCH 2 CTE (vec_candidates rồi mới vec_best) — bắt buộc, không phải dư thừa: DISTINCT ON (ch.document_id)
# đòi ORDER BY bắt đầu bằng chính cột dedup đó, nên nếu LIMIT $8 nằm CHUNG CTE với DISTINCT ON, nó cắt
# theo thứ tự document_id (UUID) chứ không phải theo dist — top-K sẽ là "K tài liệu UUID nhỏ nhất có
# embedding", cố định bất kể câu tìm là gì (đã kiểm chứng thực tế: 60/60 trùng khớp UUID-order, 0 trùng
# theo dist). Phải dedup xong (vec_candidates, mỗi document_id 1 dòng — chunk gần nhất) rồi mới ORDER BY
# dist ASC LIMIT $8 ở một CTE riêng thì mới đúng ý "núm recall: 60 tài liệu gần nghĩa nhất".
#
# word_similarity($2, col) chứ KHÔNG PHẢI similarity(col, $2) — thứ tự tham số quan trọng, không đối
# xứng. similarity() so trigram trên TOÀN chuỗi cả 2 bên nên câu tìm ngắn (vd "dsa") bị pha loãng nặng
# khi so với chuỗi dài (đã kiểm chứng: similarity() cho 0.13, trong khi word_similarity() cho 1.0 với
# cùng dữ liệu) — word_similarity(query, text) tìm đoạn con khớp nhất TRONG text với toàn bộ query, đúng
# ý so khớp từ khoá ngắn vào tên/mô tả dài. Đảo ngược thứ tự tham số sẽ quay lại hành vi pha loãng cũ.
_FEED_SEARCH_SQL = """
WITH vec_candidates AS (
  SELECT DISTINCT ON (ch.document_id) ch.document_id, ch.embedding <=> $6::vector AS dist
  FROM document_chunks ch
  JOIN documents d0 ON d0.id = ch.document_id AND d0.deleted_at IS NULL
  WHERE $6::vector IS NOT NULL
    AND ch.embedding IS NOT NULL
    AND ch.doc_type = ANY($7::text[])
  ORDER BY ch.document_id, ch.embedding <=> $6::vector ASC
),
vec_best AS (
  SELECT document_id, dist FROM vec_candidates ORDER BY dist ASC LIMIT $8
)
SELECT
  d.id, d.doc_type, d.file_name, d.description, d.metadata,
  d.group_id, d.part_order, d.image_path, d.url, d.ocr_status,
  d.uploaded_at, d.uploaded_by, d.course_id,
  c.name AS course_name, c.code AS course_code,
  f.id AS faculty_id, f.name AS faculty_name, f.short_name AS faculty_short_name, f.section AS faculty_section,
  CASE WHEN d.metadata->>'as_alias' = 'true' THEN d.metadata->>'alias_name' ELSE u.display_name END AS contributor_name,
  CASE WHEN d.metadata->>'as_alias' = 'true' THEN NULL ELSE u.avatar_url END AS contributor_avatar,
  ($1::uuid IS NOT NULL AND d.uploaded_by = $1::uuid) AS is_mine,
  v.upvotes, v.downvotes, v.my_vote,
  GREATEST(
    word_similarity(immutable_unaccent(lower($2)), immutable_unaccent(lower(d.file_name))),
    word_similarity(immutable_unaccent(lower($2)), immutable_unaccent(lower(d.description))),
    word_similarity(immutable_unaccent(lower($2)), immutable_unaccent(lower(c.name))),
    word_similarity(immutable_unaccent(lower($2)), immutable_unaccent(lower(c.code))),
    word_similarity(immutable_unaccent(lower($2)), immutable_unaccent(lower(f.name))),
    word_similarity(immutable_unaccent(lower($2)), immutable_unaccent(lower(f.short_name))),
    COALESCE(1 - vb.dist, 0)
  ) AS rank
FROM documents d
JOIN courses c ON c.id = d.course_id
JOIN faculties f ON f.id = d.faculty_id
LEFT JOIN users u ON u.id = d.uploaded_by
LEFT JOIN vec_best vb ON vb.document_id = d.id
LEFT JOIN LATERAL (
  SELECT
    COUNT(*) FILTER (WHERE dv.vote = 'up')   AS upvotes,
    COUNT(*) FILTER (WHERE dv.vote = 'down') AS downvotes,
    CASE WHEN $1::uuid IS NOT NULL
      THEN MAX(dv.vote) FILTER (WHERE dv.created_by = $1::uuid)
    END AS my_vote
  FROM document_votes dv
  WHERE dv.document_id = d.id
) v ON true
WHERE d.deleted_at IS NULL
  AND (
       immutable_unaccent(lower(d.file_name))   ILIKE immutable_unaccent(lower($3))
    OR immutable_unaccent(lower(d.description)) ILIKE immutable_unaccent(lower($3))
    OR immutable_unaccent(lower(c.name))        ILIKE immutable_unaccent(lower($3))
    OR immutable_unaccent(lower(c.code))        ILIKE immutable_unaccent(lower($3))
    OR immutable_unaccent(lower(f.name))        ILIKE immutable_unaccent(lower($3))
    OR immutable_unaccent(lower(f.short_name))  ILIKE immutable_unaccent(lower($3))
    OR vb.document_id IS NOT NULL
  )
ORDER BY rank DESC, d.uploaded_at DESC, d.id DESC
LIMIT $4 OFFSET $5
"""

# Cùng WHERE với _FEED_SEARCH_SQL (không JOIN vote/user vì chỉ đếm) — dùng cho `total` ở lần tìm đầu.
# Cùng lý do tách vec_candidates/vec_best như _FEED_SEARCH_SQL (DISTINCT ON + LIMIT chung 1 CTE cắt sai
# theo UUID thay vì theo dist).
_FEED_SEARCH_COUNT_SQL = """
WITH vec_candidates AS (
  SELECT DISTINCT ON (ch.document_id) ch.document_id, ch.embedding <=> $2::vector AS dist
  FROM document_chunks ch
  JOIN documents d0 ON d0.id = ch.document_id AND d0.deleted_at IS NULL
  WHERE $2::vector IS NOT NULL
    AND ch.embedding IS NOT NULL
    AND ch.doc_type = ANY($3::text[])
  ORDER BY ch.document_id, ch.embedding <=> $2::vector ASC
),
vec_best AS (
  SELECT document_id, dist FROM vec_candidates ORDER BY dist ASC LIMIT $4
)
SELECT COUNT(*)
FROM documents d
JOIN courses c ON c.id = d.course_id
JOIN faculties f ON f.id = d.faculty_id
LEFT JOIN vec_best vb ON vb.document_id = d.id
WHERE d.deleted_at IS NULL
  AND (
       immutable_unaccent(lower(d.file_name))   ILIKE immutable_unaccent(lower($1))
    OR immutable_unaccent(lower(d.description)) ILIKE immutable_unaccent(lower($1))
    OR immutable_unaccent(lower(c.name))        ILIKE immutable_unaccent(lower($1))
    OR immutable_unaccent(lower(c.code))        ILIKE immutable_unaccent(lower($1))
    OR immutable_unaccent(lower(f.name))        ILIKE immutable_unaccent(lower($1))
    OR immutable_unaccent(lower(f.short_name))  ILIKE immutable_unaccent(lower($1))
    OR vb.document_id IS NOT NULL
  )
"""


def _feed_row_to_dict(r) -> dict:
    """Ánh xạ 1 dòng kết quả (từ _FEED_SQL hoặc _FEED_SEARCH_SQL — cùng hình dạng cột) sang dict JSON
    trả về cho FE. Tách riêng vì list_feed() giờ có 2 nhánh (feed thường / tìm kiếm) dùng chung."""
    raw_meta = r["metadata"]
    metadata = json.loads(raw_meta) if isinstance(raw_meta, str) else raw_meta
    return {
        "id":           str(r["id"]),
        "doc_type":     r["doc_type"],
        "file_name":    r["file_name"],
        "description":  r["description"],
        "metadata":     metadata,
        "group_id":     str(r["group_id"]) if r["group_id"] else None,
        "part_order":   r["part_order"],
        "image_url":    ("/files/" + quote(r["image_path"], safe="/")) if r["image_path"] else None,
        "url":          r["url"],
        "ocr_status":   r["ocr_status"],
        "uploaded_at":  r["uploaded_at"].isoformat(),
        "is_mine":      bool(r["is_mine"]),
        # Feed không dedupe theo content_hash → luôn đúng 1 người đăng/bài. Vẫn trả mảng (không phải
        # object đơn) để FE dùng lại nguyên ContributorStack/ContributorAvatar của CourseModal.
        "contributors": [{
            "id": str(r["uploaded_by"]) if r["uploaded_by"] else None,
            "name": r["contributor_name"],
            "avatar": r["contributor_avatar"],
        }],
        "upvotes":      r["upvotes"],
        "downvotes":    r["downvotes"],
        "my_vote":      r["my_vote"],
        "course":       {"id": r["course_id"], "name": r["course_name"], "code": r["course_code"]},
        "faculty":      {"id": r["faculty_id"], "name": r["faculty_name"], "short_name": r["faculty_short_name"],
                         "section": r["faculty_section"]},
    }


@router.get("/documents/feed")
async def list_feed(
    request: Request,
    cursor: Optional[str] = Query(None),
    limit: int = Query(12, ge=1, le=48),
    # `q`: tìm theo tên tài liệu/mô tả/môn/khoa (không dấu, chịu lỗi gõ — pg_trgm + unaccent, xem
    # migration 060) VÀ theo nội dung ngữ nghĩa của các tài liệu đã chunk+embed (xem VECTOR_DOC_TYPES/
    # _embed_query_cached). Có mặt q -> `cursor` đổi hình dạng thành OFFSET số nguyên thay vì 'ts|uuid'
    # (xem _decode_search_offset) — 2 định dạng không bao giờ lẫn nhau vì FE luôn reset cursor khi q đổi.
    q: Optional[str] = Query(None, max_length=200),
    user: Optional[dict] = Depends(get_optional_user),
):
    viewer = uuid.UUID(user["sub"]) if user else None
    q_raw = (q or "").strip()
    search_mode = len(q_raw) >= 2  # 0-1 ký tự: coi như không tìm, trả về feed thường
    pool = get_pool()

    if search_mode:
        # Giai đoạn MẠNG (embed câu tìm) TRƯỚC, KHÔNG giữ connection pool — đúng lý do chat.py::retrieve()
        # đã ghi: giữ connection xuyên qua 1 lệnh gọi Gemini làm nghẽn pool khi nhiều người tìm cùng lúc.
        # Bảng tin PUBLIC (không đăng nhập) nên khả năng đụng độ cao hơn hẳn /chat.
        vec = await _embed_query_cached(q_raw, request)
        vec_lit = vec_literal(vec) if vec is not None else None
        offset = _decode_search_offset(cursor) if cursor else 0
        pattern = f"%{_escape_like(q_raw)}%"
        async with pool.acquire() as conn:
            # Lấy dư 1 dòng để biết còn kết quả tiếp theo hay không, giống nhánh feed thường bên dưới.
            rows = await conn.fetch(
                _FEED_SEARCH_SQL, viewer, q_raw, pattern, limit + 1, offset,
                vec_lit, VECTOR_DOC_TYPES, VECTOR_CANDIDATE_CHUNKS,
            )
            has_more = len(rows) > limit
            if has_more:
                rows = rows[:limit]
            # total CHỈ tính ở lần tìm đầu (không có cursor) — cùng pattern "sticky" như feed thường.
            total = None
            if cursor is None:
                total = await conn.fetchval(
                    _FEED_SEARCH_COUNT_SQL, pattern, vec_lit, VECTOR_DOC_TYPES, VECTOR_CANDIDATE_CHUNKS,
                )
            next_cursor = str(offset + limit) if has_more else None
    else:
        async with pool.acquire() as conn:
            cursor_ts, cursor_id = _decode_feed_cursor(cursor) if cursor else (None, None)
            # Lấy dư 1 dòng để biết còn bài tiếp theo hay không mà không cần COUNT riêng mỗi lần cuộn.
            rows = await conn.fetch(_FEED_SQL, viewer, cursor_ts, cursor_id, limit + 1)
            has_more = len(rows) > limit
            if has_more:
                rows = rows[:limit]
            # total CHỈ tính ở lần load đầu (không có cursor) — kho nhỏ nên 1 lần quét/phiên là rẻ; các
            # lần cuộn tiếp theo không tính lại, FE tự giữ giá trị đầu.
            total = None
            if cursor is None:
                total = await conn.fetchval("SELECT COUNT(*) FROM documents WHERE deleted_at IS NULL")
            next_cursor = f'{rows[-1]["uploaded_at"].isoformat()}|{rows[-1]["id"]}' if has_more and rows else None

    documents = [_feed_row_to_dict(r) for r in rows]
    return {"documents": documents, "next_cursor": next_cursor, "has_more": has_more, "total": total}


# Cùng SELECT/FROM/JOIN với _FEED_SQL (course/faculty/contributor/vote) — chỉ khác WHERE (1 id cụ thể
# thay vì cursor + LIMIT). Trùng lặp có chủ đích, giống tiền lệ list_documents vs _FEED_SQL đã tách
# riêng vì mục đích/điều kiện lọc khác nhau.
_DOCUMENT_DETAIL_SQL = """
SELECT
  d.id, d.doc_type, d.file_name, d.description, d.metadata,
  d.group_id, d.part_order, d.image_path, d.url, d.ocr_status,
  d.uploaded_at, d.uploaded_by, d.course_id,
  c.name AS course_name, c.code AS course_code,
  f.id AS faculty_id, f.name AS faculty_name, f.short_name AS faculty_short_name, f.section AS faculty_section,
  CASE WHEN d.metadata->>'as_alias' = 'true' THEN d.metadata->>'alias_name' ELSE u.display_name END AS contributor_name,
  CASE WHEN d.metadata->>'as_alias' = 'true' THEN NULL ELSE u.avatar_url END AS contributor_avatar,
  ($1::uuid IS NOT NULL AND d.uploaded_by = $1::uuid) AS is_mine,
  v.upvotes, v.downvotes, v.my_vote
FROM documents d
JOIN courses c ON c.id = d.course_id
JOIN faculties f ON f.id = d.faculty_id
LEFT JOIN users u ON u.id = d.uploaded_by
LEFT JOIN LATERAL (
  SELECT
    COUNT(*) FILTER (WHERE dv.vote = 'up')   AS upvotes,
    COUNT(*) FILTER (WHERE dv.vote = 'down') AS downvotes,
    CASE WHEN $1::uuid IS NOT NULL
      THEN MAX(dv.vote) FILTER (WHERE dv.created_by = $1::uuid)
    END AS my_vote
  FROM document_votes dv
  WHERE dv.document_id = d.id
) v ON true
WHERE d.deleted_at IS NULL AND d.id = $2
"""


@router.get("/documents/{document_id}")
async def get_document_detail(document_id: uuid.UUID, user: Optional[dict] = Depends(get_optional_user)):
    """Chi tiết 1 tài liệu — dùng cho trang xem /documents/{id} (bấm từ Bảng tin hoặc kho môn học).
    Public, không cần đăng nhập, giống list_feed. Trả về ĐÚNG hình dạng 1 phần tử feed (kèm course/
    faculty) để FE tái dùng thẳng type RawFeedDocument, không cần định nghĩa type riêng.

    ĐẶT SAU list_feed, TRƯỚC get_document_thumbnail: route tham số {document_id} phải đăng ký sau route
    literal /documents/feed, nếu không sẽ nuốt luôn request đó (khớp document_id="feed").
    """
    viewer = uuid.UUID(user["sub"]) if user else None
    pool = get_pool()
    async with pool.acquire() as conn:
        r = await conn.fetchrow(_DOCUMENT_DETAIL_SQL, viewer, document_id)
    if not r:
        raise HTTPException(404, "Không tìm thấy tài liệu")

    raw_meta = r["metadata"]
    metadata = json.loads(raw_meta) if isinstance(raw_meta, str) else raw_meta
    document = {
        "id":           str(r["id"]),
        "doc_type":     r["doc_type"],
        "file_name":    r["file_name"],
        "description":  r["description"],
        "metadata":     metadata,
        "group_id":     str(r["group_id"]) if r["group_id"] else None,
        "part_order":   r["part_order"],
        "image_url":    ("/files/" + quote(r["image_path"], safe="/")) if r["image_path"] else None,
        "url":          r["url"],
        "ocr_status":   r["ocr_status"],
        "uploaded_at":  r["uploaded_at"].isoformat(),
        "is_mine":      bool(r["is_mine"]),
        "contributors": [{
            "id": str(r["uploaded_by"]) if r["uploaded_by"] else None,
            "name": r["contributor_name"],
            "avatar": r["contributor_avatar"],
        }],
        "upvotes":      r["upvotes"],
        "downvotes":    r["downvotes"],
        "my_vote":      r["my_vote"],
        "course":       {"id": r["course_id"], "name": r["course_name"], "code": r["course_code"]},
        "faculty":      {"id": r["faculty_id"], "name": r["faculty_name"], "short_name": r["faculty_short_name"],
                         "section": r["faculty_section"]},
    }
    return {"document": document}


async def _uploaded_pdf_source(document_id: uuid.UUID):
    """
    (khoá cache, nap_bytes) cho file PDF gốc người dùng đã upload (image_path) — chung cho ảnh xem
    trước trên Bảng tin và ảnh từng trang ở /documents/{id}. KHÁC /api/ocr/{id}/page/{n}: endpoint đó
    đọc *_origin.pdf trong ZIP MinerU (chỉ có sau khi OCR chạy xong, chỉ admin gọi được); ở đây đọc
    thẳng file vừa tải lên nên có ngay cả khi chưa OCR, và public như /files/.

    404 (thay vì 500) khi tài liệu không tồn tại/đã xoá, không phải PDF, hay file mất trên đĩa — để FE
    rơi về icon mặc định / nút mở file thay vì vỡ giao diện.
    """
    pool = get_pool()
    async with pool.acquire() as conn:
        image_path = await conn.fetchval(
            "SELECT image_path FROM documents WHERE id = $1 AND deleted_at IS NULL",
            document_id,
        )
    if not image_path or not image_path.lower().endswith(".pdf"):
        raise HTTPException(status_code=404, detail="Không có ảnh xem trước cho tài liệu này")

    path = UPLOADS_DIR / image_path
    try:
        st = path.stat()
    except OSError:
        raise HTTPException(status_code=404, detail="File không tồn tại trên đĩa")

    # Khoá cache mang dấu đổi file (mtime/size) như /api/ocr/{id}/page/{n} — tiền tố "upload" để
    # không đụng namespace cache của endpoint đó dù cùng document_id (hai nguồn byte khác nhau).
    # Ba endpoint dưới dùng CHUNG khoá này nên chung một mục cache: mở trang xem không nạp lại file.
    key = ("upload", str(document_id), st.st_mtime_ns, st.st_size)

    def nap_bytes() -> bytes:
        return path.read_bytes()

    return key, nap_bytes


@router.get("/documents/{document_id}/thumbnail")
async def get_document_thumbnail(document_id: uuid.UUID, w: int = Query(900, ge=400, le=1600)):
    """
    Ảnh trang đầu (JPEG) dựng từ file PDF gốc — dùng cho ảnh xem trước lớn trên Bảng tin.
    Mọi lý do không dựng được ảnh (kể cả PDF hỏng/mã hoá) đều ra 404, xem _uploaded_pdf_source.
    """
    key, nap_bytes = await _uploaded_pdf_source(document_id)
    try:
        data = await asyncio.to_thread(pdf_render.render_page_jpeg, key, nap_bytes, 0, w)
    except pdf_render.PageOutOfRange:
        raise HTTPException(status_code=404, detail="PDF không có trang nào")
    except Exception:
        logger.warning("Không dựng được ảnh xem trước cho tài liệu %s", document_id, exc_info=True)
        raise HTTPException(status_code=404, detail="Không dựng được ảnh xem trước")
    return Response(content=data, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=3600"})


@router.get("/documents/{document_id}/pages")
async def get_document_pages(document_id: uuid.UUID, response: Response):
    """
    Kích thước (point) từng trang của file PDF gốc — trang /documents/{id} trên máy cảm ứng vẽ PDF
    bằng ảnh từng trang (iframe PDF trên Safari iOS chỉ hiện trang 1, Android Chrome không có trình
    xem nhúng), và cần tỉ lệ trang để giữ chỗ trước khi ảnh lười tải về.

    PDF không có trang hoặc hỏng/mã hoá → 404, FE hiện nút mở file gốc.
    """
    key, nap_bytes = await _uploaded_pdf_source(document_id)
    try:
        sizes = await asyncio.to_thread(pdf_render.page_sizes, key, nap_bytes)
    except Exception:
        logger.warning("Không đọc được danh sách trang của tài liệu %s", document_id, exc_info=True)
        raise HTTPException(status_code=404, detail="Không đọc được PDF")
    if not sizes:
        raise HTTPException(status_code=404, detail="PDF không có trang nào")
    response.headers["Cache-Control"] = "public, max-age=3600"
    return {"pages": [{"width": w, "height": h} for w, h in sizes]}


@router.get("/documents/{document_id}/pages/{page_idx}")
async def get_document_page_image(
    document_id: uuid.UUID,
    page_idx: int,
    w: int = Query(1200, ge=400, le=1600),
):
    """Ảnh JPEG trang `page_idx` (đếm từ 0, như /api/ocr/{id}/page/{n}) của file PDF gốc. Xem get_document_pages."""
    key, nap_bytes = await _uploaded_pdf_source(document_id)
    try:
        data = await asyncio.to_thread(pdf_render.render_page_jpeg, key, nap_bytes, page_idx, w)
    except pdf_render.PageOutOfRange as e:
        raise HTTPException(status_code=404, detail=f"page_idx ngoài phạm vi (0..{e.so_trang - 1})")
    except Exception:
        logger.warning("Không dựng được ảnh trang %s của tài liệu %s", page_idx, document_id, exc_info=True)
        raise HTTPException(status_code=404, detail="Không dựng được ảnh trang")
    return Response(content=data, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=3600"})


# Không tự gỡ được khi (a) là ĐỀ THI ĐÃ DUYỆT (Đợt 8), HOẶC (b) tài liệu BẤT KỲ LOẠI NÀO đang mang
# thưởng còn hiệu lực > 0, dù ở trạng thái nào.
#   · Vế (b) sinh ra ở Đợt 14 cho đề thi: chấp nhận kháng nghị đưa một đề ĐÃ DUYỆT về 'pending' mà giữ
#     nguyên các dòng sổ còn hiệu lực — thiếu nó thì chính cửa kháng nghị mở lại vòng "được thưởng →
#     tự gỡ". Đợt 19 mở nó cho mọi loại, vì từ đợt này giáo trình/slides/notes/link cũng có thưởng.
#   · Vế (a) giữ nguyên riêng đề thi: giáo trình đã duyệt mà được 0 token thì vẫn rút được như trước.
# Dòng sổ 0 token hoặc đã thu hồi không khoá gì: người đăng không giữ đồng nào của tài liệu đó.
# Cùng MỘT vị từ cho câu UPDATE và cho nhánh dò 409 — hai bản viết tay sẽ có ngày lệch nhau.
#
# 🚨 NGOẶC NGOÀI CÙNG LÀ BẮT BUỘC. Nhánh dò 409 ghép hằng này bằng `AND {…}` không bọc ngoặc; thiếu cặp
# ngoặc ngoài thì vế OR thoát khỏi vị từ `uploaded_by = $2` và người lạ nhận 409 thay vì 404 — tức
# endpoint lộ ra rằng tài liệu có thật và đang mang thưởng.
_SELF_REMOVAL_LOCK_SQL = (
    "((doc_type = 'exam' AND approval_status = 'approved') OR EXISTS ("
    "SELECT 1 FROM contribution_reward_grants g "
    "WHERE g.document_id = documents.id AND g.revoked_at IS NULL AND g.granted_tokens > 0))"
)


@router.delete("/documents/{document_id}")
async def delete_document(document_id: str, user: dict = Depends(get_current_user)):
    """Soft-delete: chủ sở hữu 'ngừng chia sẻ'. Đặt deleted_at=now() → ẩn khỏi mọi trang & bộ đếm,
    nhưng GIỮ bản ghi để phân tích. Không phải chủ / không tồn tại / đã gỡ → 404 (không lộ tồn tại).

    🚨 ĐỀ THI ĐÃ DUYỆT thì KHÔNG gỡ được (409). Còn gỡ được là còn vòng "đăng → được thưởng → tự gỡ →
    đăng lại": bản đăng lại có thể không bị gắn trùng (Jaccard chỉ nhận một phần bản đã gỡ làm ứng viên)
    và được cấp thưởng lần nữa cho cùng một đề.

    🚨 Tài liệu MỌI LOẠI đang mang thưởng còn hiệu lực > 0 cũng không gỡ được (Đợt 14 cho đề thi chờ
    duyệt, Đợt 19 mở cho mọi loại vì giáo trình/slides/notes/link từ đó cũng có thưởng). Loại khác đề thi
    mà đã duyệt với 0 token thì vẫn rút bài được — xem `_SELF_REMOVAL_LOCK_SQL`.

    Hệ quả đã biết, CHẤP NHẬN (chốt 28/08/2026): đề đã duyệt không còn đường gỡ nào qua giao diện —
    nút Từ chối của admin chỉ chạy trên 'pending' — nên ca khẩn (lộ thông tin cá nhân, bản quyền)
    phải xử lý bằng SQL."""
    enforce(f"delete:{user['sub']}", 60, 60)  # chống spam gỡ
    try:
        doc_uuid = uuid.UUID(document_id)
    except ValueError:
        raise HTTPException(404, "Không tìm thấy tài liệu")
    pool = get_pool()
    async with pool.acquire() as conn:
        # Điều kiện nằm TRONG câu UPDATE (không phải đọc-rồi-ghi) để ca đua "admin bấm duyệt đúng lúc
        # chủ bấm gỡ" hỏng về phía an toàn: UPDATE không khớp → không gỡ được.
        result = await conn.execute(
            "UPDATE documents SET deleted_at = now() "
            "WHERE id = $1 AND uploaded_by = $2 AND deleted_at IS NULL "
            f"AND NOT ({_SELF_REMOVAL_LOCK_SQL})",
            doc_uuid, uuid.UUID(user["sub"]),
        )
        if result == "UPDATE 0":
            # Phân biệt "không phải chủ / không có / đã gỡ" (404, không lộ gì) với "đúng chủ nhưng tài
            # liệu đang bị khoá" (409). Chỉ chạy trên nhánh trượt ⇒ đường thành công vẫn đúng 1 câu lệnh.
            locked = await conn.fetchval(
                "SELECT true FROM documents "
                "WHERE id = $1 AND uploaded_by = $2 AND deleted_at IS NULL "
                f"AND {_SELF_REMOVAL_LOCK_SQL}",
                doc_uuid, uuid.UUID(user["sub"]),
            )
            if locked:
                raise HTTPException(
                    409,
                    "Tài liệu đang mang thưởng hoặc là đề thi đã duyệt nên không thể tự gỡ. "
                    "Liên hệ quản trị viên.",
                )
            raise HTTPException(404, "Không tìm thấy tài liệu")
    return {"ok": True}


class VoteBody(BaseModel):
    vote: str  # 'up' | 'down'


_VOTE_UPSERT_SQL = """
INSERT INTO document_votes (id, document_id, vote, created_by)
VALUES ($1, $2, $3, $4)
ON CONFLICT (document_id, created_by) DO UPDATE SET
  vote       = EXCLUDED.vote,
  created_at = now()
"""


@router.post("/documents/{document_id}/vote")
async def vote_document(document_id: str, body: VoteBody, user: dict = Depends(get_current_user)):
    """Bình chọn 👍/👎 một tài liệu, kể cả tài liệu của chính mình. Bấm lại ĐÚNG chiều đang chọn → gỡ
    phiếu (về trung lập); bấm chiều còn lại → đổi chiều (upsert). Tự vote vẫn tính vào upvotes/downvotes
    công khai, nhưng bị loại khỏi điểm xếp bản đại diện khi trùng content_hash (xem list_documents ở
    trên, net_score_no_self) — không cho tự đẩy bản của mình lên bằng tự vote.
    """
    if body.vote not in ("up", "down"):
        raise HTTPException(400, "vote không hợp lệ.")
    try:
        doc_uuid = uuid.UUID(document_id)
    except ValueError:
        raise HTTPException(404, "Không tìm thấy tài liệu")

    enforce(f"vote:{user['sub']}", 120, 60)  # duyệt nhanh nhiều thẻ vẫn được, chặn kịch bản spam

    voter = uuid.UUID(user["sub"])
    pool = get_pool()
    async with pool.acquire() as conn:
        async with conn.transaction():
            doc = await conn.fetchrow(
                "SELECT uploaded_by FROM documents WHERE id = $1 AND deleted_at IS NULL",
                doc_uuid,
            )
            if not doc:
                raise HTTPException(404, "Không tìm thấy tài liệu")

            # FOR UPDATE: khoá hàng phiếu của (document, người này) — cùng khuôn với part_order
            # allocation (create_document bên dưới): khoá rồi mới đọc-quyết định, tránh đua với chính
            # request thứ hai của cùng người (double-click/2 tab).
            existing = await conn.fetchrow(
                "SELECT vote FROM document_votes WHERE document_id = $1 AND created_by = $2 FOR UPDATE",
                doc_uuid, voter,
            )
            if existing and existing["vote"] == body.vote:
                await conn.execute(
                    "DELETE FROM document_votes WHERE document_id = $1 AND created_by = $2",
                    doc_uuid, voter,
                )
                my_vote = None
            else:
                await conn.execute(_VOTE_UPSERT_SQL, uuid.uuid4(), doc_uuid, body.vote, voter)
                my_vote = body.vote

            counts = await conn.fetchrow(
                "SELECT COUNT(*) FILTER (WHERE vote = 'up')   AS upvotes, "
                "       COUNT(*) FILTER (WHERE vote = 'down') AS downvotes "
                "FROM document_votes WHERE document_id = $1",
                doc_uuid,
            )
    return {
        "upvotes": counts["upvotes"],
        "downvotes": counts["downvotes"],
        "my_vote": my_vote,
    }


GROUP_DOC_TYPES = {"book", "slides", "note"}  # loại bộ nhiều phần (giáo trình + slides + Notes/Code)

# Môn người dùng được đăng vào: tồn tại VÀ không thuộc khoa ẩn (section 'an', migration 089 — môn
# "Ngoài danh mục" chỉ script nạp/admin đặt đề vào). Báo cùng lỗi "không tồn tại" như môn sai mã.
_POSTABLE_COURSE_SQL = (
    "SELECT 1 FROM courses c JOIN faculties f ON f.id = c.faculty_id "
    "WHERE c.id = $1 AND f.section <> 'an'"
)


class CreateGroupBody(BaseModel):
    course_id: str
    title: str
    author: Optional[str] = None
    source_kind: Optional[str] = "self_authored"  # nguồn của bộ: published | self_authored
    doc_type: str = "book"
    as_alias: bool = False  # bộ Notes/Code: tác giả = bí danh của người tạo (suy ở backend) thay vì tên thật
    autofill: Optional[dict] = None  # snapshot AI auto-fill CẤP BỘ (title/author/source_kind/subject/course) → cột autofill
    faculty_id: Optional[str] = None  # kho khoa của bộ; trigger 079 chuẩn hoá (khoa không học môn ⇒ theo người tạo)


@router.post("/document-groups")
async def create_document_group(
    body: CreateGroupBody,
    user: dict = Depends(get_current_user),
):
    """Tạo một 'bộ' (giáo trình/slides nhiều phần). Tác giả + tên bộ + nguồn sống ở đây — phần con chỉ giữ topic."""
    if body.doc_type not in GROUP_DOC_TYPES:
        raise HTTPException(400, f"Loại bộ không hợp lệ: {body.doc_type}")
    title = (body.title or "").strip()
    if not title:
        raise HTTPException(400, "Tên bộ không được để trống.")
    author = (body.author or "").strip() or None
    source_kind = (body.source_kind or "").strip() or None
    if source_kind is not None and source_kind not in SOURCE_KINDS:
        raise HTTPException(400, "Nguồn tài liệu không hợp lệ.")
    group_id = uuid.uuid4()
    pool = get_pool()
    async with pool.acquire() as conn:
        if not await conn.fetchval(_POSTABLE_COURSE_SQL, body.course_id):
            raise HTTPException(400, "Môn học không tồn tại.")
        # Notes/Code: tác giả = chính người tạo. Suy từ danh tính ở backend (chống giả mạo) — bí danh nếu
        # chọn & có trong hồ sơ, ngược lại tên thật; bỏ qua chuỗi author do FE gửi.
        if body.doc_type == "note":
            author = None
            if body.as_alias:
                alias = await conn.fetchval("SELECT alias FROM users WHERE id = $1", uuid.UUID(user["sub"]))
                author = (alias or "").strip() or None
            if not author:
                author = (user.get("name") or "").strip() or None
        # Lớp 2: snapshot AI auto-fill cấp bộ (lưu cạnh giá trị user sửa cho feedback). Notes/Code không
        # auto-fill cấp bộ (tác giả suy từ danh tính) → bỏ qua.
        af = None if body.doc_type == "note" else body.autofill
        af_json = json.dumps(af, ensure_ascii=False) if af else None
        # Đọc lại faculty_id sau INSERT: trigger 079 có thể đã thay khoa gửi lên.
        faculty_id = await conn.fetchval(
            """
            INSERT INTO document_groups
              (id, course_id, doc_type, title, author, source_kind, created_by, autofill, faculty_id)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8::jsonb, $9)
            RETURNING faculty_id
            """,
            group_id, body.course_id, body.doc_type, title, author, source_kind, uuid.UUID(user["sub"]), af_json,
            body.faculty_id,
        )
    return {
        "id": str(group_id),
        "course_id": body.course_id,
        "doc_type": body.doc_type,
        "title": title,
        "author": author,
        "source_kind": source_kind,
        "created_by_name": user.get("name"),
        "faculty_id": faculty_id,
        "part_count": 0,
    }


# ── Feedback chất lượng auto-fill ───────────────────────────────────────────────
# Người dùng đánh giá lần auto-fill vừa rồi (like/dislike); dislike kèm checklist lý do + nhận xét tự do.
# Lưu TỰ CHỨA: backend đọc predicted/edited/filename từ chính bản ghi tài liệu (nguồn chân lý là "lớp 2")
# rồi snapshot vào autofill_feedback — vẫn còn giá trị kể cả khi tài liệu sau này bị sửa/xóa.
MAX_FEEDBACK_REASONS = 30        # trần số mục checklist
MAX_FEEDBACK_REASON_LEN = 200    # trần độ dài mỗi mục
MAX_FEEDBACK_COMMENT_LEN = 2000  # trần độ dài nhận xét tự do


class FeedbackBody(BaseModel):
    ref_kind: str                  # 'document' | 'group'
    ref_id: str                    # id documents / document_groups
    sentiment: str                 # 'like' | 'dislike'
    reasons: list[str] = []        # checklist điểm chưa tốt (chỉ dislike)
    comment: Optional[str] = None  # nhận xét tự do


@router.post("/autofill-feedback")
async def submit_autofill_feedback(
    body: FeedbackBody,
    user: dict = Depends(get_current_user),
):
    """Ghi 1 phản hồi về chất lượng auto-fill. Backend tự đọc metadata AI dự đoán vs user sửa (lớp 2) để
    snapshot vào bảng autofill_feedback — tự chứa, không phụ thuộc tài liệu còn sống hay không."""
    if body.ref_kind not in ("document", "group"):
        raise HTTPException(400, "ref_kind không hợp lệ.")
    if body.sentiment not in ("like", "dislike"):
        raise HTTPException(400, "sentiment không hợp lệ.")
    try:
        ref_uuid = uuid.UUID(body.ref_id)
    except (ValueError, AttributeError, TypeError):
        raise HTTPException(400, "ref_id không hợp lệ.")
    # Cắt giới hạn chống phình: bỏ mục rỗng, cắt độ dài từng mục + tổng số mục + nhận xét tự do.
    reasons = [r.strip()[:MAX_FEEDBACK_REASON_LEN] for r in (body.reasons or []) if r and r.strip()][:MAX_FEEDBACK_REASONS]
    comment = (body.comment or "").strip()[:MAX_FEEDBACK_COMMENT_LEN] or None

    pool = get_pool()
    async with pool.acquire() as conn:
        doc_type: Optional[str] = None
        course_id: Optional[str] = None
        stored_filename: Optional[str] = None
        predicted: Optional[dict] = None
        edited: Optional[dict] = None

        if body.ref_kind == "group":
            g = await conn.fetchrow(
                "SELECT doc_type, course_id, title, author, source_kind, autofill FROM document_groups WHERE id = $1",
                ref_uuid,
            )
            if not g:
                raise HTTPException(404, "Không tìm thấy bộ tài liệu.")
            doc_type = g["doc_type"]
            course_id = g["course_id"]
            raw_af = g["autofill"]
            predicted = json.loads(raw_af) if isinstance(raw_af, str) else raw_af
            edited = {
                "title": g["title"],
                "author": g["author"],
                "source_kind": g["source_kind"],
                "course": g["course_id"],
            }
        else:  # document
            d = await conn.fetchrow(
                "SELECT doc_type, course_id, file_name, metadata FROM documents WHERE id = $1",
                ref_uuid,
            )
            if not d:
                raise HTTPException(404, "Không tìm thấy tài liệu.")
            doc_type = d["doc_type"]
            course_id = d["course_id"]
            stored_filename = d["file_name"]
            if doc_type == "exam":
                # Đề thi: predicted/edited từ bảng 2 lớp document_ocr ({f}_ocr thô vs COALESCE(user, ocr)).
                cols = ", ".join(f"{f}_ocr, {f}_user" for f in DUAL_FIELDS)
                o = await conn.fetchrow(
                    f"SELECT {cols} FROM document_ocr WHERE document_id = $1", ref_uuid,
                )
                if o:
                    predicted = {f: o[f"{f}_ocr"] for f in DUAL_FIELDS}
                    edited = {f: (o[f"{f}_user"] if o[f"{f}_user"] is not None else o[f"{f}_ocr"]) for f in DUAL_FIELDS}
            else:
                # Link/giáo trình/slides/notes (doc đơn): predicted = metadata.autofill; edited = phần còn lại.
                raw_meta = d["metadata"]
                meta = json.loads(raw_meta) if isinstance(raw_meta, str) else (raw_meta or {})
                meta = meta or {}
                predicted = meta.get("autofill")
                edited = {k: v for k, v in meta.items() if k != "autofill"}

        fb_id = uuid.uuid4()
        await conn.execute(
            """
            INSERT INTO autofill_feedback
              (id, ref_kind, ref_id, doc_type, course_id, stored_filename, sentiment, predicted, edited, reasons, comment, created_by)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8::jsonb, $9::jsonb, $10, $11, $12)
            """,
            fb_id, body.ref_kind, ref_uuid, doc_type, course_id, stored_filename, body.sentiment,
            json.dumps(predicted, ensure_ascii=False) if predicted is not None else None,
            json.dumps(edited, ensure_ascii=False) if edited is not None else None,
            reasons, comment, uuid.UUID(user["sub"]),
        )
    return {"ok": True, "id": str(fb_id)}


@router.get("/courses/{course_id}/document-groups")
async def list_document_groups(
    course_id: str,
    faculty: Optional[str] = Query(None, max_length=64),
    user: Optional[dict] = Depends(get_optional_user),
):
    """Liệt kê các bộ trong kho tài liệu đang xem (nhóm sync_group + kho khoa, cùng luật với
    list_documents), kèm số phần.
    Kèm my_last_contribution_at: lần gần nhất user hiện tại tạo/góp phần vào bộ đó (NULL nếu chưa
    từng) — FE dùng để tự đề xuất "thêm vào bộ đã có" thay vì luôn mặc định tạo bộ mới."""
    pool = get_pool()
    user_uuid = uuid.UUID(user["sub"]) if user else None
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT g.id, g.course_id, g.doc_type, g.title, g.author, g.source_kind, g.created_at,
                   u.display_name AS created_by_name,
                   COUNT(d.id) AS part_count,
                   GREATEST(
                     MAX(d.uploaded_at) FILTER (WHERE d.uploaded_by = $2::uuid),
                     CASE WHEN g.created_by = $2::uuid THEN g.created_at END
                   ) AS my_last_contribution_at
              FROM document_groups g
              LEFT JOIN documents d ON d.group_id = g.id AND d.deleted_at IS NULL
              LEFT JOIN users u ON u.id = g.created_by
             WHERE g.course_id IN (
               SELECT c2.id FROM courses c2
               WHERE COALESCE(c2.sync_group, c2.id) =
                     (SELECT COALESCE(c.sync_group, c.id) FROM courses c WHERE c.id = $1)
             )
               AND g.faculty_id = document_faculty($1, $3)
             GROUP BY g.id, u.display_name
             ORDER BY g.created_at DESC
            """,
            course_id, user_uuid, faculty,
        )
    return [
        {
            "id":          str(r["id"]),
            "course_id":   r["course_id"],
            "doc_type":    r["doc_type"],
            "title":       r["title"],
            "author":      r["author"],
            "source_kind": r["source_kind"],
            "created_by_name": r["created_by_name"],
            "part_count":  r["part_count"],
            "my_last_contribution_at": r["my_last_contribution_at"].isoformat() if r["my_last_contribution_at"] else None,
        }
        for r in rows
    ]


@router.post("/documents/label")
async def label_document(
    file: UploadFile = File(...),
    doc_type: str = Form("exam"),
    user: dict = Depends(get_current_user),
):
    """Trích nhãn bằng Gemini (KHÔNG lưu file/DB) để pre-fill form.
    'exam' → đọc header đề thi (ExamLabel); 'book'/'slides' → đọc bìa/trang đầu (BookLabel).
    DOCX/PPTX được convert sang PDF qua Gotenberg trước khi đưa AI."""
    enforce(f"label:{user['sub']}", 200, 86400)  # 200 lần OCR / ngày / user

    if doc_type not in ALLOWED_DOC_TYPES:
        raise HTTPException(400, f"Loại tài liệu không hợp lệ: {doc_type}")

    ext = Path(file.filename or "untitled").suffix.lower()
    # Notes/Code nhận mọi đuôi (giống upload) → bỏ qua allowlist đuôi + magic-byte cho loại này.
    any_ext = doc_type in ANY_EXT_DOC_TYPES
    if not any_ext and ext not in ALLOWED_EXT:
        raise HTTPException(400, f"Unsupported file type: {ext}")

    raw = await file.read()
    if not raw:
        raise HTTPException(400, "Tệp rỗng.")
    cap = _max_bytes(doc_type)
    if len(raw) > cap:
        raise HTTPException(413, f"Tệp vượt quá {cap // (1024 * 1024)}MB.")
    if not any_ext and not _sniff_ok(raw, ext):
        raise HTTPException(400, "Nội dung tệp không hợp lệ.")

    # Tên tệp gốc người dùng đặt thường gợi ý môn/chương → truyền làm gợi ý phụ cho Gemini.
    orig_name = (Path(file.filename or "").name or None)
    if orig_name:
        orig_name = orig_name[:200]

    ai_usage.tag_request(user["sub"], doc_type)  # sổ ai_usage ghi lượt gọi Gemini cho người này
    try:
        if doc_type == "note":
            # Notes/Code: vở ảnh/PDF → đọc trang đầu (vision); DOCX/PPTX → convert rồi vision; code/notebook
            # → trích vài dòng/cell đầu (text); zip/nhị phân/không đọc được → BookLabel rỗng (FE để điền tay).
            if ext in NOTE_VISION_EXTS:
                label = await _label_once(lambda c, m: label_note_bytes(c, m, raw, ext, filename=orig_name))
            elif ext in (".docx", ".pptx"):
                pdf = await office_to_pdf(raw, file.filename or "document.docx")
                label = (await _label_once(lambda c, m: label_note_bytes(c, m, pdf, ".pdf", filename=orig_name))
                         if pdf else BookLabel(confidence=0.0))
            else:
                text = extract_clue_text(raw, ext)
                label = (await _label_once(lambda c, m: label_note_text(c, m, text, filename=orig_name))
                         if text else BookLabel(confidence=0.0))
        else:
            # DOCX/PPTX không phải định dạng vision của Gemini → convert sang PDF (đọc bìa/trang đầu, không lưu).
            data, suffix = raw, ext
            if ext in (".docx", ".pptx"):
                pdf = await office_to_pdf(raw, file.filename or "document.docx")
                if pdf is None:
                    raise HTTPException(503, "Chưa thể chuyển đổi tài liệu Office (DOCX/PPTX) — vui lòng điền thông tin thủ công.")
                data, suffix = pdf, ".pdf"
            if doc_type in ("book", "slides"):
                label = await _label_once(lambda c, m: label_book_bytes(c, m, data, suffix, filename=orig_name))
            else:
                label = await _label_once(lambda c, m: label_bytes(c, m, data, suffix, filename=orig_name))
    except Image.DecompressionBombError:
        raise HTTPException(400, "Ảnh không hợp lệ (kích thước điểm ảnh quá lớn).")
    except llm_pool.LlmFailure as e:
        # 503 chứ KHÔNG phải 429, dù lỗi cuối là 429: BatchUploadQueue đọc 429 là "người dùng đã hết lượt
        # gắn nhãn trong ngày" (`enforce` ở đầu route) và báo sai lý do.
        logger.warning("gemini.exhausted route=label loai=%s — để điền tay", e.kind)
        raise HTTPException(503, _loi_gan_nhan(e.kind))
    if label is None:
        raise HTTPException(503, "Auto-labeling chưa khả dụng (thiếu GEMINI_API_KEY).")
    if doc_type == "note":
        label.predicted_doc_type = None  # Notes/Code không tham gia phân loại + cảnh báo chuyển tab
    return label.model_dump()


# Lỗi tạm thời phía Google: hết lượt vì chúng thì báo "AI quá tải, điền tay" (event `overloaded`). Key bị
# từ chối và lỗi request (OTHER) không phải chuyện chờ là khỏi, nên chỉ trả `result: null` — frontend coi là
# "không đọc được" và cũng mở form điền tay.
_LOI_TAM_THOI = (llm_pool.OVERLOAD, llm_pool.RATE_LIMIT, llm_pool.SERVER_ERROR)


def _loi_gan_nhan(kind: str) -> str:
    """Lời báo (detail của 503) khi route gắn nhãn KHÔNG stream hết lượt, theo loại lỗi cuối."""
    if kind in _LOI_TAM_THOI:
        return "AI đang quá tải, chưa đọc được tài liệu. Vui lòng điền thông tin thủ công."
    return "AI chưa đọc được tài liệu này. Vui lòng điền thông tin thủ công."


async def _label_once(call):
    """Bản KHÔNG stream của `_call_with_retry`: chạy `call(client, model)` qua `call_with_pool(LABEL_MODELS)`.

    None khi pool rỗng — giữ 503 "thiếu GEMINI_API_KEY" của nơi gọi. Hết lượt ⇒ `llm_pool.LlmFailure`,
    nơi gọi tự chọn mã HTTP. Trước 2B route không stream gọi Gemini đúng MỘT lần, không thử lại — mà đó
    là đường BatchUploadQueue luôn dùng, và là đường lùi của route stream."""
    if not llm_pool.keys():
        return None
    return await llm_pool.call_with_pool(LABEL_MODELS, call, simulate_overload=True, slot="label")


async def _call_with_retry(call):
    """Gọi 1 lần gắn-nhãn Gemini qua thang `llm_pool.Ladder(LABEL_MODELS)`; `call(client, model)` trả
    coroutine[label|None].

    503 liên tục với 1 key: flash-lite → 2s → flash-lite → flash → 2s → flash (4 lượt, chờ 4s; luật ở
    `Ladder.on_failure`, không phụ thuộc số key). Yield (để route stream tiếp):
      {"type":"progress","step":"recognizing"} trước MỖI lượt thử,
      {"type":"retry","delay":n}              trước MỖI lần chờ (n = số giây đếm ngược trên UI),
      {"type":"overloaded"}                   hết lượt vì lỗi tạm thời (503/429/500, xem `_LOI_TAM_THOI`),
      {"type":"_result","value": label|None}  kết quả cuối (None = degrade → điền tay).

    Mọi lỗi Gemini đều kết thúc tử tế bằng `_result`. Trước 2B chỉ 503 được bắt: 429/400/500 ném ra giữa
    stream, frontend chạy lại cả lượt qua route không stream — một lần bấm thành hai lần gọi Gemini. Lỗi
    ngoài `GEMINI_ERRORS` (JSON hỏng, lỗi lập trình) vẫn ném ra như cũ.
    Cùng hình dạng với `answering.stream_answer`, nhưng không có nhánh "đã ra chữ": kết quả về trọn gói.

    Mỗi lượt giữ một chỗ trong nhóm `label` của `llm_pool.llm_slot`, nhả ra lúc chờ giữa hai lượt — như
    `call_with_pool(slot=…)`. Lúc xếp hàng giao diện vẫn hiện "đang nhận diện" vì `progress` phát trước.

    TEST: env GEMINI_FAKE_503=N giả lập 503 ở N lượt đầu. N=2 → rơi xuống gemini-2.5-flash rồi gọi THẬT
    (test fallback thành công); N=4 → hết lượt (test nhánh 'overloaded')."""
    ladder = llm_pool.Ladder(LABEL_MODELS, simulate_overload=True)
    attempt = ladder.first()
    if attempt is None:  # pool rỗng: cùng kết cục với "thiếu key" của route không stream — điền tay
        yield {"type": "_result", "value": None}
        return
    while True:
        yield {"type": "progress", "step": "recognizing"}
        try:
            if ladder.fake_503:
                raise llm_pool.Simulated503()  # giả lập quá tải để test (không gọi Gemini ở lượt này)
            # Không `yield` bên trong slot: client đọc chậm sẽ giữ chỗ của người khác.
            async with llm_pool.llm_slot("label"):
                value = await call(llm_pool.get_client(attempt.api_key), attempt.model)
        except llm_pool.GEMINI_ERRORS as e:
            nxt = ladder.on_failure(attempt, e)
            if nxt.attempt is None:
                logger.warning("gemini.exhausted model=%s loai=%s attempts=%d — để điền tay",
                               attempt.model, nxt.kind, ladder.attempts_made)
                if nxt.kind in _LOI_TAM_THOI:
                    yield {"type": "overloaded"}
                yield {"type": "_result", "value": None}
                return
            if nxt.wait_s:
                yield {"type": "retry", "delay": nxt.wait_s}
                await asyncio.sleep(nxt.wait_s)
            attempt = nxt.attempt
            continue
        # `yield` nằm NGOÀI `try`: nơi gọi `break` ngay sau `_result`, và GeneratorExit ném vào đây không
        # được lẫn với lỗi Gemini.
        if llm_pool.is_degraded(attempt, LABEL_MODELS):
            logger.info("gemini.recovered model=%s — gắn nhãn thành công bằng model dự phòng", attempt.model)
        yield {"type": "_result", "value": value}
        return


async def _label_with_progress(raw: bytes, ext: str, doc_type: str, orig_name: Optional[str]):
    """Như thân của label_document nhưng YIELD tiến trình giữa các giai đoạn thật (đọc→chuyển đổi/trích→nhận diện),
    rồi yield {type:'result', result: <label dict|None>}. Tái dùng đúng cây if/else của label_document.
    Lỗi nhẹ (Office convert hỏng / thiếu key) → degrade: result label=None để FE điền tay (khớp nhánh catch của FE)."""
    yield {"type": "progress", "step": "reading"}
    label = None
    try:
        if doc_type == "note":
            if ext in NOTE_VISION_EXTS:
                async for ev in _call_with_retry(lambda c, m: label_note_bytes(c, m, raw, ext, filename=orig_name)):
                    if ev["type"] == "_result":
                        label = ev["value"]; break
                    yield ev
            elif ext in (".docx", ".pptx"):
                yield {"type": "progress", "step": "converting"}
                pdf = await office_to_pdf(raw, orig_name or "document.docx")
                if pdf:
                    async for ev in _call_with_retry(lambda c, m: label_note_bytes(c, m, pdf, ".pdf", filename=orig_name)):
                        if ev["type"] == "_result":
                            label = ev["value"]; break
                        yield ev
                else:
                    label = BookLabel(confidence=0.0)
            else:
                yield {"type": "progress", "step": "extracting"}
                text = extract_clue_text(raw, ext)
                if text:
                    async for ev in _call_with_retry(lambda c, m: label_note_text(c, m, text, filename=orig_name)):
                        if ev["type"] == "_result":
                            label = ev["value"]; break
                        yield ev
                else:
                    label = BookLabel(confidence=0.0)
        else:
            data, suffix = raw, ext
            if ext in (".docx", ".pptx"):
                yield {"type": "progress", "step": "converting"}
                pdf = await office_to_pdf(raw, orig_name or "document.docx")
                if pdf is None:
                    yield {"type": "result", "result": None}  # convert hỏng → FE điền tay
                    return
                data, suffix = pdf, ".pdf"
            if doc_type in ("book", "slides"):
                call = lambda c, m: label_book_bytes(c, m, data, suffix, filename=orig_name)
            else:
                call = lambda c, m: label_bytes(c, m, data, suffix, filename=orig_name)
            async for ev in _call_with_retry(call):
                if ev["type"] == "_result":
                    label = ev["value"]; break
                yield ev
    except Image.DecompressionBombError:
        yield {"type": "error", "message": "Ảnh không hợp lệ (kích thước điểm ảnh quá lớn)."}
        yield {"type": "result", "result": None}
        return
    if doc_type == "note" and label is not None:
        label.predicted_doc_type = None  # Notes/Code không tham gia phân loại + cảnh báo chuyển tab
    yield {"type": "result", "result": label.model_dump() if label is not None else None}


@router.post("/documents/label/stream")
async def label_document_stream(
    file: UploadFile = File(...),
    doc_type: str = Form("exam"),
    user: dict = Depends(get_current_user),
):
    """Như /documents/label nhưng STREAM tiến trình (NDJSON) để UI hiện TỪNG BƯỚC THẬT của việc gắn nhãn
    (đọc tệp → chuyển đổi Office / trích mã → nhận diện AI). Dùng lại y nguyên logic của label_document."""
    enforce(f"label:{user['sub']}", 200, 86400)
    if doc_type not in ALLOWED_DOC_TYPES:
        raise HTTPException(400, f"Loại tài liệu không hợp lệ: {doc_type}")

    ext = Path(file.filename or "untitled").suffix.lower()
    any_ext = doc_type in ANY_EXT_DOC_TYPES
    if not any_ext and ext not in ALLOWED_EXT:
        raise HTTPException(400, f"Unsupported file type: {ext}")

    raw = await file.read()
    if not raw:
        raise HTTPException(400, "Tệp rỗng.")
    cap = _max_bytes(doc_type)
    if len(raw) > cap:
        raise HTTPException(413, f"Tệp vượt quá {cap // (1024 * 1024)}MB.")
    if not any_ext and not _sniff_ok(raw, ext):
        raise HTTPException(400, "Nội dung tệp không hợp lệ.")

    orig_name = (Path(file.filename or "").name or None)
    if orig_name:
        orig_name = orig_name[:200]

    async def gen():
        # Gắn người gọi NGAY TRONG generator: lượt gọi Gemini chạy ở đây, không ở thân endpoint.
        ai_usage.tag_request(user["sub"], doc_type)
        async for ev in _label_with_progress(raw, ext, doc_type, orig_name):
            yield json.dumps(ev, ensure_ascii=False) + "\n"

    return StreamingResponse(gen(), media_type="application/x-ndjson")


class InspectLinkBody(BaseModel):
    url: str
    link_type: Optional[str] = None  # ép loại theo tab người dùng chọn; None → tự nhận từ URL


@router.post("/documents/inspect-link")
async def inspect_link(body: InspectLinkBody, user: dict = Depends(get_current_user)):
    """Đọc link Drive public → gợi ý LOẠI (BTL Drive vs Tài liệu tự tổng hợp) + môn + mã môn + tác giả +
    tiêu đề để pre-fill form 'link'. KHÔNG lưu gì. Tag suy TỪ NỘI DUNG (cây có báo cáo hay không), không từ URL.
    Không phải Drive → is_drive=False (FE tự chọn pill 'Khác', vẫn đăng thủ công được); vẫn cố lấy
    og:title/og:description làm preview NHẸ (webpreview.resolve, không đoán tác giả/môn, im lặng nếu
    không đọc được). Thiếu Drive key / lỗi đọc Drive → chỉ tiêu đề từ URL (điền tay)."""
    enforce(f"label:{user['sub']}", 200, 86400)  # dùng chung hạn mức OCR/ngày/user
    url = (body.url or "").strip()
    if not (url.startswith("http://") or url.startswith("https://")):
        raise HTTPException(400, "Đường link phải bắt đầu bằng http:// hoặc https://")

    is_drive = drive.parse_drive(url) is not None
    out = {
        "type": "self_compiled", "is_drive": is_drive,
        "title": drive.title_from_url(url), "thumbnail": None,
        "subject_name": None, "subject_terms": [], "topic": None, "description": None,
        "authors": [], "course_codes": [], "subject_folders": [], "subject_files": [], "confidence": 0.0,
    }
    # Tab Đường link CHỈ nhận link Drive để đọc CÂY/BÁO CÁO đầy đủ; URL khác vẫn đăng được (pill 'Khác')
    # — chỉ cố lấy preview nhẹ (title/description) từ og:tag, không đọc nội dung/đoán tác giả/môn.
    if not is_drive:
        preview = await webpreview.resolve(url)
        if preview:
            if preview.title:
                out["title"] = preview.title
            if preview.description:
                out["description"] = preview.description
        return out

    clues = await asyncio.to_thread(drive.resolve, url)
    if clues is None:
        return out  # thiếu key / lỗi đọc Drive → điền tay
    out["course_codes"] = clues.course_codes
    out["subject_folders"] = clues.subject_folders
    out["subject_files"] = clues.subject_files
    if clues.title:
        out["title"] = clues.title
    out["thumbnail"] = clues.thumbnail
    # Chủ sở hữu các file/thư mục Drive (displayName) — chỉ dùng cho self_compiled (xem chốt tác giả bên dưới).
    owners = list(clues.owners)

    # Đường TEXT (cây + README + báo cáo); báo cáo PDF scan không bóc được text → đường VISION.
    ai_usage.tag_request(user["sub"], "link")
    try:
        label = (await _label_once(lambda c, m: label_link_text(c, m, clues.clue_text))
                 if clues.clue_text.strip() else None)
        if label is None and clues.vision is not None:
            label = await _label_once(lambda c, m: label_link_bytes(c, m, clues.vision[0], clues.vision[1]))
    except llm_pool.LlmFailure as e:
        # Bỏ phần nhãn AI, vẫn trả dữ kiện Drive (tiêu đề, mã môn, chủ sở hữu) đã đọc được. Trước 2B lỗi này
        # thành 500 và người dùng mất luôn cả phần không cần AI.
        logger.warning("gemini.exhausted route=inspect-link loai=%s — bỏ nhãn AI", e.kind)
        label = None
    if label is not None:
        out.update({
            "title": label.title or out["title"],
            "subject_name": label.subject_name,
            "subject_terms": label.subject_terms,
            "topic": label.topic,
            "description": label.description,
            "confidence": label.confidence,
        })
    # Tag suy TỪ NỘI DUNG: có báo cáo HỌC THUẬT → 'Bài tập lớn (Drive)'; còn lại → 'Tài liệu tự tổng hợp'.
    out["type"] = _link_type(clues, label)
    # Tác giả theo loại: drive_btl (bài tập lớn) = nhóm làm bài LẤY TỪ BÁO CÁO (label.authors), KHÔNG dùng chủ
    # sở hữu Drive; self_compiled = chủ sở hữu Drive + tác giả báo cáo nối phía sau (khử trùng) làm dự phòng.
    report_authors = list(label.authors) if label is not None else []
    out["authors"] = report_authors if out["type"] == "drive_btl" else _merge_authors(owners, report_authors)
    return out


@router.post("/documents/inspect-link/stream")
async def inspect_link_stream(body: InspectLinkBody, user: dict = Depends(get_current_user)):
    """Như /documents/inspect-link nhưng STREAM tiến trình đọc (NDJSON) để UI hiện TỪNG BƯỚC THẬT.
    Mỗi dòng là 1 JSON: {type:'progress', step, detail} … rồi {type:'result', result:{...}} (hoặc {type:'error'}).
    Dùng lại y nguyên logic đọc Drive + gắn nhãn của inspect_link; KHÔNG lưu gì."""
    enforce(f"label:{user['sub']}", 200, 86400)  # dùng chung hạn mức OCR/ngày/user
    url = (body.url or "").strip()
    if not (url.startswith("http://") or url.startswith("https://")):
        raise HTTPException(400, "Đường link phải bắt đầu bằng http:// hoặc https://")

    is_drive = drive.parse_drive(url) is not None

    async def gen():
        def line(ev: dict) -> str:
            return json.dumps(ev, ensure_ascii=False) + "\n"

        # Gắn người gọi NGAY TRONG generator (xem label_document_stream).
        ai_usage.tag_request(user["sub"], "link")

        out = {
            "type": "result",
            "result": {
                "type": "self_compiled", "is_drive": is_drive,
                "title": drive.title_from_url(url), "thumbnail": None,
                "subject_name": None, "subject_terms": [], "topic": None, "description": None,
                "authors": [], "course_codes": [], "subject_folders": [], "subject_files": [], "confidence": 0.0,
            },
        }
        try:
            # Tab Đường link CHỈ nhận link Drive để đọc CÂY/BÁO CÁO đầy đủ; URL khác vẫn đăng được (pill
            # 'Khác') — chỉ cố lấy preview nhẹ (title/description) từ og:tag, không đoán tác giả/môn.
            if not is_drive:
                yield line({"type": "progress", "step": "reading_url", "detail": None})
                preview = await webpreview.resolve(url)
                if preview:
                    if preview.title:
                        out["result"]["title"] = preview.title
                    if preview.description:
                        out["result"]["description"] = preview.description
                yield line(out)
                return

            # Đọc Drive trong thread (sync I/O), đẩy progress qua queue về event loop để stream.
            loop = asyncio.get_running_loop()
            q: asyncio.Queue = asyncio.Queue()

            def cb(step, detail=None):
                loop.call_soon_threadsafe(q.put_nowait, {"type": "progress", "step": step, "detail": detail})

            task = asyncio.create_task(asyncio.to_thread(drive.resolve, url, cb))
            while not task.done():
                try:
                    ev = await asyncio.wait_for(q.get(), timeout=0.15)
                    yield line(ev)
                except asyncio.TimeoutError:
                    continue
            await asyncio.sleep(0)  # để các callback put_nowait còn lịch chạy nốt
            while not q.empty():
                yield line(q.get_nowait())
            clues = task.result()  # resolve tự nuốt lỗi → None, không raise

            if clues is None:
                yield line(out)  # thiếu key / lỗi đọc Drive → điền tay
                return
            res = out["result"]
            res["course_codes"] = clues.course_codes
            res["subject_folders"] = clues.subject_folders
            res["subject_files"] = clues.subject_files
            if clues.title:
                res["title"] = clues.title
            res["thumbnail"] = clues.thumbnail
            owners = list(clues.owners)  # chủ sở hữu file/thư mục Drive — chỉ dùng cho self_compiled (xem inspect_link)

            # Đường TEXT (cây + README + báo cáo); báo cáo PDF scan không bóc được text → đường VISION.
            # Mỗi lần gọi Gemini chạy trên thang `Ladder` (đổi key/model, chờ); event retry/recognizing/overloaded
            # stream thẳng ra UI.
            yield line({"type": "progress", "step": "extracting", "detail": None})
            label = None
            if clues.clue_text.strip():
                async for ev in _call_with_retry(lambda c, m: label_link_text(c, m, clues.clue_text)):
                    if ev["type"] == "_result":
                        label = ev["value"]; break
                    yield line(ev)
            if label is None and clues.vision is not None:
                async for ev in _call_with_retry(lambda c, m: label_link_bytes(c, m, clues.vision[0], clues.vision[1])):
                    if ev["type"] == "_result":
                        label = ev["value"]; break
                    yield line(ev)
            if label is not None:
                res.update({
                    "title": label.title or res["title"],
                    "subject_name": label.subject_name,
                    "subject_terms": label.subject_terms,
                    "topic": label.topic,
                    "description": label.description,
                    "confidence": label.confidence,
                })
            # Tag suy TỪ NỘI DUNG: có báo cáo HỌC THUẬT → 'Bài tập lớn (Drive)'; còn lại → 'Tài liệu tự tổng hợp'.
            res["type"] = _link_type(clues, label)
            # Tác giả theo loại (xem inspect_link): drive_btl = tác giả TỪ BÁO CÁO; self_compiled = owners + báo cáo.
            report_authors = list(label.authors) if label is not None else []
            res["authors"] = report_authors if res["type"] == "drive_btl" else _merge_authors(owners, report_authors)
            yield line(out)
        except Exception as exc:
            print(f"[inspect-link/stream] lỗi: {exc}")
            yield line({"type": "error", "message": "Không đọc được link."})
            yield line(out)

    return StreamingResponse(gen(), media_type="application/x-ndjson")


MAX_PICK_CANDIDATES = 25  # trần ứng viên gửi cho Gemini (giới hạn prompt; pool đã rộng hơn nhờ subject_terms + khớp khoan dung)


class CandidateCourse(BaseModel):
    code: str
    name: str


class PickCourseBody(BaseModel):
    subjects: list[str] = []   # tên môn Gemini phỏng đoán từ các phần
    topics: list[str] = []     # tên chương/bài đọc được (manh mối để phân biệt)
    filenames: list[str] = []  # tên tệp các phần (manh mối phụ, vd 'GT2_...' → Giải tích 2)
    candidates: list[CandidateCourse] = []  # shortlist từ frontend (đã khớp gần đúng)


@router.post("/documents/pick-course")
async def pick_document_course(
    body: PickCourseBody,
    user: dict = Depends(get_current_user),
):
    """Xếp hạng tối đa 8 môn trong danh sách ứng viên (frontend đã shortlist) bằng Gemini, dựa trên
    manh mối (subject guess + tên chương) — để phân biệt cùng họ như Giải tích 1/2/3. KHÔNG lưu gì.
    Trả courses (mảng {course_code, confidence} đã validate ∈ candidates, không trùng, ≤ 8) — người
    dùng tự bấm chọn 1."""
    enforce(f"pickcourse:{user['sub']}", 200, 86400)  # 200 lần/ngày/user (1 lần/bộ nên dư)

    candidates = body.candidates[:MAX_PICK_CANDIDATES]
    if not candidates:
        return {"courses": []}

    # Chặn trần độ dài để giới hạn prompt.
    subjects = [s.strip()[:200] for s in body.subjects if s and s.strip()][:20]
    topics = [t.strip()[:200] for t in body.topics if t and t.strip()][:40]
    filenames = [f.strip()[:200] for f in body.filenames if f and f.strip()][:40]
    cand_dicts = [{"code": c.code.strip()[:40], "name": c.name.strip()[:200]} for c in candidates]

    ai_usage.tag_request(user["sub"], None)
    if not llm_pool.keys():
        return {"courses": []}
    try:
        # Không bật `simulate_overload`: GEMINI_FAKE_503 dùng để thử đường lùi của gắn nhãn, mà bước này
        # chạy NGAY SAU gắn nhãn trong cùng lượt upload — bật thì một N đặt cho bước kia làm hỏng luôn bước này.
        shortlist = await llm_pool.call_with_pool(
            LABEL_MODELS, lambda c, m: pick_course(c, m, subjects, topics, cand_dicts, filenames=filenames),
            slot="label")
    except llm_pool.LlmFailure as e:
        # Frontend đã `catch` lỗi của route này và chỉ bỏ phần gợi ý môn.
        logger.warning("gemini.exhausted route=pick-course loai=%s", e.kind)
        raise HTTPException(503, "AI đang quá tải, chưa gợi ý được môn. Vui lòng chọn môn thủ công.")
    if shortlist is None:
        return {"courses": []}

    # Validate + dedupe giữ thứ tự: mỗi mã PHẢI nằm trong tập ứng viên (so chuẩn hóa) — chặn LLM bịa
    # mã; bỏ trùng; cắt còn 8 để hiển thị shortlist. Mỗi môn giữ confidence riêng.
    by_norm = {norm_text(c["code"]): c["code"] for c in cand_dicts}
    seen: set[str] = set()
    out: list[dict] = []
    for item in shortlist.courses:
        real = by_norm.get(norm_text(item.course_code))
        if real and real not in seen:
            seen.add(real)
            out.append({"course_code": real, "confidence": item.confidence})
        if len(out) >= 8:
            break
    return {"courses": out}


@router.post("/documents")
async def upload_document(
    course_id: str = Form(...),
    faculty_id: Optional[str] = Form(None),   # kho khoa người đăng chọn; resolve_document_faculty (079) chuẩn hoá
    file: Optional[UploadFile] = File(None),  # bắt buộc cho mọi loại trừ 'link'
    doc_type: str = Form("exam"),             # loại tài liệu (mặc định 'exam' để tương thích cũ)
    title: Optional[str] = Form(None),        # "Tiêu đề tài liệu" → tên hiển thị
    description: Optional[str] = Form(None),  # mô tả ngắn (mọi loại)
    url: Optional[str] = Form(None),          # URL cho loại 'link'
    thumbnail_url: Optional[str] = Form(None),# ảnh xem trước cho loại 'link' (thumbnailLink Drive, hotlink) → metadata.thumbnail
    link_type: Optional[str] = Form(None),    # loại con của 'link': drive_btl | self_compiled → metadata.type
    multi_course: bool = Form(False),         # 'link' tự tổng hợp nhiều môn: bản ghi này thuộc 1 trong N môn
    also_courses: Optional[str] = Form(None), # 'link' multi: JSON mảng mã các môn ANH EM (để hiện "cũng thuộc…")
    authors: Optional[str] = Form(None),      # 'link': chuỗi JSON mảng tác giả tài liệu → metadata.authors
    author: Optional[str] = Form(None),       # tác giả (chỉ 'book') → metadata
    source_kind: Optional[str] = Form(None),  # nguồn giáo trình: published/self_authored (chỉ 'book')
    topic: Optional[str] = Form(None),        # chủ đề/phần (chỉ 'book' self_authored: 'Chương 3…'/'Bài 5…') → metadata
    note_kind: Optional[str] = Form(None),    # loại phần Notes/Code: lecture_note/practice_code (chỉ 'note') → metadata
    as_alias: bool = Form(False),             # đăng dưới bí danh (chỉ 'note') → snapshot bí danh vào metadata
    group_id: Optional[str] = Form(None),     # bộ (giáo trình nhiều phần) — phần này thuộc bộ nào
    part_order: Optional[int] = Form(None),   # thứ tự phần trong bộ
    label_ocr: Optional[str] = Form(None),    # kết quả Gemini thô (chỉ 'exam')
    label_user: Optional[str] = Form(None),   # giá trị form cuối (chỉ 'exam', có thể đã sửa)
    autofill: Optional[str] = Form(None),     # snapshot AI auto-fill (JSON) cho link/book/phần bộ → metadata.autofill
    background_tasks: BackgroundTasks = None,
    user: dict = Depends(get_current_user),
):
    enforce(f"upload:{user['sub']}", 200, 86400)  # 200 lần upload / ngày / user

    if doc_type not in ALLOWED_DOC_TYPES:
        raise HTTPException(400, f"Loại tài liệu không hợp lệ: {doc_type}")

    is_link = doc_type == "link"
    desc = (description or "").strip() or None
    doc_id = uuid.uuid4()

    # Phần thuộc một 'bộ' (group_id) → kiểm tra UUID sớm; tác giả/tên bộ sống ở group.
    grp_uuid: Optional[uuid.UUID] = None
    if group_id:
        try:
            grp_uuid = uuid.UUID(group_id)
        except ValueError:
            raise HTTPException(400, "group_id không hợp lệ.")

    # Loại phần Notes/Code (chỉ 'note'): validate sớm để chặn giá trị lạ.
    nk = (note_kind or "").strip() or None
    if nk is not None and (doc_type != "note" or nk not in NOTE_KINDS):
        raise HTTPException(400, "Loại Notes/Code không hợp lệ.")

    # Bí danh (chỉ note): backend tự đọc alias từ DB (KHÔNG tin chuỗi do FE gửi) rồi SNAPSHOT vào metadata
    # → đổi/xóa bí danh sau này không làm lộ lại tên thật ở các bài đã đăng.
    note_alias: Optional[str] = None
    if as_alias and doc_type == "note":
        async with get_pool().acquire() as conn:
            note_alias = await conn.fetchval("SELECT alias FROM users WHERE id = $1", uuid.UUID(user["sub"]))
        note_alias = (note_alias or "").strip() or None

    # Metadata phân hóa theo loại. Phần thuộc bộ: giữ {topic} làm nhãn phần (author/source_kind ở group);
    # bộ Notes/Code còn giữ {note_kind} từng phần (Ghi chép / Code) + {as_alias, alias_name} nếu đăng ẩn danh.
    # Book lẻ: {author, source_kind, topic?}; note lẻ: {note_kind?, as_alias?, alias_name?}.
    meta: Optional[dict] = None
    if grp_uuid is not None:
        m = {}
        tp = (topic or "").strip()
        if tp and tp != "Toàn bộ":
            m["topic"] = tp
        if doc_type == "note" and nk:
            m["note_kind"] = nk
        if note_alias:
            m["as_alias"] = True
            m["alias_name"] = note_alias
        meta = m or None
    elif doc_type == "note":
        m = {}
        if nk:
            m["note_kind"] = nk
        if note_alias:
            m["as_alias"] = True
            m["alias_name"] = note_alias
        meta = m or None
    elif doc_type == "book":
        sk = (source_kind or "").strip() or None
        if sk is not None and sk not in SOURCE_KINDS:
            raise HTTPException(400, "Nguồn tài liệu không hợp lệ.")
        author_v = (author or "").strip() or None
        m = {}
        if author_v:
            m["author"] = author_v
        if sk:
            m["source_kind"] = sk
        # Chủ đề/phần chỉ áp dụng cho tài liệu thầy cô soạn; "Toàn bộ"/rỗng = vắng mặt, không lưu.
        if sk == "self_authored":
            tp = (topic or "").strip()
            if tp and tp != "Toàn bộ":
                m["topic"] = tp
        meta = m or None
    elif is_link:
        # Link lẻ: {type: drive_btl|self_compiled, authors: [...]}. authors = tác giả TÀI LIỆU (nhóm làm bài),
        # tách bạch với "người đăng" (uploaded_by). AI điền sẵn ở FE nhưng người đăng sửa được.
        # Tài liệu tự tổng hợp nhiều môn → đăng N bản ghi; mỗi bản ghi gắn {multi, also_courses:[mã môn khác]}.
        lt = (link_type or "").strip() or "self_compiled"
        if lt not in LINK_TYPES:
            raise HTTPException(400, "Loại link không hợp lệ.")
        m = {"type": lt}
        auths = _parse_authors(authors)
        if auths:
            m["authors"] = auths
        if multi_course:
            m["multi"] = True
            siblings = _parse_code_list(also_courses)
            if siblings:
                m["also_courses"] = siblings
        # Ảnh xem trước (hotlink): CHỈ nhận thumbnailLink THẬT của Google Drive (host *.googleusercontent.com)
        # — chặn client tự chèn URL lạ vào ảnh hiện trên Bảng tin. Không hợp lệ/rỗng → bỏ qua êm, vẫn đăng
        # bài bình thường (giống mọi field auto-fill khác của link).
        thumb = (thumbnail_url or "").strip()
        if thumb:
            host = urlparse(thumb).hostname or ""
            if thumb.startswith("https://") and (host == "googleusercontent.com" or host.endswith(".googleusercontent.com")):
                # Google trả sẵn cỡ nhỏ cho UI Drive (đuôi =sNNN, mặc định ~220px) — nâng lên 1600px để
                # hiện to trên Bảng tin đỡ vỡ. Vẫn là thumbnail nén sẵn của Google, không phải ảnh gốc.
                m["thumbnail"] = re.sub(r"=s\d+$", "=s1600", thumb)
        meta = m
    # Lớp 2: snapshot AI auto-fill (link/book/phần bộ) lưu cạnh giá trị hiệu lực để feedback diff sau. Khác
    # exam (bảng document_ocr 2 cột), doc đơn gói gọn trong metadata.autofill. Bỏ qua nếu không hợp lệ.
    af = _parse_autofill(autofill)
    if af is not None:
        meta = {**(meta or {}), "autofill": af}
    metadata_json = json.dumps(meta, ensure_ascii=False) if meta else None

    # Chuẩn bị nội dung theo loại: 'link' chỉ có URL (không tệp); còn lại bắt buộc có tệp.
    contents: Optional[bytes] = None
    content_hash: Optional[str] = None
    rel_path: Optional[str] = None
    abs_path: Optional[Path] = None
    clean_url: Optional[str] = None
    if is_link:
        clean_url = (url or "").strip()
        if not (clean_url.startswith("http://") or clean_url.startswith("https://")):
            raise HTTPException(400, "Đường link phải bắt đầu bằng http:// hoặc https://")
        if file is not None:
            raise HTTPException(400, "Loại 'đường link' không kèm tệp.")
        base_name = (((title or "").strip()) or clean_url)[:200]
    else:
        if file is None:
            raise HTTPException(400, "Vui lòng chọn tệp tài liệu.")
        original_name = Path(file.filename or "untitled")
        ext = original_name.suffix.lower()
        # Notes/Code nhận mọi đuôi (chỉ lưu, không thực thi; phục vụ ép tải xuống) → bỏ allowlist, chỉ làm
        # sạch đuôi để an toàn khi ghi đĩa (đuôi lạ/độ dài bất thường → lưu không đuôi). Loại khác giữ allowlist.
        any_ext = doc_type in ANY_EXT_DOC_TYPES
        if any_ext:
            if not SAFE_EXT_RE.match(ext):
                ext = ""
        elif ext not in ALLOWED_EXT:
            raise HTTPException(400, f"Unsupported file type: {ext}")
        contents = await file.read()
        if not contents:
            raise HTTPException(400, "Tệp rỗng.")
        cap = _max_bytes(doc_type)
        if len(contents) > cap:
            raise HTTPException(413, f"Tệp vượt quá {cap // (1024 * 1024)}MB.")
        # Bỏ qua kiểm magic-byte cho Notes/Code: tệp code/text/zip không có chữ ký cố định.
        if not any_ext and not _sniff_ok(contents, ext):
            raise HTTPException(400, "Nội dung tệp không hợp lệ.")
        # Khóa "trùng khít" để auto-ẩn (Lớp 1): sha256 toàn bộ bytes file.
        content_hash = hashlib.sha256(contents).hexdigest()
        rel_path = f"{doc_id}{ext}"
        abs_path = UPLOADS_DIR / rel_path
        # Tên hiển thị: ưu tiên tiêu đề người dùng, fallback tên file gốc (không ext). Cap 200 ký tự.
        base_name = (((title or "").strip()) or original_name.stem)[:200]

    # Auto-label (OCR đề thi) CHỈ áp dụng cho 'exam'; loại khác bỏ qua hoàn toàn.
    ocr = _parse_label(label_ocr) if doc_type == "exam" else None
    final = _parse_label(label_user) if doc_type == "exam" else None
    has_meta = ocr is not None or final is not None

    pool = get_pool()
    async with pool.acquire() as conn:
        # Môn phải tồn tại (course_id là FK TEXT) và không ẩn — chặn rác trước khi ghi file.
        if not await conn.fetchval(_POSTABLE_COURSE_SQL, course_id):
            raise HTTPException(400, "Môn học không tồn tại.")

        # Bộ (nếu có) phải tồn tại + cùng môn/kho dùng chung + khoa của bộ có học môn này — tránh đính
        # phần vào bộ lạ, và giữ bất biến document_faculty(course_id, faculty_id) = faculty_id cho phần
        # (phần luôn theo khoa của bộ).
        if grp_uuid is not None:
            grp_ok = await conn.fetchval(
                """
                SELECT 1 FROM document_groups g
                 WHERE g.id = $1
                   AND g.course_id IN (
                     SELECT c2.id FROM courses c2
                     WHERE COALESCE(c2.sync_group, c2.id) =
                           (SELECT COALESCE(c.sync_group, c.id) FROM courses c WHERE c.id = $2)
                   )
                   AND document_faculty($2, g.faculty_id) = g.faculty_id
                """,
                grp_uuid, course_id,
            )
            if not grp_ok:
                raise HTTPException(400, "Bộ tài liệu không tồn tại hoặc không thuộc môn này.")

        # Kho khoa của tài liệu, tính TRƯỚC INSERT bằng chính hàm của trigger để đánh số tên file trùng
        # trong đúng kho. Trigger tính lại ra cùng giá trị.
        doc_faculty = await conn.fetchval(
            "SELECT resolve_document_faculty($1, $2, $3, $4)",
            course_id, faculty_id, grp_uuid, uuid.UUID(user["sub"]),
        )

        if abs_path is not None:
            abs_path.write_bytes(contents)
        try:
            async with conn.transaction():
                # Phần thuộc bộ → SERVER tự cấp part_order, BỎ QUA số client gửi: khóa hàng bộ
                # (FOR UPDATE) rồi lấy MAX(part_order)+1. Nhờ khóa, hai người cùng "thêm vào bộ"
                # không đọc trùng MAX → không bao giờ đụng số thứ tự. Thứ tự tương đối trong cùng
                # batch vẫn giữ vì client tải các phần TUẦN TỰ theo đúng thứ tự đã sắp.
                final_part_order = part_order
                if grp_uuid is not None:
                    await conn.fetchval("SELECT id FROM document_groups WHERE id = $1 FOR UPDATE", grp_uuid)
                    final_part_order = await conn.fetchval(
                        "SELECT COALESCE(MAX(part_order), 0) + 1 FROM documents WHERE group_id = $1",
                        grp_uuid,
                    )

                # Khử trùng tên trong cùng kho (nhóm sync_group + kho khoa) + CÙNG loại: thêm hậu tố " (1)",
                # " (2)"… Scope theo doc_type để tiêu đề trùng giữa các loại (vd đề thi vs giáo trình) không
                # bị nối số; scope theo khoa vì kho khoa khác không hiện cùng trang.
                taken = {
                    r["file_name"]
                    for r in await conn.fetch(
                        """
                        SELECT d.file_name FROM documents d
                          JOIN courses cc ON cc.id = d.course_id
                         WHERE d.doc_type = $2
                           AND d.faculty_id = $3
                           AND COALESCE(cc.sync_group, cc.id) =
                               (SELECT COALESCE(c.sync_group, c.id) FROM courses c WHERE c.id = $1)
                        """,
                        course_id, doc_type, doc_faculty,
                    )
                    if r["file_name"] is not None
                }
                file_name = base_name
                n = 1
                while file_name in taken:
                    file_name = f"{base_name} ({n})"
                    n += 1

                # ocr_status chỉ có ý nghĩa cho 'exam'; loại khác coi như đã xong ('done').
                ocr_status = "done" if (has_meta or doc_type != "exam") else "pending"
                # `url_key` (Đợt 19, migration 072) là "content_hash" của link: dedup gộp cụm theo nó
                # ngay ở background task bên dưới. NULL cho loại có tệp.
                await conn.execute(
                    """
                    INSERT INTO documents
                      (id, course_id, doc_type, image_path, url, url_key, file_name, description, uploaded_by, ocr_status, content_hash, metadata, group_id, part_order, faculty_id)
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12::jsonb, $13, $14, $15)
                    """,
                    doc_id, course_id, doc_type, rel_path, clean_url, link_key(clean_url), file_name, desc,
                    uuid.UUID(user["sub"]),
                    ocr_status,
                    content_hash,
                    metadata_json,
                    grp_uuid,
                    final_part_order,
                    doc_faculty,
                )

                if has_meta:
                    # Lớp ocr/user cho từng trường 2 lớp; user chỉ lưu khi khác ocr.
                    columns = ["document_id"]
                    values = [doc_id]
                    ocr_vals = []
                    for f in DUAL_FIELDS:
                        o = getattr(ocr, f, None) if ocr else None
                        u = getattr(final, f, None) if final else None
                        user_val = u if (u is not None and norm_text(u) != norm_text(o)) else None
                        columns += [f"{f}_ocr", f"{f}_user"]
                        values += [o, user_val]
                        ocr_vals.append(o)

                    # Cột đơn: course_code/credits ưu tiên giá trị cuối; confidence của model.
                    src = final or ocr
                    columns += SINGLE_OCR_COLS
                    values += [
                        getattr(src, "course_code", None),
                        getattr(src, "credits", None),
                        (ocr.confidence if ocr else (final.confidence if final else None)),
                    ]

                    # Vân tay metadata (giữ làm tín hiệu, KHÔNG dùng để ẩn).
                    fp = fingerprint(ocr_vals)
                    columns += ["ocr_fingerprint"]
                    values += [fp]

                    placeholders = ", ".join(f"${i + 1}" for i in range(len(values)))
                    await conn.execute(
                        f"INSERT INTO document_ocr ({', '.join(columns)}) VALUES ({placeholders})",
                        *values,
                    )
        except Exception:
            # DB lỗi sau khi đã ghi file → dọn file mồ côi rồi ném tiếp (link không có file để dọn).
            if abs_path is not None:
                abs_path.unlink(missing_ok=True)
            raise

    # OCR toàn văn tức thời CHỈ cho 'exam' (rẻ, 1-2 trang/đề) — book/slides cố ý KHÔNG trigger ở đây,
    # dồn vào lượt quét batch cuối ngày (app/ocr_scheduler.py) để không giành slot ưu tiên cao của
    # MinerU với đề thi trong giờ cao điểm. Xem app/ocr_trigger.py.
    if doc_type == "exam" and background_tasks is not None:
        background_tasks.add_task(ocr_trigger.trigger_ocr_safe, doc_id)

    # Cụm trùng lặp cho MỌI loại tài liệu (Đợt 12.5). Đường này tồn tại vì `content_hash` đã có NGAY
    # tại đây, còn OCR thì chưa: một tệp đăng lại y hệt phải vào cụm ngay, độc lập với việc OCR có
    # chạy hay có lỗi. Với 'exam' nó chạy song song lượt OCR ở trên và không giẫm chân — bước Jaccard
    # tự bỏ qua khi chưa có document_content, còn `dedup.khoa_cum` xếp hàng hai lượt lại.
    #
    # 🚨 KHÔNG gọi trong transaction của upload: `khoa_cum` là một khoá TOÀN CỤC, lấy nó bên trong
    # đường request của người dùng là bắt mọi cú upload xếp hàng sau nhau.
    if background_tasks is not None:
        background_tasks.add_task(dedup.cluster_document_safe, doc_id)

    return {
        "id": str(doc_id),
        "doc_type": doc_type,
        "file_name": file_name,
        "faculty_id": doc_faculty,
        "image_url": ("/files/" + quote(rel_path, safe="/")) if rel_path else None,
        "url": clean_url,
        "thumbnail_url": meta.get("thumbnail") if meta else None,
    }
