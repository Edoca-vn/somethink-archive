-- Migration 064: ADMIN CẦM QUYỀN QUYẾT THƯỞNG (Đợt 11, chốt 09/09/2026).
--
-- Cú lật: trước đây một cú bấm "Phê duyệt" vừa đưa tài liệu vào thư viện VỪA tự chi 50.000 token
-- theo cây quyết định cứng trong app/contribution_reward.py. Từ nay hệ thống chỉ GỢI Ý một con số
-- (app/reward_rubric.py, thang điểm bốn trục), admin gõ mức thực cấp và phải giải thích khi lệch.
--
-- ══ VÌ SAO BỎ UNIQUE(document_id) ══════════════════════════════════════════════════════════════
-- Ràng buộc đó (local_056) sinh ra để chống MỘT thứ: hai đường kích hoạt độc lập, không đảm bảo thứ
-- tự (app/ocr_trigger.py::claim_and_run và app/routes/admin.py::approve_document) cùng gọi cấp thưởng
-- cho một tài liệu. Đợt này XOÁ HẲN cả hai đường tự cấp, nên lý do tồn tại của nó biến mất — trong
-- khi cái giá thì mới xuất hiện: "cấp phần chênh khi duyệt lại" (Đợt 12/16) cần nhiều dòng cộng dồn,
-- và sổ append-only không cho phép UPDATE dòng cũ.
--
-- 🚨 BẤT BIẾN "MỘT DOCUMENT CÓ ĐÚNG MỘT DÒNG GRANT" ĐÃ MẤT. Đúng bốn chỗ từng dựa vào nó, tất cả đã
-- được sửa TRONG CÙNG ĐỢT — nếu bạn thấy chỗ nào quay về LEFT JOIN thẳng thì đó là hồi quy:
--     app/dedup.py::find_best_duplicate       — nhánh grant đổi sang EXISTS (JOIN sẽ nhân bản ứng viên)
--     app/routes/admin.py::_TRUNG_HASH_SQL    — da_tung_thuong/thuong_da_thu_hoi đổi sang EXISTS
--     app/routes/admin.py::list_approval_docs — đổi sang LEFT JOIN LATERAL gom tổng, nếu không danh
--                                               sách duyệt sẽ nhân đôi dòng mà không có gì báo lỗi
--     app/routes/admin.py::unapprove_document — thu hồi MỌI dòng, RETURNING đổi sang sum()
-- app/budget.py::_KHO_CON_LAI_SQL đã là sum() nên đúng sẵn với nhiều dòng — không phải sửa.
--
-- "Không hạ mức đã cấp" từ nay được thi hành bằng chính hình dạng của sổ: mỗi dòng là PHẦN CHÊNH và
-- CHECK (granted_tokens >= 0) có sẵn từ local_056 chặn mọi dòng âm.
--
-- KHÔNG hồi tố: không UPDATE dòng nào. Grant cũ giữ nguyên tier/reason của cây quyết định cũ; dòng
-- mới để trống hai cột đó và kể câu chuyện bằng `tags` + `score` + `suggested_tokens`.

ALTER TABLE contribution_reward_grants
  DROP CONSTRAINT IF EXISTS contribution_reward_grants_document_id_key;

-- UNIQUE mang theo index của nó; các câu truy vấn theo document_id (thu hồi, đọc tổng đã cấp, khối
-- trùng hash) vẫn cần một index, nên dựng lại bản không-unique.
CREATE INDEX IF NOT EXISTS idx_reward_grants_document
  ON contribution_reward_grants (document_id);

-- tier/reason là từ vựng của cây quyết định CŨ ('full'/'reduced'/'expired'). Không xoá cột — dữ liệu
-- lịch sử vẫn phải đọc được — nhưng thôi bắt buộc, vì quyết định mới không còn khái niệm bậc nào cả.
ALTER TABLE contribution_reward_grants
  DROP CONSTRAINT IF EXISTS contribution_reward_grants_tier_check;
ALTER TABLE contribution_reward_grants ALTER COLUMN tier   DROP NOT NULL;
ALTER TABLE contribution_reward_grants ALTER COLUMN reason DROP NOT NULL;

-- Hai đại lượng phải TÁCH RỜI và lưu cả hai: mức MÁY đề xuất và mức ADMIN thực cấp. Chênh lệch giữa
-- chúng cộng với `approval_message` chính là toàn bộ vật chứng mà Đợt 14 (kháng nghị) sẽ đối chiếu.
--   suggested_tokens NULL = không có mức đề xuất (loại tài liệu chưa có tầng gợi ý — xem Đợt 19,
--                           hoặc chưa chấm xong trục nào đó). Khi NULL thì luật "bắt buộc giải thích
--                           khi lệch" tạm thời không đòi hỏi gì.
--   score            NUMERIC(5,4) — điểm 0..1 ở đúng độ chính xác mà app/reward_rubric.py sinh ra.
--   tags             JSONB mảng mã tag đã tick lúc quyết. Chụp lại chứ không tính lại: tín hiệu đầu
--                    vào (dedup, metadata, số đo OCR) đều đổi được sau lưng, mà tiền thì đã chi.
ALTER TABLE contribution_reward_grants
  ADD COLUMN IF NOT EXISTS suggested_tokens INT,
  ADD COLUMN IF NOT EXISTS score            NUMERIC(5,4),
  ADD COLUMN IF NOT EXISTS tags             JSONB,
  ADD COLUMN IF NOT EXISTS approval_message TEXT,
  ADD COLUMN IF NOT EXISTS granted_by       UUID REFERENCES users(id) ON DELETE SET NULL;
