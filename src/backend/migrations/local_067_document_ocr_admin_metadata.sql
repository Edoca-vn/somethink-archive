-- Migration 067: LỚP THỨ BA cho metadata đề thi — giá trị admin chốt bằng tay. Idempotent.
--
-- Đợt 11 dựng trục 4 "Metadata" và để máy tự tick bốn nhãn (thieu_truong_bat_buoc, sai_dinh_dang,
-- ky_chua_dien_ra, de_cu) từ ba trường academic_year/semester/exam_type. Nhưng KHÔNG endpoint nào ghi
-- được ba trường đó sau lúc upload, nên admin bỏ tick "thiếu trường bắt buộc" thì mức thưởng lên mà ô
-- metadata vẫn trống — nhãn nói một đằng, dữ liệu một nẻo. Đây là lớp cho phép sửa thật.
--
-- 1) VÌ SAO LÀ LỚP THỨ BA, không ghi đè {f}_user.
--    routes/admin.py::_tags_goi_y định nghĩa "người đăng đã đổi gợi ý AI" ĐÚNG BẰNG
--    `{f}_user IS NOT NULL` — lớp _user chỉ được ghi khi giá trị khác _ocr (routes/documents.py). Cho
--    admin ghi vào đó là panel duyệt báo người đăng sửa một trường họ chưa từng đụng, và nhãn
--    da_doi_goi_y_ai (vốn để trỏ chỗ cần đối chiếu với tờ đề) trở thành lời buộc tội sai.
--
-- 2) VÌ SAO MỘT CỔNG CHUNG `metadata_edited_at`, không phải COALESCE(admin, user, ocr).
--    Với COALESCE ba tầng, `{f}_admin IS NULL` luôn có nghĩa "rơi xuống tầng dưới" ⇒ admin KHÔNG XOÁ
--    ĐƯỢC một giá trị sai: xoá ô "Mã đề" rồi lưu thì giá trị cũ hiện lại ngay. Có cổng chung thì NULL
--    trong lớp admin mang nghĩa "admin nói trường này trống", và ca xoá chạy đúng mà không tốn một cột
--    cờ cho từng trường. Biểu thức hiệu lực vì thế là
--        CASE WHEN o.metadata_edited_at IS NOT NULL THEN o.{f}_admin
--             ELSE COALESCE(o.{f}_user, o.{f}_ocr) END
--    và nó được định nghĩa ĐÚNG MỘT CHỖ: app/labeling.py::hieu_luc_mot / hieu_luc_sql.
--
--    Hệ quả phải nhớ: một khi metadata_edited_at khác NULL, lớp admin che CẢ BẢY trường, nên endpoint
--    ghi phải luôn ghi đủ bảy. Cùng nếp dấu người quyết duplicate_decided_at (migration 065): quyết
--    định của người chặn lượt ghi tự động, chứ không nhường lại từng phần. Đường lùi là endpoint
--    DELETE, xoá cả cổng lẫn bảy ô.
--
-- 3) Dòng nhắc ở migration 009 ("thêm field 2 lớp mới sau này: thêm cặp cột {f}_ocr/{f}_user") NAY LÀ
--    BA CỘT, không phải hai: {f}_ocr, {f}_user, {f}_admin, và thêm tên field vào labeling.DUAL_FIELDS.

ALTER TABLE document_ocr
  ADD COLUMN IF NOT EXISTS subject_name_admin  TEXT,
  ADD COLUMN IF NOT EXISTS academic_year_admin TEXT,
  ADD COLUMN IF NOT EXISTS semester_admin      TEXT,
  ADD COLUMN IF NOT EXISTS exam_type_admin     TEXT,
  ADD COLUMN IF NOT EXISTS exam_code_admin     TEXT,
  ADD COLUMN IF NOT EXISTS duration_min_admin  INTEGER,
  ADD COLUMN IF NOT EXISTS student_track_admin TEXT;

-- Dấu người sửa. Không backfill: kho cũ metadata_edited_at IS NULL nên mọi truy vấn chạy y như trước.
ALTER TABLE document_ocr
  ADD COLUMN IF NOT EXISTS metadata_edited_by UUID REFERENCES users(id) ON DELETE SET NULL,
  ADD COLUMN IF NOT EXISTS metadata_edited_at TIMESTAMPTZ;
