-- Migration 043 (nhóm F1, 06/08/2026): hội thoại chatbot sống VĨNH VIỄN ở server.
--
-- Vì sao không để client tự giữ như GĐ2: hệ ĐIỂM-ĐÓNG-GÓP sắp tới biến token thành thứ người dùng
-- đổi công sức ra để có. Cái đã trả giá để tạo ra thì không được bay mất khi F5, và không được nằm
-- trong sessionStorage của đúng một cái máy.
--
-- ⚠ Đây KHÔNG phải bộ nhớ hội thoại của MODEL. Lời nhắc vẫn chỉ nhận `MAX_HISTORY_TURNS = 4` lượt gần
-- nhất do client gửi kèm (app/answering.py). Lưu vĩnh viễn ≠ nhớ vĩnh viễn — bảng này là thứ NGƯỜI
-- đọc lại được, không phải thứ model nhớ.

CREATE TABLE IF NOT EXISTS chat_conversations (
  id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id    UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  title      TEXT NOT NULL,           -- cắt từ câu hỏi ĐẦU TIÊN, không gọi model (xem app/conversations.py)
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  deleted_at TIMESTAMPTZ              -- xoá MỀM; xem khối 🚨 bên dưới
);

-- 🚨 `ON DELETE SET NULL`, TUYỆT ĐỐI KHÔNG PHẢI `CASCADE`. Đây là chốt chặn chống HOÀN TRẦN, không
-- phải lựa chọn thẩm mỹ.
--
-- `app/budget.py::da_dung()` cộng token bằng `sum(...) FROM chat_answers WHERE created_at >= đầu
-- ngày` — tức SỔ CÁI CHÍNH LÀ CÁI TRẦN. Nếu xoá một hội thoại mà kéo theo các dòng `chat_answers`
-- của nó, đường đi này mở ra:
--
--     hỏi tới khi chạm trần → xoá hội thoại → sổ cái tụt về 0 → hỏi tiếp, vô hạn.
--
-- Không cảnh báo, không log, và là thao tác MỘT NÚT BẤM mà giao diện (nhóm F2) sắp làm ra. Càng đúng
-- hơn khi hệ điểm ra đời: lúc đó xoá hội thoại chính là IN ĐIỂM.
-- `SET NULL` khiến ngay cả một lệnh `DELETE FROM chat_conversations` gõ tay cũng chỉ làm mồ côi cái
-- NHÃN, không giết được dòng chi phí. Đường xoá dành cho người dùng thì là xoá mềm (`deleted_at`),
-- không đụng tới `chat_answers` một dòng nào.
ALTER TABLE chat_answers
  ADD COLUMN IF NOT EXISTS conversation_id UUID
    REFERENCES chat_conversations(id) ON DELETE SET NULL;

-- Đọc lại một hội thoại = quét các lượt của nó theo thứ tự thời gian.
CREATE INDEX IF NOT EXISTS chat_answers_conv_idx
  ON chat_answers (conversation_id, created_at);

-- Danh sách hội thoại của một người. Partial index vì mọi truy vấn đọc đều lọc `deleted_at IS NULL`.
CREATE INDEX IF NOT EXISTS chat_conversations_user_idx
  ON chat_conversations (user_id, created_at DESC) WHERE deleted_at IS NULL;

-- CỐ Ý KHÔNG có cột `updated_at`. Thứ tự danh sách suy từ `max(chat_answers.created_at)` của chính
-- hội thoại đó. Cột lưu sẵn sẽ phải được ghi trong `routes/chat.py::_ghi_log`, mà hàm đó NUỐT MỌI
-- LỖI có chủ ý (nhật ký không được làm hỏng câu trả lời đã gửi đi) ⇒ ghi hụt một lần là danh sách
-- xếp sai vĩnh viễn, trong im lặng. Bảng này vì thế chỉ có đúng hai đường ghi: INSERT lúc tạo hội
-- thoại, UPDATE `deleted_at` lúc xoá.

COMMENT ON TABLE chat_conversations IS
  'Hội thoại chatbot của người dùng, sống vĩnh viễn. Xoá phía người dùng là xoá MỀM (deleted_at) và KHÔNG đụng chat_answers — xoá dòng chi phí đồng nghĩa với hoàn lại trần token (app/budget.py). Không có updated_at: suy từ max(chat_answers.created_at).';
COMMENT ON COLUMN chat_conversations.title IS
  'Cắt từ câu hỏi đầu tiên, tối đa 80 ký tự. CỐ Ý không nhờ model đặt tên: mỗi hội thoại sẽ tốn thêm một lệnh gọi, tính vào đúng cái trần chi tiêu đang đi bảo vệ.';
COMMENT ON COLUMN chat_conversations.deleted_at IS
  'Người dùng đã xoá khỏi tầm mắt mình. Dòng chat_answers bên dưới vẫn nguyên vẹn — trần chi tiêu vẫn đếm chúng.';
COMMENT ON COLUMN chat_answers.conversation_id IS
  'Hội thoại chứa lượt này. NULL = lượt trước migration 043, hoặc hội thoại đã bị xoá CỨNG (FK là ON DELETE SET NULL để dòng chi phí không bao giờ chết theo).';

-- ── ĐÍNH CHÍNH migration 037 ─────────────────────────────────────────────────────────────────────
-- 037 tuyên bố `chat_answers` là nhật ký nghiệm thu vứt được: "xoá sạch nó không làm hỏng tính năng
-- nào". Câu đó nay SAI vì HAI lý do độc lập, và nó không chỉ nằm trong file .sql mà còn sống trong
-- COMMENT của DB đang chạy — phải ghi đè, không thể chỉ sửa file.
--
-- Vì sao đáng công đính chính: chính tuyên bố đó là lý do `chat_feedback` CỐ Ý không có khoá ngoại
-- về `chat_answers` (migration 042). Để nó nằm im là gài bẫy người sửa sau.
COMMENT ON TABLE chat_answers IS
  'Sổ cái lượt hỏi POST /api/chat. Từ migration 043 (nhóm F1) bảng này KHÔNG còn vứt được, vì hai lý do độc lập: (1) app/budget.py đọc nó làm trần chi tiêu token/ngày — xoá dòng là hoàn lại trần; (2) nó là NỘI DUNG hội thoại mà người dùng đọc lại được (chat_conversations). Tuyên bố "xoá sạch không làm hỏng tính năng nào" ở migration 037 nay SAI, đã rút. Mọi job dọn dẹp/retention KHÔNG được đụng tới các dòng của ngày hiện tại theo giờ Việt Nam.';
