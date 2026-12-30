"""
Module auth.py: JWT tạo/giải mã/hết hạn, phân quyền admin.

Lớp bảo mật nền tảng: nếu create_token / _decode / require_admin hỏng, toàn bộ hệ thống mất
kiểm soát truy cập. Test thuần (không DB) vì module chỉ dùng JWT_SECRET từ env.
"""

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import jwt
import pytest
from fastapi import HTTPException

from app.auth import (
    _ALGORITHM,
    _EXPIRE_DAYS,
    _decode,
    create_token,
    get_current_user,
    get_optional_user,
    is_admin_email,
    require_admin,
)
from app.config import JWT_SECRET


def test_create_token_tra_chuoi():
    """create_token phải trả chuỗi JWT non-empty — rỗng thì mọi request đều 401."""
    token = create_token("user-1", "a@b.com", "Name", None)
    assert isinstance(token, str) and len(token) > 0


def test_token_round_trip():
    """Encode rồi decode phải giữ nguyên payload — lệch bất kỳ trường nào thì identity bị sai."""
    token = create_token("user-1", "a@b.com", "Tên", "https://avatar.png", token_version=3)
    payload = jwt.decode(token, JWT_SECRET, algorithms=[_ALGORITHM])
    assert payload["sub"] == "user-1"
    assert payload["email"] == "a@b.com"
    assert payload["name"] == "Tên"
    assert payload["avatar"] == "https://avatar.png"
    assert "jti" in payload, "jti (định danh token) phải có mặt để hỗ trợ thu hồi sau này"
    assert payload["ver"] == 3, "ver phải khớp token_version truyền vào — đối chiếu ở _decode_and_check_version"
    assert "exp" in payload


def test_create_token_ver_mac_dinh_0():
    """Không truyền token_version → mặc định 0 (khớp DEFAULT 0 của cột users.token_version)."""
    token = create_token("user-1", "a@b.com", "Name", None)
    payload = jwt.decode(token, JWT_SECRET, algorithms=[_ALGORITHM])
    assert payload["ver"] == 0


def test_token_het_han():
    """Token quá _EXPIRE_DAYS phải bị từ chối — nếu không, token bị lộ sẽ sống mãi."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": "user-1", "email": "a@b.com", "name": "N", "avatar": None,
        "iat": now - timedelta(days=_EXPIRE_DAYS + 1),
        "exp": now - timedelta(days=1),
        "jti": "test",
    }
    token = jwt.encode(payload, JWT_SECRET, algorithm=_ALGORITHM)
    with pytest.raises(HTTPException) as exc_info:
        _decode(token)
    assert exc_info.value.status_code == 401
    assert "expired" in exc_info.value.detail.lower()


def test_token_sai_secret():
    """Token ký bằng secret khác phải bị từ chối — chống giả mạo JWT."""
    payload = {
        "sub": "user-1", "email": "a@b.com",
        "exp": datetime.now(timezone.utc) + timedelta(hours=1),
    }
    token = jwt.encode(payload, "wrong-secret-not-matching", algorithm=_ALGORITHM)
    with pytest.raises(HTTPException) as exc_info:
        _decode(token)
    assert exc_info.value.status_code == 401


def test_token_rong():
    """Chuỗi rỗng không phải JWT hợp lệ — phải bị từ chối."""
    with pytest.raises(HTTPException) as exc_info:
        _decode("")
    assert exc_info.value.status_code == 401


async def test_get_current_user_khong_co_credentials():
    """Không có header Authorization → 401. Đây là cổng bảo vệ chính.

    get_current_user giờ là async (cần tra token_version qua DB) nhưng nhánh thiếu credentials
    raise NGAY, trước khi chạm DB — nên test này chạy được mà không cần pool.
    """
    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(MagicMock(), credentials=None)
    assert exc_info.value.status_code == 401


async def test_get_optional_user_khong_co_credentials():
    """Không có token → trả None (cho xem như khách), KHÔNG raise."""
    assert await get_optional_user(MagicMock(), credentials=None) is None


async def test_get_optional_user_token_hong():
    """Token sai/hỏng → trả None. Nếu raise thì khách bị đá khỏi trang công khai.

    JWT không hợp lệ bị _decode từ chối trước khi kịp tra DB → cũng không cần pool.
    """
    cred = MagicMock()
    cred.credentials = "not-a-valid-jwt"
    assert await get_optional_user(MagicMock(), credentials=cred) is None


def test_is_admin_email_khop(monkeypatch):
    """Email nằm trong ADMIN_EMAILS (case-insensitive) → True."""
    monkeypatch.setattr("app.auth.ADMIN_EMAILS", {"admin@test.local"})
    assert is_admin_email("admin@test.local") is True
    assert is_admin_email("ADMIN@TEST.LOCAL") is True


def test_is_admin_email_khong_khop(monkeypatch):
    """Email ngoài danh sách → False. Sai thì ai cũng là admin."""
    monkeypatch.setattr("app.auth.ADMIN_EMAILS", {"admin@test.local"})
    assert is_admin_email("user@test.local") is False


def test_is_admin_email_none_va_rong():
    """None và chuỗi rỗng phải trả False — tránh crash khi JWT thiếu trường email."""
    assert is_admin_email(None) is False
    assert is_admin_email("") is False


def test_require_admin_user_thuong(monkeypatch):
    """User thường (email không trong ADMIN_EMAILS) → 403. Đây là hàng rào admin."""
    monkeypatch.setattr("app.auth.ADMIN_EMAILS", {"admin@test.local"})
    user = {"sub": "user-1", "email": "user@test.local", "name": "U"}
    with pytest.raises(HTTPException) as exc_info:
        require_admin(user=user)
    assert exc_info.value.status_code == 403
