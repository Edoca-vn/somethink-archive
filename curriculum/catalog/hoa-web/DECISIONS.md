# Quyết định nạp danh mục — đơn vị hoa-web (migration 081)

Đơn vị bổ sung: khoa Hóa đã nạp từ bản PDF (077), ở đây chỉ thêm mã có trên khung bản web mà DB chưa có. Kết quả:
**19 mã mới** (5 mã bản E của môn có sẵn, CHE1132, 12 môn tự chọn CNHH CHE1201–CHE1212, CHE3314), 21 cặp ngành,
3 nhóm mới, 3 mã có sẵn từ không nhóm vào nhóm. Không có quyết định riêng nào (config chỉ khóa số liệu, mọi bảng
override để trống).

## Số liệu

| Mục | Số | Đếm lại độc lập |
|-----|---:|-----------------|
| ngành | 3 | HH, CNHH, HD |
| dòng học phần | 287 | HH 101 + CNHH 106 + HD 80 (dòng có mã ở cột 2) |
| mã khác nhau | 188 | khớp |
| lặp trong cùng file (đã gộp) | 0 | khớp |
| mã có sẵn | 169 | khớp (so baseline.json) |
| mã mới của khoa | 19 | khớp; không mã nào có ở 25 file khung của các khoa khác |
| mã mới nhiều đơn vị | 0 | |
| mã khối chung mới | 0 | không mã mới nào ở khối I/II |
| cặp (môn, ngành) | 21 | 18 mã một ngành + CHE1132 ở cả 3 ngành |
| tập cùng tên | 6 | |
| nhóm mới | 3 | |
| tên mang hậu tố | 6 | |
| nối liên khoa | 0 | |
| mã có sẵn đổi nhóm | 3 | CHE1077, CHE1088, CHE2058 |
| ứng viên chưa nối | 0 | không có môn ngoài tab (cả baseline lẫn mã mới của đơn vị khác) trùng tên |

Soát: 10 dòng ngẫu nhiên (`random.seed("hoa-web")`) rồi cả 19 dòng, so từng ô với file khung: mã, tên (trước hậu
tố, sau luật chính tả chung), số TC, ngành đều khớp; không mã nào có ở ngành không ghi.

## Ngành

Không thêm ngành (đều có sẵn, khoa `hoa-hoc`).

| id | Tên | Nhãn hậu tố | sort_order | Thư mục nguồn | Mã ngoài khối I/II |
|----|-----|-------------|-----------:|---------------|-------------------:|
| HH | Hóa học | Hóa học | 6 | `hoa-hoc` | 84 |
| CNHH | Công nghệ kỹ thuật hóa học | CNKT Hóa học | 7 | `cong-nghe-ki-thuat-hoa-hoc` | 90 |
| HD | Hóa dược | Hóa dược | 9 | `hoa-duoc` | 64 |

Mã mới theo ngành: HH 5 (CHE1077E, CHE1082E, CHE1088E, CHE1091E, CHE1132), CNHH 13 (CHE1132, CHE1201–CHE1212),
HD 3 (CHE1132, CHE2058E, CHE3314).

## Hậu tố

Cả 6 tập cùng tên đều có một môn có sẵn đang hiện tên trần (tên cố định, không đổi được) ⇒ theo luật 6 mọi mã mới
trong tập mang hậu tố ngành, không mã nào giữ tên trần:

- CHE1077E: Hóa học vô cơ 1 (Hóa học) — cạnh CHE1077 "Hóa học vô cơ 1"
- CHE1082E: Cơ sở hóa học phân tích (Hóa học) — cạnh CHE1082
- CHE1088E: Các phương pháp phân tích hiện đại (Hóa học) — cạnh CHE1088
- CHE1091E: Hóa kỹ thuật (Hóa học) — cạnh CHE1091
- CHE1132: Hóa học đại cương 2 (Hóa học, CNKT Hóa học, Hóa dược) — cạnh CHE1052 "Hóa học đại cương 2"
- CHE2058E: Hóa dược đại cương (Hóa dược) — cạnh CHE2058

Không dùng NAME_OVERRIDES (xem mục 2 ở "Cần anh/chị quyết").

## Nhóm

Đã soát từng cặp với tên tiếng Anh, số TC, số giờ trong khung web và bản PDF: đều là cùng một môn (mã E là bản
khác mã của cùng môn; ô tiên quyết trên web ghi hai mã thay thế nhau, vd `CHE1077E/CHE1077`).

### Mới
- `g-hoa-hoa-hoc-vo-co-1`: CHE1077 (có sẵn, NULL → nhóm) + CHE1077E. Cả hai "Inorganic chemistry 1", 3 TC,
  40/0/110 (CHE1077 ở khung web CNHH, HD; CHE1077E ở khung web HH, cùng vị trí mà bản PDF HH đặt CHE1077).
- `g-hoa-cac-phuong-phap-phan-tich-hien-dai`: CHE1088 (có sẵn, NULL → nhóm) + CHE1088E. Cả hai "Modern
  analysis", 3 TC, 42 giờ LT; CHE1088 ở khung PDF HH (STT 51), CHE1088E ở khung web HH (STT 52), cùng vị trí.
- `g-hoa-hoa-duoc-dai-cuong`: CHE2058 (có sẵn, NULL → nhóm) + CHE2058E. Cả hai "Medicinal chemistry", 3 TC,
  42 giờ LT (PDF Hóa dược / web Hóa dược); tiên quyết trên web ghi `CHE2058/CHE2058E`.

### Nhập nhóm có sẵn
- `g-hoa-co-so-hoa-hoc-phan-tich` + CHE1082E (cùng "Analytical chemistry", 3 TC, 42/0/108 như CHE1082 ở khung web
  CNHH, HD; thành viên cũ CHE1082, CHE2116, CHE2116E).
- `g-hoa-hoa-ky-thuat` + CHE1091E (cùng "Chemical engineering", 3 TC, 42/0/108 như CHE1091; thành viên cũ CHE1091,
  CHE2120, CHE2120E).
- `g-hoa-hoa-hoc-dai-cuong-2` + CHE1132 (thành viên cũ CHE1052, CHE1095E). CHE1132 là "Accelerated chemistry 2"
  bản mới **4 TC** (56/0/144), CHE1052 bản cũ 3 TC (42 giờ LT); trên web cả ba ngành dùng CHE1132 ở đúng chỗ
  CHE1052 của bản PDF, tiên quyết ghi `CHE1132E/CHE1132/CHE1052` ⇒ chung tài liệu hợp lý.

### Liên khoa
Không có (mọi nhóm trên chỉ có thành viên khoa `hoa-hoc`).

## Sửa chính tả & sửa mã

- Luật chung trúng 30 tên trong 3 file khung (Hoá 13, hoá 10, Kĩ 3, kĩ 4); trên 19 mã mới chỉ đổi 3 tên:
  CHE1201 "Kĩ thuật" → "Kỹ thuật"; CHE1207, CHE1208 "Hoá môi trường" → "Hóa môi trường". Còn lại là mã có sẵn,
  đơn vị bổ sung không ghi gì.
- Luật chính tả riêng (duyệt 10/10/2026, mục 1 dưới): `\bNhiện liệu\b` → `Nhiên liệu`, trúng đúng 1 tên:
  CHE1211 "Nhiện liệu sạch" → "Nhiên liệu sạch" (lỗi chữ trên web, tên Anh "Clean fuel").
- CODE_FIXES của khung CNHH: `CHE1079E` → `CHE1079` (7 ô tiên quyết), `CHE3045E` → `CHE3045` (9 ô tiên quyết); chỉ
  ở cột tiên quyết nên không đổi gì trong danh mục.

## Lệch TC

- Trong khung: không có (mỗi mã mới một số TC ở mọi ngành).
- So với DB (mã có sẵn giữ số cũ): **CHE4051 Khóa luận tốt nghiệp (CLC, Hóa dược)**: DB 10 TC, web (CNHH, HD) ghi
  7, nhưng số giờ web in 75/70/355 = 500 = 50 × 10 ⇒ web tự lệch; bản PDF ghi 10.

## Mã có sẵn đổi nhóm

| Mã | id | Khoa | NULL → nhóm |
|----|----|------|-------------|
| CHE1077 | `che1077` | hoa-hoc | `g-hoa-hoa-hoc-vo-co-1` |
| CHE1088 | `che1088` | hoa-hoc | `g-hoa-cac-phuong-phap-phan-tich-hien-dai` |
| CHE2058 | `che2058` | hoa-hoc | `g-hoa-hoa-duoc-dai-cuong` |

Migration có bước (e) đổi khóa `document_chunks` (tài liệu đã chunk của ba môn này đi theo khóa nhóm mới).

## Ứng viên chưa nối

Không có.

## Cần anh/chị quyết

1. **Đã quyết 10/10/2026: sửa.** CHE1211 "Nhiện liệu sạch" → "Nhiên liệu sạch" bằng `SPELLING_FIXES` riêng
   trong `hoa-web/config.py` (mục Sửa chính tả).
2. **Hậu tố ngành không phân biệt được trong cùng ngành.** Môn có sẵn cũng gắn đúng ngành đó, nên sinh viên thấy
   hai dòng gần giống nhau: HH thấy "Hóa học vô cơ 1" (CHE1077) và "Hóa học vô cơ 1 (Hóa học)" (CHE1077E), tương
   tự CHE1082E, CHE1088E, CHE1091E; HD thấy "Hóa dược đại cương" (CHE2058) và "… (Hóa dược)" (CHE2058E); cả ba
   ngành thấy "Hóa học đại cương 2" (CHE1052, 3 TC) và "Hóa học đại cương 2 (Hóa học, CNKT Hóa học, Hóa dược)"
   (CHE1132, 4 TC). Tài liệu dùng chung nên không hại; muốn tên rõ hơn (vd "(4 TC)", "(bản E)") thì đặt
   `NAME_OVERRIDES`.
3. **21 cặp (mã có sẵn, ngành) trên web mà DB chưa có, đơn vị bổ sung cố ý không thêm (luật):** CNHH 14 mã (đều
   đang gắn CNHH_CLC: CHE1065E, CHE1075E, CHE1133, CHE2147E, CHE3027E, CHE3037E, CHE3046E, CHE3251E, CHE3259E,
   CHE3263E, CHE3266E, CHE3269E, CHE3303E, CHE4051 — khung web CNHH có vẻ đã gộp các môn của bản CLC); HH 3
   (CHE1065E, CHE1084E, CHE2114E); HD 4 (CHE3013, CHE3140, CHE3303, CHE3306). Muốn sinh viên các ngành này thấy
   chúng thì cần migration riêng.
4. **CHE4051: DB 10 TC, web 7 TC** (mục Lệch TC). Giữ 10; nếu chương trình mới thật sự 7 TC thì cần migration riêng.
