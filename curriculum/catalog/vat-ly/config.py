# -*- coding: utf-8 -*-
"""Quyết định riêng của đơn vị vat-ly (khoa Vật lí, migration 082). Luật chung: ../README.md."""

# Khóa số liệu: đếm lại độc lập từ 5 file khung + baseline.json, khớp số `check vat-ly` in ra.
EXPECTED_MAJORS = 5            # VLH, KHVL, CNKTHN, KTDTTH, CNBD
EXPECTED_ROWS = 460            # 120 + 99 + 67 + 98 + 76 dòng học phần
EXPECTED_CODES = 238           # mã khác nhau
EXPECTED_FILE_DUPLICATES = 4   # KHVL: PHY1340 x3, PHY3707 x2, PHY3713 x2
EXPECTED_EXISTING = 22         # đều là môn khối I/II của khoa chung
EXPECTED_NEW_OWN = 215         # mã mới thuộc khoa vat-ly
EXPECTED_SHARED = 1            # CHE1080 (chủ: vat-ly)
EXPECTED_NEW_CHUNG = 0
EXPECTED_LINKS = 380
EXPECTED_SAME_NAME_SETS = 6
EXPECTED_NEW_GROUPS = 6
EXPECTED_SUFFIXED = 10
EXPECTED_CROSS_JOINS = 5       # PHY1106, PHY1107, PHY1108, PHY1109, PHY1303 vào nhóm nền
EXPECTED_MOVES = 1             # PHY3201 NULL -> g-vl-co-hoc-luong-tu
EXPECTED_UNJOINED = 14

# Không cần luật chính tả riêng, không đổi tên, không đổi số TC, không đổi slug nhóm:
# luật chung quyết được mọi trường hợp của đơn vị (check: Cần quyết định 0).
SPELLING_FIXES = []
NAME_OVERRIDES = {}
CREDIT_OVERRIDES = {}
GROUP_OVERRIDES = {}
