"""Tải trang danh sách ngành, 28 trang ngành và 2 file PDF khung từ trang tuyển sinh HUS.

Lưu nguyên byte nhận được (không giải mã, không sửa) để bước tách md đọc lại được:
    curriculum/hus_web/nganh-hoc.html
    curriculum/hus_web/<faculty_id>/<major_slug>/page.html
    curriculum/hus_web/<faculty_id>/<major_slug>/<tên file trong link PDF>   (PDF_FILES)
và ghi FETCH_LOG.md (URL, đường dẫn, HTTP, bytes, sha256, giờ tải). Các file .html và .pdf bị
gitignore; FETCH_LOG.md là bằng chứng bản chụp nào đã được tách.

File đã có thì bỏ qua (không tải lại, không ghi đè bản chụp), trừ khi chạy với --force.

Cách chạy (từ gốc repo, Python 3.9, chỉ stdlib):
    python -I curriculum/hus_web/fetch_hus_web.py
    python -I curriculum/hus_web/fetch_hus_web.py --force
"""
import argparse
import datetime
import hashlib
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit

BASE_DIR = Path(__file__).resolve().parent
LIST_URL = "https://tuyensinh.hus.vnu.edu.vn/dai-hoc/nganh-hoc"
LIST_FILE = BASE_DIR / "nganh-hoc.html"
LOG_FILE = BASE_DIR / "FETCH_LOG.md"
MAJOR_URL_PREFIX = LIST_URL + "/"

USER_AGENT = "Mozilla/5.0 (somethink curriculum fetcher)"
DELAY_SECONDS = 2
TIMEOUT_SECONDS = 30
RETRIES = 2

# Tên tab trên trang danh sách -> id khoa trong DB (src/backend/migrations/local_002_seed.sql).
# Gặp tab không có ở đây thì dừng: phải bổ sung ánh xạ bằng tay, không đoán.
FACULTY_BY_TAB = {
    "Toán, Toán ứng dụng và Tin học": "toan-co-tin",
    "Vật lí và Công nghệ": "vat-ly",
    "Hóa học và Công nghệ": "hoa-hoc",
    "Sinh học và Công nghệ": "sinh-hoc",
    "Khí tượng, Khoa học và Công nghệ biển, Tài nguyên và Môi trường nước": "kttv-hd",
    "Khoa học, Công nghệ môi trường và thực phẩm": "moi-truong",
    "Địa lý, Quản lý đất đai và GISc": "dia-li",
    "Quản lý, Công nghệ Tài nguyên môi trường và Địa chất": "dia-chat",
}
EXPECTED_MAJORS = 28

# Ngành mà mục Khung trên trang chỉ có link PDF: (URL PDF, đường dẫn trong hus_web/). Tên file giữ
# đúng tên trong link, vì parse_hus_web.py tìm PDF theo tên đó, cạnh page.html.
PDF_FILES = [
    ("https://tuyensinh.hus.vnu.edu.vn/DATA/TUYENSINH/IMAGES/2025/05/khung-ctdt-cong-nghe-ban-dan-2025.pdf",
     "vat-ly/cong-nghe-ban-dan/khung-ctdt-cong-nghe-ban-dan-2025.pdf"),
    ("https://tuyensinh.hus.vnu.edu.vn/DATA/TUYENSINH/IMAGES/2025/05/khung-ctdt-nganh-sinh-duoc-hoc.pdf",
     "sinh-hoc/sinh-duoc-hoc/khung-ctdt-nganh-sinh-duoc-hoc.pdf"),
]


def nfc(text):
    return unicodedata.normalize("NFC", " ".join(text.split()))


def ascii_slug(text):
    """'Khoa-học-Máy-tính-và-Thông-tin' -> 'khoa-hoc-may-tinh-va-thong-tin'."""
    text = unicodedata.normalize("NFD", text).replace("đ", "d").replace("Đ", "D")
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    out = []
    for ch in text.lower():
        out.append(ch if ch.isascii() and ch.isalnum() else "-")
    return "-".join(part for part in "".join(out).split("-") if part)


class ListingParser(HTMLParser):
    """Đọc khối .nganhdaotao: các tab (href=#paneId -> tên khoa) và link ngành trong từng pane."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tabs = []            # [(pane_id, tab_name)]
        self.panes = {}           # pane_id -> [(url, major_name)]
        self._in_nav = False
        self._tab_href = None
        self._tab_text = []
        self._pane = None
        self._pane_depth = 0
        self._depth = 0
        self._link = None
        self._in_h3 = False
        self._h3_text = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        if tag == "ul" and "nav-tabs" in classes:
            self._in_nav = True
        elif self._in_nav and tag == "a":
            self._tab_href = attrs.get("href", "")
            self._tab_text = []
        if tag == "div":
            self._depth += 1
            if "tab-pane" in classes:
                self._pane = attrs.get("id")
                self._pane_depth = self._depth
                self.panes.setdefault(self._pane, [])
        if self._pane and tag == "a" and attrs.get("href"):
            self._link = attrs["href"]
        if self._link and tag == "h3":
            self._in_h3 = True
            self._h3_text = []

    def handle_endtag(self, tag):
        if tag == "ul" and self._in_nav:
            self._in_nav = False
        elif self._in_nav and tag == "a" and self._tab_href is not None:
            self.tabs.append((self._tab_href.lstrip("#"), nfc("".join(self._tab_text))))
            self._tab_href = None
        if tag == "h3" and self._in_h3:
            self._in_h3 = False
            self.panes[self._pane].append((self._link, nfc("".join(self._h3_text))))
        if tag == "a" and self._link:
            self._link = None
        if tag == "div":
            if self._pane and self._depth == self._pane_depth:
                self._pane = None
            self._depth -= 1

    def handle_data(self, data):
        if self._tab_href is not None:
            self._tab_text.append(data)
        if self._in_h3:
            self._h3_text.append(data)


def fail(message):
    print(f"DỪNG: {message}", file=sys.stderr)
    sys.exit(1)


def encode_url(url):
    """URL có chữ Việt trong path -> percent-encode; giữ nguyên phần đã encode sẵn (%)."""
    return quote(url, safe=":/%?=&")


def download(url):
    """Trả (status, body_bytes). Thử lại RETRIES lần khi lỗi mạng/5xx."""
    request = urllib.request.Request(encode_url(url), headers={"User-Agent": USER_AGENT})
    last_error = None
    for attempt in range(RETRIES + 1):
        if attempt:
            time.sleep(DELAY_SECONDS * (attempt + 1))
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as error:
            if error.code < 500:
                return error.code, error.read()
            last_error = error
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            last_error = error
        print(f"  lỗi lần {attempt + 1}: {last_error}", file=sys.stderr)
    fail(f"không tải được {url}: {last_error}")


def parse_listing(raw):
    parser = ListingParser()
    parser.feed(raw.decode("utf-8"))
    tab_ids = [pane_id for pane_id, _ in parser.tabs]
    for pane_id, links in parser.panes.items():
        if pane_id not in tab_ids and links:
            fail(f"pane #{pane_id} có {len(links)} ngành nhưng không có tab nào trỏ tới")
    majors = []
    seen_paths = {}
    for pane_id, tab_name in parser.tabs:
        faculty_id = FACULTY_BY_TAB.get(tab_name)
        if faculty_id is None:
            fail(f"tab lạ '{tab_name}' (#{pane_id}), bổ sung FACULTY_BY_TAB rồi chạy lại")
        links = parser.panes.get(pane_id) or []
        if not links:
            fail(f"tab '{tab_name}' không có ngành nào")
        for url, name in links:
            url = urljoin(LIST_URL, url)
            if not url.startswith(MAJOR_URL_PREFIX):
                fail(f"link ngành lạ: {url}")
            slug = ascii_slug(urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1])
            rel = f"{faculty_id}/{slug}"
            if rel in seen_paths:
                fail(f"slug trùng {rel}: {seen_paths[rel]} và {url}")
            seen_paths[rel] = url
            majors.append({"faculty_id": faculty_id, "tab": tab_name, "name": name,
                           "url": url, "path": BASE_DIR / faculty_id / slug / "page.html"})
    if len(majors) != EXPECTED_MAJORS:
        fail(f"đọc được {len(majors)} ngành, kỳ vọng {EXPECTED_MAJORS}")
    return majors


def fetch_to(url, path, force, log_rows, state):
    """Tải url vào path (bỏ qua nếu đã có, trừ khi force). Ghi một dòng vào log_rows.

    File chỉ được ghi khi nhận HTTP 200, nên file đã có trên đĩa = bản chụp HTTP 200, và giờ
    tải là mtime của nó (chạy lại không làm đổi giờ tải của bản chụp cũ).
    """
    if path.exists() and not force:
        data = path.read_bytes()
        status = "đã có"
    else:
        if state["requests"]:
            time.sleep(DELAY_SECONDS)
        state["requests"] += 1
        status, data = download(url)
        if status != 200:
            fail(f"HTTP {status} cho {url}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    fetched_at = datetime.datetime.fromtimestamp(path.stat().st_mtime).astimezone()
    rel = path.relative_to(BASE_DIR).as_posix()
    log_rows.append((url, rel, 200, len(data), hashlib.sha256(data).hexdigest(),
                     fetched_at.isoformat(timespec="seconds")))
    print(f"{status!s:>6}  {len(data):>8}  {rel}")
    return data


def write_log(log_rows):
    lines = [
        "# Nhật ký tải trang tuyển sinh HUS",
        "",
        f"Nguồn: {LIST_URL}. Sinh bởi `fetch_hus_web.py`; các file `.html` và `.pdf` bị gitignore,",
        "sha256 ở đây là bằng chứng bản chụp nào đã được tách thành md.",
        "",
        "| URL | File | HTTP | Bytes | sha256 | Giờ tải |",
        "|-----|------|:----:|------:|--------|---------|",
    ]
    for url, rel, status, size, digest, fetched_at in log_rows:
        lines.append(f"| {url} | `{rel}` | {status} | {size} | `{digest}` | {fetched_at} |")
    with open(LOG_FILE, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true", help="tải lại và ghi đè cả file đã có")
    args = parser.parse_args()

    log_rows = []
    state = {"requests": 0}
    listing = fetch_to(LIST_URL, LIST_FILE, args.force, log_rows, state)
    majors = parse_listing(listing)
    for major in majors:
        fetch_to(major["url"], major["path"], args.force, log_rows, state)
    for url, rel in PDF_FILES:
        fetch_to(url, BASE_DIR / rel, args.force, log_rows, state)
    write_log(log_rows)
    faculties = len({major["faculty_id"] for major in majors})
    print(f"\n{faculties} khoa, {len(majors)} ngành, {len(PDF_FILES)} PDF, {state['requests']} request. "
          f"Nhật ký: {LOG_FILE.relative_to(BASE_DIR).as_posix()}")


if __name__ == "__main__":
    main()
