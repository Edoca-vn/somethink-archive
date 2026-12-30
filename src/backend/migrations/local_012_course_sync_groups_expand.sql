-- Migration 012: Mở rộng "kho dùng chung" sang biến thể chương trình/hệ của CÙNG học phần CÙNG cấp.
-- Quy tắc: bỏ qua hậu tố (TN)/(KHMT/KHDL)/(Toán Tin)/(Toán học)/(KHDL); GIỮ phân biệt số cấp 1/2/3;
--          loại (nâng cao) và tạm tách (EN). Bổ sung tiếp nối local_011 (đã gán 12 nhóm trùng tên khít).
-- Thuần dữ liệu: tầng đọc đã tổng quát theo COALESCE(sync_group, id) nên không cần sửa code.
-- Idempotent: gán giá trị cố định theo id; chạy lại an toàn.

-- ── 1) Bổ sung thành viên cho 4 nhóm cũ ──────────────────────────────────────
UPDATE courses SET sync_group = 'g-gt1'  WHERE id = 'mat2501';                 -- Giải tích 1 (KHMT/KHDL)
UPDATE courses SET sync_group = 'g-gt2'  WHERE id = 'mat2502';                 -- Giải tích 2 (KHMT/KHDL)
UPDATE courses SET sync_group = 'g-gt3'  WHERE id IN ('mat2322', 'mat2503');   -- Giải tích 3 (TN), (KHMT/KHDL)
UPDATE courses SET sync_group = 'g-gtso' WHERE id = 'mat2404';                 -- Giải tích số (Toán Tin)

-- ── 2) 10 nhóm mới ───────────────────────────────────────────────────────────
UPDATE courses SET sync_group = 'g-dstt1'  WHERE id IN ('mat2300', 'mat2320');            -- Đại số tuyến tính 1 (+TN)
UPDATE courses SET sync_group = 'g-dstt2'  WHERE id IN ('mat2301', 'mat2321');            -- Đại số tuyến tính 2 (+TN)
UPDATE courses SET sync_group = 'g-pdhr1'  WHERE id IN ('mat2306', 'mat2313');            -- Phương trình đạo hàm riêng 1 (+TN)
UPDATE courses SET sync_group = 'g-gth'    WHERE id IN ('mat3301', 'mat3340');            -- Giải tích hàm (+TN)
UPDATE courses SET sync_group = 'g-ptvp'   WHERE id IN ('ptvp', 'mat2314', 'mat2403');    -- Phương trình vi phân
UPDATE courses SET sync_group = 'g-tkud'   WHERE id IN ('tk-ud', 'mat2311');              -- Thống kê ứng dụng
UPDATE courses SET sync_group = 'g-trr'    WHERE id IN ('mat3302', 'mat3500');            -- Toán rời rạc
UPDATE courses SET sync_group = 'g-pthq'   WHERE id IN ('pt-hoiquy', 'mat3379');          -- Phân tích hồi quy và ứng dụng
UPDATE courses SET sync_group = 'g-thtt'   WHERE id IN ('mat3304', 'mat3525');            -- Thực hành tính toán
UPDATE courses SET sync_group = 'g-ppnckh' WHERE id IN ('mat1201', 'mat1204', 'mat2315'); -- Phương pháp nghiên cứu khoa học
