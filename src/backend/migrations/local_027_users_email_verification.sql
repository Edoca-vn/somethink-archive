-- Migration 027: xác nhận email khi đăng ký (email + mật khẩu).
-- Token xác nhận chỉ lưu dạng SHA-256 hash (không bao giờ lưu plaintext), hết hạn 24h, dùng một lần.
ALTER TABLE users ADD COLUMN IF NOT EXISTS email_verified BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE users ADD COLUMN IF NOT EXISTS verify_token_hash TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS verify_token_expires TIMESTAMPTZ;

-- Grandfather: mọi tài khoản tồn tại TRƯỚC migration này coi như đã xác nhận
-- (gồm cả tài khoản Google — Google đã tự xác minh email).
UPDATE users SET email_verified = true;

-- Tra cứu token khi xác nhận; partial index vì đa số hàng có hash NULL.
CREATE INDEX IF NOT EXISTS idx_users_verify_token_hash
    ON users (verify_token_hash) WHERE verify_token_hash IS NOT NULL;
