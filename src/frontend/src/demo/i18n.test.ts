// Chạy: npm --prefix src/frontend test
import { describe, expect, it } from "vitest";
import { pickLang } from "./i18n";

describe("pickLang", () => {
  it("?lang= trên URL thắng mọi thứ khác", () => {
    expect(pickLang("?lang=en", "vi", "vi-VN")).toBe("en");
    expect(pickLang("?x=1&lang=vi", "en", "en-US")).toBe("vi");
  });

  it("?lang= lạ thì bỏ qua, dùng lựa chọn đã lưu", () => {
    expect(pickLang("?lang=fr", "en", "vi-VN")).toBe("en");
  });

  it("không có URL lẫn lựa chọn đã lưu thì theo ngôn ngữ trình duyệt", () => {
    expect(pickLang("", null, "vi-VN")).toBe("vi");
    expect(pickLang("", null, "VI")).toBe("vi");
    expect(pickLang("", null, "en-GB")).toBe("en");
    expect(pickLang("", null, "ja")).toBe("en");
  });

  it("giá trị đã lưu hỏng thì theo ngôn ngữ trình duyệt", () => {
    expect(pickLang("", "xx", "en-US")).toBe("en");
  });

  it("không biết gì thì tiếng Việt", () => {
    expect(pickLang("", null, undefined)).toBe("vi");
  });
});
