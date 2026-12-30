"""
Mã đổi token một lần cho luồng OAuth.

Thay vì nhét JWT (dài hạn) vào URL redirect — dễ lọt access log/Referer — callback lưu JWT dưới một
`code` ngẫu nhiên ngắn hạn trong RAM, frontend đổi `code` lấy JWT đúng MỘT lần qua POST /auth/exchange.

Lưu ý: hiệu lực trên phạm vi 1 tiến trình (uvicorn 1 worker). Code sống rất ngắn (≤60s) và dùng một
lần nên việc không chia sẻ giữa worker/instance hay mất khi restart đều chấp nhận được.
"""

import secrets
import time

_TTL_SECONDS = 60
# code -> (expires_at_monotonic, jwt)
_codes: dict[str, tuple[float, str]] = {}
_last_sweep = 0.0
_SWEEP_INTERVAL = 120  # dọn code hết hạn tối đa mỗi 2 phút


def _sweep(now: float) -> None:
    """Xoá lười các code đã hết hạn để dict không phình."""
    global _last_sweep
    if now - _last_sweep < _SWEEP_INTERVAL:
        return
    _last_sweep = now
    for k in [k for k, (exp, _) in _codes.items() if now >= exp]:
        _codes.pop(k, None)


def issue(token: str) -> str:
    """Tạo code một lần cho `token`, trả code để đính vào URL redirect."""
    now = time.monotonic()
    _sweep(now)
    code = secrets.token_urlsafe(32)  # ~256-bit, không đoán được
    _codes[code] = (now + _TTL_SECONDS, token)
    return code


def redeem(code: str) -> str | None:
    """Đổi code lấy token đúng MỘT lần. Sai / hết hạn / đã dùng → None."""
    now = time.monotonic()
    entry = _codes.pop(code, None)  # pop = đảm bảo dùng một lần
    if entry is None:
        return None
    expires_at, token = entry
    return None if now >= expires_at else token
