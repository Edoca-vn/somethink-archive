/**
 * Text hiệu lực của một block gốc MinerU.
 *
 * ⚠️ BẢN SAO TS của `app/blocks.py::block_text` / `table_to_text`. Preview "Nội dung chunk" ở trang
 * duyệt và chunk THẬT do `scripts/chunk_documents.py` cắt PHẢI ra cùng một chuỗi — lệch nhau là admin
 * duyệt một đằng, RAG nhận một nẻo. Sửa bên nào cũng phải sửa bên kia.
 *
 * MinerU KHÔNG để nội dung ở cùng một chỗ cho mọi loại block — có tới 4 đường:
 *   text/header/equation/footer/page_number/aside_text → "text"
 *   table                             → "table_body" (HTML <table>), "text" RỖNG
 *   code                              → "code_body" (đã bọc ```lang…```), KHÔNG có key "text"
 *   image/chart                       → không có text (nội dung nằm trong ảnh crop)
 * NGOÀI RA block table/image/chart/code còn 2 MẢNG string riêng — và ta CHỈ đọc một trong hai:
 *   <type>_caption  — đoạn văn ngay TRÊN. Tên gọi đánh lừa: MinerU hút cả ĐỀ BÀI vào đây
 *                     ("Câu 3. X là đại lượng ngẫu nhiên tuân theo phân phối Poisson…"). ĐỌC.
 *   <type>_footnote — đoạn văn ngay DƯỚI. KHÔNG đọc: 15/21 chuỗi đã có sẵn nguyên văn ở một block
 *                     "text" cùng tài liệu → nạp vào chỉ nhân đôi nội dung trong chunk.
 * Với image/chart thì caption là thứ DUY NHẤT vào được chunk (crop không có text).
 */
import type { OcrBlock } from "../../lib/api";

const TR_RE = /<tr[^>]*>([\s\S]*?)<\/tr>/gi;
const TD_RE = /<t[dh][^>]*>([\s\S]*?)<\/t[dh]>/gi;
const TAG_RE = /<[^>]+>/g;

function unescapeHtml(s: string): string {
  const el = document.createElement("textarea");
  el.innerHTML = s;
  return el.value;
}

function cleanCell(raw: string): string {
  // Bỏ tag lồng (<br>, <b>…) TRƯỚC rồi mới unescape — ngược lại thì "&lt;div&gt;" có thật trong dữ
  // liệu sẽ biến thành tag thật rồi bị xoá oan.
  return unescapeHtml(raw.replace(TAG_RE, " ")).replace(/\s+/g, " ").trim();
}

/** HTML <table> của MinerU → text phẳng, mỗi dòng một <tr>, các ô nối bằng ' | '. */
export function tableToText(tableBody: string): string {
  const rows: string[] = [];
  for (const tr of (tableBody || "").matchAll(TR_RE)) {
    const cells = [...tr[1].matchAll(TD_RE)].map((m) => cleanCell(m[1])).filter(Boolean);
    if (cells.length) rows.push(cells.join(" | "));
  }
  if (rows.length) return rows.join("\n");
  return cleanCell(tableBody || ""); // bảng lạ không khớp <tr>/<td> → vớt bằng strip tag
}

const FENCE_RE = /^```[^\n]*\n([\s\S]*?)\n?```$/;

/**
 * ```lang\n…\n``` → phần thân. Bỏ fence vì nhãn ngôn ngữ MinerU đoán SAI hết (code R gắn 'julia',
 * pseudo-code Java gắn 'solidity') — nhét nhãn sai vào vector chỉ thêm nhiễu. Không khớp mẫu → trả
 * nguyên chuỗi: xấu chứ không mất dữ liệu.
 */
export function stripCodeFence(body: string): string {
  const s = (body || "").trim();
  const m = FENCE_RE.exec(s);
  return m ? m[1].trim() : s;
}

/** Mảng string phụ của MinerU (<type>_caption / <type>_footnote) → text, mỗi phần tử một dòng. */
function joined(block: OcrBlock, key: string): string {
  const v = (block as unknown as Record<string, unknown>)[key];
  if (Array.isArray(v)) return v.filter((s): s is string => typeof s === "string" && !!s.trim()).map((s) => s.trim()).join("\n");
  return typeof v === "string" ? v.trim() : "";
}

/** Text hiệu lực của block gốc (CHƯA áp verdict/replacement — xem effText trong BlockPane). */
export function blockText(block: OcrBlock): string {
  const t = block.type || "";
  let core: string;
  if (t === "table") core = tableToText(block.table_body || "") || (block.text ?? "");
  else if (t === "code") core = stripCodeFence(block.code_body || "");
  else if (t === "image" || t === "chart") core = "";
  else core = block.text ?? "";
  // caption đứng TRƯỚC thân, đúng thứ tự đọc trên giấy (đề bài dẫn vào bảng/hình).
  const caption = joined(block, `${t}_caption`);
  return caption && core ? `${caption}\n${core}` : caption || core;
}
