import { Label, Input } from 'somethink-ui';

export function WithInput() {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6, width: 280 }}>
      <Label htmlFor="doc-title">Tên tài liệu</Label>
      <Input id="doc-title" placeholder="Nhập tên tài liệu..." />
    </div>
  );
}

export function RequiredField() {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6, width: 280 }}>
      <Label htmlFor="doc-note">Ghi chú</Label>
      <Input id="doc-note" defaultValue="Đề thi kèm đáp án chi tiết" />
    </div>
  );
}
