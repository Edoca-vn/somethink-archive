"""
Backfill content_hash cho các document chưa có (sha256 toàn bộ bytes file trên đĩa).

Chạy từ thư mục src/backend/:
    python -m scripts.backfill_content_hash

Idempotent: chỉ xử lý document có content_hash IS NULL và file còn tồn tại trên đĩa.
content_hash là khóa "trùng khít" dùng để auto-ẩn tài liệu trùng (xem app/routes/documents.py).
"""

import asyncio
import hashlib

import asyncpg

from app.config import DATABASE_URL, UPLOADS_DIR


async def main() -> None:
    conn = await asyncpg.connect(DATABASE_URL)

    # image_path IS NOT NULL: bỏ qua tài liệu không có tệp trên đĩa (vd doc_type 'link') — không có bytes để băm.
    rows = await conn.fetch(
        "SELECT id, image_path FROM documents WHERE content_hash IS NULL AND image_path IS NOT NULL"
    )

    updated = 0
    missing = 0
    for row in rows:
        if not row["image_path"]:
            missing += 1
            continue
        path = UPLOADS_DIR / row["image_path"]
        if not path.is_file():
            missing += 1
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        await conn.execute(
            "UPDATE documents SET content_hash = $1 WHERE id = $2",
            digest, row["id"],
        )
        updated += 1

    await conn.close()
    print(f"content_hash backfilled: {updated} updated, {missing} missing files")


if __name__ == "__main__":
    asyncio.run(main())
