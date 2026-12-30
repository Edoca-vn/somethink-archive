-- Migration 062: THU HỒI grant thưởng điểm-đóng-góp (Đợt 9, chốt 28/08/2026).
--
-- Vì sao là 3 cột đánh dấu chứ không phải một "grant âm" bù trừ: cả hai sổ ở migration 056 đều cố ý
-- append-only VÀ có CHECK chặn số âm —
--     contribution_reward_grants.granted_tokens INT NOT NULL CHECK (granted_tokens >= 0)
--     contribution_reward_spend.so_token        INT NOT NULL CHECK (so_token > 0)
-- nên không có cách nào ghi một dòng bù trừ. Đánh dấu cũng giữ được nguyên bản ghi gốc (tier, reason,
-- granted_tokens, granted_at) để dựng lại lịch sử — đúng tinh thần "sổ chỉ ghi thêm, không ghi đè".
--
-- 🚨 TỪ NAY: MỌI phép cộng `granted_tokens` phải kèm `AND revoked_at IS NULL`, nếu không thì token đã
-- thu hồi vẫn tiêu được. Hiện có ĐÚNG MỘT chỗ như vậy: app/budget.py::_KHO_CON_LAI_SQL.
--
-- 🚨 CỐ Ý KHÔNG lọc revoked_at ở app/contribution_reward.py::_DEM_FULL_TRONG_KY_SQL (trần 30 tài liệu
-- mức full mỗi kỳ). Quyết định người dùng (b) 28/08/2026: grant bị thu hồi VẪN ăn suất của kỳ đó —
-- farm rồi bị bắt thì không được reset quota. Đừng "sửa cho nhất quán" với câu trên.
--
-- KHÔNG hồi tố: không UPDATE dòng nào. Không index mới — idx_reward_grants_user (056) vẫn phục vụ đủ.
ALTER TABLE contribution_reward_grants
  ADD COLUMN IF NOT EXISTS revoked_at     TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS revoked_by     UUID REFERENCES users(id) ON DELETE SET NULL,
  ADD COLUMN IF NOT EXISTS revoked_reason TEXT;
