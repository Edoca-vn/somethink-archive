"""
"Bản đọc" của một tài liệu cho panel Hỏi AI trên trang /documents/{id} (migration 093).

Mỗi tài liệu lấy chữ từ đúng MỘT nguồn (`source_for`):

    corpus       loại thuộc CHUNK_DOC_TYPES và đã có `document_chunks` có vector    → dùng luôn, 0 đồng
    updating     có chunk kho nhưng còn chunk chưa có vector (đang chunk lại)      → chờ, KHÔNG đọc riêng
    read         mọi tài liệu khác có file đọc được                                → bản đọc riêng ở dưới
    unsupported  link, zip, đuôi lạ                                                → chỉ hiện mô tả

Bản đọc riêng đi đúng đường của file đính kèm chat (Plan B, `attachment_pipeline`): lớp chữ → vision cho trang
scan → ghép → `attachment_chunking.chunk_pages` → embed lô `EMBED_BATCH`. Khác ở bốn chỗ:
  · đọc LƯỜI: chỉ chạy khi có người đăng nhập mở panel (`request_read`), khách không bao giờ kích hoạt;
  · đổi file trước khi đọc: ảnh → PDF một trang (Pillow), DOCX/PPTX → PDF (Gotenberg), file chữ và .ipynb đọc
    thẳng (chunk không có trang);
  · trần riêng (env `DOC_READ_*`, khai ở CẢ HAI compose): số tài liệu MỚI mỗi người mỗi ngày, số trang vision
    mỗi tài liệu, số trang vision toàn hệ mỗi ngày (đếm sổ `extract_document_read`, tách khỏi trần file đính kèm).
    Không trừ hạn mức token của ai; chi phí ghi sổ `ai_usage` kèm người kích hoạt;
  · văn bản ghép và `stats` nằm trong DB (`document_read_extractions`), không có gì ghi ra đĩa.

🚨 LEASE THEO `document_reads.updated_at`, cùng nếp `attachment_pipeline`: claim trả `updated_at`, mỗi heartbeat là
UPDATE có điều kiện `updated_at = <lease>` và tài liệu chưa xoá mềm. Tài liệu bị xoá giữa chừng ⇒ mất lease ⇒
dừng im lặng, không ghi chunk.

Lượt lỗi đặt `failed` + mã lỗi. Mã trong `PERMANENT_ERRORS` không bao giờ thử lại; mã khác được đưa lại về `queued`
khi có người mở panel sau `RETRY_AFTER_H` giờ. Lượt kẹt vì backend restart giữa chừng thì quét nền nhặt lại.
"""

import asyncio
import io
import json
import logging
import os
import re
from datetime import timedelta
from pathlib import Path
from typing import NamedTuple, Optional
from uuid import UUID

from . import ai_usage, attachment_chunking, attachment_text, convert, embed_worker, pdf_extract, pdf_vision
from .budget import MUI_GIO
from .chunking import CHUNK_DOC_TYPES
from .config import UPLOADS_DIR
from .db import get_pool
from .embedding import EMBED_MODEL, vec_literal

logger = logging.getLogger("app.document_reader")

# `or` để biến có mặt mà rỗng cũng về mặc định. Đọc qua thuộc tính module: test monkeypatch ở đây.
TRIGGERS_PER_USER_DAY = int(os.getenv("DOC_READ_TRIGGERS_PER_USER_DAY") or "30")
VISION_MAX_PAGES = int(os.getenv("DOC_READ_VISION_MAX_PAGES") or "30")
VISION_PAGES_GLOBAL_DAY = int(os.getenv("DOC_READ_VISION_PAGES_GLOBAL_DAY") or "500")
MAX_CHARS = int(os.getenv("DOC_READ_MAX_CHARS") or "400000")
CONCURRENCY = int(os.getenv("DOC_READ_CONCURRENCY") or "2")
RETRY_AFTER_H = float(os.getenv("DOC_READ_RETRY_AFTER_H") or "6")

# Một vòng vision 4 trang qua 2 slot `bg` mất tối đa khoảng 6 phút (`pdf_vision.VISION_TIMEOUT_S`), heartbeat sau
# mỗi vòng ⇒ 15 phút không có heartbeat mới là kẹt thật.
STALE_AFTER_MIN = 15
SWEEP_FIRST_S = 90
SWEEP_EVERY_S = 300
EMBED_BATCH = 32

PDF_EXTS = {".pdf"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
OFFICE_EXTS = {".docx", ".pptx"}
# Đọc thẳng bằng UTF-8. Markdown và văn xuôi chia theo đoạn, mã nguồn chia theo dòng (xem `_text_pages`).
PROSE_EXTS = {".txt", ".md"}
CODE_EXTS = {".py", ".c", ".cpp", ".h", ".java", ".js", ".ts", ".json", ".csv", ".sql", ".html", ".css"}
NOTEBOOK_EXTS = {".ipynb"}

# Mã lỗi không bao giờ thử lại: file đọc được hết mà không có chữ nào.
PERMANENT_ERRORS = ("no_text",)

_sem: Optional[asyncio.Semaphore] = None
_inflight: set[UUID] = set()


def reset_state() -> None:
    """Bỏ semaphore (gắn với event loop cũ) và tập `_inflight`. Gọi lúc khởi động và trong test."""
    global _sem
    _sem = None
    _inflight.clear()


def _semaphore() -> asyncio.Semaphore:
    global _sem
    if _sem is None:
        _sem = asyncio.Semaphore(CONCURRENCY)
    return _sem


# ── Nguồn chữ ────────────────────────────────────────────────────────────────────────────────────


def file_kind(doc_type: str, image_path: Optional[str]) -> Optional[str]:
    """`pdf | image | office | prose | code | notebook`, hoặc None nếu không đọc được. Hàm thuần.

    Đuôi lấy từ tên file ĐÃ LƯU (`<id><đuôi>`, routes/documents.py), không từ tên hiển thị."""
    if doc_type == "link" or not image_path:
        return None
    ext = Path(image_path).suffix.lower()
    for kind, exts in (("pdf", PDF_EXTS), ("image", IMAGE_EXTS), ("office", OFFICE_EXTS), ("prose", PROSE_EXTS),
                       ("code", CODE_EXTS), ("notebook", NOTEBOOK_EXTS)):
        if ext in exts:
            return kind
    return None


class Source(NamedTuple):
    kind: str                   # corpus | updating | read | unsupported
    reason: Optional[str]       # unsupported: link | format


_CORPUS_SQL = """
SELECT count(*)::int AS n, count(*) FILTER (WHERE embedding IS NULL)::int AS n_null
FROM document_chunks WHERE document_id = $1
"""


async def source_for(conn, doc) -> Source:
    """`doc` cần `id`, `doc_type`, `image_path`."""
    if doc["doc_type"] in CHUNK_DOC_TYPES:
        r = await conn.fetchrow(_CORPUS_SQL, doc["id"])
        if r["n"]:
            return Source("updating" if r["n_null"] else "corpus", None)
    if file_kind(doc["doc_type"], doc["image_path"]) is None:
        return Source("unsupported", "link" if doc["doc_type"] == "link" else "format")
    return Source("read", None)


# ── SQL ──────────────────────────────────────────────────────────────────────────────────────────

_DAU_NGAY = f"date_trunc('day', now() AT TIME ZONE '{MUI_GIO}') AT TIME ZONE '{MUI_GIO}'"

_CON_SONG = "EXISTS (SELECT 1 FROM documents d WHERE d.id = r.document_id AND d.deleted_at IS NULL)"

_READ_ROW_SQL = """
SELECT r.status, r.error_code, r.page_count, r.updated_at, r.active_extraction_id,
       (r.updated_at < now() - $2::interval) AS retry_due,
       e.pages_skipped, (e.stats->>'truncated')::boolean AS truncated
FROM document_reads r
LEFT JOIN document_read_extractions e ON e.id = r.active_extraction_id
WHERE r.document_id = $1
"""

_USER_TODAY_SQL = f"SELECT count(*)::int FROM document_reads WHERE requested_by = $1 AND created_at >= {_DAU_NGAY}"

_INSERT_READ_SQL = """
INSERT INTO document_reads (document_id, status, requested_by) VALUES ($1, 'queued', $2)
ON CONFLICT (document_id) DO NOTHING
RETURNING document_id
"""

_REQUEUE_SQL = f"""
UPDATE document_reads r SET status = 'queued', error_code = NULL, updated_at = clock_timestamp()
WHERE r.document_id = $1 AND r.status = 'failed' AND NOT (r.error_code = ANY($2::text[]))
  AND r.updated_at < now() - $3::interval AND {_CON_SONG}
RETURNING r.document_id
"""

_CLAIM_SQL = f"""
UPDATE document_reads r SET status = 'extracting', error_code = NULL, updated_at = clock_timestamp()
WHERE r.document_id = $1 AND {_CON_SONG}
  AND (r.status = 'queued' OR (r.status IN ('extracting', 'embedding') AND r.updated_at < now() - $2::interval))
RETURNING r.requested_by, r.updated_at
"""

_DOC_SQL = "SELECT id, doc_type, file_name, image_path FROM documents WHERE id = $1 AND deleted_at IS NULL"

_BEAT_SQL = f"""
UPDATE document_reads r SET updated_at = clock_timestamp(), status = coalesce($3, r.status)
WHERE r.document_id = $1 AND r.updated_at = $2 AND {_CON_SONG}
RETURNING r.updated_at
"""

_NEW_EXTRACTION_SQL = """
INSERT INTO document_read_extractions (document_id, version, extractor_version, chunker_version)
SELECT $1, coalesce(max(version), 0) + 1, $2, $3 FROM document_read_extractions WHERE document_id = $1
RETURNING id, version
"""

_EXTRACTION_STATS_SQL = """
UPDATE document_read_extractions
SET pages_text_layer = $2, pages_vision = $3, pages_skipped = $4, total_chars = $5, n_chunks = $6, stats = $7::jsonb,
    merged_md = coalesce($8, merged_md)
WHERE id = $1
"""

_READY_SQL = f"""
UPDATE document_reads r
SET status = 'ready', error_code = NULL, active_extraction_id = $3, page_count = $4, updated_at = clock_timestamp()
WHERE r.document_id = $1 AND r.updated_at = $2 AND {_CON_SONG}
RETURNING r.document_id
"""

_FAILED_SQL = f"""
UPDATE document_reads r SET status = 'failed', error_code = $3, updated_at = clock_timestamp()
WHERE r.document_id = $1 AND r.updated_at = $2 AND {_CON_SONG}
"""

_INSERT_CHUNK_SQL = """
INSERT INTO document_read_chunks
  (extraction_id, document_id, chunk_index, content, page_from, page_to, heading_path, source,
   embedding, token_count, embedded_at, metadata)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9::vector, $10, now(), $11::jsonb)
"""

_STALE_SQL = f"""
SELECT r.document_id FROM document_reads r
WHERE {_CON_SONG}
  AND r.status IN ('queued', 'extracting', 'embedding')
  AND r.updated_at < now() - $1::interval
ORDER BY r.updated_at
"""

_VISION_TODAY_SQL = f"""
SELECT coalesce(sum(items), 0)::int FROM ai_usage
WHERE purpose = 'extract_document_read' AND created_at >= {_DAU_NGAY}
"""

_CORPUS_PAGES_SQL = """
SELECT max(p::int) + 1
FROM document_chunks ch, jsonb_array_elements_text(coalesce(ch.metadata->'pages', '[]'::jsonb)) p
WHERE ch.document_id = $1
"""


# ── Trạng thái ───────────────────────────────────────────────────────────────────────────────────


def _retry_after() -> timedelta:
    return timedelta(hours=RETRY_AFTER_H)


async def read_state(conn, doc, source: Optional[Source] = None) -> dict:
    """Trạng thái bản đọc cho API: `{status, source, page_count, reason, partial}`.

    `status`: `ready | updating | unsupported | none` (chưa ai mở) `| queued | extracting | embedding | failed`.
    `reason`: lý do `unsupported` (link | format), mã lỗi của `failed`, hoặc `user_day_cap` (do `request_read`).
    `partial`: bản đọc bỏ sót trang (trần vision, trang hỏng) hoặc bị cắt ở trần ký tự."""
    source = source or await source_for(conn, doc)
    if source.kind == "corpus":
        pages = await conn.fetchval(_CORPUS_PAGES_SQL, doc["id"])
        return {"status": "ready", "source": "corpus", "page_count": pages, "reason": None, "partial": False}
    if source.kind == "updating":
        return {"status": "updating", "source": "corpus", "page_count": None, "reason": None, "partial": False}
    if source.kind == "unsupported":
        return {"status": "unsupported", "source": None, "page_count": None, "reason": source.reason,
                "partial": False}
    r = await conn.fetchrow(_READ_ROW_SQL, doc["id"], _retry_after())
    if r is None:
        return {"status": "none", "source": "read", "page_count": None, "reason": None, "partial": False}
    return {
        "status": r["status"], "source": "read", "page_count": r["page_count"],
        "reason": r["error_code"] if r["status"] == "failed" else None,
        "partial": r["status"] == "ready" and bool(r["pages_skipped"] or r["truncated"]),
    }


async def request_read(conn, doc, user_id: UUID) -> tuple[dict, bool]:
    """Người đăng nhập mở panel → (trạng thái, có cần xếp `process_safe` không). Idempotent.

    Chưa có bản đọc: kiểm trần tài liệu mới mỗi người mỗi ngày rồi tạo dòng `queued`. Bản đọc lỗi thử lại được và
    đã quá `RETRY_AFTER_H`: đưa lại về `queued`. Bản đọc đang chạy: trả `True` để lượt kẹt (backend vừa restart)
    được chạy lại ngay; `process_safe` tự bỏ qua nếu lượt kia còn sống."""
    source = await source_for(conn, doc)
    if source.kind != "read":
        return await read_state(conn, doc, source), False

    async with conn.transaction():
        # Khoá theo người: hai tài liệu mở cùng lúc không cùng lọt qua trần ngày.
        await conn.execute("SELECT pg_advisory_xact_lock(hashtext('document_read_user:' || $1::text))",
                           str(user_id))
        row = await conn.fetchrow(_READ_ROW_SQL, doc["id"], _retry_after())
        if row is None:
            if await conn.fetchval(_USER_TODAY_SQL, user_id) >= TRIGGERS_PER_USER_DAY:
                state = await read_state(conn, doc, source)
                return {**state, "reason": "user_day_cap"}, False
            await conn.execute(_INSERT_READ_SQL, doc["id"], user_id)
        elif row["status"] == "failed" and row["error_code"] not in PERMANENT_ERRORS and row["retry_due"]:
            await conn.fetchval(_REQUEUE_SQL, doc["id"], list(PERMANENT_ERRORS), _retry_after())
    state = await read_state(conn, doc, source)
    return state, state["status"] in ("queued", "extracting", "embedding")


# ── Lease ────────────────────────────────────────────────────────────────────────────────────────


class _LeaseLost(Exception):
    """Tài liệu bị xoá, hoặc lượt chạy khác đã nhận bản đọc. Dừng im lặng."""


class _Lease:
    def __init__(self, pool, document_id: UUID, at):
        self.pool = pool
        self.document_id = document_id
        self.at = at

    async def beat(self, status: Optional[str] = None) -> bool:
        async with self.pool.acquire() as conn:
            at = await conn.fetchval(_BEAT_SQL, self.document_id, self.at, status)
        if at is None:
            return False
        self.at = at
        return True

    async def keep(self, status: Optional[str] = None) -> None:
        if not await self.beat(status):
            raise _LeaseLost()


class _Failed(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


# ── Đổi file ─────────────────────────────────────────────────────────────────────────────────────


def image_to_pdf(data: bytes) -> bytes:
    """Ảnh → PDF một trang (khung đầu nếu là GIF động). Hàm thuần."""
    from PIL import Image

    with Image.open(io.BytesIO(data)) as img:
        img.seek(0)
        rgb = img.convert("RGB")
    out = io.BytesIO()
    rgb.save(out, "PDF", resolution=150.0)
    return out.getvalue()


_NUL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _clean_text(s: str) -> str:
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    return _NUL_RE.sub("", s).strip()


def notebook_text(data: bytes) -> str:
    """Chữ của một Jupyter notebook: ô markdown giữ nguyên, ô code bọc rào ```; bỏ mọi output. Hàm thuần.

    JSON hỏng ⇒ `ValueError`."""
    nb = json.loads(data.decode("utf-8", errors="replace"))
    parts: list[str] = []
    for cell in nb.get("cells") or []:
        src = cell.get("source") or ""
        text = "".join(src) if isinstance(src, list) else str(src)
        text = text.strip()
        if not text:
            continue
        parts.append(f"```\n{text}\n```" if cell.get("cell_type") == "code" else text)
    return "\n\n".join(parts)


def text_pages(kind: str, data: bytes) -> tuple[list[tuple[int, str, str]], bool]:
    """File chữ → ("trang" cho `chunk_pages`, có bị cắt không): cả file là trang 1, cắt ở `MAX_CHARS`. Văn xuôi và
    notebook chia theo đoạn (cách chunker đối xử chữ vision), mã nguồn chia theo dòng (cách chunker đối xử text
    layer)."""
    if kind == "notebook":
        try:
            text = notebook_text(data)
        except ValueError:
            text = ""
    else:
        text = data.decode("utf-8", errors="replace")
    text = _clean_text(text)
    truncated = len(text) > MAX_CHARS
    text = text[:MAX_CHARS].strip()
    if not text:
        return [], False
    return [(1, text, "text_layer" if kind == "code" else "vision")], truncated


def strip_text_pages(file_name: str, chunks: list[dict]) -> list[dict]:
    """Chunk của file chữ không có trang: bỏ "tr. 1" khỏi dòng ngữ cảnh, để trang NULL, nguồn `text_file`."""
    out = []
    for c in chunks:
        old = "[" + " · ".join(p for p in (file_name, "tr. 1", c["heading_path"]) if p) + "]"
        new = "[" + " · ".join(p for p in (file_name, c["heading_path"]) if p) + "]"
        content = new + c["content"][len(old):] if c["content"].startswith(old) else c["content"]
        out.append({**c, "content": content, "page_from": None, "page_to": None, "source": "text_file"})
    return out


async def _load_pdf(kind: str, data: bytes, file_name: str, ext: str) -> bytes:
    if kind == "pdf":
        return data
    if kind == "image":
        try:
            return await asyncio.to_thread(image_to_pdf, data)
        except Exception as e:  # noqa: BLE001 — ảnh hỏng
            logger.warning("document_reader.image_failed: %s", e)
            raise _Failed("convert_failed") from e
    pdf = await convert.office_to_pdf(data, f"{file_name}{ext}")
    if pdf is None:
        raise _Failed("convert_failed")
    return pdf


# ── Các bước ─────────────────────────────────────────────────────────────────────────────────────


def _vision_meter(pool, user_id: Optional[UUID], document_id: UUID) -> pdf_vision.VisionMeter:
    async def used_today() -> int:
        async with pool.acquire() as conn:
            return await conn.fetchval(_VISION_TODAY_SQL)

    async def record(model: str, usage) -> None:
        await ai_usage.record_document_read_vision(model, usage, user_id, document_id)

    return pdf_vision.VisionMeter(f"document={document_id}", used_today, VISION_PAGES_GLOBAL_DAY, record)


async def _embed(pool, chunks: list[dict], user_id: Optional[UUID], document_id: UUID, lease: _Lease) -> list:
    results = []
    for i in range(0, len(chunks), EMBED_BATCH):
        batch = chunks[i:i + EMBED_BATCH]
        texts = [c["content"] for c in batch]
        try:
            got = await embed_worker._embed_with_retry(texts)
        except Exception as e:  # noqa: BLE001 — LlmFailure sau khi đã thử lại, hoặc vector lệch số
            logger.warning("document_reader.embed_failed document=%s lo=%d: %s", document_id, i, e)
            raise _Failed("embed_failed") from e
        if got is None:
            logger.warning("document_reader.embed_failed document=%s: chưa cấu hình GEMINI_API_KEY", document_id)
            raise _Failed("embed_failed")
        # Ghi sổ TRƯỚC bước ghi vector: Google đã tính tiền lô này dù về sau có hỏng.
        await ai_usage.record_document_read_embedding(
            pool, EMBED_MODEL, user_id, document_id, len(batch), sum(len(t) for t in texts),
        )
        results += got
        await lease.keep()
    return results


async def _run(pool, doc_id: UUID, user_id: Optional[UUID], lease: _Lease, extraction_id: UUID,
               stats: dict) -> None:
    async with pool.acquire() as conn:
        doc = await conn.fetchrow(_DOC_SQL, doc_id)
    if doc is None:
        raise _LeaseLost()
    kind = file_kind(doc["doc_type"], doc["image_path"])
    if kind is None:
        raise _Failed("unsupported")
    path = UPLOADS_DIR / doc["image_path"]
    try:
        data = await asyncio.to_thread(path.read_bytes)
    except OSError as e:
        raise _Failed("file_missing") from e
    file_name = doc["file_name"] or "Tài liệu"

    md: Optional[str] = None
    page_count: Optional[int] = None
    if kind in ("prose", "code", "notebook"):
        pages, stats["truncated"] = text_pages(kind, data)
        stats["total_chars"] = sum(len(t) for _, t, _ in pages)
        md = pages[0][1] if pages else ""
        chunks = strip_text_pages(file_name, attachment_chunking.chunk_pages(file_name, pages))
    else:
        pdf = await _load_pdf(kind, data, file_name, Path(doc["image_path"]).suffix.lower())
        await lease.keep()
        text_layer = await asyncio.to_thread(pdf_extract.read_text_layer, pdf)
        page_count = stats["pages"] = len(text_layer)
        await lease.keep()

        skipped = stats["skipped"]
        vision_pages: dict[int, str] = {}
        wanted = pdf_extract.pick_vision_pages(text_layer, skipped, max_chars=MAX_CHARS, max_pages=VISION_MAX_PAGES)
        if wanted:
            vr = await pdf_vision.read_pages(pool, pdf, wanted, user_id=user_id, attachment_id=None,
                                             heartbeat=lease.beat, meter=_vision_meter(pool, user_id, doc_id))
            for reason, ps in vr.skipped.items():
                skipped[reason] += ps
            stats["vision_models"] = vr.models
            if vr.lease_lost:
                raise _LeaseLost()
            vision_pages = vr.pages

        pages, truncated = pdf_extract.merge(text_layer, vision_pages, max_chars=MAX_CHARS)
        pdf_extract.note_merge(stats, pages, truncated)
        md = pdf_extract.merged_md(pages)
        chunks = attachment_chunking.chunk_pages(file_name, pages)

    if not chunks:
        raise _Failed(pdf_extract.no_text_code(stats["skipped"]))
    stats["n_chunks"] = len(chunks)

    await lease.keep("embedding")
    vectors = await _embed(pool, chunks, user_id, doc_id, lease)

    async with pool.acquire() as conn:
        async with conn.transaction():
            if await conn.fetchval(_READY_SQL, doc_id, lease.at, extraction_id, page_count) is None:
                raise _LeaseLost()
            await conn.executemany(_INSERT_CHUNK_SQL, [
                (extraction_id, doc_id, c["chunk_index"], c["content"], c["page_from"], c["page_to"],
                 c["heading_path"], c["source"], vec_literal(v.values), v.token_count,
                 json.dumps(c["metadata"], ensure_ascii=False))
                for c, v in zip(chunks, vectors)
            ])
            await conn.execute(_EXTRACTION_STATS_SQL, extraction_id, *pdf_extract.stats_columns(stats), md)


async def _save_stats(pool, extraction_id: UUID, stats: dict) -> None:
    async with pool.acquire() as conn:
        await conn.execute(_EXTRACTION_STATS_SQL, extraction_id, *pdf_extract.stats_columns(stats), None)


async def process(document_id: UUID) -> Optional[UUID]:
    """Một lượt đọc. Không claim được (đang chạy ở lượt khác, đã xong, đã xoá) thì về ngay.

    Trả người kích hoạt khi bản đọc thành `ready` (để nơi gọi sinh tóm tắt tiếp), không thì None."""
    pool = get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(_CLAIM_SQL, document_id, timedelta(minutes=STALE_AFTER_MIN))
        if row is None:
            return None
        ext = await conn.fetchrow(_NEW_EXTRACTION_SQL, document_id, attachment_text.EXTRACTOR_VERSION,
                                  attachment_chunking.CHUNKER_VERSION)
    user_id = row["requested_by"]
    lease = _Lease(pool, document_id, row["updated_at"])
    stats = pdf_extract.new_stats(0)
    try:
        await _run(pool, document_id, user_id, lease, ext["id"], stats)
    except _LeaseLost:
        stats["error"] = "lease_lost"
        await _save_stats(pool, ext["id"], stats)
        logger.info("document_reader.lease_lost document=%s", document_id)
        return None
    except _Failed as e:
        code = e.code
    except Exception:  # noqa: BLE001 — lỗi bất ngờ cũng thành `failed`, không để kẹt ở extracting
        logger.exception("document_reader.unexpected document=%s", document_id)
        code = "embed_failed" if stats["n_chunks"] else "extract_failed"
    else:
        logger.info("document_reader.ready document=%s chunks=%d vision=%d skipped=%d", document_id,
                    stats["n_chunks"], stats["pages_vision"], stats["pages_skipped"])
        return user_id
    stats["error"] = code
    await _save_stats(pool, ext["id"], stats)
    async with pool.acquire() as conn:
        await conn.execute(_FAILED_SQL, document_id, lease.at, code)
    logger.info("document_reader.failed document=%s code=%s", document_id, code)
    return None


async def process_safe(document_id) -> None:
    """Wrapper cho `BackgroundTasks` và quét nền: KHÔNG BAO GIỜ ném lỗi ra ngoài. Đọc xong thì sinh tóm tắt."""
    from . import document_study

    did = UUID(str(document_id))
    if did in _inflight:
        return
    _inflight.add(did)
    ready = False
    user_id = None
    try:
        async with _semaphore():
            user_id = await process(did)
            ready = user_id is not None
    except Exception:
        logger.exception("document_reader.process_safe document=%s: lỗi ngoài dự kiến (đã bị nuốt)", did)
    finally:
        _inflight.discard(did)
    if ready:
        await document_study.ensure_study_safe(did, user_id)


# ── Đoạn cho chat và tóm tắt ─────────────────────────────────────────────────────────────────────

# `document_id AS attachment_id`: `attachment_context.select_chunks` khoá đoạn theo cặp (attachment_id,
# chunk_index). Chỉ điểm và độ dài, không kéo `content`.
_SCORE_READ_SQL = """
SELECT ch.id, ch.document_id AS attachment_id, ch.chunk_index, length(ch.content) AS n_chars,
       1 - (ch.embedding <=> $2::vector) AS score
FROM document_read_chunks ch
JOIN document_reads r ON r.document_id = ch.document_id AND ch.extraction_id = r.active_extraction_id
WHERE ch.document_id = $1 AND r.status = 'ready'
ORDER BY ch.chunk_index
"""

_SCORE_CORPUS_SQL = """
SELECT id, document_id AS attachment_id, chunk_index, length(content) AS n_chars,
       1 - (embedding <=> $2::vector) AS score
FROM document_chunks
WHERE document_id = $1 AND embedding IS NOT NULL
ORDER BY chunk_index
"""

_CONTENT_READ_SQL = """
SELECT id, chunk_index, content, page_from, page_to, heading_path, extraction_id
FROM document_read_chunks WHERE id = ANY($1::uuid[])
"""

# Trang kho nằm ở `metadata.pages`, đếm từ 0 (page_idx của MinerU).
_CONTENT_CORPUS_SQL = """
SELECT id, chunk_index, content,
       (SELECT min(p::int) + 1 FROM jsonb_array_elements_text(coalesce(metadata->'pages', '[]'::jsonb)) p) AS page_from,
       (SELECT max(p::int) + 1 FROM jsonb_array_elements_text(coalesce(metadata->'pages', '[]'::jsonb)) p) AS page_to,
       nullif(concat_ws(' > ', nullif(metadata->>'section', ''), nullif(metadata->>'bai_label', '')), '') AS heading_path,
       NULL::uuid AS extraction_id
FROM document_chunks WHERE id = ANY($1::uuid[])
"""

_ALL_READ_SQL = """
SELECT ch.id FROM document_read_chunks ch
JOIN document_reads r ON r.document_id = ch.document_id AND ch.extraction_id = r.active_extraction_id
WHERE ch.document_id = $1 AND r.status = 'ready'
ORDER BY ch.chunk_index
"""

_ALL_CORPUS_SQL = "SELECT id FROM document_chunks WHERE document_id = $1 ORDER BY chunk_index"


async def score_chunks(conn, document_id: UUID, source: str, vec_lit: str) -> list[dict]:
    """Mọi đoạn của nguồn `source` (corpus | read) theo thứ tự đọc, kèm điểm cosine với `vec_lit`."""
    sql = _SCORE_CORPUS_SQL if source == "corpus" else _SCORE_READ_SQL
    return [dict(r) for r in await conn.fetch(sql, document_id, vec_lit)]


async def load_chunks(conn, source: str, ids: list) -> list[dict]:
    """Nội dung các đoạn `ids`, giữ thứ tự `ids` → `[{chunk_index, content, page_from, page_to, heading_path,
    extraction_id}]`."""
    sql = _CONTENT_CORPUS_SQL if source == "corpus" else _CONTENT_READ_SQL
    by_id = {r["id"]: dict(r) for r in await conn.fetch(sql, ids)}
    out = []
    for i in ids:
        r = by_id.get(i)
        if r is not None:
            r.pop("id")
            out.append(r)
    return out


async def all_chunks(conn, document_id: UUID, source: str) -> list[dict]:
    """Mọi đoạn của nguồn theo thứ tự đọc, có nội dung (cho tóm tắt)."""
    sql = _ALL_CORPUS_SQL if source == "corpus" else _ALL_READ_SQL
    ids = [r["id"] for r in await conn.fetch(sql, document_id)]
    return await load_chunks(conn, source, ids) if ids else []


# ── Quét nền ─────────────────────────────────────────────────────────────────────────────────────


async def sweep_stale() -> int:
    """Chạy lại các bản đọc kẹt quá `STALE_AFTER_MIN` phút (kể cả `queued` mà chưa ai chạy)."""
    async with get_pool().acquire() as conn:
        rows = await conn.fetch(_STALE_SQL, timedelta(minutes=STALE_AFTER_MIN))
    ids = [r["document_id"] for r in rows if r["document_id"] not in _inflight]
    if ids:
        logger.info("document_reader.sweep_stale: %d tài liệu", len(ids))
        await asyncio.gather(*(process_safe(i) for i in ids))
    return len(ids)


async def _sweep_loop() -> None:
    await asyncio.sleep(SWEEP_FIRST_S)
    while True:
        try:
            await sweep_stale()
        except Exception:
            logger.exception("document_reader.sweep_loop: lỗi một vòng quét (tiếp tục vòng sau)")
        await asyncio.sleep(SWEEP_EVERY_S)


def start() -> list[asyncio.Task]:
    reset_state()
    return [asyncio.create_task(_sweep_loop(), name="document-read-sweep-loop")]


async def stop(tasks: list[asyncio.Task]) -> None:
    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
