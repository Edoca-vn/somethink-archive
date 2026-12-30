import { describe, expect, it } from "vitest";
import { clampPanelWidth, loadPanelWidth, maxPanelWidth, savePanelWidth, type PanelWidthConfig } from "./panelWidth";

// Bộ số khác hẳn của /chat (xem `chat/docPanelPreference.test.ts`) để bắt chỗ nào còn dùng hằng cứng.
const CONFIG: PanelWidthConfig = { key: "test:panel-width", defaultWidth: 400, min: 300, neighborMin: 480 };
const OTHER: PanelWidthConfig = { key: "test:other-width", defaultWidth: 416, min: 320, neighborMin: 400 };

function memoryStorage() {
  const m = new Map<string, string>();
  return {
    map: m,
    getItem: (k: string) => m.get(k) ?? null,
    setItem: (k: string, v: string) => { m.set(k, v); },
  };
}

describe("độ rộng khung theo từng cấu hình", () => {
  it("mỗi cấu hình đọc và lưu đúng khoá của nó, không lẫn sang khoá khác", () => {
    const s = memoryStorage();
    savePanelWidth(CONFIG, 560, s);
    expect(s.map.get(CONFIG.key)).toBe("560");
    expect(loadPanelWidth(CONFIG, s)).toBe(560);
    expect(loadPanelWidth(OTHER, s)).toBe(OTHER.defaultWidth);
  });

  it("chưa lưu hoặc hẹp hơn mức tối thiểu của CHÍNH cấu hình đó thì về mặc định của nó", () => {
    const s = memoryStorage();
    expect(loadPanelWidth(CONFIG, s)).toBe(400);
    // 310 hợp lệ với CONFIG (min 300) nhưng không hợp lệ với OTHER (min 320).
    s.map.set(CONFIG.key, "310");
    s.map.set(OTHER.key, "310");
    expect(loadPanelWidth(CONFIG, s)).toBe(310);
    expect(loadPanelWidth(OTHER, s)).toBe(416);
  });

  it("kẹp theo min của cấu hình", () => {
    expect(clampPanelWidth(CONFIG, 100, 900)).toBe(300);
    expect(clampPanelWidth(CONFIG, 1200, 900)).toBe(900);
    expect(clampPanelWidth(CONFIG, 500, 200)).toBe(300);
  });

  it("chỗ tối đa chừa đúng neighborMin của cấu hình cho cột bên cạnh", () => {
    // Hàng 1440px: panel 400 + cột xem 1040 ⇒ panel tối đa 1440 − 480.
    expect(maxPanelWidth(CONFIG, 400, 1040)).toBe(960);
    expect(maxPanelWidth(OTHER, 400, 1040)).toBe(1040);
    // Không dưới mức tối thiểu.
    expect(maxPanelWidth(CONFIG, 300, 100)).toBe(300);
  });
});
