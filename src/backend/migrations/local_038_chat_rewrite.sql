-- Migration 038: ghi lại bước VIẾT LẠI TRUY VẤN của câu hỏi tiếp (GĐ2c).
--
-- Bối cảnh: tới 037, truy hồi luôn chạy trên riêng câu mới nhất. "Còn năm ngoái thì sao?" vì thế
-- không tách được bộ lọc nào → cả câu rơi vào phần dư ngữ nghĩa → đi embed một cụm vô nghĩa, vớ 6
-- chunk vô can, rồi đóng dấu cite_index hợp lệ cho cả 6. Hỏng theo kiểu TỐN TIỀN và TỰ TIN, chứ
-- không phải trả về rỗng. 038 thêm một bước viết lại câu hỏi bằng model TRƯỚC khi truy hồi.
--
-- Ba cột này là toàn bộ làn đo của bước đó. Vì sao tách rewrite_status ra riêng thay vì chỉ dựa vào
-- `query_rewritten IS NULL`: NULL gộp mất hai chuyện cần đọc riêng — "model bảo câu đã đứng độc lập,
-- không cần sửa" (unchanged, ĐÚNG) và "model hỏng/quá tải nên bỏ qua" (failed, cần đi xem log).
-- Đọc bảng mà không phân biệt được hai cái đó thì không biết prompt tốt hay đường mạng tệ.

ALTER TABLE chat_answers
  ADD COLUMN IF NOT EXISTS query_rewritten TEXT,
  ADD COLUMN IF NOT EXISTS rewrite_status  TEXT,
  ADD COLUMN IF NOT EXISTS rewrite_ms      INT;

COMMENT ON COLUMN chat_answers.query IS
  'Câu người dùng GÕ NGUYÊN VĂN. Câu thật sự dùng để truy hồi nằm ở query_rewritten khi rewrite_status = rewritten.';
COMMENT ON COLUMN chat_answers.query_rewritten IS
  'Câu đứng độc lập do model viết lại từ lịch sử — ĐÂY mới là câu đã đi qua parse_query() và embed. NULL khi rewrite_status khác rewritten.';
COMMENT ON COLUMN chat_answers.rewrite_status IS
  'skipped = lượt đầu (không có history) nên KHÔNG gọi model · unchanged = model xác nhận câu đã đứng độc lập · rewritten = đã thay chỉ trỏ bằng nội dung cụ thể · failed = model lỗi/quá tải/trả rác ⇒ đã lùi về câu gốc (KHÔNG phải lỗi của lượt hỏi).';
COMMENT ON COLUMN chat_answers.rewrite_ms IS
  'Mili-giây bước viết lại. Cộng THẲNG vào ttft_ms của câu hỏi tiếp vì nó chạy nối tiếp trước truy hồi — đọc cột này trước khi bàn chuyện tối ưu độ trễ.';
