from urllib.parse import urlencode
from typing import Literal, Optional
import asyncio
import hashlib
import re
import secrets
import uuid
import asyncpg
import bcrypt
import httpx
from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from .. import academic_year
from ..auth import create_token, get_current_user, is_admin_email
from ..auth_codes import issue, redeem
from ..config import BACKEND_URL, FRONTEND_URL, GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET
from ..db import get_pool
from ..mailer import send_password_reset_email_safe, send_verification_email_safe
from ..ratelimit import enforce


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _safe_next(value: Optional[str]) -> str:
    """Chỉ chấp nhận đường dẫn nội bộ tương đối (vd /admin) để tránh open-redirect.
    Phải bắt đầu bằng một '/' và không phải '//' (tránh '//host' → protocol-relative). Ngược lại → '/'.
    """
    if value and value.startswith("/") and not value.startswith("//") and "://" not in value:
        return value
    return "/"

router = APIRouter()

# Kiểm tra dạng email tối giản (đủ chặn nhập nhầm; không cần chuẩn RFC đầy đủ).
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _new_verify_token() -> tuple[str, str]:
    """Token xác nhận email: trả (plaintext để gửi mail, SHA-256 hex để lưu DB — không lưu plaintext)."""
    token = secrets.token_urlsafe(32)
    return token, hashlib.sha256(token.encode()).hexdigest()


def _verify_link(token: str) -> str:
    return f"{FRONTEND_URL}/verify?token={token}"


def _new_reset_token() -> tuple[str, str]:
    """Token đặt lại mật khẩu: trả (plaintext để gửi mail, SHA-256 hex để lưu DB — cùng khuôn _new_verify_token)."""
    token = secrets.token_urlsafe(32)
    return token, hashlib.sha256(token.encode()).hexdigest()


def _reset_link(token: str) -> str:
    return f"{FRONTEND_URL}/reset-password?token={token}"


def _validate_password(password: str) -> None:
    """Ràng buộc mật khẩu dùng chung cho register/change-password/reset-password."""
    if len(password) < 8:
        raise HTTPException(400, "Mật khẩu phải có ít nhất 8 ký tự.")
    if len(password.encode()) > 72:  # giới hạn đầu vào của bcrypt
        raise HTTPException(400, "Mật khẩu quá dài (tối đa 72 ký tự).")


_GOOGLE_AUTH_URL     = "https://accounts.google.com/o/oauth2/v2/auth"
_GOOGLE_TOKEN_URL    = "https://oauth2.googleapis.com/token"
_GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"


def _redirect_uri() -> str:
    return f"{BACKEND_URL}/auth/google/callback"


@router.get("/auth/google")
async def google_login(request: Request, next: str = Query("/")):
    enforce(f"login:{_client_ip(request)}", 30, 60)  # chống spam callback theo IP
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(503, "Google OAuth not configured")
    # `state` chống login CSRF: lưu vào cookie httpOnly, đối chiếu ở callback.
    state = secrets.token_urlsafe(16)
    params = urlencode({
        "client_id": GOOGLE_CLIENT_ID,
        "redirect_uri": _redirect_uri(),
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "access_type": "offline",
        "prompt": "select_account",
    })
    resp = RedirectResponse(f"{_GOOGLE_AUTH_URL}?{params}")
    cookie_kwargs = dict(max_age=600, httponly=True, samesite="lax", secure=BACKEND_URL.startswith("https"))
    resp.set_cookie("oauth_state", state, **cookie_kwargs)
    # `next` = đường dẫn FE muốn quay lại sau đăng nhập (vd /admin). Đã validate để không open-redirect.
    resp.set_cookie("oauth_next", _safe_next(next), **cookie_kwargs)
    return resp


@router.get("/auth/google/callback")
async def google_callback(
    request: Request,
    code: Optional[str] = Query(None),
    state: Optional[str] = Query(None),
    error: Optional[str] = Query(None),
    oauth_state: Optional[str] = Cookie(None),
    oauth_next: Optional[str] = Cookie(None),
):
    enforce(f"login:{_client_ip(request)}", 30, 60)
    if error or not code:
        # Người dùng bấm "Hủy" ở màn hình consent Google (error=access_denied) thay vì cho phép →
        # Google redirect về đây KHÔNG kèm code. Đây là nhánh hợp lệ của OAuth2, không phải lỗi hệ
        # thống: quay êm về /login kèm thông báo, không để lộ lỗi validate 422 kỹ thuật ra trình duyệt.
        dest = _safe_next(oauth_next)
        resp = RedirectResponse(f"{FRONTEND_URL}/login?{urlencode({'error': 'google_cancelled', 'next': dest})}")
        resp.delete_cookie("oauth_state")
        resp.delete_cookie("oauth_next")
        return resp
    # Đối chiếu state với cookie (so sánh hằng thời gian); lệch/thiếu → từ chối.
    if not oauth_state or not state or not secrets.compare_digest(oauth_state, state):
        raise HTTPException(400, "Invalid OAuth state")
    async with httpx.AsyncClient(timeout=10.0) as client:
        token_resp = await client.post(_GOOGLE_TOKEN_URL, data={
            "code": code,
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "redirect_uri": _redirect_uri(),
            "grant_type": "authorization_code",
        })
        if token_resp.status_code != 200:
            raise HTTPException(400, "Google token exchange failed")

        access_token = token_resp.json()["access_token"]

        userinfo_resp = await client.get(
            _GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if userinfo_resp.status_code != 200:
            raise HTTPException(400, "Failed to get Google user info")

    u = userinfo_resp.json()
    google_id = u["id"]
    email     = u["email"]
    name      = u.get("name") or email
    avatar    = u.get("picture")

    pool = get_pool()
    async with pool.acquire() as conn:
        # Google đã tự xác minh email → mọi nhánh dưới đây đều set email_verified = true.
        # 1) Tài khoản Google đã có → cập nhật hồ sơ theo Google như trước.
        row = await conn.fetchrow(
            """
            UPDATE users SET email = $2, display_name = $3, avatar_url = $4, email_verified = true
            WHERE google_id = $1
            RETURNING id, display_name, avatar_url, token_version
            """,
            google_id, email, name, avatar,
        )
        if row is None:
            # 2) Email đã có tài khoản mật khẩu (google_id NULL) → LIÊN KẾT: gắn google_id,
            #    giữ tên đã đăng ký, chỉ lấy avatar Google khi hồ sơ đang trống. Google chứng minh
            #    quyền sở hữu email → row mật khẩu CHƯA xác nhận cũng thành verified, hủy token chờ.
            row = await conn.fetchrow(
                """
                UPDATE users SET google_id = $1, avatar_url = COALESCE(avatar_url, $3),
                                 email_verified = true, verify_token_hash = NULL, verify_token_expires = NULL
                WHERE lower(email) = lower($2) AND google_id IS NULL
                RETURNING id, display_name, avatar_url, token_version
                """,
                google_id, email, avatar,
            )
        if row is None:
            # 3) Người dùng mới hoàn toàn.
            row = await conn.fetchrow(
                """
                INSERT INTO users (google_id, email, display_name, avatar_url, email_verified)
                VALUES ($1, $2, $3, $4, true)
                RETURNING id, display_name, avatar_url, token_version
                """,
                google_id, email, name, avatar,
            )

    # Dùng display_name/avatar từ DB: tài khoản liên kết giữ tên đã đăng ký (Google thuần thì
    # nhánh 1 đã ghi đè theo Google nên không đổi hành vi cũ).
    token = create_token(str(row["id"]), email, row["display_name"], row["avatar_url"], row["token_version"])
    # Không nhét JWT vào URL — phát mã một lần, frontend đổi lấy JWT qua /auth/exchange.
    code = issue(token)
    # Quay lại đúng trang FE đã yêu cầu (vd /admin); validate lại để chắc chắn không open-redirect.
    dest = _safe_next(oauth_next)
    resp = RedirectResponse(f"{FRONTEND_URL}{dest}?code={code}")
    resp.delete_cookie("oauth_state")
    resp.delete_cookie("oauth_next")
    return resp


class _ExchangeBody(BaseModel):
    code: str


@router.post("/auth/exchange")
async def exchange_code(body: _ExchangeBody, request: Request):
    enforce(f"exchange:{_client_ip(request)}", 60, 60)
    token = redeem(body.code)
    if not token:
        raise HTTPException(400, "Mã đăng nhập không hợp lệ hoặc đã hết hạn.")
    return {"token": token}


# ── Đăng ký / đăng nhập bằng email + mật khẩu (song song Google OAuth) ────────
# bcrypt là hàm CPU-bound (~100ms) → chạy qua asyncio.to_thread để không chặn event loop.


class _RegisterBody(BaseModel):
    name: str
    email: str
    password: str
    # Không còn hỏi khoa: thông tin học tập khai ở thẻ bắt buộc sau lần đăng nhập đầu
    # (PUT /auth/me/study-profile). Client cũ còn gửi faculty_id thì Pydantic bỏ qua.


@router.post("/auth/register")
async def register(body: _RegisterBody, request: Request, background: BackgroundTasks):
    enforce(f"register:{_client_ip(request)}", 10, 3600)  # chống spam tạo tài khoản theo IP (kiêm chặn spam mail)
    name = body.name.strip()
    email = body.email.strip().lower()
    if not name or len(name) > 100:
        raise HTTPException(400, "Vui lòng nhập họ và tên hợp lệ.")
    if len(email) > 254 or not _EMAIL_RE.match(email):
        raise HTTPException(400, "Email không hợp lệ.")
    _validate_password(body.password)

    pool = get_pool()
    async with pool.acquire() as conn:
        pw_hash = await asyncio.to_thread(bcrypt.hashpw, body.password.encode(), bcrypt.gensalt())
        token, token_hash = _new_verify_token()

        existing = await conn.fetchrow(
            "SELECT id, password_hash, email_verified FROM users WHERE lower(email) = $1", email
        )
        if existing is not None:
            if existing["password_hash"] is None:
                raise HTTPException(409, "Email này đã đăng nhập bằng Google. Vui lòng dùng nút 'Đăng nhập với Google'.")
            if existing["email_verified"]:
                raise HTTPException(409, "Email đã được đăng ký. Vui lòng đăng nhập.")
            # Tài khoản mật khẩu CHƯA xác nhận email = chưa ai sở hữu → cho GHI ĐÈ đăng ký mới
            # (cứu người gõ nhầm mật khẩu lúc đăng ký — chưa có tính năng quên-mật-khẩu).
            # Không thể dính row Google-linked: liên kết Google luôn set email_verified = true.
            await conn.execute(
                """
                UPDATE users SET display_name = $2, password_hash = $3,
                                 verify_token_hash = $4, verify_token_expires = now() + interval '24 hours'
                WHERE id = $1
                """,
                existing["id"], name, pw_hash.decode(), token_hash,
            )
        else:
            try:
                await conn.execute(
                    """
                    INSERT INTO users (email, display_name, password_hash,
                                       verify_token_hash, verify_token_expires)
                    VALUES ($1, $2, $3, $4, now() + interval '24 hours')
                    """,
                    email, name, pw_hash.decode(), token_hash,
                )
            except asyncpg.UniqueViolationError:  # race giữa check và insert
                raise HTTPException(409, "Email đã được đăng ký. Vui lòng đăng nhập.")

    # Chính sách CHẶT: không tự đăng nhập — phải bấm link trong mail mới đăng nhập được.
    # Mail gửi ở background (sau khi response trả về); lỗi SMTP chỉ log — user bấm "Gửi lại" nếu cần.
    background.add_task(send_verification_email_safe, email, name, _verify_link(token))
    return {"status": "verification_sent", "email": email}


class _PasswordLoginBody(BaseModel):
    email: str
    password: str


@router.post("/auth/login")
async def password_login(body: _PasswordLoginBody, request: Request):
    enforce(f"pwlogin:{_client_ip(request)}", 10, 60)  # theo IP
    email = body.email.strip().lower()
    enforce(f"pwlogin-email:{email}", 5, 60)  # theo email — chặn credential stuffing phân tán
    pool = get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT id, email, display_name, avatar_url, password_hash, email_verified, token_version "
            "FROM users WHERE lower(email) = $1",
            email,
        )
    # Một câu lỗi chung cho cả "không có user" lẫn "sai mật khẩu" — không lộ email nào đã đăng ký.
    if row is None:
        raise HTTPException(401, "Email hoặc mật khẩu không đúng.")
    if row["password_hash"] is None:  # tài khoản Google thuần, chưa đặt mật khẩu
        raise HTTPException(409, "Tài khoản này đăng nhập bằng Google. Vui lòng dùng nút 'Đăng nhập với Google'.")
    ok = await asyncio.to_thread(bcrypt.checkpw, body.password.encode(), row["password_hash"].encode())
    if not ok:
        raise HTTPException(401, "Email hoặc mật khẩu không đúng.")
    # Check SAU bcrypt: sai mật khẩu vẫn nhận 401 chung → không dò được trạng thái xác nhận
    # nếu không biết mật khẩu. 403 là mã riêng để FE hiện nút "Gửi lại email xác nhận".
    if not row["email_verified"]:
        raise HTTPException(403, "Email chưa được xác nhận. Vui lòng kiểm tra hộp thư (kể cả mục Spam) hoặc bấm 'Gửi lại email xác nhận'.")
    return {"token": create_token(str(row["id"]), row["email"], row["display_name"], row["avatar_url"], row["token_version"])}


class _VerifyBody(BaseModel):
    token: str


@router.post("/auth/verify")
async def verify_email(body: _VerifyBody, request: Request):
    enforce(f"verify:{_client_ip(request)}", 20, 3600)  # chống dò token theo IP
    token = body.token.strip()
    if not token or len(token) > 128:
        raise HTTPException(400, "Liên kết xác nhận không hợp lệ.")
    # Tra bằng SHA-256 của token gửi lên (DB không lưu plaintext) — lookup theo index, không lộ timing.
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    pool = get_pool()
    async with pool.acquire() as conn:
        # 1 UPDATE nguyên tử: check hạn + đánh dấu verified + hủy token (dùng 1 lần) — không TOCTOU.
        row = await conn.fetchrow(
            """
            UPDATE users SET email_verified = true, verify_token_hash = NULL, verify_token_expires = NULL
            WHERE verify_token_hash = $1 AND verify_token_expires > now()
            RETURNING id
            """,
            token_hash,
        )
        if row is not None:
            return {"status": "verified"}
        # Phân biệt hết hạn (hash còn trong DB) vs không hợp lệ / đã dùng (hash không còn).
        stale = await conn.fetchval("SELECT 1 FROM users WHERE verify_token_hash = $1", token_hash)
    if stale:
        raise HTTPException(410, "Liên kết xác nhận đã hết hạn. Vui lòng đăng nhập để nhận nút 'Gửi lại email xác nhận'.")
    raise HTTPException(400, "Liên kết xác nhận không hợp lệ hoặc đã được sử dụng.")


class _ResendBody(BaseModel):
    email: str


@router.post("/auth/resend")
async def resend_verification(body: _ResendBody, request: Request, background: BackgroundTasks):
    enforce(f"resend:{_client_ip(request)}", 10, 3600)  # 10/giờ mỗi IP
    email = body.email.strip().lower()
    if len(email) > 254 or not _EMAIL_RE.match(email):
        raise HTTPException(400, "Email không hợp lệ.")
    enforce(f"resend-email:{email}", 1, 60)         # 1/phút mỗi email (khớp cooldown 60s ở FE)
    enforce(f"resend-email-hour:{email}", 5, 3600)  # 5/giờ mỗi email

    pool = get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT id, display_name, password_hash, email_verified FROM users WHERE lower(email) = $1",
            email,
        )
        # Chỉ gửi thật khi: tài khoản mật khẩu tồn tại và CHƯA xác nhận. Token mới thay token cũ
        # (link cũ tự vô hiệu). Mọi trường hợp đều trả câu chung — không lộ email nào tồn tại.
        if row is not None and row["password_hash"] is not None and not row["email_verified"]:
            token, token_hash = _new_verify_token()
            await conn.execute(
                """
                UPDATE users SET verify_token_hash = $2, verify_token_expires = now() + interval '24 hours'
                WHERE id = $1
                """,
                row["id"], token_hash,
            )
            background.add_task(send_verification_email_safe, email, row["display_name"], _verify_link(token))
    return {"status": "sent"}


# ── Đổi mật khẩu (đã đăng nhập) / Quên mật khẩu (chưa đăng nhập, qua email) ───


class _ChangePasswordBody(BaseModel):
    current_password: Optional[str] = None
    new_password: str


@router.post("/auth/change-password")
async def change_password(body: _ChangePasswordBody, user: dict = Depends(get_current_user)):
    enforce(f"changepw:{user['sub']}", 5, 3600)
    _validate_password(body.new_password)

    uid = uuid.UUID(user["sub"])
    pool = get_pool()
    async with pool.acquire() as conn:
        current_hash = await conn.fetchval("SELECT password_hash FROM users WHERE id = $1", uid)
        if current_hash is not None:
            # Tài khoản đã có mật khẩu → bắt buộc xác nhận mật khẩu hiện tại trước khi đổi.
            ok = bool(body.current_password) and await asyncio.to_thread(
                bcrypt.checkpw, body.current_password.encode(), current_hash.encode()
            )
            if not ok:
                raise HTTPException(401, "Mật khẩu hiện tại không đúng.")
        # else: tài khoản Google-only chưa có mật khẩu → cho đặt lần đầu, không cần current_password.
        new_hash = await asyncio.to_thread(bcrypt.hashpw, body.new_password.encode(), bcrypt.gensalt())
        row = await conn.fetchrow(
            """
            UPDATE users SET password_hash = $2, token_version = token_version + 1
            WHERE id = $1
            RETURNING email, display_name, avatar_url, token_version
            """,
            uid, new_hash.decode(),
        )
    # token_version vừa tăng → JWT cũ (kể cả token đang dùng cho request này) bị thu hồi ngay.
    # Phải phát token mới, nếu không FE tự đăng xuất chính người vừa đổi mật khẩu thành công.
    new_token = create_token(str(uid), row["email"], row["display_name"], row["avatar_url"], row["token_version"])
    return {"token": new_token}


class _ForgotPasswordBody(BaseModel):
    email: str


@router.post("/auth/forgot-password")
async def forgot_password(body: _ForgotPasswordBody, request: Request, background: BackgroundTasks):
    enforce(f"forgot:{_client_ip(request)}", 10, 3600)
    email = body.email.strip().lower()
    if len(email) > 254 or not _EMAIL_RE.match(email):
        raise HTTPException(400, "Email không hợp lệ.")
    enforce(f"forgot-email:{email}", 1, 60)         # 1/phút mỗi email
    enforce(f"forgot-email-hour:{email}", 3, 3600)  # 3/giờ mỗi email — chặt hơn resend vì nhạy cảm hơn

    pool = get_pool()
    async with pool.acquire() as conn:
        # Gửi cho MỌI tài khoản tồn tại — kể cả Google-only (đặt mật khẩu lần đầu) và email chưa xác
        # nhận (bấm được link reset tự nó đã chứng minh sở hữu email). Không lộ email nào tồn tại.
        row = await conn.fetchrow(
            "SELECT id, display_name FROM users WHERE lower(email) = $1", email
        )
        if row is not None:
            token, token_hash = _new_reset_token()
            await conn.execute(
                """
                UPDATE users SET reset_token_hash = $2, reset_token_expires = now() + interval '1 hour'
                WHERE id = $1
                """,
                row["id"], token_hash,
            )
            background.add_task(send_password_reset_email_safe, email, row["display_name"], _reset_link(token))
    return {"status": "sent"}


class _ResetPasswordBody(BaseModel):
    token: str
    new_password: str


@router.post("/auth/reset-password")
async def reset_password(body: _ResetPasswordBody, request: Request):
    enforce(f"reset:{_client_ip(request)}", 20, 3600)
    _validate_password(body.new_password)
    token = body.token.strip()
    if not token or len(token) > 128:
        raise HTTPException(400, "Liên kết đặt lại mật khẩu không hợp lệ.")
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    new_hash = await asyncio.to_thread(bcrypt.hashpw, body.new_password.encode(), bcrypt.gensalt())

    pool = get_pool()
    async with pool.acquire() as conn:
        # 1 UPDATE nguyên tử: check hạn + đặt mật khẩu + hủy token (dùng 1 lần) — không TOCTOU.
        # email_verified = true luôn: bấm được link nghĩa là đã chứng minh sở hữu email (giống
        # cách Google-link tự động verify ở google_callback). token_version + 1 để thu hồi JWT cũ.
        row = await conn.fetchrow(
            """
            UPDATE users SET password_hash = $2, email_verified = true, token_version = token_version + 1,
                             reset_token_hash = NULL, reset_token_expires = NULL,
                             verify_token_hash = NULL, verify_token_expires = NULL
            WHERE reset_token_hash = $1 AND reset_token_expires > now()
            RETURNING id
            """,
            token_hash, new_hash.decode(),
        )
        if row is not None:
            return {"status": "reset"}
        # Phân biệt hết hạn (hash còn trong DB) vs không hợp lệ / đã dùng (hash không còn).
        stale = await conn.fetchval("SELECT 1 FROM users WHERE reset_token_hash = $1", token_hash)
    if stale:
        raise HTTPException(410, "Liên kết đặt lại mật khẩu đã hết hạn. Vui lòng yêu cầu liên kết mới.")
    raise HTTPException(400, "Liên kết đặt lại mật khẩu không hợp lệ hoặc đã được sử dụng.")


@router.get("/auth/me")
async def get_me(user: dict = Depends(get_current_user)):
    # name/avatar đến từ JWT; alias và thông tin học tập là thuộc tính hồ sơ, đọc tươi từ DB vì đổi được
    # lúc chạy và không nằm trong JWT. faculty_id chọn sẵn kho khoa khi đăng tài liệu; school NULL nghĩa
    # là chưa khai thông tin học tập ⇒ frontend hiện thẻ bắt buộc.
    pool = get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT alias, faculty_id, school, major_id, entry_year, password_hash, created_at
            FROM users WHERE id = $1
            """,
            uuid.UUID(user["sub"]),
        )
    return {
        **user,
        "alias": row["alias"] if row else None,
        "faculty_id": row["faculty_id"] if row else None,
        "school": row["school"] if row else None,
        "major_id": row["major_id"] if row else None,
        "entry_year": row["entry_year"] if row else None,
        "has_password": row["password_hash"] is not None if row else False,
        # Ngày lập tài khoản — trang hồ sơ (/profile) hiện "Tham gia từ tháng M/YYYY". Cột đã có từ
        # migration 004; JWT không chở nó nên frontend lấy qua đây cùng lượt với alias/faculty_id.
        "created_at": row["created_at"].isoformat() if row else None,
        "is_admin": is_admin_email(user.get("email")),
    }


class _AliasBody(BaseModel):
    alias: Optional[str] = None


@router.patch("/auth/me")
async def update_alias(body: _AliasBody, request: Request, user: dict = Depends(get_current_user)):
    enforce(f"alias:{user['sub']}", 30, 60)  # chống spam đổi bí danh
    alias = (body.alias or "").strip()[:50] or None  # rỗng → NULL (xóa bí danh); chặn độ dài
    pool = get_pool()
    async with pool.acquire() as conn:
        await conn.execute("UPDATE users SET alias = $1 WHERE id = $2", alias, uuid.UUID(user["sub"]))
    return {"alias": alias}


# Năm nhập học sớm nhất chấp nhận: khoá 1 của ĐH Tổng hợp Hà Nội (tiền thân ĐH KHTN) nhập học năm 1956.
_MIN_ENTRY_YEAR = 1956


class _StudyProfileBody(BaseModel):
    school: Literal["hus", "other"]
    major_id: Optional[str] = None
    entry_year: Optional[int] = None


@router.put("/auth/me/study-profile")
async def update_study_profile(body: _StudyProfileBody, user: dict = Depends(get_current_user)):
    """Ghi thông tin học tập từ thẻ bắt buộc sau đăng nhập hoặc từ trang /account.

    hus: cần ngành + năm nhập học. Khoa KHÔNG nhận từ client mà suy từ ngành, nên khoa luôn khớp ngành
    (FK kép của migration 092 chặn thêm một lớp). other: xoá khoa, ngành, năm.

    Đổi khoa ở đây không chuyển kho các tài liệu đã đăng: trigger 079 chỉ gán documents.faculty_id lúc INSERT."""
    enforce(f"study:{user['sub']}", 30, 60)
    user_id = uuid.UUID(user["sub"])
    pool = get_pool()
    async with pool.acquire() as conn:
        if body.school == "other":
            faculty_id = major_id = entry_year = None
        else:
            # Ngành giả 'chung' và ngành của khoa không phải khoa thật (section <> 'khoa') không chọn được.
            faculty_id = await conn.fetchval(
                """
                SELECT m.faculty_id FROM majors m JOIN faculties f ON f.id = m.faculty_id
                WHERE m.id = $1 AND m.id <> 'chung' AND f.section = 'khoa'
                """,
                body.major_id or "",
            )
            if faculty_id is None:
                raise HTTPException(400, "Ngành không hợp lệ.")
            year_now = academic_year.hom_nay_vn().year
            if body.entry_year is None or not _MIN_ENTRY_YEAR <= body.entry_year <= year_now:
                raise HTTPException(400, "Năm nhập học không hợp lệ.")
            major_id, entry_year = body.major_id, body.entry_year
        await conn.execute(
            "UPDATE users SET school = $2, faculty_id = $3, major_id = $4, entry_year = $5 WHERE id = $1",
            user_id, body.school, faculty_id, major_id, entry_year,
        )
    return {"school": body.school, "faculty_id": faculty_id, "major_id": major_id, "entry_year": entry_year}
