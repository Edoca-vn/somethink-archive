-- Migration 046 (14/08/2026): bản đồ SỐ TRÍCH DẪN BỀN của một hội thoại.
--
-- Vì sao cần, khi `citations` và `context_ids` đã có:
--
--   Từ đợt này, tài liệu của lượt trước được MANG SANG lượt sau (xem `routes/chat.py::_doc_luot_truoc`).
--   Mang tài liệu cũ sang mà vẫn cấp lại số 1..n mỗi lượt thì cùng một đề đổi số ngay trước mắt người
--   dùng — [^3] ở lượt 1 thành [^7] ở lượt 2. Nên số nay được cấp theo thứ tự XUẤT HIỆN LẦN ĐẦU trong
--   hội thoại và giữ nguyên tới hết cuộc.
--
--   Hệ quả: `citations` THÔI là "chỉ số 1-based trên context_ids". Số bền không còn liền mạch trong
--   một lượt (prompt lượt 3 có thể mang id 2, 7, 9), nên nó không thể là vị trí của bất cứ mảng nào.
--   Không có cột này thì hàng cũ và hàng mới mang HAI NGHĨA trong CÙNG một cột, và không lỗi nào nổ:
--   `_dung_lai_nguon` vẫn suy ra một `cite_index` nào đó, chỉ là trỏ sai tài liệu.
--
-- ⚠ CỐ Ý KHÔNG backfill, theo đúng khuôn 044. Sự có mặt của cột này CHÍNH LÀ dấu phiên bản:
--     cite_map IS NULL     ⇒ lượt trước 046 ⇒ `citations` là VỊ TRÍ trong context_ids (đọc như cũ);
--     cite_map IS NOT NULL ⇒ `citations` là SỐ BỀN, tra ngược qua chính cột này.
--   Đừng viết một script "chuẩn hoá" hàng cũ: số bền của một hội thoại cũ không tồn tại, và đoán ra
--   một cái rồi ghi vào đây là tạo ra đúng thứ cột này sinh ra để chống.
--
-- ⚠ `cite_map` RỘNG HƠN `context_ids`, có chủ ý. `context_ids` giữ nguyên nghĩa "model đã ĐỌC những
--   tài liệu nào ở lượt này" (chỉ tầng nội dung). `cite_map` còn chở cả tài liệu TẦNG DANH TÍNH —
--   những đề model đã đọc ở lượt TRƯỚC, lượt này chỉ còn được nhắc lại bằng một thẻ <nguon> rỗng để
--   số của chúng không bao giờ mất hiệu lực. Đếm nhầm hai tập này là đếm sai cả chi phí lẫn độ phủ.

ALTER TABLE chat_answers
  ADD COLUMN IF NOT EXISTS cite_map JSONB;

-- Ghi lại COMMENT của `citations` (đặt ở migration 037) cho khớp nghĩa mới. Bản cũ nói thẳng "n trỏ
-- vào context_ids theo thứ tự 1-based" — câu đó nay chỉ còn đúng cho hàng có cite_map IS NULL, và để
-- nguyên là mời người đọc sau suy sai trên chính cột đang được đọc nhiều nhất.
COMMENT ON COLUMN chat_answers.citations IS
  'Chỉ số [^n] HỢP LỆ mà model đã dùng trong câu trả lời (số bịa nằm ở cột dropped). Ý nghĩa của n phụ thuộc cite_map: cite_map IS NULL (lượt trước migration 046) ⇒ n là VỊ TRÍ 1-based trong context_ids; cite_map IS NOT NULL ⇒ n là SỐ BỀN của hội thoại, tra ngược qua cite_map. Ở nghĩa mới, n CÓ THỂ trỏ tới một tài liệu KHÔNG có trong context_ids của chính lượt đó: đó là tài liệu tầng danh tính — model đã đọc nó ở lượt trước và lượt này chỉ được nhắc lại tên nó. Đừng viết truy vấn nào giả định n ≤ cardinality(context_ids).';

COMMENT ON COLUMN chat_answers.cite_map IS
  'Bản đồ {document_id: số bền} của MỌI nguồn có mặt trong prompt lượt này — cả tài liệu có nội dung (tầng 1, = context_ids) lẫn tài liệu chỉ còn thẻ danh tính rỗng (tầng 2, đã đọc ở lượt trước của cùng hội thoại). Số cấp theo thứ tự XUẤT HIỆN LẦN ĐẦU trong hội thoại và KHÔNG BAO GIỜ đổi; vì thế nó không liền mạch trong một lượt (prompt lượt 3 có thể mang 2, 7, 9). Bản đồ của lượt GẦN NHẤT là bản đầy đủ của cả cuộc — tầng 2 giữ lại mọi tài liệu cũ — nên `answering.ban_do_so` chỉ cần đọc nó, không phải duyệt lại từ lượt 1. NULL ⇒ lượt ghi TRƯỚC migration 046: khi đó `citations` mang nghĩa CŨ (chỉ số 1-based trên context_ids) và `_dung_lai_nguon` phải đọc theo vị trí; đó là nhánh lùi bắt buộc, không phải nợ kỹ thuật. Đừng backfill.';
