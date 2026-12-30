"""Đọc bảng khung CTĐT từ file PDF có lớp chữ (xuất từ Word, không phải ảnh scan) của các ngành mà
trang tuyển sinh chỉ có link PDF. Module này chỉ lo hình học: dòng, cột, chữ trong ô, chữ ngoài bảng.
Cột nào là gì, dòng nào là nhóm… do parse_hus_web.py xử lý, như với bảng HTML.

Cách đọc (SPEC.md, mục "Khung lấy từ file PDF"):
- Mỗi trang có đúng một bảng; page.find_tables() chỉ dùng để lấy khung bao.
- Đường kẻ là hình chữ nhật mỏng hoặc đoạn thẳng trong page.get_drawings(). Hình chữ nhật to là
  nền xám của dòng khối, bỏ qua (find_tables coi cạnh nền xám là đường kẻ nên cắt vụn dòng khối).
- Dòng = dải giữa hai đường kẻ ngang chạy hết bề rộng bảng. Cột = đường kẻ dọc: 8 cột, như nhau
  trên mọi trang. Ô gộp chỉ được có ở dải tiêu đề.
- Chữ lấy theo thứ tự ký tự trong file (rawdict), không sắp theo tọa độ: dấu tổ hợp đi ngay sau
  chữ gốc nên chuẩn NFC ra đúng chữ. Sắp theo x (như find_tables().extract()) làm vỡ dấu ('va ̀')
  và chèn dấu cách vào mã ('PHY1 107'). Ký tự vào ô theo tâm của nó; dấu cách và dấu tổ hợp theo
  ký tự đứng trước. Trong một ô, đổi đường chân chữ là sang dòng mới. Chữ nghiêng (span flags & 2)
  được đánh dấu để tách tên tiếng Anh.

Cần PyMuPDF (pip install pymupdf); parse_hus_web.py chỉ nạp module này khi có file PDF.
"""
import unicodedata

import fitz

COLUMN_COUNT = 8
THIN = 2.0          # hình chữ nhật mỏng hơn THIN pt là đường kẻ
MIN_SEGMENT = 3.0   # đoạn ngắn hơn là ô vuông nhỏ ở chỗ hai đường kẻ giao nhau
SNAP = 1.0          # hai đường kẻ cách nhau dưới SNAP pt là một
GAP = 1.5           # khe hở cho phép giữa các đoạn của cùng một đường kẻ
BASELINE = 2.0      # hai ký tự lệch đường chân chữ quá BASELINE pt là hai dòng chữ
ITALIC_FLAG = 2


def fail(path, page, message):
    raise SystemExit(f"DỪNG: {path.name} trang {page.number + 1}: {message}")


def clean(text):
    return unicodedata.normalize("NFC", " ".join(text.split()))


# ---------------------------------------------------------------- đường kẻ

def merge_spans(spans):
    merged = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1] + GAP:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged


def cluster(segments):
    """[(vị trí, đầu, cuối)] -> [(vị trí, các khoảng đã ghép)]: các đoạn cách nhau dưới SNAP pt
    là cùng một đường kẻ."""
    groups = []
    for position, start, end in sorted(segments):
        if not groups or position - groups[-1]["positions"][-1] >= SNAP:
            groups.append({"positions": [], "spans": []})
        groups[-1]["positions"].append(position)
        groups[-1]["spans"].append((start, end))
    return [(sum(g["positions"]) / len(g["positions"]), merge_spans(g["spans"])) for g in groups]


def covers(spans, start, end):
    return any(a <= start + GAP and b >= end - GAP for a, b in spans)


def border_lines(page, box):
    """-> (đường ngang, đường dọc) trong khung bao box, mỗi đường là (vị trí, các khoảng)."""
    horizontal, vertical = [], []
    for path in page.get_drawings():
        for item in path["items"]:
            if item[0] == "re":
                rect = item[1]
                x0, y0, x1, y1 = rect.x0, rect.y0, rect.x1, rect.y1
            elif item[0] == "l":
                (x0, x1), (y0, y1) = sorted((item[1].x, item[2].x)), sorted((item[1].y, item[2].y))
            else:
                continue
            if y1 - y0 < THIN and x1 - x0 >= MIN_SEGMENT:
                horizontal.append(((y0 + y1) / 2, x0, x1))
            elif x1 - x0 < THIN and y1 - y0 >= MIN_SEGMENT:
                vertical.append(((x0 + x1) / 2, y0, y1))
    near = box + (-3, -3, 3, 3)
    horizontal = [s for s in horizontal if near.y0 <= s[0] <= near.y1 and s[1] >= near.x0 and s[2] <= near.x1]
    vertical = [s for s in vertical if near.x0 <= s[0] <= near.x1 and s[1] >= near.y0 and s[2] <= near.y1]
    return cluster(horizontal), cluster(vertical)


# ---------------------------------------------------------------- ký tự

def page_chars(path, page):
    """Ký tự của trang theo thứ tự trong file: dict(c, x, y = tâm, baseline, italic, line = id dòng
    rawdict)."""
    chars = []
    line_id = 0
    for block in page.get_text("rawdict")["blocks"]:
        for line in block.get("lines", []):
            line_id += 1
            for span in line["spans"]:
                italic = bool(span["flags"] & ITALIC_FLAG)
                for char in span["chars"]:
                    if char["c"] == "�":
                        fail(path, page, "ký tự không giải mã được (font thiếu bảng Unicode)")
                    x0, y0, x1, y1 = char["bbox"]
                    chars.append({"c": char["c"], "x": (x0 + x1) / 2, "y": (y0 + y1) / 2, "x0": x0,
                                  "baseline": char["origin"][1], "italic": italic, "line": line_id})
    return chars


def is_attached(char):
    """Dấu cách / dấu tổ hợp: theo ô của ký tự đứng trước, không xét tọa độ của chính nó."""
    return char["c"].isspace() or unicodedata.combining(char["c"]) != 0


def add_char(lines, char):
    """Thêm ký tự vào ô (lines: list dòng, mỗi dòng {baseline, runs}). Đổi đường chân chữ là sang
    dòng mới (dấu cách / dấu tổ hợp thì không); chữ quay lên dòng phía trên thì trả False để nơi
    gọi dừng."""
    if not lines or (not is_attached(char) and abs(char["baseline"] - lines[-1]["baseline"]) > BASELINE):
        if lines and char["baseline"] < lines[-1]["baseline"]:
            return False
        lines.append({"baseline": char["baseline"], "runs": []})
    runs = lines[-1]["runs"]
    if runs and runs[-1][1] == char["italic"]:
        runs[-1][0] += char["c"]
    else:
        runs.append([char["c"], char["italic"]])
    return True


def finish_cell(lines):
    """-> các dòng chữ của ô, mỗi dòng là list (chữ, nghiêng), cùng dạng cell_runs của bảng HTML;
    bỏ dòng chỉ có khoảng trắng."""
    out = []
    for line in lines:
        runs = [(unicodedata.normalize("NFC", text), italic) for text, italic in line["runs"]]
        if clean("".join(text for text, _ in runs)):
            out.append(runs)
    return out


def cell_text(lines):
    return clean(" ".join("".join(text for text, _ in line) for line in lines))


# ---------------------------------------------------------------- bảng

def locate(values, position):
    """Chỉ số khoảng [values[i], values[i+1]) chứa position, hoặc None."""
    for index in range(len(values) - 1):
        if values[index] <= position < values[index + 1]:
            return index
    return None


def band_cells(band, xs, horizontal, vertical, chars):
    """Một dải dòng -> các ô (gộp theo đường kẻ còn thiếu trong dải): dict(cols, rows, lines).
    Dải dữ liệu không có ô gộp; dải tiêu đề có (vd 'Số giờ học tập' phủ 3 cột LT/TH/Tự học)."""
    top, bottom = band
    ys = [top] + [y for y, spans in horizontal if top + SNAP < y < bottom - SNAP] + [bottom]
    columns, rows = len(xs) - 1, len(ys) - 1
    parent = {(c, r): (c, r) for c in range(columns) for r in range(rows)}

    def find(key):
        while parent[key] != key:
            key = parent[key]
        return key

    def boundary(position, lines_):
        return next((spans for p, spans in lines_ if abs(p - position) < SNAP), [])

    for c in range(columns):
        for r in range(rows):
            if c + 1 < columns and not covers(boundary(xs[c + 1], vertical), ys[r], ys[r + 1]):
                parent[find((c + 1, r))] = find((c, r))
            if r + 1 < rows and not covers(boundary(ys[r + 1], horizontal), xs[c], xs[c + 1]):
                parent[find((c, r + 1))] = find((c, r))
    cells = {}
    for c in range(columns):
        for r in range(rows):
            cell = cells.setdefault(find((c, r)), {"cols": set(), "rows": set(), "lines": []})
            cell["cols"].add(c)
            cell["rows"].add(r)
    previous = None
    for char in chars:
        if is_attached(char) and previous is not None and previous[0] == char["line"]:
            target = previous[1]
        elif char["c"].isspace():
            continue
        else:
            target = cells[find((locate(xs, char["x"]), locate(ys, char["y"])))]
        if not add_char(target["lines"], char):
            return None, char
        previous = (char["line"], target)
    ordered = sorted(cells.values(), key=lambda cell: (min(cell["rows"]), min(cell["cols"])))
    for cell in ordered:
        cell["lines"] = finish_cell(cell["lines"])
    return ordered, None


def read_page(path, page):
    """-> dict(xs, bands: [(trên, dưới)], cells: các ô từng dải, outside: ký tự ngoài bảng)."""
    tables = page.find_tables().tables
    if len(tables) != 1:
        fail(path, page, f"có {len(tables)} bảng, cần đúng 1")
    box = fitz.Rect(tables[0].bbox)
    horizontal, vertical = border_lines(page, box)
    xs = [x for x, spans in vertical if sum(b - a for a, b in spans) >= box.height / 2]
    if len(xs) != COLUMN_COUNT + 1:
        fail(path, page, f"{len(xs) - 1} cột theo đường kẻ dọc, cần {COLUMN_COUNT}")
    ys = [y for y, spans in horizontal if covers(spans, xs[0], xs[-1])]
    if len(ys) < 2:
        fail(path, page, "không thấy đường kẻ ngang chạy hết bề rộng bảng")
    inside, outside = [[] for _ in ys[1:]], []
    for char in page_chars(path, page):
        band = locate(ys, char["y"]) if xs[0] <= char["x"] < xs[-1] else None
        (outside if band is None else inside[band]).append(char)
    bands = []
    for index, (top, bottom) in enumerate(zip(ys, ys[1:])):
        cells, stray = band_cells((top, bottom), xs, horizontal, vertical, inside[index])
        if cells is None:
            fail(path, page, f"chữ trong ô không đi từ trên xuống ở {stray['c']!r} (y={stray['y']:.1f})")
        bands.append({"top": top, "bottom": bottom, "cells": cells})
    return {"xs": xs, "top": ys[0], "bottom": ys[-1], "bands": bands, "outside": outside}


def outside_lines(chars):
    """Ký tự ngoài bảng -> các dòng (baseline, x0, chữ) theo dòng rawdict, bỏ dòng trắng."""
    lines = {}
    for char in chars:
        line = lines.setdefault(char["line"], {"baseline": char["baseline"], "x0": None, "text": ""})
        line["text"] += char["c"]
        if line["x0"] is None and not char["c"].isspace():
            line["x0"] = char["x0"]
    out = [(line["baseline"], line["x0"], clean(line["text"])) for line in lines.values()]
    return sorted(line for line in out if line[2])


def is_header_band(cells, header_words):
    texts = [cell_text(cell["lines"]).lower() for cell in cells]
    texts = [text for text in texts if text]
    return bool(texts) and all(any(word in text for word in header_words) for text in texts)


def header_labels(cells, columns):
    """Nhãn từng cột: chữ các ô tiêu đề phủ cột đó, từ trên xuống, nối ' / ' (như bảng HTML)."""
    labels = []
    for column in range(columns):
        parts = []
        for cell in cells:
            text = cell_text(cell["lines"])
            if column in cell["cols"] and text and (not parts or parts[-1] != text):
                parts.append(text)
        labels.append(" / ".join(parts))
    return labels


def read_khung_pdf(path, header_words):
    """File PDF khung -> dict:
    header        nhãn 8 cột (lấy ở trang 1; các trang sau phải giống);
    rows          các dòng dữ liệu, theo thứ tự: dict(page, cells), cells là 8 ô, mỗi ô là list
                  dòng chữ, mỗi dòng là list (chữ, nghiêng);
    before_lines  chữ trên bảng ở trang 1, (baseline, x0, chữ), đã bỏ số trang;
    after_lines   chữ dưới bảng ở trang cuối, cùng dạng;
    empty_rows    số dải không có chữ đã bỏ.
    header_words: từ nhận dải tiêu đề (lặp lại ở đầu mỗi trang)."""
    document = fitz.open(path)
    result = {"header": None, "rows": [], "before_lines": [], "after_lines": [], "empty_rows": 0}
    columns = None
    for page in document:
        layout = read_page(path, page)
        xs = layout["xs"]
        if columns is None:
            columns = xs
        elif any(abs(a - b) > SNAP for a, b in zip(columns, xs)):
            fail(path, page, f"đường kẻ dọc khác trang 1: {[round(x, 1) for x in xs]}")
        bands = layout["bands"]
        if not bands or not is_header_band(bands[0]["cells"], header_words):
            fail(path, page, "dải đầu bảng không phải hàng tiêu đề")
        labels = header_labels(bands[0]["cells"], COLUMN_COUNT)
        if result["header"] is None:
            result["header"] = labels
        elif labels != result["header"]:
            fail(path, page, f"hàng tiêu đề khác trang 1: {labels}")
        for band in bands[1:]:
            if header_labels(band["cells"], COLUMN_COUNT) == labels:
                fail(path, page, "hàng tiêu đề lặp lại giữa bảng")
            merged = [cell for cell in band["cells"] if len(cell["cols"]) > 1 or len(cell["rows"]) > 1]
            if merged:
                fail(path, page, f"dòng dữ liệu có ô gộp (y={band['top']:.1f}): {cell_text(merged[0]['lines'])!r}")
            cells = [cell["lines"] for cell in band["cells"]]
            if len(cells) != COLUMN_COUNT:
                fail(path, page, f"dòng dữ liệu có {len(cells)} ô (y={band['top']:.1f})")
            if not any(cells):
                result["empty_rows"] += 1
                continue
            result["rows"].append({"page": page.number + 1, "cells": cells})
        lines = outside_lines(layout["outside"])
        # Số trang: dòng chỉ có chữ số, trên cùng (đầu trang) hoặc dưới cùng (chân trang) của trang.
        if lines and lines[0][0] < layout["top"] and lines[0][2].isdigit():
            lines = lines[1:]
        if lines and lines[-1][0] > layout["bottom"] and lines[-1][2].isdigit():
            lines = lines[:-1]
        above = [line for line in lines if line[0] < layout["top"]]
        below = [line for line in lines if line[0] > layout["bottom"]]
        stray = [line for line in lines if line not in above and line not in below]
        if page.number > 0:
            stray += above
        if page.number < document.page_count - 1:
            stray += below
        if stray:
            fail(path, page, f"chữ ngoài bảng ở chỗ lạ: {[text for _, _, text in stray][:3]}")
        if page.number == 0:
            result["before_lines"] = above
        if page.number == document.page_count - 1:
            result["after_lines"] = below
    return result
