import { RadioGroup, RadioGroupItem, Label } from 'somethink-ui';

export function Default() {
  return (
    <RadioGroup defaultValue="university" style={{ width: 280 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <RadioGroupItem value="university" id="edu-university" />
        <Label htmlFor="edu-university">Đại học</Label>
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <RadioGroupItem value="college" id="edu-college" />
        <Label htmlFor="edu-college">Cao đẳng</Label>
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <RadioGroupItem value="highschool" id="edu-highschool" />
        <Label htmlFor="edu-highschool">Trung học phổ thông</Label>
      </div>
    </RadioGroup>
  );
}
