-- Migration 018: cho phép doc_type='slides' trên documents (các PHẦN của bộ slides bài giảng).
-- document_groups đã cho 'slides' từ 016; nay mở CHECK của documents cho khớp. Idempotent.
ALTER TABLE documents DROP CONSTRAINT IF EXISTS documents_doc_type_check;
ALTER TABLE documents ADD CONSTRAINT documents_doc_type_check
  CHECK (doc_type IN ('exam', 'book', 'note', 'link', 'slides', 'other'));
