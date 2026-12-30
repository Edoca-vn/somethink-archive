-- Migration 056: sổ cái THƯỞNG điểm-đóng-góp cho exam HUS (đợt 1, chỉ doc_type='exam').
-- Xem app/contribution_reward.py cho luồng tính tier + app/budget.py cho cách kho này được TIÊU DẦN
-- (KHÔNG reset theo ngày, khác cơ chế trần ngày hiện có ở NGAN_SACH_NGUOI_*).
--
-- KHÔNG hồi tố: không có UPDATE/backfill nào ở migration này (khác migration 055) — tài liệu đã
-- approved TRƯỚC khi tính năng này chạy sẽ không được đánh giá thưởng lại, xem Context trong plan kỹ
-- thuật (chốt cùng người dùng 21/08/2026).
CREATE TABLE IF NOT EXISTS contribution_reward_grants (
  id                        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  document_id               UUID NOT NULL UNIQUE REFERENCES documents(id) ON DELETE CASCADE,
  user_id                   UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  tier                      TEXT NOT NULL CHECK (tier IN ('full', 'reduced', 'expired')),
  reason                    TEXT NOT NULL,   -- 'new_complete_metadata' / 'new_incomplete_metadata' /
                                              -- 'duplicate_in_window' / 'duplicate_window_expired'
  granted_tokens            INT  NOT NULL CHECK (granted_tokens >= 0),
  duplicate_of_document_id  UUID REFERENCES documents(id) ON DELETE SET NULL,
  academic_year             TEXT,   -- snapshot audit tại lúc cấp — KHÔNG unique, không còn khái niệm
  semester                  TEXT,   -- "đầu tiên cho 1 tổ hợp metadata" (đã bỏ, xem Context trong plan).
  exam_type                 TEXT,
  granted_at                TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- UNIQUE(document_id) = chốt "một document chỉ được đánh giá thưởng ĐÚNG MỘT LẦN", dù việc tính thưởng
-- được kích hoạt từ 2 đường độc lập không đảm bảo thứ tự (app/ocr_trigger.py + app/routes/admin.py) —
-- xem app/contribution_reward.py::try_grant_for_document.

CREATE INDEX IF NOT EXISTS idx_reward_grants_user ON contribution_reward_grants (user_id);

CREATE TABLE IF NOT EXISTS contribution_reward_spend (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  answer_id   UUID REFERENCES chat_answers(id) ON DELETE SET NULL,  -- audit best-effort, không bắt buộc
  so_token    INT  NOT NULL CHECK (so_token > 0),  -- chỉ ghi khi thực sự trừ kho (app/budget.py::ghi_kho_tru)
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_reward_spend_user ON contribution_reward_spend (user_id);
