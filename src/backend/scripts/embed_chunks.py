"""
CLI: embed worker chạy tay/batch (dry-run, report). Logic dùng chung với app/chunk_embed_trigger.py
(tự động ngay sau chunk) nằm ở app/embed_worker.py — file này chỉ còn argparse + preview dry-run + in
báo cáo.

Idempotent + resume: chunk đã có vector bị loại khỏi hàng đợi; chạy lại chỉ làm phần còn thiếu/lỗi.

Chạy TRONG container backend (có GEMINI_API_KEY + google-genai; thường KHÔNG cần nữa — embed giờ tự
chạy sau chunk; script này còn lại cho debug/backfill thủ công):
    python -m scripts.embed_chunks [--dry-run] [--batch N] [--limit N] [--doc <uuid>] [--sleep S]
"""

import argparse
import asyncio
import sys
import time
from uuid import UUID

import asyncpg

from app.config import DATABASE_URL
from app.embed_worker import embed_pending
from app.embedding import EMBED_MODEL


def log(msg: str = "") -> None:
    print(msg, flush=True)


def _ts() -> str:
    return time.strftime("%H:%M:%S")


async def main() -> None:
    # Log hiện NGAY từng dòng khi chạy qua docker exec (tránh buffer gom cuối).
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except Exception:  # noqa: BLE001
        pass

    ap = argparse.ArgumentParser(description="Embed worker (pha 2): điền document_chunks.embedding.")
    ap.add_argument("--dry-run", action="store_true", help="Liệt kê hàng đợi, KHÔNG gọi API (không tốn tiền).")
    ap.add_argument("--batch", type=int, default=32, help="Số chunk mỗi request embed (mặc định 32).")
    ap.add_argument("--limit", type=int, default=None, help="Chỉ xử lý N chunk đầu (chạy thử).")
    ap.add_argument("--doc", default=None, help="Chỉ embed chunk của 1 tài liệu (UUID).")
    ap.add_argument("--sleep", type=float, default=0.2, help="Giãn cách (giây) giữa các lô.")
    args = ap.parse_args()
    doc_id = UUID(args.doc) if args.doc else None

    # max_size=1: hành vi tuần tự y hệt 1 connection riêng của CLI cũ, nhưng dùng chung interface pool
    # với app/embed_worker.py::embed_pending (pool đó dùng chung với request HTTP đang chạy khi gọi từ
    # app/chunk_embed_trigger.py — ở đây không có gì tranh chấp nên 1 connection là đủ).
    pool = await asyncpg.create_pool(DATABASE_URL, min_size=1, max_size=1)

    if args.dry_run:
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT document_id, content
                FROM document_chunks
                WHERE embedding IS NULL AND ($1::uuid IS NULL OR document_id = $1)
                ORDER BY document_id, chunk_index
                """,
                doc_id,
            )
        if args.limit is not None:
            rows = rows[: args.limit]
        total = len(rows)
        n_docs = len({r["document_id"] for r in rows})
        log(f"[{_ts()}] Chunk chờ embed (embedding IS NULL): {total} / {n_docs} tài liệu"
            + (f"  (doc={args.doc})" if args.doc else ""))
        if not rows:
            log("Không có chunk nào chờ embed — xong.")
            await pool.close()
            return
        log(">>> DRY-RUN: KHÔNG gọi API, KHÔNG ghi DB <<<")
        for r in rows[:20]:
            head = (r["content"] or "").replace("\n", " ")[:80]
            log(f"    · {str(r['document_id'])[:8]}  {head}")
        if total > 20:
            log(f"    … và {total - 20} chunk nữa")
        log(f"\nSẽ gọi ~{(total + args.batch - 1) // args.batch} request (batch={args.batch}). Bỏ --dry-run để chạy thật.")
        await pool.close()
        return

    log(f"Model: {EMBED_MODEL} | batch={args.batch} | sleep={args.sleep}s")

    summary = await embed_pending(
        pool, doc_id=doc_id, batch=args.batch, limit=args.limit, sleep=args.sleep, on_progress=log,
    )

    await pool.close()

    if summary.total == 0:
        log("Không có chunk nào chờ embed — xong.")
        return

    log()
    log("===== TỔNG KẾT =====")
    log(f"Chunk đã embed  : {summary.embedded}/{summary.total}")
    log(f"Chunk còn lỗi   : {summary.errors}")
    log(f"Tài liệu done   : {summary.docs_done}   |   failed: {summary.docs_failed}")
    if summary.truncated:
        log(f"\n⚠ Chunk BỊ CẮT (truncated — bài vượt input limit, nên tách + re-chunk) ({len(summary.truncated)}):")
        for cid, did in summary.truncated:
            log(f"  chunk={cid}  doc={did}")
    if summary.failed:
        log(f"\n--- CHUNK CÒN LỖI — vẫn NULL, CHẠY LẠI LỆNH để làm tiếp ({len(summary.failed)}): ---")
        for cid, did, why in summary.failed:
            log(f"  chunk={cid}  doc={did}  — {why}")


if __name__ == "__main__":
    asyncio.run(main())
