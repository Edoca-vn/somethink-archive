-- Migration 088: MAT2406 Thống kê ứng dụng (Toán Tin) 4 TC, không phải 3.
--
-- Dòng môn này là môn seed `tk-ud` (local_002: mã MAT3101, 3 TC). local_007 đổi mã nó sang MAT2406 rồi bỏ
-- qua dòng 4 TC của khung vì mã đã có, nên số 3 TC của seed còn nguyên. Khung PDF Toán Tin và khung bản web
-- đều ghi 4 TC (web: 45 + 30 + 125 giờ = 200 = 4 × 50). Số TC không vào fingerprint của check_catalog_drift.
-- Điều kiện credits = 3 để chạy lại không đổi gì.
UPDATE courses SET credits = 4 WHERE code = 'MAT2406' AND credits = 3;
