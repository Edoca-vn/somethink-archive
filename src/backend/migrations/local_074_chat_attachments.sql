-- Migration 074 (Plan B — đính kèm PDF trong chat, issue #176): người dùng gửi PDF ngay trong một hội thoại
-- rồi hỏi về nó. Idempotent.
--
-- Ba bảng, đi từ file tới chunk:
--   chat_attachments              — một file người dùng gửi, gắn một hội thoại. Xoá chỉ là xoá MỀM.
--   chat_attachment_extractions   — mỗi lần trích (text layer + vision + chunk) là một PHIÊN BẢN. Đổi
--                                   EXTRACTOR_VERSION/CHUNKER_VERSION thì tạo phiên bản mới, bản cũ giữ nguyên;
--                                   `chat_attachments.active_extraction_id` trỏ bản đang dùng.
--   chat_attachment_chunks        — chunk + vector của một phiên bản.
--
-- File gốc và mọi bản trung gian nằm trên đĩa (app/config.py::CHAT_UPLOADS_DIR), DB chỉ giữ đường dẫn.
--
-- `ON DELETE RESTRICT` giữa ba bảng: không có đường xoá cứng nào, và snapshot chunk trong
-- `chat_answers.attachment_chunks` (migration 076) phải luôn truy ngược được về phiên bản đã sinh ra nó.
--
-- `user_id` ON DELETE SET NULL (khác `chat_conversations.user_id` là CASCADE): file còn dòng `ai_usage`
-- (migration 075) trỏ tới, xoá tài khoản không được làm mất dấu số tiền đã tiêu.

CREATE TABLE IF NOT EXISTS chat_attachments (
  id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  conversation_id      UUID REFERENCES chat_conversations(id) ON DELETE SET NULL,
  user_id              UUID REFERENCES users(id) ON DELETE SET NULL,
  file_name            TEXT NOT NULL,       -- tên người dùng đặt: KHÔNG đáng tin, escape khi đưa vào prompt
  size_bytes           BIGINT NOT NULL,
  sha256               TEXT NOT NULL,
  page_count           INT,
  status               TEXT NOT NULL CHECK (status IN ('uploaded', 'extracting', 'embedding', 'ready', 'failed')),
  error_code           TEXT,                -- mã lỗi người dùng thấy (app/routes/chat_attachments.py)
  active_extraction_id UUID,                -- không FK: phiên bản tạo SAU dòng này (gà và trứng)
  storage_dir          TEXT NOT NULL,       -- tương đối với CHAT_UPLOADS_DIR: <user_id>/<attachment_id>
  created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
  deleted_at           TIMESTAMPTZ          -- xoá MỀM; không có xoá cứng
);

-- Gửi lại đúng file đó trong cùng hội thoại thì trả bản cũ (so sha256). File đã xoá mềm không chặn gửi lại.
CREATE UNIQUE INDEX IF NOT EXISTS chat_attachments_conv_sha_uq
  ON chat_attachments (conversation_id, sha256) WHERE deleted_at IS NULL;

CREATE INDEX IF NOT EXISTS chat_attachments_conv_idx
  ON chat_attachments (conversation_id) WHERE deleted_at IS NULL;

-- Trần ngày và trần dung lượng đếm theo người, TÍNH CẢ file đã xoá mềm (nếu không, xoá rồi gửi lại là lách trần).
CREATE INDEX IF NOT EXISTS chat_attachments_user_created_idx
  ON chat_attachments (user_id, created_at);

CREATE TABLE IF NOT EXISTS chat_attachment_extractions (
  id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  attachment_id     UUID NOT NULL REFERENCES chat_attachments(id) ON DELETE RESTRICT,
  version           INT NOT NULL,           -- thư mục v<version>/ trên đĩa
  extractor_version INT NOT NULL,
  chunker_version   INT NOT NULL,
  pages_text_layer  INT,
  pages_vision      INT,
  pages_skipped     INT,                    -- trang scan vượt trần vision hoặc lô vision lỗi
  total_chars       INT,
  n_chunks          INT,
  stats             JSONB,                  -- {truncated, ...} — hiện trên chip
  created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (attachment_id, version)
);

CREATE TABLE IF NOT EXISTS chat_attachment_chunks (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  extraction_id   UUID NOT NULL REFERENCES chat_attachment_extractions(id) ON DELETE RESTRICT,
  attachment_id   UUID NOT NULL REFERENCES chat_attachments(id) ON DELETE RESTRICT,
  conversation_id UUID,                     -- phi chuẩn hoá cho WHERE của truy hồi
  chunk_index     INT NOT NULL,
  content         TEXT NOT NULL,
  page_from       INT,
  page_to         INT,
  heading_path    TEXT,
  source          TEXT CHECK (source IN ('text_layer', 'vision', 'mixed')),
  embedding       vector(768),
  token_count     INT,
  embedded_at     TIMESTAMPTZ,
  metadata        JSONB,
  UNIQUE (extraction_id, chunk_index)
);

-- Mỗi hội thoại chỉ vài file, vài chục chunk ⇒ quét chính xác theo conversation_id, KHÔNG cần HNSW.
CREATE INDEX IF NOT EXISTS chat_attachment_chunks_conv_idx
  ON chat_attachment_chunks (conversation_id);

-- ── Tên hội thoại tạo từ file ───────────────────────────────────────────────────────────────────
-- Gửi file khi chưa có hội thoại thì hội thoại được tạo với tên = tên file (`title_source = 'file'`). Câu hỏi
-- ĐẦU TIÊN sau đó đổi tên theo câu hỏi như mọi hội thoại (một lần, rồi `title_source` thành 'question').
ALTER TABLE chat_conversations ADD COLUMN IF NOT EXISTS title_source TEXT NOT NULL DEFAULT 'question'
  CHECK (title_source IN ('question', 'file'));

COMMENT ON COLUMN chat_conversations.title_source IS
  '''question'' = tên cắt từ câu hỏi đầu tiên hoặc người dùng tự đặt. ''file'' = hội thoại tạo lúc gửi file đính kèm, tên tạm là tên file; lượt hỏi đầu tiên đổi tên theo câu hỏi và đặt lại cột này thành ''question'' (routes/chat.py).';

COMMENT ON COLUMN chat_conversations.title IS
  'Lúc tạo: cắt từ câu hỏi đầu tiên (app/conversations.py::dat_ten), hoặc tên file nếu hội thoại tạo từ file đính kèm (title_source = ''file'', migration 074) — khi đó lượt hỏi đầu tiên ghi lại cột này theo câu hỏi, đúng một lần. Từ migration 073 người dùng đổi được qua PATCH: 1–80 ký tự, gộp khoảng trắng, không ký tự điều khiển. Ngoài hai trường hợp trên, hỏi tiếp KHÔNG ghi lại cột này. CỐ Ý không nhờ model đặt tên: mỗi hội thoại sẽ tốn thêm một lệnh gọi, tính vào đúng cái trần chi tiêu đang đi bảo vệ.';

-- ── ĐÍNH CHÍNH migration 073 ─────────────────────────────────────────────────────────────────────
-- 073 viết "Bốn đường ghi". Từ migration này là NĂM: thêm UPDATE `title` + `title_source` ở lượt hỏi đầu tiên
-- của hội thoại tạo từ file đính kèm.
COMMENT ON TABLE chat_conversations IS
  'Hội thoại chatbot của người dùng, sống vĩnh viễn. Xoá phía người dùng là xoá MỀM (deleted_at) và KHÔNG đụng chat_answers — xoá dòng chi phí đồng nghĩa với hoàn lại trần token (app/budget.py). Không có updated_at: suy từ max(chat_answers.created_at). Năm đường ghi: INSERT lúc tạo, deleted_at lúc xoá, title và pinned_at qua PATCH /api/chat/conversations/{id}, title + title_source ở lượt hỏi đầu của hội thoại tạo từ file đính kèm (migration 074).';
