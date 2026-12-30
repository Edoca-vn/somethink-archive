# Tổng hợp các môn học cần insert vào database
# Khoa Hóa học (6 ngành: Hóa học, CNKT Hóa học, CNKT Hóa học CLC, Hóa dược, Hóa học Tài năng, Hóa học Tiên tiến)
# Một mã lớp = một môn, dùng chung giữa nhiều ngành

> **Chú thích cột Ngành:** `HH` = Hóa học · `CNHH` = Công nghệ kỹ thuật hóa học · `CNHH_CLC` = Công nghệ kỹ thuật hóa học (CLC) · `HD` = Hóa dược · `HHTN` = Hóa học (Tài năng) · `HHTT` = Hóa học (Tiên tiến) · `chung` = khối kiến thức chung/theo lĩnh vực
>
> Một môn có thể thuộc nhiều ngành (các mã ngăn cách bằng dấu phẩy). File này được sinh tự động bởi `gen_kct_hoa_v2.py` từ 6 file `Khung_chuong_trinh_*.md`; đừng sửa tay.

## I. Khối kiến thức chung & theo lĩnh vực

| Mã lớp | Tên môn | Số TC | Ngành |
|--------|---------|:-----:|-------|
| PHI1006 | Triết học Mác - Lênin | 3 | chung |
| PEC1008 | Kinh tế chính trị Mác - Lênin | 2 | chung |
| PHI1002 | Chủ nghĩa xã hội khoa học | 2 | chung |
| HIS1001 | Lịch sử Đảng Cộng sản Việt Nam | 2 | chung |
| POL1001 | Tư tưởng Hồ Chí Minh | 2 | chung |
| FLF1107 | Tiếng Anh B1 | 5 | chung |
| FLF1307 | Tiếng Pháp B1 | 5 | chung |
| FLF1407 | Tiếng Trung B1 | 5 | chung |
| PES1000 | Giáo dục thể chất | 4 | chung |
| CME1000 | Giáo dục quốc phòng-an ninh | 8 | chung |
| INM1000 | Tin học cơ sở | 2 | chung |
| HIS1056 | Cơ sở văn hóa Việt Nam | 3 | chung |
| GEO1050 | Khoa học trái đất và sự sống | 3 | chung |
| THL1057 | Nhà nước và pháp luật đại cương | 2 | chung |
| PHY1070 | Nhập môn Internet kết nối vạn vật | 2 | chung |
| MAT1060 | Nhập môn phân tích dữ liệu | 2 | chung |
| PHY1020 | Nhập môn Robotics | 3 | chung |
| FLF1108 | Tiếng Anh B2 | 5 | chung |
| FLF1308 | Tiếng Pháp B2 | 5 | chung |
| FLF1408 | Tiếng Trung B2 | 5 | chung |
| FLF1109 | Tiếng Anh C1 | 5 | chung |

## II. Môn theo ngành

| Mã lớp | Tên môn | Số TC | Ngành |
|--------|---------|:-----:|-------|
| CHE1048 | Hóa keo | 2 | HH, CNHH, CNHH_CLC, HD |
| CHE1051 | Hóa học đại cương 1 | 3 | HH, CNHH, CNHH_CLC, HD, HHTN |
| CHE1052 | Hóa học đại cương 2 | 3 | HH, CNHH, CNHH_CLC, HD, HHTN |
| CHE1054 | Thực tập hóa học vô cơ 1 | 2 | HH, CNHH, CNHH_CLC, HD |
| CHE1055 | Hóa học hữu cơ 1 (Hóa học) | 4 | HH |
| CHE1058 | Thực tập hóa học phân tích | 2 | HH, CNHH, CNHH_CLC, HD |
| CHE1062 | Thực tập hóa kỹ thuật | 2 | HH, CNHH, CNHH_CLC, HD |
| CHE1065 | Cơ sở hóa học vật liệu | 3 | HH, CNHH |
| CHE1065E | Cơ sở hóa học vật liệu (CLC) | 3 | CNHH_CLC |
| CHE1067 | Hóa học các hợp chất cao phân tử | 2 | HH, CNHH, CNHH_CLC, HD |
| CHE1075 | Cơ sở hóa sinh (Hóa học, CNKT Hóa học) | 3 | HH, CNHH |
| CHE1075E | Cơ sở hóa sinh (CLC, Hóa dược) | 3 | CNHH_CLC, HD |
| CHE1077 | Hóa học vô cơ 1 | 3 | HH, CNHH, CNHH_CLC, HD, HHTN |
| CHE1078 | Các phương pháp vật lý và hóa lý ứng dụng trong hóa học | 3 | HH, CNHH, CNHH_CLC, HD |
| CHE1079 | Hóa học môi trường | 3 | HH, CNHH |
| CHE1079E | Hóa học môi trường (CLC) | 3 | CNHH_CLC |
| CHE1082 | Cơ sở hóa học phân tích | 3 | HH, CNHH, CNHH_CLC, HD |
| CHE1083 | Hóa lý 1 (Hóa học) | 3 | HH |
| CHE1084 | Hóa lý 2 | 5 | HH, HHTN |
| CHE1084E | Hóa lý 2 (Tiên tiến) | 5 | HHTT |
| CHE1085 | Thực tập Hóa lý 1 (Hóa học) | 2 | HH |
| CHE1086 | Các phương pháp phân tích công cụ | 3 | HH, CNHH, CNHH_CLC, HD |
| CHE1087 | Thực tập các phương pháp phân tích công cụ | 2 | HH, CNHH, CNHH_CLC, HD |
| CHE1088 | Các phương pháp phân tích hiện đại | 3 | HH, CNHH |
| CHE1089 | Thực tập các phương pháp vật lý và hóa lý ứng dụng trong hóa học | 2 | HH, CNHH, CNHH_CLC, HD |
| CHE1090 | Hóa học vô cơ 2 | 3 | HH |
| CHE1091 | Hóa kỹ thuật | 3 | HH, CNHH, CNHH_CLC, HD |
| CHE1092 | Đối xứng phân tử và lý thuyết nhóm | 3 | HH, HHTN |
| CHE1093 | Phân tích và kiểm soát các quá trình công nghệ hóa học | 3 | CNHH |
| CHE1094E | Hóa học đại cương 1 (Tiên tiến) | 3 | HHTT |
| CHE1095E | Hóa học đại cương 2 (Tiên tiến) | 3 | HHTT |
| CHE1096 | Thực tập hóa học đại cương 2 | 2 | HH, CNHH, CNHH_CLC, HD, HHTN, HHTT |
| CHE1097E | Anh văn chuyên ngành Toán | 2 | HH, CNHH, CNHH_CLC, HD, HHTN, HHTT |
| CHE1098E | Anh văn chuyên ngành Lý | 2 | HH, CNHH, CNHH_CLC, HD, HHTN, HHTT |
| CHE1099E | Anh văn chuyên ngành Hóa | 2 | HH, CNHH, CNHH_CLC, HD, HHTN, HHTT |
| CHE1100E | Tiếng Anh thuyết trình 1 | 2 | HHTN, HHTT |
| CHE1101E | Tiếng Anh thuyết trình 2 | 2 | HHTN, HHTT |
| CHE1129 | Hóa học hữu cơ | 4 | CNHH, CNHH_CLC |
| CHE1131 | Hóa học hữu cơ 1 (Hóa dược) | 4 | HD |
| CHE1133 | Nghiên cứu khoa học | 3 | CNHH_CLC, HD, HHTN |
| CHE1133E | Nghiên cứu khoa học (Tiên tiến) | 3 | HHTT |
| CHE1191 | Thực tập hóa học hữu cơ 1 | 2 | HH, CNHH, CNHH_CLC, HD |
| CHE2003 | Thực tập hóa vô cơ 2 | 2 | HH |
| CHE2005 | Thực tập Hóa học hữu cơ 2 (Hóa học) | 2 | HH |
| CHE2008 | Thực tập hóa lý 2 (Hóa học) | 2 | HH |
| CHE2009 | Niên luận | 2 | HH, CNHH |
| CHE2014 | Dược lý | 3 | HD |
| CHE2015 | Công nghiệp Hóa dược | 3 | HD |
| CHE2016 | Thực tập hóa học hữu cơ 3 | 2 | HH |
| CHE2017 | Thực tập hóa lý 3 | 2 | HH |
| CHE2018 | Hóa lý | 4 | CNHH, CNHH_CLC |
| CHE2019 | Thực tập hóa lý | 2 | CNHH, CNHH_CLC, HD |
| CHE2021 | Thủy khí | 2 | CNHH, CNHH_CLC |
| CHE2030E | Hóa học dược liệu | 3 | HD |
| CHE2031E | Tổng hợp hóa dược | 3 | HD |
| CHE2033E | Enzym và protein trong tổng hợp hóa dược | 3 | HD |
| CHE2058 | Hóa dược đại cương | 3 | HD, HHTT |
| CHE2061 | Thực tập hóa dược | 2 | HD |
| CHE2071 | Vi sinh vật học | 3 | HD |
| CHE2102 | Hóa học Polyme | 3 | HHTN, HHTT |
| CHE2110 | Cơ sở Hóa học hữu cơ 1 (Tài năng) | 4 | HHTN |
| CHE2110E | Cơ sở Hóa học hữu cơ 1 (Tiên tiến) | 4 | HHTT |
| CHE2111 | Thực tập hóa học hữu cơ 1 (Tài năng, Tiên tiến) | 2 | HHTN, HHTT |
| CHE2112E | Hóa học vô cơ | 3 | HHTT |
| CHE2113 | Thực tập Hóa học vô cơ | 2 | HHTN, HHTT |
| CHE2114 | Hóa học hữu cơ 2 (Hóa học, Tài năng) | 3 | HH, HHTN |
| CHE2114E | Hóa học hữu cơ 2 (Hóa dược, Tiên tiến) | 3 | HD, HHTT |
| CHE2115 | Thực tập Hóa học hữu cơ 2 | 2 | HHTN, HHTT |
| CHE2116 | Cơ sở hóa học phân tích (Tài năng) | 3 | HHTN |
| CHE2116E | Cơ sở hóa học phân tích (Tiên tiến) | 3 | HHTT |
| CHE2117 | Thực tập hóa học phân tích (Tài năng, Tiên tiến) | 2 | HHTN, HHTT |
| CHE2118 | Hóa lý 1 (Tài năng) | 3 | HHTN |
| CHE2118E | Hóa lý 1 (Tiên tiến) | 3 | HHTT |
| CHE2119 | Thực tập Hóa lý 1 | 2 | HHTN, HHTT |
| CHE2120 | Hóa kỹ thuật (Tài năng) | 3 | HHTN |
| CHE2120E | Hóa kỹ thuật (Tiên tiến) | 3 | HHTT |
| CHE2121 | Thực tập hóa kỹ thuật (Tài năng, Tiên tiến) | 2 | HHTN, HHTT |
| CHE2123 | Thực tập hóa lý 2 | 2 | HHTN, HHTT |
| CHE2128 | Hóa học vô cơ nâng cao | 3 | HHTN, HHTT |
| CHE2129 | Hóa học phân tích nâng cao | 3 | HHTN, HHTT |
| CHE2130 | Động học và xúc tác (Tài năng) | 3 | HHTN |
| CHE2130E | Động học và xúc tác (Tiên tiến) | 3 | HHTT |
| CHE2131 | Hóa học hữu cơ nâng cao | 3 | HHTN, HHTT |
| CHE2132 | Phân tích công cụ (Tài năng) | 3 | HHTN |
| CHE2132E | Phân tích công cụ (Tiên tiến) | 3 | HHTT |
| CHE2133 | Thực hành phân tích công cụ | 2 | HHTN, HHTT |
| CHE2137 | Đại cương về Hóa học vật liệu (Tài năng) | 3 | HHTN |
| CHE2137E | Đại cương về Hóa học vật liệu (Tiên tiến) | 3 | HHTT |
| CHE2138 | Hóa sinh và cơ sở khoa học của sự sống (Tài năng) | 3 | HHTN |
| CHE2138E | Hóa sinh và cơ sở khoa học của sự sống (Tiên tiến) | 3 | HHTT |
| CHE2139 | Lý thuyết nhóm và đối xứng phân tử | 3 | HHTT |
| CHE2140 | Tin học ứng dụng trong hóa học và sinh học | 3 | HHTN, HHTT |
| CHE2145 | Hóa học môi trường (Tài năng) | 3 | HHTN |
| CHE2145E | Hóa học môi trường (Tiên tiến) | 3 | HHTT |
| CHE2146 | Kỹ thuật phản ứng (Tài năng) | 3 | HHTN |
| CHE2146E | Kỹ thuật phản ứng (Tiên tiến) | 3 | HHTT |
| CHE2147 | Hóa học xanh (Tài năng) | 3 | HHTN |
| CHE2147E | Hóa học xanh | 3 | CNHH_CLC, HD, HHTT |
| CHE2151 | Khoa học và ứng dụng của vật liệu polymer | 3 | HHTN |
| CHE2241 | Hóa học bề mặt và hóa keo | 3 | HHTN, HHTT |
| CHE3000 | Các phương pháp nghiên cứu cấu trúc trong hóa vô cơ | 3 | HH |
| CHE3010 | Các phương pháp phân tích quang học (Hóa học) | 2 | HH |
| CHE3013 | Xử lý mẫu trong hóa phân tích | 2 | HH |
| CHE3014 | Xử lý số liệu thực nghiệm trong hóa học phân tích | 2 | HHTN |
| CHE3027 | Ăn mòn và bảo vệ kim loại (CNKT Hóa học) | 2 | CNHH |
| CHE3027E | Ăn mòn và bảo vệ kim loại (CLC) | 2 | CNHH_CLC |
| CHE3036 | Quản lý và xử lý chất thải rắn | 2 | CNHH, CNHH_CLC |
| CHE3037 | Phân tích môi trường (CNKT Hóa học) | 2 | CNHH |
| CHE3037E | Phân tích môi trường (CLC) | 2 | CNHH_CLC |
| CHE3045 | Hóa học dầu mỏ | 3 | HH, CNHH, HHTN, HHTT |
| CHE3045E | Hóa học dầu mỏ (CLC) | 3 | CNHH_CLC |
| CHE3046 | Công nghệ lọc dầu (CNKT Hóa học) | 2 | CNHH |
| CHE3046E | Công nghệ lọc dầu (CLC) | 2 | CNHH_CLC |
| CHE3047 | Công nghệ hóa dầu | 2 | CNHH, CNHH_CLC |
| CHE3049 | Phụ gia khai thác, vận chuyển và bảo quản dầu mỏ | 2 | CNHH |
| CHE3050 | Các sản phẩm dầu mỏ | 2 | CNHH, CNHH_CLC |
| CHE3051 | Công nghệ sản xuất nhiên liệu dầu và khí | 2 | CNHH, CNHH_CLC |
| CHE3052 | Công nghệ chế tạo monome và các hóa chất cơ bản từ dầu mỏ | 2 | CNHH |
| CHE3054 | An toàn và bảo vệ môi trường trong công nghiệp dầu khí | 2 | CNHH, CNHH_CLC |
| CHE3055 | Công nghệ hidro xử lý các sản phẩm dầu khí | 2 | CNHH, CNHH_CLC |
| CHE3060 | Công nghệ hóa sinh | 2 | CNHH, CNHH_CLC |
| CHE3063 | Hóa học thực phẩm | 2 | CNHH |
| CHE3071 | Mô hình hóa và tối ưu hóa các quá trình công nghệ hóa học | 2 | CNHH, CNHH_CLC |
| CHE3073 | Tin học ứng dụng trong công nghệ hóa học | 2 | CNHH, CNHH_CLC |
| CHE3123 | Công nghệ xử lý ô nhiễm môi trường | 3 | CNHH, HHTT |
| CHE3126 | Công nghệ lọc, hóa dầu | 3 | HHTT |
| CHE3129 | Thiết kế quá trình Công nghệ hóa học | 3 | CNHH |
| CHE3135 | Hóa học phức chất | 3 | HH |
| CHE3138 | Các phương pháp phân tích điện hóa (Hóa học) | 3 | HH |
| CHE3139 | Các phương pháp phân tích quang học | 3 | HHTN, HHTT |
| CHE3140 | Các phương pháp tách trong phân tích | 3 | HH |
| CHE3141 | Tổng hợp hữu cơ | 3 | HH |
| CHE3142 | Hóa học các hợp chất thiên nhiên | 3 | HH, HD, HHTN |
| CHE3144 | Lý thuyết xúc tác và ứng dụng | 3 | HH, HHTN |
| CHE3158 | Công nghệ sản xuất sạch | 3 | CNHH |
| CHE3162 | Các thuốc kháng sinh và miễn dịch | 3 | HD |
| CHE3165 | Tổng hợp tá dược | 3 | HD |
| CHE3170 | Phân tích cấu trúc các hợp chất có hoạt tính sinh học | 3 | HD |
| CHE3171 | Kiểm nghiệm thuốc và tiêu chuẩn dược phẩm | 3 | HD |
| CHE3175 | Tổng hợp các thuốc kháng sinh, chống HIV, chống ung thư | 3 | HD |
| CHE3179 | Động học và xúc tác (Hóa học) | 4 | HH |
| CHE3180 | Phương pháp nghiên cứu dược liệu | 2 | HD |
| CHE3182 | Chất chỉ thị dùng trong xét nghiệm y học | 2 | HD |
| CHE3184 | Sàng lọc và đánh giá hoạt tính của dược liệu | 2 | HD |
| CHE3185 | Thực phẩm chức năng | 2 | HD |
| CHE3186 | Dược học cổ truyền | 2 | HD |
| CHE3187 | Cơ sở lý thuyết hóa hữu cơ hiện đại | 3 | HH, HHTN |
| CHE3188 | Vật liệu nano và composit | 3 | HH |
| CHE3189 | Hóa sinh vô cơ | 3 | HH |
| CHE3190 | Hóa học các nguyên tố hiếm | 3 | HH |
| CHE3191 | Hóa học các nguyên tố phóng xạ | 3 | HH |
| CHE3192 | Hóa Vô cơ ứng dụng | 3 | HH, HHTN |
| CHE3193 | Ứng dụng phương pháp phổ trong hóa học hữu cơ | 3 | HH |
| CHE3198 | Thực tập hóa môi trường | 2 | CNHH, CNHH_CLC |
| CHE3199 | Ứng dụng các phương pháp sinh học trong công nghệ môi trường | 2 | CNHH, CNHH_CLC |
| CHE3200 | Thực tập hóa dầu | 2 | CNHH, CNHH_CLC |
| CHE3205 | Hóa lý hữu cơ | 3 | HH, HHTN |
| CHE3207 | Hóa học vô cơ nâng cao (Hóa học) | 3 | HH |
| CHE3211 | Hóa lý vô cơ | 3 | HHTN, HHTT |
| CHE3212 | Các phương pháp vật lý trong hóa học vật liệu | 3 | HHTN, HHTT |
| CHE3213 | Hóa sinh vô cơ 1 | 3 | HHTN, HHTT |
| CHE3215 | Các chương chọn lọc của hóa học vô cơ | 3 | HHTN, HHTT |
| CHE3217 | Hóa lý hữu cơ (Tiên tiến) | 3 | HHTT |
| CHE3218 | Tổng hợp hữu cơ nâng cao | 3 | HHTN, HHTT |
| CHE3219 | Các phương pháp nghiên cứu Hóa học hữu cơ | 3 | HHTN, HHTT |
| CHE3220 | Các chương chọn lọc trong hóa học hữu cơ | 3 | HHTN, HHTT |
| CHE3230 | Nhiệt động học thống kê | 3 | HH, HHTN, HHTT |
| CHE3231 | Cơ học lượng tử và các phương pháp phổ | 3 | HHTN, HHTT |
| CHE3234 | Các chương chọn lọc của Hóa lý | 3 | HHTN, HHTT |
| CHE3238 | Phương pháp phân tích sắc ký trong hóa học hữu cơ | 3 | HH |
| CHE3239 | Động học điện hóa | 3 | HH |
| CHE3240 | Hóa lý các hợp chất cao phân tử | 3 | HH |
| CHE3241 | Tin học ứng dụng trong hóa học | 3 | HH |
| CHE3242 | Quang phổ phân tử | 3 | HH |
| CHE3243 | Hóa học bề mặt và ứng dụng | 3 | HH |
| CHE3244 | Mô phỏng các quá trình hóa học và hóa lý bằng máy tính | 3 | HH |
| CHE3245 | Hóa học phân tích nâng cao (Hóa học) | 4 | HH |
| CHE3246 | Hóa học hữu cơ nâng cao (Hóa học) | 4 | HH |
| CHE3247 | Xúc tác hữu cơ | 3 | HH, HHTN |
| CHE3248 | Các kỹ thuật xử lý mẫu phân tích | 3 | HHTN, HHTT |
| CHE3249 | Các phương pháp phân tích điện hóa | 3 | HHTN, HHTT |
| CHE3250 | Các phương pháp tách và sắc ký | 3 | HHTN, HHTT |
| CHE3251 | Kỹ thuật phản ứng hóa học (CNKT Hóa học) | 3 | CNHH |
| CHE3251E | Kỹ thuật phản ứng hóa học (CLC) | 3 | CNHH_CLC |
| CHE3252 | Nhiệt động kỹ thuật hóa học | 3 | CNHH, CNHH_CLC |
| CHE3253 | Truyền nhiệt và chuyển khối | 3 | CNHH, CNHH_CLC |
| CHE3254 | Kỹ thuật tách chất | 3 | CNHH, CNHH_CLC |
| CHE3255 | Thực tập công nghệ kỹ thuật hóa học | 2 | CNHH, CNHH_CLC |
| CHE3256 | Mô phỏng trong công nghệ hóa học | 2 | CNHH, CNHH_CLC |
| CHE3257 | Thiết kế thiết bị công nghệ hóa học | 2 | CNHH, CNHH_CLC |
| CHE3258 | Vẽ kỹ thuật | 3 | CNHH, CNHH_CLC |
| CHE3259 | Động hóa học kỹ thuật (CNKT Hóa học) | 3 | CNHH |
| CHE3259E | Động hóa học kỹ thuật (CLC) | 3 | CNHH_CLC |
| CHE3260 | Công nghệ hóa học vô cơ | 3 | CNHH, CNHH_CLC |
| CHE3261 | Công nghệ hóa học hữu cơ | 3 | CNHH, CNHH_CLC |
| CHE3263 | Các phương pháp xử lý nước và nước thải (CNKT Hóa học) | 2 | CNHH |
| CHE3263E | Các phương pháp xử lý nước và nước thải (CLC) | 2 | CNHH_CLC |
| CHE3264 | Xử lý khí thải | 2 | CNHH, CNHH_CLC |
| CHE3266 | Xúc tác trong công nghiệp lọc, hóa dầu (CNKT Hóa học) | 2 | CNHH |
| CHE3266E | Xúc tác trong công nghiệp lọc, hóa dầu (CLC) | 2 | CNHH_CLC |
| CHE3267 | Các phương pháp tổng hợp vật liệu | 2 | CNHH, CNHH_CLC |
| CHE3268 | Công nghệ vật liệu polyme và compozit | 2 | CNHH, CNHH_CLC |
| CHE3269 | Công nghệ vật liệu màng lọc (CNKT Hóa học) | 2 | CNHH |
| CHE3269E | Công nghệ vật liệu màng lọc (CLC) | 2 | CNHH_CLC |
| CHE3270 | Công nghệ vật liệu nano và nano compozit | 2 | CNHH, CNHH_CLC |
| CHE3276 | Công nghệ điện hóa và mạ điện | 2 | CNHH, CNHH_CLC |
| CHE3279 | Vật liệu vô cơ | 3 | HH |
| CHE3282E | Tổng hợp bất đối xứng | 2 | HD |
| CHE3283 | Sinh học tế bào và gen | 3 | HD |
| CHE3283E | Bán tổng hợp thuốc từ hợp chất thiên nhiên | 3 | HD |
| CHE3284 | Các phương pháp nghiên cứu vật liệu | 2 | CNHH, CNHH_CLC |
| CHE3286 | Thực tập hướng nghiệp | 3 | HH, CNHH, CNHH_CLC, HD, HHTN, HHTT |
| CHE3287 | Thiết kế thuốc | 2 | HD |
| CHE3300 | Các phương pháp phân tích cấu trúc và định lượng | 4 | HH, CNHH, CNHH_CLC, HD |
| CHE3301 | Thực tập các phương pháp phân tích cấu trúc và định lượng | 2 | HH, CNHH, CNHH_CLC, HD |
| CHE3302 | Hóa lý (Hóa dược) | 5 | HD |
| CHE3303 | Phương pháp nghiên cứu khoa học | 3 | HH, CNHH, HHTN, HHTT |
| CHE3303E | Phương pháp nghiên cứu khoa học (CLC, Hóa dược) | 3 | CNHH_CLC, HD |
| CHE3305 | Phân tích sinh hóa | 2 | HH |
| CHE3306 | Thống kê ứng dụng trong hóa phân tích | 2 | HH |
| CHE3307 | Các phương pháp phân tích không xử lý mẫu | 2 | HH |
| CHE3308 | Phương pháp phân tích điện di | 2 | HH |
| CHE3310 | Độc chất học môi trường cơ sở | 2 | CNHH, CNHH_CLC |
| CHE3311 | Công nghệ khí tự nhiên và khí dầu mỏ | 2 | CNHH, CNHH_CLC |
| CHE3312 | An toàn và phụ gia thực phẩm | 2 | CNHH |
| CHE3313 | Công nghệ sản xuất rượu bia, nước giải khát | 2 | CNHH |
| CHE4051 | Khóa luận tốt nghiệp (CLC, Hóa dược) | 10 | CNHH_CLC, HD |
| CHE4052 | Khóa luận tốt nghiệp (Hóa học, CNKT Hóa học) | 7 | HH, CNHH |
| CHE4054 | Khóa luận tốt nghiệp (Tài năng) | 10 | HHTN |
| CHE4054E | Khóa luận tốt nghiệp (Tiên tiến) | 10 | HHTT |
| MAT1090 | Đại số tuyến tính | 3 | HH, CNHH, CNHH_CLC, HD, HHTT |
| MAT1091 | Giải tích 1 | 3 | HH, CNHH, CNHH_CLC, HD, HHTT |
| MAT1092 | Giải tích 2 | 3 | HH, CNHH, CNHH_CLC, HD, HHTT |
| MAT1101 | Xác suất thống kê | 3 | HH, CNHH, CNHH_CLC, HD, HHTN, HHTT |
| MAT1260 | Phương trình vi phân | 3 | HHTN, HHTT |
| MAT1290 | Đại số tuyến tính (Tài năng) | 4 | HHTN |
| MAT1291 | Giải tích 1 (Tài năng) | 4 | HHTN |
| MAT1292 | Giải tích 2 (Tài năng) | 4 | HHTN |
| PHY1065 | Vật lý lượng tử | 3 | HHTT |
| PHY1100 | Cơ - Nhiệt | 3 | HH, CNHH, CNHH_CLC, HD |
| PHY1103 | Điện - Quang | 3 | HH, CNHH, CNHH_CLC, HD |
| PHY1104 | Thực hành Vật lý đại cương | 2 | HH, CNHH, HHTN, HHTT |
| PHY1159 | Vật lý đại cương 1 | 3 | HHTN, HHTT |
| PHY1161 | Vật lý đại cương 2 | 3 | HHTN, HHTT |

## III. Nhóm dùng chung tài liệu

Mỗi dòng là một `sync_group`: mọi mã trong dòng dùng chung tài liệu. Cột cuối là mã môn khoa khác đã có trong DB, giữ nguyên tên và khoa của chúng.

| Nhóm | Tên môn | Mã khoa Hóa | Mã khoa khác đã có trong DB |
|------|---------|-------------|-----------------------------|
| g-dstt | Đại số tuyến tính | MAT1090, MAT1290 | MAT1044, MAT2400 |
| g-gt1 | Giải tích 1 | MAT1091, MAT1291 | MAT1041, MAT2302, MAT2501 |
| g-gt2 | Giải tích 2 | MAT1092, MAT1292 | MAT1042, MAT2303, MAT2502 |
| g-hoa-an-mon-va-bao-ve-kim-loai | Ăn mòn và bảo vệ kim loại | CHE3027, CHE3027E |  |
| g-hoa-cac-phuong-phap-phan-tich-dien-hoa | Các phương pháp phân tích điện hóa | CHE3138, CHE3249 |  |
| g-hoa-cac-phuong-phap-phan-tich-quang-hoc | Các phương pháp phân tích quang học | CHE3010, CHE3139 |  |
| g-hoa-cac-phuong-phap-xu-ly-nuoc-va-nuoc-thai | Các phương pháp xử lý nước và nước thải | CHE3263, CHE3263E |  |
| g-hoa-co-so-hoa-hoc-huu-co-1 | Cơ sở Hóa học hữu cơ 1 | CHE2110, CHE2110E |  |
| g-hoa-co-so-hoa-hoc-phan-tich | Cơ sở hóa học phân tích | CHE1082, CHE2116, CHE2116E |  |
| g-hoa-co-so-hoa-hoc-vat-lieu | Cơ sở hóa học vật liệu | CHE1065, CHE1065E |  |
| g-hoa-co-so-hoa-sinh | Cơ sở hóa sinh | CHE1075, CHE1075E |  |
| g-hoa-cong-nghe-loc-dau | Công nghệ lọc dầu | CHE3046, CHE3046E |  |
| g-hoa-cong-nghe-vat-lieu-mang-loc | Công nghệ vật liệu màng lọc | CHE3269, CHE3269E |  |
| g-hoa-dai-cuong-ve-hoa-hoc-vat-lieu | Đại cương về Hóa học vật liệu | CHE2137, CHE2137E |  |
| g-hoa-dong-hoa-hoc-ky-thuat | Động hóa học kỹ thuật | CHE3259, CHE3259E |  |
| g-hoa-dong-hoc-va-xuc-tac | Động học và xúc tác | CHE2130, CHE2130E, CHE3179 |  |
| g-hoa-hoa-hoc-dai-cuong-1 | Hóa học đại cương 1 | CHE1051, CHE1094E |  |
| g-hoa-hoa-hoc-dai-cuong-2 | Hóa học đại cương 2 | CHE1052, CHE1095E |  |
| g-hoa-hoa-hoc-dau-mo | Hóa học dầu mỏ | CHE3045, CHE3045E |  |
| g-hoa-hoa-hoc-huu-co-1 | Hóa học hữu cơ 1 | CHE1055, CHE1131 |  |
| g-hoa-hoa-hoc-huu-co-2 | Hóa học hữu cơ 2 | CHE2114, CHE2114E |  |
| g-hoa-hoa-hoc-huu-co-nang-cao | Hóa học hữu cơ nâng cao | CHE2131, CHE3246 |  |
| g-hoa-hoa-hoc-moi-truong | Hóa học môi trường | CHE1079, CHE1079E, CHE2145, CHE2145E |  |
| g-hoa-hoa-hoc-phan-tich-nang-cao | Hóa học phân tích nâng cao | CHE2129, CHE3245 |  |
| g-hoa-hoa-hoc-vo-co-nang-cao | Hóa học vô cơ nâng cao | CHE2128, CHE3207 |  |
| g-hoa-hoa-hoc-xanh | Hóa học xanh | CHE2147, CHE2147E |  |
| g-hoa-hoa-ky-thuat | Hóa kỹ thuật | CHE1091, CHE2120, CHE2120E |  |
| g-hoa-hoa-ly | Hóa lý | CHE2018, CHE3302 |  |
| g-hoa-hoa-ly-1 | Hóa lý 1 | CHE1083, CHE2118, CHE2118E |  |
| g-hoa-hoa-ly-2 | Hóa lý 2 | CHE1084, CHE1084E |  |
| g-hoa-hoa-ly-huu-co | Hóa lý hữu cơ | CHE3205, CHE3217 |  |
| g-hoa-hoa-sinh-va-co-so-khoa-hoc-cua-su-song | Hóa sinh và cơ sở khoa học của sự sống | CHE2138, CHE2138E |  |
| g-hoa-khoa-luan-tot-nghiep | Khóa luận tốt nghiệp | CHE4051, CHE4052, CHE4054, CHE4054E |  |
| g-hoa-ky-thuat-phan-ung | Kỹ thuật phản ứng | CHE2146, CHE2146E |  |
| g-hoa-ky-thuat-phan-ung-hoa-hoc | Kỹ thuật phản ứng hóa học | CHE3251, CHE3251E |  |
| g-hoa-nghien-cuu-khoa-hoc | Nghiên cứu khoa học | CHE1133, CHE1133E |  |
| g-hoa-phan-tich-cong-cu | Phân tích công cụ | CHE2132, CHE2132E |  |
| g-hoa-phan-tich-moi-truong | Phân tích môi trường | CHE3037, CHE3037E |  |
| g-hoa-phuong-phap-nghien-cuu-khoa-hoc | Phương pháp nghiên cứu khoa học | CHE3303, CHE3303E |  |
| g-hoa-thuc-tap-hoa-hoc-huu-co-1 | Thực tập hóa học hữu cơ 1 | CHE1191, CHE2111 |  |
| g-hoa-thuc-tap-hoa-hoc-huu-co-2 | Thực tập Hóa học hữu cơ 2 | CHE2005, CHE2115 |  |
| g-hoa-thuc-tap-hoa-hoc-phan-tich | Thực tập hóa học phân tích | CHE1058, CHE2117 |  |
| g-hoa-thuc-tap-hoa-ky-thuat | Thực tập hóa kỹ thuật | CHE1062, CHE2121 |  |
| g-hoa-thuc-tap-hoa-ly-1 | Thực tập Hóa lý 1 | CHE1085, CHE2119 |  |
| g-hoa-thuc-tap-hoa-ly-2 | Thực tập hóa lý 2 | CHE2008, CHE2123 |  |
| g-hoa-xuc-tac-trong-cong-nghiep-loc-hoa-dau | Xúc tác trong công nghiệp lọc, hóa dầu | CHE3266, CHE3266E |  |
| g-khtdss | Khoa học trái đất và sự sống | GEO1050 | HUS1021 |
| g-nmiot | Nhập môn Internet kết nối vạn vật | PHY1070 | HUS1022 |
| g-nmptdl | Nhập môn phân tích dữ liệu | MAT1060 | INT2601, HUS1023 |
| g-nmrobotic | Nhập môn Robotics | PHY1020 | HUS1024 |
| g-ptvp | Phương trình vi phân | MAT1260 | MAT2305, MAT2314, MAT2403 |
| g-thcs | Tin học cơ sở | INM1000 | HUS1011 |
| g-vldc1 | Vật lý đại cương 1 | PHY1159 | PHY1101 |
| g-vldc2 | Vật lý đại cương 2 | PHY1161 | PHY1102 |

## Ghi chú

- **Chính tả:** tên môn trong file này thống nhất Hóa/hóa, Khóa, kỹ, lý, ký. Mỗi mã lấy cách viết xuất hiện nhiều nhất giữa các ngành. File khung từng ngành vẫn giữ đúng như bản in.
- **Trùng tên trong khoa:** các mã cùng tên (kể cả cặp có/không hậu tố E) là các môn riêng, nối với nhau bằng một nhóm ở mục III. Mã dùng ở nhiều ngành nhất giữ tên trần; các mã còn lại mang hậu tố là các ngành dùng mã đó; nếu hòa thì mọi mã đều mang hậu tố.
- **Trùng tên với khoa khác:** giữ nguyên tên (khoa đã phân biệt). Chỉ nối nhóm với các môn liệt kê ở cột cuối mục III.
- **Mã đã có trong DB** (khối chung và MAT1101 = `xstk`) được bỏ qua khi chèn: giữ nguyên tên, khoa và id cũ, chỉ thêm ngành và nhóm. MAT1101 vẫn ở nhóm `g-xstk` có sẵn. Script migration in danh sách này khi sinh SQL.
- **Khoa:** mọi môn mới nhận khoa `hoa-hoc`, kể cả mã MAT/PHY/FLF, vì sinh viên học chúng trong khung khoa Hóa.
- **Phương pháp nghiên cứu khoa học, Khóa luận:** không nối với khoa Toán. Hệ quả tạm chấp nhận: câu hỏi chat chỉ ghi tên môn trần sẽ lọc về nhóm của khoa Hóa, cho tới khi chatbot biết khoa/ngành của người dùng.
