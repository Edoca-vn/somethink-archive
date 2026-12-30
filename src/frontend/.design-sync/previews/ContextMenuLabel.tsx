// ContextMenuLabel only makes sense composed inside the full ContextMenu
// stack, and only while open. Radix ContextMenu's Root has no `open`/
// `defaultOpen` prop (only ContextMenuSub does) - it only opens from a real
// contextmenu/long-press DOM event dispatched at the trigger. To render it
// open in a static capture, we tag the trigger with an id and dispatch a
// native `contextmenu` MouseEvent at it on mount - exactly what a real
// right-click fires, driving the same internal open state via the trigger's
// own onContextMenu handler (see @radix-ui/react-context-menu source).
import * as React from 'react';
import {
  ContextMenu,
  ContextMenuTrigger,
  ContextMenuContent,
  ContextMenuLabel,
  ContextMenuItem,
  ContextMenuSeparator,
} from 'somethink-ui';

export function Default() {
  React.useEffect(() => {
    const el = document.getElementById('context-menu-preview-trigger');
    if (!el) return;
    const rect = el.getBoundingClientRect();
    el.dispatchEvent(
      new MouseEvent('contextmenu', {
        bubbles: true,
        cancelable: true,
        clientX: rect.left + rect.width / 2,
        clientY: rect.top + rect.height / 2,
      }),
    );
  }, []);

  return (
    <ContextMenu>
      <ContextMenuTrigger
        id="context-menu-preview-trigger"
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          width: 260,
          height: 140,
          border: '1px dashed var(--border)',
          borderRadius: 8,
          fontSize: 13,
          color: 'var(--muted-foreground)',
        }}
      >
        Nhấp chuột phải vào đề thi
      </ContextMenuTrigger>
      <ContextMenuContent style={{ width: 200 }}>
        <ContextMenuLabel>Đề thi Giải tích 1</ContextMenuLabel>
        <ContextMenuSeparator />
        <ContextMenuItem>Tải xuống</ContextMenuItem>
        <ContextMenuItem>Chia sẻ liên kết</ContextMenuItem>
        <ContextMenuItem variant="destructive">Xóa khỏi thư viện</ContextMenuItem>
      </ContextMenuContent>
    </ContextMenu>
  );
}
