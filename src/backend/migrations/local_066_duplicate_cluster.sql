-- Migration 066 (Đợt 12.5): CỤM TRÙNG LẶP thay con trỏ cha. Idempotent.
--
-- Trước đợt này mỗi đề mang một con trỏ document_ocr.duplicate_of_document_id chỉ sang "bản gốc của
-- tôi". Hình dạng đó có ba bệnh nằm sẵn trong chính nó:
--   · Mũi tên chỉ sai chiều — chiều do THỨ TỰ DÒNG quyết định (tie-break `score > best_score` chặt,
--     nhánh sống-×-sống không có vị từ uploaded_at), mà thứ tự dòng thì không xác định.
--   · Chuỗi nhiều tầng — bất biến "mỗi cụm sâu 1 cấp" chỉ được giữ bằng một vị từ trong câu ứng viên,
--     và Đợt 12 thêm một đường gọi lại so trùng nên tầng thứ hai sinh ra được.
--   · Hai tín hiệu trùng không nói chuyện với nhau — documents.content_hash (trùng khít từng byte)
--     chỉ để hiển thị, còn con trỏ Jaccard mới nuôi nhãn thưởng. Trong một cụm ba tệp giống hệt nhau
--     chỉ một hàng có nút gỡ, vì hàng kia đến từ đường hash.
--
-- 1) documents.duplicate_group_id — NHÃN CỤM. NOT NULL, mặc định bằng id của chính nó (đề đứng một
--    mình là cụm một thành viên). Đầu cụm = thành viên có uploaded_at sớm nhất, hoà thì id nhỏ hơn;
--    bất biến kèm theo là NHÃN LUÔN BẰNG ID CỦA ĐẦU CỤM, nên "tôi là đầu cụm" chỉ là
--    `duplicate_group_id = id`. Lược đồ này KHÔNG BIỂU DIỄN ĐƯỢC tầng thứ hai, nên bệnh chuỗi nhiều
--    tầng biến mất chứ không phải bị vá.
--
--    ⚠️ Tên `group_id` ĐÃ BỊ CHIẾM: documents.group_id (migration 016) là BỘ TÀI LIỆU, không liên
--    quan gì tới trùng lặp. Đừng rút ngắn tên cột mới.
--
-- 2) VÌ SAO TRIGGER chứ không gán tay ở từng câu INSERT. Có 41 chỗ `INSERT INTO documents` trên 17
--    tệp (phần lớn là test). DEFAULT của Postgres không tham chiếu được NEW.id, nên trigger là cơ
--    chế DUY NHẤT phủ hết mọi chỗ chèn — kể cả những chỗ viết sau này.
--
-- 3) VÌ SAO KHÔNG CÓ KHOÁ NGOẠI trên duplicate_group_id. Cột NOT NULL không hấp thụ được
--    ON DELETE SET NULL như migration 049 đã dùng, và hệ thống KHÔNG hard-delete documents ở đâu
--    ngoài test — soft-delete bằng deleted_at. Bản đã gỡ vẫn ở lại trong cụm, đúng nếp Đợt 10 nơi
--    bất biến "bản gốc luôn còn sống" đã bị bỏ có chủ ý.
--
-- 4) VÌ SAO ĐỔI TÊN duplicate_of_document_id → matched_document_id chứ không giữ tên. Về mặt vật lý
--    cột đó đang chứa đúng cái nó sẽ chứa tiếp ("phép so đã đối chiếu tôi với đề nào"); chỉ VAI TRÒ
--    thay đổi — từ DANH TÍNH (cụm của tôi) xuống thuần BẰNG CHỨNG. Giữ tên cũ thì mọi chỗ đọc còn
--    sót đều đọc đúng cú pháp mà sai nghĩa, âm thầm; đổi tên là để grep bắt hết.
--
--    Cột contribution_reward_grants.duplicate_of_document_id KHÔNG đổi tên: đó là ảnh chụp sổ sách
--    tại thời điểm chi tiền, một bảng khác, và nó vẫn ghi DANH TÍNH (đầu cụm) như trước.

ALTER TABLE documents ADD COLUMN IF NOT EXISTS duplicate_group_id UUID;

CREATE OR REPLACE FUNCTION set_duplicate_group_default() RETURNS trigger AS $$
BEGIN
  IF NEW.duplicate_group_id IS NULL THEN NEW.duplicate_group_id := NEW.id; END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_documents_duplicate_group_default ON documents;
CREATE TRIGGER trg_documents_duplicate_group_default
  BEFORE INSERT ON documents FOR EACH ROW EXECUTE FUNCTION set_duplicate_group_default();

UPDATE documents SET duplicate_group_id = id WHERE duplicate_group_id IS NULL;
ALTER TABLE documents ALTER COLUMN duplicate_group_id SET NOT NULL;

-- Index BỘ PHẬN: đại đa số dòng là cụm một mình (nhãn = id) và không ai truy vấn chúng qua nhãn.
-- Chỉ thành viên đã bị kéo vào cụm của người khác mới cần tra ngược.
CREATE INDEX IF NOT EXISTS idx_documents_duplicate_group ON documents (duplicate_group_id)
  WHERE duplicate_group_id <> id;

DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM information_schema.columns
              WHERE table_name = 'document_ocr' AND column_name = 'duplicate_of_document_id') THEN
    ALTER TABLE document_ocr RENAME COLUMN duplicate_of_document_id TO matched_document_id;
  END IF;
END $$;
