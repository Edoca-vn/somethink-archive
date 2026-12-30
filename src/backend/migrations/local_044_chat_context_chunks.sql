-- Migration 044 (nhóm F2b, 08/08/2026): chụp lại ĐOẠN TRÍCH mà mỗi câu trả lời được dựng từ đó.
--
-- Vì sao cần, khi `document_chunks` vẫn còn nguyên và `_CHUNKS_SQL` (nhóm G) lấy chunk theo
-- document_id chỉ tốn một câu SQL:
--
--   Chunk HÔM NAY không phải chunk model đã đọc HÔM ĐÓ. Corpus được chunk lại, admin sửa block, đề bị
--   gỡ khỏi thư viện. Hiện chunk hiện tại dưới một câu trả lời cũ là NÓI DỐI VỀ QUÁ KHỨ — mà lại là
--   kiểu nói dối không ai kiểm được, vì bề ngoài nó không khác gì bản ghi thật.
--
-- Lý do thứ hai, độc lập với giao diện và mạnh hơn: `chat_feedback` (042) snapshot `query`, `answer`,
-- `source_ids`, `context_ids` — nhưng KHÔNG snapshot chữ. Nên trước migration này, một 👎 là không tái
-- dựng được: biết người dùng chấm câu nào tệ, không biết model đã đọc gì để viết ra nó. Cả hai làn
-- eval đều mù đúng ở mối nối truy hồi→sinh (docs/RAG.md §11), và 👎 là dụng cụ duy nhất nhìn vào khe
-- đó — nó chỉ có ích khi kèm được ngữ cảnh.
--
-- ⚠ CỐ Ý KHÔNG backfill. Không có nguồn dữ liệu nào dựng lại đúng ngữ cảnh của lượt cũ; đoán một cái
-- rồi ghi vào đây là tạo ra chính thứ cột này sinh ra để chống.
--
-- ⚠ NULL KHÔNG chỉ có nghĩa "lượt trước 044" (sửa lại 08/08/2026, sau khi đo trên dữ liệu thật).
-- `trong_prompt` rỗng ⇒ dict rỗng ⇒ `_ghi_log` ghi NULL, vì `{}` là falsy trong Python. Ca đó có
-- thật và không hiếm: câu "Xin chào" (08/08/2026) khiến cổng liên quan chặn sạch 10/10 nguồn — đỉnh
-- 0,629 dưới `SAN_LIEN_QUAN` = 0,65 — nên `context_ids` rỗng và model trả lời bằng kiến thức chung.
-- Xem `COMMENT` bên dưới để biết cách phân biệt hai ca; đừng đếm NULL rồi gọi tất cả là mất mát.

ALTER TABLE chat_answers
  ADD COLUMN IF NOT EXISTS context_chunks JSONB;

COMMENT ON COLUMN chat_answers.context_chunks IS
  'Snapshot các đoạn đã vào prompt, dict {document_id: [chunk]} — chunk lưu NGUYÊN hình dạng đã gửi cho client (chunk_index, bai_label, section, content, khop). Khoá của dict luôn là tập con của context_ids (chỉ nguồn model THẬT SỰ đọc, tức đã qua cổng liên quan VÀ lọt ngân sách ký tự), không phải source_ids. NULL mang HAI nghĩa khác hẳn nhau, phân biệt bằng context_ids: (a) cardinality(context_ids) = 0 ⇒ model không đọc gì (cổng liên quan chặn sạch, hoặc câu thuần metadata) — KHÔNG mất mát gì, NULL ở đây là bản ghi đầy đủ và đúng; (b) context_ids KHÔNG rỗng ⇒ lượt có TRƯỚC migration 044, ngữ cảnh đã mất thật, giao diện phải nói ra thay vì lấy chunk hiện tại đắp vào. Đếm đúng phần mất: SELECT count(*) FROM chat_answers WHERE context_chunks IS NULL AND cardinality(context_ids) > 0. TUYỆT ĐỐI không thay cột này bằng một truy vấn document_chunks lúc đọc: chunk hôm nay không phải chunk model đã đọc hôm đó.';
