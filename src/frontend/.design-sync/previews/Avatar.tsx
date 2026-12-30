import { Avatar, AvatarImage, AvatarFallback } from 'somethink-ui';

export function WithImage() {
  return (
    <div style={{ display: 'flex', gap: 12 }}>
      <Avatar>
        <AvatarImage
          src="https://i.pravatar.cc/80?img=12"
          alt="Nguyễn Văn A"
        />
        <AvatarFallback>NV</AvatarFallback>
      </Avatar>
      <Avatar>
        <AvatarImage
          src="https://i.pravatar.cc/80?img=47"
          alt="Trần Thị B"
        />
        <AvatarFallback>TB</AvatarFallback>
      </Avatar>
    </div>
  );
}

export function FallbackOnly() {
  return (
    <div style={{ display: 'flex', gap: 12 }}>
      <Avatar>
        <AvatarFallback>NV</AvatarFallback>
      </Avatar>
      <Avatar>
        <AvatarFallback>AB</AvatarFallback>
      </Avatar>
      <Avatar>
        <AvatarFallback>?</AvatarFallback>
      </Avatar>
    </div>
  );
}

export function InUserRow() {
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
      <Avatar>
        <AvatarFallback>NV</AvatarFallback>
      </Avatar>
      <div style={{ display: 'flex', flexDirection: 'column' }}>
        <span style={{ fontSize: 14, fontWeight: 500 }}>Nguyễn Văn A</span>
        <span style={{ fontSize: 12, color: 'var(--muted-foreground)' }}>
          Sinh viên Khoa Toán - Tin
        </span>
      </div>
    </div>
  );
}
