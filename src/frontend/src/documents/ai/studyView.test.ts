import { describe, expect, it } from "vitest";
import type { DocumentAiState, DocumentReadState, DocumentStudy } from "../../lib/api";
import {
  POLL_FAST_MS, POLL_SLOW_MS, composerState, needsPoll, pollDelay, suggestionsView, summaryBlock,
} from "./studyView";

const read = (p: Partial<DocumentReadState> = {}): DocumentReadState => ({
  status: "ready", source: "read", page_count: 6, reason: null, partial: false, ...p,
});
const study = (p: Partial<DocumentStudy> = {}): DocumentStudy => ({
  status: "ready", summary: "Tóm tắt.", questions: ["A?", "B?", "C?"], ...p,
});
const ai = (r: Partial<DocumentReadState> = {}, s: Partial<DocumentStudy> | null = {}): DocumentAiState => ({
  read: read(r), study: s === null ? null : study(s),
});

describe("summaryBlock", () => {
  it("mô tả của người đăng luôn thắng tóm tắt AI", () => {
    expect(summaryBlock(ai(), "  Mô tả gốc ", true)).toEqual({ kind: "text", text: "Mô tả gốc", caption: "Mô tả kèm tài liệu" });
    // Cả khi chưa nạp xong phần AI.
    expect(summaryBlock(null, "Mô tả", false).kind).toBe("text");
  });

  it("tóm tắt AI ghi số trang trong chú thích; file chữ thì không", () => {
    expect(summaryBlock(ai(), null, true)).toEqual({
      kind: "text", text: "Tóm tắt.", caption: "AI tóm tắt từ 6 trang · có thể chưa chính xác",
    });
    expect(summaryBlock(ai({ page_count: null }), "", false)).toMatchObject({ caption: "AI tóm tắt · có thể chưa chính xác" });
  });

  it("khách thấy tóm tắt đã cache, chưa có cache thì được mời đăng nhập", () => {
    expect(summaryBlock(ai(), null, false).kind).toBe("text");
    expect(summaryBlock(ai({ status: "none" }, null), null, false)).toEqual({
      kind: "message", text: "Đăng nhập để AI đọc và tóm tắt tài liệu này.",
    });
  });

  it("đang đọc, đang cập nhật, đang tóm tắt là khung chờ", () => {
    expect(summaryBlock(ai({ status: "extracting" }, null), null, true)).toEqual({ kind: "loading", caption: "AI đang đọc tài liệu…" });
    expect(summaryBlock(ai({ status: "updating", source: "corpus" }, null), null, true).kind).toBe("loading");
    expect(summaryBlock(ai({}, { status: "generating", summary: null }), null, true)).toEqual({ kind: "loading", caption: "AI đang tóm tắt…" });
    expect(summaryBlock(null, null, true).kind).toBe("loading");
  });

  it("không đọc được thì nói vì sao, cho cả khách", () => {
    expect(summaryBlock(ai({ status: "unsupported", source: null, reason: "link" }, null), null, false).kind).toBe("message");
    expect(summaryBlock(ai({ status: "failed", reason: "no_text" }, null), null, true)).toEqual({
      kind: "message", text: "File không có chữ nào để AI đọc.",
    });
    expect(summaryBlock(ai({ status: "none", reason: "user_day_cap" }, null), null, true).kind).toBe("message");
    expect(summaryBlock(ai({}, { status: "failed", summary: null }), null, true).kind).toBe("message");
  });
});

describe("suggestionsView", () => {
  it("có cache thì hiện, cả cho khách", () => {
    expect(suggestionsView(ai(), false)).toEqual({ questions: ["A?", "B?", "C?"], loading: false });
  });

  it("khung chờ chỉ khi có việc nền đang chạy thật", () => {
    expect(suggestionsView(ai({ status: "embedding" }, null), true).loading).toBe(true);
    expect(suggestionsView(ai({}, null), true).loading).toBe(true);
    expect(suggestionsView(ai({ status: "none" }, null), false).loading).toBe(false);
    expect(suggestionsView(ai({ status: "none", reason: "user_day_cap" }, null), true).loading).toBe(false);
    expect(suggestionsView(ai({ status: "failed" }, null), true).loading).toBe(false);
  });
});

describe("composerState", () => {
  it("tài liệu không đọc được thì khoá với mọi người, kể cả khách", () => {
    expect(composerState(ai({ status: "unsupported", source: null, reason: "format" }, null), false).kind).toBe("locked");
    expect(composerState(ai({ status: "failed", reason: "convert_failed" }, null), false).kind).toBe("locked");
  });

  it("khách ⇒ nút đăng nhập; người đăng nhập chờ tới khi bản đọc ready", () => {
    expect(composerState(ai({ status: "none" }, null), false)).toEqual({ kind: "guest" });
    expect(composerState(null, false)).toEqual({ kind: "guest" });
    expect(composerState(ai({ status: "queued" }, null), true).kind).toBe("locked");
    expect(composerState(ai({ status: "updating" }, null), true)).toMatchObject({ reason: expect.stringMatching(/cập nhật/) });
    expect(composerState(ai({}, null), true)).toEqual({ kind: "ready" });
  });
});

describe("needsPoll / pollDelay", () => {
  it("poll khi đọc hoặc tóm tắt đang chạy, không poll cho khách", () => {
    expect(needsPoll(ai({ status: "queued" }, null), true)).toBe(true);
    expect(needsPoll(ai({ status: "updating" }, null), true)).toBe(true);
    expect(needsPoll(ai({}, null), true)).toBe(true);
    expect(needsPoll(ai({}, { status: "generating" }), true)).toBe(true);
    expect(needsPoll(ai({ status: "queued" }, null), false)).toBe(false);
  });

  it("không poll khi đã xong hoặc không còn gì để chờ", () => {
    expect(needsPoll(ai(), true)).toBe(false);
    expect(needsPoll(ai({}, { status: "failed" }), true)).toBe(false);
    expect(needsPoll(ai({ status: "failed" }, null), true)).toBe(false);
    expect(needsPoll(ai({ status: "none", reason: "user_day_cap" }, null), true)).toBe(false);
    expect(needsPoll(null, true)).toBe(false);
  });

  it("2s trong 3 phút, 10s tới phút 10, rồi dừng", () => {
    expect(pollDelay(0)).toBe(POLL_FAST_MS);
    expect(pollDelay(3 * 60_000 - 1)).toBe(POLL_FAST_MS);
    expect(pollDelay(3 * 60_000)).toBe(POLL_SLOW_MS);
    expect(pollDelay(10 * 60_000)).toBeNull();
  });
});
