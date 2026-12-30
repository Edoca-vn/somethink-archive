-- Migration 005: Replace toan-co-tin courses to match folder structure

-- Step 1: Remove courses no longer in the list
-- (course_tags cascade automatically via ON DELETE CASCADE)
DELETE FROM courses WHERE id IN ('cstht', 'hinh-hoc', 'ltcb', 'so-hoc', 'topo');

-- Step 2: Update names/descriptions on kept courses
UPDATE courses SET
  name        = 'Cấu trúc dữ liệu & Thuật toán',
  description = 'Danh sách, ngăn xếp, hàng đợi, cây, đồ thị, các thuật toán sắp xếp và tìm kiếm'
WHERE id = 'ctdl';

UPDATE courses SET
  name        = 'Giải tích hàm ứng dụng',
  description = 'Không gian Banach, Hilbert, toán tử tuyến tính bị chặn và ứng dụng'
WHERE id = 'giaitich-pt';

-- Step 3: Insert 6 new courses (ON CONFLICT DO NOTHING: seed may have inserted these already)
INSERT INTO courses (id, name, code, credits, faculty_id, description) VALUES
  ('mat-ma',    'Mật mã và an toàn dữ liệu',     'INT3601', 3, 'toan-co-tin',
    'Mã hóa đối xứng, bất đối xứng, chữ ký số, giao thức bảo mật'),
  ('nm-ptdl',   'Nhập môn phân tích dữ liệu',     'INT2601', 3, 'toan-co-tin',
    'Thống kê mô tả, trực quan hóa, tiền xử lý dữ liệu và mô hình cơ bản'),
  ('pt-hoiquy', 'Phân tích hồi quy và ứng dụng',  'MAT2401', 3, 'toan-co-tin',
    'Hồi quy tuyến tính, đa biến, phi tuyến, kiểm định mô hình và dự báo'),
  ('tk-ud',     'Thống kê ứng dụng',              'MAT3101', 3, 'toan-co-tin',
    'Kiểm định giả thuyết, phân tích phương sai, thống kê phi tham số'),
  ('toi-uu',    'Tối ưu hóa',                     'MAT3601', 3, 'toan-co-tin',
    'Quy hoạch tuyến tính, phi tuyến, phương pháp gradient và ứng dụng thực tế'),
  ('dk-toiuu',  'Điều khiển tối ưu',              'MAT4101', 3, 'toan-co-tin',
    'Nguyên lý cực đại Pontryagin, lập trình động Bellman, bài toán điều khiển tối ưu')
ON CONFLICT (id) DO NOTHING;

-- Step 4: Refresh tags for all toan-co-tin courses
DELETE FROM course_tags WHERE course_id IN (
  'ctdl','dstt','giai-tich-so','giaitich-pt','gt1','gt2','gt3','ptvp','xstk',
  'mat-ma','nm-ptdl','pt-hoiquy','tk-ud','toi-uu','dk-toiuu'
);

INSERT INTO course_tags (course_id, tag) VALUES
  ('gt1',        'Đại cương'),  ('gt1',        'Giải tích'),
  ('gt2',        'Đại cương'),  ('gt2',        'Giải tích'),
  ('gt3',        'Giải tích'),  ('gt3',        'Nâng cao'),
  ('dstt',       'Đại cương'),  ('dstt',       'Đại số'),
  ('xstk',       'Đại cương'),  ('xstk',       'Xác suất'),
  ('ptvp',       'Chuyên ngành'),('ptvp',      'Giải tích'),
  ('giai-tich-so','Chuyên ngành'),('giai-tich-so','Tính toán'),
  ('giaitich-pt','Chuyên ngành'),('giaitich-pt','Nâng cao'),
  ('ctdl',       'Chuyên ngành'),('ctdl',      'Giải thuật'),
  ('mat-ma',     'Chuyên ngành'),('mat-ma',    'Bảo mật'),
  ('nm-ptdl',    'Chuyên ngành'),('nm-ptdl',   'Dữ liệu'),
  ('pt-hoiquy',  'Chuyên ngành'),('pt-hoiquy', 'Thống kê'),
  ('tk-ud',      'Chuyên ngành'),('tk-ud',     'Thống kê'),
  ('toi-uu',     'Chuyên ngành'),('toi-uu',    'Nâng cao'),
  ('dk-toiuu',   'Chuyên ngành'),('dk-toiuu',  'Nâng cao');
