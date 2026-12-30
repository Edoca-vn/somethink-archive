-- Migration 011: Dùng chung kho tài liệu giữa các môn TRÙNG TÊN (khác mã lớp)
-- Cùng một học phần mở dưới nhiều mã (khác tín chỉ/khoa) → cho chia sẻ tài liệu hai chiều.
-- Cơ chế: cột sync_group (nullable). "Khóa nhóm hiệu lực" = COALESCE(sync_group, id).
--   - 2 môn cùng kho ⇔ cùng khóa nhóm hiệu lực.
--   - Môn KHÔNG gán nhóm → khóa = chính id → chỉ thấy tài liệu của riêng nó (hành vi cũ).
-- Việc gộp được thực hiện ở TẦNG ĐỌC (xem list_documents / list_courses), KHÔNG nhân bản bản ghi.

ALTER TABLE courses ADD COLUMN IF NOT EXISTS sync_group TEXT;
CREATE INDEX IF NOT EXISTS idx_courses_sync_group ON courses (sync_group);

-- 12 nhóm trùng tên khít (gồm 2 cặp gần trùng đã được đồng ý gộp).
UPDATE courses SET sync_group = 'g-gt1'     WHERE id IN ('gt1', 'mat2302');            -- Giải tích 1
UPDATE courses SET sync_group = 'g-gt2'     WHERE id IN ('gt2', 'mat2303');            -- Giải tích 2
UPDATE courses SET sync_group = 'g-gt3'     WHERE id IN ('gt3', 'mat2304');            -- Giải tích 3
UPDATE courses SET sync_group = 'g-dstt'    WHERE id IN ('dstt', 'mat2400');           -- Đại số tuyến tính
UPDATE courses SET sync_group = 'g-gtso'    WHERE id IN ('giai-tich-so', 'mat2034');   -- Giải tích số
UPDATE courses SET sync_group = 'g-toiuu'   WHERE id IN ('toi-uu', 'mat2407');         -- Tối ưu hóa
UPDATE courses SET sync_group = 'g-dktoiuu' WHERE id IN ('dk-toiuu', 'mat3327');       -- Điều khiển tối ưu
UPDATE courses SET sync_group = 'g-matma'   WHERE id IN ('mat-ma', 'mat3539');         -- Mật mã và an toàn dữ liệu
UPDATE courses SET sync_group = 'g-nmptdl'  WHERE id IN ('nm-ptdl', 'hus1023');        -- Nhập môn phân tích dữ liệu
UPDATE courses SET sync_group = 'g-nmttnt'  WHERE id IN ('mat1206e', 'mat3508');       -- Nhập môn trí tuệ nhân tạo
UPDATE courses SET sync_group = 'g-xstk'    WHERE id IN ('xstk', 'mat2323');           -- Xác suất thống kê (gần trùng)
UPDATE courses SET sync_group = 'g-ctdl'    WHERE id IN ('ctdl', 'mat3514');           -- Cấu trúc dữ liệu & Thuật toán (gần trùng)
