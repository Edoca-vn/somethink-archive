-- Migration 073 (/chat Đợt B một phần, chốt 02/10/2026): người dùng GHIM và ĐỔI TÊN được hội thoại của
-- mình, cả hai qua PATCH /api/chat/conversations/{id} (app/conversations.py::sua). Idempotent, chỉ thêm một
-- cột NULL (không viết lại bảng) và ghi đè COMMENT.
--
-- `pinned_at`: NULL = chưa ghim; có giá trị = lúc ghim, dùng luôn làm thứ tự nhóm "Đã ghim" trên thanh bên
-- (ghim sau đứng trên). Hỏi tiếp một cuộc đang ghim không đổi cột này, nên nó không nhảy chỗ trong nhóm.
-- Trần 10 cuộc ghim mỗi người giữ ở app/conversations.py (MAX_GHIM, khoá advisory theo người) chứ không
-- bằng ràng buộc DB: phép đếm phải bỏ qua cuộc đã xoá mềm, CHECK không đếm được qua các dòng.
--
-- KHÔNG thêm index: danh sách ghim lọc theo user_id trước (chat_conversations_user_idx), mà mỗi người chỉ có
-- vài cuộc (đo prod 02/10/2026: 6 người có hội thoại, mỗi người đúng 1 cuộc).
ALTER TABLE chat_conversations ADD COLUMN IF NOT EXISTS pinned_at TIMESTAMPTZ;

COMMENT ON COLUMN chat_conversations.pinned_at IS
  'Lúc người dùng ghim hội thoại; NULL = chưa ghim. Xếp nhóm "Đã ghim" (ghim sau đứng trên), hỏi tiếp không đổi. Tối đa 10 cuộc ghim chưa xoá mỗi người, giữ ở app/conversations.py::sua. Xoá mềm một cuộc đang ghim là nhả chỗ.';
COMMENT ON COLUMN chat_conversations.title IS
  'Lúc tạo: cắt từ câu hỏi đầu tiên (app/conversations.py::dat_ten). Từ migration 073 người dùng đổi được qua PATCH: 1–80 ký tự, gộp khoảng trắng, không ký tự điều khiển. Hỏi tiếp KHÔNG ghi lại cột này. CỐ Ý không nhờ model đặt tên: mỗi hội thoại sẽ tốn thêm một lệnh gọi, tính vào đúng cái trần chi tiêu đang đi bảo vệ.';

-- ── ĐÍNH CHÍNH migration 043 ─────────────────────────────────────────────────────────────────────
-- 043 viết: "Bảng này vì thế chỉ có đúng hai đường ghi: INSERT lúc tạo hội thoại, UPDATE `deleted_at` lúc
-- xoá". Từ migration này là BỐN: thêm UPDATE `title` và UPDATE `pinned_at`, cả hai chỉ qua PATCH. Lý do
-- của 043 vẫn đứng nguyên: không cột nào của bảng này được ghi trong routes/chat.py::_ghi_log (hàm nuốt mọi
-- lỗi), nên không cột nào ghi hụt trong im lặng. Danh sách vẫn xếp theo max(chat_answers.created_at);
-- `pinned_at` chỉ xếp riêng nhóm ghim.
COMMENT ON TABLE chat_conversations IS
  'Hội thoại chatbot của người dùng, sống vĩnh viễn. Xoá phía người dùng là xoá MỀM (deleted_at) và KHÔNG đụng chat_answers — xoá dòng chi phí đồng nghĩa với hoàn lại trần token (app/budget.py). Không có updated_at: suy từ max(chat_answers.created_at). Bốn đường ghi: INSERT lúc tạo, deleted_at lúc xoá, title và pinned_at qua PATCH /api/chat/conversations/{id}.';
