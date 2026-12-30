// Hàm thuần của hội thoại trong panel Hỏi AI trên trang tài liệu. Tách khỏi hook/component vì vitest chạy môi
// trường `node`, đúng lệ của `chat/history.ts` và `chat/attachments.ts`.
//
// Số `[^n]` trong câu trả lời là số THỨ TỰ đoạn của CHÍNH lượt đó (1..k, `document_chat.build_snapshot`), không phải
// số bền như /chat. Nên chip trang tra trong `excerpts` của lượt, không bao giờ của cả hội thoại.
import type { ChatFeedback, DocumentChatTurn, DocumentExcerpt } from "../../lib/api";
import { CITE_RE } from "../../chat/answerBlocks";
import { pageLabel } from "../../chat/attachments";

export type DocTurn = {
  query: string;
  answer: string;
  excerpts: DocumentExcerpt[];
  // null = chưa nhận event `start`: backend còn đang embed câu hỏi và chọn đoạn.
  mode: "generate" | "list" | null;
  notice: string | null;          // câu báo của lượt hạ cấp (hết hạn mức)
  answerId: string | null;        // khoá để chấm 👍/👎
  finishReason: string | null;
  retryDelay: number | null;      // Gemini quá tải, đang chờ thử lại
  error: string | null;
  interrupted: boolean;           // người dùng bấm Dừng
  done: boolean;
  feedback: ChatFeedback | null;
};

export function newTurn(query: string): DocTurn {
  return {
    query, answer: "", excerpts: [], mode: null, notice: null, answerId: null, finishReason: null,
    retryDelay: null, error: null, interrupted: false, done: false, feedback: null,
  };
}

export function turnFromHistory(t: DocumentChatTurn): DocTurn {
  return {
    query: t.query,
    answer: t.answer ?? "",
    excerpts: t.excerpts,
    mode: t.mode,
    notice: t.notice,
    answerId: t.answer_id,
    finishReason: t.finish_reason,
    retryDelay: null,
    // Backend không phơi thông điệp lỗi thô của lượt cũ, chỉ cờ `failed`.
    error: t.failed ? "AI chưa trả lời được câu này, mời hỏi lại." : null,
    interrupted: t.interrupted,
    done: true,
    feedback: t.feedback,
  };
}

/** Số `[^n]` → nhãn chip "tr. a" / "tr. a–b". Đoạn không mang số trang (file chữ, notebook) không có mục nào:
 *  marker của nó không vẽ thành chip. */
export function citeLabels(excerpts: DocumentExcerpt[]): Record<number, string> {
  const out: Record<number, string> = {};
  for (const e of excerpts) {
    const label = pageLabel(e.page_from, e.page_to);
    if (label) out[e.n] = label;
  }
  return out;
}

/** Trang để nhảy tới khi bấm chip `[^n]`: trang ĐẦU của đoạn. */
export function citePage(excerpts: DocumentExcerpt[], n: number): number | null {
  return excerpts.find((e) => e.n === n)?.page_from ?? null;
}

// Ăn cả khoảng trắng NGANG trước marker để "kỹ năng [^1]." ra "kỹ năng (tr. 1).", không ra "kỹ năng (tr. 1) .".
// Không ăn xuống dòng: marker đứng đầu dòng thì dòng đó không được dính vào dòng trên.
const CITE_WITH_SPACE = new RegExp(`[ \\t]*${CITE_RE.source}`, "g");

/** Chữ để chép ra ngoài: `[^n]` thành "(tr. a)", marker không có trang thì bỏ hẳn. */
export function copyText(answer: string, excerpts: DocumentExcerpt[]): string {
  const labels = citeLabels(excerpts);
  return answer
    .replace(CITE_WITH_SPACE, (m, offset: number) => {
      const found = [...m.matchAll(/\d+/g)].map((d) => labels[Number(d[0])]).filter(Boolean);
      const uniq = [...new Set(found)];
      if (!uniq.length) return "";
      const lineStart = offset === 0 || answer[offset - 1] === "\n";
      return `${lineStart ? "" : " "}(${uniq.join(", ")})`;
    })
    .trim();
}

const norm = (s: string) => s.trim().toLowerCase();

/** Câu gợi ý chưa hỏi trong cuộc này, làm chip hỏi tiếp dưới câu trả lời (0 đồng: lấy từ cache `document_study`). */
export function remainingSuggestions(questions: string[], turns: Pick<DocTurn, "query">[], limit = 3): string[] {
  const asked = new Set(turns.map((t) => norm(t.query)));
  return questions.filter((q) => !asked.has(norm(q))).slice(0, limit);
}

/** Dòng chờ trước chữ đầu tiên. Có đoạn rồi thì nói đúng các trang đang đưa cho AI đọc. */
export function waitingLine(turn: Pick<DocTurn, "mode" | "excerpts">): string {
  if (turn.mode === null) return "Đang tìm đoạn liên quan…";
  const paged = turn.excerpts.filter((e) => e.page_from != null);
  if (!paged.length) return "Đang đọc tài liệu…";
  const a = Math.min(...paged.map((e) => e.page_from!));
  const b = Math.max(...paged.map((e) => e.page_to ?? e.page_from!));
  return a === b ? `Đang đọc trang ${a}…` : `Đang đọc trang ${a}–${b}…`;
}

/** Dòng phụ ở đầu màn hội thoại. `page_count` null: file chữ (không có trang) hoặc chưa biết. */
export function threadSubtitle(pageCount: number | null | undefined): string {
  return pageCount ? `Trả lời dựa trên ${pageCount} trang của file này` : "Trả lời dựa trên nội dung file này";
}

export function loginHref(documentId: string): string {
  return `/login?next=${encodeURIComponent(`/documents/${documentId}`)}`;
}
