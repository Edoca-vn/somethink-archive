# -*- coding: utf-8 -*-
"""Quyết định riêng của đơn vị sinh-hoc (khoa sinh-hoc, migration 083): SH, CNSH, SDH.

Mọi số dưới đây đã đếm lại độc lập từ 3 file curriculum/hus_web/sinh-hoc/*/03_khung_chuong_trinh.md
(SH 95 + CNSH 104 + SDH 81 dòng học phần, 204 mã); lý do từng quyết định ở DECISIONS.md cùng thư mục.
"""

# Khóa số liệu.
EXPECTED_MAJORS = 3
EXPECTED_ROWS = 280
EXPECTED_CODES = 204
EXPECTED_FILE_DUPLICATES = 1   # BIO1136 lặp ở nhóm V.2.2 và V.2.3 của CNSH
EXPECTED_EXISTING = 32         # 26 khoa chung + 5 khoa Hóa + 1 khoa Toán
EXPECTED_NEW_OWN = 168
EXPECTED_SHARED = 3            # CHE1080 (chủ vat-ly), CHE1057 + CHE1081 (chủ sinh-hoc)
EXPECTED_NEW_CHUNG = 1         # INM1001 Tin học cơ sở (mã bản PDF của Sinh dược học)
EXPECTED_LINKS = 240
EXPECTED_SAME_NAME_SETS = 29
EXPECTED_NEW_GROUPS = 27
EXPECTED_SUFFIXED = 54
EXPECTED_CROSS_JOINS = 2       # CHE1021 -> g-hoa-thuc-tap-hoa-hoc-phan-tich, INM1001 -> g-thcs
EXPECTED_MOVES = 0
EXPECTED_UNJOINED = 9

# Không có luật chính tả riêng, không đổi tên, không đổi số TC, không đổi slug nhóm: các luật chung đã quyết
# hết (check: Cần quyết định 0). "Proteomic"/"Proteomics", "Virus"/"Virut" giữ như bản in (mặc định thận
# trọng) — xem mục Cần anh/chị quyết của DECISIONS.md.
SPELLING_FIXES = []
NAME_OVERRIDES = {}
CREDIT_OVERRIDES = {}
GROUP_OVERRIDES = {}
