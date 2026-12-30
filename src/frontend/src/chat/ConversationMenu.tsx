// Nút ⋯ trên mỗi dòng của thanh bên hội thoại: Ghim / Bỏ ghim, Đổi tên, Xoá (Đợt B, 02/10/2026).
//
// Radix chứ không tự viết: danh sách là vùng `overflow-y-auto`, một menu `absolute` đặt trong dòng sẽ bị
// cắt ở mấy dòng cuối. Portal của Radix đưa menu ra `body`, tự lật lên khi sát đáy, và có sẵn phím mũi
// tên, Esc, trả focus về nút ⋯.
//
// Dùng thẳng `@radix-ui/react-dropdown-menu`, KHÔNG qua `app/components/ui/dropdown-menu.tsx`: bản bọc đó
// tô bằng token (`bg-popover`, `bg-accent`…), mà token kiểu này đã từng không vào bản build thật (bẫy
// `app-*`). Ở đây là màu viết thẳng như phần còn lại của /chat.
import { useId, useRef } from "react";
import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { Ellipsis, Pencil, Pin, PinOff, Trash2 } from "lucide-react";
import { MAX_PINNED } from "../lib/api";

// Cỡ chữ đặt trên CHÍNH mục: theme.css gán sẵn cỡ chữ cho `button`/`input`, chữ ở thẻ cha không truyền
// xuống được những thẻ đó.
const ITEM =
  "flex items-center gap-2 px-2 py-1.5 rounded-[3px] text-[13px] leading-5 cursor-default select-none outline-none";

export function ConversationMenu({
  title,
  pinned,
  pinFull,
  open,
  onOpenChange,
  onTogglePin,
  onRename,
  onDelete,
}: {
  title: string;
  pinned: boolean;
  // Đã ghim đủ MAX_PINNED cuộc. Chỉ chặn GHIM THÊM; cuộc đang ghim vẫn bỏ ghim được.
  pinFull: boolean;
  // Điều khiển từ ngoài để dòng chứa nút giữ hộp nút và nền xám trong lúc menu mở (menu nằm ở `body`,
  // nên `group-hover`/`group-focus-within` của dòng không còn bắt được).
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onTogglePin: () => void;
  onRename: () => void;
  onDelete: () => void;
}) {
  // Chọn "Đổi tên" thì ô nhập phải giữ focus: chặn Radix trả focus về nút ⋯ lúc menu đóng.
  const renaming = useRef(false);
  const pinBlocked = !pinned && pinFull;
  const pinHintId = useId();

  return (
    <DropdownMenu.Root modal={false} open={open} onOpenChange={onOpenChange}>
      <DropdownMenu.Trigger asChild>
        <button
          type="button"
          title="Tuỳ chọn"
          aria-label={`Tuỳ chọn cho hội thoại: ${title}`}
          className="w-[22px] h-[22px] flex items-center justify-center rounded-[3px] text-gray-400 hover:bg-gray-100 hover:text-gray-700 data-[state=open]:bg-gray-100 data-[state=open]:text-gray-700 transition-colors"
        >
          <Ellipsis size={14} />
        </button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content
          align="end"
          sideOffset={4}
          collisionPadding={8}
          hideWhenDetached
          onCloseAutoFocus={(e) => {
            if (renaming.current) {
              e.preventDefault();
              renaming.current = false;
            }
          }}
          // z-30 = --z-dropdown (DESIGN.md). Menu nằm ở `body`, ngoài khối `isolate` của ChatPage, nên
          // nó nổi trên cả ngăn kéo mobile (z-30 bên trong khối đó).
          // Rộng CỐ ĐỊNH chứ không `min-w`: dòng "Đã ghim đủ…" không có chỗ ngắt sẽ kéo menu ra 269px,
          // rộng hơn cả thanh bên 256px, và menu trượt khỏi mép phải nút ⋯ (đo 02/10/2026).
          className="z-30 w-44 p-1 rounded-md bg-white border border-gray-200 shadow-lg"
        >
          <DropdownMenu.Item
            disabled={pinBlocked}
            onSelect={onTogglePin}
            aria-describedby={pinBlocked ? pinHintId : undefined}
            className={`${ITEM} text-gray-700 data-[highlighted]:bg-gray-100 data-[disabled]:text-gray-300`}
          >
            {pinned ? <PinOff size={14} /> : <Pin size={14} />}
            {pinned ? "Bỏ ghim" : "Ghim"}
          </DropdownMenu.Item>
          {/* Viết thành chữ chứ không để tooltip: màn cảm ứng không có tooltip. */}
          {pinBlocked && (
            <p id={pinHintId} className="px-2 pb-1.5 text-[11px] leading-snug text-gray-400">
              Đã ghim đủ {MAX_PINNED} — bỏ ghim một cuộc khác trước
            </p>
          )}
          <DropdownMenu.Item
            onSelect={() => {
              renaming.current = true;
              onRename();
            }}
            className={`${ITEM} text-gray-700 data-[highlighted]:bg-gray-100`}
          >
            <Pencil size={14} />
            Đổi tên
          </DropdownMenu.Item>
          <DropdownMenu.Separator className="my-1 h-px bg-gray-100" />
          <DropdownMenu.Item
            // Đợi menu đóng hẳn rồi mới gọi: xoá hỏi lại bằng `window.confirm`, hộp đó chặn luồng vẽ,
            // gọi ngay thì nó hiện đè lên một menu vẫn còn mở.
            onSelect={() => setTimeout(onDelete, 0)}
            className={`${ITEM} text-red-600 data-[highlighted]:bg-red-50`}
          >
            <Trash2 size={14} />
            Xoá
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
