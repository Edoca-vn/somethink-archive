# vi-ocr: thí nghiệm fine-tune OCR tiếng Việt

Đây là dự án học. Mục tiêu là fine-tune các mô hình OCR trên đề thi chụp ảnh và scan trong bản xuất của Somethink, rồi đo xem kết quả có vượt MinerU không.

Dự án độc lập với hệ thống Somethink. Nó không import gì từ `src/` và chỉ đọc bản xuất (`corpus.json` và `mineru_zips.tgz`). Lộ trình, bối cảnh và các câu hỏi còn mở nằm ở [docs/handover.md](docs/handover.md).

## Luật

- **Chỉ đọc bản xuất.** Không đụng DB hay file của Somethink. OCR lại một tài liệu sẽ làm mất hiệu lực mọi quyết định duyệt của tài liệu đó.
- **Không đưa email ra ngoài.** Email người duyệt nằm ở 3 chỗ trong `corpus.json`:
  - `content.reviewed_by_email`
  - `reviews[].reviewed_by_email`
  - `inserts[].created_by_email`

  Code ở đây không bao giờ chép các trường đó ra file. Muốn tải `corpus.json` lên Kaggle hoặc Colab thì phải bỏ cả 3 trường trước, và để dataset ở chế độ private.
- **Tập test đã khóa thì không chia lại.**
- **Không `git worktree remove` worktree này khi chưa sao lưu `vi-ocr/data/` và commit `gold/`.** Dữ liệu sinh ra (ảnh cắt, ảnh trang) nằm ở `data/` và bị gitignore. Nhãn soát tay nằm ở `gold/`, có trong git, nhưng phần soát chưa commit chỉ có trong worktree. Gỡ worktree là mất hết.

## Cài đặt

Cần Python 3.11 trở lên, vì code dùng `tomllib`. Máy hiện dùng bản 3.13. Chạy trong PowerShell:

```powershell
cd F:\.my_work\somethink-vi-ocr\vi-ocr
& "C:\Users\ADMIN\AppData\Local\Programs\Python\Python313\python.exe" -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy config.example.toml config.toml
.venv\Scripts\python -m pytest
```

`config.toml` trỏ về `corpus.json` và `mineru_zips.tgz` ở checkout chính (`F:/.my_work/somethink/`), vì worktree này không có hai file đó. Mọi lệnh bên dưới chạy từ thư mục `vi-ocr/`.

**Môi trường riêng cho adapter PaddleOCR.** `paddleocr` kéo theo `paddlex`, opencv, pandas và ghim
`numpy`, nên nó nằm ở một venv khác, `.venv-paddle`. `.venv` chỉ để dựng dữ liệu, soát và chấm điểm.

```powershell
& "C:\Users\ADMIN\AppData\Local\Programs\Python\Python313\python.exe" -m venv .venv-paddle
.venv-paddle\Scripts\python -m pip install -r requirements-paddle.txt
```

Bản CPU. Model tự tải về `C:\Users\ADMIN\.paddlex\official_models` lần chạy đầu, nằm ngoài repo.

## Chia tập

```powershell
.venv\Scripts\python -m corpus.split
```

Lần chạy đầu tính chia tập rồi ghi `corpus/splits.json`, file này commit vào git. Các lần sau lệnh chỉ in thành phần của bản đã khóa, không ghi lại. `--force` chia lại từ đầu. **Cấm dùng `--force` khi đã bắt đầu soát tay tập test**, vì nhãn đã soát gắn với các đề nằm trong test.

- Đề được gom thành nhóm (cùng đề chụp nhiều lần, bản "(1)"...), rồi chia theo nhóm, để không đề nào nằm ở hai tập.
- Test và val chỉ lấy ảnh chụp và PDF scan. Ngân sách block chia 80% cho ảnh chụp và 20% cho scan, bằng tỉ lệ trong corpus, và xoay vòng qua các môn. Chi tiết ở docstring của `corpus/split.py`.
- Đề trùng từng byte chỉ giữ một bản. Bản bị loại ghi trong mục `excluded`.

Bản khóa ngày 21/09/2026 (seed 2026):

| Tập | Số đề | Block cần soát |
|---|---|---|
| test | 15 | 259 |
| val | 14 | 225 |
| train | 69 | |

## Xuất ảnh cắt

```powershell
.venv\Scripts\python -m corpus.build
```

Lệnh ghi vào `data/corpus/v1/`, tổng khoảng 110 MB, chạy mất khoảng 20 giây:

- `crops/<doc_key>/p<trang>_b<block>.png`: ảnh cắt của từng block, giữ đúng độ phân giải gốc, nới thêm 3 pt mỗi phía.
- `pages/<doc_key>/p<trang>.png`: ảnh cả trang, chỉ lưu cho đề test (17 trang). Công cụ soát cần nó.
- `blocks.jsonl`: mỗi dòng một block, gồm các trường chính:
  - `label` là nhãn, `label_source` cho biết nhãn từ đâu:
    - `mineru`: chưa ai soát.
    - `admin_replace`: admin đã gõ lại.
    - `admin_keep`: admin đã xem và giữ nguyên.
    - `mineru_removed`: admin bỏ khỏi RAG. Lý do bỏ nằm ở `remove_reason`.
  - `flags` là các cờ nhiễu (xem `corpus/flags.py`). Có cờ không có nghĩa là nhãn chắc chắn sai.
  - `bbox_px` là khung gốc, `crop_box_px` là khung đã nới. Muốn cắt sát hơn thì trừ phần nới đi.
  - Riêng tập test có thêm nhãn soát tay, lấy từ `gold/test.jsonl` (xem mục "Soát tay tập test"). Ngoài test, các trường này là null.
    - `gold_status`: `confirmed` (đã chốt), `excluded` (đã loại), `pending` (chưa soát, hoặc đang cần xem lại), `stale` (quyết định lập trên bản OCR khác, không áp).
    - `gold_label` là nhãn đã chốt, `gold_exclude_reason` là lý do loại.
    - `gold_bbox` là khung sửa tay (thang 0–1000), null nếu giữ khung MinerU. Có khung sửa thì ảnh cắt, `bbox_px` và `crop_box_px` theo khung đó, còn `bbox` vẫn là khung MinerU.
- `docs.jsonl`: mỗi dòng một đề, gồm DPI, kích thước và ảnh (`image`, chỉ đề test có) của từng trang.
- `build_info.json`: sha256 của đầu vào (kể cả `gold/test.jsonl`), tham số, phiên bản thư viện, git commit và số đếm.

`--overwrite` **xóa sạch** `data/corpus/v1/` rồi dựng lại. Đừng để thứ gì khác trong thư mục đó. Nhãn soát tay nằm ở `gold/`, ngoài thư mục này.

## Soi bằng mắt

```powershell
.venv\Scripts\python -m corpus.preview
.venv\Scripts\python -m corpus.preview --split all --flag rewritten --n 0
```

Lệnh ghi `data/corpus/v1/preview.html`, mở bằng trình duyệt để xem. Mặc định lấy 40 block ngẫu nhiên của tập test. Lọc được bằng `--split`, `--flag`, `--doc` và `--block`.

## Soát tay tập test

Nhãn của tập test phải sạch từng ký tự trước khi đo (xem mục 0 của handover). Claude đề xuất nhãn, người dùng soát và chốt trong công cụ. Quy ước ghi nhãn ở [docs/labeling.md](docs/labeling.md).

```powershell
.venv\Scripts\python -m review.serve
```

Rồi mở http://127.0.0.1:8765 bằng trình duyệt. Server chỉ nghe trên máy này, `Ctrl+C` để dừng. Cần bản build có ảnh trang (`python -m corpus.build --overwrite`).

- Mỗi màn hình một block, theo thứ tự đọc. Trên cùng là ảnh cắt, phóng to tối đa 4 lần. Ô nhãn điền sẵn đề xuất của Claude; block chưa có đề xuất thì điền nhãn cũ.
- Bên phải là ba bảng kiểm tra, cập nhật ngay khi gõ:
  - chỗ khác nhãn cũ, không tính xuống dòng và dấu cách;
  - âm tiết sai và chữ lạ;
  - xem trước công thức. KaTeX tải từ CDN jsdelivr nên cần mạng.
- Dưới cùng là trang đề quanh block. Khung đỏ là bbox, khung xanh nét đứt là vùng cắt (bbox nới 3 pt), khung xám là các block khác.
  - Kéo cạnh khung đỏ, hoặc sửa bốn ô số (thang 0–1000), để đổi khung. Ảnh cắt cập nhật theo.
  - `Khung MinerU` trả lại khung gốc. `Cả trang` chuyển sang xem cả trang.
- Các nút:
  - `Chốt` (`Ctrl+Enter`): lưu nhãn trong ô.
  - `Loại`: chọn lý do trước. Lý do `khác` bắt buộc có ghi chú.
  - `Cần xem lại`: lưu bản đang sửa để xem sau. Ghi câu hỏi cho Claude vào ô ghi chú.
  - Bấm xong, công cụ tự chuyển tới block chưa làm kế tiếp. `Alt+←` / `Alt+→` để lùi hoặc tiến.
- Chuyển block khi còn bản sửa chưa lưu thì công cụ cảnh báo, bấm lần nữa mới bỏ bản sửa.

Mỗi lần bấm, công cụ ghi ngay vào `gold/test.jsonl`. Thư mục `gold/` có hai file, đều commit vào git vì nhãn soát tay không dựng lại được:

| File | Ai ghi | Nội dung |
|---|---|---|
| `proposals.jsonl` | Claude, qua `python -m review.proposals import` | nhãn đề xuất, hoặc đề xuất loại kèm lý do |
| `test.jsonl` | công cụ soát | quyết định của người dùng: nhãn đã chốt hoặc lý do loại, khung, ghi chú |

Soát xong một buổi thì commit `gold/test.jsonl`. Muốn thử công cụ mà không đụng file thật thì thêm `--gold` trỏ ra file khác.

**Kết quả (22/09/2026):** đủ 266/266 quyết định.

- 250 block chốt (ảnh chụp 199, scan 51) và 16 block loại (`handwriting` 10, `other` 6). 21 block được sửa khung.
- 153 block có đề xuất của Claude. 5 đề chốt thẳng từ nhãn cũ, không qua đề xuất.
- Nhãn chốt khác nhãn cũ ở 127/250 block. Phép so bỏ qua khoảng trắng, nhưng vẫn tính cả chỗ chỉ đổi cách viết công thức.
- Sau chuẩn hóa, nhãn cũ sai 1,96% đơn vị ở đề in và 1,39% ở các block giữ khung (xem mục "Đo lỗi").

Lệnh cho phần đề xuất (Claude dùng):

```powershell
.venv\Scripts\python -m review.proposals template --doc bf1acc634502   # khung trống theo thứ tự đọc
.venv\Scripts\python -m review.proposals import de_xuat.txt            # nạp đề xuất
.venv\Scripts\python -m review.proposals compare --doc bf1acc634502    # chỗ đề xuất khác nhãn cũ
```

## Đo lỗi

```powershell
.venv\Scripts\python -m evaluation.baselines                                 # ghi hai mốc có sẵn
.venv\Scripts\python -m evaluation.score old_labels mineru                   # chấm, lượt sau so với lượt đầu
.venv\Scripts\python -m evaluation.score old_labels --explain 49cc0504f38b:0:4  # soi một block
```

Chấm trên 250 block test đã chốt của bản build (`--build`, mặc định `v1`). Nếu `gold/test.jsonl` đã đổi mà chưa dựng lại build, lệnh dừng và nhắc chạy `corpus.build --overwrite`.

**Một lượt chạy** gồm ba file trong `results/`, đều commit vào git:

- `<run>.jsonl`: mỗi dòng `{"id": ..., "text": ...}`, giữ nguyên đầu ra của model. Phần markdown riêng của từng model (`**`, `#`, bảng HTML) do adapter của model đó bóc.
  - Block thiếu thì tính là chuỗi rỗng, kèm cảnh báo.
  - Id không phải block test, hoặc id trùng, thì lệnh dừng.
  - Id của block đã loại thì bỏ qua.
- `<run>.meta.json`: model, cách chạy, bản build.
- `<run>.score.json`: do `evaluation.score` ghi. Có số của từng lát cắt và từng block (không chép chuỗi), sha256 của dự đoán và của gold, `NORMALIZE_VERSION`, và commit của code đo.
  - Commit đó là **commit cuối chạm vào `evaluation/`, `corpus/` hay `review/`**, chứ không phải `HEAD`. Nhờ vậy một commit tài liệu không làm đổi file kết quả, và chấm lại khi code đo không đổi thì ra đúng từng byte cũ. `dirty` báo ba thư mục đó đang sửa dở.

**Lượt chạy chỉ phủ một phần tập test.** Có model cố ý chỉ đọc được một loại block: model nhận dạng công thức không có gì để nói về một block chữ. Chấm lượt đó bằng `--only <lát cắt>`:

```powershell
.venv\Scripts\python -m evaluation.score mineru paddle_formula --only equation
```

Bộ chấm lọc tập chốt còn đúng lát đó rồi mới chấm, nên `missing` chỉ đếm trong lát, bảng in một dòng, và báo cáo ghi vào `results/<run>.<lát cắt>.score.json` chứ không đè `<run>.score.json` đầy đủ của lượt đó. Không có cờ thì `score.json` giữ nguyên hình dạng cũ, không có trường `only`.

**Chuẩn hóa.** Nhãn chốt và kết quả đi qua cùng một hàm, `evaluation/normalize.py`. Danh sách luật đầy đủ nằm ở docstring của file đó; bản hiện tại là v2.

- Đơn vị so: mỗi chữ (NFC) là một đơn vị, dấu cách là một đơn vị, mỗi token LaTeX là một đơn vị. Ký tự toán Unicode quy về đơn vị của lệnh LaTeX cùng hình, nên `x²` bằng `$x^{2}$`.
- Nguyên tắc: hai cách viết cho ra cùng một hình thì phải cho ra cùng danh sách đơn vị. Luật mới chỉ được thêm khi đạt nguyên tắc này, và mỗi lần đổi luật thì tăng `NORMALIZE_VERSION`.
- Ngoại lệ duy nhất: dấu cách giữa công thức và dấu câu đứng sau (`$x$ .` = `$x$.`), và giữa `(` với công thức (`( $x$ )` = `($x$)`). MinerU luôn đệm dấu cách ở những chỗ này, và chính nhãn chốt cũng không nhất quán.
- Không có luật cho trường hợp cùng một công thức, một bên viết bằng chữ có dấu cách (`x ∈ A`), bên kia viết bằng LaTeX (`$x \in A$`, dấu cách bị bỏ). Muốn gộp hai cách này thì phải đoán đoạn chữ nào là toán. Chỗ lệch này nằm ở cột `space`.

**Số đo:**

- CER bằng tổng số sửa chia tổng số đơn vị của nhãn chốt, cộng dồn trên cả lát cắt.
- CER bỏ dấu: bỏ mọi dấu và đổi đ thành d ở cả hai phía, rồi so lại.
- WER: từ là chuỗi đơn vị liền nhau không có dấu cách, nên một công thức tính là một từ.
- Mỗi chỗ sửa được xếp vào một loại, dựa trên phép dóng:

  | Loại | Nghĩa |
  |---|---|
  | `tone` | chỉ sai thanh |
  | `mark` | chỉ sai mũ hoặc móc (ă â ê ô ơ ư đ) |
  | `tone_mark` | sai cả hai |
  | `letter` | sai chữ khác |
  | `space` | thừa hoặc thiếu dấu cách |
  | `insert`, `delete` | thừa hoặc thiếu đơn vị khác |

- Khoảng tin cậy 95%: bootstrap theo đề, 2.000 lượt, seed 2026. Lát cắt dưới 5 đề thì không in khoảng. Khi so hai lượt, cả hai dùng chung mẫu đề (ghép cặp).

**Lát cắt:**

| Lát cắt | Gồm |
|---|---|
| `all` | cả 250 block |
| `printed` | trừ đề chép tay `9ed996c60296` |
| `printed_no_hw8` | trừ thêm 8 block có chữ tay thí sinh (quy ước 7) |
| `text`, `text_photo`, `text_scan` | đề in, chữ thuần; chia theo ảnh chụp và scan |
| `inline_math` | đề in, block chữ có công thức hoặc ký tự toán Unicode |
| `equation` | đề in, block công thức |
| `handwritten_exam` | đề chép tay |
| `hw8` | 8 block có chữ tay thí sinh |
| `box_kept`, `box_kept_proposal`, `box_kept_direct` | đề in, không sửa khung khi soát; chia theo cách soát (qua đề xuất hay chốt thẳng) |

`box_kept` dùng để đo độ nhiễu của nhãn cũ. Ở block sửa khung, nhãn cũ ứng với khung MinerU nên thừa hoặc thiếu cả cụm chữ.

**Mốc (chuẩn hóa v2, 22/09/2026).** Có hai lượt:

- `old_labels`: nhãn train cũ, tức chữ MinerU sau khi admin Somethink sửa.
- `mineru`: chữ MinerU gốc, trước khi admin sửa.

| Lát cắt | Block | Nhãn cũ: CER [95%] | Nhãn cũ: bỏ dấu | MinerU gốc: CER [95%] | MinerU gốc: bỏ dấu |
|---|---|---|---|---|---|
| `all` | 250 | 3,53% [1,43–7,18] | 2,19% | 3,74% [1,72–6,76] | 2,34% |
| `printed` | 237 | 1,96% [1,29–2,63] | 0,98% | 2,49% [1,48–3,75] | 1,44% |
| `printed_no_hw8` | 229 | 1,75% [1,18–2,50] | 0,76% | 2,24% [1,54–3,08] | 1,19% |
| `text` | 135 | 1,73% [0,95–2,86] | 0,50% | 1,63% [1,14–2,05] | 0,35% |
| `inline_math` | 73 | 1,99% [1,04–3,37] | 1,21% | 1,84% [1,02–3,00] | 1,01% |
| `equation` | 29 | 3,62% [0,00–7,00] | 3,27% | 13,95% [1,70–27,86] | 13,42% |
| `handwritten_exam` | 13 | 31,54% | 23,80% | 26,15% | 18,32% |
| `box_kept` | 216 | 1,39% [1,00–1,77] | 0,41% | 1,76% [1,14–2,37] | 0,75% |

Nhận xét:

- **Nhãn cũ nhiễu 1,39% ở `box_kept`.** Bỏ dấu thì còn 0,41%, tức khoảng 70% lỗi là lỗi dấu (tính cả dấu kiểu pinyin `ā ǎ ǒ`).
  - Phần còn lại chủ yếu là chữ sai hẳn, ví dụ `fairness basis` thay cho `hàm hai biến h ∈` (đề `94513dfe518a` block 15).
  - Và công thức thiếu một đoạn: đề `d83b0bfd2309` block 6 thiếu 20 đơn vị.
- **MinerU gốc so với nhãn cũ:**
  - Ở `printed`, hiệu CER là +0,53% [−0,28; +1,75].
  - Riêng ở `equation`, hiệu là +10,33% [0,00; +23,68]. Lý do: MinerU đọc cả chữ tay bài làm vào công thức, và admin đã xóa đoạn đó khi sửa.
  - Ở `text` và `inline_math`, hai lượt gần như bằng nhau.
- **Khoảng tin cậy rộng,** vì chỉ có 14 đề in. Ở lát `printed`, khoảng ghép cặp của hiệu +0,53% vẫn chứa 0, nên chưa nói được lượt nào hơn.

### Lượt chạy model chưa train (bước 5b)

Mỗi model có một adapter trong `adapters/`. Adapter chạy bằng `.venv-paddle`, chấm điểm vẫn chạy bằng `.venv`.

**`paddle_formula` — nhận dạng công thức của PaddleOCR (23/09/2026).**

```powershell
.venv-paddle\Scripts\python -m adapters.paddle_formula
.venv\Scripts\python -m evaluation.score mineru paddle_formula --only equation
```

`PP-FormulaNet_plus-M`, CPU, `paddleocr 3.7.0` / `paddlepaddle 3.3.1` / `paddlex 3.7.2`. Pipeline tắt phát hiện bố cục, đoán chiều xoay và nắn ảnh: ảnh cắt đã là một công thức đơn và đã thẳng. Model trả LaTeX trần, adapter bọc lại thành `$$…$$`, vì không bọc thì phần chuẩn hóa đọc LaTeX thành chữ thường. Chạy ba lần ra file giống hệt từng byte.

Lượt này cố ý chỉ phủ lát `equation` (29 block, 11 đề, 1.133 đơn vị), nên chấm bằng `--only equation`.

| Lát cắt | Block | MinerU gốc: CER [95%] | `paddle_formula`: CER [95%] | Hiệu ghép cặp |
|---|---|---|---|---|
| `equation` | 29 | 13,95% [1,70–27,86] | 23,57% [13,08–39,63] | +9,62% [−7,62; +29,01] |

**Paddle tệ hơn MinerU ở đây,** dù khoảng ghép cặp vẫn chứa 0 nên với 11 đề chưa kết luận chắc được. Ba nguồn lỗi:

- **Cách viết LaTeX khác, đọc thì đúng.** Model bọc `{…}` quanh từng ô của `array`, viết `\mathrm{m a x}` thay `\max`, dùng `bmatrix` thay `\left[\begin{array}{…}`. Đề 10 Tối ưu hóa block 6 sai 47/124 đơn vị gần như chỉ vì chuyện này. Đó là lý do cột `insert` lên 180, MinerU chỉ 96.
  - Đo thử: bỏ hết token chỉ là khung (`{`, `}`, `&`, `\\`, `\left`, `\begin{…}`, `\quad`…) ở cả hai phía rồi chấm lại thì MinerU còn 10,60% và `paddle_formula` còn 14,06%, tức **hiệu tụt từ +9,62% xuống +3,46%**. Khoảng hai phần ba khoảng cách là cách viết, không phải đọc sai. Đây chỉ là phép chẩn đoán, **không** phải luật chuẩn hóa mới.
- **Chữ Việt trong công thức hỏng hẳn,** đúng như trần bảng ký tự đã đo: `với mỗi` → `v o i~m\&~`, `nếu` → `\hat{n e u}`, `với mọi` → `v6i~mol`, `và` → `via`. 4/29 block dính.
- **Bịa hẳn ở vài block.** Đề 7 Nhập môn PTDL block 19 có nhãn 11 đơn vị `\mu_n = \mu_{n-1}` mà model trả một biểu thức dài gấp bốn; đề 13 ĐSTT CK block 10 ra cả chữ Hán `取值`; đề 12 Điều khiển tối ưu block 9 đọc thêm cả chữ tay bài làm bên dưới, đúng kiểu lỗi của MinerU.

Một chỗ lệch **có lợi** cho `paddle_formula`: ảnh cắt lấy theo khung đã sửa khi soát, mà 4/29 block có sửa khung (đề 8 PTVP, block 2, 5, 8 và 11), còn `old_labels` và `mineru` thì ứng với khung MinerU. 25 block còn lại hai bên cùng khung.

## Cấu trúc

```
corpus/       đọc bản xuất, nhãn theo block, chia tập, xuất ảnh cắt
review/       công cụ soát tay tập test và lệnh nạp đề xuất
gold/         nhãn đề xuất và nhãn đã soát của tập test (commit vào git)
evaluation/   chuẩn hóa, đo CER/WER, chấm lượt chạy và hai mốc có sẵn
adapters/     adapter của từng model ngoài, ghi results/<run>.jsonl (chạy bằng .venv-paddle)
results/      dự đoán, meta và điểm của từng lượt chạy (commit vào git)
train/        (giai đoạn 1 trở đi) fine-tune
tests/        test cho các hàm thuần và server soát
docs/         handover, quy ước ghi nhãn
data/         dữ liệu sinh ra (gitignore)
```
