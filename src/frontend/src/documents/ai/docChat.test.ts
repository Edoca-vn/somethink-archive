import { describe, expect, it } from "vitest";
import type { DocumentChatTurn, DocumentExcerpt } from "../../lib/api";
import {
  citeLabels, citePage, copyText, newTurn, remainingSuggestions, threadSubtitle, turnFromHistory, waitingLine,
} from "./docChat";

const ex = (n: number, from: number | null, to: number | null = from): DocumentExcerpt => ({
  n, page_from: from, page_to: to, heading_path: null,
});

describe("citeLabels / citePage", () => {
  it("đoạn có trang ra nhãn, đoạn không trang không có mục", () => {
    expect(citeLabels([ex(1, 3), ex(2, 4, 6), ex(3, null)])).toEqual({ 1: "tr. 3", 2: "tr. 4–6" });
  });

  it("nhảy tới trang đầu của đoạn; số lạ hoặc đoạn không trang ra null", () => {
    const xs = [ex(1, 3), ex(2, 4, 6), ex(3, null)];
    expect(citePage(xs, 2)).toBe(4);
    expect(citePage(xs, 3)).toBeNull();
    expect(citePage(xs, 9)).toBeNull();
  });
});

describe("copyText", () => {
  const xs = [ex(1, 1), ex(2, 3), ex(3, 3), ex(4, null)];

  it("marker thành (tr. a), ăn khoảng trắng trước nó", () => {
    expect(copyText("Đạt 6,5 điểm viết [^1]. Lý do [^2]", xs)).toBe("Đạt 6,5 điểm viết (tr. 1). Lý do (tr. 3)");
  });

  it("cụm gộp nhiều số ra một ngoặc, trang trùng chỉ ghi một lần", () => {
    expect(copyText("Ý A [^2, ^3] và [^1,^2].", xs)).toBe("Ý A (tr. 3) và (tr. 1, tr. 3).");
  });

  it("đoạn không trang và số ngoài dải thì bỏ hẳn marker", () => {
    expect(copyText("Code ở đây [^4]. Lạ [^9].", xs)).toBe("Code ở đây. Lạ.");
  });

  it("không nối dòng khi marker đứng đầu dòng; ngoặc vuông của toán giữ nguyên", () => {
    expect(copyText("Dòng một\n[^1] dòng hai, khoảng [0,1]", xs)).toBe("Dòng một\n(tr. 1) dòng hai, khoảng [0,1]");
  });
});

describe("remainingSuggestions", () => {
  it("bỏ câu đã hỏi (không phân biệt hoa thường, khoảng trắng hai đầu), tối đa 3", () => {
    const qs = ["Câu A?", "Câu B?", "Câu C?", "Câu D?"];
    expect(remainingSuggestions(qs, [{ query: "  câu a? " }])).toEqual(["Câu B?", "Câu C?", "Câu D?"]);
    expect(remainingSuggestions(qs, [], 2)).toEqual(["Câu A?", "Câu B?"]);
  });
});

describe("waitingLine", () => {
  it("chưa có start ⇒ đang tìm đoạn", () => {
    expect(waitingLine(newTurn("x"))).toBe("Đang tìm đoạn liên quan…");
  });

  it("ghi dải trang của các đoạn đang đọc", () => {
    expect(waitingLine({ mode: "generate", excerpts: [ex(1, 3), ex(2, 4)] })).toBe("Đang đọc trang 3–4…");
    expect(waitingLine({ mode: "generate", excerpts: [ex(1, 5, 5)] })).toBe("Đang đọc trang 5…");
    expect(waitingLine({ mode: "generate", excerpts: [ex(1, 2, 7), ex(2, 3)] })).toBe("Đang đọc trang 2–7…");
  });

  it("không có trang ⇒ câu chung", () => {
    expect(waitingLine({ mode: "generate", excerpts: [ex(1, null)] })).toBe("Đang đọc tài liệu…");
  });
});

describe("turnFromHistory", () => {
  const base: DocumentChatTurn = {
    answer_id: "a1", query: "Q", answer: null, citations: [], dropped: [], mode: "generate", finish_reason: null,
    excerpts: [], budget: null, notice: null, interrupted: false, failed: false, feedback: null,
    created_at: "2026-10-27T00:00:00Z",
  };

  it("lượt hỏng có câu báo, lượt dừng giữa chừng giữ cờ, lượt đọc lại luôn xong", () => {
    expect(turnFromHistory({ ...base, failed: true }).error).toMatch(/chưa trả lời được/);
    const stopped = turnFromHistory({ ...base, interrupted: true, answer: "dở" });
    expect(stopped).toMatchObject({ interrupted: true, answer: "dở", done: true, error: null });
  });

  it("lượt hạ cấp giữ câu báo và đoạn có nội dung", () => {
    const t = turnFromHistory({
      ...base, mode: "list", budget: "nguoi", notice: "Hết hạn mức",
      excerpts: [{ ...ex(1, 2), content: "Đoạn" }],
    });
    expect(t).toMatchObject({ mode: "list", notice: "Hết hạn mức", answer: "" });
    expect(t.excerpts[0].content).toBe("Đoạn");
  });
});

describe("threadSubtitle", () => {
  it("có số trang thì ghi số trang", () => {
    expect(threadSubtitle(6)).toBe("Trả lời dựa trên 6 trang của file này");
    expect(threadSubtitle(null)).toBe("Trả lời dựa trên nội dung file này");
  });
});
