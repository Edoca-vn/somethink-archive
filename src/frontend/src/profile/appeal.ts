// Kháng nghị (Đợt 14) — luật thuần của khung soạn thư, tách khỏi AppealComposer.tsx để test được mà
// không cần dựng component.
//
// 🚨 Backend là nơi CHỐT (app/appeals.py + CHECK của migration 068). Ở đây chỉ để nút Gửi sáng đúng lúc
// và dòng gợi ý nói đúng số ký tự còn thiếu. Lệch với backend thì người dùng nhận một câu 400 rõ ràng
// trong khung soạn, và thư vẫn nằm nguyên trong nháp.

/** Người nhận CỐ ĐỊNH. API không có trường người nhận — đây chỉ là chữ trên chip "Người nhận". */
export const APPEAL_RECIPIENT = "ADMIN Somethink";

export const SUBJECT_MAX_CHARS = 150;
export const BODY_MIN_CHARS = 50;
export const BODY_MAX_CHARS = 5000;

/** Đếm theo KÝ TỰ (code point), khớp `len()` của Python và `char_length` của Postgres. `.length` của
 *  JS đếm đơn vị UTF-16, nên một emoji thành hai và nút Gửi sẽ sáng sớm hơn backend chấp nhận. */
export function charCount(s: string): number {
  return Array.from(s).length;
}

/** Câu lỗi của lá thư, hoặc null nếu gửi được. Cùng bộ câu với app/appeals.py::letter_problem. */
export function appealProblem(subject: string, body: string): string | null {
  const s = subject.trim();
  const b = body.trim();
  if (!s) return "Cần nhập tiêu đề.";
  if (charCount(s) > SUBJECT_MAX_CHARS) return `Tiêu đề tối đa ${SUBJECT_MAX_CHARS} ký tự.`;
  if (charCount(b) < BODY_MIN_CHARS) return `Nội dung cần ít nhất ${BODY_MIN_CHARS} ký tự.`;
  if (charCount(b) > BODY_MAX_CHARS) return "Nội dung tối đa 5.000 ký tự.";
  return null;
}

/** Số ký tự nội dung còn thiếu tới mức tối thiểu; 0 là đủ. */
export function bodyCharsMissing(body: string): number {
  return Math.max(0, BODY_MIN_CHARS - charCount(body.trim()));
}

/** Chữ trên thanh tiêu đề khung soạn — đổi theo ô Tiêu đề, như Gmail. */
export function composerTitle(subject: string): string {
  return subject.trim() || "Kháng nghị mới";
}

export type AppealDraft = { subject: string; body: string };

type DraftStorage = Pick<Storage, "getItem" | "setItem" | "removeItem">;

// Nháp chỉ là tiện ích trên máy này, không phải dữ liệu phải giữ: cửa sổ ẩn danh hay trình duyệt chặn
// storage thì truy cập `localStorage` có thể NÉM LỖI ngay lúc đọc thuộc tính. Không lưu được thì thôi,
// khung soạn vẫn phải chạy.
function browserStorage(): DraftStorage | null {
  try {
    return globalThis.localStorage ?? null;
  } catch {
    return null;
  }
}

export function draftKey(documentId: string): string {
  return `appeal-draft:${documentId}`;
}

export function loadDraft(documentId: string, storage: DraftStorage | null = browserStorage()): AppealDraft {
  try {
    const raw = storage?.getItem(draftKey(documentId));
    if (!raw) return { subject: "", body: "" };
    const v = JSON.parse(raw) as Partial<AppealDraft> | null;
    return {
      subject: typeof v?.subject === "string" ? v.subject : "",
      body: typeof v?.body === "string" ? v.body : "",
    };
  } catch {
    return { subject: "", body: "" };
  }
}

/** Lưu nguyên văn người dùng gõ. Cả hai ô trống thì xoá hẳn khoá, không để lại nháp rỗng. */
export function saveDraft(
  documentId: string, draft: AppealDraft, storage: DraftStorage | null = browserStorage(),
): void {
  try {
    if (!draft.subject && !draft.body) storage?.removeItem(draftKey(documentId));
    else storage?.setItem(draftKey(documentId), JSON.stringify(draft));
  } catch {
    /* xem browserStorage() */
  }
}

export function clearDraft(documentId: string, storage: DraftStorage | null = browserStorage()): void {
  try {
    storage?.removeItem(draftKey(documentId));
  } catch {
    /* xem browserStorage() */
  }
}
