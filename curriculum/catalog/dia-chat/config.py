# -*- coding: utf-8 -*-
"""Quyết định riêng của đơn vị dia-chat (khoa dia-chat, migration 087). Luật chung: ../README.md."""

# Khóa số liệu: đã đếm lại độc lập từ 2 file khung (đọc bảng chính, không dùng gen_catalog/check_kct).
EXPECTED_MAJORS = 2            # DCH, QLTNMT
EXPECTED_ROWS = 189            # 101 (Địa chất học) + 88 (Quản lý TN&MT), kể cả 7 FLF và dòng lặp
EXPECTED_CODES = 141           # mã khác nhau
EXPECTED_FILE_DUPLICATES = 7   # DCH: GLO3253, GLO2023, GLO3076 x1, GLO2209 x2; QLTNMT: GLO2209 x2
EXPECTED_EXISTING = 26         # 22 mã khối I/II + MAT1091, MAT1090, PHY1100, PHY1103
EXPECTED_NEW_OWN = 113         # mã mới thuộc khoa dia-chat
EXPECTED_SHARED = 2            # CHE1080 (chủ vat-ly), GLO3111 (chủ dia-li)
EXPECTED_NEW_CHUNG = 0         # không có mã mới ở khối I/II
EXPECTED_LINKS = 160           # 22 cặp ngành chung + 74 (DCH) + 64 (QLTNMT)
EXPECTED_SAME_NAME_SETS = 1    # Tai biến thiên nhiên: GLO2037, GLO2068
EXPECTED_NEW_GROUPS = 1        # g-dc-tai-bien-thien-nhien
EXPECTED_SUFFIXED = 2          # GLO2037, GLO2068 (hòa 1 ngành - 1 ngành nên cả hai mang hậu tố)
EXPECTED_CROSS_JOINS = 0       # không tên nào trùng nhóm nền
EXPECTED_MOVES = 0             # không mã có sẵn nào đổi nhóm
EXPECTED_UNJOINED = 16         # tên trần trùng môn ngoài tab, cố ý không nối (xem DECISIONS.md)

# Không cần luật chính tả riêng: nguồn không có lỗi chữ nào ngoài luật chung (luật chung trúng 0 tên ở đơn vị này).
SPELLING_FIXES = []
# Không có tên trùng cần đổi tay: luật hậu tố tự phân biệt được tập duy nhất.
NAME_OVERRIDES = {}
# Không có lệch số TC trong khung.
CREDIT_OVERRIDES = {}
# Slug tự sinh g-dc-tai-bien-thien-nhien dùng được, không cần đặt lại.
GROUP_OVERRIDES = {}
