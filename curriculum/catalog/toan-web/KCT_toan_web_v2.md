# Tổng hợp các môn học cần insert vào database
# Khoa Toán - Cơ - Tin học (`toan-co-tin`), đơn vị `toan-web`, migration 080 — đơn vị bổ sung: chỉ thêm mã mới và ngành của chính các mã đó
# 4 ngành: Toán học, Toán Tin, Khoa học máy tính, Khoa học dữ liệu

> **Chú thích cột Ngành:** `TH` = Toán học · `TT` = Toán Tin · `KHMT` = Khoa học máy tính · `KHDL` = Khoa học dữ liệu · `chung` = khối kiến thức chung/theo lĩnh vực
>
> **Khoa phụ trách** chỉ ghi khi khác `toan-co-tin`. **Trạng thái:** `mới` = chèn mới vào khoa này; `có sẵn` = đã có trong DB, giữ nguyên tên, khoa, id, số TC (chỉ thêm ngành và nhóm); `nhiều đơn vị` = mã mới dùng ở nhiều đơn vị, khoa phụ trách là đơn vị số migration nhỏ nhất, mọi đơn vị chèn cùng một dòng; `khối chung` = mã mới ở khối I/II, khoa `chung`.
>
> File này được sinh tự động bởi `curriculum/catalog/gen_catalog.py merge toan-web` từ các file `curriculum/hus_web/toan-co-tin/<ngành>/03_khung_chuong_trinh.md`, `baseline.json`, `decisions.py` và `toan-web/config.py`; đừng sửa tay.

## I. Khối kiến thức chung & theo lĩnh vực

| Mã lớp | Tên môn | Số TC | Ngành | Khoa phụ trách | Trạng thái |
|--------|---------|:-----:|-------|----------------|------------|

## II. Môn theo ngành

| Mã lớp | Tên môn | Số TC | Ngành | Khoa phụ trách | Trạng thái |
|--------|---------|:-----:|-------|----------------|------------|
| MAT3382 | Lập trình cho Khoa học dữ liệu (KHDL) | 2 | KHDL |  | mới |

## III. Nhóm dùng chung tài liệu

Mỗi dòng là một `sync_group` mà migration này thêm thành viên. Cột Mã trong tab khoa: mọi mã cùng tên trần trong tab khoa (gồm mã có sẵn, mã khoa khác, mã khối chung). Cột cuối: thành viên có sẵn khác của nhóm, giữ nguyên tên và khoa.

| Nhóm | Tên môn | Loại | Mã trong tab khoa | Mã khác cùng nhóm |
|------|---------|------|-------------------|-------------------|
| g-lt-python | Lập trình cho Khoa học dữ liệu | có sẵn | MAT3382, MAT3583 | MAT2318 |

## Ghi chú

- **Luật:** một mã = một môn, id = mã viết thường. Khối I/II chỉ gắn ngành `chung`. Tên môn có sẵn, mã nhiều đơn vị, mã khối chung không đổi và không mang hậu tố. Trong tab khoa (môn của khoa ∪ môn gắn ngành của khoa ∪ mọi môn khoa `chung`), các mã cùng tên trần là một nhóm; mã mới của khoa dùng ở nhiều ngành nhất giữ tên trần, các mã còn lại mang hậu tố ngành (hòa, hoặc đã có môn cố định mang tên trần, thì mọi mã mới đều mang hậu tố). Chỉ nối liên khoa qua nhóm nền (decisions.BASE_GROUPS).
- **Tên mang hậu tố** (1):
  - MAT3382: Lập trình cho Khoa học dữ liệu (KHDL)
- **Chính tả** (5):
  - `\bhoá\b` -> `hóa`: 2 tên
  - `\bKhoá\b` -> `Khóa`: 1 tên
  - `\bKĩ\b` -> `Kỹ`: 2 tên
  - `\bLí\b` -> `Lý`: 1 tên
  - `\blí\b` -> `lý`: 7 tên
- **Lệch số TC so với DB (mã có sẵn giữ số cũ)** (1):
  - MAT2406 Thống kê ứng dụng: DB 3, khung 4
- **Mã có sẵn không đổi:** 173 mã của khung đã có trong DB, đơn vị bổ sung không ghi gì cho chúng.
