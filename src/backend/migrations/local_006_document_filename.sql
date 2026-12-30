-- Migration 006: add file_name column to documents, populate from image_path

ALTER TABLE documents ADD COLUMN file_name TEXT;

-- Extract filename without extension from image_path
-- e.g. "Toán-Cơ-Tin học/.../Giải tích 1/Cuối kì hè (2023-2024).jpg"
--   → "Cuối kì hè (2023-2024)"
UPDATE documents
SET file_name = regexp_replace(
    regexp_replace(image_path, '^.+/', ''),  -- lấy phần sau dấu / cuối
    '\.[^.]+$', ''                           -- bỏ phần mở rộng
);
