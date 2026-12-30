-- Migration 014: Nền tảng multi-doc-types — mở rộng documents cho nhiều loại tài liệu.
-- Loại: 'exam' (đề thi, đã có), 'book' (sách/giáo trình), 'note' (vở ghi/code),
--       'link' (đường link, KHÔNG có file), 'other' (khác).
-- Mọi dòng cũ → doc_type='exam' nhờ DEFAULT. image_path cho phép NULL để chứa link.
-- Metadata tối giản: chỉ thêm 'description' cho mọi loại + 'url' cho link.
-- KHÔNG đụng document_ocr (chỉ dùng cho exam). Idempotent: chạy lại an toàn.

ALTER TABLE documents ADD COLUMN IF NOT EXISTS doc_type TEXT NOT NULL DEFAULT 'exam'
  CHECK (doc_type IN ('exam', 'book', 'note', 'link', 'other'));

-- Link không có file → image_path/content_hash sẽ NULL; tài liệu file-based vẫn bắt buộc có ở tầng app.
ALTER TABLE documents ALTER COLUMN image_path DROP NOT NULL;

-- URL cho loại 'link'; mô tả ngắn dùng chung cho mọi loại (form đã thu thập nhưng trước đây bị bỏ).
ALTER TABLE documents ADD COLUMN IF NOT EXISTS url         TEXT;
ALTER TABLE documents ADD COLUMN IF NOT EXISTS description TEXT;

CREATE INDEX IF NOT EXISTS idx_documents_doc_type ON documents (doc_type);
