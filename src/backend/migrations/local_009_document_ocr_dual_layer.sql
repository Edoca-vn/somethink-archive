-- Migration 009: tách document_ocr thành 2 lớp (OCR gốc + user override) cho các trường
-- người dùng sửa được, + cơ chế phát hiện trùng theo "vân tay" metadata OCR.
--
-- Trường áp dụng 2 lớp (= tập DUAL_FIELDS trong app/labeling.py):
--   subject_name, academic_year, semester, exam_type, exam_code, duration_min
-- Trường 1 cột giữ nguyên: course_code, credits, exam_year, confidence, raw_text.
--
-- Thêm field 2 lớp mới sau này: thêm cặp cột {f}_ocr/{f}_user ở đây + tên field vào DUAL_FIELDS.

-- 1) Cặp cột ocr/user cho 6 trường
ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS subject_name_ocr    TEXT;
ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS subject_name_user   TEXT;
ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS academic_year_ocr   TEXT;
ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS academic_year_user  TEXT;
ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS semester_ocr        TEXT;
ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS semester_user       TEXT;
ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS exam_type_ocr       TEXT;
ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS exam_type_user      TEXT;
ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS exam_code_ocr       TEXT;
ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS exam_code_user      TEXT;
ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS duration_min_ocr    INTEGER;
ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS duration_min_user   INTEGER;

-- 2) Backfill: coi giá trị đơn cũ là OCR gốc (document_ocr chưa có seed nên thường 0 dòng)
UPDATE document_ocr SET
  subject_name_ocr  = subject_name,
  academic_year_ocr = academic_year,
  semester_ocr      = semester,
  exam_type_ocr     = exam_type,
  exam_code_ocr     = exam_code,
  duration_min_ocr  = duration_min;

-- 3) Bỏ cột đơn cũ của 6 trường 2 lớp
ALTER TABLE document_ocr DROP COLUMN IF EXISTS subject_name;
ALTER TABLE document_ocr DROP COLUMN IF EXISTS academic_year;
ALTER TABLE document_ocr DROP COLUMN IF EXISTS semester;
ALTER TABLE document_ocr DROP COLUMN IF EXISTS exam_type;
ALTER TABLE document_ocr DROP COLUMN IF EXISTS exam_code;
ALTER TABLE document_ocr DROP COLUMN IF EXISTS duration_min;

-- 4) Vân tay dedup + cờ nghi trùng
ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS ocr_fingerprint      TEXT;
ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS is_duplicate_suspect BOOLEAN NOT NULL DEFAULT false;
CREATE INDEX IF NOT EXISTS idx_document_ocr_fingerprint ON document_ocr (ocr_fingerprint);
