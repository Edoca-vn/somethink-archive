"""
Rate-limit in-memory (fixed-window) — không phụ thuộc thư viện ngoài.

Đếm theo từng `key` (vd "label:<user_id>", "upload:<user_id>", "login:<ip>") trong một cửa sổ
thời gian cố định. Vượt ngưỡng → raise HTTP 429. Trạng thái lưu ở RAM của tiến trình.

Lưu ý: hiệu lực trên phạm vi 1 tiến trình. Backend hiện chạy uvicorn 1 worker nên đủ chính xác;
nếu scale nhiều worker/instance thì ngưỡng thực tế sẽ nhân theo số tiến trình (cần Redis nếu muốn
chính xác toàn cục).
"""

import time

from fastapi import HTTPException

# key -> (reset_at_monotonic, count_in_window)
_buckets: dict[str, tuple[float, int]] = {}
_last_sweep = 0.0
_SWEEP_INTERVAL = 600  # dọn key hết hạn tối đa mỗi 10 phút


def _maybe_sweep(now: float) -> None:
    """Xoá lười các key đã hết cửa sổ để dict không phình vô hạn."""
    global _last_sweep
    if now - _last_sweep < _SWEEP_INTERVAL:
        return
    _last_sweep = now
    for k in [k for k, (reset_at, _) in _buckets.items() if now >= reset_at]:
        _buckets.pop(k, None)


def enforce(key: str, max_calls: int, window_s: int) -> None:
    """Tính thêm 1 lần gọi cho `key`; nếu vượt `max_calls` trong `window_s` → HTTP 429."""
    now = time.monotonic()
    _maybe_sweep(now)

    reset_at, count = _buckets.get(key, (now + window_s, 0))
    if now >= reset_at:  # cửa sổ cũ đã hết → mở cửa sổ mới
        reset_at, count = now + window_s, 0

    count += 1
    _buckets[key] = (reset_at, count)

    if count > max_calls:
        retry_after = max(int(reset_at - now), 1)
        raise HTTPException(
            status_code=429,
            detail="Bạn đã vượt quá giới hạn cho phép, vui lòng thử lại sau.",
            headers={"Retry-After": str(retry_after)},
        )
