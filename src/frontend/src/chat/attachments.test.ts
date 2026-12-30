import { describe, expect, it } from "vitest";
import { isProcessing, pageLabel, skippedSummary } from "./attachments";
import type { ChatAttachmentStats } from "../lib/api";

// Đúng hình dạng `attachment_pipeline._new_stats`: mọi lý do luôn có khoá, rỗng khi không bỏ trang nào.
function _stats(p: Partial<ChatAttachmentStats> = {}, skipped: Record<string, number[]> = {}): ChatAttachmentStats {
  return {
    pages: 10, pages_text_layer: 10, pages_vision: 0, pages_skipped: 0, truncated: false, total_chars: 1000, n_chunks: 3,
    skipped: {
      vision_file_cap: [], vision_user_day: [], vision_global_day: [], vision_failed: [], vision_truncated: [],
      over_char_cap: [], ...skipped,
    },
    ...p,
  };
}

describe("skippedSummary", () => {
  it("đọc trọn file ⇒ null, chip không mọc dấu ⚠", () => {
    expect(skippedSummary(_stats())).toBeNull();
    expect(skippedSummary(null)).toBeNull();
    // File xử lý trước khi có `skipped` (hoặc backend cũ) cũng không nổ.
    expect(skippedSummary({})).toBeNull();
  });

  it.each([
    ["vision_file_cap", "quá số trang scan được đọc cho một file"],
    ["vision_user_day", "hôm nay bạn đã hết lượt đọc trang scan"],
    ["vision_global_day", "hôm nay hệ thống đã hết lượt đọc trang scan"],
    ["vision_failed", "trang scan không đọc được"],
    ["vision_truncated", "trang scan không đọc được"],
    ["over_char_cap", "file quá dài, phần sau không được đọc"],
  ])("lý do %s có câu riêng", (ly_do, cau) => {
    expect(skippedSummary(_stats({}, { [ly_do]: [4] }))).toBe(`Bỏ qua tr. 4: ${cau}.`);
  });

  it("trang liền nhau gộp thành khoảng, trang lẻ tách bằng dấu phẩy", () => {
    expect(skippedSummary(_stats({}, { vision_user_day: [2, 5, 6, 7] }))).toBe(
      "Bỏ qua tr. 2, 5–7: hôm nay bạn đã hết lượt đọc trang scan.",
    );
  });

  it("nhiều lý do ⇒ mỗi lý do một dòng; hai lý do cùng nhóm gộp làm một", () => {
    const s = skippedSummary(_stats({}, { vision_file_cap: [9, 10], vision_failed: [3], vision_truncated: [2] }));
    expect(s).toBe(
      "Bỏ qua tr. 9–10: quá số trang scan được đọc cho một file.\nBỏ qua tr. 2–3: trang scan không đọc được.",
    );
  });

  it("`truncated` không kèm trang nào ⇒ vẫn phải nói phần cuối bị cắt", () => {
    expect(skippedSummary(_stats({ truncated: true }))).toBe("File quá dài, phần cuối không được đọc.");
  });

  it("`truncated` đi cùng `over_char_cap` ⇒ một câu thôi, không nói hai lần", () => {
    expect(skippedSummary(_stats({ truncated: true }, { over_char_cap: [8, 9] }))).toBe(
      "Bỏ qua tr. 8–9: file quá dài, phần sau không được đọc.",
    );
  });

  it("lý do lạ (backend thêm sau) không biến mất — dồn vào nhóm không đọc được", () => {
    expect(skippedSummary(_stats({}, { ly_do_moi: [1] }))).toBe("Bỏ qua tr. 1: trang scan không đọc được.");
  });
});

describe("pageLabel", () => {
  it("một trang / nhiều trang / không có số trang", () => {
    expect(pageLabel(3, 3)).toBe("tr. 3");
    expect(pageLabel(3, null)).toBe("tr. 3");
    expect(pageLabel(3, 4)).toBe("tr. 3–4");
    expect(pageLabel(null, null)).toBeNull();
  });
});

describe("isProcessing", () => {
  it("chỉ ba trạng thái giữa chừng mới cần poll", () => {
    expect(isProcessing({ status: "uploaded" })).toBe(true);
    expect(isProcessing({ status: "extracting" })).toBe(true);
    expect(isProcessing({ status: "embedding" })).toBe(true);
    expect(isProcessing({ status: "ready" })).toBe(false);
    expect(isProcessing({ status: "failed" })).toBe(false);
  });
});
