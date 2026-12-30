-- Migration 033: RANH GIỚI BÀI (segmentation) cho trang duyệt OCR — nền tảng "1 bài = 1 chunk".
-- Bối cảnh: block MinerU là đơn vị DUYỆT, còn đơn vị EMBED/RAG là "bài" (câu hỏi) — một bài trải
-- trên 1 hoặc nhiều block. Bảng này lưu ĐIỂM MỞ ĐẦU mỗi bài trong "tài liệu hiệu lực" (block gốc
-- ⊕ verdict/override ⊕ block chèn theo thứ tự đọc). Mọi item TỪ một ranh giới tới ngay trước ranh
-- giới kế = một bài = một chunk. Bước embed sau (chưa làm) đọc bảng này để cắt chunk.
--
-- Như document_block_reviews/inserts: KHÔNG đụng document_content.blocks; mang blocks_hash để TỰ STALE
-- khi re-OCR (worker OCR không cần biết bảng này). Auto-detect (Câu/Bài N, "N.", header + phần TN/TL)
-- chỉ là GỢI Ý tính tại chỗ ở GET /review — CHỈ ghi vào bảng khi admin sửa/lưu (source='manual'),
-- hoặc lưu nguyên gợi ý khi sign-off (source='auto'). Idempotent.

CREATE TABLE IF NOT EXISTS document_bai_boundaries (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  -- "Một bài BẮT ĐẦU tại item này" — neo vào ĐÚNG MỘT trong hai:
  block_index INTEGER,                        -- bài mở đầu tại block gốc index này
  insert_id   UUID REFERENCES document_block_inserts(id) ON DELETE CASCADE,  -- hoặc tại block chèn
  label       TEXT,                           -- "Câu 1" (auto/sửa tay); null = suy từ text
  section     TEXT,                           -- "trắc nghiệm"/"tự luận"… (metadata cho chunk; optional)
  source      TEXT NOT NULL DEFAULT 'manual' CHECK (source IN ('auto', 'manual')),
  blocks_hash TEXT NOT NULL,                  -- md5(blocks::text) lúc lưu; lệch = stale (như review/insert)
  created_by  UUID REFERENCES users(id) ON DELETE SET NULL,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK ((block_index IS NULL) <> (insert_id IS NULL))         -- đúng 1 neo
);

-- Mỗi item (block gốc hoặc block chèn) tối đa là điểm mở đầu của MỘT bài.
CREATE UNIQUE INDEX IF NOT EXISTS uq_bai_block
  ON document_bai_boundaries (document_id, block_index) WHERE block_index IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_bai_insert
  ON document_bai_boundaries (document_id, insert_id)  WHERE insert_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_bai_doc ON document_bai_boundaries (document_id);
