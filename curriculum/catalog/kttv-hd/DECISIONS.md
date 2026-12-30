# Quyết định nạp danh mục — đơn vị kttv-hd (migration 084)

Khoa Khí tượng, Thủy văn và Hải dương học (`kttv-hd`), nạp cả khoa. Nguồn: 3 file
`curriculum/hus_web/kttv-hd/<ngành>/03_khung_chuong_trinh.md`. Config không có override nào (`check` không còn việc
cần quyết định); mọi chỗ phân vân giữ mặc định thận trọng và ghi ở mục cuối.

## Số liệu

| Mục | Số | Ghi chú |
|-----|---:|---------|
| Ngành | 3 | KTKHH, HDH, TNMTN |
| Dòng học phần | 210 | đếm lại từ file: KTKHH 65, HDH 64, TNMTN 81 |
| Mã khác nhau | 134 | đếm lại từ file: 134 |
| Lặp trong cùng file | 0 | |
| Mã có sẵn | 28 | 22 mã khối I/II + MAT1090, MAT1091, MAT1092, MAT1101, MAT2318, PHY1100 |
| Mã mới của khoa | 105 | 104 mã HMO + EVS2302 |
| Mã mới nhiều đơn vị | 1 | CHE1080 Hóa học đại cương (chủ vat-ly) |
| Mã khối chung mới | 0 | |
| Cặp (môn, ngành) | 166 | 22 cặp `chung` + 43 KTKHH + 42 HDH + 59 TNMTN |
| Tập cùng tên | 3 | |
| Nhóm mới | 3 | |
| Tên mang hậu tố | 7 | |
| Nối liên khoa | 0 | |
| Mã có sẵn đổi nhóm | 0 | |
| Ứng viên chưa nối | 15 | |

Mọi số trên đã đếm lại bằng script riêng (đọc thẳng file khung + `baseline.json`, không dùng `gen_catalog.py`),
khớp `check`. Soát 10 dòng ngẫu nhiên (`random.seed("kttv-hd")`): HMO3631, HMO1126, HMO1122, PEC1008, HUS1021,
HMO1121, HMO1140, HMO1143, HMO1181, HMO1905 — mã, tên, số TC, ngành đều khớp khung. Soát thêm cả 134 dòng của file
gộp bằng script: 0 lệch. `merge` + `sql` chạy hai lần ra file giống nhau từng byte.

## Ngành

| id | Tên | Nhãn hậu tố | sort_order | Thư mục nguồn | Mã ngoài khối I/II |
|----|-----|-------------|-----------:|---------------|-------------------:|
| KTKHH | Khí tượng và khí hậu học | Khí tượng | 20 | khi-tuong-va-khi-hau-hoc | 43 |
| HDH | Hải dương học | Hải dương học | 21 | hai-duong-hoc | 42 |
| TNMTN | Tài nguyên và môi trường nước | Tài nguyên nước | 22 | tai-nguyen-va-moi-truong-nuoc | 59 |

## Hậu tố

Cả 3 tập cùng tên đều chỉ gồm mã mới của khoa, mỗi mã chỉ ở một ngành ⇒ hòa ⇒ mọi mã mang hậu tố (luật 6):

- HMO1901: Khóa luận tốt nghiệp (Khí tượng)
- HMO1903: Khóa luận tốt nghiệp (Hải dương học)
- HMO1905: Khóa luận tốt nghiệp (Tài nguyên nước)
- HMO1150: Niên luận (Hải dương học)
- HMO3216: Niên luận (Tài nguyên nước)
- HMO1120: Thực tập nghiệp vụ (Khí tượng)
- HMO1149: Thực tập nghiệp vụ (Hải dương học)

Không có `NAME_OVERRIDES`.

## Nhóm

### Mới

- `g-kttv-khoa-luan-tot-nghiep` — Khóa luận tốt nghiệp: HMO1901, HMO1903, HMO1905 (đều 7 TC).
- `g-kttv-nien-luan` — Niên luận: HMO1150 (HDH, 3 TC), HMO3216 (TNMTN, 2 TC).
- `g-kttv-thuc-tap-nghiep-vu` — Thực tập nghiệp vụ: HMO1120 (KTKHH, 4 TC), HMO1149 (HDH, 3 TC).

### Nhập nhóm có sẵn

Không có. Các mã có sẵn chỉ được thêm ngành, giữ nhóm cũ: MAT1090 `g-dstt`, MAT1091 `g-gt1`, MAT1092 `g-gt2`,
MAT1101 `g-xstk`, MAT2318 `g-lt-python`; PHY1100 Cơ - Nhiệt vẫn không nhóm.

CHE1080 (mã nhiều đơn vị) không được migration này gán nhóm; migration 085 (moi-truong) gom nó với CHE1080E vào
`g-mt-hoa-hoc-dai-cuong` (`check all`: nhóm không mâu thuẫn giữa các đơn vị).

### Liên khoa

Không có.

## Sửa chính tả & sửa mã

- Luật chung trúng 1 tên trong đơn vị: `\bhoá\b` → `hóa` ở HMO1127 "Mô hình hoá hệ thống khí hậu" →
  "Mô hình hóa hệ thống khí hậu". Các luật chung khác: 0 tên.
- Không có luật chính tả riêng: đã grep nguồn, không còn dấu kiểu cũ (uỷ, oẻ…) trong tên môn của khoa (hai chữ
  "Khoá" chỉ nằm ở phần ghi chú dưới bảng, không phải tên môn).
- Không có `CODE_FIXES` nào liên quan đến khoa.
- Tên môn có sẵn giữ tên DB dù bản in khác chữ hoa/khoảng trắng: PEC1008 (in "Mác -Lênin"), CME1000 (in "Quốc
  phòng - An ninh"), HUS1021 (in "trái đất"), HUS1024 (in "Robotics").

## Lệch TC

- Trong khung: 0 (mỗi mã một số TC ở mọi ngành).
- So với DB (mã có sẵn): 0.

## Mã có sẵn đổi nhóm

Không có (migration không có bước (e) đổi khóa `document_chunks`).

## Ứng viên chưa nối

Trùng tên trần với môn ngoài tab, cố ý không nối (luật 8: chỉ nối qua nhóm nền):

- Hải dương học đại cương: HMO1129 ↔ HMO3600 (dia-chat) — cùng tên tiếng Anh, cùng 3 TC.
- Thủy văn đại cương: HMO2021 ↔ HMO2075 (dia-chat) — cùng tên tiếng Anh, cùng 3 TC.
- Quản lý tài nguyên và môi trường biển: HMO1154 ↔ GLO1115 (dia-chat) — cùng tên tiếng Anh, cùng 3 TC.
- Tài nguyên nước Việt Nam: HMO1181 (2 TC) ↔ GLO1109 (dia-chat, 3 TC).
- Khoa học môi trường đại cương: EVS2302 ↔ EVS1104 (moi-truong), GLO2214 (dia-chat).
- Biến đổi khí hậu: HMO3219 (2 TC) ↔ EVS1106 (moi-truong, 3 TC).
- Các phương pháp phân tích môi trường: HMO3215 (2 TC) ↔ EVS1112 (moi-truong, 3 TC).
- Hóa học môi trường nước: HMO1178 (3 TC) ↔ EVS3425 (moi-truong, 2 TC).
- Đánh giá tác động môi trường: HMO1173 ↔ EVS1114, EVS1160 (moi-truong), GEO1159 (dia-li), GLO3122 (dia-chat).
- Độc học và sức khỏe môi trường: HMO1187 ↔ EVS1115E, EVS1282 (moi-truong).
- Địa lý học: HMO1184 ↔ GEO1179 (dia-li).
- Cơ học chất lỏng: HMO1104 ↔ MAT3408 (toan-co-tin, có sẵn).
- Thực tập chuyên ngành: HMO3542 ↔ MAT3359, MAT3559 (toan-co-tin, có sẵn).
- Khóa luận tốt nghiệp: HMO1901, HMO1903, HMO1905 ↔ 22 mã khóa luận của các khoa khác.
- Niên luận: HMO1150, HMO3216 ↔ CHE2009 (hoa-hoc), GEO1210, GEO1242, GEO3416, GEO4071 (dia-li).

## Cần anh/chị quyết

1. **Cùng một môn của khoa KTTV nhưng mã khác ở khoa Địa chất?** HMO3600 "Hải dương học đại cương" và HMO2075
   "Thủy văn đại cương" (ngành QLTNMT, khoa dia-chat, migration 087) mang tiền tố HMO, cùng tên tiếng Anh và số TC
   với HMO1129 / HMO2021 của khoa này; GLO1115 cũng trùng khít HMO1154. Theo luật, chúng thành môn của khoa Địa
   chất và không chung nhóm tài liệu với bản KTTV. Đang giữ mặc định (không nối). Muốn chung tài liệu thì phải
   thêm ngoại lệ liên khoa ở `decisions.py`.
2. **EVS2302 "Khoa học môi trường đại cương" thuộc khoa kttv-hd.** Mã tiền tố EVS (khoa Môi trường) nhưng chỉ
   ngành KTKHH dùng nên theo luật 3 thuộc kttv-hd; trùng tên + tên tiếng Anh với EVS1104 (moi-truong). Đang giữ
   mặc định (khoa kttv-hd, không nối).
3. **Đã quyết 10/10/2026: giữ nguyên như dữ liệu web.** **HMO1121 "Niên luận 1" (KTKHH) không vào nhóm `g-kttv-nien-luan`** vì tên khác "Niên luận" (thêm số 1), nên
   giữ tên in, không hậu tố. Có muốn gom chung với HMO1150, HMO3216 không?
4. **Tên in có chữ hoa giữa câu / câu chữ lạ, đang giữ nguyên bản in:** HMO1119 "Khí hậu học và Khí hậu Việt Nam",
   HMO1168 "Chính sách Tài nguyên và Môi trường nước", HMO1172 "Quan trắc và Bảo vệ môi trường nước", HMO1175
   "Trắc địa và Bản đồ", HMO1189 "Thực hành Đánh giá tác động môi trường", HMO1192 "Thực hành GIS và Viễn thám
   trong Quản lý tài nguyên và Môi trường nước", HMO3520 "Nghiệp vụ Dự báo thủy văn", HMO1179 "Seminar một số vấn
   đề về Tài nguyên và Môi trường nước/seminar học thuật", HMO1196 "Mô hình hóa dựa dữ liệu trong tài nguyên và
   môi trường nước" (có thể thiếu chữ "trên"; tên tiếng Anh "Data Driven Modelling…"). Muốn sửa thì duyệt để thêm
   `SPELLING_FIXES` riêng của đơn vị.
