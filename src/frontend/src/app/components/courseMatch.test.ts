// Chạy: npm --prefix src/frontend test
import { describe, expect, it } from "vitest";
import type { Category, Course } from "./data";
import {
  matchFolderCourse, orderTwinsByFaculty, pickTwinByFaculty, resolveCourse, resolveCourseByLabel,
  sameNameCourses, twinFacultyCourses, twinFacultyLabel,
} from "./courseMatch";

function course(id: string, name: string, code: string, faculties: string[], syncGroup: string | null = null): Course {
  return {
    id, name, code, credits: 3, docsByFaculty: {}, category: faculties[0], faculties,
    tags: [], description: "", syncGroup,
  };
}

// Hai môn "Học máy" ở hai khoa (dữ liệu thật trên dev).
const HM_TOAN = course("mat3533", "Học máy", "MAT3533", ["toan-co-tin"]);
const HM_LY = course("phy3638", "Học máy", "PHY3638", ["vat-ly"]);
// "Hóa học hữu cơ": một môn học ở hai khoa, môn kia chỉ ở Hóa.
const HHHC_SINH = course("che1081", "Hóa học hữu cơ", "CHE1081", ["moi-truong", "sinh-hoc"]);
const HHHC_HOA = course("che1129", "Hóa học hữu cơ", "CHE1129", ["hoa-hoc"]);
// Hai mã cùng một nhóm kho (bí danh) — không phải sinh đôi của nhau.
const AI_1 = course("mat1206e", "Nhập môn Trí tuệ nhân tạo", "MAT1206E", ["toan-co-tin"], "g-nmttnt");
const AI_2 = course("mat3508", "Nhập môn trí tuệ nhân tạo", "MAT3508", ["toan-co-tin"], "g-nmttnt");
const AI_LY = course("phy1313", "Nhập môn Trí tuệ nhân tạo", "PHY1313", ["vat-ly"]);
const GT1 = course("mat1093", "Giải tích 1", "MAT1093", ["toan-co-tin", "vat-ly"]);

const COURSES = [HM_LY, HM_TOAN, HHHC_SINH, HHHC_HOA, AI_1, AI_2, AI_LY, GT1];

const CATEGORIES: Category[] = [
  { id: "toan-co-tin", name: "Toán - Cơ - Tin học", shortName: "Toán - Cơ - Tin", count: 0, section: "khoa" },
  { id: "vat-ly", name: "Vật lí", shortName: "Vật lí", count: 0, section: "khoa" },
  { id: "hoa-hoc", name: "Hóa học", shortName: "Hóa học", count: 0, section: "khoa" },
  { id: "sinh-hoc", name: "Sinh học", shortName: "Sinh học", count: 0, section: "khoa" },
  { id: "moi-truong", name: "Môi trường", shortName: "Môi trường", count: 0, section: "khoa" },
];

describe("sameNameCourses", () => {
  it("môn trùng tên khác nhóm → cả hai, kể cả chính nó", () => {
    expect(sameNameCourses(COURSES, HM_TOAN).map((c) => c.id).sort()).toEqual(["mat3533", "phy3638"]);
  });

  it("môn không trùng tên → chỉ chính nó", () => {
    expect(sameNameCourses(COURSES, GT1)).toEqual([GT1]);
  });

  it("bí danh cùng nhóm không tính là sinh đôi", () => {
    const onlyAliases = [AI_1, AI_2, GT1];
    expect(sameNameCourses(onlyAliases, AI_1)).toEqual([AI_1]);
  });
});

describe("pickTwinByFaculty", () => {
  it("khoa người đăng học đúng một nhóm → môn của nhóm đó", () => {
    expect(pickTwinByFaculty([HM_LY, HM_TOAN], "toan-co-tin")).toBe(HM_TOAN);
    expect(pickTwinByFaculty([HHHC_SINH, HHHC_HOA], "sinh-hoc")).toBe(HHHC_SINH);
  });

  it("Trường khác hoặc khoa không học môn nào → null", () => {
    expect(pickTwinByFaculty([HM_LY, HM_TOAN], null)).toBeNull();
    expect(pickTwinByFaculty([HM_LY, HM_TOAN], "hoa-hoc")).toBeNull();
  });
});

describe("resolveCourse với môn sinh đôi", () => {
  it("chọn môn thuộc khoa người đăng dù môn kia đứng trước trong danh mục", () => {
    expect(resolveCourse(COURSES, "Học máy", undefined, "toan-co-tin").courseId).toBe("mat3533");
    expect(resolveCourse(COURSES, "học máy", undefined, "vat-ly").courseId).toBe("phy3638");
  });

  it("Trường khác → để trống và trả các môn sinh đôi", () => {
    const r = resolveCourse(COURSES, "Học máy", undefined, null);
    expect(r.courseId).toBe("");
    expect(r.ambiguous?.map((c) => c.id).sort()).toEqual(["mat3533", "phy3638"]);
  });

  it("khoa người đăng không học môn nào trong số đó → để trống", () => {
    const r = resolveCourse(COURSES, "Học máy", undefined, "hoa-hoc");
    expect(r.courseId).toBe("");
    expect(r.ambiguous).toHaveLength(2);
  });

  it("môn đang có trong form được giữ, không xét khoa", () => {
    expect(resolveCourse(COURSES, "Học máy", "phy3638", "toan-co-tin").courseId).toBe("phy3638");
  });

  it("bí danh cùng nhóm: giữ đúng mã đã khớp khi nhóm đó thuộc khoa người đăng", () => {
    expect(resolveCourse(COURSES, "Nhập môn trí tuệ nhân tạo", undefined, "toan-co-tin").courseId).toBe("mat1206e");
    expect(resolveCourse(COURSES, "Nhập môn trí tuệ nhân tạo", undefined, "vat-ly").courseId).toBe("phy1313");
  });

  it("tên không trùng → kết quả như cũ, kể cả với Trường khác", () => {
    const r = resolveCourse(COURSES, "Giải tích 1", undefined, null);
    expect(r.courseId).toBe("mat1093");
    expect(r.ambiguous).toBeUndefined();
  });
});

describe("resolveCourseByLabel với môn sinh đôi", () => {
  it("mã môn vẫn thắng, không xét khoa", () => {
    const r = resolveCourseByLabel(COURSES, { subject_name: "Học máy", course_code: "PHY3638" }, undefined, "toan-co-tin");
    expect(r.courseId).toBe("phy3638");
    expect(r.ambiguous).toBeUndefined();
  });

  it("không có mã → luật khoa người đăng", () => {
    expect(resolveCourseByLabel(COURSES, { subject_name: "Hóa học hữu cơ" }, undefined, "hoa-hoc").courseId).toBe("che1129");
    expect(resolveCourseByLabel(COURSES, { subject_name: "Hóa học hữu cơ" }, undefined, null).ambiguous).toHaveLength(2);
  });
});

describe("matchFolderCourse với môn sinh đôi", () => {
  it("chốt theo khoa người đăng", () => {
    expect(matchFolderCourse(COURSES, "3. Học máy", "vat-ly")?.id).toBe("phy3638");
  });

  it("không chốt được → undefined", () => {
    expect(matchFolderCourse(COURSES, "3. Học máy", null)).toBeUndefined();
    expect(matchFolderCourse(COURSES, "Học máy", "hoa-hoc")).toBeUndefined();
  });

  it("tên không trùng → như cũ", () => {
    expect(matchFolderCourse(COURSES, "1. Giải tích 1", null)?.id).toBe("mat1093");
  });
});

describe("orderTwinsByFaculty", () => {
  it("môn thuộc khoa người đăng lên ngay trước môn sinh đôi của nó", () => {
    const list = [GT1, HM_LY, HHHC_HOA, HM_TOAN];
    expect(orderTwinsByFaculty(list, "toan-co-tin").map((c) => c.id)).toEqual(["mat1093", "mat3533", "phy3638", "che1129"]);
  });

  it("đã đúng thứ tự, hoặc không có khoa → giữ nguyên", () => {
    const list = [HM_TOAN, HM_LY, GT1];
    expect(orderTwinsByFaculty(list, "toan-co-tin")).toEqual(list);
    expect(orderTwinsByFaculty([HM_LY, HM_TOAN], null)).toEqual([HM_LY, HM_TOAN]);
  });
});

describe("twinFacultyLabel", () => {
  it("môn sinh đôi → tên ngắn các khoa có học", () => {
    expect(twinFacultyLabel(HM_TOAN, COURSES, CATEGORIES)).toBe("Toán - Cơ - Tin");
    expect(twinFacultyLabel(HHHC_SINH, COURSES, CATEGORIES)).toBe("Sinh học, Môi trường");
  });

  it("môn không trùng tên → null", () => {
    expect(twinFacultyLabel(GT1, COURSES, CATEGORIES)).toBeNull();
  });
});

describe("twinFacultyCourses", () => {
  const ids = (m: Map<string, Course>) => Object.fromEntries([...m].map(([f, c]) => [f, c.id]));

  it("môn sinh đôi → khoa của môn kia ứng với môn kia", () => {
    expect(ids(twinFacultyCourses(COURSES, HM_TOAN))).toEqual({ "toan-co-tin": "mat3533", "vat-ly": "phy3638" });
  });

  it("môn nhiều khoa có sinh đôi → khoa của chính nó giữ nó, khoa của sinh đôi đổi môn", () => {
    expect(ids(twinFacultyCourses(COURSES, HHHC_SINH)))
      .toEqual({ "moi-truong": "che1081", "sinh-hoc": "che1081", "hoa-hoc": "che1129" });
  });

  it("bí danh cùng nhóm không thành lựa chọn đổi môn", () => {
    expect(ids(twinFacultyCourses(COURSES, AI_1))).toEqual({ "toan-co-tin": "mat1206e", "vat-ly": "phy1313" });
  });

  it("môn không trùng tên → chỉ các khoa của chính nó", () => {
    expect(ids(twinFacultyCourses(COURSES, GT1))).toEqual({ "toan-co-tin": "mat1093", "vat-ly": "mat1093" });
  });
});
