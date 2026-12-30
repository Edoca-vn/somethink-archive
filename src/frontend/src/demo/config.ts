// Cấu hình trang demo OCR công khai (/demo/ocr). Sửa tay ở đây rồi build lại frontend.

/** Link mô hình trên Hugging Face (người dùng đưa 28/09/2026).
 *  Để chuỗi rỗng thì nút hiện "Sắp có" và không bấm được. */
export const HUGGINGFACE_URL = "https://huggingface.co/Vphuc/PP-OCRv5-mobile-rec-vi";

/** Phải khớp giới hạn ở backend (app/routes/demo.py). Trang kiểm trước để khỏi tốn một lượt gửi.
 *  PDF chỉ nhận dạng trang 1: backend render trang đó thành ảnh rồi mới gửi engine. */
export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
export const ACCEPTED_TYPES = ["image/jpeg", "image/png", "image/webp", "application/pdf"];

/** Hỏi lại kết quả mỗi 2 giây, bỏ cuộc sau 5 phút (backend tự huỷ lượt MinerU sau 4 phút). */
export const POLL_INTERVAL_MS = 2000;
export const POLL_TIMEOUT_MS = 5 * 60 * 1000;
