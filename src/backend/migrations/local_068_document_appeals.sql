-- Migration 068: KHÁNG NGHỊ (Đợt 14, 13/09/2026). Idempotent.
--
-- Đợt 13 cho người đóng góp đọc quyết định của admin nhưng không có chỗ hỏi lại. Bảng này chứa những
-- lá thư người đóng góp tự viết gửi "ADMIN Somethink", và câu trả lời của admin.
--
-- 1) MỘT THƯ = MỘT QUYẾT ĐỊNH BỊ KIỆN. `decision_at` chép đúng `documents.approval_reviewed_at` lúc gửi —
--    cả ba đường quyết (approve, reject, unapprove) đều ghi lại cột đó, còn chấp nhận kháng nghị thì
--    đặt nó về NULL, nên lần duyệt lại sinh ra một khoá mới. Hai luật chống lặp đã chốt với người dùng
--    nằm Ở INDEX, không nằm ở một câu `if`:
--      · uq_document_appeals_open     — mỗi tài liệu chỉ một thư ĐANG MỞ;
--      · uq_document_appeals_decision — mỗi quyết định chỉ kiện MỘT lần (admin giữ nguyên thì hết).
--    Hai lần bấm Gửi đua nhau vì thế đụng ràng buộc chứ không lọt thành hai thư.
--
-- 2) `snapshot` là NGUYÊN THẺ người dùng nhìn thấy lúc gửi (routes/contributions.py::_build_card).
--    Người ta kiện cái quyết định họ đang đọc; admin xử lý xong thì thẻ đổi, và câu "tôi chỉ được
--    20.000" phải đọc được cạnh đúng con số lúc đó. Chụp từ chính hàm dựng thẻ nên snapshot KHÔNG THỂ
--    chứa thứ người dùng không được thấy (mức đề xuất, điểm, bản trùng).
--
-- 3) KHÔNG có cột người nhận và KHÔNG có `user_id`. Thư luôn tới "ADMIN Somethink" — không ai nhắm được
--    vào một admin cụ thể — và người gửi luôn là `documents.uploaded_by`.
--
-- 4) Độ dài khoá bằng CHECK theo code point (`char_length`), khớp `len()` của Python sau `.strip()` ở
--    app/appeals.py. API trả 400 có câu chữ trước; CHECK là lưới thứ hai.
--
-- 5) ON DELETE CASCADE theo tài liệu: xoá tài liệu là thư đi theo, y như sổ thưởng — lệnh dọn dữ liệu
--    nháp và fixture test hiện có không phải biết bảng này.

CREATE TABLE IF NOT EXISTS document_appeals (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  decision_at TIMESTAMPTZ NOT NULL,
  subject     TEXT NOT NULL CHECK (char_length(subject) BETWEEN 1 AND 150),
  body        TEXT NOT NULL CHECK (char_length(body) BETWEEN 50 AND 5000),
  snapshot    JSONB NOT NULL,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  outcome     TEXT CHECK (outcome IN ('upheld', 'accepted')),
  reply       TEXT CHECK (char_length(reply) BETWEEN 1 AND 5000),
  answered_by UUID REFERENCES users(id) ON DELETE SET NULL,
  answered_at TIMESTAMPTZ,
  -- Trả lời là MỘT việc: có kết quả thì phải có câu trả lời và mốc trả lời, và ngược lại.
  -- `answered_by` đứng ngoài: tài khoản admin bị xoá thì cột về NULL mà thư vẫn là thư đã trả lời.
  CONSTRAINT document_appeals_answer_whole CHECK (
    (outcome IS NULL) = (reply IS NULL) AND (outcome IS NULL) = (answered_at IS NULL)
  )
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_document_appeals_open
  ON document_appeals (document_id) WHERE answered_at IS NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_document_appeals_decision
  ON document_appeals (document_id, decision_at);
