import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectSeparator,
  SelectTrigger,
  SelectValue,
} from 'somethink-ui';

export function Default() {
  return (
    <Select>
      <SelectTrigger style={{ width: 260 }}>
        <SelectValue placeholder="Chọn môn học" />
      </SelectTrigger>
      <SelectContent>
        <SelectGroup>
          <SelectLabel>Khoa học tự nhiên</SelectLabel>
          <SelectItem value="giai-tich-1">Giải tích 1</SelectItem>
          <SelectItem value="vat-ly-dai-cuong">Vật lý đại cương</SelectItem>
          <SelectItem value="hoa-hoc-dai-cuong">Hóa học đại cương</SelectItem>
        </SelectGroup>
      </SelectContent>
    </Select>
  );
}

export function WithSelectedValue() {
  return (
    <Select defaultValue="giai-tich-1">
      <SelectTrigger style={{ width: 260 }}>
        <SelectValue placeholder="Chọn môn học" />
      </SelectTrigger>
      <SelectContent>
        <SelectGroup>
          <SelectLabel>Khoa học tự nhiên</SelectLabel>
          <SelectItem value="giai-tich-1">Giải tích 1</SelectItem>
          <SelectItem value="vat-ly-dai-cuong">Vật lý đại cương</SelectItem>
          <SelectItem value="hoa-hoc-dai-cuong">Hóa học đại cương</SelectItem>
        </SelectGroup>
      </SelectContent>
    </Select>
  );
}

export function Disabled() {
  return (
    <Select disabled defaultValue="giai-tich-1">
      <SelectTrigger style={{ width: 260 }}>
        <SelectValue placeholder="Chọn môn học" />
      </SelectTrigger>
      <SelectContent>
        <SelectGroup>
          <SelectLabel>Khoa học tự nhiên</SelectLabel>
          <SelectItem value="giai-tich-1">Giải tích 1</SelectItem>
          <SelectItem value="vat-ly-dai-cuong">Vật lý đại cương</SelectItem>
        </SelectGroup>
      </SelectContent>
    </Select>
  );
}

export function SmallTrigger() {
  return (
    <Select defaultValue="hk1">
      <SelectTrigger size="sm" style={{ width: 220 }}>
        <SelectValue placeholder="Chọn học kỳ" />
      </SelectTrigger>
      <SelectContent>
        <SelectGroup>
          <SelectLabel>Năm học 2025-2026</SelectLabel>
          <SelectItem value="hk1">Học kỳ 1</SelectItem>
          <SelectItem value="hk2">Học kỳ 2</SelectItem>
          <SelectSeparator />
          <SelectItem value="hk-he">Học kỳ hè</SelectItem>
        </SelectGroup>
      </SelectContent>
    </Select>
  );
}
