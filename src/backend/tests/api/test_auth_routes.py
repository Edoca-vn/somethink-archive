"""
Luồng xác thực email + mật khẩu: register → verify → login → me → alias.
Luồng OAuth: google_login (redirect), exchange.

Mặt phơi bảo mật LỚN NHẤT của app: sai ở đây = chiếm tài khoản / mạo danh / lộ email tồn tại.
Mailer không gửi thật (SMTP_HOST="" trong compose test). Rate limit reset mỗi test để tránh 429 giả.
"""

import asyncio
import hashlib
import secrets
import uuid

import bcrypt
import pytest


# Khớp giá trị trong tests/conftest.py — import trực tiếp conftest không chắc chắn vì thiếu __init__.py.
_ADMIN_ID = "00000000-0000-0000-0000-000000000001"
_ADMIN_EMAIL = "admin@test.local"


# ── Fixture cục bộ ─────────────────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def _rl_reset():
    """Reset rate-limit state giữa các test — tránh 429 giả do đếm tích lũy từ test trước."""
    from app.ratelimit import _buckets

    _buckets.clear()
    yield
    _buckets.clear()


@pytest.fixture(autouse=True)
async def _cleanup(conn):
    """Dọn user test sau mỗi ca — email domain @testauth.local chỉ dùng trong file này."""
    yield
    await conn.execute("DELETE FROM users WHERE email LIKE '%@testauth.local'")


@pytest.fixture
async def verified_user(conn, valid_faculty_id):
    """User mật khẩu ĐÃ verified — nền cho test login thành công."""
    user_id = uuid.uuid4()
    pw_hash = await asyncio.to_thread(bcrypt.hashpw, b"Test1234!", bcrypt.gensalt())
    await conn.execute(
        "INSERT INTO users (id, email, display_name, password_hash, email_verified, faculty_id) "
        "VALUES ($1, 'verified@testauth.local', 'Verified User', $2, true, $3)",
        user_id,
        pw_hash.decode(),
        valid_faculty_id,
    )
    return {"id": user_id, "email": "verified@testauth.local", "password": "Test1234!"}


@pytest.fixture
async def unverified_user(conn, valid_faculty_id):
    """User mật khẩu CHƯA verified + token xác nhận hợp lệ — nền cho test verify/resend."""
    user_id = uuid.uuid4()
    pw_hash = await asyncio.to_thread(bcrypt.hashpw, b"Test1234!", bcrypt.gensalt())
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    await conn.execute(
        "INSERT INTO users (id, email, display_name, password_hash, email_verified, "
        "faculty_id, verify_token_hash, verify_token_expires) "
        "VALUES ($1, 'unverified@testauth.local', 'Unverified', $2, false, $3, $4, now() + interval '24 hours')",
        user_id,
        pw_hash.decode(),
        valid_faculty_id,
        token_hash,
    )
    return {"id": user_id, "email": "unverified@testauth.local", "password": "Test1234!", "token": token}


@pytest.fixture
async def google_user(conn):
    """User Google thuần (không có password) — test nhánh 'tài khoản đăng nhập bằng Google'."""
    user_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO users (id, google_id, email, display_name, email_verified) "
        "VALUES ($1, 'g-test-auth-123', 'google@testauth.local', 'Google User', true)",
        user_id,
    )
    return {"id": user_id, "email": "google@testauth.local"}


@pytest.fixture
async def user_with_reset_token(conn, valid_faculty_id):
    """User có sẵn reset_token_hash hợp lệ (còn hạn 1h) — nền cho test reset-password."""
    user_id = uuid.uuid4()
    pw_hash = await asyncio.to_thread(bcrypt.hashpw, b"OldPass123!", bcrypt.gensalt())
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    await conn.execute(
        "INSERT INTO users (id, email, display_name, password_hash, email_verified, "
        "faculty_id, reset_token_hash, reset_token_expires) "
        "VALUES ($1, 'reset@testauth.local', 'Reset User', $2, true, $3, $4, now() + interval '1 hour')",
        user_id,
        pw_hash.decode(),
        valid_faculty_id,
        token_hash,
    )
    return {"id": user_id, "email": "reset@testauth.local", "token": token}


@pytest.fixture
async def admin_in_db(conn):
    """Admin user thật trong DB — cần cho GET /auth/me (đọc alias/faculty_id từ DB, không chỉ JWT)."""
    uid = uuid.UUID(_ADMIN_ID)
    await conn.execute(
        "INSERT INTO users (id, email, display_name, email_verified) "
        "VALUES ($1, $2, 'Test Admin', true) ON CONFLICT (id) DO NOTHING",
        uid,
        _ADMIN_EMAIL,
    )
    try:
        yield uid
    finally:
        await conn.execute("DELETE FROM users WHERE id = $1", uid)


# ── Register ───────────────────────────────────────────────────────────────────


async def test_register_thanh_cong(client):
    """Đăng ký đúng tất cả trường → verification_sent. Sai = không ai đăng ký được."""
    r = await client.post(
        "/auth/register",
        json={
            "name": "Nguyễn Văn A",
            "email": "newuser@testauth.local",
            "password": "StrongPass1!",
        },
    )
    assert r.status_code == 200
    assert r.json()["status"] == "verification_sent"
    assert r.json()["email"] == "newuser@testauth.local"


async def test_register_email_da_co_google(client, google_user):
    """Email đã login Google → 409 gợi ý dùng Google. Thông báo sai = user bối rối."""
    r = await client.post(
        "/auth/register",
        json={
            "name": "Tên mới",
            "email": google_user["email"],
            "password": "StrongPass1!",
        },
    )
    assert r.status_code == 409
    assert "Google" in r.json()["detail"]


async def test_register_email_da_verified(client, verified_user):
    """Email đã verified → 409. Nếu cho đăng ký lại = đè mật khẩu người khác."""
    r = await client.post(
        "/auth/register",
        json={
            "name": "Hack",
            "email": verified_user["email"],
            "password": "NewPass123!",
        },
    )
    assert r.status_code == 409


async def test_register_email_chua_verified_ghi_de(client, unverified_user):
    """Đăng ký lại email CHƯA verified → OK (cứu gõ nhầm mật khẩu lần đầu). 409 = kẹt vĩnh viễn."""
    r = await client.post(
        "/auth/register",
        json={
            "name": "Tên sửa",
            "email": unverified_user["email"],
            "password": "BetterPass1!",
        },
    )
    assert r.status_code == 200


async def test_register_ten_rong(client):
    """Tên rỗng/chỉ khoảng trắng → 400. Qua = hồ sơ user không tên, UI hỏng."""
    r = await client.post(
        "/auth/register",
        json={"name": "   ", "email": "t1@testauth.local", "password": "Pass1234!"},
    )
    assert r.status_code == 400


async def test_register_email_sai(client):
    """Email sai format → 400. Qua = mail xác nhận gửi vào hư không."""
    r = await client.post(
        "/auth/register",
        json={"name": "Test", "email": "not-an-email", "password": "Pass1234!"},
    )
    assert r.status_code == 400


async def test_register_mat_khau_ngan(client):
    """Mật khẩu < 8 ký tự → 400. Qua = mật khẩu yếu, dễ brute-force."""
    r = await client.post(
        "/auth/register",
        json={"name": "Test", "email": "t2@testauth.local", "password": "short"},
    )
    assert r.status_code == 400


async def test_register_mat_khau_dai_qua(client):
    """Mật khẩu > 72 bytes (giới hạn bcrypt) → 400. Qua = bcrypt cắt im lặng, mật khẩu lưu ≠ nhập."""
    r = await client.post(
        "/auth/register",
        json={"name": "Test", "email": "t3@testauth.local", "password": "A" * 73},
    )
    assert r.status_code == 400


async def test_register_bo_qua_faculty_id(client, conn):
    """Form đăng ký không còn hỏi khoa (thẻ thông tin học tập thay thế). Client cũ còn gửi faculty_id
    thì vẫn đăng ký được và khoa không được ghi: ghi = user gắn vào khoa chưa kiểm, kể cả khoa bịa."""
    r = await client.post(
        "/auth/register",
        json={"name": "Test", "email": "t4@testauth.local", "password": "Pass1234!", "faculty_id": "khoa-ma-123"},
    )
    assert r.status_code == 200
    row = await conn.fetchrow("SELECT faculty_id, school FROM users WHERE email = 't4@testauth.local'")
    assert row["faculty_id"] is None
    assert row["school"] is None


# ── Login ──────────────────────────────────────────────────────────────────────


async def test_login_thanh_cong(client, verified_user):
    """Đúng email + mật khẩu + đã verified → JWT token. Sai = không ai đăng nhập được."""
    r = await client.post("/auth/login", json={"email": verified_user["email"], "password": verified_user["password"]})
    assert r.status_code == 200
    assert "token" in r.json()
    assert len(r.json()["token"]) > 20  # JWT tối thiểu vài chục ký tự


async def test_login_email_khong_ton_tai(client):
    """Email không tồn tại → 401 chung (không phải 404). 404 = lộ email nào đã đăng ký."""
    r = await client.post("/auth/login", json={"email": "ghost@testauth.local", "password": "whatever"})
    assert r.status_code == 401


async def test_login_sai_mat_khau(client, verified_user):
    """Mật khẩu sai → 401 CÙNG thông báo với email không tồn tại. Khác = oracle cho stuffing."""
    r = await client.post("/auth/login", json={"email": verified_user["email"], "password": "WrongPassword!"})
    assert r.status_code == 401


async def test_login_tai_khoan_google(client, google_user):
    """Tài khoản Google thuần → 409 gợi ý dùng Google. 401 = user bối rối tưởng sai mật khẩu."""
    r = await client.post("/auth/login", json={"email": google_user["email"], "password": "whatever"})
    assert r.status_code == 409
    assert "Google" in r.json()["detail"]


async def test_login_email_chua_verified(client, unverified_user):
    """Email chưa verified → 403 (MÃ RIÊNG). FE dùng 403 để hiện nút 'Gửi lại email xác nhận'."""
    r = await client.post(
        "/auth/login", json={"email": unverified_user["email"], "password": unverified_user["password"]}
    )
    assert r.status_code == 403


# ── Verify ─────────────────────────────────────────────────────────────────────


async def test_verify_thanh_cong(client, unverified_user):
    """Token đúng + chưa hết hạn → verified. Sai = không ai xác nhận email được."""
    r = await client.post("/auth/verify", json={"token": unverified_user["token"]})
    assert r.status_code == 200
    assert r.json()["status"] == "verified"


async def test_verify_token_da_dung(client, unverified_user):
    """Dùng token lần 2 → 400 (token bị xoá sau lần đầu). Dùng lại = lỗ hổng kéo dài."""
    await client.post("/auth/verify", json={"token": unverified_user["token"]})
    r = await client.post("/auth/verify", json={"token": unverified_user["token"]})
    assert r.status_code == 400


async def test_verify_token_sai(client):
    """Token bịa → 400. Trả 200 = bypass xác nhận email."""
    r = await client.post("/auth/verify", json={"token": "hoàn-toàn-bịa-đặt"})
    assert r.status_code == 400


async def test_verify_token_het_han(client, conn, valid_faculty_id):
    """Token hết hạn → 410 (không phải 400, để FE phân biệt gợi ý 'Gửi lại'). Qua = link cũ dùng mãi."""
    user_id = uuid.uuid4()
    pw_hash = await asyncio.to_thread(bcrypt.hashpw, b"Test1234!", bcrypt.gensalt())
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    await conn.execute(
        "INSERT INTO users (id, email, display_name, password_hash, email_verified, "
        "faculty_id, verify_token_hash, verify_token_expires) "
        "VALUES ($1, 'expired@testauth.local', 'Expired', $2, false, $3, $4, now() - interval '1 hour')",
        user_id,
        pw_hash.decode(),
        valid_faculty_id,
        token_hash,
    )
    r = await client.post("/auth/verify", json={"token": token})
    assert r.status_code == 410


# ── Resend ─────────────────────────────────────────────────────────────────────


async def test_resend_thanh_cong(client, unverified_user):
    """Resend cho email mật khẩu chưa verified → 200 'sent'. Sai = kẹt không nhận lại link."""
    r = await client.post("/auth/resend", json={"email": unverified_user["email"]})
    assert r.status_code == 200
    assert r.json()["status"] == "sent"


async def test_resend_email_khong_ton_tai(client):
    """Email bịa → vẫn trả 'sent'. Trả 404 = lộ email nào đã đăng ký (enumeration attack)."""
    r = await client.post("/auth/resend", json={"email": "ghost@testauth.local"})
    assert r.status_code == 200
    assert r.json()["status"] == "sent"


async def test_resend_email_da_verified(client, verified_user):
    """Email đã verified → vẫn trả 'sent' (nhưng KHÔNG gửi mail). Lộ trạng thái = enumeration."""
    r = await client.post("/auth/resend", json={"email": verified_user["email"]})
    assert r.status_code == 200
    assert r.json()["status"] == "sent"


# ── Change password (đã đăng nhập) ───────────────────────────────────────────────


def _token_for(user_id, email, name="Test User", avatar=None, ver=0):
    """Header Bearer cho đúng user_id — không dùng admin_headers/user_headers (fixture id cố định)
    vì các fixture verified_user/google_user/user_with_reset_token tự sinh uuid4 mỗi test."""
    from app.auth import create_token

    return {"Authorization": f"Bearer {create_token(str(user_id), email, name, avatar, ver)}"}


async def test_change_password_thanh_cong(client, verified_user):
    """Đúng mật khẩu hiện tại → 200 + token mới. Token CŨ (ver=0) phải bị thu hồi ngay lập tức."""
    headers = _token_for(verified_user["id"], verified_user["email"])
    r = await client.post(
        "/auth/change-password",
        json={"current_password": verified_user["password"], "new_password": "NewStrongPass1!"},
        headers=headers,
    )
    assert r.status_code == 200
    new_token = r.json()["token"]
    assert new_token

    # Token cũ giờ vô hiệu (token_version DB đã tăng lên 1, khác với ver=0 trong JWT cũ).
    r_old = await client.get("/auth/me", headers=headers)
    assert r_old.status_code == 401

    # Token mới dùng được ngay; đăng nhập lại bằng mật khẩu mới cũng phải OK.
    r_new = await client.get("/auth/me", headers={"Authorization": f"Bearer {new_token}"})
    assert r_new.status_code == 200
    r_login = await client.post("/auth/login", json={"email": verified_user["email"], "password": "NewStrongPass1!"})
    assert r_login.status_code == 200


async def test_change_password_sai_current(client, verified_user):
    """Sai mật khẩu hiện tại → 401 với thông báo RÕ RÀNG (không phải câu 'phiên hết hạn' chung chung)."""
    headers = _token_for(verified_user["id"], verified_user["email"])
    r = await client.post(
        "/auth/change-password",
        json={"current_password": "WrongCurrent1!", "new_password": "NewStrongPass1!"},
        headers=headers,
    )
    assert r.status_code == 401
    assert "không đúng" in r.json()["detail"]


async def test_change_password_thieu_current(client, verified_user):
    """Đã có mật khẩu nhưng không gửi current_password → 401. Bỏ qua = cướp JWT còn hạn là đổi được
    mật khẩu người khác mà không cần biết mật khẩu cũ."""
    headers = _token_for(verified_user["id"], verified_user["email"])
    r = await client.post(
        "/auth/change-password", json={"new_password": "NewStrongPass1!"}, headers=headers
    )
    assert r.status_code == 401


async def test_change_password_google_only_dat_lan_dau(client, google_user):
    """Tài khoản Google-only (chưa có mật khẩu) → đặt lần đầu KHÔNG cần current_password."""
    headers = _token_for(google_user["id"], google_user["email"])
    r = await client.post(
        "/auth/change-password", json={"new_password": "FirstPass123!"}, headers=headers
    )
    assert r.status_code == 200
    assert "token" in r.json()


async def test_change_password_moi_qua_ngan(client, verified_user):
    """Mật khẩu mới < 8 ký tự → 400. Qua = mật khẩu yếu, dễ brute-force."""
    headers = _token_for(verified_user["id"], verified_user["email"])
    r = await client.post(
        "/auth/change-password",
        json={"current_password": verified_user["password"], "new_password": "short"},
        headers=headers,
    )
    assert r.status_code == 400


async def test_change_password_can_token(client):
    """Không có Authorization header → 401. Trả 200 = ai cũng đổi được mật khẩu người khác."""
    r = await client.post("/auth/change-password", json={"new_password": "NewStrongPass1!"})
    assert r.status_code == 401


# ── Forgot password (chưa đăng nhập, qua email) ──────────────────────────────────


async def test_forgot_password_email_ton_tai(client, conn, verified_user):
    """Email tồn tại → 200 'sent' + reset_token_hash được ghi vào DB. Thiếu = không gửi được link."""
    r = await client.post("/auth/forgot-password", json={"email": verified_user["email"]})
    assert r.status_code == 200
    assert r.json()["status"] == "sent"
    row = await conn.fetchrow(
        "SELECT reset_token_hash, reset_token_expires FROM users WHERE id = $1", verified_user["id"]
    )
    assert row["reset_token_hash"] is not None
    assert row["reset_token_expires"] is not None


async def test_forgot_password_email_khong_ton_tai(client):
    """Email bịa → vẫn trả 'sent' (chống dò email tồn tại — enumeration attack)."""
    r = await client.post("/auth/forgot-password", json={"email": "ghost@testauth.local"})
    assert r.status_code == 200
    assert r.json()["status"] == "sent"


async def test_forgot_password_email_sai_dinh_dang(client):
    """Email sai định dạng → 400."""
    r = await client.post("/auth/forgot-password", json={"email": "not-an-email"})
    assert r.status_code == 400


async def test_forgot_password_google_only_cung_gui(client, conn, google_user):
    """Tài khoản Google-only cũng nhận link (để đặt mật khẩu lần đầu) — KHÁC /auth/resend, không loại trừ."""
    r = await client.post("/auth/forgot-password", json={"email": google_user["email"]})
    assert r.status_code == 200
    row = await conn.fetchrow("SELECT reset_token_hash FROM users WHERE id = $1", google_user["id"])
    assert row["reset_token_hash"] is not None


# ── Reset password (dùng token từ email) ─────────────────────────────────────────


async def test_reset_password_thanh_cong(client, conn, user_with_reset_token):
    """Token đúng + còn hạn → 200 'reset', KHÔNG trả token (không auto-login), email_verified=true,
    token_version tăng lên 1."""
    r = await client.post(
        "/auth/reset-password",
        json={"token": user_with_reset_token["token"], "new_password": "BrandNewPass1!"},
    )
    assert r.status_code == 200
    assert r.json()["status"] == "reset"
    assert "token" not in r.json()

    row = await conn.fetchrow(
        "SELECT email_verified, token_version, reset_token_hash FROM users WHERE id = $1",
        user_with_reset_token["id"],
    )
    assert row["email_verified"] is True
    assert row["token_version"] == 1
    assert row["reset_token_hash"] is None

    r_login = await client.post(
        "/auth/login", json={"email": user_with_reset_token["email"], "password": "BrandNewPass1!"}
    )
    assert r_login.status_code == 200


async def test_reset_password_thu_hoi_jwt_cu(client, user_with_reset_token):
    """JWT phát TRƯỚC khi reset (ver=0) phải bị từ chối SAU khi reset — token_version đã tăng. Đây
    là lý do chính đổi mật khẩu tồn tại: kẻ đã chiếm được JWT cũ bị đá ra ngay."""
    old_headers = _token_for(user_with_reset_token["id"], user_with_reset_token["email"])
    r = await client.post(
        "/auth/reset-password",
        json={"token": user_with_reset_token["token"], "new_password": "BrandNewPass1!"},
    )
    assert r.status_code == 200
    r_me = await client.get("/auth/me", headers=old_headers)
    assert r_me.status_code == 401


async def test_reset_password_token_het_han(client, conn, valid_faculty_id):
    """Token hết hạn → 410 (không phải 400, để FE gợi ý 'yêu cầu liên kết mới'). Qua = link cũ dùng mãi."""
    user_id = uuid.uuid4()
    pw_hash = await asyncio.to_thread(bcrypt.hashpw, b"OldPass123!", bcrypt.gensalt())
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    await conn.execute(
        "INSERT INTO users (id, email, display_name, password_hash, email_verified, "
        "faculty_id, reset_token_hash, reset_token_expires) "
        "VALUES ($1, 'resetexp@testauth.local', 'Reset Expired', $2, true, $3, $4, now() - interval '1 hour')",
        user_id,
        pw_hash.decode(),
        valid_faculty_id,
        token_hash,
    )
    r = await client.post("/auth/reset-password", json={"token": token, "new_password": "BrandNewPass1!"})
    assert r.status_code == 410


async def test_reset_password_token_sai(client):
    """Token bịa → 400. Trả 200 = bất kỳ ai cũng đặt lại được mật khẩu người khác (chiếm tài khoản)."""
    r = await client.post(
        "/auth/reset-password", json={"token": "hoàn-toàn-bịa-đặt", "new_password": "BrandNewPass1!"}
    )
    assert r.status_code == 400


async def test_reset_password_token_da_dung(client, user_with_reset_token):
    """Dùng token lần 2 → 400 (đã bị xoá sau lần đầu — dùng 1 lần). Dùng lại được = lỗ hổng kéo dài."""
    await client.post(
        "/auth/reset-password", json={"token": user_with_reset_token["token"], "new_password": "BrandNewPass1!"}
    )
    r = await client.post(
        "/auth/reset-password", json={"token": user_with_reset_token["token"], "new_password": "AnotherPass1!"}
    )
    assert r.status_code == 400


async def test_reset_password_mat_khau_yeu(client, user_with_reset_token):
    """Mật khẩu mới < 8 ký tự → 400."""
    r = await client.post(
        "/auth/reset-password", json={"token": user_with_reset_token["token"], "new_password": "short"}
    )
    assert r.status_code == 400


# ── Exchange ───────────────────────────────────────────────────────────────────


async def test_exchange_thanh_cong(client):
    """Code hợp lệ → trả JWT token. Sai = OAuth callback không hoàn tất được."""
    from app.auth import create_token
    from app.auth_codes import issue

    jwt_token = create_token("u-1", "x@testauth.local", "X", None)
    code = issue(jwt_token)
    r = await client.post("/auth/exchange", json={"code": code})
    assert r.status_code == 200
    assert r.json()["token"] == jwt_token


async def test_exchange_code_sai(client):
    """Code bịa → 400. Trả token = attacker đoán code = có JWT."""
    r = await client.post("/auth/exchange", json={"code": "fake-code-not-issued"})
    assert r.status_code == 400


# ── Me + Alias ─────────────────────────────────────────────────────────────────


async def test_me_can_token(client):
    """GET /auth/me không token → 401. Trả data = lộ thông tin user cho khách vãng lai."""
    r = await client.get("/auth/me")
    assert r.status_code == 401


async def test_me_tra_du_truong(client, admin_headers, admin_in_db):
    """Admin gọi /auth/me → trả đủ trường FE cần: sub, email, is_admin, alias, faculty_id, has_password."""
    r = await client.get("/auth/me", headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["sub"] == _ADMIN_ID
    assert body["email"] == _ADMIN_EMAIL
    assert body["is_admin"] is True
    assert "alias" in body
    for key in ("faculty_id", "school", "major_id", "entry_year"):
        assert key in body, key
    # Chưa khai thông tin học tập ⇒ school NULL ⇒ frontend hiện thẻ bắt buộc.
    assert body["school"] is None
    # admin_in_db không có password_hash (chưa từng đăng ký mật khẩu) → has_password phải là False,
    # nếu không AccountSettingsPage sẽ hỏi nhầm "mật khẩu hiện tại" cho tài khoản chưa từng có mật khẩu.
    assert body["has_password"] is False


async def test_me_has_password_true_khi_da_co_mat_khau(client, verified_user):
    """User đã đặt mật khẩu (đăng ký thường) → has_password phải là True."""
    headers = _token_for(verified_user["id"], verified_user["email"])
    r = await client.get("/auth/me", headers=headers)
    assert r.status_code == 200
    assert r.json()["has_password"] is True


async def test_patch_alias(client, admin_headers, admin_in_db):
    """PATCH /auth/me → cập nhật alias. Sai = user không đổi được bí danh."""
    r = await client.patch("/auth/me", json={"alias": "myalias"}, headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["alias"] == "myalias"


async def test_patch_alias_rong_xoa(client, admin_headers, admin_in_db):
    """alias rỗng → xoá bí danh (NULL). Sai = user không xoá được alias cũ."""
    await client.patch("/auth/me", json={"alias": "temp"}, headers=admin_headers)
    r = await client.patch("/auth/me", json={"alias": ""}, headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["alias"] is None


# ── Thông tin học tập (migration 092) ─────────────────────────────────────────


def _this_year_vn():
    from app import academic_year

    return academic_year.hom_nay_vn().year


async def _major_of(conn, faculty_id):
    return await conn.fetchval(
        "SELECT id FROM majors WHERE faculty_id = $1 AND id <> 'chung' ORDER BY sort_order LIMIT 1", faculty_id
    )


async def test_study_profile_can_dang_nhap(client):
    """Không token → 401. Qua = ai cũng ghi được hồ sơ của người khác."""
    r = await client.put("/auth/me/study-profile", json={"school": "other"})
    assert r.status_code == 401


async def test_study_profile_hus_suy_khoa_tu_nganh(client, conn, google_user):
    """HUS + ngành Hóa dược → khoa = hoa-hoc do server suy ra; client gửi kèm khoa khác cũng bị bỏ qua.
    Nhận khoa từ client = khoa lệch ngành, kho mặc định khi đăng tài liệu sai."""
    headers = _token_for(google_user["id"], google_user["email"])
    r = await client.put(
        "/auth/me/study-profile",
        json={"school": "hus", "major_id": "HD", "entry_year": 2024, "faculty_id": "toan-co-tin"},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    assert r.json() == {"school": "hus", "faculty_id": "hoa-hoc", "major_id": "HD", "entry_year": 2024}
    row = await conn.fetchrow(
        "SELECT school, faculty_id, major_id, entry_year FROM users WHERE id = $1", google_user["id"]
    )
    assert dict(row) == {"school": "hus", "faculty_id": "hoa-hoc", "major_id": "HD", "entry_year": 2024}
    me = (await client.get("/auth/me", headers=headers)).json()
    assert (me["school"], me["faculty_id"], me["major_id"], me["entry_year"]) == ("hus", "hoa-hoc", "HD", 2024)


@pytest.mark.parametrize("major_id", ["chung", "NGANH_MA", None])
async def test_study_profile_nganh_khong_hop_le(client, google_user, major_id):
    """Ngành giả 'chung', ngành bịa, thiếu ngành → 400."""
    headers = _token_for(google_user["id"], google_user["email"])
    r = await client.put(
        "/auth/me/study-profile", json={"school": "hus", "major_id": major_id, "entry_year": 2024}, headers=headers
    )
    assert r.status_code == 400
    assert r.json()["detail"] == "Ngành không hợp lệ."


async def test_study_profile_nam_ngoai_khoang(client, google_user):
    """Năm < 1956, năm sau năm nay (giờ VN), thiếu năm → 400. Năm nay và 1956 thì hợp lệ (hai đầu mút)."""
    headers = _token_for(google_user["id"], google_user["email"])
    year = _this_year_vn()
    for bad in (1955, year + 1, None):
        r = await client.put(
            "/auth/me/study-profile", json={"school": "hus", "major_id": "KHDL", "entry_year": bad}, headers=headers
        )
        assert r.status_code == 400, bad
        assert r.json()["detail"] == "Năm nhập học không hợp lệ."
    for ok in (1956, year):
        r = await client.put(
            "/auth/me/study-profile", json={"school": "hus", "major_id": "KHDL", "entry_year": ok}, headers=headers
        )
        assert r.status_code == 200, ok


async def test_study_profile_school_la(client, google_user):
    """school ngoài hus/other → 422 (Pydantic). Qua = CHECK của DB nổ thành 500."""
    headers = _token_for(google_user["id"], google_user["email"])
    r = await client.put("/auth/me/study-profile", json={"school": "abc"}, headers=headers)
    assert r.status_code == 422


async def test_study_profile_other_xoa_ca_ba(client, conn, verified_user):
    """Trường khác → xoá khoa, ngành, năm (kể cả khoa cũ từ form đăng ký) dù client gửi kèm giá trị."""
    headers = _token_for(verified_user["id"], verified_user["email"])
    await client.put(
        "/auth/me/study-profile", json={"school": "hus", "major_id": "KHDL", "entry_year": 2020}, headers=headers
    )
    r = await client.put(
        "/auth/me/study-profile", json={"school": "other", "major_id": "KHDL", "entry_year": 2020}, headers=headers
    )
    assert r.status_code == 200
    assert r.json() == {"school": "other", "faculty_id": None, "major_id": None, "entry_year": None}
    row = await conn.fetchrow(
        "SELECT school, faculty_id, major_id, entry_year FROM users WHERE id = $1", verified_user["id"]
    )
    assert dict(row) == {"school": "other", "faculty_id": None, "major_id": None, "entry_year": None}


async def test_db_chan_khoa_lech_nganh(conn, google_user):
    """FK kép (major_id, faculty_id) chặn ngành Toán đi với khoa Hóa, kể cả khi ghi thẳng DB."""
    import asyncpg

    major = await _major_of(conn, "toan-co-tin")
    with pytest.raises(asyncpg.ForeignKeyViolationError):
        await conn.execute(
            "UPDATE users SET school = 'hus', major_id = $2, faculty_id = 'hoa-hoc', entry_year = 2024 WHERE id = $1",
            google_user["id"], major,
        )


async def test_db_chan_hus_thieu_truong_va_other_con_khoa(conn, google_user, valid_faculty_id):
    """CHECK users_school_check: hus thiếu năm, other còn khoa đều bị chặn."""
    import asyncpg

    major = await _major_of(conn, "toan-co-tin")
    with pytest.raises(asyncpg.CheckViolationError):
        await conn.execute(
            "UPDATE users SET school = 'hus', major_id = $2, faculty_id = 'toan-co-tin' WHERE id = $1",
            google_user["id"], major,
        )
    with pytest.raises(asyncpg.CheckViolationError):
        await conn.execute(
            "UPDATE users SET school = 'other', faculty_id = $2 WHERE id = $1", google_user["id"], valid_faculty_id
        )


# ── Google Login ───────────────────────────────────────────────────────────────


async def test_google_login_redirect(client, monkeypatch):
    """GET /auth/google → redirect sang Google OAuth. Sai = luồng OAuth không bắt đầu."""
    monkeypatch.setattr("app.routes.auth.GOOGLE_CLIENT_ID", "fake-client-id")
    r = await client.get("/auth/google", follow_redirects=False)
    assert r.status_code in (302, 307)
    assert "accounts.google.com" in r.headers["location"]


async def test_google_login_chua_cau_hinh(client, monkeypatch):
    """GOOGLE_CLIENT_ID rỗng → 503 rõ ràng. Crash 500 = server không rõ nguyên nhân."""
    monkeypatch.setattr("app.routes.auth.GOOGLE_CLIENT_ID", "")
    r = await client.get("/auth/google", follow_redirects=False)
    assert r.status_code == 503


# ── _safe_next (chống open-redirect) ──────────────────────────────────────────


def test_safe_next_duong_dan_noi_bo():
    """Đường dẫn tương đối /admin → giữ nguyên. Sai = user bị redirect về / sau khi login."""
    from app.routes.auth import _safe_next

    assert _safe_next("/admin") == "/admin"
    assert _safe_next("/courses/gt1") == "/courses/gt1"


def test_safe_next_chan_open_redirect():
    """URL ngoài / protocol-relative // / chứa :// → trả '/'. Qua = open-redirect phishing."""
    from app.routes.auth import _safe_next

    assert _safe_next("https://evil.com") == "/"
    assert _safe_next("//evil.com") == "/"
    assert _safe_next("javascript://alert(1)") == "/"
    assert _safe_next(None) == "/"
    assert _safe_next("") == "/"
