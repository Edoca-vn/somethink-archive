"""
CLI: cắt chunk RAG cho nhiều tài liệu qua cổng sign-off (dry-run/batch/report). Logic dùng chung với
app/chunk_embed_trigger.py (tự động ngay sau sign-off) nằm ở app/chunking.py — file này chỉ còn
argparse + SELECT đa tài liệu + in báo cáo.

CỔNG: chỉ tài liệu đã sign-off và sign-off còn TƯƠI (reviewed_blocks_hash khớp md5(blocks::text)).
Doc re-OCR sau khi duyệt sẽ tự rớt khỏi cổng cho tới khi admin duyệt lại.

Idempotent: xoá + tạo lại toàn bộ chunk của từng doc trong 1 transaction (xem app/chunking.py).

Chạy TRONG container backend (thường KHÔNG cần nữa — chunk giờ tự chạy sau signoff; script này còn lại
cho debug/backfill thủ công):
    python -m scripts.chunk_documents [--dry-run] [--limit N] [--doc <uuid>]
"""

import argparse
import asyncio
import sys
import time
from uuid import UUID

import asyncpg

from app.chunking import CHUNK_DOC_TYPES, SHORT_CONTENT, NoBoundariesError, chunk_document
from app.config import DATABASE_URL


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

    ap = argparse.ArgumentParser(description="Cắt chunk RAG theo bài (1 bài = 1 chunk), chưa embed.")
    ap.add_argument("--dry-run", action="store_true", help="In chunk ra màn hình, KHÔNG ghi DB.")
    ap.add_argument("--limit", type=int, default=None, help="Chỉ xử lý N tài liệu đầu (chạy thử).")
    ap.add_argument("--doc", default=None, help="Chỉ chunk 1 tài liệu (UUID).")
    args = ap.parse_args()

    conn = await asyncpg.connect(DATABASE_URL)

    # CỔNG: đã sign-off VÀ sign-off còn tươi (blocks chưa đổi kể từ lúc duyệt). Metadata course/exam
    # đầy đủ được app.chunking._fetch_doc_meta nạp lại per-doc — ở đây chỉ cần đủ để log tiến độ.
    rows = await conn.fetch(
        """
        SELECT d.id, d.file_name, c.name AS course_name
        FROM documents d
        JOIN document_content dc ON dc.document_id = d.id
        JOIN courses c           ON c.id = d.course_id
        WHERE d.deleted_at IS NULL
          AND d.doc_type = ANY($2::text[])
          AND dc.reviewed_at IS NOT NULL
          AND dc.reviewed_blocks_hash = md5(dc.blocks::text)
          AND ($1::uuid IS NULL OR d.id = $1)
        ORDER BY d.id
        """,
        UUID(args.doc) if args.doc else None,
        CHUNK_DOC_TYPES,
    )
    if args.limit is not None:
        rows = rows[: args.limit]

    total = len(rows)
    log(f"[{_ts()}] Tài liệu qua cổng (loại {'/'.join(CHUNK_DOC_TYPES)}, đã sign-off, "
        f"hash còn tươi): {total}")
    log("           (doc chưa duyệt hoặc re-OCR sau khi duyệt sẽ KHÔNG được chunk)")
    if args.dry_run:
        log(">>> DRY-RUN: KHÔNG ghi DB <<<")

    docs = chunks_total = errors = no_bai = 0
    short: list[tuple] = []
    long_: list[tuple] = []
    front_dropped: list[tuple] = []
    bai_dropped: list[tuple] = []

    for idx, row in enumerate(rows, 1):
        doc_id = row["id"]
        log(f"[{idx}/{total}] {_ts()} {row['file_name']}  ({row['course_name']})")
        try:
            outcome = await chunk_document(conn, doc_id, dry_run=args.dry_run)
        except NoBoundariesError:
            no_bai += 1
            log("    ✗ KHÔNG có ranh giới bài non-stale → bỏ qua (admin cần tách bài + sign-off lại)")
            continue
        except Exception as e:  # noqa: BLE001
            errors += 1
            log(f"    ✗ lỗi: {e}")
            continue

        if outcome.orphan_boundaries:
            log(f"    ⚠ {outcome.orphan_boundaries} ranh giới trỏ vào block đã bỏ → KHÔNG cắt tại đó")
        if not outcome.chunks:
            log("    ⚠ MỌI cụm đều bị đánh dấu bỏ → tài liệu này sẽ có 0 chunk")

        if outcome.front_matter_preview:
            front_dropped.append((row["file_name"], outcome.front_matter_preview))

        for n_items, txt in outcome.dropped_groups:
            log(f"    ⊘ bỏ {n_items} item: {txt or '(không có text)'}")
            bai_dropped.append((row["file_name"], n_items, txt))

        for ch in outcome.chunks:
            flag_txt = (
                "  ⚠ NGẮN BẤT THƯỜNG" if ch.flag == "short"
                else "  ⚠ DÀI BẤT THƯỜNG" if ch.flag == "long"
                else ""
            )
            if ch.flag == "short":
                short.append((row["file_name"], ch.label, ch.n_chars))
            elif ch.flag == "long":
                long_.append((row["file_name"], ch.label, ch.n_chars))
            overlap_txt = f"  ↩ +{ch.n_overlap_items} item chồng lấn từ mảnh trước" if ch.n_overlap_items else ""
            log(f"    ↳ #{ch.chunk_index} {ch.label!r} {ch.n_chars} ký tự, {ch.n_images} ảnh{flag_txt}{overlap_txt}")
            if args.dry_run:
                log("      " + ch.content_preview.replace("\n", "\n      "))

        docs += 1
        chunks_total += len(outcome.chunks)
        log(f"    ✓ {len(outcome.chunks)} chunk  (docs={docs} chunks={chunks_total} lỗi={errors})")

    await conn.close()

    log()
    log("===== TỔNG KẾT =====")
    log(f"Tài liệu chunk thành công : {docs}/{total}")
    log(f"Tổng số chunk             : {chunks_total}")
    log(f"Cụm bị bỏ (không chunk)   : {len(bai_dropped)}")
    log(f"Không có ranh giới bài    : {no_bai}")
    log(f"Lỗi                       : {errors}")
    if short:
        log()
        log(f"⚠ Chunk NGẮN BẤT THƯỜNG (<{SHORT_CONTENT} ký tự) — kiểm tra lại:")
        for f, label, n in short:
            log(f"  - {f} | {label} | {n} ký tự")
    if long_:
        log()
        log("⚠ Chunk DÀI BẤT THƯỜNG — với slide là dấu hiệu MỘT TRANG đã vượt trần, xem lại tiêu đề "
            "slide có bị MinerU bỏ sót không:")
        for f, label, n in long_:
            log(f"  - {f} | {label} | {n} ký tự")
    if front_dropped:
        log()
        log("Front-matter đã BỎ (phải là header đề — nếu thấy đề bài thật ở đây là admin thiếu mốc bài):")
        for f, txt in front_dropped:
            log(f"  - {f}: {txt}")
    if bai_dropped:
        log()
        log("Cụm ĐÃ BỎ (admin đánh dấu — phải là header/footer/số trang, thấy đề bài thật là đánh nhầm):")
        for f, n, txt in bai_dropped:
            log(f"  - {f} ({n} item): {txt}")
    if args.dry_run:
        log()
        log(">>> DRY-RUN: chưa ghi gì. Bỏ --dry-run để ghi thật. <<<")


# Guard BẮT BUỘC (các script khác trong thư mục này đều có): thiếu nó thì chỉ cần `import` module là
# đã chạy cả job — argparse nuốt sys.argv của tiến trình gọi và asyncio.run() nối thẳng vào DB.
if __name__ == "__main__":
    asyncio.run(main())
