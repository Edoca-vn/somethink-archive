# -*- coding: utf-8 -*-
"""Đơn vị hoa-web (khoa hoa-hoc, migration 081, bổ sung): thêm 19 mã CHE có trên khung web mà DB chưa có.

Số liệu đã đếm lại độc lập từ 3 file curriculum/hus_web/hoa-hoc/<ngành>/03_khung_chuong_trinh.md
(dòng có mã ở cột 2: HH 101, CNHH 106, HD 80) và baseline.json. Lý do từng quyết định: DECISIONS.md.
"""

# Khóa số liệu.
EXPECTED_MAJORS = 3            # HH, CNHH, HD
EXPECTED_ROWS = 287            # 101 + 106 + 80 dòng học phần
EXPECTED_CODES = 188           # mã khác nhau
EXPECTED_FILE_DUPLICATES = 0
EXPECTED_EXISTING = 169        # mã đã có trong baseline (đơn vị bổ sung không ghi gì cho chúng)
EXPECTED_NEW_OWN = 19          # CHE1077E, CHE1082E, CHE1088E, CHE1091E, CHE1132, CHE1201-CHE1212, CHE2058E, CHE3314
EXPECTED_SHARED = 0
EXPECTED_NEW_CHUNG = 0
EXPECTED_LINKS = 21            # 18 mã một ngành + CHE1132 ở 3 ngành
EXPECTED_SAME_NAME_SETS = 6    # 5 mã E + CHE1132 trùng tên trần môn có sẵn
EXPECTED_NEW_GROUPS = 3        # Hóa học vô cơ 1, Các phương pháp phân tích hiện đại, Hóa dược đại cương
EXPECTED_SUFFIXED = 6          # cả 6 mã mới trong tập cùng tên (môn có sẵn giữ tên trần)
EXPECTED_CROSS_JOINS = 0       # mọi nhóm liên quan chỉ có thành viên khoa hoa-hoc
EXPECTED_MOVES = 3             # CHE1077, CHE1088, CHE2058: NULL -> nhóm mới
EXPECTED_UNJOINED = 0

# Không cần đổi tên, đổi số TC hay đổi slug nhóm: luật chung quyết hết.
SPELLING_FIXES = [
    # CHE1211 in "Nhiện liệu sạch" (tên Anh "Clean fuel"): lỗi chữ trên web, sửa theo duyệt ngày 10/10/2026.
    (r"\bNhiện liệu\b", "Nhiên liệu"),
]
NAME_OVERRIDES = {}
CREDIT_OVERRIDES = {}
GROUP_OVERRIDES = {}
