"""
Đọc og:title/og:description (kiểu preview Discord/Slack) của 1 link WEB THƯỜNG (ngoài Drive) để
auto-fill ô "Tiêu đề"/"Mô tả" ở form đăng — không lấy ảnh, không đoán tác giả/môn (web thường không có
tín hiệu này). Lỗi/không đọc được → trả None, degrade êm, người dùng điền tay như hiện tại.

Đây là lần đầu server tự GET tới 1 URL BẤT KỲ do người dùng nhập (khác Drive — luôn gọi 1 host cố định
www.googleapis.com) nên có khiên chắn SSRF: chặn host resolve ra IP private/loopback/link-local (bao gồm
169.254.169.254 — cloud metadata) ở CẢ url gốc lẫn từng hop redirect, giới hạn số hop, giới hạn byte đọc,
chỉ xử lý text/html. Còn 1 khe hở lý thuyết (DNS-rebinding giữa lúc validate và lúc httpx connect thật) —
chấp nhận cho v1 vì endpoint yêu cầu đăng nhập + rate-limit 200 lần/ngày/user, không phải oracle công khai.
"""

import asyncio
import ipaddress
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Optional
from urllib.parse import urljoin, urlparse

import httpx

WEBPREVIEW_TIMEOUT_S = 8.0          # ngắn hơn Drive (20s) — host lạ, không đáng tin như Drive API
WEBPREVIEW_MAX_BYTES = 300 * 1024   # trần đọc thân trang (đủ cho <head> hầu hết site) — không tải hết trang
WEBPREVIEW_MAX_REDIRECTS = 3        # vượt trần → coi như không đọc được
TITLE_MAX_CHARS = 200               # khớp cap title_from_url() trong drive.py
DESCRIPTION_MAX_CHARS = 200         # đã chốt cùng người dùng — ô "Mô tả" là mô tả NGẮN

_USER_AGENT = "Mozilla/5.0 (compatible; SomethinkBot/1.0)"
_REDIRECT_CODES = (301, 302, 303, 307, 308)


@dataclass
class WebPreview:
    title: Optional[str] = None
    description: Optional[str] = None


class _StopParsing(Exception):
    """Ném ra ngay khi đóng thẻ </head> — khỏi phải parse hết phần <body> (thường rất dài)."""


class _MetaParser(HTMLParser):
    """Quét <head>: ưu tiên og:title/og:description, fallback <title>/meta name=description. HTMLParser
    tự unescape entity trong attribute value + handle_data (convert_charrefs=True mặc định) nên không cần
    html.unescape() thêm."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title: Optional[str] = None
        self.og_title: Optional[str] = None
        self.description: Optional[str] = None
        self.og_description: Optional[str] = None
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
            return
        if tag != "meta":
            return
        d = dict(attrs)
        content = (d.get("content") or "").strip()
        if not content:
            return
        prop = (d.get("property") or "").strip().lower()
        name = (d.get("name") or "").strip().lower()
        if prop == "og:title" and not self.og_title:
            self.og_title = content
        elif prop == "og:description" and not self.og_description:
            self.og_description = content
        elif name == "description" and not self.description:
            self.description = content

    def handle_data(self, data):
        if self._in_title and not self.title:
            self.title = data.strip()

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag == "head":
            raise _StopParsing()


def _extract_meta(html_text: str) -> WebPreview:
    parser = _MetaParser()
    try:
        parser.feed(html_text)
    except _StopParsing:
        pass
    except Exception:
        pass
    title = (parser.og_title or parser.title or "").strip()
    desc = (parser.og_description or parser.description or "").strip()
    return WebPreview(
        title=title[:TITLE_MAX_CHARS] or None,
        description=desc[:DESCRIPTION_MAX_CHARS] or None,
    )


def _is_blocked_ip(ip_str: str) -> bool:
    """True nếu IP thuộc range private/loopback/link-local (169.254.169.254 — cloud metadata)/multicast/
    reserved/unspecified — hoặc không parse được. Bắt luôn IPv4-mapped IPv6 (::ffff:127.0.0.1)."""
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ipaddress.IPv4Address(ip.ipv4_mapped)
    return (ip.is_private or ip.is_loopback or ip.is_link_local
            or ip.is_multicast or ip.is_reserved or ip.is_unspecified)


async def _host_is_safe(url: str) -> bool:
    """Resolve DNS hostname của url → chặn nếu BẤT KỲ IP nào trả về là private/nội bộ. Gọi lại cho MỖI
    hop redirect (không chỉ URL gốc) — chặn bypass kiểu redirect-chain tới IP nội bộ."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    loop = asyncio.get_running_loop()
    try:
        infos = await loop.getaddrinfo(parsed.hostname, port)
    except Exception:
        return False
    if not infos:
        return False
    return all(not _is_blocked_ip(info[4][0]) for info in infos)


async def _fetch_html(client: httpx.AsyncClient, url: str) -> Optional[str]:
    """GET url, tự đi redirect thủ công (validate SSRF lại ở TỪNG hop — follow_redirects=True của httpx
    sẽ bỏ qua bước này). Chỉ đọc tới WEBPREVIEW_MAX_BYTES hoặc tới khi thấy '</head>', không tải hết trang."""
    current = url
    for _ in range(WEBPREVIEW_MAX_REDIRECTS + 1):
        if not await _host_is_safe(current):
            return None
        async with client.stream("GET", current, headers={"User-Agent": _USER_AGENT}) as resp:
            if resp.status_code in _REDIRECT_CODES:
                loc = resp.headers.get("location")
                if not loc:
                    return None
                current = urljoin(current, loc)
                continue
            if resp.status_code != 200:
                return None
            if "text/html" not in resp.headers.get("content-type", "").lower():
                return None
            buf = bytearray()
            async for chunk in resp.aiter_bytes():
                buf += chunk
                if len(buf) >= WEBPREVIEW_MAX_BYTES or b"</head>" in buf.lower():
                    break
            return buf.decode(resp.encoding or "utf-8", errors="ignore")
    return None  # vượt trần redirect


async def resolve(url: str) -> Optional[WebPreview]:
    """Đọc og:title/og:description (fallback title/meta description) từ 1 URL web bất kỳ. Lỗi ở bất kỳ
    bước nào (chặn SSRF, timeout, không phải HTML, không tìm được gì) → None, degrade êm."""
    try:
        async with httpx.AsyncClient(timeout=WEBPREVIEW_TIMEOUT_S, follow_redirects=False) as client:
            html_text = await _fetch_html(client, url)
    except Exception as exc:
        print(f"[webpreview] resolve thất bại cho {url}: {exc}")
        return None
    if not html_text:
        return None
    preview = _extract_meta(html_text)
    if not preview.title and not preview.description:
        return None
    return preview
