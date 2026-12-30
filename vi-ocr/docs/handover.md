# Bàn giao dự án học OCR — fine-tune trên bộ đề thi chụp ảnh

> **Viết ngày 21/09/2026**, tóm tắt buổi thảo luận trong repo MinerU (`F:\.my_work\MinerU`). Dự án chưa có
> dòng code nào. Tài liệu này chốt mục tiêu, dữ liệu đang có, lộ trình 5 giai đoạn và các câu hỏi còn chờ
> trả lời, để tiếp tục làm ở repo này.
>
> Số liệu dữ liệu ở mục 2 đo từ `corpus.json` (bản xuất ngày 06/08/2026), không phải số hiện tại trong DB.
>
> **Cập nhật 21/09/2026: xong bước 2 và 3 của mục 6.** Code nằm ở `vi-ocr/` (xem `vi-ocr/README.md`). Việc
> chia tập đã khóa ở `vi-ocr/corpus/splits.json`. Đã cập nhật theo số đo mới: mục 2, giai đoạn 0 và 4 ở mục 4,
> và các mục 5, 6, 7, 8.
>
> **Cập nhật 21/09/2026, lần 2: xong phần code của bước 4.** Có công cụ soát tay tập test, nơi lưu nhãn đã soát
> (`vi-ocr/gold/`) và cờ kiểm âm tiết. Quy ước ghi nhãn ở `vi-ocr/docs/labeling.md`. Việc còn lại của bước 4 là
> soát 15 đề. Đã sửa mục 2.4, câu 3 và 6 ở mục 5, và mục 6.
>
> **Cập nhật 22/09/2026: xong bước 4.** Soát tay đủ 266/266 block của tập test (250 chốt, 16 loại), nhãn nằm ở
> `vi-ocr/gold/test.jsonl` và đã áp vào build. Việc tiếp theo là bước 5, script đo. Đã sửa câu 3 và 6 ở mục 5,
> và mục 6.
>
> **Cập nhật 22/09/2026, lần 2: xong bước 5a.** Script đo nằm ở `vi-ocr/evaluation/`, kết quả ở `vi-ocr/results/`,
> cách dùng ở mục "Đo lỗi" của README. Nhãn cũ sai 1,96% đơn vị ở đề in, 1,39% ở block giữ khung (0,41% nếu bỏ
> dấu). Việc tiếp theo là bước 5b: chạy từng model. Đã sửa mục 2.4, giai đoạn 0 ở mục 4, câu 7 ở mục 5, và mục 6.

**Mục lục**

0. Những điều phải biết trước
1. Mục tiêu và phạm vi
2. Dữ liệu đang có
3. Bối cảnh kỹ thuật đã rút ra
4. Lộ trình 5 giai đoạn
5. Câu hỏi đang chờ
6. Việc tiếp theo
7. Môi trường
8. Tài liệu tham khảo

---

## 0. Những điều phải biết trước

1. **Đây là dự án để học.** Mục tiêu là tự fine-tune model OCR (PaddleOCR và các hướng khác) trên dữ liệu
   đề thi chụp ảnh, rồi so sánh các cách tiếp cận trên cùng một tập test. Dự án **không** nhằm tích hợp
   ngược vào Somethink và **không** nhằm đóng góp cho MinerU.
2. **Ground truth đang có không sạch từng ký tự.** Đó là block cấp đoạn do MinerU cloud đọc, cộng các quyết
   định duyệt của admin, và được duyệt cho mục đích RAG. Ví dụ một bản sửa thật: `cūng gòm vô sô phàn tử.`
   → `cūng gồm vô sô phần tử.`, vẫn còn sót `cūng` và `sô`. **Phải làm sạch ít nhất toàn bộ tập test trước
   khi đo bất cứ thứ gì.**
3. **Máy local là RTX 3050 Laptop 6GB.** Đủ cho PaddleOCR det/rec và VietOCR. Không đủ để fine-tune VLM;
   phần đó chạy trên Kaggle hoặc Colab.
4. **Chia train/val/test theo đề, không theo ảnh.** Khóa tập test ngay từ đầu, không dùng nó để chỉnh tham số.
5. **Không đụng vào dữ liệu thật của Somethink.** OCR lại một tài liệu làm mất hiệu lực mọi quyết định duyệt
   của nó, mà 99 đề đầu được duyệt tay rất kỹ. Chỉ làm việc trên bản xuất.

---

## 1. Mục tiêu và phạm vi

| Trong phạm vi | Ngoài phạm vi |
|---|---|
| Fine-tune các model OCR khác nhau trên dữ liệu đề thi tiếng Việt chụp ảnh | Thay OCR trong luồng upload/duyệt của Somethink |
| So sánh các cách tiếp cận (CTC, seq2seq, VLM) trên cùng tập test | PR hay issue cho MinerU |
| Hiểu vì sao từng cách sai: dấu tiếng Việt, ảnh méo, công thức | Tự train model từ đầu |

Kết quả mong muốn: một bảng so sánh các model (trước và sau fine-tune) trên cùng tập test, kèm phân tích lỗi.

---

## 2. Dữ liệu đang có

### 2.1 Nguồn

| File | Chứa gì |
|---|---|
| `corpus.json` (gốc repo, 1,3MB) | 99 đề đã duyệt, xuất bằng `scripts.export_corpus` ngày 06/08/2026 |
| `mineru_zips.tgz` (gốc repo, 48MB) | ZIP gốc của MinerU cho từng đề, nối với đề qua trường `zip`. **Không có ảnh trang.** Mỗi ZIP gồm `*_origin.pdf` (đúng file MinerU đã đọc), `*_content_list.json` (trùng `content.blocks`), `layout.json` và `images/`. Thư mục `images/` chỉ chứa 74 ảnh cắt của block table, image và chart |
| File gốc của đề | `src/backend/data/uploads/<image_path>`, đủ 99/99 file. **Không dùng làm ảnh trang:** 2 đề ở đó là bản CHƯA xoay, còn bbox tính theo bản đã xoay: `Giải tích 2/Giữa kì khoa ngoài (2022-2023).jpg` và `Giải tích 2/Cuối kì khoa Lí (2022-2023).pdf` |

**Chốt: ảnh trang lấy từ `origin.pdf`** cho cả 99 đề. Với ảnh chụp, `origin.pdf` chứa đúng ảnh gốc (MinerU nén JPEG lại, sai khác ≤ 0,51/255) đặt ở 200 DPI.

### 2.2 Cấu trúc `corpus.json`

Mỗi phần tử của `documents` có:

| Trường | Ý nghĩa |
|---|---|
| `file_name`, `image_path`, `zip` | Tên đề, đường dẫn file gốc, tên file ZIP của MinerU |
| `content.blocks` | Danh sách block do MinerU đọc. **Lưu dạng chuỗi JSON**, phải `json.loads` thêm một lần |
| `content.markdown` | Markdown toàn văn (không dùng làm nhãn: nhãn lấy từ block) |
| `content.model_version`, `content.source` | `vlm`, `mineru.net` |
| `reviews` | Quyết định duyệt theo `block_index`: `verdict` (`remove` / `replace` / `keep`), `replacement_text`, `reason`, và `block` (bản chụp block gốc) |
| `inserts` | Block admin chèn thêm: `after_block_index`, `text` |
| `boundaries` | Ranh giới chia bài để chunk. Không cần cho OCR |

Một block:

```json
{"bbox": [85.0, 268.0, 489.0, 287.0], "text": "Bài 1. Xác định độ phúc tạp của thuật toán:", "type": "text", "page_idx": 0}
```

Nhãn đúng của một block là **văn bản hiệu lực**: block gốc, áp các quyết định `replace` và `remove`, cộng block
chèn. Trang duyệt và bước chunk của Somethink dùng chung một hàm để dựng văn bản này. Nên tìm hàm đó và dùng lại thay vì tự viết.

**Đã làm (21/09/2026).** Hàm đó là `effective_items` trong `src/backend/app/blocks.py`. vi-ocr không chép cả hàm,
chỉ chép luật chọn chữ của `block_item`: `replace` có chữ thì lấy chữ admin, còn lại lấy chữ MinerU. Lý do:
`effective_items` phục vụ RAG, nó bỏ hẳn block bị `remove` và chèn block tay không có bbox. OCR thì cần mọi vùng
có bbox. Nên block bị `remove` vẫn được xuất, kèm lý do. Block chèn (35 block) không xuất, vì không có bbox để
cắt. Đối chiếu trên toàn bộ block text và equation không bị bỏ: nhãn trùng `effective_items` 1.656/1.656.

Email người duyệt nằm ở **3 chỗ**: `content.reviewed_by_email`, `reviews[].reviewed_by_email` và
`inserts[].created_by_email`. Code vi-ocr không chép trường nào trong số đó ra file.

### 2.3 Số đo (bản xuất 06/08/2026)

| Mục | Số lượng |
|---|---|
| Đề | 99 |
| Trang | 119 |
| Loại file gốc | 79 jpg, 5 png, 15 pdf |
| Loại nguồn (đo trên `origin.pdf`) | 84 ảnh chụp (200 DPI), 12 PDF scan (87–346 DPI), 3 PDF soạn trên máy (chữ vector) |
| Đề trùng từng byte | 1 cặp: `seed/5c4d51ef….jpg` và `Giải tích 1/Cuối kì hè (2023-2024)(1).jpg` |
| Block | 1.939: text 1.409, equation 219, header 157, table 39, footer 32, image 30, page_number 28, khác 25 |
| Quyết định duyệt | 345: `replace` 136, `remove` 206, `keep` 3. Có 76/99 đề có ít nhất một quyết định |
| Lý do `remove` | other 114, not_content 45, handwriting 34, ocr_error 9, unparsed_image 4 |
| Block chèn | 35 |

### 2.4 Điểm yếu của ground truth này

1. **Không sạch từng ký tự.** Mặc định của trang duyệt là "giữ", nên admin chỉ sửa những block thấy sai rõ.
   Ngay block đã sửa vẫn có thể sót lỗi dấu (ví dụ ở mục 0).
2. **Thiên vị MinerU.** Nhãn được sinh từ chính MinerU cloud, nên khi đo, MinerU sẽ trông tốt giả tạo. Model
   học từ nhãn này cũng học luôn lỗi của MinerU.
3. **Thiếu ca khó.** Block bị bỏ vì chữ viết tay, ảnh không đọc được hay OCR sai thì không có nhãn. Tức là
   những vùng khó nhất vắng mặt trong dữ liệu. vi-ocr vẫn xuất các block này với chữ MinerU, gắn cờ
   `handwriting` hoặc `known_bad_label`. Chữ tay mà admin chưa từng duyệt thì không có cờ nào (ví dụ block 6 của
   `Giải tích 1/Cuối kì khoa ngoài (2023-2024).jpg`).
4. **Nhãn theo đoạn, không theo dòng.** `bbox` là khung thẳng trục của cả khối. PaddleOCR rec và VietOCR cần
   nhãn từng dòng, nên phải tự căn dòng (giai đoạn 1).
5. **Hệ tọa độ của `bbox`: đã giải (21/09/2026).** `bbox = int(tọa độ_pt × 1000 / cạnh trang)` theo từng trục,
   gốc ở góc trên bên trái trang của `origin.pdf`. Đúng 1.939/1.939 block, sai số 0. Đổi sang pixel thì lấy
   `bbox / 1000 × (W, H)`, riêng cạnh phải và cạnh dưới lấy `(b + 1)` để bù phần `int()` đã bỏ.
6. **`remove` không có nghĩa là chữ sai.** Phần lớn block bị bỏ vì không phải nội dung đề (`other`,
   `not_content`), chữ vẫn có thể đúng. Kiểm lại thì dùng làm nhãn OCR được. vi-ocr xuất chúng với
   `label_source = mineru_removed`.

**Nhiễu đo được (21/09/2026):**

- Nhãn đa số là chữ MinerU chưa ai soát. Trong 1.865 block được xuất, chưa ai đụng tới 1.537 block. Admin gõ
  lại 134 block, giữ nguyên 3 block, bỏ 191 block.
- 3 PDF soạn trên máy có chữ vector thật, nên dùng làm ground truth độc lập được. So với nó, nhãn vẫn sai
  13/~290 từ (Tối ưu hóa CK 21-22), 5/~260 từ (XSTK GK 23-24) và 1–2 từ (GT2 KHDL).
- Soi bằng mắt 16 block ảnh chụp: 8 block có lỗi, gồm 5/12 block chưa ai đụng và 3/4 block admin đã sửa.
  Admin có lúc xóa hẳn một dòng khỏi nhãn trong khi dòng đó vẫn nằm trong ảnh. Ở ảnh chụp nghiêng, bbox cắt
  mất một phần dòng cuối.
- 26 block chứa chữ cái không thể có trong tiếng Việt (ā ǎ ǒ, chữ Kirin З, chữ Hangul...).
- Nhiễu cỡ 0,5–1% ký tự, bằng đúng cỡ chênh lệch giữa các model cần đo, và nghiêng về phía MinerU. Vì vậy
  bắt buộc phải soát tay tập test.
- **Đo trên tập test đã soát (22/09/2026, chuẩn hóa v2):**
  - Nhãn cũ sai 1,96% đơn vị ở đề in [1,29–2,63], và 1,39% [1,00–1,77] ở các block giữ khung. Các block giữ
    khung là nơi nhãn cũ và nhãn chốt ứng với cùng một vùng ảnh.
  - Bỏ dấu thì còn 0,98% và 0,41%. Tức là ở các block giữ khung, khoảng 70% lỗi là lỗi dấu.
  - Nhiễu thật vì vậy cao hơn mức ước lượng 0,5–1%.
  - Đề chép tay sai 31,5%.

  Số đầy đủ theo từng lát cắt nằm ở mục "Đo lỗi" của README.

Cách làm sạch rẻ:

- Quét tự động các ký tự nằm ngoài bảng chữ tiếng Việt và ký hiệu toán (ví dụ `ū`, `ą`). Những block này gần
  như chắc chắn có nhãn nhiễu. **Đã làm**: các cờ trong `vi-ocr/corpus/flags.py` (`odd_letters`,
  `greek_in_word`, `rewritten`, ...).
- Kiểm âm tiết tiếng Việt hợp lệ để bắt thêm một phần lỗi dấu. **Đã làm**: cờ `invalid_syllable`
  (`vi-ocr/corpus/syllables.py`), kiểm theo luật ghép vần nên không cần từ điển. Trên 1.852 nhãn, cờ bắt 70 từ
  trong 49 block (train 34, val 8, test 7), và gần như từ nào cũng là lỗi thật (`HÊT`, `Néu`, `KỸI`, `chêch`,
  `Phátbieu`...). 42 block trong số đó chưa mang cờ nhiễu nào khác (`odd_letters`, `greek_in_word`,
  `handwriting`, `known_bad_label`).
- Sửa tay **toàn bộ tập test**. Tập train có thể chấp nhận một ít nhiễu.

---

## 3. Bối cảnh kỹ thuật đã rút ra

Những điều này đã kiểm trong code MinerU, ghi lại để khỏi phải tìm lại:

- **MinerU chạy local hỏng dấu vì bảng ký tự.** OCR của backend `pipeline` dùng `ppocrv6_dict.txt`, chỉ có
  58/146 chữ cái tiếng Việt có dấu. Các chữ như `ạ ả ấ ầ ậ ắ ẹ ế ệ ị ọ ố ộ ớ ờ ợ ụ ủ ứ ừ ự` không có trong
  bảng, nên model không thể in ra. Đây là lý do "Đại số tuyến tính" thành "Đąi só tuyn tính".
- **Với ảnh chụp, chữ do VLM đọc** (MinerU2.5-Pro, 1.2B). Vùng cắt đưa vào VLM là box thẳng trục từ model
  layout, góc chỉ nhận 0/90/180/270. OCR det của PaddleOCR vốn đã trả về box xoay (tứ giác) theo từng dòng.
- **Ảnh chụp nghiêng:** với giấy phẳng, nắn phối cảnh cả trang theo 4 góc tốt hơn làm box xoay cho từng khối,
  vì box xoay không mô tả được méo phối cảnh. Có thể lấy 4 góc từ mask SAMMobile: `approxPolyDP` →
  `getPerspectiveTransform` → `warpPerspective`. Giấy cong hoặc gập mới cần đa giác cho từng khối
  (PP-DocLayoutV3) hoặc nắn phẳng cả trang (UVDoc).
- **Nếu fine-tune VLM của MinerU,** phải giữ nguyên định dạng prompt và đầu ra của package `mineru-vl-utils`.
  Repo MinerU không có code train.

---

## 4. Lộ trình 5 giai đoạn

| Giai đoạn | Cách tiếp cận | Model | Chạy ở đâu | Học được gì |
|---|---|---|---|---|
| 0 | Dữ liệu, đánh giá, mốc khi chưa train | PaddleOCR, VietOCR, Tesseract `vie`, MinerU | Máy local | Đo lỗi, phân loại lỗi |
| 1 | Nhận dạng dòng bằng CTC | PaddleOCR rec (PP-OCRv5) | Máy local | CTC, bảng ký tự, dữ liệu tự tạo, augmentation, tự tạo nhãn |
| 2 | Phát hiện dòng | PaddleOCR det (DB) | Máy local | Phát hiện chữ trên ảnh nghiêng, box đa giác |
| 3 | Nhận dạng dòng kiểu seq2seq | VietOCR hoặc TrOCR | Máy local | So sánh CTC với attention |
| 4 | Cả vùng hoặc cả trang → text/markdown | PaddleOCR-VL 0.9B hoặc MinerU2.5 1.2B, LoRA | Kaggle/Colab | Fine-tune VLM, công thức, rủi ro bịa nội dung |

### Giai đoạn 0 — Dữ liệu, đánh giá, mốc

- Dựng văn bản hiệu lực cho từng block và xuất thành cặp (ảnh vùng cắt, text). **Xong**: `python -m
  corpus.build` xuất 1.852 block của 98 đề. Ảnh cắt lấy từ `origin.pdf`, giữ đúng độ phân giải gốc.
- Đối chiếu hệ tọa độ `bbox` với ảnh trang. **Xong** (mục 2.4 ý 5). ZIP không có ảnh trang.
- Làm sạch nhãn (mục 2.4), chia dữ liệu theo đề. **Chia xong và đã khóa.** Không dùng nguyên bước so trùng
  của Somethink, vì bước đó bắt bản gần giống hệt, còn ở đây cần bắt cả ảnh chụp lại và các trang khác nhau
  của cùng một đề. Luật gom đề và luật chọn test/val ghi ở `vi-ocr/corpus/groups.py` và `split.py`.
- Script đo. **Xong (22/09/2026):** `python -m evaluation.score`, cách dùng ở mục "Đo lỗi" của README.
  - Chuẩn hóa trước khi so, trong `evaluation/normalize.py`: NFC, và LaTeX theo token. Ký tự toán Unicode quy
    về lệnh LaTeX cùng hình.
  - Tính CER và WER, kèm khoảng tin cậy bootstrap theo đề.
  - **Tách riêng lỗi dấu** theo hai cách:
    - bỏ dấu cả hai phía rồi so lại (CER bỏ dấu);
    - phép dóng xếp từng chỗ sửa vào `tone`, `mark` hay `tone_mark`.
  - Công thức đo riêng ở lát `inline_math` và `equation`, bằng edit distance trên token LaTeX đã chuẩn hóa.
- Mốc khi chưa train: PaddleOCR (model latin), VietOCR, Tesseract `vie`, MinerU cloud (nhớ nó được lợi vì
  nhãn sinh ra từ nó), có thể thêm PaddleOCR-VL.
  - **MinerU cloud xong (22/09/2026)**, cùng với nhãn cũ. Hai lượt là `results/mineru.*` và
    `results/old_labels.*`.
  - **Nhận dạng công thức của PaddleOCR xong (23/09/2026)**: `results/paddle_formula.*`, chỉ lát
    `equation`. CER 23,57% so với 13,95% của MinerU, tức tệ hơn. Chi tiết ở mục "Đo lỗi" của README.
  - Các model còn lại để bước 5b.
- Thí nghiệm hình học trên cùng bộ ảnh: ảnh gốc, chỉ xoay, nắn phối cảnh 4 góc, nắn 4 góc rồi qua UVDoc.

Đầu ra: bảng mốc và phân loại lỗi (do ảnh méo, do chia vùng sai, hay do đọc sai chữ).

### Giai đoạn 1 — PaddleOCR rec (CTC)

- **Tự tạo nhãn theo dòng:**
  1. Phát hiện dòng bên trong `bbox` của block.
  2. Cho model sẵn có đọc thử từng dòng.
  3. Căn kết quả với các dòng của nhãn block bằng edit distance.
  4. Giữ những dòng khớp tốt, rồi kiểm nhanh bằng mắt.
- Bảng ký tự đủ chữ tiếng Việt. Thí nghiệm NFC (khoảng 134 chữ có dấu viết liền) so với NFD (chữ gốc cộng dấu
  rời): NFD cho bảng nhỏ hơn, nhưng dấu nằm chồng lên chữ nên CTC có thể khó căn vị trí.
- **Trần CER do bảng ký tự, đo 23/09/2026.** Ký tự nào không có trong bảng thì model không thể in ra, nên mỗi
  lượt xuất hiện tốn ít nhất một phép sửa. Đó là cận dưới của CER trước khi đọc sai chữ nào. Đếm trên đơn vị
  đã chuẩn hóa của 250 nhãn chốt, chỉ tính đơn vị một ký tự:

  | Bảng ký tự | `printed` (237 block) | `text` (135) | `inline_math` (73) |
  |---|---|---|---|
  | `ppocrv5_latin_dict.txt` | 8,66% | 9,54% | 8,81% |
  | `ppocrv6_dict.txt` (MinerU dùng) | 8,45% | 9,26% | 8,64% |
  | `ppocrv5_dict.txt` (model ch) | 10,16% | 11,49% | 9,98% |
  | `latin_dict.txt` (PP-OCRv3/v4) | 10,73% | 11,13% | 11,08% |
  | `vi_dict.txt` | 15,97% | 10,49% | 14,94% |

  Để so: CER thật ở lát `text` là 1,73% (nhãn cũ) và 1,63% (MinerU gốc). Nghĩa là **rec chữ của PaddleOCR khi
  chưa train không thể tới gần hai mốc đó**, và `lang="vi"` cũng không cứu được vì nó dùng chung model
  `latin` (`configs/rec/multi_language/generate_multi_language_configs.py` dòng 86). Đó là lý do bước 5b chưa
  chạy lượt rec chữ của PaddleOCR.

  `vi_dict.txt` 114 mục chỉ có chữ cái, không có số, dấu câu hay chữ hoa có dấu: đó là bảng để **tự train**,
  tức đúng việc của giai đoạn này. Cùng hiện tượng thấy lại ở lượt `paddle_formula`: chữ Việt bên trong công
  thức ra `v o i~m\&~` thay cho `với mỗi`, `\hat{n e u}` thay cho `nếu`.
- Dữ liệu tự tạo: render chữ tiếng Việt với nhiều font, rồi làm méo cho giống ảnh chụp (phối cảnh, bóng, mờ,
  nén JPEG).
- Trước khi train cả bộ, cố tình cho model học thuộc 100 dòng để chắc pipeline train chạy đúng.

### Giai đoạn 2 — PaddleOCR det (DB)

- Nhãn box dòng lấy từ giai đoạn 1, hoặc gán tay một phần bằng PPOCRLabel.
- Tập trung vào ảnh nghiêng và cong. Đo xem det tốt hơn thì rec tốt lên bao nhiêu.

### Giai đoạn 3 — VietOCR hoặc TrOCR

- Dùng đúng dữ liệu dòng của giai đoạn 1.
- So với CTC: tốc độ, lỗi dấu, và việc tự lặp hoặc bịa chữ.

### Giai đoạn 4 — VLM

- Dữ liệu hiện có hợp với giai đoạn này nhất: cặp (ảnh vùng cắt của block, text/LaTeX) dùng gần như trực tiếp,
  không cần căn dòng. Ảnh cắt có sẵn trong ZIP chỉ dành cho table, image và chart. Block chữ và công thức thì
  vi-ocr tự cắt từ `origin.pdf`. Bảng chưa được xuất ở v1.
- LoRA trên Kaggle hoặc Colab. Nhãn kế thừa lỗi của MinerU (mục 2.4), nên càng cần tập test sạch.
- Trộn thêm dữ liệu tài liệu thông thường để model không quên kiến thức cũ.

### Nguyên tắc chung

- Làm trọn từng giai đoạn ở quy mô nhỏ trước khi mở rộng.
- Mọi so sánh đều chạy trên cùng tập test đã khóa.
- Chỉ fine-tune, không train từ đầu.

---

## 5. Câu hỏi đang chờ

| # | Câu hỏi | Tình trạng |
|---|---|---|
| 1 | Ground truth có định dạng gì? | **Đã trả lời** (mục 2): hệ tọa độ `bbox` ở mục 2.4 ý 5, file gốc ở mục 2.1. Ảnh trang lấy từ `origin.pdf` |
| 2 | Quy mô dữ liệu? | Có số của bản xuất 06/08/2026 (99 đề, 119 trang). Còn: sau ngày đó DB có thêm bao nhiêu đề đã ký duyệt? Có xuất lại bằng `export_corpus` không? Đề mới từ bản xuất sau chỉ được vào train hoặc val, không đụng tập test đã khóa |
| 3 | Có chữ viết tay không? | **Có**: 34 block bị bỏ vì chữ tay, 23 block trong số đó thuộc loại được xuất. **Quy tắc tạm:** gắn cờ `handwriting`, không tính vào số block cần soát của test. Tập test còn một đề chép tay gần hết mà không mang cờ nào: `Giải tích hàm ứng dụng/Cuối kì (2023-2024).png`, 10/13 block là chữ tay. **Chốt 21/09/2026:** giữ nguyên chia tập, loại 10 block đó khi soát (lý do `handwriting`), vẫn soát 3 block chữ in. **Đổi 22/09/2026:** không loại, chép chữ tay làm nhãn như chữ in cho cả 13 block (quy ước 7 trong `docs/labeling.md`: chữ tay là nội dung đề thì ghi, chữ tay không thuộc đề thì loại); bước 5 báo riêng CER của đề này. **Soát xong 22/09/2026:** chữ tay thí sinh không tách được bằng khung thì người soát quyết từng block. Có 10 block bị loại, 5 block ghi cả chữ tay vào nhãn, và 3 block có chữ tay nhỏ trong khung mà nhãn không ghi (danh sách ở quy ước 7). Còn: đánh dấu chữ tay ở cấp đề cho train, và loại hẳn khỏi phạm vi hay làm riêng? |
| 4 | Đặt code dự án ở đâu? | **Đã trả lời:** `vi-ocr/` trong repo này (`corpus/`, `evaluation/`, `train/`), không import từ `src/`. Mọi việc làm trên một worktree duy nhất `F:\.my_work\somethink-vi-ocr`, nhánh `vi-ocr`. Dữ liệu sinh ra ở `vi-ocr/data/` (gitignore) |
| 5 | Dùng được Kaggle/Colab cho giai đoạn 4 không? | Chưa trả lời. Nếu dùng: để dataset ở chế độ private, và bỏ email người duyệt ở cả 3 chỗ (mục 2.2) trong `corpus.json` trước khi tải lên. File do vi-ocr xuất ra không có email |
| 6 | Ai làm sạch nhãn, và làm bao nhiêu? | **Đã trả lời:** soát tay toàn bộ tập test (15 đề, 266 block được xuất; chữ tay theo quy ước 7: đề `9ed996c60296` soát cả 13 block, 7 block mang cờ `handwriting` ở hai đề `c36b8af7c8df` và `49cc0504f38b` xem từng block lúc đề xuất); Claude đề xuất bản sửa, người dùng chốt trong công cụ soát. Nhãn đã soát lưu ở `vi-ocr/gold/test.jsonl`, trong git. Train và val chỉ dùng cờ tự động. **Xong 22/09/2026:** 266/266 quyết định (250 chốt, 16 loại) |
| 7 | Block công thức (219 block) xử lý thế nào ở giai đoạn 1–3? | Cờ `inline_math` đánh dấu 412 block chữ có công thức lẫn trong dòng. **Đo riêng (22/09/2026):** script đo báo lát `inline_math` (73 block test) và `equation` (29 block test) tách khỏi lát `text` (135 block). Model chỉ đọc chữ (Tesseract, PaddleOCR, VietOCR) thì so ở lát `text`. Còn: có đưa block công thức vào dữ liệu train của giai đoạn 1–3 không? |

---

## 6. Việc tiếp theo

1. **Xong.** Trả lời các câu 1, 4 và 6 ở mục 5.
2. **Xong.** Viết script đọc `corpus.json`, dựng văn bản hiệu lực, xuất cặp (ảnh vùng cắt, text) dạng jsonl:
   `vi-ocr/corpus/` (`split`, `build`, `preview`).
3. **Xong.** Đối chiếu hệ tọa độ `bbox` với ảnh trang (mục 2.4 ý 5).
4. **Xong (22/09/2026).** Quét nhãn nhiễu tự động và chọn tập test: cờ nằm trong `blocks.jsonl`, tập test đã khóa
   trong `corpus/splits.json`. Phần code của việc sửa tay xong ngày 21/09/2026:
   - Công cụ soát `python -m review.serve`, sửa được cả khung khi `bbox` cắt mất chữ. Cách dùng ở README.
   - Nhãn đã soát lưu ở `vi-ocr/gold/test.jsonl` (trong git, ngoài `data/` vì `build --overwrite` xóa sạch
     `data/corpus/v1/`). Đề xuất của Claude nằm ở `gold/proposals.jsonl`. Build áp nhãn đã soát vào các trường
     `gold_*` của `blocks.jsonl`.
   - Kiểm âm tiết tiếng Việt: cờ `invalid_syllable` (mục 2.4).
   - Quy ước ghi nhãn: `vi-ocr/docs/labeling.md`. Nhãn xuống dòng đúng như ảnh.

   Soát tay xong ngày 22/09/2026, đủ 266/266 quyết định. Số liệu nằm ở mục "Soát tay tập test" của README.
   - Claude đề xuất nhãn cho 10 đề, 5 đề còn lại chốt thẳng từ nhãn cũ.
   - Build áp đủ 250 nhãn chốt, 16 block loại, 21 khung sửa. Không có quyết định nào lỗi thời. Build chạy hai
     lần ra giống hệt từng byte.
   - Chỉ còn một nhãn chốt bị bắt âm tiết: `mêtríc` ở đề chép tay, đúng như chữ viết.
5. **Xong 5a (22/09/2026).** Script đo lỗi (tách riêng lỗi dấu) và hai mốc có sẵn.
   - Code nằm ở `vi-ocr/evaluation/`; cách dùng, bảng lát cắt và bảng mốc nằm ở mục "Đo lỗi" của README.
   - CER được báo theo từng loại nguồn (ảnh chụp, scan) bên cạnh con số chung.
   - Đề chép tay `9ed996c60296` được báo riêng. Đề in được báo cả khi có lẫn khi không có 8 block chứa chữ tay
     thí sinh.
   - Chuẩn hóa ở `evaluation/normalize.py`, bản v2. Có một ngoại lệ đã duyệt với nguyên tắc "cùng một hình":
     dấu cách giữa công thức và dấu câu.
   - Nhãn cũ sai 1,96% đơn vị ở đề in, 1,39% ở block giữ khung (mục 2.4).
   - MinerU gốc sai 2,49% ở đề in. Ở lát `equation`, MinerU gốc sai 13,95%, vì nó đọc cả chữ tay bài làm vào
     công thức.
6. Bước 5b: chạy từng model khi chưa train, mỗi model bàn riêng một lượt.
   - Các model: Tesseract `vie`, PaddleOCR, VietOCR (cần bộ tìm dòng), PaddleOCR-VL.
   - Mỗi model có một adapter. Adapter ghi `results/<run>.jsonl` và `.meta.json`, và tự bóc markdown riêng của
     model đó. Sau đó chấm bằng `python -m evaluation.score mineru <run>`, để in thêm hiệu CER so với MinerU.
   - Model chỉ đọc chữ thì so ở lát `text`. Lát công thức chỉ có nghĩa với MinerU, model nhận dạng công thức
     và các VLM.
   - **Lượt đầu xong (23/09/2026): `paddle_formula`**, nhận dạng công thức của PaddleOCR ở lát `equation`.
     Adapter ở `adapters/paddle_formula.py`, chạy bằng `.venv-paddle`, chấm bằng `--only equation`. Số và
     nhận xét ở mục "Đo lỗi" của README.
   - Lượt rec chữ của PaddleOCR **cố ý chưa chạy**: trần CER do bảng ký tự là 9,54% ở lát `text`, trong khi
     hai mốc đã ở 1,6–1,7% (xem giai đoạn 1). Còn lại: Tesseract `vie`, VietOCR, PaddleOCR-VL.

---

## 7. Môi trường

- GPU: NVIDIA RTX 3050 Laptop 6GB, driver 560.94.
- Máy có hai bản Python:
  - 3.9: bản mặc định trong PATH, cũng là `.venv` của Somethink.
  - 3.13: `C:\Users\ADMIN\AppData\Local\Programs\Python\Python313`. `vi-ocr/.venv` tạo từ bản này, vì code cần
    `tomllib`.

  Chỉ `.venv` của Somethink có torch (2.8.0 bản CPU, không chạy được GPU). Môi trường train chốt ở từng giai
  đoạn, vì Paddle có thể đòi phiên bản Python khác.
- `vi-ocr/.venv-paddle`: môi trường riêng cho adapter PaddleOCR, cũng tạo từ Python 3.13. Ghim ở
  `requirements-paddle.txt`: `paddlepaddle 3.3.1` bản CPU, `paddleocr 3.7.0`, `paddlex[ocr] 3.7.2`. Thiếu
  nhóm `[ocr]` thì pipeline nhận dạng công thức không dựng được. Tách khỏi `.venv` vì `paddleocr` ghim
  `numpy` và kéo theo opencv, pandas, còn `.venv` phải giữ sạch để chấm điểm. Model tải về
  `C:\Users\ADMIN\.paddlex\official_models`, ngoài repo.
- PaddlePaddle bản GPU trên Windows phải khớp phiên bản CUDA. Nếu vướng, WSL2 thường dễ cài hơn.

---

## 8. Tài liệu tham khảo

- `vi-ocr/README.md`: cài đặt, lệnh chạy và ý nghĩa các trường trong file xuất.
- `src/backend/app/blocks.py`: `block_item` và `effective_items`, nguồn của luật chọn nhãn.
- `docs/RAG.md`: mục 4 (OCR bằng MinerU, duyệt, chunk), mục 7 (bảng dữ liệu, `export_corpus`,
  `import_corpus`).
- Repo MinerU (`F:\.my_work\MinerU`):
  - `mineru/model/utils/pytorchocr/utils/resources/dict/ppocrv6_dict.txt`: bảng ký tự thiếu chữ tiếng Việt.
  - `mineru/utils/ocr_language.py`: `latin` và `en` dùng chung model `ch`.
  - `mineru/backend/hybrid/hybrid_analyze.py`: luồng cắt vùng đưa vào VLM (`_build_medium_vlm_layout_blocks`).
  - `mineru/model/utils/pytorchocr/postprocess/db_postprocess.py`: det trả về box xoay.
- [PP-DocLayoutV3](https://huggingface.co/PaddlePaddle/PP-DocLayoutV3): model layout trả về đa giác cho trang
  nghiêng hoặc cong.
- [PaddleOCR-VL-1.5](https://arxiv.org/pdf/2601.21957): VLM 0.9B dùng PP-DocLayoutV3.
- [VietOCR](https://github.com/pbcquoc/vietocr): nhận dạng dòng tiếng Việt kiểu seq2seq.
