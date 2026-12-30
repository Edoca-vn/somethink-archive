// Hàm thuần của tab "Quota & Chi phí" (Đợt 18) — tách khỏi billing-tab.tsx để test không cần DOM.
// Định nghĩa từng con số nằm ở backend (src/backend/app/billing.py); ở đây chỉ định dạng và gom.
import type {
  BillingAccount, BillingDay, BillingOtherTotals, BillingReport, BillingTerm, BillingUsageRow,
} from "../../lib/api";
import { DOC_TYPE_LABELS } from "../../app/components/docTypeMeta";

const VI = "vi-VN";
const VN_TZ = "Asia/Ho_Chi_Minh";

// Ba nguồn trả token cho một lượt chat, theo thứ tự chồng cột từ dưới lên.
export const SOURCE_ORDER = ["free", "reward", "admin"] as const;
export type SourceKey = (typeof SOURCE_ORDER)[number];

export function formatTokens(n: number): string {
  return n.toLocaleString(VI);
}

/** USD ước tính. Số dương dưới 1 xu KHÔNG in "0,00 US$" — đọc như miễn phí, trong khi chỉ là rất nhỏ. */
export function formatUsd(v: number | null | undefined): string {
  if (v == null) return "—";
  if (v > 0 && v < 0.01) return "< 0,01 US$";
  return `${v.toLocaleString(VI, { minimumFractionDigits: 2, maximumFractionDigits: 2 })} US$`;
}

/** "2026-08-21" → "21/08/2026". Chỉ cho ngày thuần (đã là ngày giờ VN từ backend). */
export function formatDate(iso: string): string {
  const [y, m, d] = iso.slice(0, 10).split("-");
  return `${d}/${m}/${y}`;
}

/** "2026-08-21" → "21/08" — nhãn trục ngày của biểu đồ. */
export function formatDayMonth(iso: string): string {
  return formatDate(iso).slice(0, 5);
}

/** Mốc thời gian đầy đủ (timestamptz) → ngày theo giờ VN. Cắt 10 ký tự đầu là lấy ngày UTC: tài khoản tạo
 *  lúc 00:30 giờ VN sẽ hiện thành hôm trước. */
export function formatTimestampDate(iso: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString(VI, { day: "2-digit", month: "2-digit", year: "numeric", timeZone: VN_TZ });
}

/** Kỳ → "26/07–31/12/2026". Kỳ ngân sách không bao giờ vắt qua năm, nhưng vẫn in đủ năm nếu có. */
export function termRange(term: Pick<BillingTerm, "start" | "end">): string {
  const [sy, sm, sd] = term.start.split("-");
  const [ey, em, ed] = term.end.split("-");
  return sy === ey ? `${sd}/${sm}–${ed}/${em}/${ey}` : `${sd}/${sm}/${sy}–${ed}/${em}/${ey}`;
}

/** So một lượng token/ngày với trần chung gộp vào + ra — "gấp 8,8 lần" hoặc "bằng 45%". */
export function compareToDailyCap(tokens: number, limits: BillingReport["limits"]): string {
  const cap = limits.daily_input + limits.daily_output;
  const ratio = cap > 0 ? tokens / cap : 0;
  if (ratio > 1) return `gấp ${ratio.toLocaleString(VI, { maximumFractionDigits: 1 })} lần`;
  return `bằng ${Math.round(ratio * 100)}%`;
}

/** "x / 45.000", hoặc "—" khi không áp dụng (admin, hoặc kỳ chưa có hạn mức theo kỳ). */
export function freeQuotaUsage(used: number | null, quota: number): string {
  return used == null ? "—" : `${formatTokens(used)} / ${formatTokens(quota)}`;
}

/** Chú thích ô "Miễn phí kỳ đã dùng" khi một phần là trừ nợ thu hồi (Đợt 18.2), không phải token chat. */
export function repaidNote(repaidTerm: number): string | null {
  return repaidTerm > 0 ? `gồm ${formatTokens(repaidTerm)} token trừ nợ thu hồi` : null;
}

export function splitAccounts(accounts: BillingAccount[]): { users: BillingAccount[]; admins: BillingAccount[] } {
  return { users: accounts.filter((a) => !a.is_admin), admins: accounts.filter((a) => a.is_admin) };
}

export function dayTotal(day: Pick<BillingDay, SourceKey>): number {
  return SOURCE_ORDER.reduce((sum, key) => sum + day[key], 0);
}

export function blockedTotals(days: BillingDay[]): { system: number; account: number } {
  return days.reduce(
    (sum, d) => ({ system: sum.system + d.blocked.system, account: sum.account + d.blocked.account }),
    { system: 0, account: 0 },
  );
}

/** Đoạn trên cùng CÓ token của một cột chồng — chỉ đoạn này được bo góc. Ngày không có token → null. */
export function topSegment(day: Pick<BillingDay, SourceKey>): SourceKey | null {
  for (let i = SOURCE_ORDER.length - 1; i >= 0; i--) {
    if (day[SOURCE_ORDER[i]] > 0) return SOURCE_ORDER[i];
  }
  return null;
}

/** Đoạn dưới cùng CÓ token — đoạn này nằm sát đường gốc nên không chừa khe bên dưới. */
export function bottomSegment(day: Pick<BillingDay, SourceKey>): SourceKey | null {
  return SOURCE_ORDER.find((key) => day[key] > 0) ?? null;
}

/** Dòng "lệch đề xuất": mức admin quyết so với mức hệ thống gợi ý, trên các lượt quyết trong kỳ. */
export function decisionSummary(d: BillingReport["fund"]["decisions"], termLabel: string): string {
  if (d.count === 0) return `Chưa có lượt quyết thưởng nào của admin trong ${termLabel}.`;
  const above = d.above.count > 0 ? ` (+${formatTokens(d.above.tokens)} token)` : "";
  const below = d.below.count > 0 ? ` (−${formatTokens(d.below.tokens)} token)` : "";
  return [
    `${d.count} lượt quyết thưởng trong ${termLabel}`,
    `${d.with_suggestion} lượt có mức đề xuất`,
    `${d.above.count} lượt cao hơn đề xuất${above}`,
    `${d.below.count} lượt thấp hơn${below}`,
  ].join(" · ") + ".";
}

/** Dòng "Hôm nay" dưới biểu đồ. `today` là số trần chung đang đếm (mọi lượt), `day` là cột hôm nay đã chia
 *  nguồn. Trần chung đếm CẢ lượt kho lẫn admin — nói ra để khỏi tưởng kho nằm ngoài con số này. */
export function todaySummary(
  today: BillingReport["usage"]["today"],
  day: Pick<BillingDay, SourceKey> | undefined,
  limits: BillingReport["limits"],
): string {
  const total = today.input + today.output;
  if (total === 0) {
    return `Hôm nay chưa dùng token nào — trần chung ${formatTokens(limits.daily_input)} vào · `
      + `${formatTokens(limits.daily_output)} ra.`;
  }
  const head = `Hôm nay: vào ${formatTokens(today.input)} / ${formatTokens(limits.daily_input)} · `
    + `ra ${formatTokens(today.output)} / ${formatTokens(limits.daily_output)}.`;
  const parts = [
    day && day.reward > 0 ? `${formatTokens(day.reward)} token từ kho thưởng` : null,
    day && day.admin > 0 ? `${formatTokens(day.admin)} token của admin` : null,
  ].filter(Boolean);
  if (parts.length === 0) return head;
  return `${head} Trong ${formatTokens(total)} token này có ${parts.join(" và ")} — trần chung đếm cả phần đó.`;
}

/** Tên model trong cảnh báo "chưa có giá"; null là lượt có token sinh mà sổ không ghi model. */
export function modelLabel(model: string | null): string {
  return model ?? "không ghi model";
}

// ── Gọi Gemini ngoài chat (Đợt 18.1) ─────────────────────────────────────────

/** Tên khoản của một dòng bảng ngoài chat. */
export function usageRowLabel(row: Pick<BillingUsageRow, "kind" | "doc_type">): string {
  switch (row.kind) {
    case "label":
      return `Gắn nhãn — ${row.doc_type ? DOC_TYPE_LABELS[row.doc_type] ?? row.doc_type : "không rõ loại"}`;
    case "pick_course":
      return "Chọn môn cho bộ tài liệu";
    case "extract_chat_attachment":
      return "Đọc trang scan PDF đính kèm";
    case "extract_document_read":
      return "Đọc trang scan tài liệu cho Hỏi AI";
    case "document_study":
      return "Tóm tắt + câu gợi ý tài liệu";
    case "embed_document":
      return "Embed tài liệu";
    case "embed_chat_query":
      return "Embed câu hỏi chat";
    case "embed_chat_attachment":
      return "Embed PDF đính kèm";
    case "embed_document_read":
      return "Embed tài liệu cho Hỏi AI";
  }
}

/** Số lượt kèm đơn vị đúng nghĩa: embed tài liệu/PDF đính kèm/bản đọc đếm chunk, embed câu hỏi đếm câu. */
export function usageCountLabel(row: Pick<BillingUsageRow, "kind" | "calls">): string {
  const unit = row.kind === "embed_document" || row.kind === "embed_chat_attachment"
    || row.kind === "embed_document_read" ? "chunk"
    : row.kind === "embed_chat_query" ? "câu hỏi" : "lượt";
  return `${formatTokens(row.calls)} ${unit}`;
}

/** Ô token của bảng ngoài chat: null → gạch ngang (embed không có token ra); số ước tính mang "≈". */
export function usageTokens(value: number | null, estimated: boolean): string {
  if (value == null) return "—";
  return estimated ? `≈ ${formatTokens(value)}` : formatTokens(value);
}

/** Token ra kể cả thinking — Google tính thinking theo giá đầu ra. Dòng embed không có token ra → null. */
export function outputWithThinking(row: Pick<BillingUsageRow, "output_tokens" | "thinking_tokens">): number | null {
  return row.output_tokens == null ? null : row.output_tokens + (row.thinking_tokens ?? 0);
}

/**
 * Dòng phụ của thẻ tổng chi phí. Embedding luôn mang "≈" vì token quy từ số ký tự; PDF đính kèm (đọc trang scan +
 * embed file) cũng vậy vì có phần embed. Khoản PDF chỉ hiện khi có tiền, cho dòng phụ khỏi dài lúc chưa ai gửi file.
 */
export function costBreakdown(chatUsd: number, labelUsd: number, embedUsd: number, attachmentUsd: number,
  documentAiUsd = 0): string {
  const parts = [`chat ${formatUsd(chatUsd)}`, `gắn nhãn ${formatUsd(labelUsd)}`, `embedding ≈ ${formatUsd(embedUsd)}`];
  if (attachmentUsd > 0) parts.push(`PDF đính kèm ≈ ${formatUsd(attachmentUsd)}`);
  if (documentAiUsd > 0) parts.push(`đọc tài liệu cho Hỏi AI ≈ ${formatUsd(documentAiUsd)}`);
  return parts.join(" · ");
}

/** Tổng tiền ngoài chat của một khoảng: bốn nhóm cộng lại. */
export function otherTotalUsd(t: Pick<BillingOtherTotals, "label_usd" | "embed_usd" | "attachment_usd"
  | "document_ai_usd">): number {
  return t.label_usd + t.embed_usd + t.attachment_usd + t.document_ai_usd;
}

/** Sổ ai_usage bắt đầu đếm từ lần triển khai Đợt 18.1; embed câu hỏi chat thì suy lại được từ sổ chat. */
export function trackedSinceNote(trackedSince: string | null): string {
  if (!trackedSince) {
    return "Sổ gắn nhãn và embed tài liệu chưa có dòng nào — bắt đầu đếm từ lần triển khai này.";
  }
  return `Gắn nhãn và embed tài liệu đo từ ${formatDate(trackedSince)}; embed câu hỏi chat tính lại được từ đầu.`;
}

/** Chú thích cột "Gắn nhãn trong kỳ" ở bảng tài khoản. */
export function labelCallsHint(trackedSince: string | null): string {
  const since = trackedSince ? `Đo từ ${formatDate(trackedSince)}.` : "Sổ chưa có dòng nào.";
  return `Lượt Gemini gắn nhãn và chọn môn lúc upload, kể cả lượt không đăng tài liệu. ${since}`;
}
