import type { ButtonHTMLAttributes, ReactNode } from "react";

// Nút chỉ có icon (chốt 13/09/2026): việc phụ như bỏ nháp hay xem/ẩn thư không cần chữ — chú thích hiện
// khi rê chuột, kiểu tooltip xám đậm của Gmail. Chú thích dựng bằng CSS (group-hover) nên không cần portal
// hay provider; `aria-label` mang cùng câu cho trình đọc màn hình và máy cảm ứng (không có hover).
//
// 🚨 theme.css đặt sẵn `button { font-size: var(--text-base) }` ở lớp base, nên chú thích TỰ đặt cỡ chữ:
// nó nằm trong <button>, không thừa hưởng cỡ chữ của đoạn văn quanh nút.
const HINT_SIDE = {
  top: "bottom-full mb-1.5",
  bottom: "top-full mt-1.5",
} as const;

const HINT_ALIGN = {
  center: "left-1/2 -translate-x-1/2",
  // Nút sát mép trái/phải khung: neo mép chú thích vào cùng mép của nút để chữ không tràn khỏi màn hình.
  start: "left-0",
  end: "right-0",
} as const;

export function IconButton({
  hint, hintSide = "top", hintAlign = "center", className = "", children, ...rest
}: Omit<ButtonHTMLAttributes<HTMLButtonElement>, "children" | "type"> & {
  hint: string;
  hintSide?: keyof typeof HINT_SIDE;
  hintAlign?: keyof typeof HINT_ALIGN;
  children: ReactNode;
}) {
  // Nhóm có tên (`group/icon`): thẻ cha nào đó mang `group` cũng không làm chú thích bật theo.
  return (
    <button
      type="button"
      aria-label={hint}
      className={`group/icon relative inline-flex flex-none items-center justify-center transition-colors ${className}`}
      {...rest}
    >
      {children}
      <span
        aria-hidden
        className={`pointer-events-none absolute z-10 ${HINT_SIDE[hintSide]} ${HINT_ALIGN[hintAlign]} whitespace-nowrap rounded bg-gray-700 px-2 py-1 text-[11px] font-normal leading-none text-white opacity-0 transition-opacity group-hover/icon:opacity-100 group-hover/icon:delay-200 group-focus-visible/icon:opacity-100`}
      >
        {hint}
      </span>
    </button>
  );
}
