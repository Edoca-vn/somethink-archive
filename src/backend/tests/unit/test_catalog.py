"""
Danh mục môn do migration dựng ra phải đứng yên.

Đây là nửa hermetic của cặp đôi với `scripts/check_catalog_drift.py`: cả hai dùng CHUNG một hằng
số, nhưng soi hai hướng khác nhau —

    test này            : migration  →  có dựng ra đúng danh mục đó không?
    check_catalog_drift : DB đang chạy →  có còn đúng danh mục đó không?

Danh mục là đầu vào của parser tách bộ lọc, mà hỏng kiểu đó thì IM LẶNG (lọc sạch kết quả, không
lỗi). Nên nó đáng được chốt riêng thay vì phó mặc cho các ca parser bắt gián tiếp.
"""

from scripts.check_catalog_drift import CATALOG_FINGERPRINT, CATALOG_SQL


async def test_migration_dung_dung_danh_muc(conn):
    got = await conn.fetchval(CATALOG_SQL)
    assert got == CATALOG_FINGERPRINT, (
        "danh mục môn đã đổi. Nếu do một migration mới CÓ CHỦ ĐÍCH thì cập nhật "
        f"CATALOG_FINGERPRINT trong scripts/check_catalog_drift.py thành {got!r}."
    )


async def test_khoa_gop_khong_dung_do_voi_id_mon(conn):
    """
    Không `sync_group` nào được trùng với `courses.id` của một môn nào đó.

    `sync_group` KHÔNG phải khoá ngoại — nó là slug nhóm độc lập ('g-gt1'), không môn nào mang id
    đó. Nhưng khoá gộp là `COALESCE(sync_group, id)`, nên nếu một slug nhóm lỡ trùng id của một
    môn RỜI, môn rời đó sẽ bị hút vào nhóm một cách im lặng: tìm một môn ra tài liệu của môn khác.
    Không có ràng buộc DB nào chặn, và `document_chunks.course_id` lưu thẳng khoá gộp này.
    """
    dung_do = await conn.fetch(
        "SELECT DISTINCT c.sync_group FROM courses c"
        " JOIN courses p ON p.id = c.sync_group"
        " WHERE c.sync_group IS NOT NULL"
    )
    assert not dung_do, f"slug nhóm trùng id môn rời: {[r[0] for r in dung_do]}"
