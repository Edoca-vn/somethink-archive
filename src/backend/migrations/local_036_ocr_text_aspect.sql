-- Migration 036: số đo phát hiện TRANG BỊ XOAY 90° khi OCR.
--
-- Bối cảnh: bộ dò layout của MinerU học trên trang DỰNG ĐỨNG. Đưa vào ảnh chụp trang nằm ngang thì
-- nó hỏng theo hai kiểu, và pipeline vẫn ghi content_ocr_status='done' cho cả hai:
--   1) Trả về 0 vùng  → document_content.blocks = []. Trang duyệt trống trơn.
--      (đề Giải tích 2 giữa kì khoa ngoài 2022-2023 — ảnh .jpg không có EXIF Orientation)
--   2) Trả về vài block RÁC → nguy hiểm hơn hẳn, vì mọi phép kiểm "có rỗng không" đều lọt.
--      (đề Giải tích 2 cuối kì khoa Lí 2022-2023: 7 block, mất trắng header + Bài 1/2/4, thứ tự đọc
--       đảo ngược, và một "equation" thực chất là bài giải VIẾT TAY của sinh viên. Không block nào
--       mở đầu bằng 'Bài N' nên detect_bai không có mốc ⇒ chunks = 0 dù có 7 block.)
--
-- Tín hiệu: trang dựng đứng thì hộp bbox của dòng chữ RỘNG hơn CAO; xoay 90° thì tỉ lệ w/h bị
-- NGHỊCH ĐẢO. Đo trên 99 ZIP (28/07/2026): 95 tài liệu lành nằm ở 3.88–16.20, nên bản-bị-xoay của
-- chúng về lý thuyết rơi vào 1/16.20 → 1/3.88 = 0.06–0.26. Đề số (2) đo được 0.13 — nằm gọn trong
-- dải đó. Ngưỡng 0.35 (đặt ở app/routes/ocr.py) nằm ngay trên trần dải xoay và cách 2× so với ca
-- gần nhất phía trên (0.69). Hai đề 0.69 và 1.33 KHÔNG bị xoay — chúng là đề viết tay / ảnh chụp
-- bảng phấn, bệnh khác, cố ý để lọt.
--
-- ⚠ PHẢI đo từ layout.json trong ZIP, KHÔNG được đo từ document_content.blocks: bbox trong blocks
-- (và trong content_list.json nguồn của nó) đã CHUẨN HOÁ 0–1000 theo TỪNG TRỤC riêng, nên w/h bị
-- nhân với H/W của trang — hệ số đổi theo từng tài liệu (A4 dọc 1.42; trang 414×737 là 1.78; trang
-- ngang 737×552 là 0.75) và document_content không lưu kích thước trang để gỡ ngược.
--
-- Vì sao cột nằm ở document_content chứ không ở documents.metadata: metadata bị trả ra cả API công
-- khai (routes/documents.py) → rò cờ nội bộ ra ngoài; còn re-OCR ghi đè lại nguyên row
-- document_content nên cảnh báo TỰ HẾT HẠN, không cần cơ chế dọn.

ALTER TABLE document_content
  ADD COLUMN IF NOT EXISTS text_aspect_median REAL;

COMMENT ON COLUMN document_content.text_aspect_median IS
  'Trung vị w/h của bbox block TEXT, đo từ layout.json trong ZIP MinerU (toạ độ point THẬT — KHÔNG phải bbox đã chuẩn hoá 0-1000 trong cột blocks). NULL = chưa đo, hoặc dưới 3 block text (mẫu quá nhỏ để tin trung vị). < 0.35 ⇒ nghi trang bị xoay 90°, xem app/routes/ocr.py và scripts/rotate_source.py.';
