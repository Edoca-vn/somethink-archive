# -*- coding: utf-8 -*-
"""Kiểm bảng khung CTĐT bản web (và 2 ngành lấy khung từ file PDF) theo curriculum/hus_web/SPEC.md. Chép
từ curriculum/kct_hoa/check_kct.py (bản PDF scan) rồi sửa cho bản web. Chỉ dùng stdlib, chạy được trên
Python 3.9.

python curriculum/hus_web/check_kct.py check <file.md>
python curriculum/hus_web/check_kct.py check-all [thư mục hus_web]
python curriculum/hus_web/check_kct.py diff <A.md> <B.md>

check: C1 mã môn · C2 giờ = 50 x TC, riêng Sinh dược học (bản PDF) 15 x TC (WARN) · C3 STT liên tục
       · C4 tổng nhóm theo cây · C5 tổng khối = Tổng cộng · C6 tiên quyết (WARN) · C7 mã trùng · C8 ô [?]
       · C10 Tổng cộng = tổng ở phần tóm tắt. Thoát mã 1 nếu có ERROR.
check-all: check mọi <khoa>/<ngành>/03_khung_chuong_trinh.md, bỏ qua ngành mà file PDF khung chưa tải về;
       chỉ in dòng ERROR/WARN.
diff:  căn dòng hai bản chép theo khoá STT|Mã, in từng ô lệch + tỷ lệ lệch theo cột.
"""
import contextlib
import difflib
import io
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

COLUMNS = ["STT", "Mã học phần", "Học phần", "Tên tiếng Anh", "Số TC", "LT", "TH", "Tự học",
           "Tiên quyết", "Ghi chú"]
FIELDS = ["stt", "code", "name_vi", "name_en", "credits", "lt", "th", "self_study",
          "prereq", "note"]
CODE_RE = re.compile(r"^[A-Z]{2,4}\d{3,4}[A-Z]?$")
ROMAN_RE = re.compile(r"^[IVX]+$")
# Nhóm con nhiều cấp: V.2, V.3.1.
SUBSECTION_RE = re.compile(r"^[IVX]+(\.\d+)+$")
NUMBER_RE = re.compile(r"^\d+$")
FRACTION_RE = re.compile(r"^(\d+)/(\d+)$")
DECLARED_TOTAL_RE = re.compile(r"\*\*Tổng số tín chỉ:\*\*\s*(\d+)")
SUMMARY_SECTION = "Tóm tắt yêu cầu chương trình đào tạo"
SUMMARY_TOTAL_RE = re.compile(r"Tổng số tín chỉ của (?:CTĐT|chương trình đào tạo)\D*?(\d+)\s*tín chỉ")
# Dòng nhóm trỏ sang nhóm khác ('… tại mục V.2', '… từ nhóm V.2'), xét trên tên + Ghi chú.
EXTERNAL_RE = re.compile(r"(?:mục|nhóm)\s+[IVX]+\.\d")
KHUNG_FILE = "03_khung_chuong_trinh.md"
PDF_ONLY_MARKER = "Trang gốc chỉ có file PDF"
UNSURE = "[?]"
TOTAL_NAME = "Tổng cộng"
# Dòng tổng in "Tổng cộng" ở đa số ngành, "Tổng số" ở ngành Tài năng.
TOTAL_NAMES = {TOTAL_NAME, "Tổng số"}
# Bản web: 1 tín chỉ = 50 giờ học tập (LT + TH + Tự học). Ngành lấy khung từ PDF tính khác: thư mục ngành
# -> số giờ/TC.
HOURS_PER_CREDIT = 50
HOURS_PER_CREDIT_BY_MAJOR = {"sinh-duoc-hoc": 15}
# GDTC / GDQP / Kỹ năng bổ trợ: không tính vào tổng tín chỉ của chương trình.
EXCLUDED_CODES = {"PES1000", "CME1000", "HUS1012"}
# Mã in sai trên web, chép nguyên văn (SOURCE_ERRATA trong parse_hus_web.py): chỉ WARN, không ERROR.
KNOWN_SOURCE_ERRORS = {
    "G304E": "CNKT môi trường, nhiều khả năng là EVS3402E",
    "MAT3507MAT2323": "Khoa học dữ liệu, hai mã dính liền MAT3507, MAT2323",
    "GE02059": "Địa chất học, số 0 thay chữ O trong GEO2059",
    "PHI1106": "3 trang Địa lí, nhiều khả năng là PHI1006",
    "CHE1079E": "CNKT hóa học, mã bản CLC; khung này có CHE1079",
    "CHE3045E": "CNKT hóa học, mã bản CLC; khung này có CHE3045",
}
# Số giờ LT/TH/Tự học in sai trên web (SOURCE_ERRATA loại 'hours' trong parse_hus_web.py): C2 ghi kèm
# lý do. (thư mục ngành, mã) -> lý do.
KNOWN_HOUR_ERRORS = {
    **{(folder, "FLF1207"): "web TH 25, 15 other majors print 25/50/175"
       for folder in ("dia-ly-tu-nhien", "khoa-hoc-thong-tin-dia-khong-gian", "quan-li-dat-dai",
                      "quan-ly-phat-trien-do-thi-va-bat-dong-san")},
    ("quan-ly-phat-trien-do-thi-va-bat-dong-san", "CME1000"): "hours shifted up a row, others print 60/80/260",
    ("quan-ly-phat-trien-do-thi-va-bat-dong-san", "PES1000"): "hours shifted up a row, others print 5/110/85",
    ("cong-nghe-ki-thuat-hoa-hoc", "CHE4051"): "hours of the old 10-credit version",
    ("hoa-duoc", "CHE4051"): "hours of the old 10-credit version",
    ("tai-nguyen-va-moi-truong-nuoc", "HMO1905"): "likely LT 75, as HMO1903",
    ("khoa-hoc-may-tinh-va-thong-tin", "MAT4080"): "likely LT 75, as MAT4070 and MAT4083",
    ("toan-tin", "MAT4082"): "likely 75/60/215, as MAT4070 and MAT4083",
}
# Số TC dòng nhóm/khối mâu thuẫn với các dòng con ngay trên web hoặc bản PDF (SOURCE_INCONSISTENCIES trong
# parse_hus_web.py): C4 chỉ WARN. (thư mục ngành, STT, tên nhóm) -> lý do.
KNOWN_SOURCE_INCONSISTENCIES = {
    ("khoa-hoc-du-lieu", "8", "Ngoại ngữ B1"): "web 5/15, 7 languages listed",
    ("khoa-hoc-du-lieu", "II", "Khối kiến thức theo lĩnh vực"): "web 5, options sum 13",
    ("dia-ly-tu-nhien", "II", "Khối kiến thức theo lĩnh vực"): "web 5, options sum 13",
    ("cong-nghe-ki-thuat-hoa-hoc", "", "Các học phần thay thế khóa luận tốt nghiệp"): "web 7/15, options sum 30",
    ("hoa-duoc", "", "Các học phần thay thế khóa luận tốt nghiệp"): "web 7/15, options sum 10",
    ("cong-nghe-sinh-hoc", "IV.1", "Các học phần bắt buộc"): "web 32, courses sum 33",
    ("cong-nghe-ban-dan", "V.2", "Các học phần tự chọn"): "PDF 18/39, 14 courses sum 42, summary 18/42",
}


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
    """'MAT2301/MAT2321, (MAT1202, MAT3507)/MAT3304' -> các mã: tách theo ',' (và) lẫn '/' (hoặc),
    bỏ ngoặc nhóm."""
    return [p.strip(" ()") for p in re.split(r"[,/]", value) if p.strip(" ()")]


def classify(row):
    stt = strip_unsure(row["stt"])
    # Bản PDF Sinh dược học in "Tổng cộng:".
    if strip_unsure(row["name_vi"]).rstrip(":").strip() in TOTAL_NAMES:
        return "total"
    if ROMAN_RE.match(stt):
        return "section"
    if SUBSECTION_RE.match(stt):
        return "subsection"
    if strip_unsure(row["code"]):
        return "course"
    return "group"


def parse_document(path):
    """Trả dict: rows (list dict theo FIELDS + line + kind), declared_total,
    sections (tên mục ## -> danh sách dòng nội dung)."""
    with open(path, encoding="utf-8") as handle:
        lines = [nfc(line.rstrip("\n")) for line in handle]
    doc = {"rows": [], "declared_total": None, "sections": {}, "errors": []}
    header_seen = False
    in_table = False
    current_section = None
    for number, line in enumerate(lines, 1):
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
    stt = row["stt"] or "-"
    code = row["code"] or ""
    return ("line %d · STT %s %s" % (row["line"], stt, code)).rstrip()


# ---------------------------------------------------------------- check

class Report:
    def __init__(self, known_inconsistencies=None, known_hour_errors=None, hours_per_credit=HOURS_PER_CREDIT):
        self.counts = Counter()
        self.known_inconsistencies = known_inconsistencies or {}    # (STT, tên nhóm) -> lý do
        self.known_hour_errors = known_hour_errors or {}            # mã -> lý do
        self.hours_per_credit = hours_per_credit

    def emit(self, level, check, message):
        self.counts[level] += 1
        print("  %-5s %s %s" % (level, check, message))

    def mismatch(self, row, message):
        """C4 số khai báo lệch số tính được: ERROR, trừ chỗ đã biết web in mâu thuẫn."""
        reason = self.known_inconsistencies.get((row["stt"], row["name_vi"]))
        if reason:
            self.emit("WARN", "C4", "%s: %s, kept as printed in the source (%s)" % (row_label(row), message, reason))
        else:
            self.emit("ERROR", "C4", "%s: %s" % (row_label(row), message))


def check_codes(doc, report):
    for row in doc["rows"]:
        code = strip_unsure(row["code"])
        if row["kind"] != "course" or CODE_RE.match(code):
            continue
        if code in KNOWN_SOURCE_ERRORS:
            report.emit("WARN", "C1", "%s: code %r kept as printed in the source (%s)" % (
                row_label(row), code, KNOWN_SOURCE_ERRORS[code]))
        else:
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
        if sum(hours) != report.hours_per_credit * credits:
            reason = report.known_hour_errors.get(strip_unsure(row["code"]))
            report.emit("WARN", "C2", "%s: %s+%s+%s = %d != %d x %d%s" % (
                row_label(row), hours[0], hours[1], hours[2], sum(hours), report.hours_per_credit, credits,
                ", kept as printed in the source (%s)" % reason if reason else ""))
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


def block_depth(row):
    """Khối La Mã: 0; nhóm con V.2: 1; V.3.1: 2."""
    return strip_unsure(row["stt"]).count(".")


def is_external(row):
    """Dòng nhóm trỏ sang học phần của nhóm khác, vd 'Chọn 1 trong các học phần chưa tích lũy tại
    mục V.2': không có dòng con, đóng góp đúng số TC khai báo."""
    return EXTERNAL_RE.search(row["name_vi"] + " " + row["note"]) is not None


def build_tree(rows):
    """Cây: root -> section -> subsection (lồng theo độ sâu) -> (course | external | group -> course).
    Nhóm chọn có STT: học phần con đầu tiên quyết định kiểu. Con không STT (vd Ngoại ngữ B1) thì nhóm
    đóng ở dòng có STT số kế tiếp; con có STT (vd '58 Các học phần thay thế Khóa luận') thì nhóm đóng
    như nhóm không STT: ở dòng khối / nhóm con / nhóm / Tổng cộng kế tiếp."""
    root = {"kind": "root", "row": None, "children": []}
    open_blocks = []        # section/subsection đang mở, nông -> sâu
    group = None
    total_row = None
    for row in rows:
        kind = row["kind"]
        node = {"kind": kind, "row": row, "children": []}
        if kind == "total":
            total_row = row
            open_blocks, group = [], None
            continue
        if kind in ("section", "subsection"):
            while open_blocks and block_depth(open_blocks[-1]["row"]) >= block_depth(row):
                open_blocks.pop()
            (open_blocks[-1] if open_blocks else root)["children"].append(node)
            open_blocks.append(node)
            group = None
            continue
        parent = open_blocks[-1] if open_blocks else root
        if kind == "group" and is_external(row):
            node["kind"] = "external"
            (group or parent)["children"].append(node)
            continue
        if kind == "group":
            group = node
            parent["children"].append(node)
            continue
        # course
        if group is not None and strip_unsure(group["row"]["stt"]):
            numbered = bool(strip_unsure(row["stt"]))
            if not group["children"]:
                group["numbered_members"] = numbered
            elif numbered and not group["numbered_members"]:
                group = None
        (group or parent)["children"].append(node)
    return root, total_row


def count_alternative_branches(children, contributions, declared):
    """Nhóm con kiểu "Khóa luận / các học phần thay thế": các dòng con, theo thứ tự in, chia được
    thành các đoạn liền nhau mà mỗi đoạn cộng đúng số khai báo. Nhóm con không ghi TC là một đoạn
    riêng nếu các lựa chọn của nó đủ số khai báo. Trả số đoạn, 0 nếu không chia được.
    Vd Hóa học V.3 = [7, 7] (khóa luận, nhóm thay thế); CNKT Hóa học V.3 = [7 | 3, 2, 2] (không có dòng nhóm);
    Hải dương học V.3 = [V.3.1 không TC: 7 | V.3.2 không TC: 3, 4, 4]."""
    if declared <= 0:
        return 0
    branches, running = 0, 0
    for child, value in zip(children, contributions):
        if child.get("blank"):
            if running or child["computed"] < declared:
                return 0
            branches += 1
            continue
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
    if node["kind"] == "external":
        contribution = declared[0] if isinstance(declared, tuple) else declared
        if not isinstance(contribution, int):
            report.emit("ERROR", "C4", "%s: reference to another group without credits" % row_label(row))
            contribution = 0
        lines.append("%s~ %s [declared %s | options listed in another group]" % (
            indent, row["name_vi"], row["credits"] or "-"))
        return contribution

    child_lines = []
    contributions = [evaluate(child, report, depth + 1, child_lines) for child in node["children"]]
    total = sum(contributions)
    title = "%s %s" % (row["stt"] or "(no STT)", row["name_vi"])
    status = "ok"
    contribution = total
    node["computed"] = total
    node["blank"] = declared is None and node["kind"] != "section"

    if not node["children"]:
        status = "ERROR: no member rows"
        report.emit("ERROR", "C4", "%s: group has no member rows" % row_label(row))
        contribution = declared[0] if isinstance(declared, tuple) else (declared or 0)
    elif isinstance(declared, tuple):
        chosen, offered = declared
        contribution = chosen
        # Nhóm con là các hướng chuyên sâu (V.2.1 12/14, V.2.2 12/23 dưới V.2 12/37): số được chọn
        # tính theo số các hướng đưa ra, không theo phần mỗi hướng đóng góp.
        offered_sum = sum(child["computed"] if child["kind"] == "subsection" else value
                          for child, value in zip(node["children"], contributions))
        if offered_sum != offered:
            status = "ERROR: options sum %d != %d" % (offered_sum, offered)
            report.mismatch(row, "options sum %d, declared %d/%d" % (offered_sum, chosen, offered))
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
                report.mismatch(row, "options sum %d < declared %d" % (total, declared))
            else:
                status = "ok (choose %d from options summing %d)" % (declared, total)
        elif total == declared:
            status = "ok"
        elif count_alternative_branches(node["children"], contributions, declared) > 1:
            branches = count_alternative_branches(node["children"], contributions, declared)
            status = "ok (alternatives: %d consecutive branches, each = %d)" % (branches, declared)
            report.emit("WARN", "C4", "%s: treated as %d alternatives, each branch = %d (sum would be %d)" % (
                row_label(row), branches, declared, total))
        else:
            status = "ERROR: computed %d != declared %d" % (total, declared)
            report.mismatch(row, "computed %d, declared %d" % (total, declared))
    elif declared is None:
        # Bản web hay để trống TC ở nhóm "các học phần thay thế khóa luận" và nhóm con định hướng:
        # nhóm cha kiểm tiếp (count_alternative_branches), nên ở đây không WARN, trừ khối La Mã.
        values = set(contributions)
        if len(contributions) > 1 and len(values) == 1:
            contribution = values.pop()
            status = "ok (blank credits: pick one, each = %d)" % contribution
        else:
            status = "ok (blank credits: options sum %d, checked by the parent)" % total
        if node["kind"] == "section":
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
    """Từng mã: sai khuôn / tự làm tiên quyết của mình là ERROR. Mỗi cụm 'hoặc' (A/B/C) không có mã
    nào trong ngành là WARN; web hay liệt kê kèm mã cũ hoặc mã ngành khác trong cụm 'hoặc'."""
    codes = {strip_unsure(r["code"]) for r in doc["rows"] if r["kind"] == "course"}
    outside = set()
    for row in doc["rows"]:
        for prereq in split_prereqs(row["prereq"]):
            code = strip_unsure(prereq)
            if code in KNOWN_SOURCE_ERRORS:
                report.emit("WARN", "C6", "%s: prerequisite %r kept as printed in the source (%s)" % (
                    row_label(row), code, KNOWN_SOURCE_ERRORS[code]))
            elif not CODE_RE.match(code):
                report.emit("ERROR", "C6", "%s: bad prerequisite %r" % (row_label(row), prereq))
            elif code == strip_unsure(row["code"]):
                report.emit("ERROR", "C6", "%s: course is its own prerequisite" % row_label(row))
            elif code not in codes:
                outside.add(code)
        for term in row["prereq"].split(","):
            options = [strip_unsure(p.strip(" ()")) for p in term.split("/") if p.strip(" ()")]
            if options and not any(option in codes or option in KNOWN_SOURCE_ERRORS for option in options):
                report.emit("WARN", "C6", "%s: prerequisite %s is not in this program" % (
                    row_label(row), "/".join(options)))
        if row["prereq"] and row["kind"] != "course":
            report.emit("WARN", "C6", "%s: non-course row has prerequisites" % row_label(row))
    if outside:
        print("  INFO  C6 prerequisite codes outside this program: %d (%s)" % (len(outside), ", ".join(sorted(outside))))


def course_parents(root):
    """line của dòng học phần -> node nhóm/khối trực tiếp chứa nó."""
    parents = {}

    def walk(node):
        for child in node["children"]:
            if child["kind"] == "course":
                parents[child["row"]["line"]] = node
            else:
                walk(child)
    walk(root)
    return parents


def check_duplicates(doc, report):
    """Bản web liệt kê lại cùng một học phần ở các nhóm định hướng song song (V.2.1, V.2.2…): chỉ
    INFO. Trùng trong cùng một nhóm, hoặc khác số TC, là ERROR."""
    parents = course_parents(build_tree(doc["rows"])[0])
    seen = {}
    repeated = []
    for row in doc["rows"]:
        if row["kind"] != "course":
            continue
        code = strip_unsure(row["code"])
        first = seen.setdefault(code, row)
        if first is row:
            continue
        if parents.get(first["line"]) is parents.get(row["line"]):
            report.emit("ERROR", "C7", "%s: duplicate code in the same group, first at %s" % (
                row_label(row), row_label(first)))
        elif strip_unsure(first["credits"]) != strip_unsure(row["credits"]):
            report.emit("ERROR", "C7", "%s: repeated code with credits %r, first at %s with %r" % (
                row_label(row), row["credits"], row_label(first), first["credits"]))
        else:
            repeated.append("%s (STT %s, %s)" % (code, first["stt"] or "-", row["stt"] or "-"))
    if repeated:
        print("  INFO  C7 codes repeated in another group: %s" % "; ".join(repeated))


def check_unsure(doc, report):
    for row in doc["rows"]:
        for field, column in zip(FIELDS, COLUMNS):
            if UNSURE in row[field]:
                report.emit("ERROR", "C8", "%s: %s = %r" % (row_label(row), column, row[field]))


def check_summary_total(doc, report):
    """C10: dòng Tổng cộng = 'Tổng số tín chỉ của chương trình đào tạo' ở mục tóm tắt."""
    lines = doc["sections"].get(SUMMARY_SECTION)
    if lines is None:
        report.emit("ERROR", "C10", "section '## %s' not found" % SUMMARY_SECTION)
        return
    text = re.sub(r"\s+", " ", re.sub(r"[*|]", " ", " ".join(lines)))
    match = SUMMARY_TOTAL_RE.search(text)
    totals = [row for row in doc["rows"] if row["kind"] == "total"]
    if not match:
        report.emit("ERROR", "C10", "summary total not found in '## %s'" % SUMMARY_SECTION)
    elif totals and parse_credits(totals[-1]["credits"]) != int(match.group(1)):
        report.emit("ERROR", "C10", "summary total %s != %s %r" % (match.group(1), TOTAL_NAME, totals[-1]["credits"]))
    elif totals:
        print("  INFO  C10 summary total %s = %s" % (match.group(1), TOTAL_NAME))


def check_document(path):
    doc = parse_document(path)
    major_dir = Path(path).resolve().parent.name
    report = Report({(stt, name): reason for (folder, stt, name), reason in KNOWN_SOURCE_INCONSISTENCIES.items()
                     if folder == major_dir},
                    {code: reason for (folder, code), reason in KNOWN_HOUR_ERRORS.items() if folder == major_dir},
                    HOURS_PER_CREDIT_BY_MAJOR.get(major_dir, HOURS_PER_CREDIT))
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
    check_summary_total(doc, report)
    print("== %d ERROR, %d WARN" % (report.counts["ERROR"], report.counts["WARN"]))
    return report


def run_check(path):
    return 1 if check_document(path).counts["ERROR"] else 0


def run_check_all(directory):
    paths = sorted(Path(directory).glob("*/*/" + KHUNG_FILE))
    totals = Counter()
    checked = failed = 0
    for path in paths:
        if PDF_ONLY_MARKER in path.read_text(encoding="utf-8"):
            print("== skip %s (only a PDF link, PDF not downloaded)" % path.as_posix())
            continue
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            report = check_document(path.as_posix())
        for line in buffer.getvalue().splitlines():
            if line.startswith("==") or line.lstrip().startswith(("ERROR", "WARN")):
                print(line)
        checked += 1
        failed += 1 if report.counts["ERROR"] else 0
        totals.update(report.counts)
    print("== check-all: %d files checked, %d with ERROR; %d ERROR, %d WARN in total" % (
        checked, failed, totals["ERROR"], totals["WARN"]))
    return 1 if failed else 0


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
        print("  ONLY-%s %s: %s" % (side, row_label(row), " | ".join(row[f] for f in FIELDS)))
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
    if len(args) in (1, 2) and args[0] == "check-all":
        sys.exit(run_check_all(args[1] if len(args) == 2 else Path(__file__).resolve().parent))
    if len(args) == 3 and args[0] == "diff":
        sys.exit(run_diff(args[1], args[2]))
    raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
