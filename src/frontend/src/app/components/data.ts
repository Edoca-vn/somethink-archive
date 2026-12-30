export type Course = {
  id: string;
  name: string;
  code: string;
  credits: number;
  docsByFaculty: Record<string, number>; // số tài liệu từng kho khoa — thẻ môn đọc poolDocCount (coursePool.ts)
  category: string;     // khoa phụ trách môn (courses.faculty_id)
  faculties: string[];  // mọi khoa có học môn (khoa phụ trách ∪ khoa của ngành) — tab khoa lọc theo trường này
  tags: string[];
  description: string;
  syncGroup: string | null; // khóa nhóm "dùng chung kho tài liệu" (null = không chia sẻ)
};

export type CategorySection = "khoa" | "khac";

export type Category = {
  id: string;
  name: string;
  shortName: string;
  count: number;
  section: CategorySection;
};
