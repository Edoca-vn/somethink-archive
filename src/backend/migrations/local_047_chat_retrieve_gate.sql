-- Migration 047 (17/08/2026): model có còn muốn TÌM TÀI LIỆU ở lượt này không — chỉ GHI LẠI.
--
-- Bối cảnh. `app/query_rewrite.SYSTEM_PROMPT` từ lâu đã bắt model trả lời một câu trước khi điền ô:
--
--     🚨 BƯỚC 0 — "Câu hỏi mới có còn đang TÌM TÀI LIỆU trong kho nữa không?"
--
-- Câu đó được trả lời TRONG ĐẦU, mỗi lượt, và ta đã trả tiền cho nó rồi. Nhưng câu trả lời không bao
-- giờ được phát ra: nó chỉ lộ GIÁN TIẾP qua việc 5 ô lọc có rỗng hay không, mà "rỗng" lại gộp hai
-- chuyện khác hẳn nhau — "thôi không tìm tài liệu nữa" và "vẫn tìm, nhưng tìm rộng không lọc gì".
-- Vì thế hôm nay không truy vấn nào trả lời nổi "bao nhiêu % lượt model thấy không cần tìm nữa".
--
-- Số đo được TRƯỚC khi có cột này (17/08/2026, DB local) — cận trên của tỉ lệ đó:
--
--     26 lượt đã gọi model, 1 lượt không điền ô lọc nào.
--
-- Và đúng một dòng ấy nói lên toàn bộ vấn đề: câu hỏi là "định lý Bayes là gì", model bỏ trống cả 5
-- ô — tức nó ĐÃ quyết định đúng — mà cột `mode` vẫn ghi 'generate'. Quyết định của model không chặn
-- được gì: `_dung_cau_tim` vẫn trả về một chuỗi, hệ vẫn quét vector kho đề thi, vẫn sinh câu trả lời
-- trên chunk đề. Mẫu 26 thì quá mỏng để kết luận, và chính chỗ đó là lý do phải dựng dụng cụ đo.
--
-- 🚨 CỘT NÀY KHÔNG CÓ THẨM QUYỀN. Không đường nào đọc nó: không `_dung_cau_tim`, không
-- `_cong_xuat_xu`, không `giai_slots`, không `retrieve()`, không `mode`. Nó đi đúng một chiều
-- model → `hieu_cau_hoi_tiep()` → `routes/chat.py` → cột này, và dừng lại. `tests/unit/
-- test_query_rewrite_gate.py` có một ca chạy hai lần với JSON chỉ khác nhau ở ô cổng rồi khẳng định
-- mọi thứ còn lại giống hệt — không có ca đó thì "chỉ ghi log" là một ý định, không phải tính chất.
--
-- Vì sao đo trước rồi mới trao quyền: đây là cổng `Retrieve` của Self-RAG (arXiv 2310.11511), nhánh
-- "adaptive_retrieval". Với một kho MỘT LĨNH VỰC như kho đề thi này, gần như mọi câu hỏi vào hệ đều
-- về đề thi, nên cổng rất có thể ra [có] gần 100% — tức THOÁI HOÁ. Cột này tồn tại để trả lời câu
-- đó bằng số, và nếu số nói vậy thì ta đóng luôn nhánh đó lại thay vì xây tiếp một tầng kiểm nữa.
-- Chính bài báo cũng chạy ALCE/ASQA — tác vụ gần hệ ta nhất — bằng `--mode always_retrieve`, tức
-- BỎ HẲN cổng này.
--
-- Vì sao NULLABLE, khác migration 045 (ở đó `NOT NULL DEFAULT '{}'`): mảng rỗng của 045 nói được
-- "không bỏ ô nào", một sự kiện có thật. Ở đây NULL mang nghĩa riêng và cần thiết — BƯỚC NÀY KHÔNG
-- GỌI MODEL (rewrite_status = skipped/failed/budget), hoặc model đã chạy mà trả sai schema. Đúng nếp
-- `rewrite_prompt_tokens`. Ép NOT NULL DEFAULT false ở đây là biến "không hỏi" thành "đã trả lời là
-- không" — hỏng đúng thứ cột này sinh ra để đo.
--
-- ⚠ KHÔNG backfill, theo khuôn 044/046. Lượt cũ không có câu trả lời này; đoán ra một cái rồi ghi
-- vào là tạo ra đúng thứ cột này sinh ra để chống.

ALTER TABLE chat_answers
  ADD COLUMN IF NOT EXISTS rewrite_can_tim BOOLEAN;

COMMENT ON COLUMN chat_answers.rewrite_can_tim IS
  'Câu trả lời BƯỚC 0 của app/query_rewrite.SYSTEM_PROMPT, do chính model khai ra ở ô `can_tim_tai_lieu`: lượt này có còn TÌM TÀI LIỆU trong kho nữa không. true = còn tìm · false = chuyển sang hỏi kiến thức thuần, không tìm nữa · NULL = bước viết lại KHÔNG gọi model (rewrite_status = skipped/failed/budget) hoặc model trả sai schema (không phải boolean). 🚨 CỘT CHỈ ĐỂ ĐO, KHÔNG CÓ THẨM QUYỀN: không đường nào đọc nó, `mode` và `retrieve()` chạy y như khi chưa có cột này — false ở đây KHÔNG ngăn được lượt đó quét vector kho đề. Ô `can_tim_tai_lieu` đứng CUỐI propertyOrdering có chủ ý, để nó là BẢN GHI của quyết định đã có chứ không điều kiện lên 5 ô lọc phía trên; nhờ vậy còn đo được cả ca model TỰ MÂU THUẪN (khai false mà vẫn điền đủ ô lọc — so với cột rewrite_slots). Đọc kết quả: SELECT rewrite_can_tim, count(*) FROM chat_answers WHERE rewrite_status IN (''unchanged'',''rewritten'') GROUP BY 1. Đây là số quyết định có nên trao quyền cho cổng này hay bỏ hẳn nhánh adaptive retrieval — gần như toàn true nghĩa là cổng thoái hoá với kho một lĩnh vực, và khi đó ĐỪNG xây thêm tầng kiểm nào nữa.';
