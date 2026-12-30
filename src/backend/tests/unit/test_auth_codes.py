"""
Module auth_codes.py: mã đổi token một lần cho OAuth redirect.

code sống ngắn (≤60s), dùng đúng 1 lần. Hỏng ở đây thì hoặc token lộ ra URL (không dùng code)
hoặc code dùng lại được (attacker chặn URL = có token vĩnh viễn).
"""

import time

from app.auth_codes import _codes, _TTL_SECONDS, issue, redeem


def test_issue_redeem_thanh_cong():
    """issue → redeem trong TTL phải trả đúng token gốc — dây chính của luồng OAuth."""
    token = "jwt-test-token-roundtrip"
    code = issue(token)
    assert redeem(code) == token


def test_redeem_chi_mot_lan():
    """code dùng lại → None. Nếu dùng được nhiều lần thì attacker chặn URL = có token vĩnh viễn."""
    code = issue("jwt-once-only")
    assert redeem(code) == "jwt-once-only"
    assert redeem(code) is None


def test_code_sai_tra_none():
    """code bịa đặt → None. Nếu trả token thì đoán code = bypass OAuth."""
    assert redeem("hoàn-toàn-bịa-đặt-không-tồn-tại") is None


def test_code_het_han_tra_none():
    """code quá TTL → None. Nếu không, code lộ trong access log = lỗ hổng kéo dài."""
    code = issue("jwt-expire-test")
    # Ép hết hạn bằng cách đặt expires_at về quá khứ
    _, jwt_val = _codes[code]
    _codes[code] = (time.monotonic() - 1, jwt_val)
    assert redeem(code) is None


def test_sweep_don_code_cu():
    """sweep() phải dọn code hết hạn — nếu không, dict phình vô hạn khi load cao."""
    import app.auth_codes as mod

    now = time.monotonic()
    code = issue("jwt-sweep-test")
    _, jwt_val = _codes[code]
    _codes[code] = (now - 1, jwt_val)  # ép hết hạn

    # `_sweep` tự bỏ qua nếu chưa đủ `_SWEEP_INTERVAL` kể từ lần quét trước ⇒ phải lùi `_last_sweep`
    # để nó chịu chạy.
    # 🚨 KHÔNG đặt `_last_sweep = 0.0`: `time.monotonic()` đếm từ lúc MÁY KHỞI ĐỘNG, nên trên một
    # runner CI vừa boot thì `now` chỉ khoảng 20s — nhỏ hơn `_SWEEP_INTERVAL` (120) — và sweep lặng
    # lẽ thoát sớm. Đúng ca đã xảy ra: xanh ở máy dev (uptime hàng giờ), đỏ ở CI. Trừ lùi TỪ `now`
    # thì đúng ở mọi uptime.
    old_last_sweep = mod._last_sweep
    mod._last_sweep = now - mod._SWEEP_INTERVAL - 1
    try:
        mod._sweep(now)
        assert code not in _codes, "sweep không dọn code hết hạn"
    finally:
        # Trả lại state toàn cục kể cả khi assert hỏng — không thì ca sau nhận một module đã bị sửa.
        mod._last_sweep = old_last_sweep
        _codes.pop(code, None)
