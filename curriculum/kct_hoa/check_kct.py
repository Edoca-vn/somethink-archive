# -*- coding: utf-8 -*-
"""Kiểm bảng khung CTĐT đã chép theo curriculum/kct_hoa/SPEC.md. Chỉ dùng stdlib, chạy được trên Python 3.9.

python curriculum/kct_hoa/check_kct.py check <file.md>
python curriculum/kct_hoa/check_kct.py diff <A.md> <B.md>

check: C1 mã môn · C2 giờ = 15 x TC (WARN) · C3 STT liên tục · C4 tổng nhóm theo cây · C5 tổng khối = Tổng cộng
       · C6 tiên quyết (WARN) · C7 mã trùng · C8 ô [?] · C9 Trang. Thoát mã 1 nếu có ERROR.
diff:  căn dòng hai bản chép theo khoá STT|Mã, in từng ô lệch + tỷ lệ lệch theo cột.
"""
import difflib
import re
import sys
import unicodedata
from collections import Counter

COLUMNS = ["STT", "Mã học phần", "Học phần", "Tên tiếng Anh", "Số TC", "LT", "TH", "Tự học",
           "Tiên quyết", "Trang", "Ghi chú"]
FIELDS = ["stt", "code", "name_vi", "name_en", "credits", "lt", "th", "self_study",
          "prereq", "page", "note"]
CODE_RE = re.compile(r"^[A-Z]{2,4}\d{3,4}[A-Z]?$")
ROMAN_RE = re.compile(r"^[IVX]+$")
SUBSECTION_RE = re.compile(r"^[IVX]+\.\d+$")
NUMBER_RE = re.compile(r"^\d+$")
FRACTION_RE = re.compile(r"^(\d+)/(\d+)$")
PAGE_RE = re.compile(r"^(\d+)(?:[–-](\d+))?$")
SOURCE_PAGES_RE = re.compile(r"trang PDF (\d+)\s*[–-]\s*(\d+)")
DECLARED_TOTAL_RE = re.compile(r"\*\*Tổng số tín chỉ:\*\*\s*(\d+)")
UNSURE = "[?]"
TOTAL_NAME = "Tổng cộng"
# Dòng tổng in "Tổng cộng" ở đa số ngành, "Tổng số" ở ngành Tài năng.
TOTAL_NAMES = {TOTAL_NAME, "Tổng số"}
HOURS_PER_CREDIT = 15
# GDTC / GDQP: bản in không ghi mã, không tính vào tổng tín chỉ của chương trình.
EXCLUDED_CODES = {"PES1000", "CME1000"}


# ---------------------------------------------------------------- parsing

def nfc(text):
    return unicodedata.normalize("NFC", text)


def split_row(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def is_separator_cells(cells):
    return bool(cells) and all(re.fullmatch(r"[-:]*", c) is not None for c in cells)


def strip_unsure(value):
    return value.replace(UNSURE, "").strip()


def parse_int(value):
    value = strip_unsure(value)
    return int(value) if NUMBER_RE.match(value) else None


def parse_credits(value):
    """'3' -> 3, '5/15' -> (5, 15), '' -> None, khác -> chuỗi gốc (để báo lỗi)."""
    value = strip_unsure(value)
    if not value:
        return None
    if NUMBER_RE.match(value):
        return int(value)
    match = FRACTION_RE.match(value)
    if match:
        return (int(match.group(1)), int(match.group(2)))
    return value


def split_prereqs(value):
    return [p.strip() for p in value.split(",") if p.strip()]


def classify(row):
    stt = strip_unsure(row["stt"])
    if strip_unsure(row["name_vi"]) in TOTAL_NAMES:
        return "total"
    if ROMAN_RE.match(stt):
        return "section"
    if SUBSECTION_RE.match(stt):
        return "subsection"
    if strip_unsure(row["code"]):
        return "course"
    return "group"


def parse_document(path):
    """Trả dict: rows (list dict theo FIELDS + line + kind), pages (first, last) | None,
    declared_total, sections (tên mục ## -> danh sách dòng nội dung)."""
    with open(path, encoding="utf-8") as handle:
        lines = [nfc(line.rstrip("\n")) for line in handle]
    doc = {"rows": [], "pages": None, "declared_total": None, "sections": {}, "errors": []}
    header_seen = False
    in_table = False
    current_section = None
    for number, line in enumerate(lines, 1):
        if not doc["pages"]:
            match = SOURCE_PAGES_RE.search(line)
            if match:
                doc["pages"] = (int(match.group(1)), int(match.group(2)))
        match = DECLARED_TOTAL_RE.search(line)
        if match and doc["declared_total"] is None:
            doc["declared_total"] = int(match.group(1))
        if line.startswith("## "):
            current_section = line[3:].strip()
            doc["sections"][current_section] = []
            in_table = False
            continue
        if current_section is not None:
            if line.strip():
                doc["sections"][current_section].append(line.strip())
            continue
        if not line.strip().startswith("|"):
            in_table = False
            continue
        cells = split_row(line)
        if not header_seen:
            if cells == COLUMNS:
                header_seen = True
                in_table = True
            continue
        if not in_table or is_separator_cells(cells):
            continue
        if len(cells) != len(FIELDS):
            doc["errors"].append("line %d: %d cells, expected %d" % (number, len(cells), len(FIELDS)))
            cells = (cells + [""] * len(FIELDS))[:len(FIELDS)]
        row = dict(zip(FIELDS, cells))
        row["line"] = number
        row["kind"] = classify(row)
        doc["rows"].append(row)
    if not header_seen:
        doc["errors"].append("table header not found (expected columns: %s)" % " | ".join(COLUMNS))
    return doc


def row_label(row):
    page = row["page"] or "?"
    stt = row["stt"] or "-"
    code = row["code"] or ""
    return ("p%s · STT %s %s" % (page, stt, code)).rstrip()


# ---------------------------------------------------------------- check

class Report:
    def __init__(self):
        self.counts = Counter()

    def emit(self, level, check, message):
        self.counts[level] += 1
        print("  %-5s %s %s" % (level, check, message))


def check_codes(doc, report):
    for row in doc["rows"]:
        if row["kind"] == "course" and not CODE_RE.match(strip_unsure(row["code"])):
            report.emit("ERROR", "C1", "%s: bad code %r" % (row_label(row), row["code"]))


def check_hours(doc, report):
    no_hours = []
    for row in doc["rows"]:
        if row["kind"] != "course":
            continue
        credits = parse_credits(row["credits"])
        hours = [parse_int(row[f]) for f in ("lt", "th", "self_study")]
        present = [h for h in hours if h is not None]
        if not isinstance(credits, int):
            report.emit("ERROR", "C2", "%s: course credits %r is not an integer" % (row_label(row), row["credits"]))
            continue
        if not present:
            no_hours.append(row_label(row))
            continue
        if len(present) != 3:
            report.emit("WARN", "C2", "%s: only %d of 3 hour cells filled" % (row_label(row), len(present)))
            continue
        if sum(hours) != HOURS_PER_CREDIT * credits:
            report.emit("WARN", "C2", "%s: %s+%s+%s = %d != %d x %d" % (
                row_label(row), hours[0], hours[1], hours[2], sum(hours), HOURS_PER_CREDIT, credits))
    if no_hours:
        print("  INFO  C2 courses without hours (not checked): %s" % "; ".join(no_hours))


def check_numbering(doc, report):
    numbers = []
    for row in doc["rows"]:
        stt = strip_unsure(row["stt"])
        if NUMBER_RE.match(stt):
            numbers.append((int(stt), row))
    expected = 1
    for value, row in numbers:
        if value != expected:
            report.emit("ERROR", "C3", "%s: STT %d, expected %d" % (row_label(row), value, expected))
        expected = value + 1
    if numbers:
        print("  INFO  C3 numbered rows: %d (last STT %d)" % (len(numbers), numbers[-1][0]))


def build_tree(rows):
    """Cây: root -> section -> subsection -> (course | group -> course).
    Nhóm chọn có STT (vd Ngoại ngữ B1) đóng ở dòng có STT số kế tiếp;
    nhóm chọn không STT đóng ở dòng khối / nhóm con / Tổng cộng kế tiếp."""
    root = {"kind": "root", "row": None, "children": []}
    section = subsection = group = None
    total_row = None
    for row in rows:
        kind = row["kind"]
        node = {"kind": kind, "row": row, "children": []}
        if kind == "total":
            total_row = row
            section = subsection = group = None
            continue
        if kind == "section":
            section, subsection, group = node, None, None
            root["children"].append(node)
            continue
        parent = subsection or section or root
        if kind == "subsection":
            subsection, group = node, None
            (section or root)["children"].append(node)
            continue
        if kind == "group":
            group = node
            parent["children"].append(node)
            continue
        # course
        if group is not None and strip_unsure(group["row"]["stt"]) and strip_unsure(row["stt"]):
            group = None
        (group or parent)["children"].append(node)
    return root, total_row


def count_alternative_branches(contributions, declared):
    """Nhóm con kiểu "Khóa luận / các học phần thay thế": các dòng con, theo thứ tự in, chia được
    thành các đoạn liền nhau mà mỗi đoạn cộng đúng số khai báo. Trả số đoạn, 0 nếu không chia được.
    Vd Hóa học V.3 = [7, 7] (khóa luận, nhóm thay thế); CNKT Hóa học V.3 = [7 | 3, 2, 2] (không có dòng nhóm)."""
    if declared <= 0:
        return 0
    branches, running = 0, 0
    for value in contributions:
        running += value
        if running == declared:
            branches, running = branches + 1, 0
        elif running > declared:
            return 0
    return branches if running == 0 else 0


def evaluate(node, report, depth, lines):
    """Trả số tín chỉ node đóng góp cho node cha; ghi dòng cây vào lines."""
    row = node["row"]
    declared = parse_credits(row["credits"])
    indent = "    " * depth
    if node["kind"] == "course":
        code = strip_unsure(row["code"])
        if code in EXCLUDED_CODES:
            lines.append("%s- %s %s (excluded)" % (indent, code, row["credits"]))
            return 0
        lines.append("%s- %s %s" % (indent, code, row["credits"]))
        return declared if isinstance(declared, int) else 0

    child_lines = []
    contributions = [evaluate(child, report, depth + 1, child_lines) for child in node["children"]]
    total = sum(contributions)
    title = "%s %s" % (row["stt"] or "(no STT)", row["name_vi"])
    status = "ok"
    contribution = total

    if not node["children"]:
        status = "ERROR: no member rows"
        report.emit("ERROR", "C4", "%s: group has no member rows" % row_label(row))
        contribution = declared[0] if isinstance(declared, tuple) else (declared or 0)
    elif isinstance(declared, tuple):
        chosen, offered = declared
        contribution = chosen
        if total != offered:
            status = "ERROR: options sum %d != %d" % (total, offered)
            report.emit("ERROR", "C4", "%s: options sum %d, declared %d/%d" % (row_label(row), total, chosen, offered))
        elif chosen > offered:
            status = "ERROR: chosen > offered"
            report.emit("ERROR", "C4", "%s: %d/%d chosen exceeds offered" % (row_label(row), chosen, offered))
        else:
            status = "ok (choose %d of %d)" % (chosen, offered)
    elif isinstance(declared, int):
        contribution = declared
        if node["kind"] == "group":
            if total < declared:
                status = "ERROR: options sum %d < %d" % (total, declared)
                report.emit("ERROR", "C4", "%s: options sum %d < declared %d" % (row_label(row), total, declared))
            else:
                status = "ok (choose %d from options summing %d)" % (declared, total)
        elif total == declared:
            status = "ok"
        elif count_alternative_branches(contributions, declared) > 1:
            branches = count_alternative_branches(contributions, declared)
            status = "ok (alternatives: %d consecutive branches, each = %d)" % (branches, declared)
            report.emit("WARN", "C4", "%s: treated as %d alternatives, each branch = %d (sum would be %d)" % (
                row_label(row), branches, declared, total))
        else:
            status = "ERROR: computed %d != declared %d" % (total, declared)
            report.emit("ERROR", "C4", "%s: computed %d, declared %d" % (row_label(row), total, declared))
    elif declared is None:
        if node["kind"] == "group":
            values = set(contributions)
            if len(values) == 1:
                contribution = values.pop()
                status = "ok (pick one, each = %d)" % contribution
            else:
                contribution = max(contributions)
                status = "WARN: blank group credits, unequal options %s" % sorted(values)
                report.emit("WARN", "C4", "%s: blank credits and unequal options %s" % (row_label(row), sorted(values)))
        else:
            status = "WARN: no declared credits (computed %d)" % total
            report.emit("WARN", "C4", "%s: no declared credits" % row_label(row))
    else:
        status = "ERROR: unreadable credits %r" % row["credits"]
        report.emit("ERROR", "C4", "%s: unreadable credits %r" % (row_label(row), row["credits"]))

    lines.append("%s%s [declared %s | computed %d | contributes %d] %s" % (
        indent, title, row["credits"] or "-", total, contribution, status))
    lines.extend(child_lines)
    return contribution


def check_groups(doc, report):
    root, total_row = build_tree(doc["rows"])
    tree_lines = []
    section_sum = 0
    for section in root["children"]:
        contribution = evaluate(section, report, 0, tree_lines)
        if section["kind"] == "section":
            section_sum += contribution
        else:
            report.emit("ERROR", "C4", "%s: row outside any section" % row_label(section["row"]))
    print("  TREE")
    for line in tree_lines:
        print("        " + line)
    # C5
    if total_row is None:
        report.emit("ERROR", "C5", "no '%s' row" % TOTAL_NAME)
        return
    total = parse_credits(total_row["credits"])
    if total != section_sum:
        report.emit("ERROR", "C5", "sections sum %d != %s %r" % (section_sum, TOTAL_NAME, total_row["credits"]))
    else:
        print("  INFO  C5 sections sum %d = %s" % (section_sum, TOTAL_NAME))
    if doc["declared_total"] is not None and doc["declared_total"] != total:
        report.emit("ERROR", "C5", "header total %d != %s %r" % (doc["declared_total"], TOTAL_NAME, total_row["credits"]))


def check_prereqs(doc, report):
    codes = {strip_unsure(r["code"]) for r in doc["rows"] if r["kind"] == "course"}
    outside = Counter()
    for row in doc["rows"]:
        for prereq in split_prereqs(row["prereq"]):
            code = strip_unsure(prereq)
            if not CODE_RE.match(code):
                report.emit("ERROR", "C6", "%s: bad prerequisite %r" % (row_label(row), prereq))
            elif code == strip_unsure(row["code"]):
                report.emit("ERROR", "C6", "%s: course is its own prerequisite" % row_label(row))
            elif code not in codes:
                outside[code] += 1
                report.emit("WARN", "C6", "%s: prerequisite %s is not in this program" % (row_label(row), code))
        if row["prereq"] and row["kind"] != "course":
            report.emit("WARN", "C6", "%s: non-course row has prerequisites" % row_label(row))


def check_duplicates(doc, report):
    seen = {}
    for row in doc["rows"]:
        if row["kind"] != "course":
            continue
        code = strip_unsure(row["code"])
        if code in seen:
            report.emit("ERROR", "C7", "%s: duplicate code, first at %s" % (row_label(row), row_label(seen[code])))
        else:
            seen[code] = row


def check_unsure(doc, report):
    for row in doc["rows"]:
        for field, column in zip(FIELDS, COLUMNS):
            if UNSURE in row[field]:
                report.emit("ERROR", "C8", "%s: %s = %r" % (row_label(row), column, row[field]))


def check_pages(doc, report):
    if not doc["pages"]:
        report.emit("ERROR", "C9", "source page range not found in header (expected 'trang PDF a–b')")
        return
    first, last = doc["pages"]
    previous = first
    for row in doc["rows"]:
        match = PAGE_RE.match(strip_unsure(row["page"]))
        if not match:
            report.emit("ERROR", "C9", "%s: bad page %r" % (row_label(row), row["page"]))
            continue
        start = int(match.group(1))
        end = int(match.group(2) or start)
        if not (first <= start <= end <= last):
            report.emit("ERROR", "C9", "%s: page %s outside %d–%d" % (row_label(row), row["page"], first, last))
        if start < previous:
            report.emit("ERROR", "C9", "%s: page goes backwards (%d after %d)" % (row_label(row), start, previous))
        if end > start + 1:
            report.emit("ERROR", "C9", "%s: row spans more than 2 pages" % row_label(row))
        previous = end
        if end != start and not row["code"]:
            report.emit("WARN", "C9", "%s: split row without code" % row_label(row))


def run_check(path):
    doc = parse_document(path)
    report = Report()
    print("== check %s" % path)
    for error in doc["errors"]:
        report.emit("ERROR", "C0", error)
    kinds = Counter(r["kind"] for r in doc["rows"])
    print("  INFO  rows: %d (%s)" % (len(doc["rows"]), ", ".join("%s %d" % kv for kv in sorted(kinds.items()))))
    check_codes(doc, report)
    check_hours(doc, report)
    check_numbering(doc, report)
    check_groups(doc, report)
    check_prereqs(doc, report)
    check_duplicates(doc, report)
    check_unsure(doc, report)
    check_pages(doc, report)
    print("== %d ERROR, %d WARN" % (report.counts["ERROR"], report.counts["WARN"]))
    return 1 if report.counts["ERROR"] else 0


# ---------------------------------------------------------------- diff

def normalize_for_compare(value):
    value = nfc(value)
    for src, dst in (("’", "'"), ("‘", "'"), ("“", '"'), ("”", '"'), ("–", "-"), ("—", "-")):
        value = value.replace(src, dst)
    value = re.sub(r"\s+", " ", value).strip()
    value = re.sub(r"\s*-\s*", "-", value)
    value = re.sub(r"\s*,\s*", ", ", value)
    return value


def row_key(row):
    return "%s|%s" % (strip_unsure(row["stt"]), strip_unsure(row["code"]))


def run_diff(path_a, path_b):
    doc_a, doc_b = parse_document(path_a), parse_document(path_b)
    rows_a, rows_b = doc_a["rows"], doc_b["rows"]
    print("== diff A=%s (%d rows)  B=%s (%d rows)" % (path_a, len(rows_a), path_b, len(rows_b)))
    for label, doc in (("A", doc_a), ("B", doc_b)):
        for error in doc["errors"]:
            print("  PARSE %s %s" % (label, error))
    matcher = difflib.SequenceMatcher(None, [row_key(r) for r in rows_a], [row_key(r) for r in rows_b],
                                      autojunk=False)
    pairs = []
    one_sided = []
    for tag, a0, a1, b0, b1 in matcher.get_opcodes():
        if tag == "equal" or (tag == "replace" and a1 - a0 == b1 - b0):
            pairs.extend(zip(rows_a[a0:a1], rows_b[b0:b1]))
        else:
            one_sided.extend(("A", r) for r in rows_a[a0:a1])
            one_sided.extend(("B", r) for r in rows_b[b0:b1])
    field_diffs = Counter()
    total_diffs = 0
    for row_a, row_b in pairs:
        for field, column in zip(FIELDS, COLUMNS):
            if normalize_for_compare(row_a[field]) != normalize_for_compare(row_b[field]):
                field_diffs[field] += 1
                total_diffs += 1
                print("  DIFF  %s · %s: A=«%s» B=«%s»" % (row_label(row_a), column, row_a[field], row_b[field]))
    for side, row in one_sided:
        print("  ONLY-%s %s (line %d): %s" % (side, row_label(row), row["line"],
                                              " | ".join(row[f] for f in FIELDS)))
    notes_a = doc_a["sections"].get("Ghi chú của tài liệu", [])
    notes_b = doc_b["sections"].get("Ghi chú của tài liệu", [])
    if [normalize_for_compare(x) for x in notes_a] != [normalize_for_compare(x) for x in notes_b]:
        print("  DIFF  section 'Ghi chú của tài liệu':")
        for line in difflib.unified_diff(notes_a, notes_b, "A", "B", lineterm="", n=0):
            print("        " + line)
    else:
        print("  SAME  section 'Ghi chú của tài liệu' (%d lines)" % len(notes_a))
    print("== paired rows %d, one-sided %d, differing cells %d / %d" % (
        len(pairs), len(one_sided), total_diffs, len(pairs) * len(FIELDS)))
    for field, column in zip(FIELDS, COLUMNS):
        rate = 100.0 * field_diffs[field] / len(pairs) if pairs else 0.0
        print("  %-14s %3d  (%.1f%%)" % (column, field_diffs[field], rate))
    return 0


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    if len(args) == 2 and args[0] == "check":
        sys.exit(run_check(args[1]))
    if len(args) == 3 and args[0] == "diff":
        sys.exit(run_diff(args[1], args[2]))
    raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
