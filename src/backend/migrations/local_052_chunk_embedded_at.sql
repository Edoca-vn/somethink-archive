-- Migration 052: dấu thời gian embed thực tế của 1 chunk. document_chunks.created_at là lúc CHUNK ghi
-- (pha 1), không phải lúc EMBED ghi (pha 2) — log quan sát "bao nhiêu chunk/token embed hôm nay" cần
-- mốc riêng để không lẫn ngày chunk với ngày embed khi quét dọn-sót retry một tài liệu qua ngày khác.
ALTER TABLE document_chunks ADD COLUMN IF NOT EXISTS embedded_at TIMESTAMPTZ;
