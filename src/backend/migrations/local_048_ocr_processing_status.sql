-- Migration 048: thêm trạng thái 'processing' vào documents.content_ocr_status.
-- Cần trạng thái trung gian này để claim atomic (UPDATE ... WHERE status='pending' RETURNING) phân
-- biệt được "đang có người xử lý" với "chưa ai đụng vào" — thiếu nó thì 2 lượt trigger OCR đồng thời
-- (upload tức thời, quét dọn-sót, quét batch cuối ngày, nút "Chạy OCR ngay") cùng thấy 'pending' và
-- cùng bắn request lên MinerU cho cùng 1 tài liệu. Idempotent.
ALTER TABLE documents DROP CONSTRAINT IF EXISTS documents_content_ocr_status_check;
ALTER TABLE documents ADD CONSTRAINT documents_content_ocr_status_check
  CHECK (content_ocr_status IN ('pending', 'processing', 'done', 'failed', 'skipped'));
