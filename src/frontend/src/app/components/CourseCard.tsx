import { FileText, BookOpen, Clock } from "lucide-react";
import type { Course } from "./data";

type CourseCardProps = {
  course: Course;
  docCount: number; // số tài liệu của kho khoa đang xem (poolDocCount)
  onClick: (course: Course) => void;
};

export function CourseCard({ course, docCount, onClick }: CourseCardProps) {
  return (
    <button
      onClick={() => onClick(course)}
      className="w-full text-left group bg-gray-50 hover:bg-white border border-[#0056b3]/30 hover:border-[#0056b3] rounded transition-all duration-200 hover:shadow-md focus:outline-none focus:ring-2 focus:ring-[#0056b3]/40 p-5"
    >
      {/* Bọc layout trong <div>: Safari/iOS (WebKit) không dựng đúng flexbox khi
          flex container là chính <button>, khiến các hàng justify-between bị co lại. */}
      <div className="flex flex-col min-h-[120px] w-full">
        {/* Top Row */}
        <div className="flex items-start justify-between gap-2 mb-3">
          <div className="flex-1 min-w-0">
            <p className="text-xs text-gray-400 mb-1 tracking-wide">{course.code}</p>
            <h3 className="text-gray-800 group-hover:text-[#0056b3] transition-colors truncate">
              {course.name}
            </h3>
          </div>
          <div
            className="flex-shrink-0 w-9 h-9 rounded flex items-center justify-center"
            style={{ backgroundColor: "#0056b3" + "15" }}
          >
            <BookOpen size={16} style={{ color: "#0056b3" }} />
          </div>
        </div>

        {/* Description */}
        <p className="text-xs text-gray-500 mb-4 leading-relaxed line-clamp-2">
          {course.description}
        </p>

        {/* Tags */}
        <div className="flex flex-wrap gap-1.5 mb-4">
          {course.tags.map((tag) => (
            <span
              key={tag}
              className="text-xs px-2 py-0.5 rounded-full border"
              style={{ color: "#0056b3", borderColor: "#0056b3" + "40", backgroundColor: "#0056b3" + "08" }}
            >
              {tag}
            </span>
          ))}
        </div>

        {/* Footer */}
        <div className="mt-auto flex items-center justify-between">
          <div className="flex items-center gap-1 text-gray-500">
            <FileText size={13} />
            <span className="text-xs">{docCount} tài liệu</span>
          </div>
          <div className="flex items-center gap-1 text-gray-500">
            <Clock size={13} />
            <span className="text-xs">{course.credits} tín chỉ</span>
          </div>
        </div>
      </div>
    </button>
  );
}
