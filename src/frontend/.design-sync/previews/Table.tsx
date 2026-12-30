import {
  Table,
  TableHeader,
  TableBody,
  TableFooter,
  TableRow,
  TableHead,
  TableCell,
  TableCaption,
  Badge,
} from 'somethink-ui';

export function Default() {
  return (
    <Table style={{ width: 640 }}>
      <TableCaption>Danh sách tài liệu đã tải lên gần đây.</TableCaption>
      <TableHeader>
        <TableRow>
          <TableHead>Tên tài liệu</TableHead>
          <TableHead>Môn học</TableHead>
          <TableHead>Ngày đăng</TableHead>
          <TableHead>Trạng thái</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        <TableRow>
          <TableCell>Đề thi cuối kỳ Giải tích 1</TableCell>
          <TableCell>Giải tích 1</TableCell>
          <TableCell>12/08/2026</TableCell>
          <TableCell>
            <Badge>Đã duyệt</Badge>
          </TableCell>
        </TableRow>
        <TableRow>
          <TableCell>Slide bài giảng Vật lý đại cương</TableCell>
          <TableCell>Vật lý đại cương</TableCell>
          <TableCell>15/08/2026</TableCell>
          <TableCell>
            <Badge variant="secondary">Chờ duyệt</Badge>
          </TableCell>
        </TableRow>
        <TableRow>
          <TableCell>Đề cương ôn tập Hóa đại cương</TableCell>
          <TableCell>Hóa học đại cương</TableCell>
          <TableCell>20/08/2026</TableCell>
          <TableCell>
            <Badge variant="destructive">Từ chối</Badge>
          </TableCell>
        </TableRow>
      </TableBody>
      <TableFooter>
        <TableRow>
          <TableCell colSpan={3}>Tổng số tài liệu</TableCell>
          <TableCell>3</TableCell>
        </TableRow>
      </TableFooter>
    </Table>
  );
}

export function Compact() {
  return (
    <Table style={{ width: 420 }}>
      <TableHeader>
        <TableRow>
          <TableHead>Sinh viên</TableHead>
          <TableHead>Điểm đóng góp</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        <TableRow>
          <TableCell>Nguyễn Văn A</TableCell>
          <TableCell>120</TableCell>
        </TableRow>
        <TableRow>
          <TableCell>Trần Thị B</TableCell>
          <TableCell>95</TableCell>
        </TableRow>
      </TableBody>
    </Table>
  );
}
