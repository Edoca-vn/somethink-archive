-- Migration 029: OCR TOÀN VĂN → Markdown (module src/ocr, nguồn MinerU cloud VLM) phục vụ RAG.
-- Tách khỏi document_ocr (chỉ chứa metadata): đây là NỘI DUNG đầy đủ + blocks (bbox) từng đoạn.
-- Hàng đợi: documents.content_ocr_status 'pending' (chờ) → src/ocr xử lý → 'done' (hoặc 'failed').
-- Dòng cũ → 'pending' nhờ DEFAULT (để backfill nhặt); worker chỉ lấy doc_type='exam'. Idempotent.

ALTER TABLE documents ADD COLUMN IF NOT EXISTS content_ocr_status TEXT
  NOT NULL DEFAULT 'pending'
  CHECK (content_ocr_status IN ('pending', 'done', 'failed', 'skipped'));

CREATE TABLE IF NOT EXISTS document_content (
  document_id   UUID PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
  markdown      TEXT NOT NULL,
  blocks        JSONB,               -- content_list.json: [{type,text,bbox,page_idx}] — GIỮ bbox cho classifier
  model_version TEXT,                -- 'vlm' | 'pipeline'
  source        TEXT,                -- 'mineru.net'
  page_count    INTEGER,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Lọc nhanh đề đang chờ OCR toàn văn (đa số dòng sẽ chuyển 'done', partial index gọn).
CREATE INDEX IF NOT EXISTS idx_documents_content_ocr_pending
  ON documents (content_ocr_status) WHERE content_ocr_status = 'pending';
