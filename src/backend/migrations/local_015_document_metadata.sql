-- Migration 015: cột metadata JSONB cho tài liệu (dùng cho metadata phân hóa theo loại).
-- Hiện dùng cho Giáo trình: {"author": <tác giả>, "source_kind": "published" | "self_authored"}.
-- Loại khác để NULL. Idempotent: chạy lại an toàn.

ALTER TABLE documents ADD COLUMN IF NOT EXISTS metadata JSONB;
