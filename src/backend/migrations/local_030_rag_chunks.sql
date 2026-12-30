-- Migration 030: Vector store cho RAG — document_chunks (pgvector) + embed_status tren documents.
-- Nguon text chunk: exam -> document_content.markdown (MinerU VLM, 029); book/slides -> pypdf/Gotenberg (sau).
-- Hang doi embed: documents.embed_status 'pending' -> pipeline chunk+embed -> 'done'/'failed'.
-- Yeu cau image DB co extension vector (src/db/Dockerfile). Idempotent.

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS document_chunks (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  document_id   UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  group_id      UUID REFERENCES document_groups(id) ON DELETE SET NULL,
  course_id     TEXT NOT NULL,          -- khoa gop COALESCE(sync_group, id) de khong tach pool trung
  doc_type      TEXT NOT NULL,
  chunk_index   INTEGER NOT NULL,
  content       TEXT   NOT NULL,
  token_count   INTEGER,
  embedding     vector(768),            -- gemini-embedding-001 @ output_dimensionality=768 (nullable: chunk truoc, embed sau)
  metadata      JSONB,                  -- academic_year, semester, exam_type, author, source_kind, topic, note_kind, part_order, faculty_id, page...
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (document_id, chunk_index)     -- idempotent re-ingest (xoa+tao lai hoac upsert theo doc+index)
);

-- Vector search (HNSW, cosine, toan tu <=>). Xay duoc ca khi bang rong.
CREATE INDEX IF NOT EXISTS document_chunks_embedding_idx
  ON document_chunks USING hnsw (embedding vector_cosine_ops);

-- Pre-filter metadata truoc vector search (RAG.md §5.2).
CREATE INDEX IF NOT EXISTS document_chunks_course_type_idx
  ON document_chunks (course_id, doc_type);

-- Trang thai embed tren tai lieu goc (mirror content_ocr_status o 029). Dong cu -> 'pending' cho backfill.
ALTER TABLE documents ADD COLUMN IF NOT EXISTS embed_status TEXT
  NOT NULL DEFAULT 'pending'
  CHECK (embed_status IN ('pending', 'done', 'failed', 'skipped'));

CREATE INDEX IF NOT EXISTS idx_documents_embed_pending
  ON documents (embed_status) WHERE embed_status = 'pending';
