import { useEffect, useState, type MouseEvent } from "react";
import { ArrowUp } from "lucide-react";
import { IconButton } from "../../profile/IconButton";

// Cuộn quá ngưỡng này (px) mới hiện nút.
const SHOW_AFTER_PX = 300;

// Nút nổi "Lên đầu trang" cho các trang dài cuộn bằng window: Bảng tin (cuộn vô hạn) và /contribute.
// Tab khoa, /profile, trang duyệt admin CỐ Ý không gắn — chúng phân trang. `className` = lớp vị trí,
// mỗi trang tự truyền vì trang chủ phải né nút "+" ở góc phải dưới.
//
// Listener passive, không debounce: setState cùng giá trị thì React bỏ qua render, nên chỉ render lại
// lúc vượt/lùi qua ngưỡng; debounce chỉ làm nút hiện trễ. Gỡ listener khi unmount — App chỉ mount nút
// ở Bảng tin, nên chuyển sang tab khoa là gỡ.
export function ScrollToTopButton({ className }: { className: string }) {
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const onScroll = () => setVisible(window.scrollY > SHOW_AFTER_PX);
    // Mount khi đã ở giữa trang (Back từ trang chi tiết về Bảng tin) thì hiện ngay.
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  function scrollToTop(e: MouseEvent<HTMLButtonElement>) {
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.scrollTo({ top: 0, behavior: reduceMotion ? "auto" : "smooth" });
    // Nút sắp bị ẩn: không để focus kẹt trên nó, Tab kế tiếp bắt đầu lại từ đầu trang.
    e.currentTarget.blur();
  }

  // Lớp ngoài lo hiệu ứng hiện/ẩn, tách khỏi `transition-colors` của IconButton.
  // 🚨 Tailwind v4 viết `scale-*` bằng thuộc tính CSS `scale` riêng, KHÔNG phải `transform` — transition
  // phải liệt kê `scale`, ghi `transform` thì nút bật/tắt cụt không có hiệu ứng.
  // z-20 = ngang nút "+" của trang chủ, dưới mọi modal. Viết số thẳng vì thang z của theme.css không vào
  // bản build (cùng bẫy với token `app-*`).
  return (
    <div
      className={`fixed z-20 transition-[opacity,scale] duration-200 ease-out motion-reduce:transition-none ${
        visible ? "opacity-100 scale-100" : "opacity-0 scale-75 pointer-events-none"
      } ${className}`}
    >
      <IconButton
        hint="Lên đầu trang"
        hintAlign="end"
        tabIndex={visible ? 0 : -1}
        aria-hidden={!visible}
        onClick={scrollToTop}
        className="w-11 h-11 rounded-full bg-white border border-gray-200 shadow-md text-gray-600 hover:text-[#0056b3] hover:border-[#0056b3]/50 active:scale-95 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#0056b3]/40"
      >
        <ArrowUp size={20} />
      </IconButton>
    </div>
  );
}
