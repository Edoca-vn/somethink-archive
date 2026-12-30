// SelectTrigger only makes sense composed inside its Select parent - this
// composes the full Select tree with a controlled `open` prop so both the
// trigger and the popover it opens are visible in a static screenshot (the
// only render that's true anyway).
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
    <Select open onOpenChange={() => {}} defaultValue="giai-tich-1">
      <SelectTrigger style={{ width: 260 }}>
        <SelectValue placeholder="Chọn môn học" />
      </SelectTrigger>
      <SelectContent>
        <SelectGroup>
          <SelectLabel>Khoa học tự nhiên</SelectLabel>
          <SelectItem value="giai-tich-1">Giải tích 1</SelectItem>
          <SelectItem value="dai-so-tuyen-tinh">Đại số tuyến tính</SelectItem>
          <SelectItem value="vat-ly-dai-cuong">Vật lý đại cương</SelectItem>
          <SelectItem value="hoa-hoc-dai-cuong">Hóa học đại cương</SelectItem>
        </SelectGroup>
        <SelectSeparator />
        <SelectGroup>
          <SelectLabel>Khoa học máy tính</SelectLabel>
          <SelectItem value="lap-trinh-huong-doi-tuong">
            Lập trình hướng đối tượng
          </SelectItem>
          <SelectItem value="cau-truc-du-lieu">
            Cấu trúc dữ liệu và giải thuật
          </SelectItem>
          <SelectItem value="co-so-du-lieu">Cơ sở dữ liệu</SelectItem>
        </SelectGroup>
      </SelectContent>
    </Select>
  );
}

export function SmallSize() {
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
        </SelectGroup>
      </SelectContent>
    </Select>
  );
}
