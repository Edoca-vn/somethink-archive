## Setup

No root provider is required — every component manages its own context internally. `Tooltip` wraps its own `TooltipProvider`; `Dialog`, `Sheet`, `Drawer`, `DropdownMenu`, `Select`, `Popover`, `AlertDialog`, `ContextMenu`, `Menubar` all manage their own Radix portal/root state. Just import and render — no app-level wrapper needed. The one exception is the `Sidebar*` family: `Sidebar`, `SidebarTrigger`, `SidebarRail`, `SidebarMenuButton` all read a `useSidebar()` context and will throw if not rendered inside `<SidebarProvider>`.

## Styling idiom: Tailwind v4 utility classes over CSS custom-property tokens

Style with Tailwind utility classes backed by this design system's real tokens (defined in `styles.css` via `@theme inline`, mapped from CSS custom properties) — never invent ad-hoc hex colors or arbitrary Tailwind color names (`bg-blue-500` etc.) for anything that should read as "on-brand".

| Token family | Utility examples |
|---|---|
| Surface | `bg-background`, `bg-card`, `bg-popover`, `text-foreground`, `text-card-foreground` |
| Brand / action | `bg-primary` + `text-primary-foreground`, `bg-secondary` + `text-secondary-foreground` |
| Muted / accent | `bg-muted` + `text-muted-foreground`, `bg-accent` + `text-accent-foreground` |
| Error / destructive | `bg-destructive`, `text-destructive-foreground` |
| Chrome | `border-border`, `bg-input` / `bg-input-background`, `ring-ring` |
| Sidebar (separate palette) | `bg-sidebar`, `text-sidebar-foreground`, `border-sidebar-border`, `ring-sidebar-ring` |

Radius/shape follows the shared `rounded-md`/`rounded-lg`/`rounded-xl` scale already used throughout `ui/` — don't hand-roll custom border-radius values. Font is Inter (loaded via a remote Google Fonts `@import`, already wired into `styles.css` — nothing to configure).

Compound components (Dialog, Select, Table, DropdownMenu, etc.) ship every sub-part as its own flat named export — `DialogContent`, `DialogHeader`, `DialogTitle`, `DialogFooter`, etc. — not as `Dialog.Content` static properties. Import each part by name and compose them the way `card.tsx`/`dialog.tsx` do (see the per-component `.prompt.md` for a real usage example — most were extracted from this repo's own component source and doc comments).

## Two known bugs in this library — design around them, don't reproduce them

1. **`Button` is not `React.forwardRef`-wrapped.** With this repo's pinned React 18, a `ref` passed to `Button` is silently dropped. This breaks any Radix `asChild` composition that needs to measure or anchor the child (`TooltipTrigger asChild`, `PopoverTrigger asChild`, `DropdownMenuTrigger asChild`, etc.) — the popper content will render detached or invisible. **When a trigger needs `asChild`, use a plain `<button>` styled with `Button`'s own classes instead of the `Button` component.** (Dialog/Sheet/Drawer triggers are unaffected — their content is CSS-centered, not anchor-measured.)
2. **`DropdownMenuRadioGroup` ignores `defaultValue`** (an upstream `@radix-ui/react-menu` bug) — no item will show pre-checked. Use a controlled `value` + `onValueChange` instead of `defaultValue` if a radio item must start checked.

## Where the truth lives

- `styles.css` (this bound copy) is the full token + utility-class source — read it before inventing a class name.
- Each component's `<Name>.prompt.md` is the composition reference for that specific part — it documents real props and, where authored, real usage.

## Example

```tsx
import { Card, CardHeader, CardTitle, CardDescription, CardAction, CardContent, CardFooter, Button, Badge } from 'somethink-ui';

<Card style={{ width: 360 }}>
  <CardHeader>
    <CardTitle>Đề thi Giải tích 1</CardTitle>
    <CardDescription>Học kỳ 1, năm học 2025-2026</CardDescription>
    <CardAction><Badge variant="secondary">Mới</Badge></CardAction>
  </CardHeader>
  <CardContent>
    <p className="text-muted-foreground text-sm">Đề thi cuối kỳ kèm đáp án chi tiết.</p>
  </CardContent>
  <CardFooter className="gap-2">
    <Button size="sm">Xem chi tiết</Button>
    <Button size="sm" variant="outline">Tải xuống</Button>
  </CardFooter>
</Card>
```
