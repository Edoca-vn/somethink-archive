-- Migration 092: thông tin học tập của người dùng (trường, ngành, năm nhập học).
--
-- Hỏi bằng thẻ bắt buộc hiện sau khi đăng nhập (frontend StudyProfileGate), thay cho ô Khoa ở form đăng ký
-- (026). Ghi qua PUT /auth/me/study-profile:
--   · school NULL     = chưa trả lời ⇒ thẻ hiện, không đóng được;
--   · school 'hus'    = học ở ĐH KHTN: đủ ngành + khoa + năm nhập học; khoa do server suy từ ngành;
--   · school 'other'  = trường khác: ngành, khoa, năm đều NULL.
--
-- Dòng cũ có school NULL nên không bị CHECK ràng buộc: tài khoản mật khẩu có khoa từ form đăng ký cũ giữ
-- nguyên faculty_id, không có ngành. FK kép là MATCH SIMPLE nên bỏ qua dòng có major_id NULL.
--
-- Khoa luôn khớp ngành nhờ FK kép (major_id, faculty_id) → majors(id, faculty_id). ON UPDATE CASCADE: nếu
-- sau này chuyển một ngành sang khoa khác thì faculty_id của người học ngành đó tự đi theo.
--
-- Gỡ:
--   ALTER TABLE users DROP CONSTRAINT IF EXISTS users_school_check;
--   ALTER TABLE users DROP CONSTRAINT IF EXISTS users_major_faculty_fkey;
--   ALTER TABLE majors DROP CONSTRAINT IF EXISTS majors_id_faculty_key;
--   ALTER TABLE users DROP COLUMN IF EXISTS entry_year, DROP COLUMN IF EXISTS major_id, DROP COLUMN IF EXISTS school;
--
-- Chạy lại không đổi gì.

ALTER TABLE users ADD COLUMN IF NOT EXISTS school TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS major_id TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS entry_year SMALLINT;

-- FK phải gỡ trước khoá UNIQUE nó dựa vào.
ALTER TABLE users DROP CONSTRAINT IF EXISTS users_major_faculty_fkey;
ALTER TABLE majors DROP CONSTRAINT IF EXISTS majors_id_faculty_key;
ALTER TABLE majors ADD CONSTRAINT majors_id_faculty_key UNIQUE (id, faculty_id);

ALTER TABLE users ADD CONSTRAINT users_major_faculty_fkey
  FOREIGN KEY (major_id, faculty_id) REFERENCES majors (id, faculty_id) ON UPDATE CASCADE;

ALTER TABLE users DROP CONSTRAINT IF EXISTS users_school_check;
ALTER TABLE users ADD CONSTRAINT users_school_check CHECK (
  school IS NULL
  OR (school = 'hus' AND major_id IS NOT NULL AND faculty_id IS NOT NULL AND entry_year IS NOT NULL)
  OR (school = 'other' AND major_id IS NULL AND faculty_id IS NULL AND entry_year IS NULL)
);

COMMENT ON COLUMN users.school IS
  'NULL = chưa trả lời thẻ thông tin học tập (frontend bắt khai). hus = ĐH KHTN, kèm major_id + faculty_id + '
  'entry_year. other = trường khác, ba cột kia NULL.';
COMMENT ON COLUMN users.entry_year IS 'Năm nhập học (dương lịch). Khoá HUS = entry_year - 1955 (2019 = K64).';
