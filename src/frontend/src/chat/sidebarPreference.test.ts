import { describe, expect, it } from "vitest";
import { SIDEBAR_OPEN_KEY, loadSidebarOpen, saveSidebarOpen } from "./sidebarPreference";

function memoryStorage() {
  const m = new Map<string, string>();
  return {
    map: m,
    getItem: (k: string) => m.get(k) ?? null,
    setItem: (k: string, v: string) => { m.set(k, v); },
  };
}

// Trình duyệt chặn storage (cửa sổ ẩn danh, chính sách công ty): mọi lời gọi đều ném lỗi.
const blocked = {
  getItem: (): string | null => { throw new Error("blocked"); },
  setItem: (): void => { throw new Error("blocked"); },
};

describe("thanh bên nhớ lựa chọn cuối", () => {
  it("lần đầu vào trang (chưa lưu gì) thì đóng", () => {
    expect(loadSidebarOpen(memoryStorage())).toBe(false);
  });

  it("đọc lại đúng lựa chọn vừa lưu, cả mở lẫn đóng", () => {
    const s = memoryStorage();
    saveSidebarOpen(true, s);
    expect(s.map.get(SIDEBAR_OPEN_KEY)).toBe("1");
    expect(loadSidebarOpen(s)).toBe(true);
    saveSidebarOpen(false, s);
    expect(loadSidebarOpen(s)).toBe(false);
  });

  it("giá trị lạ trong storage thì coi như đóng", () => {
    const s = memoryStorage();
    s.map.set(SIDEBAR_OPEN_KEY, "true");
    expect(loadSidebarOpen(s)).toBe(false);
  });

  it("storage bị chặn hoặc không có: không ném lỗi, coi như đóng", () => {
    expect(loadSidebarOpen(blocked)).toBe(false);
    expect(() => saveSidebarOpen(true, blocked)).not.toThrow();
    expect(loadSidebarOpen(null)).toBe(false);
    expect(() => saveSidebarOpen(true, null)).not.toThrow();
  });
});
