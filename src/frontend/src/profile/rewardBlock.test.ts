// Chạy: npm --prefix src/frontend test
import { describe, expect, it } from "vitest";
import type { KhoiThuong, LuotThuong } from "../lib/api";
import { rewardHeadline, separateRevokeReason, showsRevokedMarker } from "./rewardBlock";

const LY_DO = "Phát hiện chế đề";

function khoi(tong_da_cap: number, da_thu_hoi: number): KhoiThuong {
  return { tong_da_cap, da_thu_hoi, luot: [] };
}

function luot(tokens: number, da_thu_hoi: boolean, ly_do_thu_hoi: string | null = null): LuotThuong {
  return { tokens, luc: "2026-09-13T08:00:00Z", message: null, nhan: [], da_thu_hoi, ly_do_thu_hoi };
}

describe("rewardHeadline", () => {
  it("còn token hiệu lực thì báo số đã cấp", () => {
    expect(rewardHeadline(khoi(50000, 0))).toEqual({ kind: "granted", tokens: 50000 });
  });

  it("thu hồi hết thì báo số đã thu hồi, không phải 'không có thưởng'", () => {
    // Ca 8 của artifact "Chín ca kháng nghị".
    expect(rewardHeadline(khoi(0, 50000))).toEqual({ kind: "revoked", tokens: 50000 });
  });

  it("cấp 0 — kể cả khi dòng 0 token đó đã bị thu hồi theo tài liệu — là không có thưởng", () => {
    expect(rewardHeadline(khoi(0, 0))).toEqual({ kind: "none" });
  });

  it("khôi phục sau kháng nghị: lượt mới còn hiệu lực thắng lượt cũ đã thu hồi", () => {
    // Ca 9: tài liệu từng bị gỡ (50.000 thu hồi) rồi được cấp lại 30.000.
    expect(rewardHeadline(khoi(30000, 50000))).toEqual({ kind: "granted", tokens: 30000 });
  });
});

describe("showsRevokedMarker", () => {
  it("lượt còn hiệu lực không có dấu", () => {
    expect(showsRevokedMarker(luot(50000, false))).toBe(false);
  });

  it("lượt 0 token bị thu hồi không có dấu — không có gì bị lấy lại", () => {
    expect(showsRevokedMarker(luot(0, true, LY_DO))).toBe(false);
  });

  it("lượt có tiền bị thu hồi thì có dấu", () => {
    expect(showsRevokedMarker(luot(50000, true, LY_DO))).toBe(true);
  });
});

describe("separateRevokeReason", () => {
  it("trùng nguyên văn lý do của tài liệu thì không in lại", () => {
    // Huỷ duyệt ghi cùng một câu vào hai cột — hộp "Lý do từ admin" đã in nó.
    expect(separateRevokeReason(luot(50000, true, LY_DO), { ly_do_tu_choi: LY_DO })).toBeNull();
  });

  it("tài liệu đã khôi phục (không còn lý do cấp tài liệu) thì lý do trên lượt cũ phải hiện", () => {
    // Ca 9: đây là dấu vết duy nhất còn lại của lần bị gỡ.
    expect(separateRevokeReason(luot(50000, true, LY_DO), { ly_do_tu_choi: null })).toBe(LY_DO);
  });

  it("lý do khác câu thì in — gỡ, khôi phục rồi gỡ lại vì chuyện khác", () => {
    expect(
      separateRevokeReason(luot(50000, true, LY_DO), { ly_do_tu_choi: "Ảnh không phải đề của trường" }),
    ).toBe(LY_DO);
  });

  it("lượt 0 token bị thu hồi thì không in lý do thu hồi", () => {
    expect(separateRevokeReason(luot(0, true, LY_DO), { ly_do_tu_choi: null })).toBeNull();
  });

  it("lượt còn hiệu lực thì không có lý do thu hồi", () => {
    expect(separateRevokeReason(luot(50000, false), { ly_do_tu_choi: LY_DO })).toBeNull();
  });

  it("dòng sổ không ghi lý do thì không in gì", () => {
    expect(separateRevokeReason(luot(50000, true, null), { ly_do_tu_choi: null })).toBeNull();
  });
});
