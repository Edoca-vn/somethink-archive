// `effectiveVerdict` — thứ tự ưu tiên giữa QUYẾT ĐỊNH DUYỆT và MẶC ĐỊNH bỏ theo nhãn.
//
// Đây là bản sao ở client của luật trong app/blocks.py::effective_items. Lệch một chiều là trang
// duyệt hiện một đằng còn chunker cắt một nẻo — đúng thứ mà cả cơ chế này sinh ra để chấm dứt.
import { describe, expect, it } from "vitest";
import { effectiveVerdict, type LocalReview } from "./meta";

const RAC = new Set([2]); // block #2 mang nhãn footer, server báo trong default_removed_blocks

describe("effectiveVerdict", () => {
  it("chưa có quyết định + nhãn rác → mặc định Bỏ", () => {
    expect(effectiveVerdict(2, undefined, RAC)).toBe("remove");
  });

  it("chưa có quyết định + không phải nhãn rác → không có verdict nào", () => {
    expect(effectiveVerdict(1, undefined, RAC)).toBeUndefined();
  });

  it("🚨 row 'keep' THẮNG mặc định — đây là nút Giữ cứu block MinerU gán nhãn nhầm", () => {
    const keep: LocalReview = { verdict: "keep" };
    expect(effectiveVerdict(2, keep, RAC)).toBe("keep");
  });

  it("row 'replace' cũng thắng mặc định: có row = admin đã nói", () => {
    const replace: LocalReview = { verdict: "replace", replacement_text: "Định lý 3.1" };
    expect(effectiveVerdict(2, replace, RAC)).toBe("replace");
  });

  it("admin tự bỏ block thường vẫn là Bỏ (mặc định không phải đường duy nhất)", () => {
    expect(effectiveVerdict(1, { verdict: "remove" }, RAC)).toBe("remove");
  });

  it("đề thi: tập rỗng ⇒ không block nào bị mặc định bỏ", () => {
    expect(effectiveVerdict(2, undefined, new Set())).toBeUndefined();
  });
});
