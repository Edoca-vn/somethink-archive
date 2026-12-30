// Hàm thuần cho file đính kèm ở /chat (Plan B). Tách khỏi `useAttachments.ts`/`AttachmentBar.tsx` vì vitest chạy
// môi trường `node`, đúng lệ của `history.ts` và `nguonTaiLieu.ts`.
import type { ChatAttachment, ChatAttachmentStats } from "../lib/api";

/** Các trạng thái còn đang xử lý nền: giao diện poll tới khi file ra `ready` hoặc `failed`. */
export const PROCESSING_STATUSES: readonly ChatAttachment["status"][] = ["uploaded", "extracting", "embedding"];

export function isProcessing(a: Pick<ChatAttachment, "status">): boolean {
  return PROCESSING_STATUSES.includes(a.status);
}

/** "tr. 3" hoặc "tr. 3–4". `null` khi đoạn không mang số trang. */
export function pageLabel(from: number | null | undefined, to?: number | null): string | null {
  if (from == null) return null;
  return to == null || to === from ? `tr. ${from}` : `tr. ${from}–${to}`;
}

/** [2, 5, 6, 7] → "tr. 2, 5–7". */
function pageRanges(pages: number[]): string {
  const ra: string[] = [];
  let i = 0;
  while (i < pages.length) {
    let j = i;
    while (j + 1 < pages.length && pages[j + 1] === pages[j] + 1) j++;
    ra.push(i === j ? `${pages[i]}` : `${pages[i]}–${pages[j]}`);
    i = j + 1;
  }
  return `tr. ${ra.join(", ")}`;
}

// Khoá khớp `attachment_pipeline.SKIP_REASONS`. Câu không ghi số trần: trần đổi được qua env, số thật chỉ
// backend biết. Lý do lạ (backend thêm sau) dồn vào nhóm "không đọc được" thay vì biến mất.
const SKIP_GROUPS: { reasons: string[]; label: string }[] = [
  { reasons: ["vision_file_cap"], label: "quá số trang scan được đọc cho một file" },
  { reasons: ["vision_user_day"], label: "hôm nay bạn đã hết lượt đọc trang scan" },
  { reasons: ["vision_global_day"], label: "hôm nay hệ thống đã hết lượt đọc trang scan" },
  { reasons: ["vision_failed", "vision_truncated"], label: "trang scan không đọc được" },
  { reasons: ["over_char_cap"], label: "file quá dài, phần sau không được đọc" },
];
const KNOWN_REASONS = new Set(SKIP_GROUPS.flatMap((g) => g.reasons));
const FALLBACK_GROUP = 3;

/** Câu báo những phần của file trợ giảng KHÔNG đọc được, mỗi lý do một dòng. `null` = đọc trọn file. */
export function skippedSummary(stats: ChatAttachmentStats | null | undefined): string | null {
  if (!stats) return null;
  const skipped = stats.skipped ?? {};
  const theoNhom: number[][] = SKIP_GROUPS.map((g) => g.reasons.flatMap((r) => skipped[r] ?? []));
  for (const [r, pages] of Object.entries(skipped)) {
    if (!KNOWN_REASONS.has(r)) theoNhom[FALLBACK_GROUP].push(...(pages ?? []));
  }

  const dong: string[] = [];
  theoNhom.forEach((pages, i) => {
    const uniq = [...new Set(pages)].sort((a, b) => a - b);
    if (uniq.length) dong.push(`Bỏ qua ${pageRanges(uniq)}: ${SKIP_GROUPS[i].label}.`);
  });
  // `truncated` = chữ vượt trần ký tự lúc ghép, phần đuôi bị cắt giữa chừng. Đã có dòng `over_char_cap` thì
  // câu đó đã nói đủ.
  if (stats.truncated && !(skipped.over_char_cap ?? []).length) {
    dong.push("File quá dài, phần cuối không được đọc.");
  }
  return dong.length ? dong.join("\n") : null;
}
