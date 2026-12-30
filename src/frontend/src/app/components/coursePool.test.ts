// Chạy: npm --prefix src/frontend test
import { describe, expect, it } from "vitest";
import type { Course } from "./data";
import { defaultUploadFaculty, poolDocCount, poolFaculty, uploadFacultyChoices } from "./coursePool";

function course(id: string, category: string, faculties: string[], docsByFaculty: Record<string, number> = {}): Course {
  return {
    id, name: id, code: id.toUpperCase(), credits: 3,
    docsByFaculty, category, faculties, tags: [], description: "", syncGroup: null,
  };
}

// Môn của Toán, khung các ngành Hóa cũng học ⇒ hai kho.
const XSTK = course("xstk", "toan-co-tin", ["hoa-hoc", "toan-co-tin"], { "toan-co-tin": 25, "hoa-hoc": 2 });
// Môn khối chung: một kho "chung" cho mọi khoa.
const TRIET = course("triet", "chung", ["chung"], { chung: 7 });
// Môn chỉ Vật lí học.
const CO_HOC = course("co-hoc", "vat-ly", ["vat-ly"]);

describe("poolFaculty", () => {
  it("khoa đang xem có học môn → kho của khoa đó", () => {
    expect(poolFaculty(XSTK, "hoa-hoc")).toBe("hoa-hoc");
    expect(poolFaculty(XSTK, "toan-co-tin")).toBe("toan-co-tin");
  });

  it("khoa đang xem không học môn hoặc chưa biết → kho khoa phụ trách", () => {
    expect(poolFaculty(XSTK, "vat-ly")).toBe("toan-co-tin");
    expect(poolFaculty(XSTK, null)).toBe("toan-co-tin");
  });

  it("môn khối chung xem từ tab khoa nào cũng ra kho chung", () => {
    expect(poolFaculty(TRIET, "hoa-hoc")).toBe("chung");
  });
});

describe("poolDocCount", () => {
  it("đếm theo kho đang xem, không cộng các kho khác", () => {
    expect(poolDocCount(XSTK, "hoa-hoc")).toBe(2);
    expect(poolDocCount(XSTK, "toan-co-tin")).toBe(25);
    expect(poolDocCount(TRIET, "hoa-hoc")).toBe(7);
  });

  it("kho chưa có tài liệu → 0", () => {
    expect(poolDocCount(course("x", "toan-co-tin", ["hoa-hoc", "toan-co-tin"], { "toan-co-tin": 4 }), "hoa-hoc")).toBe(0);
  });
});

describe("uploadFacultyChoices", () => {
  it("một môn → mọi khoa có học môn", () => {
    expect(uploadFacultyChoices([XSTK])).toEqual(["hoa-hoc", "toan-co-tin"]);
    expect(uploadFacultyChoices([TRIET])).toEqual(["chung"]);
  });

  it("nhiều môn (link tự thu thập) → hợp các khoa, không lặp", () => {
    expect(uploadFacultyChoices([XSTK, CO_HOC, XSTK])).toEqual(["hoa-hoc", "toan-co-tin", "vat-ly"]);
  });

  it("chưa chọn môn → không có lựa chọn", () => {
    expect(uploadFacultyChoices([])).toEqual([]);
  });
});

describe("defaultUploadFaculty", () => {
  const choices = ["hoa-hoc", "toan-co-tin"];

  it("khoa người đăng có trong lựa chọn → khoa người đăng, kể cả khi mở form từ tab khoa khác", () => {
    expect(defaultUploadFaculty(choices, "hoa-hoc", "toan-co-tin")).toBe("hoa-hoc");
  });

  it("khoa người đăng không có trong lựa chọn → khoa nơi mở form", () => {
    expect(defaultUploadFaculty(choices, "vat-ly", "hoa-hoc")).toBe("hoa-hoc");
    expect(defaultUploadFaculty(choices, null, "toan-co-tin")).toBe("toan-co-tin");
  });

  it("không khoa nào hợp lệ, có ≥ 2 lựa chọn → null (người đăng tự chọn)", () => {
    expect(defaultUploadFaculty(choices, "vat-ly", "dia-ly")).toBeNull();
    expect(defaultUploadFaculty(choices, null, null)).toBeNull();
  });

  it("chỉ một lựa chọn → lấy nó", () => {
    expect(defaultUploadFaculty(["chung"], "hoa-hoc", "hoa-hoc")).toBe("chung");
    expect(defaultUploadFaculty(["chung"], null, null)).toBe("chung");
  });

  it("chưa chọn môn → null", () => {
    expect(defaultUploadFaculty([], "hoa-hoc", "hoa-hoc")).toBeNull();
  });
});
