// DropdownMenuCheckboxItem only makes sense composed inside an open DropdownMenu - Radix has no
// static-open state by default, so `defaultOpen` forces the whole menu tree
// visible for a screenshot (same trick as Tooltip.tsx's `defaultOpen`). This
// is the full realistic composition, duplicated inline across all 15
// dropdown-menu preview files - never a cross-file re-export (see
// CardHeader.tsx for why: a pure re-export silently produces zero cells).
//
// The trigger is a plain <button>, not somethink-ui's <Button>, because Button
// isn't React.forwardRef-wrapped - under React 18, a `ref` passed to a
// non-forwardRef function component (via DropdownMenuTrigger asChild -> Radix
// Slot) never reaches the DOM node, so the Popper anchor has nothing to
// measure and the menu content ends up invisible/mispositioned (same bug the
// Tooltip batch found and worked around - see Tooltip.tsx).
import {
  DropdownMenu,
  DropdownMenuPortal,
  DropdownMenuTrigger,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuLabel,
  DropdownMenuItem,
  DropdownMenuCheckboxItem,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuShortcut,
  DropdownMenuSub,
  DropdownMenuSubTrigger,
  DropdownMenuSubContent,
} from 'somethink-ui';
import {
  ChevronDown,
  Pencil,
  Download,
  Share2,
  Link2,
  Mail,
  Trash2,
} from 'lucide-react';

export function Default() {
  return (
    <div style={{ padding: 56, display: 'flex', justifyContent: 'center' }}>
      <DropdownMenu defaultOpen>
        <DropdownMenuTrigger asChild>
          <button
            type="button"
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 8,
              height: 36,
              padding: '0 16px',
              borderRadius: 6,
              border: '1px solid var(--border)',
              background: 'var(--background)',
              color: 'var(--foreground)',
              fontSize: 14,
              fontWeight: 500,
              cursor: 'pointer',
            }}
          >
            Tùy chọn đề thi
            <ChevronDown size={16} />
          </button>
        </DropdownMenuTrigger>
        <DropdownMenuContent style={{ width: 264 }}>
          <DropdownMenuLabel>Đề thi Giải tích 1</DropdownMenuLabel>
          <DropdownMenuSeparator />
          <DropdownMenuGroup>
            <DropdownMenuItem>
              <Pencil />
              Chỉnh sửa
              <DropdownMenuShortcut>Ctrl+E</DropdownMenuShortcut>
            </DropdownMenuItem>
            <DropdownMenuItem>
              <Download />
              Tải xuống
              <DropdownMenuShortcut>Ctrl+S</DropdownMenuShortcut>
            </DropdownMenuItem>
            <DropdownMenuSub open onOpenChange={() => {}}>
              <DropdownMenuSubTrigger>
                <Share2 />
                Chia sẻ
              </DropdownMenuSubTrigger>
              <DropdownMenuPortal>
                <DropdownMenuSubContent>
                  <DropdownMenuItem>
                    <Link2 />
                    Sao chép liên kết
                  </DropdownMenuItem>
                  <DropdownMenuItem>
                    <Mail />
                    Gửi qua email
                  </DropdownMenuItem>
                </DropdownMenuSubContent>
              </DropdownMenuPortal>
            </DropdownMenuSub>
          </DropdownMenuGroup>
          <DropdownMenuSeparator />
          <DropdownMenuCheckboxItem checked>
            Hiện đáp án chi tiết
          </DropdownMenuCheckboxItem>
          <DropdownMenuSeparator />
          <DropdownMenuLabel inset>Sắp xếp theo</DropdownMenuLabel>
          <DropdownMenuRadioGroup value="newest" onValueChange={() => {}}>
            <DropdownMenuRadioItem value="newest">Mới nhất</DropdownMenuRadioItem>
            <DropdownMenuRadioItem value="popular">Phổ biến nhất</DropdownMenuRadioItem>
            <DropdownMenuRadioItem value="rating">Điểm đánh giá cao</DropdownMenuRadioItem>
          </DropdownMenuRadioGroup>
          <DropdownMenuSeparator />
          <DropdownMenuItem variant="destructive">
            <Trash2 />
            Xóa đề thi
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
  );
}
