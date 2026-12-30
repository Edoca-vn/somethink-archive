-- Migration 070: NỢ THU HỒI THƯỞNG (Đợt 18.2, chốt 17/09/2026). Idempotent.
--
-- Đợt 9 hứa "không truy thu phần đã tiêu" và thi hành bằng `max(0, …)` lúc ĐỌC số dư kho. Phần được tha
-- không được lưu ở đâu, nên lần cấp thưởng SAU âm thầm gánh nó. Từ đợt này truy thu thật: phần đã tiêu
-- của thưởng bị thu hồi là NỢ, số dư kho được phép âm (app/budget.py::kho_con_lai).
--
-- Nợ trả theo thứ tự:
--   1) lần cấp thưởng mới — tự động, vì số dư kho là phép cộng trừ trên sổ;
--   2) miễn phí kỳ còn lại của kỳ hiện tại, ghi ở bảng này;
--   3) miễn phí các kỳ sau, mỗi kỳ tối đa trọn hạn mức kỳ, cũng ghi ở bảng này.
--
-- 1) MỖI DÒNG LÀ MỘT PHÉP CHUYỂN: `tokens` token miễn phí của kỳ `term_start` (= `budget.dau_ky`) đã giữ
--    lại để trả nợ kho. Vì là chuyển, dòng này cộng vào CẢ HAI phía: số dư kho (`_KHO_CON_LAI_SQL`) và
--    miễn phí kỳ đã dùng của đúng kỳ đó (`_DA_DUNG_KY_SQL`). Sửa một phía mà quên phía kia là tạo token
--    từ hư không hoặc trừ người dùng hai lần.
--
-- 2) Chỉ ghi ở MỘT chỗ: `budget.settle_reward_debt`, gọi từ `tinh_han_muc` khi kho âm — tức ở lần đọc
--    hạn mức kế tiếp của người đó. Kỳ người đó không quay lại dùng chat thì không có dòng nào: nợ chỉ
--    giảm khi thật sự giữ lại token họ muốn dùng.
--
-- 3) VÌ SAO CẦN SỔ chứ không tính lúc đọc: không ghi phần đã trả thì kỳ nào cũng thấy nợ còn nguyên và
--    trừ mãi; còn dựng lại cả lịch sử theo kỳ lúc đọc thì đổi env trần kỳ là đổi luôn nợ quá khứ.
--
-- 4) Cùng nếp `contribution_reward_spend` (local_056): chỉ ghi thêm, CHECK > 0, xoá tài khoản thì xoá
--    theo (CASCADE). KHÔNG backfill: tài khoản đang được "tha" thành nợ ngay ở lần đọc đầu tiên.

CREATE TABLE IF NOT EXISTS reward_debt_repayments (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  term_start  DATE NOT NULL,
  tokens      INTEGER NOT NULL CHECK (tokens > 0),
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_reward_debt_repayments_user
  ON reward_debt_repayments (user_id, term_start);
