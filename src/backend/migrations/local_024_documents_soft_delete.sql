-- Migration 024: soft-delete tài liệu ("ngừng chia sẻ"). deleted_at NULL = đang chia sẻ; có giá trị =
-- đã gỡ (ẩn khỏi MỌI trang công khai + bộ đếm) nhưng GIỮ bản ghi để phân tích. Không tự purge. Idempotent.
ALTER TABLE documents ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ;
-- Partial index: đa số bản ghi deleted_at NULL → lọc "còn sống" theo môn nhanh.
CREATE INDEX IF NOT EXISTS idx_documents_live ON documents (course_id) WHERE deleted_at IS NULL;
