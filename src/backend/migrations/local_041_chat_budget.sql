-- 041 — Bịt lỗ kế toán token, để bảng này gánh được TRẦN CHI TIÊU (nhóm E, 06/08/2026).
--
-- Bối cảnh: tới 040, `chat_answers` chỉ là NHẬT KÝ NGHIỆM THU — người vận hành đọc tay để chấm chất
-- lượng, sai vài trăm token không ai chết. Nhóm E đổi vai trò của nó: `/api/chat` mở cho người dùng
-- thường, và trần chi tiêu theo ngày ĐỌC TỪ CHÍNH BẢNG NÀY chứ không đếm trong RAM (RAM thì mỗi lần
-- backend restart là về 0, biến một vòng crash-loop thành máy khuếch đại chi tiêu).
--
-- Khi bảng thành thẩm quyền về tiền, một lỗ hổng vô hại trước đây trở thành sai số có hệ thống:
-- `query_rewrite.viet_lai()` gọi gemini-2.5-flash-lite ở MỌI câu hỏi tiếp (~600 token vào / ~60 ra)
-- và token đó không được ghi ở đâu cả. Trần dựng trên một cái sổ có lỗ đã biết thì là ƯỚC LƯỢNG,
-- không phải trần. Hai cột dưới đây đóng lỗ đó.
--
-- LUẬT đặt ra từ đây: mọi lệnh gọi Gemini phục vụ MỘT lượt hỏi đều ghi token vào CÙNG một dòng. Nhờ
-- vậy câu truy vấn tính trần (sum của các cặp cột) vẫn đúng khi sau này thêm rerank hay bước gọi
-- model khác — người thêm chỉ phải thêm cột và cộng vào, không phải nghĩ lại kiến trúc.
--
-- ⚠ CÒN MỘT PHẦN KHÔNG ĐO ĐƯỢC, cố ý không giả vờ: `embed_query()` không trả về số token vì
-- Developer API luôn cho `token_count = None` (xem chú thích trong app/embedding.py `_embed`). Vậy
-- trần BẢO ĐẢM phần sinh (>90% chi phí một lượt); phần embed chỉ bị chặn bởi MAX_QUERY_CHARS = 1000
-- và rate-limit `chat:{user}` 100 lượt/giờ. Nói thẳng còn hơn để người sau tưởng trần là tuyệt đối.

ALTER TABLE chat_answers
  ADD COLUMN IF NOT EXISTS rewrite_prompt_tokens INT,
  ADD COLUMN IF NOT EXISTS rewrite_output_tokens INT;

COMMENT ON COLUMN chat_answers.rewrite_prompt_tokens IS
  'Token VÀO của bước hiểu câu hỏi tiếp (query_rewrite, gemini-2.5-flash-lite). NULL = lượt đầu '
  '(history rỗng ⇒ không gọi model), bước này hỏng, hoặc lượt bị chặn bởi trần chi tiêu. Cộng với '
  'prompt_tokens mới ra tổng token vào THẬT của lượt — xem app/budget.py.';
COMMENT ON COLUMN chat_answers.rewrite_output_tokens IS
  'Token RA của bước hiểu câu hỏi tiếp. Cùng ngữ nghĩa NULL với rewrite_prompt_tokens.';

-- Trần theo NGƯỜI đọc `WHERE user_id = $1 AND created_at >= <đầu ngày>`; index (created_at DESC) của
-- 037 không phục vụ được vế user_id. Trần CHUNG vẫn dùng index cũ.
CREATE INDEX IF NOT EXISTS chat_answers_user_ngay_idx
  ON chat_answers (user_id, created_at DESC);
