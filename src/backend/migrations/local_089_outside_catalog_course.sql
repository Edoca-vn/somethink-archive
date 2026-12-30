-- Migration 089: khoa ẩn "Khác" + môn "Ngoài danh mục" cho đề không thuộc kho môn nào.
--
-- Dùng cho đề HUS mà danh mục không có môn tương ứng: môn khung cũ đã bỏ (vd BIO2209 Đa dạng sinh học)
-- và đề HUS ra cho đơn vị khác (vd Toán cao cấp cho Khoa Y Dược). documents.course_id bắt buộc nên không
-- để trống môn; thay vào đó gom về một môn giả theo khuôn khoa Ngoại ngữ (local_025).
--
-- section 'an' = ẩn: /faculties và /courses không trả khoa/môn này, nên thanh bên, form đăng, gợi ý môn và
-- parser của chat không thấy nó; người dùng KHÔNG đăng vào được (documents.py chặn ở cả hai đường ghi).
-- Đề vẫn hiện trên Bảng tin và trang chi tiết như mọi đề khác, nhưng không có kho môn để mở. Chỉ script nạp
-- hoặc admin đặt đề vào đây; tên môn in trên đề nằm ở metadata.display_subject.
--
-- Chuyển đề đi sau này (khi danh mục có môn): UPDATE course_id bằng migration và tự đặt lại faculty_id
-- (trigger resolve_document_faculty của 079 chỉ chạy lúc INSERT).
--
-- course_faculties tự có dòng (ngoai-danh-muc, ngoai-danh-muc) qua courses.faculty_id nên trigger 079 không
-- phải sửa. Chạy lại không đổi gì.

ALTER TABLE faculties DROP CONSTRAINT IF EXISTS faculties_section_check;
ALTER TABLE faculties ADD CONSTRAINT faculties_section_check CHECK (section IN ('khoa', 'khac', 'an'));

INSERT INTO faculties (id, name, short_name, icon, sort_order, section)
VALUES ('ngoai-danh-muc', 'Khác', 'Khác', '📁', 999, 'an')
ON CONFLICT (id) DO NOTHING;

INSERT INTO courses (id, name, code, credits, faculty_id, description)
VALUES ('ngoai-danh-muc', 'Ngoài danh mục', 'KHAC', 0, 'ngoai-danh-muc',
        'Đề HUS không thuộc môn nào trong danh mục (môn khung cũ, đề ra cho đơn vị khác). Không có kho môn.')
ON CONFLICT (id) DO NOTHING;
