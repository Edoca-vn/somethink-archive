# Tổng hợp các môn học cần insert vào database
# Khoa Địa chất (`dia-chat`), đơn vị `dia-chat`, migration 087 — nạp cả khoa: mã có sẵn được thêm ngành
# 2 ngành: Địa chất học, Quản lý tài nguyên và môi trường

> **Chú thích cột Ngành:** `DCH` = Địa chất học · `QLTNMT` = Quản lý tài nguyên và môi trường · `chung` = khối kiến thức chung/theo lĩnh vực
>
> **Khoa phụ trách** chỉ ghi khi khác `dia-chat`. **Trạng thái:** `mới` = chèn mới vào khoa này; `có sẵn` = đã có trong DB, giữ nguyên tên, khoa, id, số TC (chỉ thêm ngành và nhóm); `nhiều đơn vị` = mã mới dùng ở nhiều đơn vị, khoa phụ trách là đơn vị số migration nhỏ nhất, mọi đơn vị chèn cùng một dòng; `khối chung` = mã mới ở khối I/II, khoa `chung`.
>
> File này được sinh tự động bởi `curriculum/catalog/gen_catalog.py merge dia-chat` từ các file `curriculum/hus_web/dia-chat/<ngành>/03_khung_chuong_trinh.md`, `baseline.json`, `decisions.py` và `dia-chat/config.py`; đừng sửa tay.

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
| CHE1080 | Hóa học đại cương | 3 | DCH, QLTNMT | vat-ly | nhiều đơn vị |
| GEO2059 | Cơ sở viễn thám và GIS | 3 | DCH, QLTNMT |  | mới |
| GLO1100 | Địa chất cấu trúc và kiến tạo | 4 | DCH |  | mới |
| GLO1101 | Cổ sinh vật học đại cương | 3 | DCH |  | mới |
| GLO1102 | Địa chất Việt Nam | 4 | DCH |  | mới |
| GLO1106 | Nhập môn tài nguyên thiên nhiên | 3 | QLTNMT |  | mới |
| GLO1107 | Thực tập Tài nguyên thiên nhiên | 3 | QLTNMT |  | mới |
| GLO1108 | Phân tích môi trường | 3 | QLTNMT |  | mới |
| GLO1109 | Tài nguyên nước Việt Nam | 3 | QLTNMT |  | mới |
| GLO1110 | Quản lý lưu vực sông | 3 | QLTNMT |  | mới |
| GLO1111 | Tài nguyên đất ngập nước Việt Nam | 3 | QLTNMT |  | mới |
| GLO1115 | Quản lý tài nguyên và môi trường biển | 3 | QLTNMT |  | mới |
| GLO2001 | Địa chất đại cương | 3 | DCH, QLTNMT |  | mới |
| GLO2023 | Khoáng sản học | 3 | DCH |  | mới |
| GLO2037 | Tai biến thiên nhiên (Quản lý TN&MT) | 3 | QLTNMT |  | mới |
| GLO2045 | Phân tích không gian trong quản lý tài nguyên thiên nhiên | 3 | QLTNMT |  | mới |
| GLO2058 | Địa tin học ứng dụng | 3 | DCH |  | mới |
| GLO2066 | Thực tập địa chất đại cương | 3 | DCH |  | mới |
| GLO2068 | Tai biến thiên nhiên (Địa chất học) | 3 | DCH |  | mới |
| GLO2069 | Địa mạo | 3 | DCH |  | mới |
| GLO2070 | Địa hóa | 3 | DCH |  | mới |
| GLO2074 | Địa vật lý đại cương | 3 | DCH |  | mới |
| GLO2076 | Tiếng Anh cho Địa chất | 3 | DCH |  | mới |
| GLO2087 | Cơ sở lý luận phát triển bền vững | 3 | DCH, QLTNMT |  | mới |
| GLO2089 | Thạch học | 4 | DCH |  | mới |
| GLO2091 | Lịch sử trái đất | 3 | DCH |  | mới |
| GLO2093 | Quang học tinh thể và Khoáng vật học | 4 | DCH |  | mới |
| GLO2095 | Địa chất Đệ tứ | 3 | DCH |  | mới |
| GLO2099 | Tiếng Anh cho Quản lý Tài nguyên và Môi trường | 3 | QLTNMT |  | mới |
| GLO2100 | Mô hình hóa các hệ thống Trái đất | 3 | DCH |  | mới |
| GLO2101 | Thích ứng và giảm nhẹ biến đổi khí hậu | 3 | DCH |  | mới |
| GLO2206 | Phương pháp nghiên cứu khoa học | 3 | DCH, QLTNMT |  | mới |
| GLO2209 | Khởi nghiệp | 3 | DCH, QLTNMT |  | mới |
| GLO2210 | Xác suất thống kê trong Khoa học Trái đất | 3 | DCH, QLTNMT |  | mới |
| GLO2211 | Bản đồ đại cương | 3 | DCH, QLTNMT |  | mới |
| GLO2212 | Đồ họa trong Khoa học Trái đất | 3 | DCH, QLTNMT |  | mới |
| GLO2213 | Nhập môn Quản lý Tài nguyên và Môi trường | 3 | QLTNMT |  | mới |
| GLO2214 | Khoa học môi trường đại cương | 3 | QLTNMT |  | mới |
| GLO2215 | Phân tích chi phí và lợi ích | 3 | QLTNMT |  | mới |
| GLO3070 | Sinh thái học | 2 | QLTNMT |  | mới |
| GLO3076 | Tài nguyên khoáng sản Việt Nam | 3 | DCH, QLTNMT |  | mới |
| GLO3078 | Địa chất môi trường biển và đới bờ | 3 | DCH |  | mới |
| GLO3079 | Phương pháp lập bản đồ địa chất môi trường và tai biến địa chất | 3 | DCH |  | mới |
| GLO3093 | Tài nguyên cảnh quan địa chất | 3 | DCH, QLTNMT |  | mới |
| GLO3094 | Kinh tế nguyên liệu khoáng | 3 | QLTNMT |  | mới |
| GLO3099 | Quy hoạch sử dụng đất và quản lý tài nguyên đất | 3 | QLTNMT |  | mới |
| GLO3102 | Tài nguyên biển Việt Nam | 3 | QLTNMT |  | mới |
| GLO3104 | Quản lý tổng hợp đới bờ | 3 | QLTNMT |  | mới |
| GLO3105 | Vấn đề môi trường trong khai thác và sử dụng tài nguyên biển | 3 | QLTNMT |  | mới |
| GLO3110 | Vật liệu trái đất và môi trường | 3 | DCH, QLTNMT |  | mới |
| GLO3111 | Địa chất môi trường | 3 | DCH | dia-li | nhiều đơn vị |
| GLO3114 | Địa chất sinh thái | 3 | DCH |  | mới |
| GLO3116 | Kỹ thuật nền móng | 3 | DCH |  | mới |
| GLO3120 | Địa chất biển | 3 | DCH |  | mới |
| GLO3122 | Đánh giá tác động môi trường | 3 | QLTNMT |  | mới |
| GLO3127 | Địa chất dầu khí | 3 | DCH |  | mới |
| GLO3136 | Các bồn dầu khí Việt Nam | 3 | DCH |  | mới |
| GLO3137 | Địa chất công trình và Địa chất thủy văn đại cương | 4 | DCH |  | mới |
| GLO3151 | Địa chất du lịch | 3 | DCH, QLTNMT |  | mới |
| GLO3154 | Luật và chính sách Khoáng sản Việt Nam | 3 | QLTNMT |  | mới |
| GLO3158 | Các phương pháp điều tra, khảo sát, giám sát Tài nguyên và Môi trường | 3 | QLTNMT |  | mới |
| GLO3161 | Quản lý tài nguyên Địa chất | 3 | QLTNMT |  | mới |
| GLO3168 | Thực tập Điều tra, khảo sát địa chất | 3 | DCH |  | mới |
| GLO3170 | Địa hóa môi trường trầm tích | 3 | DCH |  | mới |
| GLO3171 | Phương pháp phân tích tướng trầm tích | 3 | DCH |  | mới |
| GLO3172 | Địa hóa dầu khí | 3 | DCH |  | mới |
| GLO3173 | Địa chấn địa tầng | 3 | DCH |  | mới |
| GLO3174 | Bản đồ địa chất và phương pháp thành lập | 3 | DCH |  | mới |
| GLO3175 | Ngọc học đại cương | 3 | DCH |  | mới |
| GLO3176 | Các phương pháp giám định đá quý | 3 | DCH |  | mới |
| GLO3177 | Phương pháp chế tác đá quý | 3 | DCH |  | mới |
| GLO3178 | Phương pháp tổng hợp và xử lý đá quý | 3 | DCH |  | mới |
| GLO3179 | Giá cả và thị trường đá quý | 3 | DCH |  | mới |
| GLO3180 | Kim cương | 3 | DCH |  | mới |
| GLO3181 | Đá quý màu | 3 | DCH |  | mới |
| GLO3182 | Ngọc hữu cơ | 3 | DCH |  | mới |
| GLO3183 | Công nghệ phòng chống thiên tai | 3 | DCH |  | mới |
| GLO3184 | Thủy địa cơ học | 3 | DCH |  | mới |
| GLO3186 | Công nghệ địa môi trường | 3 | DCH |  | mới |
| GLO3187 | Địa chất đô thị | 3 | DCH |  | mới |
| GLO3188 | Phương pháp điều tra địa kỹ thuật - địa môi trường | 3 | DCH |  | mới |
| GLO3189 | Phân tích dữ liệu địa kỹ thuật - địa môi trường | 3 | DCH |  | mới |
| GLO3190 | Vật liệu địa kỹ thuật | 3 | DCH |  | mới |
| GLO3191 | Quản lý phát triển không gian ngầm đô thị | 3 | DCH |  | mới |
| GLO3192 | Công nghệ xử lý nền đất yếu | 3 | DCH |  | mới |
| GLO3193 | Xây dựng bản đồ địa chất môi trường | 3 | DCH |  | mới |
| GLO3194 | Thực tập thực tế | 3 | DCH, QLTNMT |  | mới |
| GLO3198 | Phân tích hệ thống trong quản lý tài nguyên và môi trường | 3 | QLTNMT |  | mới |
| GLO3199 | Phương pháp quản lý tài nguyên và môi trường | 4 | QLTNMT |  | mới |
| GLO3225 | Luật và chính sách tài nguyên và môi trường | 3 | QLTNMT |  | mới |
| GLO3226 | Kinh tế tài nguyên và môi trường | 3 | QLTNMT |  | mới |
| GLO3227 | Quản lý xung đột môi trường | 3 | QLTNMT |  | mới |
| GLO3228 | Giảm nhẹ và thích ứng biến đổi khí hậu | 3 | QLTNMT |  | mới |
| GLO3230 | Tin học ứng dụng trong quản lý tài nguyên và môi trường | 3 | QLTNMT |  | mới |
| GLO3231 | Kinh tế du lịch địa chất | 3 | QLTNMT |  | mới |
| GLO3232 | Vấn đề môi trường trong khai thác và chế biến khoáng sản | 3 | QLTNMT |  | mới |
| GLO3233 | Tài nguyên đất Việt Nam | 3 | QLTNMT |  | mới |
| GLO3235 | Vấn đề môi trường trong khai thác sử dụng tài nguyên đất và nước | 3 | QLTNMT |  | mới |
| GLO3237 | Quy hoạch và quản lý sử dụng tổng hợp nguồn nước | 3 | QLTNMT |  | mới |
| GLO3238 | Luật và chính sách Tài nguyên môi trường đất và nước Việt Nam | 3 | QLTNMT |  | mới |
| GLO3239 | Môi trường biển Việt Nam | 3 | QLTNMT |  | mới |
| GLO3240 | Kinh tế tài nguyên và môi trường biển | 3 | QLTNMT |  | mới |
| GLO3241 | Quy hoạch sử dụng biển Việt Nam | 3 | QLTNMT |  | mới |
| GLO3242 | Phương pháp xây dựng bản đồ tài nguyên thiên nhiên | 3 | QLTNMT |  | mới |
| GLO3243 | Xây dựng dự án Quản lý Tài nguyên thiên nhiên cấp địa phương | 4 | QLTNMT |  | mới |
| GLO3251 | Phương pháp lập bản đồ Địa chất công trình - Địa kỹ thuật | 3 | DCH |  | mới |
| GLO3252 | Luật và chính sách tài nguyên và môi trường biển | 3 | QLTNMT |  | mới |
| GLO3253 | Các phương pháp phân tích thạch học, khoáng vật | 4 | DCH |  | mới |
| GLO3254 | Cơ học đất - đá | 4 | DCH |  | mới |
| GLO4009 | Các phương pháp tìm kiếm thăm dò khoáng sản | 3 | DCH |  | mới |
| GLO4010 | Xây dựng nhiệm vụ nghiên cứu Địa chất | 4 | DCH |  | mới |
| GLO4056 | Khóa luận tốt nghiệp | 7 | DCH, QLTNMT |  | mới |
| HMO2075 | Thủy văn đại cương | 3 | QLTNMT |  | mới |
| HMO3534 | Khí tượng và Khí hậu | 3 | QLTNMT |  | mới |
| HMO3600 | Hải dương học đại cương | 3 | QLTNMT |  | mới |
| MAT1090 | Đại số tuyến tính | 3 | DCH, QLTNMT | hoa-hoc | có sẵn |
| MAT1091 | Giải tích 1 | 3 | DCH, QLTNMT | hoa-hoc | có sẵn |
| PHY1100 | Cơ - Nhiệt | 3 | DCH, QLTNMT | hoa-hoc | có sẵn |
| PHY1103 | Điện - Quang | 3 | DCH, QLTNMT | hoa-hoc | có sẵn |

## III. Nhóm dùng chung tài liệu

Mỗi dòng là một `sync_group` mà migration này thêm thành viên. Cột Mã trong tab khoa: mọi mã cùng tên trần trong tab khoa (gồm mã có sẵn, mã khoa khác, mã khối chung). Cột cuối: thành viên có sẵn khác của nhóm, giữ nguyên tên và khoa.

| Nhóm | Tên môn | Loại | Mã trong tab khoa | Mã khác cùng nhóm |
|------|---------|------|-------------------|-------------------|
| g-dc-tai-bien-thien-nhien | Tai biến thiên nhiên | mới | GLO2037, GLO2068 |  |

## Ghi chú

- **Luật:** một mã = một môn, id = mã viết thường. Khối I/II chỉ gắn ngành `chung`. Tên môn có sẵn, mã nhiều đơn vị, mã khối chung không đổi và không mang hậu tố. Trong tab khoa (môn của khoa ∪ môn gắn ngành của khoa ∪ mọi môn khoa `chung`), các mã cùng tên trần là một nhóm; mã mới của khoa dùng ở nhiều ngành nhất giữ tên trần, các mã còn lại mang hậu tố ngành (hòa, hoặc đã có môn cố định mang tên trần, thì mọi mã mới đều mang hậu tố). Chỉ nối liên khoa qua nhóm nền (decisions.BASE_GROUPS).
- **Tên mang hậu tố** (2):
  - GLO2037: Tai biến thiên nhiên (Quản lý TN&MT)
  - GLO2068: Tai biến thiên nhiên (Địa chất học)
- **Ứng viên chưa nối (trùng tên trần với môn ngoài tab, cố ý không nối)** (16):
  - Bản đồ đại cương: GLO2211 ↔ GEO1105 (dia-li)
  - Hải dương học đại cương: HMO3600 ↔ HMO1129 (kttv-hd)
  - Khoa học môi trường đại cương: GLO2214 ↔ EVS1104 (moi-truong), EVS2302 (kttv-hd)
  - Khóa luận tốt nghiệp: GLO4056 ↔ BIO3389 (sinh-hoc), BIO4071 (sinh-hoc), BIO4073 (sinh-hoc), CHE4051 (hoa-hoc), CHE4052 (hoa-hoc), CHE4054 (hoa-hoc), CHE4054E (hoa-hoc), EVS1900 (moi-truong), EVS1902 (moi-truong), EVS1903 (moi-truong), GEO4075 (dia-li), GEO4080 (dia-li), HMO1901 (kttv-hd), HMO1903 (kttv-hd), HMO1905 (kttv-hd), MAT4070 (toan-co-tin), MAT4074 (toan-co-tin), MAT4080 (toan-co-tin), MAT4082 (toan-co-tin), MAT4083 (toan-co-tin), PHY4050 (vat-ly), PHY4082 (vat-ly), PHY4090 (vat-ly), PHY4091 (vat-ly)
  - Khởi nghiệp: GLO2209 ↔ EVS1218 (moi-truong)
  - Phân tích môi trường: GLO1108 ↔ CHE3037 (hoa-hoc), CHE3037E (hoa-hoc)
  - Phương pháp nghiên cứu khoa học: GLO2206 ↔ CHE3303 (hoa-hoc), CHE3303E (hoa-hoc), EVS1105E (moi-truong), EVS1233 (moi-truong), GEO1103 (dia-li), MAT1201 (toan-co-tin), MAT1204 (toan-co-tin), MAT2315 (toan-co-tin), PHY2000 (vat-ly)
  - Quản lý tài nguyên và môi trường biển: GLO1115 ↔ HMO1154 (kttv-hd)
  - Sinh thái học: GLO3070 ↔ BIO1220 (sinh-hoc), BIO2142 (sinh-hoc)
  - Tai biến thiên nhiên: GLO2037, GLO2068 ↔ GEO1119 (dia-li)
  - Thủy văn đại cương: HMO2075 ↔ HMO2021 (kttv-hd)
  - Thực tập thực tế: GLO3194 ↔ EVS1123 (moi-truong), EVS1219 (moi-truong), EVS1256 (moi-truong), PHY3454 (vat-ly)
  - Tài nguyên nước Việt Nam: GLO1109 ↔ HMO1181 (kttv-hd)
  - Đánh giá tác động môi trường: GLO3122 ↔ EVS1114 (moi-truong), EVS1160 (moi-truong), GEO1159 (dia-li), HMO1173 (kttv-hd)
  - Địa chất môi trường: GLO3111 ↔ EVS1153 (moi-truong)
  - Địa chất đại cương: GLO2001 ↔ GEO1113 (dia-li)
