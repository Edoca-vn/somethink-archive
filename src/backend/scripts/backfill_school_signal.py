"""
Backfill/report tín hiệu "header trường" (school_match/school_match_score/school_header_snippet trên
document_ocr) cho các document 'exam' đã OCR toàn văn xong TRƯỚC KHI tính năng này tồn tại — xem
migrations/local_054_exam_school_signal.sql, app/school_check.py, app/ocr_trigger.py::claim_and_run (nơi
tính năng này chạy tự động cho document MỚI từ giờ trở đi; script này chỉ cần chạy 1 lần cho phần cũ).

Chạy từ thư mục src/backend/:
    python -m scripts.backfill_school_signal                 # ghi school_match/score/snippet
    python -m scripts.backfill_school_signal --report-only   # KHÔNG ghi gì — in MỌI đề kèm nhãn/điểm/
                                                                 snippet để soi bằng mắt trước khi chỉnh
                                                                 school_check.MATCH_THRESHOLD/HUS_ANCHORS
                                                                 (xem mục Calibration trong plan)

Idempotent (chế độ ghi): gọi record_school_check cho từng document, ghi đè an toàn nếu chạy lại.
"""

import argparse
import asyncio

import asyncpg

from app.config import DATABASE_URL
from app.school_check import classify_school, record_school_check


async def _write_mode(conn: asyncpg.Connection) -> None:
    rows = await conn.fetch(
        """
        SELECT d.id FROM documents d
          JOIN document_content dc ON dc.document_id = d.id
         WHERE d.doc_type = 'exam' AND d.deleted_at IS NULL AND d.content_ocr_status = 'done'
         ORDER BY d.uploaded_at ASC
        """
    )
    counts = {"hus": 0, "other": 0, "unclear": 0}
    for row in rows:
        result = await classify_school(conn, row["id"])
        await record_school_check(conn, row["id"])
        if result is not None:
            counts[result[0]] += 1
    print(f"school signal backfilled: {len(rows)} đề xét — hus={counts['hus']}, "
          f"other={counts['other']}, unclear={counts['unclear']}")


async def _report_mode(conn: asyncpg.Connection) -> None:
    rows = await conn.fetch(
        """
        SELECT d.id, d.file_name FROM documents d
          JOIN document_content dc ON dc.document_id = d.id
         WHERE d.doc_type = 'exam' AND d.deleted_at IS NULL AND d.content_ocr_status = 'done'
         ORDER BY d.uploaded_at ASC
        """
    )
    results = []
    counts = {"hus": 0, "other": 0, "unclear": 0}
    for row in rows:
        result = await classify_school(conn, row["id"])
        if result is None:
            continue
        label, score, snippet = result
        counts[label] += 1
        results.append((label, score or 0.0, row["file_name"], row["id"], snippet))

    # 'other' trước (đáng để mắt nhất), rồi 'unclear', rồi 'hus' — trong mỗi nhóm sắp điểm TĂNG dần
    # (ca sát ngưỡng/borderline nổi lên đầu, dễ soi tay nhất).
    order = {"other": 0, "unclear": 1, "hus": 2}
    results.sort(key=lambda r: (order[r[0]], r[1]))

    print(f"{len(results)} đề xét — hus={counts['hus']}, other={counts['other']}, unclear={counts['unclear']}\n")
    for label, score, file_name, doc_id, snippet in results:
        print(f"  [{label:7s}] score={score:.3f}  {file_name!r} ({doc_id})")
        if snippet:
            print(f"            snippet: {snippet!r}")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report-only", action="store_true",
                         help="Không ghi DB — in mọi đề kèm nhãn/điểm/snippet để chọn ngưỡng.")
    args = parser.parse_args()

    conn = await asyncpg.connect(DATABASE_URL)
    try:
        if args.report_only:
            await _report_mode(conn)
        else:
            await _write_mode(conn)
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
