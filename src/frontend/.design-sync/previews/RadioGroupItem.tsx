// RadioGroupItem only makes sense composed inside its parent RadioGroup - this
// renders the same full composition as RadioGroup.tsx (the only render that's
// true anyway).
import { RadioGroup, RadioGroupItem, Label } from 'somethink-ui';

export function Default() {
  return (
    <RadioGroup defaultValue="university" style={{ width: 280 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <RadioGroupItem value="university" id="item-edu-university" />
        <Label htmlFor="item-edu-university">Đại học</Label>
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <RadioGroupItem value="college" id="item-edu-college" />
        <Label htmlFor="item-edu-college">Cao đẳng</Label>
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <RadioGroupItem value="highschool" id="item-edu-highschool" />
        <Label htmlFor="item-edu-highschool">Trung học phổ thông</Label>
      </div>
    </RadioGroup>
  );
}
