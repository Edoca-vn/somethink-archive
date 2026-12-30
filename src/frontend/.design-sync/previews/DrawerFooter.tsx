// DrawerFooter only makes sense composed inside the full Drawer stack - this
// renders the same full composition as DrawerHeader.tsx (the only render
// that's true anyway). defaultOpen forces the drawer open (uncontrolled, on
// the vaul Drawer.Root) so the portal content is visible in a static
// screenshot.
import {
  Drawer,
  DrawerTrigger,
  DrawerContent,
  DrawerHeader,
  DrawerTitle,
  DrawerDescription,
  DrawerFooter,
  DrawerClose,
  Button,
  Label,
  Checkbox,
} from 'somethink-ui';

export function Default() {
  return (
    <Drawer defaultOpen>
      <DrawerTrigger asChild>
        <Button variant="outline">Bộ lọc</Button>
      </DrawerTrigger>
      <DrawerContent>
        <DrawerHeader>
          <DrawerTitle>Lọc tài liệu</DrawerTitle>
          <DrawerDescription>
            Chọn môn học và loại tài liệu bạn muốn xem.
          </DrawerDescription>
        </DrawerHeader>
        <div
          style={{
            padding: '0 16px',
            display: 'flex',
            flexDirection: 'column',
            gap: 12,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Checkbox id="drawer-footer-filter-de-thi" defaultChecked />
            <Label htmlFor="drawer-footer-filter-de-thi">Đề thi</Label>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Checkbox id="drawer-footer-filter-slide" />
            <Label htmlFor="drawer-footer-filter-slide">Slide bài giảng</Label>
          </div>
        </div>
        <DrawerFooter>
          <Button>Áp dụng</Button>
          <DrawerClose asChild>
            <Button variant="outline">Hủy</Button>
          </DrawerClose>
        </DrawerFooter>
      </DrawerContent>
    </Drawer>
  );
}
