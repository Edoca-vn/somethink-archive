"""
Module ratelimit.py: fixed-window rate limit in-memory.

Hỏng ở đây thì hoặc (a) người dùng bình thường bị chặn oan, hoặc (b) attacker brute-force
thoải mái. Test thuần, không DB, dùng key duy nhất để cô lập giữa các ca.
"""

import uuid

import pytest
from fastapi import HTTPException

from app.ratelimit import _buckets, enforce


def _unique_key() -> str:
    """Key duy nhất mỗi test — tránh state leak giữa các ca."""
    return f"test-rl:{uuid.uuid4()}"


def test_trong_nguong_khong_nem():
    """N lần gọi ≤ max_calls → không raise. Chặn oan = người dùng bình thường bị 429."""
    key = _unique_key()
    for _ in range(5):
        enforce(key, max_calls=5, window_s=60)


def test_vuot_nguong_nem_429():
    """Lần thứ max_calls+1 → 429. Không chặn = brute-force mật khẩu thoải mái."""
    key = _unique_key()
    for _ in range(3):
        enforce(key, max_calls=3, window_s=60)
    with pytest.raises(HTTPException) as exc_info:
        enforce(key, max_calls=3, window_s=60)
    assert exc_info.value.status_code == 429


def test_header_retry_after():
    """429 phải có Retry-After > 0 — client biết khi nào thử lại thay vì spam liên tục."""
    key = _unique_key()
    enforce(key, max_calls=1, window_s=300)
    with pytest.raises(HTTPException) as exc_info:
        enforce(key, max_calls=1, window_s=300)
    assert int(exc_info.value.headers["Retry-After"]) > 0


def test_cua_so_moi_reset_dem():
    """Hết window → đếm lại từ 0. Nếu không reset thì user bị chặn vĩnh viễn."""
    key = _unique_key()
    for _ in range(3):
        enforce(key, max_calls=3, window_s=60)
    # Giả lập cửa sổ cũ đã hết bằng cách đặt reset_at về quá khứ
    _, count = _buckets[key]
    _buckets[key] = (0.0, count)  # monotonic 0 < now → cửa sổ mới
    enforce(key, max_calls=3, window_s=60)  # phải được — cửa sổ mới, đếm lại từ 0


def test_key_khac_doc_lap():
    """Hai key khác nhau đếm riêng — user A không ảnh hưởng quota user B."""
    key_a = _unique_key()
    key_b = _unique_key()
    for _ in range(5):
        enforce(key_a, max_calls=5, window_s=60)
    # key_a đã dùng hết quota, key_b vẫn phải dùng được
    enforce(key_b, max_calls=5, window_s=60)
