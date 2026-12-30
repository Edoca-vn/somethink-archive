-- Migration 016: bảng document_groups (bộ giáo trình/slides nhiều phần) + liên kết từ documents.
-- Một "bộ" gom nhiều tài liệu cùng course + cùng doc_type, có thứ tự đọc (part_order).
-- Tác giả + tên bộ sống ở group (nhập một lần); mỗi phần giữ metadata.topic làm nhãn phần.
-- doc_type group cho cả 'slides' từ đầu (future-proof), dù đợt này chỉ tạo bộ 'book'.
-- Idempotent: chạy lại an toàn.

CREATE TABLE IF NOT EXISTS document_groups (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  course_id   TEXT        NOT NULL REFERENCES courses(id),
  doc_type    TEXT        NOT NULL DEFAULT 'book' CHECK (doc_type IN ('book', 'slides')),
  title       TEXT        NOT NULL,
  author      TEXT,
  source_kind TEXT        CHECK (source_kind IN ('published', 'self_authored')),
  created_by  UUID,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_document_groups_course ON document_groups (course_id);

-- Bộ tạo trước cột source_kind (nếu có) → vá cột (idempotent).
ALTER TABLE document_groups ADD COLUMN IF NOT EXISTS source_kind TEXT
  CHECK (source_kind IN ('published', 'self_authored'));

-- ON DELETE SET NULL: xóa bộ → các phần thành book lẻ (không mất tài liệu).
ALTER TABLE documents ADD COLUMN IF NOT EXISTS group_id UUID
  REFERENCES document_groups(id) ON DELETE SET NULL;
ALTER TABLE documents ADD COLUMN IF NOT EXISTS part_order INTEGER;

CREATE INDEX IF NOT EXISTS idx_documents_group ON documents (group_id);
