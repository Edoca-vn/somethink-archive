// Chạy: npm --prefix src/frontend test
import { describe, expect, it } from "vitest";
import { docTypeSwitchParts, docTypeWarningLine, unanimousDocTypeGuess } from "./docTypeGuess";

describe("unanimousDocTypeGuess", () => {
  it("mảng rỗng → null", () => {
    expect(unanimousDocTypeGuess([], "exam")).toBeNull();
  });

  it("toàn null/undefined → null", () => {
    expect(unanimousDocTypeGuess([null, undefined, null], "exam")).toBeNull();
  });

  it("2 giá trị khác nhau (không tính null) → null", () => {
    expect(unanimousDocTypeGuess(["slides", "book", null], "exam")).toBeNull();
  });

  it("giống nhau nhưng trùng currentType → null (không có gì để gợi ý)", () => {
    expect(unanimousDocTypeGuess(["exam", "exam"], "exam")).toBeNull();
  });

  it("giống nhau và khác currentType → trả đúng giá trị đó", () => {
    expect(unanimousDocTypeGuess(["slides", "slides", "slides"], "book")).toBe("slides");
  });

  it("lẫn 1 phần tử null xen giữa các giá trị đồng thuận → vẫn đúng, null không phá đồng thuận", () => {
    expect(unanimousDocTypeGuess(["book", null, "book", undefined], "slides")).toBe("book");
  });

  it("chỉ 1 phần tử có ý kiến, khác currentType → trả đúng giá trị đó (case N=1)", () => {
    expect(unanimousDocTypeGuess(["slides"], "exam")).toBe("slides");
  });
});

describe("docTypeWarningLine", () => {
  it("sinh câu cảnh báo đúng danh từ của loại dự đoán", () => {
    expect(docTypeWarningLine("slides")).toBe("Có vẻ như đây là tài liệu slide.");
  });
});

describe("docTypeSwitchParts", () => {
  it("count=1 dùng mẫu số ít", () => {
    expect(docTypeSwitchParts("slides", "Slides", 1)).toEqual({
      prefix: "Có vẻ như đây là tài liệu slide, chuyển đến ",
      linkText: "tab Slides",
      suffix: " chứ?",
    });
  });

  it("count>1 dùng mẫu 'một bộ'", () => {
    expect(docTypeSwitchParts("book", "Giáo trình", 3)).toEqual({
      prefix: "Có vẻ như đây là một bộ giáo trình, chuyển đến ",
      linkText: "tab Giáo trình",
      suffix: " chứ?",
    });
  });
});
