// AvatarFallback only makes sense composed inside its parent Avatar - this
// renders the same full composition as Avatar.tsx (the only render that's
// true anyway).
import { Avatar, AvatarImage, AvatarFallback } from 'somethink-ui';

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
    </div>
  );
}
