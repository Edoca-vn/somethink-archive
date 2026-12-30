-- Migration 078: một môn hiện ở MỌI khoa có học nó + "khoa của tài liệu".
--
-- Trước đây mỗi môn chỉ nằm ở courses.faculty_id (khoa phụ trách), nên Giải tích 1 do nhiều khoa học
-- cũng chỉ hiện ở một tab. Giờ khoa của một môn = khoa phụ trách ∪ khoa của các ngành học nó
-- (course_majors). courses.faculty_id KHÔNG đổi nghĩa: vẫn là khoa phụ trách, và không vào
-- fingerprint của check_catalog_drift (chỉ băm courses(id, name, code, sync_group)).

-- (a) 6 môn khối kiến thức chung trong khung Hóa về khoa 'chung'. local_077 gán chúng 'hoa-hoc' theo luật
-- "mọi mã mới của khung Hóa thuộc hoa-hoc", nhưng chúng là môn chung: bản mã khác của HUS1011,
-- HUS1021–1024 (cùng nhóm tài liệu g-thcs, g-khtdss, g-nmiot, g-nmptdl, g-nmrobotic), còn FLF1109 cùng
-- loạt với FLF1107/FLF1108. Giữ nguyên tên dù trùng tên môn chung khác mã: mỗi cặp chung một nhóm tài liệu.
UPDATE courses SET faculty_id = 'chung'
WHERE code IN ('INM1000', 'GEO1050', 'PHY1070', 'MAT1060', 'PHY1020', 'FLF1109');

-- (b) Mỗi ngành thuộc một khoa. NOT NULL để ngành nạp sau buộc phải khai khoa (INSERT thiếu cột
-- faculty_id sẽ lỗi ngay ở migration, không lặng lẽ rơi khỏi mọi tab). Ngành giả 'chung' (Khối kiến thức
-- chung) thuộc khoa 'chung': môn khối chung của khoa nào cũng là môn khoa 'chung'.
ALTER TABLE majors ADD COLUMN IF NOT EXISTS faculty_id TEXT REFERENCES faculties(id);

UPDATE majors SET faculty_id = 'chung' WHERE id = 'chung';
UPDATE majors SET faculty_id = 'toan-co-tin' WHERE id IN ('TH', 'THTN', 'TT', 'KHMT', 'KHDL');
UPDATE majors SET faculty_id = 'hoa-hoc' WHERE id IN ('HH', 'CNHH', 'CNHH_CLC', 'HD', 'HHTN', 'HHTT');

ALTER TABLE majors ALTER COLUMN faculty_id SET NOT NULL;

-- (c) Các khoa có học một môn. UNION (không ALL) để mỗi cặp (môn, khoa) chỉ một dòng.
CREATE OR REPLACE VIEW course_faculties AS
  SELECT c.id AS course_id, c.faculty_id
  FROM courses c
  UNION
  SELECT cm.course_id, m.faculty_id
  FROM course_majors cm
  JOIN majors m ON m.id = cm.major;

-- (d) Khoa của kho tài liệu: p_faculty NẾU khoa đó có học môn, không thì khoa phụ trách của môn.
-- p_faculty NULL (tài khoản Google chưa có khoa) ⇒ khoa phụ trách. 079 dùng hàm này cho cả hai chiều:
-- kho đang xem (p_faculty = khoa của tab) và kho mặc định lúc đăng (p_faculty = khoa người đăng).
CREATE OR REPLACE FUNCTION document_faculty(p_course_id TEXT, p_faculty TEXT) RETURNS TEXT AS $$
  SELECT CASE
    WHEN EXISTS (
      SELECT 1 FROM course_faculties cf
      WHERE cf.course_id = p_course_id AND cf.faculty_id = p_faculty
    ) THEN p_faculty
    ELSE (SELECT c.faculty_id FROM courses c WHERE c.id = p_course_id)
  END
$$ LANGUAGE sql STABLE PARALLEL SAFE;
