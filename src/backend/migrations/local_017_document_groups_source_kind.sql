-- Migration 017: vá cột source_kind cho document_groups trên các DB đã chạy local_016 TRƯỚC khi
-- cột này được thêm. Runner đánh dấu migration theo TÊN FILE và bỏ qua file đã apply, nên câu
-- ALTER thêm sau vào local_016 không bao giờ chạy lại trên DB cũ → tạo bộ giáo trình lỗi 500
-- (UndefinedColumnError: column "source_kind" ...). File mới này chạy một lần, vá cho DB cũ.
-- DB tạo mới đã có cột (trong CREATE TABLE của 016) → ADD COLUMN IF NOT EXISTS là no-op. Idempotent.

ALTER TABLE document_groups ADD COLUMN IF NOT EXISTS source_kind TEXT
  CHECK (source_kind IN ('published', 'self_authored'));
