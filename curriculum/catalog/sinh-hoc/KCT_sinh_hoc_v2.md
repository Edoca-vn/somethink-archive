# Tổng hợp các môn học cần insert vào database
# Khoa Sinh học (`sinh-hoc`), đơn vị `sinh-hoc`, migration 083 — nạp cả khoa: mã có sẵn được thêm ngành
# 3 ngành: Sinh học, Công nghệ sinh học, Sinh dược học

> **Chú thích cột Ngành:** `SH` = Sinh học · `CNSH` = Công nghệ sinh học · `SDH` = Sinh dược học · `chung` = khối kiến thức chung/theo lĩnh vực
>
> **Khoa phụ trách** chỉ ghi khi khác `sinh-hoc`. **Trạng thái:** `mới` = chèn mới vào khoa này; `có sẵn` = đã có trong DB, giữ nguyên tên, khoa, id, số TC (chỉ thêm ngành và nhóm); `nhiều đơn vị` = mã mới dùng ở nhiều đơn vị, khoa phụ trách là đơn vị số migration nhỏ nhất, mọi đơn vị chèn cùng một dòng; `khối chung` = mã mới ở khối I/II, khoa `chung`.
>
> File này được sinh tự động bởi `curriculum/catalog/gen_catalog.py merge sinh-hoc` từ các file `curriculum/hus_web/sinh-hoc/<ngành>/03_khung_chuong_trinh.md`, `baseline.json`, `decisions.py` và `sinh-hoc/config.py`; đừng sửa tay.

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
| INM1001 | Tin học cơ sở | 3 | chung | chung | khối chung |
| GEO1050 | Khoa học trái đất và sự sống | 3 | chung | chung | có sẵn |
| PHY1070 | Nhập môn Internet kết nối vạn vật | 2 | chung | chung | có sẵn |
| MAT1060 | Nhập môn phân tích dữ liệu | 2 | chung | chung | có sẵn |
| PHY1020 | Nhập môn Robotics | 3 | chung | chung | có sẵn |

## II. Môn theo ngành

| Mã lớp | Tên môn | Số TC | Ngành | Khoa phụ trách | Trạng thái |
|--------|---------|:-----:|-------|----------------|------------|
| BIO1060 | Tiếng Anh chuyên ngành | 2 | SDH |  | mới |
| BIO1101E | Các nguyên lý cải biến di truyền vi sinh vật | 3 | CNSH |  | mới |
| BIO1102E | Cây thuốc và Dược liệu | 3 | CNSH |  | mới |
| BIO1103E | Côn trùng học | 3 | SH, CNSH |  | mới |
| BIO1104E | Công nghệ mô và tế bào thực vật | 3 | CNSH |  | mới |
| BIO1105E | Công nghệ protein-enzym | 3 | CNSH |  | mới |
| BIO1106E | Di truyền học người | 3 | SH |  | mới |
| BIO1107E | Địa lý sinh vật | 3 | SH |  | mới |
| BIO1108E | Độc tố tự nhiên và ứng dụng (Công nghệ sinh học) | 3 | CNSH |  | mới |
| BIO1109E | Enzym học | 3 | SH |  | mới |
| BIO1110E | Nội tiết học | 3 | SH, CNSH |  | mới |
| BIO1111E | Nuôi cấy mô tế bào thực vật | 3 | SH |  | mới |
| BIO1112E | Phương pháp nghiên cứu thực vật | 3 | SH |  | mới |
| BIO1114E | Sinh học khối u (Sinh học) | 3 | SH |  | mới |
| BIO1115E | Sinh học phân tử người | 3 | SH, CNSH |  | mới |
| BIO1116E | Sinh học phát triển (Sinh học) | 3 | SH |  | mới |
| BIO1117E | Sinh lý tuần hoàn | 3 | SH, CNSH |  | mới |
| BIO1118E | Sinh thái học môi trường | 3 | SH, CNSH |  | mới |
| BIO1119E | Sinh vật biến đổi gen và ứng dụng | 3 | CNSH |  | mới |
| BIO1120E | Tiếng Anh chuyên ngành Sinh học (Công nghệ sinh học) | 2 | CNSH |  | mới |
| BIO1122E | Cơ sở vi sinh vật học phân tử | 3 | SH |  | mới |
| BIO1123E | Vi sinh vật học ứng dụng (Sinh học) | 3 | SH |  | mới |
| BIO1127 | Bệnh học miễn dịch và trị liệu | 3 | CNSH |  | mới |
| BIO1128 | Cá thể và quần thể | 3 | SH |  | mới |
| BIO1130 | Các nguyên lý của sinh học bảo tồn | 2 | CNSH |  | mới |
| BIO1131 | Cơ sở công nghệ lên men | 3 | CNSH |  | mới |
| BIO1132 | Cơ sở phân tử của bệnh | 3 | CNSH |  | mới |
| BIO1133 | Cơ sở phân tử của ung thư | 3 | SH |  | mới |
| BIO1135 | Cơ sở sinh thái học | 3 | SH |  | mới |
| BIO1136 | Công nghệ mô và tế bào động vật | 3 | CNSH |  | mới |
| BIO1137 | Công nghệ sinh học dược phẩm | 3 | CNSH |  | mới |
| BIO1139 | Công nghệ Sinh học trong bảo tồn thực vật | 3 | CNSH |  | mới |
| BIO1140 | Công nghệ Sinh học trong bảo vệ thực vật | 3 | CNSH |  | mới |
| BIO1141 | Công nghệ tảo và nấm | 3 | CNSH |  | mới |
| BIO1142 | Công nghệ tế bào gốc | 3 | CNSH |  | mới |
| BIO1144 | Công nghệ vi tảo | 3 | CNSH |  | mới |
| BIO1145 | Danh pháp thực vật | 3 | SH |  | mới |
| BIO1148 | Di truyền học phân tử | 3 | SH |  | mới |
| BIO1149 | Di truyền học ung thư | 3 | CNSH |  | mới |
| BIO1155 | Động vật học động vật có xương sống | 3 | SH |  | mới |
| BIO1157 | Động vật học động vật không xương sống | 3 | SH |  | mới |
| BIO1158 | Động vật không xương sống và ứng dụng (Công nghệ sinh học) | 2 | CNSH |  | mới |
| BIO1159 | Động vật y học | 3 | CNSH |  | mới |
| BIO1161 | Hóa sinh học các hợp chất có hoạt tính sinh học | 3 | SH, CNSH |  | mới |
| BIO1162 | Hóa sinh học chế biến thực phẩm | 3 | CNSH |  | mới |
| BIO1163 | Hóa sinh học (Công nghệ sinh học) | 2 | CNSH |  | mới |
| BIO1164 | Hóa sinh học (Sinh học) | 3 | SH |  | mới |
| BIO1165 | Thực tập thiên nhiên | 2 | SH, CNSH |  | mới |
| BIO1166 | Tiến hóa hình thái của thực vật hạt kín | 3 | SH |  | mới |
| BIO1170 | Ký sinh trùng đại cương | 2 | CNSH |  | mới |
| BIO1172 | Kỹ thuật di truyền (Sinh học) | 2 | SH |  | mới |
| BIO1173 | Kỹ thuật di truyền (Công nghệ sinh học) | 3 | CNSH |  | mới |
| BIO1175 | Lý sinh học (Công nghệ sinh học) | 3 | CNSH |  | mới |
| BIO1176 | Lý sinh học (Sinh học) | 3 | SH |  | mới |
| BIO1178 | Miễn dịch học (Công nghệ sinh học) | 3 | CNSH |  | mới |
| BIO1179 | Miễn dịch học (Sinh học) | 3 | SH |  | mới |
| BIO1181 | Môi trường và phát triển bền vững (Sinh học) | 2 | SH |  | mới |
| BIO1182 | Môi trường và phát triển bền vững (Công nghệ sinh học) | 3 | CNSH |  | mới |
| BIO1184 | Nguyên tắc phân loại sinh vật | 3 | SH |  | mới |
| BIO1185 | Nhập môn công nghệ sinh học | 3 | SH |  | mới |
| BIO1187 | Phương pháp luận trong nghiên cứu khoa học sự sống | 3 | SH, CNSH |  | mới |
| BIO1188 | Phương pháp nghiên cứu cá | 2 | SH |  | mới |
| BIO1190 | Proteomic và sinh học cấu trúc | 3 | SH, CNSH |  | mới |
| BIO1191 | Proteomics miễn dịch | 3 | SH |  | mới |
| BIO1192 | Quản lý các hệ sinh thái | 3 | SH |  | mới |
| BIO1193 | Quản lý các khu bảo tồn thiên nhiên | 2 | CNSH |  | mới |
| BIO1194 | Seminar tế bào gốc | 3 | SH |  | mới |
| BIO1195 | Sinh học chức năng thực vật | 3 | CNSH |  | mới |
| BIO1197 | Sinh học khối u (Công nghệ sinh học) | 3 | CNSH |  | mới |
| BIO1201 | Sinh học phân tử (Công nghệ sinh học) | 2 | CNSH |  | mới |
| BIO1202 | Sinh học phân tử (Sinh học) | 3 | SH |  | mới |
| BIO1203 | Sinh học phát triển (Công nghệ sinh học) | 2 | CNSH |  | mới |
| BIO1204 | Sinh học quần thể | 3 | SH |  | mới |
| BIO1206 | Sinh học tế bào (Công nghệ sinh học) | 2 | CNSH |  | mới |
| BIO1208 | Sinh học thần kinh | 3 | SH, CNSH |  | mới |
| BIO1209 | Sinh học tiến hóa | 3 | SH, CNSH |  | mới |
| BIO1210 | Sinh học ứng dụng và bảo tồn Động vật có xương sống (Công nghệ sinh học) | 2 | CNSH |  | mới |
| BIO1213 | Sinh lý học người và động vật | 3 | SH, CNSH |  | mới |
| BIO1215 | Sinh lý học thực vật (Sinh học) | 3 | SH |  | mới |
| BIO1217 | Sinh lý sinh trưởng và phát triển thực vật | 3 | SH |  | mới |
| BIO1219 | Sinh thái học ứng dụng | 3 | SH, CNSH |  | mới |
| BIO1220 | Sinh thái học (Công nghệ sinh học) | 2 | CNSH |  | mới |
| BIO1221 | Tập tính học động vật | 3 | CNSH |  | mới |
| BIO1222 | Tế bào và cơ thể | 3 | SH |  | mới |
| BIO1223 | Thực hành Đa dạng sinh học và sinh thái học | 2 | CNSH |  | mới |
| BIO1224 | Thực hành Sinh học thực nghiệm 1 | 2 | CNSH |  | mới |
| BIO1225 | Thực hành Sinh học thực nghiệm 2 | 2 | CNSH |  | mới |
| BIO1226 | Thực tập thực tế Công nghệ Sinh học | 3 | CNSH |  | mới |
| BIO1228 | Thực vật học (Sinh học) | 4 | SH |  | mới |
| BIO1230 | Thực vật và con người | 2 | SH |  | mới |
| BIO1231 | Thực vật và ứng dụng | 2 | CNSH |  | mới |
| BIO1232 | Thủy sinh học | 3 | SH |  | mới |
| BIO1233 | Tin sinh học (Công nghệ sinh học) | 3 | CNSH |  | mới |
| BIO1236 | Vi sinh vật học công nghiệp | 2 | SH |  | mới |
| BIO1237 | Vi sinh vật học thực phẩm | 3 | CNSH |  | mới |
| BIO1238 | Vi sinh vật học ứng dụng (Công nghệ sinh học) | 3 | CNSH |  | mới |
| BIO1239 | Vi sinh vật học và xử lý môi trường | 3 | CNSH |  | mới |
| BIO1241 | Vi sinh vật học | 3 | SH, CNSH |  | mới |
| BIO1242 | Vi sinh vật y học | 3 | SH |  | mới |
| BIO1243 | Virus học cơ sở | 3 | SH, CNSH |  | mới |
| BIO1244 | Di truyền y học | 3 | CNSH |  | mới |
| BIO1245 | Dinh dưỡng khoáng ở thực vật | 3 | SH |  | mới |
| BIO1247 | Dấu chuẩn di truyền và nhận dạng cá thể | 2 | CNSH |  | mới |
| BIO1248 | Di truyền học vi sinh vật | 3 | CNSH |  | mới |
| BIO1249 | Di truyền học (Sinh học) | 3 | SH |  | mới |
| BIO1253 | Thống kê sinh học (Sinh học) | 3 | SH |  | mới |
| BIO1254 | Tiếng Anh chuyên ngành Sinh học (Sinh học) | 2 | SH |  | mới |
| BIO1255E | Tin sinh học (Sinh học) | 3 | SH |  | mới |
| BIO1257 | Bảo tồn và phát triển động thực vật Việt Nam | 3 | SH |  | mới |
| BIO2046 | Sinh học tế bào (Sinh dược học) | 2 | SDH |  | mới |
| BIO2047 | Di truyền học | 2 | CNSH, SDH |  | mới |
| BIO2048 | Sinh học phân tử (Sinh dược học) | 2 | SDH |  | mới |
| BIO2049 | Vi sinh vật học (Sinh dược học) | 2 | SDH |  | mới |
| BIO2128 | Sinh lý học người và động vật (Sinh dược học) | 3 | SDH |  | mới |
| BIO2129 | Thực vật học (Sinh dược học) | 3 | SDH |  | mới |
| BIO2130 | Thống kê sinh học | 2 | CNSH, SDH |  | mới |
| BIO2131 | Miễn dịch học (Sinh dược học) | 2 | SDH |  | mới |
| BIO2132 | Proteomics và Sinh học cấu trúc | 2 | SDH |  | mới |
| BIO2133 | An toàn sinh học và đạo đức nghiên cứu | 2 | SDH |  | mới |
| BIO2134 | Phương pháp luận trong nghiên cứu khoa học sự sống (Sinh dược học) | 2 | SDH |  | mới |
| BIO2135 | Sinh học phát triển (Sinh dược học) | 2 | SDH |  | mới |
| BIO2136 | Lý sinh học (Sinh dược học) | 2 | SDH |  | mới |
| BIO2137 | Sinh lý học thực vật (Sinh dược học) | 2 | SDH |  | mới |
| BIO2138 | Sinh học người (Sinh dược học) | 2 | SDH |  | mới |
| BIO2139 | Động vật không xương sống và ứng dụng (Sinh dược học) | 2 | SDH |  | mới |
| BIO2140 | Hóa sinh học các hợp chất có hoạt tính sinh học (Sinh dược học) | 2 | SDH |  | mới |
| BIO2141 | Virut học | 2 | SDH |  | mới |
| BIO2142 | Sinh thái học (Sinh dược học) | 2 | SDH |  | mới |
| BIO2143 | Thực tập thiên nhiên (Sinh dược học) | 2 | SDH |  | mới |
| BIO2400 | Hóa sinh học (Sinh dược học) | 3 | SDH |  | mới |
| BIO3171E | Sinh học biển | 3 | SH |  | mới |
| BIO3177 | Năng lượng sinh học | 2 | CNSH |  | mới |
| BIO3178 | Sinh học tế bào (Sinh học) | 3 | SH |  | mới |
| BIO3179 | Bào chế và sinh dược học đại cương | 3 | SDH |  | mới |
| BIO3180 | Dược lý học đại cương | 3 | SDH |  | mới |
| BIO3184 | Tin sinh dược và Thiết kế thuốc | 3 | SDH |  | mới |
| BIO3185 | Cây thuốc và nấm dược liệu | 3 | SDH |  | mới |
| BIO3186 | Động vật dược liệu | 3 | CNSH, SDH |  | mới |
| BIO3187 | Vi sinh vật học dược phẩm | 3 | SDH |  | mới |
| BIO3188 | Phát triển sản phẩm sinh dược từ nuôi cấy tế bào | 3 | SDH |  | mới |
| BIO3189 | Thực hành Sinh dược học 1 | 2 | SDH |  | mới |
| BIO3194 | Thực tập thực tế sinh dược học | 3 | SDH |  | mới |
| BIO3195 | Kỹ thuật chiết xuất dược liệu | 3 | SDH |  | mới |
| BIO3196 | Phân tích và kiểm nghiệm dược phẩm | 3 | SDH |  | mới |
| BIO3197 | Sinh lý bệnh đại cương | 3 | SDH |  | mới |
| BIO3198 | Hệ gen bệnh học và đáp ứng thuốc | 3 | SDH |  | mới |
| BIO3199 | Thiết kế nghiên cứu và mô hình thực nghiệm trong đánh giá thuốc | 3 | SDH |  | mới |
| BIO3252 | Sinh học người | 3 | SH, CNSH |  | mới |
| BIO3266 | Công nghệ sinh học thực vật trong sản xuất dược liệu | 3 | SDH |  | mới |
| BIO3269 | Vi sinh vật học sản xuất các sản phẩm tự nhiên có hoạt tính dược lý | 3 | SDH |  | mới |
| BIO3271 | Hệ gen học ứng dụng trong kiểm định dược liệu | 3 | SDH |  | mới |
| BIO3355 | Sinh học ứng dụng và bảo tồn Động vật có xương sống (Sinh dược học) | 2 | SDH |  | mới |
| BIO3375 | Bảo tồn và Phát triển tài nguyên dược liệu Việt Nam | 3 | SDH |  | mới |
| BIO3385 | Độc tố tự nhiên và ứng dụng (Sinh dược học) | 3 | SDH |  | mới |
| BIO3386 | Dược học cổ truyền | 3 | SDH |  | mới |
| BIO3387 | Công nghệ sinh học dược | 2 | SDH |  | mới |
| BIO3388 | Dược phẩm và hệ vi sinh vật ở người | 2 | SDH |  | mới |
| BIO3389 | Khóa luận tốt nghiệp (Sinh dược học) | 7 | SDH |  | mới |
| BIO3390 | Thực hành Sinh dược học 2 | 2 | SDH |  | mới |
| BIO3391 | Công nghệ Protein-enzym trong phát triển thuốc | 3 | SDH |  | mới |
| BIO3702 | Quá trình và thiết bị công nghệ | 3 | CNSH |  | mới |
| BIO4071 | Khóa luận tốt nghiệp (Sinh học) | 7 | SH |  | mới |
| BIO4073 | Khóa luận tốt nghiệp (Công nghệ sinh học) | 7 | CNSH |  | mới |
| CHE1020 | Thực tập Hóa học hữu cơ | 2 | SH, CNSH |  | mới |
| CHE1021 | Thực tập hóa học phân tích (Sinh học, Công nghệ sinh học) | 2 | SH, CNSH |  | mới |
| CHE1057 | Hóa học phân tích | 3 | SH, CNSH, SDH |  | nhiều đơn vị |
| CHE1058 | Thực tập hóa học phân tích | 2 | SDH | hoa-hoc | có sẵn |
| CHE1069 | Thực tập hóa học đại cương | 2 | SH, CNSH, SDH |  | mới |
| CHE1080 | Hóa học đại cương | 3 | SH, CNSH, SDH | vat-ly | nhiều đơn vị |
| CHE1081 | Hóa học hữu cơ | 3 | SH, CNSH, SDH |  | nhiều đơn vị |
| CHE1083 | Hóa lý 1 (Hóa học) | 3 | SDH | hoa-hoc | có sẵn |
| CHE1173 | Hóa lý | 3 | SH, CNSH |  | mới |
| CHE1191 | Thực tập hóa học hữu cơ 1 | 2 | SDH | hoa-hoc | có sẵn |
| CHE3020 | Hóa dược | 2 | SDH |  | mới |
| MAT1101 | Xác suất thống kê | 3 | SH, CNSH, SDH | toan-co-tin | có sẵn |
| PHY1104 | Thực hành Vật lý đại cương | 2 | SH, CNSH, SDH | hoa-hoc | có sẵn |
| PHY1159 | Vật lý đại cương 1 | 3 | SH, CNSH, SDH | hoa-hoc | có sẵn |

## III. Nhóm dùng chung tài liệu

Mỗi dòng là một `sync_group` mà migration này thêm thành viên. Cột Mã trong tab khoa: mọi mã cùng tên trần trong tab khoa (gồm mã có sẵn, mã khoa khác, mã khối chung). Cột cuối: thành viên có sẵn khác của nhóm, giữ nguyên tên và khoa.

| Nhóm | Tên môn | Loại | Mã trong tab khoa | Mã khác cùng nhóm |
|------|---------|------|-------------------|-------------------|
| g-hoa-thuc-tap-hoa-hoc-phan-tich | Thực tập hóa học phân tích | liên khoa | CHE1021, CHE1058 | CHE2117 |
| g-sinh-di-truyen-hoc | Di truyền học | mới | BIO1249, BIO2047 |  |
| g-sinh-doc-to-tu-nhien-va-ung-dung | Độc tố tự nhiên và ứng dụng | mới | BIO1108E, BIO3385 |  |
| g-sinh-dong-vat-khong-xuong-song-va-ung-dung | Động vật không xương sống và ứng dụng | mới | BIO1158, BIO2139 |  |
| g-sinh-hoa-sinh-hoc | Hóa sinh học | mới | BIO1163, BIO1164, BIO2400 |  |
| g-sinh-hoa-sinh-hoc-cac-hop-chat-co-hoat-tinh-sinh-hoc | Hóa sinh học các hợp chất có hoạt tính sinh học | mới | BIO1161, BIO2140 |  |
| g-sinh-khoa-luan-tot-nghiep | Khóa luận tốt nghiệp | mới | BIO3389, BIO4071, BIO4073 |  |
| g-sinh-ky-thuat-di-truyen | Kỹ thuật di truyền | mới | BIO1172, BIO1173 |  |
| g-sinh-ly-sinh-hoc | Lý sinh học | mới | BIO1175, BIO1176, BIO2136 |  |
| g-sinh-mien-dich-hoc | Miễn dịch học | mới | BIO1178, BIO1179, BIO2131 |  |
| g-sinh-moi-truong-va-phat-trien-ben-vung | Môi trường và phát triển bền vững | mới | BIO1181, BIO1182 |  |
| g-sinh-phuong-phap-luan-trong-nghien-cuu-khoa-hoc-su-song | Phương pháp luận trong nghiên cứu khoa học sự sống | mới | BIO1187, BIO2134 |  |
| g-sinh-sinh-hoc-khoi-u | Sinh học khối u | mới | BIO1114E, BIO1197 |  |
| g-sinh-sinh-hoc-nguoi | Sinh học người | mới | BIO2138, BIO3252 |  |
| g-sinh-sinh-hoc-phan-tu | Sinh học phân tử | mới | BIO1201, BIO1202, BIO2048 |  |
| g-sinh-sinh-hoc-phat-trien | Sinh học phát triển | mới | BIO1116E, BIO1203, BIO2135 |  |
| g-sinh-sinh-hoc-te-bao | Sinh học tế bào | mới | BIO1206, BIO2046, BIO3178 |  |
| g-sinh-sinh-hoc-ung-dung-va-bao-ton-dong-vat-co-xuong-song | Sinh học ứng dụng và bảo tồn Động vật có xương sống | mới | BIO1210, BIO3355 |  |
| g-sinh-sinh-ly-hoc-nguoi-va-dong-vat | Sinh lý học người và động vật | mới | BIO1213, BIO2128 |  |
| g-sinh-sinh-ly-hoc-thuc-vat | Sinh lý học thực vật | mới | BIO1215, BIO2137 |  |
| g-sinh-sinh-thai-hoc | Sinh thái học | mới | BIO1220, BIO2142 |  |
| g-sinh-thong-ke-sinh-hoc | Thống kê sinh học | mới | BIO1253, BIO2130 |  |
| g-sinh-thuc-tap-thien-nhien | Thực tập thiên nhiên | mới | BIO1165, BIO2143 |  |
| g-sinh-thuc-vat-hoc | Thực vật học | mới | BIO1228, BIO2129 |  |
| g-sinh-tieng-anh-chuyen-nganh-sinh-hoc | Tiếng Anh chuyên ngành Sinh học | mới | BIO1120E, BIO1254 |  |
| g-sinh-tin-sinh-hoc | Tin sinh học | mới | BIO1233, BIO1255E |  |
| g-sinh-vi-sinh-vat-hoc | Vi sinh vật học | mới | BIO1241, BIO2049 |  |
| g-sinh-vi-sinh-vat-hoc-ung-dung | Vi sinh vật học ứng dụng | mới | BIO1123E, BIO1238 |  |
| g-thcs | Tin học cơ sở | liên khoa | HUS1011, INM1000, INM1001 |  |

## Ghi chú

- **Luật:** một mã = một môn, id = mã viết thường. Khối I/II chỉ gắn ngành `chung`. Tên môn có sẵn, mã nhiều đơn vị, mã khối chung không đổi và không mang hậu tố. Trong tab khoa (môn của khoa ∪ môn gắn ngành của khoa ∪ mọi môn khoa `chung`), các mã cùng tên trần là một nhóm; mã mới của khoa dùng ở nhiều ngành nhất giữ tên trần, các mã còn lại mang hậu tố ngành (hòa, hoặc đã có môn cố định mang tên trần, thì mọi mã mới đều mang hậu tố). Chỉ nối liên khoa qua nhóm nền (decisions.BASE_GROUPS).
- **Tên mang hậu tố** (54):
  - BIO1108E: Độc tố tự nhiên và ứng dụng (Công nghệ sinh học)
  - BIO1114E: Sinh học khối u (Sinh học)
  - BIO1116E: Sinh học phát triển (Sinh học)
  - BIO1120E: Tiếng Anh chuyên ngành Sinh học (Công nghệ sinh học)
  - BIO1123E: Vi sinh vật học ứng dụng (Sinh học)
  - BIO1158: Động vật không xương sống và ứng dụng (Công nghệ sinh học)
  - BIO1163: Hóa sinh học (Công nghệ sinh học)
  - BIO1164: Hóa sinh học (Sinh học)
  - BIO1172: Kỹ thuật di truyền (Sinh học)
  - BIO1173: Kỹ thuật di truyền (Công nghệ sinh học)
  - BIO1175: Lý sinh học (Công nghệ sinh học)
  - BIO1176: Lý sinh học (Sinh học)
  - BIO1178: Miễn dịch học (Công nghệ sinh học)
  - BIO1179: Miễn dịch học (Sinh học)
  - BIO1181: Môi trường và phát triển bền vững (Sinh học)
  - BIO1182: Môi trường và phát triển bền vững (Công nghệ sinh học)
  - BIO1197: Sinh học khối u (Công nghệ sinh học)
  - BIO1201: Sinh học phân tử (Công nghệ sinh học)
  - BIO1202: Sinh học phân tử (Sinh học)
  - BIO1203: Sinh học phát triển (Công nghệ sinh học)
  - BIO1206: Sinh học tế bào (Công nghệ sinh học)
  - BIO1210: Sinh học ứng dụng và bảo tồn Động vật có xương sống (Công nghệ sinh học)
  - BIO1215: Sinh lý học thực vật (Sinh học)
  - BIO1220: Sinh thái học (Công nghệ sinh học)
  - BIO1228: Thực vật học (Sinh học)
  - BIO1233: Tin sinh học (Công nghệ sinh học)
  - BIO1238: Vi sinh vật học ứng dụng (Công nghệ sinh học)
  - BIO1249: Di truyền học (Sinh học)
  - BIO1253: Thống kê sinh học (Sinh học)
  - BIO1254: Tiếng Anh chuyên ngành Sinh học (Sinh học)
  - BIO1255E: Tin sinh học (Sinh học)
  - BIO2046: Sinh học tế bào (Sinh dược học)
  - BIO2048: Sinh học phân tử (Sinh dược học)
  - BIO2049: Vi sinh vật học (Sinh dược học)
  - BIO2128: Sinh lý học người và động vật (Sinh dược học)
  - BIO2129: Thực vật học (Sinh dược học)
  - BIO2131: Miễn dịch học (Sinh dược học)
  - BIO2134: Phương pháp luận trong nghiên cứu khoa học sự sống (Sinh dược học)
  - BIO2135: Sinh học phát triển (Sinh dược học)
  - BIO2136: Lý sinh học (Sinh dược học)
  - BIO2137: Sinh lý học thực vật (Sinh dược học)
  - BIO2138: Sinh học người (Sinh dược học)
  - BIO2139: Động vật không xương sống và ứng dụng (Sinh dược học)
  - BIO2140: Hóa sinh học các hợp chất có hoạt tính sinh học (Sinh dược học)
  - BIO2142: Sinh thái học (Sinh dược học)
  - BIO2143: Thực tập thiên nhiên (Sinh dược học)
  - BIO2400: Hóa sinh học (Sinh dược học)
  - BIO3178: Sinh học tế bào (Sinh học)
  - BIO3355: Sinh học ứng dụng và bảo tồn Động vật có xương sống (Sinh dược học)
  - BIO3385: Độc tố tự nhiên và ứng dụng (Sinh dược học)
  - BIO3389: Khóa luận tốt nghiệp (Sinh dược học)
  - BIO4071: Khóa luận tốt nghiệp (Sinh học)
  - BIO4073: Khóa luận tốt nghiệp (Công nghệ sinh học)
  - CHE1021: Thực tập hóa học phân tích (Sinh học, Công nghệ sinh học)
- **Mã mới nối liên khoa** (2):
  - CHE1021 -> `g-hoa-thuc-tap-hoa-hoc-phan-tich`
  - INM1001 -> `g-thcs`
- **Ứng viên chưa nối (trùng tên trần với môn ngoài tab, cố ý không nối)** (9):
  - Dược học cổ truyền: BIO3386 ↔ CHE3186 (hoa-hoc)
  - Hóa học hữu cơ: CHE1081 ↔ CHE1129 (hoa-hoc)
  - Hóa lý: CHE1173 ↔ CHE2018 (hoa-hoc), CHE3302 (hoa-hoc)
  - Khóa luận tốt nghiệp: BIO3389, BIO4071, BIO4073 ↔ CHE4051 (hoa-hoc), CHE4052 (hoa-hoc), CHE4054 (hoa-hoc), CHE4054E (hoa-hoc), EVS1900 (moi-truong), EVS1902 (moi-truong), EVS1903 (moi-truong), GEO4075 (dia-li), GEO4080 (dia-li), GLO4056 (dia-chat), HMO1901 (kttv-hd), HMO1903 (kttv-hd), HMO1905 (kttv-hd), MAT4070 (toan-co-tin), MAT4074 (toan-co-tin), MAT4080 (toan-co-tin), MAT4082 (toan-co-tin), MAT4083 (toan-co-tin), PHY4050 (vat-ly), PHY4082 (vat-ly), PHY4090 (vat-ly), PHY4091 (vat-ly)
  - Sinh thái học: BIO1220, BIO2142 ↔ GLO3070 (dia-chat)
  - Thực tập thiên nhiên: BIO1165, BIO2143 ↔ GEO2303 (dia-li)
  - Tiếng Anh chuyên ngành: BIO1060 ↔ EVS1129E (moi-truong), EVS1212E (moi-truong), EVS1242E (moi-truong), EVS3468E (moi-truong), GEO2092 (dia-li), PHY1319 (vat-ly), PHY3503 (vat-ly)
  - Vi sinh vật học: BIO1241, BIO2049 ↔ CHE2071 (hoa-hoc)
  - Vi sinh vật học thực phẩm: BIO1237 ↔ BIO3191 (moi-truong)
- **Chính tả** (3):
  - `\bHoá\b` -> `Hóa`: 15 tên
  - `\bhoá\b` -> `hóa`: 7 tên
  - `(?<![qQ])uỷ\b` -> `ủy`: 1 tên
