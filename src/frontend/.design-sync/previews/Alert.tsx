import { Alert, AlertTitle, AlertDescription } from 'somethink-ui';
import { CheckCircle2, OctagonAlert } from 'lucide-react';

export function Default() {
  return (
    <Alert style={{ width: 380 }}>
      <CheckCircle2 />
      <AlertTitle>Đã lưu bản nháp</AlertTitle>
      <AlertDescription>
        Tài liệu "Đề thi Giải tích 1 - Cuối kỳ" đã được lưu tự động lúc 14:32.
      </AlertDescription>
    </Alert>
  );
}

export function Destructive() {
  return (
    <Alert variant="destructive" style={{ width: 380 }}>
      <OctagonAlert />
      <AlertTitle>Không thể tải lên</AlertTitle>
      <AlertDescription>
        Tệp vượt quá dung lượng cho phép (tối đa 20MB). Vui lòng nén hoặc chia
        nhỏ tệp trước khi thử lại.
      </AlertDescription>
    </Alert>
  );
}
