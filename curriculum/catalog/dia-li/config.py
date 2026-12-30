# -*- coding: utf-8 -*-
"""Quyết định riêng đơn vị dia-li (khoa Địa lí, migration 086). Luật chung: ../README.md, ../decisions.py.

Mọi số dưới đây đã đếm lại độc lập từ 4 file khung curriculum/hus_web/dia-li/*/03_khung_chuong_trinh.md
(95 + 82 + 82 + 86 dòng học phần) và từ baseline.json, rồi so khớp với `check dia-li`.
"""

# Khóa số liệu.
EXPECTED_MAJORS = 4            # DLTN, KHTTDKG, QLDD, QLPTDT
EXPECTED_ROWS = 345            # 95 (DLTN) + 82 (KHTTDKG) + 82 (QLDD) + 86 (QLPTDT)
EXPECTED_CODES = 215
EXPECTED_FILE_DUPLICATES = 0
EXPECTED_EXISTING = 25         # 22 môn khối chung + MAT1090, MAT1091, MAT1101
EXPECTED_NEW_OWN = 187
EXPECTED_SHARED = 3            # CHE1080 (chủ vat-ly), EVS1110 (chủ moi-truong), GLO3111 (chủ dia-li)
EXPECTED_NEW_CHUNG = 0
EXPECTED_LINKS = 279           # 22 cặp ngành `chung` + 257 cặp ngành của khoa
EXPECTED_SAME_NAME_SETS = 16
EXPECTED_NEW_GROUPS = 16
EXPECTED_SUFFIXED = 29
EXPECTED_CROSS_JOINS = 1       # MAT1192 -> g-gt2
EXPECTED_MOVES = 0
EXPECTED_UNJOINED = 13

SPELLING_FIXES = [
    # GEO1251 in "Quản l\u200eý xây dựng đô thị": ký tự ẩn U+200E (LRM) chen giữa "l" và "ý" làm parser tách
    # token "l"/"i"; bỏ ký tự ẩn, chữ hiển thị không đổi. Trúng đúng 1 tên trong mọi file khung.
    (r"\u200e", ""),
    # GEO1139 in "\u0110i\u1ea1 m\u1ea1o v\u00e0 \u0111\u1ecba ch\u1ea5t bi\u1ec3n": \u0111\u1eb7t d\u1ea5u sai, s\u1eeda theo duy\u1ec7t ng\u00e0y 10/10/2026. Tr\u00fang \u0111\u00fang 1 t\u00ean.
    (r"\b\u0110i\u1ea1\b", "\u0110\u1ecba"),
]
