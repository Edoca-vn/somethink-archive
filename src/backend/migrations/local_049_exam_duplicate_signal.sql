-- Migration 049: tín hiệu phát hiện đề thi trùng lặp (khác lần chụp) qua so khớp OCR toàn văn.
-- document_ocr.is_duplicate_suspect đã có từ migration 009 nhưng chưa từng được code đọc/ghi có ý
-- nghĩa (thiết kế "content_numbers_ocr" đi kèm nó chưa bao giờ triển khai) — migration này thêm 2 cột
-- để biến cờ đó thành tín hiệu thật, tính từ app/dedup.py (so khớp document_content.markdown, chỉ cho
-- doc_type='exam', xem app/ocr_trigger.py::claim_and_run). Idempotent.

ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS duplicate_of_document_id UUID
  REFERENCES documents(id) ON DELETE SET NULL;
ALTER TABLE document_ocr ADD COLUMN IF NOT EXISTS duplicate_score REAL;

CREATE INDEX IF NOT EXISTS idx_document_ocr_duplicate_of ON document_ocr (duplicate_of_document_id)
  WHERE duplicate_of_document_id IS NOT NULL;
