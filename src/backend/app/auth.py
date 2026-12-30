from datetime import datetime, timedelta, timezone
from typing import Optional
import secrets
import uuid
import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from .config import ADMIN_EMAILS, JWT_SECRET
from .db import get_pool

_ALGORITHM = "HS256"
_EXPIRE_DAYS = 30
_bearer = HTTPBearer(auto_error=False)


def create_token(user_id: str, email: str, name: str, avatar: Optional[str], token_version: int = 0) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "email": email,
        "name": name,
        "avatar": avatar,
        "iat": now,
        "jti": secrets.token_urlsafe(16),  # định danh token (sẵn cho audit/thu hồi sau)
        "ver": token_version,  # đối chiếu với users.token_version — đổi/reset mật khẩu bump số này để thu hồi JWT cũ
        "exp": now + timedelta(days=_EXPIRE_DAYS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=_ALGORITHM)


def _decode(token: str) -> dict:
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")


async def _decode_and_check_version(token: str) -> dict:
    """Decode JWT rồi đối chiếu users.token_version — cho phép thu hồi JWT cũ ngay khi đổi/reset mật khẩu.

    Thêm 1 SELECT DB mỗi request có auth (trước đây get_current_user hoàn toàn stateless); đánh đổi
    đã chốt để mật khẩu đổi xong thì các JWT cũ mất hiệu lực ngay, không phải chờ hết hạn (30 ngày).
    """
    payload = _decode(token)
    pool = get_pool()
    async with pool.acquire() as conn:
        current_ver = await conn.fetchval(
            "SELECT token_version FROM users WHERE id = $1", uuid.UUID(payload["sub"])
        )
    if current_ver is None or current_ver != payload.get("ver", 0):
        raise HTTPException(status_code=401, detail="Token expired")
    return payload


def _note_user(request: Request, payload: dict) -> None:
    """Ghi người dùng vào `request.state` để dòng access log của `app/middleware.py` biết ai gọi."""
    request.state.user_id = payload.get("sub")


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
) -> dict:
    if not credentials:
        raise HTTPException(status_code=401, detail="Not authenticated")
    payload = await _decode_and_check_version(credentials.credentials)
    _note_user(request, payload)
    return payload


async def get_optional_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
) -> Optional[dict]:
    """Như get_current_user nhưng KHÔNG bắt buộc: thiếu/sai/hết hạn/thu hồi token → None (vẫn cho xem)."""
    if not credentials:
        return None
    try:
        payload = await _decode_and_check_version(credentials.credentials)
    except HTTPException:
        return None  # token hỏng/hết hạn/thu hồi → coi như khách
    _note_user(request, payload)
    return payload


def is_admin_email(email: Optional[str]) -> bool:
    """Email có nằm trong allowlist ADMIN_EMAILS không (so khớp lowercase)."""
    return bool(email) and email.lower() in ADMIN_EMAILS


def require_admin(user: dict = Depends(get_current_user)) -> dict:
    """Như get_current_user nhưng bắt buộc email ∈ ADMIN_EMAILS, ngược lại 403.

    Kiểm tra tươi theo env mỗi request (admin không nằm trong JWT) → đổi ADMIN_EMAILS có
    hiệu lực ngay, không cần phát lại token. Gắn vào endpoint admin: Depends(require_admin).
    """
    if not is_admin_email(user.get("email")):
        raise HTTPException(status_code=403, detail="Admin access required")
    return user
