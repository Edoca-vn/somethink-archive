-- ============================================================
-- Migration 001: Initial schema
-- Run this in Supabase SQL Editor (Dashboard → SQL Editor)
-- ============================================================


-- ------------------------------------------------------------
-- Tables
-- ------------------------------------------------------------

CREATE TABLE faculties (
  id         TEXT PRIMARY KEY,
  name       TEXT NOT NULL,
  short_name TEXT NOT NULL,
  icon       TEXT NOT NULL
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

CREATE TABLE documents (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  course_id    TEXT        NOT NULL REFERENCES courses(id),
  uploaded_by  UUID        NOT NULL REFERENCES auth.users(id),
  image_url    TEXT        NOT NULL,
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

CREATE TABLE bookmarks (
  user_id    UUID        NOT NULL REFERENCES auth.users(id)  ON DELETE CASCADE,
  course_id  TEXT        NOT NULL REFERENCES courses(id)     ON DELETE CASCADE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, course_id)
);


-- ------------------------------------------------------------
-- Indexes
-- ------------------------------------------------------------

CREATE INDEX ON documents (course_id);
CREATE INDEX ON documents (uploaded_by);
CREATE INDEX ON document_ocr (course_code);
CREATE INDEX ON bookmarks (user_id);


-- ------------------------------------------------------------
-- Grants (expose tables to REST API / Data API)
-- ------------------------------------------------------------

GRANT USAGE ON SCHEMA public TO anon, authenticated;

GRANT SELECT                        ON faculties     TO anon, authenticated;
GRANT SELECT                        ON courses       TO anon, authenticated;
GRANT SELECT                        ON course_tags   TO anon, authenticated;
GRANT SELECT                        ON documents     TO anon, authenticated;
GRANT SELECT                        ON document_ocr  TO anon, authenticated;
GRANT INSERT, DELETE                ON documents     TO authenticated;
GRANT SELECT, INSERT, DELETE        ON bookmarks     TO authenticated;


-- ------------------------------------------------------------
-- Row-level Security
-- ------------------------------------------------------------

ALTER TABLE faculties     ENABLE ROW LEVEL SECURITY;
ALTER TABLE courses       ENABLE ROW LEVEL SECURITY;
ALTER TABLE course_tags   ENABLE ROW LEVEL SECURITY;
ALTER TABLE documents     ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_ocr  ENABLE ROW LEVEL SECURITY;
ALTER TABLE bookmarks     ENABLE ROW LEVEL SECURITY;

-- Faculties, courses, tags: public read
CREATE POLICY "public read" ON faculties   FOR SELECT USING (true);
CREATE POLICY "public read" ON courses     FOR SELECT USING (true);
CREATE POLICY "public read" ON course_tags FOR SELECT USING (true);

-- Documents: public read, chỉ owner upload/xóa
CREATE POLICY "public read"  ON documents FOR SELECT USING (true);
CREATE POLICY "auth upload"  ON documents FOR INSERT
  WITH CHECK (auth.uid() = uploaded_by);
CREATE POLICY "owner delete" ON documents FOR DELETE
  USING (auth.uid() = uploaded_by);

-- OCR: public read, chỉ service_role ghi (từ Python backend)
CREATE POLICY "public read" ON document_ocr FOR SELECT USING (true);

-- Bookmarks: mỗi user chỉ thao tác bookmark của mình
CREATE POLICY "owner all" ON bookmarks FOR ALL
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);


-- ------------------------------------------------------------
-- Storage bucket
-- ------------------------------------------------------------
-- Chạy lệnh này sau khi tạo bucket "exam-papers" trong Dashboard → Storage

-- INSERT INTO storage.buckets (id, name, public)
-- VALUES ('exam-papers', 'exam-papers', true);

-- CREATE POLICY "public read" ON storage.objects FOR SELECT
--   USING (bucket_id = 'exam-papers');

-- CREATE POLICY "auth upload" ON storage.objects FOR INSERT
--   WITH CHECK (bucket_id = 'exam-papers' AND auth.role() = 'authenticated');

-- CREATE POLICY "owner delete" ON storage.objects FOR DELETE
--   USING (bucket_id = 'exam-papers' AND auth.uid()::text = (storage.foldername(name))[1]);
