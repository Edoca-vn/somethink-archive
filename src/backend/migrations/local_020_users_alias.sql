-- Migration 020: thêm cột alias (bí danh) cho users — người dùng có thể đăng Notes/Code dưới bí danh
-- thay vì tên thật từ Google. Giá trị này là "nguồn" để điền mặc định ở form; khi đăng, bí danh được
-- chụp ảnh (snapshot) vào metadata từng phần + group.author nên xóa alias sau này không lộ lại tên thật.
ALTER TABLE users ADD COLUMN IF NOT EXISTS alias TEXT;
