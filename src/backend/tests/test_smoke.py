"""
Test khói: chứng minh hạ tầng test đứng vững trước khi tin bất kỳ test nội dung nào.

Bốn thứ này hỏng thì mọi test khác đều vô nghĩa (hoặc tệ hơn: PASS giả). Chạy nhanh, không
phụ thuộc dữ liệu nghiệp vụ.
"""


async def test_migrations_dung_tren_db_trang(conn):
    """
    MỌI file local_*.sql đều được áp lên DB trắng — cũng là phép thử cho từng migration mới.

    Đối chiếu động với thư mục chứ không phải một con số cứng: thêm migration là ngưỡng tự lên,
    và nếu có file bị bỏ sót giữa chừng thì lệch lộ ra ngay.
    """
    from scripts.migrate import MIGRATIONS_DIR

    tren_dia = {p.name for p in MIGRATIONS_DIR.glob("local_*.sql")}
    da_ap = {r["name"] for r in await conn.fetch("SELECT name FROM _migrations")}
    assert tren_dia, "không tìm thấy file migration nào — sai đường dẫn?"
    assert tren_dia == da_ap, f"chưa áp: {sorted(tren_dia - da_ap)}"


async def test_pgvector_bat_duoc(conn):
    """`db-test` phải là image ./src/db (có pgvector), không phải postgres trơn."""
    assert await conn.fetchval("SELECT 1 FROM pg_extension WHERE extname = 'vector'") == 1


async def test_danh_muc_mon_do_migration_dung_len(conn):
    """Danh mục môn đến từ migration, không cần file seed — nền của test parser."""
    assert await conn.fetchval("SELECT count(*) FROM courses") > 100


async def test_app_khoi_dong_va_tra_loi(client):
    """Lifespan chạy trót lọt (JWT_SECRET hợp lệ, pool DB lên) và app phản hồi."""
    r = await client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


async def test_route_admin_chan_khach_vang_lai(client):
    """Chốt chặn: không token thì không vào được. Nếu cái này PASS sai, mọi test auth đều vô giá trị."""
    r = await client.post("/api/chat/search", json={"query": "giải tích 1"})
    assert r.status_code in (401, 403)


async def test_route_admin_cho_admin_vao(client, admin_headers):
    """Token admin ký trong test phải qua được `require_admin` — nền của mọi test API sau này."""
    r = await client.post("/api/chat/search", json={"query": ""}, headers=admin_headers)
    # 400 = đã vào tới thân hàm rồi mới chê câu rỗng; tức là auth đã qua.
    assert r.status_code == 400
