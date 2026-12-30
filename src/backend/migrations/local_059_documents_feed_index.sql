-- Migration 059: index cho cursor pagination của Bảng tin (feed cuộn vô hạn) — hỗ trợ cả điều kiện
-- so sánh tuple (uploaded_at, id) < (cursor) lẫn ORDER BY uploaded_at DESC, id DESC bằng index scan,
-- thay vì Postgres phải sort toàn bộ documents còn sống mỗi lần gọi.
CREATE INDEX IF NOT EXISTS idx_documents_feed_cursor ON documents (uploaded_at DESC, id DESC)
  WHERE deleted_at IS NULL;
