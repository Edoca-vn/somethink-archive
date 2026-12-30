-- 040 — Ghi lý do model DỪNG sinh (nhóm A, 01/08/2026).
--
-- Bối cảnh: tới 039, đụng trần `MAX_OUTPUT_TOKENS` (2048) là một lỗi HOÀN TOÀN im lặng — stream kết
-- thúc y hệt một lượt thành công, event `done` phát ra bình thường, và không cột nào trong bảng này
-- phân biệt được "model viết xong" với "model bị cắt giữa câu". Người dùng thấy câu trả lời cụt mà
-- không có tín hiệu nào. Cùng đường đó còn nuốt luôn SAFETY/RECITATION: bị chặn trước token đầu thì
-- stream rỗng, `done` vẫn báo thành công.
--
-- Vì sao KHÔNG suy ra từ cột có sẵn: `output_tokens = 2048` đúng là dấu hiệu khá chắc của MAX_TOKENS,
-- nhưng SAFETY/RECITATION/BLOCKLIST thì số token chẳng nói lên điều gì. Đó là thông tin không cột nào
-- đang mang. (So sánh: cổng liên quan của 039 KHÔNG cần cột mới, vì hiệu source_ids − context_ids đã
-- ghi sẵn — có sẵn thì không thêm.)
--
-- Giá trị: chuỗi tên enum của SDK ('STOP', 'MAX_TOKENS', 'SAFETY', 'RECITATION'…). Cố ý KHÔNG dùng
-- CHECK constraint: Google còn thêm giá trị mới, và một lượt hỏi không được chết vì cột nhật ký.
-- 🚨 Đây là cái ĐO, chưa phải cái sửa. Đọc vài ngày rồi mới quyết có nâng MAX_OUTPUT_TOKENS hay
--    không — đúng nếp SAN_LIEN_QUAN/BIEN_LIEN_QUAN: đo trước, chọn hằng số sau.

ALTER TABLE chat_answers
  ADD COLUMN IF NOT EXISTS finish_reason TEXT;

COMMENT ON COLUMN chat_answers.finish_reason IS
  'Lý do model dừng sinh, tên enum finish_reason của SDK. NULL = mode=list (không gọi model) hoặc '
  'lượt hỏng trước khi model kịp trả lời. STOP = viết xong bình thường. MAX_TOKENS = BỊ CẮT ở trần '
  'MAX_OUTPUT_TOKENS, câu trả lời cụt giữa chừng. Giá trị khác (SAFETY, RECITATION…) = dừng bất '
  'thường; nếu chưa phát ra chữ nào thì lượt đó còn có thêm cột error.';

-- ── Sửa lại COMMENT của 039 — bản cũ MÔ TẢ SAI thiết kế đang chạy ────────────────────────────────
-- 039 được viết theo bản thiết kế đầu ("ô trống = kế thừa lượt trước", có `topic_changed` và
-- sentinel "__none__"). Bản đó đo bằng evals/run_rewrite thì hỏng cả hai chiều nên đã đổi sang NGỮ
-- NGHĨA TUYỆT ĐỐI ngay trong lúc hiện thực, mà comment thì không được sửa theo. Hậu quả: đúng người
-- mở `\d+ chat_answers` để chẩn đoán kế thừa thừa/hụt lại bị dẫn sai hoàn toàn.
--
-- Không sửa tại chỗ file 039 vì `scripts/migrate.py` theo dõi theo TÊN FILE và bỏ qua migration đã
-- applied ⇒ sửa ở đó chỉ ăn trên DB trắng, DB dev giữ nguyên chữ sai. Ghi đè ở đây thì cả hai hội tụ.
COMMENT ON COLUMN chat_answers.rewrite_slots IS
  'Các ô model điền khi hiểu câu hỏi tiếp (GĐ2d), dạng thô trước khi giai_slots() giải. '
  'NULL = lượt đầu hoặc bước này hỏng. NGỮ NGHĨA TUYỆT ĐỐI: các ô ở đây là TOÀN BỘ tiêu chí áp dụng '
  'cho lượt này — khoá vắng mặt = KHÔNG lọc trường đó, KHÔNG phải kế thừa lượt trước. Vì thế đọc cột '
  'này là biết model chủ động giữ lại tiêu chí nào, thứ mà nhìn query_rewritten không phân biệt được.';
