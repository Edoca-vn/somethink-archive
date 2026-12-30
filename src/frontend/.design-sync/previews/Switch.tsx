import { Switch, Label } from 'somethink-ui';

export function States() {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <Switch id="s1" />
        <Label htmlFor="s1">Bật thông báo email</Label>
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <Switch id="s2" defaultChecked />
        <Label htmlFor="s2">Cho phép tải tài liệu công khai</Label>
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <Switch id="s3" disabled />
        <Label htmlFor="s3">Chế độ riêng tư (vô hiệu hoá)</Label>
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <Switch id="s4" defaultChecked disabled />
        <Label htmlFor="s4">Đồng bộ tự động (đã bật - vô hiệu hoá)</Label>
      </div>
    </div>
  );
}
