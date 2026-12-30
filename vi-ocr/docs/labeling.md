# Quy ước ghi nhãn tập test

Nhãn đã soát của tập test nằm ở `gold/test.jsonl` và là đáp án của bước 5 (script đo). Các quy ước dưới đây giữ cho nhãn nhất quán, để CER đo lỗi của model chứ không đo khác biệt trong cách ghi nhãn.

Cách làm: Claude đọc ảnh cắt và đề xuất nhãn vào `gold/proposals.jsonl`. Người dùng soát từng block trong công cụ soát (`python -m review.serve`, xem README), rồi chốt, loại hoặc đánh dấu cần xem lại.

## Ghi gì

1. **Nhãn là toàn bộ chữ in nằm trọn trong khung, ghi đúng như ảnh.**
   - Chính đề in sai chính tả thì cũng ghi y như vậy. Nhãn chép lại ảnh, không sửa đề.
   - Chữ bị khung cắt mất một phần thì xem mục 6.
2. **Mỗi dòng trong ảnh là một dòng của nhãn.**
   - MinerU thường gộp các dòng của một đoạn thành một dòng. Nhãn phải xuống dòng đúng chỗ ảnh xuống dòng.
   - Giữa hai từ chỉ có một dấu cách. Khoảng trống rộng giữa hai cột cũng chỉ ghi một dấu cách.
   - Ảnh không có dấu cách trước dấu câu thì nhãn cũng không có.
3. **Dấu thanh đặt đúng chỗ như trong ảnh.** Ảnh in `hoá` thì ghi `hoá`, in `hóa` thì ghi `hóa`.
4. **Công thức viết bằng LaTeX.**
   - Công thức lẫn trong dòng chữ viết `$...$`. Block equation viết `$$`, xuống dòng, công thức, xuống dòng, `$$`.
   - LaTeX phải hiện ra đúng như ảnh. Nhãn cũ đã đúng thì giữ nguyên cách viết của nó, để phần tô khác biệt trong công cụ chỉ còn lỗi thật.
   - Chỉ số trên và chỉ số dưới cũng đặt trong `$...$`, kể cả khi dính vào chữ thường (`$x_{1}$`, `$m^{2}$`).
   - Chữ Việt nằm giữa công thức thì bọc bằng `\text{}`: `$f(x)=0 \text{ khi } x<0$`.
5. **Chấm dẫn dòng và gạch để điền** ghi thành một chuỗi chấm hoặc gạch dưới. Không cần đếm đúng số lượng.

## Khung cắt

6. Khung là bbox của MinerU, nới thêm 3 pt mỗi phía.
   - Mẩu dòng bên cạnh lọt vào phần nới thì bỏ qua, không ghi.
   - Khung cắt mất chữ của chính block thì kéo khung rộng ra cho đủ.
   - Khung ôm trọn một dòng của block khác thì thu khung lại. Không thu được mà không cắt vào chữ của block này thì ghi cả dòng đó.

   Khung đã sửa được lưu theo thang 0–1000 như bbox của MinerU. Build dùng khung này để cắt lại ảnh.

## Chữ tay, chữ mờ, và khi nào loại block

7. **Chữ viết tay.**
   - Chữ tay là nội dung của đề (đề chép tay, chữ điền vào chỗ trống của mẫu in) thì ghi như chữ in. Nét khó đọc mà ngữ cảnh đủ rõ thì ghi theo ngữ cảnh (mục 8), ví dụ `Banach` dù nét viết trông như `Bemach`.
   - Vết bút (gạch chân, khoanh tròn, dấu tick, chữ ký) thì bỏ qua.
   - Chữ tay không thuộc đề (bài làm, ghi chú thêm) lẫn vào khung thì thu khung nếu tách được. Không tách được thì người soát quyết từng block: loại (`handwriting`), hoặc giữ block và ghi cả chữ tay vào nhãn.

     Kết quả ở tập test (22/09/2026): 10 block loại. 5 block ghi cả chữ tay: `789bded2b837` block 3, 7, 17; `8ae122616de4` block 11; `c36b8af7c8df` trang 2 block 22. 3 block có chữ tay nhỏ trong khung mà nhãn không ghi: `c36b8af7c8df` trang 2 block 14, 24, 37. Bước 5 báo CER cả khi có và khi không có 8 block này.
8. **Chữ mờ:** vài ký tự mờ nhưng ngữ cảnh đủ rõ thì vẫn ghi. Người đọc cũng không chắc thì loại block.
9. Lý do loại:

   | Lý do | Khi nào |
   |---|---|
   | `handwriting` | phần cần ghi có chữ viết tay không thuộc nội dung đề |
   | `unreadable` | người đọc cũng không đọc chắc được |
   | `not_text` | hình, logo, bảng kẻ trống, không có chữ để ghi |
   | `other` | lý do khác, bắt buộc kèm ghi chú |

   Đề `Giải tích hàm ứng dụng/Cuối kì (2023-2024).png` (`9ed996c60296`) chép tay gần hết (block 0–9, block 12 có chữ điền tay). Chốt 22/09/2026: soát cả 13 block theo mục 7, không loại. Bước 5 báo riêng CER của đề này.

## Trạng thái trong công cụ

| Trạng thái | Nghĩa | Tính là xong |
|---|---|---|
| `confirmed` | nhãn đã chốt | có |
| `excluded` | block bị loại, kèm lý do | có |
| `flagged` | chưa chắc, cần xem lại. Ghi chú đi kèm là câu hỏi cho Claude | không |

Block chưa có quyết định là `pending`. Build ghi trạng thái này vào `gold_status` của từng block.

## Để bước 5 lo

Script đo chuẩn hóa nhãn trước khi so. Danh sách luật đầy đủ nằm ở docstring của `evaluation/normalize.py` (bản v2). Những thứ sau vì vậy không cần ghi khớp từng ký tự:

- dạng Unicode (NFC);
- xuống dòng và số dấu cách: gộp lại khi đo cả block;
- vị trí dấu thanh (`hoá` và `hóa`);
- dấu cách trong công thức, và các cách viết LaTeX cho ra cùng một hình;
- dấu cách giữa công thức và dấu câu đứng sau (`$x$ .`), và giữa `(` với công thức (`( $x$ )`);
- độ dài chuỗi chấm dẫn dòng.

Hai chỗ lệch quy ước còn trong nhãn đã chốt đều đã được script đo xử lý:

- `\$` là ký tự đô la, không mở công thức (chỉ có ở `c36b8af7c8df` trang 2 block 22).
- 5 đề chốt không qua đề xuất (`38a8c3213486`, `94513dfe518a`, `c36b8af7c8df`, `d22db1b9e595`, `dd9a6cb01b9b`) còn công thức viết bằng ký tự Unicode nằm ngoài `$...$` (`μ₀`, `∈`, `∫`, `⁻`). Ký tự Unicode quy về cùng đơn vị với lệnh LaTeX tương ứng. Nhãn của 5 đề này chưa xuống dòng theo ảnh, nhưng xuống dòng cũng được gộp khi đo.

Một chỗ script đo không gộp được: công thức viết bằng chữ có dấu cách (`x ∈ A`) vẫn lệch 2 dấu cách so với `$x \in A$`, vì trong công thức dấu cách bị bỏ. Khi ghi nhãn mới, viết công thức trong `$...$`.
