// AspectRatio is a layout-only wrapper with no visual output of its own - it
// only becomes visible when it constrains a real child. A colored gradient
// placeholder stands in for a document thumbnail image (a real remote image
// URL may not load in the headless render check).
import { AspectRatio } from 'somethink-ui';

export function Default() {
  return (
    <div style={{ width: 320 }}>
      <AspectRatio ratio={16 / 9}>
        <div
          style={{
            width: '100%',
            height: '100%',
            borderRadius: 8,
            background: 'linear-gradient(135deg, var(--primary), var(--accent))',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            color: 'var(--primary-foreground)',
            fontSize: 14,
            fontWeight: 600,
          }}
        >
          Xem trước đề thi Giải tích 1
        </div>
      </AspectRatio>
    </div>
  );
}
