"""
Đọc metadata + cây thư mục của link Google Drive PUBLIC để auto-fill doc_type 'link'.

Chỉ dùng API key (KHÔNG cần OAuth Drive của người dùng) → chỉ đọc được tài nguyên chia sẻ
"Bất kỳ ai có liên kết". Mọi thứ ở đây là I/O đồng bộ (httpx.Client + zipfile) → route async gọi
qua `asyncio.to_thread`. Thiếu key / không phải link Drive / lỗi mạng → trả None (degrade êm).

Mẹo cốt lõi: với file .zip, đọc CENTRAL DIRECTORY ở cuối file bằng HTTP Range (vài chục KB) để lấy
CÂY THƯ MỤC mà không tải/giải nén cả zip. Chỉ tải nguyên một file khi đó là BÁO CÁO cần bóc nội dung.
"""

import html
import io
import re
import threading
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import unquote, urlparse

import httpx

from .config import GOOGLE_DRIVE_API_KEY, GOOGLE_SERVICE_ACCOUNT_FILE
from .labeling import norm_text

_API = "https://www.googleapis.com/drive/v3"

# Trần an toàn (chặn lạm dụng / file khổng lồ).
ZIP_RANGE_CAP = 18 * 1024 * 1024     # tổng byte Range đọc từ MỘT zip (đủ cho central dir + peek + 1 báo cáo)
REPORT_MAX_BYTES = 15 * 1024 * 1024  # bỏ qua báo cáo lớn hơn mức này
PEEK_MAX_BYTES = 8192                # cắt nội dung file cấu hình/README
MAX_TREE_ENTRIES = 400               # số mục tối đa liệt kê trong cây
MAX_FOLDER_CHILDREN = 100            # số con tối đa liệt kê trong 1 thư mục
MAX_ZIPS_PER_FOLDER = 3              # số zip tối đa đọc cây trong 1 thư mục
MAX_SUBFOLDERS_SCAN = 6             # số thư mục con (tầng 2) tối đa đi sâu khi tầng 1 không có báo cáo
REPORT_TEXT_CAP = 6000               # cắt text báo cáo gửi LLM
MAX_OWNER_SCAN_DEPTH = 10            # độ sâu tối đa đệ quy gom TÁC GIẢ (chủ sở hữu) trong cây Drive
MAX_OWNER_SCAN_FOLDERS = 120         # trần số thư mục được list khi gom tác giả (chặn cây khổng lồ)

# Thư mục rác cần lọc khỏi cây (không mang tín hiệu môn).
_JUNK = ("__macosx/", ".git/", "node_modules/", "venv/", ".venv/", ".idea/",
         "target/", "build/", "dist/", "__pycache__/", ".vscode/", ".pytest_cache/")
# File cấu hình/README peek lấy nội dung (tín hiệu thư viện → môn).
_PEEK_NAMES = {"requirements.txt", "package.json", "pom.xml", "environment.yml", "pipfile"}
_ZIP_MIMES = {"application/zip", "application/x-zip-compressed"}
_FOLDER_MIME = "application/vnd.google-apps.folder"  # mimeType thư mục Drive (để nhận diện thư mục con)

# Tách (kind, id) từ URL Drive. /folders/ kiểm trước vì cũng chứa /d/-like đoạn khác.
_FOLDER_RE = re.compile(r"/folders/([\w-]+)")
_FILE_RE = re.compile(r"/file/d/([\w-]+)")
_DOCS_RE = re.compile(r"/(?:document|spreadsheets|presentation)/d/([\w-]+)")
_ID_QS_RE = re.compile(r"[?&]id=([\w-]+)")

# Mã môn học 7 ký tự: 3 chữ + 4 số (vd MAT2316, MAT2300, FLF1107, PEC1008). IGNORECASE để bắt cả tên thư
# mục viết thường; chuẩn hoá về HOA khi trả về. Dùng để đoán tài liệu tự tổng hợp nhiều môn.
_COURSE_CODE_RE = re.compile(r"\b[A-Za-z]{3}\d{4}\b")


def _extract_course_codes(text: str) -> list:
    """Mã môn 7 ký tự xuất hiện trong tên thư mục/file (chuẩn hoá HOA), khử trùng giữ thứ tự xuất hiện."""
    seen: set = set()
    out: list = []
    for m in _COURSE_CODE_RE.findall(text or ""):
        code = m.upper()
        if code not in seen:
            seen.add(code)
            out.append(code)
    return out


def _file_owner_names(files: list) -> list:
    """displayName chủ sở hữu của từng file-dict Drive (có thể trùng). Email là dữ liệu riêng tư nên với API
    key thường rỗng → CHỈ lấy displayName. Shared Drive không có owner → rỗng."""
    out: list = []
    for f in files or []:
        for o in (f.get("owners") or []):
            nm = (o.get("displayName") or "").strip()
            if nm:
                out.append(nm)
    return out


def _dedup_keep_order(names: list) -> list:
    """Khử trùng tên (bỏ rỗng) giữ thứ tự xuất hiện."""
    seen: set = set()
    out: list = []
    for n in names:
        if n and n not in seen:
            seen.add(n)
            out.append(n)
    return out


# Callback báo TIẾN TRÌNH đọc Drive: (step_key, detail tuỳ chọn vd tên file báo cáo) → route stream ra UI.
ProgressCb = Optional[Callable[[str, Optional[str]], None]]


def _emit(cb: ProgressCb, step: str, detail: Optional[str] = None) -> None:
    """Bắn sự kiện tiến trình; nuốt mọi lỗi vì tiến trình chỉ để hiển thị, không được làm hỏng luồng đọc."""
    if cb:
        try:
            cb(step, detail)
        except Exception:
            pass


@dataclass
class DriveClues:
    """Manh mối trích từ Drive để gửi LLM. `vision` chỉ set khi báo cáo là PDF scan (không bóc được text)."""
    title: Optional[str] = None
    thumbnail: Optional[str] = None
    clue_text: str = ""
    vision: Optional[tuple] = None  # (bytes, suffix) — PDF báo cáo cho đường vision
    sections: list = field(default_factory=list)
    has_report: bool = False        # cây CÓ file báo cáo → 'Bài tập lớn (Drive)'; KHÔNG → 'Tài liệu tự tổng hợp'
    course_codes: list = field(default_factory=list)  # mã môn 7 ký tự đọc từ tên thư mục/file (đoán đa môn)
    subject_folders: list = field(default_factory=list)  # thư mục con TẦNG 1 ('1 thư mục = 1 môn'): list dict {name, id} để điểm danh đa môn + link
    subject_files: list = field(default_factory=list)  # tên FILE lẻ TẦNG 1 (cùng tầng folder môn) → khớp môn theo TÊN (mã môn đã vào course_codes)
    owners: list = field(default_factory=list)  # displayName chủ sở hữu các file/thư mục trong Drive (khử trùng) → gợi ý sẵn vào ô Tác giả


# ---------------------------------------------------------------------------
# Phân loại / parse URL
# ---------------------------------------------------------------------------

def parse_drive(url: str) -> Optional[tuple]:
    """('folder'|'file', id) nếu là link Drive nhận diện được; None nếu không phải Drive."""
    u = (url or "").strip()
    if "drive.google.com" not in u and "docs.google.com" not in u:
        return None
    m = _FOLDER_RE.search(u)
    if m:
        return ("folder", m.group(1))
    for rx in (_FILE_RE, _DOCS_RE, _ID_QS_RE):
        m = rx.search(u)
        if m:
            return ("file", m.group(1))
    return None


def classify(url: str) -> str:
    """'drive_btl' nếu là link Drive, ngược lại 'web' (blog/diễn đàn — xử lý sau)."""
    return "drive_btl" if parse_drive(url) else "web"


def title_from_url(url: str) -> Optional[str]:
    """Tiêu đề dự phòng từ URL (đoạn path cuối hoặc domain) khi không đọc được nội dung."""
    try:
        p = urlparse(url)
        segs = [s for s in p.path.split("/") if s and s not in ("d", "file", "folders", "view")]
        if segs:
            return unquote(segs[-1])[:200]
        return p.netloc or None
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Helpers nội dung
# ---------------------------------------------------------------------------

def _is_junk(path: str) -> bool:
    low = path.lower()
    return low.endswith(".pyc") or any(seg in low for seg in _JUNK)


def _is_peek_name(name: str) -> bool:
    base = Path(name).name.lower()
    return base in _PEEK_NAMES or base.startswith("readme")


def _is_zip(name: Optional[str], mime: str) -> bool:
    return (name or "").lower().endswith(".zip") or mime in _ZIP_MIMES


def _is_report_name(name: str) -> bool:
    """Few-shot tên file báo cáo: chứa 'baocao'/'report', hoặc token 'bc'/'bc<số>'."""
    stem = norm_text(Path(name).stem)
    flat = re.sub(r"[^a-z0-9]", "", stem)  # bỏ MỌI ký tự ngăn cách (space/_/-/.) → 'Báo_cáo' khớp 'baocao'
    if "baocao" in flat or "report" in flat:
        return True
    return any(t == "bc" or re.fullmatch(r"bc\d+", t) for t in re.split(r"[\s_\-.]+", stem))


def _docx_text(raw: bytes) -> Optional[str]:
    """Bóc text từ .docx (zip OOXML): đọc word/document.xml, xuống dòng theo </w:p>, strip tag."""
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            xml = z.read("word/document.xml").decode("utf-8", "ignore")
    except Exception:
        return None
    xml = re.sub(r"</w:p>", "\n", xml)
    text = html.unescape(re.sub(r"<[^>]+>", "", xml))
    return " ".join(text.split("\n")[:200]).strip() or None  # gộp gọn, đủ trang đầu


def _pdf_text(raw: bytes) -> Optional[str]:
    """Bóc text 2 trang đầu PDF bằng pypdf. Rỗng (bản scan) → None để rơi sang vision."""
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(raw))
        parts = [(reader.pages[i].extract_text() or "") for i in range(min(2, len(reader.pages)))]
    except Exception:
        return None
    text = "\n".join(parts).strip()
    return text or None


def _extract_doc_text(raw: bytes, suffix: str) -> Optional[str]:
    if suffix == ".docx":
        return _docx_text(raw)
    if suffix == ".pdf":
        return _pdf_text(raw)
    return None


# ---------------------------------------------------------------------------
# Xác thực Drive: ưu tiên Service Account (token Bearer → TÊN THẬT + email chủ sở hữu); chưa cấu hình thì rơi
# về API key (ẩn danh → displayName chỉ là prefix email). Token cache trong process + tự refresh khi hết hạn.
# ---------------------------------------------------------------------------
_SA_SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]
_sa_lock = threading.Lock()
_sa_creds = None        # google.oauth2.service_account.Credentials (lazy load)
_sa_disabled = False    # True khi load key thất bại → khỏi thử lại mỗi request


def _sa_token() -> Optional[str]:
    """Access token của service account (tự refresh khi hết hạn). None nếu chưa cấu hình / lỗi → caller dùng key."""
    global _sa_creds, _sa_disabled
    if not GOOGLE_SERVICE_ACCOUNT_FILE or _sa_disabled:
        return None
    with _sa_lock:
        try:
            if _sa_creds is None:
                from google.oauth2 import service_account
                _sa_creds = service_account.Credentials.from_service_account_file(
                    GOOGLE_SERVICE_ACCOUNT_FILE, scopes=_SA_SCOPES)
            if not _sa_creds.valid:
                from google.auth.transport.requests import Request as _GAuthReq
                _sa_creds.refresh(_GAuthReq())
            return _sa_creds.token
        except Exception as exc:
            print(f"[drive] service account lỗi ({GOOGLE_SERVICE_ACCOUNT_FILE}): {exc} → rơi về API key")
            _sa_disabled = True
            return None


def _get(client: httpx.Client, url: str, *, params: Optional[dict] = None,
         headers: Optional[dict] = None, stream: bool = False):
    """GET Drive có gắn xác thực: Bearer (service account) nếu có, ngược lại ?key=API_KEY. `stream=True` trả
    context-manager httpx.stream (cho tải file/Range)."""
    p = dict(params or {})
    h = dict(headers or {})
    token = _sa_token()
    if token:
        h["Authorization"] = f"Bearer {token}"
    else:
        p["key"] = GOOGLE_DRIVE_API_KEY
    if stream:
        return client.stream("GET", url, params=p, headers=h)
    return client.get(url, params=p, headers=h)


# ---------------------------------------------------------------------------
# Drive API (sync httpx)
# ---------------------------------------------------------------------------

def _meta(client: httpx.Client, fid: str, fields: str) -> dict:
    r = _get(client, f"{_API}/files/{fid}", params={"fields": fields, "supportsAllDrives": "true"})
    if r.status_code != 200:
        raise IOError(f"Drive meta {r.status_code}")
    return r.json()


def _list_folder(client: httpx.Client, fid: str) -> tuple:
    """(tên thư mục, danh sách con [{id,name,mimeType,size,owners}], displayName chủ sở hữu THƯ MỤC)."""
    name = None
    folder_owners: list = []
    try:
        fm = _meta(client, fid, "name,owners(displayName)")
        name = fm.get("name")
        folder_owners = _file_owner_names([fm])
    except Exception:
        pass
    r = _get(client, f"{_API}/files", params={
        "q": f"'{fid}' in parents and trashed=false",
        "fields": "files(id,name,mimeType,size,owners(displayName))",
        "pageSize": MAX_FOLDER_CHILDREN,
        "supportsAllDrives": "true", "includeItemsFromAllDrives": "true",
    })
    children = r.json().get("files", []) if r.status_code == 200 else []
    return name, children, folder_owners


def _children(client: httpx.Client, fid: str) -> list:
    """Liệt kê con (CHỈ id/mimeType/owners) cho QUÉT TÁC GIẢ đệ quy — nhẹ hơn _list_folder (bỏ name/size/meta)."""
    r = _get(client, f"{_API}/files", params={
        "q": f"'{fid}' in parents and trashed=false",
        "fields": "files(id,mimeType,owners(displayName))",
        "pageSize": MAX_FOLDER_CHILDREN,
        "supportsAllDrives": "true", "includeItemsFromAllDrives": "true",
    })
    return r.json().get("files", []) if r.status_code == 200 else []


def _collect_owners_deep(client: httpx.Client, root_owners: list, top_children: list) -> list:
    """RIÊNG cho việc tìm tác giả: đệ quy (BFS) gom displayName chủ sở hữu TOÀN cây tới MAX_OWNER_SCAN_DEPTH
    tầng — độc lập với luồng tìm báo cáo. Mỗi thư mục = 1 list call (children đã kèm owners) nên chỉ tốn 1
    call/thư mục; chặn trần MAX_OWNER_SCAN_FOLDERS để cây khổng lồ không nổ API. Khử trùng giữ thứ tự."""
    names = list(root_owners) + _file_owner_names(top_children)
    queue = [(c["id"], 1) for c in top_children if c.get("mimeType") == _FOLDER_MIME and c.get("id")]
    i = visited = 0
    while i < len(queue) and visited < MAX_OWNER_SCAN_FOLDERS:
        fid, level = queue[i]
        i += 1
        if level >= MAX_OWNER_SCAN_DEPTH:
            continue  # tới trần độ sâu: owner các con của nó đã được gom khi list thư mục cha
        visited += 1
        sub = _children(client, fid)
        names += _file_owner_names(sub)
        queue.extend((c["id"], level + 1) for c in sub if c.get("mimeType") == _FOLDER_MIME and c.get("id"))
    return _dedup_keep_order(names)


def _download(client: httpx.Client, fid: str, cap: int) -> Optional[bytes]:
    """Tải nguyên file (≤cap) qua alt=media. Quá cap / lỗi → None."""
    try:
        with _get(client, f"{_API}/files/{fid}", stream=True,
                  params={"alt": "media", "supportsAllDrives": "true", "acknowledgeAbuse": "true"}) as r:
            if r.status_code not in (200, 206):
                return None
            buf = bytearray()
            for chunk in r.iter_bytes():
                buf += chunk
                if len(buf) > cap:
                    return None
            return bytes(buf)
    except Exception:
        return None


class _RemoteFile(io.RawIOBase):
    """File-like seekable đọc một file Drive qua HTTP Range → cho zipfile.ZipFile (chỉ kéo central dir)."""

    def __init__(self, client: httpx.Client, fid: str, size: int, cap: int):
        self._client = client
        self._url = f"{_API}/files/{fid}"
        self._size = size
        self._cap = cap
        self._pos = 0
        self._used = 0

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._pos

    def seek(self, offset, whence=io.SEEK_SET):
        if whence == io.SEEK_SET:
            self._pos = offset
        elif whence == io.SEEK_CUR:
            self._pos += offset
        elif whence == io.SEEK_END:
            self._pos = self._size + offset
        else:
            raise ValueError("whence không hợp lệ")
        return self._pos

    def readinto(self, b) -> int:
        if self._pos >= self._size:
            return 0
        n = min(len(b), self._size - self._pos)
        self._used += n
        if self._used > self._cap:
            raise IOError("Vượt trần Range của zip Drive")
        r = _get(self._client, self._url,
                 params={"alt": "media", "supportsAllDrives": "true", "acknowledgeAbuse": "true"},
                 headers={"Range": f"bytes={self._pos}-{self._pos + n - 1}"})
        if r.status_code not in (200, 206):
            raise IOError(f"Drive range {r.status_code}")
        data = r.content
        if r.status_code == 200:  # server bỏ qua Range → cắt thủ công cho an toàn
            data = data[self._pos:self._pos + n]
        m = len(data)
        b[:m] = data
        self._pos += m
        return m


def _zip_clues(client: httpx.Client, fid: str, size: int, cb: ProgressCb = None) -> tuple:
    """(cây [str], peeks {name:text}, report (bytes,suffix)|None) đọc từ central directory của zip."""
    if not size:
        return [], {}, None
    rf = _RemoteFile(client, fid, size, ZIP_RANGE_CAP)
    try:
        zf = zipfile.ZipFile(rf)
        infos = zf.infolist()
    except Exception:
        return [], {}, None

    tree: list[str] = []
    for info in infos:
        if _is_junk(info.filename):
            continue
        tree.append(info.filename)
        if len(tree) >= MAX_TREE_ENTRIES:
            break

    peeks: dict[str, str] = {}
    for info in infos:
        if info.is_dir() or _is_junk(info.filename) or not _is_peek_name(info.filename):
            continue
        try:
            with zf.open(info) as fp:
                peeks[Path(info.filename).name] = fp.read(PEEK_MAX_BYTES).decode("utf-8", "ignore")
        except Exception:
            pass
        if len(peeks) >= 6:
            break

    report = None
    cands = [i for i in infos if not i.is_dir() and not _is_junk(i.filename)
             and _is_report_name(i.filename)
             and Path(i.filename).suffix.lower() in (".pdf", ".docx")
             and i.file_size <= REPORT_MAX_BYTES]
    if cands:
        info = min(cands, key=lambda x: x.file_size)
        _emit(cb, "reading_report", Path(info.filename).name)  # tên báo cáo THẬT trong zip
        try:
            with zf.open(info) as fp:
                report = (fp.read(), Path(info.filename).suffix.lower())
        except Exception:
            report = None
    return tree, peeks, report


def _append_report(lines: list, vision_holder: list, report: Optional[tuple]) -> bool:
    """Bóc text báo cáo → thêm vào lines; PDF scan → để vào vision_holder. True nếu đã có báo cáo."""
    if not report or not report[0]:
        return False
    raw, suffix = report
    text = _extract_doc_text(raw, suffix)
    if text:
        lines.append("--- BÁO CÁO ---\n" + text[:REPORT_TEXT_CAP])
        return True
    if suffix == ".pdf" and not vision_holder:
        vision_holder.append((raw, ".pdf"))
        return True
    return False


def _resolve_file(client: httpx.Client, fid: str, cb: ProgressCb = None) -> DriveClues:
    meta = _meta(client, fid, "name,mimeType,size,thumbnailLink,owners(displayName)")
    name = meta.get("name")
    mime = meta.get("mimeType") or ""
    size = int(meta.get("size") or 0)
    title = Path(name).stem if name else None
    lines: list[str] = []
    vision_holder: list = []
    has_report = False

    if _is_zip(name, mime):
        _emit(cb, "reading_tree", name)  # đọc cây thư mục của zip
        tree, peeks, report = _zip_clues(client, fid, size, cb)
        if tree:
            lines.append("CÂY THƯ MỤC:\n" + "\n".join(tree))
        for k, v in peeks.items():
            lines.append(f"--- {k} ---\n{v}")
        has_report = _append_report(lines, vision_holder, report)
    elif mime.startswith("application/vnd.google-apps"):
        pass  # Docs/Sheets/Slides native: không tải bytes đơn giản → chỉ dùng tiêu đề
    elif (Path(name or "").suffix.lower() in (".pdf", ".docx")) or "pdf" in mime or "wordprocessingml" in mime:
        # Link trỏ thẳng tới 1 file tài liệu → coi như báo cáo.
        _emit(cb, "reading_report", name)  # tên file tài liệu THẬT
        raw = _download(client, fid, REPORT_MAX_BYTES)
        if raw:
            suffix = ".pdf" if (Path(name or "").suffix.lower() == ".pdf" or "pdf" in mime) else ".docx"
            has_report = _append_report(lines, vision_holder, (raw, suffix))

    clue_text = "\n\n".join(s for s in lines if s.strip())
    return DriveClues(
        title=title,
        thumbnail=meta.get("thumbnailLink"),
        clue_text=clue_text,
        vision=vision_holder[0] if vision_holder else None,
        has_report=has_report,
        course_codes=_extract_course_codes(f"{name or ''}\n{clue_text}"),
        owners=_dedup_keep_order(_file_owner_names([meta])),
    )


def _scan_reports(client: httpx.Client, children: list, lines: list, vision_holder: list,
                  report_done: bool, cb: ProgressCb = None) -> bool:
    """Dò BÁO CÁO RỜI (.pdf/.docx tên báo cáo, KHÔNG nén) trong MỘT tầng → trả report_done mới.
    Dừng ở báo cáo đầu tiên. Cố ý KHÔNG đụng tới zip (zip là bước cuối — xem `_scan_zips`)."""
    for c in children:
        if report_done:
            break
        nm = c.get("name", "")
        if (_is_report_name(nm) and Path(nm).suffix.lower() in (".pdf", ".docx")
                and int(c.get("size") or 0) <= REPORT_MAX_BYTES):
            _emit(cb, "reading_report", nm)  # tên file báo cáo THẬT trong thư mục
            raw = _download(client, c["id"], REPORT_MAX_BYTES)
            if raw and _append_report(lines, vision_holder, (raw, Path(nm).suffix.lower())):
                report_done = True
    return report_done


def _scan_zips(client: httpx.Client, children: list, lines: list, vision_holder: list,
               report_done: bool, cb: ProgressCb = None) -> bool:
    """BƯỚC CUỐI: đọc các zip con (≤MAX_ZIPS_PER_FOLDER) → cây + peek (luôn thêm vào `lines` làm tín hiệu
    môn); chỉ bóc báo cáo trong zip khi CHƯA có báo cáo nào. Trả report_done mới."""
    zips = [c for c in children if _is_zip(c.get("name"), c.get("mimeType", ""))][:MAX_ZIPS_PER_FOLDER]
    for c in zips:
        _emit(cb, "reading_zip", c.get("name"))  # tên zip THẬT đang đọc cây
        tree, peeks, report = _zip_clues(client, c["id"], int(c.get("size") or 0), cb)
        if tree:
            lines.append(f"CÂY ZIP [{c.get('name')}]:\n" + "\n".join(tree))
        for k, v in peeks.items():
            lines.append(f"--- {k} ---\n{v}")
        if not report_done and _append_report(lines, vision_holder, report):
            report_done = True
    return report_done


def _resolve_folder(client: httpx.Client, fid: str, cb: ProgressCb = None) -> DriveClues:
    _emit(cb, "reading_tree")  # đang liệt kê cây thư mục gốc
    name, children, root_owners = _list_folder(client, fid)
    lines: list[str] = []
    vision_holder: list = []

    child_names = [c.get("name", "") for c in children if not _is_junk(c.get("name", ""))]
    if child_names:
        lines.append("THƯ MỤC GỐC:\n" + "\n".join(child_names))

    # Thư mục con tầng 1: contributor tự tổng hợp chia '1 thư mục = 1 môn' → dùng làm danh sách ĐIỂM DANH
    # đa môn (tất định, không phụ thuộc trần subject_terms của LLM). Tái dùng luôn cho vòng đào sâu tầng 2.
    dir_children = [c for c in children
                    if c.get("mimeType") == _FOLDER_MIME and not _is_junk(c.get("name", ""))]
    subject_folders = [
        {"name": n, "id": c.get("id", "")}
        for c in dir_children
        if (n := (c.get("name", "") or "").strip())
    ]
    # File lẻ TẦNG 1 (cùng tầng folder môn): quy ước file ở tầng này phải đặt tên NHƯ folder môn → khớp môn
    # theo TÊN ở frontend (matchFolderCourse). File không khớp → bỏ qua. Mã môn trong tên đã vào course_codes.
    subject_files = [n for c in children
                     if c.get("mimeType") != _FOLDER_MIME and not _is_junk(c.get("name", ""))
                     and (n := (c.get("name", "") or "").strip())]

    # Tín hiệu MÔN rẻ (chỉ từ TÊN, CHƯA mở zip) để quyết có cần đọc zip không. ≥2 môn (thư mục tầng 1 / mã
    # môn) = bộ sưu tập đa môn → KHÔNG mở zip; 0–1 môn → vẫn được phép dò báo cáo trong zip ở bước cuối.
    name_codes = _extract_course_codes("\n".join([name or "", *child_names]))
    multi_subject = len(subject_folders) >= 2 or len(name_codes) >= 2

    # Phase A — BÁO CÁO RỜI ở mọi tầng (KHÔNG mở zip): tầng 1 trước, hết báo cáo thì đào sâu ĐÚNG 1 tầng.
    report_done = _scan_reports(client, children, lines, vision_holder, False, cb)
    tier2: list = []  # cache sub_children mỗi thư mục con để Phase B khỏi liệt kê lại
    if not report_done:
        for sf in dir_children[:MAX_SUBFOLDERS_SCAN]:
            _emit(cb, "reading_tree", sf.get("name"))  # "Đang đọc cây thư mục… <tên thư mục con>"
            _, sub_children, _ = _list_folder(client, sf["id"])
            tier2.append(sub_children)
            sub_names = [c.get("name", "") for c in sub_children if not _is_junk(c.get("name", ""))]
            if sub_names:
                lines.append(f"THƯ MỤC [{sf.get('name')}]:\n" + "\n".join(sub_names))
            report_done = _scan_reports(client, sub_children, lines, vision_holder, report_done, cb)
            if report_done:
                break

    # Phase B — ZIP là BƯỚC CUỐI: chỉ khi CHƯA có báo cáo VÀ KHÔNG phải đa môn (đơn/0 môn, hoặc chỉ có
    # thư mục/zip). Đa môn đã đủ 'list môn' từ subject_folders nên bỏ qua zip để khỏi đọc thừa/lật nhầm loại.
    if not report_done and not multi_subject:
        report_done = _scan_zips(client, children, lines, vision_holder, report_done, cb)  # tầng 1
        if not report_done:
            for sub_children in tier2:  # tầng 2 (đã liệt kê ở Phase A)
                report_done = _scan_zips(client, sub_children, lines, vision_holder, report_done, cb)
                if report_done:
                    break

    # TÁC GIẢ: đệ quy gom chủ sở hữu toàn cây tới MAX_OWNER_SCAN_DEPTH tầng (riêng việc này, không liên quan
    # tìm báo cáo) — owner thư mục gốc + owner mọi file/thư mục con ở mọi tầng. Khử trùng giữ thứ tự.
    owners = _collect_owners_deep(client, root_owners, children)

    clue_text = "\n\n".join(s for s in lines if s.strip())
    return DriveClues(
        title=name,
        thumbnail=None,
        clue_text=clue_text,
        vision=vision_holder[0] if vision_holder else None,
        has_report=report_done,
        course_codes=_extract_course_codes(f"{name or ''}\n{clue_text}"),
        subject_folders=subject_folders,
        subject_files=subject_files,
        owners=owners,
    )


def resolve(url: str, on_progress: ProgressCb = None) -> Optional[DriveClues]:
    """Đọc Drive (SYNC) → DriveClues. None nếu thiếu key / không phải Drive / lỗi. Gọi qua asyncio.to_thread.

    `on_progress(step, detail)` (tuỳ chọn) báo tiến trình đọc real-time cho route stream; None → im lặng."""
    if not GOOGLE_DRIVE_API_KEY and not GOOGLE_SERVICE_ACCOUNT_FILE:
        return None  # chưa cấu hình cách xác thực nào (API key / service account) → bỏ qua đọc Drive
    parsed = parse_drive(url)
    if not parsed:
        return None
    kind, fid = parsed
    try:
        with httpx.Client(timeout=20.0, follow_redirects=True) as client:
            return (_resolve_folder(client, fid, on_progress) if kind == "folder"
                    else _resolve_file(client, fid, on_progress))
    except Exception as exc:
        print(f"[drive] resolve thất bại cho {fid}: {exc}")
        return None
