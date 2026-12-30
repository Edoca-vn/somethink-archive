# Quyết định nạp danh mục — đơn vị vat-ly (migration 082)

Khoa Vật lí (`vat-ly`), nạp cả khoa từ 5 file khung bản web `curriculum/hus_web/vat-ly/<ngành>/03_khung_chuong_trinh.md`.
Config: `vat-ly/config.py` chỉ khóa số liệu; không có luật chính tả riêng, NAME_OVERRIDES, CREDIT_OVERRIDES hay
GROUP_OVERRIDES (`check vat-ly`: Cần quyết định 0, khóa số liệu lệch 0; `check all` OK).

## Số liệu

| Mục | Số | Đếm lại từ file |
|-----|---:|-----------------|
| Ngành | 5 | 5 |
| Dòng học phần (kể cả lặp) | 460 | VLH 120 + KHVL 99 + CNKTHN 67 + KTDTTH 98 + CNBD 76 = 460 |
| Mã khác nhau | 238 | 238 |
| Lặp trong cùng file (đã gộp) | 4 | KHVL: PHY1340 ×3, PHY3707 ×2, PHY3713 ×2 |
| Mã có sẵn | 22 | 22, đều là môn khối I/II khoa `chung` |
| Mã mới của khoa | 215 | 215 |
| Mã mới nhiều đơn vị | 1 | CHE1080 |
| Mã khối chung mới | 0 | 0 |
| Cặp (môn, ngành) chèn | 380 | 22 (`chung`) + 358 (ngành của khoa) |
| Tập cùng tên trong tab | 6 | 6 |
| Nhóm mới | 6 | 6 |
| Tên mang hậu tố | 10 | 10 |
| Mã mới nối liên khoa | 5 | 5 |
| Mã có sẵn đổi nhóm | 1 | PHY3201 |
| Ứng viên chưa nối | 14 | 14 (xem dưới) |

Đếm lại bằng script riêng (không dùng gen_catalog) đọc thẳng file khung + `baseline.json`; mọi số khớp `check`.
Soát 10 dòng ngẫu nhiên (`random.seed("vat-ly")`: PHY3446, PHY1311, PHY3811, PHY3712, PEC1008, PHY3371, PHY2308,
PHY1313, PHY2064, PHY4050) từng ô mã, tên, số TC, ngành với cả 5 file khung: khớp hết.
`merge` + `sql` chạy hai lần: sha256 giống nhau.

## Ngành

| id | Tên | Nhãn hậu tố | sort_order | Thư mục nguồn | Mã ngoài khối I/II |
|----|-----|-------------|-----------:|---------------|-------------------:|
| VLH | Vật lý học | Vật lý học | 12 | vat-li-hoc | 101 |
| KHVL | Khoa học vật liệu | Khoa học vật liệu | 13 | khoa-hoc-vat-lieu | 76 |
| CNKTHN | Công nghệ kỹ thuật hạt nhân | CNKT hạt nhân | 14 | cong-nghe-ki-thuat-hat-nhan | 48 |
| KTDTTH | Kỹ thuật điện tử và tin học | KT điện tử và tin học | 15 | ky-thuat-dien-tu-va-tin-hoc | 79 |
| CNBD | Công nghệ bán dẫn | Công nghệ bán dẫn | 16 | cong-nghe-ban-dan | 54 |

## Hậu tố

| Tên trần | Giữ tên trần | Mang hậu tố | Vì sao |
|----------|--------------|-------------|--------|
| Cơ học lượng tử | PHY3201 (có sẵn) | PHY2306 (Vật lý học, CNKT hạt nhân); PHY3169 (Khoa học vật liệu, Công nghệ bán dẫn) | môn có sẵn đã hiện tên trần ⇒ mọi mã mới mang hậu tố |
| Khóa luận tốt nghiệp | PHY4090 (KHVL, CNBD) | PHY4050 (Vật lý học); PHY4082 (CNKT hạt nhân); PHY4091 (KT điện tử và tin học) | PHY4090 dùng ở 2 ngành, các mã khác 1 |
| Kỹ thuật đo lường và xử lý tín hiệu | — | PHY3437 (Khoa học vật liệu, Công nghệ bán dẫn); PHY3652 (Vật lý học, KT điện tử và tin học) | hòa 2–2 ⇒ cả hai mang hậu tố |
| Tiếng Anh chuyên ngành | PHY3503 (4 ngành) | PHY1319 (KT điện tử và tin học) | 4 ngành > 1 |
| Vật lý thống kê | PHY3303 (KHVL, CNBD) | PHY1364 (Vật lý học) | 2 > 1 |
| Điện động lực học | PHY3302 (KHVL, KTDTTH, CNBD) | PHY3606 (Vật lý học) | 3 > 1 |

NAME_OVERRIDES: không có (tên hiển thị trong tab đã khác nhau cả theo `compare_key` lẫn `norm_q`).

Cùng tên nhưng khác số TC giữa các mã (mỗi mã giữ số TC của mình): Cơ học lượng tử PHY2306 4 / PHY3169 3 / PHY3201 4;
Điện động lực học PHY3606 4 / PHY3302 3; Vật lý thống kê PHY1364 4 / PHY3303 3; Tiếng Anh chuyên ngành PHY1319 3 / PHY3503 2.

## Nhóm

### Mới
Slug tự sinh, không dùng GROUP_OVERRIDES.
- `g-vl-co-hoc-luong-tu` — Cơ học lượng tử: PHY2306, PHY3169, PHY3201
- `g-vl-dien-dong-luc-hoc` — Điện động lực học: PHY3302, PHY3606
- `g-vl-khoa-luan-tot-nghiep` — Khóa luận tốt nghiệp: PHY4050, PHY4082, PHY4090, PHY4091
- `g-vl-ky-thuat-do-luong-va-xu-ly-tin-hieu` — Kỹ thuật đo lường và xử lý tín hiệu: PHY3437, PHY3652
- `g-vl-tieng-anh-chuyen-nganh` — Tiếng Anh chuyên ngành: PHY1319, PHY3503
- `g-vl-vat-ly-thong-ke` — Vật lý thống kê: PHY1364, PHY3303

### Nhập nhóm có sẵn
Không có (khoa Vật lí chưa có nhóm nào trong baseline).

### Liên khoa
Chỉ qua nhóm nền, tên trần trùng khít:
- PHY1106 Đại số tuyến tính → `g-dstt` (cùng MAT1044, MAT1090, MAT1290, MAT2400)
- PHY1107 Giải tích 1 → `g-gt1` (MAT1041, MAT1091, MAT1291, MAT2302, MAT2501)
- PHY1108 Giải tích 2 → `g-gt2` (MAT1042, MAT1092, MAT1292, MAT2303, MAT2502)
- PHY1109 Xác suất thống kê → `g-xstk` (MAT1101, MAT2323)
- PHY1303 Lập trình Python → `g-lt-python` (MAT2318, MAT3583)

MAT1192 → `g-gt2` không thuộc đơn vị này (MAT1192 chỉ có trong khung khoa Địa lí, do 086 nối).

Mã nhiều đơn vị CHE1080 Hóa học đại cương (3 TC): theo `decisions.SHARED_OWNERS`, chủ là vat-ly (số migration nhỏ
nhất) nên khoa phụ trách = `vat-ly`; tên và số TC lấy chung mọi đơn vị (giống nhau ở cả 6 đơn vị, `check all` OK).
Gắn VLH, KHVL, CNKTHN, CNBD (khung KTDTTH không có). Ở 082 chưa vào nhóm nào; bản nháp của moi-truong (085) đưa
CHE1080 vào `g-mt-hoa-hoc-dai-cuong` cùng CHE1080E.

## Sửa chính tả & sửa mã

Luật chung trúng 5 dòng nguồn của đơn vị (4 mã):
- `Hoá` → `Hóa`: PHY1440 Hoá học Vật liệu → Hóa học Vật liệu
- `lí` → `lý`: PHY3624 Nguyên lí hệ điều hành → Nguyên lý hệ điều hành; PHY3667 Hệ thống điện tử số: Nguyên lí và ứng dụng → …Nguyên lý…
- `uỷ` → `ủy`: PHY3653 Kỹ thuật kiểm tra không phá huỷ → …phá hủy (in ở VLH và KTDTTH: 2 dòng)

Luật riêng: không có (không thấy lỗi chữ trong tên môn của khoa). CODE_FIXES: không có mã nào của khoa Vật lí.

## Lệch TC

- Trong khung: không có (mọi mã cùng số TC ở mọi ngành).
- So với DB (22 mã có sẵn): không có.

## Mã có sẵn đổi nhóm

- PHY3201 (id `co-luong-tu`, khoa `vat-ly`, 4 TC) Cơ học lượng tử: NULL → `g-vl-co-hoc-luong-tu`.
  Migration có bước (e) đổi khóa `document_chunks` sang `sync_group`.

## Ứng viên chưa nối

Tên trần trùng môn ngoài tab, cố ý không nối (luật 8: ngoài nhóm nền thì không nối liên khoa):
- Môn tin học/toán trùng tên môn khoa Toán: Công nghệ phần mềm PHY1322 ↔ MAT1207; Cơ học lý thuyết PHY3301 ↔ MAT1076;
  Học máy PHY3638 ↔ MAT3533; Kiến trúc máy tính PHY3623 ↔ MAT3505; Lập trình hướng đối tượng PHY3626 ↔ MAT1202;
  Nguyên lý hệ điều hành PHY3624 ↔ MAT3550E; Nhập môn Trí tuệ nhân tạo PHY1313 ↔ MAT1206E, MAT3508 (nhóm `g-nmttnt`);
  Phát triển ứng dụng Web PHY1321 ↔ MAT3542; Thị giác máy tính PHY1323 ↔ MAT3562.
- Môn khoa nào cũng có: Khóa luận tốt nghiệp (PHY4050, PHY4082, PHY4090, PHY4091 ↔ 21 mã của Sinh, Hóa, Môi trường,
  Địa lí, Địa chất, KTTV-HD, Toán); Phương pháp nghiên cứu khoa học PHY2000 ↔ 9 mã (CHE3303/E, EVS1105E, EVS1233,
  GEO1103, GLO2206, MAT1201, MAT1204, MAT2315); Thực tập thực tế PHY3454 ↔ EVS1123, EVS1219, EVS1256, GLO3194;
  Tiếng Anh chuyên ngành PHY1319, PHY3503 ↔ BIO1060, EVS1129E, EVS1212E, EVS1242E, EVS3468E, GEO2092.
- Trùng giữa các khoa mới: Vật lý môi trường PHY1112 ↔ EVS1101 (moi-truong).

Gần tên nhưng không trùng khít (tool không liệt kê, không nối): PHY1110 Xác suất thống kê cho vật lý hạt nhân
(CNKTHN) — không vào `g-xstk`.

## Cần anh/chị quyết

1. PHY3201 Cơ học lượng tử (id `co-luong-tu`, 4 TC) là môn từ seed `002_seed.sql`, không có trong khung web nào. Theo
   luật 6 nó vào `g-vl-co-hoc-luong-tu` cùng PHY2306/PHY3169 (tài liệu dùng chung) và vì giữ tên trần nên hai mã mới
   đều mang hậu tố. Đã làm theo luật; anh/chị xác nhận có muốn giữ môn seed này chung nhóm không.
2. PHY1313 Nhập môn Trí tuệ nhân tạo (VLH, KTDTTH) trùng tên khít nhóm có sẵn `g-nmttnt` (MAT1206E, MAT3508) nhưng
   nhóm này không thuộc nhóm nền nên không nối (mặc định thận trọng). Muốn chung tài liệu thì phải thêm `g-nmttnt`
   vào `decisions.BASE_GROUPS` (quyết định chung mọi đơn vị).
3. Viết hoa giữ như bản in, không đồng đều: Hóa học Vật liệu, Khoa học Vật liệu tính toán, Công nghệ laser trong Khoa
   học Vật liệu, Tín hiệu và Hệ thống, Thực tập chuyên ngành Công nghệ Bán dẫn, Từ học và Siêu dẫn, Vật lý Trái đất
   (PHY3419) ↔ Thực tập Vật lý trái đất (PHY3359)… Không phải lỗi chữ nên chưa sửa; muốn chuẩn hóa thì thêm
   `SPELLING_FIXES` riêng trong config.
4. Bước 7 của quy trình (áp thử lên DB test, `verify vat-ly`, cập nhật `CATALOG_FINGERPRINT` trong
   `src/backend/scripts/check_catalog_drift.py`) chưa làm: agent đơn vị không được chạy docker và không được sửa file
   ngoài thư mục đơn vị + migration.
