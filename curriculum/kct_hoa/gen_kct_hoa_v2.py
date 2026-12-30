# -*- coding: utf-8 -*-
"""Gộp 6 khung chương trình khoa Hóa thành một danh sách môn: KCT_Hoa_v2.md.

python curriculum/kct_hoa/gen_kct_hoa_v2.py

- Một mã học phần = một môn, dùng chung giữa các ngành. Khối I/II nhận nhãn `chung`.
- Tên môn chuẩn hóa chính tả (SPELLING_FIXES); file chi tiết từng ngành vẫn giữ đúng như in.
- Các mã cùng tên trong khoa Hóa thành một nhóm dùng chung tài liệu (sync_group). Mã dùng ở
  nhiều ngành nhất giữ tên trần, các mã còn lại mang hậu tố ngành; hòa thì gắn hậu tố cho tất cả.
- CROSS_FACULTY_GROUPS nối môn Hóa với môn khoa khác đã có trong DB (không đổi tên).
Chỉ dùng stdlib, chạy được trên Python 3.9. Dừng với lỗi nếu một bước tự kiểm không đạt.
"""
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

from check_kct import nfc, parse_credits, parse_document, strip_unsure

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

DOC_DIR = Path(__file__).resolve().parent
OUT_FILE = DOC_DIR / "KCT_Hoa_v2.md"

# (mã ngành, tên đầy đủ, nhãn hậu tố, file khung). Thứ tự này là thứ tự hiển thị cố định.
PROGRAMS = [
    ("HH", "Hóa học", "Hóa học", "Khung_chuong_trinh_Hoa_hoc.md"),
    ("CNHH", "Công nghệ kỹ thuật hóa học", "CNKT Hóa học", "Khung_chuong_trinh_CNKT_Hoa_hoc.md"),
    ("CNHH_CLC", "Công nghệ kỹ thuật hóa học (CLC)", "CLC", "Khung_chuong_trinh_CNKT_Hoa_hoc_CLC.md"),
    ("HD", "Hóa dược", "Hóa dược", "Khung_chuong_trinh_Hoa_duoc.md"),
    ("HHTN", "Hóa học (Tài năng)", "Tài năng", "Khung_chuong_trinh_Hoa_hoc_Tai_nang.md"),
    ("HHTT", "Hóa học (Tiên tiến)", "Tiên tiến", "Khung_chuong_trinh_Hoa_hoc_Tien_tien.md"),
]
COMMON_MAJOR = "chung"
COMMON_SECTIONS = {"I", "II"}

# Chính tả chuẩn trong file gộp: (mẫu theo ranh giới từ, thay bằng).
SPELLING_FIXES = [
    (r"\bHoá\b", "Hóa"),
    (r"\bhoá\b", "hóa"),
    (r"\bKhoá\b", "Khóa"),
    (r"\bkhoá\b", "khóa"),
    (r"\bKĩ\b", "Kỹ"),
    (r"\bkĩ\b", "kỹ"),
    (r"\bLí\b", "Lý"),
    (r"\blí\b", "lý"),
    (r"\bKí\b", "Ký"),
    (r"\bkí\b", "ký"),
]

# Nhóm nối môn Hóa với môn khoa khác đã có trong DB:
# (slug, tên môn theo khung Hóa, mã khoa Hóa, mã khoa khác).
# Nhập nhóm đã có sẵn (local_011/012 tạo):
JOIN_EXISTING_GROUPS = [
    ("g-gt1", "Giải tích 1", ("MAT1091", "MAT1291"), ("MAT1041", "MAT2302", "MAT2501")),
    ("g-gt2", "Giải tích 2", ("MAT1092", "MAT1292"), ("MAT1042", "MAT2303", "MAT2502")),
    ("g-dstt", "Đại số tuyến tính", ("MAT1090", "MAT1290"), ("MAT1044", "MAT2400")),
    ("g-ptvp", "Phương trình vi phân", ("MAT1260",), ("MAT2305", "MAT2314", "MAT2403")),
    ("g-nmptdl", "Nhập môn phân tích dữ liệu", ("MAT1060",), ("INT2601", "HUS1023")),
]
# Nhóm liên khoa mới:
NEW_CROSS_FACULTY_GROUPS = [
    ("g-vldc1", "Vật lý đại cương 1", ("PHY1159",), ("PHY1101",)),
    ("g-vldc2", "Vật lý đại cương 2", ("PHY1161",), ("PHY1102",)),
    ("g-thcs", "Tin học cơ sở", ("INM1000",), ("HUS1011",)),
    ("g-khtdss", "Khoa học Trái Đất và sự sống", ("GEO1050",), ("HUS1021",)),
    ("g-nmiot", "Nhập môn Internet kết nối vạn vật", ("PHY1070",), ("HUS1022",)),
    ("g-nmrobotic", "Nhập môn Robotics", ("PHY1020",), ("HUS1024",)),  # DB ghi "Nhập môn Robotic"
]
CROSS_FACULTY_GROUPS = JOIN_EXISTING_GROUPS + NEW_CROSS_FACULTY_GROUPS
GROUP_PREFIX = "g-hoa-"

EXPECTED_CODES = 265
EXPECTED_COMMON = 21


class MergeError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise MergeError(message)


def fix_spelling(name):
    for pattern, replacement in SPELLING_FIXES:
        name = re.sub(pattern, replacement, name)
    return name


def compare_key(name):
    """Khóa so trùng tên: NFC, không phân biệt hoa thường, gộp khoảng trắng và khoảng trắng quanh gạch nối."""
    key = nfc(name).casefold()
    key = re.sub(r"\s*([-–])\s*", r"\1", key)
    return re.sub(r"\s+", " ", key).strip()


def ascii_slug(name):
    text = unicodedata.normalize("NFD", name.replace("đ", "d").replace("Đ", "D"))
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def most_common_first_seen(values):
    """Biến thể xuất hiện nhiều nhất; hòa thì lấy biến thể gặp trước (theo thứ tự ngành)."""
    counts = Counter(values)
    best = max(counts.values())
    return next(value for value in values if counts[value] == best)


def read_programs():
    """{mã: {programs, printed, credits, sections, first_seen}} gom từ 6 file khung."""
    courses = {}
    order = 0
    for major, _full, _label, filename in PROGRAMS:
        doc = parse_document(str(DOC_DIR / filename))
        require(not doc["errors"], "%s: %s" % (filename, "; ".join(doc["errors"])))
        section = None
        for row in doc["rows"]:
            if row["kind"] == "section":
                section = strip_unsure(row["stt"])
            if row["kind"] != "course":
                continue
            code = strip_unsure(row["code"])
            credits = parse_credits(row["credits"])
            require(isinstance(credits, int), "%s %s: credits %r" % (filename, code, row["credits"]))
            entry = courses.setdefault(code, {"programs": [], "printed": [], "credits": set(),
                                              "sections": set(), "first_seen": order})
            order += 1
            if major not in entry["programs"]:
                entry["programs"].append(major)
            entry["printed"].append(fix_spelling(strip_unsure(row["name_vi"])))
            entry["credits"].add(credits)
            entry["sections"].add(section)
    return courses


def build_courses():
    courses = read_programs()
    for code, entry in courses.items():
        require(len(entry["credits"]) == 1, "%s: credits differ %s" % (code, sorted(entry["credits"])))
        common = entry["sections"] & COMMON_SECTIONS
        require(not common or entry["sections"] <= COMMON_SECTIONS,
                "%s: common in one program, major-specific in another %s" % (code, sorted(entry["sections"])))
        entry["credits"] = entry["credits"].pop()
        entry["common"] = bool(common)
        entry["name"] = most_common_first_seen(entry["printed"])
    return courses


def build_groups(courses):
    """Gom tập cùng tên trong khoa, gắn hậu tố, nối nhóm liên khoa. Trả danh sách nhóm."""
    labels = {major: label for major, _full, label, _file in PROGRAMS}
    sets = {}
    for code in sorted(courses, key=lambda c: courses[c]["first_seen"]):
        sets.setdefault(compare_key(courses[code]["name"]), []).append(code)

    existing_slugs = {group[0] for group in JOIN_EXISTING_GROUPS}
    cross_by_code = {}
    for slug, name, hoa_codes, other_codes in CROSS_FACULTY_GROUPS:
        for code in hoa_codes:
            require(code in courses, "%s (%s): not in any Chemistry program" % (code, slug))
            require(compare_key(courses[code]["name"]) == compare_key(name),
                    "%s: name %r, expected %r for %s" % (code, courses[code]["name"], name, slug))
            cross_by_code[code] = (slug, other_codes, "existing" if slug in existing_slugs else "new-cross")
        same_name = sets[compare_key(name)]
        require(sorted(same_name) == sorted(hoa_codes),
                "%s: Chemistry codes named %r are %s, table lists %s" % (slug, name, same_name, hoa_codes))

    groups = []
    for key, codes in sets.items():
        cross = cross_by_code.get(codes[0])
        if len(codes) < 2 and cross is None:
            continue
        base = most_common_first_seen([n for code in codes for n in courses[code]["printed"]])
        if len(codes) > 1:
            reach = {code: len(courses[code]["programs"]) for code in codes}
            top = max(reach.values())
            bare = [code for code in codes if reach[code] == top]
            for code in codes:
                if len(bare) == 1 and code == bare[0]:
                    courses[code]["name"] = base
                else:
                    suffix = ", ".join(labels[major] for major in courses[code]["programs"])
                    courses[code]["name"] = "%s (%s)" % (base, suffix)
                    courses[code]["suffixed"] = True
        if cross is not None:
            slug, other_codes, kind = cross
        else:
            slug, other_codes, kind = GROUP_PREFIX + ascii_slug(base), (), "faculty"
        groups.append({"slug": slug, "name": base, "codes": sorted(codes),
                       "other_codes": tuple(other_codes), "kind": kind})
    return groups


def self_check(courses, groups):
    require(len(courses) == EXPECTED_CODES, "expected %d codes, got %d" % (EXPECTED_CODES, len(courses)))
    common = [code for code, entry in courses.items() if entry["common"]]
    require(len(common) == EXPECTED_COMMON, "expected %d common codes, got %d" % (EXPECTED_COMMON, len(common)))
    names = Counter(compare_key(entry["name"]) for entry in courses.values())
    duplicates = sorted(key for key, count in names.items() if count > 1)
    require(not duplicates, "names not unique within the faculty: %s" % duplicates)
    member = Counter(code for group in groups for code in group["codes"] + list(group["other_codes"]))
    require(all(count == 1 for count in member.values()),
            "codes in more than one group: %s" % sorted(c for c, n in member.items() if n > 1))
    slugs = Counter(group["slug"] for group in groups)
    require(all(count == 1 for count in slugs.values()),
            "duplicate group slugs: %s" % sorted(s for s, n in slugs.items() if n > 1))
    lowered = {code.lower() for code in courses}
    require(not lowered & set(slugs), "group slug equals a course id: %s" % sorted(lowered & set(slugs)))


def table(rows):
    lines = ["| Mã lớp | Tên môn | Số TC | Ngành |", "|--------|---------|:-----:|-------|"]
    lines += ["| %s | %s | %d | %s |" % row for row in rows]
    return lines


def render(courses, groups):
    legend = " · ".join("`%s` = %s" % (major, full) for major, full, _label, _file in PROGRAMS)
    common = sorted((c for c in courses if courses[c]["common"]), key=lambda c: courses[c]["first_seen"])
    specific = sorted(c for c in courses if not courses[c]["common"])
    lines = [
        "# Tổng hợp các môn học cần insert vào database",
        "# Khoa Hóa học (6 ngành: Hóa học, CNKT Hóa học, CNKT Hóa học CLC, Hóa dược, Hóa học Tài năng, Hóa học Tiên tiến)",
        "# Một mã lớp = một môn, dùng chung giữa nhiều ngành",
        "",
        "> **Chú thích cột Ngành:** %s · `%s` = khối kiến thức chung/theo lĩnh vực" % (legend, COMMON_MAJOR),
        ">",
        "> Một môn có thể thuộc nhiều ngành (các mã ngăn cách bằng dấu phẩy). "
        "File này được sinh tự động bởi `gen_kct_hoa_v2.py` từ 6 file `Khung_chuong_trinh_*.md`; đừng sửa tay.",
        "",
        "## I. Khối kiến thức chung & theo lĩnh vực",
        "",
    ]
    lines += table([(c, courses[c]["name"], courses[c]["credits"], COMMON_MAJOR) for c in common])
    lines += ["", "## II. Môn theo ngành", ""]
    lines += table([(c, courses[c]["name"], courses[c]["credits"], ", ".join(courses[c]["programs"]))
                    for c in specific])
    lines += [
        "",
        "## III. Nhóm dùng chung tài liệu",
        "",
        "Mỗi dòng là một `sync_group`: mọi mã trong dòng dùng chung tài liệu. "
        "Cột cuối là mã môn khoa khác đã có trong DB, giữ nguyên tên và khoa của chúng.",
        "",
        "| Nhóm | Tên môn | Mã khoa Hóa | Mã khoa khác đã có trong DB |",
        "|------|---------|-------------|-----------------------------|",
    ]
    for group in sorted(groups, key=lambda g: g["slug"]):
        lines.append("| %s | %s | %s | %s |" % (group["slug"], group["name"], ", ".join(group["codes"]),
                                               ", ".join(group["other_codes"])))
    lines += [
        "",
        "## Ghi chú",
        "",
        "- **Chính tả:** tên môn trong file này thống nhất Hóa/hóa, Khóa, kỹ, lý, ký. "
        "Mỗi mã lấy cách viết xuất hiện nhiều nhất giữa các ngành. "
        "File khung từng ngành vẫn giữ đúng như bản in.",
        "- **Trùng tên trong khoa:** các mã cùng tên (kể cả cặp có/không hậu tố E) là các môn riêng, "
        "nối với nhau bằng một nhóm ở mục III. Mã dùng ở nhiều ngành nhất giữ tên trần; "
        "các mã còn lại mang hậu tố là các ngành dùng mã đó; nếu hòa thì mọi mã đều mang hậu tố.",
        "- **Trùng tên với khoa khác:** giữ nguyên tên (khoa đã phân biệt). "
        "Chỉ nối nhóm với các môn liệt kê ở cột cuối mục III.",
        "- **Mã đã có trong DB** (khối chung và MAT1101 = `xstk`) được bỏ qua khi chèn: giữ nguyên tên, khoa và id cũ, "
        "chỉ thêm ngành và nhóm. MAT1101 vẫn ở nhóm `g-xstk` có sẵn. Script migration in danh sách này khi sinh SQL.",
        "- **Khoa:** mọi môn mới nhận khoa `hoa-hoc`, kể cả mã MAT/PHY/FLF, vì sinh viên học chúng trong khung khoa Hóa.",
        "- **Phương pháp nghiên cứu khoa học, Khóa luận:** không nối với khoa Toán. Hệ quả tạm chấp nhận: "
        "câu hỏi chat chỉ ghi tên môn trần sẽ lọc về nhóm của khoa Hóa, "
        "cho tới khi chatbot biết khoa/ngành của người dùng.",
    ]
    return "\n".join(lines) + "\n"


def print_summary(courses, groups):
    print("Đã ghi: %s" % OUT_FILE)
    print("- Tổng số mã: %d (chung: %d)" % (len(courses), sum(e["common"] for e in courses.values())))
    for major, full, _label, _file in PROGRAMS:
        count = sum(major in e["programs"] for e in courses.values() if not e["common"])
        print("    %-9s %-34s %3d mã theo ngành" % (major, full, count))
    kinds = Counter(group["kind"] for group in groups)
    joined = sum(1 for g in groups if g["kind"] == "existing" and len(g["codes"]) > 1)
    print("- Nhóm: %d (trong khoa: %d, trong đó %d tập nhập nhóm Toán; nhập nhóm có sẵn: %d; liên khoa mới: %d)"
          % (len(groups), kinds["faculty"] + joined, joined, kinds["existing"], kinds["new-cross"]))
    suffixed = sorted(c for c, e in courses.items() if e.get("suffixed"))
    print("- %d tên mang hậu tố:" % len(suffixed))
    for code in suffixed:
        print("    %-9s %s" % (code, courses[code]["name"]))


def main():
    try:
        courses = build_courses()
        groups = build_groups(courses)
        self_check(courses, groups)
    except MergeError as error:
        print("LỖI: %s" % error)
        return 1
    with open(OUT_FILE, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(render(courses, groups))
    print_summary(courses, groups)
    return 0


if __name__ == "__main__":
    sys.exit(main())
