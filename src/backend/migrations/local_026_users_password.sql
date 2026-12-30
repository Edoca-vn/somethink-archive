-- Migration 026: đăng ký/đăng nhập bằng email + mật khẩu, song song Google OAuth.
-- google_id trở thành nullable (tài khoản mật khẩu không có Google); password_hash NULL với tài
-- khoản Google thuần; faculty_id (Khoa) chỉ hỏi ở form đăng ký nên user Google để NULL.
ALTER TABLE users ALTER COLUMN google_id DROP NOT NULL;
ALTER TABLE users ADD COLUMN IF NOT EXISTS password_hash TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS faculty_id TEXT REFERENCES faculties(id);
