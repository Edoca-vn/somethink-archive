-- Migration 008: mở rộng document_ocr cho auto-labeling (Gemini 2.5 Flash-Lite)
-- Thêm các trường module auto-labeling trích xuất nhưng chưa có cột.
-- Tất cả nullable: dòng cũ + trường không đọc được sẽ để NULL.

ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS academic_year TEXT;     -- "2023-2024"
ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS exam_type     TEXT;     -- "Cuối kỳ" / "Giữa kỳ"
ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS credits       INTEGER;  -- số tín chỉ
ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS exam_code     TEXT;     -- đề số, vd "1"
ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS duration_min  INTEGER;  -- thời gian (phút)
ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS confidence    REAL;     -- độ tin cậy 0.0–1.0
