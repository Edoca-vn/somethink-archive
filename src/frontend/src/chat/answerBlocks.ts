// Bóc cấu trúc câu trả lời chatbot. HÀM THUẦN, không React — để test được mà không cần render.
//
// Vì sao KHÔNG dùng react-markdown: câu trả lời không phải markdown, nó là văn bản có $…$ (62%
// chunk trong kho chứa LaTeX) cộng đúng vài quy ước. Đo trên 24 câu trả lời thật, 07/08/2026:
//
//     gạch đầu dòng 19/24 · in đậm 14/24 · số thứ tự 4/24 · LaTeX 16/24
//     heading `#` 0/24 · bảng 0/24 · code block 0/24
//
// Thứ chi phối cấu trúc không phải markdown mà là HAI MỤC do SYSTEM_PROMPT ép ra:
// `📚 Trong kho` (18/24) và `💡 Kiến thức chung` (17/24), có cả hai 13/24. Đó là ranh giới giữa
// "cái này kho THẬT SỰ có" và "cái này model tự biết" — chính là hợp đồng chống bịa của GĐ2. Render
// hai dòng đó thành đoạn văn thường là bỏ mất phân biệt quan trọng nhất trong cả câu trả lời.
// Lượt có file đính kèm (Plan B) thêm mục thứ ba `📎 Từ tài liệu bạn gửi`, đứng trước 📚 — nguồn là
// `SYSTEM_PROMPT_ATTACHMENTS` ở `app/answering.py`.
//
// 🚨 THỨ TỰ BÓC: math TRƯỚC (lib/math.ts::splitMath), markdown SAU. Module này chỉ nhận đoạn `text`
// mà splitMath đã trả về. Làm ngược lại thì `**` nằm trong $…$ bị hiểu nhầm là in đậm, và $$…$$
// nhiều dòng bị cắt nát ngay ở bước tách dòng.

import type { MathSeg } from "../lib/math";

// 🚨 BẢN MIRROR của `app/answering.py::CITE_RE` — hai bản regex ở hai ngôn ngữ, BẢN PYTHON LÀ CHUẨN.
// Không tránh được: client cần VỊ TRÍ của marker để vẽ chip, còn backend chỉ trả về danh sách số.
// Sửa một bên thì phải sửa bên kia; bộ ca test của tệp này cố ý chép từ
// `src/backend/tests/unit/test_answering.py` để lệch nhau hiện ra thành khác biệt giữa hai tệp test.
//
// `[^` mở đầu là chốt chặn duy nhất chống dương tính giả: [0,1] (khoảng) và [1 2; 3 4] (ma trận) là
// ký hiệu toán bình thường và KHÔNG được khớp. Dấu ^ bên trong để tuỳ chọn vì cụm đã mở bằng [^.
export const CITE_RE = /\[\^\d+(?:\s*,\s*\^?\d+)*\]/g;
const _SO_TRONG_CUM = /\d+/g;

export type Marker = { so: number[]; start: number; end: number };

/** Các cụm marker trong chuỗi, theo đúng thứ tự xuất hiện.
 *
 *  Khác bản Python một chỗ CÓ CHỦ Ý: bên đó `cac_marker()` trả một mục cho mỗi SỐ (để đếm trích dẫn
 *  và để ghép 1-marker-1-check cho judge). Ở đây trả một mục cho mỗi CỤM kèm mảng số, vì chip là
 *  một ô bấm được mang nhiều số — `[^1, ^4]` phải ra một chip "1, 4", không phải hai chip chồng lên
 *  nhau cùng start/end.
 */
export function cacMarker(text: string): Marker[] {
  const ra: Marker[] = [];
  for (const m of text.matchAll(CITE_RE)) {
    const start = m.index ?? 0;
    ra.push({
      so: [...m[0].matchAll(_SO_TRONG_CUM)].map((s) => Number(s[0])),
      start,
      end: start + m[0].length,
    });
  }
  return ra;
}

// ── Tách khối (theo DÒNG) ────────────────────────────────────────────────────

export type Khoi =
  | { kind: "section"; icon: string; title: string }
  | { kind: "bullet"; depth: number; body: string }
  | { kind: "olist"; num: string; body: string }
  | { kind: "para"; body: string };

// Đo được đúng ba dạng gạch đầu dòng trong sổ cái: "- ", "*   ", "    *   " (dạng cuối là bullet
// LỒNG). `\s+` sau dấu là bắt buộc — nhờ nó "**Phát biểu:**" đầu dòng không bị nhận nhầm thành
// bullet, vì sau dấu * thứ nhất là dấu * chứ không phải khoảng trắng.
const _BULLET_RE = /^([ \t]*)[*-][ \t]+(.*)$/;
const _OLIST_RE = /^([ \t]*)(\d+)\.[ \t]+(.*)$/;
// Model không phải lúc nào cũng viết tiêu đề mục trơn như prompt ép: đã gặp `💡 **Kiến thức chung:**` trên prod
// (29/10/2026), nên cho phép `**` đứng trước emoji và bóc dấu in đậm + dấu `:` cuối ở `sectionTitle`.
const _SECTION_RE = /^(?:\*\*)?(📎|📚|💡)[ \t]*(.*)$/u;

/** Tiêu đề mục chỉ là nhãn ngắn, không có in đậm hợp lệ bên trong: bỏ hết `**` là an toàn. */
function sectionTitle(raw: string): string {
  return raw.replace(/\*\*/g, "").trim().replace(/:$/, "").trim();
}

/** Một DÒNG → loại khối của nó, đã bóc phần dấu hiệu ở đầu dòng.
 *
 *  Nhận vào một dòng chứ không phải cả đoạn, vì công thức xen giữa dòng: `AnswerText` phải gom dòng
 *  từ các mẩu mà `splitMath()` trả về rồi mới hỏi tới đây. Hệ quả cần nhớ: phần chữ đầu dòng có thể
 *  chỉ là đúng dấu hiệu và không còn gì khác — dòng `- $x = 1$` cho vào đây là chuỗi `"- "`, phải ra
 *  bullet với `body` rỗng chứ không phải một đoạn văn chứa dấu gạch ngang.
 */
export function tachDong(line: string): Khoi {
  const sec = _SECTION_RE.exec(line.trim());
  if (sec) return { kind: "section", icon: sec[1], title: sectionTitle(sec[2]) };

  const bul = _BULLET_RE.exec(line);
  if (bul) {
    // Thụt 4 khoảng trắng = một cấp (dạng đo được: "    *   "). Tab tính như 4.
    const indent = bul[1].replace(/\t/g, "    ").length;
    return { kind: "bullet", depth: Math.floor(indent / 4), body: bul[2] };
  }
  const ol = _OLIST_RE.exec(line);
  if (ol) return { kind: "olist", num: ol[2], body: ol[3] };

  return { kind: "para", body: line };
}

// ── Gom mẩu thành dòng ───────────────────────────────────────────────────────

export type Manh = { kind: "txt"; body: string } | { kind: "math"; latex: string };
export type Dong = { kind: "khoi"; latex: string } | { kind: "dong"; manh: Manh[] };

/** Kết quả của `splitMath()` → danh sách DÒNG. Công thức khối tự đứng riêng thành một mục.
 *
 *  Đây là chỗ khó nhất của cả module và là lý do nó nằm ở đây chứ không trong component: công thức
 *  cắt phần chữ của MỘT dòng thành nhiều mẩu, nên không thể tách dòng bằng cách split("\n") trên
 *  chuỗi gốc — phải đi tuần tự và đóng dòng mỗi khi gặp \n hoặc công thức khối.
 */
export function gomDong(segs: MathSeg[]): Dong[] {
  const ra: Dong[] = [];
  let dong: Manh[] = [];

  const dongXong = () => {
    if (!dong.length) return;
    // Dòng chỉ toàn khoảng trắng thì bỏ hẳn: mỗi khối tự mang lề trên khi render, giữ lại chỉ đẻ ra
    // đoạn văn rỗng. Model THẬT sinh ra dòng như vậy (đo trên luồng thật 07/08/2026) và một dấu cách
    // vẫn là chuỗi truthy, nên phép thử `if (mẩu)` khi tách dòng KHÔNG đủ.
    // Phải xét CẢ dòng chứ không chỉ từng mẩu: "$a$ $b$" có mẩu " " ở giữa, dấu cách đó là thật.
    if (!dong.every((m) => m.kind === "txt" && !m.body.trim())) {
      ra.push({ kind: "dong", manh: dong });
    }
    dong = [];
  };

  let sauKhoi = false;
  for (const seg of segs) {
    if (seg.kind === "display") {
      dongXong();
      ra.push({ kind: "khoi", latex: seg.body });
      sauKhoi = true;
      continue;
    }
    if (seg.kind === "inline") {
      dong.push({ kind: "math", latex: seg.body });
      sauKhoi = false;
      continue;
    }
    let body = seg.body;
    if (sauKhoi && body.startsWith("\n")) body = body.slice(1); // \n ngay SAU $$ chỉ là dấu ngắt
    sauKhoi = false;
    if (!body) continue;
    body.split("\n").forEach((s, i) => {
      if (i > 0) dongXong();
      if (s) dong.push({ kind: "txt", body: s });
    });
  }
  dongXong();
  return ra;
}

// ── Tách trong dòng (in đậm + chip trích dẫn) ────────────────────────────────

export type Inline =
  | { kind: "text"; body: string }
  | { kind: "bold"; body: string }
  | { kind: "cite"; so: number[] };

// `[^*]+` chứ không phải `.+?`: chặn một dấu ** lẻ nuốt hết phần còn lại của dòng cho tới cặp ** ở
// mãi đâu đó. Không khép cặp ⇒ không khớp ⇒ ở nguyên dạng chữ, đúng như người dùng đã gõ.
const _BOLD_RE = /\*\*([^*]+)\*\*/g;

/** Một dòng → các mẩu chữ / in đậm / chip. Hai loại chồng lấn nhau thì cái BẮT ĐẦU TRƯỚC thắng. */
export function tachInline(body: string): Inline[] {
  type Hit = { start: number; end: number; seg: Inline };
  const hits: Hit[] = [];

  for (const m of body.matchAll(_BOLD_RE)) {
    const start = m.index ?? 0;
    hits.push({ start, end: start + m[0].length, seg: { kind: "bold", body: m[1] } });
  }
  for (const c of cacMarker(body)) {
    hits.push({ start: c.start, end: c.end, seg: { kind: "cite", so: c.so } });
  }
  hits.sort((a, b) => a.start - b.start);

  const ra: Inline[] = [];
  let last = 0;
  for (const h of hits) {
    if (h.start < last) continue; // chồng lấn với mẩu vừa lấy → bỏ
    if (h.start > last) ra.push({ kind: "text", body: body.slice(last, h.start) });
    ra.push(h.seg);
    last = h.end;
  }
  if (last < body.length) ra.push({ kind: "text", body: body.slice(last) });
  return ra;
}
