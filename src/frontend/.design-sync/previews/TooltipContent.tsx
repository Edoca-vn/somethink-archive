// TooltipContent only makes sense composed inside the full Tooltip stack -
// this renders the same forced-open composition as Tooltip.tsx (the only
// render that's true anyway). defaultOpen is set because Radix Tooltip only
// shows content on hover/focus by default, which a static screenshot can't
// capture otherwise.
//
// Note: the trigger is a plain <button>, not somethink-ui's <Button>, because
// Button isn't React.forwardRef-wrapped - under React 18, a `ref` passed to a
// non-forwardRef function component (via TooltipTrigger asChild -> Radix
// Slot) never reaches the DOM node, so the tooltip's floating-ui anchor has
// nothing to measure and the bubble never gets positioned/visible. A native
// <button> always accepts a ref, so it works as the asChild target.
import {
  Tooltip,
  TooltipTrigger,
  TooltipContent,
  TooltipProvider,
} from 'somethink-ui';
import { Download } from 'lucide-react';

export function Default() {
  return (
    <TooltipProvider>
      <div style={{ padding: 56, display: 'flex', justifyContent: 'center' }}>
        <Tooltip defaultOpen>
          <TooltipTrigger asChild>
            <button
              type="button"
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                justifyContent: 'center',
                height: 36,
                width: 36,
                borderRadius: 6,
                border: '1px solid var(--border)',
                background: 'var(--background)',
                color: 'var(--foreground)',
                cursor: 'pointer',
              }}
            >
              <Download size={16} />
            </button>
          </TooltipTrigger>
          <TooltipContent>Tải xuống đề thi (PDF)</TooltipContent>
        </Tooltip>
      </div>
    </TooltipProvider>
  );
}
