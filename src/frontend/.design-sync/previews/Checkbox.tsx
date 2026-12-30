import { Checkbox, Label } from 'somethink-ui';

export function States() {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <Checkbox id="c1" />
        <Label htmlFor="c1">Chưa chọn</Label>
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <Checkbox id="c2" defaultChecked />
        <Label htmlFor="c2">Đã chọn</Label>
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <Checkbox id="c3" disabled />
        <Label htmlFor="c3">Vô hiệu hoá</Label>
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <Checkbox id="c4" defaultChecked disabled />
        <Label htmlFor="c4">Đã chọn - vô hiệu hoá</Label>
      </div>
    </div>
  );
}
