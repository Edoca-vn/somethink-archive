#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sinh migration SQL gán NGÀNH (major) cho từng môn học.

- Đọc curriculum/kct_toan/KCT_MIM_v2.md (đã có cột "Ngành" cho mỗi mã lớp).
- Với mỗi dòng bảng: mã lớp (cột 0) + danh sách mã ngành (cột "Ngành", cột 3).
- Sinh ra file migration local_028_course_majors.sql gồm:
    (a) bảng tra cứu `majors`  (mã ngành -> tên đầy đủ),
    (b) bảng nối  `course_majors` (course_id, major) nhiều-nhiều,
    (c) GRANT + RLS public read (giống course_tags),
    (d) INSERT dữ liệu, JOIN theo courses.code (an toàn FK, skip mã lạ).

Tham khảo: curriculum/kct_toan/gen_kct_mim_v2.py

Chạy:  python src/backend/migrations/gen_course_majors_migration.py
"""

import re
import sys
from pathlib import Path

# Console Windows mặc định là cp1252, không in được tiếng Việt -> ép UTF-8.
try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:  # Python < 3.7
    pass

# migrations/ -> backend -> src -> <repo root>
REPO_DIR = Path(__file__).resolve().parents[3]
DOC_FILE = REPO_DIR / "curriculum" / "kct_toan" / "KCT_MIM_v2.md"
OUT_FILE = Path(__file__).resolve().parent / "local_028_course_majors.sql"

# Mã ngành viết tắt -> (tên đầy đủ, sort_order). Thứ tự ở đây cũng là thứ tự
# hiển thị/xuất cố định của các cặp (code, major).
MAJORS = [
    ("chung", "Khối kiến thức chung", 0),
    ("TH",    "Toán học",             1),
    ("THTN",  "Toán học Tài năng",    2),
    ("TT",    "Toán Tin",             3),
    ("KHMT",  "Khoa học máy tính",    4),
    ("KHDL",  "Khoa học dữ liệu",     5),
]
MAJOR_ORDER = {short: i for i, (short, _n, _s) in enumerate(MAJORS)}
VALID_MAJORS = set(MAJOR_ORDER)

# Mã lớp: 2-4 chữ in hoa + 3-4 chữ số + (tuỳ chọn) 1 hậu tố chữ, ví dụ MAT3550E.
CODE_RE = re.compile(r"^[A-Z]{2,4}\d{3,4}[A-Z]?$")


def split_row(line):
    """Tách một dòng bảng markdown '| a | b | c |' thành ['a', 'b', 'c']."""
    return [c.strip() for c in line.strip().strip("|").split("|")]


def is_separator_cells(cells):
    """Dòng phân cách kiểu |---| hoặc |:--:| : mọi ô chỉ gồm '-', ':' (và trống)."""
    return bool(cells) and all(re.fullmatch(r"[-:]*", c) is not None for c in cells)


def collect_pairs():
    """Đọc doc -> danh sách cặp (code, major) đã sắp thứ tự và loại trùng.

    Trả về (pairs, courses, unknown):
      - pairs   : list[(code, major)] theo thứ tự mã lớp xuất hiện, major theo MAJOR_ORDER.
      - courses : số mã lớp phân biệt đã xử lý.
      - unknown : list[(code, token)] các nhãn ngành không hợp lệ (để cảnh báo).
    """
    pairs = []
    seen = set()
    courses = 0
    unknown = []

    for line in DOC_FILE.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = split_row(line)
        if not cells:
            continue
        code = cells[0]
        if code == "Mã lớp" or is_separator_cells(cells):
            continue
        if not CODE_RE.match(code):
            continue

        nganh = cells[3] if len(cells) > 3 else ""
        majors = [m.strip() for m in nganh.split(",") if m.strip()]
        # Sắp theo thứ tự cố định, loại nhãn lạ (nhưng vẫn ghi nhận để cảnh báo).
        valid = []
        for m in majors:
            if m in VALID_MAJORS:
                if m not in valid:
                    valid.append(m)
            else:
                unknown.append((code, m))
        valid.sort(key=lambda m: MAJOR_ORDER[m])

        courses += 1
        for m in valid:
            key = (code, m)
            if key not in seen:
                seen.add(key)
                pairs.append(key)

    return pairs, courses, unknown


def majors_seed_sql():
    rows = ",\n".join(
        f"  ('{short}', '{name}', {order})" for short, name, order in MAJORS
    )
    return (
        "-- (a) Bảng tra cứu ngành (giống bảng faculties)\n"
        "CREATE TABLE IF NOT EXISTS majors (\n"
        "  id         TEXT PRIMARY KEY,\n"
        "  name       TEXT NOT NULL,\n"
        "  sort_order INTEGER NOT NULL DEFAULT 99\n"
        ");\n\n"
        "INSERT INTO majors (id, name, sort_order) VALUES\n"
        f"{rows}\n"
        "ON CONFLICT (id) DO NOTHING;\n"
    )


DDL_TABLES = """\
-- (b) Bảng nối nhiều-nhiều course <-> major (giống course_tags)
-- Không GRANT/RLS: local dùng plain Postgres, backend nối bằng user postgres,
-- phân quyền do tầng app lo (giống local_001_schema.sql, khác 001_schema Supabase).
CREATE TABLE IF NOT EXISTS course_majors (
  course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
  major     TEXT NOT NULL REFERENCES majors(id),
  PRIMARY KEY (course_id, major)
);
CREATE INDEX IF NOT EXISTS course_majors_major_idx ON course_majors (major);
"""


def data_sql(pairs):
    # Gom các cặp cùng mã lớp trên một dòng cho gọn/dễ đọc.
    by_code = {}
    order = []
    for code, major in pairs:
        if code not in by_code:
            by_code[code] = []
            order.append(code)
        by_code[code].append(major)

    lines = []
    for code in order:
        tuples = ", ".join(f"('{code}','{m}')" for m in by_code[code])
        lines.append(f"  {tuples}")
    values = ",\n".join(lines)

    return (
        "-- (c) Dữ liệu ngành sinh tự động từ curriculum/kct_toan/KCT_MIM_v2.md.\n"
        "-- JOIN theo courses.code (business key duy nhất): resolve đúng courses.id\n"
        "-- kể cả khi id là slug cũ, và tự bỏ qua mã không tồn tại (an toàn FK).\n"
        "INSERT INTO course_majors (course_id, major)\n"
        "SELECT c.id, v.major\n"
        "FROM (VALUES\n"
        f"{values}\n"
        ") AS v(code, major)\n"
        "JOIN courses c ON c.code = v.code\n"
        "ON CONFLICT DO NOTHING;\n"
    )


def build_migration(pairs):
    header = (
        "-- Migration 028: Gán NGÀNH (major) cho môn học\n"
        "-- ĐƯỢC SINH TỰ ĐỘNG bởi gen_course_majors_migration.py từ curriculum/kct_toan/KCT_MIM_v2.md.\n"
        "-- Đừng sửa tay: chạy lại script để cập nhật. Muốn đổi mapping đã áp DB thì\n"
        "-- tạo migration số mới (local_029...), vì migrate.py chỉ chạy mỗi file 1 lần.\n"
    )
    return (
        header
        + "\n"
        + majors_seed_sql()
        + "\n"
        + DDL_TABLES
        + "\n"
        + data_sql(pairs)
    )


def main():
    pairs, courses, unknown = collect_pairs()
    OUT_FILE.write_text(build_migration(pairs), encoding="utf-8")

    counts = {short: 0 for short, _n, _s in MAJORS}
    for _code, major in pairs:
        counts[major] += 1

    print(f"Đã ghi: {OUT_FILE}")
    print(f"- Số mã lớp đã xử lý: {courses}")
    print(f"- Tổng số cặp (course, major): {len(pairs)}")
    for short, name, _s in MAJORS:
        print(f"    {short:5} ({name}): {counts[short]} môn")
    if unknown:
        print(f"- CẢNH BÁO: {len(unknown)} nhãn ngành không hợp lệ:")
        for code, token in unknown:
            print(f"    {code}: '{token}'")
    else:
        print("- Mọi nhãn ngành đều hợp lệ. ✓")


if __name__ == "__main__":
    main()
