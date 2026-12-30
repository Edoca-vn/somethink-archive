#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sinh migration nạp môn học khoa Hóa từ curriculum/kct_hoa/KCT_Hoa_v2.md.

- Mục I/II của file gộp: mã lớp, tên môn, số TC, ngành -> courses (khoa `hoa-hoc`) + course_majors.
- Mục III: nhóm dùng chung tài liệu -> courses.sync_group, dò theo MÃ (không theo id).
- Mã đã có trong DB giữ nguyên dòng cũ (tên, khoa, id), chỉ được thêm ngành và nhóm.
- Đọc lại các local_*.sql cũ (INSERT/DELETE/đổi mã/sync_group trên `courses`) để biết mã nào đã có,
  nhóm nào đã tồn tại, và dừng với lỗi nếu migration mới sẽ lôi một môn ra khỏi nhóm cũ của nó.

Chạy:  python src/backend/migrations/gen_hoa_courses_migration.py
"""

import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:  # Python < 3.7
    pass

# migrations/ -> backend -> src -> <repo root>
REPO_DIR = Path(__file__).resolve().parents[3]
SOURCE_FILE = REPO_DIR / "curriculum" / "kct_hoa" / "KCT_Hoa_v2.md"
MIGRATIONS_DIR = Path(__file__).resolve().parent
OUT_FILE = MIGRATIONS_DIR / "local_077_hoa_hoc_courses.sql"

FACULTY = "hoa-hoc"
COMMON_MAJOR = "chung"
# Mã ngành -> (tên đầy đủ, sort_order). Nối tiếp 6 ngành của khoa Toán (sort_order 0..5).
MAJORS = [
    ("HH", "Hóa học", 6),
    ("CNHH", "Công nghệ kỹ thuật hóa học", 7),
    ("CNHH_CLC", "Công nghệ kỹ thuật hóa học (CLC)", 8),
    ("HD", "Hóa dược", 9),
    ("HHTN", "Hóa học (Tài năng)", 10),
    ("HHTT", "Hóa học (Tiên tiến)", 11),
]
VALID_MAJORS = {major for major, _name, _order in MAJORS} | {COMMON_MAJOR}
EXPECTED_SKIPPED = 16

CODE_RE = re.compile(r"^[A-Z]{2,4}\d{3,4}[A-Z]?$")
COURSE_HEADER = ["Mã lớp", "Tên môn", "Số TC", "Ngành"]
GROUP_HEADER = ["Nhóm", "Tên môn", "Mã khoa Hóa", "Mã khoa khác đã có trong DB"]

# Đọc lại migration cũ. Câu lệnh kết thúc khi gặp dòng bắt đầu bằng một từ khóa SQL mới.
STATEMENT_RE = re.compile(
    r"^(INSERT INTO courses\b|DELETE FROM courses\b|UPDATE courses\b).*?(?=^(?:INSERT|UPDATE|DELETE|CREATE|ALTER|DROP)\b|\Z)",
    re.S | re.M,
)
SQL_STR = r"'((?:[^']|'')*)'"
COURSE_TUPLE_RE = re.compile(r"\(\s*%s\s*,\s*%s\s*,\s*%s\s*,\s*\d+\s*,\s*%s" % (SQL_STR, SQL_STR, SQL_STR, SQL_STR))
SET_CODE_RE = re.compile(r"SET\s+code\s*=\s*'([^']+)'\s+WHERE\s+id\s*=\s*'([^']+)'")
SET_GROUP_RE = re.compile(r"SET\s+sync_group\s*=\s*'([^']+)'\s+WHERE\s+id\s*(?:=|IN)\s*\(?([^;)\n]*)")
QUOTED_RE = re.compile(r"'([^']+)'")


class GenerationError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise GenerationError(message)


def split_row(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def is_separator_cells(cells):
    return bool(cells) and all(re.fullmatch(r"[-:]*", c) is not None for c in cells)


def read_tables(path):
    """Mọi bảng markdown trong file: list (header, rows), rows là list ô đã tách."""
    tables = []
    current = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip().startswith("|"):
            current = None
            continue
        cells = split_row(line)
        if current is None:
            current = (cells, [])
            tables.append(current)
        elif not is_separator_cells(cells):
            current[1].append(cells)
    return tables


def split_codes(cell):
    return [code.strip() for code in cell.split(",") if code.strip()]


def read_source():
    """(courses, groups) từ KCT_Hoa_v2.md. courses: list dict theo thứ tự xuất hiện."""
    courses, groups, seen = [], [], set()
    for header, rows in read_tables(SOURCE_FILE):
        if header == COURSE_HEADER:
            for code, name, credits, majors in rows:
                require(CODE_RE.match(code), "bad code %r" % code)
                require(code not in seen, "duplicate code %s" % code)
                seen.add(code)
                major_list = split_codes(majors)
                require(major_list and set(major_list) <= VALID_MAJORS, "%s: bad majors %r" % (code, majors))
                courses.append({"code": code, "name": name, "credits": int(credits), "majors": major_list})
        elif header == GROUP_HEADER:
            for slug, name, hoa_codes, other_codes in rows:
                groups.append({"slug": slug, "name": name, "codes": split_codes(hoa_codes),
                               "other_codes": split_codes(other_codes)})
        else:
            raise GenerationError("unexpected table header %r" % header)
    require(courses and groups, "no course or group table found in %s" % SOURCE_FILE)
    return courses, groups


def replay_migrations():
    """Dựng lại `courses` (id -> {code, sync_group}) từ các local_*.sql cũ, theo thứ tự áp."""
    db = {}
    for path in sorted(MIGRATIONS_DIR.glob("local_*.sql")):
        if path == OUT_FILE:
            continue
        for match in STATEMENT_RE.finditer(path.read_text(encoding="utf-8")):
            statement = match.group(0)
            if statement.startswith("INSERT"):
                for course_id, _name, code, _faculty in COURSE_TUPLE_RE.findall(statement):
                    if course_id not in db and all(row["code"] != code for row in db.values()):
                        db[course_id] = {"code": code, "sync_group": None}
            elif statement.startswith("DELETE"):
                for course_id in QUOTED_RE.findall(statement):
                    db.pop(course_id, None)
            else:
                for code, course_id in SET_CODE_RE.findall(statement):
                    if course_id in db:
                        db[course_id]["code"] = code
                for slug, ids in SET_GROUP_RE.findall(statement):
                    for course_id in QUOTED_RE.findall(ids):
                        require(course_id in db, "%s: sync_group on unknown id %s" % (path.name, course_id))
                        db[course_id]["sync_group"] = slug
    return db


def check(courses, groups, db):
    """Tự kiểm trước khi sinh SQL. Trả danh sách mã đã có trong DB (sẽ bỏ qua khi chèn)."""
    by_code = {row["code"]: (course_id, row) for course_id, row in db.items()}
    existing_slugs = {row["sync_group"] for row in db.values() if row["sync_group"]}
    skipped = [c["code"] for c in courses if c["code"] in by_code]
    require(len(skipped) == EXPECTED_SKIPPED,
            "expected %d codes already in DB, got %d: %s" % (EXPECTED_SKIPPED, len(skipped), skipped))
    new_ids = {c["code"].lower() for c in courses if c["code"] not in by_code}
    require(not new_ids & set(db), "new course ids already taken: %s" % sorted(new_ids & set(db)))

    source_codes = {c["code"] for c in courses}
    all_ids = set(db) | new_ids
    for group in groups:
        slug = group["slug"]
        require(slug not in all_ids, "%s: slug equals a course id" % slug)
        require(set(group["codes"]) <= source_codes, "%s: unknown Chemistry codes" % slug)
        for code in group["other_codes"]:
            require(code in by_code, "%s: %s not in DB" % (slug, code))
        if slug in existing_slugs:
            members = {row["code"] for row in db.values() if row["sync_group"] == slug}
            require(set(group["other_codes"]) == members,
                    "%s: table lists %s, DB has %s" % (slug, group["other_codes"], sorted(members)))
        for code in group["codes"] + group["other_codes"]:
            current = by_code[code][1]["sync_group"] if code in by_code else None
            require(current in (None, slug), "%s: would move %s out of group %s" % (slug, code, current))
    return skipped


def sql_str(value):
    return "'%s'" % value.replace("'", "''")


def build_migration(courses, groups, skipped):
    major_rows = ",\n".join("  (%s, %s, %d)" % (sql_str(m), sql_str(n), o) for m, n, o in MAJORS)
    new_courses = [c for c in courses if c["code"] not in skipped]
    course_rows = ",\n".join(
        "  (%s, %s, %s, %d, %s)" % (sql_str(c["code"].lower()), sql_str(c["name"]), sql_str(c["code"]),
                                    c["credits"], sql_str(FACULTY))
        for c in new_courses
    )
    major_pairs = ",\n".join(
        "  " + ", ".join("(%s,%s)" % (sql_str(c["code"]), sql_str(m)) for m in c["majors"]) for c in courses
    )
    group_updates = "\n".join(
        "UPDATE courses SET sync_group = %s WHERE code IN (%s);  -- %s"
        % (sql_str(g["slug"]), ", ".join(sql_str(code) for code in g["codes"] + g["other_codes"]), g["name"])
        for g in sorted(groups, key=lambda g: g["slug"])
    )
    return "\n".join([
        "-- Migration 077: Nạp môn học khoa Hóa (6 ngành) + ngành + nhóm dùng chung tài liệu",
        "-- ĐƯỢC SINH TỰ ĐỘNG bởi gen_hoa_courses_migration.py từ curriculum/kct_hoa/KCT_Hoa_v2.md.",
        "-- Đừng sửa tay. Muốn đổi dữ liệu đã áp DB thì tạo migration số mới (migrate.py chạy mỗi file 1 lần).",
        "",
        "-- (a) 6 ngành của khoa Hóa (nối tiếp 6 ngành khoa Toán ở local_028)",
        "INSERT INTO majors (id, name, sort_order) VALUES",
        major_rows,
        "ON CONFLICT (id) DO NOTHING;",
        "",
        "-- (b) %d môn mới, khoa %s, id = mã viết thường." % (len(new_courses), FACULTY),
        "-- Bỏ qua %d mã đã có (giữ nguyên tên, khoa, id cũ): %s" % (len(skipped), ", ".join(skipped)),
        "INSERT INTO courses (id, name, code, credits, faculty_id) VALUES",
        course_rows,
        "ON CONFLICT DO NOTHING;",
        "",
        "-- (c) Ngành của môn. JOIN theo courses.code: mã đã có (vd MAT1101 = id 'xstk') cũng được gán ngành.",
        "INSERT INTO course_majors (course_id, major)",
        "SELECT c.id, v.major",
        "FROM (VALUES",
        major_pairs,
        ") AS v(code, major)",
        "JOIN courses c ON c.code = v.code",
        "ON CONFLICT DO NOTHING;",
        "",
        "-- (d) Nhóm dùng chung tài liệu, dò theo MÃ. Nhóm có sẵn (g-gt1, ...) chỉ nhận thêm thành viên.",
        group_updates,
        "",
        "-- (e) document_chunks.course_id lưu khóa COALESCE(sync_group, id) từ lúc chunk: môn cũ vừa vào nhóm",
        "-- mới (hus1011, vl1, ...) đổi khóa, nên đoạn đã chunk phải đi theo. Chạy lại vẫn an toàn.",
        "UPDATE document_chunks dc SET course_id = c.sync_group",
        "FROM courses c",
        "WHERE dc.course_id = c.id AND c.sync_group IS NOT NULL;",
        "",
    ])


def main():
    try:
        courses, groups = read_source()
        db = replay_migrations()
        skipped = check(courses, groups, db)
    except GenerationError as error:
        print("LỖI: %s" % error)
        return 1
    with open(OUT_FILE, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(build_migration(courses, groups, skipped))

    print("Đã ghi: %s" % OUT_FILE)
    print("- Môn trong file gộp: %d; chèn mới: %d; đã có, bỏ qua: %d"
          % (len(courses), len(courses) - len(skipped), len(skipped)))
    print("    %s" % ", ".join(skipped))
    for major in [COMMON_MAJOR] + [m for m, _n, _o in MAJORS]:
        print("    %-9s %3d cặp (course, major)" % (major, sum(major in c["majors"] for c in courses)))
    print("- Nhóm: %d" % len(groups))
    return 0


if __name__ == "__main__":
    sys.exit(main())
