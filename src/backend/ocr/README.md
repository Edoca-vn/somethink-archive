# OCR toàn văn → Markdown (MinerU cloud VLM)

Package OCR toàn bộ nội dung tài liệu thành **Markdown** (giữ LaTeX/bảng) để nạp cho hệ thống RAG.
Nguồn OCR: **Precision API của [mineru.net](https://mineru.net/apiManage/docs)** bản **VLM
(MinerU2.5-Pro)** — đọc tiếng Việt tốt, không cần GPU local, **miễn phí** (giới hạn: 200MB/200 trang
mỗi file; 1000 trang/ngày ưu tiên cao, vượt vẫn chạy nhưng chậm hơn — không phải trần chi tiêu).

```
file (ảnh/PDF) ──► mineru.net (model_version=vlm) ──► ZIP {full.md, content_list.json(+bbox), layout.json, origin.pdf, images/}
                                                        │
                                                        ├─► lưu NGUYÊN ZIP: src/backend/data/mineru_zips/<document_id>.zip
                                                        └─► parse ──► Markdown + blocks (DB document_content)
```

**OCR toàn văn giờ chạy TỰ ĐỘNG trong tiến trình backend** (không còn cần gõ tay `--queue` trên host):
- `exam`: kích hoạt tức thời ngay sau upload (`app/ocr_trigger.py`, gọi từ `routes/documents.py`).
- `book`/`slides`: dồn vào 1 lượt quét batch **1 lần/ngày lúc 23:00 giờ VN** (`app/ocr_scheduler.py`)
  để không giành slot ưu tiên cao với đề thi trong giờ cao điểm.
- 1 lượt quét dọn-sót tần suất cao hơn cho `exam` (bắt tài liệu kẹt `pending` do task nền chết giữa
  chừng/backend restart).
- Admin có nút **"Chạy OCR ngay"** ở tab Duyệt OCR (`POST /api/ocr/{id}/run`) — retry tài liệu lỗi
  hoặc đẩy vượt hàng đợi book/slides.

Cả 4 đường gọi trên đều đi qua đúng 1 hàm `app/ocr_trigger.py::claim_and_run()` — claim atomic
(`pending`/`failed` → `processing`) chặn race giữa các đường gọi đồng thời trên cùng 1 tài liệu.

Bước **phân loại chữ in / chữ viết tay** sau này kéo theo model nặng (torch/onnx) — đặt trong
`ocr/classify/` (hiện là stub passthrough) để tách khỏi phần còn lại. `ocr/client/` là lớp thích ứng
DUY NHẤT dính tới mineru.net — đổi provider OCR sau này chỉ cần sửa `ocr/client/` + `ocr/parse/`,
không đụng `app/ocr_trigger.py` hay bất cứ chỗ nào khác trong backend.

## Cấu hình

Biến `MINERU_*` đọc thẳng từ env của tiến trình backend (`src/backend/.env` khi chạy ngoài Docker,
hoặc `environment:` trong docker-compose) — không còn `.env` riêng cho package này nữa. Lấy token tại
https://mineru.net/apiManage, điền `MINERU_API_TOKEN=...`. Rỗng → auto-OCR không chạy, tài liệu rơi
`failed` ngay, chờ admin cấu hình rồi bấm "Chạy OCR ngay".

## Chạy CLI ad-hoc (debug)

`ocr/run.py` vẫn còn để OCR thủ công 1 file hoặc quét lại toàn bộ hàng đợi — chạy **trong container
backend** (đã có sẵn mọi biến env + kết nối DB đúng):

```bash
docker compose exec backend python -m ocr.run "data/uploads/.../Cuối kì hè (2023-2024).png" --save
docker compose exec backend python -m ocr.run --queue --dry-run        # chỉ đếm, không gọi API
docker compose exec backend python -m ocr.run --queue --retry-failed   # nhặt lại cả đề 'failed'
docker compose exec backend python -m ocr.run --backfill-aspect        # đo lại "trang có bị xoay" từ ZIP đã lưu, KHÔNG gọi API
```

> ⚠ `--queue` nuốt **mọi** đề đang `pending`. Muốn chạy đúng 1 đề thì truyền `--path-prefix` là
> **đường dẫn đầy đủ** của đề đó (bộ lọc `image_path LIKE prefix || '%'`), và luôn `--dry-run` trước
> để xác nhận đếm ra đúng 1.

**Tự dump bản sao markdown/blocks** mỗi lần OCR (phục vụ gán nhãn chữ in/tay sau này, nguồn chân lý
vẫn là DB) vào `src/backend/ocr/data/dumps/` (gitignored, đổi bằng `OCR_DUMP_DIR`):

```
src/backend/ocr/data/dumps/
├── <document_id>.md           # markdown toàn văn
├── <document_id>.blocks.json  # blocks (type/text/bbox/page_idx) — file để gán nhãn hand/print
└── manifest.jsonl             # mỗi dòng: document_id, image_path, page_count, block_count, dumped_at
```

**Cũng lưu NGUYÊN ZIP kết quả MinerU** (đổi chỗ bằng `OCR_ZIP_DIR`):

```
src/backend/data/mineru_zips/  # gitignored; anh em với uploads/ — backend GHI trực tiếp (tự OCR)
└── <document_id>.zip          # full.md + content_list.json(+v2) + model.json + layout.json
                               # + <id>_origin.pdf + images/ (crop từng vùng)
```

Vì sao giữ cả ZIP: block MinerU không OCR nổi (công thức mờ, chữ viết tay) rơi về `type:"image"`
trỏ tới file trong `images/` của ZIP — trang **admin duyệt block thủ công** (bỏ chữ tay, vá vùng
thiếu) cần ảnh crop đó + `origin.pdf`. Re-OCR ghi đè ZIP nên nội dung luôn khớp
`document_content.blocks` hiện hành. Ad-hoc `--save` cũng lưu `<tên>.zip` vào `OCR_OUTPUT_DIR`.

> UI duyệt đã có: Admin Dashboard → tab **"Duyệt OCR"** → click tài liệu → `/admin/review/<id>`
> (2 pane kiểu mineru.net: trang + box overlay ↔ Markdown hover-sync; verdict giữ/bỏ/sửa auto-save,
> sign-off khi duyệt xong). Frontend: `src/frontend/src/admin/review/`.

**Hệ toạ độ bbox (đã kiểm chứng):** bbox trong `content_list.json`/`document_content.blocks` là
`[x0, y0, x1, y1]` **chuẩn hoá 0–1000 theo TỪNG trục, gốc trên-trái** — không phụ thuộc kích thước
trang: `pixel = bbox/1000 × kích thước ảnh trang hiển thị`. (`layout.json` giữ bbox theo đơn vị pt
của trang, `page_size` mỗi trang; content_list = layout × 1000/page_size.) `origin.pdf` **luôn có**
— MinerU chuẩn hoá cả JPG/PNG đầu vào thành PDF, nên backend render ảnh trang từ file này cho mọi
loại tài liệu (API `GET /api/ocr/{id}/page/{page_idx}`), không cần phân nhánh theo đuôi file.

## Kiến trúc

| Thành phần | Vai trò |
|---|---|
| `ocr/client/` | Gọi mineru.net (luồng batch-upload file local): xin URL → PUT → poll → tải ZIP |
| `ocr/parse/`  | ZIP → `list[Block]` (giữ `bbox`+`page_idx`) + markdown |
| `ocr/classify/` | **Stub** chỗ cắm phân loại chữ in/tay (Protocol + Passthrough — model bàn sau) |
| `ocr/pipeline.py` | Điều phối: OCR → (lọc chữ tay) → markdown. Hiện passthrough (chưa lọc) |
| `ocr/store.py` | Đọc đề pending, ghi `document_content`, set trạng thái — nhận `conn` từ caller (pool của backend khi gọi từ `app/ocr_trigger.py`, hoặc `connect()` độc lập khi chạy CLI) |
| `ocr/run.py` | CLI (ad-hoc + queue, debug) |
| `app/ocr_trigger.py` | Đường gọi MinerU DUY NHẤT khi chạy trong backend — claim atomic + gọi `ocr/pipeline.py` |
| `app/ocr_scheduler.py` | 2 vòng lặp nền: quét dọn-sót cho exam + quét batch 1 lần/ngày cho book/slides |

Nối với backend qua Postgres: `documents.content_ocr_status` (hàng đợi) + bảng `document_content`
(markdown + blocks). Xem `src/backend/migrations/local_029_document_content_ocr.sql` +
`src/backend/migrations/local_048_ocr_processing_status.sql` (trạng thái `processing`).
