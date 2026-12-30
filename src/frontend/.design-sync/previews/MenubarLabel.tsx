// MenubarLabel only makes sense composed inside an open MenubarContent -
// Radix Menubar's open state for a given MenubarMenu is `rootValue ===
// menuValue` (the same controlled pattern as Tabs), so `defaultValue` on
// the Menubar root matching `value` on one MenubarMenu renders that menu's
// content open without needing a click, in a static screenshot.
import {
  Menubar,
  MenubarMenu,
  MenubarTrigger,
  MenubarContent,
  MenubarLabel,
  MenubarItem,
  MenubarSeparator,
} from 'somethink-ui';

export function Default() {
  return (
    <Menubar defaultValue="quan-ly">
      <MenubarMenu value="quan-ly">
        <MenubarTrigger>Quản lý</MenubarTrigger>
        <MenubarContent>
          <MenubarLabel>Tài liệu</MenubarLabel>
          <MenubarItem>Duyệt bài đóng góp mới</MenubarItem>
          <MenubarItem>Gắn nhãn môn học</MenubarItem>
          <MenubarSeparator />
          <MenubarLabel>Người dùng</MenubarLabel>
          <MenubarItem>Danh sách sinh viên</MenubarItem>
          <MenubarItem variant="destructive">Khóa tài khoản vi phạm</MenubarItem>
        </MenubarContent>
      </MenubarMenu>
      <MenubarMenu value="thong-ke">
        <MenubarTrigger>Thống kê</MenubarTrigger>
        <MenubarContent>
          <MenubarItem>Lượt tải trong tuần</MenubarItem>
          <MenubarItem>Kho điểm thưởng</MenubarItem>
        </MenubarContent>
      </MenubarMenu>
    </Menubar>
  );
}
