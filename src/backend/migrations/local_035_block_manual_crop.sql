-- Migration 035: ẢNH CẮT TAY cho block MinerU gán NHẦM LOẠI.
--
-- Bối cảnh: MinerU chỉ cắt file crop (images/<sha256>.jpg trong ZIP) cho block nó gán nhãn
-- image/chart/table. Gặp hình VẼ TAY nó có thể kết luận "đây là text mà không có chữ" và trả về
-- type 'text', KHÔNG có key img_path — tức KHÔNG có file ảnh nào tồn tại để mà hiện. Text kèm theo
-- là lời tự thuật của VLM ("The image contains no text. The OCR result "4" is a hallucination…").
-- Đo 28/07/2026: 1/1539 block text trên 99 đề (đề Tối ưu hóa giữa kì 2023-2024 — đồ thị 8 đỉnh của
-- Câu 5 "điền 8 số vào các ô tròn"). Hiếm, nhưng bỏ block thì mất hình mà LLM không thể trả lời câu
-- đó, còn giữ block thì rác tiếng Anh lọt vào vector.
--
-- Ảnh KHÔNG tham gia embedding (retrieval không đổi); nó cần cho bước SAU truy hồi — re-rank đa
-- phương thức nếu có, và nhất là bước sinh câu trả lời.
--
-- Vì sao ảnh nằm TRONG DB chứ không nhét vào ZIP: thư mục ZIP mount ':ro' cho backend (bên ghi là
-- CLI OCR chạy trên host), và quan trọng hơn — crop tay là DỮ LIỆU DUYỆT, không phải artifact OCR.
-- Nằm cùng row review thì nó thừa hưởng luôn cơ chế stale: re-OCR đổi blocks_hash ⇒ row thành stale
-- ⇒ reviews_eff loại ⇒ img_path về NULL. Tự thoái lui sạch, không để lại tham chiếu chết.
--
-- image_name đặt theo SHA256 CỦA CHÍNH BYTES ảnh + '.png' để khớp _CROP_NAME_RE (regex chống path
-- traversal của endpoint /crop/<name>) ⇒ phục vụ được qua ĐÚNG endpoint sẵn có, không phải nới regex.
-- image_page/image_bbox lưu đúng vùng đã cắt để chạy lại scripts/crop_block.py không phải dò tay.

ALTER TABLE document_block_reviews
  ADD COLUMN IF NOT EXISTS image_name TEXT,
  ADD COLUMN IF NOT EXISTS image_data BYTEA,
  ADD COLUMN IF NOT EXISTS image_page SMALLINT,
  ADD COLUMN IF NOT EXISTS image_bbox JSONB;

-- Tên phải hợp lệ với _CROP_NAME_RE, và có tên thì phải có bytes (và ngược lại) — không cho tồn tại
-- tham chiếu rỗng.
ALTER TABLE document_block_reviews
  DROP CONSTRAINT IF EXISTS document_block_reviews_image_chk;
ALTER TABLE document_block_reviews
  ADD CONSTRAINT document_block_reviews_image_chk CHECK (
    (image_name IS NULL AND image_data IS NULL)
    OR (image_name ~ '^[0-9a-f]{64}\.(jpg|jpeg|png)$' AND image_data IS NOT NULL)
  );

-- Endpoint /crop/<name> tra ngược theo (document_id, image_name) khi ZIP không có file đó.
CREATE INDEX IF NOT EXISTS document_block_reviews_image_name_idx
  ON document_block_reviews (document_id, image_name)
  WHERE image_name IS NOT NULL;

COMMENT ON COLUMN document_block_reviews.image_name IS
  'Ảnh CẮT TAY: <sha256 của bytes ảnh>.png. effective_items() ưu tiên cột này hơn block.img_path ⇒ vào metadata.images của chunk. NULL = không có.';
COMMENT ON COLUMN document_block_reviews.image_data IS
  'Bytes ảnh cắt tay. Nằm ở DB vì thư mục ZIP mount :ro và crop tay là dữ liệu duyệt, không phải artifact OCR.';
COMMENT ON COLUMN document_block_reviews.image_page IS
  'page_idx đã dùng để cắt — để chạy lại scripts/crop_block.py sau re-OCR.';
COMMENT ON COLUMN document_block_reviews.image_bbox IS
  'bbox đã dùng để cắt (hệ 0–1000 mỗi trục, ĐÃ cộng --pad) — để tái tạo đúng vùng cũ.';
