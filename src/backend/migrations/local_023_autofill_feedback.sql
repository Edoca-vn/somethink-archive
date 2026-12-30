-- Migration 023: bảng autofill_feedback — phản hồi người dùng về chất lượng auto-fill.
-- Tự chứa (denormalized): KHÔNG FK cứng để giữ feedback khi tài liệu bị xóa. id sinh ở Python (uuid4),
-- nhất quán với create_document_group. Idempotent: chạy lại an toàn.
CREATE TABLE IF NOT EXISTS autofill_feedback (
  id              UUID PRIMARY KEY,
  ref_kind        TEXT NOT NULL,                 -- 'document' | 'group'
  ref_id          UUID,                          -- id documents / document_groups (không FK)
  doc_type        TEXT,                          -- exam | link | book | slides | note
  course_id       TEXT,
  stored_filename TEXT,                          -- tên file mã hóa UUID (null cho group)
  sentiment       TEXT NOT NULL,                 -- 'like' | 'dislike'
  predicted       JSONB,                         -- metadata AI auto-fill dự đoán
  edited          JSONB,                         -- metadata user sửa (giá trị hiệu lực)
  reasons         TEXT[] NOT NULL DEFAULT '{}',  -- checklist điểm chưa tốt (chỉ dislike)
  comment         TEXT,                          -- nhận xét tự do
  created_by      UUID,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_autofill_feedback_created_at ON autofill_feedback (created_at DESC);
