// InputOTPSeparator only makes sense composed inside the full InputOTP
// stack - a 6-digit verification code split 3+3. `value`+`onChange` (like
// the controlled pattern used for Select) pre-fills all 6 slots so the
// digits are visibly rendered instead of empty boxes.
import { InputOTP, InputOTPGroup, InputOTPSlot, InputOTPSeparator } from 'somethink-ui';

export function Default() {
  return (
    <InputOTP maxLength={6} value="482910" onChange={() => {}}>
      <InputOTPGroup>
        <InputOTPSlot index={0} />
        <InputOTPSlot index={1} />
        <InputOTPSlot index={2} />
      </InputOTPGroup>
      <InputOTPSeparator />
      <InputOTPGroup>
        <InputOTPSlot index={3} />
        <InputOTPSlot index={4} />
        <InputOTPSlot index={5} />
      </InputOTPGroup>
    </InputOTP>
  );
}
