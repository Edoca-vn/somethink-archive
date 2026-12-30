# Quyết định nạp danh mục — đơn vị toan-web (migration 080)

Đơn vị bổ sung: khoa Toán đã nạp từ bản PDF, ở đây chỉ thêm mã có trên khung bản web mà DB chưa có. Kết quả:
đúng **1 mã mới, MAT3382**, gắn ngành KHDL, vào nhóm có sẵn `g-lt-python`. Không có quyết định riêng nào
(config chỉ khóa số liệu, mọi bảng override để trống).

## Số liệu

| Mục | Số | Đếm lại độc lập |
|-----|---:|-----------------|
| ngành | 4 | TH, TT, KHMT, KHDL |
| dòng học phần | 297 | TH 96 + TT 69 + KHMT 67 + KHDL 65 (dòng có mã ở cột 2) |
| mã khác nhau | 174 | khớp |
| lặp trong cùng file (đã gộp) | 7 | TH: MAT3321, MAT3322, MAT3323, MAT3324, MAT3325, MAT3345; TT: MAT3323 |
| mã có sẵn | 173 | khớp (so baseline.json) |
| mã mới của khoa | 1 | MAT3382 |
| mã mới nhiều đơn vị | 0 | MAT3382 không có ở 24 file khung của các khoa khác |
| mã khối chung mới | 0 | |
| cặp (môn, ngành) | 1 | (MAT3382, KHDL) |
| tập cùng tên | 1 | MAT3382 + MAT3583 |
| nhóm mới | 0 | |
| tên mang hậu tố | 1 | |
| nối liên khoa | 0 | |
| mã có sẵn đổi nhóm | 0 | |
| ứng viên chưa nối | 0 | không có môn ngoài tab (cả baseline lẫn mã mới của đơn vị khác) trùng tên |

## Ngành

Không thêm ngành (đều có sẵn, khoa `toan-co-tin`).

| id | Tên | Nhãn hậu tố | sort_order | Thư mục nguồn | Mã ngoài khối I/II |
|----|-----|-------------|-----------:|---------------|-------------------:|
| TH | Toán học | Toán học | 1 | `toan-hoc` | 68 |
| TT | Toán Tin | Toán Tin | 3 | `toan-tin` | 46 |
| KHMT | Khoa học máy tính | KHMT | 4 | `khoa-hoc-may-tinh-va-thong-tin` | 45 |
| KHDL | Khoa học dữ liệu | KHDL | 5 | `khoa-hoc-du-lieu` | 43 |

## Hậu tố

- **MAT3382: Lập trình cho Khoa học dữ liệu (KHDL)**. Trùng tên trần với MAT3583 "Lập trình cho Khoa học dữ
  liệu" (có sẵn, tên cố định hiện tên trần) ⇒ theo luật 6 mã mới phải mang hậu tố; MAT3382 chỉ ở ngành KHDL ⇒
  nhãn `KHDL`.
- Không dùng NAME_OVERRIDES.

## Nhóm

### Mới
Không có.

### Nhập nhóm có sẵn
- `g-lt-python` (nhóm nền, mọi thành viên thuộc khoa `toan-co-tin` nên tính là "có sẵn", không phải liên khoa):
  thêm **MAT3382**; thành viên cũ MAT3583 "Lập trình cho Khoa học dữ liệu" (KHDL), MAT2318 "Lập trình Python"
  (TH, THTN). Đã soát: MAT3382 trên web và MAT3583 trong bản PDF ngành KHDL cùng tên Việt, cùng tên Anh
  "Programming for Data Science", cùng 2 TC, cùng vị trí (mục V.2.1, môn đầu tiên) ⇒ là một môn, nên chung tài
  liệu là đúng.

### Liên khoa
Không có.

## Sửa chính tả & sửa mã

- Luật chung trúng 13 tên trong 4 file khung (hoá 2, Khoá 1, Kĩ 2, Lí 1, lí 7) nhưng đều là mã có sẵn, đơn vị bổ
  sung không ghi gì cho chúng ⇒ không đổi gì trong DB. Tên MAT3382 không bị luật nào đổi.
- Không có luật chính tả riêng. Không có CODE_FIXES nào thuộc khoa Toán (MAT3507MAT2323 ở ô tiên quyết của
  MAT3534, không nạp).

## Lệch TC

- Trong khung: không có.
- So với DB (mã có sẵn giữ số cũ): **MAT2406 Thống kê ứng dụng** (id `tk-ud`, nhóm `g-tkud`): DB 3 TC, khung web
  ngành TT ghi 4. Bản PDF (Toán Tin, MIM) cũng ghi 4 ⇒ số 3 trong DB là của dòng `tk-ud` cũ, không phải lỗi web.

## Mã có sẵn đổi nhóm

Không có (MAT3583, MAT2318 đã ở `g-lt-python`). Migration không có bước (e) đổi khóa `document_chunks`.

## Ứng viên chưa nối

Không có.

## Cần anh/chị quyết

1. **Đã quyết 10/10/2026: giữ nguyên như dữ liệu web.** **MAT3382 có thể chỉ là mã mới (hoặc mã in khác) của chính MAT3583.** Hai mã cùng tên, cùng TC, cùng vị trí
   trong khung KHDL; dãy mã web MAT3378, 3379, 3381, **3382**, 3383, 3385… cho thấy MAT3382 hợp dãy hơn. Đã làm
   theo luật (mặc định thận trọng): thêm MAT3382 thành môn riêng, chung nhóm ⇒ sinh viên KHDL thấy hai dòng
   "Lập trình cho Khoa học dữ liệu" và "Lập trình cho Khoa học dữ liệu (KHDL)", tài liệu dùng chung. Hậu tố
   `(KHDL)` không phân biệt được vì MAT3583 cũng chỉ thuộc KHDL. Nếu muốn coi là một mã: thêm
   `("khoa-hoc-du-lieu", "MAT3382"): "MAT3583"` vào `decisions.CODE_FIXES` (đơn vị này khi đó không còn mã
   mới nào), hoặc giữ hai mã nhưng đặt tên khác qua `NAME_OVERRIDES`.
2. **MAT2406 Thống kê ứng dụng: DB 3 TC, cả PDF lẫn web ghi 4.** Đơn vị bổ sung không được sửa môn có sẵn; muốn
   sửa thì cần một migration riêng.
3. **Một cặp (mã có sẵn, ngành) trên web mà DB chưa có, đơn vị bổ sung cố ý không thêm (luật):** MAT3359 "Thực
   tập chuyên ngành (Toán học/Toán Tin)" có trong khung web ngành TH nhưng DB chỉ gắn THTN, TT ⇒ sinh viên TH
   không thấy môn này. Muốn gắn thêm TH thì cần migration riêng.
