#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sinh lại khung chương trình MIM có thêm cột "Ngành".

- Đọc Khung_chuong_trinh_MIM.md (bản tổng hợp mọi môn của 5 ngành).
- Đối chiếu MÃ LỚP (cột đầu tiên của mỗi dòng bảng) với 5 file khung chương
  trình từng ngành để xác định mỗi môn thuộc (những) ngành nào.
- Phần I của MIM là khối kiến thức chung/theo lĩnh vực -> mọi môn nhận "chung".
- Ghi kết quả ra KCT_MIM_v2.md (thêm chú thích + cột Ngành).

Chạy:  python gen_kct_mim_v2.py   (đứng trong thư mục curriculum/kct_toan/)
"""

import re
import sys
from pathlib import Path

# Console Windows mặc định là cp1252, không in được tiếng Việt -> ép UTF-8.
try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:  # Python < 3.7
    pass

DOC_DIR = Path(__file__).resolve().parent

MIM_FILE = DOC_DIR / "Khung_chuong_trinh_MIM.md"
OUT_FILE = DOC_DIR / "KCT_MIM_v2.md"

# Mã ngành viết tắt -> (tên đầy đủ, tên file khung chương trình). Thứ tự ở đây
# cũng là thứ tự hiển thị cố định trong cột Ngành.
MAJORS = [
    ("TH",   "Toán học",             "Khung_chuong_trinh_Toan_hoc.md"),
    ("THTN", "Toán học Tài năng",    "Khung_chuong_trinh_Toan_hoc_tai_nang.md"),
    ("TT",   "Toán Tin",             "Khung_chuong_trinh_Toan_Tin.md"),
    ("KHMT", "Khoa học máy tính",    "Khung_chuong_trinh_KHMT.md"),
    ("KHDL", "Khoa học dữ liệu",     "Khung_chuong_trinh_Khoa_hoc_du_lieu.md"),
]

# Mã lớp: 2-4 chữ in hoa + 3-4 chữ số + (tuỳ chọn) 1 hậu tố chữ, ví dụ MAT3550E.
CODE_RE = re.compile(r"^[A-Z]{2,4}\d{3,4}[A-Z]?$")

# Số La Mã ở đầu tiêu đề "## I.", "## II.", ...
HEADING_RE = re.compile(r"^##\s+([IVXLCDM]+)\.")


def split_row(line):
    """Tách một dòng bảng markdown '| a | b | c |' thành ['a', 'b', 'c']."""
    return [c.strip() for c in line.strip().strip("|").split("|")]


def is_separator_cells(cells):
    """Dòng phân cách kiểu |---| hoặc |:--:| : mọi ô chỉ gồm '-', ':' (và trống)."""
    return bool(cells) and all(re.fullmatch(r"[-:]*", c) is not None for c in cells)


def collect_codes(md_path):
    """Trả về set các mã lớp xuất hiện trong một file khung chương trình."""
    codes = set()
    for line in md_path.read_text(encoding="utf-8").splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = split_row(line)
        if not cells:
            continue
        first = cells[0]
        if first == "Mã lớp" or is_separator_cells(cells):
            continue
        if CODE_RE.match(first):
            codes.add(first)
    return codes


def build_code_to_majors():
    """{ mã lớp -> [mã ngành, ...] } theo đúng thứ tự trong MAJORS."""
    per_major = {}
    for short, _full, fname in MAJORS:
        per_major[short] = collect_codes(DOC_DIR / fname)

    mapping = {}
    for short, _full, _fname in MAJORS:
        for code in per_major[short]:
            mapping.setdefault(code, [])
            if short not in mapping[code]:
                mapping[code].append(short)
    # Đảm bảo thứ tự hiển thị cố định.
    order = {short: i for i, (short, _f, _n) in enumerate(MAJORS)}
    for code in mapping:
        mapping[code].sort(key=lambda s: order[s])
    return mapping, per_major


def legend_block():
    parts = [f"`{short}` = {full}" for short, full, _f in MAJORS]
    parts.append("`chung` = khối kiến thức chung/theo lĩnh vực")
    return (
        "> **Chú thích cột Ngành:** "
        + " · ".join(parts)
        + "\n>\n"
        + "> Một môn có thể thuộc nhiều ngành (các mã ngăn cách bằng dấu phẩy). "
        + "File này được sinh tự động bởi `gen_kct_mim_v2.py`.\n"
    )


def transform():
    mapping, per_major = build_code_to_majors()

    lines = MIM_FILE.read_text(encoding="utf-8").splitlines()
    out_lines = []

    current_roman = None      # số La Mã của phần "##" hiện tại
    legend_inserted = False
    processed = 0             # số môn ở phần II+ đã xử lý
    chung_count = 0           # số môn phần I -> chung
    counts = {short: 0 for short, _f, _n in MAJORS}
    unmatched = []            # (mã, tên) không khớp ngành nào

    for line in lines:
        stripped = line.strip()

        # Chèn chú thích ngay sau khối comment '#' đầu file (trước tiêu đề '##' đầu tiên).
        if not legend_inserted and HEADING_RE.match(line):
            out_lines.append(legend_block())
            legend_inserted = True

        # Tiêu đề cấp 2 -> cập nhật phần hiện tại, giữ nguyên dòng.
        m = HEADING_RE.match(line)
        if m:
            current_roman = m.group(1)
            out_lines.append(line)
            continue

        # Dòng không phải bảng -> giữ nguyên.
        if not stripped.startswith("|"):
            out_lines.append(line)
            continue

        cells = split_row(line)

        # Dòng header của bảng.
        if cells and cells[0] == "Mã lớp":
            out_lines.append(line.rstrip() + " Ngành |")
            continue

        # Dòng phân cách.
        if is_separator_cells(cells):
            out_lines.append(line.rstrip() + "-------|")
            continue

        # Dòng dữ liệu.
        code = cells[0] if cells else ""
        if current_roman == "I":
            nganh = "chung"
            chung_count += 1
        else:
            majors = mapping.get(code, [])
            if majors:
                nganh = ", ".join(majors)
                for s in majors:
                    counts[s] += 1
            else:
                nganh = "?"
                name = cells[1] if len(cells) > 1 else ""
                unmatched.append((code, name))
            processed += 1

        out_lines.append(line.rstrip() + f" {nganh} |")

    OUT_FILE.write_text("\n".join(out_lines) + "\n", encoding="utf-8")

    # ---- Tóm tắt ra console ----
    print(f"Đã ghi: {OUT_FILE}")
    print(f"- Môn phần I (chung): {chung_count}")
    print(f"- Môn phần II+ đã đối chiếu: {processed}")
    for short, full, _f in MAJORS:
        print(f"    {short:5} ({full}): {counts[short]} môn  "
              f"[tổng trong file ngành: {len(per_major[short])}]")
    if unmatched:
        print(f"- CẢNH BÁO: {len(unmatched)} mã không khớp ngành nào:")
        for code, name in unmatched:
            print(f"    {code}  {name}")
    else:
        print("- Tất cả mã ở phần II+ đều khớp ít nhất một ngành. ✓")


if __name__ == "__main__":
    transform()
