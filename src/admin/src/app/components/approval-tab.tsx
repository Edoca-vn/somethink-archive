import { useState } from "react";
import {
  CheckCircle,
  XCircle,
  Eye,
  FileText,
  BookOpen,
  Monitor,
  Code,
  Clock,
  X,
  AlertCircle,
  User,
  Calendar,
  ChevronDown,
  ChevronRight,
} from "lucide-react";

const EDU_BLUE = "#0056b3";

type DocType = "exam" | "book" | "slides" | "notes";

interface PendingDoc {
  id: string;
  type: DocType;
  title: string;
  submittedBy: string;
  submittedAt: string;
  fileSize: string;
  fileExt: string;
  metadata: Record<string, string>;
  description?: string;
}

const DOC_TYPE_CONFIG: Record<DocType, { label: string; icon: React.ElementType; color: string; bg: string }> = {
  exam: { label: "Đề thi", icon: FileText, color: "#0056b3", bg: "#e8f0fe" },
  book: { label: "Sách", icon: BookOpen, color: "#16a34a", bg: "#dcfce7" },
  slides: { label: "Giáo trình & Slides", icon: Monitor, color: "#9333ea", bg: "#f3e8ff" },
  notes: { label: "Notes & Code", icon: Code, color: "#b45309", bg: "#fef3c7" },
};

const EXAM_FIELDS = [
  { key: "subjectName", label: "Tên môn học", required: true },
  { key: "academicYear", label: "Năm học", required: false },
  { key: "semester", label: "Học kỳ", required: false },
  { key: "examType", label: "Loại đề", required: false },
  { key: "school", label: "Trường", required: false },
  { key: "examForm", label: "Hình thức thi", required: false },
];

const BOOK_FIELDS = [
  { key: "bookTitle", label: "Tên sách", required: true },
  { key: "author", label: "Tác giả", required: false },
  { key: "publisher", label: "Nhà xuất bản", required: false },
  { key: "publishYear", label: "Năm xuất bản", required: false },
  { key: "isbn", label: "ISBN", required: false },
  { key: "edition", label: "Phiên bản", required: false },
];

const SLIDES_FIELDS = [
  { key: "subjectName", label: "Môn học", required: true },
  { key: "lecturer", label: "Giảng viên", required: false },
  { key: "school", label: "Trường / Cơ sở", required: false },
  { key: "semester", label: "Học kỳ", required: false },
  { key: "chapter", label: "Chương / Chủ đề", required: false },
];

const NOTES_FIELDS = [
  { key: "subjectName", label: "Môn học", required: true },
  { key: "topic", label: "Chủ đề", required: false },
  { key: "language", label: "Ngôn ngữ lập trình", required: false },
  { key: "framework", label: "Framework", required: false },
  { key: "difficulty", label: "Độ khó", required: false },
];

const FIELD_MAP: Record<DocType, typeof EXAM_FIELDS> = {
  exam: EXAM_FIELDS,
  book: BOOK_FIELDS,
  slides: SLIDES_FIELDS,
  notes: NOTES_FIELDS,
};

const pendingDocs: PendingDoc[] = [
  {
    id: "doc-001",
    type: "exam",
    title: "Đề thi Giải tích 1 - HK1 2024-2025.pdf",
    submittedBy: "Nguyễn Văn An",
    submittedAt: "2025-12-17T08:32:00",
    fileSize: "2.4 MB",
    fileExt: "PDF",
    description: "Đề thi cuối kỳ môn Giải tích 1 của trường ĐH Bách Khoa TP.HCM, bao gồm cả đáp án.",
    metadata: {
      subjectName: "Giải tích 1",
      academicYear: "2024-2025",
      semester: "Học kỳ 1",
      examType: "Cuối kỳ",
      school: "ĐH Bách Khoa TP.HCM",
      examForm: "Tự luận",
    },
  },
  {
    id: "doc-002",
    type: "slides",
    title: "Slides Cấu trúc Dữ liệu & Giải thuật - Chương 3.pptx",
    submittedBy: "Trần Minh Khoa",
    submittedAt: "2025-12-17T09:15:00",
    fileSize: "8.7 MB",
    fileExt: "PPTX",
    description: "Slides bài giảng CTDL&GT chương 3: Danh sách liên kết, Stack, Queue.",
    metadata: {
      subjectName: "Cấu trúc Dữ liệu & Giải thuật",
      lecturer: "PGS.TS Nguyễn Văn Minh",
      school: "ĐH Khoa học Tự nhiên TP.HCM",
      semester: "HK1 2024-2025",
      chapter: "Chương 3: Danh sách liên kết",
    },
  },
  {
    id: "doc-003",
    type: "notes",
    title: "Python Machine Learning Notes - Chapter 5.md",
    submittedBy: "Lê Thị Bình",
    submittedAt: "2025-12-16T22:48:00",
    fileSize: "156 KB",
    fileExt: "MD",
    description: "Notes tóm tắt về Decision Trees và Random Forest bằng Python, kèm code minh họa.",
    metadata: {
      subjectName: "Học máy",
      topic: "Decision Trees & Random Forest",
      language: "Python",
      framework: "scikit-learn, pandas",
      difficulty: "Trung bình",
    },
  },
  {
    id: "doc-004",
    type: "book",
    title: "Introduction to Algorithms - CLRS 4th Edition.pdf",
    submittedBy: "Phạm Đức Long",
    submittedAt: "2025-12-16T14:20:00",
    fileSize: "45.2 MB",
    fileExt: "PDF",
    description: "Sách thuật toán kinh điển CLRS phiên bản thứ 4, bản tiếng Anh.",
    metadata: {
      bookTitle: "Introduction to Algorithms",
      author: "Cormen, Leiserson, Rivest, Stein",
      publisher: "MIT Press",
      publishYear: "2022",
      isbn: "978-0-262-04630-5",
      edition: "4th Edition",
    },
  },
  {
    id: "doc-005",
    type: "exam",
    title: "Đề thi Mạng máy tính - HK2 2023-2024.pdf",
    submittedBy: "Hoàng Thị Nga",
    submittedAt: "2025-12-16T10:05:00",
    fileSize: "1.8 MB",
    fileExt: "PDF",
    metadata: {
      subjectName: "Mạng máy tính",
      academicYear: "2023-2024",
      semester: "Học kỳ 2",
      examType: "Giữa kỳ",
      school: "ĐH Công nghệ - ĐHQGHN",
      examForm: "Trắc nghiệm + Tự luận",
    },
  },
  {
    id: "doc-006",
    type: "slides",
    title: "Database Design Lectures Week 7-9.pdf",
    submittedBy: "Vũ Quang Hưng",
    submittedAt: "2025-12-15T16:30:00",
    fileSize: "12.1 MB",
    fileExt: "PDF",
    metadata: {
      subjectName: "Cơ sở dữ liệu",
      lecturer: "TS. Trần Thị Hồng",
      school: "ĐH FPT",
      semester: "Fall 2024",
      chapter: "Tuần 7-9: Normalization & Indexing",
    },
  },
  {
    id: "doc-007",
    type: "notes",
    title: "React TypeScript Cheat Sheet.pdf",
    submittedBy: "Bùi Thành Nam",
    submittedAt: "2025-12-15T11:22:00",
    fileSize: "890 KB",
    fileExt: "PDF",
    metadata: {
      subjectName: "Lập trình Web",
      topic: "React Hooks & TypeScript",
      language: "TypeScript",
      framework: "React, Vite",
      difficulty: "Trung bình - Nâng cao",
    },
  },
];

function timeAgo(dateStr: string): string {
  const diff = Date.now() - new Date(dateStr).getTime();
  const hours = Math.floor(diff / 3600000);
  if (hours < 1) return "vừa xong";
  if (hours < 24) return `${hours} giờ trước`;
  const days = Math.floor(hours / 24);
  return `${days} ngày trước`;
}

function MetaFieldRow({ label, value, required }: { label: string; value?: string; required?: boolean }) {
  return (
    <div className="flex gap-3 py-2 border-b border-gray-50 last:border-b-0">
      <span className="text-xs text-gray-500 w-36 flex-shrink-0">
        {label}{required && <span className="text-red-500 ml-0.5">*</span>}
      </span>
      <span className="text-sm text-gray-800 font-medium">
        {value || <span className="text-gray-300 italic">—</span>}
      </span>
    </div>
  );
}

interface DetailModalProps {
  doc: PendingDoc;
  onClose: () => void;
  onApprove: (id: string) => void;
  onReject: (id: string, reason: string) => void;
}

function DetailModal({ doc, onClose, onApprove, onReject }: DetailModalProps) {
  const [rejectMode, setRejectMode] = useState(false);
  const [rejectReason, setRejectReason] = useState("");
  const cfg = DOC_TYPE_CONFIG[doc.type];
  const fields = FIELD_MAP[doc.type];

  const handleReject = () => {
    if (rejectReason.trim()) {
      onReject(doc.id, rejectReason);
      onClose();
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ backgroundColor: "rgba(0,0,0,0.4)" }}>
      <div className="bg-white w-full max-w-2xl max-h-[90vh] flex flex-col shadow-2xl">
        {/* Modal header */}
        <div className="flex items-start justify-between p-5 border-b border-gray-100">
          <div className="flex items-start gap-3">
            <div className="p-2.5" style={{ backgroundColor: cfg.bg }}>
              <cfg.icon size={18} style={{ color: cfg.color }} />
            </div>
            <div>
              <p className="text-xs text-gray-400 mb-0.5">{cfg.label}</p>
              <p className="font-semibold text-gray-800 text-sm leading-snug max-w-md">{doc.title}</p>
              <p className="text-xs text-gray-400 mt-1">
                Gửi bởi <span className="font-medium text-gray-600">{doc.submittedBy}</span> · {timeAgo(doc.submittedAt)}
              </p>
            </div>
          </div>
          <button onClick={onClose} className="p-1 text-gray-400 hover:text-gray-600 transition-colors">
            <X size={18} />
          </button>
        </div>

        {/* Modal body */}
        <div className="flex-1 overflow-y-auto p-5 space-y-5">
          {doc.description && (
            <div className="bg-gray-50 p-4">
              <p className="text-xs text-gray-500 uppercase tracking-wide mb-1.5">Mô tả từ người đăng</p>
              <p className="text-sm text-gray-700 leading-relaxed">{doc.description}</p>
            </div>
          )}

          <div>
            <p className="text-xs text-gray-500 uppercase tracking-wide mb-3">Metadata tài liệu</p>
            <div className="border border-gray-100">
              {fields.map((f) => (
                <MetaFieldRow
                  key={f.key}
                  label={f.label}
                  value={doc.metadata[f.key]}
                  required={f.required}
                />
              ))}
            </div>
          </div>

          <div className="flex gap-6 text-sm">
            <div>
              <p className="text-xs text-gray-400 mb-0.5">Định dạng</p>
              <span className="px-2 py-0.5 text-xs font-bold border border-gray-200 text-gray-600">{doc.fileExt}</span>
            </div>
            <div>
              <p className="text-xs text-gray-400 mb-0.5">Kích thước</p>
              <p className="text-sm font-medium text-gray-700">{doc.fileSize}</p>
            </div>
            <div>
              <p className="text-xs text-gray-400 mb-0.5">Thời gian gửi</p>
              <p className="text-sm font-medium text-gray-700">{new Date(doc.submittedAt).toLocaleString("vi-VN")}</p>
            </div>
          </div>

          {rejectMode && (
            <div className="border border-red-100 bg-red-50 p-4">
              <p className="text-xs text-red-700 font-semibold uppercase tracking-wide mb-2">Lý do từ chối</p>
              <textarea
                value={rejectReason}
                onChange={(e) => setRejectReason(e.target.value)}
                placeholder="Nhập lý do từ chối tài liệu này..."
                rows={3}
                className="w-full text-sm border border-red-200 p-2.5 resize-none focus:outline-none focus:border-red-400 bg-white"
              />
            </div>
          )}
        </div>

        {/* Modal footer */}
        <div className="p-5 border-t border-gray-100 flex items-center justify-end gap-3">
          {!rejectMode ? (
            <>
              <button
                onClick={() => setRejectMode(true)}
                className="flex items-center gap-2 px-4 py-2 text-sm border border-red-200 text-red-600 hover:bg-red-50 transition-colors"
              >
                <XCircle size={14} />
                Từ chối
              </button>
              <button
                onClick={() => { onApprove(doc.id); onClose(); }}
                className="flex items-center gap-2 px-4 py-2 text-sm text-white font-medium transition-colors"
                style={{ backgroundColor: EDU_BLUE }}
              >
                <CheckCircle size={14} />
                Phê duyệt
              </button>
            </>
          ) : (
            <>
              <button
                onClick={() => setRejectMode(false)}
                className="px-4 py-2 text-sm border border-gray-200 text-gray-600 hover:bg-gray-50 transition-colors"
              >
                Hủy
              </button>
              <button
                onClick={handleReject}
                disabled={!rejectReason.trim()}
                className="flex items-center gap-2 px-4 py-2 text-sm text-white font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                style={{ backgroundColor: "#dc2626" }}
              >
                <XCircle size={14} />
                Xác nhận từ chối
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

export function ApprovalTab() {
  const [docs, setDocs] = useState<PendingDoc[]>(pendingDocs);
  const [selectedDoc, setSelectedDoc] = useState<PendingDoc | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [filterType, setFilterType] = useState<DocType | "all">("all");
  const [approved, setApproved] = useState<string[]>([]);
  const [rejected, setRejected] = useState<string[]>([]);

  const filtered = docs.filter((d) => filterType === "all" || d.type === filterType);

  const handleApprove = (id: string) => {
    setApproved((prev) => [...prev, id]);
    setDocs((prev) => prev.filter((d) => d.id !== id));
  };

  const handleReject = (id: string) => {
    setRejected((prev) => [...prev, id]);
    setDocs((prev) => prev.filter((d) => d.id !== id));
  };

  const docTypeCounts: Record<string, number> = { all: docs.length };
  docs.forEach((d) => { docTypeCounts[d.type] = (docTypeCounts[d.type] ?? 0) + 1; });

  return (
    <div className="space-y-5">
      {selectedDoc && (
        <DetailModal
          doc={selectedDoc}
          onClose={() => setSelectedDoc(null)}
          onApprove={handleApprove}
          onReject={handleReject}
        />
      )}

      {/* Stats row */}
      <div className="grid grid-cols-4 gap-4">
        {[
          { label: "Chờ duyệt", value: docs.length, color: "#f59e0b" },
          { label: "Đã phê duyệt", value: approved.length, color: "#16a34a" },
          { label: "Đã từ chối", value: rejected.length, color: "#dc2626" },
          { label: "Tổng đã xử lý", value: approved.length + rejected.length, color: EDU_BLUE },
        ].map((s) => (
          <div key={s.label} className="bg-white border border-gray-200 p-4">
            <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">{s.label}</p>
            <p className="text-2xl font-bold" style={{ color: s.color }}>{s.value}</p>
          </div>
        ))}
      </div>

      {/* Filter + list */}
      <div className="bg-white border border-gray-200">
        {/* Filter bar */}
        <div className="flex items-center gap-1 p-4 border-b border-gray-100">
          <span className="text-xs text-gray-500 uppercase tracking-wide mr-2">Lọc:</span>
          {(["all", "exam", "book", "slides", "notes"] as const).map((type) => {
            const count = docTypeCounts[type] ?? 0;
            const label = type === "all" ? "Tất cả" : DOC_TYPE_CONFIG[type].label;
            return (
              <button
                key={type}
                onClick={() => setFilterType(type)}
                className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium border transition-all"
                style={{
                  borderColor: filterType === type ? EDU_BLUE : "#e5e7eb",
                  backgroundColor: filterType === type ? EDU_BLUE : "transparent",
                  color: filterType === type ? "white" : "#6b7280",
                }}
              >
                {label}
                <span
                  className="inline-flex items-center justify-center w-4 h-4 text-xs"
                  style={{
                    backgroundColor: filterType === type ? "rgba(255,255,255,0.25)" : "#f3f4f6",
                    color: filterType === type ? "white" : "#6b7280",
                    borderRadius: 2,
                  }}
                >
                  {count}
                </span>
              </button>
            );
          })}
        </div>

        {/* Document list */}
        {filtered.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-16 text-gray-400">
            <CheckCircle size={40} className="mb-3 text-green-400" />
            <p className="text-sm font-medium text-gray-500">Không có tài liệu nào cần duyệt</p>
            <p className="text-xs text-gray-400 mt-1">Tất cả tài liệu trong danh mục này đã được xử lý</p>
          </div>
        ) : (
          <div className="divide-y divide-gray-50">
            {filtered.map((doc) => {
              const cfg = DOC_TYPE_CONFIG[doc.type];
              const isExpanded = expandedId === doc.id;
              const fields = FIELD_MAP[doc.type];

              return (
                <div key={doc.id} className="transition-colors hover:bg-gray-50/60">
                  <div className="flex items-center gap-4 px-4 py-3.5">
                    {/* Type badge */}
                    <div className="flex-shrink-0 p-2" style={{ backgroundColor: cfg.bg }}>
                      <cfg.icon size={16} style={{ color: cfg.color }} />
                    </div>

                    {/* Info */}
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 mb-0.5">
                        <span
                          className="text-xs font-medium px-1.5 py-0.5"
                          style={{ backgroundColor: cfg.bg, color: cfg.color }}
                        >
                          {cfg.label}
                        </span>
                        <span className="text-xs text-gray-400">{doc.fileExt} · {doc.fileSize}</span>
                      </div>
                      <p className="text-sm font-semibold text-gray-800 truncate">{doc.title}</p>
                      <div className="flex items-center gap-3 mt-0.5">
                        <span className="flex items-center gap-1 text-xs text-gray-400">
                          <User size={10} />
                          {doc.submittedBy}
                        </span>
                        <span className="flex items-center gap-1 text-xs text-gray-400">
                          <Clock size={10} />
                          {timeAgo(doc.submittedAt)}
                        </span>
                        <span className="flex items-center gap-1 text-xs text-gray-400">
                          <Calendar size={10} />
                          {new Date(doc.submittedAt).toLocaleDateString("vi-VN")}
                        </span>
                      </div>
                    </div>

                    {/* Actions */}
                    <div className="flex items-center gap-2 flex-shrink-0">
                      <button
                        onClick={() => setExpandedId(isExpanded ? null : doc.id)}
                        className="flex items-center gap-1 px-2.5 py-1.5 text-xs text-gray-500 border border-gray-200 hover:bg-gray-50 transition-colors"
                      >
                        {isExpanded ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
                        Metadata
                      </button>
                      <button
                        onClick={() => setSelectedDoc(doc)}
                        className="flex items-center gap-1 px-2.5 py-1.5 text-xs border transition-colors"
                        style={{ borderColor: EDU_BLUE, color: EDU_BLUE }}
                      >
                        <Eye size={12} />
                        Chi tiết
                      </button>
                      <button
                        onClick={() => handleReject(doc.id)}
                        className="flex items-center gap-1 px-2.5 py-1.5 text-xs text-red-600 border border-red-200 hover:bg-red-50 transition-colors"
                      >
                        <XCircle size={12} />
                        Từ chối
                      </button>
                      <button
                        onClick={() => handleApprove(doc.id)}
                        className="flex items-center gap-1 px-2.5 py-1.5 text-xs text-white font-medium transition-colors"
                        style={{ backgroundColor: EDU_BLUE }}
                      >
                        <CheckCircle size={12} />
                        Duyệt
                      </button>
                    </div>
                  </div>

                  {/* Expandable metadata */}
                  {isExpanded && (
                    <div className="mx-4 mb-3 border border-gray-100 bg-gray-50 p-4">
                      <div className="flex items-center gap-1.5 mb-3">
                        <AlertCircle size={12} className="text-gray-400" />
                        <p className="text-xs text-gray-500 uppercase tracking-wide">Thông tin Metadata</p>
                      </div>
                      <div className="grid grid-cols-2 gap-x-8">
                        {fields.map((f) => (
                          <div key={f.key} className="flex gap-2 py-1.5 border-b border-gray-100 last:border-b-0">
                            <span className="text-xs text-gray-400 w-28 flex-shrink-0">
                              {f.label}{f.required && <span className="text-red-400">*</span>}
                            </span>
                            <span className="text-xs font-medium text-gray-700">
                              {doc.metadata[f.key] || <span className="text-gray-300 italic">Không có</span>}
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
