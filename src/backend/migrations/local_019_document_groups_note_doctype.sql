-- Migration 019: cho phép doc_type='note' trên document_groups (bộ Notes/Code nhiều phần).
-- documents đã cho 'note' từ 014; nay mở CHECK của document_groups cho khớp. Idempotent.
ALTER TABLE document_groups DROP CONSTRAINT IF EXISTS document_groups_doc_type_check;
ALTER TABLE document_groups ADD CONSTRAINT document_groups_doc_type_check
  CHECK (doc_type IN ('book', 'slides', 'note'));
