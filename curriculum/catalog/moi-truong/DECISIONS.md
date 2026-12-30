# Quyết định nạp danh mục — đơn vị moi-truong (migration 085)

Khoa `moi-truong` (Khoa học, Công nghệ môi trường và thực phẩm), nạp cả khoa từ 4 file khung bản web
`curriculum/hus_web/moi-truong/<ngành>/03_khung_chuong_trinh.md`. Config: `config.py` (chỉ khóa số liệu, không ghi đè
gì). File gộp: `KCT_moi_truong_v2.md`. Migration: `src/backend/migrations/local_085_moi_truong_courses.sql`.

## Số liệu

| Số liệu | `check` | Đếm lại độc lập |
|---------|--------:|----------------:|
| Ngành | 4 | 4 |
| Dòng học phần | 382 | 382 (KHMTR 116, CNKTMT 95, KHCNTP 76, MTSKAT 95) |
| Mã khác nhau | 264 | 264 |
| Lặp trong cùng file | 0 | 0 |
| Mã có sẵn | 28 | 28 (22 mã khối I/II + MAT1090, MAT1091, MAT1092, MAT1101, PHY1100, PHY1103) |
| Mã mới của khoa | 232 | 232 |
| Mã mới nhiều đơn vị | 4 | 4 (CHE1057, CHE1080, CHE1081, EVS1110) |
| Mã khối chung mới | 0 | 0 |
| Cặp (môn, ngành) | 316 | 316 (22 `chung` + 94 + 73 + 54 + 73) |
| Tập cùng tên | 20 | 20 |
| Nhóm mới | 19 | 19 |
| Tên mang hậu tố | 38 | 38 |
| Nối liên khoa | 1 | 1 |
| Mã có sẵn đổi nhóm | 1 | 1 |
| Ứng viên chưa nối | 17 | 17 |

- Đếm lại bằng script riêng (đọc thẳng file khung + `baseline.json`, không gọi `gen_catalog.py`/`check_kct.py`), thêm
  một lượt `awk` đếm dòng có mã ở cột 2: cả 15 số khớp.
- So toàn bộ 264 dòng của file gộp với bản đếm lại (tên trước hậu tố, số TC, ngành, khoa phụ trách, trạng thái): 0 lệch.
- 10 dòng ngẫu nhiên (`random.seed("moi-truong")`) soát tay với từng file khung: EVS1900, EVS1217, CHE1081, EVS1230,
  EVS3286E, EVS2307, EVS1178, EVS1191, EVS1107, EVS1113 — mã, tên, TC, ngành đều khớp, không có ở ngành không ghi.
- `merge` + `sql` chạy hai lần: sha256 giống nhau từng byte (UTF-8 không BOM, LF).
- Chưa làm bước 7 (áp thử lên DB test + `verify`, cập nhật `CATALOG_FINGERPRINT`): đơn vị này không được chạy docker.

## Ngành

| id | Tên | Nhãn hậu tố | sort_order | Thư mục nguồn | Mã ngoài khối I/II |
|----|-----|-------------|-----------:|---------------|-------------------:|
| KHMTR | Khoa học môi trường | Khoa học môi trường | 23 | khoa-hoc-moi-truong | 94 |
| CNKTMT | Công nghệ kỹ thuật môi trường | CNKT môi trường | 24 | cong-nghe-ki-thuat-moi-truong | 73 |
| KHCNTP | Khoa học và công nghệ thực phẩm | Công nghệ thực phẩm | 25 | khoa-hoc-va-cong-nghe-thuc-pham | 54 |
| MTSKAT | Môi trường, sức khỏe và an toàn | MT, sức khỏe và an toàn | 26 | moi-truong-suc-khoe-va-an-toan | 73 |

Mã có sẵn được thêm ngành: MAT1090 (KHCNTP, MTSKAT), MAT1091 (cả 4), MAT1092 (CNKTMT), MAT1101 (cả 4), PHY1100 (KHCNTP,
MTSKAT), PHY1103 (cả 4); 22 mã khối I/II chỉ gắn `chung`.

## Hậu tố

38 tên mang hậu tố, không có `NAME_OVERRIDES`.

- **Mã mới giữ tên trần vì dùng ở nhiều ngành nhất:** EVS3402E Khí tượng và khí hậu học (KHMTR + CNKTMT, nhờ sửa mã
  G304E) ⇒ EVS3402 (KHCNTP) mang hậu tố; EVS1105E Phương pháp nghiên cứu khoa học (KHMTR, CNKTMT) ⇒ EVS1233 (MTSKAT)
  mang hậu tố; EVS1115E Độc học và sức khỏe môi trường (KHMTR, CNKTMT) ⇒ EVS1282 (MTSKAT) mang hậu tố.
- **Đã có môn cố định mang tên trần ⇒ mọi mã mới mang hậu tố:** CHE1080 Hóa học đại cương (mã nhiều đơn vị, chủ vat-ly)
  ⇒ CHE1080E; PHY1100 Cơ - Nhiệt (có sẵn, khoa hoa-hoc) ⇒ PHY1100E; MAT1090 Đại số tuyến tính (có sẵn) ⇒ MAT1090E. Cả
  ba đều thành `… (Khoa học môi trường, CNKT môi trường)`.
- **Hòa (mỗi mã một ngành) ⇒ mọi mã mang hậu tố:** EVS3286/EVS3286E Cơ sở công nghệ hóa sinh; EVS1263/EVS3415 GIS trong
  quản lý môi trường; EVS1118/EVS1222 Hình họa vẽ kỹ thuật; EVS1900/EVS1902/EVS1903 Khóa luận tốt nghiệp;
  EVS1161/EVS1161E Kinh tế môi trường; EVS1137E/EVS1206E Kiểm soát ô nhiễm không khí; EVS1176/EVS1191 Mô hình hóa môi
  trường; EVS1185/EVS1185E Quản lý chất thải nguy hại; EVS1158/EVS1158E Quản lý môi trường; EVS1127/EVS1220 Thực tập công
  nghiệp; EVS1123/EVS1219/EVS1256 Thực tập thực tế; EVS1129E/EVS1212E/EVS1242E/EVS3468E Tiếng Anh chuyên ngành;
  EVS1116/EVS3462 Truyền nhiệt chuyển khối; EVS1114/EVS1160 Đánh giá tác động môi trường.

Danh sách đầy đủ tên hiển thị: mục Ghi chú của `KCT_moi_truong_v2.md`.

## Nhóm

### Mới

19 nhóm `g-mt-*`. Gom theo tên trần (luật 6), không xét số TC: 8 nhóm có thành viên khác TC (ghi trong ngoặc).

| Nhóm | Thành viên (ngành, TC) |
|------|------------------------|
| g-mt-co-nhiet | PHY1100 (có sẵn, khoa hoa-hoc), PHY1100E (KHMTR, CNKTMT) |
| g-mt-co-so-cong-nghe-hoa-sinh | EVS3286 (MTSKAT), EVS3286E (CNKTMT) |
| g-mt-danh-gia-tac-dong-moi-truong | EVS1114 (CNKTMT, 2), EVS1160 (KHMTR, 3) |
| g-mt-doc-hoc-va-suc-khoe-moi-truong | EVS1115E (KHMTR, CNKTMT, 2), EVS1282 (MTSKAT, 3) |
| g-mt-gis-trong-quan-ly-moi-truong | EVS1263 (MTSKAT, 3), EVS3415 (KHMTR, 2) |
| g-mt-hinh-hoa-ve-ky-thuat | EVS1118 (CNKTMT, 2), EVS1222 (KHCNTP, 3) |
| g-mt-hoa-hoc-dai-cuong | CHE1080 (mã nhiều đơn vị, khoa vat-ly), CHE1080E (KHMTR, CNKTMT) |
| g-mt-khi-tuong-va-khi-hau-hoc | EVS3402 (KHCNTP), EVS3402E (KHMTR, CNKTMT) |
| g-mt-khoa-luan-tot-nghiep | EVS1900 (CNKTMT), EVS1902 (KHMTR), EVS1903 (KHCNTP) |
| g-mt-kiem-soat-o-nhiem-khong-khi | EVS1137E (CNKTMT, 3), EVS1206E (KHMTR, 2) |
| g-mt-kinh-te-moi-truong | EVS1161 (MTSKAT), EVS1161E (KHMTR) |
| g-mt-mo-hinh-hoa-moi-truong | EVS1176 (MTSKAT), EVS1191 (KHMTR) |
| g-mt-phuong-phap-nghien-cuu-khoa-hoc | EVS1105E (KHMTR, CNKTMT, 2), EVS1233 (MTSKAT, 3) |
| g-mt-quan-ly-chat-thai-nguy-hai | EVS1185 (MTSKAT), EVS1185E (KHMTR) |
| g-mt-quan-ly-moi-truong | EVS1158 (MTSKAT), EVS1158E (KHMTR) |
| g-mt-thuc-tap-cong-nghiep | EVS1127 (CNKTMT, 2), EVS1220 (KHCNTP, 3) |
| g-mt-thuc-tap-thuc-te | EVS1123 (CNKTMT), EVS1219 (KHCNTP), EVS1256 (MTSKAT) |
| g-mt-tieng-anh-chuyen-nganh | EVS1129E (CNKTMT), EVS1212E (KHCNTP), EVS1242E (MTSKAT), EVS3468E (KHMTR) |
| g-mt-truyen-nhiet-chuyen-khoi | EVS1116 (CNKTMT, 2), EVS3462 (KHCNTP, 3) |

Hai nhóm mới có thành viên khoa khác, giải thích ở mục "Mã có sẵn đổi nhóm":
- **g-mt-co-nhiet**: PHY1100 (khoa hoa-hoc) hiện trong tab Môi trường vì migration này gắn ngành KHCNTP, MTSKAT cho nó;
  cùng tên trần với PHY1100E ⇒ một tập ⇒ một nhóm. Không phải nối liên khoa theo luật 8 (không có môn ngoài tab nào bị
  kéo vào), nên `check` xếp loại "mới".
- **g-mt-hoa-hoc-dai-cuong**: CHE1080 (mã mới nhiều đơn vị, chủ vat-ly, tên cố định "Hóa học đại cương") được gắn KHCNTP,
  MTSKAT nên cũng ở trong tab, cùng tên với CHE1080E. Chỉ đơn vị này gán nhóm cho CHE1080; 5 đơn vị khác chèn cùng dòng
  bằng `ON CONFLICT DO NOTHING` và không gán nhóm nào khác (`check all`: "Nhóm của từng mã không mâu thuẫn: OK"), nên
  kết quả không phụ thuộc thứ tự áp.

### Nhập nhóm có sẵn

Không có (khoa chưa có nhóm nào trong baseline).

### Liên khoa

- MAT1090E Đại số tuyến tính → `g-dstt` (nhóm nền): cùng nhóm MAT1090, MAT1290 (hoa-hoc), MAT1044, MAT2400 (toan-co-tin).

## Sửa chính tả & sửa mã

- Luật chung trúng 22 lượt (đếm theo dòng học phần): `Hoá→Hóa` 5 (CHE1081 ở cả 4 file, EVS1121 Hóa lý - Hóa keo);
  `hoá→hóa` 3 (EVS1176, EVS1270, EVS1275); `Khoá→Khóa` 1 (EVS1903); `kĩ→kỹ` 3 (EVS1117, EVS1122, EVS4079); `oẻ→ỏe` 10
  (sức khoẻ → sức khỏe: EVS1237, EVS1240, EVS1243, EVS1249, EVS1251, EVS1254, EVS1255, EVS1257, EVS1267, EVS1282).
- Luật riêng đơn vị: không có (giữ chính tả như bản in, xem "Cần anh/chị quyết").
- Sửa mã (đã chốt trong `decisions.CODE_FIXES`): CNKT môi trường, STT 30, `G304E` → `EVS3402E` (1 dòng học phần, 0 ô tiên
  quyết). Dòng in "Khí tượng và khí hậu học", 3 TC, 45/0/105 giờ — trùng khít EVS3402E ở ngành Khoa học môi trường. Hệ
  quả: EVS3402E có 2 ngành nên giữ tên trần, EVS3402 (KHCNTP) mang hậu tố.

## Lệch TC

- Trong khung: 0 (mọi mã in cùng số TC ở mọi file).
- So với DB (mã có sẵn): 0.
- Mã nhiều đơn vị: CHE1057, CHE1080, CHE1081, EVS1110 đều 3 TC ở mọi đơn vị.

## Mã có sẵn đổi nhóm

- **PHY1100** (id `phy1100`, khoa `hoa-hoc`, "Cơ - Nhiệt", 3 TC; ngành có sẵn CNHH, CNHH_CLC, HD, HH): NULL →
  `g-mt-co-nhiet` cùng PHY1100E. Khóa tài liệu đổi từ `phy1100` sang `g-mt-co-nhiet`, nên mọi tài liệu đã có của
  PHY1100 (kho khoa Hóa, và kho kttv-hd/dia-chat nếu các đơn vị đó áp trước) đi chung khóa với PHY1100E. Migration có
  bước (e) đổi khóa `document_chunks` (`UPDATE … SET course_id = c.sync_group … WHERE dc.course_id = c.id`).
- **CHE1080** (không tính là "mã có sẵn" vì chưa có trong baseline, nhưng cùng hiệu ứng): nếu 082/083/084 đã chèn
  CHE1080 và đã có tài liệu trước khi áp 085, khóa đổi từ `che1080` sang `g-mt-hoa-hoc-dai-cuong`; bước (e) cũng xử lý.

## Ứng viên chưa nối

Trùng tên trần với môn ngoài tab; luật 8 chỉ nối qua nhóm nền nên giữ riêng:

- Tên chung chung theo ngành, mỗi khoa một môn: Khóa luận tốt nghiệp (EVS1900/1902/1903 ↔ 22 mã của 7 khoa); Phương
  pháp nghiên cứu khoa học (EVS1105E, EVS1233 ↔ 8 mã); Tiếng Anh chuyên ngành (4 mã ↔ BIO1060, GEO2092, PHY1319,
  PHY3503); Thực tập thực tế (3 mã ↔ GLO3194, PHY3454); Khởi nghiệp (EVS1218 ↔ GLO2209).
- Trùng môn khoa kttv-hd: Biến đổi khí hậu (EVS1106 ↔ HMO3219); Các phương pháp phân tích môi trường (EVS1112 ↔
  HMO3215); Hóa học môi trường nước (EVS3425 ↔ HMO1178); Độc học và sức khỏe môi trường (EVS1115E, EVS1282 ↔ HMO1187);
  Đánh giá tác động môi trường (EVS1114, EVS1160 ↔ HMO1173, GEO1159, GLO3122); Khoa học môi trường đại cương (EVS1104 ↔
  EVS2302 khoa kttv-hd, GLO2214 khoa dia-chat).
- Trùng môn khoa Hóa: Hóa học hữu cơ (CHE1081 ↔ CHE1129); Hóa học môi trường (EVS1157E ↔ CHE1079, CHE1079E, CHE2145,
  CHE2145E).
- Khác: Vi sinh vật học thực phẩm (BIO3191 ↔ BIO1237 sinh-hoc); Vật lý môi trường (EVS1101 ↔ PHY1112 vat-ly); Quy
  hoạch bảo vệ môi trường (EVS1209 ↔ GEO1155 dia-li); Địa chất môi trường (EVS1153 ↔ GLO3111 dia-li).
- Gần trùng mà `check` không bắt (khác chữ "và"): Truyền nhiệt chuyển khối (EVS1116, EVS3462) ↔ CHE3253 "Truyền nhiệt
  và chuyển khối" (hoa-hoc, CNHH). Không nối.

## Cần anh/chị quyết

Mọi mục dưới đây đang theo mặc định thận trọng; migration đã sinh theo mặc định đó.

1. **CHE3253 "Truyền nhiệt và chuyển khối"** (hoa-hoc) gần trùng tên nhóm `g-mt-truyen-nhiet-chuyen-khoi` (EVS1116,
   EVS3462). Mặc định: không nối (khác tên, liên khoa ngoài nhóm nền).
2. **EVS1104 ↔ EVS2302 "Khoa học môi trường đại cương"**: EVS2302 mang tiền tố EVS nhưng chỉ ngành Khí tượng (kttv-hd)
   dùng nên khoa phụ trách là kttv-hd theo luật. Mặc định: không nối.
3. **BIO1061 Sinh học đại cương, BIO3190–BIO3193** (tiền tố BIO): chỉ ngành khoa này dùng ⇒ khoa phụ trách
   `moi-truong` theo luật. Muốn giao cho sinh-hoc thì phải đổi luật chung, không làm được bằng config.
4. **Viết hoa giữa tên, giữ như bản in:** EVS1252 "Tâm sinh lý lao động và Écgônômi" (EVS1277 lại viết thường
   "écgônômi"); EVS1107 "Nông nghiệp và Môi trường". Sửa được bằng `SPELLING_FIXES` riêng nếu anh/chị duyệt.
5. **Tên chung chung:** EVS1258 "Đồ án 1", EVS1259 "Đồ án 2" (MTSKAT). Không trùng trong tab nên không bắt buộc đổi;
   có thể thêm `NAME_OVERRIDES` (vd "Đồ án 1 (MT, sức khỏe và an toàn)") nếu muốn dễ tìm.
