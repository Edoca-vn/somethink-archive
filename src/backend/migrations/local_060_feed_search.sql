-- Migration 060: tim kiem van ban tren Bang tin — ILIKE khong dau (pg_trgm + unaccent), xep hang bang
-- similarity(). Pham vi: documents.file_name/description + courses.name/code + faculties.name/short_name
-- (KHONG dong toi document_ocr / OCR toan van — ngoai pham vi v1).
--
-- unaccent() cua Postgres la STABLE, khong phai IMMUTABLE -> khong dung truc tiep trong bieu thuc index.
-- Boc lai bang ham SQL rieng, danh dau IMMUTABLE (cach lam chuan cho tinh huong nay) - an toan vi
-- dictionary 'unaccent' co dinh, khong phu thuoc search_path.
CREATE EXTENSION IF NOT EXISTS unaccent;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE OR REPLACE FUNCTION immutable_unaccent(text) RETURNS text AS $$
  SELECT unaccent('unaccent'::regdictionary, $1)
$$ LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT;

-- GIN trigram: tang toc ca ILIKE '%x%' (gin_trgm_ops ho tro LIKE/ILIKE, khong chi toan tu `%`) va
-- similarity() dung de xep hang. 2 index tren documents co WHERE deleted_at IS NULL, khop dung dieu
-- kien loc that su (tien le: idx_documents_feed_cursor, migration 059). courses/faculties khong co
-- soft-delete nen index toan bang.
CREATE INDEX IF NOT EXISTS idx_documents_file_name_trgm ON documents
  USING GIN (immutable_unaccent(lower(file_name)) gin_trgm_ops)
  WHERE deleted_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_documents_description_trgm ON documents
  USING GIN (immutable_unaccent(lower(description)) gin_trgm_ops)
  WHERE deleted_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_courses_name_trgm ON courses
  USING GIN (immutable_unaccent(lower(name)) gin_trgm_ops);

CREATE INDEX IF NOT EXISTS idx_courses_code_trgm ON courses
  USING GIN (immutable_unaccent(lower(code)) gin_trgm_ops);

CREATE INDEX IF NOT EXISTS idx_faculties_name_trgm ON faculties
  USING GIN (immutable_unaccent(lower(name)) gin_trgm_ops);

CREATE INDEX IF NOT EXISTS idx_faculties_short_name_trgm ON faculties
  USING GIN (immutable_unaccent(lower(short_name)) gin_trgm_ops);
