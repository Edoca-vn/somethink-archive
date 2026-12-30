-- ============================================================
-- Migration 002: Seed data
-- Converted from frontend/src/app/components/data.ts
-- Run AFTER 001_schema.sql
-- ============================================================


-- ------------------------------------------------------------
-- Faculties
-- ------------------------------------------------------------

INSERT INTO faculties (id, name, short_name, icon) VALUES
  ('toan-co-tin', 'Khoa Toán - Cơ - Tin học',       'Toán - Cơ - Tin', '∑'),
  ('vat-ly',      'Khoa Vật lý',                     'Vật lý',          '⚛'),
  ('hoa-hoc',     'Khoa Hóa học',                    'Hóa học',         '⚗'),
  ('sinh-hoc',    'Khoa Sinh học',                   'Sinh học',        '🧬'),
  ('tin-hoc',     'Khoa Công nghệ thông tin',         'CNTT',            '💻'),
  ('co-hoc',      'Khoa Cơ học kỹ thuật',            'Cơ học',          '⚙');


-- ------------------------------------------------------------
-- Courses
-- ------------------------------------------------------------

INSERT INTO courses (id, name, code, credits, faculty_id, description) VALUES
  -- Khoa Toán - Cơ - Tin (12 môn)
  ('gt1',          'Giải tích 1',                   'MAT1041', 4, 'toan-co-tin', 'Giới hạn, đạo hàm, tích phân một biến và ứng dụng'),
  ('gt2',          'Giải tích 2',                   'MAT1042', 4, 'toan-co-tin', 'Chuỗi số, chuỗi hàm, phương trình vi phân thường'),
  ('gt3',          'Giải tích 3',                   'MAT1043', 4, 'toan-co-tin', 'Tích phân bội, tích phân đường, tích phân mặt'),
  ('dstt',         'Đại số tuyến tính',             'MAT1044', 3, 'toan-co-tin', 'Ma trận, định thức, không gian vectơ, ánh xạ tuyến tính'),
  ('xstk',         'Xác suất thống kê',             'MAT1101', 3, 'toan-co-tin', 'Biến cố, xác suất, biến ngẫu nhiên, kiểm định giả thuyết'),
  ('ptvp',         'Phương trình vi phân',          'MAT2305', 3, 'toan-co-tin', 'PT vi phân thường, hệ PT vi phân, PT đạo hàm riêng'),
  ('cstht',        'Cơ sở toán học của tin học',    'MAT1501', 3, 'toan-co-tin', 'Lý thuyết tập hợp, đồ thị, logic mệnh đề và vị từ'),
  ('giaitich-pt',  'Giải tích hàm',                 'MAT3401', 3, 'toan-co-tin', 'Không gian Banach, Hilbert, toán tử tuyến tính bị chặn'),
  ('hinh-hoc',     'Hình học vi phân',              'MAT2201', 3, 'toan-co-tin', 'Đường cong và mặt cong trong không gian Euclid'),
  ('topo',         'Tôpô đại cương',                'MAT3501', 3, 'toan-co-tin', 'Không gian tôpô, liên thông, compắc, phân ly'),
  ('so-hoc',       'Lý thuyết số',                  'MAT2601', 3, 'toan-co-tin', 'Số nguyên tố, đồng dư, hàm số học, phân tích'),
  ('giai-tich-so', 'Giải tích số',                  'MAT2701', 3, 'toan-co-tin', 'Sai số, nội suy, tích phân số, phương trình phi tuyến'),

  -- Khoa Vật lý (3/9 môn — cần bổ sung thêm)
  ('vl1',          'Vật lý đại cương 1',            'PHY1101', 4, 'vat-ly', 'Cơ học chất điểm, cơ học vật rắn, dao động'),
  ('vl2',          'Vật lý đại cương 2',            'PHY1102', 4, 'vat-ly', 'Điện từ học, quang học, vật lý lượng tử cơ bản'),
  ('co-luong-tu',  'Cơ học lượng tử',               'PHY3201', 4, 'vat-ly', 'Hàm sóng, phương trình Schrödinger, giếng thế năng'),

  -- Khoa CNTT (2/10 môn — cần bổ sung thêm)
  ('ltcb',         'Lập trình cơ bản',              'INT1005', 4, 'tin-hoc', 'Ngôn ngữ C/C++, cấu trúc điều khiển, hàm, con trỏ'),
  ('ctdl',         'Cấu trúc dữ liệu & giải thuật', 'INT2210', 4, 'tin-hoc', 'Danh sách, ngăn xếp, hàng đợi, cây, đồ thị, sắp xếp');

-- TODO: bổ sung các môn còn thiếu:
--   vat-ly:   6 môn (PHY2xxx, PHY3xxx...)
--   tin-hoc:  8 môn (INT2xxx, INT3xxx...)
--   hoa-hoc:  7 môn
--   sinh-hoc: 6 môn
--   co-hoc:   5 môn


-- ------------------------------------------------------------
-- Course tags
-- ------------------------------------------------------------

INSERT INTO course_tags (course_id, tag) VALUES
  -- toan-co-tin
  ('gt1',          'Giải tích'),  ('gt1',          'Đại cương'),
  ('gt2',          'Giải tích'),  ('gt2',          'Đại cương'),
  ('gt3',          'Giải tích'),  ('gt3',          'Nâng cao'),
  ('dstt',         'Đại số'),     ('dstt',         'Đại cương'),
  ('xstk',         'Thống kê'),   ('xstk',         'Đại cương'),
  ('ptvp',         'Giải tích'),  ('ptvp',         'Chuyên ngành'),
  ('cstht',        'Toán rời rạc'), ('cstht',      'CNTT'),
  ('giaitich-pt',  'Nâng cao'),   ('giaitich-pt',  'Chuyên ngành'),
  ('hinh-hoc',     'Hình học'),   ('hinh-hoc',     'Chuyên ngành'),
  ('topo',         'Nâng cao'),   ('topo',         'Chuyên ngành'),
  ('so-hoc',       'Đại số'),     ('so-hoc',       'Chuyên ngành'),
  ('giai-tich-so', 'Tính toán'),  ('giai-tich-so', 'Chuyên ngành'),

  -- vat-ly
  ('vl1',          'Cơ học'),     ('vl1',          'Đại cương'),
  ('vl2',          'Điện từ'),    ('vl2',          'Đại cương'),
  ('co-luong-tu',  'Nâng cao'),   ('co-luong-tu',  'Chuyên ngành'),

  -- tin-hoc
  ('ltcb',         'Lập trình'),  ('ltcb',         'Đại cương'),
  ('ctdl',         'Giải thuật'), ('ctdl',         'Chuyên ngành');
