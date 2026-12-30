// Chạy: npm --prefix src/frontend test
import { describe, expect, it } from "vitest";
import {
  APPEAL_RECIPIENT, BODY_MIN_CHARS, SUBJECT_MAX_CHARS,
  appealProblem, bodyCharsMissing, clearDraft, composerTitle, draftKey, loadDraft, saveDraft,
} from "./appeal";

function memoryStorage() {
  const m = new Map<string, string>();
  return {
    map: m,
    getItem: (k: string) => m.get(k) ?? null,
    setItem: (k: string, v: string) => { m.set(k, v); },
    removeItem: (k: string) => { m.delete(k); },
  };
}

// Trình duyệt chặn storage (cửa sổ ẩn danh, chính sách công ty): mọi lời gọi đều ném lỗi.
const blocked = {
  getItem: (): string | null => { throw new Error("blocked"); },
  setItem: (): void => { throw new Error("blocked"); },
  removeItem: (): void => { throw new Error("blocked"); },
};

const BODY = "x".repeat(BODY_MIN_CHARS);

describe("appealProblem", () => {
  it("bắt buộc tiêu đề, kể cả khi chỉ gõ khoảng trắng", () => {
    expect(appealProblem("", BODY)).toBe("Cần nhập tiêu đề.");
    expect(appealProblem("   ", BODY)).toBe("Cần nhập tiêu đề.");
    expect(appealProblem("Đề của tôi không trùng", BODY)).toBeNull();
  });

  it("tiêu đề tối đa 150 ký tự", () => {
    expect(appealProblem("a".repeat(SUBJECT_MAX_CHARS), BODY)).toBeNull();
    expect(appealProblem("a".repeat(SUBJECT_MAX_CHARS + 1), BODY)).toBe("Tiêu đề tối đa 150 ký tự.");
  });

  it("nội dung tối thiểu 50 ký tự, không tính khoảng trắng hai đầu", () => {
    expect(appealProblem("Tiêu đề", "x".repeat(BODY_MIN_CHARS - 1))).toBe("Nội dung cần ít nhất 50 ký tự.");
    expect(appealProblem("Tiêu đề", `   ${"x".repeat(BODY_MIN_CHARS - 1)}   `)).toBe("Nội dung cần ít nhất 50 ký tự.");
    expect(appealProblem("Tiêu đề", BODY)).toBeNull();
  });

  it("nội dung tối đa 5.000 ký tự", () => {
    expect(appealProblem("Tiêu đề", "x".repeat(5000))).toBeNull();
    expect(appealProblem("Tiêu đề", "x".repeat(5001))).toBe("Nội dung tối đa 5.000 ký tự.");
  });

  it("đếm theo ký tự như backend, không theo đơn vị UTF-16", () => {
    // "😀".length === 2: đếm bằng .length thì 150 emoji thành 300 và bị chặn oan.
    expect(appealProblem("😀".repeat(SUBJECT_MAX_CHARS), BODY)).toBeNull();
    expect(appealProblem("ệ".repeat(SUBJECT_MAX_CHARS), "ệ".repeat(BODY_MIN_CHARS))).toBeNull();
  });
});

describe("bodyCharsMissing", () => {
  it("nói đúng số ký tự còn thiếu, về 0 khi đủ", () => {
    expect(bodyCharsMissing("")).toBe(BODY_MIN_CHARS);
    expect(bodyCharsMissing("  abc  ")).toBe(BODY_MIN_CHARS - 3);
    expect(bodyCharsMissing(BODY + "thêm")).toBe(0);
  });
});

describe("composerTitle", () => {
  it("chưa có tiêu đề thì là 'Kháng nghị mới', có rồi thì theo tiêu đề", () => {
    expect(composerTitle("")).toBe("Kháng nghị mới");
    expect(composerTitle("   ")).toBe("Kháng nghị mới");
    expect(composerTitle("  Ảnh đọc được mà  ")).toBe("Ảnh đọc được mà");
  });
});

describe("nháp", () => {
  it("lưu rồi đọc lại đúng theo từng tài liệu", () => {
    const s = memoryStorage();
    saveDraft("doc-a", { subject: "Tiêu đề A", body: "Nội dung A" }, s);
    saveDraft("doc-b", { subject: "Tiêu đề B", body: "" }, s);
    expect(loadDraft("doc-a", s)).toEqual({ subject: "Tiêu đề A", body: "Nội dung A" });
    expect(loadDraft("doc-b", s)).toEqual({ subject: "Tiêu đề B", body: "" });
    expect(loadDraft("doc-c", s)).toEqual({ subject: "", body: "" });
  });

  it("bỏ nháp thì xoá; xoá hết chữ thì cũng không để lại nháp rỗng", () => {
    const s = memoryStorage();
    saveDraft("doc-a", { subject: "x", body: "y" }, s);
    clearDraft("doc-a", s);
    expect(s.map.has(draftKey("doc-a"))).toBe(false);

    saveDraft("doc-a", { subject: "x", body: "" }, s);
    saveDraft("doc-a", { subject: "", body: "" }, s);
    expect(s.map.has(draftKey("doc-a"))).toBe(false);
  });

  it("nháp hỏng định dạng thì coi như trống", () => {
    const s = memoryStorage();
    s.setItem(draftKey("doc-a"), "{không phải json");
    expect(loadDraft("doc-a", s)).toEqual({ subject: "", body: "" });
    s.setItem(draftKey("doc-a"), JSON.stringify({ subject: 42, body: null }));
    expect(loadDraft("doc-a", s)).toEqual({ subject: "", body: "" });
  });

  it("không vỡ khi trình duyệt chặn storage", () => {
    expect(loadDraft("doc-a", blocked)).toEqual({ subject: "", body: "" });
    expect(() => saveDraft("doc-a", { subject: "x", body: "y" }, blocked)).not.toThrow();
    expect(() => clearDraft("doc-a", blocked)).not.toThrow();
  });
});

it("người nhận cố định là ADMIN Somethink", () => {
  expect(APPEAL_RECIPIENT).toBe("ADMIN Somethink");
});
