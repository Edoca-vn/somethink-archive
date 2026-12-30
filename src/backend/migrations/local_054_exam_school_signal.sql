-- Migration 054: tín hiệu "header đề có nhận diện được trường không" (chỉ 'exam') — xem app/school_check.py.
ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS school_match TEXT
  CHECK (school_match IN ('hus', 'other', 'unclear'));
ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS school_match_score REAL;
ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS school_header_snippet TEXT;
