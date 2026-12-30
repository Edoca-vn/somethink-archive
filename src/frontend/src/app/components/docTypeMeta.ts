import { FileText, BookOpen, Presentation, FileCode, Link2, FileQuestion, type LucideIcon } from "lucide-react";
import type { DocType, RawFeedDocument } from "../../lib/api";

// Nhãn + thứ tự hiển thị theo loại tài liệu — dùng chung cho tab CourseModal và badge PostCard.
export const DOC_TYPE_LABELS: Record<DocType, string> = {
  exam: "Đề thi",
  book: "Giáo trình",
  slides: "Slides",
  note: "Notes/Code",
  link: "Đường link",
  other: "Khác",
};
export const DOC_TYPE_ORDER: DocType[] = ["exam", "book", "slides", "note", "link", "other"];

// Icon + màu cho badge loại tài liệu trên thẻ Bảng tin. Dùng đúng công thức pill sitewide:
// style={{ color, backgroundColor: color+"12", border: "1px solid "+color+"40" }}. book/note lấy màu
// đã dùng sẵn cho các badge liên quan (book ~ "Tổng hợp nhiều môn" #7c3aed, note ~ badge "Code"
// #0d9488 trong CourseModal) để không thêm màu mới ngoài cần thiết.
export const DOC_TYPE_BADGE: Record<DocType, { icon: LucideIcon; color: string }> = {
  exam: { icon: FileText, color: "#0056b3" },
  book: { icon: BookOpen, color: "#7c3aed" },
  slides: { icon: Presentation, color: "#ea580c" },
  note: { icon: FileCode, color: "#0d9488" },
  link: { icon: Link2, color: "#0891b2" },
  other: { icon: FileQuestion, color: "#6b7280" },
};

// Đuôi ảnh xem được inline (khác PDF/code) — dùng để chọn <img> thật hay icon placeholder.
export const IMAGE_EXTS = [".png", ".jpg", ".jpeg", ".webp", ".gif"];

// Nhãn môn trên thẻ Bảng tin và trang chi tiết. Môn thuộc khoa ẩn ("Ngoài danh mục", migration 089) không
// có kho để mở: hiện tên môn in trên đề (metadata.display_subject, script nạp ghi), không kèm tên khoa,
// và nơi gọi hiện bằng chữ thường thay vì nút mở CourseModal.
export const OUTSIDE_CATALOG_HINT = "Không thuộc kho môn nào";

export function feedCourseLabel(doc: Pick<RawFeedDocument, "course" | "faculty" | "metadata">): {
  text: string;
  outsideCatalog: boolean;
} {
  if (doc.faculty.section === "an") {
    return { text: doc.metadata?.display_subject ?? doc.course.name, outsideCatalog: true };
  }
  return { text: `${doc.course.name} · ${doc.faculty.short_name}`, outsideCatalog: false };
}
