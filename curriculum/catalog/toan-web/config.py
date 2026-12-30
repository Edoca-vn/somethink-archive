# -*- coding: utf-8 -*-
"""Đơn vị toan-web (khoa toan-co-tin, migration 080, bổ sung): chỉ thêm MAT3382 cho ngành KHDL.

Số liệu đã đếm lại độc lập từ 4 file curriculum/hus_web/toan-co-tin/<ngành>/03_khung_chuong_trinh.md
(dòng có mã ở cột 2: TH 96, TT 69, KHMT 67, KHDL 65) và baseline.json. Lý do từng quyết định: DECISIONS.md.
"""

# Khóa số liệu.
EXPECTED_MAJORS = 4            # TH, TT, KHMT, KHDL
EXPECTED_ROWS = 297            # 96 + 69 + 67 + 65 dòng học phần
EXPECTED_CODES = 174           # mã khác nhau
EXPECTED_FILE_DUPLICATES = 7   # 6 dòng lặp ở TH, 1 ở TT (MAT3323)
EXPECTED_EXISTING = 173        # mã đã có trong baseline (đơn vị bổ sung không ghi gì cho chúng)
EXPECTED_NEW_OWN = 1           # MAT3382
EXPECTED_SHARED = 0
EXPECTED_NEW_CHUNG = 0
EXPECTED_LINKS = 1             # (MAT3382, KHDL)
EXPECTED_SAME_NAME_SETS = 1    # MAT3382 + MAT3583 "Lập trình cho Khoa học dữ liệu"
EXPECTED_NEW_GROUPS = 0
EXPECTED_SUFFIXED = 1          # MAT3382 -> "Lập trình cho Khoa học dữ liệu (KHDL)"
EXPECTED_CROSS_JOINS = 0       # g-lt-python chỉ có thành viên khoa toan-co-tin
EXPECTED_MOVES = 0
EXPECTED_UNJOINED = 0

# Không cần luật chính tả riêng, đổi tên, đổi số TC hay đổi slug nhóm: luật chung quyết hết.
SPELLING_FIXES = []
NAME_OVERRIDES = {}
CREDIT_OVERRIDES = {}
GROUP_OVERRIDES = {}
