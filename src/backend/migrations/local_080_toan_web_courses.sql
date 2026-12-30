-- Migration 080: Nạp môn học khoa Toán - Cơ - Tin học (đơn vị toan-web, 4 ngành) + ngành + nhóm dùng chung tài liệu
-- ĐƯỢC SINH TỰ ĐỘNG bởi curriculum/catalog/gen_catalog.py từ curriculum/catalog/toan-web/KCT_toan_web_v2.md.
-- Đừng sửa tay: sửa decisions.py hoặc toan-web/config.py rồi chạy lại merge + sql. Muốn đổi dữ liệu đã áp DB
-- thì tạo migration số mới (migrate.py chạy mỗi file 1 lần).

-- (a) Không thêm ngành: các ngành của khoa toan-co-tin đã có.

-- (b) 1 môn mới, id = mã viết thường. Mã nhiều đơn vị và mã khối chung: mọi đơn vị chèn cùng một
-- dòng (ON CONFLICT DO NOTHING), nên thứ tự áp migration không đổi kết quả.
INSERT INTO courses (id, name, code, credits, faculty_id) VALUES
  ('mat3382', 'Lập trình cho Khoa học dữ liệu (KHDL)', 'MAT3382', 2, 'toan-co-tin')
ON CONFLICT DO NOTHING;

-- (c) Ngành của môn. JOIN theo courses.code: mã đã có cũng được gán ngành.
INSERT INTO course_majors (course_id, major)
SELECT c.id, v.major
FROM (VALUES
  ('MAT3382','KHDL')
) AS v(code, major)
JOIN courses c ON c.code = v.code
ON CONFLICT DO NOTHING;

-- (d) Nhóm dùng chung tài liệu, dò theo MÃ. Nhóm có sẵn chỉ nhận thêm thành viên.
UPDATE courses SET sync_group = 'g-lt-python' WHERE code IN ('MAT3382', 'MAT3583', 'MAT2318');  -- Lập trình cho Khoa học dữ liệu
