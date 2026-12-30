import { describe, expect, it } from "vitest";
import {
  CHAT_MIN,
  DOC_PANEL_DEFAULT,
  DOC_PANEL_MIN,
  DOC_PANEL_WIDTH_KEY,
  clampDocPanelWidth,
  loadDocPanelWidth,
  maxDocPanelWidth,
  saveDocPanelWidth,
} from "./docPanelPreference";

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

describe("khung tài liệu nhớ độ rộng", () => {
  it("lần đầu (chưa lưu gì) thì rộng 416px như trước khi kéo được", () => {
    expect(DOC_PANEL_DEFAULT).toBe(416);
    expect(loadDocPanelWidth(memoryStorage())).toBe(416);
  });

  it("đọc lại đúng độ rộng vừa lưu, lưu dạng số nguyên", () => {
    const s = memoryStorage();
    saveDocPanelWidth(616, s);
    expect(s.map.get(DOC_PANEL_WIDTH_KEY)).toBe("616");
    expect(loadDocPanelWidth(s)).toBe(616);
    saveDocPanelWidth(500.6, s);
    expect(s.map.get(DOC_PANEL_WIDTH_KEY)).toBe("501");
  });

  it("giá trị hỏng hoặc hẹp hơn mức tối thiểu thì về mặc định", () => {
    for (const raw of ["abc", "", "NaN", "Infinity", "-500", "100"]) {
      const s = memoryStorage();
      s.map.set(DOC_PANEL_WIDTH_KEY, raw);
      expect(loadDocPanelWidth(s), raw).toBe(DOC_PANEL_DEFAULT);
    }
  });

  it("số rộng hơn màn hiện tại vẫn giữ nguyên: CSS co lúc vẽ, màn rộng hơn vẫn dùng đủ", () => {
    const s = memoryStorage();
    s.map.set(DOC_PANEL_WIDTH_KEY, "2000");
    expect(loadDocPanelWidth(s)).toBe(2000);
  });

  it("storage bị chặn hoặc không có: không ném lỗi, về mặc định", () => {
    expect(loadDocPanelWidth(blocked)).toBe(DOC_PANEL_DEFAULT);
    expect(() => saveDocPanelWidth(600, blocked)).not.toThrow();
    expect(loadDocPanelWidth(null)).toBe(DOC_PANEL_DEFAULT);
    expect(() => saveDocPanelWidth(600, null)).not.toThrow();
  });
});

describe("giới hạn khi kéo", () => {
  it("khung không hẹp hơn mức tối thiểu", () => {
    expect(clampDocPanelWidth(100, 800)).toBe(DOC_PANEL_MIN);
  });

  it("khung không rộng quá chỗ còn lại", () => {
    expect(clampDocPanelWidth(1200, 800)).toBe(800);
  });

  it("trong khoảng thì giữ nguyên, làm tròn tới px", () => {
    expect(clampDocPanelWidth(500.4, 800)).toBe(500);
    expect(clampDocPanelWidth(500.5, 800)).toBe(501);
  });

  it("chỗ còn lại hẹp hơn mức tối thiểu thì mức tối thiểu thắng", () => {
    expect(clampDocPanelWidth(500, 200)).toBe(DOC_PANEL_MIN);
  });

  it("chỗ tối đa = hai cột cộng lại trừ phần cột chat phải giữ, làm tròn xuống", () => {
    expect(CHAT_MIN).toBe(400);
    // Cửa sổ 1440, thanh bên đóng: chat 1024 + khung 416.
    expect(maxDocPanelWidth(416, 1024)).toBe(1040);
    // Khung đang bị CSS co (chat đã chạm 400): chỗ tối đa đúng bằng độ rộng đang vẽ.
    expect(maxDocPanelWidth(624, 400)).toBe(624);
    expect(maxDocPanelWidth(416.6, 1024.2)).toBe(1040);
  });

  it("chỗ tối đa không dưới mức tối thiểu", () => {
    expect(maxDocPanelWidth(320, 300)).toBe(DOC_PANEL_MIN);
  });
});
