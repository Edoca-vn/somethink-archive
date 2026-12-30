"""
Canh danh mục môn của DB ĐANG CHẠY có còn đúng bằng thứ các migration dựng ra hay không.

Vì sao chỉ còn ngần này (trước đây là `scripts/check_query_parse.py` với 28 ca):
28 ca parser đã chuyển sang `tests/unit/test_query_parse.py`, chạy trên DB test dựng thuần từ
migration. Đo 30/07/2026: dấu vân tay danh mục của DB test và DB dev TRÙNG KHÍT, và không có
INSERT/UPDATE/DELETE nào lên `courses` trong toàn bộ `app/` — `routes/catalog.py` chỉ có GET.
Nên chạy lại 28 ca đó trên DB thật là thừa: nó đo đúng cái mà pytest vừa đo.

Khe hở DUY NHẤT còn lại: ai đó sửa `courses` bằng tay (psql trực tiếp, restore nhầm bản dump).
Khi đó DB thật lệch khỏi migration, parser có thể hỏng trên production trong khi test vẫn xanh.
Script này canh đúng khe hở đó — một truy vấn, tức thì.

    docker compose exec backend python -m scripts.check_catalog_drift

Exit 0 = khớp, 1 = lệch.

⚠ Đổi danh mục bằng MIGRATION là việc bình thường. Khi đó `tests/unit/test_catalog.py` sẽ đỏ
trước; cập nhật CATALOG_FINGERPRINT bên dưới cho khớp giá trị mới là xong — script này ăn theo
cùng hằng số nên tự đúng lại.
"""

import asyncio
import sys

import asyncpg

from app.config import DATABASE_URL

# Gộp mọi trường parser thật sự dùng (name/code để khớp tên môn, sync_group vì nó LÀ khoá gộp
# trả về trong ParsedQuery.course_key). Sắp theo id để kết quả không phụ thuộc thứ tự dòng.
CATALOG_SQL = """
SELECT md5(string_agg(
           id || '|' || name || '|' || code || '|' || COALESCE(sync_group, ''),
           ',' ORDER BY id))
FROM courses
"""

# Giá trị do các migration tới local_089 (môn ẩn "Ngoài danh mục") dựng ra. Xem cảnh báo ở cuối docstring.
CATALOG_FINGERPRINT = "2fc78de70f5c94f2b8f1db64b5880f99"


async def main() -> None:
    conn = await asyncpg.connect(DATABASE_URL)
    try:
        got = await conn.fetchval(CATALOG_SQL)
        n = await conn.fetchval("SELECT count(*) FROM courses")
    finally:
        await conn.close()

    if got == CATALOG_FINGERPRINT:
        print(f"OK — danh mục {n} môn khớp bản do migration dựng ({got}).")
        return

    print(f"LỆCH — danh mục {n} môn KHÔNG khớp bản do migration dựng.", file=sys.stderr)
    print(f"  chờ  : {CATALOG_FINGERPRINT}", file=sys.stderr)
    print(f"  nhận : {got}", file=sys.stderr)
    print(
        "\nAi đó đã sửa bảng `courses` ngoài đường migration, hoặc migration mới chưa được "
        "phản ánh vào CATALOG_FINGERPRINT. Parser tách bộ lọc theo tên/mã môn nên lệch ở đây "
        "có thể làm câu hỏi bị lọc sạch kết quả mà không báo lỗi gì.",
        file=sys.stderr,
    )
    sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
