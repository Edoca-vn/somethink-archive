// SelectScrollUpButton only renders inside an open Select popover, and only
// once the item list has scrolled down from the top - this composes the
// full Select tree with a controlled `open` prop and a long item list
// (defaulted to the LAST item, so the viewport starts scrolled to the
// bottom) so the up-scroll affordance is actually visible in a static
// screenshot (the only render that's true anyway).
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
    <Select open onOpenChange={() => {}} defaultValue="phap-luat-dai-cuong">
      <SelectTrigger style={{ width: 260 }}>
        <SelectValue placeholder="Chọn môn học" />
      </SelectTrigger>
      <SelectContent>
        <SelectGroup>
          <SelectLabel>Khoa học tự nhiên</SelectLabel>
          <SelectItem value="giai-tich-1">Giải tích 1</SelectItem>
          <SelectItem value="giai-tich-2">Giải tích 2</SelectItem>
          <SelectItem value="dai-so-tuyen-tinh">Đại số tuyến tính</SelectItem>
          <SelectItem value="vat-ly-dai-cuong-1">Vật lý đại cương 1</SelectItem>
          <SelectItem value="vat-ly-dai-cuong-2">Vật lý đại cương 2</SelectItem>
          <SelectItem value="hoa-hoc-dai-cuong">Hóa học đại cương</SelectItem>
          <SelectItem value="xac-suat-thong-ke">Xác suất thống kê</SelectItem>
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
          <SelectItem value="mang-may-tinh">Mạng máy tính</SelectItem>
          <SelectItem value="he-dieu-hanh">Hệ điều hành</SelectItem>
          <SelectItem value="tri-tue-nhan-tao">Trí tuệ nhân tạo</SelectItem>
        </SelectGroup>
        <SelectSeparator />
        <SelectGroup>
          <SelectLabel>Khoa học xã hội</SelectLabel>
          <SelectItem value="triet-hoc-mac-lenin">
            Triết học Mác - Lênin
          </SelectItem>
          <SelectItem value="kinh-te-chinh-tri">
            Kinh tế chính trị Mác - Lênin
          </SelectItem>
          <SelectItem value="tu-tuong-ho-chi-minh">
            Tư tưởng Hồ Chí Minh
          </SelectItem>
          <SelectItem value="phap-luat-dai-cuong">
            Pháp luật đại cương
          </SelectItem>
        </SelectGroup>
      </SelectContent>
    </Select>
  );
}
