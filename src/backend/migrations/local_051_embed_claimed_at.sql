-- Migration 051: dấu thời gian claim cho embed_status='processing'. Khác content_ocr_status (OCR có
-- MINERU_POLL_TIMEOUT chặn trần thời gian 'processing'), chunk+embed không có cơ chế tương đương —
-- quét dọn-sót (app/chunk_embed_scheduler.py) cần phân biệt "đang chạy thật" với "kẹt do backend chết
-- giữa chừng" trước khi dám claim lại. NULL khi không ở trạng thái 'processing'.
ALTER TABLE documents ADD COLUMN IF NOT EXISTS embed_claimed_at TIMESTAMPTZ;
