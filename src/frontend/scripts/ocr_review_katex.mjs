// Bộ kiểm công thức cho đợt duyệt OCR bằng sub-agent (src/backend/scripts/ocr_review_agent.py).
// Đọc check/<id>.json do `ocr_review_agent check` ghi, render từng công thức bằng ĐÚNG katex 0.17 của
// frontend với throwOnError: true — trang duyệt và /chat dùng throwOnError: false nên công thức hỏng
// không ném lỗi mà hiện chữ đỏ, tức là lỗi chỉ lộ ra khi có người nhìn. Ở đây nó phải chặn.
//
// Chạy: node src/frontend/scripts/ocr_review_katex.mjs <work>/check/<id>.json
// Thoát 1 nếu có lỗi và đề ở trạng thái 'ok' (needs_human chỉ in cảnh báo — đề đó không được ký).
import { readFileSync } from "node:fs";
import katex from "katex";

// 🚨 GIỮ ĐỒNG BỘ với src/frontend/src/lib/math.tsx::MATH_RE (bộ tách của trang duyệt, thẻ nguồn, /chat).
const MATH_RE = /\$\$([\s\S]+?)\$\$|\$([^$\n]+?)\$/g;

const path = process.argv[2];
if (!path) {
  console.error("dùng: node ocr_review_katex.mjs <check/<id>.json>");
  process.exit(2);
}
const report = JSON.parse(readFileSync(path, "utf8"));
const problems = [];
// KaTeX in "No character metrics for 'ớ'" qua console.warn cho mọi chữ có dấu — nhiễu, không phải lỗi.
console.warn = () => {};

for (const item of report.math_items ?? []) {
  for (const m of item.text.matchAll(MATH_RE)) {
    const display = m[1] != null;
    // MathBlock bỏ $$ ở hai đầu rồi trim — làm y hệt để lỗi báo ra đúng là lỗi người xem sẽ gặp.
    const latex = (display ? m[1] : m[2]).trim();
    const warnings = [];
    try {
      katex.renderToString(latex, {
        displayMode: display,
        throwOnError: true,
        // Chữ Việt trong công thức (thiếu \text{…}) chỉ là cảnh báo của KaTeX nhưng hiện ra nghiêng, dính
        // chữ, mất dấu cách — coi là lỗi để agent bọc \text{…}. Còn `unknownSymbol` thì bỏ qua: chữ Việt
        // NẰM ĐÚNG trong \text{…} cũng sinh ra nó (KaTeX thiếu bảng đo chữ có dấu) dù trình duyệt vẫn hiện đúng.
        strict: (code, msg) => {
          if (code === "unicodeTextInMathMode") warnings.push(`${code}: ${msg} — bọc chữ bằng \\text{…}`);
          return "ignore";
        },
      });
    } catch (e) {
      problems.push(`${item.where}: ${String(e.message ?? e).split("\n")[0]} | ${m[0].slice(0, 80)}`);
      continue;
    }
    if (warnings.length) problems.push(`${item.where}: ${warnings[0]} | ${m[0].slice(0, 80)}`);
  }
}

const strict = report.status === "ok";
for (const p of problems) console.log(`  ${strict ? "LỖI KaTeX" : "cảnh báo KaTeX"}: ${p}`);
if (problems.length && strict) process.exit(1);
