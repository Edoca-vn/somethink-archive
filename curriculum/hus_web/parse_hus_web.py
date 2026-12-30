"""Tách 28 trang ngành (page.html do fetch_hus_web.py tải) thành markdown theo từng mục.

Mỗi trang ngành có khối <div id="verticalTab">: ul.resp-tabs-list > li là tên mục,
div.resp-tabs-container > div là nội dung (mở đầu bằng div.tieude). Thứ tự và cách viết tên
mục khác nhau giữa các trang, nên mục được đánh số theo TÊN (SECTIONS, SECTION_ALIASES),
không theo vị trí; tên lạ thì dừng.

2 ngành mà mục Khung chỉ có link PDF (Công nghệ bán dẫn, Sinh dược học): nếu file PDF đã nằm cạnh
page.html (fetch_hus_web.py, PDF_FILES) thì bảng khung đọc từ PDF qua pdf_khung.py, cần PyMuPDF;
chưa có PDF thì file khung chỉ ghi link.

Cách chạy (từ gốc repo, Python 3.9, stdlib + PyMuPDF cho 2 file PDF; -I vì đọc file tải từ ngoài về):
    python -I curriculum/hus_web/parse_hus_web.py             # sinh <khoa>/<ngành>/NN_*.md + INDEX.md
    python -I curriculum/hus_web/parse_hus_web.py --survey    # khảo sát khuôn, không ghi file
Khuôn file khung: curriculum/hus_web/SPEC.md.
"""
import argparse
import collections
import re
import sys
import unicodedata
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, urljoin

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))
from fetch_hus_web import LIST_FILE, LIST_URL, parse_listing  # noqa: E402

# (số, tên file, tên mục chuẩn): số cố định theo tên, không theo vị trí trên trang.
SECTIONS = [
    ("01", "gioi_thieu_chung", "Giới thiệu chung"),
    ("02", "chuan_dau_ra", "Chuẩn đầu ra"),
    ("03", "khung_chuong_trinh", "Khung chương trình đào tạo"),
    ("04", "trien_vong_nghe_nghiep", "Triển vọng nghề nghiệp"),
    ("05", "hoc_phi_hoc_bong_va_moi_truong_hoc", "Học phí, học bổng và môi trường học"),
    ("06", "nghien_cuu_ung_dung", "Nghiên cứu ứng dụng"),
    ("07", "hoat_dong_sinh_vien", "Hoạt động sinh viên"),
    ("08", "sinh_vien_va_cuu_sinh_vien_tieu_bieu", "Sinh viên và cựu sinh viên tiêu biểu"),
    ("09", "danh_gia_cua_nha_tuyen_dung", "Đánh giá của nhà tuyển dụng"),
]
SECTION_BY_TITLE = {title: (number, slug, title) for number, slug, title in SECTIONS}
# Cách viết khác của cùng một mục trên các trang -> tên chuẩn.
SECTION_ALIASES = {
    "Học phí - Học bổng - Môi trường học": "Học phí, học bổng và môi trường học",
    "Hoạt động của sinh viên": "Hoạt động sinh viên",
    "Sinh viên, cựu sinh viên tiêu biểu": "Sinh viên và cựu sinh viên tiêu biểu",
}
KHUNG_TITLE = "Khung chương trình đào tạo"
# Mục có ít chữ hơn ngưỡng này (sau khi bỏ thẻ) bị khảo sát đánh dấu là trống/giữ chỗ.
PLACEHOLDER_CHARS = 40

VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
             "param", "source", "track", "wbr"}
DROP_TAGS = {"script", "style", "meta", "input", "colgroup", "col", "link", "noscript",
             "button", "iframe", "svg"}
INLINE_TAGS = {"span", "font", "u", "sup", "sub", "small", "big", "label", "abbr", "s",
               "strike", "del", "ins", "mark", "cite", "code", "time"}
BLOCK_TAGS = {"p", "div", "figure", "figcaption", "blockquote", "section", "article",
              "header", "footer", "center", "main", "aside", "nav", "address", "pre",
              "h1", "h2", "h3", "h4", "h5", "h6"}
HEADING_LEVEL = {"h1": 2, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}
ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍﻿­"), None)

CODE_RE = re.compile(r"^[A-Z]{2,4}\d{3,4}[A-Z]?$")
ROMAN_RE = re.compile(r"^[IVX]+$")
SUBSECTION_RE = re.compile(r"^[IVX]+(\.\d+)+$")
NUMBER_RE = re.compile(r"^\d+$")
CREDITS_RE = re.compile(r"^\d+(/\d+)?$")
TOTAL_NAMES = ("Tổng cộng", "Tổng số")


# ---------------------------------------------------------------- cây HTML

class Node:
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag, attrs, parent):
        self.tag = tag
        self.attrs = attrs
        self.children = []
        self.parent = parent

    def classes(self):
        return (self.attrs.get("class") or "").split()

    def elements(self):
        return [child for child in self.children if isinstance(child, Node)]


class TreeBuilder(HTMLParser):
    """Dựng cây đơn giản; tự đóng p/li/td/th/tr theo luật HTML thường gặp ở trình soạn CKEditor."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root", {}, None)
        self.stack = [self.root]
        self.stray_end_tags = collections.Counter()

    def _close_until(self, tags, stop):
        """Đóng thẻ mở gần nhất thuộc tags, nếu không vấp phải thẻ thuộc stop trước."""
        for index in range(len(self.stack) - 1, 0, -1):
            tag = self.stack[index].tag
            if tag in tags:
                del self.stack[index:]
                return
            if tag in stop:
                return

    def handle_starttag(self, tag, attrs):
        if tag == "p":
            self._close_until({"p"}, {"div", "td", "th", "li", "table", "blockquote"})
        elif tag == "li":
            self._close_until({"li"}, {"ul", "ol"})
        elif tag in ("td", "th"):
            self._close_until({"td", "th"}, {"tr", "table"})
        elif tag == "tr":
            self._close_until({"tr"}, {"table", "thead", "tbody", "tfoot"})
        node = Node(tag, {key: value or "" for key, value in attrs}, self.stack[-1])
        self.stack[-1].children.append(node)
        if tag not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS and self.stack[-1].tag == tag:
            self.stack.pop()

    def handle_endtag(self, tag):
        if tag in VOID_TAGS:
            return
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                return
        self.stray_end_tags[tag] += 1

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def parse_html(text):
    builder = TreeBuilder()
    builder.feed(text)
    builder.close()
    return builder.root


def iter_nodes(node):
    for child in node.children:
        if isinstance(child, Node):
            yield child
            yield from iter_nodes(child)


def find_first(node, predicate):
    for child in iter_nodes(node):
        if predicate(child):
            return child
    return None


def clean_text(text):
    """NBSP -> cách, bỏ ký tự vô hình, gộp khoảng trắng, NFC."""
    text = text.replace("\xa0", " ").translate(ZERO_WIDTH)
    return unicodedata.normalize("NFC", " ".join(text.split()))


def plain_text(node):
    parts = []
    for child in node.children:
        if isinstance(child, str):
            parts.append(child)
        elif child.tag not in DROP_TAGS:
            parts.append(" " + plain_text(child) + " " if child.tag != "br" else " ")
    return clean_text("".join(parts))


def absolute_url(page_url, url):
    """URL tuyệt đối, percent-encode dấu cách/chữ Việt/ngoặc để không vỡ cú pháp link md."""
    url = urljoin(page_url, url.strip())
    return quote(url, safe=":/?#[]@!$&'*+,;=%~")


# ---------------------------------------------------------------- bảng

class Cell:
    __slots__ = ("node", "row", "col", "rowspan", "colspan")

    def __init__(self, node, row, col, rowspan, colspan):
        self.node, self.row, self.col = node, row, col
        self.rowspan, self.colspan = rowspan, colspan


def table_rows(table):
    """Các <tr> của bảng, không lấy <tr> của bảng lồng bên trong."""
    rows = []

    def walk(node):
        for child in node.elements():
            if child.tag == "tr":
                rows.append(child)
            elif child.tag != "table":
                walk(child)
    walk(table)
    return rows


def span_value(node, name):
    value = re.sub(r"\D", "", node.attrs.get(name, "") or "")
    return max(1, int(value)) if value else 1


def expand_table(table):
    """Dàn rowspan/colspan thành lưới logic: grid[r][c] = Cell (cùng một Cell ở mọi ô nó phủ)
    hoặc None nếu hàng thiếu ô. Cell.row/col là vị trí ô gốc trên lưới này."""
    grid = []
    for row_index, tr in enumerate(table_rows(table)):
        while len(grid) <= row_index:
            grid.append({})
        col = 0
        for td in tr.elements():
            if td.tag not in ("td", "th"):
                continue
            while col in grid[row_index]:
                col += 1
            cell = Cell(td, row_index, col, span_value(td, "rowspan"), span_value(td, "colspan"))
            for dr in range(cell.rowspan):
                while len(grid) <= row_index + dr:
                    grid.append({})
                for dc in range(cell.colspan):
                    grid[row_index + dr].setdefault(col + dc, cell)
            col += cell.colspan
    width = max((max(row) + 1 for row in grid if row), default=0)
    return [[row.get(col) for col in range(width)] for row in grid]


def collapse_columns(grid):
    """Cho bảng thường: bỏ cột lưới thừa (ở MỌI hàng đều trống, hoặc đều là phần colspan kéo dài
    của cột bên trái). Cột có dù một ô riêng thì giữ. Bảng khung không dùng hàm này mà gán ô vào
    cột theo vị trí bắt đầu của ô (xem analyze_khung)."""
    if not grid:
        return grid
    keep = []
    for col in range(len(grid[0])):
        redundant = all(row[col] is None or (col > 0 and row[col] is row[col - 1]) for row in grid)
        if not redundant:
            keep.append(col)
    return [[row[col] for col in keep] for row in grid]


# ---------------------------------------------------------------- HTML -> markdown

class MarkdownWriter:
    """Chuyển nội dung một mục sang markdown: đoạn, đậm/nghiêng, danh sách, link, ảnh, bảng."""

    def __init__(self, page_url, stats):
        self.page_url = page_url
        self.stats = stats          # Counter dùng chung để khảo sát
        self.blocks = []
        self.inline = []

    # -- inline
    def walk(self, node, style):
        for child in node.children:
            if isinstance(child, str):
                self.inline.append(("text", child, style))
                continue
            tag = child.tag
            if tag in DROP_TAGS:
                continue
            if tag == "br":
                self.inline.append(("br",))
            elif tag in ("strong", "b"):
                self.walk(child, (True, style[1], style[2]))
            elif tag in ("em", "i"):
                self.walk(child, (style[0], True, style[2]))
            elif tag in INLINE_TAGS:
                self.walk(child, style)
            elif tag == "a":
                self.walk(child, (style[0], style[1], self.link_target(child)))
            elif tag == "img":
                src = child.attrs.get("src", "").strip()
                if src:
                    alt = clean_text(child.attrs.get("alt", "")).replace("]", ")").replace("[", "(")
                    self.inline.append(("img", alt, absolute_url(self.page_url, src)))
            elif tag in HEADING_LEVEL:
                self.flush()
                self.walk(child, style)
                self.flush(prefix="#" * HEADING_LEVEL[tag] + " ")
            elif tag == "figcaption":
                self.flush()
                self.walk(child, (style[0], True, style[2]))
                self.flush()
            elif tag in BLOCK_TAGS:
                self.flush()
                self.walk(child, style)
                self.flush()
            elif tag in ("ul", "ol"):
                self.flush()
                self.write_list(child, style)
            elif tag == "li":       # li lạc ngoài ul/ol
                self.flush()
                self.walk(child, style)
                self.flush(prefix="- ")
            elif tag == "table":
                self.flush()
                self.write_table(child)
            elif tag == "hr":
                self.flush()
                self.blocks.append("---")
            else:
                self.stats["thẻ lạ <%s>" % tag] += 1
                self.walk(child, style)

    def link_target(self, a_node):
        """href tuyệt đối, hoặc None nếu link chỉ bọc ảnh (lightbox) hay trỏ '#'/javascript."""
        href = a_node.attrs.get("href", "").strip()
        if not href or href.startswith("#") or href.lower().startswith("javascript"):
            return None
        has_text = bool(plain_text(a_node))
        has_img = find_first(a_node, lambda n: n.tag == "img") is not None
        if has_img and not has_text:
            return None
        return absolute_url(self.page_url, href)

    def render_inline(self, tokens):
        """tokens -> các dòng markdown (br tách dòng). Dấu ** / * ôm sát chữ, khoảng trắng để ngoài."""
        lines, segments = [], []

        def end_line():
            lines.append(self.render_segments(segments))
            segments.clear()

        for token in tokens:
            if token[0] == "br":
                end_line()
            elif token[0] == "img":
                segments.append(("img", token[1], token[2]))
            else:
                text = token[1].replace("\xa0", " ").translate(ZERO_WIDTH)
                text = re.sub(r"\s+", " ", text)
                if text:
                    segments.append(("text", text, token[2]))
        end_line()
        lines = [unicodedata.normalize("NFC", re.sub(r" {2,}", " ", line).strip()) for line in lines]
        return [line for line in lines if line]

    def render_segments(self, segments):
        # Gộp các đoạn chữ liền nhau cùng kiểu; khoảng trắng đầu/cuối tách ra thành chữ thường.
        pieces = []
        for kind, text, style in segments:
            if kind == "img":
                pieces.append(("img", text, style))
                continue
            core = text.strip()
            lead = text[: len(text) - len(text.lstrip())]
            trail = text[len(text.rstrip()):]
            plain_style = (False, False, style[2])
            for part, part_style in ((lead, plain_style), (core, style), (trail, plain_style)):
                if not part:
                    continue
                if pieces and pieces[-1][0] == "text" and pieces[-1][2] == part_style:
                    pieces[-1] = ("text", pieces[-1][1] + part, part_style)
                else:
                    pieces.append(("text", part, part_style))
        out = []
        index = 0
        while index < len(pieces):
            if pieces[index][0] == "img":
                out.append(f"![{pieces[index][1]}]({pieces[index][2]})")
                index += 1
                continue
            href = pieces[index][2][2]
            group = []
            while index < len(pieces) and pieces[index][0] == "text" and pieces[index][2][2] == href:
                group.append(pieces[index])
                index += 1
            inner = self.emphasize_group(group)
            if href:
                inner = inner.strip()
                out.append(f"[{inner}]({href})" if inner else "")
            else:
                out.append(inner)
        line = "".join(out)
        if "****" in line:
            self.stats["dấu nhấn dính nhau"] += 1
        return line

    @classmethod
    def emphasize_group(cls, group):
        """Các đoạn chữ liền nhau (cùng link) -> markdown. Đoạn nghiêng liền nhau gom thành một cụm
        *…*, đậm đánh dấu bên trong cụm: 'đậm+nghiêng' rồi 'nghiêng' ra ***A**,* chứ không
        ***A****,* (dấu dính nhau, trình hiển thị md đọc sai)."""
        out = []
        index = 0
        while index < len(group):
            italic = group[index][2][1]
            run = []
            while index < len(group) and group[index][2][1] == italic:
                run.append(group[index])
                index += 1
            inner = "".join(cls.emphasis(text, (style[0], False)) for _, text, style in run)
            out.append(cls.emphasis(inner, (False, True)) if italic else inner)
        return "".join(out)

    @staticmethod
    def emphasis(text, style):
        """Bọc dấu đậm/nghiêng; đoạn chỉ có dấu câu/khoảng trắng thì để trơn."""
        if not any(ch.isalnum() for ch in text):
            return text
        marker = ("**" if style[0] else "") + ("*" if style[1] else "")
        return f"{marker}{text}{marker[::-1]}" if marker else text

    def flush(self, prefix=""):
        lines = self.render_inline(self.inline)
        self.inline = []
        if lines:
            if prefix.startswith("#"):
                self.blocks.append(prefix + " ".join(lines))
            else:
                self.blocks.append(prefix + "\n".join(lines))

    # -- khối
    def write_list(self, list_node, style):
        ordered = list_node.tag == "ol"
        number = span_value(list_node, "start") if ordered and list_node.attrs.get("start") else 1
        items = []
        for li in list_node.elements():
            if li.tag != "li":
                self.stats[f"<{li.tag}> nằm thẳng trong <{list_node.tag}>"] += 1
            sub = MarkdownWriter(self.page_url, self.stats)
            sub.walk(li, style)
            sub.flush()
            body = "\n".join(sub.blocks)
            if not body.strip():
                continue
            marker = f"{number}. " if ordered else "- "
            number += 1
            indent = " " * len(marker)
            lines = body.split("\n")
            items.append(marker + lines[0] + "".join("\n" + (indent + line if line else "") for line in lines[1:]))
        if items:
            self.blocks.append("\n".join(items))

    def cell_markdown(self, cell_node):
        sub = MarkdownWriter(self.page_url, self.stats)
        sub.walk(cell_node, (False, False, None))
        sub.flush()
        text = " ".join(" ".join(block.split("\n")) for block in sub.blocks)
        if "|" in text:
            self.stats["ký tự | trong ô bảng"] += 1
        return text.replace("|", "\\|")

    def write_table(self, table):
        grid = collapse_columns(expand_table(table))
        if not grid:
            return
        # Ô gộp (colspan/rowspan) chỉ hiện chữ ở vị trí đầu, các vị trí nó phủ để trống.
        rows = []
        for r, row in enumerate(grid):
            rows.append([self.cell_markdown(cell.node)
                         if cell and not (c > 0 and row[c - 1] is cell) and not (r > 0 and grid[r - 1][c] is cell)
                         else "" for c, cell in enumerate(row)])
        rows = [row for row in rows if any(cell.strip() for cell in row)]
        if not rows:
            return
        width = len(rows[0])
        lines = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * width]
        lines += ["| " + " | ".join(row) + " |" for row in rows[1:]]
        self.blocks.append("\n".join(lines))

    def convert(self, nodes):
        for node in nodes:
            wrapper = Node("#wrap", {}, None)
            wrapper.children = [node]
            self.walk(wrapper, (False, False, None))
        self.flush()
        return "\n\n".join(self.blocks)


# ---------------------------------------------------------------- trang ngành

def canonical_section(title):
    title = SECTION_ALIASES.get(title, title)
    if title not in SECTION_BY_TITLE:
        return None
    return SECTION_BY_TITLE[title]


def read_page(major):
    """-> dict: sections (list theo thứ tự trang), problems (lệch cấu trúc khối verticalTab)."""
    root = parse_html(major["path"].read_text(encoding="utf-8"))
    tab = find_first(root, lambda n: n.attrs.get("id") == "verticalTab")
    if tab is None:
        raise SystemExit(f"DỪNG: {major['path']} không có #verticalTab")
    tab_list = find_first(tab, lambda n: n.tag == "ul" and "resp-tabs-list" in n.classes())
    container = find_first(tab, lambda n: n.tag == "div" and "resp-tabs-container" in n.classes())
    titles = [plain_text(li) for li in tab_list.elements() if li.tag == "li"]
    bodies = [div for div in container.elements() if div.tag == "div"]
    problems = []
    if len(titles) != len(bodies):
        problems.append(f"{len(titles)} tên mục nhưng {len(bodies)} khối nội dung")
    sections = []
    for title, body in zip(titles, bodies):
        heading = find_first(body, lambda n: n.tag == "div" and "tieude" in n.classes())
        heading_text = plain_text(heading) if heading is not None else None
        if heading_text != title:
            problems.append(f"tên mục '{title}' khác tiêu đề trong khối '{heading_text}'")
        content = [child for child in body.children if child is not heading]
        canon = canonical_section(title)
        if canon is None:
            raise SystemExit(f"DỪNG: {major['path']}: mục lạ '{title}', bổ sung SECTION_ALIASES")
        sections.append({"title": title, "number": canon[0], "slug": canon[1],
                         "canonical": canon[2], "content": content})
    numbers = [section["number"] for section in sections]
    duplicated = sorted({number for number in numbers if numbers.count(number) > 1})
    if duplicated:
        raise SystemExit(f"DỪNG: {major['path']}: mục lặp {duplicated}")
    return {"sections": sections, "problems": problems}


def content_text(nodes):
    wrapper = Node("#wrap", {}, None)
    wrapper.children = list(nodes)
    return plain_text(wrapper)


def content_tables(nodes):
    tables = []
    for node in nodes:
        if not isinstance(node, Node):
            continue
        if node.tag == "table":
            tables.append(node)
        else:
            tables.extend(child for child in iter_nodes(node) if child.tag == "table"
                          and not any(a.tag == "table" for a in ancestors(child, node)))
    return tables


def ancestors(node, stop):
    node = node.parent
    while node is not None and node is not stop:
        yield node
        node = node.parent


# ---------------------------------------------------------------- bảng khung

# Từ khóa nhận cột (xét theo thứ tự, khớp đầu tiên thắng) trên nhãn cột đã gộp các tầng tiêu đề.
# 'tuyết': một trang in sai tiêu đề 'Lí tuyết'. 'số tt': bản PDF Sinh dược học.
COLUMN_KEYWORDS = [
    ("prereq", ("tiên quyết",)),
    ("note", ("ghi chú",)),
    ("stt", ("stt", "số tt")),
    ("code", ("mã",)),
    ("lt", ("thuyết", "tuyết")),
    ("th", ("thực hành",)),
    ("self_study", ("tự học",)),
    ("credits", ("tín chỉ",)),
    ("name", ("học phần", "tên")),
]
HEADER_WORDS = ("stt", "số tt", "mã học phần", "học phần", "tín chỉ", "thuyết", "tuyết",
                "thực hành", "tự học", "tiên quyết", "số giờ", "ghi chú")
# Câu tổng tín chỉ ở phần "Tóm tắt yêu cầu" (đoạn chữ hoặc ô bảng, tùy trang); ngoặc chú thích
# giữa cụm từ và con số không chứa chữ số.
SUMMARY_TOTAL_RE = re.compile(r"Tổng số tín chỉ của (?:CTĐT|chương trình đào tạo)\D*?(\d+)\s*tín chỉ")
ROMAN_DIGITS = [(10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
ENGLISH_FUNCTION_WORDS = {"to", "of", "and", "for", "in", "the", "on", "with", "a", "an"}


def cell_runs(node):
    """Ô -> các dòng, mỗi dòng là list (chữ, nghiêng). p/div/li/br tách dòng."""
    lines = [[]]

    def walk(current, italic):
        for child in current.children:
            if isinstance(child, str):
                lines[-1].append((child, italic))
            elif child.tag in DROP_TAGS:
                continue
            elif child.tag == "br":
                lines.append([])
            elif child.tag in ("p", "div", "li"):
                lines.append([])
                walk(child, italic)
                lines.append([])
            else:
                walk(child, italic or child.tag in ("em", "i"))
    walk(node, False)
    return [line for line in lines if clean_text("".join(text for text, _ in line))]


def runs_text(lines, italic=None):
    """Nối chữ các dòng (lọc theo nghiêng nếu italic != None), mỗi dòng cách nhau một dấu cách."""
    parts = []
    for line in lines:
        text = clean_text("".join(t for t, it in line if italic is None or it == italic))
        if text:
            parts.append(text)
    return " ".join(parts)


def is_vietnamese(text):
    """Có chữ mang dấu tiếng Việt (hoặc đ). Tên tiếng Anh trong bảng không có."""
    return any(ch in "đĐ" or (ch.isalpha() and unicodedata.decomposition(ch)) for ch in text)


def roman(number):
    out = ""
    for value, digits in ROMAN_DIGITS:
        while number >= value:
            out += digits
            number -= value
    return out


def ol_number(node):
    """STT in bằng danh sách tự đánh số <ol start="n"><li></li></ol>: con số do trình duyệt vẽ,
    không có trong chữ. Trả về số đó (theo type: 1/I/i/A/a), hoặc '' nếu ô không như vậy.
    Ô vừa có số tự đánh vừa có chữ trong <li> (trình duyệt hiện '9. 1') vẫn lấy số tự đánh;
    nơi gọi đánh dấu trường hợp này."""
    ol = find_first(node, lambda n: n.tag == "ol")
    if ol is None:
        return ""
    items = [li for li in ol.elements() if li.tag == "li"]
    if len(items) != 1:
        return ""
    number = int(re.sub(r"\D", "", ol.attrs.get("start", "")) or 1)
    kind = ol.attrs.get("type", "1")
    if kind in ("I", "i"):
        return roman(number) if kind == "I" else roman(number).lower()
    if kind in ("A", "a"):
        return chr(ord(kind) + number - 1)
    return str(number)


def header_label(grid, header_rows, col):
    labels = []
    for row in header_rows:
        cell = grid[row][col]
        if cell is not None:
            text = plain_text(cell.node)
            if text and (not labels or labels[-1] != text):
                labels.append(text)
    return " / ".join(labels)


def is_header_row(grid, row):
    texts = [plain_text(cell.node).lower() for cell in grid[row] if cell is not None and cell.row == row]
    texts = [text for text in texts if text]
    return bool(texts) and all(any(word in text for word in HEADER_WORDS) for text in texts)


def unique_cells(row):
    seen, cells = set(), []
    for cell in row:
        if cell is not None and id(cell) not in seen:
            seen.add(id(cell))
            cells.append(cell)
    return cells


def analyze_khung(table, stt_fixes=None):
    """Bảng khung -> dict(columns, signature, rows, counts, issues). issues: [(loại, mô tả)].

    Mỗi ô dữ liệu được gán vào cột theo VỊ TRÍ BẮT ĐẦU của ô (Cell.col) đối chiếu với các cột
    tiêu đề, nên ô colspan lấn sang cột bên cạnh (vd ô Tự học colspan=2) vẫn về đúng cột.
    stt_fixes: {(mã, STT web ghi): STT chép} của trang này (xem STT_FIXES), áp trước khi phân
    loại dòng; dòng được sửa giữ STT gốc ở row['web_stt'].
    """
    grid = expand_table(table)
    header_rows = []
    while len(header_rows) < len(grid) and is_header_row(grid, len(header_rows)):
        header_rows.append(len(header_rows))
    width = len(grid[0]) if grid else 0
    # Cột logic = nhóm cột lưới có cùng chồng ô tiêu đề (tiêu đề colspan=2 -> một cột logic).
    groups = []
    for col in range(width):
        key = tuple(id(grid[h][col]) if grid[h][col] is not None else None for h in header_rows)
        if groups and groups[-1]["key"] == key and all(k is not None for k in key):
            groups[-1]["cols"].append(col)
        else:
            groups.append({"key": key, "cols": [col], "label": header_label(grid, header_rows, col)})
    field_of_col, columns, unmapped = {}, {}, []
    for group in groups:
        low = group["label"].lower()
        field = next((f for f, words in COLUMN_KEYWORDS if any(w in low for w in words)), None)
        if field is None or field in columns:
            unmapped.append((group["cols"], group["label"]))
            continue
        columns[field] = group["cols"]
        for col in group["cols"]:
            field_of_col[col] = field
    result = {"signature": " | ".join(g["label"] for g in groups if g["label"] or
                                      any(c in field_of_col for c in g["cols"])),
              "header_rows": len(header_rows), "width": len(groups), "columns": columns,
              "unmapped": [], "rows": [], "counts": collections.Counter(), "issues": []}
    if "name" not in columns:
        result["issues"].append(("cấu trúc", "không thấy cột Học phần"))
        return result
    data_cols_used = set()
    for r in range(len(header_rows), len(grid)):
        cells = unique_cells(grid[r])
        own = [cell for cell in cells if cell.row == r]
        if not own:
            continue
        data_cols_used.update(cell.col for cell in own)
        previous = result["rows"][-1] if result["rows"] else None
        only_name = all(field_of_col.get(cell.col) == "name" for cell in own)
        spanned_other = any(cell.row < r and field_of_col.get(cell.col) not in (None, "name") for cell in cells)
        if only_name and spanned_other and previous is not None:
            previous["continuations"].append([line for cell in own for line in cell_runs(cell.node)])
            continue
        values = {field: "" for field in columns}
        values["name"] = []
        dropped_stt = ""
        for cell in cells:
            field = field_of_col.get(cell.col)
            if field == "name":
                if cell.row == r:
                    values["name"].extend(cell_runs(cell.node))
                continue
            text = plain_text(cell.node)
            if field == "stt":
                auto = ol_number(cell.node)
                if auto:
                    result["counts"]["STT từ <ol start>"] += 1
                    if text:
                        result["issues"].append(("STT vừa có số tự đánh vừa có chữ",
                                                 f"dòng {r + 1}: lấy {auto!r}, bỏ chữ {text!r}"))
                        dropped_stt = text
                    text = auto
            if field is None:
                if text:
                    result["issues"].append(("ô nằm ngoài các cột tiêu đề", f"dòng {r + 1}: {text!r}"))
                continue
            if not text:
                continue
            if cell.row < r:
                result["issues"].append(("ô kéo từ dòng trên (rowspan phủ 2 dòng dữ liệu)",
                                         f"dòng {r + 1}: {field}={text!r}"))
            if values[field]:
                result["issues"].append(("2 ô có chữ trong cùng một cột", f"dòng {r + 1}: {field}"))
                values[field] += " " + text
            else:
                values[field] = text
        if values.get("credits"):
            values["credits"] = re.sub(r"\s*/\s*", "/", values["credits"])
        result["rows"].append({"grid_row": r, "values": values, "continuations": [],
                               "dropped_stt": dropped_stt, "web_stt": ""})
    for cols, label in unmapped:
        if data_cols_used.intersection(cols) or label:
            result["unmapped"].append(f"cột lưới {cols[0] + 1} '{label}'")
    for logical in result["rows"]:
        values = logical["values"]
        fixed = (stt_fixes or {}).get((values.get("code", ""), values.get("stt", "")))
        if fixed:
            logical["web_stt"], values["stt"] = values["stt"], fixed
        classify_row(logical, result)
    return result


def split_same_line(text):
    """'Quản lý tài nguyên và môi trường Environment and Resource Management' -> (vi, en): cắt ở
    từ viết hoa đầu tiên mà từ đó trở đi không còn chữ có dấu, phần Anh >= 2 từ. Không cắt được
    -> (text, '')."""
    words = text.split()
    for index in range(1, len(words) - 1):
        tail = words[index:]
        if words[index][:1].isupper() and not any(is_vietnamese(word) for word in tail) \
                and is_vietnamese(" ".join(words[:index])):
            return " ".join(words[:index]), " ".join(tail)
    return text, ""


def split_name(logical, kind):
    """-> (vi, en, style). style là cách tách tên tiếng Anh, để khảo sát đếm.

    Các kiểu trên web: (1) cùng ô, tiếng Anh in nghiêng; (2) tiếng Anh ở <tr> riêng ngay sau
    (dòng nối); (3) cùng ô, chữ đứng, tiếng Anh ở dòng riêng (<br>/<p>): các dòng đầu có dấu
    tiếng Việt là tên Việt, các dòng sau không dấu là tên Anh; (4) học phần có cả hai trên cùng
    một dòng chữ đứng: cắt bằng split_same_line. Tên đọc từ PDF: xem split_pdf_name.
    """
    lines = logical["values"].get("name") or []
    if logical.get("source") == "pdf":
        return split_pdf_name(lines, logical["no_english"])
    cont = " ".join(runs_text(lines_) for lines_ in logical["continuations"])
    vi = runs_text(lines, italic=False)
    en_same = runs_text(lines, italic=True)
    style = None
    if en_same and not vi:          # cả ô nghiêng: coi là tên Việt
        vi, en_same, style = en_same, "", "ô nghiêng toàn bộ"
    elif en_same:
        style = "cùng ô (nghiêng)"
        # 'Quy hoạch thực nghiệm Introduction to *Design of Experiments*': phần đầu tên Anh chữ đứng.
        # Phải có hư từ tiếng Anh, để 'Tiếng Anh B1 *English B1*' không bị cắt ở 'Anh B1'.
        head, english_lead = split_same_line(vi)
        if english_lead and ENGLISH_FUNCTION_WORDS.intersection(english_lead.split()):
            vi, en_same = head, f"{english_lead} {en_same}"
            style = "cùng ô (nghiêng), đầu tên Anh chữ đứng"
    elif cont:
        pass                        # tên Việt dài xuống nhiều dòng, tiếng Anh ở dòng nối
    elif len(lines) > 1:
        texts = [runs_text([line]) for line in lines]
        cut = next((i for i, text in enumerate(texts) if not is_vietnamese(text)), len(texts))
        if 0 < cut < len(texts) and not any(is_vietnamese(text) for text in texts[cut:]):
            vi, en_same, style = " ".join(texts[:cut]), " ".join(texts[cut:]), "cùng ô (dòng riêng, chữ đứng)"
        elif kind == "course":
            style = "nhiều dòng, không tách được Việt/Anh"
    elif kind == "course" and vi:
        vi, en_same = split_same_line(vi)
        style = "cùng dòng, tách theo dấu" if en_same else "không có tên tiếng Anh"
    if cont:
        style = "dòng nối" if not style else style + " + dòng nối"
    en = " ".join(part for part in (en_same, cont) if part)
    return vi, en, style


def is_italic_line(line):
    return all(italic for text, italic in line if text.strip())


def split_pdf_name(lines, no_english):
    """Ô Học phần đọc từ PDF -> (vi, en, style). Tên tiếng Anh là các dòng in nghiêng toàn bộ ở cuối
    ô; chữ nghiêng đứng trước đó (vd chú thích '(không trùng với … nhóm V.2).' in nghiêng vắt qua
    nhiều dòng) là chữ Việt. PDF không có tên tiếng Anh (no_english) thì cả ô là tên Việt."""
    if no_english:
        return runs_text(lines), "", None
    cut = len(lines)
    while cut and is_italic_line(lines[cut - 1]):
        cut -= 1
    vi, en = runs_text(lines[:cut]), runs_text(lines[cut:])
    if en and not vi:
        return en, "", "ô nghiêng toàn bộ"
    style = "PDF: tên Anh ở dòng nghiêng riêng" if en else None
    if runs_text(lines[:cut], italic=True):
        style = "PDF: chữ nghiêng lẫn trong tên Việt" + (f" + {style}" if style else "")
    return vi, en, style


def row_kind(stt, code, full_name):
    if any(" ".join(filter(None, (stt, code, full_name))).startswith(name) or full_name.startswith(name)
           for name in TOTAL_NAMES):
        return "total"
    if code:
        return "course"
    if ROMAN_RE.match(stt):
        return "section"
    if SUBSECTION_RE.match(stt):
        return "subsection"
    if NUMBER_RE.match(stt) or not stt:
        return "group"
    return "unknown"


def classify_row(logical, result):
    values = logical["values"]
    stt, code = values.get("stt", ""), values.get("code", "")
    kind = row_kind(stt, code, runs_text(values.get("name") or []))
    vi, en, style = split_name(logical, kind)
    counts = result["counts"]

    def issue(category, detail=""):
        where = f"dòng {logical['grid_row'] + 1} [{stt}|{code}|{vi[:45]}]"
        result["issues"].append((category, where + (f" {detail}" if detail else "")))

    if style:
        counts["tên: " + style] += 1
    if kind == "course" and not CODE_RE.match(code):
        issue("mã lạ")
    if kind == "unknown":
        issue("STT lạ")
    logical["kind"] = kind
    counts[kind] += 1
    # Chú thích trong ngoặc -> Ghi chú: phần tiếng Anh nằm trọn trong ngoặc (mọi loại dòng), hoặc
    # đuôi '(...)' của tên dòng nhóm/khối (tên học phần có ngoặc thì giữ nguyên).
    note = ""
    bracketed = re.fullmatch(r"\(([^()]*)\)\.?", en)
    if bracketed:
        note, en = bracketed.group(1).strip(), ""
    elif kind in ("section", "subsection", "group"):
        # Bản PDF có dòng nhóm in cả dấu chấm sau ngoặc: '… (không trùng với … của nhóm V.2).'
        match = re.match(r"^(.*?)\s*\(([^()]*)\)\.?$" if logical.get("source") == "pdf" else r"^(.*?)\s*\(([^()]*)\)$",
                         vi)
        if match and match.group(1):
            vi, note = match.group(1).rstrip(" :.,"), match.group(2).strip()
    logical.update({"vi": vi, "en": en, "note": note, "name_style": style or ""})
    credits = values.get("credits", "")
    if credits and not CREDITS_RE.match(credits):
        issue("Số TC lạ", repr(credits))
    for field in ("lt", "th", "self_study"):
        if values.get(field) and not NUMBER_RE.match(values[field]):
            issue("số giờ lạ", f"{field}={values[field]!r}")
    if values.get("note"):
        issue("(thông tin) cột Ghi chú có chữ", repr(values["note"]))
    if note:
        issue("(thông tin) chú thích ngoặc -> Ghi chú", repr(note[:70]))
    if style and style.startswith("cùng dòng, tách theo dấu"):
        issue("(thông tin) tách Việt/Anh trên cùng một dòng", f"-> {vi!r} | {en!r}")
    if style and style.startswith("nhiều dòng, không tách được"):
        issue("tên nhiều dòng không tách được Việt/Anh", repr(runs_text(values["name"])[:90]))
    if style and style.startswith("PDF: chữ nghiêng lẫn trong tên Việt"):
        issue(("tên học phần" if kind == "course" else "(thông tin) tên nhóm") + " PDF có chữ nghiêng lẫn trong tên Việt",
              repr(runs_text(values["name"])[:90]))
    if kind == "course":
        if not en and not logical.get("no_english"):
            issue("học phần không có tên tiếng Anh")
        if style and style.startswith("ô nghiêng toàn bộ"):
            issue("học phần có tên nghiêng toàn bộ")
        if not credits:
            issue("học phần không có Số TC")
    if kind == "group" and not stt and not credits:
        issue("(thông tin) dòng nhóm không STT/mã/TC", "")
    if kind == "total":
        logical["total"] = credits


def summary_total(text):
    """Tổng TC ghi ở phần 'Tóm tắt yêu cầu' (chữ của mục Khung, đã bỏ thẻ)."""
    match = SUMMARY_TOTAL_RE.search(text)
    return match.group(1) if match else None


def khung_tables(nodes, stt_fixes=None):
    """-> (các cặp (bảng khung, phân tích), các bảng khác). Bảng khung là bảng có cột Mã và cột
    Số tín chỉ."""
    found, others = [], []
    for table in content_tables(nodes):
        analysis = analyze_khung(table, stt_fixes)
        if "code" in analysis["columns"] and "credits" in analysis["columns"]:
            found.append((table, analysis))
        else:
            others.append(table)
    return found, others


# ---------------------------------------------------------------- khảo sát

def survey(majors):
    signatures = collections.Counter()
    deviations = []
    for major in majors:
        rel = major["path"].parent.relative_to(BASE_DIR).as_posix()
        page = read_page(major)
        stats = collections.Counter()
        print(f"\n== {rel}  ({major['name']})")
        present = {section["number"] for section in page["sections"]}
        order = " ".join(section["number"] for section in page["sections"])
        missing = [number for number, _, _ in SECTIONS if number not in present]
        aliases = [f"{s['number']}<-'{s['title']}'" for s in page["sections"] if s["title"] != s["canonical"]]
        print(f"   mục theo thứ tự trang: {order}" + (f"   THIẾU: {' '.join(missing)}" if missing else ""))
        if aliases:
            print(f"   tên khác: {'; '.join(aliases)}")
        for problem in page["problems"]:
            print(f"   LỆCH CẤU TRÚC: {problem}")
            deviations.append((rel, problem))
        for section in page["sections"]:
            text = content_text(section["content"])
            if len(text) < PLACEHOLDER_CHARS:
                print(f"   mục {section['number']} trống/giữ chỗ: {text!r}")
            MarkdownWriter(major["url"], stats).convert(section["content"])
        khung = next((s for s in page["sections"] if s["canonical"] == KHUNG_TITLE), None)
        if khung is None:
            deviations.append((rel, "không có mục Khung"))
        else:
            survey_khung(rel, khung, signatures, deviations)
        if stats:
            print(f"   chuyển md: {dict(stats)}")
    print("\n================ TỔNG HỢP")
    print("Chữ ký hàng tiêu đề bảng khung:")
    for signature, count in signatures.most_common():
        print(f"   {count:>2} × {signature}")
    print(f"Trang lệch khuôn ({len({rel for rel, _ in deviations})} trang):")
    for rel, problem in deviations:
        print(f"   {rel}: {problem}")


def survey_khung(rel, khung, signatures, deviations):
    found, others = khung_tables(khung["content"])
    links = [n.attrs.get("href") for node in khung["content"] if isinstance(node, Node)
             for n in [node, *iter_nodes(node)] if n.tag == "a" and n.attrs.get("href", "").lower().endswith(".pdf")]
    print(f"   khung: {len(found)} bảng khung, {len(others)} bảng khác"
          + (f", link PDF: {links}" if links else ""))
    if len(found) != 1:
        deviations.append((rel, f"{len(found)} bảng khung trong mục Khung"
                                + (f" (chỉ có link PDF {links[0]})" if links else "")))
        return
    table, analysis = found[0]
    signatures[analysis["signature"]] += 1
    counts = analysis["counts"]
    print(f"   tiêu đề ({analysis['header_rows']} hàng, {analysis['width']} cột): {analysis['signature']}")
    if analysis["unmapped"]:
        print(f"   CỘT KHÔNG NHẬN: {analysis['unmapped']}")
        deviations.append((rel, f"cột không nhận {analysis['unmapped']}"))
    kinds = ", ".join(f"{k}={counts[k]}" for k in ("course", "group", "section", "subsection", "total", "unknown") if counts[k])
    styles = ", ".join(f"{k[5:]}={v}" for k, v in sorted(counts.items()) if k.startswith("tên: "))
    print(f"   dòng: {kinds}" + (f"; STT lấy từ <ol start>: {counts['STT từ <ol start>']}"
                                  if counts["STT từ <ol start>"] else ""))
    print(f"   tách tên: {styles}")
    totals = [row.get("total") for row in analysis["rows"] if row["kind"] == "total"]
    summary = summary_total(content_text(khung["content"]))
    print(f"   Tổng cộng: {totals or 'KHÔNG CÓ'}   tóm tắt: {summary or 'KHÔNG CÓ'}")
    if not totals:
        deviations.append((rel, "bảng khung không có dòng Tổng cộng"))
    if not summary:
        deviations.append((rel, "không thấy câu 'Tổng số tín chỉ của chương trình đào tạo'"))
    elif totals and totals[-1] != summary:
        deviations.append((rel, f"Tổng cộng {totals[-1]} khác tóm tắt {summary}"))
    grouped = collections.defaultdict(list)
    for category, detail in analysis["issues"]:
        grouped[category].append(detail)
    for category, details in grouped.items():
        print(f"   ! {category}: {len(details)}")
        for detail in details[:6]:
            print(f"       {detail}")
        if len(details) > 6:
            print(f"       … và {len(details) - 6} dòng nữa")
        if not category.startswith("(thông tin)"):
            deviations.append((rel, f"{category}: {len(details)}"))


# ---------------------------------------------------------------- sinh file

INDEX_FILE = BASE_DIR / "INDEX.md"
KHUNG_COLUMNS = ["STT", "Mã học phần", "Học phần", "Tên tiếng Anh", "Số TC", "LT", "TH", "Tự học",
                 "Tiên quyết", "Ghi chú"]
KHUNG_RULE = "|-----|-------------|----------|---------------|:-----:|:--:|:--:|:------:|------------|---------|"
# Khuôn mục Khung trên cả 26 trang có bảng: '1. Tóm tắt yêu cầu…', phần tóm tắt,
# '2. Khung chương trình đào tạo', bảng khung, rồi ghi chú dưới bảng (nếu có).
SUMMARY_HEADING_RE = re.compile(r"^\d+\.\s*Tóm tắt yêu cầu")
KHUNG_HEADING_RE = re.compile(r"^\d+\.\s*Khung chương trình đào tạo$")
FOOTNOTE_RE = re.compile(r"\s*\((\*+)\)")
PDF_ONLY_MARKER = "Trang gốc chỉ có file PDF"     # check_kct.py check-all bỏ qua file có câu này
EMPTY_SECTION = "_(Trang gốc để trống mục này.)_"
NO_TABLE_NOTES = "_(Trang gốc không có ghi chú dưới bảng.)_"
NO_COPY_NOTES = "_(Không có.)_"
# Loại issue của analyze_khung còn được phép khi sinh file vì đã thành ghi chú khi chép ('mã lạ'
# chỉ cho mã có trong SOURCE_ERRATA). Mọi loại khác, trừ '(thông tin) …', làm bước sinh file dừng.
RESOLVED_ISSUES = {"STT vừa có số tự đánh vừa có chữ", "mã lạ"}
# Học phần không tính vào tổng TC mà có trang (hoặc bản PDF) in không mã: tên -> mã dùng ở các trang
# web khác.
MISSING_CODES = {"Giáo dục thể chất": "PES1000", "Giáo dục quốc phòng": "CME1000", "Kỹ năng bổ trợ": "HUS1012"}
# Bảng khung đọc từ PDF (pdf_khung.py): thứ tự cột phải đúng như sau.
PDF_FIELDS = ["stt", "code", "name", "credits", "lt", "th", "self_study", "prereq"]
# Phần tóm tắt của bản PDF: nhãn ở cột trái, số tín chỉ ở cột phải, cùng hàng với dòng đầu của nhãn.
SUMMARY_NUMBER_RE = re.compile(r"^\d+(/\d+)? tín chỉ$")
PART_HEADING_RE = re.compile(r"^PHẦN [IVX]+\b")
PDF_LINE_TOLERANCE = 4.0    # pt: chữ ngoài bảng lệch đường chân chữ trong khoảng này là cùng một hàng
PDF_INDENT = 10.0           # pt: dòng ghi chú dưới bảng thụt vào hơn lề trái từng này thì mở đoạn mới
WEB_HOURS_PER_CREDIT = 50

# STT in sai trên web (đã soát HTML thô). Ngành -> {(mã, STT web ghi): (STT chép, lý do)}.
STT_FIXES = {
    "vat-ly/khoa-hoc-vat-lieu": {
        ("", "V2.2"): ("V.2.2", "thiếu dấu chấm, các nhóm cùng cấp ghi V.2.1, V.2.3"),
    },
    "hoa-hoc/hoa-hoc": {
        ("PHY1103", "27"): ("25", "dãy STT trên web là 24, 27, 21, 27, 28"),
        ("PHY1104", "21"): ("26", "dãy STT trên web là 24, 27, 21, 27, 28"),
    },
    "hoa-hoc/cong-nghe-ki-thuat-hoa-hoc": {
        ("CHE1097E", "27"): ("25", "dãy STT trên web là 24, 27, 21, 27, 28"),
        ("CHE1098E", "21"): ("26", "dãy STT trên web là 24, 27, 21, 27, 28"),
    },
    "sinh-hoc/cong-nghe-sinh-hoc": {
        ("BIO1136", "84 (73)"): ("84", "dòng này lặp lại học phần STT 73 ở nhóm V.2.2, web ghi kèm số cũ trong ngoặc"),
    },
}
# Mã / số giờ in sai trên web: chép nguyên văn (chính tả giữ như web), ghi vào Ghi chú khi chép (một
# ghi chú cho mỗi lỗi, liệt kê mọi dòng mắc lỗi đó); check_kct.py có danh sách tương ứng để chỉ báo
# WARN. Ngành -> {(loại, giá trị): ghi chú}; loại 'code' / 'prereq' khớp mã ở cột Mã / Tiên quyết,
# 'hours' khớp dòng có mã đó mà số giờ LT/TH/Tự học in sai.
PHI1106_NOTE = ("web ghi mã tiên quyết PHI1106; nhiều khả năng là PHI1006 (Triết học Mác – Lênin, STT 1 của"
                " khung này), các trang ngành khác đều ghi tiên quyết của PEC1008 và PHI1002 là PHI1006")
FLF1207_HOURS_NOTE = ("web ghi số giờ LT/TH/Tự học 25/25/175 = 225, không bằng 50 × 5 TC; 15 trang ngành khác"
                      " ghi 25/50/175, nhiều khả năng TH là 50")
CHE4051_HOURS_NOTE = ("web ghi số giờ LT/TH/Tự học 75/70/355 = 500 = 50 × 10, không bằng 50 × 7 TC; nhiều khả năng"
                      " là số giờ của bản 10 TC cũ (bản PDF ngành Hóa dược và CNKT hóa học CLC trong curriculum/kct_hoa"
                      " ghi CHE4051 10 TC), còn số TC 7 khớp các tổng trên trang; khóa luận 7 TC ngành Hóa học"
                      " (CHE4052) ghi 75/60/215")
SOURCE_ERRATA = {
    "moi-truong/cong-nghe-ki-thuat-moi-truong": {
        ("code", "G304E"): "web ghi mã G304E; nhiều khả năng là EVS3402E (cùng tên, cùng TC/giờ, cùng khoa;"
                           " ngành Khoa học môi trường dùng EVS3402E)",
    },
    "toan-co-tin/khoa-hoc-du-lieu": {
        ("prereq", "MAT3507MAT2323"): "web ghi hai mã tiên quyết dính liền MAT3507MAT2323; nhiều khả năng là"
                                      " MAT3507, MAT2323 (một dòng khác của trang in hai mã này ở hai đoạn riêng)",
    },
    "dia-chat/dia-chat-hoc": {
        ("prereq", "GE02059"): "web ghi mã tiên quyết GE02059 (số 0); nhiều khả năng là GEO2059 (chữ O),"
                               " mã có trong khung này",
    },
    "dia-li/dia-ly-tu-nhien": {
        ("hours", "FLF1207"): FLF1207_HOURS_NOTE,
    },
    "dia-li/khoa-hoc-thong-tin-dia-khong-gian": {
        ("prereq", "PHI1106"): PHI1106_NOTE,
        ("hours", "FLF1207"): FLF1207_HOURS_NOTE,
    },
    "dia-li/quan-li-dat-dai": {
        ("prereq", "PHI1106"): PHI1106_NOTE,
        ("hours", "FLF1207"): FLF1207_HOURS_NOTE,
    },
    "dia-li/quan-ly-phat-trien-do-thi-va-bat-dong-san": {
        ("prereq", "PHI1106"): PHI1106_NOTE,
        ("hours", "FLF1207"): FLF1207_HOURS_NOTE,
        ("hours", "CME1000"): "web ghi số giờ LT/TH/Tự học 5/110/85 = 200, không bằng 50 × 8 TC; đó là số giờ của"
                              " PES1000 ở 15 trang ngành khác, tức cột giờ bị lệch lên một dòng; nhiều khả năng là"
                              " 60/80/260 như 15 trang đó",
        ("hours", "PES1000"): "web ghi số giờ LT/TH/Tự học 31/14/105 = 150, không bằng 50 × 4 TC; đó là số giờ của"
                              " HUS1012 ngay dòng dưới, tức cột giờ bị lệch lên một dòng; nhiều khả năng là 5/110/85"
                              " như 15 trang ngành khác",
    },
    "hoa-hoc/hoa-duoc": {
        ("hours", "CHE4051"): CHE4051_HOURS_NOTE,
    },
    "kttv-hd/tai-nguyen-va-moi-truong-nuoc": {
        ("hours", "HMO1905"): "web ghi số giờ LT/TH/Tự học 45/60/215 = 320, không bằng 50 × 7 TC; nhiều khả năng LT"
                              " là 75 (khóa luận ngành Hải dương học HMO1903 và 14 học phần 7 TC trên web ghi"
                              " 75/60/215)",
    },
    "toan-co-tin/khoa-hoc-may-tinh-va-thong-tin": {
        ("hours", "MAT4080"): "web ghi số giờ LT/TH/Tự học 70/60/215 = 345, không bằng 50 × 7 TC; nhiều khả năng LT"
                              " là 75 (khóa luận ngành Toán học MAT4070 và Khoa học dữ liệu MAT4083 ghi 75/60/215)",
    },
    "toan-co-tin/toan-tin": {
        ("hours", "MAT4082"): "web ghi số giờ LT/TH/Tự học 75/62/275 = 412, không bằng 50 × 7 TC; nhiều khả năng là"
                              " 75/60/215 như khóa luận ngành Toán học MAT4070 và Khoa học dữ liệu MAT4083",
    },
    "hoa-hoc/cong-nghe-ki-thuat-hoa-hoc": {
        ("hours", "CHE4051"): CHE4051_HOURS_NOTE,
        ("prereq", "CHE1079E"): "web ghi mã tiên quyết CHE1079E; nhiều khả năng là CHE1079 (Hoá học môi trường, có"
                                " trong khung này); CHE1079E là mã của chương trình CLC, bản PDF ngành chuẩn"
                                " (curriculum/kct_hoa) ghi CHE1079",
        ("prereq", "CHE3045E"): "web ghi mã tiên quyết CHE3045E; nhiều khả năng là CHE3045 (Hóa học dầu mỏ, có"
                                " trong khung này); CHE3045E là mã của chương trình CLC, bản PDF ngành chuẩn"
                                " (curriculum/kct_hoa) ghi CHE3045",
    },
}
ERRATA_LABELS = {"code": "mã", "prereq": "tiên quyết", "hours": "số giờ"}


# Số TC khai báo ở dòng nhóm/khối mâu thuẫn với các dòng con ngay trên web (đã soát HTML thô): chép
# nguyên văn, ghi vào Ghi chú khi chép; check_kct.py có danh sách tương ứng để C4 chỉ báo WARN.
# Ngành -> {(STT, tên nhóm): ghi chú}.
SOURCE_INCONSISTENCIES = {
    "toan-co-tin/khoa-hoc-du-lieu": {
        ("8", "Ngoại ngữ B1"): "web ghi Số TC 5/15 nhưng liệt kê 7 ngoại ngữ × 5 TC = 35 (ngành Toán học ghi 5/35)",
        ("II", "Khối kiến thức theo lĩnh vực"): "web ghi Số TC 5 nhưng liệt kê 5 học phần cộng 13 TC, tức chọn 5"
                                                " trong 13 (ngành Toán học ghi 5/13)",
    },
    "dia-li/dia-ly-tu-nhien": {
        ("II", "Khối kiến thức theo lĩnh vực"): "web ghi Số TC 5 nhưng liệt kê 5 học phần cộng 13 TC, tức chọn 5"
                                                " trong 13 (ngành Toán học ghi 5/13)",
    },
    "hoa-hoc/cong-nghe-ki-thuat-hoa-hoc": {
        ("", "Các học phần thay thế khóa luận tốt nghiệp"): "web ghi Số TC 7/15 nhưng các học phần thay thế liệt kê"
                                                            " cộng 30 TC",
    },
    "hoa-hoc/hoa-duoc": {
        ("", "Các học phần thay thế khóa luận tốt nghiệp"): "web ghi Số TC 7/15 nhưng các học phần thay thế liệt kê"
                                                            " cộng 10 TC",
    },
    "sinh-hoc/cong-nghe-sinh-hoc": {
        ("IV.1", "Các học phần bắt buộc"): "web ghi Số TC 32 (phần tóm tắt cũng ghi 32) nhưng 15 học phần bắt buộc"
                                           " liệt kê cộng 33 TC",
    },
    "vat-ly/cong-nghe-ban-dan": {
        ("V.2", "Các học phần tự chọn"): "PDF ghi Số TC 18/39 nhưng 14 học phần tự chọn liệt kê cộng 42 TC; phần"
                                         " tóm tắt của chính file ghi 18/42",
    },
}
# Ghi chú khi chép riêng của bản PDF: ngành -> [(nhãn cho INDEX, ghi chú)].
PDF_REMARKS = {
    "sinh-hoc/sinh-duoc-hoc": [
        ("mã khác bản web", "PDF dùng mã khác cả 26 trang ngành trên web cho 5 học phần chung: INM1001 Tin học cơ sở"
                            " (web: HUS1011); GEO1050, PHY1070, MAT1060, PHY1020 của khối kiến thức theo lĩnh vực"
                            " (web: HUS1021–HUS1024, cùng tên, cùng Số TC); PHI1002 không ghi tiên quyết (22/26"
                            " trang web ghi PHI1006). Chép nguyên văn; chốt mã khi nạp khoa Sinh vào DB."),
    ],
}


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text.rstrip("\n") + "\n")


def normalize_prereq(text):
    """'MAT2301/ MAT2321 MAT2303;MAT2502' -> 'MAT2301/MAT2321, MAT2303, MAT2502': '/' (hoặc) viết
    liền; các cụm cách nhau bằng dấu cách, ',' hay ';' (và) nối bằng ', '. Ngoặc nhóm giữ nguyên."""
    text = re.sub(r"\s*/\s*", "/", text)
    return ", ".join(part for part in re.split(r"[\s,;]+", text) if part)


def demote_headings(markdown):
    """Tiêu đề '#'/'##' trong phần chữ của file khung -> '###', để không cắt ngang các mục '##'."""
    return re.sub(r"^#{1,2} ", "### ", markdown, flags=re.M)


def has_media(nodes):
    return any(n.tag in ("img", "table") for node in nodes if isinstance(node, Node)
               for n in (node, *iter_nodes(node)))


def file_header(major, section_title, web_title=None):
    lines = [f"# {section_title} - Ngành {major['name']}", "",
             f"**Khoa:** {major['tab']} (`{major['faculty_id']}`)",
             f"**Nguồn:** {major['url']}"]
    if web_title and web_title != section_title:
        lines.append(f"**Tên mục trên trang:** {web_title}")
    return lines


def section_body(major, section, stats):
    """-> (markdown, trạng thái '' | 'trống' | 'giữ chỗ')."""
    markdown = MarkdownWriter(major["url"], stats).convert(section["content"])
    text = content_text(section["content"])
    if not markdown.strip():
        return EMPTY_SECTION, "trống"
    if len(text) < PLACEHOLDER_CHARS and not has_media(section["content"]):
        return f'_(Trang gốc để trống mục này, chỉ ghi: "{text}".)_', "giữ chỗ"
    return markdown, ""


def split_khung_content(rel, nodes, table):
    """Nội dung mục Khung -> (các node phần tóm tắt, các node sau bảng khung)."""
    def index_of(predicate):
        return [i for i, node in enumerate(nodes) if isinstance(node, Node) and predicate(node)]

    at_table = index_of(lambda node: node is table or any(child is table for child in iter_nodes(node)))
    at_summary = index_of(lambda node: SUMMARY_HEADING_RE.match(plain_text(node)))
    at_khung = index_of(lambda node: KHUNG_HEADING_RE.match(plain_text(node)))
    if not (len(at_table) == len(at_summary) == len(at_khung) == 1
            and at_summary[0] < at_khung[0] < at_table[0]):
        raise SystemExit(f"DỪNG: {rel}: mục Khung lệch khuôn (tóm tắt {at_summary}, tiêu đề khung {at_khung},"
                         f" bảng {at_table})")
    stray = content_text(nodes[:at_summary[0]]) + content_text(nodes[at_khung[0] + 1:at_table[0]])
    if stray:
        raise SystemExit(f"DỪNG: {rel}: mục Khung có chữ ngoài khuôn: {stray[:80]!r}")
    return nodes[at_summary[0] + 1:at_khung[0]], nodes[at_table[0] + 1:]


def fill_missing_codes(rows, source="web"):
    """GDTC/GDQP/Kỹ năng bổ trợ in không mã (dòng có STT số, không mã): điền mã như các trang khác,
    Ghi chú '<source> không ghi mã' (lệ của curriculum/kct_hoa/SPEC.md); source là 'web' hoặc 'PDF'.
    Trả các dòng đã điền."""
    filled = []
    for row in rows:
        values = row["values"]
        code = next((code for prefix, code in MISSING_CODES.items() if row["vi"].startswith(prefix)), None)
        if code and row["kind"] == "group" and NUMBER_RE.match(values.get("stt", "")) and not values.get("code"):
            values["code"], row["kind"] = code, "course"
            row["note"] = "; ".join(filter(None, (row["note"], f"{source} không ghi mã")))
            filled.append(row)
    return filled


def khung_cells(row):
    values = row["values"]
    stt, code, vi = values.get("stt", ""), values.get("code", ""), row["vi"]
    if row["kind"] == "total":      # ô 'Tổng cộng' có trang gộp từ cột STT: đưa về cột Học phần
        stt, code, vi = "", "", " ".join(filter(None, (stt, code, vi)))
    notes = [values.get("note", ""), row["note"]]
    notes += [f"({marker})" for marker in FOOTNOTE_RE.findall(vi)]
    vi = FOOTNOTE_RE.sub("", vi).strip()
    return [stt, code, vi, row["en"], values.get("credits", ""), values.get("lt", ""), values.get("th", ""),
            values.get("self_study", ""), normalize_prereq(values.get("prereq", "")),
            "; ".join(note for note in notes if note)]


def check_resolved(rel, analysis):
    errata_codes = {value for field, value in SOURCE_ERRATA.get(rel, {}) if field == "code"}
    problems = [f"{category}: {detail}" for category, detail in analysis["issues"]
                if not category.startswith("(thông tin)") and category not in RESOLVED_ISSUES]
    problems += [f"mã lạ {row['values']['code']} (bổ sung SOURCE_ERRATA nếu đúng là web in sai)"
                 for row in analysis["rows"] if row["kind"] == "course"
                 and not CODE_RE.match(row["values"]["code"]) and row["values"]["code"] not in errata_codes]
    problems += [f"cột không nhận {column}" for column in analysis["unmapped"]]
    if not any(row["kind"] == "total" for row in analysis["rows"]):
        problems.append("không có dòng Tổng cộng")
    if problems:
        raise SystemExit(f"DỪNG: {rel}: bảng khung còn chỗ chưa xử lý:\n   " + "\n   ".join(problems))


def copy_notes(rel, analysis):
    """-> (các dòng Ghi chú khi chép, nhãn ngắn cho INDEX)."""
    notes, labels = [], []
    fixes, errata = STT_FIXES.get(rel, {}), SOURCE_ERRATA.get(rel, {})
    inconsistencies = SOURCE_INCONSISTENCIES.get(rel, {})
    used_fixes, used_inconsistencies = set(), set()
    errata_rows = {}    # key SOURCE_ERRATA -> các dòng mắc lỗi; ghi chú đặt ở chỗ dòng đầu tiên
    auto_numbers = analysis["counts"]["STT từ <ol start>"]
    if auto_numbers:
        notes.append(f"Cột STT: {auto_numbers} ô dùng danh sách tự đánh số (`<ol start>`), con số do trình duyệt"
                     " vẽ, không nằm trong chữ của trang; chép theo số trình duyệt hiển thị.")
    for row in analysis["rows"]:
        values = row["values"]
        code = values.get("code", "")
        where = f"STT {values.get('stt') or '-'}" + (f" ({code})" if code else "")
        if row["web_stt"]:
            fixed, reason = fixes[(code, row["web_stt"])]
            used_fixes.add((code, row["web_stt"]))
            notes.append(f"{where}: web ghi STT `{row['web_stt']}` → chép `{fixed}`; {reason}.")
        if row["dropped_stt"]:
            notes.append(f"{where}: ô STT là danh sách tự đánh số bắt đầu từ {values['stt']} nhưng mục danh sách"
                         f" còn chữ \"{row['dropped_stt']}\" (trình duyệt hiện \"{values['stt']}."
                         f" {row['dropped_stt']}\"); chép `{values['stt']}`.")
            labels.append(f"ô STT lẫn chữ ({code})")
        if row["name_style"].startswith("cùng dòng, tách theo dấu"):
            notes.append(f"{where}: tên Việt và Anh in liền trên cùng một dòng chữ đứng; tách ở chỗ hết chữ có"
                         f" dấu: \"{row['vi']}\" / \"{row['en']}\".")
            labels.append(f"tách tên Việt/Anh cùng dòng ({code})")
        if row["name_style"].startswith("cùng ô (nghiêng), đầu tên Anh chữ đứng"):
            notes.append(f"{where}: tên Anh chỉ in nghiêng một phần, phần đầu chữ đứng dính sau tên Việt; tách ở"
                         f" chỗ hết chữ có dấu: \"{row['vi']}\" / \"{row['en']}\".")
            labels.append(f"tên Anh nghiêng một phần ({code})")
        if row["kind"] == "total" and (values.get("stt") or code):
            notes.append("Dòng Tổng cộng: chữ \"Tổng cộng\" nằm ở ô gộp bắt đầu từ cột STT; chép vào cột Học phần.")
        tokens = {("code", code), ("hours", code)} | {("prereq", token) for token in
                                                      re.split(r"[\s,;/()]+", values.get("prereq", "")) if token}
        for key in sorted(tokens & errata.keys()):
            if key not in errata_rows:
                errata_rows[key] = []
                notes.append(key)
                labels.append(f"{ERRATA_LABELS[key[0]]} nghi in sai: {key[1]}")
            errata_rows[key].append(where)
        key = (values.get("stt", ""), row["vi"])
        if row["kind"] != "course" and key in inconsistencies:
            used_inconsistencies.add(key)
            notes.append(f"{where} \"{row['vi']}\": {inconsistencies[key]}; chép nguyên văn.")
            labels.append(f"Số TC nhóm mâu thuẫn ({key[0] or row['vi']})")
    notes = [f"{', '.join(errata_rows[note])}: {errata[note]}." if isinstance(note, tuple) else note
             for note in notes]
    unused = (sorted(fixes.keys() - used_fixes) + sorted(errata.keys() - errata_rows.keys())
              + sorted(inconsistencies.keys() - used_inconsistencies))
    if unused:
        raise SystemExit(f"DỪNG: {rel}: STT_FIXES/SOURCE_ERRATA/SOURCE_INCONSISTENCIES không khớp dòng nào: {unused}")
    if used_fixes:
        labels.insert(0, f"sửa STT: {len(used_fixes)}")
    return notes, labels


def khung_markdown(major, rel, section, stats):
    """-> (markdown file 03, info cho INDEX: total, codes, labels)."""
    lines = file_header(major, KHUNG_TITLE, section["title"])
    fixes = {key: fixed for key, (fixed, _) in STT_FIXES.get(rel, {}).items()}
    found, _ = khung_tables(section["content"], fixes)
    if not found:
        links = [absolute_url(major["url"], n.attrs["href"]) for node in section["content"]
                 if isinstance(node, Node) for n in (node, *iter_nodes(node))
                 if n.tag == "a" and n.attrs.get("href", "").lower().endswith(".pdf")]
        if len(links) != 1:
            raise SystemExit(f"DỪNG: {rel}: mục Khung không có bảng khung, link PDF: {links}")
        pdf_path = major["path"].parent / links[0].rsplit("/", 1)[-1]
        if pdf_path.exists():
            return pdf_khung_markdown(rel, lines, links[0], pdf_path)
        lines += ["", f"{PDF_ONLY_MARKER}, chưa tải về: {links[0]}"]
        return "\n".join(lines), {"total": "", "codes": "", "labels": ["khung chỉ có file PDF"]}
    if len(found) != 1:
        raise SystemExit(f"DỪNG: {rel}: {len(found)} bảng khung trong mục Khung")
    table, analysis = found[0]
    check_resolved(rel, analysis)
    filled = fill_missing_codes(analysis["rows"])
    total = [row["total"] for row in analysis["rows"] if row["kind"] == "total"][-1]
    summary_nodes, after_nodes = split_khung_content(rel, section["content"], table)
    summary = demote_headings(MarkdownWriter(major["url"], stats).convert(summary_nodes))
    after = demote_headings(MarkdownWriter(major["url"], stats).convert(after_nodes))
    if summary_total(content_text(summary_nodes)) != total:
        raise SystemExit(f"DỪNG: {rel}: Tổng cộng {total} khác tổng ở phần tóm tắt")
    notes, labels = copy_notes(rel, analysis)
    return khung_document(rel, lines, analysis, total, after, summary, notes, labels, filled, "web")


def khung_document(rel, lines, analysis, total, after, summary, notes, labels, filled, source, remarks=()):
    """Phần chung của file 03 bản web và bản PDF: dòng tổng, bảng, các mục '##', nhãn cho INDEX.
    lines: phần đầu file; notes/labels: ghi chú khi chép và nhãn đã có; filled: các dòng đã điền mã
    (fill_missing_codes); remarks: [(nhãn, ghi chú)] đặt cuối."""
    lines = lines + [f"**Tổng số tín chỉ:** {total}", "", "| " + " | ".join(KHUNG_COLUMNS) + " |", KHUNG_RULE]
    for row in analysis["rows"]:
        cells = khung_cells(row)
        if any("|" in cell for cell in cells):
            raise SystemExit(f"DỪNG: {rel}: ô có ký tự '|': {cells}")
        lines.append("| " + " | ".join(cells) + " |")
    others = "các trang khác" if source == "web" else "các trang web"
    for row in filled:
        notes.append(f"STT {row['values']['stt']} ({row['values']['code']}): {source} không ghi mã cho \"{row['vi']}\";"
                     f" điền {row['values']['code']} như {others}, Ghi chú = `{source} không ghi mã`.")
    if filled:
        labels.append("điền mã " + ", ".join(row["values"]["code"] for row in filled))
    for label, remark in remarks:
        notes.append(remark)
        labels.append(label)
    lines += ["", "## Ghi chú của tài liệu", "", after or NO_TABLE_NOTES,
              "", "## Tóm tắt yêu cầu chương trình đào tạo", "", summary,
              "", "## Ghi chú khi chép", ""]
    lines += [f"- {note}" for note in notes] or [NO_COPY_NOTES]
    codes = {row["values"]["code"] for row in analysis["rows"] if row["kind"] == "course"}
    return "\n".join(lines), {"total": total, "codes": str(len(codes)), "labels": labels}


# ---------------------------------------------------------------- khung từ file PDF

def pdf_analysis(rel, pdf):
    """Bảng đọc từ PDF (pdf_khung.read_khung_pdf) -> dict cùng dạng analyze_khung, thêm no_english
    (không học phần nào có dòng tên in nghiêng: PDF không có tên tiếng Anh)."""
    fields = [next((field for field, words in COLUMN_KEYWORDS if any(word in label.lower() for word in words)), None)
              for label in pdf["header"]]
    if fields != PDF_FIELDS:
        raise SystemExit(f"DỪNG: {rel}: cột của bảng PDF {pdf['header']} nhận thành {fields}, cần {PDF_FIELDS}")
    result = {"columns": {field: [index] for index, field in enumerate(fields)}, "unmapped": [], "rows": [],
              "counts": collections.Counter(), "issues": []}
    for index, row in enumerate(pdf["rows"]):
        values = {field: cell if field == "name" else runs_text(cell) for field, cell in zip(fields, row["cells"])}
        if values["credits"]:
            values["credits"] = re.sub(r"\s*/\s*", "/", values["credits"])
        result["rows"].append({"grid_row": index, "values": values, "continuations": [], "dropped_stt": "",
                               "web_stt": "", "source": "pdf"})
    result["no_english"] = not any(is_italic_line(line) for logical in result["rows"] if logical["values"]["code"]
                                   for line in logical["values"]["name"])
    for logical in result["rows"]:
        logical["no_english"] = result["no_english"]
        classify_row(logical, result)
    return result


def pdf_visual_lines(lines):
    """Chữ ngoài bảng [(baseline, x0, chữ)] -> các hàng [baseline, x0, chữ]: các mẩu cùng đường chân
    chữ (vd gạch đầu dòng '-' in rời trước nhãn) nối theo x."""
    rows = []
    for line in sorted(lines):
        if rows and line[0] - rows[-1][0][0] <= PDF_LINE_TOLERANCE:
            rows[-1].append(line)
        else:
            rows.append([line])
    return [[row[0][0], min(x0 for _, x0, _ in row), " ".join(text for _, _, text in sorted(row, key=lambda piece: piece[1]))]
            for row in rows]


def pdf_summary(rel, before_lines):
    """Chữ trên bảng ở trang 1 của PDF -> (markdown phần tóm tắt, chữ thuần để tìm tổng TC). Khuôn:
    'PHẦN III…', '1. Tóm tắt yêu cầu…', các mục, '2. Khung chương trình đào tạo'. Mỗi số tín chỉ cùng
    hàng với dòng đầu của nhãn; dòng nhãn không mở bằng '-' / '+' là dòng nối của mục trước."""
    numbers = [line for line in before_lines if SUMMARY_NUMBER_RE.match(line[2])]
    labels = pdf_visual_lines([line for line in before_lines if not SUMMARY_NUMBER_RE.match(line[2])])
    texts = [text for _, _, text in labels]
    at_summary = [i for i, text in enumerate(texts) if SUMMARY_HEADING_RE.match(text)]
    at_khung = [i for i, text in enumerate(texts) if KHUNG_HEADING_RE.match(text)]
    if not (len(at_summary) == len(at_khung) == 1 and at_khung[0] == len(texts) - 1
            and all(PART_HEADING_RE.match(text) for text in texts[:at_summary[0]])):
        raise SystemExit(f"DỪNG: {rel}: chữ trên bảng PDF lệch khuôn: {texts}")
    body = labels[at_summary[0] + 1:at_khung[0]]
    for _, _, text in body:
        if re.search(r"\d+(/\d+)?\s*tín chỉ$", text):
            raise SystemExit(f"DỪNG: {rel}: nhãn tóm tắt dính số tín chỉ: {text!r}")
    for baseline, _, number in numbers:
        hits = [label for label in body if abs(label[0] - baseline) <= PDF_LINE_TOLERANCE]
        if len(hits) != 1 or len(hits[0]) > 3:
            raise SystemExit(f"DỪNG: {rel}: số {number!r} không gắn được vào đúng một nhãn ({len(hits)} nhãn cùng hàng)")
        hits[0].append(number)
    items = []
    for label in body:
        number = label[3] if len(label) > 3 else ""
        if items and not label[2].startswith(("-", "+")):
            if number:
                raise SystemExit(f"DỪNG: {rel}: số {number!r} nằm ở dòng nối {label[2]!r}")
            items[-1][0] += " " + label[2]
        else:
            items.append([label[2], number])
    blocks = []
    for text, number in items:
        text = " ".join(filter(None, (text, number)))
        if text.startswith(("-", "+")):
            line = ("- " if text[0] == "-" else "  + ") + text[1:].strip()
            if blocks and blocks[-1].startswith(("- ", "  + ")):
                blocks[-1] += "\n" + line
            else:
                blocks.append(line)
        else:
            blocks.append(text)
    return "\n\n".join(blocks), " ".join(" ".join(filter(None, item)) for item in items)


def pdf_paragraphs(after_lines):
    """Chữ dưới bảng ở trang cuối -> các đoạn: dòng thụt vào so với lề trái mở đoạn mới."""
    lines = pdf_visual_lines(after_lines)
    if not lines:
        return ""
    margin = min(x0 for _, x0, _ in lines)
    paragraphs = []
    for _, x0, text in lines:
        if paragraphs and x0 <= margin + PDF_INDENT:
            paragraphs[-1] += " " + text
        else:
            paragraphs.append(text)
    return "\n\n".join(paragraphs)


def pdf_hours_note(rows):
    """-> (ghi chú, nhãn) nếu mọi dòng học phần có đủ số giờ cùng tính N giờ/TC, N khác 50; không thì
    ('', '')."""
    ratios = collections.Counter()
    for row in rows:
        values = row["values"]
        hours = [values.get(field, "") for field in ("lt", "th", "self_study")]
        if row["kind"] == "course" and NUMBER_RE.match(values.get("credits", "")) and all(map(NUMBER_RE.match, hours)):
            total, credits = sum(map(int, hours)), int(values["credits"])
            ratios[total / credits if credits else None] += 1
    if len(ratios) != 1:
        return "", ""
    ratio, count = next(iter(ratios.items()))
    if ratio is None or ratio != int(ratio) or ratio == WEB_HOURS_PER_CREDIT:
        return "", ""
    ratio = int(ratio)
    return (f"PDF tính {ratio} giờ/TC: LT + TH + Tự học = {ratio} × Số TC ở cả {count} dòng học phần có đủ số giờ,"
            f" khác {WEB_HOURS_PER_CREDIT} giờ/TC của các trang web; chép nguyên văn."), f"{ratio} giờ/TC"


def pdf_khung_markdown(rel, lines, url, pdf_path):
    """Mục Khung chỉ có link PDF và file PDF đã tải về: bảng đọc từ PDF (pdf_khung.py)."""
    try:
        import pdf_khung
    except ImportError as error:
        raise SystemExit(f"DỪNG: {rel}: cần PyMuPDF để đọc {pdf_path.name} (pip install pymupdf): {error}")
    pdf = pdf_khung.read_khung_pdf(pdf_path, HEADER_WORDS)
    analysis = pdf_analysis(rel, pdf)
    check_resolved(rel, analysis)
    filled = fill_missing_codes(analysis["rows"], "PDF")
    total = [row["total"] for row in analysis["rows"] if row["kind"] == "total"][-1]
    summary, summary_text = pdf_summary(rel, pdf["before_lines"])
    if summary_total(summary_text) != total:
        raise SystemExit(f"DỪNG: {rel}: Tổng cộng {total} khác tổng ở phần tóm tắt của PDF")
    notes = ["Khung lấy từ file PDF (có lớp chữ, không phải ảnh scan; đọc bằng `pdf_khung.py`, không OCR): ô theo đường kẻ"
             " của bảng, chữ theo thứ tự ký tự trong file, chuẩn NFC."]
    labels = ["khung từ file PDF"]
    if analysis["no_english"]:
        notes.append("PDF không có tên tiếng Anh; cột Tên tiếng Anh để trống.")
        labels.append("không có tên tiếng Anh")
    else:
        notes.append("Tên tiếng Anh là các dòng in nghiêng toàn bộ ở cuối ô Học phần của PDF.")
    if pdf["empty_rows"]:
        notes.append(f"Bỏ {pdf['empty_rows']} dòng trống của bảng PDF.")
    hours_note, hours_label = pdf_hours_note(analysis["rows"])
    if hours_note:
        notes.append(hours_note)
        labels.append(hours_label)
    more_notes, more_labels = copy_notes(rel, analysis)
    lines = lines + [f"**File PDF:** {url}"]
    return khung_document(rel, lines, analysis, total, pdf_paragraphs(pdf["after_lines"]), summary,
                          notes + more_notes, labels + more_labels, filled, "PDF", PDF_REMARKS.get(rel, ()))


def index_markdown(rows):
    lines = ["# Chương trình đào tạo 28 ngành chuẩn - trang tuyển sinh HUS", "",
             f"**Nguồn:** {LIST_URL} (bản chụp: `FETCH_LOG.md`)",
             "Sinh bởi `parse_hus_web.py`, không sửa tay. Khuôn file khung: `SPEC.md`.", "",
             "Mỗi ngành một thư mục `<id khoa>/<ngành>/`; mỗi mục của trang một file `NN_<mục>.md`, số đánh theo"
             " tên mục (`SPEC.md`). Mục không có trên trang thì không có file (cột Thiếu mục). Số mã là số mã"
             " học phần khác nhau trong bảng khung.", "",
             "| Khoa | Ngành | Trang gốc | Tổng TC | Số mã | Thiếu mục | Ghi chú |",
             "|------|-------|-----------|--------:|------:|-----------|---------|"]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def generate(majors):
    stats = collections.Counter()
    index_rows, written = [], 0
    for major in majors:
        rel = major["path"].parent.relative_to(BASE_DIR).as_posix()
        page = read_page(major)
        if page["problems"]:
            raise SystemExit(f"DỪNG: {rel}: {page['problems']}")
        directory = major["path"].parent
        for old in directory.glob("[0-9][0-9]_*.md"):
            old.unlink()
        info, placeholders = {"total": "", "codes": "", "labels": []}, []
        for section in sorted(page["sections"], key=lambda s: s["number"]):
            if section["canonical"] == KHUNG_TITLE:
                text, info = khung_markdown(major, rel, section, stats)
            else:
                body, state = section_body(major, section, stats)
                if state:
                    placeholders.append(section["number"])
                text = "\n".join(file_header(major, section["canonical"], section["title"]) + ["", body])
            write_text(directory / f"{section['number']}_{section['slug']}.md", text)
            written += 1
        present = {section["number"] for section in page["sections"]}
        missing = [number for number, _, _ in SECTIONS if number not in present]
        labels = info["labels"] + ([f"mục để trống: {', '.join(placeholders)}"] if placeholders else [])
        index_rows.append([f"`{major['faculty_id']}` {major['tab']}", f"[{major['name']}]({rel}/)",
                           f"[link]({absolute_url(major['url'], major['url'])})", info["total"], info["codes"],
                           ", ".join(missing), "; ".join(labels)])
    write_text(INDEX_FILE, index_markdown(index_rows))
    print(f"Đã ghi {written} file mục cho {len(majors)} ngành và {INDEX_FILE.name}.")
    if stats:
        print(f"Chuyển md: {dict(stats)}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--survey", action="store_true", help="khảo sát khuôn 28 trang, không ghi file")
    args = parser.parse_args()
    majors = parse_listing(LIST_FILE.read_bytes())
    missing = [str(major["path"]) for major in majors if not major["path"].exists()]
    if missing:
        raise SystemExit(f"DỪNG: thiếu page.html, chạy fetch_hus_web.py trước: {missing}")
    if args.survey:
        survey(majors)
    else:
        generate(majors)


if __name__ == "__main__":
    main()
