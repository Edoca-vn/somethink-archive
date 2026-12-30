"""
Cấu hình module OCR — đọc thẳng từ env của tiến trình, KHÔNG tự load .env riêng (khác trước khi
`ocr/` còn là thư mục độc lập ở src/ocr). Chạy trong backend thì app/config.py đã load
src/backend/.env cho cả tiến trình từ trước; chạy CLI ad-hoc (`docker compose exec backend
python -m ocr.run ...`) thì kế thừa đúng env đó của container.
"""
import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent  # .../src/backend


def _bool(name: str, default: bool) -> bool:
    v = os.getenv(name)
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "yes", "on"}


# ── MinerU cloud (mineru.net Precision API) ──────────────────────────────────
MINERU_API_TOKEN      = os.getenv("MINERU_API_TOKEN", "")
MINERU_BASE_URL       = os.getenv("MINERU_BASE_URL", "https://mineru.net").rstrip("/")
MINERU_MODEL_VERSION  = os.getenv("MINERU_MODEL_VERSION", "vlm")   # 'vlm' | 'pipeline'
MINERU_IS_OCR         = _bool("MINERU_IS_OCR", True)
MINERU_ENABLE_FORMULA = _bool("MINERU_ENABLE_FORMULA", True)
MINERU_ENABLE_TABLE   = _bool("MINERU_ENABLE_TABLE", True)
MINERU_LANGUAGE       = os.getenv("MINERU_LANGUAGE", "")           # rỗng → VLM tự nhận (đa ngữ)
MINERU_POLL_TIMEOUT   = float(os.getenv("MINERU_POLL_TIMEOUT") or "900")
MINERU_POLL_INTERVAL  = float(os.getenv("MINERU_POLL_INTERVAL") or "5")

# ── DB (chia sẻ Postgres với backend, nối độc lập bằng asyncpg) ──────────────
DATABASE_URL = os.getenv("DATABASE_URL", "postgres://postgres:postgres@localhost:5432/somethink")

# ── Đường dẫn (chỉ dùng cho CLI ad-hoc — đường auto-trigger trong backend dùng thẳng app/config.py
# để chắc chắn ghi/đọc cùng 1 thư mục với routes/ocr.py, không tính lại default song song) ─────────
# Ảnh đề nằm ở src/backend/data/uploads; documents.image_path là đường dẫn TƯƠNG ĐỐI so với đây.
UPLOADS_DIR = Path(os.getenv("OCR_UPLOADS_DIR") or (BACKEND_DIR / "data" / "uploads")).resolve()
# Nơi lưu artefact khi chạy ad-hoc --save (markdown, blocks.json).
OUTPUT_DIR = Path(os.getenv("OCR_OUTPUT_DIR") or (BACKEND_DIR / "ocr" / "out")).resolve()
# Nơi dump <document_id>.md + <document_id>.blocks.json + manifest.jsonl khi chạy --queue
# (bản sao tiện label chữ in/tay sau này — nguồn chân lý vẫn là DB). data/ đã gitignore toàn cục.
DUMP_DIR = Path(os.getenv("OCR_DUMP_DIR") or (BACKEND_DIR / "ocr" / "data" / "dumps")).resolve()
# Nơi lưu NGUYÊN ZIP kết quả MinerU theo document (chứa images/ crop + origin.pdf — phục vụ
# admin duyệt block thủ công sau này). Anh em với uploads/ để backend mount & serve được;
# re-OCR ghi đè ZIP → luôn khớp blocks hiện hành trong DB.
ZIP_DIR = Path(os.getenv("OCR_ZIP_DIR") or (BACKEND_DIR / "data" / "mineru_zips")).resolve()
