# Quyết định nạp danh mục — đơn vị dia-chat (migration 087)

## Số liệu

| Mục | Số | Đếm lại từ file khung |
|-----|---:|-----------------------|
| Ngành | 2 | DCH, QLTNMT |
| Dòng học phần | 189 | 101 (Địa chất học) + 88 (Quản lý TN&MT), kể cả 7 dòng FLF và dòng lặp |
| Mã khác nhau | 141 | 22 mã khối I/II + 119 mã khối ngành |
| Lặp trong cùng file (đã gộp) | 7 | DCH: GLO3253, GLO2023, GLO3076 (mỗi mã 1 lần), GLO2209 (2 lần); QLTNMT: GLO2209 (2 lần) |
| Mã có sẵn | 26 | 22 mã khối I/II + MAT1091, MAT1090, PHY1100, PHY1103 (khoa hoa-hoc) |
| Mã mới của khoa | 113 | |
| Mã mới nhiều đơn vị | 2 | CHE1080 (chủ vat-ly), GLO3111 (chủ dia-li) |
| Mã khối chung mới | 0 | |
| Cặp (môn, ngành) | 160 | 22 cặp `chung` + 74 (DCH) + 64 (QLTNMT) |
| Tập cùng tên trong tab | 1 | Tai biến thiên nhiên |
| Nhóm mới | 1 | g-dc-tai-bien-thien-nhien |
| Tên mang hậu tố | 2 | GLO2037, GLO2068 |
| Nối liên khoa | 0 | |
| Mã có sẵn đổi nhóm | 0 | |
| Ứng viên chưa nối | 16 | |

Mọi số trên đã đếm lại bằng script riêng (đọc thẳng bảng chính của 2 file khung + `baseline.json`, không dùng
`gen_catalog`/`check_kct`), khớp `check dia-chat`. Migration chèn 115 môn (113 + 2 nhiều đơn vị), 160 cặp ngành.
`check dia-chat` và `check all` mã thoát 0; `merge` + `sql` chạy hai lần ra file giống nhau từng byte (sha256).
Soát cả 141 dòng file gộp (và 10 dòng ngẫu nhiên `random.seed('dia-chat')` bằng mắt) với file khung: khớp mã,
tên, số TC, ngành. **Chưa làm** (ngoài phạm vi agent đơn vị): thử áp DB test, `verify`, cập nhật
`CATALOG_FINGERPRINT`.

## Ngành

| id | Tên | Nhãn hậu tố | sort_order | Thư mục nguồn | Mã ngoài khối I/II |
|----|-----|-------------|-----------:|---------------|-------------------:|
| DCH | Địa chất học | Địa chất học | 31 | `dia-chat/dia-chat-hoc` | 74 |
| QLTNMT | Quản lý tài nguyên và môi trường | Quản lý TN&MT | 32 | `dia-chat/quan-ly-tai-nguyen-va-moi-truong` | 64 |

19 mã khối ngành dùng cho cả hai ngành: cả 9 mã khối III (MAT1091, GLO2210, GLO2211, MAT1090, PHY1100, PHY1103,
CHE1080, GLO3110, GLO2212), GLO2001, GEO2059, GLO2206, GLO2087, GLO3076, GLO3151, GLO3093, GLO2209, GLO3194, GLO4056.

## Hậu tố

- GLO2037: **Tai biến thiên nhiên (Quản lý TN&MT)** — chỉ ở QLTNMT.
- GLO2068: **Tai biến thiên nhiên (Địa chất học)** — chỉ ở DCH.

Hai mã mới của khoa cùng tên, mỗi mã dùng ở đúng 1 ngành ⇒ hòa ⇒ cả hai mang hậu tố (luật 6), không mã nào giữ
tên trần. Không dùng `NAME_OVERRIDES`.

## Nhóm

### Mới
- `g-dc-tai-bien-thien-nhien` (Tai biến thiên nhiên): GLO2037, GLO2068. Slug tự sinh, không cần `GROUP_OVERRIDES`.

### Nhập nhóm có sẵn
Không có. (Các mã có sẵn MAT1091 `g-gt1`, MAT1090 `g-dstt`, HUS1011 `g-thcs`, HUS1021/1022/1023/1024 vẫn ở nhóm
cũ, không đổi gì.)

### Liên khoa
Không có: không tên môn mới nào trùng khít tên một thành viên của 16 nhóm nền.

## Sửa chính tả & sửa mã

- Luật chính tả chung trúng **0** tên trong đơn vị này; không có luật riêng (`SPELLING_FIXES = []`). Không thấy lỗi
  chữ nào trong nguồn.
- Giữ nguyên cách viết hoa như bản in, vd "Quản lý tài nguyên Địa chất" (GLO3161), "Luật và chính sách Khoáng sản
  Việt Nam" (GLO3154), "Thực tập Điều tra, khảo sát địa chất" (GLO3168), "Địa chất Đệ tứ" (GLO2095).
- Tên môn có sẵn giữ theo DB dù khung in khác: PEC1008 (khung "Mác -Lênin"), CME1000 (khung "Quốc phòng - An
  ninh"), HUS1021 (khung "trái đất" viết thường), HUS1024 (DB "Nhập môn Robotic", khung "Nhập môn Robotics").
- Sửa mã: không có `CODE_FIXES` nào cho đơn vị này. GE02059 (DCH, STT 32, cột Tiên quyết của GLO2058) là lỗi gõ
  của GEO2059 ở ô tiên quyết — cột này không nạp vào DB, bỏ qua.

## Lệch TC

- Trong khung: 0 (mọi mã lặp đều cùng số TC).
- So với DB (26 mã có sẵn): 0.

## Mã có sẵn đổi nhóm

Không có ⇒ migration không có bước (e) đổi khóa `document_chunks`.

## Ứng viên chưa nối

Tên trần trùng môn ngoài tab khoa; luật 8 chỉ nối qua nhóm nền nên **không nối**:

- Môn chung chung (đúng là không nên nối): Khóa luận tốt nghiệp GLO4056 (↔ 24 mã của 7 khoa); Phương pháp nghiên
  cứu khoa học GLO2206 (↔ CHE3303, CHE3303E, EVS1105E, EVS1233, GEO1103, MAT1201, MAT1204, MAT2315, PHY2000); Thực
  tập thực tế GLO3194 (↔ EVS1123, EVS1219, EVS1256, PHY3454); Khởi nghiệp GLO2209 (↔ EVS1218).
- Môn có nội dung có thể giống nhau:
  - Địa chất đại cương: GLO2001 ↔ GEO1113 (dia-li)
  - Bản đồ đại cương: GLO2211 ↔ GEO1105 (dia-li)
  - Tai biến thiên nhiên: GLO2037, GLO2068 ↔ GEO1119 (dia-li)
  - Khoa học môi trường đại cương: GLO2214 ↔ EVS1104 (moi-truong), EVS2302 (kttv-hd)
  - Sinh thái học: GLO3070 ↔ BIO1220, BIO2142 (sinh-hoc)
  - Phân tích môi trường: GLO1108 ↔ CHE3037, CHE3037E (hoa-hoc)
  - Đánh giá tác động môi trường: GLO3122 ↔ EVS1114, EVS1160 (moi-truong), GEO1159 (dia-li), HMO1173 (kttv-hd)
  - Địa chất môi trường: GLO3111 ↔ EVS1153 (moi-truong)
  - Thủy văn đại cương: HMO2075 ↔ HMO2021 (kttv-hd)
  - Hải dương học đại cương: HMO3600 ↔ HMO1129 (kttv-hd)
  - Tài nguyên nước Việt Nam: GLO1109 ↔ HMO1181 (kttv-hd)
  - Quản lý tài nguyên và môi trường biển: GLO1115 ↔ HMO1154 (kttv-hd)

## Cần anh/chị quyết

1. **Tai biến thiên nhiên**: GLO2068 (DCH) và GLO2037 (QLTNMT) cùng tên, cùng tên tiếng Anh "Natural Disasters",
   cùng 3 TC ⇒ đang để 2 môn, chung nhóm, cả hai mang hậu tố ngành. GEO1119 (dia-li) cùng tên nhưng không nối
   (mặc định thận trọng). Giữ vậy hay nối cả GEO1119?
2. **Đã quyết 10/10/2026: giữ nguyên như dữ liệu web.** **GLO2101 "Thích ứng và giảm nhẹ biến đổi khí hậu"** (DCH) và **GLO3228 "Giảm nhẹ và thích ứng biến đổi khí
   hậu"** (QLTNMT): cùng tên tiếng Anh "Climate change mitigation and adaptation", cùng 3 TC, nhưng tên Việt khác
   thứ tự ⇒ luật không gom, đang là 2 môn riêng không chung nhóm. Có muốn chung nhóm không (cần sửa ở
   `decisions.py`/công cụ, config đơn vị không làm được)?
3. **Khoa phụ trách của mã mang tiền tố khoa khác** (theo luật, không đổi): GEO2059 Cơ sở viễn thám và GIS (tiền tố
   GEO của Địa lý) và HMO2075, HMO3534, HMO3600 (tiền tố HMO của KTTV-HĐ) thuộc khoa dia-chat vì chỉ khoa này dùng;
   ngược lại GLO3111 Địa chất môi trường (tiền tố GLO) thuộc khoa **dia-li** vì dia-li (086) dùng chung và có số
   migration nhỏ hơn (luật 3). Giữ như luật?
4. **Ứng viên chưa nối có nội dung có thể giống nhau** (danh sách thứ hai ở mục trên, nhất là HMO2075↔HMO2021,
   HMO3600↔HMO1129, GLO2001↔GEO1113, GLO2211↔GEO1105): đang không nối. Muốn chung tài liệu thì phải thêm nhóm nền ở
   `decisions.py` (ảnh hưởng mọi đơn vị).
5. HUS1024 trong DB tên "Nhập môn Robotic", khung bản web in "Nhập môn Robotics" — môn khoa `chung` có sẵn nên giữ
   nguyên; sửa thì làm migration riêng.
