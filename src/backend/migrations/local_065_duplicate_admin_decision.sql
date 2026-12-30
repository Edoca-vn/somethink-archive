-- Migration 065 (Đợt 12): admin xác nhận đề trùng bằng tay, và văn bản HIỆU LỰC làm đầu vào thứ hai
-- cho so khớp Jaccard. Idempotent.
--
-- 1) document_ocr.duplicate_decided_by/at — DẤU NGƯỜI QUYẾT.
--    Cột này phủ CẢ HAI CHIỀU. Nó KHÔNG nói "tài liệu này đang là bản trùng" (đã có
--    duplicate_of_document_id nói điều đó), nó nói "đã có người quyết chuyện này rồi" — kể cả khi kết
--    luận là con trỏ RỖNG (admin bấm x). Một cột cho cả gắn lẫn gỡ, vì lần chạy lại tự động phải im
--    lặng ở cả hai: Đợt 11 vừa mở đường gỡ cờ đầu tiên của hệ thống, mà Đợt 12 lại thêm một lời gọi
--    record_duplicate_if_found ở signoff — không có dấu này thì cú gỡ tay của admin bị máy gắn lại
--    ngay lần duyệt OCR kế tiếp, âm thầm.
--
-- 2) document_content.effective_text/at — VĂN BẢN HIỆU LỰC, chốt tại LÚC KÝ.
--    Công sửa OCR của admin nằm ở document_block_reviews (031) + document_block_inserts (032), KHÔNG
--    đụng một byte nào vào document_content.markdown — nên trước đợt này so trùng vĩnh viễn nhìn bản
--    thô của MinerU. Cột này là bản dựng sẵn của app/blocks.py::effective_items để app/dedup.py so
--    được mà không phải nạp lại blocks+reviews+inserts của từng ứng viên.
--
--    Mốc là LÚC KÝ (routes/ocr.py::signoff), không phải lúc ghi review: put_reviews KHÔNG đụng
--    reviewed_at, nên admin ký xong vẫn sửa tiếp được mà chữ ký vẫn "tươi". Lấy mốc ký làm neo là
--    đúng nếp app/ocr_quality.py đã dùng cho điểm chất lượng OCR.

ALTER TABLE document_ocr
  ADD COLUMN IF NOT EXISTS duplicate_decided_by UUID REFERENCES users(id) ON DELETE SET NULL,
  ADD COLUMN IF NOT EXISTS duplicate_decided_at TIMESTAMPTZ;

ALTER TABLE document_content
  ADD COLUMN IF NOT EXISTS effective_text    TEXT,
  ADD COLUMN IF NOT EXISTS effective_text_at TIMESTAMPTZ;
