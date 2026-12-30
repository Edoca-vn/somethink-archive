-- 057 — Bình chọn 👍/👎 công khai cho tài liệu, một phiếu/người/tài liệu (đổi/xoá được).
--
-- Điểm ròng (upvotes - downvotes) là khoá sắp xếp PHỤ trong list_documents: giữa các bản trùng khít
-- content_hash mà KHÔNG phải bản của người xem, bản điểm ròng cao hơn được chọn làm đại diện hiển thị.
-- Người đăng luôn thấy bản của chính mình bất kể điểm — khoá CASE WHEN uploaded_by = viewer trong
-- list_documents đứng TRƯỚC điểm ròng trong ORDER BY nên không bị điểm số ghi đè.
--
-- FK CASCADE cả hai chiều tới documents(id)/users(id) — KHÁC chat_feedback (042, cố ý KHÔNG FK vì
-- chat_answers là nhật ký nghiệm thu có thể xoá sạch). documents/users không có tuyên bố "xoá sạch
-- không hỏng gì" đó — cùng nhóm document_ocr/document_content/contribution_reward_grants (đều FK
-- CASCADE về documents(id)). Một phiếu không snapshot gì cả, chỉ có nghĩa khi cả tài liệu lẫn người
-- bình chọn còn tồn tại, nên dọn theo cả hai chiều là đúng.
--
-- UNIQUE (document_id, created_by): một người một phiếu cho một tài liệu. Endpoint dùng upsert-hoặc-
-- xoá: đổi ý 👍⇄👎 được (upsert), bấm lại đúng chiều đang chọn thì xoá phiếu (về trung lập) — khác
-- chat_feedback (chỉ upsert, không có đường xoá) vì yêu cầu sản phẩm ở đây là "bấm lại = bỏ chọn".

CREATE TABLE IF NOT EXISTS document_votes (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  vote        TEXT NOT NULL CHECK (vote IN ('up', 'down')),
  created_by  UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (document_id, created_by)
);

COMMENT ON TABLE document_votes IS
  'Bình chọn 👍/👎 công khai cho một tài liệu, một phiếu/người/tài liệu (đổi/xoá được). Điểm ròng '
  '(upvotes - downvotes) là khoá sắp xếp PHỤ để chọn đại diện hiển thị giữa các bản trùng content_hash '
  '— xem list_documents trong app/routes/documents.py.';
