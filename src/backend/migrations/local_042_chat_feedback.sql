-- 042 — Phản hồi 👍/👎 cho câu trả lời chatbot (nhóm E, 06/08/2026).
--
-- VÌ SAO PHẢI CÓ, và vì sao phải có NGAY ở đợt mở cửa chứ không để dành GĐ3:
-- Chất lượng chatbot đang được đo bằng HAI làn eval, và cả hai đều mù đúng ở CÙNG MỘT CHỖ —
-- mối nối truy hồi → sinh:
--   · evals/run.py        đo xếp hạng truy hồi rồi DỪNG, không bao giờ gọi tầng sinh.
--   · evals/run_generation đo tầng sinh trên context ĐÓNG BĂNG, không bao giờ chạy truy hồi.
-- Nghĩa là ca "truy hồi trả đúng 6 đề nhưng model bám nhầm đề" không làn nào bắt được, và
-- `tach_citation()` cũng không — nó chỉ kiểm marker nằm trong DẢI SỐ hợp lệ, không kiểm ĐÚNG ĐÍCH.
-- Người dùng thật là dụng cụ duy nhất nhìn được vào khe đó. Thu từ ngày mở cửa tốn thêm 0 công; thêm
-- sau ba tháng là mất trắng ba tháng dữ liệu.
--
-- TỰ CHỨA, KHÔNG FK về chat_answers — có chủ ý, và lý do mạnh hơn ở autofill_feedback (023):
-- migration 037 tuyên bố `chat_answers` là NHẬT KÝ NGHIỆM THU, "xoá sạch nó không làm hỏng tính năng
-- nào". Cho bảng này FK vào đó là biến câu tuyên bố ấy thành sai — dọn nhật ký sẽ kéo theo cả phản
-- hồi người dùng, thứ đắt hơn hẳn. Nên snapshot query/answer/nguồn vào đây và giữ answer_id như một
-- con trỏ MỀM để đối chiếu khi dòng gốc còn sống.
--
-- UNIQUE (answer_id, created_by): một người một ý kiến cho một câu trả lời. Endpoint dùng upsert nên
-- đổi ý 👍 → 👎 được, mà bấm 50 lần cũng chỉ ra một dòng.

CREATE TABLE IF NOT EXISTS chat_feedback (
  id          UUID PRIMARY KEY,                                 -- sinh ở Python (uuid4), như 023
  answer_id   UUID NOT NULL,                                    -- chat_answers.id — con trỏ MỀM
  sentiment   TEXT NOT NULL CHECK (sentiment IN ('up', 'down')),
  reasons     TEXT[] NOT NULL DEFAULT '{}',                      -- checklist (chỉ 👎)
  comment     TEXT,                                             -- nhận xét tự do
  query       TEXT,                                             -- snapshot: câu người dùng đã gõ
  answer      TEXT,                                             -- snapshot: câu trả lời bị chấm
  source_ids  UUID[] NOT NULL DEFAULT '{}',                     -- snapshot: nguồn đã TRẢ VỀ
  context_ids UUID[] NOT NULL DEFAULT '{}',                     -- snapshot: nguồn thật sự vào prompt
  model       TEXT,
  created_by  UUID,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (answer_id, created_by)
);

CREATE INDEX IF NOT EXISTS chat_feedback_created_idx ON chat_feedback (created_at DESC);

COMMENT ON TABLE chat_feedback IS
  'Phản hồi 👍/👎 của người dùng về một câu trả lời chatbot. Tự chứa (snapshot query/answer/nguồn), '
  'KHÔNG FK về chat_answers để dọn nhật ký không kéo mất phản hồi. Đây là dụng cụ DUY NHẤT nhìn được '
  'vào mối nối truy hồi→sinh — chỗ mù của cả hai làn eval.';
COMMENT ON COLUMN chat_feedback.answer_id IS
  'chat_answers.id, con trỏ MỀM (không FK). Dòng gốc còn sống thì join để đọc filters/citations/token; '
  'bị dọn rồi thì các cột snapshot ở đây vẫn đủ để đọc lại ca hỏng.';
COMMENT ON COLUMN chat_feedback.context_ids IS
  'Nguồn THẬT SỰ vào prompt (⊆ source_ids). So hai cột khi đọc một 👎 là cách nhanh nhất phân biệt '
  '"truy hồi trả sai" với "truy hồi đúng mà model bám nhầm nguồn" — hai lỗi cần hai cách chữa khác hẳn.';
