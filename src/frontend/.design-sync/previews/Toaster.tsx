// KNOWN LIMITATION (documented in .design-sync/learnings/batch-table-avatar-badge.md):
// Toaster only paints its `[data-sonner-toaster]` list once sonner's
// internal toast store is non-empty, and that store is populated by calling
// the imperative toast() function from the 'sonner' package - a different
// module than the <Toaster/> component itself.
//
// Verified with a `useEffect(() => toast(...), [])` approach first, per the
// task brief. It compiled and ran with no console/page error, but the toast
// never appeared: this harness's preview bundler externalizes only
// react/react-dom (window.React/window.ReactDOM) - everything else,
// including 'sonner', is inlined fresh into EACH esbuild IIFE. `<Toaster/>`
// (pulled in via 'somethink-ui' -> window.SomethinkUI, i.e. the DS's own
// compiled bundle) and a direct `import { toast } from 'sonner'` in this
// preview file end up as two SEPARATE bundled copies of the sonner package,
// each with its own module-level ToastState singleton - the store this
// preview pushes to is never the one <Toaster/> subscribed to. Confirmed by
// instrumenting the captured page: `[data-sonner-toaster]` was entirely
// absent from the DOM after the toast() call settled, with zero page
// errors. There is no fix available from a preview file alone (the DS
// component barrel does not re-export `toast`, and the fix would be a
// build-level one - see the learnings file for the suggested config
// change). Falling back to an honest description card per the task brief.
import { Toaster } from 'somethink-ui';

export function Default() {
  return (
    <div
      style={{
        width: 420,
        border: '1px solid var(--border)',
        borderRadius: 10,
        padding: 20,
        display: 'flex',
        flexDirection: 'column',
        gap: 8,
        background: 'var(--card)',
      }}
    >
      <div style={{ fontSize: 14, fontWeight: 600 }}>Toaster (sonner)</div>
      <p style={{ margin: 0, fontSize: 13, color: 'var(--muted-foreground)', lineHeight: 1.5 }}>
        Toaster là vùng chứa thông báo dạng toast của ứng dụng - mount một lần
        ở gốc layout. Bản thân nó không hiển thị gì cho tới khi có lời gọi
        <code style={{ margin: '0 4px' }}>toast(...)</code>
        từ package sonner, ví dụ sau khi duyệt tài liệu thành công hoặc tải
        lên thất bại. Vì đây là hành động tức thời (imperative), ảnh chụp
        tĩnh không thể tái hiện một toast đang hiển thị.
      </p>
      <Toaster />
    </div>
  );
}
