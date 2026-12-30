import {
  Dialog,
  DialogTrigger,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
  DialogClose,
  Button,
} from 'somethink-ui';

// defaultOpen forces the dialog open (uncontrolled) so the portal content is
// visible in a static screenshot - Radix Dialog otherwise only opens on
// trigger interaction, which a capture can't perform.
export function Default() {
  return (
    <Dialog defaultOpen>
      <DialogTrigger asChild>
        <Button variant="outline">Xóa tài liệu</Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Xóa tài liệu này?</DialogTitle>
          <DialogDescription>
            Đề thi "Giải tích 1 - Cuối kỳ 2025" sẽ bị xóa vĩnh viễn và không
            thể khôi phục.
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <DialogClose asChild>
            <Button variant="outline">Hủy</Button>
          </DialogClose>
          <Button variant="destructive">Xóa</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
