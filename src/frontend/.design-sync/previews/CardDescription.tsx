// CardDescription only makes sense composed inside its parent Card - this
// renders the same full composition as Card.tsx (the only render that's true anyway).
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardAction,
  CardContent,
  CardFooter,
  Button,
  Badge,
} from 'somethink-ui';

export function Default() {
  return (
    <Card style={{ width: 360 }}>
      <CardHeader>
        <CardTitle>Đề thi Giải tích 1</CardTitle>
        <CardDescription>Học kỳ 1, năm học 2025-2026</CardDescription>
        <CardAction>
          <Badge variant="secondary">Mới</Badge>
        </CardAction>
      </CardHeader>
      <CardContent>
        <p style={{ fontSize: 14, color: 'var(--muted-foreground)' }}>
          Đề thi cuối kỳ kèm đáp án chi tiết, đóng góp bởi sinh viên khoa Toán -
          Tin.
        </p>
      </CardContent>
      <CardFooter style={{ gap: 8 }}>
        <Button size="sm">Xem chi tiết</Button>
        <Button size="sm" variant="outline">
          Tải xuống
        </Button>
      </CardFooter>
    </Card>
  );
}
