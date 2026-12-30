import { describe, expect, it } from "vitest";
import {
  ENTRY_YEAR_CHOICES,
  cohortLabel,
  currentYearVn,
  draftComplete,
  entryYearOptions,
  facultiesWithMajors,
  initialDraft,
  majorsOfFaculty,
  placeDone,
  studyLines,
  withFaculty,
  type StudyDraft,
} from "./studyProfile";
import type { RawMajor } from "../lib/api";

const MAJORS: RawMajor[] = [
  { id: "KHDL", name: "Khoa học dữ liệu", faculty_id: "toan-co-tin" },
  { id: "TH", name: "Toán học", faculty_id: "toan-co-tin" },
  { id: "HD", name: "Hóa dược", faculty_id: "hoa-hoc" },
];

const EMPTY: StudyDraft = { school: null, facultyId: null, majorId: null, entryYear: null };

describe("cohortLabel", () => {
  it("K = năm nhập học − 1955", () => {
    expect(cohortLabel(2019)).toBe("K64");
    expect(cohortLabel(2024)).toBe("K69");
    expect(cohortLabel(1956)).toBe("K1");
  });
});

describe("currentYearVn", () => {
  it("lấy năm theo giờ VN: 17:30 UTC ngày 31/12 đã là năm sau ở VN", () => {
    expect(currentYearVn(new Date("2026-12-31T17:30:00Z"))).toBe(2027);
    expect(currentYearVn(new Date("2026-12-31T16:30:00Z"))).toBe(2026);
  });
});

describe("entryYearOptions", () => {
  it("năm nay lùi dần, đủ số năm, nhãn kèm khoá", () => {
    const opts = entryYearOptions(2026);
    expect(opts).toHaveLength(ENTRY_YEAR_CHOICES);
    expect(opts[0]).toEqual({ value: 2026, label: "2026 · K71" });
    expect(opts[2]).toEqual({ value: 2024, label: "2024 · K69" });
    expect(opts.at(-1)?.value).toBe(2026 - ENTRY_YEAR_CHOICES + 1);
  });

  it("giữ năm đã lưu nằm ngoài khoảng, không nhân đôi năm nằm trong khoảng", () => {
    expect(entryYearOptions(2026, 1990).at(-1)).toEqual({ value: 1990, label: "1990 · K35" });
    expect(entryYearOptions(2026, 2024)).toHaveLength(ENTRY_YEAR_CHOICES);
  });
});

describe("lọc khoa, ngành", () => {
  it("ngành theo khoa; chưa chọn khoa thì rỗng", () => {
    expect(majorsOfFaculty(MAJORS, "toan-co-tin").map((m) => m.id)).toEqual(["KHDL", "TH"]);
    expect(majorsOfFaculty(MAJORS, null)).toEqual([]);
  });

  it("chỉ giữ khoa có ngành, theo thứ tự danh sách khoa", () => {
    const faculties = [{ id: "chung" }, { id: "toan-co-tin" }, { id: "vat-ly" }, { id: "hoa-hoc" }];
    expect(facultiesWithMajors(faculties, MAJORS).map((f) => f.id)).toEqual(["toan-co-tin", "hoa-hoc"]);
  });
});

describe("initialDraft", () => {
  it("chưa khai gì thì chưa chọn trường", () => {
    expect(initialDraft(EMPTY)).toEqual(EMPTY);
  });

  it("tài khoản cũ có khoa từ form đăng ký thì chọn sẵn HUS và khoa đó", () => {
    expect(initialDraft({ ...EMPTY, facultyId: "hoa-hoc" })).toEqual({ ...EMPTY, school: "hus", facultyId: "hoa-hoc" });
  });

  it("đã khai thì giữ nguyên; Trường khác thì không mang khoa", () => {
    const hus: StudyDraft = { school: "hus", facultyId: "toan-co-tin", majorId: "KHDL", entryYear: 2024 };
    expect(initialDraft(hus)).toEqual(hus);
    expect(initialDraft({ ...EMPTY, school: "other" })).toEqual({ ...EMPTY, school: "other" });
  });
});

describe("withFaculty", () => {
  it("đổi khoa thì bỏ ngành, chọn lại cùng khoa thì giữ", () => {
    const d: StudyDraft = { school: "hus", facultyId: "toan-co-tin", majorId: "KHDL", entryYear: 2024 };
    expect(withFaculty(d, "hoa-hoc")).toEqual({ ...d, facultyId: "hoa-hoc", majorId: null });
    expect(withFaculty(d, "toan-co-tin")).toBe(d);
  });
});

describe("placeDone, draftComplete", () => {
  it("Trường khác xong ngay ở bước 1", () => {
    const d: StudyDraft = { ...EMPTY, school: "other" };
    expect(placeDone(d)).toBe(true);
    expect(draftComplete(d)).toBe(true);
  });

  it("HUS cần khoa + ngành cho bước 1, thêm năm mới gửi được", () => {
    expect(placeDone({ ...EMPTY, school: "hus", facultyId: "toan-co-tin" })).toBe(false);
    const step1: StudyDraft = { ...EMPTY, school: "hus", facultyId: "toan-co-tin", majorId: "KHDL" };
    expect(placeDone(step1)).toBe(true);
    expect(draftComplete(step1)).toBe(false);
    expect(draftComplete({ ...step1, entryYear: 2024 })).toBe(true);
  });

  it("chưa chọn trường thì chưa xong", () => {
    expect(placeDone(EMPTY)).toBe(false);
  });
});

describe("studyLines", () => {
  it("đủ khoa, ngành, năm", () => {
    expect(
      studyLines({ facultyId: "toan-co-tin", majorId: "KHDL", entryYear: 2024 }, "Toán - Cơ - Tin học", "Khoa học dữ liệu"),
    ).toEqual({ place: "Toán - Cơ - Tin học · Khoa học dữ liệu", cohort: "Khoá K69 (nhập học 2024)" });
  });

  it("tài khoản cũ chỉ có khoa thì chỉ hiện khoa; Trường khác không có dòng nào", () => {
    expect(studyLines({ facultyId: "hoa-hoc", majorId: null, entryYear: null }, "Hóa học", null)).toEqual({
      place: "Hóa học",
      cohort: null,
    });
    expect(studyLines({ facultyId: null, majorId: null, entryYear: null }, null, null)).toEqual({ place: null, cohort: null });
  });

  it("tên chưa nạp xong thì chưa hiện", () => {
    expect(studyLines({ facultyId: "hoa-hoc", majorId: "HD", entryYear: 2024 }, null, null).place).toBeNull();
  });
});
