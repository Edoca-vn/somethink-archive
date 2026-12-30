-- Migration 058: quên mật khẩu / đổi mật khẩu.
-- Token đặt lại chỉ lưu dạng SHA-256 hash (không bao giờ lưu plaintext), hết hạn 1h, dùng một lần.
-- token_version: bump khi đổi/reset mật khẩu để thu hồi ngay các JWT cũ đang lưu hành.
ALTER TABLE users ADD COLUMN IF NOT EXISTS reset_token_hash TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS reset_token_expires TIMESTAMPTZ;
ALTER TABLE users ADD COLUMN IF NOT EXISTS token_version INTEGER NOT NULL DEFAULT 0;

-- Tra cứu token khi đặt lại; partial index vì đa số hàng có hash NULL.
CREATE INDEX IF NOT EXISTS idx_users_reset_token_hash
    ON users (reset_token_hash) WHERE reset_token_hash IS NOT NULL;
