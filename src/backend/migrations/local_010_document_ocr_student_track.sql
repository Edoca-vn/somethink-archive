-- Migration 010: bỏ exam_year (gây nhiễu — năm học đã có ở academic_year) và thay bằng
-- trường 2 lớp student_track ("Dành cho sinh viên hệ:", vd 'Chuẩn' / 'KTKT' / 'CLC').
--
-- student_track được thêm vào DUAL_FIELDS (app/labeling.py) nên cũng tham gia "vân tay" dedup.
-- Dòng cũ (nếu có) có vân tay KHÔNG gồm student_track → chỉ so trùng nhất quán cho upload về sau;
-- document_ocr chưa có seed nên không cần backfill lại vân tay.

ALTER TABLE document_ocr DROP COLUMN IF EXISTS exam_year;
ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS student_track_ocr  TEXT;
ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS student_track_user TEXT;
