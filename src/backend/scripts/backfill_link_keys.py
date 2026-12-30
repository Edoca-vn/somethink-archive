"""
Backfill KHOÁ LINK (documents.url_key, migration 072) cho link đăng TRƯỚC Đợt 19, rồi xếp cụm trùng cho
chúng — xem app/link_key.py và app/dedup.py::cluster_document. Link đăng từ Đợt 19 đã có khoá ngay lúc
upload (routes/documents.py::upload_document); script này chỉ cần chạy một lần cho phần cũ.

Chạy từ thư mục src/backend/:
    python -m scripts.backfill_link_keys --dry-run   # KHÔNG ghi gì — in khoá từng link và các nhóm cùng khoá
    python -m scripts.backfill_link_keys             # ghi khoá rồi xếp cụm

HAI LƯỢT ở chế độ ghi:
  1. Ghi `url_key` cho MỌI link, kể cả bản đã gỡ hay bị từ chối, trong MỘT transaction — cùng phạm vi mà
     bước khoá link của dedup đọc (không lọc deleted_at). Khoá tính bằng đúng hàm của đường upload;
     viết lại luật chuẩn hoá bằng SQL là hai bản trôi khỏi nhau.
  2. Gọi `dedup.cluster_document` cho từng link theo `uploaded_at`. Hàm đó lấy khoá gộp cụm dùng chung
     và tôn trọng `duplicate_decided_at`: cụm admin đã quyết tay không bị máy ghi đè.

Chạy lại lần thứ hai ra y hệt lần đầu: lượt 1 không còn gì để đổi, lượt 2 tất định vì `gop_cum` luôn
chọn bản nộp sớm nhất làm đầu cụm.
"""

import argparse
import asyncio
from collections import defaultdict

import asyncpg

from app.config import DATABASE_URL
from app.dedup import cluster_document
from app.link_key import link_key

_LINKS_SQL = """
SELECT id, url, url_key, uploaded_at, approval_status, (deleted_at IS NOT NULL) AS removed,
       duplicate_group_id
  FROM documents
 WHERE doc_type = 'link'
 ORDER BY uploaded_at, id
"""


def _describe(row) -> str:
    state = row["approval_status"] + (", đã gỡ" if row["removed"] else "")
    return f"{str(row['id'])[:8]} ({state})"


async def _dry_run(conn: asyncpg.Connection) -> None:
    rows = await conn.fetch(_LINKS_SQL)
    groups: dict[str, list] = defaultdict(list)
    changed = 0
    for row in rows:
        key = link_key(row["url"])
        if key != row["url_key"]:
            changed += 1
        if key:
            groups[key].append(row)
        print(f"{_describe(row):<32} {key or '(không có khoá)'}")

    shared = {key: members for key, members in groups.items() if len(members) > 1}
    print(f"\n{len(rows)} link, {changed} khoá sẽ được ghi mới hoặc đổi.")
    print(f"{len(shared)} nhóm cùng khoá (từ 2 link trở lên):")
    for key, members in shared.items():
        print(f"  {key}")
        for row in members:
            print(f"    {_describe(row)}  {row['url']}")


async def _write(conn: asyncpg.Connection) -> None:
    rows = await conn.fetch(_LINKS_SQL)
    changed = 0
    async with conn.transaction():
        for row in rows:
            key = link_key(row["url"])
            if key != row["url_key"]:
                await conn.execute("UPDATE documents SET url_key = $2 WHERE id = $1", row["id"], key)
                changed += 1
    print(f"lượt 1 (khoá link): {len(rows)} link, {changed} khoá ghi mới hoặc đổi")

    # So cụm TRƯỚC và SAU cả lượt, không so quanh từng lời gọi: gộp link A vào cụm của B là đổi nhãn của
    # B ngay trong lượt của A, nên đo quanh lượt của B sẽ không thấy gì đổi.
    for row in rows:
        await cluster_document(conn, row["id"])
    after = {
        r["id"]: r["duplicate_group_id"]
        for r in await conn.fetch("SELECT id, duplicate_group_id FROM documents WHERE doc_type = 'link'")
    }
    moved = [row for row in rows if after.get(row["id"]) != row["duplicate_group_id"]]
    for row in moved:
        print(f"  {_describe(row)} vào cụm {str(after[row['id']])[:8]}")
    print(f"lượt 2 (xếp cụm): {len(moved)} link đổi cụm")

    clusters = await conn.fetchval(
        "SELECT count(DISTINCT duplicate_group_id)::int FROM documents "
        " WHERE doc_type = 'link' AND duplicate_group_id <> id"
    )
    print(f"tổng: {clusters} cụm link có từ 2 thành viên trở lên")


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="chỉ in khoá và các nhóm, không ghi gì")
    args = parser.parse_args()

    conn = await asyncpg.connect(DATABASE_URL)
    try:
        if args.dry_run:
            await _dry_run(conn)
        else:
            await _write(conn)
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
