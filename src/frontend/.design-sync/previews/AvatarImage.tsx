// AvatarImage only makes sense composed inside its parent Avatar - this
// renders the same full composition as Avatar.tsx (the only render that's
// true anyway). An AvatarFallback sibling is always included since Radix
// only paints the image after it loads successfully, which is not
// guaranteed in an offline render check.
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
    </div>
  );
}
