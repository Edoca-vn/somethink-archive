# Tổng hợp các môn học cần insert vào database
# Khoa Địa lí (`dia-li`), đơn vị `dia-li`, migration 086 — nạp cả khoa: mã có sẵn được thêm ngành
# 4 ngành: Địa lý tự nhiên, Khoa học thông tin địa không gian, Quản lý đất đai, Quản lý phát triển đô thị và bất động sản

> **Chú thích cột Ngành:** `DLTN` = Địa lý tự nhiên · `KHTTDKG` = Khoa học thông tin địa không gian · `QLDD` = Quản lý đất đai · `QLPTDT` = Quản lý phát triển đô thị và bất động sản · `chung` = khối kiến thức chung/theo lĩnh vực
>
> **Khoa phụ trách** chỉ ghi khi khác `dia-li`. **Trạng thái:** `mới` = chèn mới vào khoa này; `có sẵn` = đã có trong DB, giữ nguyên tên, khoa, id, số TC (chỉ thêm ngành và nhóm); `nhiều đơn vị` = mã mới dùng ở nhiều đơn vị, khoa phụ trách là đơn vị số migration nhỏ nhất, mọi đơn vị chèn cùng một dòng; `khối chung` = mã mới ở khối I/II, khoa `chung`.
>
> File này được sinh tự động bởi `curriculum/catalog/gen_catalog.py merge dia-li` từ các file `curriculum/hus_web/dia-li/<ngành>/03_khung_chuong_trinh.md`, `baseline.json`, `decisions.py` và `dia-li/config.py`; đừng sửa tay.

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
| CHE1080 | Hóa học đại cương | 3 | DLTN, KHTTDKG, QLDD, QLPTDT | vat-ly | nhiều đơn vị |
| EVS1110 | Cơ sở môi trường đất, nước, không khí | 3 | DLTN | moi-truong | nhiều đơn vị |
| GEO1100 | Lập trình cơ sở | 3 | DLTN, KHTTDKG, QLDD, QLPTDT |  | mới |
| GEO1101 | Cơ sở Địa lý tự nhiên | 3 | DLTN |  | mới |
| GEO1102 | Cơ sở Địa lý nhân văn | 3 | DLTN |  | mới |
| GEO1103 | Phương pháp nghiên cứu khoa học | 3 | DLTN, KHTTDKG, QLDD |  | mới |
| GEO1104 | Trắc địa đại cương | 3 | DLTN, KHTTDKG, QLDD |  | mới |
| GEO1105 | Bản đồ đại cương | 3 | DLTN, KHTTDKG, QLDD |  | mới |
| GEO1106 | Cơ sở viễn thám | 3 | DLTN, KHTTDKG, QLDD |  | mới |
| GEO1107 | Hệ thống thông tin địa lý | 2 | DLTN, KHTTDKG, QLDD |  | mới |
| GEO1108 | Thực hành viễn thám và GIS ứng dụng | 4 | DLTN, KHTTDKG, QLDD |  | mới |
| GEO1109 | Khoa học môi trường và Biến đổi khí hậu | 2 | DLTN, KHTTDKG, QLDD, QLPTDT |  | mới |
| GEO1110 | Toán trong địa lý | 2 | DLTN, KHTTDKG, QLDD |  | mới |
| GEO1111 | Cơ sở Kinh tế sinh thái (Địa lý tự nhiên) | 2 | DLTN |  | mới |
| GEO1112 | Quản lý tài nguyên và môi trường | 2 | DLTN, KHTTDKG, QLDD, QLPTDT |  | mới |
| GEO1113 | Địa chất đại cương | 3 | DLTN, KHTTDKG |  | mới |
| GEO1114 | Địa mạo học | 3 | DLTN, KHTTDKG |  | mới |
| GEO1115 | Khí hậu - Thủy văn học (Địa lý tự nhiên) | 4 | DLTN |  | mới |
| GEO1116 | Cơ sở thổ nhưỡng và địa lý thổ nhưỡng | 3 | DLTN, KHTTDKG |  | mới |
| GEO1117 | Địa lý và môi trường biển | 3 | DLTN, KHTTDKG |  | mới |
| GEO1118 | Địa sinh vật và Sinh thái cảnh quan | 4 | DLTN |  | mới |
| GEO1119 | Tai biến thiên nhiên | 3 | DLTN |  | mới |
| GEO1120 | Dân số học và địa lý dân cư | 3 | DLTN |  | mới |
| GEO1121 | Cơ sở quy hoạch và tổ chức lãnh thổ | 2 | DLTN, QLDD |  | mới |
| GEO1122 | Địa lý Thế giới và khu vực (Địa lý tự nhiên) | 3 | DLTN |  | mới |
| GEO1123 | Địa lý tự nhiên Việt Nam | 3 | DLTN |  | mới |
| GEO1124 | Địa lý kinh tế - xã hội Việt Nam | 2 | DLTN |  | mới |
| GEO1125 | Lập trình GIS (Địa lý tự nhiên) | 3 | DLTN |  | mới |
| GEO1126 | Thực tập trắc địa đại cương (Địa lý tự nhiên) | 2 | DLTN |  | mới |
| GEO1127 | Thực tập cơ sở địa lý | 2 | DLTN, KHTTDKG, QLDD |  | mới |
| GEO1128 | Thực tập chuyên ngành và thực hành khởi nghiệp (Địa lý tự nhiên) | 3 | DLTN |  | mới |
| GEO1129 | Khoa học cảnh quan và ứng dụng | 3 | DLTN |  | mới |
| GEO1130 | Kinh tế Môi trường và Kinh tế sinh thái | 3 | DLTN |  | mới |
| GEO1131 | Phương pháp và công nghệ trong nghiên cứu sinh thái cảnh quan và môi trường | 4 | DLTN |  | mới |
| GEO1132 | Phân loại thực vật và các hệ sinh thái rừng Việt Nam | 3 | DLTN, KHTTDKG |  | mới |
| GEO1133 | Địa mạo động lực | 3 | DLTN |  | mới |
| GEO1134 | Địa mạo ứng dụng | 3 | DLTN |  | mới |
| GEO1135 | Địa chất và biến đổi môi trường trong Đệ tứ | 3 | DLTN |  | mới |
| GEO1136 | Phương pháp nghiên cứu và lập bản đồ địa mạo | 2 | DLTN |  | mới |
| GEO1137 | Ứng dụng viễn thám và GIS trong nghiên cứu địa mạo và tai biến thiên nhiên | 2 | DLTN |  | mới |
| GEO1138 | Địa mạo bờ biển | 2 | DLTN |  | mới |
| GEO1139 | Địa mạo và địa chất biển | 3 | DLTN |  | mới |
| GEO1140 | Sinh thái học biển | 2 | DLTN |  | mới |
| GEO1141 | Phương pháp và công nghệ nghiên cứu địa lý và môi trường biển | 3 | DLTN |  | mới |
| GEO1142 | Quản lý biển | 3 | DLTN |  | mới |
| GEO1143 | Bản đồ địa hình và Bản đồ số | 2 | DLTN |  | mới |
| GEO1144 | Phân tích không gian | 3 | DLTN |  | mới |
| GEO1145 | Xử lý ảnh số (Địa lý tự nhiên) | 3 | DLTN |  | mới |
| GEO1146 | Trực quan hóa địa lý (Địa lý tự nhiên) | 3 | DLTN |  | mới |
| GEO1147 | Dữ liệu không gian lớn và mô hình khai phá dữ liệu (Địa lý tự nhiên) | 2 | DLTN |  | mới |
| GEO1148 | Phương pháp nghiên cứu Địa lý nhân văn | 4 | DLTN |  | mới |
| GEO1149 | Địa lý kinh tế | 3 | DLTN |  | mới |
| GEO1150 | Địa lý xã hội | 3 | DLTN, KHTTDKG |  | mới |
| GEO1151 | Địa lý du lịch và du lịch bền vững | 3 | DLTN |  | mới |
| GEO1152 | Tài nguyên và môi trường du lịch | 3 | DLTN |  | mới |
| GEO1153 | Địa lý văn hóa và các dân tộc Việt Nam | 3 | DLTN |  | mới |
| GEO1154 | Quy hoạch phát triển đô thị và nông thôn | 3 | DLTN |  | mới |
| GEO1155 | Quy hoạch bảo vệ môi trường | 3 | DLTN |  | mới |
| GEO1156 | Ứng dụng viễn thám và GIS trong quy hoạch và tổ chức lãnh thổ | 3 | DLTN |  | mới |
| GEO1159 | Đánh giá tác động môi trường | 3 | DLTN, KHTTDKG, QLDD |  | mới |
| GEO1160 | Thiết kế và thực hiện dự án | 3 | DLTN |  | mới |
| GEO1161 | Địa lý vùng | 2 | DLTN |  | mới |
| GEO1162 | Địa mạo học trong quản lý đất đai | 2 | DLTN, QLDD |  | mới |
| GEO1163 | Bảo vệ tài nguyên và môi trường đất | 3 | DLTN, QLDD |  | mới |
| GEO1179 | Địa lý học | 3 | KHTTDKG, QLDD, QLPTDT |  | mới |
| GEO1180 | Địa lý Việt Nam | 3 | KHTTDKG, QLDD |  | mới |
| GEO1181 | Lập trình GIS (Thông tin địa không gian) | 3 | KHTTDKG |  | mới |
| GEO1182 | Viễn thám Radar, Hồng ngoại nhiệt | 3 | KHTTDKG |  | mới |
| GEO1183 | Đo ảnh | 3 | KHTTDKG |  | mới |
| GEO1184 | Hệ thống vệ tinh dẫn đường toàn cầu | 3 | KHTTDKG |  | mới |
| GEO1185 | Xử lý ảnh số (Thông tin địa không gian) | 3 | KHTTDKG |  | mới |
| GEO1186 | Thực tập trắc địa đại cương | 2 | KHTTDKG, QLDD |  | mới |
| GEO1187 | Thực tập sản xuất và thực hành khởi nghiệp | 5 | KHTTDKG |  | mới |
| GEO1188 | Địa lý Thế giới và khu vực (Thông tin địa không gian) | 3 | KHTTDKG |  | mới |
| GEO1189 | Địa lý công nghiệp và đô thị | 3 | KHTTDKG |  | mới |
| GEO1190 | Thống kê không gian | 3 | KHTTDKG |  | mới |
| GEO1191 | Thông tin địa không gian trong quản lý tài nguyên | 3 | KHTTDKG |  | mới |
| GEO1192 | Trực quan hóa địa lý (Thông tin địa không gian) | 3 | KHTTDKG |  | mới |
| GEO1193 | Đánh giá hiện trạng và biến động sử dụng đất đai (Thông tin địa không gian) | 3 | KHTTDKG |  | mới |
| GEO1194 | GIS ứng dụng (Thông tin địa không gian) | 3 | KHTTDKG |  | mới |
| GEO1195 | Ứng dụng viễn thám và Hệ thông tin địa lý trong quy hoạch và tổ chức lãnh thổ | 2 | KHTTDKG |  | mới |
| GEO1196 | Cơ sở Kinh tế sinh thái | 2 | QLDD, QLPTDT |  | mới |
| GEO1197 | Cơ sở và lịch sử Quản lý đất đai | 4 | QLDD |  | mới |
| GEO1198 | Pháp luật đất đai | 2 | QLDD |  | mới |
| GEO1199 | Quản lý tài chính đất đai | 2 | QLDD |  | mới |
| GEO1200 | Đánh giá đất và Quy hoạch sử dụng đất đai | 4 | QLDD |  | mới |
| GEO1201 | Thổ nhưỡng và Bản đồ thổ nhưỡng | 2 | QLDD |  | mới |
| GEO1202 | Đánh giá hiện trạng và biến động sử dụng đất đai (Quản lý đất đai) | 2 | QLDD |  | mới |
| GEO1203 | Đăng ký đất đai và hồ sơ địa chính | 3 | QLDD |  | mới |
| GEO1204 | Hệ thống thông tin đất đai | 3 | QLDD |  | mới |
| GEO1205 | Xử lý số liệu đo đạc | 3 | QLDD |  | mới |
| GEO1206 | Đo đạc địa chính và ứng dụng tin học trong thành lập bản đồ | 4 | QLDD |  | mới |
| GEO1207 | Thực tập đo đạc địa chính | 2 | QLDD |  | mới |
| GEO1208 | Trắc địa ảnh và Công nghệ ảnh số | 3 | QLDD |  | mới |
| GEO1209 | Giải đoán, điều vẽ ảnh | 2 | QLDD |  | mới |
| GEO1210 | Niên luận (Quản lý đất đai) | 2 | QLDD |  | mới |
| GEO1211 | GIS ứng dụng (Quản lý đất đai) | 3 | QLDD |  | mới |
| GEO1212 | Bản đồ chuyên đề trong Quản lý đất đai | 2 | QLDD |  | mới |
| GEO1213 | Hệ thống thông tin bất động sản | 3 | QLDD, QLPTDT |  | mới |
| GEO1214 | Trắc địa vệ tinh | 2 | QLDD |  | mới |
| GEO1215 | Trắc địa biển (Quản lý đất đai) | 2 | QLDD |  | mới |
| GEO1216 | Trắc địa cao cấp | 2 | QLDD |  | mới |
| GEO1217 | Thanh tra đất đai | 2 | QLDD |  | mới |
| GEO1218 | Quy hoạch đô thị | 3 | QLDD, QLPTDT |  | mới |
| GEO1219 | Định giá đất | 3 | QLDD |  | mới |
| GEO1220 | Xây dựng và quản lý cơ sở dữ liệu địa chính | 2 | QLDD |  | mới |
| GEO1221 | Quản lý thị trường bất động sản | 2 | QLDD |  | mới |
| GEO1222 | Thống kê, kiểm kê đất đai | 2 | QLDD |  | mới |
| GEO1223 | Quản lý nhà nước về Thu hồi đất | 2 | QLDD |  | mới |
| GEO1224 | Cơ sở kinh tế đất | 2 | QLDD |  | mới |
| GEO1225 | Đầu tư và Kinh doanh bất động sản | 2 | QLDD |  | mới |
| GEO1227 | Quản lý và sử dụng đất nông nghiệp | 2 | QLDD |  | mới |
| GEO1228 | Khoa học quản lý | 3 | QLPTDT |  | mới |
| GEO1229 | Kinh tế học phát triển | 3 | QLPTDT |  | mới |
| GEO1230 | Cơ sở quản lý đất đai và bất động sản | 3 | QLPTDT |  | mới |
| GEO1231 | Cơ sở bản đồ và hệ thông tin địa lý | 3 | QLPTDT |  | mới |
| GEO1232 | Hành chính công | 2 | QLPTDT |  | mới |
| GEO1233 | Địa lý đô thị | 3 | QLPTDT |  | mới |
| GEO1234 | Quản lý phát triển đô thị | 3 | QLPTDT |  | mới |
| GEO1235 | Chính sách pháp luật về bất động sản | 3 | QLPTDT |  | mới |
| GEO1236 | Kinh tế đô thị và bất động sản | 3 | QLPTDT |  | mới |
| GEO1237 | Cơ sở quy hoạch | 3 | QLPTDT |  | mới |
| GEO1238 | Thị trường bất động sản | 3 | QLPTDT |  | mới |
| GEO1239 | Hệ thống thông tin đô thị | 3 | QLPTDT |  | mới |
| GEO1240 | Thực tập cơ sở đô thị và bất động sản | 3 | QLPTDT |  | mới |
| GEO1241 | Thực tập quản lý đô thị và bất động sản | 3 | QLPTDT |  | mới |
| GEO1242 | Niên luận (Đô thị và bất động sản) | 2 | QLPTDT |  | mới |
| GEO1243 | Quản lý tài chính công đô thị | 3 | QLPTDT |  | mới |
| GEO1244 | Sinh thái cảnh quan đô thị | 3 | QLPTDT |  | mới |
| GEO1245 | Xã hội học đô thị | 3 | QLPTDT |  | mới |
| GEO1246 | Quản lý và phát triển dự án đầu tư | 3 | QLPTDT |  | mới |
| GEO1247 | Viễn thám và GIS ứng dụng | 3 | QLPTDT |  | mới |
| GEO1248 | Đăng ký bất động sản | 3 | QLPTDT |  | mới |
| GEO1249 | Đánh giá tác động môi trường đô thị | 3 | QLPTDT |  | mới |
| GEO1250 | Quản lý nhà nước về đất đai và bất động sản | 3 | QLPTDT |  | mới |
| GEO1251 | Quản lý xây dựng đô thị | 3 | QLPTDT |  | mới |
| GEO1252 | Kinh tế môi trường đô thị | 3 | QLPTDT |  | mới |
| GEO1253 | Thanh tra đất đai và xây dựng | 3 | QLPTDT |  | mới |
| GEO1254 | Quản lý phát triển văn hóa – xã hội | 3 | QLPTDT |  | mới |
| GEO1255 | Quản lý môi trường đô thị | 3 | QLPTDT |  | mới |
| GEO1256 | Dân cư đô thị và phát triển bền vững | 3 | QLPTDT |  | mới |
| GEO1257 | Quy hoạch đô thị sinh thái | 3 | QLPTDT |  | mới |
| GEO1258 | Quy hoạch và thiết kế cảnh quan đô thị | 3 | QLPTDT |  | mới |
| GEO1259 | Quy hoạch bảo vệ môi trường đô thị | 3 | QLPTDT |  | mới |
| GEO1260 | Quy hoạch sử dụng đất cho phát triển đô thị | 3 | QLPTDT |  | mới |
| GEO1261 | Tai biến và rủi ro môi trường đô thị | 3 | QLPTDT |  | mới |
| GEO1262 | Phong thủy trong quy hoạch đô thị và bất động sản | 3 | QLPTDT |  | mới |
| GEO1263 | Địa mạo trong quy hoạch đô thị | 3 | QLPTDT |  | mới |
| GEO1264 | Quản trị kinh doanh | 3 | QLPTDT |  | mới |
| GEO1265 | Định giá bất động sản | 3 | QLPTDT |  | mới |
| GEO1266 | Đầu tư và tài chính bất động sản | 3 | QLPTDT |  | mới |
| GEO1267 | Môi giới bất động sản | 3 | QLPTDT |  | mới |
| GEO1268 | Marketing bất động sản | 3 | QLPTDT |  | mới |
| GEO1269 | Chính quyền đô thị điện tử | 3 | QLPTDT |  | mới |
| GEO1270 | Dữ liệu lớn trong quản lý đô thị và bất động sản | 3 | QLPTDT |  | mới |
| GEO1271 | Thống kê và phân tích dữ liệu không gian | 3 | QLPTDT |  | mới |
| GEO1272 | Đô thị thông minh (Đô thị và bất động sản) | 3 | QLPTDT |  | mới |
| GEO1273 | GIS trong quản lý đô thị và bất động sản | 3 | QLPTDT |  | mới |
| GEO1274 | Đô thị hóa và quản lý sử dụng đất Đô thị | 2 | QLPTDT |  | mới |
| GEO1275 | Phát triển bất động sản | 2 | QLPTDT |  | mới |
| GEO1276 | Thực hành quản lý dự án | 3 | QLPTDT |  | mới |
| GEO2092 | Tiếng Anh chuyên ngành | 3 | KHTTDKG |  | mới |
| GEO2303 | Thực tập thiên nhiên | 2 | DLTN |  | mới |
| GEO3103 | Địa lý ứng dụng | 3 | KHTTDKG |  | mới |
| GEO3121 | Nhập môn Cơ sở dữ liệu không gian | 3 | KHTTDKG |  | mới |
| GEO3126 | Cơ sở quy hoạch và tổ chức lãnh thổ (Thông tin địa không gian) | 3 | KHTTDKG |  | mới |
| GEO3128 | Viễn thám ứng dụng | 3 | KHTTDKG |  | mới |
| GEO3129 | Trắc địa biển (Thông tin địa không gian) | 3 | KHTTDKG |  | mới |
| GEO3134 | Thông tin Địa không gian trong nghiên cứu sức khỏe | 3 | KHTTDKG |  | mới |
| GEO3135 | Địa không gian trong nghiên cứu tai biến thiên nhiên | 3 | KHTTDKG |  | mới |
| GEO3136 | Địa không gian trong khoa học xã hội | 3 | KHTTDKG |  | mới |
| GEO3137 | Địa không gian trong quản lý đô thị và nông thôn | 3 | KHTTDKG |  | mới |
| GEO3138 | Lập trình Hệ thông tin địa lý | 3 | QLDD |  | mới |
| GEO3139 | Dữ liệu không gian lớn và mô hình khai phá dữ liệu (Thông tin địa không gian) | 3 | KHTTDKG |  | mới |
| GEO3142 | Thiết kế và thực hiện dự án Hệ thông tin địa lý | 2 | KHTTDKG |  | mới |
| GEO3143 | Thực tập thành lập bản đồ từ tư liệu UAV, GPS, GNSS, Lidar | 3 | KHTTDKG |  | mới |
| GEO3144 | Thực tập xây dựng thư viện phổ từ máy đo phổ cầm tay | 3 | KHTTDKG |  | mới |
| GEO3155 | Lập và quản lý các dự án đầu tư | 3 | QLDD |  | mới |
| GEO3156 | Thực tập chuyên ngành và thực hành khởi nghiệp | 3 | QLDD, QLPTDT |  | mới |
| GEO3157 | Thực tập trắc địa nâng cao | 3 | KHTTDKG |  | mới |
| GEO3222 | Khí hậu - Thủy văn học (Thông tin địa không gian) | 3 | KHTTDKG |  | mới |
| GEO3275 | Thực tập Công nghệ ảnh số và giải đoán, điều vẽ ảnh | 2 | QLDD |  | mới |
| GEO3360 | Đô thị thông minh (Thông tin địa không gian) | 3 | KHTTDKG |  | mới |
| GEO3416 | Niên luận (Thông tin địa không gian) | 2 | KHTTDKG |  | mới |
| GEO4071 | Niên luận (Địa lý tự nhiên) | 2 | DLTN |  | mới |
| GEO4075 | Khóa luận tốt nghiệp | 7 | DLTN, KHTTDKG, QLDD |  | mới |
| GEO4080 | Khóa luận tốt nghiệp (Đô thị và bất động sản) | 7 | QLPTDT |  | mới |
| GLO3111 | Địa chất môi trường | 3 | DLTN |  | nhiều đơn vị |
| MAT1090 | Đại số tuyến tính | 3 | DLTN, KHTTDKG, QLDD, QLPTDT | hoa-hoc | có sẵn |
| MAT1091 | Giải tích 1 | 3 | DLTN, KHTTDKG, QLDD, QLPTDT | hoa-hoc | có sẵn |
| MAT1101 | Xác suất thống kê | 3 | DLTN, KHTTDKG, QLDD, QLPTDT | toan-co-tin | có sẵn |
| MAT1192 | Giải tích 2 | 2 | DLTN, KHTTDKG, QLDD, QLPTDT |  | mới |
| PHY1060 | Vật lý đại cương | 3 | DLTN, KHTTDKG, QLDD, QLPTDT |  | mới |

## III. Nhóm dùng chung tài liệu

Mỗi dòng là một `sync_group` mà migration này thêm thành viên. Cột Mã trong tab khoa: mọi mã cùng tên trần trong tab khoa (gồm mã có sẵn, mã khoa khác, mã khối chung). Cột cuối: thành viên có sẵn khác của nhóm, giữ nguyên tên và khoa.

| Nhóm | Tên môn | Loại | Mã trong tab khoa | Mã khác cùng nhóm |
|------|---------|------|-------------------|-------------------|
| g-dl-co-so-kinh-te-sinh-thai | Cơ sở Kinh tế sinh thái | mới | GEO1111, GEO1196 |  |
| g-dl-co-so-quy-hoach-va-to-chuc-lanh-tho | Cơ sở quy hoạch và tổ chức lãnh thổ | mới | GEO1121, GEO3126 |  |
| g-dl-danh-gia-hien-trang-va-bien-dong-su-dung-dat-dai | Đánh giá hiện trạng và biến động sử dụng đất đai | mới | GEO1193, GEO1202 |  |
| g-dl-dia-ly-the-gioi-va-khu-vuc | Địa lý Thế giới và khu vực | mới | GEO1122, GEO1188 |  |
| g-dl-do-thi-thong-minh | Đô thị thông minh | mới | GEO1272, GEO3360 |  |
| g-dl-du-lieu-khong-gian-lon-va-mo-hinh-khai-pha-du-lieu | Dữ liệu không gian lớn và mô hình khai phá dữ liệu | mới | GEO1147, GEO3139 |  |
| g-dl-gis-ung-dung | GIS ứng dụng | mới | GEO1194, GEO1211 |  |
| g-dl-khi-hau-thuy-van-hoc | Khí hậu - Thủy văn học | mới | GEO1115, GEO3222 |  |
| g-dl-khoa-luan-tot-nghiep | Khóa luận tốt nghiệp | mới | GEO4075, GEO4080 |  |
| g-dl-lap-trinh-gis | Lập trình GIS | mới | GEO1125, GEO1181 |  |
| g-dl-nien-luan | Niên luận | mới | GEO1210, GEO1242, GEO3416, GEO4071 |  |
| g-dl-thuc-tap-chuyen-nganh-va-thuc-hanh-khoi-nghiep | Thực tập chuyên ngành và thực hành khởi nghiệp | mới | GEO1128, GEO3156 |  |
| g-dl-thuc-tap-trac-dia-dai-cuong | Thực tập trắc địa đại cương | mới | GEO1126, GEO1186 |  |
| g-dl-trac-dia-bien | Trắc địa biển | mới | GEO1215, GEO3129 |  |
| g-dl-truc-quan-hoa-dia-ly | Trực quan hóa địa lý | mới | GEO1146, GEO1192 |  |
| g-dl-xu-ly-anh-so | Xử lý ảnh số | mới | GEO1145, GEO1185 |  |
| g-gt2 | Giải tích 2 | liên khoa | MAT1192 | MAT1042, MAT1092, MAT1292, MAT2303, MAT2502 |

## Ghi chú

- **Luật:** một mã = một môn, id = mã viết thường. Khối I/II chỉ gắn ngành `chung`. Tên môn có sẵn, mã nhiều đơn vị, mã khối chung không đổi và không mang hậu tố. Trong tab khoa (môn của khoa ∪ môn gắn ngành của khoa ∪ mọi môn khoa `chung`), các mã cùng tên trần là một nhóm; mã mới của khoa dùng ở nhiều ngành nhất giữ tên trần, các mã còn lại mang hậu tố ngành (hòa, hoặc đã có môn cố định mang tên trần, thì mọi mã mới đều mang hậu tố). Chỉ nối liên khoa qua nhóm nền (decisions.BASE_GROUPS).
- **Tên mang hậu tố** (29):
  - GEO1111: Cơ sở Kinh tế sinh thái (Địa lý tự nhiên)
  - GEO1115: Khí hậu - Thủy văn học (Địa lý tự nhiên)
  - GEO1122: Địa lý Thế giới và khu vực (Địa lý tự nhiên)
  - GEO1125: Lập trình GIS (Địa lý tự nhiên)
  - GEO1126: Thực tập trắc địa đại cương (Địa lý tự nhiên)
  - GEO1128: Thực tập chuyên ngành và thực hành khởi nghiệp (Địa lý tự nhiên)
  - GEO1145: Xử lý ảnh số (Địa lý tự nhiên)
  - GEO1146: Trực quan hóa địa lý (Địa lý tự nhiên)
  - GEO1147: Dữ liệu không gian lớn và mô hình khai phá dữ liệu (Địa lý tự nhiên)
  - GEO1181: Lập trình GIS (Thông tin địa không gian)
  - GEO1185: Xử lý ảnh số (Thông tin địa không gian)
  - GEO1188: Địa lý Thế giới và khu vực (Thông tin địa không gian)
  - GEO1192: Trực quan hóa địa lý (Thông tin địa không gian)
  - GEO1193: Đánh giá hiện trạng và biến động sử dụng đất đai (Thông tin địa không gian)
  - GEO1194: GIS ứng dụng (Thông tin địa không gian)
  - GEO1202: Đánh giá hiện trạng và biến động sử dụng đất đai (Quản lý đất đai)
  - GEO1210: Niên luận (Quản lý đất đai)
  - GEO1211: GIS ứng dụng (Quản lý đất đai)
  - GEO1215: Trắc địa biển (Quản lý đất đai)
  - GEO1242: Niên luận (Đô thị và bất động sản)
  - GEO1272: Đô thị thông minh (Đô thị và bất động sản)
  - GEO3126: Cơ sở quy hoạch và tổ chức lãnh thổ (Thông tin địa không gian)
  - GEO3129: Trắc địa biển (Thông tin địa không gian)
  - GEO3139: Dữ liệu không gian lớn và mô hình khai phá dữ liệu (Thông tin địa không gian)
  - GEO3222: Khí hậu - Thủy văn học (Thông tin địa không gian)
  - GEO3360: Đô thị thông minh (Thông tin địa không gian)
  - GEO3416: Niên luận (Thông tin địa không gian)
  - GEO4071: Niên luận (Địa lý tự nhiên)
  - GEO4080: Khóa luận tốt nghiệp (Đô thị và bất động sản)
- **Mã mới nối liên khoa** (1):
  - MAT1192 -> `g-gt2`
- **Ứng viên chưa nối (trùng tên trần với môn ngoài tab, cố ý không nối)** (13):
  - Bản đồ đại cương: GEO1105 ↔ GLO2211 (dia-chat)
  - Hệ thống thông tin địa lý: GEO1107 ↔ MAT3391 (toan-co-tin)
  - Khóa luận tốt nghiệp: GEO4075, GEO4080 ↔ BIO3389 (sinh-hoc), BIO4071 (sinh-hoc), BIO4073 (sinh-hoc), CHE4051 (hoa-hoc), CHE4052 (hoa-hoc), CHE4054 (hoa-hoc), CHE4054E (hoa-hoc), EVS1900 (moi-truong), EVS1902 (moi-truong), EVS1903 (moi-truong), GLO4056 (dia-chat), HMO1901 (kttv-hd), HMO1903 (kttv-hd), HMO1905 (kttv-hd), MAT4070 (toan-co-tin), MAT4074 (toan-co-tin), MAT4080 (toan-co-tin), MAT4082 (toan-co-tin), MAT4083 (toan-co-tin), PHY4050 (vat-ly), PHY4082 (vat-ly), PHY4090 (vat-ly), PHY4091 (vat-ly)
  - Niên luận: GEO1210, GEO1242, GEO3416, GEO4071 ↔ CHE2009 (hoa-hoc), HMO1150 (kttv-hd), HMO3216 (kttv-hd)
  - Phương pháp nghiên cứu khoa học: GEO1103 ↔ CHE3303 (hoa-hoc), CHE3303E (hoa-hoc), EVS1105E (moi-truong), EVS1233 (moi-truong), GLO2206 (dia-chat), MAT1201 (toan-co-tin), MAT1204 (toan-co-tin), MAT2315 (toan-co-tin), PHY2000 (vat-ly)
  - Quy hoạch bảo vệ môi trường: GEO1155 ↔ EVS1209 (moi-truong)
  - Tai biến thiên nhiên: GEO1119 ↔ GLO2037 (dia-chat), GLO2068 (dia-chat)
  - Thực tập thiên nhiên: GEO2303 ↔ BIO1165 (sinh-hoc), BIO2143 (sinh-hoc)
  - Tiếng Anh chuyên ngành: GEO2092 ↔ BIO1060 (sinh-hoc), EVS1129E (moi-truong), EVS1212E (moi-truong), EVS1242E (moi-truong), EVS3468E (moi-truong), PHY1319 (vat-ly), PHY3503 (vat-ly)
  - Đánh giá tác động môi trường: GEO1159 ↔ EVS1114 (moi-truong), EVS1160 (moi-truong), GLO3122 (dia-chat), HMO1173 (kttv-hd)
  - Địa chất môi trường: GLO3111 ↔ EVS1153 (moi-truong)
  - Địa chất đại cương: GEO1113 ↔ GLO2001 (dia-chat)
  - Địa lý học: GEO1179 ↔ HMO1184 (kttv-hd)
- **Sửa mã (decisions.CODE_FIXES; ô tiên quyết không nạp vào DB)** (3):
  - khoa-hoc-thong-tin-dia-khong-gian `PHI1106` -> `PHI1006`: 0 dòng học phần, 2 ô tiên quyết
  - quan-li-dat-dai `PHI1106` -> `PHI1006`: 0 dòng học phần, 2 ô tiên quyết
  - quan-ly-phat-trien-do-thi-va-bat-dong-san `PHI1106` -> `PHI1006`: 0 dòng học phần, 2 ô tiên quyết
- **Chính tả** (3):
  - `(?<![qQ])uỷ\b` -> `ủy`: 2 tên
  - `\u200e` -> `` (riêng đơn vị): 1 tên
  - `\b\u0110i\u1ea1\b` -> `Địa` (riêng đơn vị): 1 tên
