-- Seed: faculties + courses + course_tags + 1 test document for Giải tích 1

INSERT INTO faculties (id,name,short_name,icon,sort_order) VALUES ('toan-co-tin','Toán - Cơ - Tin học','Toán - Cơ - Tin','∑',1);
INSERT INTO faculties (id,name,short_name,icon,sort_order) VALUES ('vat-ly','Vật lí','Vật lí','⚛',2);
INSERT INTO faculties (id,name,short_name,icon,sort_order) VALUES ('hoa-hoc','Hóa học','Hóa học','⚗',3);
INSERT INTO faculties (id,name,short_name,icon,sort_order) VALUES ('sinh-hoc','Sinh học','Sinh học','🧬',4);
INSERT INTO faculties (id,name,short_name,icon,sort_order) VALUES ('dia-li','Địa lí','Địa lí','🗺',5);
INSERT INTO faculties (id,name,short_name,icon,sort_order) VALUES ('dia-chat','Địa chất','Địa chất','🪨',6);
INSERT INTO faculties (id,name,short_name,icon,sort_order) VALUES ('moi-truong','Môi trường','Môi trường','🌿',7);
INSERT INTO faculties (id,name,short_name,icon,sort_order) VALUES ('kttv-hd','Khí tượng, Thủy văn và Hải dương học','KT - TV - HĐ','🌊',8);

-- Toán - Cơ - Tin học (15 courses, matching folder structure)
INSERT INTO courses (id,name,code,credits,faculty_id,description) VALUES ('gt1','Giải tích 1','MAT1041',4,'toan-co-tin','Giới hạn, đạo hàm, tích phân một biến và ứng dụng');
INSERT INTO courses (id,name,code,credits,faculty_id,description) VALUES ('gt2','Giải tích 2','MAT1042',4,'toan-co-tin','Chuỗi số, chuỗi hàm, phương trình vi phân thường');
INSERT INTO courses (id,name,code,credits,faculty_id,description) VALUES ('gt3','Giải tích 3','MAT1043',4,'toan-co-tin','Tích phân bội, tích phân đường, tích phân mặt');
INSERT INTO courses (id,name,code,credits,faculty_id,description) VALUES ('dstt','Đại số tuyến tính','MAT1044',3,'toan-co-tin','Ma trận, định thức, không gian vectơ, ánh xạ tuyến tính');
INSERT INTO courses (id,name,code,credits,faculty_id,description) VALUES ('xstk','Xác suất thống kê','MAT1101',3,'toan-co-tin','Biến cố, xác suất, biến ngẫu nhiên, kiểm định giả thuyết');
INSERT INTO courses (id,name,code,credits,faculty_id,description) VALUES ('ptvp','Phương trình vi phân','MAT2305',3,'toan-co-tin','PT vi phân thường, hệ PT vi phân, PT đạo hàm riêng');
INSERT INTO courses (id,name,code,credits,faculty_id,description) VALUES ('pt-hoiquy','Phân tích hồi quy và ứng dụng','MAT2401',3,'toan-co-tin','Hồi quy tuyến tính, đa biến, phi tuyến, kiểm định mô hình và dự báo');
INSERT INTO courses (id,name,code,credits,faculty_id,description) VALUES ('giai-tich-so','Giải tích số','MAT2701',3,'toan-co-tin','Sai số, nội suy, tích phân số, phương trình phi tuyến');
INSERT INTO courses (id,name,code,credits,faculty_id,description) VALUES ('tk-ud','Thống kê ứng dụng','MAT3101',3,'toan-co-tin','Kiểm định giả thuyết, phân tích phương sai, thống kê phi tham số');
INSERT INTO courses (id,name,code,credits,faculty_id,description) VALUES ('giaitich-pt','Giải tích hàm ứng dụng','MAT3401',3,'toan-co-tin','Không gian Banach, Hilbert, toán tử tuyến tính bị chặn và ứng dụng');
INSERT INTO courses (id,name,code,credits,faculty_id,description) VALUES ('toi-uu','Tối ưu hóa','MAT3601',3,'toan-co-tin','Quy hoạch tuyến tính, phi tuyến, phương pháp gradient và ứng dụng thực tế');
INSERT INTO courses (id,name,code,credits,faculty_id,description) VALUES ('dk-toiuu','Điều khiển tối ưu','MAT4101',3,'toan-co-tin','Nguyên lý cực đại Pontryagin, lập trình động Bellman, bài toán điều khiển tối ưu');
INSERT INTO courses (id,name,code,credits,faculty_id,description) VALUES ('ctdl','Cấu trúc dữ liệu & Thuật toán','INT2210',4,'toan-co-tin','Danh sách, ngăn xếp, hàng đợi, cây, đồ thị, các thuật toán sắp xếp và tìm kiếm');
INSERT INTO courses (id,name,code,credits,faculty_id,description) VALUES ('nm-ptdl','Nhập môn phân tích dữ liệu','INT2601',3,'toan-co-tin','Thống kê mô tả, trực quan hóa, tiền xử lý dữ liệu và mô hình cơ bản');
INSERT INTO courses (id,name,code,credits,faculty_id,description) VALUES ('mat-ma','Mật mã và an toàn dữ liệu','INT3601',3,'toan-co-tin','Mã hóa đối xứng, bất đối xứng, chữ ký số, giao thức bảo mật');

-- Vật lí
INSERT INTO courses (id,name,code,credits,faculty_id,description) VALUES ('vl1','Vật lý đại cương 1','PHY1101',4,'vat-ly','Cơ học chất điểm, cơ học vật rắn, dao động');
INSERT INTO courses (id,name,code,credits,faculty_id,description) VALUES ('vl2','Vật lý đại cương 2','PHY1102',4,'vat-ly','Điện từ học, quang học, vật lý lượng tử cơ bản');
INSERT INTO courses (id,name,code,credits,faculty_id,description) VALUES ('co-luong-tu','Cơ học lượng tử','PHY3201',4,'vat-ly','Hàm sóng, phương trình Schrödinger, giếng thế năng');

-- course_tags
INSERT INTO course_tags (course_id,tag) VALUES ('gt1','Đại cương'),('gt1','Giải tích');
INSERT INTO course_tags (course_id,tag) VALUES ('gt2','Đại cương'),('gt2','Giải tích');
INSERT INTO course_tags (course_id,tag) VALUES ('gt3','Giải tích'),('gt3','Nâng cao');
INSERT INTO course_tags (course_id,tag) VALUES ('dstt','Đại cương'),('dstt','Đại số');
INSERT INTO course_tags (course_id,tag) VALUES ('xstk','Đại cương'),('xstk','Xác suất');
INSERT INTO course_tags (course_id,tag) VALUES ('ptvp','Chuyên ngành'),('ptvp','Giải tích');
INSERT INTO course_tags (course_id,tag) VALUES ('pt-hoiquy','Chuyên ngành'),('pt-hoiquy','Thống kê');
INSERT INTO course_tags (course_id,tag) VALUES ('giai-tich-so','Chuyên ngành'),('giai-tich-so','Tính toán');
INSERT INTO course_tags (course_id,tag) VALUES ('tk-ud','Chuyên ngành'),('tk-ud','Thống kê');
INSERT INTO course_tags (course_id,tag) VALUES ('giaitich-pt','Chuyên ngành'),('giaitich-pt','Nâng cao');
INSERT INTO course_tags (course_id,tag) VALUES ('toi-uu','Chuyên ngành'),('toi-uu','Nâng cao');
INSERT INTO course_tags (course_id,tag) VALUES ('dk-toiuu','Chuyên ngành'),('dk-toiuu','Nâng cao');
INSERT INTO course_tags (course_id,tag) VALUES ('ctdl','Chuyên ngành'),('ctdl','Giải thuật');
INSERT INTO course_tags (course_id,tag) VALUES ('nm-ptdl','Chuyên ngành'),('nm-ptdl','Dữ liệu');
INSERT INTO course_tags (course_id,tag) VALUES ('mat-ma','Chuyên ngành'),('mat-ma','Bảo mật');
INSERT INTO course_tags (course_id,tag) VALUES ('vl1','Đại cương'),('vl1','Cơ học');
INSERT INTO course_tags (course_id,tag) VALUES ('vl2','Đại cương'),('vl2','Điện từ');
INSERT INTO course_tags (course_id,tag) VALUES ('co-luong-tu','Chuyên ngành'),('co-luong-tu','Nâng cao');

-- Seed test document for Giải tích 1 (image file in data/uploads/seed/)
INSERT INTO documents (id, course_id, image_path, uploaded_by)
VALUES ('5c4d51ef-a18d-4c63-99a1-1f28a86ed181', 'gt1', 'seed/5c4d51ef-a18d-4c63-99a1-1f28a86ed181.jpg', NULL);
