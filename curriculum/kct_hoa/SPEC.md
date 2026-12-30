# Quy cách chép bảng khung chương trình đào tạo (Khoa Hóa học)

Nguồn: `curriculum/kct_hoa/Khung CTĐT Khoa Hóa.pdf`, bản scan, không có lớp chữ. Ta chép **bằng mắt** từ ảnh PNG đã render ở `curriculum/kct_hoa/pages/`:
- `pNN_full.png` (cả trang, 130 DPI): chỉ để nắm cấu trúc trang.
- `pNN_top.png` (0–55% chiều cao, 200 DPI) và `pNN_bot.png` (45–100%, 200 DPI): **chép từ hai ảnh này**. Hai nửa chồng lên nhau khoảng 10%, nên vài dòng ở giữa trang xuất hiện ở cả hai ảnh: **chỉ chép một lần**.
- `NN` là **số trang PDF** (p09 = trang 9). Số in ở chân trang (7, 8, 9…) là số khác, **không dùng**.

Mục tiêu: chép **trung thành 1:1** bảng in, không sửa, không suy diễn, không bổ sung từ kiến thức ngoài.

## Khung file kết quả

````
# Khung chương trình đào tạo - Ngành <tên ngành>

**Nguồn:** curriculum/kct_hoa/Khung CTĐT Khoa Hóa.pdf, trang PDF <đầu>–<cuối>
**Tổng số tín chỉ:** <số ở dòng Tổng cộng>

| STT | Mã học phần | Học phần | Tên tiếng Anh | Số TC | LT | TH | Tự học | Tiên quyết | Trang | Ghi chú |
|-----|-------------|----------|---------------|:-----:|:--:|:--:|:------:|------------|:-----:|---------|
| … một dòng markdown cho mỗi dòng của bảng in, đúng thứ tự in … |

## Ghi chú của tài liệu

(chép nguyên văn khối "Ghi chú:" in ngay dưới bảng, nếu có; mỗi đoạn một dòng)

## Ghi chú khi chép

(để trống — người phân xử sẽ điền)
````

- MỘT bảng duy nhất cho cả ngành, nối liền qua các trang.
- **Không** chép dòng tiêu đề cột lặp ở đầu mỗi trang (STT / Mã học phần / Học phần / Số tín chỉ / Số giờ tín chỉ…), không chép tiêu đề "2. Khung chương trình đào tạo", số trang in, chữ ký nháy.
- **Có** chép các dòng nhóm (khối I, II…, nhóm con II.1…, dòng nhóm tự chọn không mã) và dòng "Tổng cộng".
- Trong ô không được có ký tự `|`. Ô trống thì để trống (giữa hai `|` chỉ có dấu cách).

## Quy tắc từng cột

| Cột | Quy tắc |
|-----|---------|
| STT | Đúng như in: số La Mã (`I`, `IV`), dạng `II.1`, số thứ tự (`1`, `27`), hoặc trống. |
| Mã học phần | Đúng như in, chữ HOA, không dấu cách, vd `CHE1097E` (có hậu tố chữ thì giữ). Trống nếu bản in trống — trừ GDTC/GDQP (xem dưới). |
| Học phần | Tên tiếng Việt = phần chữ **đứng** (không nghiêng) trong ô Học phần. |
| Tên tiếng Anh | Phần chữ **nghiêng** trong ô Học phần (dòng dưới tên tiếng Việt). Dòng nhóm không có tên tiếng Anh thì để trống. |
| Số TC | Đúng như in: `3`, hoặc dạng phân số `5/15`. Trống thì để trống, **không tự tính**. |
| LT / TH / Tự học | Ba cột con của "Số giờ tín chỉ": Lí thuyết / Thực hành / Tự học. Số như in (kể cả `0`). Trống thì để trống. |
| Tiên quyết | Cột "Mã số học phần tiên quyết". Nhiều mã (thường in chồng nhiều dòng) thì nối theo thứ tự in, cách nhau `, ` (dấu phẩy + cách), vd `CHE1083, CHE1084`. |
| Trang | Số trang PDF chứa dòng đó (lấy từ tên ảnh: p10 → `10`). Dòng bị cắt qua 2 trang: `13–14` (dấu gạch ngang dài `–`). |
| Ghi chú | Thường trống. Chỉ điền theo các quy tắc đặc biệt dưới đây. |

Chữ:
- Tên in xuống nhiều dòng → nối lại bằng **một** dấu cách. Nhiều dấu cách liền nhau → một dấu cách.
- Giữ nguyên chính tả, viết hoa, cách bỏ dấu **như in**, kể cả khi trông như lỗi của tài liệu (vd in `Hoá` thì chép `Hoá`, in `Hóa` thì chép `Hóa`; in `Statical` thì chép `Statical`). Không "sửa giùm".
- Dấu nháy, gạch nối: chép như thấy (`Minh’s`, `Mác - Lênin`, `Marxist – Leninist`).

## Quy tắc đặc biệt

1. **Dòng nhóm** (khối La Mã, nhóm con `X.n`, dòng nhóm tự chọn không mã): tên nhóm (dù in đậm hay nghiêng) ghi vào **Học phần**; Tên tiếng Anh để trống. Nếu tên nhóm có phần chú thích trong ngoặc, vd "Khối kiến thức chung *(chưa tính Giáo dục thể chất, Giáo dục quốc phòng - an ninh)*": Học phần = `Khối kiến thức chung`, Ghi chú = `chưa tính Giáo dục thể chất, Giáo dục quốc phòng - an ninh` (bỏ cặp ngoặc).
2. **Ký hiệu chú thích** sát tên môn như `(*)`, `(**)`, `(***)`: bỏ khỏi tên, ghi đúng ký hiệu đó vào Ghi chú.
3. **Dòng bị cắt qua hai trang**: cuối trang trước có dòng mang STT/mã nhưng tên chưa hết; đầu trang sau có một dòng nối **không STT, không mã**, chứa phần tên còn lại (và có thể thêm mã tiên quyết). **Gộp thành MỘT dòng**: nối phần tên (tiếng Việt với tiếng Việt, tiếng Anh với tiếng Anh), gộp mã tiên quyết của cả hai phần theo thứ tự (trang trước rồi trang sau), Trang = `NN–MM`. Không tạo dòng riêng cho phần nối.
4. **Giáo dục thể chất / Giáo dục quốc phòng - an ninh**: bản in không có mã. Điền Mã `PES1000` (thể chất) / `CME1000` (quốc phòng - an ninh), Ghi chú = `bản in không ghi mã`. Các cột khác chép như in.
5. **Không chắc** một ô (mờ, che, khó phân biệt 3/8, 0/6, 1/7…): ghi giá trị đọc được nhất kèm `[?]` ngay sau, vd `CHE3187[?]`, `42[?]`. Không đoán im lặng, không bỏ trống ô có chữ.

## Ví dụ (trang 9–10 của ngành Hóa học)

```
| I |  | Khối kiến thức chung |  | 16 |  |  |  |  | 9 | chưa tính Giáo dục thể chất, Giáo dục quốc phòng - an ninh |
| 2 | PEC1008 | Kinh tế chính trị Mác - Lênin | Marx- Lenin Political Economy | 2 | 20 | 10 | 0 | PHI1006 | 9 |  |
| 6 |  | Ngoại ngữ B1 | Foreign Language B1 |  |  |  |  |  | 9 |  |
|  | FLF1107 | Tiếng Anh B1 | English B1 | 5 | 20 | 35 | 20 |  | 9 |  |
| 7 | PES1000 | Giáo dục thể chất | Physical Education | 4 |  |  |  |  | 9 | bản in không ghi mã |
| II.2 |  | Các học phần tự chọn |  | 5/15 |  |  |  |  | 9 |  |
| 22 | PHY1104 | Thực hành Vật lý đại cương | General Physics Practice | 2 | 0 | 30 | 0 | PHY1100, PHY1103 | 10 |  |
```
