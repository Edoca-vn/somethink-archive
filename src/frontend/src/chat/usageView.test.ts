import { describe, expect, it } from "vitest";
import { remainingPercent, usageView } from "./usageView";
import type { ChatHanMuc } from "../lib/api";

function hanMuc(p: Partial<ChatHanMuc> = {}): ChatHanMuc {
  return {
    khong_gioi_han: false,
    ky: { con_lai: 30_000, tran: 45_000 },
    thuong: null,
    ...p,
  };
}

const thuong = (p: Partial<NonNullable<ChatHanMuc["thuong"]>> = {}) => ({
  so_du: 12_400, da_rut_hom_nay: 4_400, con_hom_nay: 8_000, tran_ngay: 50_000, ...p,
});

describe("usageView", () => {
  it("chưa có số (đang nạp hoặc lần gọi lúc vào trang hỏng) thì không đoán", () => {
    expect(usageView(null)).toEqual({ kind: "unknown" });
  });

  it("admin: không giới hạn", () => {
    expect(usageView(hanMuc({ khong_gioi_han: true, ky: null }))).toEqual({ kind: "unlimited" });
  });

  it("có kho: số dư thật và suất rút hôm nay theo con_hom_nay", () => {
    const v = usageView(hanMuc({ thuong: thuong() }));
    expect(v).toEqual({
      kind: "limited",
      bank: { balance: 12_400, today: { remaining: 8_000, total: 50_000, percent: 16, exhausted: false } },
      term: { remaining: 30_000, total: 45_000, percent: (30_000 / 45_000) * 100, exhausted: false },
    });
  });

  it("kho bằng 0 hoặc ÂM (đang nợ, Đợt 18.2) thì ẩn hẳn thẻ kho", () => {
    for (const so_du of [0, -5_000]) {
      const v = usageView(hanMuc({ thuong: thuong({ so_du, con_hom_nay: 0 }) }));
      expect(v.kind === "limited" && v.bank).toBeNull();
    }
  });

  it("chưa đóng góp gì (thuong null hoặc thiếu hẳn) thì không có thẻ kho", () => {
    expect(usageView(hanMuc({ thuong: null }))).toMatchObject({ kind: "limited", bank: null });
    const thieu = { khong_gioi_han: false, ky: { con_lai: 1, tran: 2 } } as ChatHanMuc;
    expect(usageView(thieu)).toMatchObject({ kind: "limited", bank: null });
  });

  it("hết suất rút hôm nay mà kho còn tiền: vẫn hiện kho, thanh suất báo hết", () => {
    const v = usageView(hanMuc({ thuong: thuong({ con_hom_nay: 0, da_rut_hom_nay: 50_000 }) }));
    expect(v.kind === "limited" && v.bank?.today).toMatchObject({ remaining: 0, percent: 0, exhausted: true });
  });

  it("hết miễn phí kỳ thì thanh kỳ báo hết", () => {
    const v = usageView(hanMuc({ ky: { con_lai: 0, tran: 45_000 } }));
    expect(v.kind === "limited" && v.term).toMatchObject({ percent: 0, exhausted: true });
  });
});

describe("remainingPercent", () => {
  it("kẹp trong 0–100 và không chia cho 0", () => {
    expect(remainingPercent(25, 100)).toBe(25);
    expect(remainingPercent(150, 100)).toBe(100);
    expect(remainingPercent(-10, 100)).toBe(0);
    expect(remainingPercent(10, 0)).toBe(0);
    expect(remainingPercent(Number.NaN, 100)).toBe(0);
  });
});
