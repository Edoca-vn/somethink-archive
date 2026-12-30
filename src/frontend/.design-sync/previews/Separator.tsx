import { Separator } from 'somethink-ui';

export function Horizontal() {
  return (
    <div style={{ width: 320 }}>
      <div style={{ fontSize: 14, fontWeight: 500 }}>Đề thi cuối kỳ Giải tích 1</div>
      <Separator style={{ margin: '12px 0' }} />
      <div style={{ fontSize: 12, color: 'var(--muted-foreground)' }}>
        Đăng bởi Nguyễn Văn A, 12/08/2026
      </div>
    </div>
  );
}

export function Vertical() {
  return (
    <div style={{ display: 'flex', alignItems: 'center', height: 40, gap: 12 }}>
      <span style={{ fontSize: 14 }}>Trang chủ</span>
      <Separator orientation="vertical" />
      <span style={{ fontSize: 14 }}>Tài liệu</span>
      <Separator orientation="vertical" />
      <span style={{ fontSize: 14 }}>Hồ sơ</span>
    </div>
  );
}
