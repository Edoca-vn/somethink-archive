"""
Mã trạng thái DUYỆT OCR của một tài liệu — đọc bởi cổng chặn phê duyệt
(`contribution_reward.chua_du_dieu_kien`). Bốn mã này dựng thẳng trong SQL ở
`routes/admin.py::_OCR_SIGNOFF_SQL`; module chỉ giữ tên hằng để hai bên gọi cùng một từ vựng.

LỊCH SỬ — đọc trước khi thêm gì vào đây. Đợt 11 (09/09/2026) module này ĐO trục 3 của thang thưởng
từ công sửa của admin ở trang duyệt OCR (ký tự bị xoá/gõ lại, trọng số theo lý do). Đợt 17
(15/09/2026) BỎ phép đo: đo lại trên 99 đề đã ký duyệt thì một lượt Sửa bị tính cả block và tính hai
lần, miễn trừ `unparsed_image` chưa miễn được ký tự nào, công biên tập bị trừ như lỗi bản chụp, và cùng
một kết quả ra điểm khác nhau tuỳ admin bấm nút nào. Trục 3 nay là nhãn admin tự chọn
(`reward_rubric.TAGS_OCR`).

🚨 Muốn làm máy GỢI Ý nhãn đó thì đọc ghi chú Đợt 17 trong file lộ trình thưởng quota trước, và xem
code cũ ở commit e88fbfa — nhưng ĐỪNG khôi phục nguyên công thức: bốn lỗi kể trên nằm ngay trong nó.
"""

# Trạng thái sign-off — mã ổn định cho FE, cùng nếp `duplicate`/`school_match`.
CHUA_OCR      = "chua_ocr"        # chưa có document_content.blocks
CHUA_SIGN_OFF = "chua_sign_off"   # có blocks, admin chưa xác nhận duyệt xong
STALE         = "stale"           # đã xác nhận nhưng trên BẢN blocks cũ (đã re-OCR sau đó)
XONG          = "xong"
