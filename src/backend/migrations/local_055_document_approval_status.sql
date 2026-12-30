-- Migration 055: gate "admin xác nhận tay" cho tài liệu — điều kiện tính điểm đóng góp sau này
-- (xem app/routes/admin.py, mục approval). Chưa tính điểm/quy đổi gì ở đây, chỉ ghi trạng thái duyệt.
ALTER TABLE documents ADD COLUMN IF NOT EXISTS approval_status TEXT NOT NULL DEFAULT 'pending'
  CHECK (approval_status IN ('pending', 'approved', 'rejected'));
ALTER TABLE documents ADD COLUMN IF NOT EXISTS approval_reviewed_by UUID REFERENCES users(id);
ALTER TABLE documents ADD COLUMN IF NOT EXISTS approval_reviewed_at TIMESTAMPTZ;
ALTER TABLE documents ADD COLUMN IF NOT EXISTS approval_reject_reason TEXT;

-- Grandfather TOÀN BỘ tài liệu đã có TRƯỚC migration này — chỉ tài liệu upload SAU mốc này mới bắt đầu
-- ở 'pending' (DEFAULT). Một lần UPDATE tại thời điểm migrate là đủ, không cần script backfill riêng
-- (khác dedup/school_match: 2 tín hiệu đó cần đọc block OCR + fuzzy-match, không viết được bằng SQL thuần).
UPDATE documents SET approval_status = 'approved', approval_reviewed_at = now() WHERE approval_status = 'pending';

CREATE INDEX IF NOT EXISTS idx_documents_approval_pending ON documents (uploaded_at)
  WHERE approval_status = 'pending';
