# Nạp danh mục môn từ khung bản web (đợt 080–087)

Bộ công cụ sinh danh mục môn cho từng **đơn vị** (một khoa = một migration) từ khung chương trình bản web
`curriculum/hus_web/<khoa>/<ngành>/03_khung_chuong_trinh.md`. Thay cho cặp `gen_kct_hoa_v2.py` +
`gen_hoa_courses_migration.py` của khoa Hóa: cùng thuật toán đặt tên/gom nhóm, nhưng đọc trạng thái DB từ
**bản chụp** (`baseline.json`) thay vì đọc lại migration cũ bằng regex (cách cũ không đọc được các lệnh
`UPDATE ... WHERE code IN` của 077).

| File | Vai trò |
|------|---------|
| `baseline.json` | Bản chụp DB test dựng thuần migration ≤ 079 từ main `2e995d0` (464 môn, fingerprint `69ecc35b…`). Không sửa tay. |
| `decisions.py` | Quyết định chung mọi đơn vị: đơn vị, ngành mới, nhãn hậu tố, nhóm nền, chủ mã nhiều đơn vị, sửa mã, chính tả. |
| `<đơn vị>/config.py` | Quyết định riêng một đơn vị + khóa số liệu (do agent đơn vị viết). |
| `<đơn vị>/KCT_<đơn_vị>_v2.md` | File gộp (sinh bởi `merge`), nguồn duy nhất của migration. |
| `<đơn vị>/DECISIONS.md` | Biên bản quyết định của đơn vị (agent đơn vị viết, khuôn ở cuối file này). |
| `gen_catalog.py` | Bộ sinh: `check`, `merge`, `sql`, `verify`. Chỉ stdlib, Python 3.9. |
| `test_gen_catalog.py` | Test trên dữ liệu giả + một test khói trên nguồn thật. |

Bản chụp DB lấy bằng `src/backend/scripts/export_catalog_snapshot.py` (chạy trong container test).

## Đơn vị

| Đơn vị | Khoa | Migration | Loại | Ngành |
|--------|------|-----------|------|-------|
| `toan-web` | toan-co-tin | 080 | bổ sung | TH, TT, KHMT, KHDL |
| `hoa-web` | hoa-hoc | 081 | bổ sung | HH, CNHH, HD |
| `vat-ly` | vat-ly | 082 | cả khoa | VLH, KHVL, CNKTHN, KTDTTH, CNBD |
| `sinh-hoc` | sinh-hoc | 083 | cả khoa | SH, CNSH, SDH |
| `kttv-hd` | kttv-hd | 084 | cả khoa | KTKHH, HDH, TNMTN |
| `moi-truong` | moi-truong | 085 | cả khoa | KHMTR, CNKTMT, KHCNTP, MTSKAT |
| `dia-li` | dia-li | 086 | cả khoa | DLTN, KHTTDKG, QLDD, QLPTDT |
| `dia-chat` | dia-chat | 087 | cả khoa | DCH, QLTNMT |

**Bổ sung** (Toán, Hóa đã nạp từ bản PDF): chỉ thêm mã mới và ngành của chính các mã mới; không thêm ngành cho mã
có sẵn. **Cả khoa**: mã có sẵn được thêm ngành. Migration: `src/backend/migrations/local_0NN_<đơn_vị>_courses.sql`.

## Luật (đã chốt, giữ nguyên)

1. **Một mã = một môn**, `id` = mã viết thường. Môn đã có trong baseline giữ id, tên, khoa, số TC; chỉ được thêm
   ngành (đơn vị cả khoa) và chỉ được đổi `sync_group` từ NULL sang nhóm.
2. **Khối I/II** của khung chỉ gắn ngành `chung` (không gắn ngành của khoa). Mã MỚI ở khối I/II thuộc khoa
   `chung`, tên cố định (chỉ chính tả chung). Mã vừa ở I/II vừa ở khối ngành được báo.
3. **Mã mới dùng ở ≥ 2 đơn vị**: khoa phụ trách = đơn vị có số migration nhỏ nhất (`decisions.SHARED_OWNERS`,
   `check all` tự tính và so). Mọi đơn vị dùng mã đó chèn CÙNG một dòng (`ON CONFLICT DO NOTHING`) + ngành của
   mình ⇒ kết quả không phụ thuộc thứ tự áp. Mã khối chung mới dùng ở nhiều đơn vị cũng vậy.
4. **Tên cố định**: môn có sẵn, mã nhiều đơn vị, mã khối chung không đổi tên, không mang hậu tố. Chỉ mã mới
   của chính đơn vị được mang hậu tố.
5. **Tab** dùng để dò trùng tên = đúng thứ giao diện hiện cho khoa: môn của khoa ∪ môn gắn ngành của khoa (ngành
   có sẵn + ngành đơn vị này gắn) ∪ mọi môn khoa `chung` (có sẵn + mã khối chung mới của MỌI đơn vị).
6. **Cùng tên trong tab** (so tên trần: đã chính tả; với môn có sẵn bỏ ngoặc cuối nếu chỉ chứa nhãn ngành trong
   `decisions.KNOWN_SUFFIX_LABELS`): mã mới của khoa dùng ở nhiều ngành nhất giữ tên trần, mã khác mang hậu tố
   `(nhãn, nhãn…)` theo thứ tự ngành; hòa thì mọi mã mới mang hậu tố; đã có môn cố định hiện tên trần thì mọi mã
   mới mang hậu tố. Tên hiển thị phải khác nhau trong tab (so cả `compare_key` lẫn `norm_q` của parser), không
   thì dừng và đòi `NAME_OVERRIDES`. Mỗi tập cùng tên (≥ 2 mã) = một `sync_group`: dùng lại nhóm có sẵn của một
   thành viên (hai nhóm có sẵn khác nhau ⇒ lỗi); không có thì tạo `<tiền tố><ascii_slug(tên trần)>`; slug trùng
   nhóm có sẵn khác thành viên ⇒ lỗi. Bản mã khác của môn chung (INM1001/HUS1011) giữ tên trần, chung nhóm.
7. **Mã E / không E** là hai môn; chỉ chung nhóm khi tên trần trùng (luật 6).
8. **Nối liên khoa** CHỈ khi tên trần của mã mới trùng khít tên trần một thành viên của nhóm nền
   (`decisions.BASE_GROUPS`, 16 nhóm). Mọi trùng tên khác với môn ngoài tab (Khóa luận, Niên luận, PPNCKH, Thực
   tập, Tiếng Anh chuyên ngành, Hóa hữu cơ, Hóa lý, Vi sinh vật học, môn tin học trùng tên môn Toán, trùng giữa
   các khoa mới…) KHÔNG nối, chỉ liệt kê ở "Ứng viên chưa nối".
9. **Sửa mã** (`decisions.CODE_FIXES`, theo (thư mục ngành, mã in)): G304E→EVS3402E. PHI1106, CHE1079E,
   CHE3045E chỉ nằm ở cột Tiên quyết (không nạp vào DB) nên sửa không đổi gì trong danh mục; GE02059,
   MAT3507MAT2323 là ô tiên quyết, bỏ qua. Sinh dược học giữ mã của bản PDF (INM1001 là mã khối chung mới).
10. **Chính tả** (`decisions.SPELLING_FIXES`, mọi đơn vị): luật từ (Hoá→Hóa, Khoá→Khóa, Kĩ→Kỹ, Lí→Lý…) rồi dời
    dấu kiểu cũ ở vần mở cuối từ (oẻ→ỏe, uỷ→ủy, không đụng "quý", "hoàn", "toán"). `check` in số tên mỗi luật
    đổi; luật không đổi tên nào thì bị bỏ (check báo lỗi). Config đơn vị thêm được luật riêng, chỉ cho mã mới của
    khoa và phải trúng nguồn. Mã nhiều đơn vị / khối chung chỉ dùng luật chung.
11. **Số TC** lấy từ khung; cùng mã khác TC trong đơn vị ⇒ lấy số nhiều nhất và báo. Mã có sẵn giữ số TC của
    DB (lệch được báo). Mã nhiều đơn vị / khối chung: một số TC chung mọi đơn vị.

**Mặc định thận trọng** (không có quyết định thì giữ): không đổi tên môn có sẵn; không nối liên khoa ngoài nhóm
nền; giữ chính tả như bản in ngoài các luật chung (lỗi chữ như "Nhiện liệu sạch" chỉ sửa khi người dùng duyệt,
bằng `SPELLING_FIXES` riêng của đơn vị).

## Lệnh

Chạy từ gốc repo (worktree), luôn với `-I`:

```
python -I curriculum/catalog/gen_catalog.py check <đơn vị|all> [--draft]
python -I curriculum/catalog/gen_catalog.py merge <đơn vị> [--draft --out DIR]
python -I curriculum/catalog/gen_catalog.py sql <đơn vị> [--draft --out DIR]
python -I curriculum/catalog/gen_catalog.py verify <đơn vị|all> --snapshot FILE [--draft --out DIR]
python -I -m unittest discover -s curriculum/catalog -p "test_*.py"
```

- `check`: in danh sách việc của đơn vị: số liệu, ngành, số tên mỗi luật chính tả đổi, sửa mã, lặp trong file,
  lệch TC, mã nhiều đơn vị, mã khối chung mới, tập cùng tên (tên hiển thị + nhóm đề xuất), nối liên khoa, mã có
  sẵn đổi nhóm, ứng viên chưa nối, trùng tên sẵn có ở main, **Cần quyết định**. Có config thì so khóa số liệu
  (lệch ⇒ mã thoát 1); chưa có config vẫn chạy (bản nháp). `check all` thêm phần **Toàn đợt**: chủ mã nhiều đơn
  vị, mã khối chung, dòng chèn giống nhau giữa các đơn vị, nhóm không mâu thuẫn, nối liên khoa so với
  `decisions.EXPECTED_CROSS_JOINS`, parser không hòa trên tên nhóm nền.
- `merge`: ghi `KCT_<đơn_vị>_v2.md` (I khối chung, II môn theo ngành có cột Khoa phụ trách + Trạng thái, III
  nhóm kể cả thành viên khoa khác, Ghi chú: hậu tố, mã có sẵn đổi nhóm, nối liên khoa, ứng viên chưa nối, sửa
  mã, chính tả, lệch TC).
- `sql`: ghi migration từ file gộp + baseline + decisions; từ chối nếu file gộp cũ hơn thứ `merge` sinh lúc này.
  Khuôn như 077: (a) ngành kèm `faculty_id`, (b) môn mới, (c) ngành của môn JOIN theo mã, (d) nhóm theo mã,
  (e) đổi khóa `document_chunks` khi có môn có thể đã có tài liệu vừa vào nhóm.
- `verify`: so bản chụp DB (sau khi áp migration) với file gộp: môn (mọi cột), ngành của môn, dòng ngành, thành
  viên nhóm. `all` còn kiểm không có dòng nào ngoài baseline ∪ các đơn vị đã áp (theo danh sách `_migrations`
  trong bản chụp) và môn có sẵn không đổi gì ngoài NULL→nhóm.
- `--draft`: bỏ qua config (không khóa), ghi ra `--out DIR` thay vì đường dẫn repo. Tên trùng chưa có
  `NAME_OVERRIDES` được gắn tạm `[MÃ]` để vẫn sinh được SQL. **Không bao giờ commit file nháp.** Không `--draft`
  thì `merge`/`sql` đòi config, không còn việc cần quyết định và khóa số liệu khớp.

Chạy hai lần phải ra file giống nhau từng byte (UTF-8 không BOM, LF, không dấu thời gian).

## Khuôn `<đơn vị>/config.py`

Chỉ các tên viết hoa dưới đây; tên lạ hoặc thiếu một `EXPECTED_*` ⇒ lỗi.

```python
# Khóa số liệu: điền đúng số `check` in ra sau khi đã duyệt. Lệch ⇒ check/merge/sql dừng.
EXPECTED_MAJORS = 5            # ngành
EXPECTED_ROWS = 460            # dòng học phần đọc từ các file khung (kể cả lặp)
EXPECTED_CODES = 238           # mã khác nhau
EXPECTED_FILE_DUPLICATES = 4   # dòng lặp lại trong cùng một file (đã gộp)
EXPECTED_EXISTING = 22         # mã đã có trong baseline
EXPECTED_NEW_OWN = 215         # mã mới thuộc khoa này
EXPECTED_SHARED = 1            # mã mới dùng ở nhiều đơn vị
EXPECTED_NEW_CHUNG = 0         # mã mới ở khối I/II
EXPECTED_LINKS = 380           # cặp (môn, ngành) migration chèn
EXPECTED_SAME_NAME_SETS = 6    # tập cùng tên (≥ 2 mã) trong tab
EXPECTED_NEW_GROUPS = 6        # nhóm mới
EXPECTED_SUFFIXED = 10         # tên mang hậu tố
EXPECTED_CROSS_JOINS = 5       # mã mới vào nhóm có sẵn có thành viên khoa khác
EXPECTED_MOVES = 1             # mã có sẵn đổi nhóm NULL -> nhóm
EXPECTED_UNJOINED = 14         # tên trần trùng môn ngoài tab, cố ý không nối

# Luật chính tả riêng, chỉ áp cho mã mới của khoa; mỗi luật phải đổi ít nhất một tên.
SPELLING_FIXES = [(r"\bNhiện liệu\b", "Nhiên liệu")]
# Tên hiển thị thay cho tên tự sinh, chỉ cho mã mới của khoa (vd hai mã cùng tên cùng một ngành).
NAME_OVERRIDES = {"BIO1002": "Sinh học tế bào (thực hành)"}
# Số TC thay cho số nhiều nhất, chỉ cho mã mới của khoa.
CREDIT_OVERRIDES = {"PHY1234": 3}
# Slug thay cho slug tự sinh của NHÓM MỚI; khóa = tên trần như check in; slug phải bắt đầu bằng tiền tố đơn vị.
GROUP_OVERRIDES = {"Tiếng Anh chuyên ngành": "g-vl-tacn"}
```

Config hỏng ở đơn vị khác không chặn `check` của đơn vị đang làm (đơn vị khác chạy nháp, chỉ để biết nhóm chúng
gán); nhưng `merge`/`sql` không bản nháp dừng nếu có đơn vị phân tích lỗi.

## Quy trình cho agent đơn vị

1. `check <đơn vị>` (chưa có config = bản nháp). Đọc từng mục, nhất là **Cần quyết định**, Tập cùng tên, Ứng viên
   chưa nối, Mã có sẵn đổi nhóm.
2. Viết `<đơn vị>/config.py`: overrides cho đúng các mục cần quyết định (mặc định thận trọng ở trên), rồi khóa số
   liệu bằng số `check` in ra. Chạy lại `check <đơn vị>` đến khi mã thoát 0, rồi `check all`.
3. `merge <đơn vị>` + `sql <đơn vị>` **hai lần**, so từng byte (vd `git diff --stat` trống sau lần hai, hoặc
   băm sha256 hai lần).
4. Soát 10 dòng ngẫu nhiên với file khung:
   ```python
   import random, re
   rows = [l for l in open("curriculum/catalog/<đơn vị>/KCT_<đơn_vị>_v2.md", encoding="utf-8") if re.match(r"\| [A-Z]{2,4}\d", l)]
   random.seed("<đơn vị>")
   for row in random.sample(rows, 10):
       print(row.rstrip())
   ```
   Mỗi dòng: mã, tên (trước hậu tố), số TC, ngành phải khớp từng file `03_khung_chuong_trinh.md` của ngành ghi
   trong cột Ngành (và không có ở ngành không ghi).
5. Đếm lại từ file: số mã khác nhau, số dòng học phần mỗi ngành (đếm dòng có mã ở cột 2 của mỗi file khung) khớp
   `EXPECTED_CODES` / `EXPECTED_ROWS`.
6. Viết `<đơn vị>/DECISIONS.md` theo khuôn dưới.
7. Thử áp: chép migration vào DB test (`docker compose -p <project test riêng> -f docker-compose.test.yml ...`),
   xuất bản chụp, `verify <đơn vị> --snapshot FILE`. Test fingerprint đỏ là đúng: cập nhật `CATALOG_FINGERPRINT`
   trong `src/backend/scripts/check_catalog_drift.py` ở commit migration.

## Khuôn `DECISIONS.md`

```markdown
# Quyết định nạp danh mục — đơn vị <đơn vị> (migration 0NN)

## Số liệu
(bảng số liệu của check: ngành, dòng, mã, có sẵn, mới, nhiều đơn vị, khối chung, cặp ngành, tập cùng tên, nhóm
mới, hậu tố, nối liên khoa, đổi nhóm, ứng viên chưa nối; số đếm lại từ file ở bước 5)

## Ngành
(id, tên, nhãn hậu tố, sort_order, thư mục nguồn, số mã ngoài khối I/II)

## Hậu tố
(mã: tên hiển thị; vì sao mã nào giữ tên trần; NAME_OVERRIDES và lý do)

## Nhóm
### Mới
### Nhập nhóm có sẵn
### Liên khoa

## Sửa chính tả & sửa mã
(luật chung trúng bao nhiêu tên trong đơn vị; luật riêng và tên bị đổi; CODE_FIXES liên quan)

## Lệch TC
(trong khung; so với DB với mã có sẵn)

## Mã có sẵn đổi nhóm
(mã, id, khoa, NULL -> nhóm; migration có bước (e) đổi khóa document_chunks)

## Ứng viên chưa nối
(tên trần: mã của khoa ↔ mã ngoài tab; vì sao không nối)

## Cần anh/chị quyết
(mọi chỗ còn phân vân; để trống nếu không có)
```
