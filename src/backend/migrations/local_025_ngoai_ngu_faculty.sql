-- Migration 025: Section "Khác" trong sidebar + Khoa "Ngoại ngữ" (đề/tài liệu ôn luyện chứng chỉ).
-- section phân nhóm hiển thị Khoa: 'khoa' (mặc định, header "Khoa / Bộ môn") vs 'khac' (header "Khác").
-- Các môn dưới đây KHÔNG phải học phần chính khóa (không tín chỉ), tách biệt hoàn toàn với các môn
-- ngoại ngữ chính khóa (Tiếng Trung Quốc B1/B2, Tiếng Nhật Bản B1/B2...) đang nằm trong Khoa 'chung'.

ALTER TABLE faculties ADD COLUMN IF NOT EXISTS section TEXT NOT NULL DEFAULT 'khoa'
  CHECK (section IN ('khoa', 'khac'));

INSERT INTO faculties (id, name, short_name, icon, sort_order, section)
VALUES ('ngoai-ngu', 'Ngoại ngữ', 'Ngoại ngữ', '🌐', 100, 'khac')
ON CONFLICT (id) DO NOTHING;

INSERT INTO courses (id, name, code, credits, faculty_id, description) VALUES
  ('ielts',       'IELTS',       'CC-IELTS', 0, 'ngoai-ngu', 'Tài liệu ôn luyện chứng chỉ IELTS.'),
  ('toeic',       'TOEIC',       'CC-TOEIC', 0, 'ngoai-ngu', 'Tài liệu ôn luyện chứng chỉ TOEIC.'),
  ('vstep',       'VSTEP',       'CC-VSTEP', 0, 'ngoai-ngu', 'Tài liệu ôn luyện chứng chỉ VSTEP.'),
  ('tieng-trung', 'Tiếng Trung', 'CC-TRUNG', 0, 'ngoai-ngu', 'Tài liệu ôn luyện chứng chỉ tiếng Trung.'),
  ('tieng-nhat',  'Tiếng Nhật',  'CC-NHAT',  0, 'ngoai-ngu', 'Tài liệu ôn luyện chứng chỉ tiếng Nhật.')
ON CONFLICT (id) DO NOTHING;

INSERT INTO course_tags (course_id, tag) VALUES
  ('ielts', 'Ngoại ngữ'), ('toeic', 'Ngoại ngữ'), ('vstep', 'Ngoại ngữ'),
  ('tieng-trung', 'Ngoại ngữ'), ('tieng-nhat', 'Ngoại ngữ')
ON CONFLICT (course_id, tag) DO NOTHING;
