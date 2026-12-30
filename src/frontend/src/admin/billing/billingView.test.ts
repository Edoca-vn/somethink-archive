// Chạy: npm --prefix src/frontend test
import { describe, expect, it } from "vitest";
import type { BillingAccount, BillingDay, BillingUsageRow } from "../../lib/api";
import {
  blockedTotals,
  bottomSegment,
  compareToDailyCap,
  costBreakdown,
  dayTotal,
  decisionSummary,
  formatDate,
  formatTimestampDate,
  formatTokens,
  formatUsd,
  freeQuotaUsage,
  labelCallsHint,
  otherTotalUsd,
  outputWithThinking,
  repaidNote,
  splitAccounts,
  termRange,
  todaySummary,
  topSegment,
  trackedSinceNote,
  usageCountLabel,
  usageRowLabel,
  usageTokens,
} from "./billingView";

const LIMITS = { daily_input: 450_000, daily_output: 120_000, term_free_quota: 45_000, daily_reward_draw: 50_000 };

function day(free: number, reward: number, admin: number, system = 0, account = 0): BillingDay {
  return {
    date: "2026-09-16", free, reward, admin,
    usd: { free: 0, reward: 0, admin: 0 },
    blocked: { system, account },
  };
}

function account(email: string, is_admin: boolean): BillingAccount {
  return {
    id: email, email, name: null, created_at: null, is_admin, rewarded_documents: 0,
    granted: 0, revoked: 0, spent: 0, repaid: 0, debt: 0, balance: 0,
    granted_term: 0, revoked_term: 0, spent_term: 0, repaid_term: 0, chat_tokens_term: 0, free_used: null,
    label_calls_term: 0, label_usd_term: 0,
  };
}

function usageRow(kind: BillingUsageRow["kind"], overrides: Partial<BillingUsageRow> = {}): BillingUsageRow {
  const estimated = kind === "embed_document" || kind === "embed_chat_query" || kind === "embed_chat_attachment";
  return {
    kind, doc_type: null, calls: 1, input_tokens: 0,
    output_tokens: estimated ? null : 0, thinking_tokens: estimated ? null : 0,
    usd: 0, estimated, ...overrides,
  };
}

describe("formatTokens / formatUsd", () => {
  it("phân nhóm nghìn bằng dấu chấm kiểu Việt", () => {
    expect(formatTokens(5_000_000)).toBe("5.000.000");
  });

  it("USD hai số lẻ, dấu phẩy thập phân", () => {
    expect(formatUsd(0.586)).toBe("0,59 US$");
    expect(formatUsd(1234.5)).toBe("1.234,50 US$");
  });

  it("số dương dưới 1 xu không được in thành 0,00 như thể miễn phí", () => {
    expect(formatUsd(0.003)).toBe("< 0,01 US$");
    expect(formatUsd(0)).toBe("0,00 US$");
  });

  it("chưa tính được giá thì in gạch ngang, không in 0", () => {
    expect(formatUsd(null)).toBe("—");
  });
});

describe("ngày và kỳ", () => {
  it("kỳ ngân sách in gọn một năm", () => {
    expect(termRange({ start: "2026-07-26", end: "2026-12-31" })).toBe("26/07–31/12/2026");
    expect(formatDate("2026-08-21")).toBe("21/08/2026");
  });

  it("mốc thời gian quy về ngày giờ VN, không cắt theo ngày UTC", () => {
    // 17:30 UTC ngày 25/07 là 00:30 ngày 26/07 giờ VN.
    expect(formatTimestampDate("2026-07-25T17:30:00+00:00")).toBe("26/07/2026");
    expect(formatTimestampDate(null)).toBe("—");
  });
});

describe("compareToDailyCap", () => {
  it("vượt trần chung thì nói gấp bao nhiêu lần", () => {
    expect(compareToDailyCap(5_000_000, LIMITS)).toBe("gấp 8,8 lần");
  });

  it("dưới trần chung thì nói bằng bao nhiêu phần trăm", () => {
    expect(compareToDailyCap(255_000, LIMITS)).toBe("bằng 45%");
    expect(compareToDailyCap(570_000, LIMITS)).toBe("bằng 100%");
    expect(compareToDailyCap(0, LIMITS)).toBe("bằng 0%");
  });
});

describe("decisionSummary", () => {
  it("nói đủ số lượt, số có đề xuất và độ lệch hai chiều", () => {
    const d = { count: 5, with_suggestion: 4, above: { count: 1, tokens: 5_000 }, below: { count: 2, tokens: 30_000 } };
    expect(decisionSummary(d, "Kỳ 2/2026")).toBe(
      "5 lượt quyết thưởng trong Kỳ 2/2026 · 4 lượt có mức đề xuất · "
      + "1 lượt cao hơn đề xuất (+5.000 token) · 2 lượt thấp hơn (−30.000 token).",
    );
  });

  it("kỳ chưa có lượt quyết nào thì nói thẳng, không in một dãy số 0", () => {
    const d = { count: 0, with_suggestion: 0, above: { count: 0, tokens: 0 }, below: { count: 0, tokens: 0 } };
    expect(decisionSummary(d, "Kỳ 1/2026")).toBe("Chưa có lượt quyết thưởng nào của admin trong Kỳ 1/2026.");
  });

  it("chiều không có lượt nào thì không in (−0 token)", () => {
    const d = { count: 1, with_suggestion: 1, above: { count: 1, tokens: 1_000 }, below: { count: 0, tokens: 0 } };
    expect(decisionSummary(d, "Kỳ 2/2026")).toBe(
      "1 lượt quyết thưởng trong Kỳ 2/2026 · 1 lượt có mức đề xuất · 1 lượt cao hơn đề xuất (+1.000 token) · 0 lượt thấp hơn.",
    );
  });
});

describe("todaySummary", () => {
  it("chưa dùng gì thì không in một câu toàn số 0", () => {
    expect(todaySummary({ input: 0, output: 0 }, day(0, 0, 0), LIMITS)).toBe(
      "Hôm nay chưa dùng token nào — trần chung 450.000 vào · 120.000 ra.",
    );
  });

  it("chỉ kể những nguồn thật sự có token và nói rõ trần chung đếm cả chúng", () => {
    expect(todaySummary({ input: 9_000, output: 2_000 }, day(6_000, 4_000, 1_000), LIMITS)).toBe(
      "Hôm nay: vào 9.000 / 450.000 · ra 2.000 / 120.000. Trong 11.000 token này có 4.000 token từ kho thưởng "
      + "và 1.000 token của admin — trần chung đếm cả phần đó.",
    );
    expect(todaySummary({ input: 500, output: 100 }, day(600, 0, 0), LIMITS)).toBe(
      "Hôm nay: vào 500 / 450.000 · ra 100 / 120.000.",
    );
  });
});

describe("tài khoản", () => {
  it("tách admin ra khỏi người thường, giữ nguyên thứ tự backend đã xếp", () => {
    const { users, admins } = splitAccounts([
      account("a@x", false), account("admin@x", true), account("b@x", false),
    ]);
    expect(users.map((a) => a.email)).toEqual(["a@x", "b@x"]);
    expect(admins.map((a) => a.email)).toEqual(["admin@x"]);
  });

  it("miễn phí kỳ không áp dụng thì in gạch ngang", () => {
    expect(freeQuotaUsage(3_500, 45_000)).toBe("3.500 / 45.000");
    expect(freeQuotaUsage(null, 45_000)).toBe("—");
  });

  it("chỉ chú thích phần trừ nợ khi kỳ đó thật sự có trừ", () => {
    expect(repaidNote(15_000)).toBe("gồm 15.000 token trừ nợ thu hồi");
    expect(repaidNote(0)).toBeNull();
  });
});

describe("cột chồng theo ngày", () => {
  it("chỉ đoạn trên cùng có token được bo góc, đoạn dưới cùng có token nằm sát đường gốc", () => {
    expect(topSegment(day(10, 5, 0))).toBe("reward");
    expect(bottomSegment(day(0, 5, 3))).toBe("reward");
    expect(topSegment(day(0, 0, 0))).toBeNull();
    expect(bottomSegment(day(0, 0, 0))).toBeNull();
  });

  it("cộng đủ ba nguồn và đếm lượt bị chặn theo lý do", () => {
    expect(dayTotal(day(6_000, 4_000, 1_000))).toBe(11_000);
    expect(blockedTotals([day(0, 0, 0, 2, 1), day(0, 0, 0, 1, 0)])).toEqual({ system: 3, account: 1 });
  });
});

describe("gọi Gemini ngoài chat", () => {
  it("đặt tên khoản theo loại tài liệu, loại không rõ thì nói thẳng", () => {
    expect(usageRowLabel(usageRow("label", { doc_type: "exam" }))).toBe("Gắn nhãn — Đề thi");
    expect(usageRowLabel(usageRow("label", { doc_type: "note" }))).toBe("Gắn nhãn — Notes/Code");
    expect(usageRowLabel(usageRow("label"))).toBe("Gắn nhãn — không rõ loại");
    expect(usageRowLabel(usageRow("pick_course"))).toBe("Chọn môn cho bộ tài liệu");
    expect(usageRowLabel(usageRow("embed_chat_query"))).toBe("Embed câu hỏi chat");
    expect(usageRowLabel(usageRow("extract_chat_attachment"))).toBe("Đọc trang scan PDF đính kèm");
    expect(usageRowLabel(usageRow("embed_chat_attachment"))).toBe("Embed PDF đính kèm");
  });

  it("số lượt mang đúng đơn vị: embed tài liệu và PDF đính kèm đếm chunk, embed câu hỏi đếm câu", () => {
    expect(usageCountLabel(usageRow("label", { calls: 12 }))).toBe("12 lượt");
    expect(usageCountLabel(usageRow("embed_document", { calls: 1_455 }))).toBe("1.455 chunk");
    expect(usageCountLabel(usageRow("embed_chat_query", { calls: 65 }))).toBe("65 câu hỏi");
    expect(usageCountLabel(usageRow("embed_chat_attachment", { calls: 140 }))).toBe("140 chunk");
    expect(usageCountLabel(usageRow("extract_chat_attachment", { calls: 3 }))).toBe("3 lượt");
  });

  it("token ước tính mang dấu ≈, embed không có token ra, thinking cộng vào token ra", () => {
    const embed = usageRow("embed_document", { input_tokens: 72_727 });
    expect(usageTokens(embed.input_tokens, embed.estimated)).toBe("≈ 72.727");
    expect(usageTokens(outputWithThinking(embed), false)).toBe("—");
    expect(outputWithThinking(usageRow("label", { output_tokens: 300, thinking_tokens: 1_200 }))).toBe(1_500);
    expect(usageTokens(3_100, false)).toBe("3.100");
  });

  it("thẻ tổng chia theo khoản, embedding luôn là ước tính", () => {
    expect(costBreakdown(0.2234, 0.004, 0.0001, 0)).toBe(
      "chat 0,22 US$ · gắn nhãn < 0,01 US$ · embedding ≈ < 0,01 US$",
    );
  });

  it("PDF đính kèm chỉ hiện trong thẻ tổng khi đã có tiền", () => {
    expect(costBreakdown(0.2234, 0.004, 0.0001, 0.031)).toBe(
      "chat 0,22 US$ · gắn nhãn < 0,01 US$ · embedding ≈ < 0,01 US$ · PDF đính kèm ≈ 0,03 US$",
    );
  });

  it("đọc tài liệu cho Hỏi AI là nhóm thứ tư, cũng chỉ hiện khi đã có tiền", () => {
    expect(costBreakdown(0.2234, 0.004, 0.0001, 0, 0.052)).toBe(
      "chat 0,22 US$ · gắn nhãn < 0,01 US$ · embedding ≈ < 0,01 US$ · đọc tài liệu cho Hỏi AI ≈ 0,05 US$",
    );
    expect(otherTotalUsd({ label_usd: 0.01, embed_usd: 0.02, attachment_usd: 0.03, document_ai_usd: 0.04 }))
      .toBeCloseTo(0.1);
  });

  it("ba khoản của panel Hỏi AI có nhãn và đơn vị riêng", () => {
    expect(usageRowLabel(usageRow("extract_document_read"))).toBe("Đọc trang scan tài liệu cho Hỏi AI");
    expect(usageRowLabel(usageRow("document_study"))).toBe("Tóm tắt + câu gợi ý tài liệu");
    expect(usageRowLabel(usageRow("embed_document_read"))).toBe("Embed tài liệu cho Hỏi AI");
    expect(usageCountLabel(usageRow("embed_document_read", { calls: 12 }))).toBe("12 chunk");
    expect(usageCountLabel(usageRow("extract_document_read", { calls: 3 }))).toBe("3 lượt");
  });

  it("nói rõ sổ bắt đầu đếm từ đâu, kể cả khi chưa có dòng nào", () => {
    expect(trackedSinceNote("2026-09-17")).toBe(
      "Gắn nhãn và embed tài liệu đo từ 17/09/2026; embed câu hỏi chat tính lại được từ đầu.",
    );
    expect(trackedSinceNote(null)).toBe(
      "Sổ gắn nhãn và embed tài liệu chưa có dòng nào — bắt đầu đếm từ lần triển khai này.",
    );
    expect(labelCallsHint("2026-09-17")).toContain("Đo từ 17/09/2026.");
    expect(labelCallsHint(null)).toContain("Sổ chưa có dòng nào.");
  });
});
