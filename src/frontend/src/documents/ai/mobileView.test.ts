import { describe, expect, it } from "vitest";
import { downloadName, headerSubtitle, stripLine } from "./mobileView";

describe("headerSubtitle", () => {
  it("shows the page being read when the viewer reports it", () => {
    expect(headerSubtitle("Tiếng Anh B1", 1, 6)).toBe("Tiếng Anh B1 · Trang 1/6");
  });

  it("falls back to the page count when the viewer cannot report the page", () => {
    expect(headerSubtitle("Giải tích 1", null, 49)).toBe("Giải tích 1 · 49 trang");
  });

  it("shows only the course while the page count is unknown", () => {
    expect(headerSubtitle("Giải tích 1", 3, null)).toBe("Giải tích 1");
    expect(headerSubtitle("Giải tích 1", null, 0)).toBe("Giải tích 1");
  });

  it("never reports a page past the end", () => {
    expect(headerSubtitle("Hóa đại cương", 9, 6)).toBe("Hóa đại cương · Trang 6/6");
  });

  it("drops an empty course instead of leading with a separator", () => {
    expect(headerSubtitle("  ", 2, 6)).toBe("Trang 2/6");
    expect(headerSubtitle("", null, null)).toBe("");
  });
});

describe("stripLine", () => {
  it("counts the pages when known", () => {
    expect(stripLine(6)).toBe("6 trang · Chạm để xem");
  });

  it("still invites a tap when the count is unknown", () => {
    expect(stripLine(null)).toBe("Chạm để xem");
    expect(stripLine(0)).toBe("Chạm để xem");
  });
});

describe("downloadName", () => {
  const pdf = "http://localhost:8000/files/11751d39.pdf";

  it("borrows the server file's extension when the uploader's name has none", () => {
    expect(downloadName("ann", pdf)).toBe("ann.pdf");
  });

  it("keeps a name that already carries the extension, in any case", () => {
    expect(downloadName("De thi giua ky.PDF", pdf)).toBe("De thi giua ky.PDF");
  });

  it("ignores the query string and hash of the file URL", () => {
    expect(downloadName("ann", `${pdf}?v=2#page=3`)).toBe("ann.pdf");
  });

  it("leaves the name alone when the server file has no extension", () => {
    expect(downloadName("ann", "https://api.example.test/files/abc")).toBe("ann");
  });
});
