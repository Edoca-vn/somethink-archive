import { Textarea } from 'somethink-ui';

export function Placeholder() {
  return (
    <Textarea
      placeholder="Ghi chú thêm về tài liệu (tuỳ chọn)..."
      style={{ width: 320 }}
    />
  );
}

export function WithValue() {
  return (
    <Textarea
      defaultValue={
        'Đề thi có 5 câu tự luận, thời gian làm bài 90 phút.\nKèm đáp án chi tiết và biểu điểm.'
      }
      style={{ width: 320 }}
    />
  );
}

export function Disabled() {
  return (
    <Textarea
      defaultValue="Nội dung đã khoá, không thể chỉnh sửa."
      disabled
      style={{ width: 320 }}
    />
  );
}
