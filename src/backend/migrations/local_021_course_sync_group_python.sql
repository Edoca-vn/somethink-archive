-- Migration 021: Thêm 1 cặp "dùng chung kho tài liệu" theo yêu cầu.
-- Khác local_011/012 (gộp các môn CÙNG học phần khác mã): đây là 2 học phần KHÁC TÊN nhưng
-- nội dung sát nhau, được chốt cho chia sẻ tài liệu hai chiều.
-- Cơ chế giữ nguyên: khóa nhóm hiệu lực = COALESCE(sync_group, id); gộp ở tầng đọc, không nhân bản bản ghi.
-- Idempotent: gán giá trị cố định theo id; chạy lại an toàn.

UPDATE courses SET sync_group = 'g-lt-python' WHERE id IN ('mat2318', 'mat3583');
--   mat2318 = Lập trình Python
--   mat3583 = Lập trình cho Khoa học dữ liệu
