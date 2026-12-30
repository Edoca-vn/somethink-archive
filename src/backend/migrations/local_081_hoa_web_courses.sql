-- Migration 081: Nạp môn học khoa Hóa học (đơn vị hoa-web, 3 ngành) + ngành + nhóm dùng chung tài liệu
-- ĐƯỢC SINH TỰ ĐỘNG bởi curriculum/catalog/gen_catalog.py từ curriculum/catalog/hoa-web/KCT_hoa_web_v2.md.
-- Đừng sửa tay: sửa decisions.py hoặc hoa-web/config.py rồi chạy lại merge + sql. Muốn đổi dữ liệu đã áp DB
-- thì tạo migration số mới (migrate.py chạy mỗi file 1 lần).

-- (a) Không thêm ngành: các ngành của khoa hoa-hoc đã có.

-- (b) 19 môn mới, id = mã viết thường. Mã nhiều đơn vị và mã khối chung: mọi đơn vị chèn cùng một
-- dòng (ON CONFLICT DO NOTHING), nên thứ tự áp migration không đổi kết quả.
INSERT INTO courses (id, name, code, credits, faculty_id) VALUES
  ('che1077e', 'Hóa học vô cơ 1 (Hóa học)', 'CHE1077E', 3, 'hoa-hoc'),
  ('che1082e', 'Cơ sở hóa học phân tích (Hóa học)', 'CHE1082E', 3, 'hoa-hoc'),
  ('che1088e', 'Các phương pháp phân tích hiện đại (Hóa học)', 'CHE1088E', 3, 'hoa-hoc'),
  ('che1091e', 'Hóa kỹ thuật (Hóa học)', 'CHE1091E', 3, 'hoa-hoc'),
  ('che1132', 'Hóa học đại cương 2 (Hóa học, CNKT Hóa học, Hóa dược)', 'CHE1132', 4, 'hoa-hoc'),
  ('che1201', 'Các chương chọn lọc trong Kỹ thuật tách chất', 'CHE1201', 3, 'hoa-hoc'),
  ('che1202', 'Ứng dụng và tính toán trong thủy khí', 'CHE1202', 2, 'hoa-hoc'),
  ('che1203', 'Các chương chọn lọc trong Truyền nhiệt và Chuyển khối', 'CHE1203', 2, 'hoa-hoc'),
  ('che1204', 'Các chương chọn lọc trong kỹ thuật phản ứng Hóa học', 'CHE1204', 3, 'hoa-hoc'),
  ('che1205', 'Các phương pháp đánh giá đặc trưng vật liệu', 'CHE1205', 2, 'hoa-hoc'),
  ('che1206', 'Thực tập các phương pháp phân tích chỉ tiêu chất lượng môi trường', 'CHE1206', 2, 'hoa-hoc'),
  ('che1207', 'Phương pháp nghiên cứu và xử lý số liệu trong Hóa môi trường', 'CHE1207', 3, 'hoa-hoc'),
  ('che1208', 'Xêmina các hướng nghiên cứu chọn lọc trong Hóa môi trường', 'CHE1208', 3, 'hoa-hoc'),
  ('che1209', 'Hóa học quá trình chuyển hóa sinh khối', 'CHE1209', 3, 'hoa-hoc'),
  ('che1210', 'Các chương chọn lọc trong xúc tác công nghiệp', 'CHE1210', 3, 'hoa-hoc'),
  ('che1211', 'Nhiên liệu sạch', 'CHE1211', 2, 'hoa-hoc'),
  ('che1212', 'Các chương chọn lọc trong công nghệ Hóa dầu', 'CHE1212', 2, 'hoa-hoc'),
  ('che2058e', 'Hóa dược đại cương (Hóa dược)', 'CHE2058E', 3, 'hoa-hoc'),
  ('che3314', 'Bào chế', 'CHE3314', 2, 'hoa-hoc')
ON CONFLICT DO NOTHING;

-- (c) Ngành của môn. JOIN theo courses.code: mã đã có cũng được gán ngành.
INSERT INTO course_majors (course_id, major)
SELECT c.id, v.major
FROM (VALUES
  ('CHE1077E','HH'),
  ('CHE1082E','HH'),
  ('CHE1088E','HH'),
  ('CHE1091E','HH'),
  ('CHE1132','HH'), ('CHE1132','CNHH'), ('CHE1132','HD'),
  ('CHE1201','CNHH'),
  ('CHE1202','CNHH'),
  ('CHE1203','CNHH'),
  ('CHE1204','CNHH'),
  ('CHE1205','CNHH'),
  ('CHE1206','CNHH'),
  ('CHE1207','CNHH'),
  ('CHE1208','CNHH'),
  ('CHE1209','CNHH'),
  ('CHE1210','CNHH'),
  ('CHE1211','CNHH'),
  ('CHE1212','CNHH'),
  ('CHE2058E','HD'),
  ('CHE3314','HD')
) AS v(code, major)
JOIN courses c ON c.code = v.code
ON CONFLICT DO NOTHING;

-- (d) Nhóm dùng chung tài liệu, dò theo MÃ. Nhóm có sẵn chỉ nhận thêm thành viên.
UPDATE courses SET sync_group = 'g-hoa-cac-phuong-phap-phan-tich-hien-dai' WHERE code IN ('CHE1088', 'CHE1088E');  -- Các phương pháp phân tích hiện đại
UPDATE courses SET sync_group = 'g-hoa-co-so-hoa-hoc-phan-tich' WHERE code IN ('CHE1082', 'CHE1082E', 'CHE2116', 'CHE2116E');  -- Cơ sở hóa học phân tích
UPDATE courses SET sync_group = 'g-hoa-hoa-duoc-dai-cuong' WHERE code IN ('CHE2058', 'CHE2058E');  -- Hóa dược đại cương
UPDATE courses SET sync_group = 'g-hoa-hoa-hoc-dai-cuong-2' WHERE code IN ('CHE1052', 'CHE1095E', 'CHE1132');  -- Hóa học đại cương 2
UPDATE courses SET sync_group = 'g-hoa-hoa-hoc-vo-co-1' WHERE code IN ('CHE1077', 'CHE1077E');  -- Hóa học vô cơ 1
UPDATE courses SET sync_group = 'g-hoa-hoa-ky-thuat' WHERE code IN ('CHE1091', 'CHE1091E', 'CHE2120', 'CHE2120E');  -- Hóa kỹ thuật

-- (e) document_chunks.course_id lưu khóa COALESCE(sync_group, id) từ lúc chunk: môn có thể đã có
-- tài liệu (mã có sẵn, hoặc mã nhiều đơn vị/khối chung do migration khác chèn trước) vừa vào nhóm thì
-- đổi khóa, nên đoạn đã chunk phải đi theo. Chạy lại vẫn an toàn.
UPDATE document_chunks dc SET course_id = c.sync_group
FROM courses c
WHERE dc.course_id = c.id AND c.sync_group IS NOT NULL;
