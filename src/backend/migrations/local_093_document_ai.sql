-- Migration 093: panel "Hỏi AI" trên trang xem tài liệu /documents/{id}. Idempotent.
--
-- Sinh viên hỏi về MỘT tài liệu ngay trên trang xem. Chữ của tài liệu lấy từ đúng một nguồn
-- (app/document_reader.py::source_for):
--   · `document_chunks` của kho, khi tài liệu thuộc CHUNK_DOC_TYPES và đã có chunk (0 đồng);
--   · không thì một BẢN ĐỌC RIÊNG theo đường của file đính kèm chat (Plan B, 074): lớp chữ → vision cho trang
--     scan → chunk → embed. Bản đọc chỉ tạo khi lần đầu có người đăng nhập mở panel, và không trừ hạn mức token
--     của ai: chi phí ghi sổ `ai_usage` kèm người kích hoạt.
--
-- Bốn bảng mới, đi từ tài liệu tới chunk:
--   document_reads               — trạng thái bản đọc của một tài liệu (một dòng mỗi tài liệu). `updated_at` là
--                                  LEASE của lượt đọc đang chạy, cùng nếp `chat_attachments`.
--   document_read_extractions    — mỗi lượt đọc một PHIÊN BẢN; giữ luôn văn bản ghép (`merged_md`) và `stats`
--                                  trong DB, không ghi gì ra đĩa.
--   document_read_chunks         — chunk + vector của một phiên bản.
--   document_study               — tóm tắt (khi tài liệu không có mô tả) + 3 câu gợi ý, sinh một lần cho mỗi tài liệu.
--
-- Mọi khoá ngoại về `documents` là ON DELETE CASCADE: xoá cứng tài liệu thì bản đọc vô nghĩa. Xoá MỀM
-- (`deleted_at`) không xoá gì; mọi đường đọc/ghi tự lọc `documents.deleted_at IS NULL`.
-- `active_extraction_id` và `extraction_id` không đặt FK: phiên bản tạo SAU dòng trỏ tới nó (như 074).

CREATE TABLE IF NOT EXISTS document_reads (
  document_id          UUID PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
  status               TEXT NOT NULL CHECK (status IN ('queued', 'extracting', 'embedding', 'ready', 'failed')),
  error_code           TEXT,
  page_count           INT,
  active_extraction_id UUID,
  -- Người kích hoạt lượt đọc ĐẦU TIÊN. Trần "số tài liệu mới mỗi người mỗi ngày" đếm theo cột này + created_at;
  -- lượt đọc lại sau lỗi dùng lại dòng cũ nên không bị đếm thêm.
  requested_by         UUID REFERENCES users(id) ON DELETE SET NULL,
  created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS document_reads_requested_by_idx
  ON document_reads (requested_by, created_at);

CREATE TABLE IF NOT EXISTS document_read_extractions (
  id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  document_id       UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  version           INT NOT NULL,
  extractor_version INT NOT NULL,
  chunker_version   INT NOT NULL,
  pages_text_layer  INT,
  pages_vision      INT,
  pages_skipped     INT,
  total_chars       INT,
  n_chunks          INT,
  merged_md         TEXT,
  stats             JSONB,
  created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (document_id, version)
);

CREATE TABLE IF NOT EXISTS document_read_chunks (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  extraction_id UUID NOT NULL REFERENCES document_read_extractions(id) ON DELETE CASCADE,
  document_id   UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  chunk_index   INT NOT NULL,
  content       TEXT NOT NULL,
  page_from     INT,              -- NULL với file chữ (.txt, .py, .ipynb…): không có trang
  page_to       INT,
  heading_path  TEXT,
  source        TEXT CHECK (source IN ('text_layer', 'vision', 'mixed', 'text_file')),
  embedding     vector(768),
  token_count   INT,
  embedded_at   TIMESTAMPTZ,
  metadata      JSONB,
  UNIQUE (extraction_id, chunk_index)
);

-- Mỗi tài liệu vài chục tới vài trăm chunk ⇒ quét chính xác theo document_id, không cần HNSW.
CREATE INDEX IF NOT EXISTS document_read_chunks_document_idx
  ON document_read_chunks (document_id);

CREATE TABLE IF NOT EXISTS document_study (
  document_id   UUID PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
  status        TEXT NOT NULL CHECK (status IN ('generating', 'ready', 'failed')),
  -- NULL khi tài liệu có mô tả lúc sinh: mô tả của người đăng luôn thắng, quyết LÚC ĐỌC.
  summary       TEXT,
  questions     JSONB,            -- mảng 3 câu gợi ý
  model         TEXT,
  based_on      TEXT CHECK (based_on IN ('corpus', 'read')),
  extraction_id UUID,             -- phiên bản bản đọc đã dùng (based_on = 'read')
  error         TEXT,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()   -- lease của lượt đang sinh
);

-- ── Hội thoại gắn một tài liệu ───────────────────────────────────────────────────────────────────
-- Hội thoại của panel tài liệu nằm chung bảng với /chat nhưng /chat KHÔNG BAO GIỜ thấy chúng: mọi câu SQL của
-- app/conversations.py lọc `document_id IS NULL`.
ALTER TABLE chat_conversations ADD COLUMN IF NOT EXISTS document_id UUID REFERENCES documents(id) ON DELETE CASCADE;

CREATE INDEX IF NOT EXISTS chat_conversations_user_document_idx
  ON chat_conversations (user_id, document_id) WHERE deleted_at IS NULL AND document_id IS NOT NULL;

COMMENT ON COLUMN chat_conversations.document_id IS
  'NULL = hội thoại của /chat. Khác NULL = hội thoại của panel Hỏi AI trên trang tài liệu này (migration 093): /chat không liệt kê, không sửa, không xoá, không gửi tiếp được (app/conversations.py lọc document_id IS NULL); panel mở lại cuộc gần nhất của người dùng trên tài liệu đó.';

COMMENT ON TABLE chat_conversations IS
  'Hội thoại chatbot của người dùng, sống vĩnh viễn. Xoá phía người dùng là xoá MỀM (deleted_at) và KHÔNG đụng chat_answers — xoá dòng chi phí đồng nghĩa với hoàn lại trần token (app/budget.py). Không có updated_at: suy từ max(chat_answers.created_at). Năm đường ghi: INSERT lúc tạo, deleted_at lúc xoá, title và pinned_at qua PATCH /api/chat/conversations/{id}, title + title_source ở lượt hỏi đầu của hội thoại tạo từ file đính kèm (migration 074). Từ migration 093 có thêm hội thoại gắn tài liệu (document_id khác NULL), tạo bởi app/document_chat.py và chỉ đi qua đường của panel tài liệu.';

-- ── Lượt hỏi trên panel tài liệu ─────────────────────────────────────────────────────────────────
-- Mỗi lượt là một dòng `chat_answers` như /chat, để hạn mức, kho thưởng, 👍/👎 và billing chạy nguyên.
ALTER TABLE chat_answers ADD COLUMN IF NOT EXISTS document_excerpts JSONB;

COMMENT ON COLUMN chat_answers.document_excerpts IS
  'Lượt hỏi trên panel tài liệu (prompt_variant = ''tai_lieu'' hoặc lượt hạ cấp vì hạn mức): SNAPSHOT của lượt — {source, extraction_id, whole, min_sim, candidates: [{chunk_index, score}], excerpts: [{n, chunk_index, page_from, page_to, heading_path, content}]}. excerpts = các đoạn đã đưa vào prompt hoặc đã hiện cho người dùng, đánh số 1..k theo lượt; lịch sử và chip trang dựng lại từ đây, không tra bảng chunk. candidates = top 6 đoạn theo điểm cosine với câu hỏi (attachment_context.ATTACH_TOPK, điểm làm tròn 4 chữ số), lưu cả khi tài liệu được đưa trọn, để đo lại ngưỡng từ câu hỏi thật; đoạn nào thật sự vào prompt thì đối chiếu chunk_index với excerpts. whole = true khi tài liệu nhỏ được đưa trọn (ngưỡng không áp). min_sim = ngưỡng đang dùng lúc ghi. extraction_id NULL khi source = ''corpus''. Điểm và candidates không gửi ra giao diện.';

ALTER TABLE chat_answers DROP CONSTRAINT IF EXISTS chat_answers_prompt_variant_check;
ALTER TABLE chat_answers ADD CONSTRAINT chat_answers_prompt_variant_check
  CHECK (prompt_variant IS NULL OR prompt_variant IN ('base', 'dinh_kem', 'tai_lieu'));

COMMENT ON COLUMN chat_answers.prompt_variant IS
  '''base'' = lượt /chat không file (prompt giữ nguyên từng byte). ''dinh_kem'' = lượt /chat có file đính kèm (076). ''tai_lieu'' = lượt hỏi trên panel tài liệu (093), prompt answering.SYSTEM_PROMPT_DOCUMENT. NULL = lượt không gọi model sinh (list, hạ cấp vì trần) hoặc dòng có trước 076.';

-- Ba COMMENT dưới chép nguyên bản gần nhất (039, 044, 046) rồi nối thêm câu về lượt tài liệu.
COMMENT ON COLUMN chat_answers.citations IS
  'Chỉ số [^n] HỢP LỆ mà model đã dùng trong câu trả lời (số bịa nằm ở cột dropped). Ý nghĩa của n phụ thuộc cite_map: cite_map IS NULL (lượt trước migration 046) ⇒ n là VỊ TRÍ 1-based trong context_ids; cite_map IS NOT NULL ⇒ n là SỐ BỀN của hội thoại, tra ngược qua cite_map. Ở nghĩa mới, n CÓ THỂ trỏ tới một tài liệu KHÔNG có trong context_ids của chính lượt đó: đó là tài liệu tầng danh tính — model đã đọc nó ở lượt trước và lượt này chỉ được nhắc lại tên nó. Đừng viết truy vấn nào giả định n ≤ cardinality(context_ids). Lượt tài liệu (prompt_variant = ''tai_lieu'', migration 093, cite_map NULL): n là số của ĐOẠN trong document_excerpts của CHÍNH lượt đó, không phải vị trí trong context_ids.';

COMMENT ON COLUMN chat_answers.context_ids IS
  'Các nguồn THẬT SỰ vào prompt (có cite_index). Từ GĐ2d, hiệu source_ids − context_ids là các '
  'nguồn bị CỔNG LIÊN QUAN chặn vì điểm quá thấp — xem SAN_LIEN_QUAN/BIEN_LIEN_QUAN ở app/answering.py. '
  'Lượt tài liệu (migration 093): đúng một phần tử là tài liệu đang xem, bằng source_ids.';

COMMENT ON COLUMN chat_answers.context_chunks IS
  'Snapshot các đoạn đã vào prompt, dict {document_id: [chunk]} — chunk lưu NGUYÊN hình dạng đã gửi cho client (chunk_index, bai_label, section, content, khop). Khoá của dict luôn là tập con của context_ids (chỉ nguồn model THẬT SỰ đọc, tức đã qua cổng liên quan VÀ lọt ngân sách ký tự), không phải source_ids. NULL mang HAI nghĩa khác hẳn nhau, phân biệt bằng context_ids: (a) cardinality(context_ids) = 0 ⇒ model không đọc gì (cổng liên quan chặn sạch, hoặc câu thuần metadata) — KHÔNG mất mát gì, NULL ở đây là bản ghi đầy đủ và đúng; (b) context_ids KHÔNG rỗng ⇒ lượt có TRƯỚC migration 044, ngữ cảnh đã mất thật, giao diện phải nói ra thay vì lấy chunk hiện tại đắp vào. Đếm đúng phần mất: SELECT count(*) FROM chat_answers WHERE context_chunks IS NULL AND cardinality(context_ids) > 0. TUYỆT ĐỐI không thay cột này bằng một truy vấn document_chunks lúc đọc: chunk hôm nay không phải chunk model đã đọc hôm đó. NGOẠI LỆ thứ ba (migration 093): lượt tài liệu (prompt_variant = ''tai_lieu'' hoặc document_excerpts khác NULL) để cột này NULL dù context_ids không rỗng — đoạn đã đọc nằm ở document_excerpts. Câu đếm phần mất ở trên phải thêm AND document_excerpts IS NULL.';

-- ── Sổ ai_usage: ba khoản của panel tài liệu ─────────────────────────────────────────────────────
--   extract_document_read — một lời gọi vision cho một trang scan của bản đọc. Trần vision ngày của bản đọc đếm
--                           `sum(items)` của chính các dòng này, TÁCH khỏi trần của file đính kèm.
--   embed_document_read   — một lô embed chunk của bản đọc; như `embed_document`, quy token từ ký tự lúc đọc.
--   document_study        — một lượt sinh tóm tắt + câu gợi ý.
-- Cả ba gắn `document_id` + `user_id` người kích hoạt.
ALTER TABLE ai_usage DROP CONSTRAINT IF EXISTS ai_usage_purpose_check;
ALTER TABLE ai_usage ADD CONSTRAINT ai_usage_purpose_check CHECK (purpose IN (
  'label', 'pick_course', 'embed_document', 'embed_chat_attachment', 'extract_chat_attachment',
  'extract_document_read', 'embed_document_read', 'document_study'
));

ALTER TABLE ai_usage DROP CONSTRAINT IF EXISTS ai_usage_embed_shape;
ALTER TABLE ai_usage ADD CONSTRAINT ai_usage_embed_shape CHECK (
  (purpose IN ('embed_document', 'embed_chat_attachment', 'embed_document_read')) = (input_chars IS NOT NULL)
);
