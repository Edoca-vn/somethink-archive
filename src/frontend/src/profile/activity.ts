// Dòng thời gian "Hoạt động đóng góp" của trang hồ sơ: gom tài liệu theo THÁNG, trong mỗi tháng gom
// theo MÔN. Cùng nguồn với bảng nhiệt (`tai_lieu` của /api/me/contributions), cũng tính ở frontend.
//
// Bản thiết kế còn có hai mục "Bình luận trong N thảo luận" và "Đã upvote N đề thi" — cố ý KHÔNG
// dựng: site chưa có tính năng thảo luận, và số phiếu đã bỏ không nằm trong payload này.
import type { DongGopCuaToi } from "../lib/api";

export type CourseBucket = {
  key: string;
  label: string;
  count: number;
};

export type MonthBucket = {
  /** 'YYYY-MM' — khoá ổn định cho React, không phải nhãn hiển thị. */
  key: string;
  /** vd "Tháng 9, 2026". */
  label: string;
  total: number;
  /** Giảm dần theo số tài liệu, hoà thì theo tên. */
  courses: CourseBucket[];
};

const KHONG_CO_MON = "__khong_mon__";

/** Gom theo tháng, mới nhất trước. Ngày lấy theo giờ ĐỊA PHƯƠNG, cùng lý do với heatmap.ts::dayKey. */
export function groupByMonth(docs: DongGopCuaToi[]): MonthBucket[] {
  const months = new Map<string, { year: number; month: number; courses: Map<string, CourseBucket> }>();

  for (const d of docs) {
    const at = new Date(d.uploaded_at);
    if (Number.isNaN(at.getTime())) continue;

    const key = `${at.getFullYear()}-${String(at.getMonth() + 1).padStart(2, "0")}`;
    let bucket = months.get(key);
    if (!bucket) {
      bucket = { year: at.getFullYear(), month: at.getMonth(), courses: new Map() };
      months.set(key, bucket);
    }

    const courseKey = d.course ? d.course.id : KHONG_CO_MON;
    const label = d.course ? `${d.course.code} · ${d.course.name}` : "Không thuộc môn nào";
    const course = bucket.courses.get(courseKey);
    if (course) course.count += 1;
    else bucket.courses.set(courseKey, { key: courseKey, label, count: 1 });
  }

  return [...months.entries()]
    .sort((a, b) => (a[0] < b[0] ? 1 : -1))
    .map(([key, b]) => {
      const courses = [...b.courses.values()].sort(
        (x, y) => y.count - x.count || x.label.localeCompare(y.label, "vi"),
      );
      return {
        key,
        label: `Tháng ${b.month + 1}, ${b.year}`,
        total: courses.reduce((s, c) => s + c.count, 0),
        courses,
      };
    });
}

/** Câu tóm tắt một mốc. "Môn học" chỉ đếm môn thật — dòng "Không thuộc môn nào" không phải một môn. */
export function monthSummary(m: MonthBucket): string {
  const soMon = m.courses.filter((c) => c.key !== KHONG_CO_MON).length;
  if (soMon === 0) return `Đã đăng ${m.total} tài liệu`;
  return `Đã đăng ${m.total} tài liệu trong ${soMon} môn học`;
}
