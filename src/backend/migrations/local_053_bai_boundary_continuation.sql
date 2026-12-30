-- Migration 053: CỜ "MẢNH CHỒNG LẤN" trên ranh giới bài — mảnh này được TRẦN CẮT (book) sinh ra và
-- cần chunker CHÈN đuôi mảnh liền trước vào đầu nội dung của nó (chồng lấn ~300 ký tự, xem
-- MUC_CHONG_LAN ở app/blocks.py).
--
-- Bối cảnh: giáo trình (chốt 20/08/2026) thêm bộ CẮT TRẦN cho detect_muc (mirror SLIDE_TRAN/_cat_tran
-- của slide) — một mục/chương quá MUC_TRAN (3.500 ký tự) bị cắt greedy thành nhiều mảnh, mảnh k≥2
-- nhãn "{label} (k)". KHÁC slide (không cần chồng lấn — mỗi cụm đã là chủ đề khép kín), sách cắt GIỮA
-- một mục dài nên mảnh sau mất ngữ cảnh nếu đứng trơ — chunker phải chèn ĐUÔI của mảnh liền trước
-- (~300 ký tự cuối, theo ĐƠN VỊ ITEM nguyên vẹn, không cắt giữa item) vào đầu mảnh này.
--
-- Vì sao cần CỜ RIÊNG thay vì suy lại từ hậu tố "(k)" trong label lúc build chunk: app/chunking.py CỐ
-- Ý không biết luật nào theo doc_type (xem docstring đầu file) — suy từ nhãn là phá nguyên tắc đó, mà
-- nhãn còn có thể bị admin sửa tay (mất hậu tố) trong khi mảnh vẫn cần chồng lấn. Cờ tường minh, đặt
-- MỘT LẦN lúc detect_muc sinh mảnh, sống độc lập với label.
--
-- DEFAULT false → mọi ranh giới hiện có (exam/slides/book cũ) giữ nguyên hành vi, không mảnh nào tự
-- nhiên có chồng lấn. Idempotent.

ALTER TABLE document_bai_boundaries
  ADD COLUMN IF NOT EXISTS continuation BOOLEAN NOT NULL DEFAULT false;

COMMENT ON COLUMN document_bai_boundaries.continuation IS
  'true = mảnh này là phần TIẾP THEO của một mục/chương bị trần MUC_TRAN cắt (book) — chunker phải chèn đuôi ~MUC_CHONG_LAN ký tự cuối của mảnh liền trước (nguyên item, không cắt giữa) vào đầu nội dung mảnh này trước khi ghi chunk.';
