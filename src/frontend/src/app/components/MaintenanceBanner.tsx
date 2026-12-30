import { useState } from "react";
import { AlertTriangle, X } from "lucide-react";

// Công tắc tổng: false → KHÔNG ai thấy banner (kể cả đã/chưa đóng). Bật lại đợt thông báo mới:
//   1) đổi nội dung trong <p> bên dưới, 2) đổi DISMISS_KEY (để ai từng đóng đợt cũ vẫn thấy đợt mới),
//   3) chỉnh MAINTENANCE_DATE, 4) đặt MAINTENANCE_ENABLED = true.
const MAINTENANCE_ENABLED = false;

// Mốc hết hạn thông báo (giờ địa phương). Tháng trong Date tính từ 0 → 7 = tháng 8.
// Banner tự ẩn sau khi qua hết ngày này, khỏi phải xoá code thủ công.
const MAINTENANCE_DATE = new Date(2026, 7, 31, 23, 59, 59);

// Cờ "đã đóng banner" ở localStorage. Đổi key mỗi đợt thông báo mới
// → người dùng từng đóng đợt cũ vẫn thấy lại thông báo đợt mới.
const DISMISS_KEY = "maintenance_2026_summer_dismissed";

// Thanh thông báo màu hổ phách, đóng được, đặt ngay trên header.
export function MaintenanceBanner() {
  const [dismissed, setDismissed] = useState(
    () => localStorage.getItem(DISMISS_KEY) === "1"
  );

  // Tắt tổng → không ai thấy, bất kể đã đóng hay chưa, đã qua mốc hay chưa.
  if (!MAINTENANCE_ENABLED) return null;
  // Đã qua mốc hết hạn hoặc người dùng đã đóng → không hiện.
  if (Date.now() > MAINTENANCE_DATE.getTime()) return null;
  if (dismissed) return null;

  function dismiss() {
    localStorage.setItem(DISMISS_KEY, "1");
    setDismissed(true);
  }

  return (
    <div className="bg-amber-50 border-b border-amber-200">
      <div className="max-w-screen-xl mx-auto px-4 sm:px-6 py-2.5 flex items-center gap-3">
        <AlertTriangle size={18} className="text-amber-600 flex-shrink-0" />
        <p className="text-sm text-amber-800 flex-1">
          <span className="font-medium">Thông báo:</span>{" "}
          trong thời gian hè, Somethink sẽ tập trung đẩy mạnh việc xây dựng tính năng
          và vá lỗi dẫn đến gặp nhiều gián đoạn. Mong bạn thông cảm!
        </p>
        <button
          onClick={dismiss}
          className="flex-shrink-0 p-1 rounded text-amber-500 hover:text-amber-700 hover:bg-amber-100 transition-colors"
          aria-label="Đóng thông báo"
        >
          <X size={16} />
        </button>
      </div>
    </div>
  );
}
