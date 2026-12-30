-- Migration 075 (Plan B — đính kèm PDF trong chat, issue #176): sổ `ai_usage` (migration 069) ghi thêm hai
-- khoản của file đính kèm. Idempotent.
--
-- Trích và embed file đính kèm KHÔNG trừ hạn mức token của người dùng (đã chốt ở plan B): chỉ ghi sổ đo ở đây
-- và chịu các trần riêng (số file, số trang vision, dung lượng). Token prompt của lượt chat có kèm file thì
-- vẫn trừ như mọi lượt, qua `chat_answers`.
--
--   extract_chat_attachment — một lô trang scan gửi Gemini vision. Token đúng như usage_metadata; `items` =
--                             số trang của lô (trần vision ngày đếm bằng cột này).
--   embed_chat_attachment   — một lô embed chunk của một file. Như `embed_document`: `items` = số chunk,
--                             `input_chars` = số ký tự, quy ra token lúc đọc (app/billing.py).
--
-- Hai dòng mới để `document_id` NULL và trỏ file qua `attachment_id` (ON DELETE SET NULL, cùng lý do 069 §4).

-- CHECK inline ở 069 dòng 28 được Postgres tự đặt tên `ai_usage_purpose_check`.
ALTER TABLE ai_usage DROP CONSTRAINT IF EXISTS ai_usage_purpose_check;
ALTER TABLE ai_usage ADD CONSTRAINT ai_usage_purpose_check CHECK (purpose IN (
  'label', 'pick_course', 'embed_document', 'embed_chat_attachment', 'extract_chat_attachment'
));

ALTER TABLE ai_usage DROP CONSTRAINT IF EXISTS ai_usage_embed_shape;
ALTER TABLE ai_usage ADD CONSTRAINT ai_usage_embed_shape CHECK (
  (purpose IN ('embed_document', 'embed_chat_attachment')) = (input_chars IS NOT NULL)
);

ALTER TABLE ai_usage ADD COLUMN IF NOT EXISTS attachment_id UUID REFERENCES chat_attachments(id) ON DELETE SET NULL;

-- Trần vision theo người và toàn hệ đếm `sum(items)` của `extract_chat_attachment` trong ngày.
CREATE INDEX IF NOT EXISTS idx_ai_usage_purpose_created
  ON ai_usage (purpose, created_at);
