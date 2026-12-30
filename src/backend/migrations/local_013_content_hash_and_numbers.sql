-- Migration 013: Khử trùng tài liệu 2 lớp.
-- Lớp 1 — content_hash (sha256 toàn bộ bytes file) trên documents: khóa "trùng khít" để AUTO-ẨN
--   (thay cho việc ẩn theo ocr_fingerprint vốn hay ẩn nhầm khi metadata OCR mỏng).
-- Lớp 2 — content_numbers_ocr (mảng số trích từ thân đề) trên document_ocr: tín hiệu cho ảnh chụp
--   cùng đề khác lần chụp; CHỈ dùng để bật cờ is_duplicate_suspect cho admin, KHÔNG auto-ẩn.
-- Idempotent: ADD COLUMN IF NOT EXISTS; chạy lại an toàn. content_hash đề cũ do script backfill điền.

-- Lớp 1: content-hash trên documents (auto-ẩn trùng khít)
ALTER TABLE documents    ADD COLUMN IF NOT EXISTS content_hash TEXT;
CREATE INDEX IF NOT EXISTS idx_documents_content_hash ON documents (content_hash);

-- Lớp 2: mảng số OCR trên document_ocr (chỉ lớp OCR, không có lớp _user)
ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS content_numbers_ocr TEXT[];
