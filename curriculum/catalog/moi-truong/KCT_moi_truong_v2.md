# Tổng hợp các môn học cần insert vào database
# Khoa Môi trường (`moi-truong`), đơn vị `moi-truong`, migration 085 — nạp cả khoa: mã có sẵn được thêm ngành
# 4 ngành: Khoa học môi trường, Công nghệ kỹ thuật môi trường, Khoa học và công nghệ thực phẩm, Môi trường, sức khỏe và an toàn

> **Chú thích cột Ngành:** `KHMTR` = Khoa học môi trường · `CNKTMT` = Công nghệ kỹ thuật môi trường · `KHCNTP` = Khoa học và công nghệ thực phẩm · `MTSKAT` = Môi trường, sức khỏe và an toàn · `chung` = khối kiến thức chung/theo lĩnh vực
>
> **Khoa phụ trách** chỉ ghi khi khác `moi-truong`. **Trạng thái:** `mới` = chèn mới vào khoa này; `có sẵn` = đã có trong DB, giữ nguyên tên, khoa, id, số TC (chỉ thêm ngành và nhóm); `nhiều đơn vị` = mã mới dùng ở nhiều đơn vị, khoa phụ trách là đơn vị số migration nhỏ nhất, mọi đơn vị chèn cùng một dòng; `khối chung` = mã mới ở khối I/II, khoa `chung`.
>
> File này được sinh tự động bởi `curriculum/catalog/gen_catalog.py merge moi-truong` từ các file `curriculum/hus_web/moi-truong/<ngành>/03_khung_chuong_trinh.md`, `baseline.json`, `decisions.py` và `moi-truong/config.py`; đừng sửa tay.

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
| BIO1061 | Sinh học đại cương | 3 | KHMTR, CNKTMT |  | mới |
| BIO3190 | Hóa - Sinh thực phẩm | 3 | KHCNTP |  | mới |
| BIO3191 | Vi sinh vật học thực phẩm | 4 | KHCNTP |  | mới |
| BIO3192 | Thực tập vi sinh thực phẩm | 2 | KHCNTP |  | mới |
| BIO3193 | Thực tập hóa sinh thực phẩm | 2 | KHCNTP |  | mới |
| CHE1057 | Hóa học phân tích | 3 | KHMTR, CNKTMT, KHCNTP, MTSKAT | sinh-hoc | nhiều đơn vị |
| CHE1080 | Hóa học đại cương | 3 | KHCNTP, MTSKAT | vat-ly | nhiều đơn vị |
| CHE1080E | Hóa học đại cương (Khoa học môi trường, CNKT môi trường) | 3 | KHMTR, CNKTMT |  | mới |
| CHE1081 | Hóa học hữu cơ | 3 | KHMTR, CNKTMT, KHCNTP, MTSKAT | sinh-hoc | nhiều đơn vị |
| EVF2001 | Hệ thống cây trồng vật nuôi an toàn | 3 | KHCNTP |  | mới |
| EVF2002 | An ninh lương thực | 3 | KHCNTP |  | mới |
| EVF2003 | Công nghệ bao bì và đóng gói thực phẩm | 3 | KHCNTP |  | mới |
| EVF2007 | Khoa học dinh dưỡng và tư vấn dinh dưỡng cộng đồng | 3 | KHCNTP |  | mới |
| EVF2014 | Khoa học và công nghệ bảo quản sau thu hoạch | 3 | KHCNTP |  | mới |
| EVF2015 | Khoa học và công nghệ lên men thực phẩm | 3 | KHCNTP |  | mới |
| EVF2016 | Phụ gia thực phẩm | 2 | KHCNTP |  | mới |
| EVF2019 | An toàn và vệ sinh thực phẩm | 2 | KHCNTP |  | mới |
| EVF2024 | Quy hoạch các vùng nguyên liệu thực phẩm | 3 | KHCNTP |  | mới |
| EVF2026 | Công nghệ sinh học trong thực phẩm | 3 | KHCNTP |  | mới |
| EVF2027 | Công nghệ bảo quản thực phẩm | 3 | KHCNTP |  | mới |
| EVF2030 | Thực phẩm chức năng và thực phẩm biến đổi gen | 3 | KHCNTP |  | mới |
| EVF2040 | Nhập môn Khoa học và Công nghệ thực phẩm | 3 | KHCNTP |  | mới |
| EVS1100 | Tài nguyên thiên nhiên | 3 | KHMTR, CNKTMT |  | mới |
| EVS1101 | Vật lý môi trường | 3 | CNKTMT |  | mới |
| EVS1102 | Thống kê ứng dụng trong môi trường | 3 | KHMTR, CNKTMT |  | mới |
| EVS1103E | Công nghệ môi trường đại cương | 3 | KHMTR, CNKTMT |  | mới |
| EVS1104 | Khoa học môi trường đại cương | 3 | KHMTR, CNKTMT, MTSKAT |  | mới |
| EVS1105E | Phương pháp nghiên cứu khoa học | 2 | KHMTR, CNKTMT |  | mới |
| EVS1106 | Biến đổi khí hậu | 3 | KHMTR, CNKTMT, KHCNTP, MTSKAT |  | mới |
| EVS1107 | Nông nghiệp và Môi trường | 3 | KHMTR, CNKTMT |  | mới |
| EVS1108 | An ninh môi trường | 3 | KHMTR, CNKTMT |  | mới |
| EVS1109 | Kỹ thuật phục hồi môi trường | 3 | CNKTMT |  | mới |
| EVS1110 | Cơ sở môi trường đất, nước, không khí | 3 | KHMTR, CNKTMT, MTSKAT |  | nhiều đơn vị |
| EVS1111E | Hóa kỹ thuật môi trường | 2 | CNKTMT |  | mới |
| EVS1112 | Các phương pháp phân tích môi trường | 3 | KHMTR, CNKTMT |  | mới |
| EVS1113 | Hệ thống quản lý môi trường | 2 | KHMTR, CNKTMT |  | mới |
| EVS1114 | Đánh giá tác động môi trường (CNKT môi trường) | 2 | CNKTMT |  | mới |
| EVS1115E | Độc học và sức khỏe môi trường | 2 | KHMTR, CNKTMT |  | mới |
| EVS1116 | Truyền nhiệt chuyển khối (CNKT môi trường) | 2 | CNKTMT |  | mới |
| EVS1117 | Hệ thống quá trình công nghệ và kỹ thuật bền vững | 3 | CNKTMT |  | mới |
| EVS1118 | Hình họa vẽ kỹ thuật (CNKT môi trường) | 2 | CNKTMT |  | mới |
| EVS1119E | Thiết kế kỹ thuật | 2 | CNKTMT |  | mới |
| EVS1120E | Sản xuất sạch hơn | 2 | CNKTMT |  | mới |
| EVS1121 | Hóa lý - Hóa keo | 2 | CNKTMT |  | mới |
| EVS1122 | Thủy lực học và kỹ thuật tài nguyên nước | 2 | CNKTMT |  | mới |
| EVS1123 | Thực tập thực tế (CNKT môi trường) | 2 | CNKTMT |  | mới |
| EVS1124 | Thực tập hóa học | 2 | KHMTR, CNKTMT, KHCNTP |  | mới |
| EVS1125 | Thực tập công nghệ môi trường | 2 | CNKTMT |  | mới |
| EVS1126 | Niên luận Công nghệ kỹ thuật môi trường | 2 | CNKTMT |  | mới |
| EVS1127 | Thực tập công nghiệp (CNKT môi trường) | 2 | CNKTMT |  | mới |
| EVS1128 | Thực hành khởi nghiệp | 2 | KHMTR, CNKTMT, KHCNTP |  | mới |
| EVS1129E | Tiếng Anh chuyên ngành (CNKT môi trường) | 3 | CNKTMT |  | mới |
| EVS1130E | Xử lý nước thải công nghiệp | 3 | CNKTMT |  | mới |
| EVS1131E | Xử lý nước cấp | 3 | CNKTMT |  | mới |
| EVS1132E | Xử lý nước thải sinh hoạt | 3 | CNKTMT |  | mới |
| EVS1133 | Tính toán thiết kế hệ thống xử lý nước thải | 3 | CNKTMT |  | mới |
| EVS1134 | Công nghệ xử lý bụi | 3 | CNKTMT |  | mới |
| EVS1135 | Công nghệ xử lý khí và hơi độc | 3 | CNKTMT |  | mới |
| EVS1136 | Tính toán thiết kế hệ thống xử lý khí thải | 3 | CNKTMT |  | mới |
| EVS1137E | Kiểm soát ô nhiễm không khí (CNKT môi trường) | 3 | CNKTMT |  | mới |
| EVS1138E | Kiểm soát và xử lý chất thải nguy hại | 3 | CNKTMT |  | mới |
| EVS1139E | Xử lý chất thải rắn hữu cơ | 3 | CNKTMT |  | mới |
| EVS1140 | Công nghệ thu gom, vận chuyển và chôn lấp chất thải rắn | 3 | CNKTMT |  | mới |
| EVS1141E | Xử lý bùn thải và trầm tích ô nhiễm | 3 | CNKTMT |  | mới |
| EVS1142 | Vật liệu môi trường tự nhiên | 3 | CNKTMT |  | mới |
| EVS1143 | Phương pháp chế tạo vật liệu môi trường | 3 | CNKTMT |  | mới |
| EVS1144E | Phương pháp phân tích và đánh giá vật liệu môi trường | 3 | CNKTMT |  | mới |
| EVS1145 | Vật liệu môi trường nhân tạo | 3 | CNKTMT |  | mới |
| EVS1146 | Ô nhiễm đất và biện pháp xử lý | 3 | KHMTR, CNKTMT |  | mới |
| EVS1147 | Biện pháp sinh học xử lý đất ô nhiễm và thoái hóa | 3 | CNKTMT |  | mới |
| EVS1148E | Vật liệu mới trong xử lý đất ô nhiễm | 3 | CNKTMT |  | mới |
| EVS1149 | Cải tạo và xử lý đất thoái hóa | 3 | CNKTMT |  | mới |
| EVS1150 | Thực hành phân tích và đánh giá tác động môi trường | 2 | CNKTMT |  | mới |
| EVS1151E | Đồ án kỹ thuật môi trường | 2 | CNKTMT |  | mới |
| EVS1153 | Địa chất môi trường | 3 | KHMTR |  | mới |
| EVS1154 | Nhập môn kinh tế tuần hoàn | 3 | KHMTR |  | mới |
| EVS1155 | Cơ sở tài nguyên và môi trường biển | 3 | KHMTR |  | mới |
| EVS1156 | Vi sinh môi trường | 3 | KHMTR, MTSKAT |  | mới |
| EVS1157E | Hóa học môi trường | 3 | KHMTR |  | mới |
| EVS1158 | Quản lý môi trường (MT, sức khỏe và an toàn) | 3 | MTSKAT |  | mới |
| EVS1158E | Quản lý môi trường (Khoa học môi trường) | 3 | KHMTR |  | mới |
| EVS1159 | Môi trường, sức khỏe và an toàn | 3 | KHMTR |  | mới |
| EVS1160 | Đánh giá tác động môi trường (Khoa học môi trường) | 3 | KHMTR |  | mới |
| EVS1161 | Kinh tế môi trường (MT, sức khỏe và an toàn) | 3 | MTSKAT |  | mới |
| EVS1161E | Kinh tế môi trường (Khoa học môi trường) | 3 | KHMTR |  | mới |
| EVS1163 | Nhập môn toán ứng dụng trong môi trường | 3 | KHMTR |  | mới |
| EVS1166 | Nông nghiệp công nghệ cao | 3 | KHCNTP |  | mới |
| EVS1168 | Thực tập nghề nghiệp | 2 | KHMTR |  | mới |
| EVS1169 | Kiểm toán môi trường | 3 | KHMTR |  | mới |
| EVS1170 | Quan trắc và giám sát môi trường | 3 | KHMTR |  | mới |
| EVS1171 | Giáo dục và truyền thông môi trường | 2 | KHMTR |  | mới |
| EVS1173 | Hóa học môi trường đất ứng dụng | 2 | KHMTR |  | mới |
| EVS1174 | Sức khỏe môi trường đất | 2 | KHMTR |  | mới |
| EVS1175E | Sinh học bảo tồn ứng dụng | 3 | KHMTR |  | mới |
| EVS1176 | Mô hình hóa môi trường (MT, sức khỏe và an toàn) | 3 | MTSKAT |  | mới |
| EVS1177 | Đa dạng sinh học | 3 | KHMTR |  | mới |
| EVS1178 | Sinh thái môi trường khu vực | 3 | KHMTR |  | mới |
| EVS1179 | Du lịch sinh thái | 2 | KHMTR |  | mới |
| EVS1180 | Dịch vụ hệ sinh thái | 2 | KHMTR |  | mới |
| EVS1181 | Vệ sinh và an toàn thực phẩm | 2 | KHMTR |  | mới |
| EVS1183 | Độc học sinh thái | 3 | KHMTR |  | mới |
| EVS1184 | Quản lý rủi ro độc chất | 2 | KHMTR |  | mới |
| EVS1185 | Quản lý chất thải nguy hại (MT, sức khỏe và an toàn) | 3 | MTSKAT |  | mới |
| EVS1185E | Quản lý chất thải nguy hại (Khoa học môi trường) | 3 | KHMTR |  | mới |
| EVS1186 | Quản lý và sử dụng bền vững tài nguyên nước | 2 | KHMTR |  | mới |
| EVS1187 | Pháp luật và chính sách môi trường | 2 | KHMTR, MTSKAT |  | mới |
| EVS1189 | Phân tích và đánh giá chất lượng nước | 3 | KHMTR |  | mới |
| EVS1190 | Xử lý nước cấp cho sinh hoạt và công nghiệp | 3 | KHMTR |  | mới |
| EVS1191 | Mô hình hóa môi trường (Khoa học môi trường) | 3 | KHMTR |  | mới |
| EVS1192 | Kinh tế xanh | 2 | KHMTR |  | mới |
| EVS1193 | Ứng dụng công cụ mô hình hóa và hệ thống thông tin địa lý trong lập bản đồ môi trường | 2 | KHMTR |  | mới |
| EVS1194 | Phát triển bền vững đô thị và nông thôn | 3 | KHMTR |  | mới |
| EVS1195 | Du lịch bền vững | 2 | KHMTR |  | mới |
| EVS1196 | Năng lượng bền vững | 3 | KHMTR |  | mới |
| EVS1197 | An toàn và an ninh biển đảo | 3 | KHMTR |  | mới |
| EVS1198 | Quy hoạch không gian biển | 2 | KHMTR |  | mới |
| EVS1199 | Quản lý ô nhiễm biển | 3 | KHMTR |  | mới |
| EVS1200 | Pháp luật và chính sách môi trường biển | 2 | KHMTR |  | mới |
| EVS1201 | Quản lý khu bảo tồn biển | 3 | KHMTR |  | mới |
| EVS1202 | Kinh tế biển xanh | 2 | KHMTR |  | mới |
| EVS1203 | Ô nhiễm khí quyển | 3 | KHMTR |  | mới |
| EVS1204 | Quản lý chất lượng không khí đô thị và khu công nghiệp | 3 | KHMTR |  | mới |
| EVS1205 | Kiểm kê khí thải | 2 | KHMTR |  | mới |
| EVS1206E | Kiểm soát ô nhiễm không khí (Khoa học môi trường) | 2 | KHMTR |  | mới |
| EVS1207 | Ô nhiễm không khí và sức khỏe cộng đồng | 2 | KHMTR |  | mới |
| EVS1208 | Mô hình hóa ô nhiễm không khí | 3 | KHMTR |  | mới |
| EVS1209 | Quy hoạch bảo vệ môi trường | 3 | KHMTR |  | mới |
| EVS1210 | Thực hành phân tích và đánh giá môi trường | 2 | KHMTR |  | mới |
| EVS1211 | Xã hội học môi trường | 2 | KHMTR |  | mới |
| EVS1212E | Tiếng Anh chuyên ngành (Công nghệ thực phẩm) | 3 | KHCNTP |  | mới |
| EVS1213 | Công nghệ chế biến thực phẩm từ nguyên liệu có nguồn gốc động vật | 4 | KHCNTP |  | mới |
| EVS1214 | Công nghệ chế biến thực phẩm từ nguyên liệu có nguồn gốc thực vật | 4 | KHCNTP |  | mới |
| EVS1215 | Chính sách và hệ thống quản lý chất lượng thực phẩm | 3 | KHCNTP |  | mới |
| EVS1216 | Độc học môi trường và sức khỏe con người | 2 | KHCNTP |  | mới |
| EVS1217 | Các phương pháp phân tích và kiểm nghiệm thực phẩm | 5 | KHCNTP |  | mới |
| EVS1218 | Khởi nghiệp | 3 | KHCNTP, MTSKAT |  | mới |
| EVS1219 | Thực tập thực tế (Công nghệ thực phẩm) | 2 | KHCNTP |  | mới |
| EVS1220 | Thực tập công nghiệp (Công nghệ thực phẩm) | 3 | KHCNTP |  | mới |
| EVS1221 | Thực tập sản xuất | 2 | KHCNTP |  | mới |
| EVS1222 | Hình họa vẽ kỹ thuật (Công nghệ thực phẩm) | 3 | KHCNTP |  | mới |
| EVS1223 | Kiểm soát an toàn sinh học thực phẩm | 3 | KHCNTP |  | mới |
| EVS1224 | Sản xuất sạch hơn trong sản xuất và chế biến thực phẩm | 3 | KHCNTP |  | mới |
| EVS1225 | Chính sách quản lý và khai thác thực phẩm | 3 | KHCNTP |  | mới |
| EVS1226 | Cơ sở thiết kế nhà máy thực phẩm | 3 | KHCNTP |  | mới |
| EVS1227 | Tự động hóa và tối ưu hóa trong chế biến thực phẩm | 3 | KHCNTP |  | mới |
| EVS1228 | Đánh giá rủi ro an toàn thực phẩm | 3 | KHCNTP |  | mới |
| EVS1229 | Văn hóa ẩm thực | 3 | KHCNTP |  | mới |
| EVS1230 | Đồ án khoa học và công nghệ thực phẩm | 4 | KHCNTP |  | mới |
| EVS1231 | Thống kê ứng dụng trong khoa học thực phẩm | 3 | KHCNTP |  | mới |
| EVS1232 | Sinh học người đại cương | 3 | MTSKAT |  | mới |
| EVS1233 | Phương pháp nghiên cứu khoa học (MT, sức khỏe và an toàn) | 3 | MTSKAT |  | mới |
| EVS1234 | Kỹ năng phân tích và giải quyết vấn đề | 3 | MTSKAT |  | mới |
| EVS1235 | Cơ sở kỹ thuật môi trường | 3 | MTSKAT |  | mới |
| EVS1236 | Khoa học thực phẩm và dinh dưỡng | 3 | MTSKAT |  | mới |
| EVS1237 | Nhập môn Môi trường, Sức khỏe và An toàn | 3 | MTSKAT |  | mới |
| EVS1238 | Ô nhiễm và đánh giá tác động môi trường | 3 | MTSKAT |  | mới |
| EVS1239 | Các phương pháp lấy mẫu và phân tích môi trường | 3 | MTSKAT |  | mới |
| EVS1240 | Dịch tễ học sức khỏe môi trường - nghề nghiệp | 3 | MTSKAT |  | mới |
| EVS1241 | Chính sách, pháp luật về an toàn, vệ sinh lao động | 2 | MTSKAT |  | mới |
| EVS1242E | Tiếng Anh chuyên ngành (MT, sức khỏe và an toàn) | 3 | MTSKAT |  | mới |
| EVS1243 | Hệ thống quản lý môi trường, sức khỏe và an toàn | 4 | MTSKAT |  | mới |
| EVS1244 | Vệ sinh công nghiệp | 4 | MTSKAT |  | mới |
| EVS1245 | Kỹ thuật an toàn và bảo hộ lao động | 4 | MTSKAT |  | mới |
| EVS1246 | Các công cụ và phương pháp đánh giá an toàn, vệ sinh lao động | 3 | MTSKAT |  | mới |
| EVS1247 | Kiểm định, huấn luyện về an toàn, vệ sinh lao động | 3 | MTSKAT |  | mới |
| EVS1248 | Quan trắc môi trường lao động | 3 | MTSKAT |  | mới |
| EVS1249 | Đánh giá phơi nhiễm và quản lý nguy cơ môi trường, an toàn và sức khỏe | 3 | MTSKAT |  | mới |
| EVS1250 | Kỹ thuật và quản lý ứng phó khẩn cấp trong môi trường lao động | 3 | MTSKAT |  | mới |
| EVS1251 | Sức khỏe môi trường và bệnh nghề nghiệp | 4 | MTSKAT |  | mới |
| EVS1252 | Tâm sinh lý lao động và Écgônômi | 2 | MTSKAT |  | mới |
| EVS1253 | An toàn nghề nghiệp và cơ chế bảo hiểm | 2 | MTSKAT |  | mới |
| EVS1254 | Hệ thống thông tin môi trường, an toàn và sức khỏe | 3 | MTSKAT |  | mới |
| EVS1255 | Giáo dục, truyền thông về môi trường, an toàn và sức khỏe | 3 | MTSKAT |  | mới |
| EVS1256 | Thực tập thực tế (MT, sức khỏe và an toàn) | 2 | MTSKAT |  | mới |
| EVS1257 | Thực hành nghề nghiệp môi trường, an toàn và sức khỏe | 2 | MTSKAT |  | mới |
| EVS1258 | Đồ án 1 | 2 | MTSKAT |  | mới |
| EVS1259 | Đồ án 2 | 3 | MTSKAT |  | mới |
| EVS1260 | Thống kê ứng dụng trong môi trường và khoa học sự sống | 3 | MTSKAT |  | mới |
| EVS1261 | Thiết kế - Vẽ kỹ thuật | 3 | MTSKAT |  | mới |
| EVS1262 | Quan trắc môi trường | 3 | MTSKAT |  | mới |
| EVS1263 | GIS trong quản lý môi trường (MT, sức khỏe và an toàn) | 3 | MTSKAT |  | mới |
| EVS1264 | Ô nhiễm đất, nước, không khí và biện pháp kiểm soát, quản lý | 3 | MTSKAT |  | mới |
| EVS1265 | Quản lý rủi ro sự cố môi trường | 2 | MTSKAT |  | mới |
| EVS1266 | Quản lý nguồn nhân lực | 3 | MTSKAT |  | mới |
| EVS1267 | Xây dựng và đánh giá hồ sơ quản lý sức khỏe người lao động | 2 | MTSKAT |  | mới |
| EVS1268 | An toàn phóng xạ | 2 | MTSKAT |  | mới |
| EVS1269 | An toàn sinh học | 3 | MTSKAT |  | mới |
| EVS1270 | An toàn điện, hóa chất | 2 | MTSKAT |  | mới |
| EVS1271 | An toàn cháy nổ | 2 | MTSKAT |  | mới |
| EVS1272 | An toàn trong một số ngành công nghiệp đặc thù | 3 | MTSKAT |  | mới |
| EVS1273 | Xây dựng và đánh giá hồ sơ vệ sinh và quan trắc môi trường lao động | 3 | MTSKAT |  | mới |
| EVS1274 | Kỹ thuật quan trắc yếu tố vật lý trong môi trường lao động | 2 | MTSKAT |  | mới |
| EVS1275 | Kỹ thuật quan trắc yếu tố hóa học trong môi trường lao động | 2 | MTSKAT |  | mới |
| EVS1276 | Kỹ thuật quan trắc yếu tố sinh học trong môi trường lao động | 2 | MTSKAT |  | mới |
| EVS1277 | Kỹ thuật quan trắc yếu tố tâm sinh lý lao động và écgônômi trong môi trường lao động | 2 | MTSKAT |  | mới |
| EVS1278 | Kỹ thuật quan trắc chất thải trong môi trường lao động | 2 | MTSKAT |  | mới |
| EVS1279 | Sản xuất và quản lý doanh nghiệp bền vững | 3 | MTSKAT |  | mới |
| EVS1280 | Môi trường và an toàn lao động trong nông nghiệp | 2 | MTSKAT |  | mới |
| EVS1281 | An toàn trong xây dựng | 2 | MTSKAT |  | mới |
| EVS1282 | Độc học và sức khỏe môi trường (MT, sức khỏe và an toàn) | 3 | MTSKAT |  | mới |
| EVS1283 | Quản lý môi trường trong chế biến thực phẩm | 2 | KHCNTP |  | mới |
| EVS1900 | Khóa luận tốt nghiệp (CNKT môi trường) | 7 | CNKTMT |  | mới |
| EVS1902 | Khóa luận tốt nghiệp (Khoa học môi trường) | 7 | KHMTR |  | mới |
| EVS1903 | Khóa luận tốt nghiệp (Công nghệ thực phẩm) | 7 | KHCNTP |  | mới |
| EVS1904 | Đồ án tốt nghiệp | 10 | MTSKAT |  | mới |
| EVS2112 | Viễn thám và hệ thống thông tin địa lý | 3 | KHMTR, CNKTMT, MTSKAT |  | mới |
| EVS2113 | Địa kỹ thuật | 3 | CNKTMT |  | mới |
| EVS2307 | Sinh thái môi trường | 3 | KHMTR, CNKTMT |  | mới |
| EVS3155 | Vi sinh trong kỹ thuật môi trường | 3 | CNKTMT |  | mới |
| EVS3257 | Hóa chất nông nghiệp và môi trường đất | 3 | KHMTR |  | mới |
| EVS3259 | Sinh thái môi trường đất | 3 | KHMTR |  | mới |
| EVS3267 | Phương pháp phân tích độc chất | 3 | KHMTR |  | mới |
| EVS3274E | Sinh thái môi trường nước | 3 | KHMTR |  | mới |
| EVS3286 | Cơ sở công nghệ hóa sinh (MT, sức khỏe và an toàn) | 3 | MTSKAT |  | mới |
| EVS3286E | Cơ sở công nghệ hóa sinh (CNKT môi trường) | 3 | CNKTMT |  | mới |
| EVS3331 | Tin học ứng dụng trong môi trường | 2 | KHMTR |  | mới |
| EVS3332 | Thực tập thực tế 1 | 2 | KHMTR |  | mới |
| EVS3333 | Thực tập thực tế 2 | 2 | KHMTR |  | mới |
| EVS3401 | Vật liệu trái đất | 3 | CNKTMT |  | mới |
| EVS3402 | Khí tượng và khí hậu học (Công nghệ thực phẩm) | 3 | KHCNTP |  | mới |
| EVS3402E | Khí tượng và khí hậu học | 3 | KHMTR, CNKTMT |  | mới |
| EVS3406 | Nhập môn khoa học bền vững | 3 | KHMTR, CNKTMT, MTSKAT |  | mới |
| EVS3415 | GIS trong quản lý môi trường (Khoa học môi trường) | 2 | KHMTR |  | mới |
| EVS3418 | Chỉ thị môi trường | 2 | KHMTR |  | mới |
| EVS3420 | Sinh thái nhân văn | 2 | KHMTR |  | mới |
| EVS3424 | Hình thái của độc chất trong môi trường | 2 | KHMTR |  | mới |
| EVS3425 | Hóa học môi trường nước | 2 | KHMTR |  | mới |
| EVS3427E | Ô nhiễm môi trường nước | 2 | KHMTR |  | mới |
| EVS3462 | Truyền nhiệt chuyển khối (Công nghệ thực phẩm) | 3 | KHCNTP |  | mới |
| EVS3463 | Khoa học và công nghệ môi trường | 3 | KHCNTP |  | mới |
| EVS3468E | Tiếng Anh chuyên ngành (Khoa học môi trường) | 3 | KHMTR |  | mới |
| EVS3470 | Cơ sở thủy khí ứng dụng | 2 | CNKTMT |  | mới |
| EVS4076 | Khoa học môi trường và tài nguyên thiên nhiên | 3 | KHMTR |  | mới |
| EVS4079 | Cơ sở công nghệ và kỹ thuật môi trường | 3 | CNKTMT |  | mới |
| MAT1090 | Đại số tuyến tính | 3 | KHCNTP, MTSKAT | hoa-hoc | có sẵn |
| MAT1090E | Đại số tuyến tính (Khoa học môi trường, CNKT môi trường) | 3 | KHMTR, CNKTMT |  | mới |
| MAT1091 | Giải tích 1 | 3 | KHMTR, CNKTMT, KHCNTP, MTSKAT | hoa-hoc | có sẵn |
| MAT1092 | Giải tích 2 | 3 | CNKTMT | hoa-hoc | có sẵn |
| MAT1101 | Xác suất thống kê | 3 | KHMTR, CNKTMT, KHCNTP, MTSKAT | toan-co-tin | có sẵn |
| PHY1100 | Cơ - Nhiệt | 3 | KHCNTP, MTSKAT | hoa-hoc | có sẵn |
| PHY1100E | Cơ - Nhiệt (Khoa học môi trường, CNKT môi trường) | 3 | KHMTR, CNKTMT |  | mới |
| PHY1103 | Điện - Quang | 3 | KHMTR, CNKTMT, KHCNTP, MTSKAT | hoa-hoc | có sẵn |

## III. Nhóm dùng chung tài liệu

Mỗi dòng là một `sync_group` mà migration này thêm thành viên. Cột Mã trong tab khoa: mọi mã cùng tên trần trong tab khoa (gồm mã có sẵn, mã khoa khác, mã khối chung). Cột cuối: thành viên có sẵn khác của nhóm, giữ nguyên tên và khoa.

| Nhóm | Tên môn | Loại | Mã trong tab khoa | Mã khác cùng nhóm |
|------|---------|------|-------------------|-------------------|
| g-dstt | Đại số tuyến tính | liên khoa | MAT1090, MAT1090E | MAT1044, MAT1290, MAT2400 |
| g-mt-co-nhiet | Cơ - Nhiệt | mới | PHY1100, PHY1100E |  |
| g-mt-co-so-cong-nghe-hoa-sinh | Cơ sở công nghệ hóa sinh | mới | EVS3286, EVS3286E |  |
| g-mt-danh-gia-tac-dong-moi-truong | Đánh giá tác động môi trường | mới | EVS1114, EVS1160 |  |
| g-mt-doc-hoc-va-suc-khoe-moi-truong | Độc học và sức khỏe môi trường | mới | EVS1115E, EVS1282 |  |
| g-mt-gis-trong-quan-ly-moi-truong | GIS trong quản lý môi trường | mới | EVS1263, EVS3415 |  |
| g-mt-hinh-hoa-ve-ky-thuat | Hình họa vẽ kỹ thuật | mới | EVS1118, EVS1222 |  |
| g-mt-hoa-hoc-dai-cuong | Hóa học đại cương | mới | CHE1080, CHE1080E |  |
| g-mt-khi-tuong-va-khi-hau-hoc | Khí tượng và khí hậu học | mới | EVS3402, EVS3402E |  |
| g-mt-khoa-luan-tot-nghiep | Khóa luận tốt nghiệp | mới | EVS1900, EVS1902, EVS1903 |  |
| g-mt-kiem-soat-o-nhiem-khong-khi | Kiểm soát ô nhiễm không khí | mới | EVS1137E, EVS1206E |  |
| g-mt-kinh-te-moi-truong | Kinh tế môi trường | mới | EVS1161, EVS1161E |  |
| g-mt-mo-hinh-hoa-moi-truong | Mô hình hóa môi trường | mới | EVS1176, EVS1191 |  |
| g-mt-phuong-phap-nghien-cuu-khoa-hoc | Phương pháp nghiên cứu khoa học | mới | EVS1105E, EVS1233 |  |
| g-mt-quan-ly-chat-thai-nguy-hai | Quản lý chất thải nguy hại | mới | EVS1185, EVS1185E |  |
| g-mt-quan-ly-moi-truong | Quản lý môi trường | mới | EVS1158, EVS1158E |  |
| g-mt-thuc-tap-cong-nghiep | Thực tập công nghiệp | mới | EVS1127, EVS1220 |  |
| g-mt-thuc-tap-thuc-te | Thực tập thực tế | mới | EVS1123, EVS1219, EVS1256 |  |
| g-mt-tieng-anh-chuyen-nganh | Tiếng Anh chuyên ngành | mới | EVS1129E, EVS1212E, EVS1242E, EVS3468E |  |
| g-mt-truyen-nhiet-chuyen-khoi | Truyền nhiệt chuyển khối | mới | EVS1116, EVS3462 |  |

## Ghi chú

- **Luật:** một mã = một môn, id = mã viết thường. Khối I/II chỉ gắn ngành `chung`. Tên môn có sẵn, mã nhiều đơn vị, mã khối chung không đổi và không mang hậu tố. Trong tab khoa (môn của khoa ∪ môn gắn ngành của khoa ∪ mọi môn khoa `chung`), các mã cùng tên trần là một nhóm; mã mới của khoa dùng ở nhiều ngành nhất giữ tên trần, các mã còn lại mang hậu tố ngành (hòa, hoặc đã có môn cố định mang tên trần, thì mọi mã mới đều mang hậu tố). Chỉ nối liên khoa qua nhóm nền (decisions.BASE_GROUPS).
- **Tên mang hậu tố** (38):
  - CHE1080E: Hóa học đại cương (Khoa học môi trường, CNKT môi trường)
  - EVS1114: Đánh giá tác động môi trường (CNKT môi trường)
  - EVS1116: Truyền nhiệt chuyển khối (CNKT môi trường)
  - EVS1118: Hình họa vẽ kỹ thuật (CNKT môi trường)
  - EVS1123: Thực tập thực tế (CNKT môi trường)
  - EVS1127: Thực tập công nghiệp (CNKT môi trường)
  - EVS1129E: Tiếng Anh chuyên ngành (CNKT môi trường)
  - EVS1137E: Kiểm soát ô nhiễm không khí (CNKT môi trường)
  - EVS1158: Quản lý môi trường (MT, sức khỏe và an toàn)
  - EVS1158E: Quản lý môi trường (Khoa học môi trường)
  - EVS1160: Đánh giá tác động môi trường (Khoa học môi trường)
  - EVS1161: Kinh tế môi trường (MT, sức khỏe và an toàn)
  - EVS1161E: Kinh tế môi trường (Khoa học môi trường)
  - EVS1176: Mô hình hóa môi trường (MT, sức khỏe và an toàn)
  - EVS1185: Quản lý chất thải nguy hại (MT, sức khỏe và an toàn)
  - EVS1185E: Quản lý chất thải nguy hại (Khoa học môi trường)
  - EVS1191: Mô hình hóa môi trường (Khoa học môi trường)
  - EVS1206E: Kiểm soát ô nhiễm không khí (Khoa học môi trường)
  - EVS1212E: Tiếng Anh chuyên ngành (Công nghệ thực phẩm)
  - EVS1219: Thực tập thực tế (Công nghệ thực phẩm)
  - EVS1220: Thực tập công nghiệp (Công nghệ thực phẩm)
  - EVS1222: Hình họa vẽ kỹ thuật (Công nghệ thực phẩm)
  - EVS1233: Phương pháp nghiên cứu khoa học (MT, sức khỏe và an toàn)
  - EVS1242E: Tiếng Anh chuyên ngành (MT, sức khỏe và an toàn)
  - EVS1256: Thực tập thực tế (MT, sức khỏe và an toàn)
  - EVS1263: GIS trong quản lý môi trường (MT, sức khỏe và an toàn)
  - EVS1282: Độc học và sức khỏe môi trường (MT, sức khỏe và an toàn)
  - EVS1900: Khóa luận tốt nghiệp (CNKT môi trường)
  - EVS1902: Khóa luận tốt nghiệp (Khoa học môi trường)
  - EVS1903: Khóa luận tốt nghiệp (Công nghệ thực phẩm)
  - EVS3286: Cơ sở công nghệ hóa sinh (MT, sức khỏe và an toàn)
  - EVS3286E: Cơ sở công nghệ hóa sinh (CNKT môi trường)
  - EVS3402: Khí tượng và khí hậu học (Công nghệ thực phẩm)
  - EVS3415: GIS trong quản lý môi trường (Khoa học môi trường)
  - EVS3462: Truyền nhiệt chuyển khối (Công nghệ thực phẩm)
  - EVS3468E: Tiếng Anh chuyên ngành (Khoa học môi trường)
  - MAT1090E: Đại số tuyến tính (Khoa học môi trường, CNKT môi trường)
  - PHY1100E: Cơ - Nhiệt (Khoa học môi trường, CNKT môi trường)
- **Mã có sẵn đổi nhóm (NULL -> nhóm)** (1):
  - PHY1100 (id `phy1100`, khoa `hoa-hoc`) Cơ - Nhiệt -> `g-mt-co-nhiet`
- **Mã mới nối liên khoa** (1):
  - MAT1090E -> `g-dstt`
- **Ứng viên chưa nối (trùng tên trần với môn ngoài tab, cố ý không nối)** (17):
  - Biến đổi khí hậu: EVS1106 ↔ HMO3219 (kttv-hd)
  - Các phương pháp phân tích môi trường: EVS1112 ↔ HMO3215 (kttv-hd)
  - Hóa học hữu cơ: CHE1081 ↔ CHE1129 (hoa-hoc)
  - Hóa học môi trường: EVS1157E ↔ CHE1079 (hoa-hoc), CHE1079E (hoa-hoc), CHE2145 (hoa-hoc), CHE2145E (hoa-hoc)
  - Hóa học môi trường nước: EVS3425 ↔ HMO1178 (kttv-hd)
  - Khoa học môi trường đại cương: EVS1104 ↔ EVS2302 (kttv-hd), GLO2214 (dia-chat)
  - Khóa luận tốt nghiệp: EVS1900, EVS1902, EVS1903 ↔ BIO3389 (sinh-hoc), BIO4071 (sinh-hoc), BIO4073 (sinh-hoc), CHE4051 (hoa-hoc), CHE4052 (hoa-hoc), CHE4054 (hoa-hoc), CHE4054E (hoa-hoc), GEO4075 (dia-li), GEO4080 (dia-li), GLO4056 (dia-chat), HMO1901 (kttv-hd), HMO1903 (kttv-hd), HMO1905 (kttv-hd), MAT4070 (toan-co-tin), MAT4074 (toan-co-tin), MAT4080 (toan-co-tin), MAT4082 (toan-co-tin), MAT4083 (toan-co-tin), PHY4050 (vat-ly), PHY4082 (vat-ly), PHY4090 (vat-ly), PHY4091 (vat-ly)
  - Khởi nghiệp: EVS1218 ↔ GLO2209 (dia-chat)
  - Phương pháp nghiên cứu khoa học: EVS1105E, EVS1233 ↔ CHE3303 (hoa-hoc), CHE3303E (hoa-hoc), GEO1103 (dia-li), GLO2206 (dia-chat), MAT1201 (toan-co-tin), MAT1204 (toan-co-tin), MAT2315 (toan-co-tin), PHY2000 (vat-ly)
  - Quy hoạch bảo vệ môi trường: EVS1209 ↔ GEO1155 (dia-li)
  - Thực tập thực tế: EVS1123, EVS1219, EVS1256 ↔ GLO3194 (dia-chat), PHY3454 (vat-ly)
  - Tiếng Anh chuyên ngành: EVS1129E, EVS1212E, EVS1242E, EVS3468E ↔ BIO1060 (sinh-hoc), GEO2092 (dia-li), PHY1319 (vat-ly), PHY3503 (vat-ly)
  - Vi sinh vật học thực phẩm: BIO3191 ↔ BIO1237 (sinh-hoc)
  - Vật lý môi trường: EVS1101 ↔ PHY1112 (vat-ly)
  - Đánh giá tác động môi trường: EVS1114, EVS1160 ↔ GEO1159 (dia-li), GLO3122 (dia-chat), HMO1173 (kttv-hd)
  - Địa chất môi trường: EVS1153 ↔ GLO3111 (dia-li)
  - Độc học và sức khỏe môi trường: EVS1115E, EVS1282 ↔ HMO1187 (kttv-hd)
- **Sửa mã (decisions.CODE_FIXES; ô tiên quyết không nạp vào DB)** (1):
  - cong-nghe-ki-thuat-moi-truong `G304E` -> `EVS3402E`: 1 dòng học phần, 0 ô tiên quyết
- **Chính tả** (5):
  - `\bHoá\b` -> `Hóa`: 5 tên
  - `\bhoá\b` -> `hóa`: 3 tên
  - `\bKhoá\b` -> `Khóa`: 1 tên
  - `\bkĩ\b` -> `kỹ`: 3 tên
  - `oẻ\b` -> `ỏe`: 10 tên
