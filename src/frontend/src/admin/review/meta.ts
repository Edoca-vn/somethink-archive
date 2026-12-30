// Hằng số dùng chung cho trang duyệt block OCR: màu/nhãn theo loại block, nhãn lý do bỏ.
import type { OcrBlock, OcrReason, OcrVerdict, OverrideTextLevel } from "../../lib/api";

export const EDU_BLUE = "#0056b3";

// Quyết định duyệt đang giữ ở client (row non-stale từ server + thao tác mới, auto-save từng cái).
export type LocalReview = {
  verdict: OcrVerdict;
  reason?: OcrReason | null;
  replacement_text?: string | null;
  override_text_level?: OverrideTextLevel | null;
};

// MinerU đánh dấu tiêu đề theo HAI cách không nhất quán, cùng một tài liệu có thể có cả hai:
//   (a) type:"header" (đa số), (b) type:"text" mang text_level 1/2. Cả hai đều là header "tự nhiên".
export function naturalIsHeader(block: OcrBlock): boolean {
  return block.type === "header" || block.text_level === 1 || block.text_level === 2;
}

// Header hiệu lực = override (nếu có) đè tự nhiên. override_text_level dùng NHỊ PHÂN:
//   1/2 = ép Header · 0 = ép Text (hạ 1 block type:"header" nhận nhầm về đoạn thường) · null = tự nhiên.
export function isHeader(block: OcrBlock, review?: LocalReview): boolean {
  const o = review?.override_text_level;
  if (o === 0) return false;
  if (o === 1 || o === 2) return true;
  return naturalIsHeader(block);
}

// Badge "Tiêu đề" cho block header (thay fallback xám thô của type chưa được style riêng).
export const HEADER_COLOR = "#6b7280";
export const HEADER_LABEL = "Tiêu đề";

// Nhãn + màu badge theo LOẠI HIỆU LỰC (đã áp override header). Dùng CHUNG cho BlockCard (pane markdown)
// và PagePane (overlay trên ảnh) để 2 pane luôn đồng bộ khi admin đổi Text↔Header.
export function effectiveBadge(
  block: OcrBlock,
  review?: LocalReview,
): { label: string; color: string; header: boolean } {
  if (isHeader(block, review)) return { label: HEADER_LABEL, color: HEADER_COLOR, header: true };
  // block text/header bị ép về text → hiển thị như "Text"; các type khác giữ nhãn/màu gốc.
  if (block.type === "text" || block.type === "header")
    return { label: blockLabel("text"), color: blockColor("text"), header: false };
  return { label: blockLabel(block.type), color: blockColor(block.type), header: false };
}

// Verdict HIỂN THỊ của một block: quyết định của admin nếu có row, HẾT row mới tới mặc định "bỏ
// theo nhãn" (footer/số trang của giáo trình + slide; server trả danh sách ở `default_removed_blocks`,
// tính bằng app/blocks.py::is_rac). Thứ tự ưu tiên phải khớp `effective_items` bên backend — lệch là
// admin nhìn một đằng, chunker cắt một nẻo.
//
// Dùng CHUNG cho BlockCard và PagePane, cùng lý do với `effectiveBadge`: 2 pane phải nói giống nhau.
// CỐ Ý không có trạng thái riêng cho "máy bỏ": block hiện y như block admin tự bỏ, và nút "Giữ" sẵn
// có chính là đường lật lại (ghi row 'keep', row thắng mặc định — routes/ocr.py::put_reviews).
export function effectiveVerdict(
  index: number,
  review: LocalReview | undefined,
  defaultRemoved: Set<number>,
): OcrVerdict | undefined {
  if (review) return review.verdict;
  return defaultRemoved.has(index) ? "remove" : undefined;
}

// Màu box overlay theo loại block (theo mineru.net: Text xanh, Equation hồng, Image tím).
const BLOCK_COLORS: Record<string, string> = {
  text: "#3b82f6",
  equation: "#ec4899",
  image: "#8b5cf6",
  table: "#f97316",
  chart: "#8b5cf6", // cùng họ ảnh: nội dung nằm trong crop, chỉ caption vào được chunk
  code: "#0d9488",
};

const BLOCK_LABELS: Record<string, string> = {
  text: "Text",
  equation: "Công thức",
  image: "Ảnh",
  table: "Bảng",
  chart: "Biểu đồ",
  code: "Code",
};

export function blockColor(type: string): string {
  return BLOCK_COLORS[type] ?? "#6b7280";
}

export function blockLabel(type: string): string {
  return BLOCK_LABELS[type] ?? type;
}

// ── Ranh giới bài (segmentation) ─────────────────────────────────────────────
// Khoá định danh 1 item (block gốc hoặc block chèn) để đánh dấu/ tra ranh giới bài trong Set/Map.
export type BaiAnchor = { block_index: number | null; insert_id: string | null };

export function anchorKey(a: BaiAnchor): string {
  return a.insert_id != null ? `i:${a.insert_id}` : `b:${a.block_index}`;
}

// Ước lượng số từ cho nhãn "~N từ" ở preview chunk (đủ để admin ước lượng độ dài, không cần token thật).
export function wordCount(text: string): number {
  const t = text.trim();
  return t ? t.split(/\s+/).length : 0;
}

export const REASON_LABELS: Record<OcrReason, string> = {
  handwriting: "Chữ viết tay",
  not_content: "Không phải nội dung",
  ocr_error: "OCR sai",
  unparsed_image: "Ảnh không nhận dạng được",
  other: "Khác",
};

export const REASON_KEYS = Object.keys(REASON_LABELS) as OcrReason[];
