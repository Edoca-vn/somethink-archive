import { Badge } from 'somethink-ui';

export function Variants() {
  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'center' }}>
      <Badge variant="default">Đã duyệt</Badge>
      <Badge variant="secondary">Chờ duyệt</Badge>
      <Badge variant="destructive">Từ chối</Badge>
      <Badge variant="outline">Nháp</Badge>
    </div>
  );
}

export function InContext() {
  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'center' }}>
      <Badge>Mới</Badge>
      <Badge variant="secondary">5 bình luận</Badge>
      <Badge variant="outline">Giải tích 1</Badge>
    </div>
  );
}
