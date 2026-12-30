# Tổng hợp các môn học cần insert vào database
# Khoa Hóa học (`hoa-hoc`), đơn vị `hoa-web`, migration 081 — đơn vị bổ sung: chỉ thêm mã mới và ngành của chính các mã đó
# 3 ngành: Hóa học, Công nghệ kỹ thuật hóa học, Hóa dược

> **Chú thích cột Ngành:** `HH` = Hóa học · `CNHH` = Công nghệ kỹ thuật hóa học · `HD` = Hóa dược · `chung` = khối kiến thức chung/theo lĩnh vực
>
> **Khoa phụ trách** chỉ ghi khi khác `hoa-hoc`. **Trạng thái:** `mới` = chèn mới vào khoa này; `có sẵn` = đã có trong DB, giữ nguyên tên, khoa, id, số TC (chỉ thêm ngành và nhóm); `nhiều đơn vị` = mã mới dùng ở nhiều đơn vị, khoa phụ trách là đơn vị số migration nhỏ nhất, mọi đơn vị chèn cùng một dòng; `khối chung` = mã mới ở khối I/II, khoa `chung`.
>
> File này được sinh tự động bởi `curriculum/catalog/gen_catalog.py merge hoa-web` từ các file `curriculum/hus_web/hoa-hoc/<ngành>/03_khung_chuong_trinh.md`, `baseline.json`, `decisions.py` và `hoa-web/config.py`; đừng sửa tay.

## I. Khối kiến thức chung & theo lĩnh vực

| Mã lớp | Tên môn | Số TC | Ngành | Khoa phụ trách | Trạng thái |
|--------|---------|:-----:|-------|----------------|------------|

## II. Môn theo ngành

| Mã lớp | Tên môn | Số TC | Ngành | Khoa phụ trách | Trạng thái |
|--------|---------|:-----:|-------|----------------|------------|
| CHE1077E | Hóa học vô cơ 1 (Hóa học) | 3 | HH |  | mới |
| CHE1082E | Cơ sở hóa học phân tích (Hóa học) | 3 | HH |  | mới |
| CHE1088E | Các phương pháp phân tích hiện đại (Hóa học) | 3 | HH |  | mới |
| CHE1091E | Hóa kỹ thuật (Hóa học) | 3 | HH |  | mới |
| CHE1132 | Hóa học đại cương 2 (Hóa học, CNKT Hóa học, Hóa dược) | 4 | HH, CNHH, HD |  | mới |
| CHE1201 | Các chương chọn lọc trong Kỹ thuật tách chất | 3 | CNHH |  | mới |
| CHE1202 | Ứng dụng và tính toán trong thủy khí | 2 | CNHH |  | mới |
| CHE1203 | Các chương chọn lọc trong Truyền nhiệt và Chuyển khối | 2 | CNHH |  | mới |
| CHE1204 | Các chương chọn lọc trong kỹ thuật phản ứng Hóa học | 3 | CNHH |  | mới |
| CHE1205 | Các phương pháp đánh giá đặc trưng vật liệu | 2 | CNHH |  | mới |
| CHE1206 | Thực tập các phương pháp phân tích chỉ tiêu chất lượng môi trường | 2 | CNHH |  | mới |
| CHE1207 | Phương pháp nghiên cứu và xử lý số liệu trong Hóa môi trường | 3 | CNHH |  | mới |
| CHE1208 | Xêmina các hướng nghiên cứu chọn lọc trong Hóa môi trường | 3 | CNHH |  | mới |
| CHE1209 | Hóa học quá trình chuyển hóa sinh khối | 3 | CNHH |  | mới |
| CHE1210 | Các chương chọn lọc trong xúc tác công nghiệp | 3 | CNHH |  | mới |
| CHE1211 | Nhiên liệu sạch | 2 | CNHH |  | mới |
| CHE1212 | Các chương chọn lọc trong công nghệ Hóa dầu | 2 | CNHH |  | mới |
| CHE2058E | Hóa dược đại cương (Hóa dược) | 3 | HD |  | mới |
| CHE3314 | Bào chế | 2 | HD |  | mới |

## III. Nhóm dùng chung tài liệu

Mỗi dòng là một `sync_group` mà migration này thêm thành viên. Cột Mã trong tab khoa: mọi mã cùng tên trần trong tab khoa (gồm mã có sẵn, mã khoa khác, mã khối chung). Cột cuối: thành viên có sẵn khác của nhóm, giữ nguyên tên và khoa.

| Nhóm | Tên môn | Loại | Mã trong tab khoa | Mã khác cùng nhóm |
|------|---------|------|-------------------|-------------------|
| g-hoa-cac-phuong-phap-phan-tich-hien-dai | Các phương pháp phân tích hiện đại | mới | CHE1088, CHE1088E |  |
| g-hoa-co-so-hoa-hoc-phan-tich | Cơ sở hóa học phân tích | có sẵn | CHE1082, CHE1082E, CHE2116, CHE2116E |  |
| g-hoa-hoa-duoc-dai-cuong | Hóa dược đại cương | mới | CHE2058, CHE2058E |  |
| g-hoa-hoa-hoc-dai-cuong-2 | Hóa học đại cương 2 | có sẵn | CHE1052, CHE1095E, CHE1132 |  |
| g-hoa-hoa-hoc-vo-co-1 | Hóa học vô cơ 1 | mới | CHE1077, CHE1077E |  |
| g-hoa-hoa-ky-thuat | Hóa kỹ thuật | có sẵn | CHE1091, CHE1091E, CHE2120, CHE2120E |  |

## Ghi chú

- **Luật:** một mã = một môn, id = mã viết thường. Khối I/II chỉ gắn ngành `chung`. Tên môn có sẵn, mã nhiều đơn vị, mã khối chung không đổi và không mang hậu tố. Trong tab khoa (môn của khoa ∪ môn gắn ngành của khoa ∪ mọi môn khoa `chung`), các mã cùng tên trần là một nhóm; mã mới của khoa dùng ở nhiều ngành nhất giữ tên trần, các mã còn lại mang hậu tố ngành (hòa, hoặc đã có môn cố định mang tên trần, thì mọi mã mới đều mang hậu tố). Chỉ nối liên khoa qua nhóm nền (decisions.BASE_GROUPS).
- **Tên mang hậu tố** (6):
  - CHE1077E: Hóa học vô cơ 1 (Hóa học)
  - CHE1082E: Cơ sở hóa học phân tích (Hóa học)
  - CHE1088E: Các phương pháp phân tích hiện đại (Hóa học)
  - CHE1091E: Hóa kỹ thuật (Hóa học)
  - CHE1132: Hóa học đại cương 2 (Hóa học, CNKT Hóa học, Hóa dược)
  - CHE2058E: Hóa dược đại cương (Hóa dược)
- **Mã có sẵn đổi nhóm (NULL -> nhóm)** (3):
  - CHE1077 (id `che1077`, khoa `hoa-hoc`) Hóa học vô cơ 1 -> `g-hoa-hoa-hoc-vo-co-1`
  - CHE1088 (id `che1088`, khoa `hoa-hoc`) Các phương pháp phân tích hiện đại -> `g-hoa-cac-phuong-phap-phan-tich-hien-dai`
  - CHE2058 (id `che2058`, khoa `hoa-hoc`) Hóa dược đại cương -> `g-hoa-hoa-duoc-dai-cuong`
- **Sửa mã (decisions.CODE_FIXES; ô tiên quyết không nạp vào DB)** (2):
  - cong-nghe-ki-thuat-hoa-hoc `CHE1079E` -> `CHE1079`: 0 dòng học phần, 7 ô tiên quyết
  - cong-nghe-ki-thuat-hoa-hoc `CHE3045E` -> `CHE3045`: 0 dòng học phần, 9 ô tiên quyết
- **Chính tả** (5):
  - `\bHoá\b` -> `Hóa`: 13 tên
  - `\bhoá\b` -> `hóa`: 10 tên
  - `\bKĩ\b` -> `Kỹ`: 3 tên
  - `\bkĩ\b` -> `kỹ`: 4 tên
  - `\bNhiện liệu\b` -> `Nhiên liệu` (riêng đơn vị): 1 tên
- **Lệch số TC so với DB (mã có sẵn giữ số cũ)** (1):
  - CHE4051 Khóa luận tốt nghiệp (CLC, Hóa dược): DB 10, khung 7
- **Mã có sẵn không đổi:** 169 mã của khung đã có trong DB, đơn vị bổ sung không ghi gì cho chúng.
