import os
from pathlib import Path
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")

# Default chỉ là placeholder cho chạy script local; prod/Docker phải đặt DATABASE_URL qua env.
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgres://postgres:postgres@localhost:5432/somethink",
)

UPLOADS_DIR = BACKEND_DIR / "data" / "uploads"
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

# PDF người dùng đính kèm trong chat (app/chat_attachments.py). Cố ý nằm NGOÀI UPLOADS_DIR: thư mục đó
# được mount công khai ở /files, còn file ở đây chỉ chủ của nó được tải về.
CHAT_UPLOADS_DIR = BACKEND_DIR / "data" / "chat_uploads"
CHAT_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

# ZIP kết quả MinerU per-document — backend tự OCR (app/ocr_trigger.py) nên là bên GHI trực tiếp.
# Nguồn ảnh crop + origin.pdf cho API duyệt block (/api/ocr/...).
MINERU_ZIPS_DIR = BACKEND_DIR / "data" / "mineru_zips"
MINERU_ZIPS_DIR.mkdir(parents=True, exist_ok=True)

CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000").split(",")

GOOGLE_CLIENT_ID     = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
JWT_SECRET           = os.getenv("JWT_SECRET", "change-me-in-production")
FRONTEND_URL         = os.getenv("FRONTEND_URL", "http://localhost:5173")
BACKEND_URL          = os.getenv("BACKEND_URL",  "http://localhost:8000")

# SMTP gửi email xác nhận đăng ký (Resend qua SMTP chuẩn, nhưng provider-agnostic — đổi provider
# chỉ cần đổi env). SMTP_HOST rỗng (dev local) → KHÔNG gửi mail thật, log link xác nhận ra log backend.
SMTP_HOST     = os.getenv("SMTP_HOST", "")
SMTP_PORT     = int(os.getenv("SMTP_PORT") or "465")  # 465 → SMTPS; khác (587) → STARTTLS
SMTP_USER     = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM     = os.getenv("SMTP_FROM", "Some think <no-reply@localhost>")

# Email admin (phân cách bằng dấu phẩy) — quyết định ai vào được trang /admin. Chuẩn hóa lowercase,
# bỏ khoảng trắng. Rỗng → không có admin nào (mặc định an toàn: phải cấu hình rõ khi deploy).
ADMIN_EMAILS = {e.strip().lower() for e in os.getenv("ADMIN_EMAILS", "").split(",") if e.strip()}

# Auto-labeling (Gemini). Rỗng → bỏ qua labeling, upload vẫn hoạt động bình thường.
GEMINI_API_KEY       = os.getenv("GEMINI_API_KEY", "")

# Google Drive API key (chỉ đọc metadata + cây zip của link PUBLIC để auto-fill doc_type 'link').
# Rỗng → bỏ qua đọc Drive (link vẫn đăng thủ công bình thường).
GOOGLE_DRIVE_API_KEY = os.getenv("GOOGLE_DRIVE_API_KEY", "")

# Service Account (đường dẫn key JSON) cho Drive API: XÁC THỰC để lấy TÊN THẬT + email chủ sở hữu file
# (vd 'Nguyễn Việt Phúc'). API key là ẩn danh nên chỉ trả prefix email. Rỗng → rơi về GOOGLE_DRIVE_API_KEY.
GOOGLE_SERVICE_ACCOUNT_FILE = os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", "")

# Gotenberg: convert DOCX→PDF để AI đọc bìa sách. Rỗng → bỏ qua convert (DOCX vẫn upload, không auto-fill).
GOTENBERG_URL        = os.getenv("GOTENBERG_URL", "")

# MinerU (OCR toàn văn, app/ocr_trigger.py + ocr/). Rỗng token → MineruClient tự chối, tài liệu rơi
# 'failed' chờ admin cấu hình + bấm "Chạy OCR ngay" (xem ocr/client/mineru_api.py::MineruClient).
def _bool_env(name: str, default: bool) -> bool:
    v = os.getenv(name)
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "yes", "on"}


MINERU_API_TOKEN      = os.getenv("MINERU_API_TOKEN", "")
MINERU_BASE_URL       = os.getenv("MINERU_BASE_URL", "https://mineru.net").rstrip("/")
MINERU_MODEL_VERSION  = os.getenv("MINERU_MODEL_VERSION", "vlm")   # 'vlm' | 'pipeline'
MINERU_IS_OCR         = _bool_env("MINERU_IS_OCR", True)
MINERU_ENABLE_FORMULA = _bool_env("MINERU_ENABLE_FORMULA", True)
MINERU_ENABLE_TABLE   = _bool_env("MINERU_ENABLE_TABLE", True)
MINERU_LANGUAGE       = os.getenv("MINERU_LANGUAGE", "")          # rỗng → VLM tự nhận (đa ngữ)
MINERU_POLL_TIMEOUT   = float(os.getenv("MINERU_POLL_TIMEOUT") or "900")
MINERU_POLL_INTERVAL  = float(os.getenv("MINERU_POLL_INTERVAL") or "5")
