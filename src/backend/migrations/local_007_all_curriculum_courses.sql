-- Migration 007: Insert all courses from 5 programs of Khoa Toán - Cơ - Tin học
-- Sources: KHMT (129TC), Toán Tin (132TC), Toán học (138TC), KHDL (127TC), Toán học Tài năng (168TC)
-- Mỗi Mã lớp là duy nhất; id = lowercase(Mã lớp)

-- ── Bước 1: Sửa 2 fake-code cũ đang chặn insert môn thật ─────────────────────
-- 'tk-ud'       dùng code MAT3101 nhưng MAT3101 thật = Hệ động lực
-- 'giaitich-pt' dùng code MAT3401 nhưng MAT3401 thật = Phép tính biến phân
UPDATE courses SET code = 'MAT2406' WHERE id = 'tk-ud'       AND code = 'MAT3101';
UPDATE courses SET code = 'MAT3409' WHERE id = 'giaitich-pt' AND code = 'MAT3401';

-- ── Bước 2: Faculty 'chung' cho khối kiến thức chung toàn trường ──────────────
INSERT INTO faculties (id, name, short_name, icon, sort_order)
VALUES ('chung', 'Khối kiến thức chung', 'Chung', '📚', 0)
ON CONFLICT (id) DO NOTHING;

-- ── Bước 3: Môn khối kiến thức chung (non-MAT) ────────────────────────────────
INSERT INTO courses (id, name, code, credits, faculty_id) VALUES
  ('phi1006', 'Triết học Mác - Lênin',                    'PHI1006', 3, 'chung'),
  ('pec1008', 'Kinh tế chính trị Mác - Lênin',            'PEC1008', 2, 'chung'),
  ('phi1002', 'Chủ nghĩa xã hội khoa học',                'PHI1002', 2, 'chung'),
  ('his1001', 'Lịch sử Đảng Cộng sản Việt Nam',           'HIS1001', 2, 'chung'),
  ('pol1001', 'Tư tưởng Hồ Chí Minh',                     'POL1001', 2, 'chung'),
  ('thl1057', 'Nhà nước và pháp luật đại cương',           'THL1057', 2, 'chung'),
  ('hus1011', 'Tin học cơ sở',                             'HUS1011', 3, 'chung'),
  ('hus1012', 'Kỹ năng bổ trợ',                           'HUS1012', 3, 'chung'),
  ('cme1000', 'Giáo dục quốc phòng - an ninh',             'CME1000', 8, 'chung'),
  ('pes1000', 'Giáo dục thể chất',                         'PES1000', 4, 'chung'),
  ('flf1107', 'Tiếng Anh B1',                              'FLF1107', 5, 'chung'),
  ('flf1207', 'Tiếng Nga B1',                              'FLF1207', 5, 'chung'),
  ('flf1307', 'Tiếng Pháp B1',                             'FLF1307', 5, 'chung'),
  ('flf1407', 'Tiếng Trung Quốc B1',                       'FLF1407', 5, 'chung'),
  ('flf1507', 'Tiếng Đức B1',                              'FLF1507', 5, 'chung'),
  ('flf1607', 'Tiếng Nhật Bản B1',                         'FLF1607', 5, 'chung'),
  ('flf1707', 'Tiếng Hàn Quốc B1',                         'FLF1707', 5, 'chung'),
  ('flf1108', 'Tiếng Anh B2',                              'FLF1108', 5, 'chung'),
  ('flf1208', 'Tiếng Nga B2',                              'FLF1208', 5, 'chung'),
  ('flf1308', 'Tiếng Pháp B2',                             'FLF1308', 5, 'chung'),
  ('flf1408', 'Tiếng Trung Quốc B2',                       'FLF1408', 5, 'chung'),
  ('flf1508', 'Tiếng Đức B2',                              'FLF1508', 5, 'chung'),
  ('flf1608', 'Tiếng Nhật Bản B2',                         'FLF1608', 5, 'chung'),
  ('flf1708', 'Tiếng Hàn Quốc B2',                         'FLF1708', 5, 'chung'),
  ('hus1021', 'Khoa học Trái Đất và sự sống',              'HUS1021', 3, 'chung'),
  ('hus1022', 'Nhập môn Internet kết nối vạn vật',         'HUS1022', 2, 'chung'),
  ('hus1023', 'Nhập môn phân tích dữ liệu',                'HUS1023', 2, 'chung'),
  ('hus1024', 'Nhập môn Robotic',                          'HUS1024', 3, 'chung'),
  ('his1056', 'Cơ sở văn hóa Việt Nam',                    'HIS1056', 3, 'chung'),
  ('phy1066', 'Cơ sở vật lý hiện đại',                     'PHY1066', 4, 'chung')
ON CONFLICT DO NOTHING;

-- ── Bước 4: MAT1xxx ────────────────────────────────────────────────────────────
INSERT INTO courses (id, name, code, credits, faculty_id) VALUES
  ('mat1076',  'Cơ học lý thuyết',                              'MAT1076',  3, 'toan-co-tin'),
  ('mat1201',  'Phương pháp nghiên cứu khoa học (Toán Tin)',     'MAT1201',  3, 'toan-co-tin'),
  ('mat1202',  'Lập trình hướng đối tượng',                     'MAT1202',  3, 'toan-co-tin'),
  ('mat1203',  'Phân tích và thiết kế hệ thống thông tin',      'MAT1203',  4, 'toan-co-tin'),
  ('mat1204',  'Phương pháp nghiên cứu khoa học (KHMT/KHDL)',    'MAT1204',  3, 'toan-co-tin'),
  ('mat1205e', 'Tiếng Anh chuyên ngành khoa học máy tính',      'MAT1205E', 2, 'toan-co-tin'),
  ('mat1206e', 'Nhập môn Trí tuệ nhân tạo',                     'MAT1206E', 3, 'toan-co-tin'),
  ('mat1207',  'Công nghệ phần mềm',                            'MAT1207',  3, 'toan-co-tin'),
  ('mat1208',  'Xây dựng hệ thống nhúng',                       'MAT1208',  2, 'toan-co-tin'),
  ('mat1209',  'Tự động hóa',                                   'MAT1209',  2, 'toan-co-tin')
ON CONFLICT DO NOTHING;

-- ── Bước 5: MAT2xxx ────────────────────────────────────────────────────────────
INSERT INTO courses (id, name, code, credits, faculty_id) VALUES
  ('mat2034',  'Giải tích số',                                  'MAT2034',  3, 'toan-co-tin'),
  ('mat2300',  'Đại số tuyến tính 1',                           'MAT2300',  4, 'toan-co-tin'),
  ('mat2301',  'Đại số tuyến tính 2',                           'MAT2301',  4, 'toan-co-tin'),
  ('mat2302',  'Giải tích 1',                                   'MAT2302',  5, 'toan-co-tin'),
  ('mat2303',  'Giải tích 2',                                   'MAT2303',  5, 'toan-co-tin'),
  ('mat2304',  'Giải tích 3',                                   'MAT2304',  4, 'toan-co-tin'),
  ('mat2306',  'Phương trình đạo hàm riêng 1',                  'MAT2306',  3, 'toan-co-tin'),
  ('mat2307',  'Giải tích số 1',                                'MAT2307',  4, 'toan-co-tin'),
  ('mat2308',  'Xác suất 1',                                    'MAT2308',  3, 'toan-co-tin'),
  ('mat2310',  'Hình học giải tích',                            'MAT2310',  2, 'toan-co-tin'),
  ('mat2311',  'Thống kê ứng dụng (Toán học)',                  'MAT2311',  4, 'toan-co-tin'),
  ('mat2313',  'Phương trình đạo hàm riêng 1 (TN)',             'MAT2313',  4, 'toan-co-tin'),
  ('mat2314',  'Phương trình vi phân (Toán Tin/Toán học)',       'MAT2314',  4, 'toan-co-tin'),
  ('mat2315',  'Phương pháp nghiên cứu khoa học (Toán học)',     'MAT2315',  3, 'toan-co-tin'),
  ('mat2316',  'Lập trình C/C++',                               'MAT2316',  3, 'toan-co-tin'),
  ('mat2318',  'Lập trình Python',                              'MAT2318',  3, 'toan-co-tin'),
  ('mat2319',  'Lập trình Julia',                               'MAT2319',  3, 'toan-co-tin'),
  ('mat2320',  'Đại số tuyến tính 1 (TN)',                      'MAT2320',  5, 'toan-co-tin'),
  ('mat2321',  'Đại số tuyến tính 2 (TN)',                      'MAT2321',  5, 'toan-co-tin'),
  ('mat2322',  'Giải tích 3 (TN)',                              'MAT2322',  5, 'toan-co-tin'),
  ('mat2323',  'Xác suất - Thống kê',                           'MAT2323',  4, 'toan-co-tin'),
  ('mat2400',  'Đại số tuyến tính',                             'MAT2400',  5, 'toan-co-tin'),
  ('mat2403',  'Phương trình vi phân (KHMT/KHDL)',               'MAT2403',  3, 'toan-co-tin'),
  ('mat2404',  'Giải tích số (Toán Tin)',                        'MAT2404',  4, 'toan-co-tin'),
  ('mat2405',  'Xác suất (Toán Tin)',                            'MAT2405',  3, 'toan-co-tin'),
  ('mat2406',  'Thống kê ứng dụng (Toán Tin)',                   'MAT2406',  4, 'toan-co-tin'),
  ('mat2407',  'Tối ưu hóa',                                    'MAT2407',  3, 'toan-co-tin'),
  ('mat2501',  'Giải tích 1 (KHMT/KHDL)',                        'MAT2501',  4, 'toan-co-tin'),
  ('mat2502',  'Giải tích 2 (KHMT/KHDL)',                        'MAT2502',  4, 'toan-co-tin'),
  ('mat2503',  'Giải tích 3 (KHMT/KHDL)',                        'MAT2503',  2, 'toan-co-tin'),
  ('mat2505',  'Lập trình cơ bản',                              'MAT2505',  3, 'toan-co-tin')
ON CONFLICT DO NOTHING;

-- ── Bước 6: MAT3xxx — Toán lý thuyết & Toán ứng dụng ─────────────────────────
INSERT INTO courses (id, name, code, credits, faculty_id) VALUES
  ('mat3101',  'Hệ động lực',                                   'MAT3101',  3, 'toan-co-tin'),
  ('mat3300',  'Đại số đại cương',                              'MAT3300',  4, 'toan-co-tin'),
  ('mat3301',  'Giải tích hàm',                                 'MAT3301',  3, 'toan-co-tin'),
  ('mat3302',  'Toán rời rạc (Toán học)',                        'MAT3302',  4, 'toan-co-tin'),
  ('mat3304',  'Thực hành tính toán',                           'MAT3304',  2, 'toan-co-tin'),
  ('mat3305',  'Tôpô đại cương',                                'MAT3305',  3, 'toan-co-tin'),
  ('mat3306',  'Cơ sở hình học vi phân',                        'MAT3306',  3, 'toan-co-tin'),
  ('mat3307',  'Lý thuyết độ đo và tích phân',                  'MAT3307',  3, 'toan-co-tin'),
  ('mat3310',  'Cơ sở tôpô đại số',                            'MAT3310',  3, 'toan-co-tin'),
  ('mat3311',  'Lý thuyết nhóm và biểu diễn nhóm',              'MAT3311',  3, 'toan-co-tin'),
  ('mat3313',  'Lý thuyết số',                                  'MAT3313',  3, 'toan-co-tin'),
  ('mat3316',  'Giải tích phổ toán tử',                         'MAT3316',  3, 'toan-co-tin'),
  ('mat3317',  'Phương trình đạo hàm riêng 2',                  'MAT3317',  3, 'toan-co-tin'),
  ('mat3318',  'Giải tích trên đa tạp',                         'MAT3318',  3, 'toan-co-tin'),
  ('mat3321',  'Quá trình ngẫu nhiên',                          'MAT3321',  3, 'toan-co-tin'),
  ('mat3322',  'Xác suất 2',                                    'MAT3322',  3, 'toan-co-tin'),
  ('mat3323',  'Tối ưu rời rạc',                                'MAT3323',  3, 'toan-co-tin'),
  ('mat3324',  'Tổ hợp',                                        'MAT3324',  3, 'toan-co-tin'),
  ('mat3325',  'Lịch sử Toán học',                              'MAT3325',  3, 'toan-co-tin'),
  ('mat3326',  'Xêmina Toán lý thuyết',                         'MAT3326',  3, 'toan-co-tin'),
  ('mat3327',  'Điều khiển tối ưu',                             'MAT3327',  3, 'toan-co-tin'),
  ('mat3329',  'Giải tích số 2',                                'MAT3329',  3, 'toan-co-tin'),
  ('mat3333',  'Các mô hình toán ứng dụng 1',                   'MAT3333',  3, 'toan-co-tin'),
  ('mat3334',  'Các mô hình toán ứng dụng 2',                   'MAT3334',  3, 'toan-co-tin'),
  ('mat3335',  'Đại số máy tính',                               'MAT3335',  3, 'toan-co-tin'),
  ('mat3337',  'Xêmina Toán ứng dụng',                          'MAT3337',  3, 'toan-co-tin'),
  ('mat3339',  'Đại số tuyến tính 3',                           'MAT3339',  3, 'toan-co-tin'),
  ('mat3340',  'Giải tích hàm (TN)',                            'MAT3340',  4, 'toan-co-tin'),
  ('mat3341',  'Giải tích điều hòa',                            'MAT3341',  3, 'toan-co-tin'),
  ('mat3344',  'Giải tích phức',                                'MAT3344',  4, 'toan-co-tin'),
  ('mat3345',  'Lý thuyết ổn định của phương trình vi phân',    'MAT3345',  3, 'toan-co-tin'),
  ('mat3347',  'Lý thuyết Galois',                              'MAT3347',  4, 'toan-co-tin'),
  ('mat3360',  'Tối ưu hóa nâng cao',                           'MAT3360',  3, 'toan-co-tin'),
  ('mat3363',  'Xêmina 1',                                      'MAT3363',  2, 'toan-co-tin'),
  ('mat3364',  'Xêmina 2',                                      'MAT3364',  2, 'toan-co-tin'),
  ('mat3367',  'Đại số ứng dụng',                               'MAT3367',  3, 'toan-co-tin'),
  ('mat3368',  'Thuật toán ngẫu nhiên',                         'MAT3368',  3, 'toan-co-tin'),
  ('mat3369',  'Giải tích số nâng cao',                         'MAT3369',  3, 'toan-co-tin'),
  ('mat3370',  'Thống kê Bayes',                                'MAT3370',  3, 'toan-co-tin')
ON CONFLICT DO NOTHING;

-- ── Bước 7: MAT3xxx — Cơ học ──────────────────────────────────────────────────
INSERT INTO courses (id, name, code, credits, faculty_id) VALUES
  ('mat3361',  'Cơ học lý thuyết nâng cao',                     'MAT3361',  3, 'toan-co-tin'),
  ('mat3362',  'Một số vấn đề chọn lọc trong Cơ học',           'MAT3362',  3, 'toan-co-tin'),
  ('mat3396',  'Sức bền vật liệu',                              'MAT3396',  3, 'toan-co-tin'),
  ('mat3401',  'Phép tính biến phân',                           'MAT3401',  3, 'toan-co-tin'),
  ('mat3406',  'Lý thuyết dao động',                            'MAT3406',  3, 'toan-co-tin'),
  ('mat3407',  'Lý thuyết đàn hồi',                             'MAT3407',  3, 'toan-co-tin'),
  ('mat3408',  'Cơ học chất lỏng',                              'MAT3408',  3, 'toan-co-tin'),
  ('mat3411',  'Phương pháp phần tử hữu hạn',                   'MAT3411',  3, 'toan-co-tin'),
  ('mat3412',  'Lý thuyết dẻo',                                 'MAT3412',  3, 'toan-co-tin'),
  ('mat3413',  'Cơ học giải tích',                              'MAT3413',  3, 'toan-co-tin'),
  ('mat3415',  'Cơ học vật liệu composite',                     'MAT3415',  3, 'toan-co-tin'),
  ('mat3418',  'Phương pháp số trong cơ học',                   'MAT3418',  3, 'toan-co-tin'),
  ('mat3422',  'Lý thuyết tấm và vỏ mỏng',                     'MAT3422',  4, 'toan-co-tin'),
  ('mat3423',  'Cơ học môi trường liên tục',                    'MAT3423',  3, 'toan-co-tin')
ON CONFLICT DO NOTHING;

-- ── Bước 8: MAT3xxx — Tin học & Khoa học máy tính ─────────────────────────────
INSERT INTO courses (id, name, code, credits, faculty_id) VALUES
  ('mat3148',  'Tính toán song song',                           'MAT3148',  3, 'toan-co-tin'),
  ('mat3365',  'Phương trình đạo hàm riêng (Toán Tin)',          'MAT3365',  3, 'toan-co-tin'),
  ('mat3366',  'Hệ thống máy tính',                             'MAT3366',  3, 'toan-co-tin'),
  ('mat3371',  'Xây dựng phần mềm',                             'MAT3371',  3, 'toan-co-tin'),
  ('mat3373e', 'Nhập môn an toàn máy tính',                     'MAT3373E', 3, 'toan-co-tin'),
  ('mat3374',  'Thực tập thực tế phát triển phần mềm',          'MAT3374',  3, 'toan-co-tin'),
  ('mat3377',  'Một số vấn đề chọn lọc về Trí tuệ nhân tạo',   'MAT3377',  3, 'toan-co-tin'),
  ('mat3452',  'Phân tích thống kê nhiều chiều',                'MAT3452',  3, 'toan-co-tin'),
  ('mat3453',  'Phương pháp chọn mẫu dữ liệu',                  'MAT3453',  3, 'toan-co-tin'),
  ('mat3456',  'Logic ứng dụng',                                'MAT3456',  3, 'toan-co-tin'),
  ('mat3500',  'Toán rời rạc (KHMT/Toán Tin/KHDL)',              'MAT3500',  4, 'toan-co-tin'),
  ('mat3504',  'Thiết kế và đánh giá thuật toán (Toán Tin/KHDL)','MAT3504',  3, 'toan-co-tin'),
  ('mat3505',  'Kiến trúc máy tính',                            'MAT3505',  3, 'toan-co-tin'),
  ('mat3506',  'Mạng máy tính',                                 'MAT3506',  3, 'toan-co-tin'),
  ('mat3507',  'Cơ sở dữ liệu',                                 'MAT3507',  4, 'toan-co-tin'),
  ('mat3508',  'Nhập môn trí tuệ nhân tạo',                     'MAT3508',  3, 'toan-co-tin'),
  ('mat3509',  'Ngôn ngữ hình thức và ôtômat (Toán Tin)',        'MAT3509',  3, 'toan-co-tin'),
  ('mat3514',  'Cấu trúc dữ liệu và thuật toán',                'MAT3514',  4, 'toan-co-tin'),
  ('mat3519',  'Ngôn ngữ lập trình thứ hai',                    'MAT3519',  2, 'toan-co-tin'),
  ('mat3525',  'Thực hành tính toán (Toán Tin)',                 'MAT3525',  2, 'toan-co-tin'),
  ('mat3531',  'Tính toán phân tán',                            'MAT3531',  3, 'toan-co-tin'),
  ('mat3533',  'Học máy',                                       'MAT3533',  3, 'toan-co-tin'),
  ('mat3534',  'Khai phá dữ liệu',                              'MAT3534',  3, 'toan-co-tin'),
  ('mat3535',  'Tìm kiếm thông tin',                            'MAT3535',  3, 'toan-co-tin'),
  ('mat3538',  'Các hệ thống tri thức',                         'MAT3538',  3, 'toan-co-tin'),
  ('mat3539',  'Mật mã và an toàn dữ liệu',                     'MAT3539',  3, 'toan-co-tin'),
  ('mat3541e', 'Nguyên lí các ngôn ngữ lập trình',              'MAT3541E', 3, 'toan-co-tin'),
  ('mat3542',  'Phát triển ứng dụng web',                       'MAT3542',  3, 'toan-co-tin'),
  ('mat3545',  'Lý thuyết tính toán',                           'MAT3545',  3, 'toan-co-tin'),
  ('mat3550e', 'Nguyên lí hệ điều hành',                        'MAT3550E', 3, 'toan-co-tin'),
  ('mat3552e', 'Thiết kế và đánh giá thuật toán (EN)',           'MAT3552E', 3, 'toan-co-tin'),
  ('mat3554e', 'Ngôn ngữ hình thức và ôtômat (EN)',              'MAT3554E', 3, 'toan-co-tin'),
  ('mat3557',  'Môi trường lập trình Linux',                    'MAT3557',  2, 'toan-co-tin'),
  ('mat3558',  'Lập trình mobile',                              'MAT3558',  2, 'toan-co-tin'),
  ('mat3559',  'Thực tập chuyên ngành (Toán học)',               'MAT3559',  3, 'toan-co-tin'),
  ('mat3560',  'Phát triển phần mềm trò chơi',                  'MAT3560',  2, 'toan-co-tin'),
  ('mat3561',  'Xử lí ngôn ngữ tự nhiên và ứng dụng',           'MAT3561',  3, 'toan-co-tin'),
  ('mat3561e', 'Xử lí ngôn ngữ tự nhiên và ứng dụng (EN)',      'MAT3561E', 3, 'toan-co-tin'),
  ('mat3562',  'Thị giác máy tính',                             'MAT3562',  3, 'toan-co-tin'),
  ('mat3562e', 'Thị giác máy tính (EN)',                         'MAT3562E', 3, 'toan-co-tin'),
  ('mat3563',  'Một số vấn đề chọn lọc về thị giác máy tính',   'MAT3563',  3, 'toan-co-tin'),
  ('mat3565',  'Nhập môn khai phá các tập dữ liệu lớn',         'MAT3565',  3, 'toan-co-tin')
ON CONFLICT DO NOTHING;

-- ── Bước 9: MAT3xxx — Khoa học dữ liệu ───────────────────────────────────────
INSERT INTO courses (id, name, code, credits, faculty_id) VALUES
  ('mat3359',  'Thực tập chuyên ngành (Toán học/Toán Tin)',      'MAT3359',  3, 'toan-co-tin'),
  ('mat3378',  'Quản trị dữ liệu lớn',                          'MAT3378',  3, 'toan-co-tin'),
  ('mat3379',  'Phân tích hồi quy và ứng dụng (KHDL)',           'MAT3379',  3, 'toan-co-tin'),
  ('mat3381',  'Thực tập thực tế về Khoa học dữ liệu',          'MAT3381',  3, 'toan-co-tin'),
  ('mat3383',  'Trực quan hóa thông tin',                       'MAT3383',  2, 'toan-co-tin'),
  ('mat3385',  'Cơ sở dữ liệu Web và hệ thống thông tin',       'MAT3385',  3, 'toan-co-tin'),
  ('mat3386',  'Phương pháp tính toán trong thống kê và KHDL',   'MAT3386',  3, 'toan-co-tin'),
  ('mat3387',  'Kĩ thuật lấy mẫu khảo sát',                     'MAT3387',  3, 'toan-co-tin'),
  ('mat3388',  'Phân tích chuỗi thời gian',                     'MAT3388',  3, 'toan-co-tin'),
  ('mat3389',  'Quy hoạch thực nghiệm',                         'MAT3389',  3, 'toan-co-tin'),
  ('mat3390',  'Nhập môn Tin sinh học',                         'MAT3390',  3, 'toan-co-tin'),
  ('mat3391',  'Hệ thống thông tin địa lí',                     'MAT3391',  3, 'toan-co-tin'),
  ('mat3392',  'Ứng dụng dữ liệu lớn trong quản lí rủi ro',     'MAT3392',  3, 'toan-co-tin'),
  ('mat3393',  'Khai thác dữ liệu trong Hóa học',               'MAT3393',  3, 'toan-co-tin'),
  ('mat3394',  'Mô hình toán sinh thái',                        'MAT3394',  3, 'toan-co-tin'),
  ('mat3395',  'Lý thuyết trò chơi',                            'MAT3395',  3, 'toan-co-tin'),
  ('mat3397',  'Một số vấn đề ứng dụng của khoa học dữ liệu',   'MAT3397',  4, 'toan-co-tin'),
  ('mat3398',  'Một số chủ đề trong mô hình hóa và PTDL',       'MAT3398',  3, 'toan-co-tin'),
  ('mat3399',  'Xử lí ngôn ngữ tự nhiên và học sâu',            'MAT3399',  3, 'toan-co-tin'),
  ('mat3409',  'Giải tích hàm ứng dụng (Toán Tin)',              'MAT3409',  3, 'toan-co-tin'),
  ('mat3583',  'Lập trình cho Khoa học dữ liệu',                'MAT3583',  2, 'toan-co-tin')
ON CONFLICT DO NOTHING;

-- ── Bước 10: MAT4xxx — Khóa luận ─────────────────────────────────────────────
INSERT INTO courses (id, name, code, credits, faculty_id) VALUES
  ('mat4070',  'Khóa luận tốt nghiệp (Toán học)',               'MAT4070',  7,  'toan-co-tin'),
  ('mat4071',  'Một số vấn đề chọn lọc trong Toán học',         'MAT4071',  3,  'toan-co-tin'),
  ('mat4072',  'Một số vấn đề chọn lọc trong tính toán KH',     'MAT4072',  4,  'toan-co-tin'),
  ('mat4074',  'Khóa luận tốt nghiệp (Toán học Tài năng)',      'MAT4074',  10, 'toan-co-tin'),
  ('mat4080',  'Khóa luận tốt nghiệp (Khoa học máy tính)',      'MAT4080',  7,  'toan-co-tin'),
  ('mat4082',  'Khóa luận tốt nghiệp (Toán Tin)',               'MAT4082',  7,  'toan-co-tin'),
  ('mat4083',  'Khóa luận tốt nghiệp (Khoa học dữ liệu)',       'MAT4083',  7,  'toan-co-tin')
ON CONFLICT DO NOTHING;

-- ── Bước 11: course_tags cho các môn vừa thêm ─────────────────────────────────
-- Khối chung
INSERT INTO course_tags (course_id, tag) VALUES
  ('phi1006','Đại cương'),('phi1006','Lý luận'),
  ('pec1008','Đại cương'),('pec1008','Lý luận'),
  ('phi1002','Đại cương'),('phi1002','Lý luận'),
  ('his1001','Đại cương'),('his1001','Lý luận'),
  ('pol1001','Đại cương'),('pol1001','Lý luận'),
  ('thl1057','Đại cương'),('thl1057','Lý luận'),
  ('hus1011','Đại cương'),('hus1011','Lập trình'),
  ('hus1012','Đại cương'),('hus1012','Kỹ năng'),
  ('cme1000','Đại cương'),('cme1000','Bắt buộc'),
  ('pes1000','Đại cương'),('pes1000','Thể chất'),
  ('flf1107','Đại cương'),('flf1107','Ngoại ngữ'),
  ('flf1207','Đại cương'),('flf1207','Ngoại ngữ'),
  ('flf1307','Đại cương'),('flf1307','Ngoại ngữ'),
  ('flf1407','Đại cương'),('flf1407','Ngoại ngữ'),
  ('flf1507','Đại cương'),('flf1507','Ngoại ngữ'),
  ('flf1607','Đại cương'),('flf1607','Ngoại ngữ'),
  ('flf1707','Đại cương'),('flf1707','Ngoại ngữ'),
  ('flf1108','Nâng cao'), ('flf1108','Ngoại ngữ'),
  ('flf1208','Nâng cao'), ('flf1208','Ngoại ngữ'),
  ('flf1308','Nâng cao'), ('flf1308','Ngoại ngữ'),
  ('flf1408','Nâng cao'), ('flf1408','Ngoại ngữ'),
  ('flf1508','Nâng cao'), ('flf1508','Ngoại ngữ'),
  ('flf1608','Nâng cao'), ('flf1608','Ngoại ngữ'),
  ('flf1708','Nâng cao'), ('flf1708','Ngoại ngữ'),
  ('hus1021','Đại cương'),('hus1021','Khoa học'),
  ('hus1022','Đại cương'),('hus1022','Lập trình'),
  ('hus1023','Đại cương'),('hus1023','Dữ liệu'),
  ('hus1024','Đại cương'),('hus1024','AI'),
  ('his1056','Đại cương'),('his1056','Khoa học'),
  ('phy1066','Cơ sở ngành'),('phy1066','Vật lý')
ON CONFLICT DO NOTHING;

-- MAT1xxx
INSERT INTO course_tags (course_id, tag) VALUES
  ('mat1076','Cơ sở ngành'),('mat1076','Cơ học'),
  ('mat1201','Cơ sở ngành'),('mat1201','NCKH'),
  ('mat1202','Cơ sở ngành'),('mat1202','Lập trình'),
  ('mat1203','Chuyên ngành'),('mat1203','Hệ thống'),
  ('mat1204','Cơ sở ngành'),('mat1204','NCKH'),
  ('mat1205e','Chuyên ngành'),('mat1205e','Ngoại ngữ'),
  ('mat1206e','Chuyên ngành'),('mat1206e','AI'),
  ('mat1207','Chuyên ngành'),('mat1207','Lập trình'),
  ('mat1208','Chuyên ngành'),('mat1208','Hệ thống'),
  ('mat1209','Chuyên ngành'),('mat1209','AI')
ON CONFLICT DO NOTHING;

-- MAT2xxx
INSERT INTO course_tags (course_id, tag) VALUES
  ('mat2034','Cơ sở ngành'),('mat2034','Tính toán'),
  ('mat2300','Cơ sở ngành'),('mat2300','Đại số'),
  ('mat2301','Cơ sở ngành'),('mat2301','Đại số'),
  ('mat2302','Cơ sở ngành'),('mat2302','Giải tích'),
  ('mat2303','Cơ sở ngành'),('mat2303','Giải tích'),
  ('mat2304','Cơ sở ngành'),('mat2304','Giải tích'),
  ('mat2306','Chuyên ngành'),('mat2306','Giải tích'),
  ('mat2307','Cơ sở ngành'),('mat2307','Tính toán'),
  ('mat2308','Cơ sở ngành'),('mat2308','Xác suất'),
  ('mat2310','Cơ sở ngành'),('mat2310','Hình học'),
  ('mat2311','Cơ sở ngành'),('mat2311','Thống kê'),
  ('mat2313','Chuyên ngành'),('mat2313','Giải tích'),
  ('mat2314','Cơ sở ngành'),('mat2314','Giải tích'),
  ('mat2315','Cơ sở ngành'),('mat2315','NCKH'),
  ('mat2316','Cơ sở ngành'),('mat2316','Lập trình'),
  ('mat2318','Cơ sở ngành'),('mat2318','Lập trình'),
  ('mat2319','Cơ sở ngành'),('mat2319','Lập trình'),
  ('mat2320','Cơ sở ngành'),('mat2320','Đại số'),
  ('mat2321','Cơ sở ngành'),('mat2321','Đại số'),
  ('mat2322','Cơ sở ngành'),('mat2322','Giải tích'),
  ('mat2323','Cơ sở ngành'),('mat2323','Xác suất'),
  ('mat2400','Cơ sở ngành'),('mat2400','Đại số'),
  ('mat2403','Cơ sở ngành'),('mat2403','Giải tích'),
  ('mat2404','Cơ sở ngành'),('mat2404','Tính toán'),
  ('mat2405','Cơ sở ngành'),('mat2405','Xác suất'),
  -- mat2406 skipped: code MAT2406 already assigned to existing course 'tk-ud'
  ('mat2407','Cơ sở ngành'),('mat2407','Tối ưu'),
  ('mat2501','Cơ sở ngành'),('mat2501','Giải tích'),
  ('mat2502','Cơ sở ngành'),('mat2502','Giải tích'),
  ('mat2503','Cơ sở ngành'),('mat2503','Giải tích'),
  ('mat2505','Cơ sở ngành'),('mat2505','Lập trình')
ON CONFLICT DO NOTHING;

-- MAT3xxx — Toán lý thuyết & ứng dụng
INSERT INTO course_tags (course_id, tag) VALUES
  ('mat3101','Chuyên ngành'),('mat3101','Giải tích'),
  ('mat3300','Chuyên ngành'),('mat3300','Đại số'),
  ('mat3301','Chuyên ngành'),('mat3301','Giải tích'),
  ('mat3302','Cơ sở ngành'), ('mat3302','Đại số'),
  ('mat3304','Cơ sở ngành'), ('mat3304','Tính toán'),
  ('mat3305','Chuyên ngành'),('mat3305','Tôpô'),
  ('mat3306','Chuyên ngành'),('mat3306','Hình học'),
  ('mat3307','Chuyên ngành'),('mat3307','Giải tích'),
  ('mat3310','Nâng cao'),    ('mat3310','Tôpô'),
  ('mat3311','Nâng cao'),    ('mat3311','Đại số'),
  ('mat3313','Nâng cao'),    ('mat3313','Đại số'),
  ('mat3316','Nâng cao'),    ('mat3316','Giải tích'),
  ('mat3317','Chuyên ngành'),('mat3317','Giải tích'),
  ('mat3318','Nâng cao'),    ('mat3318','Hình học'),
  ('mat3321','Chuyên ngành'),('mat3321','Xác suất'),
  ('mat3322','Chuyên ngành'),('mat3322','Xác suất'),
  ('mat3323','Chuyên ngành'),('mat3323','Tối ưu'),
  ('mat3324','Chuyên ngành'),('mat3324','Đại số'),
  ('mat3325','Chuyên ngành'),('mat3325','NCKH'),
  ('mat3326','Chuyên ngành'),('mat3326','NCKH'),
  ('mat3327','Chuyên ngành'),('mat3327','Tối ưu'),
  ('mat3329','Chuyên ngành'),('mat3329','Tính toán'),
  ('mat3333','Chuyên ngành'),('mat3333','Tính toán'),
  ('mat3334','Chuyên ngành'),('mat3334','Tính toán'),
  ('mat3335','Chuyên ngành'),('mat3335','Đại số'),
  ('mat3337','Chuyên ngành'),('mat3337','NCKH'),
  ('mat3339','Chuyên ngành'),('mat3339','Đại số'),
  ('mat3340','Nâng cao'),    ('mat3340','Giải tích'),
  ('mat3341','Nâng cao'),    ('mat3341','Giải tích'),
  ('mat3344','Chuyên ngành'),('mat3344','Giải tích'),
  ('mat3345','Chuyên ngành'),('mat3345','Giải tích'),
  ('mat3347','Nâng cao'),    ('mat3347','Đại số'),
  ('mat3360','Nâng cao'),    ('mat3360','Tối ưu'),
  ('mat3363','Nâng cao'),    ('mat3363','NCKH'),
  ('mat3364','Nâng cao'),    ('mat3364','NCKH'),
  ('mat3367','Chuyên ngành'),('mat3367','Đại số'),
  ('mat3368','Nâng cao'),    ('mat3368','Giải thuật'),
  ('mat3369','Nâng cao'),    ('mat3369','Tính toán'),
  ('mat3370','Chuyên ngành'),('mat3370','Thống kê')
ON CONFLICT DO NOTHING;

-- MAT3xxx — Cơ học
INSERT INTO course_tags (course_id, tag) VALUES
  ('mat3361','Chuyên ngành'),('mat3361','Cơ học'),
  ('mat3362','Nâng cao'),    ('mat3362','Cơ học'),
  ('mat3396','Chuyên ngành'),('mat3396','Cơ học'),
  ('mat3401','Chuyên ngành'),('mat3401','Giải tích'),
  ('mat3406','Chuyên ngành'),('mat3406','Cơ học'),
  ('mat3407','Chuyên ngành'),('mat3407','Cơ học'),
  ('mat3408','Chuyên ngành'),('mat3408','Cơ học'),
  ('mat3411','Chuyên ngành'),('mat3411','Cơ học'),
  ('mat3412','Nâng cao'),    ('mat3412','Cơ học'),
  ('mat3413','Chuyên ngành'),('mat3413','Cơ học'),
  ('mat3415','Nâng cao'),    ('mat3415','Cơ học'),
  ('mat3418','Chuyên ngành'),('mat3418','Cơ học'),
  ('mat3422','Nâng cao'),    ('mat3422','Cơ học'),
  ('mat3423','Chuyên ngành'),('mat3423','Cơ học')
ON CONFLICT DO NOTHING;

-- MAT3xxx — Tin học & KHMT
INSERT INTO course_tags (course_id, tag) VALUES
  ('mat3148','Chuyên ngành'),('mat3148','Lập trình'),
  ('mat3365','Chuyên ngành'),('mat3365','Giải tích'),
  ('mat3366','Cơ sở ngành'), ('mat3366','Hệ thống'),
  ('mat3371','Chuyên ngành'),('mat3371','Lập trình'),
  ('mat3373e','Chuyên ngành'),('mat3373e','Bảo mật'),
  ('mat3374','Chuyên ngành'),('mat3374','Thực tập'),
  ('mat3377','Nâng cao'),    ('mat3377','AI'),
  ('mat3452','Chuyên ngành'),('mat3452','Thống kê'),
  ('mat3453','Chuyên ngành'),('mat3453','Thống kê'),
  ('mat3456','Chuyên ngành'),('mat3456','Đại số'),
  ('mat3500','Cơ sở ngành'), ('mat3500','Đại số'),
  ('mat3504','Chuyên ngành'),('mat3504','Giải thuật'),
  ('mat3505','Cơ sở ngành'), ('mat3505','Hệ thống'),
  ('mat3506','Chuyên ngành'),('mat3506','Mạng'),
  ('mat3507','Chuyên ngành'),('mat3507','CSDL'),
  ('mat3508','Chuyên ngành'),('mat3508','AI'),
  ('mat3509','Chuyên ngành'),('mat3509','Đại số'),
  ('mat3514','Cơ sở ngành'), ('mat3514','Giải thuật'),
  ('mat3519','Chuyên ngành'),('mat3519','Lập trình'),
  ('mat3525','Cơ sở ngành'), ('mat3525','Tính toán'),
  ('mat3531','Chuyên ngành'),('mat3531','Hệ thống'),
  ('mat3533','Chuyên ngành'),('mat3533','AI'),
  ('mat3534','Chuyên ngành'),('mat3534','Dữ liệu'),
  ('mat3535','Chuyên ngành'),('mat3535','AI'),
  ('mat3538','Chuyên ngành'),('mat3538','AI'),
  ('mat3539','Chuyên ngành'),('mat3539','Bảo mật'),
  ('mat3541e','Chuyên ngành'),('mat3541e','Lập trình'),
  ('mat3542','Chuyên ngành'),('mat3542','Lập trình'),
  ('mat3545','Nâng cao'),    ('mat3545','Đại số'),
  ('mat3550e','Chuyên ngành'),('mat3550e','Hệ thống'),
  ('mat3552e','Chuyên ngành'),('mat3552e','Giải thuật'),
  ('mat3554e','Chuyên ngành'),('mat3554e','Đại số'),
  ('mat3557','Cơ sở ngành'), ('mat3557','Hệ thống'),
  ('mat3558','Chuyên ngành'),('mat3558','Lập trình'),
  ('mat3559','Chuyên ngành'),('mat3559','Thực tập'),
  ('mat3560','Chuyên ngành'),('mat3560','Lập trình'),
  ('mat3561','Chuyên ngành'),('mat3561','AI'),
  ('mat3561e','Chuyên ngành'),('mat3561e','AI'),
  ('mat3562','Chuyên ngành'),('mat3562','AI'),
  ('mat3562e','Chuyên ngành'),('mat3562e','AI'),
  ('mat3563','Nâng cao'),    ('mat3563','AI'),
  ('mat3565','Chuyên ngành'),('mat3565','Dữ liệu')
ON CONFLICT DO NOTHING;

-- MAT3xxx — KHDL
INSERT INTO course_tags (course_id, tag) VALUES
  ('mat3359','Chuyên ngành'),('mat3359','Thực tập'),
  ('mat3378','Chuyên ngành'),('mat3378','Dữ liệu'),
  ('mat3379','Chuyên ngành'),('mat3379','Thống kê'),
  ('mat3381','Chuyên ngành'),('mat3381','Thực tập'),
  ('mat3383','Chuyên ngành'),('mat3383','Dữ liệu'),
  ('mat3385','Chuyên ngành'),('mat3385','CSDL'),
  ('mat3386','Chuyên ngành'),('mat3386','Thống kê'),
  ('mat3387','Chuyên ngành'),('mat3387','Thống kê'),
  ('mat3388','Chuyên ngành'),('mat3388','Thống kê'),
  ('mat3389','Chuyên ngành'),('mat3389','Thống kê'),
  ('mat3390','Chuyên ngành'),('mat3390','Ứng dụng'),
  ('mat3391','Chuyên ngành'),('mat3391','Ứng dụng'),
  ('mat3392','Chuyên ngành'),('mat3392','Ứng dụng'),
  ('mat3393','Chuyên ngành'),('mat3393','Ứng dụng'),
  ('mat3394','Chuyên ngành'),('mat3394','Ứng dụng'),
  ('mat3395','Chuyên ngành'),('mat3395','Tối ưu'),
  ('mat3397','Nâng cao'),    ('mat3397','Dữ liệu'),
  ('mat3398','Nâng cao'),    ('mat3398','Dữ liệu'),
  ('mat3399','Nâng cao'),    ('mat3399','AI'),
  -- mat3409 skipped: code MAT3409 already assigned to existing course 'giaitich-pt'
  ('mat3583','Cơ sở ngành'), ('mat3583','Lập trình')
ON CONFLICT DO NOTHING;

-- MAT4xxx
INSERT INTO course_tags (course_id, tag) VALUES
  ('mat4070','Khóa luận'),('mat4070','NCKH'),
  ('mat4071','Nâng cao'), ('mat4071','NCKH'),
  ('mat4072','Nâng cao'), ('mat4072','Tính toán'),
  ('mat4074','Khóa luận'),('mat4074','NCKH'),
  ('mat4080','Khóa luận'),('mat4080','NCKH'),
  ('mat4082','Khóa luận'),('mat4082','NCKH'),
  ('mat4083','Khóa luận'),('mat4083','NCKH')
ON CONFLICT DO NOTHING;
