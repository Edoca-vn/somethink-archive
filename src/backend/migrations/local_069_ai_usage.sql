-- Migration 069: SỔ GỌI GEMINI NGOÀI CHAT (Đợt 18.1, 16/09/2026). Idempotent.
--
-- Tab "Quota & Chi phí" (Đợt 18) đọc chi phí chat từ `chat_answers`, nhưng hai khoản khác cũng tốn tiền
-- Gemini mà không để lại dấu vết nào: gắn nhãn lúc upload (app/labeling.py) và embed chunk tài liệu
-- (app/embed_worker.py). Bảng này là sổ CHỈ ĐO của hai khoản đó — không trần nào đọc nó, không phanh gì.
--
-- 1) CHỈ LƯU SỐ ĐẾM, không lưu nội dung gửi đi hay nhận về.
--
-- 2) Gắn nhãn chạy TRƯỚC khi tài liệu tồn tại, nên dòng `label`/`pick_course` chỉ biết người gọi
--    (`user_id`) và loại tài liệu chọn trên form (`doc_type`), không có `document_id`. Script
--    (scripts/backfill_exam_ocr.py) ghi `user_id` NULL. Token lấy đúng số Google trả trong
--    `usage_metadata`, thinking tách cột riêng (tính theo giá đầu ra).
--
-- 3) Embed: Developer API không trả số token (app/embedding.py), nên dòng `embed_document` lưu SỐ KÝ TỰ
--    đã gửi, quy ra token LÚC ĐỌC (app/billing.py). Đổi tỉ lệ quy đổi thì không phải sửa dữ liệu. Ràng
--    buộc `ai_usage_embed_shape` giữ đúng hình dạng đó: có `input_chars` khi và chỉ khi là embed.
--    Re-chunk xoá rồi tạo lại chunk, nhưng dòng sổ của lần embed trước vẫn ở lại: tiền đã tiêu.
--
-- 4) ON DELETE SET NULL cho cả người gọi lẫn tài liệu, cùng lý do: xoá tài khoản hay tài liệu không làm
--    số tiền đã tiêu biến mất khỏi báo cáo.
--
-- 5) KHÔNG ghi ở đây: chat (đã có `chat_answers`, embed câu hỏi chat suy lại được từ sổ đó), tìm kiếm
--    trên Bảng tin (không đáng kể) và eval (chạy tay, dùng chung khoá API).

CREATE TABLE IF NOT EXISTS ai_usage (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  purpose         TEXT NOT NULL CHECK (purpose IN ('label', 'pick_course', 'embed_document')),
  doc_type        TEXT,        -- chỉ 'label': exam/book/slides/note/link/other theo form upload
  model           TEXT NOT NULL,
  user_id         UUID REFERENCES users(id) ON DELETE SET NULL,
  document_id     UUID REFERENCES documents(id) ON DELETE SET NULL,
  input_tokens    INTEGER,     -- sinh: đúng số Google trả; NULL khi response không kèm usage_metadata
  output_tokens   INTEGER,
  thinking_tokens INTEGER,
  items           INTEGER,     -- embed: số chunk
  input_chars     INTEGER,     -- embed: tổng ký tự, quy ra token lúc ĐỌC
  CONSTRAINT ai_usage_embed_shape CHECK ((purpose = 'embed_document') = (input_chars IS NOT NULL))
);

CREATE INDEX IF NOT EXISTS idx_ai_usage_created_at ON ai_usage (created_at);

CREATE INDEX IF NOT EXISTS idx_ai_usage_user
  ON ai_usage (user_id, created_at) WHERE user_id IS NOT NULL;
