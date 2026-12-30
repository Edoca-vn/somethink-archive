"""
Khoá so trùng cho link (Đợt 19, 17/09/2026) — THUẦN, không chạm DB. Kết quả ghi vào documents.url_key
(migration 072) lúc upload và bằng scripts/backfill_link_keys.py, rồi app/dedup.py gộp cụm theo khoá.

Link không có tệp nên không có content_hash. Dev đã có 3 lần đăng lại đúng một URL mà không phép so nào
bắt được, và cả 3 đều là biến thể của cùng một đường chia sẻ (`?usp=sharing`, `?usp=drive_link`).

HAI LOẠI KHOÁ:
  · `google:<mã>` — drive.google.com / docs.google.com. Mã tài liệu là danh tính thật của tệp: mọi
    biến thể (/view, /edit, ?usp=…, /open?id=…) đều trỏ về cùng một mã.
  · `web:<host><path>` — mọi URL khác, kèm query đã bỏ tham số theo dõi và sắp theo khoá.

🚨 CHUẨN HOÁ BẢO THỦ, CÓ CHỦ Ý. Hai link cùng khoá bị máy gộp cụm, và nút "Tách khỏi cụm" TẮT với thành
viên vào cụm bằng khoá link (cùng lý do như trùng byte: lượt so kế tiếp sẽ gộp lại ngay). Nghĩa là một
khoá quá rộng tạo ra cụm sai mà admin không gỡ được. Vì thế:
  · trang chủ và trang con là HAI khoá, thư mục và file bên trong là HAI khoá — admin gộp tay bằng nút +;
  · path giữ nguyên hoa/thường (mã Drive phân biệt hoa/thường);
  · fragment dạng route của ứng dụng một trang (`#/…`, `#!/…`) được GIỮ: đó là hai trang khác nhau.
    Fragment thường (`#muc-2`) thì bỏ — vẫn cùng một trang.
"""
import re
from typing import Optional
from urllib.parse import parse_qsl, urlencode, urlsplit

GOOGLE_HOSTS = frozenset({"drive.google.com", "docs.google.com"})

# Mã sau `/d/e/` (Forms đã xuất bản), `/d/` (Docs/Sheets/Slides/file Drive) hoặc `/folders/`. Tối thiểu
# 10 ký tự để một đoạn path ngắn tình cờ khớp mẫu (`/d/edit`) không bị đọc thành mã.
_GOOGLE_PATH_ID_RE = re.compile(r"/(?:d/e|d|folders)/([A-Za-z0-9_-]{10,})")
_GOOGLE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{10,}$")

# Tham số chỉ nói link được chia sẻ bằng đường nào, không đổi nội dung trang. `utm_*` bỏ theo tiền tố.
TRACKING_PARAMS = frozenset({"fbclid", "gclid", "si", "usp"})


def _google_id(path: str, query: str) -> Optional[str]:
    match = _GOOGLE_PATH_ID_RE.search(path)
    if match:
        return match.group(1)
    for name, value in parse_qsl(query):
        if name == "id" and _GOOGLE_ID_RE.match(value):
            return value
    return None


def _is_tracking(name: str) -> bool:
    lowered = name.lower()
    return lowered.startswith("utm_") or lowered in TRACKING_PARAMS


def link_key(url: Optional[str]) -> Optional[str]:
    """Khoá so trùng của một URL, hoặc None nếu không phải http(s) hay không đọc ra host.

    http và https ra cùng khoá; host viết thường, bỏ `www.`; cổng 80/443 bỏ, cổng khác giữ."""
    if not url:
        return None
    try:
        parts = urlsplit(url.strip())
        port = parts.port
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None

    host = parts.hostname
    if host.startswith("www."):
        host = host[len("www."):]

    if host in GOOGLE_HOSTS:
        google_id = _google_id(parts.path, parts.query)
        if google_id:
            return f"google:{google_id}"

    if port is not None and port not in (80, 443):
        host = f"{host}:{port}"
    key = f"web:{host}{parts.path.rstrip('/')}"

    query = sorted(
        (name, value)
        for name, value in parse_qsl(parts.query, keep_blank_values=True)
        if not _is_tracking(name)
    )
    if query:
        key += "?" + urlencode(query)
    if parts.fragment.startswith(("/", "!/")):
        key += "#" + parts.fragment
    return key
