# Design System — Somethink (thư viện đề thi HUS)

> **File này là luật cho code giao diện MỚI.** Nếu thấy một luật ở đây trái với code cũ — đúng vậy, có
> chủ ý: code cũ **không** migrate, nên trong repo sẽ tồn tại hai lối viết một thời gian. Lối mới là
> lối này.
>
> Sinh ra theo skill `stitch-design-taste`, nhưng **đã bỏ nhiều luật của skill đó** vì nó viết cho
> website marketing dựng bằng Google Stitch, còn đây là công cụ nội bộ dày dữ liệu. Danh sách bỏ kèm
> lý do ở §8 — đọc §8 trước khi định "sửa cho đúng chuẩn".

---

## 1. Không khí & mật độ

**Đây là công cụ làm việc, không phải trang giới thiệu.** Không khí cần: yên, nhanh, dày thông tin,
không có gì chuyển động trừ khi nó đang báo một trạng thái thật. Người dùng là sinh viên tìm đề và
admin duyệt OCR hàng loạt — cả hai đều **quét mắt**, không "thưởng thức".

| Trục | Mức | Vì sao |
|---|---|---|
| **Mật độ** | **7–8 / 10** (dày, gần "cockpit") | Ngôn ngữ hiện tại là 12px/14px dùng 415 lần. Pane duyệt OCR chia 2 cột. Nới rộng = mất diện tích làm việc thật |
| **Biến thiên** | **2 / 10** (đối xứng, đoán được) | Lưới môn học là danh mục quét mắt. Layout lệch/phá lưới làm chậm việc tìm |
| **Chuyển động** | **2–3 / 10** (kiềm chế) | Trang chat tự cuộn khi token đang chảy — mọi hiệu ứng cuộn sẽ phá nó |

Skill mặc định Variance 8 / Motion 6 / Density 4. **Đảo lại gần như hoàn toàn**, có chủ ý.

---

## 2. Màu & vai trò

Một màu nhấn duy nhất, một họ xám duy nhất. Token khai báo ở
[src/frontend/src/styles/theme.css](src/frontend/src/styles/theme.css) trong khối `TOKEN CỦA APP`.

### Nhấn
| Token | Giá trị | Vai trò |
|---|---|---|
| `--app-brand` / `bg-app-brand` | `#0056b3` | Xanh HUS. **Màu nhấn duy nhất**: nút chính, trạng thái đang chọn, vòng focus |
| `--app-brand-hover` | tối đi 12% | Nền nút chính khi hover |
| `--app-brand-fg` | `#ffffff` | Chữ nằm trên nền nhấn |
| `--app-brand-tint` | `#0056b308` (3%) | Nền tag/chip, nhạt nhất |
| `--app-brand-surface` | `#0056b315` (8%) | Nền ô icon, hàng đang chọn |
| `--app-brand-line` | `#0056b340` (25%) | Viền của phần tử mang màu nhấn |

### Chữ và nền — họ xám duy nhất là `gray` của Tailwind (xám lạnh)
| Token | Giá trị | Vai trò |
|---|---|---|
| `--app-text-strong` | `#1f2937` gray-800 | Tiêu đề |
| `--app-text` | `#374151` gray-700 | Chữ thân bài |
| `--app-text-muted` | `#6b7280` gray-500 | Chữ phụ, metadata. **4.83:1 trên trắng → đạt WCAG AA** |
| `--app-text-subtle` | `#9ca3af` gray-400 | ⚠ **2.54:1 → KHÔNG đạt AA.** Chỉ cho chữ trang trí: placeholder, icon mờ. **Cấm** dùng cho nội dung phải đọc |
| `--app-surface` | `#ffffff` | Nền thẻ, nền panel |
| `--app-surface-subtle` | `#f9fafb` gray-50 | Nền chìm: header bảng, vùng nghỉ |
| `--app-line` | `#e5e7eb` gray-200 | Đường kẻ mặc định |
| `--app-line-soft` | `#f3f4f6` gray-100 | Kẻ phân dòng trong bảng dày |

### Trạng thái — mỗi màu 3 bậc: chữ / nền / viền
`--app-danger` `#dc2626` · `--app-ok` `#16a34a` · `--app-warn` `#b45309`
(kèm `-surface` và `-line` tương ứng)

### Lớp phủ
`--app-scrim` `rgb(0 0 0 / .4)` mặc định · `--app-scrim-strong` `.6` khi modal xếp lồng.

### Luật màu
1. **Không thêm màu nhấn thứ hai.** Trong code cũ có sót `#8e44ad`, `#7c3aed`, `indigo-700` — đó là
   dấu vết, không phải tiền lệ.
2. **Không trộn họ xám.** `neutral-*`, `slate-*`, `zinc-*` bị cấm ở code mới.
3. **Không viết hex thô.** Nếu cần một giá trị chưa có token → thêm token, đừng rải hex.
4. **`#000` thuần không được làm nền bề mặt.** Làm lớp phủ (`--app-scrim`) thì được.
5. **Dark mode hiện KHÔNG hoạt động.** Khối `.dark {}` trong `theme.css` có tồn tại nhưng **không
   chỗ nào bật class `.dark`** (`next-themes` chỉ được `ui/sonner.tsx` import, không có
   `ThemeProvider`). Đừng viết code dựa vào nó, và đừng "sửa lỗi tương phản" trong khối đó — nó
   không chạy. Quyết định làm hay xoá còn treo.

---

## 3. Chữ

**Font: `Inter`** (đang tải 400/500/600/700 từ Google Fonts trong
[fonts.css](src/frontend/src/styles/fonts.css)).

🚨 **Skill bảo BAN Inter và đổi sang Satoshi/Cabinet Grotesk/Outfit. BỎ luật đó.** Lý do cụ thể, không
phải sở thích: app là `<html lang="vi">`, và Inter phủ đủ dấu tiếng Việt (ế ộ ữ ằ ỹ) còn Satoshi /
Cabinet Grotesk **thiếu bộ `vietnamese`**. Font thiếu dấu thì trình duyệt fallback **từng ký tự**, và
"Giải tích" sẽ có chữ cao chữ thấp. **Mọi đề xuất đổi font phải chứng minh có subset `vietnamese`
trước khi bàn tới thẩm mỹ.**

- **Weight**: 400 thường · 500 nhấn nhẹ · **600 (`--font-weight-semibold`) cho tiêu đề**. Không dùng
  700 (đang tải mà không có token — hoặc thêm token, hoặc bỏ khỏi `fonts.css`).
- **Hai cỡ là luật, không phải thiếu sót**: `text-xs` (12px) cho metadata/nhãn/phụ đề,
  `text-sm` (14px) cho nội dung. Lên `text-lg`+ **chỉ** cho tiêu đề trang.
  Skill đòi body tối thiểu 16px — bỏ, vì mật độ ở đây là yêu cầu nghiệp vụ.
- **Số liệu phải `tabular-nums`.** Mọi cột số, tiền, ngày, số đếm. Hiện toàn app đang 0 chỗ dùng ⇒ cột
  số nhảy chữ khi cập nhật.
- **Văn bản dài giới hạn ~65ch.** Áp trực tiếp cho **câu trả lời của bot ở trang chat** — dòng dài hết
  chiều ngang màn 27" thì mắt mất dòng.
- Không dùng font serif. Không `text-transform: uppercase` cho cả câu.

---

## 4. Component

- **Nút**: nền `--app-brand` cho hành động chính, viền/ghost cho phụ, chữ thường cho hành động thứ ba.
  Nhấn xuống phải có phản hồi (`active:translate-y-px` hoặc `active:scale-[.98]`). Không viền phát
  sáng, không đổ bóng màu neon.
- **Thẻ**: bo `rounded` (**4px**) — đó là ngôn ngữ thật của app (121 lần). Skill đề nghị 2.5rem (40px):
  **bỏ**, 40px trên thẻ tài liệu trong lưới dày trông như thẻ game. `rounded-full` chỉ cho chip/avatar.
  Thẻ chỉ có `shadow` khi độ nổi thật sự mang nghĩa phân cấp; trong bảng dày thì dùng đường kẻ
  `--app-line-soft` thay cho thẻ.
- **Input**: nhãn ở trên, lỗi ở dưới, focus ring màu nhấn. Không floating label.
- **Focus**: dùng `focus-visible:` **chứ không** `focus:` — nếu không thì ring hiện cả khi click chuột,
  và đó là lý do người ta đi tắt nó đi. Bàn phím là đường dùng chính của trang duyệt OCR.
- **Trạng thái tải**: skeleton khớp hình dạng layout ở nơi **biết trước** kích thước (danh sách tài
  liệu, bảng admin). Spinner **chỉ** dùng trong nút đang gửi. `ui/skeleton.tsx` có sẵn mà chưa ai dùng.
- **Trạng thái rỗng**: phải nói *làm gì tiếp*, không phải "Không có dữ liệu".
- **Lỗi**: báo inline cạnh chỗ gây lỗi; `sonner` cho việc chạy nền. Hiện `sonner` chỉ được nối ở
  `OcrReviewPage` — trang mới cần lỗi nổi thì tự nối `<Toaster>`. **Cấm `window.alert`/`confirm`**
  (toàn app hiện đang sạch — giữ vậy).
- **Vùng chạm** trên mặt dùng bằng điện thoại: tối thiểu **40px**. Pane admin trên desktop thì không cần.

---

## 5. Layout

**Thang z-index — dùng qua `z-[var(--z-modal)]`, không viết số trần:**

| Token | Số | Dùng cho |
|---|---|---|
| `--z-sticky` | 10 | Header dính, thanh công cụ |
| `--z-dropdown` | 30 | Menu, popover, gợi ý autocomplete |
| `--z-drawer` | 40 | Panel trượt, sidebar off-canvas |
| — | **50** | 🚨 **ĐÃ ĐẶT TRƯỚC cho shadcn** (`ui/dialog.tsx`, `ui/alert-dialog.tsx` hardcode `z-50`). **Không dùng** |
| `--z-modal` | 60 | Modal của app |
| `--z-modal-nested` | 70 | Hộp xác nhận nổi trên một modal khác |
| `--z-toast` | 80 | Toast |
| `--z-tooltip` | 90 | Tooltip |

- **Sidebar giữ nguyên.** Skill đòi thay bằng top-nav; bỏ — đó là điều hướng chính theo môn học, có
  bản mobile off-canvas riêng. Tháo nó là hồi quy chức năng.
- CSS Grid cho cấu trúc nhiều cột; không tính phần trăm bằng `calc()` trong flex.
- Dưới `lg`: mọi layout nhiều cột **gộp về một cột**. Không được tràn ngang.
- Không xếp chồng phần tử lên nhau bằng `absolute` để tạo "chiều sâu".
- Lưới thẻ **được phép** là 3 cột đều nhau. Skill cấm — bỏ, vì đây là danh mục dài tuỳ ý, không phải
  hàng 3 ô "tính năng" của trang bán hàng.

---

## 6. Chuyển động

- **150–250ms**, chỉ animate `transform` và `opacity`. Không animate `top/left/width/height`.
- **Không có animation lặp vô hạn.** Skill đòi "perpetual micro-interactions" (Pulse/Float/Shimmer trên
  mọi component đang hoạt động) — **bỏ**: trên công cụ dùng hàng giờ thì đó là gây nhiễu và tốn pin.
  Ngoại lệ duy nhất: chỉ báo đang tải một việc thật sự đang chạy.
- **Không thêm thư viện animation.** `motion` (Framer) đã có trong `package.json` mà **chưa file nào
  import**. Cần animation phức tạp thì dùng nó. **Không thêm GSAP.**
- **Trang chat**: token đang chảy thì **không** animate từng đoạn chữ mới. Chỉ tự cuộn, và phải dừng
  tự cuộn khi người dùng cuộn lên.
- **Ngoại lệ đã chốt — giao diện `/chat` (28/09/2026).** Người dùng chốt bản design Claude Design cho trang
  Trợ giảng AI **kể cả** những chỗ trái luật ở file này: bong bóng nền trôi lặp vô hạn và viền gradient quay
  quanh ô nhập lúc AI đang trả lời (trái mục này), thanh bên trượt bằng `margin-left` để đẩy cột chat (trái
  mục này), mã màu viết thẳng `#0056b3`/`gray-*` (trái §2 và §7 — các token `--app-*` hiện không ra CSS trong
  bản build). **Đừng "sửa" những chỗ đó về luật chung.** 02/10/2026 người dùng chốt thêm dáng **1a** cho màn
  trống lúc mới vào: bong bóng xanh/tím đậm phủ cả trang sau header trong suốt, viền xanh→chàm→tím quay **liên
  tục** quanh ô nhập viên thuốc (không chỉ lúc đang trả lời — trái mục này), và nút Hỏi gradient
  `#0056b3`→`#4f46e5`→`#7c3aed` (màu nhấn thứ hai, trái §2). Máy bật giảm chuyển động thì bóng và viền đứng yên
  (`.chat-bubble`, `.chat-composer-orbit`, `.chat-hero-orbit` trong `theme.css`). Ngoại lệ chỉ áp cho `/chat`,
  không phải tiền lệ cho trang khác.

---

## 7. Cấm (ở code MỚI)

1. Literal `gray-*` / `slate-*` / `neutral-*` — dùng token `--app-*`.
2. Hex thô, đặc biệt là `#0056b3` (đang bị hardcode 206 lần ở code cũ).
3. Nối chuỗi hex-alpha kiểu `"#0056b3" + "15"` — dùng `--app-brand-surface`.
4. `z-50` và mọi số z-index trần.
5. `text-gray-400`/`--app-text-subtle` cho nội dung phải đọc (không đạt AA).
6. `focus:` cho vòng focus — dùng `focus-visible:`.
7. `window.alert` / `window.confirm`.
8. Thêm thư viện animation, icon set, hay UI kit thứ hai.
9. `picsum.photos` hay bất kỳ ảnh placeholder từ host ngoài.
10. **Bịa dữ liệu.** Kho có 99 tài liệu thật, môn thật, người dùng thật. Không "John Doe", không số
    liệu giả cho đẹp biểu đồ.
11. Sáo ngữ marketing trong nhãn UI ("Elevate", "Seamless", "Nâng tầm"…). Viết đúng việc nút đó làm.

### ✅ Emoji thì ĐƯỢC — cố ý trái với skill

Skill cấm emoji tuyệt đối. **Bỏ luật đó**, vì 📚 và 💡 là **cấu trúc nghiệp vụ đã chốt của GĐ2**:
system prompt buộc bot tách *📚 Trong kho* (đề nào từng hỏi) khỏi *💡 Kiến thức chung* (lời giải bot tự
đưa ra) — xem `src/backend/app/answering.py` và `docs/RAG.md` §6.1. Đó là ranh giới **chống trích dẫn
sai**, không phải trang trí. Trang chat phải render hai mốc này cho rõ.

Ngoài hai ký hiệu đó, giữ emoji ở mức tối thiểu trong UI.

---

## 8. Luật của skill đã BỎ — đừng "sửa lại cho đúng chuẩn"

Ghi để phiên sau không đề nghị lại.

| Luật của skill | Vì sao bỏ |
|---|---|
| Ban `Inter` | Inter phủ đủ dấu tiếng Việt; các font thay thế skill gợi ý thì không (§3) |
| Ban emoji | 📚/💡 là cấu trúc nghiệp vụ GĐ2, không phải trang trí (§7) |
| Thay sidebar bằng top-nav | Sidebar là điều hướng chính theo môn học |
| Đổi icon set khỏi Lucide | `lucide-react` là phụ thuộc của cả 48 file `components/ui/` |
| Thẻ bo 2.5rem | App dùng 4px 121 lần; 40px trong lưới dày trông như thẻ game |
| Body ≥ 16px | Mật độ 12/14px là yêu cầu của công cụ dày dữ liệu |
| Gấp đôi whitespace | Chính skill tự chừa ngoại lệ cho dashboard dữ liệu |
| Cấm lưới 3 thẻ đều nhau | Đây là danh mục dài tuỳ ý, không phải feature row |
| Perpetual micro-interactions | Animation vô hạn trên công cụ dùng hàng giờ = gây nhiễu |
| Hero asymmetric / cấm hero giữa | Không có trang landing nào |
| Ảnh nền + `picsum.photos` | Không nhét ảnh từ host ngoài vào app thật |
| Bịa tên/số cho "đỡ giả" | Đây là hệ thống có dữ liệu thật |
| `min-h-[100dvh]` thay `100vh` | Chỗ duy nhất dùng `100vh` có prefix `lg:` (chỉ desktop) |
| Cookie consent / 404 / skip-link | Toàn app sau đăng nhập. Xem lại **khi** mở trang công khai |
