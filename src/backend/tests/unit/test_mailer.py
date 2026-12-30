"""
Module mailer.py: gửi email xác nhận qua SMTP.

Test thuần — KHÔNG gửi mail thật. Kiểm tra: SMTP_HOST rỗng → chỉ log; wrapper async nuốt lỗi
SMTP thay vì crash BackgroundTask.
"""

import logging


def test_smtp_rong_chi_log(monkeypatch, caplog):
    """SMTP_HOST rỗng (dev/test) → không gọi smtplib, chỉ log warning. Gọi smtplib = lỗi mạng."""
    monkeypatch.setattr("app.mailer.SMTP_HOST", "")
    from app.mailer import send_verification_email

    with caplog.at_level(logging.WARNING, logger="mailer"):
        send_verification_email("test@example.com", "Test User", "https://link.test/verify")
    assert any("SMTP chưa cấu hình" in r.message for r in caplog.records)


async def test_send_safe_nuot_loi(monkeypatch):
    """Exception trong send → chỉ log, không raise. Raise thì BackgroundTask crash im lặng."""

    def _boom(*args, **kwargs):
        raise ConnectionRefusedError("SMTP down")

    monkeypatch.setattr("app.mailer.send_verification_email", _boom)
    from app.mailer import send_verification_email_safe

    # Phải KHÔNG raise — BackgroundTasks chạy sau response, lỗi chỉ log
    await send_verification_email_safe("test@example.com", "Test", "https://link.test/verify")


def test_reset_smtp_rong_chi_log(monkeypatch, caplog):
    """SMTP_HOST rỗng (dev/test) → không gọi smtplib, chỉ log warning. Gọi smtplib = lỗi mạng."""
    monkeypatch.setattr("app.mailer.SMTP_HOST", "")
    from app.mailer import send_password_reset_email

    with caplog.at_level(logging.WARNING, logger="mailer"):
        send_password_reset_email("test@example.com", "Test User", "https://link.test/reset-password?token=abc")
    assert any("link đặt lại mật khẩu" in r.message for r in caplog.records)


async def test_reset_send_safe_nuot_loi(monkeypatch):
    """Exception trong send → chỉ log, không raise. Raise thì BackgroundTask crash im lặng."""

    def _boom(*args, **kwargs):
        raise ConnectionRefusedError("SMTP down")

    monkeypatch.setattr("app.mailer.send_password_reset_email", _boom)
    from app.mailer import send_password_reset_email_safe

    await send_password_reset_email_safe("test@example.com", "Test", "https://link.test/reset-password?token=abc")
