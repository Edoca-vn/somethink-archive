-- 039 — Ghi lại các Ô mà model đã điền khi hiểu câu hỏi TIẾP (GĐ2d, 31/07/2026).
--
-- Bối cảnh: 038 ghi `query_rewritten` (câu đã viết lại). Tới 2d, bước hiểu câu hỏi tiếp không còn
-- viết lại một câu tiếng Việt rồi để regex đọc ngược ra bộ lọc nữa — nó ĐIỀN Ô theo schema đóng
-- (course / exam_type / academic_year / semester / exam_code / semantic / topic_changed), rồi
-- `query_parse.giai_slots()` giải các ô đó bằng luật cứng. Xem app/query_rewrite.py.
--
-- Vì sao phải có cột này, không gộp vào `query_rewritten`:
-- rủi ro CHÍNH của cách điền ô là KẾ THỪA THỪA — ô bỏ trống nghĩa là giữ tiêu chí lượt trước, nên
-- model quên điền một ô sẽ kéo môn/năm của câu cũ sang câu mới. Nhìn câu `query_rewritten` KHÔNG
-- phân biệt được "model chủ động giữ Giải tích 3" với "model quên nên bị kế thừa". Chỉ các ô thô
-- mới nói được điều đó, và đó đúng là thứ cần đọc khi một lượt trả về sai môn.
--
-- Cổng liên quan (cùng đợt) KHÔNG cần cột mới: `source_ids` và `context_ids` đã có sẵn từ 037, hiệu
-- hai mảng đó chính là các nguồn bị cổng chặn.

ALTER TABLE chat_answers
  ADD COLUMN IF NOT EXISTS rewrite_slots JSONB;

COMMENT ON COLUMN chat_answers.rewrite_slots IS
  'Các ô model điền khi hiểu câu hỏi tiếp (GĐ2d), dạng thô trước khi giai_slots() giải. '
  'NULL = lượt đầu hoặc bước này hỏng. Khoá vắng mặt = model không nhắc tới ô đó = KẾ THỪA lượt '
  'trước; giá trị "__none__" = bỏ hẳn bộ lọc đó; topic_changed=true = reset sạch không kế thừa gì.';

COMMENT ON COLUMN chat_answers.context_ids IS
  'Các nguồn THẬT SỰ vào prompt (có cite_index). Từ GĐ2d, hiệu source_ids − context_ids là các '
  'nguồn bị CỔNG LIÊN QUAN chặn vì điểm quá thấp — xem SAN_LIEN_QUAN/BIEN_LIEN_QUAN ở app/answering.py.';
