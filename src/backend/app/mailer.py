"""Gửi email qua SMTP chuẩn (stdlib smtplib — không thêm dependency).

Provider-agnostic: Resend/Brevo/Gmail/SES đều dùng được, chỉ khác SMTP_* env.
smtplib là blocking → LUÔN gọi qua asyncio.to_thread (giống pattern bcrypt trong routes/auth.py).
"""
import asyncio
import logging
import smtplib
import ssl
from email.message import EmailMessage

from .config import SMTP_FROM, SMTP_HOST, SMTP_PASSWORD, SMTP_PORT, SMTP_USER

logger = logging.getLogger("mailer")


def send_verification_email(to_email: str, name: str, link: str) -> None:
    """Gửi mail xác nhận đăng ký (SYNC, blocking — gọi qua to_thread).

    Dev fallback: SMTP_HOST rỗng → không gửi, log link ra log backend để test flow không cần mail.
    """
    if not SMTP_HOST:
        logger.warning("SMTP chưa cấu hình — link xác nhận cho %s: %s", to_email, link)
        return

    msg = EmailMessage()
    msg["Subject"] = "Xác nhận email của bạn — Some think"
    msg["From"] = SMTP_FROM
    msg["To"] = to_email

    # Bản plain-text (fallback cho client không render HTML).
    msg.set_content(
        f"Chào {name},\n\n"
        "Cảm ơn bạn đã đăng ký tài khoản Some think — kho tài liệu HUS.\n"
        "Vui lòng mở liên kết sau để xác nhận email của bạn (có hiệu lực trong 24 giờ):\n\n"
        f"{link}\n\n"
        "Nếu bạn không đăng ký tài khoản này, hãy bỏ qua email này.\n"
    )
    # Bản HTML: nút màu thương hiệu #0056b3; font Arial (email client không có Inter).
    msg.add_alternative(
        f"""\
<div style="font-family: Arial, sans-serif; max-width: 480px; margin: 0 auto; color: #374151;">
  <h2 style="color: #0056b3; margin-bottom: 8px;">Some think</h2>
  <p>Chào <strong>{name}</strong>,</p>
  <p>Cảm ơn bạn đã đăng ký tài khoản <strong>Some think</strong> — kho tài liệu HUS.
     Bấm nút bên dưới để xác nhận email của bạn:</p>
  <p style="text-align: center; margin: 24px 0;">
    <a href="{link}"
       style="background: #0056b3; color: #ffffff; text-decoration: none;
              padding: 12px 28px; border-radius: 4px; font-weight: bold; display: inline-block;">
      Xác nhận email
    </a>
  </p>
  <p style="font-size: 13px; color: #6b7280;">Liên kết có hiệu lực trong <strong>24 giờ</strong>.
     Nếu nút không hoạt động, sao chép liên kết sau vào trình duyệt:</p>
  <p style="font-size: 12px; word-break: break-all; color: #6b7280;">{link}</p>
  <p style="font-size: 13px; color: #6b7280;">Nếu bạn không đăng ký tài khoản này, hãy bỏ qua email này.</p>
</div>
""",
        subtype="html",
    )

    # Transport theo port: 465 = SMTPS (TLS ngay từ đầu); khác (587) = plain + STARTTLS.
    # EC2 chặn outbound port 25 nên chỉ dùng cổng submission 465/587.
    if SMTP_PORT == 465:
        server = smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=20)
    else:
        server = smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=20)
        server.starttls(context=ssl.create_default_context())
    with server:
        server.login(SMTP_USER, SMTP_PASSWORD)
        server.send_message(msg)


async def send_verification_email_safe(to_email: str, name: str, link: str) -> None:
    """Wrapper cho BackgroundTasks: chạy sau khi response đã trả, nuốt lỗi SMTP (chỉ log).

    Người dùng không thấy lỗi gửi mail — đường khôi phục là nút "Gửi lại email xác nhận".
    """
    try:
        await asyncio.to_thread(send_verification_email, to_email, name, link)
    except Exception:
        logger.exception("Gửi email xác nhận tới %s thất bại", to_email)


def send_password_reset_email(to_email: str, name: str, link: str) -> None:
    """Gửi mail đặt/đổi mật khẩu (SYNC, blocking — gọi qua to_thread).

    Dùng chung cho cả quên-mật-khẩu thật lẫn tài khoản Google-only đặt mật khẩu lần đầu — nội dung
    dùng chữ trung tính "đặt/đổi mật khẩu" để đúng cho cả hai trường hợp.
    Dev fallback: SMTP_HOST rỗng → không gửi, log link ra log backend để test flow không cần mail.
    """
    if not SMTP_HOST:
        logger.warning("SMTP chưa cấu hình — link đặt lại mật khẩu cho %s: %s", to_email, link)
        return

    msg = EmailMessage()
    msg["Subject"] = "Đặt lại mật khẩu — Some think"
    msg["From"] = SMTP_FROM
    msg["To"] = to_email

    msg.set_content(
        f"Chào {name},\n\n"
        "Chúng tôi nhận được yêu cầu đặt/đổi mật khẩu cho tài khoản Some think của bạn.\n"
        "Vui lòng mở liên kết sau để đặt mật khẩu mới (có hiệu lực trong 1 giờ):\n\n"
        f"{link}\n\n"
        "Nếu bạn không yêu cầu, hãy bỏ qua email này — mật khẩu hiện tại của bạn vẫn an toàn.\n"
    )
    msg.add_alternative(
        f"""\
<div style="font-family: Arial, sans-serif; max-width: 480px; margin: 0 auto; color: #374151;">
  <h2 style="color: #0056b3; margin-bottom: 8px;">Some think</h2>
  <p>Chào <strong>{name}</strong>,</p>
  <p>Chúng tôi nhận được yêu cầu đặt/đổi mật khẩu cho tài khoản <strong>Some think</strong> của bạn.
     Bấm nút bên dưới để đặt mật khẩu mới:</p>
  <p style="text-align: center; margin: 24px 0;">
    <a href="{link}"
       style="background: #0056b3; color: #ffffff; text-decoration: none;
              padding: 12px 28px; border-radius: 4px; font-weight: bold; display: inline-block;">
      Đặt mật khẩu mới
    </a>
  </p>
  <p style="font-size: 13px; color: #6b7280;">Liên kết có hiệu lực trong <strong>1 giờ</strong>.
     Nếu nút không hoạt động, sao chép liên kết sau vào trình duyệt:</p>
  <p style="font-size: 12px; word-break: break-all; color: #6b7280;">{link}</p>
  <p style="font-size: 13px; color: #6b7280;">Nếu bạn không yêu cầu, hãy bỏ qua email này — mật khẩu
     hiện tại của bạn vẫn an toàn.</p>
</div>
""",
        subtype="html",
    )

    if SMTP_PORT == 465:
        server = smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=20)
    else:
        server = smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=20)
        server.starttls(context=ssl.create_default_context())
    with server:
        server.login(SMTP_USER, SMTP_PASSWORD)
        server.send_message(msg)


async def send_password_reset_email_safe(to_email: str, name: str, link: str) -> None:
    """Wrapper cho BackgroundTasks: chạy sau khi response đã trả, nuốt lỗi SMTP (chỉ log)."""
    try:
        await asyncio.to_thread(send_password_reset_email, to_email, name, link)
    except Exception:
        logger.exception("Gửi email đặt lại mật khẩu tới %s thất bại", to_email)
