# Tổng hợp các môn học cần insert vào database
# Khoa Khí tượng, Thủy văn và Hải dương học (`kttv-hd`), đơn vị `kttv-hd`, migration 084 — nạp cả khoa: mã có sẵn được thêm ngành
# 3 ngành: Khí tượng và khí hậu học, Hải dương học, Tài nguyên và môi trường nước

> **Chú thích cột Ngành:** `KTKHH` = Khí tượng và khí hậu học · `HDH` = Hải dương học · `TNMTN` = Tài nguyên và môi trường nước · `chung` = khối kiến thức chung/theo lĩnh vực
>
> **Khoa phụ trách** chỉ ghi khi khác `kttv-hd`. **Trạng thái:** `mới` = chèn mới vào khoa này; `có sẵn` = đã có trong DB, giữ nguyên tên, khoa, id, số TC (chỉ thêm ngành và nhóm); `nhiều đơn vị` = mã mới dùng ở nhiều đơn vị, khoa phụ trách là đơn vị số migration nhỏ nhất, mọi đơn vị chèn cùng một dòng; `khối chung` = mã mới ở khối I/II, khoa `chung`.
>
> File này được sinh tự động bởi `curriculum/catalog/gen_catalog.py merge kttv-hd` từ các file `curriculum/hus_web/kttv-hd/<ngành>/03_khung_chuong_trinh.md`, `baseline.json`, `decisions.py` và `kttv-hd/config.py`; đừng sửa tay.

## I. Khối kiến thức chung & theo lĩnh vực

| Mã lớp | Tên môn | Số TC | Ngành | Khoa phụ trách | Trạng thái |
|--------|---------|:-----:|-------|----------------|------------|
| PHI1006 | Triết học Mác - Lênin | 3 | chung | chung | có sẵn |
| PEC1008 | Kinh tế chính trị Mác - Lênin | 2 | chung | chung | có sẵn |
| PHI1002 | Chủ nghĩa xã hội khoa học | 2 | chung | chung | có sẵn |
| HIS1001 | Lịch sử Đảng Cộng sản Việt Nam | 2 | chung | chung | có sẵn |
| POL1001 | Tư tưởng Hồ Chí Minh | 2 | chung | chung | có sẵn |
| THL1057 | Nhà nước và pháp luật đại cương | 2 | chung | chung | có sẵn |
| HUS1011 | Tin học cơ sở | 3 | chung | chung | có sẵn |
| FLF1107 | Tiếng Anh B1 | 5 | chung | chung | có sẵn |
| FLF1207 | Tiếng Nga B1 | 5 | chung | chung | có sẵn |
| FLF1307 | Tiếng Pháp B1 | 5 | chung | chung | có sẵn |
| FLF1407 | Tiếng Trung Quốc B1 | 5 | chung | chung | có sẵn |
| FLF1507 | Tiếng Đức B1 | 5 | chung | chung | có sẵn |
| FLF1607 | Tiếng Nhật Bản B1 | 5 | chung | chung | có sẵn |
| FLF1707 | Tiếng Hàn Quốc B1 | 5 | chung | chung | có sẵn |
| CME1000 | Giáo dục quốc phòng - an ninh | 8 | chung | chung | có sẵn |
| PES1000 | Giáo dục thể chất | 4 | chung | chung | có sẵn |
| HUS1012 | Kỹ năng bổ trợ | 3 | chung | chung | có sẵn |
| HUS1021 | Khoa học Trái Đất và sự sống | 3 | chung | chung | có sẵn |
| HUS1022 | Nhập môn Internet kết nối vạn vật | 2 | chung | chung | có sẵn |
| HUS1023 | Nhập môn phân tích dữ liệu | 2 | chung | chung | có sẵn |
| HUS1024 | Nhập môn Robotic | 3 | chung | chung | có sẵn |
| HIS1056 | Cơ sở văn hóa Việt Nam | 3 | chung | chung | có sẵn |

## II. Môn theo ngành

| Mã lớp | Tên môn | Số TC | Ngành | Khoa phụ trách | Trạng thái |
|--------|---------|:-----:|-------|----------------|------------|
| CHE1080 | Hóa học đại cương | 3 | KTKHH, HDH, TNMTN | vat-ly | nhiều đơn vị |
| EVS2302 | Khoa học môi trường đại cương | 3 | KTKHH |  | mới |
| HMO1102 | Phương pháp nghiên cứu khoa học trong khí tượng thủy văn | 3 | KTKHH, HDH, TNMTN |  | mới |
| HMO1103 | Phương pháp tính | 3 | KTKHH, HDH, TNMTN |  | mới |
| HMO1104 | Cơ học chất lỏng | 3 | KTKHH, HDH, TNMTN |  | mới |
| HMO1105 | GIS và Viễn thám | 3 | KTKHH, HDH, TNMTN |  | mới |
| HMO1106 | Tin học chuyên ngành trong khí tượng | 4 | KTKHH, HDH, TNMTN |  | mới |
| HMO1107 | Tin học chuyên ngành trong hải dương học | 4 | KTKHH, HDH, TNMTN |  | mới |
| HMO1108 | Tin học chuyên ngành trong thủy văn | 4 | KTKHH, HDH, TNMTN |  | mới |
| HMO1109 | Khí tượng đại cương | 3 | KTKHH, HDH |  | mới |
| HMO1110 | Khí tượng vật lý | 4 | KTKHH |  | mới |
| HMO1111 | Nguyên lý máy và phương pháp quan trắc khí tượng | 3 | KTKHH |  | mới |
| HMO1112 | Khí tượng động lực 1 | 3 | KTKHH |  | mới |
| HMO1113 | Khí tượng động lực 2 | 3 | KTKHH |  | mới |
| HMO1114 | Khí tượng synop 1 | 3 | KTKHH |  | mới |
| HMO1115 | Khí tượng synop 2 | 3 | KTKHH |  | mới |
| HMO1116 | Dự báo thời tiết bằng phương pháp số | 3 | KTKHH |  | mới |
| HMO1117 | Khí tượng rađa và vệ tinh | 3 | KTKHH |  | mới |
| HMO1118 | Thống kê trong khí tượng | 4 | KTKHH |  | mới |
| HMO1119 | Khí hậu học và Khí hậu Việt Nam | 5 | KTKHH |  | mới |
| HMO1120 | Thực tập nghiệp vụ (Khí tượng) | 4 | KTKHH |  | mới |
| HMO1121 | Niên luận 1 | 3 | KTKHH |  | mới |
| HMO1122 | Hải dương học và tương tác biển-khí quyển | 3 | KTKHH |  | mới |
| HMO1123 | Khí tượng nhiệt đới | 3 | KTKHH |  | mới |
| HMO1124 | Ứng dụng máy tính trong khí tượng | 3 | KTKHH |  | mới |
| HMO1125 | Thực hành dự báo thời tiết | 3 | KTKHH |  | mới |
| HMO1126 | Dao động và biến đổi khí hậu | 3 | KTKHH |  | mới |
| HMO1127 | Mô hình hóa hệ thống khí hậu | 3 | KTKHH |  | mới |
| HMO1128 | Cơ sở biến đổi khí hậu | 3 | KTKHH, HDH |  | mới |
| HMO1129 | Hải dương học đại cương | 3 | KTKHH, HDH, TNMTN |  | mới |
| HMO1130 | Động lực học và phương pháp số trong dự báo thời tiết | 4 | KTKHH |  | mới |
| HMO1131 | Thời tiết và khí hậu Việt Nam | 3 | KTKHH |  | mới |
| HMO1136 | Khảo sát hải văn | 3 | HDH |  | mới |
| HMO1137 | Vật lý biển | 3 | HDH |  | mới |
| HMO1138 | Hóa học biển | 3 | HDH |  | mới |
| HMO1139 | Sinh học và sinh thái biển | 3 | HDH |  | mới |
| HMO1140 | Địa chất và địa mạo biển | 3 | HDH |  | mới |
| HMO1141 | Dòng chảy biển | 3 | HDH |  | mới |
| HMO1142 | Sóng biển | 3 | HDH |  | mới |
| HMO1143 | Thủy triều | 3 | HDH |  | mới |
| HMO1144 | Hải dương học khu vực và Biển Đông | 3 | HDH |  | mới |
| HMO1145 | Dự báo thủy văn biển | 3 | HDH |  | mới |
| HMO1146 | Phương pháp thống kê trong hải dương học | 3 | HDH |  | mới |
| HMO1147 | Phương pháp số trong hải dương học | 3 | HDH |  | mới |
| HMO1148 | Tương tác sông biển | 3 | HDH |  | mới |
| HMO1149 | Thực tập nghiệp vụ (Hải dương học) | 3 | HDH |  | mới |
| HMO1150 | Niên luận (Hải dương học) | 3 | HDH |  | mới |
| HMO1151 | Tính toán ứng dụng trong hải dương học | 3 | HDH |  | mới |
| HMO1152 | Tương tác biển-khí quyển | 3 | HDH |  | mới |
| HMO1153 | Phương pháp mô hình hóa trong hải dương học | 3 | HDH |  | mới |
| HMO1154 | Quản lý tài nguyên và môi trường biển | 3 | HDH |  | mới |
| HMO1155 | Kinh tế biển | 3 | HDH |  | mới |
| HMO1157 | Nguyên lý hải dương học | 3 | HDH |  | mới |
| HMO1158 | Thủy động lực học biển | 4 | HDH |  | mới |
| HMO1159 | Khai thác bền vững tài nguyên biển | 4 | HDH |  | mới |
| HMO1167 | Nhập môn tài nguyên nước | 3 | TNMTN |  | mới |
| HMO1168 | Chính sách Tài nguyên và Môi trường nước | 2 | TNMTN |  | mới |
| HMO1169 | Đo đạc và chỉnh lý số liệu thủy văn | 4 | TNMTN |  | mới |
| HMO1170 | Phân tích và tính toán thủy văn | 3 | TNMTN |  | mới |
| HMO1171 | Thủy lực học | 3 | TNMTN |  | mới |
| HMO1172 | Quan trắc và Bảo vệ môi trường nước | 4 | TNMTN |  | mới |
| HMO1173 | Đánh giá tác động môi trường | 3 | TNMTN |  | mới |
| HMO1174 | Dự báo thủy văn | 3 | TNMTN |  | mới |
| HMO1175 | Trắc địa và Bản đồ | 3 | TNMTN |  | mới |
| HMO1176 | Quy hoạch và quản lý tài nguyên nước | 4 | TNMTN |  | mới |
| HMO1177 | Mô hình toán thủy văn thủy lực | 4 | TNMTN |  | mới |
| HMO1178 | Hóa học môi trường nước | 3 | TNMTN |  | mới |
| HMO1179 | Seminar một số vấn đề về Tài nguyên và Môi trường nước/seminar học thuật | 2 | TNMTN |  | mới |
| HMO1180 | Thực tập đại cương | 3 | TNMTN |  | mới |
| HMO1181 | Tài nguyên nước Việt Nam | 2 | TNMTN |  | mới |
| HMO1182 | Thời tiết và khí hậu | 2 | TNMTN |  | mới |
| HMO1183 | Động lực học sông | 3 | TNMTN |  | mới |
| HMO1184 | Địa lý học | 3 | KTKHH, TNMTN |  | mới |
| HMO1185 | Biến đổi thảm phủ và sử dụng đất | 3 | TNMTN |  | mới |
| HMO1186 | Phát triển bền vững | 2 | TNMTN |  | mới |
| HMO1187 | Độc học và sức khỏe môi trường | 2 | TNMTN |  | mới |
| HMO1188 | Nước dưới đất | 3 | TNMTN |  | mới |
| HMO1189 | Thực hành Đánh giá tác động môi trường | 2 | TNMTN |  | mới |
| HMO1190 | Kinh tế nước | 2 | TNMTN |  | mới |
| HMO1191 | Điều tra tài nguyên và môi trường nước | 3 | TNMTN |  | mới |
| HMO1192 | Thực hành GIS và Viễn thám trong Quản lý tài nguyên và Môi trường nước | 2 | TNMTN |  | mới |
| HMO1193 | Xử lý nước | 3 | TNMTN |  | mới |
| HMO1194 | Thủy văn đô thị | 3 | TNMTN |  | mới |
| HMO1195 | Phân tích dữ liệu thủy văn và tài nguyên nước | 3 | TNMTN |  | mới |
| HMO1196 | Mô hình hóa dựa dữ liệu trong tài nguyên và môi trường nước | 3 | TNMTN |  | mới |
| HMO1198 | Tính toán cân bằng nước | 4 | TNMTN |  | mới |
| HMO1901 | Khóa luận tốt nghiệp (Khí tượng) | 7 | KTKHH |  | mới |
| HMO1903 | Khóa luận tốt nghiệp (Hải dương học) | 7 | HDH |  | mới |
| HMO1905 | Khóa luận tốt nghiệp (Tài nguyên nước) | 7 | TNMTN |  | mới |
| HMO2021 | Thủy văn đại cương | 3 | KTKHH, TNMTN |  | mới |
| HMO3041 | Thủy văn hồ | 2 | TNMTN |  | mới |
| HMO3083 | Quản lý rủi ro thiên tai | 3 | TNMTN |  | mới |
| HMO3188 | Lập trình ứng dụng trong hải dương học | 3 | HDH |  | mới |
| HMO3215 | Các phương pháp phân tích môi trường | 2 | TNMTN |  | mới |
| HMO3216 | Niên luận (Tài nguyên nước) | 2 | TNMTN |  | mới |
| HMO3219 | Biến đổi khí hậu | 2 | TNMTN |  | mới |
| HMO3222 | Sinh thái lưu vực sông | 3 | TNMTN |  | mới |
| HMO3227 | Mô hình toán nước dưới đất | 3 | TNMTN |  | mới |
| HMO3315 | Khí hậu vật lý | 3 | KTKHH |  | mới |
| HMO3325 | Thực tập quan trắc khí tượng | 3 | KTKHH |  | mới |
| HMO3401 | Điều tiết dòng chảy | 2 | TNMTN |  | mới |
| HMO3520 | Nghiệp vụ Dự báo thủy văn | 3 | TNMTN |  | mới |
| HMO3538 | Thủy văn vùng cửa sông và đất ngập nước | 3 | TNMTN |  | mới |
| HMO3542 | Thực tập chuyên ngành | 3 | TNMTN |  | mới |
| HMO3631 | Thực tập khảo sát hải văn | 3 | HDH |  | mới |
| HMO4013 | Thực tập tốt nghiệp | 3 | TNMTN |  | mới |
| MAT1090 | Đại số tuyến tính | 3 | KTKHH, HDH, TNMTN | hoa-hoc | có sẵn |
| MAT1091 | Giải tích 1 | 3 | KTKHH, HDH, TNMTN | hoa-hoc | có sẵn |
| MAT1092 | Giải tích 2 | 3 | KTKHH, HDH, TNMTN | hoa-hoc | có sẵn |
| MAT1101 | Xác suất thống kê | 3 | KTKHH, HDH, TNMTN | toan-co-tin | có sẵn |
| MAT2318 | Lập trình Python | 3 | KTKHH | toan-co-tin | có sẵn |
| PHY1100 | Cơ - Nhiệt | 3 | KTKHH, HDH, TNMTN | hoa-hoc | có sẵn |

## III. Nhóm dùng chung tài liệu

Mỗi dòng là một `sync_group` mà migration này thêm thành viên. Cột Mã trong tab khoa: mọi mã cùng tên trần trong tab khoa (gồm mã có sẵn, mã khoa khác, mã khối chung). Cột cuối: thành viên có sẵn khác của nhóm, giữ nguyên tên và khoa.

| Nhóm | Tên môn | Loại | Mã trong tab khoa | Mã khác cùng nhóm |
|------|---------|------|-------------------|-------------------|
| g-kttv-khoa-luan-tot-nghiep | Khóa luận tốt nghiệp | mới | HMO1901, HMO1903, HMO1905 |  |
| g-kttv-nien-luan | Niên luận | mới | HMO1150, HMO3216 |  |
| g-kttv-thuc-tap-nghiep-vu | Thực tập nghiệp vụ | mới | HMO1120, HMO1149 |  |

## Ghi chú

- **Luật:** một mã = một môn, id = mã viết thường. Khối I/II chỉ gắn ngành `chung`. Tên môn có sẵn, mã nhiều đơn vị, mã khối chung không đổi và không mang hậu tố. Trong tab khoa (môn của khoa ∪ môn gắn ngành của khoa ∪ mọi môn khoa `chung`), các mã cùng tên trần là một nhóm; mã mới của khoa dùng ở nhiều ngành nhất giữ tên trần, các mã còn lại mang hậu tố ngành (hòa, hoặc đã có môn cố định mang tên trần, thì mọi mã mới đều mang hậu tố). Chỉ nối liên khoa qua nhóm nền (decisions.BASE_GROUPS).
- **Tên mang hậu tố** (7):
  - HMO1120: Thực tập nghiệp vụ (Khí tượng)
  - HMO1149: Thực tập nghiệp vụ (Hải dương học)
  - HMO1150: Niên luận (Hải dương học)
  - HMO1901: Khóa luận tốt nghiệp (Khí tượng)
  - HMO1903: Khóa luận tốt nghiệp (Hải dương học)
  - HMO1905: Khóa luận tốt nghiệp (Tài nguyên nước)
  - HMO3216: Niên luận (Tài nguyên nước)
- **Ứng viên chưa nối (trùng tên trần với môn ngoài tab, cố ý không nối)** (15):
  - Biến đổi khí hậu: HMO3219 ↔ EVS1106 (moi-truong)
  - Các phương pháp phân tích môi trường: HMO3215 ↔ EVS1112 (moi-truong)
  - Cơ học chất lỏng: HMO1104 ↔ MAT3408 (toan-co-tin)
  - Hóa học môi trường nước: HMO1178 ↔ EVS3425 (moi-truong)
  - Hải dương học đại cương: HMO1129 ↔ HMO3600 (dia-chat)
  - Khoa học môi trường đại cương: EVS2302 ↔ EVS1104 (moi-truong), GLO2214 (dia-chat)
  - Khóa luận tốt nghiệp: HMO1901, HMO1903, HMO1905 ↔ BIO3389 (sinh-hoc), BIO4071 (sinh-hoc), BIO4073 (sinh-hoc), CHE4051 (hoa-hoc), CHE4052 (hoa-hoc), CHE4054 (hoa-hoc), CHE4054E (hoa-hoc), EVS1900 (moi-truong), EVS1902 (moi-truong), EVS1903 (moi-truong), GEO4075 (dia-li), GEO4080 (dia-li), GLO4056 (dia-chat), MAT4070 (toan-co-tin), MAT4074 (toan-co-tin), MAT4080 (toan-co-tin), MAT4082 (toan-co-tin), MAT4083 (toan-co-tin), PHY4050 (vat-ly), PHY4082 (vat-ly), PHY4090 (vat-ly), PHY4091 (vat-ly)
  - Niên luận: HMO1150, HMO3216 ↔ CHE2009 (hoa-hoc), GEO1210 (dia-li), GEO1242 (dia-li), GEO3416 (dia-li), GEO4071 (dia-li)
  - Quản lý tài nguyên và môi trường biển: HMO1154 ↔ GLO1115 (dia-chat)
  - Thủy văn đại cương: HMO2021 ↔ HMO2075 (dia-chat)
  - Thực tập chuyên ngành: HMO3542 ↔ MAT3359 (toan-co-tin), MAT3559 (toan-co-tin)
  - Tài nguyên nước Việt Nam: HMO1181 ↔ GLO1109 (dia-chat)
  - Đánh giá tác động môi trường: HMO1173 ↔ EVS1114 (moi-truong), EVS1160 (moi-truong), GEO1159 (dia-li), GLO3122 (dia-chat)
  - Địa lý học: HMO1184 ↔ GEO1179 (dia-li)
  - Độc học và sức khỏe môi trường: HMO1187 ↔ EVS1115E (moi-truong), EVS1282 (moi-truong)
- **Chính tả** (1):
  - `\bhoá\b` -> `hóa`: 1 tên
