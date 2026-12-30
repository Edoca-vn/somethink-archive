# -*- coding: utf-8 -*-
"""Quyết định riêng đơn vị moi-truong (khoa moi-truong, migration 085). Luật chung: ../README.md.

Mọi số EXPECTED_* đã đếm lại độc lập từ 4 file curriculum/hus_web/moi-truong/<ngành>/03_khung_chuong_trinh.md
+ baseline.json (không dùng gen_catalog.py), khớp số `check moi-truong` in ra. Biên bản: DECISIONS.md.
"""

# Khóa số liệu.
EXPECTED_MAJORS = 4             # KHMTR, CNKTMT, KHCNTP, MTSKAT
EXPECTED_ROWS = 382             # 116 + 95 + 76 + 95 dòng học phần (kể cả dòng G304E đã sửa mã)
EXPECTED_CODES = 264            # mã khác nhau sau khi sửa G304E -> EVS3402E
EXPECTED_FILE_DUPLICATES = 0    # không file nào in một mã hai lần
EXPECTED_EXISTING = 28          # 22 mã khối I/II + MAT1090, MAT1091, MAT1092, MAT1101, PHY1100, PHY1103
EXPECTED_NEW_OWN = 232          # mã mới của khoa moi-truong
EXPECTED_SHARED = 4             # CHE1057, CHE1080, CHE1081, EVS1110
EXPECTED_NEW_CHUNG = 0          # không có mã mới ở khối I/II
EXPECTED_LINKS = 316            # 22 cặp `chung` + 94 KHMTR + 73 CNKTMT + 54 KHCNTP + 73 MTSKAT
EXPECTED_SAME_NAME_SETS = 20    # tập cùng tên trong tab có mã do đơn vị này chạm tới
EXPECTED_NEW_GROUPS = 19        # nhóm g-mt-* mới
EXPECTED_SUFFIXED = 38          # tên mang hậu tố ngành
EXPECTED_CROSS_JOINS = 1        # MAT1090E -> g-dstt (nhóm nền)
EXPECTED_MOVES = 1              # PHY1100: NULL -> g-mt-co-nhiet
EXPECTED_UNJOINED = 17          # tên trần trùng môn ngoài tab, cố ý không nối

# Không cần ghi đè nào: `check` không còn việc cần quyết định, không lệch TC, slug nhóm tự sinh không đụng nhóm có
# sẵn. Lỗi chữ/viết hoa nghi ngờ được giữ như bản in và ghi ở DECISIONS.md mục "Cần anh/chị quyết".
SPELLING_FIXES = []
NAME_OVERRIDES = {}
CREDIT_OVERRIDES = {}
GROUP_OVERRIDES = {}
