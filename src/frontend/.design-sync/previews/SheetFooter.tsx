// SheetFooter only makes sense composed inside the full Sheet stack - this
// renders the same full composition as SheetHeader.tsx (the only render
// that's true anyway). Sheet is built on the same Radix Dialog primitive as
// Dialog.tsx, so `defaultOpen` forces it open (uncontrolled) the same way,
// making the portal content visible in a static screenshot.
import {
  Sheet,
  SheetTrigger,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
  SheetFooter,
  SheetClose,
  Button,
  Label,
  Checkbox,
} from 'somethink-ui';

export function Default() {
  return (
    <Sheet defaultOpen>
      <SheetTrigger asChild>
        <Button variant="outline">Bộ lọc</Button>
      </SheetTrigger>
      <SheetContent>
        <SheetHeader>
          <SheetTitle>Lọc tài liệu</SheetTitle>
          <SheetDescription>
            Chọn môn học và loại tài liệu bạn muốn xem.
          </SheetDescription>
        </SheetHeader>
        <div
          style={{
            padding: '0 16px',
            display: 'flex',
            flexDirection: 'column',
            gap: 12,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Checkbox id="sheet-footer-filter-de-thi" defaultChecked />
            <Label htmlFor="sheet-footer-filter-de-thi">Đề thi</Label>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Checkbox id="sheet-footer-filter-slide" />
            <Label htmlFor="sheet-footer-filter-slide">Slide bài giảng</Label>
          </div>
        </div>
        <SheetFooter>
          <Button>Áp dụng</Button>
          <SheetClose asChild>
            <Button variant="outline">Hủy</Button>
          </SheetClose>
        </SheetFooter>
      </SheetContent>
    </Sheet>
  );
}
