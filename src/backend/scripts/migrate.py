"""Apply all local_*.sql migrations in order, tracking applied ones in _migrations table."""
import asyncio
import os
import sys
from pathlib import Path

import asyncpg

MIGRATIONS_DIR = Path(__file__).parent.parent / "migrations"


async def run() -> None:
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("ERROR: DATABASE_URL not set", file=sys.stderr)
        sys.exit(1)

    print("Connecting to database...")
    conn: asyncpg.Connection | None = None
    for attempt in range(30):
        try:
            conn = await asyncpg.connect(url)
            break
        except Exception as exc:
            if attempt == 29:
                print(f"ERROR: cannot connect after 30 attempts: {exc}", file=sys.stderr)
                sys.exit(1)
            print(f"  waiting for database... ({attempt + 1}/30)")
            await asyncio.sleep(2)

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS _migrations (
            name       TEXT PRIMARY KEY,
            applied_at TIMESTAMPTZ DEFAULT now()
        )
    """)

    applied = {r["name"] for r in await conn.fetch("SELECT name FROM _migrations")}

    for path in sorted(MIGRATIONS_DIR.glob("local_*.sql")):
        if path.name in applied:
            print(f"  skip  {path.name}")
            continue
        sql = path.read_text(encoding="utf-8")
        try:
            await conn.execute(sql)
            await conn.execute(
                "INSERT INTO _migrations (name) VALUES ($1)", path.name
            )
            print(f"  apply {path.name}")
        except Exception as exc:
            print(f"  ERROR applying {path.name}: {exc}", file=sys.stderr)
            await conn.close()
            sys.exit(1)

    await conn.close()
    print("Migrations complete.")


if __name__ == "__main__":
    asyncio.run(run())
