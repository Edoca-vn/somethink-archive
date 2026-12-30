-- Migration 032: LỚP PHỦ duyệt OCR mở rộng — đổi loại Text↔Heading + chèn block thủ công.
-- Bối cảnh: MinerU (1) nhận nhầm tiêu đề thành đoạn thường (bỏ sót text_level) và (2) đôi khi sót
-- hẳn 1 vùng nội dung. Cả hai đều sửa ở LỚP PHỦ (không đụng document_content.blocks — bất biến,
-- re-OCR upsert đè) để không phá blocks_hash/optimistic-lock. Idempotent.

-- (a) Override loại trên review sẵn có: cho phép "GIỮ block nhưng đổi loại" (đồng tồn tại verdict='keep').
--     NULL = không override (dùng text_level gốc của block); 0 = ép Text (đoạn thường); 1 = Heading 1; 2 = Heading 2.
ALTER TABLE document_block_reviews
  ADD COLUMN IF NOT EXISTS override_text_level SMALLINT
    CHECK (override_text_level IN (0, 1, 2));

-- (b) Block chèn thủ công (MinerU sót nội dung). Bảng riêng để giữ blocks bất biến.
--     after_block_index: chèn NGAY SAU block gốc có index này trong thứ tự đọc; -1 = đầu tài liệu.
--     blocks_hash: md5(blocks::text) lúc thêm — lệch hash hiện hành = stale (như document_block_reviews).
CREATE TABLE IF NOT EXISTS document_block_inserts (
  id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  document_id       UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  after_block_index INTEGER NOT NULL,
  text              TEXT NOT NULL,
  text_level        SMALLINT CHECK (text_level IN (1, 2)),  -- NULL = đoạn thường
  blocks_hash       TEXT NOT NULL,
  created_by        UUID REFERENCES users(id) ON DELETE SET NULL,
  created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_block_inserts_doc ON document_block_inserts (document_id);
