# -*- coding: utf-8 -*-
"""Quyết định riêng của đơn vị kttv-hd (khoa Khí tượng Thủy văn và Hải dương học, migration 084).

Số liệu đếm lại độc lập từ 3 file khung curriculum/hus_web/kttv-hd/*/03_khung_chuong_trinh.md (KTKHH 65 dòng,
HDH 64, TNMTN 81) và baseline.json, khớp số `check` in ra. Không cần override nào: check không còn việc cần quyết
định; các trường hợp phân vân ghi ở DECISIONS.md, mục "Cần anh/chị quyết".
"""

# Khóa số liệu.
EXPECTED_MAJORS = 3            # KTKHH, HDH, TNMTN
EXPECTED_ROWS = 210            # 65 + 64 + 81 dòng học phần
EXPECTED_CODES = 134           # mã khác nhau
EXPECTED_FILE_DUPLICATES = 0   # không mã nào lặp trong cùng một file
EXPECTED_EXISTING = 28         # 22 mã khối I/II + MAT1090, MAT1091, MAT1092, MAT1101, MAT2318, PHY1100
EXPECTED_NEW_OWN = 105         # 104 mã HMO + EVS2302
EXPECTED_SHARED = 1            # CHE1080 (chủ vat-ly)
EXPECTED_NEW_CHUNG = 0
EXPECTED_LINKS = 166           # 22 cặp ngành chung + 43 KTKHH + 42 HDH + 59 TNMTN
EXPECTED_SAME_NAME_SETS = 3    # Khóa luận tốt nghiệp, Niên luận, Thực tập nghiệp vụ
EXPECTED_NEW_GROUPS = 3
EXPECTED_SUFFIXED = 7          # 3 + 2 + 2 mã, mỗi mã chỉ ở một ngành nên hòa -> mọi mã mang hậu tố
EXPECTED_CROSS_JOINS = 0
EXPECTED_MOVES = 0
EXPECTED_UNJOINED = 15
