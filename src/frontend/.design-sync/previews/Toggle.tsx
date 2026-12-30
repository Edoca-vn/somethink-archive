import { Toggle } from 'somethink-ui';
import { Bold } from 'lucide-react';

export function Default() {
  return (
    <Toggle aria-label="In đậm">
      <Bold />
    </Toggle>
  );
}

export function Pressed() {
  return (
    <Toggle aria-label="In đậm" defaultPressed>
      <Bold />
    </Toggle>
  );
}

export function Disabled() {
  return (
    <Toggle aria-label="In đậm" disabled>
      <Bold />
    </Toggle>
  );
}
