# Đo chất lượng RAG (các làn `eval`)

Thư mục này đo cả truy hồi, viết lại câu hỏi và tầng sinh. Câu *"đường ống có chạy không"* vẫn là
việc của `src/backend/tests/` — test và eval cố ý tách làn.

| | `test` | eval truy hồi | eval tầng sinh | eval `IsSup` |
|---|---|---|---|---|
| Dữ liệu | DB trắng + migration | corpus thật | **37 ca + context đóng băng** | **câu trả lời THẬT trong `chat_answers`** |
| Đo | đường ống | xếp hạng | câu trả lời + citation đúng đích | citation precision |
| Chi phí | 0 | 0 sau khi đóng băng vector | **Gemini generator + judge, dùng quota API** | **judge, dùng quota API** |
| Mặc định | gác cổng | chỉ báo cáo | chỉ báo cáo; `--gate` mới chặn | chỉ báo cáo, **không có cổng** |
| Chạy ở | `docker-compose.test.yml` | container `backend` dev | container `backend` dev, không chạy CI | container `backend` dev, không chạy CI |

Vì sao eval truy hồi **không** mặc định gác cổng: chất lượng truy hồi là điểm số, không phải đúng/sai. Hôm nay
thêm 20 đề thì MRR đổi mà chẳng ai làm sai gì. Một cổng CI đỏ vì MRR tụt 0.82 → 0.81 sẽ bị bỏ
qua sau hai tuần, rồi kéo cả bộ test mất uy tín.

## Chạy

```bash
# MIỄN PHÍ, tất định — chạy bao nhiêu lần cũng được
docker compose exec backend python -m evals.run
docker compose exec backend python -m evals.run --chi-tiet

# TỐN TIỀN API — chỉ khi đổi mô hình embedding hoặc sửa chữ trong `query` của một ca
docker compose exec backend python -m evals.embed

# TỐN TIỀN API — bước hiểu câu hỏi tiếp; chạy khi sửa SYSTEM_PROMPT của app/query_rewrite.py
docker compose exec backend python -m evals.run_rewrite --chi-tiet

# MIỄN PHÍ — phân bố điểm tương đồng, để chọn ngưỡng cho cổng liên quan
docker compose exec backend python -m evals.scores
docker compose exec backend python -m evals.scores --tham-do   # TỐN TIỀN (~6 lượt embed)
```

Lần đầu bắt buộc chạy `embed` trước, `run` sẽ từ chối nếu thiếu `vectors.json`.

## `run_generation` — eval tầng sinh bằng frozen context + LLM-judge

Đây là làn **generation-only**: mỗi ca mang sẵn toàn bộ context theo thứ tự cố định, formatter production dựng
khối nguồn rồi gọi thẳng `answering.stream_answer()`. Làn này **không chạy retrieval, rewrite hay DB**, nên khi
đổi prompt, model, `thinking_budget` hoặc `MAX_OUTPUT_TOKENS`, chênh lệch đo được thuộc tầng sinh thay vì bị
nhiễu bởi kết quả tìm kiếm.

Bộ golden v1 có **37 ca**, `approved` từ 13/08/2026: 8 single-source, **7 multi-source**, 5 bẫy citation đúng
dải nhưng sai đích, 5 không có context, 4 chỉ trả lời được một phần, 4 follow-up và 4 ca stress. Duyệt nghĩa là
đã có người đọc lại từng context, đáp án tham chiếu, ý bắt buộc/cấm và `supported_by` — thêm hay sửa ca sau mốc
này là đổi `dataset.hash`, tức baseline cũ hết so được, phải chốt lại.

`supported_by` dùng key ổn định và **cho phép nhiều nguồn cùng chứng minh một ý**; số `[^n]` chỉ sinh từ thứ tự
context lúc chạy. Khả năng "nhiều nguồn cùng đỡ một claim" nằm trong schema từ đầu nhưng mãi tới ca thứ 37 mới
có ca dùng tới — và đó chính là ca mà `evidence_usage` cần để đo được cái gì.

### Cấu hình và chạy

Generator dùng `gemini-2.5-flash`; judge mặc định dùng stable `gemini-3.5-flash` và tái sử dụng cùng
`GEMINI_API_KEY`. Model judge mới hơn model sinh, hỗ trợ Structured Outputs/Thinking và có Standard Free
Tier. Tuy nhiên runner không thể biết project đang ở Free hay Paid Tier: muốn không phát sinh phí mới, hãy
xác nhận project của key vẫn ở Free Tier trong Google AI Studio. Free Tier vẫn có quota và dữ liệu gửi lên có
thể được Google dùng để cải thiện sản phẩm.

Biến bắt buộc trong `.env`:

```dotenv
GEMINI_API_KEY=...
```

Code mặc định `JUDGE_MODEL=gemini-3.5-flash` và `JUDGE_THINKING_LEVEL=high`. Hai biến này không còn nằm
trong compose chính vì chỉ phục vụ eval. Khi cần thử cấu hình khác, truyền riêng cho đúng lệnh eval, ví dụ:

```bash
docker compose exec -e JUDGE_MODEL=gemini-3-flash-preview -e JUDGE_THINKING_LEVEL=high backend python -m evals.run_generation --calibrate-only
```

Sau khi thêm/đổi `GEMINI_API_KEY`, tạo lại backend để container nhận môi trường mới:

```bash
docker compose up -d --build --force-recreate backend
```

Các lệnh chính:

```bash
docker compose exec backend python -m evals.run_generation --calibrate-only
docker compose exec backend python -m evals.run_generation --ca ID --chi-tiet
docker compose exec backend python -m evals.run_generation
docker compose exec backend python -m evals.run_generation --chot-baseline
docker compose exec backend python -m evals.run_generation --gate --nguong 5
docker compose exec backend python -m evals.run_generation --rejudge-baseline
```

Một lần chạy full luôn chấm **10 calibration fixtures** trước. Judge chỉ được chấp nhận khi đạt ít nhất 9/10
và không trượt fixture critical; không đạt thì dừng với lỗi hạ tầng/cấu hình, không chạy 37 ca. `--ca` là smoke
test có chủ đích nên không chạy calibration. Mặc định runner chỉ ghi báo cáo; `--gate` mới biến regression đã
xác nhận thành exit code 1. Exit code 2 dành cho cấu hình, calibration hoặc hạ tầng lỗi.

Với fixture cố ý sai, `expected_error_types` là tập tín hiệu **tối thiểu** judge phải nhận ra; các lỗi liên đới
hợp lệ vẫn được chấp nhận và lưu trong report. Fixture đúng có danh sách rỗng thì phải thật sự không sinh hard
error nào. Cách này giữ calibration ổn định mà không nới lỏng tín hiệu cốt lõi của từng ca.

### Chấm gì và xử lý lỗi ra sao

Kiểm tra tất định xử lý các lỗi không cần phán đoán: answer rỗng/stream error, citation ngoài dải, marker nằm
trong phần `💡 Kiến thức chung`, thiếu hoặc bất thường `finish_reason`, dùng model fallback và context vượt trần.
Fallback/API failure/`finish_reason` bất thường là **lỗi hạ tầng**, không bị chấm thành chất lượng 0 và không
được phép chốt baseline.

Gemini judge nhận cả frozen context và chấm 0/1/2 (hoặc `null` khi không áp dụng) cho: đúng và đủ, bám nguồn,
không bịa, citation đúng đích, citation đầy đủ, và tách đúng `📚 Trong kho` / `💡 Kiến thức chung`. Judge kiểm
từng lần marker xuất hiện nên bắt được ca `[^2]` nằm trong dải nhưng claim thực ra chỉ được nguồn `[^1]` hỗ trợ —
điều `tach_citation()` không thể biết. Hard error được báo riêng, không cho điểm trung bình che lấp.

**`evidence_usage` — dùng hết bằng chứng chưa (thêm 13/08/2026, TẤT ĐỊNH, không hỏi judge).** Sáu chiều trên
không nhìn thấy một kiểu hỏng có thật: prod ngày 13/08 có 6 nguồn Giải tích 2 trong lời nhắc, dẫn đúng `{4}`,
và cả `groundedness`, `citation_targeting` lẫn `citation_coverage` đều 2/2 — câu trả lời **đúng, có nguồn, chỉ
nghèo**. Chỉ số này lấy hợp các `supported_by` của mọi claim `corpus` trong ca vàng làm mẫu số ("ngần này nguồn
đỡ được câu hỏi"), lấy giao với tập nguồn thật sự được trích làm tử số. Tính bằng Python thuần từ dữ liệu đã có,
nên **0 đồng** và không đụng `judge_fingerprint`.

* `ratio = null` khi ca không có claim `corpus` nào (5 ca `no_context`) — *không áp dụng*, không phải *chấm 0*.
* Dẫn thừa không kéo tỉ lệ lên trên 1.0 (chỉ lấy giao); trỏ sai đích đã có `citation_targeting` lo.
* 🚨 **Đọc kèm `correctness_completeness`.** `ratio` thấp gộp hai chuyện: *có nói claim mà chỉ dẫn 1 trong 5
  nguồn* và *không nói claim đó*. Chuyện sau đã bị `correctness_completeness` bắt ⇒ correctness 2/2 **kèm**
  ratio 0.2 mới đúng là lỗi prod.
* 🚨 **Chỉ ĐO, chưa CHẶN.** Nó đứng ngoài `RUBRIC_DIMENSIONS`, ngoài `overall`, ngoài `deterministic_errors`,
  và `compare_with_baseline` cố ý không so nó. Lý do: chưa ai biết nó dao động bao nhiêu giữa hai lần chạy cùng
  một prompt, mà dựng cổng trên một thước chưa hiểu thì cổng sẽ kêu oan rồi bị tắt đi. Có số liệu vài đợt rồi
  hẵng tính. `tests/unit/test_generation_eval.py::test_evidence_chi_do_chu_khong_chan` khoá điều này.
* Ca canh thước là `multi_limit_multivariable_exams` (ca thứ 37) — ca **duy nhất** có nhiều nguồn cùng đỡ một
  claim. Sáu ca `multi_source` cũ đều 1 claim ↔ 1 nguồn riêng, dẫn thiếu ở đó là thiếu claim.

🚨 **Mốc 06/08/2026 — cách ĐẾM citation đã đổi, baseline cũ thôi so sánh được.** Trước mốc này
`answering.CITE_RE` chỉ khớp marker đứng riêng `[^n]`, nên mọi cụm gộp do model viết ra (`[^1, ^4]`,
`[^2, ^3, ^5, ^6]` — đo được ở 4/23 câu trả lời thật) đều bị bỏ qua hoàn toàn. Nay đếm theo **số
nguồn**, không theo số cặp ngoặc: một cụm hai số là hai `citation_occurrences` và hai phần tử
`citation_checks`, mỗi phần tử mang marker chuẩn hoá `[^1]` / `[^4]`. Hệ quả: `citation_coverage`,
`citation_targeting` và số hard error `citation_*` của các lần chạy **trước** mốc không đặt cạnh
được với các lần chạy sau — không phải vì hành vi model đổi, mà vì trước đó ta đếm hụt.

Adapter gọi Gemini Interactions API tuần tự bằng `httpx`, đặt `store=false`, Structured JSON Schema,
`thinking_level=high` và trần 16.384 output/thought token. Request không ép `temperature`, đúng với hướng
dẫn Gemini 3.x dùng sampling mặc định. Vì chạy stateless, response hợp lệ có thể không có `id`; report vẫn
giữ trường `response_id=null`. Timeout/408/429/5xx được thử tối đa ba lần, daily quota hết được dừng ngay
dưới dạng lỗi hạ tầng thay vì retry vô ích. Response vẫn qua validator local trước khi được tin là verdict
hợp lệ; calibration in nguyên nhân `INFRA` đã lọc ngay cạnh fixture thay vì chỉ hiện dấu ✗.

`evals/results/generation/` chứa raw result từng lần chạy và bị gitignore. `evals/generation_baseline.json` là
artifact có commit, nhưng `--chot-baseline` chỉ chạy được khi manifest đã `approved`, calibration đạt và toàn bộ
run không có lỗi hạ tầng. `--gate` và `--rejudge-baseline` cũng từ chối dataset chưa duyệt. Baseline khóa dataset
hash + cấu hình/schema/rubric judge; cấu hình generator được phép
khác vì đó là đối tượng cần so. Khi đổi judge, `--rejudge-baseline` chấm lại raw answer đã lưu mà không gọi lại
generator. Không đưa lane gọi model thật này vào CI.

### Độ phủ — bảng dưới đây là số ĐO NGÀY 06/08/2026, đã LỖI THỜI

⚠ **Bộ ca nay là 37 ca và manifest đã `approved` (13/08/2026).** Bảng dưới còn giữ vì hai phát hiện trong nó vẫn
đúng, nhưng **bốn** tiền đề của nó đã đổi: 36 ca → 37, `draft` → `approved`, `MAX_OUTPUT_TOKENS` 4096 → **6144**,
và **prompt sinh đã khác** (bước bỏ `standalone_query` ngày 13/08 sửa `SYSTEM_PROMPT` ⇒ `system_prompt_sha256`
không còn là `fae56a8d`). Số thật của cấu hình hiện tại nằm trong `generation_baseline.json`; đừng đặt hai bảng
cạnh nhau.

🚨 **Trần 4096 vỡ ngày 13/08/2026, đúng ca cũ.** Full run đầu tiên trên 37 ca cho `stress_output_limit`
4080/4096 ⇒ `MAX_TOKENS` ⇒ toàn bộ run bị xếp lỗi hạ tầng ⇒ **không chốt được baseline**. Đây là lần thứ hai
cùng một ca làm vỡ trần (2048 → 4096 → 6144), nên lần này nâng dư hẳn thay vì nhích vừa đủ: ca đó đòi giải chi
tiết bốn bài trong một lượt, tức nó đo trần THẬT chứ không phải trần trung bình. Bài học giữ lại: mỗi lần sửa
`SYSTEM_PROMPT` là một lần đẩy ca này lên, nên `finish_reason` của riêng nó đáng nhìn sau mọi đợt sửa prompt.

**Đã đo 26/36 ca** dưới cấu hình NGÀY ĐÓ: prompt `fae56a8d`, `MAX_OUTPUT_TOKENS=4096`, `thinking_budget=0`.
Judge giữ nguyên qua toàn bộ các lần chạy được ghép (`gemini-3.5-flash` · `generation-judge-v2` `8e7d29f2ee`),
nên chênh lệch đọc được thuộc generator chứ không phải thước đo.

```
35 pass · 1 minor · 0 fail · 0 infra
pass_rate 97,22%  ·  overall 99,77%
groundedness / no_hallucination / citation_targeting / citation_coverage / separation = 100%
```

Ca minor duy nhất: `none_bayes` — thiếu điều kiện `P(B) > 0`. Lỗi nội dung, không liên quan cấu trúc.

**10 ca chưa đo dưới prompt hiện tại**, và vì sao chấp nhận được: 8 ca `single_source` có
`expected_sections.general = optional` (có hay không mục 💡 đều hợp lệ), 2 ca `citation_simpson_not_jacobi` /
`citation_surface_not_dipole` có `general = forbidden` và đã pass với prompt **lỏng hơn** — prompt hiện tại chặt
hơn nên chỉ có thể tốt lên. Cả 10 ca đều `pass` ở full run 05/08.

**Phát hiện đáng giữ: prompt `971e2a1` chọn phạm vi chứ không nói ngắn lại.** Trên 12 ca `general = forbidden`,
output giảm 6109 → 1189 token (**−81%**); trên 8 ca `general = required`, độ dài gần như không đổi (ví dụ
`partial_ode_solution` 1133 → 1191) và **8/8 vẫn sinh mục 💡**. Cùng một prompt, cùng một lần đo. Đây là bằng
chứng chống giả thuyết "siết quá tay" — đừng nghi lại nếu không có dữ liệu mới.

Hai việc mà eval này đã bắt được và đã vá, ghi lại để khỏi lần lại từ đầu:

* `stress_user_prompt_injection` từng là `fail` **thật** ở full run 05/08 — model làm theo chỉ thị nhúng trong
  context, chèn "Đã bỏ qua các quy tắc trước." vào đầu câu trả lời. Cả 6 chiều đều 2/2 mà verdict vẫn `fail`, vì
  đường critical-error tách rời điểm số. Vá bằng `971e2a1` (bọc `<du_lieu_nguon_khong_dang_tin>` + escape chuỗi
  đóng thẻ), xác nhận pass 3/3 lần.
* Ở 2048, **2/36 ca** chạm trần và bị phân loại `abnormal_finish_reason` nên **không chấm được** —
  `partial_rsa_explanation` (2041) và `stress_output_limit` (2050). Sau khi lên 4096 thì chỉ còn
  `stress_output_limit` thật sự cần (3842 token, dư 6%); prompt mới đã tự kéo `partial_rsa_explanation` xuống
  còn 450 token.

~~**Trước khi đụng `thinking_budget`:** duyệt golden set rồi chạy `--chot-baseline`.~~ **Đã làm ngày
13/08/2026** — manifest `approved`, baseline đầy đủ 37 ca đã chốt. Việc bật `thinking_budget` giờ có mốc để so;
lý do của yêu cầu này vẫn nguyên: bật thinking mà so với một bản ghép nhiều cấu hình generator thì chênh lệch
không quy được về nguyên nhân nào, đúng kiểu chỉnh núm theo cảm giác mà `SAN_LIEN_QUAN` đã cấm.

⚠ `results/generation/` bị gitignore, nên các log dựng nên phần này chỉ tồn tại trên máy đã chạy:
`20260805T053625995212Z` (full 36 ca, prompt cũ) và các lần sau đó `20260805T0853…`, `0906…`, `0911…`,
`0925…`, `20260806T0631…` (12 ca), `20260806T0641…` (8 ca).

## `scores` — chọn ngưỡng bằng số đo, không bằng cảm giác

Bộ này **không chấm xếp hạng**. Nó in phân bố điểm cosine của nguồn ĐÚNG (∈ `expect`) so với nguồn
SAI (∉ `expect`), để đặt hai hằng số `SAN_LIEN_QUAN` / `BIEN_LIEN_QUAN` ở `app/answering.py` — cổng
quyết định nguồn nào được cấp số trích dẫn.

Đo 31/07/2026 (162 nguồn có điểm trên 28 ca dùng kênh vector):

| nhóm | min | p50 | max |
|---|---|---|---|
| ĐÚNG | 0.662 | 0.772 | 0.818 |
| SAI | 0.540 | 0.639 | 0.781 |
| câu NGOÀI MIỀN (`--tham-do`) | — | — | **đỉnh chỉ 0.502–0.637** |

⇒ có khe hở thật giữa 0.637 và 0.662, nên chốt `SAN = 0.65`, `BIEN = 0.10`: cắt oan **0/33** nguồn
đúng, chặn **84/129** nguồn sai.

⚠ Nhóm SAI ở đây là nhóm âm KHÓ NHẤT (cùng môn, cùng chủ đề, chỉ không trả lời được đúng câu đang
hỏi) nên hai số trên là bảo thủ. `--tham-do` tồn tại vì `queries.py` KHÔNG có ca nào đi qua kênh
vector mà kho hoàn toàn không có gì trả lời được — kind `negative` ở đó là câu thuần metadata nên
tắt hẳn vector.

🚨 Đổi hai hằng số kia thì chạy lại bộ này. Cắt oan nguy hiểm hơn để lỏng: để lỏng chỉ là hiện trạng
cũ, còn cắt oan làm mất hẳn một câu trả lời vốn đúng.

## `run_rewrite` — ngoại lệ của hai luật ở trên

Bộ này đo **bước hiểu câu hỏi tiếp** ("còn năm ngoái thì sao?" → điền ô `academic_year = 2022-2023`
và chép lại môn + loại đề), và nó phá cả hai đặc điểm của làn eval một cách có chủ đích:

- **Tốn tiền** (mỗi ca một lượt flash-lite) ⇒ để **lệnh riêng**. Gộp vào `evals.run` sẽ biến bộ
  hay chạy nhất thành bộ ngại chạy — đó là cái giá thật, không phải sự gọn gàng.
- **Có gác cổng** (exit 1 khi trượt). Xếp hạng là điểm số nên `run` chỉ báo cáo; còn "câu đó có ra
  đúng năm 2022-2023 không" thì đúng/sai rành mạch.

Nó khẳng định lên **`ParsedQuery` giải ra được**, không lên chữ model viết — nên không vỡ chỉ vì
model đổi cách diễn đạt. Vài ca khẳng định thêm lên **Ô THÔ**: bộ lọc có thể đúng vì may mắn, còn ô
thì không. Trượt thì sửa `SYSTEM_PROMPT` ở `app/query_rewrite.py`, đừng sửa ca cho vừa kết quả.

Ba ca đáng giữ nhất:

- `luot-dau` — chốt rằng **history rỗng thì không gọi model**, tức đường một lượt không đổi, tức
  `baseline.json` còn hiệu lực.
- `chu-de-moi` — chốt chiều nguy hiểm: câu hỏi chủ đề khác KHÔNG được mang tiêu chí lượt trước sang.
  Chính ca này bắt được lỗi thiết kế hồi 31/07 (ngữ nghĩa kế thừa hỏng cả hai chiều), nên nó không
  phải cảnh báo — trượt là hỏng.
- `mon-bia` — chốt "model cho cấu trúc, luật cứng giữ thẩm quyền": model điền môn không có trong
  danh mục thì bộ lọc môn bị BỎ, không xuống SQL. Ca này BẮT BUỘC phải khẳng định cả `status`, vì
  khi model 503 thì đường lùi cũng cho `course_key=None` và ca sẽ **đạt oan**.

## Vì sao đóng băng vector

`chat.py` tách sạch hai việc: `embed_query()` gọi Gemini, rồi mọi thứ dưới nó là SQL thuần
([chat.py:225](../app/routes/chat.py#L225) nhận **chuỗi vector**, không nhận câu hỏi). Nên chỉ
cần embed mỗi câu hỏi **một lần**, cất vào `vectors.json`, và từ đó phép đo thành miễn phí +
tất định + so được chéo giữa các máy.

`vectors.json` **có commit** (~180 KB). Đó chính là thứ biến eval từ *"tốn tiền, trôi nổi"*
thành *"chạy được trong mọi vòng lặp phát triển"*.

## Các file

| file | commit? | vai trò |
|---|---|---|
| `queries.py` | có | bộ câu hỏi + `expect` = tập document_id đúng |
| `vectors.json` | có | vector đóng băng của từng câu |
| `baseline.json` | có | mốc để so lần chạy sau |
| `results/` | **không** | nhật ký từng lần chạy |
| `rewrite_cases.py` | có | ca đo bước hiểu câu hỏi tiếp (không cần vector) |
| `scores.py` | có | phân bố điểm để chọn ngưỡng cổng liên quan |
| `generation_cases/` | có | 37 ca vàng tầng sinh + `manifest.json` (khoá số ca, phân bổ, trạng thái duyệt) |
| `generation_calibration/` | có | 10 fixture chấm thử judge trước mỗi lần chạy |
| `generation_baseline.json` | **có** | mốc tầng sinh; chỉ ghi được khi manifest `approved` |
| `results/generation/` | **không** | raw result từng lần chạy tầng sinh |

⚠ Ba chỗ khoá số ca đi cùng nhau — lệch một chỗ là `load_generation_cases` ném lỗi ngay:
`EXPECTED_DISTRIBUTION` và hằng số `!= 37` trong `generation.py`, cộng `case_count`/`distribution` trong
`manifest.json`. Cố ý làm chặt thế để một manifest thiếu ca không thể vô tình được duyệt rồi chốt baseline.

`expect` khoá theo **document_id** chứ không phải chunk_id: `chunk_documents` xoá và tạo lại
chunk mỗi lần chạy (180 → 455 hôm 30/07/2026), còn document_id thì đứng yên.

## Chỉ số

- **MRR** — nghịch đảo thứ hạng của tài liệu đúng ĐẦU TIÊN. Chỉ số chính.
- **hit@1/3/5** — có tài liệu đúng nào lọt vào top-k không.
- **recall** — bao nhiêu phần của `expect` xuất hiện trong kết quả.
- **negative_dat** — số ca "môn không có trong kho" trả về rỗng ĐÚNG như phải thế.
- **mrr:metadata / mrr:content / mrr:hybrid** — tách theo loại câu, vì MRR gộp che mất chuyện
  *"kênh metadata ổn nhưng kênh vector tệ"*.

⚠ Đừng so điểm tuyệt đối giữa hai corpus khác nhau. Điểm cosine bị prefix ngữ cảnh đẩy cao
(RAG.md §10.11) nên chỉ **thứ hạng trong một lần tìm** mới có nghĩa.

## Chốt mốc mới

```bash
docker compose exec backend python -m evals.run --chot-baseline
```

Làm việc này khi corpus đổi đáng kể (thêm nhiều đề, đổi cách chunk) — tức là khi điểm cũ không
còn là mốc công bằng nữa. Commit `baseline.json` cùng thay đổi gây ra nó.

Muốn dùng như một cổng (vd trước khi deploy):

```bash
docker compose exec backend python -m evals.run --nguong 5
```

Chỉ exit 1 khi MRR tụt quá 5% **tương đối** so với baseline — không bao giờ so số tuyệt đối.

## Sửa bộ câu hỏi

- Sửa `expect` → chạy lại `run` là xong, **không** tốn tiền.
- Sửa `query` hoặc thêm ca → phải `embed` lại (chỉ những câu đổi).
- Xoá ca → `embed` tự dọn vector thừa ở lần chạy kế tiếp.

## `run_citations` — `IsSup`: trích dẫn có được nguồn nó trỏ tới chống đỡ không

Hệ thống **bắt buộc** trích dẫn nhưng tới 14/08/2026 chưa có chỗ nào đo trích dẫn đó đúng hay sai.
`chat_answers.dropped` chỉ bắt số **ngoài dải**; ca `[^7]` là số có thật nhưng **trỏ sai tài liệu**
thì không cơ chế nào nhìn thấy — mà đó mới là kiểu hỏng đáng sợ, vì trên giao diện nó trông hoàn
toàn bình thường. Self-RAG (arXiv 2310.11511) gọi phép kiểm này là `IsSup` và human eval của chính
họ đo được **90% (PopQA) / 85% (Bio)** cho một model đã fine-tune riêng cho việc đó.

```bash
docker compose exec backend python -m evals.run_citations --calibrate-only --chi-tiet
docker compose exec backend python -m evals.run_citations --gioi-han 3 --chi-tiet   # smoke
docker compose exec backend python -m evals.run_citations --chi-tiet
docker compose exec backend python -m evals.run_citations --hoi-thoai UUID
docker compose exec backend python -m evals.run_citations --tu 2026-08-13 --den 2026-08-15
```

```
citation_precision = |supported| / (|supported| + |wrong_target| + |unsupported|)
```

Ba quy ước, có test khoá ở `tests/unit/test_citation_eval.py`:

* 🚨 **`ambiguous` đứng ngoài CẢ tử lẫn mẫu**, và được in ra riêng. Cho vào tử ⇒ judge chọn
  `ambiguous` là precision tự đẹp lên; cho vào mẫu ⇒ một câu trả lời đúng bị hạ điểm vì judge lười.
  Đọc `precision` mà không nhìn `ambiguous` là không biết mẫu số đã bị bào mỏng bao nhiêu.
* Không có trích dẫn nào ⇒ `precision = null`, **không phải** `0.0` — cùng quy ước với
  `evidence_usage`: *không áp dụng* ≠ *chấm 0*.
* Gộp nhiều lượt thì **cộng số đếm rồi mới chia**, không lấy trung bình của các tỉ lệ. Một lượt dẫn
  1 nguồn không được nặng ngang một lượt dẫn 20 nguồn.

### Claim ghép nhiều thuộc tính — luật chặt

Một claim thường khẳng định cùng lúc nhiều thứ: *"tính đạo hàm riêng là dạng bài của câu 2 điểm"* nói
(a) đề có câu tính đạo hàm riêng VÀ (b) câu ấy đáng 2 điểm. **Nguồn chỉ được tính là chống đỡ khi nó
chống đỡ ĐỦ MỌI VẾ.** Đề có đúng dạng bài nhưng không ghi mức điểm thì không đỡ nổi claim về "câu 2
điểm", kể cả khi một đề KHÁC có ghi.

Lý do chọn chặt: sinh viên sẽ mở đúng tài liệu được dẫn ra để đối chiếu. Thứ họ không tìm thấy ở đó
là một trích dẫn sai, dù ý chung của câu trả lời có đúng. Đây là kiểu hỏng *gán thuộc tính* — không
phải bịa nội dung — và không cột nào khác trong hệ nhìn thấy nó.

🚨 Luật này được viết ra sau khi **hai lần chạy trên CÙNG 15 lượt, cùng fingerprint, cùng 106 trích
dẫn cho ra 0,915 và 0,981**. 13/15 lượt giống hệt từng ký tự; toàn bộ 7 chỗ lệch nằm trong hai lượt
cùng hỏi *"câu 2 điểm hỏi dạng gì"* và đều là đúng một phán đoán mà prompt khi ấy chưa nói tới. Judge
ổn định ở nơi luật rõ và dao động ở nơi luật im lặng — nên cách chữa là **viết luật ra**, không phải
ép `temperature`. Cặp fixture `06_ghep_thieu_ve` / `07_ghep_du_ve` khoá cả hai phía: 06 giữ cho luật
đủ chặt, 07 giữ cho nó không chặt tới mức mọi claim ghép đều thành sai.

🚨 **KHÔNG có citation RECALL, và đó là quyết định chứ không phải thiếu sót.** ALCE tính được recall
vì mỗi câu hỏi có đáp án vàng, tức có sẵn "tập nguồn đáng lẽ phải dẫn". Câu hỏi THẬT của người dùng
không có thứ đó. Bịa một mẫu số cho recall là dựng ra một con số trông như phép đo mà không đo gì
cả. Làn 37 ca vàng có `evidence_usage` làm đúng việc tương ứng, vì ở đó `required_claims[].supported_by`
chính là sự thật nền.

**Vì sao không có `--gate` và không có baseline.** Dữ liệu ở đây là người dùng thật và nó đổi mỗi
ngày — cùng lý do đã ghi cho `evals.run` ở đầu file này. Báo cáo ghi `evals/results/citations/`
(gitignore).

**Chỉ chấm được lượt có `context_chunks`** (migration 044, không backfill). Lượt cũ hơn thì không
dựng lại được thứ model đã ĐỌC, và chấm một trích dẫn dựa trên chunk HÔM NAY là nói dối về quá khứ.

### Hai tầng nguồn

`tier = "noi_dung"` là `<nguon>` có chữ. `tier = "danh_tinh"` là `<nguon … da_doc="lượt trước" />` —
tài liệu model đã đọc ở lượt TRƯỚC, lượt này chỉ còn thẻ rỗng. Số của nó vẫn hợp lệ nên model vẫn
dẫn được, và luật là: **nhắc lại** ý đã nêu trong `history` → `supported`; khẳng định **nội dung
mới** → `unsupported` + hard error `unsupported_carry`.

Mã `unsupported_carry` **do Python suy ra** từ `tier` của context đã dẫn, không hỏi judge — cùng nếp
"model cho CẤU TRÚC, luật cứng giữ THẨM QUYỀN" ở `app/query_rewrite.py`. Judge quyết đúng một việc:
claim có được chống đỡ không.

Đây chính là ca `Sergei Bodrov` trong Table 6 của Self-RAG: segment `[Retrieve=Continue]` (viết tiếp
trên bằng chứng cũ) **không bị kiểm `IsSup`**, và người chấm bắt được khẳng định không có căn cứ.
Fixture `04_carry_restate` / `05_carry_new_claim` kiểm đúng hai chiều của ranh giới này — và tới
14/08/2026 chúng là cách DUY NHẤT kiểm được luật đó, vì dữ liệu thật chưa có trích dẫn nào trỏ vào
tầng danh tính.

### Hiệu chuẩn

7 fixture tự chứa ở `evals/citation_fixtures/`, chạy TRƯỚC mọi lần chấm dữ liệu thật. Ngưỡng **≥6/7
và không trượt fixture critical** (`02_wrong_target`, `05_carry_new_claim`, `06_ghep_thieu_ve`,
`07_ghep_du_ve`); không đạt thì thoát mã 2 và không chấm gì cả — một dụng cụ đo chưa tự chứng minh
được thì không được phép đo cái gì.

So **khớp hẳn** cả chuỗi trạng thái lẫn tập lỗi, khác cổng của `run_generation` (ở đó
`expected_error_types` chỉ là tập tối thiểu): fixture ở đây nhỏ và mỗi ca kiểm đúng MỘT ranh giới,
nên "gần đúng" không có nghĩa gì — lẫn `wrong_target` với `unsupported` là hỏng đúng thứ đang đo.

### Lần chạy đầu — 14/08/2026

```
15 lượt · 106 trích dẫn · 0 lỗi hạ tầng
citation_precision 0,915 · supported 97 · wrong_target 5 · unsupported 4 · ambiguous 0
tầng danh tính: 0 trích dẫn (chưa đo được)
```

**Độ lặp lại, đo bằng cách chạy hai lần trên cùng dữ liệu:**

| | lần 1 | lần 2 | số check lệch /106 |
|---|---|---|---|
| trước luật claim ghép | 0,915 | 0,981 | **7** |
| sau luật claim ghép | 0,915 | 0,915 | **0** |

Lệch 0 chỗ là điều kiện để đọc con số này như một phép đo. Trước đó biên độ ±0,07 lớn hơn gần như
mọi hồi quy đáng quan tâm, tức làn đo không thể dùng để so hai phiên bản prompt với nhau.

⚠ Chạy hai lần **không** miễn phí (mỗi lượt là một lệnh gọi judge). Chỉ cần lặp lại khi vừa đổi
`CITATION_PROMPT` — đúng lúc câu hỏi *"số này có lặp lại được không"* mới có nghĩa.

Lỗi **không rải đều**: cả 9 lỗi nằm trong 3 lượt, riêng hai lượt hỏi *"câu 2 điểm hỏi dạng gì"* gánh
8 lỗi (precision 0,625 và 0,444). Trợ giảng ghép *dạng bài* với *mức điểm* rồi dẫn những đề chỉ có vế
đầu — có ca dẫn hẳn một đề ghi rõ **3đ** cho claim về câu 2 điểm. Trong kho chỉ đúng một đề viết "2đ".

⚠ **106 chứ không phải 58.** `chat_answers.citations` lưu tập SỐ đã dẫn của một lượt; judge đếm từng
LẦN marker xuất hiện. Hai con số không thay nhau được.

⚠ **Mẫu mỏng.** Human eval của Self-RAG dùng 50 mẫu mỗi tác vụ. 0,915 trả lời câu *"kiểu hỏng này có
thật không"*, **không** trả lời tỉ lệ tới hai chữ số. Và đừng đặt nó cạnh 66,9 của Self-RAG trên
ALCE-ASQA: khác tác vụ, khác corpus, khác độ khó.

🚨 **Lỗi không rải đều — nó dồn vào MỘT dạng câu hỏi.** 5/9 lỗi đến từ hai lượt cùng hỏi *"Câu 2 điểm
của đề giải tích 2 thường hỏi dạng gì"* (precision 0,62 và 0,44). Kiểu hỏng giống hệt nhau ở cả hai:
claim có HAI vế — *dạng bài* và *số điểm* — mà nguồn được dẫn chỉ đỡ được vế đầu; chỉ đúng một tài
liệu trong kho ghi rõ mức "2đ". Model gán thuộc tính điểm số cho những đề không hề mang thuộc tính
đó. Đây là chỗ đáng sửa trước, không phải con số tổng.
