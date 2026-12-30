// Logic thuần của thông tin học tập (trường, khoa, ngành, năm nhập học): dùng chung cho thẻ bắt buộc
// sau đăng nhập (StudyProfileGate), khối sửa ở /account (StudySection) và dòng hồ sơ ở /profile.
import type { RawMajor, School } from "../lib/api";

// Khoá HUS đánh số theo năm nhập học: K1 nhập học 1956 ⇒ K = năm − 1955 (2019 = K64, 2024 = K69).
const COHORT_OFFSET = 1955;
// Số năm gần nhất có trong ô chọn năm nhập học (tính cả năm nay).
export const ENTRY_YEAR_CHOICES = 12;

export function cohortLabel(entryYear: number): string {
  return `K${entryYear - COHORT_OFFSET}`;
}

/** Năm hiện tại theo giờ VN, khớp mốc backend dùng để chặn năm nhập học (academic_year.hom_nay_vn). */
export function currentYearVn(now: Date = new Date()): number {
  return Number(new Intl.DateTimeFormat("en", { timeZone: "Asia/Ho_Chi_Minh", year: "numeric" }).format(now));
}

/** Ô chọn năm: năm nay lùi dần, nhãn "2024 · K69". Năm đã lưu mà nằm ngoài khoảng (người học lâu năm
 *  khai trước đây) vẫn được giữ ở cuối danh sách, để mở /account không làm mất giá trị cũ. */
export function entryYearOptions(currentYear: number, keep: number | null = null): { value: number; label: string }[] {
  const years = Array.from({ length: ENTRY_YEAR_CHOICES }, (_, i) => currentYear - i);
  if (keep !== null && !years.includes(keep)) years.push(keep);
  return years.map((y) => ({ value: y, label: `${y} · ${cohortLabel(y)}` }));
}

export function majorsOfFaculty(majors: RawMajor[], facultyId: string | null): RawMajor[] {
  return facultyId ? majors.filter((m) => m.faculty_id === facultyId) : [];
}

/** Khoa chọn được = khoa có ít nhất một ngành (backend đã bỏ 'chung' và khoa không phải khoa thật),
 *  giữ thứ tự của danh sách khoa. */
export function facultiesWithMajors<F extends { id: string }>(faculties: F[], majors: RawMajor[]): F[] {
  const ids = new Set(majors.map((m) => m.faculty_id));
  return faculties.filter((f) => ids.has(f.id));
}

export type StudyDraft = {
  school: School | null;
  facultyId: string | null;
  majorId: string | null;
  entryYear: number | null;
};

/** Giá trị ban đầu của ô chọn. Tài khoản mật khẩu cũ đã chọn khoa ở form đăng ký (school còn null)
 *  thì chọn sẵn HUS và khoa đó. */
export function initialDraft(user: StudyDraft): StudyDraft {
  const school = user.school ?? (user.facultyId ? "hus" : null);
  if (school !== "hus") return { school, facultyId: null, majorId: null, entryYear: null };
  return { school, facultyId: user.facultyId, majorId: user.majorId, entryYear: user.entryYear };
}

/** Đổi khoa thì bỏ ngành đang chọn: ngành luôn thuộc khoa. */
export function withFaculty(draft: StudyDraft, facultyId: string | null): StudyDraft {
  return facultyId === draft.facultyId ? draft : { ...draft, facultyId, majorId: null };
}

/** Bước 1 xong: Trường khác, hoặc HUS đã có khoa + ngành. */
export function placeDone(draft: StudyDraft): boolean {
  return draft.school === "other" || (draft.school === "hus" && !!draft.facultyId && !!draft.majorId);
}

/** Đủ để gửi: Trường khác, hoặc HUS có ngành + năm. */
export function draftComplete(draft: StudyDraft): boolean {
  return draft.school === "other" || (placeDone(draft) && draft.entryYear !== null);
}

/** Hai dòng trên hồ sơ: "Toán - Cơ - Tin học · Khoa học dữ liệu" và "Khoá K69 (nhập học 2024)".
 *  Trường khác hoặc chưa khai thì không có dòng nào (null). */
export function studyLines(
  profile: { facultyId: string | null; majorId: string | null; entryYear: number | null },
  facultyName: string | null,
  majorName: string | null,
): { place: string | null; cohort: string | null } {
  const place = [profile.facultyId ? facultyName : null, profile.majorId ? majorName : null]
    .filter(Boolean)
    .join(" · ");
  const cohort = profile.entryYear !== null
    ? `Khoá ${cohortLabel(profile.entryYear)} (nhập học ${profile.entryYear})`
    : null;
  return { place: place || null, cohort };
}
