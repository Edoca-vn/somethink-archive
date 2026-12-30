import { Input } from 'somethink-ui';

export function Placeholder() {
  return (
    <Input
      placeholder="Nhập tên tài liệu..."
      style={{ width: 280 }}
    />
  );
}

export function WithValue() {
  return (
    <Input
      defaultValue="Đề thi Giải tích 1 - Cuối kỳ"
      style={{ width: 280 }}
    />
  );
}

export function Disabled() {
  return (
    <Input
      defaultValue="Không thể chỉnh sửa"
      disabled
      style={{ width: 280 }}
    />
  );
}

export function Invalid() {
  return (
    <Input
      defaultValue="ten-file-khong-hop-le!!"
      aria-invalid="true"
      style={{ width: 280 }}
    />
  );
}
