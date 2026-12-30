-- Migration 079: mỗi khoa một KHO TÀI LIỆU riêng trên cùng một dòng môn.
--
-- 078 cho môn hiện ở mọi khoa có học nó, và tài liệu vẫn dùng chung giữa các khoa. Người dùng đổi
-- quyết định (09/10/2026): môn vẫn hiện ở mọi khoa có học, nhưng tài liệu KHÔNG đồng bộ giữa các khoa.
-- Kho đang xem = (nhóm môn COALESCE(sync_group, id), document_faculty(môn, khoa đang xem)).
--
-- 1) Khoa của tài liệu và của bộ thành CỘT, ghi lúc đăng (không tính lúc đọc nữa): người đăng chọn
--    kho khi môn có từ 2 khoa trở lên, nên khoa không suy lại được từ người đăng.
--
-- 2) Dữ liệu cũ về kho của KHOA PHỤ TRÁCH môn: trước 079 chỉ có một kho cho mỗi môn, và kho đó nằm ở
--    tab khoa phụ trách. Phần trong bộ theo khoa của bộ.
--
-- 3) VÌ SAO TRIGGER (cùng lý do 066): hơn 40 câu INSERT INTO documents (phần lớn trong test, cùng
--    scripts/import_documents.py và seed) không biết cột mới. Luật chọn khoa nằm ở MỘT hàm,
--    resolve_document_faculty, trigger gọi nó; route upload cũng gọi nó trước INSERT để đánh số tên file
--    trùng trong đúng kho. Backend chỉ chuyển tiếp khoa form gửi lên, hàm chuẩn hoá:
--      · Tài liệu trong bộ ⇒ khoa của bộ (mọi phần một kho).
--      · Khoa gửi lên có học môn ⇒ giữ.
--      · Còn lại ⇒ document_faculty(môn, khoa người đăng): khoa người đăng nếu khoa đó học môn, không
--        thì khoa phụ trách. Đăng dưới bí danh vẫn lấy khoa người đăng (bí danh chỉ che tên).
--    Chỉ BEFORE INSERT: không chỗ nào UPDATE course_id hay group_id của tài liệu.
--
-- 4) Bất biến: document_faculty(course_id, faculty_id) = faculty_id với mọi tài liệu và mọi bộ. Đổi khoa
--    phụ trách của một môn (như 078 làm với 6 mã khối chung) hoặc bỏ ngành khỏi course_majors có thể
--    làm tài liệu cũ rơi khỏi mọi kho đang xem được, nên migration làm việc đó phải chuyển kho kèm theo.
--
-- 5) Trùng lặp: kho khoa chỉ lọc phần hiển thị. dedup.py (thưởng) vẫn so trong cả nhóm môn, không xét
--    khoa: cùng một file đăng ở hai kho thì hiện ở cả hai nhưng vẫn tính là trùng. Chat không đổi.

ALTER TABLE document_groups ADD COLUMN IF NOT EXISTS faculty_id TEXT REFERENCES faculties(id);
UPDATE document_groups g SET faculty_id = c.faculty_id
FROM courses c WHERE c.id = g.course_id AND g.faculty_id IS NULL;
ALTER TABLE document_groups ALTER COLUMN faculty_id SET NOT NULL;

ALTER TABLE documents ADD COLUMN IF NOT EXISTS faculty_id TEXT REFERENCES faculties(id);
UPDATE documents d SET faculty_id = g.faculty_id
FROM document_groups g WHERE g.id = d.group_id AND d.faculty_id IS NULL;
UPDATE documents d SET faculty_id = c.faculty_id
FROM courses c WHERE c.id = d.course_id AND d.faculty_id IS NULL;
ALTER TABLE documents ALTER COLUMN faculty_id SET NOT NULL;

CREATE OR REPLACE FUNCTION resolve_document_faculty(
  p_course_id TEXT, p_requested TEXT, p_group_id UUID, p_uploader UUID
) RETURNS TEXT AS $$
  SELECT CASE
    WHEN p_group_id IS NOT NULL THEN (SELECT g.faculty_id FROM document_groups g WHERE g.id = p_group_id)
    WHEN document_faculty(p_course_id, p_requested) = p_requested THEN p_requested
    ELSE document_faculty(p_course_id, (SELECT u.faculty_id FROM users u WHERE u.id = p_uploader))
  END
$$ LANGUAGE sql STABLE;

CREATE OR REPLACE FUNCTION set_document_group_faculty() RETURNS trigger AS $$
BEGIN
  NEW.faculty_id := resolve_document_faculty(NEW.course_id, NEW.faculty_id, NULL, NEW.created_by);
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_document_groups_faculty ON document_groups;
CREATE TRIGGER trg_document_groups_faculty
  BEFORE INSERT ON document_groups FOR EACH ROW EXECUTE FUNCTION set_document_group_faculty();

CREATE OR REPLACE FUNCTION set_document_faculty() RETURNS trigger AS $$
BEGIN
  NEW.faculty_id := resolve_document_faculty(NEW.course_id, NEW.faculty_id, NEW.group_id, NEW.uploaded_by);
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_documents_faculty ON documents;
CREATE TRIGGER trg_documents_faculty
  BEFORE INSERT ON documents FOR EACH ROW EXECUTE FUNCTION set_document_faculty();
