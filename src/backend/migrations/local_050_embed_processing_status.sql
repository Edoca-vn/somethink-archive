-- Migration 050: thêm trạng thái 'processing' vào documents.embed_status.
-- Cùng lý do migration 048 (content_ocr_status): claim atomic (UPDATE ... WHERE embed_status IN
-- ('pending','failed') RETURNING) cần trạng thái trung gian để phân biệt "đang có người xử lý" với
-- "chưa ai đụng vào" — thiếu nó thì sign-off tức thời, quét dọn-sót, và nút thủ công có thể cùng
-- claim một tài liệu. Idempotent.
ALTER TABLE documents DROP CONSTRAINT IF EXISTS documents_embed_status_check;
ALTER TABLE documents ADD CONSTRAINT documents_embed_status_check
  CHECK (embed_status IN ('pending', 'processing', 'done', 'failed', 'skipped'));
