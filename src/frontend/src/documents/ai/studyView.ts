// Hàm thuần cho màn mở đầu panel Hỏi AI: khối "Tài liệu này nói về gì?", câu gợi ý, trạng thái ô hỏi và lịch poll.
// Mọi câu chữ theo trạng thái bản đọc nằm ở đây, để hai bố cục (panel desktop, sheet điện thoại) nói cùng một câu.
import type { DocumentAiState } from "../../lib/api";

export type SummaryBlock =
  | { kind: "text"; text: string; caption: string }  // mô tả của người đăng hoặc tóm tắt AI
  | { kind: "loading"; caption: string }             // khung chờ + chú thích đang làm gì
  | { kind: "message"; text: string };               // không có gì để hiện, nói vì sao

const READING = new Set(["none", "queued", "extracting", "embedding"]);

function failedText(reason: string | null): string {
  switch (reason) {
    case "no_text":
      return "File không có chữ nào để AI đọc.";
    case "no_text_and_vision_quota":
      return "Hôm nay hệ thống đã hết lượt đọc trang scan, mời quay lại vào ngày mai.";
    case "file_missing":
      return "Không tìm thấy file gốc của tài liệu này.";
    default:
      return "AI chưa đọc được tài liệu này, mời quay lại sau vài giờ.";
  }
}

function unsupportedText(reason: string | null): string {
  return reason === "link"
    ? "Tài liệu này là một đường liên kết nên AI không đọc được nội dung bên trong."
    : "AI chưa đọc được loại file này.";
}

const USER_DAY_CAP = "Hôm nay bạn đã mở AI cho nhiều tài liệu mới, mời quay lại vào ngày mai.";

/** Khối tóm tắt. Mô tả của người đăng (khác rỗng) LUÔN thắng tóm tắt AI, quyết lúc đọc: người đăng thêm mô tả sau
 *  khi AI đã tóm tắt thì mô tả vẫn hiện (`document_study`). `ai` null = GET đầu chưa về. */
export function summaryBlock(ai: DocumentAiState | null, description: string | null, loggedIn: boolean): SummaryBlock {
  const desc = description?.trim();
  if (desc) return { kind: "text", text: desc, caption: "Mô tả kèm tài liệu" };
  if (!ai) return { kind: "loading", caption: "" };

  const { read, study } = ai;
  if (study?.status === "ready" && study.summary) {
    const from = read.page_count ? ` từ ${read.page_count} trang` : "";
    return { kind: "text", text: study.summary, caption: `AI tóm tắt${from} · có thể chưa chính xác` };
  }
  if (read.status === "unsupported") return { kind: "message", text: unsupportedText(read.reason) };
  if (read.status === "failed") return { kind: "message", text: failedText(read.reason) };
  // Khách không kích hoạt đọc: chưa ai đăng nhập mở thì không có gì để hiện.
  if (!loggedIn) return { kind: "message", text: "Đăng nhập để AI đọc và tóm tắt tài liệu này." };
  if (read.reason === "user_day_cap") return { kind: "message", text: USER_DAY_CAP };
  if (read.status === "updating") return { kind: "loading", caption: "Tài liệu đang được cập nhật…" };
  if (READING.has(read.status)) return { kind: "loading", caption: "AI đang đọc tài liệu…" };
  if (!study || study.status === "generating") return { kind: "loading", caption: "AI đang tóm tắt…" };
  if (study.status === "failed") {
    return { kind: "message", text: "Chưa tóm tắt được tài liệu này. Bạn vẫn hỏi AI được ở ô bên dưới." };
  }
  return { kind: "message", text: "Tài liệu chưa có mô tả." };
}

/** Câu gợi ý đã cache, và có nên vẽ khung chờ thay cho chúng không. */
export function suggestionsView(ai: DocumentAiState | null, loggedIn: boolean): { questions: string[]; loading: boolean } {
  if (!ai) return { questions: [], loading: true };
  const { read, study } = ai;
  if (study?.status === "ready") return { questions: study.questions, loading: false };
  const working = loggedIn && read.reason !== "user_day_cap" && (
    READING.has(read.status) || read.status === "updating" ||
    (read.status === "ready" && (!study || study.status === "generating"))
  );
  return { questions: [], loading: working };
}

export type ComposerState =
  | { kind: "ready" }
  | { kind: "guest" }                    // ô hỏi thành nút "Đăng nhập để hỏi AI"
  | { kind: "locked"; reason: string };

/** Ô hỏi mở được chưa. Tài liệu không đọc được thì khoá với MỌI người, kể cả khách: mời khách đăng nhập để hỏi một
 *  tài liệu không hỏi được là lừa. */
export function composerState(ai: DocumentAiState | null, loggedIn: boolean): ComposerState {
  const read = ai?.read;
  if (read?.status === "unsupported") return { kind: "locked", reason: unsupportedText(read.reason) };
  if (read?.status === "failed") return { kind: "locked", reason: failedText(read.reason) };
  if (!loggedIn) return { kind: "guest" };
  if (!read) return { kind: "locked", reason: "Đang tải…" };
  if (read.status === "ready") return { kind: "ready" };
  if (read.reason === "user_day_cap") return { kind: "locked", reason: USER_DAY_CAP };
  if (read.status === "updating") {
    return { kind: "locked", reason: "Tài liệu đang được cập nhật, mời hỏi lại sau ít phút." };
  }
  return { kind: "locked", reason: "AI đang đọc tài liệu, đợi một chút nhé…" };
}

// Poll: 2s trong 3 phút đầu (đọc một tài liệu thường xong trong vài chục giây), rồi 10s tới phút thứ 10, sau đó
// dừng và hiện nút "Tải lại". Mốc tính từ lúc kích hoạt, không từ lần poll trước.
export const POLL_FAST_MS = 2_000;
export const POLL_SLOW_MS = 10_000;
export const POLL_FAST_FOR_MS = 3 * 60_000;
export const POLL_FOR_MS = 10 * 60_000;

/** Còn việc nền nào đang chạy mà giao diện phải chờ không. Khách không poll: GET không bao giờ kích hoạt việc gì. */
export function needsPoll(ai: DocumentAiState | null, loggedIn: boolean): boolean {
  if (!ai || !loggedIn) return false;
  const { read, study } = ai;
  if (read.reason === "user_day_cap") return false;
  if (read.status === "queued" || read.status === "extracting" || read.status === "embedding") return true;
  if (read.status === "updating") return true;
  return read.status === "ready" && (!study || study.status === "generating");
}

/** Khoảng chờ tới lần poll sau; null = đã poll đủ lâu, dừng. */
export function pollDelay(elapsedMs: number): number | null {
  if (elapsedMs < POLL_FAST_FOR_MS) return POLL_FAST_MS;
  if (elapsedMs < POLL_FOR_MS) return POLL_SLOW_MS;
  return null;
}
