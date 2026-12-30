// Progress is standalone - 3 exports at different values so the fill level
// is visibly different, in a realistic document-upload-status context.
import { Progress } from 'somethink-ui';

export function Uploading() {
  return (
    <div style={{ width: 280, display: 'flex', flexDirection: 'column', gap: 6 }}>
      <span style={{ fontSize: 13, color: 'var(--muted-foreground)' }}>
        Đang tải lên "Đề thi Giải tích 1.pdf"... 25%
      </span>
      <Progress value={25} />
    </div>
  );
}

export function Processing() {
  return (
    <div style={{ width: 280, display: 'flex', flexDirection: 'column', gap: 6 }}>
      <span style={{ fontSize: 13, color: 'var(--muted-foreground)' }}>
        Đang xử lý OCR tài liệu... 60%
      </span>
      <Progress value={60} />
    </div>
  );
}

export function Complete() {
  return (
    <div style={{ width: 280, display: 'flex', flexDirection: 'column', gap: 6 }}>
      <span style={{ fontSize: 13, color: 'var(--muted-foreground)' }}>
        Tải lên hoàn tất
      </span>
      <Progress value={100} />
    </div>
  );
}
