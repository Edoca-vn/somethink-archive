# Tổng hợp các môn học cần insert vào database
# Khoa Vật lí (`vat-ly`), đơn vị `vat-ly`, migration 082 — nạp cả khoa: mã có sẵn được thêm ngành
# 5 ngành: Vật lý học, Khoa học vật liệu, Công nghệ kỹ thuật hạt nhân, Kỹ thuật điện tử và tin học, Công nghệ bán dẫn

> **Chú thích cột Ngành:** `VLH` = Vật lý học · `KHVL` = Khoa học vật liệu · `CNKTHN` = Công nghệ kỹ thuật hạt nhân · `KTDTTH` = Kỹ thuật điện tử và tin học · `CNBD` = Công nghệ bán dẫn · `chung` = khối kiến thức chung/theo lĩnh vực
>
> **Khoa phụ trách** chỉ ghi khi khác `vat-ly`. **Trạng thái:** `mới` = chèn mới vào khoa này; `có sẵn` = đã có trong DB, giữ nguyên tên, khoa, id, số TC (chỉ thêm ngành và nhóm); `nhiều đơn vị` = mã mới dùng ở nhiều đơn vị, khoa phụ trách là đơn vị số migration nhỏ nhất, mọi đơn vị chèn cùng một dòng; `khối chung` = mã mới ở khối I/II, khoa `chung`.
>
> File này được sinh tự động bởi `curriculum/catalog/gen_catalog.py merge vat-ly` từ các file `curriculum/hus_web/vat-ly/<ngành>/03_khung_chuong_trinh.md`, `baseline.json`, `decisions.py` và `vat-ly/config.py`; đừng sửa tay.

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
| FLF1407 | Tiếng Trung Quốc B1 | 5 | chung | chung | có sẵn |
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
| FLF1207 | Tiếng Nga B1 | 5 | chung | chung | có sẵn |
| FLF1307 | Tiếng Pháp B1 | 5 | chung | chung | có sẵn |
| FLF1507 | Tiếng Đức B1 | 5 | chung | chung | có sẵn |

## II. Môn theo ngành

| Mã lớp | Tên môn | Số TC | Ngành | Khoa phụ trách | Trạng thái |
|--------|---------|:-----:|-------|----------------|------------|
| CHE1080 | Hóa học đại cương | 3 | VLH, KHVL, CNKTHN, CNBD |  | nhiều đơn vị |
| PHY1050 | Cơ học | 3 | VLH, KHVL, CNKTHN, KTDTTH, CNBD |  | mới |
| PHY1106 | Đại số tuyến tính | 3 | VLH, KHVL, CNKTHN, KTDTTH, CNBD |  | mới |
| PHY1107 | Giải tích 1 | 3 | VLH, KHVL, CNKTHN, KTDTTH, CNBD |  | mới |
| PHY1108 | Giải tích 2 | 3 | VLH, KHVL, CNKTHN, KTDTTH, CNBD |  | mới |
| PHY1109 | Xác suất thống kê | 3 | VLH, KHVL, KTDTTH, CNBD |  | mới |
| PHY1110 | Xác suất thống kê cho vật lý hạt nhân | 3 | CNKTHN |  | mới |
| PHY1112 | Vật lý môi trường | 3 | VLH, KHVL, CNKTHN, CNBD |  | mới |
| PHY1113 | Lập trình C | 3 | VLH, KHVL, CNKTHN, KTDTTH, CNBD |  | mới |
| PHY1114 | Lập trình Matlab | 3 | VLH, KHVL, CNKTHN, KTDTTH, CNBD |  | mới |
| PHY1303 | Lập trình Python | 3 | VLH, KHVL, CNKTHN, KTDTTH, CNBD |  | mới |
| PHY1305 | Phương trình Toán - Lý | 3 | VLH, KHVL |  | mới |
| PHY1307 | Vật lý tính toán | 3 | VLH |  | mới |
| PHY1308 | Thực tập Vật lý Chất rắn và Vật lý Nhiệt độ thấp | 3 | VLH |  | mới |
| PHY1309 | Thực tập tính toán trong Khoa học Vật liệu và Vật lý y sinh | 3 | VLH, KHVL |  | mới |
| PHY1310 | Vật lý bán dẫn | 3 | VLH, KHVL, CNBD |  | mới |
| PHY1311 | Quang tử và ứng dụng | 3 | VLH |  | mới |
| PHY1312 | Vật lý sinh học | 3 | VLH, KHVL |  | mới |
| PHY1313 | Nhập môn Trí tuệ nhân tạo | 3 | VLH, KTDTTH |  | mới |
| PHY1314 | Điện và từ học | 3 | VLH, KHVL, CNKTHN, KTDTTH, CNBD |  | mới |
| PHY1315 | Máy tính và thông tin lượng tử | 3 | KTDTTH |  | mới |
| PHY1316 | Đồ án Kỹ thuật Điện tử và Tin học | 2 | KTDTTH |  | mới |
| PHY1317 | Tiếng Nhật Bản 1 | 3 | KTDTTH |  | mới |
| PHY1318 | Tiếng Nhật Bản 2 | 3 | KTDTTH |  | mới |
| PHY1319 | Tiếng Anh chuyên ngành (KT điện tử và tin học) | 3 | KTDTTH |  | mới |
| PHY1320 | Hệ điều hành mã nguồn mở | 3 | KTDTTH |  | mới |
| PHY1321 | Phát triển ứng dụng Web | 3 | KTDTTH |  | mới |
| PHY1322 | Công nghệ phần mềm | 3 | KTDTTH |  | mới |
| PHY1323 | Thị giác máy tính | 3 | KTDTTH |  | mới |
| PHY1324 | Sinh dược học tính toán | 3 | KTDTTH |  | mới |
| PHY1325 | Điện tử ứng dụng trong nông nghiệp | 3 | KTDTTH |  | mới |
| PHY1326 | CAD và CAM | 3 | KTDTTH |  | mới |
| PHY1327 | Thiết kế hệ thống tự động hóa | 3 | KTDTTH |  | mới |
| PHY1328 | Thông tin quang sợi | 3 | KTDTTH |  | mới |
| PHY1329 | Quang điện tử và thiết bị | 3 | KTDTTH |  | mới |
| PHY1330 | Công nghệ laser và ứng dụng | 3 | KTDTTH |  | mới |
| PHY1331 | Kỹ thuật laser trong sản xuất công nghiệp | 3 | KTDTTH |  | mới |
| PHY1332 | Thiết kế vi mạch CMOS VLSI | 3 | KHVL, KTDTTH, CNBD |  | mới |
| PHY1333 | Thực tập doanh nghiệp Nhật Bản | 4 | KTDTTH |  | mới |
| PHY1334 | Vật lý xạ trị lâm sàng | 3 | CNKTHN |  | mới |
| PHY1335 | Các mô hình tính toán ứng dụng trong khoa học vật liệu | 3 | KHVL |  | mới |
| PHY1338 | Công nghệ chế tạo vi mạch tích hợp | 3 | KHVL, CNBD |  | mới |
| PHY1339 | Công nghệ laser trong Khoa học Vật liệu | 3 | KHVL |  | mới |
| PHY1340 | Công nghệ màng mỏng và ứng dụng | 3 | KHVL, CNBD |  | mới |
| PHY1341 | Khoa học vật liệu đại cương | 3 | VLH, KHVL, CNBD |  | mới |
| PHY1345 | Kỹ thuật phân tích phổ | 3 | KHVL, CNBD |  | mới |
| PHY1346 | Năng lượng xanh | 3 | KHVL |  | mới |
| PHY1347 | Phương pháp phân tích cấu trúc vật liệu | 3 | KHVL |  | mới |
| PHY1348 | Phương pháp toán cho Vật lý | 3 | VLH, KHVL, CNKTHN, CNBD |  | mới |
| PHY1349 | Thực tập chuyên ngành Vật liệu từ học và siêu dẫn | 3 | KHVL |  | mới |
| PHY1350 | Thực tập chuyên ngành Vật liệu và Công nghệ bán dẫn | 3 | KHVL |  | mới |
| PHY1352 | Đất hiếm và ứng dụng | 3 | KHVL |  | mới |
| PHY1356 | Vật liệu bán dẫn hữu cơ cho thiết bị điện tử và quang tử | 3 | KHVL |  | mới |
| PHY1357 | Vật liệu kim loại vô định hình | 3 | KHVL |  | mới |
| PHY1358 | Vật liệu micro và nano tiên tiến | 3 | KHVL, CNBD |  | mới |
| PHY1359 | Vật liệu nano từ tính và spintronics | 3 | KHVL |  | mới |
| PHY1360 | Vật liệu polymer | 3 | KHVL |  | mới |
| PHY1361 | Vật liệu từ liên kim loại - đất hiếm | 3 | KHVL |  | mới |
| PHY1363 | Vật lý hiện đại | 4 | VLH, KHVL, CNBD |  | mới |
| PHY1364 | Vật lý thống kê (Vật lý học) | 4 | VLH |  | mới |
| PHY1440 | Hóa học Vật liệu | 3 | CNBD |  | mới |
| PHY1441 | Spintronics và ứng dụng | 3 | CNBD |  | mới |
| PHY1442 | Mở đầu công nghệ đóng gói bán dẫn | 3 | CNBD |  | mới |
| PHY1443 | Mở đầu công nghệ kiểm thử bán dẫn | 3 | CNBD |  | mới |
| PHY1444 | Thực tập chuyên ngành Công nghệ Bán dẫn | 3 | CNBD |  | mới |
| PHY1445 | Giới thiệu thiết bị sản xuất bán dẫn | 3 | CNBD |  | mới |
| PHY2000 | Phương pháp nghiên cứu khoa học | 3 | VLH, KHVL, CNKTHN, KTDTTH, CNBD |  | mới |
| PHY2004 | Vật lý hạt nhân | 2 | VLH, KHVL |  | mới |
| PHY2064 | Vật lý nguyên tử | 2 | VLH, KHVL, CNBD |  | mới |
| PHY2101 | Nhập môn Vật lý bức xạ | 3 | CNKTHN |  | mới |
| PHY2206 | Kỹ thuật điện tử | 3 | VLH, KHVL, CNBD |  | mới |
| PHY2302 | Nhiệt động học và Vật lý phân tử | 3 | VLH, KHVL, CNKTHN, KTDTTH, CNBD |  | mới |
| PHY2304 | Quang học | 3 | VLH, KHVL, CNKTHN, KTDTTH, CNBD |  | mới |
| PHY2306 | Cơ học lượng tử (Vật lý học, CNKT hạt nhân) | 4 | VLH, CNKTHN |  | mới |
| PHY2307 | Thực hành Vật lý đại cương 1 | 2 | VLH, KHVL, CNKTHN, KTDTTH, CNBD |  | mới |
| PHY2308 | Thực hành Vật lý đại cương 2 | 2 | VLH, KHVL, CNKTHN, KTDTTH, CNBD |  | mới |
| PHY2309 | Thực hành Vật lý đại cương 3 | 2 | VLH, KHVL, CNKTHN, CNBD |  | mới |
| PHY2502 | Toán kỹ thuật | 3 | KTDTTH |  | mới |
| PHY2504 | Phương pháp số | 3 | VLH, KHVL, KTDTTH |  | mới |
| PHY2508 | Nhập môn lý sinh | 3 | KTDTTH |  | mới |
| PHY3160 | Vật lý nơtron và Lò phản ứng | 4 | CNKTHN |  | mới |
| PHY3161 | Cơ sở thủy nhiệt lò phản ứng | 3 | CNKTHN |  | mới |
| PHY3169 | Cơ học lượng tử (Khoa học vật liệu, Công nghệ bán dẫn) | 3 | KHVL, CNBD |  | mới |
| PHY3173 | Điện tử hạt nhân | 3 | CNKTHN |  | mới |
| PHY3176 | Cấu trúc và phản ứng hạt nhân | 3 | CNKTHN |  | mới |
| PHY3296 | Tiểu luận | 3 | VLH, KHVL, CNKTHN, CNBD |  | mới |
| PHY3301 | Cơ học lý thuyết | 3 | VLH, KHVL, CNBD |  | mới |
| PHY3302 | Điện động lực học | 3 | KHVL, KTDTTH, CNBD |  | mới |
| PHY3303 | Vật lý thống kê | 3 | KHVL, CNBD |  | mới |
| PHY3307 | Hệ thống cơ sở dữ liệu | 3 | VLH |  | mới |
| PHY3313 | Lập trình nâng cao | 3 | VLH, KHVL, KTDTTH |  | mới |
| PHY3314 | Linh kiện bán dẫn và kỹ thuật số | 3 | CNKTHN |  | mới |
| PHY3329 | Vật lý laser và ứng dụng | 3 | VLH |  | mới |
| PHY3333 | Thống kê lượng tử | 3 | VLH |  | mới |
| PHY3334 | Lý thuyết chất rắn | 3 | VLH |  | mới |
| PHY3335 | Hệ thống nhúng | 3 | VLH, KTDTTH, CNBD |  | mới |
| PHY3336 | Lập trình cho thiết bị di động và Web | 3 | VLH |  | mới |
| PHY3337 | Vật lý các hệ thấp chiều | 3 | VLH |  | mới |
| PHY3338 | Lý thuyết hạt cơ bản | 3 | VLH |  | mới |
| PHY3344 | Khoa học Vật liệu tính toán | 3 | KHVL |  | mới |
| PHY3345 | Vật lý chất rắn 2 | 4 | KHVL |  | mới |
| PHY3346 | Vật lý chất rắn | 3 | VLH, KHVL, CNBD |  | mới |
| PHY3348 | Từ học và Siêu dẫn | 3 | VLH |  | mới |
| PHY3351 | Vật lý linh kiện bán dẫn | 3 | VLH, KHVL, KTDTTH, CNBD |  | mới |
| PHY3353 | Quang bán dẫn | 3 | VLH, KHVL |  | mới |
| PHY3356 | Thực tập Quang lượng tử | 3 | VLH |  | mới |
| PHY3357 | Thực tập Vật lý lý thuyết | 3 | VLH |  | mới |
| PHY3359 | Thực tập Vật lý trái đất | 3 | VLH |  | mới |
| PHY3364 | Thực tập Vật lý hạt nhân 1 | 2 | CNKTHN |  | mới |
| PHY3367 | Máy gia tốc | 3 | CNKTHN |  | mới |
| PHY3371 | Phân tích an toàn lò phản ứng hạt nhân | 3 | CNKTHN |  | mới |
| PHY3379 | Máy tính và ghép nối | 3 | VLH |  | mới |
| PHY3380 | Lập trình song song | 3 | VLH, KTDTTH |  | mới |
| PHY3390 | Quang phổ học phân tử | 3 | VLH |  | mới |
| PHY3391 | Quang phổ học thực nghiệm | 3 | VLH |  | mới |
| PHY3392 | Mở đầu Vật lý vật liệu mềm và các hệ y sinh | 3 | VLH, KHVL |  | mới |
| PHY3393 | Vật lý chất rắn ở nhiệt độ thấp | 3 | VLH |  | mới |
| PHY3394 | Nhiệt động lực học và ứng dụng | 3 | VLH |  | mới |
| PHY3401 | Thông tin quang | 3 | VLH |  | mới |
| PHY3404 | Phương pháp thăm dò điện | 3 | VLH |  | mới |
| PHY3405 | Phương pháp thăm dò từ | 3 | VLH |  | mới |
| PHY3406 | Phóng xạ và địa vật lý hạt nhân | 3 | VLH |  | mới |
| PHY3407 | Địa vật lý giếng khoan | 3 | VLH |  | mới |
| PHY3408 | Địa chất cho địa vật lý | 3 | VLH |  | mới |
| PHY3414 | Dao động | 3 | VLH |  | mới |
| PHY3419 | Vật lý Trái đất | 3 | VLH |  | mới |
| PHY3424 | Nguyên lý và ứng dụng kỹ thuật truyền tin số | 3 | VLH |  | mới |
| PHY3426 | Ghi nhận và đo lường bức xạ hạt nhân | 4 | CNKTHN |  | mới |
| PHY3427 | Mở đầu vật lý hạt nhân ứng dụng | 3 | CNKTHN |  | mới |
| PHY3428 | Phương pháp Monte Carlo cho Vật lý hạt nhân | 4 | CNKTHN |  | mới |
| PHY3432 | Mô phỏng Vật lý bằng máy tính | 3 | VLH |  | mới |
| PHY3434 | Mô phỏng lò phản ứng sử dụng phương pháp Monte Carlo | 3 | CNKTHN |  | mới |
| PHY3437 | Kỹ thuật đo lường và xử lý tín hiệu (Khoa học vật liệu, Công nghệ bán dẫn) | 3 | KHVL, CNBD |  | mới |
| PHY3439 | Thực tế khóa luận | 3 | CNKTHN |  | mới |
| PHY3441 | Phân tích phóng xạ môi trường | 3 | CNKTHN |  | mới |
| PHY3446 | Vật lý và kỹ thuật nhiệt độ thấp | 3 | VLH, KHVL |  | mới |
| PHY3448 | Vật lý siêu dẫn và ứng dụng | 3 | VLH, KHVL |  | mới |
| PHY3454 | Thực tập thực tế | 3 | VLH, KHVL, CNKTHN, KTDTTH, CNBD |  | mới |
| PHY3455 | Tin học cho Vật lý | 3 | VLH |  | mới |
| PHY3462 | Mở đầu về công nghệ nano | 3 | VLH |  | mới |
| PHY3465 | Cảm biến và ứng dụng | 3 | KHVL, KTDTTH, CNBD |  | mới |
| PHY3471 | Vũ trụ học | 3 | VLH |  | mới |
| PHY3472 | Mô hình chuẩn và mở rộng | 3 | VLH |  | mới |
| PHY3503 | Tiếng Anh chuyên ngành | 2 | VLH, KHVL, CNKTHN, CNBD |  | mới |
| PHY3506 | Các phương pháp thí nghiệm trong Vật lý hiện đại | 2 | VLH |  | mới |
| PHY3507 | Thực tập Vật lý hiện đại | 2 | VLH |  | mới |
| PHY3509 | Vật lý của vật chất | 3 | VLH |  | mới |
| PHY3510 | Mở đầu Thiên văn học | 3 | VLH |  | mới |
| PHY3512 | Điều chế xung và điều chế số | 3 | VLH |  | mới |
| PHY3513 | Lý thuyết nhóm cho Vật lý | 3 | VLH |  | mới |
| PHY3514 | Mở đầu về lý thuyết trường lượng tử | 3 | VLH |  | mới |
| PHY3515 | Địa chấn học | 3 | VLH |  | mới |
| PHY3517 | Lý thuyết xử lý tín hiệu số | 3 | VLH |  | mới |
| PHY3521 | Lý thuyết truyền dẫn số | 3 | VLH |  | mới |
| PHY3522 | Vi điều khiển | 3 | VLH |  | mới |
| PHY3524 | Mở đầu thuyết tương đối rộng | 3 | VLH |  | mới |
| PHY3525 | Mở đầu Vật lý hạt và Vật lý năng lượng cao | 3 | VLH, CNKTHN |  | mới |
| PHY3526 | Các phương pháp trường thế áp dụng trong địa vật lý | 3 | VLH |  | mới |
| PHY3527 | Mở đầu lý thuyết lượng tử từ học | 3 | VLH, KHVL |  | mới |
| PHY3528 | Lý thuyết trường lượng tử cho hệ nhiều hạt | 3 | VLH |  | mới |
| PHY3606 | Điện động lực học (Vật lý học) | 4 | VLH |  | mới |
| PHY3609 | Điện tử tương tự | 3 | KTDTTH |  | mới |
| PHY3610 | Điện tử số | 3 | KTDTTH |  | mới |
| PHY3620 | Thực hành điện tử tương tự | 2 | KTDTTH |  | mới |
| PHY3621 | Thực hành điện tử số | 2 | KTDTTH |  | mới |
| PHY3622 | Tín hiệu và Hệ thống | 3 | KTDTTH |  | mới |
| PHY3623 | Kiến trúc máy tính | 3 | KTDTTH |  | mới |
| PHY3624 | Nguyên lý hệ điều hành | 3 | KTDTTH |  | mới |
| PHY3625 | Thực hành lập trình nhúng | 2 | KTDTTH |  | mới |
| PHY3626 | Lập trình hướng đối tượng | 3 | KTDTTH |  | mới |
| PHY3628 | Mạng và truyền thông máy tính | 3 | KTDTTH |  | mới |
| PHY3630 | Hệ quản trị cơ sở dữ liệu | 3 | KTDTTH |  | mới |
| PHY3631 | Cấu trúc dữ liệu và giải thuật | 3 | KTDTTH |  | mới |
| PHY3634 | Phát triển ứng dụng di động | 3 | KTDTTH |  | mới |
| PHY3638 | Học máy | 3 | KTDTTH |  | mới |
| PHY3640 | Phát triển ứng dụng IoT | 3 | KTDTTH |  | mới |
| PHY3642 | Xử lý và minh giải số liệu | 3 | KTDTTH |  | mới |
| PHY3644 | Tin học vật liệu | 3 | KTDTTH |  | mới |
| PHY3645 | Thực tập Tin học ứng dụng | 3 | KTDTTH |  | mới |
| PHY3648 | Thiết kế mạch điện tử | 3 | KHVL, KTDTTH, CNBD |  | mới |
| PHY3649 | Thực tập kỹ thuật điện tử | 3 | VLH, KTDTTH |  | mới |
| PHY3650 | Xử lý tín hiệu số và ứng dụng | 3 | KTDTTH, CNBD |  | mới |
| PHY3651 | Mạng cảm biến không dây | 3 | KTDTTH |  | mới |
| PHY3652 | Kỹ thuật đo lường và xử lý tín hiệu (Vật lý học, KT điện tử và tin học) | 3 | VLH, KTDTTH |  | mới |
| PHY3653 | Kỹ thuật kiểm tra không phá hủy | 3 | VLH, KTDTTH |  | mới |
| PHY3655 | Đo lường môi trường | 3 | KTDTTH |  | mới |
| PHY3656 | Radar và cảm nhận từ xa | 3 | KTDTTH |  | mới |
| PHY3659 | Siêu âm và ứng dụng | 3 | KTDTTH |  | mới |
| PHY3660 | Thiết bị điện tử Y sinh | 3 | KHVL, KTDTTH |  | mới |
| PHY3661 | Kỹ thuật xử lý và chẩn đoán hình ảnh Y sinh | 3 | KTDTTH |  | mới |
| PHY3662 | Công nghệ MEMS/NEMS ứng dụng trong y sinh | 3 | KHVL, KTDTTH |  | mới |
| PHY3664 | Đo lường và điều khiển trong công nghiệp | 3 | KTDTTH |  | mới |
| PHY3666 | Mạng và truyền thông không dây | 3 | KTDTTH |  | mới |
| PHY3667 | Hệ thống điện tử số: Nguyên lý và ứng dụng | 4 | KTDTTH |  | mới |
| PHY3668 | Lập trình thiết bị thông minh | 3 | KTDTTH |  | mới |
| PHY3700 | Các phương pháp thực nghiệm trong Khoa học vật liệu | 3 | KHVL, CNBD |  | mới |
| PHY3702 | Cấu trúc thấp chiều và công nghệ vật liệu nano | 3 | KHVL, CNBD |  | mới |
| PHY3706 | Từ học và vật liệu từ | 3 | KHVL |  | mới |
| PHY3707 | Các phép đo từ | 3 | VLH, KHVL |  | mới |
| PHY3712 | Vật liệu và công nghệ bán dẫn | 3 | KHVL, CNBD |  | mới |
| PHY3713 | Quang điện tử và quang tử | 3 | VLH, KHVL, CNBD |  | mới |
| PHY3718 | Phương pháp Monte Carlo | 2 | KHVL |  | mới |
| PHY3722 | Linh kiện bán dẫn chuyển đổi năng lượng | 3 | KHVL, CNBD |  | mới |
| PHY3801 | Thực tập điện tử hạt nhân | 2 | CNKTHN |  | mới |
| PHY3802 | An toàn bức xạ | 4 | CNKTHN |  | mới |
| PHY3803 | Các phương pháp phân tích hạt nhân | 3 | CNKTHN |  | mới |
| PHY3804 | Thực tập Vật lý hạt nhân 2 | 2 | CNKTHN |  | mới |
| PHY3811 | Ứng dụng kỹ thuật hạt nhân trong y học | 3 | CNKTHN |  | mới |
| PHY3812 | Ứng dụng kỹ thuật hạt nhân phân tích môi trường, địa chất | 3 | CNKTHN |  | mới |
| PHY3814 | Ứng dụng kỹ thuật hạt nhân trong công nghiệp | 3 | CNKTHN |  | mới |
| PHY3816 | Cơ sở vật lý hạt nhân | 4 | CNKTHN |  | mới |
| PHY4050 | Khóa luận tốt nghiệp (Vật lý học) | 7 | VLH |  | mới |
| PHY4082 | Khóa luận tốt nghiệp (CNKT hạt nhân) | 7 | CNKTHN |  | mới |
| PHY4090 | Khóa luận tốt nghiệp | 7 | KHVL, CNBD |  | mới |
| PHY4091 | Khóa luận tốt nghiệp (KT điện tử và tin học) | 7 | KTDTTH |  | mới |
| PHY4325 | Mở đầu về thuyết tương đối và vật lý lượng tử | 3 | VLH |  | mới |

## III. Nhóm dùng chung tài liệu

Mỗi dòng là một `sync_group` mà migration này thêm thành viên. Cột Mã trong tab khoa: mọi mã cùng tên trần trong tab khoa (gồm mã có sẵn, mã khoa khác, mã khối chung). Cột cuối: thành viên có sẵn khác của nhóm, giữ nguyên tên và khoa.

| Nhóm | Tên môn | Loại | Mã trong tab khoa | Mã khác cùng nhóm |
|------|---------|------|-------------------|-------------------|
| g-dstt | Đại số tuyến tính | liên khoa | PHY1106 | MAT1044, MAT1090, MAT1290, MAT2400 |
| g-gt1 | Giải tích 1 | liên khoa | PHY1107 | MAT1041, MAT1091, MAT1291, MAT2302, MAT2501 |
| g-gt2 | Giải tích 2 | liên khoa | PHY1108 | MAT1042, MAT1092, MAT1292, MAT2303, MAT2502 |
| g-lt-python | Lập trình Python | liên khoa | PHY1303 | MAT2318, MAT3583 |
| g-vl-co-hoc-luong-tu | Cơ học lượng tử | mới | PHY2306, PHY3169, PHY3201 |  |
| g-vl-dien-dong-luc-hoc | Điện động lực học | mới | PHY3302, PHY3606 |  |
| g-vl-khoa-luan-tot-nghiep | Khóa luận tốt nghiệp | mới | PHY4050, PHY4082, PHY4090, PHY4091 |  |
| g-vl-ky-thuat-do-luong-va-xu-ly-tin-hieu | Kỹ thuật đo lường và xử lý tín hiệu | mới | PHY3437, PHY3652 |  |
| g-vl-tieng-anh-chuyen-nganh | Tiếng Anh chuyên ngành | mới | PHY1319, PHY3503 |  |
| g-vl-vat-ly-thong-ke | Vật lý thống kê | mới | PHY1364, PHY3303 |  |
| g-xstk | Xác suất thống kê | liên khoa | PHY1109 | MAT1101, MAT2323 |

## Ghi chú

- **Luật:** một mã = một môn, id = mã viết thường. Khối I/II chỉ gắn ngành `chung`. Tên môn có sẵn, mã nhiều đơn vị, mã khối chung không đổi và không mang hậu tố. Trong tab khoa (môn của khoa ∪ môn gắn ngành của khoa ∪ mọi môn khoa `chung`), các mã cùng tên trần là một nhóm; mã mới của khoa dùng ở nhiều ngành nhất giữ tên trần, các mã còn lại mang hậu tố ngành (hòa, hoặc đã có môn cố định mang tên trần, thì mọi mã mới đều mang hậu tố). Chỉ nối liên khoa qua nhóm nền (decisions.BASE_GROUPS).
- **Tên mang hậu tố** (10):
  - PHY1319: Tiếng Anh chuyên ngành (KT điện tử và tin học)
  - PHY1364: Vật lý thống kê (Vật lý học)
  - PHY2306: Cơ học lượng tử (Vật lý học, CNKT hạt nhân)
  - PHY3169: Cơ học lượng tử (Khoa học vật liệu, Công nghệ bán dẫn)
  - PHY3437: Kỹ thuật đo lường và xử lý tín hiệu (Khoa học vật liệu, Công nghệ bán dẫn)
  - PHY3606: Điện động lực học (Vật lý học)
  - PHY3652: Kỹ thuật đo lường và xử lý tín hiệu (Vật lý học, KT điện tử và tin học)
  - PHY4050: Khóa luận tốt nghiệp (Vật lý học)
  - PHY4082: Khóa luận tốt nghiệp (CNKT hạt nhân)
  - PHY4091: Khóa luận tốt nghiệp (KT điện tử và tin học)
- **Mã có sẵn đổi nhóm (NULL -> nhóm)** (1):
  - PHY3201 (id `co-luong-tu`, khoa `vat-ly`) Cơ học lượng tử -> `g-vl-co-hoc-luong-tu`
- **Mã mới nối liên khoa** (5):
  - PHY1106 -> `g-dstt`
  - PHY1107 -> `g-gt1`
  - PHY1108 -> `g-gt2`
  - PHY1109 -> `g-xstk`
  - PHY1303 -> `g-lt-python`
- **Ứng viên chưa nối (trùng tên trần với môn ngoài tab, cố ý không nối)** (14):
  - Công nghệ phần mềm: PHY1322 ↔ MAT1207 (toan-co-tin)
  - Cơ học lý thuyết: PHY3301 ↔ MAT1076 (toan-co-tin)
  - Học máy: PHY3638 ↔ MAT3533 (toan-co-tin)
  - Khóa luận tốt nghiệp: PHY4050, PHY4082, PHY4090, PHY4091 ↔ BIO3389 (sinh-hoc), BIO4071 (sinh-hoc), BIO4073 (sinh-hoc), CHE4051 (hoa-hoc), CHE4052 (hoa-hoc), CHE4054 (hoa-hoc), CHE4054E (hoa-hoc), EVS1900 (moi-truong), EVS1902 (moi-truong), EVS1903 (moi-truong), GEO4075 (dia-li), GEO4080 (dia-li), GLO4056 (dia-chat), HMO1901 (kttv-hd), HMO1903 (kttv-hd), HMO1905 (kttv-hd), MAT4070 (toan-co-tin), MAT4074 (toan-co-tin), MAT4080 (toan-co-tin), MAT4082 (toan-co-tin), MAT4083 (toan-co-tin)
  - Kiến trúc máy tính: PHY3623 ↔ MAT3505 (toan-co-tin)
  - Lập trình hướng đối tượng: PHY3626 ↔ MAT1202 (toan-co-tin)
  - Nguyên lý hệ điều hành: PHY3624 ↔ MAT3550E (toan-co-tin)
  - Nhập môn Trí tuệ nhân tạo: PHY1313 ↔ MAT1206E (toan-co-tin), MAT3508 (toan-co-tin)
  - Phát triển ứng dụng Web: PHY1321 ↔ MAT3542 (toan-co-tin)
  - Phương pháp nghiên cứu khoa học: PHY2000 ↔ CHE3303 (hoa-hoc), CHE3303E (hoa-hoc), EVS1105E (moi-truong), EVS1233 (moi-truong), GEO1103 (dia-li), GLO2206 (dia-chat), MAT1201 (toan-co-tin), MAT1204 (toan-co-tin), MAT2315 (toan-co-tin)
  - Thị giác máy tính: PHY1323 ↔ MAT3562 (toan-co-tin)
  - Thực tập thực tế: PHY3454 ↔ EVS1123 (moi-truong), EVS1219 (moi-truong), EVS1256 (moi-truong), GLO3194 (dia-chat)
  - Tiếng Anh chuyên ngành: PHY1319, PHY3503 ↔ BIO1060 (sinh-hoc), EVS1129E (moi-truong), EVS1212E (moi-truong), EVS1242E (moi-truong), EVS3468E (moi-truong), GEO2092 (dia-li)
  - Vật lý môi trường: PHY1112 ↔ EVS1101 (moi-truong)
- **Chính tả** (3):
  - `\bHoá\b` -> `Hóa`: 1 tên
  - `\blí\b` -> `lý`: 2 tên
  - `(?<![qQ])uỷ\b` -> `ủy`: 2 tên
