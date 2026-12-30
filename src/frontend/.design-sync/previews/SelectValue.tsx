// SelectValue only makes sense composed inside its Select parent - this
// composes the full Select tree with a controlled `open` prop so the
// current-value display and the popover it belongs to are visible in a
// static screenshot (the only render that's true anyway).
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

export function Placeholder() {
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
        </SelectGroup>
      </SelectContent>
    </Select>
  );
}
