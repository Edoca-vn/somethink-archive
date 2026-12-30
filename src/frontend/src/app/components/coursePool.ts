import type { Course } from "./data";

// Mỗi khoa một kho tài liệu trên cùng một dòng môn (migration 079). Các hàm ở đây chép luật
// document_faculty() của backend để giao diện biết đang xem kho nào và đăng vào kho nào.

// Kho đang xem: khoa đang xem nếu khoa đó học môn, không thì khoa phụ trách — đúng document_faculty(môn,
// khoa). Khoa đang xem = tab khoa, hoặc khoa của bài post nếu mở môn từ Bảng tin.
export function poolFaculty(course: Course, viewingFacultyId: string | null): string {
  return viewingFacultyId && course.faculties.includes(viewingFacultyId) ? viewingFacultyId : course.category;
}

// Số tài liệu trên thẻ môn = số của kho đang xem, không phải tổng mọi kho.
export function poolDocCount(course: Course, viewingFacultyId: string | null): number {
  return course.docsByFaculty[poolFaculty(course, viewingFacultyId)] ?? 0;
}

// Các kho người đăng được chọn: mọi khoa có học ít nhất một môn sắp đăng. Thường chỉ một môn; link tự thu
// thập đăng nhiều môn một lượt và gửi chung một khoa — môn nào khoa đó không học thì backend tự rơi về
// khoa hợp lệ của môn. Form chỉ hiện ô chọn khi có từ 2 kho trở lên.
export function uploadFacultyChoices(courses: Course[]): string[] {
  return [...new Set(courses.flatMap((c) => c.faculties))].sort();
}

// Kho điền sẵn trong form: khoa người đăng nếu có trong các lựa chọn → khoa của nơi mở form (tab, hoặc
// kho đang xem trong trang môn) → chỉ một lựa chọn thì lấy nó → null (người đăng phải tự chọn).
export function defaultUploadFaculty(
  choices: string[],
  userFacultyId: string | null,
  contextFacultyId: string | null,
): string | null {
  if (userFacultyId && choices.includes(userFacultyId)) return userFacultyId;
  if (contextFacultyId && choices.includes(contextFacultyId)) return contextFacultyId;
  return choices.length === 1 ? choices[0] : null;
}
