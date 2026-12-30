-- Migration 072 (Đợt 19): KHOÁ SO TRÙNG của link (chốt 17/09/2026). Idempotent, chỉ thêm cột + index.
--
-- Link không có tệp nên không có content_hash, và trước migration này không phép so nào bắt được một link
-- đăng lại: dev đã có 3 lần đăng lại đúng một URL. `url_key` là dạng chuẩn hoá của documents.url, do
-- app/link_key.py tính:
--   · Google Drive/Docs ⇒ `google:<mã tài liệu>` — mọi biến thể chia sẻ (usp=sharing, /view, /edit, ?id=)
--     của cùng một tệp hay thư mục ra một khoá.
--   · URL khác ⇒ `web:<host><path>` kèm query đã bỏ tham số theo dõi. Trang chủ và trang con là HAI khoá:
--     gộp chúng là việc của admin (nút +), máy không đoán.
-- NULL = không phải link, hoặc URL không đọc ra host.
--
-- app/dedup.py::cluster_document gộp mọi tài liệu cùng khoá vào một cụm, đúng luật của content_hash:
-- không lọc deleted_at, không khoanh môn.
--
-- KHÔNG backfill ở đây. Luật chuẩn hoá chỉ viết ở Python; viết lại bằng SQL là hai bản sẽ trôi khỏi nhau.
-- Link cũ được ghi khoá và xếp cụm bằng scripts/backfill_link_keys.py (chạy lại bao nhiêu lần cũng ra
-- cùng kết quả).
ALTER TABLE documents ADD COLUMN IF NOT EXISTS url_key TEXT;
CREATE INDEX IF NOT EXISTS idx_documents_url_key ON documents (url_key) WHERE url_key IS NOT NULL;
