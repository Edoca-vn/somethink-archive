-- Migration 045 (10/08/2026): ghi lại AI đã bỏ tiêu chí lọc nào, và vì sao.
--
-- Bối cảnh — hội thoại 6f01053c, đo được trên DB thật. Lượt 2 hỏi "Tìm cho tôi câu hỏi về tính
-- gradient trong đề thi môn Tối ưu hóa"; cột `rewrite_slots` ghi model đã điền:
--
--     {"course":"Tối ưu hóa", "exam_type":"Giữa kỳ", "academic_year":"2023-2024", "semester":"I"}
--
-- Người dùng nêu ĐÚNG một tiêu chí (môn). `exam_type` là kế thừa từ lượt 1 (một câu hỏi về Giải tích
-- 1). Còn `academic_year` và `semester` thì KHÔNG có trong câu hỏi, KHÔNG có trong bộ lọc lượt trước
-- — chúng rò rỉ ra từ chính các VÍ DỤ trong SYSTEM_PROMPT của app/query_rewrite.py, nơi chuỗi
-- "2023-2024" xuất hiện 3 lần. Với temperature=0 và thinking_budget=0 thì đó không phải xui rủi mà
-- là hành vi LẶP LẠI ĐƯỢC mỗi lần câu hỏi rơi vào cùng hình dạng với ví dụ.
--
-- Hậu quả đo được: nhóm môn `g-toiuu` có 7 đề, riêng `exam_type='Giữa kỳ'` đã cắt xuống còn 1. Thang
-- nới lỏng (routes/chat.py) KHÔNG cứu được vì nó dừng ở kết quả khác rỗng ĐẦU TIÊN — và 1 kết quả
-- thì trông y hệt một lần tìm kiếm thành công.
--
-- Hai cột dưới đây là DỤNG CỤ ĐO, không phải dữ liệu nghiệp vụ: chúng trả lời câu hỏi "cổng xuất xứ
-- đang chặn bao nhiêu, và người dùng còn phải tự sửa bao nhiêu lần" — tức là dữ kiện để quyết định
-- sau này có cần dựng hộp hỏi lại bộ lọc hay không. Quyết định đó đang bị hoãn CHÍNH VÌ chưa có số.
--
-- Vì sao TEXT[] NOT NULL DEFAULT '{}' chứ không nullable: cùng nếp với cột `relaxed` (migration 037)
-- và cùng lý do — "không bỏ ô nào" là một sự kiện có thật, khác hẳn "không biết". Mảng rỗng nói được
-- điều đó; NULL thì lẫn hai nghĩa.

ALTER TABLE chat_answers
  ADD COLUMN IF NOT EXISTS rewrite_bo_qua TEXT[] NOT NULL DEFAULT '{}',
  ADD COLUMN IF NOT EXISTS nguoi_bo_loc   TEXT[] NOT NULL DEFAULT '{}';

COMMENT ON COLUMN chat_answers.rewrite_bo_qua IS
  'Các ô lọc model điền ra nhưng bị CỔNG XUẤT XỨ loại (app/query_rewrite._cong_xuat_xu): giá trị không giải được từ chính câu hỏi mới, mà bộ lọc lượt trước cũng không hề có trường đó ⇒ model TẠO nó từ hư không. Tên trường thuộc {course, exam_type, academic_year, semester, exam_code}. Khác rỗng = lượt này đã suýt bị lọc theo một tiêu chí không ai yêu cầu. Đếm tần suất bịa: SELECT count(*) FROM chat_answers WHERE rewrite_bo_qua <> ''{}''. ⚠ Cột rewrite_slots vẫn giữ NGUYÊN JSON THÔ model trả về (kể cả ô bị loại) — so hai cột mới ra được cổng đã chặn cái gì.';
COMMENT ON COLUMN chat_answers.nguoi_bo_loc IS
  'Tiêu chí mà CHÍNH NGƯỜI DÙNG chủ động bỏ, bằng cách bấm ✕ trên chip bộ lọc ở giao diện (ChatBody.bo_qua). Chỉ chứa TÊN TRƯỜNG, không bao giờ chứa giá trị — client không được phép đẩy giá trị nào vào đường truy vấn (xem khối 🚨 ở ChatBody.prev_filters). Khác rỗng = hệ thống đã đoán bộ lọc sai đủ để người dùng phải ra tay. Đây là số đo quyết định có cần hộp hỏi lại bộ lọc hay không: nếu cột này gần như luôn rỗng thì cổng xuất xứ đã đủ.';
