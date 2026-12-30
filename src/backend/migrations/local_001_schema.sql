-- ============================================================
-- Local Postgres schema (no Supabase deps)
-- ============================================================

CREATE TABLE faculties (
  id         TEXT PRIMARY KEY,
  name       TEXT NOT NULL,
  short_name TEXT NOT NULL,
  icon       TEXT NOT NULL,
  sort_order INTEGER NOT NULL DEFAULT 99
);

CREATE TABLE courses (
  id          TEXT PRIMARY KEY,
  name        TEXT NOT NULL,
  code        TEXT NOT NULL UNIQUE,
  credits     INTEGER NOT NULL,
  faculty_id  TEXT NOT NULL REFERENCES faculties(id),
  description TEXT NOT NULL DEFAULT ''
);

CREATE TABLE course_tags (
  course_id  TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
  tag        TEXT NOT NULL,
  PRIMARY KEY (course_id, tag)
);

-- Documents: uploaded_by sẽ thêm FK khi có bảng users (sau khi làm auth)
CREATE TABLE documents (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  course_id    TEXT        NOT NULL REFERENCES courses(id),
  uploaded_by  UUID,
  image_path   TEXT        NOT NULL,
  ocr_status   TEXT        NOT NULL DEFAULT 'pending'
                           CHECK (ocr_status IN ('pending', 'done', 'failed')),
  uploaded_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE document_ocr (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  document_id   UUID NOT NULL UNIQUE REFERENCES documents(id) ON DELETE CASCADE,
  subject_name  TEXT,
  course_code   TEXT,
  exam_year     INTEGER,
  semester      TEXT,
  raw_text      TEXT
);

CREATE INDEX ON documents (course_id);
CREATE INDEX ON documents (uploaded_by);
CREATE INDEX ON document_ocr (course_code);
