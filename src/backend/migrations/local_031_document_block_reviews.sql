-- Migration 031: kết quả ADMIN DUYỆT THỦ CÔNG từng block OCR toàn văn (document_content.blocks).
-- Bối cảnh: MinerU có 2 kiểu lỗi — vùng không OCR nổi rơi về block type:"image" (mất nội dung),
-- chữ viết tay lại OCR "thành công" (bẩn context). Đã chốt: admin duyệt tay qua UI, KHÔNG classifier.
-- Quyết định duyệt KHÔNG ghi vào blocks (re-OCR upsert đè mất) mà lưu bảng riêng này; hiệu lực xác
-- định bằng blocks_hash khớp md5(blocks::text) hiện hành → re-OCR đổi blocks là row tự stale (giữ
-- lại làm tham khảo khi duyệt lại, upsert đè theo PK). Block KHÔNG có row = giữ nguyên (keep mặc định).
-- Phụ phẩm: verdict+reason kiêm nhãn train classifier hand/print sau này (remove/handwriting = chữ
-- tay; keep = chữ in). Idempotent.
--
-- reason: 'handwriting' = nháp/chữ tay sinh viên; 'not_content' = logo/trang trí/vết bẩn;
--         'ocr_error' = OCR sai cần sửa; 'unparsed_image' = block ảnh MinerU fail (công thức in mờ)
--         admin gõ lại; 'other' = khác. verdict='keep' không cần reason.

CREATE TABLE IF NOT EXISTS document_block_reviews (
  document_id      UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  block_index      INTEGER NOT NULL,          -- chỉ số trong mảng document_content.blocks TẠI THỜI ĐIỂM DUYỆT
  verdict          TEXT NOT NULL CHECK (verdict IN ('keep', 'remove', 'replace')),
  replacement_text TEXT,                      -- verdict='replace': text/LaTeX admin gõ thay nội dung block
  reason           TEXT CHECK (reason IN ('handwriting', 'not_content', 'ocr_error', 'unparsed_image', 'other')),
  block            JSONB NOT NULL,            -- snapshot block lúc duyệt — row stale vẫn đọc hiểu được
  blocks_hash      TEXT NOT NULL,             -- md5(blocks::text) lúc duyệt; khớp hash hiện hành mới có hiệu lực
  reviewed_by      UUID REFERENCES users(id) ON DELETE SET NULL,
  reviewed_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (document_id, block_index),
  CHECK (verdict <> 'replace' OR replacement_text IS NOT NULL)
);

-- Sign-off mức document: vì "không có row = keep" nên "doc đã duyệt xong" phải đánh dấu tường minh
-- (admin xác nhận đã duyệt xong BẢN blocks có hash này) — cổng chặn cho bước embed sau.
-- Re-OCR làm blocks ĐỔI → worker OCR reset 3 cột này (src/ocr/ocr/store.py); blocks không đổi thì giữ.
ALTER TABLE document_content ADD COLUMN IF NOT EXISTS reviewed_at          TIMESTAMPTZ;
ALTER TABLE document_content ADD COLUMN IF NOT EXISTS reviewed_by          UUID REFERENCES users(id) ON DELETE SET NULL;
ALTER TABLE document_content ADD COLUMN IF NOT EXISTS reviewed_blocks_hash TEXT;
