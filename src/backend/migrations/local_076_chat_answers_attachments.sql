-- Migration 076 (Plan B — đính kèm PDF trong chat, issue #176): sổ `chat_answers` ghi lại phần file đính
-- kèm mà model đã đọc ở từng lượt. Idempotent, chỉ thêm cột NULL.
--
--   attachment_chunks    — SNAPSHOT các chunk (kèm extraction_id) đã đưa vào prompt. Lịch sử dựng lại từ đây
--                          chứ không tra bảng chunk, nên xử lý lại file (phiên bản mới) không làm đổi lịch sử.
--   attachment_cite_map  — {attachment_id: số trích dẫn}. Mỗi file một số BỀN qua mọi lượt, tách khỏi
--                          `cite_map` (số của tài liệu kho) để hai bên không bao giờ trùng số.
--   prompt_variant       — 'base' (lượt không file, prompt giữ nguyên từng byte) | 'dinh_kem' (có file).

ALTER TABLE chat_answers ADD COLUMN IF NOT EXISTS attachment_chunks JSONB;
ALTER TABLE chat_answers ADD COLUMN IF NOT EXISTS attachment_cite_map JSONB;
ALTER TABLE chat_answers ADD COLUMN IF NOT EXISTS prompt_variant TEXT;

ALTER TABLE chat_answers DROP CONSTRAINT IF EXISTS chat_answers_prompt_variant_check;
ALTER TABLE chat_answers ADD CONSTRAINT chat_answers_prompt_variant_check
  CHECK (prompt_variant IS NULL OR prompt_variant IN ('base', 'dinh_kem'));
