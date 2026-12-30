import { useState } from "react";
import { Link } from "react-router";
import { fileUrl, pdfThumbnailUrl } from "../../lib/api";
import type { FeedDocument } from "../../lib/hooks";
import { ContributorAvatar, VotePills } from "./CourseModal";
import { DOC_TYPE_LABELS, DOC_TYPE_BADGE, IMAGE_EXTS, OUTSIDE_CATALOG_HINT, feedCourseLabel } from "./docTypeMeta";

// "Vừa xong" / "N phút/giờ/ngày trước", rồi ngày tuyệt đối sau ~30 ngày — vốn từ mới, nơi khác trong
// app dùng toLocaleDateString tuyệt đối; hợp lý cho 1 bảng tin đọc theo dòng thời gian gần.
function relativeTime(iso: string): string {
  const diffMs = Date.now() - new Date(iso).getTime();
  const min = Math.floor(diffMs / 60000);
  if (min < 1) return "Vừa xong";
  if (min < 60) return `${min} phút trước`;
  const hour = Math.floor(min / 60);
  if (hour < 24) return `${hour} giờ trước`;
  const day = Math.floor(hour / 24);
  if (day < 30) return `${day} ngày trước`;
  return new Date(iso).toLocaleDateString("vi-VN");
}

// Feed không có metadata OCR (xem lib/api.ts::RawFeedDocument) → tên hiển thị đơn giản hơn
// docDisplayName của CourseModal, không suy từ đề thi/học kỳ.
function feedDisplayName(doc: FeedDocument): string {
  if (doc.file_name) return doc.file_name;
  return `Tài liệu ${new Date(doc.uploaded_at).toLocaleDateString("vi-VN")}`;
}

type PostCardProps = {
  doc: FeedDocument;
  onVote: (doc: FeedDocument, vote: "up" | "down") => void;
  onOpenCourse: (courseId: string, facultyId: string) => void;
};

export function PostCard({ doc, onVote, onOpenCourse }: PostCardProps) {
  const badge = DOC_TYPE_BADGE[doc.doc_type];
  const BadgeIcon = badge.icon;
  const isLink = doc.doc_type === "link";
  const url = doc.image_url?.toLowerCase() ?? "";
  const isImage = IMAGE_EXTS.some((e) => url.endsWith(e));
  const isPdf = url.endsWith(".pdf");
  const [pdfThumbFailed, setPdfThumbFailed] = useState(false);
  const [linkThumbFailed, setLinkThumbFailed] = useState(false);
  const contributor = doc.contributors[0] ?? null;
  const displayName = feedDisplayName(doc);
  const courseLabel = feedCourseLabel(doc);

  const previewContent = (
    <>
      <p className="text-sm font-medium text-gray-800 group-hover:text-[#0056b3] transition-colors line-clamp-2 mb-2">
        {displayName}
      </p>
      {doc.description && (
        <p className="text-xs text-gray-500 line-clamp-2 mb-2">{doc.description}</p>
      )}
      {isImage ? (
        <div className="w-full max-h-[560px] overflow-hidden rounded border border-gray-100 bg-gray-50 flex items-center justify-center">
          <img
            src={fileUrl(doc.image_url ?? "")}
            alt=""
            loading="lazy"
            className="w-full max-h-[560px] object-contain"
          />
        </div>
      ) : isPdf && !pdfThumbFailed ? (
        <div className="w-full max-h-[560px] overflow-hidden rounded border border-gray-100 bg-gray-50 flex items-center justify-center">
          <img
            src={pdfThumbnailUrl(doc.id)}
            alt=""
            loading="lazy"
            onError={() => setPdfThumbFailed(true)}
            className="w-full max-h-[560px] object-contain"
          />
        </div>
      ) : isLink && doc.metadata?.thumbnail && !linkThumbFailed ? (
        <div className="w-full max-h-[560px] overflow-hidden rounded border border-gray-100 bg-gray-50 flex items-center justify-center">
          <img
            src={doc.metadata.thumbnail}
            alt=""
            loading="lazy"
            onError={() => setLinkThumbFailed(true)}
            className="w-full max-h-[560px] object-contain"
          />
        </div>
      ) : (
        <div
          className="w-full h-40 rounded flex items-center justify-center"
          style={{ backgroundColor: badge.color + "12", color: badge.color }}
        >
          <BadgeIcon size={40} />
        </div>
      )}
    </>
  );

  return (
    // isolate: nhốt mọi z-* bên trong thẻ, không để vượt SiteHeader sticky (z-10) khi cuộn.
    <div className="rounded border border-gray-200 bg-white p-4 isolate">
      {/* Header: người đăng (trái) + loại tài liệu/tag môn-Khoa (phải, bấm mở CourseModal; môn ngoài danh mục không mở được) */}
      <div className="flex items-center justify-between gap-2 mb-3">
        <div className="flex items-center gap-2 min-w-0">
          <ContributorAvatar name={contributor?.name ?? null} avatar={contributor?.avatar ?? null} />
          <span className="text-xs text-gray-500 truncate">{contributor?.name ?? "Không rõ người đăng"}</span>
        </div>
        <div className="flex items-center gap-2 min-w-0">
          {courseLabel.outsideCatalog ? (
            <span title={OUTSIDE_CATALOG_HINT} className="text-xs text-gray-500 truncate">
              {courseLabel.text}
            </span>
          ) : (
            <button
              type="button"
              onClick={() => onOpenCourse(doc.course.id, doc.faculty.id)}
              title={doc.course.code}
              className="text-xs text-gray-500 hover:text-[#0056b3] transition-colors truncate"
            >
              {courseLabel.text}
            </button>
          )}
          <span
            className="inline-flex items-center gap-1 text-[11px] leading-none px-2 py-1 rounded-full whitespace-nowrap flex-shrink-0"
            style={{ color: badge.color, backgroundColor: badge.color + "12", border: "1px solid " + badge.color + "40" }}
          >
            <BadgeIcon size={11} />
            {DOC_TYPE_LABELS[doc.doc_type]}
          </span>
        </div>
      </div>

      {/* Tiêu đề + vùng preview lớn (kiểu Reddit) — link thì mở URL ngoài ở tab mới (không có file phía
          mình để xem); còn lại điều hướng client-side (react-router) tới /documents/:id, giữ Bảng tin
          không unmount ở phía sau (xem lib/hooks.ts::useFeed cache) — giống DocRow. */}
      {isLink ? (
        <a href={doc.url ?? "#"} target="_blank" rel="noopener noreferrer" className="group block">
          {previewContent}
        </a>
      ) : (
        <Link to={`/documents/${doc.id}`} className="group block">
          {previewContent}
        </Link>
      )}

      {/* Footer: vote (trái, kể cả bài của chính mình — backend tính điểm xếp hạng bản đại diện loại tự
          vote riêng, xem routes/documents.py::list_documents net_score_no_self) + thời gian tương đối (phải) */}
      <div className="flex items-center justify-between mt-3 pt-3 border-t border-gray-50">
        <VotePills doc={doc} onVote={onVote} />
        <span className="text-xs text-gray-400 flex-shrink-0">{relativeTime(doc.uploaded_at)}</span>
      </div>
    </div>
  );
}
