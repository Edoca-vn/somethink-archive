-- Migration 034: CỜ "BỎ CỤM" trên ranh giới bài — cụm này KHÔNG thành chunk RAG.
-- Bối cảnh: MinerU dồn header trang ("ĐẠI HỌC QUỐC GIA…"), footer ("Cán bộ coi thi không giải thích
-- gì thêm"), số trang… xuống CUỐI thứ tự đọc. Chunker (033) cắt "từ ranh giới tới ngay trước ranh
-- giới kế", nên mọi thứ sau mốc bài cuối rơi hết vào chunk của câu cuối. Đo 27/07/2026: 38/44 tài
-- liệu đã phân bài dính rác kiểu này, trung bình 5,6 block thừa (nhiều nhất 16), và ở 37/38 tài liệu
-- rác nằm LIỀN MỘT MẠCH ở cuối → admin tách 1 bài rồi bật cờ này là chunk câu cuối sạch.
--
-- Vì sao cờ ở ĐÂY chứ không dùng document_block_reviews.verdict='remove': verdict nói về "OCR
-- đúng/sai" (trục duyệt chính tả), còn cờ này nói về "có vào RAG hay không" (trục chọn corpus) —
-- hai trục khác nhau, trộn vào nhau thì không hoàn tác riêng được. Bật/tắt 1 click, block vẫn nằm
-- nguyên trong document_content để soi/đối chiếu; chỉ scripts/chunk_documents.py bỏ qua.
--
-- DEFAULT false → 45 tài liệu đã phân bài giữ nguyên hành vi. Idempotent.

ALTER TABLE document_bai_boundaries
  ADD COLUMN IF NOT EXISTS dropped BOOLEAN NOT NULL DEFAULT false;

COMMENT ON COLUMN document_bai_boundaries.dropped IS
  'true = cụm từ ranh giới này tới ranh giới kế KHÔNG thành chunk RAG (header/footer/số trang MinerU dồn xuống cuối). Không xoá block, chỉ chunker bỏ qua.';
