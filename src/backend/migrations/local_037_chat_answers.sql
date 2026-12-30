-- Migration 037: nhật ký NGHIỆM THU cho GĐ2 (sinh câu trả lời + trích dẫn).
--
-- Vì sao cần một cái bảng chỉ để ghi log: GĐ1 (truy hồi) đo được TẤT ĐỊNH và MIỄN PHÍ nên có
-- src/backend/evals/ — vector đóng băng, chạy lại bao nhiêu lần cũng ra đúng con số. GĐ2 thì KHÔNG
-- được cả hai: model sinh có nhiệt độ, và mỗi lần chấm là một lần trả tiền. Nên làn đo của GĐ2 là
-- ĐỌC TAY, và đọc tay thì phải có chỗ mà đọc. Đợt đầu chưa có giao diện hội thoại ⇒ không có bảng
-- này thì câu trả lời trôi qua stdout của curl rồi mất.
--
-- ⚠ ĐÂY KHÔNG PHẢI BỘ NHỚ HỘI THOẠI. /api/chat là stateless — client tự giữ lịch sử và gửi kèm.
-- Bảng này chỉ để người vận hành soi lại chất lượng; xoá sạch nó không làm hỏng tính năng nào.
--
-- 🚨 ĐÍNH CHÍNH 06/08/2026 — CÂU NGAY TRÊN NAY ĐÃ SAI. Giữ nguyên chữ để đọc được lịch sử quyết định,
-- nhưng ĐỪNG tin nó nữa. `chat_answers` giờ KHÔNG vứt được, vì hai lý do độc lập:
--   · nhóm E (migration 041) — `app/budget.py` đọc bảng này làm TRẦN CHI TIÊU token/ngày. Xoá dòng
--     đồng nghĩa với hoàn lại trần, tức in token.
--   · nhóm F1 (migration 043) — bảng này là NỘI DUNG hội thoại người dùng đọc lại được.
-- Hệ quả cần biết: `chat_feedback` (migration 042) cố ý KHÔNG có khoá ngoại về đây CHÍNH VÌ tuyên bố
-- cũ ở trên. Lý do đó nay không còn; nếu sau này thêm FK thì đó là một quyết định mới, không phải
-- sửa sai. Xem `COMMENT ON TABLE chat_answers` trong local_043 — bản trong DB đã được ghi đè.
--
-- Hai cột đáng chú ý:
--   · source_ids vs context_ids — nguồn TRẢ VỀ vs nguồn THẬT SỰ đưa vào prompt. Chúng khác nhau vì
--     tài liệu chưa chunk (kênh metadata) không có lấy một chữ nào để đọc. So hai cột này là cách
--     nhanh nhất kiểm chứng rằng model không được phép trích dẫn thứ nó chưa từng thấy.
--   · dropped — chỉ số citation model bịa ra ngoài dải hợp lệ. Cột này biến gotcha #10 (bịa nguồn)
--     từ một nỗi lo thành một con số đếm được: SELECT count(*) WHERE dropped <> '{}'.

CREATE TABLE IF NOT EXISTS chat_answers (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id       UUID REFERENCES users(id) ON DELETE SET NULL,
  query         TEXT NOT NULL,
  filters       JSONB,
  relaxed       TEXT[]  NOT NULL DEFAULT '{}',
  used_vector   BOOLEAN NOT NULL,
  mode          TEXT    NOT NULL CHECK (mode IN ('list', 'generate')),
  source_ids    UUID[]  NOT NULL DEFAULT '{}',
  context_ids   UUID[]  NOT NULL DEFAULT '{}',
  answer        TEXT,
  citations     INT[]   NOT NULL DEFAULT '{}',
  dropped       INT[]   NOT NULL DEFAULT '{}',
  model         TEXT,
  prompt_tokens INT,
  output_tokens INT,
  ttft_ms       INT,
  latency_ms    INT,
  error         TEXT,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS chat_answers_created_idx ON chat_answers (created_at DESC);

COMMENT ON TABLE chat_answers IS
  'Nhật ký nghiệm thu GĐ2: mỗi lượt hỏi ở POST /api/chat ghi một dòng để ĐỌC TAY đánh giá chất lượng câu trả lời. KHÔNG phải bộ nhớ hội thoại (endpoint stateless, client giữ lịch sử) — xoá bảng không làm hỏng tính năng nào.';
COMMENT ON COLUMN chat_answers.mode IS
  'list = câu thuần metadata, KHÔNG gọi model (0 đồng, answer/model NULL). generate = có gọi model sinh.';
COMMENT ON COLUMN chat_answers.source_ids IS
  'MỌI tài liệu trả về cho người dùng, theo đúng thứ hạng.';
COMMENT ON COLUMN chat_answers.context_ids IS
  'Tập CON của source_ids thật sự được đưa vào prompt (chỉ tài liệu đã chunk, tức có text để đọc). Tài liệu ở đây mới được phép trích dẫn — xem app/answering.py.';
COMMENT ON COLUMN chat_answers.citations IS
  'Chỉ số [^n] HỢP LỆ mà model đã dùng (n trỏ vào context_ids theo thứ tự 1-based).';
COMMENT ON COLUMN chat_answers.dropped IS
  'Chỉ số [^n] model bịa ra NGOÀI dải hợp lệ. Khác rỗng = model đang cố trích dẫn nguồn không tồn tại (docs/RAG.md gotcha #10).';
COMMENT ON COLUMN chat_answers.ttft_ms IS
  'Mili-giây tới token ĐẦU TIÊN. Núm thinking_budget ảnh hưởng thẳng vào đây — đo trước rồi hãy chỉnh.';
COMMENT ON COLUMN chat_answers.error IS
  'NULL = trọn vẹn. client_disconnected = người dùng ngắt giữa dòng (answer giữ phần đã sinh được).';
