# Quyết định nạp danh mục — đơn vị sinh-hoc (migration 083)

Khoa `sinh-hoc`, nạp cả khoa, 3 ngành mới SH, CNSH, SDH. Nguồn: 3 file
`curriculum/hus_web/sinh-hoc/<ngành>/03_khung_chuong_trinh.md`. Config không có override nào: `check` báo
**Cần quyết định 0**, mọi chỗ đều do luật chung quyết. Các chỗ đã giữ theo mặc định thận trọng nằm ở mục cuối.

## Số liệu

| Số liệu | `check` | Đếm lại từ file |
|---------|--------:|-----------------|
| ngành | 3 | SH, CNSH, SDH |
| dòng học phần | 280 | SH 95 + CNSH 104 + SDH 81 (grep dòng có mã ở cột 2, và script đọc bảng riêng) |
| mã khác nhau | 204 | 204 |
| lặp trong cùng file (đã gộp) | 1 | BIO1136 ở CNSH (nhóm V.2.2 và V.2.3) |
| mã có sẵn | 32 | 26 khoa chung + 5 khoa Hóa (CHE1058, CHE1083, CHE1191, PHY1104, PHY1159) + 1 khoa Toán (MAT1101) |
| mã mới của khoa | 168 | 163 BIO + 5 CHE |
| mã mới nhiều đơn vị | 3 | CHE1080 (chủ vat-ly), CHE1057 và CHE1081 (chủ sinh-hoc) |
| mã khối chung mới | 1 | INM1001 |
| cặp (môn, ngành) | 240 | 240 cặp ở bước (c) của migration |
| tập cùng tên | 29 | 27 tập toàn mã mới của khoa + CHE1021/CHE1058 + nhóm Tin học cơ sở |
| nhóm mới | 27 | 27 nhóm `g-sinh-*` |
| tên mang hậu tố | 54 | 53 mã BIO + CHE1021 |
| mã mới nối liên khoa | 2 | CHE1021, INM1001 |
| mã có sẵn đổi nhóm | 0 | |
| ứng viên chưa nối | 9 | |

Migration chèn 172 môn mới (168 + 3 + 1). Chạy `merge` + `sql` hai lần cho ra file giống nhau từng byte
(sha256 trùng). Soát 10 dòng ngẫu nhiên (`random.seed("sinh-hoc")`): BIO2400, MAT1060, FLF1107, BIO1223,
BIO1157, BIO1162, BIO1109E, BIO1155, BIO1195, BIO3391 — mã, tên, số TC, ngành đều khớp file khung. Ngoài ra đã
so cả 204 dòng của file gộp: ngành và số TC khớp nguồn, tên môn có sẵn không đổi.

## Ngành

| id | Tên | Nhãn hậu tố | sort_order | Thư mục nguồn | Mã ngoài khối I/II |
|----|-----|-------------|-----------:|---------------|-------------------:|
| SH | Sinh học | Sinh học | 17 | `sinh-hoc` | 73 |
| CNSH | Công nghệ sinh học | Công nghệ sinh học | 18 | `cong-nghe-sinh-hoc` | 81 |
| SDH | Sinh dược học | Sinh dược học | 19 | `sinh-duoc-hoc` | 59 |

Sinh dược học chép từ bản PDF nên giữ mã của PDF (đã chốt ở luật 9): INM1001 Tin học cơ sở là mã khối chung
mới, vào nhóm `g-thcs` cùng HUS1011, INM1000; GEO1050, PHY1070, MAT1060, PHY1020 là mã chung có sẵn (đã ở
`g-khtdss`, `g-nmiot`, `g-nmptdl`, `g-nmrobotic`), chỉ gắn ngành `chung` như vốn có.

## Hậu tố

Luật: trong một tập cùng tên, mã mới dùng ở nhiều ngành nhất giữ tên trần, các mã còn lại mang hậu tố ngành; hòa
thì mọi mã mang hậu tố. Không có `NAME_OVERRIDES`.

**Có một mã giữ tên trần** (mã đó học ở 2 ngành, mã kia ở 1 ngành):

| Tên trần | Giữ tên trần | Mang hậu tố |
|----------|--------------|-------------|
| Di truyền học | BIO2047 (CNSH, SDH) | BIO1249 (Sinh học) |
| Hóa sinh học các hợp chất có hoạt tính sinh học | BIO1161 (SH, CNSH) | BIO2140 (Sinh dược học) |
| Phương pháp luận trong nghiên cứu khoa học sự sống | BIO1187 (SH, CNSH) | BIO2134 (Sinh dược học) |
| Sinh học người | BIO3252 (SH, CNSH) | BIO2138 (Sinh dược học) |
| Sinh lý học người và động vật | BIO1213 (SH, CNSH) | BIO2128 (Sinh dược học) |
| Thống kê sinh học | BIO2130 (CNSH, SDH) | BIO1253 (Sinh học) |
| Thực tập thiên nhiên | BIO1165 (SH, CNSH) | BIO2143 (Sinh dược học) |
| Vi sinh vật học | BIO1241 (SH, CNSH) | BIO2049 (Sinh dược học) |

**Hòa, mọi mã mang hậu tố** (mỗi mã một ngành):

| Tên trần | (Sinh học) | (Công nghệ sinh học) | (Sinh dược học) |
|----------|------------|----------------------|-----------------|
| Hóa sinh học | BIO1164 | BIO1163 | BIO2400 |
| Khóa luận tốt nghiệp | BIO4071 | BIO4073 | BIO3389 |
| Lý sinh học | BIO1176 | BIO1175 | BIO2136 |
| Miễn dịch học | BIO1179 | BIO1178 | BIO2131 |
| Sinh học phát triển | BIO1116E | BIO1203 | BIO2135 |
| Sinh học phân tử | BIO1202 | BIO1201 | BIO2048 |
| Sinh học tế bào | BIO3178 | BIO1206 | BIO2046 |
| Kỹ thuật di truyền | BIO1172 | BIO1173 | |
| Môi trường và phát triển bền vững | BIO1181 | BIO1182 | |
| Sinh học khối u | BIO1114E | BIO1197 | |
| Tin sinh học | BIO1255E | BIO1233 | |
| Tiếng Anh chuyên ngành Sinh học | BIO1254 | BIO1120E | |
| Vi sinh vật học ứng dụng | BIO1123E | BIO1238 | |
| Sinh lý học thực vật | BIO1215 | | BIO2137 |
| Thực vật học | BIO1228 | | BIO2129 |
| Độc tố tự nhiên và ứng dụng | | BIO1108E | BIO3385 |
| Động vật không xương sống và ứng dụng | | BIO1158 | BIO2139 |
| Sinh học ứng dụng và bảo tồn Động vật có xương sống | | BIO1210 | BIO3355 |
| Sinh thái học | | BIO1220 | BIO2142 |

**Có môn cố định mang tên trần:** CHE1021 → "Thực tập hóa học phân tích (Sinh học, Công nghệ sinh học)" vì
CHE1058 (khoa Hóa, có sẵn) đã hiện tên trần "Thực tập hóa học phân tích" trong tab khoa Sinh (xem mục Nhóm).

Nhóm Tin học cơ sở (HUS1011, INM1000, INM1001) đều là môn khoa chung, cùng nhóm `g-thcs`: giữ tên trần, không
hậu tố (luật 6, bản mã khác của môn chung).

## Nhóm

### Mới

27 nhóm, slug tự sinh `g-sinh-<tên trần>`, thành viên đúng như hai bảng ở mục Hậu tố: `g-sinh-di-truyen-hoc`,
`g-sinh-hoa-sinh-hoc`, `g-sinh-hoa-sinh-hoc-cac-hop-chat-co-hoat-tinh-sinh-hoc`, `g-sinh-khoa-luan-tot-nghiep`,
`g-sinh-ky-thuat-di-truyen`, `g-sinh-ly-sinh-hoc`, `g-sinh-mien-dich-hoc`,
`g-sinh-moi-truong-va-phat-trien-ben-vung`, `g-sinh-phuong-phap-luan-trong-nghien-cuu-khoa-hoc-su-song`,
`g-sinh-sinh-hoc-khoi-u`, `g-sinh-sinh-hoc-nguoi`, `g-sinh-sinh-hoc-phan-tu`, `g-sinh-sinh-hoc-phat-trien`,
`g-sinh-sinh-hoc-te-bao`, `g-sinh-sinh-hoc-ung-dung-va-bao-ton-dong-vat-co-xuong-song`,
`g-sinh-sinh-ly-hoc-nguoi-va-dong-vat`, `g-sinh-sinh-ly-hoc-thuc-vat`, `g-sinh-sinh-thai-hoc`,
`g-sinh-thong-ke-sinh-hoc`, `g-sinh-thuc-tap-thien-nhien`, `g-sinh-thuc-vat-hoc`,
`g-sinh-tieng-anh-chuyen-nganh-sinh-hoc`, `g-sinh-tin-sinh-hoc`, `g-sinh-vi-sinh-vat-hoc`,
`g-sinh-vi-sinh-vat-hoc-ung-dung`, `g-sinh-doc-to-tu-nhien-va-ung-dung`,
`g-sinh-dong-vat-khong-xuong-song-va-ung-dung`. Không dùng `GROUP_OVERRIDES`.

### Nhập nhóm có sẵn

Không có nhóm có sẵn nào chỉ gồm môn khoa Sinh (khoa chưa có môn nào trong DB). Hai nhóm có sẵn được nhập đều có
thành viên khoa khác, xem Liên khoa.

### Liên khoa

- **CHE1021 Thực tập hóa học phân tích → `g-hoa-thuc-tap-hoa-hoc-phan-tich`** (nhóm của khoa Hóa: CHE1058,
  CHE2117). Không qua nhóm nền mà qua luật tab: ngành SDH học CHE1058 "Thực tập Hóa học phân tích" (mã có sẵn
  của khoa Hóa), nên CHE1058 được gắn ngành SDH và hiện trong tab khoa Sinh. Ngành SH, CNSH học cùng môn đó dưới
  mã CHE1021 (mã mới, khoa Sinh). Hai mã cùng tên trần trong tab ⇒ một tập cùng tên ⇒ dùng lại nhóm có sẵn của
  CHE1058. CHE1058 giữ nguyên tên, khoa, số TC (chỉ thêm ngành SDH); CHE1021 mang hậu tố vì CHE1058 đã hiện tên
  trần. Đã có trong `decisions.EXPECTED_CROSS_JOINS`.
- **INM1001 Tin học cơ sở → `g-thcs`** (nhóm nền, cùng HUS1011, INM1000 khoa chung): mã khối chung mới của bản
  PDF Sinh dược học.

## Sửa chính tả & sửa mã

- Luật chung trúng 23 dòng học phần của đơn vị: `Hoá` → `Hóa` 15 dòng (BIO1161, BIO1162, BIO1163, BIO1164,
  CHE1020, CHE1057, CHE1080, CHE1081, CHE1173), `hoá` → `hóa` 7 dòng (BIO1166, BIO1209, CHE1021, CHE1069),
  `uỷ` → `ủy` 1 dòng (BIO1232 Thủy sinh học). Các luật khác không trúng tên nào của đơn vị.
- Luật riêng: không có (`SPELLING_FIXES = []`). Chữ hoa giữ như bản in (vd CHE1020 "Thực tập Hóa học hữu cơ",
  BIO1139 "Công nghệ Sinh học trong bảo tồn thực vật").
- `CODE_FIXES`: không có mục nào thuộc đơn vị này. Mã PDF của Sinh dược học giữ nguyên (mục Ngành).

## Lệch TC

- Trong khung: không có (mọi mã có cùng số TC ở mọi ngành dùng nó).
- So với DB (32 mã có sẵn): không lệch.
- Ghi chú: các mã cùng tên khác số TC (vd Hóa sinh học: BIO1163 2 TC, BIO1164 3 TC, BIO2400 3 TC) là các môn
  riêng, không phải lệch.

## Mã có sẵn đổi nhóm

Không có (0). Bước (e) của migration (đổi khóa `document_chunks`) vẫn được sinh theo khuôn, chạy lại an toàn;
CHE1058, CHE2117, HUS1011, INM1000 đã ở nhóm từ trước nên khóa của chúng không đổi.

## Ứng viên chưa nối

Trùng tên trần với môn ngoài tab, cố ý không nối (luật 8, chỉ nối qua nhóm nền):

- Dược học cổ truyền: BIO3386 (SDH, 3 TC) ↔ CHE3186 (khoa Hóa, ngành HD, 2 TC).
- Hóa học hữu cơ: CHE1081 ↔ CHE1129 (khoa Hóa, 4 TC).
- Hóa lý: CHE1173 ↔ CHE2018, CHE3302 (khoa Hóa, nhóm `g-hoa-hoa-ly`).
- Khóa luận tốt nghiệp: BIO3389, BIO4071, BIO4073 ↔ khóa luận của mọi khoa khác.
- Sinh thái học: BIO1220, BIO2142 ↔ GLO3070 (khoa Địa chất).
- Thực tập thiên nhiên: BIO1165, BIO2143 ↔ GEO2303 (khoa Địa lý).
- Tiếng Anh chuyên ngành: BIO1060 (SDH) ↔ các môn Tiếng Anh chuyên ngành của Môi trường, Địa lý, Vật lý.
- Vi sinh vật học: BIO1241, BIO2049 ↔ CHE2071 (khoa Hóa, ngành HD).
- Vi sinh vật học thực phẩm: BIO1237 (CNSH, 3 TC) ↔ BIO3191 (khoa Môi trường, ngành KHCNTP, 4 TC).

## Cần anh/chị quyết

Mặc định đang áp: giữ như dưới đây, không cần làm gì nếu đồng ý.

1. **Đã quyết 10/10/2026: giữ nguyên như dữ liệu web.** **BIO1190 "Proteomic và sinh học cấu trúc"** (SH, CNSH, 3 TC) và **BIO2132 "Proteomics và Sinh học cấu
   trúc"** (SDH, 2 TC): cùng tên tiếng Anh "Proteomics and Structural Biology", chỉ lệch chữ "s" nên luật không
   gom. Đang giữ hai môn riêng, chính tả như bản in. Nếu muốn gom: thêm luật riêng
   `(r"\bProteomic\b", "Proteomics")` vào `SPELLING_FIXES` (BIO1191 "Proteomics miễn dịch" cũng viết có "s") ⇒
   thêm nhóm `g-sinh-proteomics-va-sinh-hoc-cau-truc`, BIO1190 giữ tên trần, BIO2132 thành "… (Sinh dược học)";
   khóa số liệu tăng: tập cùng tên 30, nhóm mới 28, hậu tố 55.
2. **Đã quyết 10/10/2026: giữ nguyên như dữ liệu web.** **BIO1137 "Công nghệ sinh học dược phẩm"** (CNSH) và **BIO3387 "Công nghệ sinh học dược"** (SDH): cùng tên
   tiếng Anh "Pharmaceutical Biotechnology", tên Việt khác ⇒ hai môn riêng, không nhóm. Gom được thì phải đổi
   tên một mã mới, chưa làm.
3. **CHE1083 "Hóa lý 1 (Hóa học)"** (khoa Hóa, có sẵn) được gắn thêm ngành SDH nên hiện trong tab khoa Sinh kèm
   hậu tố "(Hóa học)" của khoa Hóa. Không đổi tên môn có sẵn (luật 1); SH/CNSH học Hóa lý dưới mã khác (CHE1173
   "Hóa lý").
4. **Mã CHE thuộc khoa Sinh**: CHE1020, CHE1021, CHE1069, CHE1173, CHE3020 "Hóa dược" chỉ khoa Sinh dùng nên
   thuộc khoa `sinh-hoc` (mã mới của khoa); CHE1057, CHE1081 cũng thuộc `sinh-hoc` vì là chủ theo
   `SHARED_OWNERS`. Đúng luật 3; muốn chúng thuộc khoa Hóa thì phải đổi luật ở `decisions.py`.
5. (nhẹ) BIO1243 "Virus học cơ sở" (SH, CNSH) và BIO2141 "Virut học" (SDH): tên và tên tiếng Anh khác nhau
   (Basic virology / Virology) ⇒ hai môn riêng; "Virut" giữ như bản in.
6. (nhẹ) Ứng viên chưa nối có khả năng là cùng một môn: BIO1237 ↔ BIO3191 (Vi sinh vật học thực phẩm, khoa Môi
   trường), BIO3386 ↔ CHE3186 (Dược học cổ truyền, khoa Hóa). Không nối theo luật 8; muốn nối thì phải mở rộng
   danh sách nhóm nền.
