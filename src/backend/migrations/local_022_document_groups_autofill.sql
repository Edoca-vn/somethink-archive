-- Migration 022: cột autofill JSONB cho document_groups — snapshot metadata AI dự đoán CẤP BỘ
-- (title/author/source_kind/subject/course do auto-fill đoán), song song với documents.metadata.autofill
-- của doc đơn. Mục đích: giữ "AI đoán" cạnh "giá trị user sửa" để bước feedback diff được — nhất quán với
-- 2 lớp ocr/user của đề thi (document_ocr). Loại khác/không auto-fill → NULL. Idempotent: chạy lại an toàn.

ALTER TABLE document_groups ADD COLUMN IF NOT EXISTS autofill JSONB;
