# Quy cách file ngành bản web (trang tuyển sinh HUS)

Nguồn: https://tuyensinh.hus.vnu.edu.vn/dai-hoc/nganh-hoc, 28 ngành chuẩn của 8 khoa (không gồm CLC, Tài năng, Tiên tiến). Mọi file `.md` trong thư mục này do script sinh ra, **không sửa tay**; muốn sửa thì sửa script hoặc các bảng hằng số trong `parse_hus_web.py` rồi chạy lại.

```
python -I curriculum/hus_web/fetch_hus_web.py              # tải trang + 2 PDF khung (bỏ qua file đã có; --force để tải lại)
python -I curriculum/hus_web/parse_hus_web.py              # sinh <khoa>/<ngành>/NN_*.md + INDEX.md (2 PDF cần PyMuPDF)
python -I curriculum/hus_web/parse_hus_web.py --survey     # khảo sát khuôn 28 trang, không ghi file
python -I curriculum/hus_web/check_kct.py check-all        # kiểm mọi file khung
python -I curriculum/hus_web/check_kct.py check <file.md>  # kiểm một file, in cả cây nhóm
```

`page.html`, `nganh-hoc.html` và 2 file PDF khung bị gitignore; `FETCH_LOG.md` ghi sha256 của bản chụp đã dùng. Chạy `parse_hus_web.py` hai lần cho kết quả giống nhau từng byte.

## Cây thư mục

`<id khoa>/<ngành>/NN_<mục>.md`. Id khoa là id trong DB (`toan-co-tin`, `vat-ly`, `hoa-hoc`, `sinh-hoc`, `kttv-hd`, `moi-truong`, `dia-li`, `dia-chat`), tên thư mục ngành lấy từ đoạn cuối URL, bỏ dấu.

Mỗi mục của trang là một file. Số `NN` đánh theo **tên** mục, không theo vị trí, vì nhiều trang xếp mục khác thứ tự:

| NN | File | Tên mục | Cách viết khác trên trang |
|----|------|---------|---------------------------|
| 01 | `01_gioi_thieu_chung.md` | Giới thiệu chung | |
| 02 | `02_chuan_dau_ra.md` | Chuẩn đầu ra | |
| 03 | `03_khung_chuong_trinh.md` | Khung chương trình đào tạo | |
| 04 | `04_trien_vong_nghe_nghiep.md` | Triển vọng nghề nghiệp | |
| 05 | `05_hoc_phi_hoc_bong_va_moi_truong_hoc.md` | Học phí, học bổng và môi trường học | Học phí - Học bổng - Môi trường học |
| 06 | `06_nghien_cuu_ung_dung.md` | Nghiên cứu ứng dụng | |
| 07 | `07_hoat_dong_sinh_vien.md` | Hoạt động sinh viên | Hoạt động của sinh viên |
| 08 | `08_sinh_vien_va_cuu_sinh_vien_tieu_bieu.md` | Sinh viên và cựu sinh viên tiêu biểu | Sinh viên, cựu sinh viên tiêu biểu |
| 09 | `09_danh_gia_cua_nha_tuyen_dung.md` | Đánh giá của nhà tuyển dụng | |

- Mục 08 có tên và chuyện của người thật nên repo **không kèm** các file này (`.gitignore`); chạy `parse_hus_web.py` sẽ sinh lại ở máy.
- Mục **không có** trên trang: không có file; `INDEX.md` ghi ở cột Thiếu mục (số file + số mục thiếu = 9).
- Mục có trên trang nhưng rỗng: nội dung là `_(Trang gốc để trống mục này.)_`.
- Mục chỉ có chữ giữ chỗ ("Đang cập nhật", "Chưa có dữ liệu", lặp lại tên mục…): `_(Trang gốc để trống mục này, chỉ ghi: "<nguyên văn>".)_`.

## Các mục văn xuôi (mọi mục trừ 03)

```
# <Tên mục> - Ngành <tên ngành>

**Khoa:** <tên khoa trên trang> (`<id khoa>`)
**Nguồn:** <URL trang ngành>
**Tên mục trên trang:** <chỉ có khi trang viết khác tên chuẩn>

<nội dung>
```

Nội dung chuyển từ HTML: đoạn, đậm/nghiêng, danh sách, link, bảng markdown (ô gộp chỉ hiện chữ ở vị trí đầu). Ảnh chỉ giữ link `![alt](URL tuyệt đối)`, không tải về; thẻ `<a>` chỉ bọc ảnh (lightbox) thì bỏ link, giữ ảnh. Khoảng trắng, NBSP, ký tự vô hình được gộp; chữ chuẩn NFC.

## File khung `03_khung_chuong_trinh.md`

Giữ khuôn của `curriculum/kct_hoa/SPEC.md` (bản PDF) để `check_kct.py` / `gen_*_v2.py` dùng lại được, bỏ cột Trang:

````
# Khung chương trình đào tạo - Ngành <tên ngành>

**Khoa:** <tên khoa> (`<id khoa>`)
**Nguồn:** <URL trang ngành>
**Tổng số tín chỉ:** <số ở dòng Tổng cộng>

| STT | Mã học phần | Học phần | Tên tiếng Anh | Số TC | LT | TH | Tự học | Tiên quyết | Ghi chú |
|-----|-------------|----------|---------------|:-----:|:--:|:--:|:------:|------------|---------|
| … mỗi dòng của bảng khung trên web một dòng, đúng thứ tự … |

## Ghi chú của tài liệu

(phần dưới bảng trên web, vd "Chú ý. Dấu “/” trong danh sách các học phần tiên quyết mang nghĩa “hoặc”.")

## Tóm tắt yêu cầu chương trình đào tạo

(phần "1. Tóm tắt yêu cầu…" của mục: tổng TC, TC từng khối, cách tính tín chỉ và giờ học tập)

## Ghi chú khi chép

(do script sinh: mọi chỗ chép khác chữ trên web hoặc web in sai/mâu thuẫn)
````

- Bảng đứng trước mọi `##` (`parse_document` coi mọi dòng sau `##` là phần ghi chú). Tiêu đề trong phần chữ hạ xuống `###`.
- Trang mà mục Khung chỉ có link PDF (Sinh dược học, Công nghệ bán dẫn): bảng lấy từ file PDF, xem mục dưới. Chưa tải PDF thì file 03 chỉ có phần đầu và câu `Trang gốc chỉ có file PDF, chưa tải về: <URL PDF>`; `check_kct.py check-all` bỏ qua file đó.

### Khung lấy từ file PDF

2 ngành Sinh dược học và Công nghệ bán dẫn: mục Khung trên web chỉ có link PDF. `fetch_hus_web.py` (`PDF_FILES`) lưu PDF cạnh `page.html`, đúng tên file trong link; có file đó thì `parse_hus_web.py` đọc bảng bằng `pdf_khung.py` (cần PyMuPDF). Hai file xuất từ Word, có lớp chữ, không phải ảnh scan, nên không OCR.

Khác bản web:

- Phần đầu thêm dòng `**File PDF:** <URL PDF>` ngay trước `**Tổng số tín chỉ:**`.
- Cột Tên tiếng Anh: tên Anh là các dòng **in nghiêng toàn bộ ở cuối** ô Học phần; chữ nghiêng đứng trước đó (vd chú thích trong ngoặc in nghiêng vắt qua nhiều dòng) là chữ Việt. Bản PDF Công nghệ bán dẫn không có tên tiếng Anh: cột để trống, không báo thiếu.
- LT / TH / Tự học chép theo PDF. Sinh dược học tính 15 giờ/TC (LT + TH + Tự học = 15 × TC ở mọi dòng có số giờ), khác 50 giờ/TC của web; Ghi chú khi chép ghi rõ.
- Dòng nhóm có chú thích trong ngoặc kèm dấu chấm sau (`… (không trùng với 04 học phần đã chọn của nhóm V.2).`): chú thích chuyển sang Ghi chú như quy tắc đặc biệt 1, giống dòng tương ứng của ngành Công nghệ sinh học trên web.
- Ghi chú của tài liệu: chữ dưới bảng ở trang cuối; dòng thụt vào so với lề trái mở đoạn mới.
- Tóm tắt yêu cầu: PDF in nhãn ở cột trái, số tín chỉ ở cột phải cùng hàng với dòng đầu của nhãn. Mỗi số gắn vào đúng một nhãn cùng hàng; dòng nhãn không mở bằng `-` / `+` là dòng nối. Ra markdown: dòng tổng là đoạn thường, mục `-` là gạch đầu dòng, mục `+` thụt 2 dấu cách.
- Ghi chú khi chép luôn mở đầu bằng `Khung lấy từ file PDF (…)`, rồi ghi chú về tên tiếng Anh và số giờ/TC (nếu khác 50), các ghi chú như bản web, cuối cùng là `PDF_REMARKS` (Sinh dược học: bộ mã khác cả 26 trang web, chốt mã khi nạp khoa Sinh).

Cách đọc bảng (`pdf_khung.py`):

- Mỗi trang đúng một bảng; `page.find_tables()` chỉ dùng để lấy khung bao.
- Đường kẻ là hình chữ nhật mỏng hoặc đoạn thẳng; hình chữ nhật to là nền xám của dòng khối, bỏ qua (`find_tables` coi cạnh nền xám là đường kẻ nên cắt vụn dòng khối của Sinh dược học thành 3–6 dòng).
- Dòng = dải giữa hai đường kẻ ngang chạy hết bề rộng bảng. Cột = 8 cột theo đường kẻ dọc, như nhau trên mọi trang. Ô gộp chỉ có ở hàng tiêu đề (`Số giờ học tập` phủ 3 cột); hàng tiêu đề lặp lại ở đầu mỗi trang, nhãn phải giống trang 1.
- Chữ lấy theo **thứ tự ký tự trong file**, không sắp theo tọa độ: dấu tổ hợp đi ngay sau chữ gốc nên chuẩn NFC ra đúng chữ. Sắp theo x (như `find_tables().extract()`) làm vỡ dấu (`va ̀`, `Haǹ`) và chèn dấu cách vào mã (`PHY1 107`). Ký tự vào ô theo tâm; dấu cách và dấu tổ hợp theo ký tự đứng trước; trong một ô, đổi đường chân chữ là sang dòng mới.
- Chữ ngoài bảng: bỏ số trang (dòng chỉ có chữ số ở đầu hoặc chân trang); chữ trên bảng ở trang 1 là phần tóm tắt, chữ dưới bảng ở trang cuối là ghi chú; chữ ở chỗ khác thì dừng.

### Quy tắc từng cột

| Cột | Quy tắc |
|-----|---------|
| STT | Như web: số La Mã, `V.2`, `V.3.1`, số thứ tự, hoặc trống. Trang dùng danh sách tự đánh số (`<ol start="n">`) thì lấy số trình duyệt hiển thị. |
| Mã học phần | Như web. |
| Học phần | Tên tiếng Việt. Dòng nhóm/khối: tên nhóm. |
| Tên tiếng Anh | Tên tiếng Anh của học phần; dòng nhóm thường trống. |
| Số TC | Như web, bỏ dấu cách quanh `/` (`15/ 48` → `15/48`). Trống thì để trống. |
| LT / TH / Tự học | Số giờ học tập Lí thuyết / Thực hành / Tự học, như web. Bản web: LT + TH + Tự học = 50 × TC (bản PDF Sinh dược học: 15 × TC). |
| Tiên quyết | `/` (hoặc) viết liền; các cụm cách nhau bằng dấu cách, `,` hay `;` (và) nối bằng `, `. Ngoặc nhóm giữ nguyên: `(MAT1202, MAT3507)/MAT3304`. |
| Ghi chú | Cột Ghi chú của web (chỉ trang Toán học có, đang rỗng) và các chú thích theo quy tắc dưới, nối bằng `; `. |

Chính tả, viết hoa, cách bỏ dấu giữ nguyên như web (`Hoá`/`Hóa`, `Lí`/`Lý`…), không sửa giùm.

### Cách tách tên Việt / Anh

Web ghi tên tiếng Anh theo năm kiểu, script nhận cả năm:

1. Cùng ô, tiếng Anh in nghiêng (`VI<br><em>EN</em>`).
2. Tiếng Anh ở một `<tr>` riêng ngay sau dòng chính; các ô khác của dòng chính mang `rowspan=2`. Tên Việt dài xuống nhiều dòng thì nối lại.
3. Cùng ô, chữ đứng, tiếng Anh ở dòng riêng (`<br>`/`<p>`): các dòng đầu có dấu tiếng Việt là tên Việt, các dòng sau không dấu là tên Anh.
4. Cùng ô, cùng một dòng chữ đứng (GEO1112, GEO3121 ngành Khoa học thông tin địa không gian): cắt ở từ viết hoa đầu tiên mà từ đó trở đi không còn chữ có dấu.
5. Tên Anh chỉ nghiêng một phần, phần đầu chữ đứng dính sau tên Việt (MAT3389 ngành Khoa học dữ liệu: `Quy hoạch thực nghiệm Introduction to *Design of Experiments*`): phần chữ đứng không dấu, có hư từ tiếng Anh, ở cuối tên Việt được đưa sang tên Anh.

Kiểu 4 và 5 được ghi vào Ghi chú khi chép của từng dòng.

### Quy tắc đặc biệt

1. **Chú thích trong ngoặc → Ghi chú** (bỏ cặp ngoặc): phần tiếng Anh nằm trọn trong ngoặc (kể cả có dấu chấm sau), vd `(không trùng với 04 học phần đã chọn của nhóm V.2).`; hoặc đuôi `(...)` của tên dòng khối/nhóm, vd `Khối kiến thức chung (chưa tính Giáo dục thể chất, …)` → Học phần `Khối kiến thức chung`, Ghi chú `chưa tính Giáo dục thể chất, …`. Tên học phần có ngoặc thì giữ nguyên.
2. **Ký hiệu `(*)`, `(**)`** sát tên: bỏ khỏi tên, ghi vào Ghi chú (chưa gặp trên web).
3. **Dòng Tổng cộng**: chữ "Tổng cộng" luôn ở cột Học phần, STT và Mã để trống (có trang gộp ô từ cột STT).
4. **GDTC / GDQP / Kỹ năng bổ trợ thiếu mã** (dòng có STT số, tên bắt đầu bằng "Giáo dục thể chất" / "Giáo dục quốc phòng" / "Kỹ năng bổ trợ", không mã — ngành Toán học và bản PDF Sinh dược học): điền `PES1000` / `CME1000` / `HUS1012` như các trang khác, Ghi chú `web không ghi mã` (bản PDF: `PDF không ghi mã`).
5. **STT in sai** (`STT_FIXES` trong `parse_hus_web.py`): chép STT đúng, Ghi chú khi chép ghi "web ghi STT `X` → chép `Y`" kèm lý do. Hiện có 6 chỗ ở Khoa học vật liệu, Hóa học, CNKT hóa học, Công nghệ sinh học.
6. **Web in sai mã hoặc số giờ** (`SOURCE_ERRATA`): chép nguyên văn, Ghi chú khi chép ghi giá trị nhiều khả năng đúng; mỗi lỗi một ghi chú, liệt kê mọi dòng mắc lỗi đó. Hiện có:
   - mã: `G304E` (CNKT môi trường);
   - tiên quyết: `MAT3507MAT2323` (Khoa học dữ liệu), `GE02059` (Địa chất học), `PHI1106` (3 trang Địa lí, nghi `PHI1006`), `CHE1079E` / `CHE3045E` (CNKT hóa học, mã bản CLC; khung có `CHE1079` / `CHE3045`);
   - số giờ (LT/TH/Tự học không cộng ra 50 × TC):
     - `FLF1207` ở 4 trang Địa lí ghi TH 25 (các trang khác 50);
     - `CME1000`, `PES1000` ở Quản lý phát triển đô thị và bất động sản: cột giờ lệch lên một dòng;
     - `CHE4051` ở CNKT hóa học và Hóa dược: số giờ của bản 10 TC cũ;
     - khóa luận `HMO1905` (Tài nguyên và môi trường nước), `MAT4080` (KHMT&TT), `MAT4082` (Toán tin): lệch so với 75/60/215 của các khóa luận 7 TC khác.
7. **Số TC dòng nhóm mâu thuẫn với các dòng con** ngay trên web hoặc bản PDF (`SOURCE_INCONSISTENCIES`): chép nguyên văn, Ghi chú khi chép ghi chỗ mâu thuẫn. Hiện có 7 chỗ ở Khoa học dữ liệu, Địa lý tự nhiên, CNKT hóa học, Hóa dược, Công nghệ sinh học, Công nghệ bán dẫn (PDF: V.2 ghi 18/39, 14 học phần cộng 42, phần tóm tắt ghi 18/42).

Gặp chỗ bảng lệch khuôn mà các bảng hằng số chưa có (mã lạ, STT lạ, ô ngoài cột, tên không tách được…), `parse_hus_web.py` dừng và in chỗ lệch thay vì đoán.

## `check_kct.py` bản web

Chép từ `curriculum/kct_hoa/check_kct.py`, giữ `parse_document` / `FIELDS` (bỏ `page`). Khác bản PDF:

- Bỏ cột Trang và phép kiểm C9.
- C2: giờ = 50 × TC (bản PDF Khoa Hóa 15 × TC); số giờ/TC theo ngành ở `HOURS_PER_CREDIT_BY_MAJOR` (Sinh dược học 15).
- Dòng tổng nhận cả `Tổng cộng:` (bản PDF Sinh dược học in kèm dấu hai chấm).
- Không tính vào tổng: `PES1000`, `CME1000`, `HUS1012` (Kỹ năng bổ trợ).
- Nhóm con nhiều cấp (`V.3.1` nằm dưới `V.3`).
- Nhóm có STT mà học phần con cũng có STT (vd `58 Các học phần thay thế Khóa luận`) giữ các học phần đó đến dòng khối/nhóm kế tiếp.
- Nhóm không ghi TC (nhóm "các học phần thay thế khóa luận", các hướng chuyên sâu) do nhóm cha kiểm: mỗi nhánh thay thế phải đủ số TC khai báo.
- Dòng nhóm trỏ sang nhóm khác (`… tại mục V.2`, `… từ nhóm V.2`) không cần dòng con, đóng góp đúng số TC khai báo.
- Nhóm `X/Y` có các hướng chuyên sâu con: Y so với tổng số TC các hướng đưa ra (V.2 12/37 = V.2.1 12/14 + V.2.2 12/23).
- C6 tách mã theo cả `,` và `/`, bỏ ngoặc; chỉ WARN khi không mã nào trong cụm "hoặc" có trong ngành.
- C7: mã lặp ở nhóm định hướng khác chỉ INFO; lặp trong cùng nhóm hoặc khác số TC là ERROR.
- C10 (mới): dòng Tổng cộng = "Tổng số tín chỉ của chương trình đào tạo" ở mục tóm tắt.
- Các mục 6, 7 ở trên chỉ báo WARN, qua danh sách có tên trong `check_kct.py`.
- Lệnh `check-all` kiểm mọi file khung (28 file), chỉ bỏ qua ngành mà file PDF khung chưa tải về.
