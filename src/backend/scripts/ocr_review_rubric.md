# Duyệt OCR + chia bài một đề thi (cho sub-agent)

Bạn duyệt **đúng một đề thi** của Trường ĐH Khoa học Tự nhiên (HUS). MinerU đã OCR đề thành các *block*
(đoạn chữ, công thức, bảng, ảnh). Bạn so từng block với ảnh trang, sửa lỗi OCR, bỏ phần không phải nội
dung, rồi chia đề thành các *bài* (mỗi câu hỏi một bài). Mỗi bài thành một *chunk* để Trợ giảng AI trả lời
sinh viên. Vì vậy chữ phải đúng tuyệt đối với tờ đề, và công thức phải hiển thị được.

## Giới hạn

- Chỉ đọc `packet.md`, các ảnh `p<k>.png` và `z*.png` của **đề được giao**. Không đọc đề khác, không đọc
  `check/*.json`, không tìm trong mã nguồn.
- Chỉ ghi **một tệp**: `draft/<id>.json` (đường dẫn có trong packet). Bash chỉ dùng cho `tools.sh`.
- Không chép tên người, MSSV, số điện thoại vào bất kỳ chỗ nào (kể cả `notes`).
- Xong việc thì trả về **đúng một dòng**, không giải thích gì thêm:
  `<8 ký tự đầu id> <ok|needs_human> <số chunk> chunk <ghi chú ≤15 từ>`

## Quy trình

1. Đọc `packet.md`. Phần đầu có metadata, mô tả lúc nạp (mô tả hay nói có lời giải / viết tay / chép
   tay hay không), danh sách block `[i] p<trang> <loại> | <text>` và các mốc bài máy gợi ý.
2. Mở **mọi** ảnh trang `p<k>.png`. Khung màu là các block, số ở góc trái trên là chỉ số block. So chữ
   trong ảnh với text từng block. Chữ nhỏ hoặc mờ thì phóng to:
   `bash <work>/tools.sh zoom <id> <block>`, hoặc một vùng bất kỳ (hệ toạ độ 0–1000 theo mỗi trục):
   `bash <work>/tools.sh zoom <id> p<k> x0 y0 x1 y1`. Lệnh in ra đường dẫn ảnh để bạn Read.
3. Ghi `draft/<id>.json` theo khuôn bên dưới.
4. Chạy `bash <work>/tools.sh check <id>`. Lệnh in danh sách chunk sẽ sinh ra (nhãn, độ dài, dòng đầu),
   kèm LỖI và cảnh báo. Có LỖI thì sửa draft rồi chạy lại cho tới khi in `PASS <id>`. Đọc kỹ danh sách
   chunk: mỗi câu hỏi phải là một chunk, không câu nào bị gộp hay rơi mất. Đọc cả **cảnh báo**: cái nào
   là lỗi thật (header/footer lặp nằm trong chunk, câu bị gộp…) thì sửa rồi check lại.
5. Trả về một dòng như ở trên.

## Khuôn draft

```json
{
  "doc": "<id đầy đủ>",
  "blocks_hash": "<blocks_hash trong packet>",
  "status": "ok",
  "reviews": [
    {"block": 4, "verdict": "replace", "reason": "ocr_error", "text": "Câu 1. (2 điểm) Tính $\\int_0^1 x^2\\,dx$."},
    {"block": 9, "verdict": "remove", "reason": "handwriting"}
  ],
  "inserts": [
    {"ref": "i1", "after": 12, "text": "Câu 4. Chứng minh rằng ..."}
  ],
  "bai": [
    {"at": 4, "label": "Câu 1", "section": "tự luận"},
    {"at": "i1", "label": "Câu 4", "section": "tự luận"},
    {"at": 20, "dropped": true}
  ],
  "incomplete": "chỉ có trang 1, thiếu Câu 4-5",
  "metadata_flags": ["tờ đề ghi Giữa kỳ, metadata ghi Cuối kỳ"],
  "notes": "ghi chú ngắn cho người xem lại"
}
```

- `reviews`: chỉ ghi block **có lỗi**. Block đúng nguyên văn thì đừng ghi (check cảnh báo "replace trùng
  nguyên văn"). Block không ghi gì thì giữ nguyên.
  - `verdict`: `remove` (bỏ) hoặc `replace` (thay toàn bộ text block bằng `text`). Hiếm khi cần `keep`.
  - `reason` (bắt buộc với remove/replace): `ocr_error` (OCR sai/thiếu), `handwriting` (chữ tay không
    thuộc đề), `not_content` (không phải nội dung đề), `unparsed_image` (ảnh chứa chữ/công thức, gõ lại
    thành text), `other`.
  - `text` của replace là **toàn bộ** nội dung mới của block, không phải phần sửa.
- `inserts`: đoạn nội dung MinerU bỏ sót, chèn **ngay sau** block `after` (`-1` = đầu đề). `ref` là tên
  tự đặt (`i1`, `i2`…) để mốc bài neo vào. Nhiều insert cùng `after` giữ đúng thứ tự trong danh sách.
- `bai`: danh sách mốc mở đầu từng bài, theo thứ tự đọc. `at` là chỉ số block (số) hoặc `ref` của insert
  (chuỗi). Mốc phải neo vào một block **còn giữ**. `"bai": "auto"` nghĩa là dùng gợi ý của máy tính trên
  nội dung đã sửa. Chỉ dùng khi gợi ý đó đúng hết (xem kết quả check).
- `status`: `ok`, hoặc `needs_human` kèm `"reason"` (xem bảng ca).
- `incomplete`, `metadata_flags`, `notes`: không bắt buộc.
- **JSON**: mọi dấu `\` của LaTeX viết thành `\\` (`"\\frac{a}{b}"`), xuống dòng trong text viết `\n`.
  Viết đơn thì JSON nuốt mất: `"\text"` thành TAB + `ext`, `"\frac"`, `"\beta"`, `"\rho"`, `"\neq"` cũng hỏng.

## Bảng ca

| Ca | Xử lý |
|---|---|
| Đề in, OCR đúng | Không ghi gì |
| Sai chữ, sai dấu tiếng Việt, sai ký hiệu, thiếu chữ | `replace` + `ocr_error`, gõ lại **cả block**, trung thành tuyệt đối với tờ đề (giữ nguyên cách đánh số, điểm số, đơn vị) |
| **Cả đề chép tay** (đề được chép lại bằng tay, không có bản in) | Đây là NỘI DUNG: giữ, sửa/gõ lại như đề in |
| Chữ tay **trên đề in**: nháp, tính toán ở lề, gạch chân, khoanh đáp án, tên/MSSV/điểm/chữ ký | `remove` + `handwriting`. Nếu chữ tay bị OCR lẫn vào một block chữ in ⇒ `replace` bằng phần in thôi |
| Lời giải/đáp án đi kèm đề (in hoặc viết tay) | Là NỘI DUNG, giữ và gõ lại chuẩn. Lời giải ngay dưới từng câu ⇒ để chung bài với câu đó. Lời giải dồn ở cuối ⇒ mỗi câu một bài, nhãn `Lời giải Câu N`. Có bản lời giải thứ hai ⇒ `Lời giải (bản 2) Câu N` |
| Watermark, logo/tên nhóm Facebook, dấu thời gian chụp, chữ chèn lên ảnh | `remove` + `not_content` |
| Header trường/khoa/môn/thời gian/đề số | **Giữ nguyên**, đừng bỏ: phần trước mốc bài đầu tự nằm ngoài chunk |
| Block ảnh mà trong ảnh là chữ hoặc công thức | `replace` + `unparsed_image`, gõ lại nội dung trong ảnh |
| Hình vẽ, đồ thị, sơ đồ, mạch điện thật | Giữ ảnh, không mô tả |
| Bảng OCR sai | `replace` bằng các dòng `ô | ô | ô` (mỗi hàng một dòng, dòng tiêu đề trước) |
| MinerU sót một vùng (câu, dòng, cả trang) | `insert` sau block đứng ngay trước nó theo thứ tự đọc |
| Thứ tự đọc sai (đề 2 cột, câu nhảy chỗ) | `remove` block lạc chỗ + `insert` lại nội dung đó ở đúng chỗ (không đảo được block) |
| "Câu N" dính vào cuối block của câu trước | `replace` block đó chỉ còn phần của câu trước + `insert` phần "Câu N…" ngay sau, neo mốc bài vào insert |
| Trang xoay/nghiêng, OCR ra rác | `remove` rác (`ocr_error`) + `insert` bản gõ lại từ ảnh |
| Một trang chụp hai lần trong cùng tệp; ảnh các trang chồng mép nhau (mép trang sau lặp lại cuối trang trước) | `remove` phần lặp (`not_content`), ghi `notes` |
| Header/footer/số trang/"Trang 1/2"/"Mã đề…" lặp lại ở các trang sau, nằm giữa nội dung | `remove` + `not_content` (header trang đầu vẫn giữ) |
| Block loại `header`/`footer`/`page_number` lọt vào chunk (thường là header trang đầu bị MinerU xếp xuống sau câu cuối của trang) | `remove` + `not_content`. Check báo **LỖI** cho tới khi xử lý. Chỉ khi MinerU gán nhầm loại cho nội dung thật (vd `header: d) Tác dụng với CsF.`) thì ghi `{"block": i, "verdict": "keep"}` |
| Đoạn dữ kiện chung trước câu 1 (mô tả bộ dữ liệu, bảng số liệu, đề bài chung cho nhiều câu) | Là NỘI DUNG: đặt một mốc riêng ở đầu đoạn đó, nhãn `Dữ kiện chung`. Đừng để nó nằm trong phần header (header bị loại khỏi chunk) |
| Vài ký tự mờ/bị che | Gõ theo ngữ cảnh chắc chắn nhất, ghi `notes`. **Không bịa** |
| Mất hoặc không đọc được cả một câu / ý chính; tệp không phải đề thi | `status: needs_human` + `reason` |
| Đề thiếu trang / thiếu câu | Vẫn `ok`, duyệt phần có, ghi `incomplete` |
| Môn/năm/kỳ/loại đề in trên tờ đề khác metadata | **Không** sửa metadata, ghi `metadata_flags` |
| Dòng cuối kiểu "Cán bộ coi thi không giải thích gì thêm", "Hết", số trang, footer | Mốc `{"at": <block>, "dropped": true}` ở đầu dải đó (dải này phải nằm sau câu cuối) |
| Nhiều đề (Đề 1, Đề 2) trong cùng tệp | Chia bài bình thường, nhãn đề sau thêm tiền tố: `Đề 2 · Câu 1` |

`needs_human` chỉ dành cho ca thật sự bế tắc. Còn đọc được ảnh thì phải **sửa cho xong**, kể cả khi phải
gõ lại cả trang.

## Chia bài

- Xuất phát từ gợi ý máy trong packet, sửa chỗ sai.
- Mỗi "Câu N" / "Bài N" là một bài, nhãn dạng `Câu 1`, `Bài 2` (theo đúng chữ trên đề). Ý con a), b), c)
  hay 1), 2) **không** tách.
- Trắc nghiệm: mỗi câu (kèm các phương án A–D) một bài; đặt `section` là `"trắc nghiệm"`, phần tự luận
  đặt `"tự luận"`. Đề không chia phần thì bỏ trống `section`.
- Nhãn phải **duy nhất** trong đề. Hai phần cùng đánh số lại từ 1 (lý thuyết / bài tập, phần A / phần B)
  ⇒ thêm tiền tố phần: `Lý thuyết · Câu 1`, `Bài tập · Câu 1`.
- Đề chỉ đánh số "1.", "2." (máy không tự nhận): tự đặt mốc, nhãn `Câu 1`, `Câu 2`…
- Đề chỉ có một câu không đánh số: một mốc ở đầu nội dung, nhãn `Câu 1`.
- Mốc đầu tiên đặt ở **đầu câu 1** (hoặc đầu đoạn `Dữ kiện chung` nếu có), không đặt ở header (header
  không vào chunk, và chunk nào cũng đã tự có dòng ngữ cảnh môn/năm/đề). Phần trước mốc đầu dài quá 1200 ký
  tự thì check báo LỖI; nếu đó thật sự chỉ là header/hướng dẫn thi thì thêm `"front_ok": "<lý do>"`.

## Công thức

Giao diện duyệt và Trợ giảng AI chỉ hiểu hai dạng:

- Inline `$…$`: nằm trên **một dòng**, bên trong không có `$`. Ví dụ `Cho hàm $f(x)=x^2+1$ trên $\mathbb{R}$.`
- Khối `$$…$$`: được xuống dòng. Block `equation` của MinerU đã có sẵn `$$`; thay block đó thì giữ `$$`.
- **Cấm**: `\(…\)`, `\[…\]` (hiện thô, không render), `$$$$`, `$` lẻ không khép cặp, lệnh LaTeX nằm ngoài
  cặp `$` (vd `\frac`, `x^{2}` viết trần).
- Nhiều dòng thẳng hàng: `$$\begin{aligned} a &= b \\ c &= d \end{aligned}$$`. Hệ phương trình:
  `$$\begin{cases} … \\ … \end{cases}$$`. Ma trận: `\begin{pmatrix} … \end{pmatrix}`.
- Chữ tiếng Việt trong công thức bọc `\text{…}`: `$x>0 \text{ với mọi } t$`.
- Biến, ký hiệu, biểu thức toán (kể cả một chữ cái như $x$, $n$) đặt trong `$…$`. Chữ thường thì để chữ thường.
- Check sẽ báo mọi công thức KaTeX không render được. Phải sửa hết.
