"""
Fixture dùng chung. Chạy trong container `test` của docker-compose.test.yml, đấu vào `db-test`
(tmpfs, trắng tinh mỗi lần) — KHÔNG bao giờ chạm DB dev.

    docker compose -f docker-compose.test.yml run --rm test

Danh mục môn KHÔNG cần file seed: `courses`/`faculties` được dựng bởi chính các migration
(local_002/003/005/007/011/012/021/025), và không endpoint nào ghi vào `courses`
(xem docstring app/query_parse.py:load_catalog). Chạy migrations trên DB trắng là ra đúng
danh mục thật, lại được version-control sẵn.
"""

import asyncio
import uuid
from contextlib import asynccontextmanager

import asyncpg
import httpx
import pytest

from app import llm_pool
from app.config import DATABASE_URL

# Người dùng giả để ký token. Email phải khớp ADMIN_EMAILS trong docker-compose.test.yml.
ADMIN_ID = "00000000-0000-0000-0000-000000000001"
ADMIN_EMAIL = "admin@test.local"


def use_gemini_keys(monkeypatch, *keys: str) -> None:
    """Đặt danh sách key của `app.llm_pool` cho một test; không truyền key nào = pool rỗng.

    Từ khi mọi lời gọi Gemini đi qua pool, các module không còn biến `GEMINI_API_KEY` riêng để patch.
    Pool đọc env đúng MỘT lần rồi nhớ, nên đặt env xong phải `reset_state()` — nếu không, một lượt đọc
    trước đó (vd. lifespan của fixture `client`) đã chốt danh sách cũ và test chạy với key sai.
    """
    for suffix in ("", *(f"_{i}" for i in range(1, 10))):
        monkeypatch.delenv(f"GEMINI_API_KEY{suffix}", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY_POOL", ",".join(keys))
    llm_pool.reset_state()


@pytest.fixture(autouse=True)
def _fresh_llm_pool():
    """`app.llm_pool` giữ cooldown, vòng xoay và cache key ở cấp module. Không xoá thì một test làm key
    "nghỉ" (503 giả) sẽ đổi thứ tự thử của mọi test chạy sau nó, và key một test đặt sẽ rò sang test kế."""
    llm_pool.reset_state()
    yield
    llm_pool.reset_state()


@pytest.fixture
def ngu_gia(monkeypatch):
    """`asyncio.sleep` giả, ghi lại số giây; và `llm_pool.get_client` giả trả chuỗi `client-<key>` để
    không dựng `genai.Client` thật. Test cần client biết trả lời thì patch `get_client` lần nữa SAU khi
    nhận fixture này — lần patch sau thắng.

    Thang của `llm_pool` ngủ 2s/1s giữa các lượt; không giả thì mỗi ca 503 tốn vài giây thật."""
    da_ngu: list[float] = []

    async def sleep(s):
        da_ngu.append(s)

    monkeypatch.setattr(asyncio, "sleep", sleep)
    monkeypatch.setattr(llm_pool, "get_client", lambda key: f"client-{key}")
    return da_ngu


@pytest.fixture
def ghi_slot(monkeypatch):
    """Thay `llm_pool.llm_slot` bằng bản ghi lại nhóm của mỗi lần lấy slot, không chặn gì.

    Mọi nơi gọi đều tra `llm_pool.llm_slot` lúc chạy (kể cả `call_with_pool`), nên một lần patch bắt được
    hết. Test nơi gọi đọc list này để biết lời gọi vào nhóm nào và bao nhiêu lượt."""
    da_lay: list[str] = []

    @asynccontextmanager
    async def slot(kind):
        da_lay.append(kind)
        yield

    monkeypatch.setattr(llm_pool, "llm_slot", slot)
    return da_lay


@pytest.fixture(scope="session", autouse=True)
def schema():
    """
    Dựng lược đồ + danh mục một lần cho cả phiên.

    Cố ý là fixture ĐỒNG BỘ chạy `asyncio.run()` riêng: fixture async scope=session sẽ sống ở một
    event loop khác loop của từng test, kéo theo lỗi 'attached to a different loop' của asyncpg.
    Loop dùng một lần ở đây đóng lại ngay, không dính dáng gì tới các test phía sau.
    """
    from scripts.migrate import run as run_migrations

    asyncio.run(run_migrations())


@pytest.fixture
async def conn(schema):
    """Kết nối asyncpg trần, cho test cần đọc/ghi thẳng DB. Mỗi test một kết nối mới (vài ms)."""
    c = await asyncpg.connect(DATABASE_URL)
    try:
        yield c
    finally:
        await c.close()


@pytest.fixture
async def client(schema):
    """
    HTTP client gọi thẳng ASGI app, không mở cổng mạng nào.

    Chạy đúng `lifespan` thật của app (kiểm JWT_SECRET + init_pool) thay vì tự gọi init_pool —
    để test bắt được cả lỗi ở tầng khởi động.
    """
    from app.main import app

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            yield c


@pytest.fixture
def admin_headers(admin_in_db):
    """Header Bearer của một admin — phụ thuộc `admin_in_db` để đảm bảo `ADMIN_ID` có mặt thật
    trong bảng `users` (bắt buộc từ khi có `token_version`, migration 058: `get_current_user` tra DB
    mỗi request, token ký cho user không tồn tại trong DB giờ bị 401).

    Cố ý PHỤ THUỘC `admin_in_db` thay vì tự insert/xoá riêng: pytest cache 1 instance dùng chung khi
    cả 2 fixture cùng được yêu cầu trong 1 test, và đảm bảo `users` chỉ bị xoá SAU khi mọi thứ tham
    chiếu tới nó (vd `documents.uploaded_by`, `document_content.reviewed_by`) đã dọn xong ở fixture
    khác — tự insert/xoá riêng sẽ đua race với `admin_in_db` (hoặc bất kỳ fixture nào khác dùng cùng
    ADMIN_ID) về thứ tự teardown, gây `ForeignKeyViolationError` lúc xoá.
    """
    from app.auth import create_token

    token = create_token(ADMIN_ID, ADMIN_EMAIL, "Test Admin", None)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def admin_in_db(conn):
    """Admin `ADMIN_ID` có mặt THẬT trong bảng `users`.

    🚨 Cần cho mọi endpoint ghi khoá ngoại về `users` — `chat_answers.user_id`,
    `document_content.reviewed_by`. `admin_headers` phụ thuộc fixture này để đảm bảo user tồn tại
    (xem docstring ở đó).

    Thiếu fixture này thì INSERT hỏng ÂM THẦM: đường ghi nhật ký (`_ghi_log`) nuốt mọi lỗi có chủ ý
    — nhật ký không được phép làm hỏng câu trả lời đã gửi đi — nên test vẫn xanh trong khi không ghi
    được gì. Đúng ca đó đã xảy ra một lần với `tests/api/test_chat_sse.py`.
    """
    uid = uuid.UUID(ADMIN_ID)
    await conn.execute(
        "INSERT INTO users (id, email, display_name, email_verified) "
        "VALUES ($1, $2, 'Test Admin', true) ON CONFLICT (id) DO NOTHING",
        uid,
        ADMIN_EMAIL,
    )
    try:
        yield uid
    finally:
        await conn.execute("DELETE FROM users WHERE id = $1", uid)


USER_ID = "00000000-0000-0000-0000-000000000002"
USER_EMAIL = "user@test.local"


@pytest.fixture
def user_headers(user_in_db):
    """Header Bearer của user thường (KHÔNG phải admin) — phụ thuộc `user_in_db` để đảm bảo
    `USER_ID` có mặt thật trong DB. Xem docstring `admin_headers` cho lý do phụ thuộc thay vì tự
    insert/xoá riêng (tránh đua race lúc teardown với các fixture khác dùng cùng USER_ID, vd
    `seed_doc`/`user_in_db` ở test_documents_routes.py)."""
    from app.auth import create_token

    token = create_token(USER_ID, USER_EMAIL, "Test User", None)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def user_in_db(conn):
    """User thường `USER_ID` có mặt THẬT trong bảng `users` — song sinh với `admin_in_db`.

    🚨 Cần từ nhóm E (06/08/2026), khi `POST /api/chat` mở cho mọi người đã đăng nhập: lượt hỏi của
    user thường ghi `chat_answers.user_id`, mà cột đó có khoá ngoại về `users`. Thiếu fixture này thì
    INSERT hỏng, `_ghi_log` nuốt lỗi (cố ý — nhật ký không được làm hỏng câu trả lời đã gửi đi), và
    test vẫn xanh trong khi cả sổ cái trống. Sổ cái trống thì trần chi tiêu đọc ra 0 mãi mãi.
    Xem docstring `admin_in_db` — đúng ca đó đã xảy ra một lần với tests/api/test_chat_sse.py.

    `user_headers` phụ thuộc fixture này để đảm bảo user tồn tại (xem docstring ở đó).
    """
    uid = uuid.UUID(USER_ID)
    await conn.execute(
        "INSERT INTO users (id, email, display_name, email_verified) "
        "VALUES ($1, $2, 'Test User', true) ON CONFLICT (id) DO NOTHING",
        uid,
        USER_EMAIL,
    )
    try:
        yield uid
    finally:
        await conn.execute("DELETE FROM users WHERE id = $1", uid)


@pytest.fixture
async def valid_faculty_id(conn):
    """ID khoa thật (section='khoa', id≠'chung') — dùng cho test cần faculty_id hợp lệ."""
    fid = await conn.fetchval(
        "SELECT id FROM faculties WHERE section = 'khoa' AND id <> 'chung' LIMIT 1"
    )
    assert fid, "DB không có khoa nào hợp lệ — migration chưa chạy?"
    return fid
