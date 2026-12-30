"""
Chunk chữ của một PDF đính kèm chat theo cấu trúc (Plan B, B3). Hàm thuần: nhận chữ đã làm sạch của từng trang,
trả danh sách chunk; không đụng DB, không gọi Gemini.

Khác `app/chunking.py` (tài liệu đã duyệt OCR, có block MinerU và mốc bài admin chỉnh tay): ở đây chỉ có chữ
trơn, nên cấu trúc phải đoán từ chính dòng chữ.

Ba bước:
  1. **Đơn vị cắt.** Trang text layer: mỗi dòng một đơn vị, vì pdfium không để dòng trống giữa các đoạn. Trang
     vision: mỗi đoạn (ngăn bằng dòng trống) một đơn vị. Khối `$$…$$` và bảng Markdown (`|…|`) luôn nguyên khối,
     kể cả khi dài quá `CHUNK_MAX`: một chunk quá dài vẫn hơn công thức bị xé đôi.
  2. **Tiêu đề.** Regex `CHUONG_RE` / `MUC_RE` / `PHU_LUC_RE` của `app/blocks.py` đứng một mình khớp dư: đánh số
     "1.1." cũng là cách đánh số bài tập và dòng mục lục (đo ở chú thích `CHUONG_RE`). Nên phải KÈM điều kiện
     dòng ngắn: ≤ 80 ký tự, không kết thúc bằng `.`/`,`, không có dấu dẫn mục lục, và đơn vị nội dung theo sau
     dài hơn nó. Dòng `#` của vision là tiêu đề sẵn.
     Riêng `BAI_RE` ("Câu 3", "Bài 2") là tín hiệu gần như không nhầm, nên nhận cả dòng dài: đề thi thường viết
     liền "Câu 1. Cho hàm số …" trên một dòng. Nhãn khi đó chỉ là phần mốc ("Câu 1"), và dòng vẫn là nội dung.
  3. **Đóng gói** theo từng mục, tới khoảng `CHUNK_TARGET`. Mục ngắn hơn `CHUNK_MIN` (kể cả mục chỉ có dòng tiêu
     đề) gộp sang mục kế. Mục bị cắt thành nhiều chunk thì chunk thứ hai trở đi mở đầu bằng khoảng
     `CHUNK_OVERLAP` ký tự cuối của chunk trước, lấy trọn đơn vị.

`heading_path` dạng "Chương 2 > 2.3 Tên mục". Chunk chứa nội dung của nhiều mục (mục ngắn đã gộp sang mục kế) thì
giữ phần đường chung, các mục con nối bằng dấu phẩy: "Bài tập > Câu 1, Câu 2".

Dòng ngữ cảnh `[<tên file> · tr. a–b · <heading_path>]` nằm TRONG `content`, theo nếp `chunking._context_prefix`:
embedding không đọc metadata.

Đổi luật ở đây thì tăng `CHUNKER_VERSION`.
"""

import re
from typing import NamedTuple, Optional

from .blocks import BAI_RE, CHUONG_RE, MUC_RE, PHU_LUC_RE

CHUNKER_VERSION = 1
CHUNK_TARGET = 1500   # ngân sách file mỗi lượt chat 8000 ký tự ⇒ vừa 4–5 chunk
CHUNK_MAX = 2500      # dưới trần 3500 của `blocks.MUC_TRAN`; model embedding cắt đuôi im lặng
CHUNK_MIN = 200
CHUNK_OVERLAP = 200

HEADING_MAX_CHARS = 80
PATH_MAX_CHARS = 160
_BAI_LEVEL = 9       # "Câu"/"Bài" luôn nằm dưới mục đang mở, và các câu là anh em của nhau

_MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$")
_LEADING_EMPHASIS_RE = re.compile(r"^[*_]+\s*")
_TOC_LEADER_RE = re.compile(r"\.{4,}|…|(?:\. ){3,}")
_TOC_PAGE_RE = re.compile(r"\s\d{1,4}$")        # "1.1 Hệ phương trình 6": số trang cuối dòng mục lục
_SPACES_RE = re.compile(r"\s+")
_SENTENCE_SPLIT_RE = re.compile(r"((?<=[.!?;:])\s+|\n+)")


class _Unit(NamedTuple):
    text: str
    page: int
    source: str             # text_layer | vision
    atomic: bool            # khối $$…$$ hoặc bảng: không bao giờ cắt
    heading: Optional[tuple[int, str]] = None   # (cấp, nhãn)
    title: bool = False     # tiêu đề thuần; dòng "Câu 1. Cho …" là tiêu đề nhưng cũng là nội dung
    path: tuple[str, ...] = ()   # các tiêu đề đang mở tại đơn vị này, từ ngoài vào trong


def _norm(s: str) -> str:
    return _SPACES_RE.sub(" ", s).strip()


def _page_units(page: int, text: str, source: str) -> list[_Unit]:
    lines = text.split("\n")
    out: list[_Unit] = []
    para: list[str] = []

    def flush() -> None:
        if para:
            out.append(_Unit("\n".join(para), page, source, False))
            para.clear()

    i = 0
    while i < len(lines):
        s = lines[i].strip()
        if not s:
            flush()
            i += 1
            continue
        if s.startswith("$$"):
            end = i if s.count("$$") >= 2 else next(
                (j for j in range(i + 1, len(lines)) if "$$" in lines[j]), None,
            )
            if end is not None:      # khối không đóng (vision viết hỏng) thì coi như dòng thường
                flush()
                out.append(_Unit("\n".join(x.strip() for x in lines[i:end + 1]), page, source, True))
                i = end + 1
                continue
        if s.startswith("|"):
            flush()
            j = i
            while j < len(lines) and lines[j].strip().startswith("|"):
                j += 1
            out.append(_Unit("\n".join(x.strip() for x in lines[i:j]), page, source, True))
            i = j
            continue
        if source == "text_layer" or _MD_HEADING_RE.match(s):
            flush()
            out.append(_Unit(s, page, source, False))
        else:
            para.append(s)
        i += 1
    flush()
    return out


def _structural_match(text: str):
    """(regex, match) nếu dòng mở đầu bằng mốc chương / mục / phụ lục, không thì None."""
    plain = _LEADING_EMPHASIS_RE.sub("", text)
    for regex in (CHUONG_RE, MUC_RE, PHU_LUC_RE):
        m = regex.match(plain)
        if m:
            return regex, m, plain
    return None


def _is_heading_candidate(u: _Unit) -> bool:
    return not u.atomic and (
        (u.source == "vision" and _MD_HEADING_RE.match(u.text) is not None) or _structural_match(u.text) is not None
    )


def _detect_heading(units: list[_Unit], i: int) -> Optional[tuple[int, str, bool]]:
    """(cấp, nhãn, là tiêu đề thuần) của đơn vị thứ `i`, hoặc None."""
    u = units[i]
    if u.atomic:
        return None
    if u.source == "vision":
        m = _MD_HEADING_RE.match(u.text)
        if m:
            label = _norm(m.group(2).strip("*_ "))
            return (len(m.group(1)), label[:HEADING_MAX_CHARS], True) if label else None

    plain = _LEADING_EMPHASIS_RE.sub("", u.text)
    m = BAI_RE.match(plain)
    if m:
        return None if _TOC_LEADER_RE.search(plain) else (_BAI_LEVEL, _norm(m.group(0)), False)

    found = _structural_match(u.text)
    if found is None:
        return None
    regex, m, plain = found
    line = _norm(plain)
    rest = plain[m.end():].strip(" :-–")
    if len(line) > HEADING_MAX_CHARS or "\n" in u.text or rest.endswith((".", ",")):
        return None
    if _TOC_LEADER_RE.search(line) or _TOC_PAGE_RE.search(rest):
        return None
    nxt = next((v for v in units[i + 1:] if not _is_heading_candidate(v)), None)
    if nxt is None or len(nxt.text) <= len(line):
        return None
    if regex is CHUONG_RE:
        level = 1
    elif regex is MUC_RE:
        level = len(re.findall(r"\d+", m.group(0)))
    else:
        level = len(re.findall(r"\d+", m.group(0))) + 1
    return level, line, True


def _with_headings(units: list[_Unit]) -> list[_Unit]:
    out: list[_Unit] = []
    stack: list[tuple[int, str]] = []
    for i, u in enumerate(units):
        h = _detect_heading(units, i)
        if h is not None:
            level, label, title = h
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, label))
            u = u._replace(heading=(level, label), title=title)
        out.append(u._replace(path=tuple(label for _, label in stack)))
    return out


def _heading_path(body: list[_Unit]) -> str:
    """Đường tiêu đề của một chunk, tính trên các đơn vị nội dung (bỏ tiêu đề thuần). Nhiều đường thì giữ phần
    chung, nối các nhánh con ngay dưới nó bằng dấu phẩy."""
    paths: list[tuple[str, ...]] = []
    for u in body:
        if not u.title and u.path and u.path not in paths:
            paths.append(u.path)
    if not paths:
        paths = [u.path for u in body if u.path][-1:]
    if not paths:
        return ""
    common: list[str] = []
    for labels in zip(*paths):
        if len(set(labels)) != 1:
            break
        common.append(labels[0])
    leaves: list[str] = []
    for p in paths:
        if len(p) > len(common) and p[len(common)] not in leaves:
            leaves.append(p[len(common)])
    out = " > ".join(common + ([", ".join(leaves)] if leaves else []))
    return out if len(out) <= PATH_MAX_CHARS else out[:PATH_MAX_CHARS - 1].rstrip() + "…"


def _sections(units: list[_Unit]) -> list[list[_Unit]]:
    """Cắt ở mỗi tiêu đề, rồi gộp mục ngắn hơn `CHUNK_MIN` sang mục kế (mục cuối ngắn thì gộp về mục trước)."""
    raw: list[list[_Unit]] = []
    for u in units:
        if u.heading is not None or not raw:
            raw.append([])
        raw[-1].append(u)

    merged: list[list[_Unit]] = []
    pending: list[_Unit] = []
    for sec in raw:
        pending += sec
        if _size(pending) >= CHUNK_MIN:
            merged.append(pending)
            pending = []
    if pending:
        if merged:
            merged[-1] += pending
        else:
            merged.append(pending)
    return merged


def _sep(a: _Unit, b: _Unit) -> str:
    return "\n" if a.source == b.source == "text_layer" and not (a.atomic or b.atomic) else "\n\n"


def _size(units: list[_Unit]) -> int:
    return sum(len(u.text) for u in units) + max(len(units) - 1, 0)


def _split_long(u: _Unit) -> list[_Unit]:
    """Đơn vị thường dài quá `CHUNK_MAX` → các mảnh ≤ `CHUNK_TARGET`, cắt ở ranh giới câu; câu vẫn quá dài thì
    cắt ở khoảng trắng."""
    parts = _SENTENCE_SPLIT_RE.split(u.text)
    sentences = [parts[k] + (parts[k + 1] if k + 1 < len(parts) else "") for k in range(0, len(parts), 2)]
    pieces: list[str] = []
    cur = ""
    for s in sentences:
        while len(s) > CHUNK_TARGET:
            cut = s.rfind(" ", 0, CHUNK_TARGET)
            cut = cut if cut > 0 else CHUNK_TARGET
            if cur:
                pieces.append(cur)
                cur = ""
            pieces.append(s[:cut])
            s = s[cut:].lstrip()
        if cur and len(cur) + len(s) > CHUNK_TARGET:
            pieces.append(cur)
            cur = ""
        cur += s
    if cur.strip():
        pieces.append(cur)
    return [u._replace(text=p.strip(), heading=None, title=False) if k else u._replace(text=p.strip())
            for k, p in enumerate(pieces) if p.strip()]


def _pack(units: list[_Unit]) -> list[list[_Unit]]:
    pieces: list[_Unit] = []
    for u in units:
        pieces += _split_long(u) if not u.atomic and len(u.text) > CHUNK_MAX else [u]
    chunks: list[list[_Unit]] = []
    cur: list[_Unit] = []
    for u in pieces:
        # Chưa đủ MIN thì chưa xả, dù vượt TARGET: mẩu nhỏ đó thường là dòng tiêu đề đứng trước một đoạn dài, xả ra
        # là thành chunk chỉ có tiêu đề rồi còn bị gối lặp ở đầu chunk sau (đo trên đề scan, 25/10/2026). Chunk
        # gộp như vậy dài tối đa khoảng MIN + MAX, vẫn dưới trần embed.
        if cur and _size(cur + [u]) > CHUNK_TARGET and _size(cur) >= CHUNK_MIN:
            chunks.append(cur)
            cur = []
        cur.append(u)
    if cur:
        if chunks and _size(cur) < CHUNK_MIN and _size(chunks[-1] + cur) <= CHUNK_MAX:
            chunks[-1] += cur
        else:
            chunks.append(cur)
    return chunks


def _overlap(prev: list[_Unit]) -> list[_Unit]:
    """Đuôi trọn đơn vị của chunk trước, tổng ≤ `CHUNK_OVERLAP`. Đơn vị cuối đã dài hơn thế thì lấy phần đuôi của
    nó từ một khoảng trắng; đơn vị cuối là khối toán hay bảng thì không gối."""
    picked: list[_Unit] = []
    for u in reversed(prev):
        if _size([u] + picked) > CHUNK_OVERLAP:
            break
        picked.insert(0, u)
    if picked or not prev or prev[-1].atomic:
        return [u._replace(heading=None, title=False) for u in picked]
    last = prev[-1]
    start = last.text.find(" ", len(last.text) - CHUNK_OVERLAP)
    tail = last.text[start + 1:] if start >= 0 else ""
    return [last._replace(text=tail, heading=None, title=False)] if tail else []


def _join(units: list[_Unit]) -> str:
    out = units[0].text
    for a, b in zip(units, units[1:]):
        out += _sep(a, b) + b.text
    return out


def chunk_pages(file_name: str, pages: list[tuple[int, str, str]]) -> list[dict]:
    """`pages`: (số trang tính từ 1, chữ đã làm sạch, `text_layer` | `vision`) theo thứ tự trang; trang không có chữ
    thì bỏ khỏi danh sách. → chunk, mỗi cái `{chunk_index, content, page_from, page_to, heading_path, source,
    metadata}`; `chunk_index` đánh từ 0."""
    units: list[_Unit] = []
    for page, text, source in pages:
        units += _page_units(page, text, source)
    if not units:
        return []
    units = _with_headings(units)

    out: list[dict] = []
    for section in _sections(units):
        prev: list[_Unit] = []
        for body in _pack(section):
            lead = _overlap(prev) if prev else []
            prev = body
            all_units = lead + body
            path = _heading_path(body)
            pages_seen = [u.page for u in all_units]
            sources = {u.source for u in all_units}
            page_from, page_to = min(pages_seen), max(pages_seen)
            trang = f"tr. {page_from}" if page_from == page_to else f"tr. {page_from}–{page_to}"
            prefix = " · ".join(p for p in (file_name, trang, path) if p)
            out.append({
                "chunk_index": len(out),
                "content": f"[{prefix}]\n\n{_join(all_units)}",
                "page_from": page_from,
                "page_to": page_to,
                "heading_path": path or None,
                "source": sources.pop() if len(sources) == 1 else "mixed",
                "metadata": {"n_overlap_chars": _size(lead)},
            })
    return out
