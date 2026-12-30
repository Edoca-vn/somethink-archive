// AlertDescription only makes sense composed inside its parent Alert - this
// renders the same full composition as Alert.tsx (the only render that's
// true anyway).
import { Alert, AlertTitle, AlertDescription } from 'somethink-ui';
import { CheckCircle2 } from 'lucide-react';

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
