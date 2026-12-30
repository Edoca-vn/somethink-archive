"""
In bản chụp danh mục môn của DB (JSON) cho bộ sinh `curriculum/catalog/gen_catalog.py`.

    docker compose -p somethink-test-wave -f docker-compose.test.yml run --rm -T test python -m scripts.export_catalog_snapshot [--source-sha SHA] > snapshot.json

`-T` (không cấp TTY) để đầu ra giữ LF. `--source-sha` ghi kèm commit mà DB được dựng từ đó (baseline.json
của curriculum/catalog cần trường này).

Gồm: courses, majors, course_majors, faculties, danh sách migration đã áp (`_migrations`) và dấu vân tay
danh mục tính bằng đúng CATALOG_SQL của check_catalog_drift. Mọi danh sách sắp cố định (theo khoá chính),
khoá JSON sắp theo tên ⇒ cùng một DB in ra cùng từng byte, so bằng diff được.

Chỉ đọc, không ghi gì vào DB. Chạy trên DB test (migration dựng thuần) để làm baseline; chạy trên DB có áp
migration nháp để `gen_catalog.py verify` so với file KCT gộp.
"""

import argparse
import asyncio
import json
import sys

import asyncpg

from app.config import DATABASE_URL
from scripts.check_catalog_drift import CATALOG_SQL


async def snapshot(conn) -> dict:
    courses = await conn.fetch(
        "SELECT id, name, code, credits, faculty_id, sync_group FROM courses ORDER BY id"
    )
    majors = await conn.fetch("SELECT id, name, sort_order, faculty_id FROM majors ORDER BY id")
    links = await conn.fetch("SELECT course_id, major FROM course_majors ORDER BY course_id, major")
    faculties = await conn.fetch(
        "SELECT id, name, short_name, section, sort_order FROM faculties ORDER BY id"
    )
    migrations = await conn.fetch("SELECT name FROM _migrations ORDER BY name")
    fingerprint = await conn.fetchval(CATALOG_SQL)
    return {
        "courses": [dict(r) for r in courses],
        "majors": [dict(r) for r in majors],
        "course_majors": [dict(r) for r in links],
        "faculties": [dict(r) for r in faculties],
        "migrations": [r["name"] for r in migrations],
        "fingerprint": fingerprint,
        "course_count": len(courses),
    }


async def main() -> None:
    parser = argparse.ArgumentParser(description="In bản chụp danh mục môn (JSON).")
    parser.add_argument("--source-sha", help="commit mà DB được dựng từ đó, ghi vào trường source_sha")
    args = parser.parse_args()
    conn = await asyncpg.connect(DATABASE_URL)
    try:
        data = await snapshot(conn)
    finally:
        await conn.close()
    if args.source_sha:
        data["source_sha"] = args.source_sha
    sys.stdout.write(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    asyncio.run(main())
