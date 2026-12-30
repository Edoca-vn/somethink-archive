"""
Xử lý nền một PDF đính kèm chat (Plan B, B3): lớp chữ → vision cho trang scan → ghép → chunk → embed → `ready`.

Luồng một file (route upload xếp `process_safe` vào FastAPI `BackgroundTasks`, nếp của `chunk_embed_trigger`):

    chờ semaphore `PROCESS_CONCURRENCY` (file vẫn `uploaded`)
    claim: uploaded → extracting, lease = updated_at
    INSERT extraction phiên bản N (giữ chỗ thư mục v<N>/)
    lớp chữ từng trang                            → v<N>/text_layer.json
    trang không đạt → vision, kiểm trần mỗi vòng  → v<N>/vision.json
    ghép trang, cắt ở trần ký tự                  → v<N>/merged.md
    chunk → embedding → embed lô `EMBED_BATCH`    → v<N>/chunks.json
    MỘT transaction: kiểm lease, INSERT chunk kèm vector, ghi stats, file → ready

🚨 LEASE THEO `updated_at`. Claim trả `updated_at`; mỗi heartbeat (sau lớp chữ, sau mỗi vòng vision, mỗi lô embed,
khi đổi trạng thái) là một UPDATE có điều kiện `updated_at = <lease>` và file lẫn hội thoại chưa xoá. Không khớp
nghĩa là mất lease, lượt chạy dừng im lặng, không ghi gì thêm vào file. Hai đường làm mất lease:
  · người dùng xoá file (B2 `_XOA_SQL` đổi `updated_at`) hoặc xoá hội thoại ⇒ dừng luôn phần việc tốn tiền;
  · lượt chạy kẹt quá `STALE_AFTER_MIN` bị quét nền nhận lại.

Mỗi lượt chạy một dòng extraction. Lượt hỏng giữ dòng của nó (`stats.error`), `active_extraction_id` chỉ đổi khi
lượt chạy thành công. File lỗi KHÔNG tự thử lại (đã chốt): người dùng xoá rồi gửi lại. Ngoại lệ duy nhất là file
kẹt vì backend restart giữa chừng: quét nền (`start()`, lần đầu sau `SWEEP_FIRST_S`, rồi mỗi `SWEEP_EVERY_S`) nhặt
file chưa xoá đứng ở uploaded/extracting/embedding quá `STALE_AFTER_MIN` phút.

`_inflight` chặn một file bị xếp hàng hai lần trong cùng tiến trình. Backend chạy đúng một tiến trình
(`entrypoint.sh`); nhiều tiến trình thì claim trong DB vẫn đảm bảo chỉ một lượt chạy thật.
"""

import asyncio
import json
import logging
import os
from datetime import timedelta
from pathlib import Path
from typing import Optional
from uuid import UUID

from . import ai_usage, attachment_chunking, attachment_text, embed_worker, pdf_extract, pdf_vision
from .chat_attachments import ORIGINAL_NAME
from .config import CHAT_UPLOADS_DIR
from .db import get_pool
from .embedding import EMBED_MODEL, vec_literal

logger = logging.getLogger("app.attachment_pipeline")

# `or` để biến có mặt mà rỗng cũng về mặc định. Đọc qua thuộc tính module: test monkeypatch ở đây.
MAX_CHARS_PER_FILE = int(os.getenv("ATTACH_MAX_CHARS_PER_FILE") or "400000")
PROCESS_CONCURRENCY = int(os.getenv("ATTACH_PROCESS_CONCURRENCY") or "2")

STALE_AFTER_MIN = 10
SWEEP_FIRST_S = 60
SWEEP_EVERY_S = 300
EMBED_BATCH = 32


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
        _sem = asyncio.Semaphore(PROCESS_CONCURRENCY)
    return _sem


# ── SQL ──────────────────────────────────────────────────────────────────────────────────────────

_CON_SONG = """
  a.deleted_at IS NULL
  AND EXISTS (SELECT 1 FROM chat_conversations c WHERE c.id = a.conversation_id AND c.deleted_at IS NULL)
"""

# File mới nhận (`uploaded`), hoặc lượt chạy trước đã kẹt quá hạn. File đang chạy, `ready`, `failed` thì không.
_CLAIM_SQL = f"""
UPDATE chat_attachments a SET status = 'extracting', error_code = NULL, updated_at = clock_timestamp()
WHERE a.id = $1 AND {_CON_SONG}
  AND (a.status = 'uploaded' OR (a.status IN ('extracting', 'embedding') AND a.updated_at < now() - $2::interval))
RETURNING a.user_id, a.conversation_id, a.file_name, a.storage_dir, a.updated_at
"""

_BEAT_SQL = f"""
UPDATE chat_attachments a SET updated_at = clock_timestamp(), status = coalesce($3, a.status)
WHERE a.id = $1 AND a.updated_at = $2 AND {_CON_SONG}
RETURNING a.updated_at
"""

_NEW_EXTRACTION_SQL = """
INSERT INTO chat_attachment_extractions (attachment_id, version, extractor_version, chunker_version)
SELECT $1, coalesce(max(version), 0) + 1, $2, $3 FROM chat_attachment_extractions WHERE attachment_id = $1
RETURNING id, version
"""

_EXTRACTION_STATS_SQL = """
UPDATE chat_attachment_extractions
SET pages_text_layer = $2, pages_vision = $3, pages_skipped = $4, total_chars = $5, n_chunks = $6, stats = $7::jsonb
WHERE id = $1
"""

_READY_SQL = f"""
UPDATE chat_attachments a
SET status = 'ready', error_code = NULL, active_extraction_id = $3, updated_at = clock_timestamp()
WHERE a.id = $1 AND a.updated_at = $2 AND {_CON_SONG}
RETURNING a.id
"""

_FAILED_SQL = f"""
UPDATE chat_attachments a SET status = 'failed', error_code = $3, updated_at = clock_timestamp()
WHERE a.id = $1 AND a.updated_at = $2 AND {_CON_SONG}
"""

_INSERT_CHUNK_SQL = """
INSERT INTO chat_attachment_chunks
  (extraction_id, attachment_id, conversation_id, chunk_index, content, page_from, page_to, heading_path, source,
   embedding, token_count, embedded_at, metadata)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10::vector, $11, now(), $12::jsonb)
"""

_STALE_SQL = f"""
SELECT a.id FROM chat_attachments a
WHERE {_CON_SONG}
  AND a.status IN ('uploaded', 'extracting', 'embedding')
  AND a.updated_at < now() - $1::interval
ORDER BY a.updated_at
"""


# ── Lease ────────────────────────────────────────────────────────────────────────────────────────


class _LeaseLost(Exception):
    """File bị xoá, hội thoại bị xoá, hoặc lượt chạy khác đã nhận file. Dừng im lặng."""


class _Lease:
    def __init__(self, pool, attachment_id: UUID, at):
        self.pool = pool
        self.attachment_id = attachment_id
        self.at = at

    async def beat(self, status: Optional[str] = None) -> bool:
        """Gia hạn lease, đổi trạng thái nếu có. False ⇔ mất lease."""
        async with self.pool.acquire() as conn:
            at = await conn.fetchval(_BEAT_SQL, self.attachment_id, self.at, status)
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


# ── Các bước ─────────────────────────────────────────────────────────────────────────────────────


def _write_json(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


async def _embed(pool, chunks: list[dict], user_id: Optional[UUID], attachment_id: UUID, lease: _Lease) -> list:
    """Vector cho mọi chunk, hoặc `_Failed('embed_failed')`. Không ghi nửa chừng: chưa đủ vector thì chưa có gì vào DB."""
    results = []
    for i in range(0, len(chunks), EMBED_BATCH):
        batch = chunks[i:i + EMBED_BATCH]
        texts = [c["content"] for c in batch]
        try:
            got = await embed_worker._embed_with_retry(texts)
        except Exception as e:  # noqa: BLE001 — LlmFailure sau khi đã thử lại, hoặc vector lệch số
            logger.warning("attachment_pipeline.embed_failed attachment=%s lo=%d: %s", attachment_id, i, e)
            raise _Failed("embed_failed") from e
        if got is None:
            logger.warning("attachment_pipeline.embed_failed attachment=%s: chưa cấu hình GEMINI_API_KEY", attachment_id)
            raise _Failed("embed_failed")
        # Ghi sổ TRƯỚC bước ghi vector: Google đã tính tiền lô này dù về sau có hỏng.
        await ai_usage.record_attachment_embedding(
            pool, EMBED_MODEL, user_id, attachment_id, len(batch), sum(len(t) for t in texts),
        )
        results += got
        await lease.keep()
    return results


def _stats_args(extraction_id: UUID, stats: dict) -> tuple:
    return (extraction_id, *pdf_extract.stats_columns(stats))


async def _save_stats(pool, extraction_id: UUID, stats: dict) -> None:
    async with pool.acquire() as conn:
        await conn.execute(_EXTRACTION_STATS_SQL, *_stats_args(extraction_id, stats))


async def _run(pool, aid: UUID, row, lease: _Lease, extraction_id: UUID, vdir: Path, stats: dict) -> None:
    user_id = row["user_id"]
    data = await asyncio.to_thread((CHAT_UPLOADS_DIR / row["storage_dir"] / ORIGINAL_NAME).read_bytes)
    await asyncio.to_thread(vdir.mkdir, parents=True, exist_ok=True)

    text_layer = await asyncio.to_thread(pdf_extract.read_text_layer, data)
    stats["pages"] = len(text_layer)
    await asyncio.to_thread(_write_json, vdir / "text_layer.json", text_layer)
    await lease.keep()

    skipped = stats["skipped"]
    vision = {"models": [], "calls": [], "pages": {}}
    wanted = pdf_extract.pick_vision_pages(text_layer, skipped, max_chars=MAX_CHARS_PER_FILE,
                                           max_pages=pdf_vision.MAX_PAGES_PER_FILE)
    if wanted:
        vr = await pdf_vision.read_pages(pool, data, wanted, user_id=user_id, attachment_id=aid, heartbeat=lease.beat)
        for reason, pages in vr.skipped.items():
            skipped[reason] += pages
        stats["vision_models"] = vr.models
        vision = {"models": vr.models, "calls": vr.calls, "pages": vr.pages}
        if vr.lease_lost:
            await asyncio.to_thread(_write_json, vdir / "vision.json", vision)
            raise _LeaseLost()
    await asyncio.to_thread(_write_json, vdir / "vision.json", vision)
    vision_pages: dict[int, str] = vision["pages"]

    pages, truncated = pdf_extract.merge(text_layer, vision_pages, max_chars=MAX_CHARS_PER_FILE)
    pdf_extract.note_merge(stats, pages, truncated)
    await asyncio.to_thread((vdir / "merged.md").write_text, pdf_extract.merged_md(pages), encoding="utf-8")

    chunks = attachment_chunking.chunk_pages(row["file_name"], pages)
    if not chunks:
        raise _Failed(pdf_extract.no_text_code(skipped))
    stats["n_chunks"] = len(chunks)

    await lease.keep("embedding")
    vectors = await _embed(pool, chunks, user_id, aid, lease)
    await asyncio.to_thread(_write_json, vdir / "chunks.json", chunks)

    async with pool.acquire() as conn:
        async with conn.transaction():
            if await conn.fetchval(_READY_SQL, aid, lease.at, extraction_id) is None:
                raise _LeaseLost()
            await conn.executemany(_INSERT_CHUNK_SQL, [
                (extraction_id, aid, row["conversation_id"], c["chunk_index"], c["content"], c["page_from"],
                 c["page_to"], c["heading_path"], c["source"], vec_literal(v.values), v.token_count,
                 json.dumps(c["metadata"], ensure_ascii=False))
                for c, v in zip(chunks, vectors)
            ])
            await conn.execute(_EXTRACTION_STATS_SQL, *_stats_args(extraction_id, stats))


async def process(attachment_id: UUID) -> None:
    """Một lượt xử lý. Không claim được (đang chạy ở lượt khác, đã xong, đã xoá) thì về ngay."""
    pool = get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(_CLAIM_SQL, attachment_id, timedelta(minutes=STALE_AFTER_MIN))
        if row is None:
            return
        ext = await conn.fetchrow(_NEW_EXTRACTION_SQL, attachment_id, attachment_text.EXTRACTOR_VERSION,
                                  attachment_chunking.CHUNKER_VERSION)
    lease = _Lease(pool, attachment_id, row["updated_at"])
    vdir = CHAT_UPLOADS_DIR / row["storage_dir"] / f"v{ext['version']}"
    stats = pdf_extract.new_stats(0)
    try:
        await _run(pool, attachment_id, row, lease, ext["id"], vdir, stats)
    except _LeaseLost:
        stats["error"] = "lease_lost"
        await _save_stats(pool, ext["id"], stats)
        logger.info("attachment_pipeline.lease_lost attachment=%s", attachment_id)
        return
    except _Failed as e:
        code = e.code
    except Exception:  # noqa: BLE001 — lỗi bất ngờ cũng thành file `failed`, không để kẹt ở extracting
        logger.exception("attachment_pipeline.unexpected attachment=%s", attachment_id)
        code = "embed_failed" if stats["n_chunks"] else "extract_failed"
    else:
        logger.info("attachment_pipeline.ready attachment=%s chunks=%d vision=%d skipped=%d", attachment_id,
                    stats["n_chunks"], stats["pages_vision"], stats["pages_skipped"])
        return
    stats["error"] = code
    await _save_stats(pool, ext["id"], stats)
    async with pool.acquire() as conn:
        await conn.execute(_FAILED_SQL, attachment_id, lease.at, code)
    logger.info("attachment_pipeline.failed attachment=%s code=%s", attachment_id, code)


async def process_safe(attachment_id) -> None:
    """Wrapper cho `BackgroundTasks` và quét nền: KHÔNG BAO GIỜ ném lỗi ra ngoài (nếp `trigger_process_safe`)."""
    aid = UUID(str(attachment_id))
    if aid in _inflight:
        return
    _inflight.add(aid)
    try:
        async with _semaphore():
            await process(aid)
    except Exception:
        logger.exception("attachment_pipeline.process_safe attachment=%s: lỗi ngoài dự kiến (đã bị nuốt)", aid)
    finally:
        _inflight.discard(aid)


# ── Quét nền ─────────────────────────────────────────────────────────────────────────────────────


async def sweep_stale() -> int:
    """Xếp lại các file kẹt quá `STALE_AFTER_MIN` phút. Chạy chúng (trong trần semaphore) rồi mới trả số file."""
    async with get_pool().acquire() as conn:
        rows = await conn.fetch(_STALE_SQL, timedelta(minutes=STALE_AFTER_MIN))
    ids = [r["id"] for r in rows if r["id"] not in _inflight]
    if ids:
        logger.info("attachment_pipeline.sweep_stale: %d file", len(ids))
        await asyncio.gather(*(process_safe(i) for i in ids))
    return len(ids)


async def _sweep_loop() -> None:
    await asyncio.sleep(SWEEP_FIRST_S)
    while True:
        try:
            await sweep_stale()
        except Exception:
            logger.exception("attachment_pipeline.sweep_loop: lỗi một vòng quét (tiếp tục vòng sau)")
        await asyncio.sleep(SWEEP_EVERY_S)


def start() -> list[asyncio.Task]:
    reset_state()
    return [asyncio.create_task(_sweep_loop(), name="chat-attach-sweep-loop")]


async def stop(tasks: list[asyncio.Task]) -> None:
    """Huỷ + chờ task nền dừng hẳn, cùng lý do `chunk_embed_scheduler.stop`."""
    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
