# Quyết định nạp danh mục — đơn vị dia-li (migration 086)

Khoa Địa lí (`dia-li`), nạp cả khoa từ 4 file khung bản web `curriculum/hus_web/dia-li/<ngành>/03_khung_chuong_trinh.md`.
`check dia-li` mã thoát 0, "Cần quyết định: 0", khóa số liệu khớp; `check all` mã thoát 0. `merge` + `sql` chạy hai
lần ra file giống nhau từng byte (sha256 `9e656983…` cho KCT, `bf7124e8…` cho migration).

## Số liệu

| Mục | Số | Đếm lại từ file |
|-----|---:|-----------------|
| Ngành | 4 | |
| Dòng học phần | 345 | 95 (DLTN) + 82 (KHTTDKG) + 82 (QLDD) + 86 (QLPTDT), khớp |
| Mã khác nhau | 215 | khớp |
| Lặp trong cùng file | 0 | khớp |
| Mã có sẵn | 25 | 22 môn khối chung + MAT1090, MAT1091, MAT1101; khớp |
| Mã mới của khoa | 187 | khớp |
| Mã mới nhiều đơn vị | 3 | CHE1080 (chủ vat-ly), EVS1110 (chủ moi-truong), GLO3111 (chủ dia-li); khớp |
| Mã khối chung mới | 0 | khớp |
| Cặp (môn, ngành) | 279 | 22 cặp `chung` + 257 cặp ngành khoa (73 + 60 + 60 + 64); khớp |
| Tập cùng tên | 16 | khớp (không tính 4 tập khối chung có sẵn, không đổi gì) |
| Nhóm mới | 16 | khớp |
| Tên mang hậu tố | 29 | khớp |
| Nối liên khoa | 1 | MAT1192 → `g-gt2`; khớp |
| Mã có sẵn đổi nhóm | 0 | khớp |
| Ứng viên chưa nối | 13 | khớp (sau khi tính nhóm mà 082 và 085 gán cho PHY1108, CHE1080) |

Số đếm lại bằng script riêng đọc thẳng file khung + `baseline.json`, không dùng `gen_catalog.py`/`check_kct.py`.

Ghi chú:
- GLO3111 Địa chất môi trường (mã Địa chất) thuộc khoa `dia-li` theo luật 3: dùng ở dia-li (086) và dia-chat (087),
  chủ là đơn vị số nhỏ hơn. Khoa Địa chất vẫn thấy môn này qua ngành DCH.
- MAT1192 Giải tích 2 (2 TC) và PHY1060 Vật lý đại cương (3 TC) là mã mới chỉ khoa Địa lí dùng, nên thuộc khoa
  `dia-li` dù mang tiền tố MAT/PHY. MAT1192 vào nhóm nền `g-gt2`; PHY1060 không trùng tên khít môn nào.
- MAT1090, MAT1091 (khoa Hóa), MAT1101 (khoa Toán) chỉ được thêm 4 ngành, giữ tên, khoa, TC, nhóm.
- Chưa làm bước 7 của README (áp thử DB test, `verify`, cập nhật `CATALOG_FINGERPRINT`): ngoài phạm vi agent đơn vị.

## Ngành

| id | Tên | Nhãn hậu tố | sort_order | Thư mục nguồn | Mã ngoài khối I/II |
|----|-----|-------------|-----------:|---------------|-------------------:|
| DLTN | Địa lý tự nhiên | Địa lý tự nhiên | 27 | `dia-ly-tu-nhien` | 73 |
| KHTTDKG | Khoa học thông tin địa không gian | Thông tin địa không gian | 28 | `khoa-hoc-thong-tin-dia-khong-gian` | 60 |
| QLDD | Quản lý đất đai | Quản lý đất đai | 29 | `quan-li-dat-dai` | 60 |
| QLPTDT | Quản lý phát triển đô thị và bất động sản | Đô thị và bất động sản | 30 | `quan-ly-phat-trien-do-thi-va-bat-dong-san` | 64 |

## Hậu tố

16 tập cùng tên, toàn mã GEO mới của khoa. Không dùng `NAME_OVERRIDES`.

Giữ tên trần (mã dùng ở nhiều ngành nhất, không hòa) — 5 tập, 5 tên mang hậu tố:
- GEO1196 Cơ sở Kinh tế sinh thái (QLDD, QLPTDT) — GEO1111 → "… (Địa lý tự nhiên)"
- GEO1121 Cơ sở quy hoạch và tổ chức lãnh thổ (DLTN, QLDD) — GEO3126 → "… (Thông tin địa không gian)"
- GEO4075 Khóa luận tốt nghiệp (DLTN, KHTTDKG, QLDD) — GEO4080 → "… (Đô thị và bất động sản)"
- GEO3156 Thực tập chuyên ngành và thực hành khởi nghiệp (QLDD, QLPTDT) — GEO1128 → "… (Địa lý tự nhiên)"
- GEO1186 Thực tập trắc địa đại cương (KHTTDKG, QLDD) — GEO1126 → "… (Địa lý tự nhiên)"

Hòa (mỗi mã một ngành) ⇒ mọi mã mang hậu tố — 11 tập, 24 tên:
- Dữ liệu không gian lớn và mô hình khai phá dữ liệu: GEO1147 (Địa lý tự nhiên), GEO3139 (Thông tin địa không gian)
- GIS ứng dụng: GEO1194 (Thông tin địa không gian), GEO1211 (Quản lý đất đai)
- Khí hậu - Thủy văn học: GEO1115 (Địa lý tự nhiên), GEO3222 (Thông tin địa không gian)
- Lập trình GIS: GEO1125 (Địa lý tự nhiên), GEO1181 (Thông tin địa không gian)
- Niên luận: GEO4071 (Địa lý tự nhiên), GEO3416 (Thông tin địa không gian), GEO1210 (Quản lý đất đai), GEO1242 (Đô thị và bất động sản)
- Trắc địa biển: GEO3129 (Thông tin địa không gian), GEO1215 (Quản lý đất đai)
- Trực quan hóa địa lý: GEO1146 (Địa lý tự nhiên), GEO1192 (Thông tin địa không gian)
- Xử lý ảnh số: GEO1145 (Địa lý tự nhiên), GEO1185 (Thông tin địa không gian)
- Đánh giá hiện trạng và biến động sử dụng đất đai: GEO1193 (Thông tin địa không gian), GEO1202 (Quản lý đất đai)
- Đô thị thông minh: GEO3360 (Thông tin địa không gian), GEO1272 (Đô thị và bất động sản)
- Địa lý Thế giới và khu vực: GEO1122 (Địa lý tự nhiên), GEO1188 (Thông tin địa không gian)

Lưu ý: GEO1111 in "Cơ sở kinh tế sinh thái" (chữ k thường), tên tập lấy theo bản in nhiều hơn của GEO1196
("Kinh tế" hoa, 2 ngành), nên hiển thị "Cơ sở Kinh tế sinh thái (Địa lý tự nhiên)". Đúng luật 6, chỉ khác hoa thường.

## Nhóm

### Mới
16 nhóm, tiền tố `g-dl-`, slug tự sinh (không dùng `GROUP_OVERRIDES`):
`g-dl-co-so-kinh-te-sinh-thai` (GEO1111, GEO1196) · `g-dl-co-so-quy-hoach-va-to-chuc-lanh-tho` (GEO1121, GEO3126) ·
`g-dl-danh-gia-hien-trang-va-bien-dong-su-dung-dat-dai` (GEO1193, GEO1202) · `g-dl-dia-ly-the-gioi-va-khu-vuc`
(GEO1122, GEO1188) · `g-dl-do-thi-thong-minh` (GEO1272, GEO3360) ·
`g-dl-du-lieu-khong-gian-lon-va-mo-hinh-khai-pha-du-lieu` (GEO1147, GEO3139) · `g-dl-gis-ung-dung` (GEO1194,
GEO1211) · `g-dl-khi-hau-thuy-van-hoc` (GEO1115, GEO3222) · `g-dl-khoa-luan-tot-nghiep` (GEO4075, GEO4080) ·
`g-dl-lap-trinh-gis` (GEO1125, GEO1181) · `g-dl-nien-luan` (GEO1210, GEO1242, GEO3416, GEO4071) ·
`g-dl-thuc-tap-chuyen-nganh-va-thuc-hanh-khoi-nghiep` (GEO1128, GEO3156) · `g-dl-thuc-tap-trac-dia-dai-cuong`
(GEO1126, GEO1186) · `g-dl-trac-dia-bien` (GEO1215, GEO3129) · `g-dl-truc-quan-hoa-dia-ly` (GEO1146, GEO1192) ·
`g-dl-xu-ly-anh-so` (GEO1145, GEO1185).

### Nhập nhóm có sẵn
Không có (cùng khoa).

### Liên khoa
- MAT1192 Giải tích 2 → `g-gt2` (nhóm nền), cùng MAT1042, MAT2303, MAT2502 (Toán), MAT1092, MAT1292 (Hóa); PHY1108
  của vat-ly cũng vào nhóm này ở 082.
- Không do 086 gán nhưng ảnh hưởng tab khoa: CHE1080 Hóa học đại cương (chủ vat-ly) được 085 đưa vào
  `g-mt-hoa-hoc-dai-cuong` cùng CHE1080E. Mã khối chung giữ nhóm sẵn (HUS1011 `g-thcs`, HUS1021–1024).

## Sửa chính tả & sửa mã

- Luật chung trúng 2 tên trong đơn vị: `uỷ → ủy` ở GEO1115, GEO3222 "Khí hậu - Thuỷ văn học" → "Thủy". Các luật chung
  khác: 0 tên.
- Luật riêng (1 tên): bỏ ký tự ẩn U+200E (LEFT-TO-RIGHT MARK) trong GEO1251 "Quản l·ý xây dựng đô thị" (dấu · là chỗ
  ký tự ẩn). Chữ hiển thị không đổi; giữ lại thì parser tách "l"/"ý" thành hai token và tìm "quản lý xây dựng đô thị"
  không khớp. Ký tự này chỉ xuất hiện 1 lần trong 28 file khung.
- Luật riêng (1 tên, duyệt 10/10/2026, mục 1 dưới): `\bĐiạ\b` → `Địa` ở GEO1139 "Điạ mạo và địa chất biển" →
  "Địa mạo và địa chất biển". "Điạ" chỉ xuất hiện 1 lần trong 28 file khung.
- Sửa mã: PHI1106 → PHI1006 ở KHTTDKG, QLDD, QLPTDT chỉ nằm ở ô tiên quyết (2 ô mỗi file), không đổi danh mục.
- Biến thể tên trong khung: GEO1162 in "Địa mạo học trong quản lý đất đai" (DLTN) và "… Quản lý đất đai" (QLDD); hòa
  nên lấy bản gặp trước (DLTN).
- Mã có sẵn giữ tên DB dù khung in khác: HUS1024 (khung "Nhập môn Robotics", DB "Nhập môn Robotic"), FLF1407 ("Tiếng
  Trung B1" / "Tiếng Trung Quốc B1"), HUS1021, THL1057, PEC1008, PHI1006, CME1000 (chỉ khác hoa thường/gạch nối).

## Lệch TC

- Trong khung: 0 (mọi mã cùng số TC ở mọi ngành).
- So với DB (25 mã có sẵn): 0.

## Mã có sẵn đổi nhóm

Không có (MAT1090 `g-dstt`, MAT1091 `g-gt1`, MAT1101 `g-xstk` đã có nhóm). Migration không có bước (e).

## Ứng viên chưa nối

Luật 8: chỉ nối liên khoa qua 16 nhóm nền; các tên dưới đây trùng khít môn khoa khác nhưng không thuộc nhóm nền nên
KHÔNG nối, mỗi khoa giữ kho tài liệu riêng.
- Tên chung chung, môn khác nhau theo khoa: Khóa luận tốt nghiệp (GEO4075, GEO4080 ↔ 23 mã của 7 khoa), Niên luận
  (GEO1210, GEO1242, GEO3416, GEO4071 ↔ CHE2009, HMO1150, HMO3216), Phương pháp nghiên cứu khoa học (GEO1103 ↔ 9 mã),
  Tiếng Anh chuyên ngành (GEO2092 ↔ 7 mã), Thực tập thiên nhiên (GEO2303 ↔ BIO1165, BIO2143), Đánh giá tác động môi
  trường (GEO1159 ↔ EVS1114, EVS1160, GLO3122, HMO1173).
- Tên môn chuyên môn trùng khoa khác: Bản đồ đại cương (GEO1105 ↔ GLO2211, Địa chất), Hệ thống thông tin địa lý
  (GEO1107 ↔ MAT3391, Toán), Tai biến thiên nhiên (GEO1119 ↔ GLO2037, GLO2068, Địa chất), Địa chất đại cương (GEO1113 ↔
  GLO2001, Địa chất), Địa chất môi trường (GLO3111 ↔ EVS1153, Môi trường), Quy hoạch bảo vệ môi trường (GEO1155 ↔
  EVS1209, Môi trường), Địa lý học (GEO1179 ↔ HMO1184, KTTV-HD). Muốn chung tài liệu thì phải thêm nhóm nền ở
  `decisions.py` (quyết định chung, không phải của đơn vị).

## Cần anh/chị quyết

1. **Đã quyết 10/10/2026: sửa.** GEO1139 "Điạ mạo và địa chất biển" → "Địa mạo và địa chất biển" bằng
   `SPELLING_FIXES` riêng trong `dia-li/config.py` (mục Sửa chính tả).
2. GEO1251: đã tự bỏ ký tự ẩn U+200E (xem mục Sửa chính tả), chữ hiển thị không đổi. Không đồng ý thì xóa luật riêng
   trong `config.py`.
3. Chữ hoa lạ giữ như bản in: GEO1274 "Đô thị hóa và quản lý sử dụng đất Đô thị", GEO1223 "Quản lý nhà nước về Thu
   hồi đất". Muốn sửa thì dùng `NAME_OVERRIDES`.
