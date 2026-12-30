# Tổng hợp các môn học cần insert vào database
# Khoa Toán - Cơ - Tin học (5 ngành: Toán học, Toán học Tài năng, Toán Tin, KHMT, KHDL)
# Một mã lớp = một môn, dùng chung giữa nhiều ngành

> **Chú thích cột Ngành:** `TH` = Toán học · `THTN` = Toán học Tài năng · `TT` = Toán Tin · `KHMT` = Khoa học máy tính · `KHDL` = Khoa học dữ liệu · `chung` = khối kiến thức chung/theo lĩnh vực
>
> Một môn có thể thuộc nhiều ngành (các mã ngăn cách bằng dấu phẩy). File này được sinh tự động bởi `gen_kct_mim_v2.py`.

## I. Khối kiến thức chung & theo lĩnh vực (non-MAT)

| Mã lớp | Tên môn | Số TC | Ngành |
|--------|---------|:-----:|-------|
| PHI1006 | Triết học Mác - Lênin | 3 | chung |
| PEC1008 | Kinh tế chính trị Mác - Lênin | 2 | chung |
| PHI1002 | Chủ nghĩa xã hội khoa học | 2 | chung |
| HIS1001 | Lịch sử Đảng Cộng sản Việt Nam | 2 | chung |
| POL1001 | Tư tưởng Hồ Chí Minh | 2 | chung |
| THL1057 | Nhà nước và pháp luật đại cương | 2 | chung |
| HUS1011 | Tin học cơ sở | 3 | chung |
| HUS1012 | Kỹ năng bổ trợ | 3 | chung |
| CME1000 | Giáo dục quốc phòng - an ninh | 8 | chung |
| PES1000 | Giáo dục thể chất | 4 | chung |
| FLF1107 | Tiếng Anh B1 | 5 | chung |
| FLF1207 | Tiếng Nga B1 | 5 | chung |
| FLF1307 | Tiếng Pháp B1 | 5 | chung |
| FLF1407 | Tiếng Trung Quốc B1 | 5 | chung |
| FLF1507 | Tiếng Đức B1 | 5 | chung |
| FLF1607 | Tiếng Nhật Bản B1 | 5 | chung |
| FLF1707 | Tiếng Hàn Quốc B1 | 5 | chung |
| FLF1108 | Tiếng Anh B2 | 5 | chung |
| FLF1208 | Tiếng Nga B2 | 5 | chung |
| FLF1308 | Tiếng Pháp B2 | 5 | chung |
| FLF1408 | Tiếng Trung Quốc B2 | 5 | chung |
| FLF1508 | Tiếng Đức B2 | 5 | chung |
| FLF1608 | Tiếng Nhật Bản B2 | 5 | chung |
| FLF1708 | Tiếng Hàn Quốc B2 | 5 | chung |
| HUS1021 | Khoa học Trái Đất và sự sống | 3 | chung |
| HUS1022 | Nhập môn Internet kết nối vạn vật | 2 | chung |
| HUS1023 | Nhập môn phân tích dữ liệu | 2 | chung |
| HUS1024 | Nhập môn Robotic | 3 | chung |
| HIS1056 | Cơ sở văn hóa Việt Nam | 3 | chung |
| PHY1066 | Cơ sở vật lý hiện đại | 4 | chung |

## II. MAT1xxx — Lập trình, NCKH, Chuyên ngành cơ bản

| Mã lớp | Tên môn | Số TC | Ngành |
|--------|---------|:-----:|-------|
| MAT1076 | Cơ học lý thuyết | 3 | TH, THTN |
| MAT1201 | Phương pháp nghiên cứu khoa học (Toán Tin) | 3 | TT |
| MAT1202 | Lập trình hướng đối tượng | 3 | TT, KHMT, KHDL |
| MAT1203 | Phân tích và thiết kế hệ thống thông tin | 4 | KHMT |
| MAT1204 | Phương pháp nghiên cứu khoa học (KHMT/KHDL) | 3 | KHMT, KHDL |
| MAT1205E | Tiếng Anh chuyên ngành khoa học máy tính | 2 | KHMT |
| MAT1206E | Nhập môn Trí tuệ nhân tạo | 3 | KHMT |
| MAT1207 | Công nghệ phần mềm | 3 | KHMT |
| MAT1208 | Xây dựng hệ thống nhúng | 2 | KHMT |
| MAT1209 | Tự động hóa | 2 | KHDL |

## III. MAT2xxx — Đại cương toán & lập trình

| Mã lớp | Tên môn | Số TC | Ngành |
|--------|---------|:-----:|-------|
| MAT2034 | Giải tích số | 3 | KHMT, KHDL |
| MAT2300 | Đại số tuyến tính 1 | 4 | TH, TT |
| MAT2301 | Đại số tuyến tính 2 | 4 | TH, TT |
| MAT2302 | Giải tích 1 | 5 | TH, THTN, TT |
| MAT2303 | Giải tích 2 | 5 | TH, THTN, TT |
| MAT2304 | Giải tích 3 | 4 | TH, TT |
| MAT2306 | Phương trình đạo hàm riêng 1 | 3 | TH |
| MAT2307 | Giải tích số 1 | 4 | TH, THTN |
| MAT2308 | Xác suất 1 | 3 | TH, THTN |
| MAT2310 | Hình học giải tích | 2 | TH, THTN |
| MAT2311 | Thống kê ứng dụng | 4 | TH, THTN |
| MAT2313 | Phương trình đạo hàm riêng 1 (Toán học TN) | 4 | THTN |
| MAT2314 | Phương trình vi phân | 4 | TH, THTN, TT |
| MAT2315 | Phương pháp nghiên cứu khoa học (Toán học) | 3 | TH, THTN |
| MAT2316 | Lập trình C/C++ | 3 | TH, THTN |
| MAT2318 | Lập trình Python | 3 | TH, THTN |
| MAT2319 | Lập trình Julia | 3 | TH, THTN |
| MAT2320 | Đại số tuyến tính 1 (Toán học TN) | 5 | THTN |
| MAT2321 | Đại số tuyến tính 2 (Toán học TN) | 5 | THTN |
| MAT2322 | Giải tích 3 (Toán học TN) | 5 | THTN |
| MAT2323 | Xác suất - Thống kê | 4 | KHMT, KHDL |
| MAT2400 | Đại số tuyến tính | 5 | KHMT, KHDL |
| MAT2403 | Phương trình vi phân | 3 | KHMT, KHDL |
| MAT2404 | Giải tích số | 4 | TT |
| MAT2405 | Xác suất | 3 | TT |
| MAT2406 | Thống kê ứng dụng | 4 | TT |
| MAT2407 | Tối ưu hóa | 3 | TH, THTN, TT, KHMT, KHDL |
| MAT2501 | Giải tích 1 | 4 | KHMT, KHDL |
| MAT2502 | Giải tích 2 | 4 | KHMT, KHDL |
| MAT2503 | Giải tích 3 | 2 | KHMT, KHDL |
| MAT2505 | Lập trình cơ bản | 3 | TH, THTN, TT, KHMT, KHDL |

## IV. MAT3xxx — Chuyên ngành

| Mã lớp | Tên môn | Số TC | Ngành |
|--------|---------|:-----:|-------|
| MAT3101 | Hệ động lực | 3 | THTN |
| MAT3148 | Tính toán song song | 3 | TT, KHMT, KHDL |
| MAT3300 | Đại số đại cương | 4 | TH, THTN |
| MAT3301 | Giải tích hàm | 3 | TH |
| MAT3302 | Toán rời rạc | 4 | TH, THTN |
| MAT3304 | Thực hành tính toán | 2 | TH, THTN |
| MAT3305 | Tôpô đại cương | 3 | TH, THTN |
| MAT3306 | Cơ sở hình học vi phân | 3 | TH, THTN |
| MAT3307 | Lý thuyết độ đo và tích phân | 3 | TH, THTN |
| MAT3310 | Cơ sở tôpô đại số | 3 | TH, THTN |
| MAT3311 | Lý thuyết nhóm và biểu diễn nhóm | 3 | TH, THTN |
| MAT3313 | Lý thuyết số | 3 | TH, THTN |
| MAT3316 | Giải tích phổ toán tử | 3 | THTN |
| MAT3317 | Phương trình đạo hàm riêng 2 | 3 | TH, THTN |
| MAT3318 | Giải tích trên đa tạp | 3 | TH, THTN |
| MAT3321 | Quá trình ngẫu nhiên | 3 | TH, THTN |
| MAT3322 | Xác suất 2 | 3 | TH, THTN |
| MAT3323 | Tối ưu rời rạc | 3 | TH, THTN, TT |
| MAT3324 | Tổ hợp | 3 | TH, THTN |
| MAT3325 | Lịch sử Toán học | 3 | TH, THTN |
| MAT3326 | Xêmina Toán lý thuyết | 3 | TH |
| MAT3327 | Điều khiển tối ưu | 3 | TH, THTN, TT |
| MAT3329 | Giải tích số 2 | 3 | TH, THTN |
| MAT3333 | Các mô hình toán ứng dụng 1 | 3 | TH, THTN, TT |
| MAT3334 | Các mô hình toán ứng dụng 2 | 3 | TH, THTN, TT |
| MAT3335 | Đại số máy tính | 3 | TH, THTN, TT |
| MAT3337 | Xêmina Toán ứng dụng | 3 | TH |
| MAT3339 | Đại số tuyến tính 3 | 3 | TH, THTN |
| MAT3340 | Giải tích hàm (Toán học TN) | 4 | THTN |
| MAT3341 | Giải tích điều hòa | 3 | THTN |
| MAT3344 | Giải tích phức | 4 | TH, THTN |
| MAT3345 | Lý thuyết ổn định của phương trình vi phân | 3 | TH, THTN |
| MAT3347 | Lý thuyết Galois | 4 | TH, THTN |
| MAT3359 | Thực tập chuyên ngành | 3 | THTN, TT |
| MAT3360 | Tối ưu hóa nâng cao | 3 | TH, THTN |
| MAT3361 | Cơ học lý thuyết nâng cao | 3 | TH, THTN |
| MAT3362 | Một số vấn đề chọn lọc trong Cơ học | 3 | TH |
| MAT3363 | Xêmina 1 | 2 | THTN |
| MAT3364 | Xêmina 2 | 2 | THTN |
| MAT3365 | Phương trình đạo hàm riêng | 3 | TT |
| MAT3366 | Hệ thống máy tính | 3 | TT |
| MAT3367 | Đại số ứng dụng | 3 | TT |
| MAT3368 | Thuật toán ngẫu nhiên | 3 | TT |
| MAT3369 | Giải tích số nâng cao | 3 | TT |
| MAT3370 | Thống kê Bayes | 3 | TH, TT |
| MAT3371 | Xây dựng phần mềm | 3 | TT |
| MAT3373E | Nhập môn an toàn máy tính | 3 | KHMT |
| MAT3374 | Thực tập thực tế phát triển phần mềm | 3 | KHMT |
| MAT3377 | Một số vấn đề chọn lọc về Trí tuệ nhân tạo | 3 | KHMT |
| MAT3378 | Quản trị dữ liệu lớn | 3 | KHDL |
| MAT3379 | Phân tích hồi quy và ứng dụng | 3 | KHDL |
| MAT3381 | Thực tập thực tế về Khoa học dữ liệu | 3 | KHDL |
| MAT3383 | Trực quan hóa thông tin | 2 | KHDL |
| MAT3385 | Cơ sở dữ liệu Web và hệ thống thông tin | 3 | KHDL |
| MAT3386 | Phương pháp tính toán trong thống kê và khoa học dữ liệu | 3 | KHDL |
| MAT3387 | Kĩ thuật lấy mẫu khảo sát | 3 | KHDL |
| MAT3388 | Phân tích chuỗi thời gian | 3 | KHDL |
| MAT3389 | Quy hoạch thực nghiệm | 3 | KHDL |
| MAT3390 | Nhập môn Tin sinh học | 3 | KHDL |
| MAT3391 | Hệ thống thông tin địa lí | 3 | KHDL |
| MAT3392 | Ứng dụng dữ liệu lớn trong quản lí rủi ro tai biến thiên nhiên | 3 | KHDL |
| MAT3393 | Khai thác dữ liệu trong Hóa học | 3 | KHDL |
| MAT3394 | Mô hình toán sinh thái | 3 | KHDL |
| MAT3395 | Lý thuyết trò chơi | 3 | KHDL |
| MAT3396 | Sức bền vật liệu | 3 | TH, THTN |
| MAT3397 | Một số vấn đề ứng dụng của khoa học dữ liệu | 4 | KHDL |
| MAT3398 | Một số chủ đề trong mô hình hóa và phân tích dữ liệu | 3 | KHDL |
| MAT3399 | Xử lí ngôn ngữ tự nhiên và học sâu | 3 | KHDL |
| MAT3401 | Phép tính biến phân | 3 | TH, THTN |
| MAT3406 | Lý thuyết dao động | 3 | TH, THTN |
| MAT3407 | Lý thuyết đàn hồi | 3 | TH, THTN |
| MAT3408 | Cơ học chất lỏng | 3 | TH, THTN |
| MAT3409 | Giải tích hàm ứng dụng | 3 | TT |
| MAT3411 | Phương pháp phần tử hữu hạn | 3 | TH, THTN |
| MAT3412 | Lý thuyết dẻo | 3 | TH, THTN |
| MAT3413 | Cơ học giải tích | 3 | TH, THTN |
| MAT3415 | Cơ học vật liệu composite | 3 | TH, THTN |
| MAT3418 | Phương pháp số trong cơ học | 3 | TH, THTN |
| MAT3422 | Lý thuyết tấm và vỏ mỏng | 4 | TH |
| MAT3423 | Cơ học môi trường liên tục | 3 | TH, THTN |
| MAT3452 | Phân tích thống kê nhiều chiều | 3 | TH, THTN, TT, KHMT |
| MAT3453 | Phương pháp chọn mẫu dữ liệu | 3 | KHMT |
| MAT3456 | Logic ứng dụng | 3 | TT |
| MAT3500 | Toán rời rạc | 4 | TT, KHMT, KHDL |
| MAT3504 | Thiết kế và đánh giá thuật toán | 3 | TT, KHDL |
| MAT3505 | Kiến trúc máy tính | 3 | KHMT |
| MAT3506 | Mạng máy tính | 3 | KHMT |
| MAT3507 | Cơ sở dữ liệu | 4 | TT, KHMT, KHDL |
| MAT3508 | Nhập môn trí tuệ nhân tạo | 3 | TT, KHDL |
| MAT3509 | Ngôn ngữ hình thức và ôtômat | 3 | TT |
| MAT3514 | Cấu trúc dữ liệu và thuật toán | 4 | TT, KHMT, KHDL |
| MAT3519 | Ngôn ngữ lập trình thứ hai | 2 | KHMT |
| MAT3525 | Thực hành tính toán | 2 | TT |
| MAT3531 | Tính toán phân tán | 3 | TT |
| MAT3533 | Học máy | 3 | TT, KHMT, KHDL |
| MAT3534 | Khai phá dữ liệu | 3 | KHMT, KHDL |
| MAT3535 | Tìm kiếm thông tin | 3 | KHMT, KHDL |
| MAT3538 | Các hệ thống tri thức | 3 | KHMT |
| MAT3539 | Mật mã và an toàn dữ liệu | 3 | TH, THTN, TT, KHMT |
| MAT3541E | Nguyên lí các ngôn ngữ lập trình | 3 | KHMT |
| MAT3542 | Phát triển ứng dụng web | 3 | KHMT |
| MAT3545 | Lý thuyết tính toán | 3 | TT |
| MAT3550E | Nguyên lí hệ điều hành | 3 | KHMT |
| MAT3552E | Thiết kế và đánh giá thuật toán (KHMT) | 3 | KHMT |
| MAT3554E | Ngôn ngữ hình thức và ôtômat (KHMT) | 3 | KHMT |
| MAT3557 | Môi trường lập trình Linux | 2 | KHMT, KHDL |
| MAT3558 | Lập trình mobile | 2 | KHMT |
| MAT3559 | Thực tập chuyên ngành (Toán học) | 3 | TH |
| MAT3560 | Phát triển phần mềm trò chơi | 2 | KHMT |
| MAT3561 | Xử lí ngôn ngữ tự nhiên và ứng dụng | 3 | TT |
| MAT3561E | Xử lí ngôn ngữ tự nhiên và ứng dụng (KHMT) | 3 | KHMT |
| MAT3562 | Thị giác máy tính | 3 | TT, KHDL |
| MAT3562E | Thị giác máy tính (KHMT) | 3 | KHMT |
| MAT3563 | Một số vấn đề chọn lọc về thị giác máy tính | 3 | KHMT |
| MAT3565 | Nhập môn khai phá các tập dữ liệu lớn | 3 | TT |
| MAT3583 | Lập trình cho Khoa học dữ liệu | 2 | KHDL |

## V. MAT4xxx — Khóa luận & học phần thay thế

| Mã lớp | Tên môn | Số TC | Ngành |
|--------|---------|:-----:|-------|
| MAT4070 | Khóa luận tốt nghiệp (Toán học) | 7 | TH |
| MAT4071 | Một số vấn đề chọn lọc trong Toán học | 3 | TH |
| MAT4072 | Một số vấn đề chọn lọc trong tính toán khoa học | 4 | TH, TT |
| MAT4074 | Khóa luận tốt nghiệp (Toán học Tài năng) | 10 | THTN |
| MAT4080 | Khóa luận tốt nghiệp (Khoa học máy tính) | 7 | KHMT |
| MAT4082 | Khóa luận tốt nghiệp (Toán Tin) | 7 | TT |
| MAT4083 | Khóa luận tốt nghiệp (Khoa học dữ liệu) | 7 | KHDL |

---

## Ghi chú

- **Tổng mã lớp duy nhất**: ~175 môn
- Một số mã lớp có cùng tên môn nhưng khác chương trình (ví dụ MAT3500/MAT3302 đều là Toán rời rạc; MAT2034/MAT2404/MAT2307 đều liên quan Giải tích số).
- Hậu tố **E** (MAT3550E, MAT3552E, v.v.) là mã lớp riêng của ngành KHMT.
- **MAT3361** trong Toán ứng dụng (Toán học) có thể là lỗi đánh máy (trùng mã với Cơ học lý thuyết nâng cao) — đã dùng nghĩa Cơ học lý thuyết nâng cao theo Toán học Tài năng.
- Các môn thuộc khối kiến thức chung (PHI, PEC, HIS, POL, THL, HUS, CME, PES, FLF, PHY) dùng chung toàn trường, không thuộc riêng faculty `toan-co-tin`.
