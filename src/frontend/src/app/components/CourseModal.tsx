import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router";
import { X, FileText, FileCode, Clock, ExternalLink, Tag, ImageIcon, Loader2, Link2, Layers, ChevronDown, ChevronUp, ChevronRight, User, Plus } from "lucide-react";
import type { Course } from "./data";
import { useDocuments, useDocumentGroups, type Document } from "../../lib/hooks";
import { deleteDocument, type DocType, type SourceKind, type NoteKind, type LinkType, type DocumentGroup } from "../../lib/api";
import { DOC_TYPE_LABELS, DOC_TYPE_ORDER, IMAGE_EXTS } from "./docTypeMeta";
import { Avatar, AvatarImage, AvatarFallback } from "./ui/avatar";

// Nhãn nguồn của giáo trình.
const SOURCE_KIND_LABELS: Record<SourceKind, string> = {
  published: "Sách xuất bản",
  self_authored: "Thầy cô biên soạn",
};

// Nhãn loại con của đường link (badge ngắn). 'other' = link ngoài Drive; 'web' là giá trị CŨ — giữ để render bản ghi cũ.
const LINK_TYPE_LABELS: Record<LinkType, string> = {
  drive_btl: "BTL Drive",
  self_compiled: "Tự tổng hợp",
  other: "Khác",
  web: "Web",
};

// Nhãn loại phần Notes/Code (badge trên từng phần).
const NOTE_KIND_LABELS: Record<NoteKind, string> = {
  lecture_note: "Ghi chép",
  practice_code: "Code",
};
const SOURCE_FILTERS: (SourceKind | "all")[] = ["all", "published", "self_authored"];

// Bộ lọc loại đề — tab Đề thi. Giá trị (trừ "all") khớp doc.ocr.exam_type (xem EXAM_TYPES ở courseMatch).
const EXAM_FILTERS = ["all", "Cuối kỳ", "Giữa kỳ"] as const;
type ExamFilter = (typeof EXAM_FILTERS)[number];

type CourseModalProps = {
  course: Course | null;
  onClose: () => void;
  onContribute?: () => void;
  onContributeToGroup?: (group: DocumentGroup) => void; // góp thêm phần vào đúng bộ này (preselect tab + bộ)
  currentUserSub?: string | null; // để danh sách refetch khi đổi đăng nhập
  sharedWith?: string[];          // mã các môn dùng chung kho tài liệu (cùng sync_group, khoa của kho có học)
  poolFacultyId?: string | null;  // kho khoa đang xem (poolFaculty) — mỗi khoa một kho trên cùng dòng môn
};

// Nhãn hiển thị của bộ: "<loại> <title>". Bộ "thầy cô soạn" đã được buildBookTitle nhúng sẵn tiền tố
// loại vào title (vd "Giáo trình Kĩ thuật lấy mẫu khảo sát") → tránh lặp bằng cách chỉ thêm tiền tố khi
// title CHƯA bắt đầu bằng nó. Bộ "sách xuất bản" (title = tên sách thuần) vẫn được gắn nhãn như cũ.
function groupDisplayTitle(group: DocumentGroup): string {
  const title = group.title?.trim() ?? "";
  // Notes/Code: Tên bộ do người dùng tự đặt (không có quy ước tiền tố) → hiển thị nguyên văn.
  if (group.doc_type === "note") return title || "Notes/Code";
  const noun = group.doc_type === "slides" ? "Slides" : "Giáo trình";
  if (!title) return noun;
  return title.toLowerCase().startsWith(noun.toLowerCase()) ? title : `${noun} ${title}`;
}

function docDisplayName(doc: Document): string {
  if (doc.file_name) return doc.file_name;
  if (doc.ocr) {
    const { academic_year, semester, subject_name } = doc.ocr;
    if (academic_year && semester) return `Đề thi ${semester} ${academic_year}`;
    if (subject_name) return subject_name;
  }
  return `Tài liệu ${new Date(doc.uploaded_at).toLocaleDateString("vi-VN")}`;
}

function docDisplayDate(doc: Document): string {
  return new Date(doc.uploaded_at).toLocaleDateString("vi-VN");
}

// Tooltip rê chuột tài liệu: "<tên đầy đủ>:\n<mô tả>". Thiếu một trong hai → bỏ dấu ':' , chỉ hiện phần còn lại.
function docTooltip(name: string, description?: string | null): string {
  const desc = description?.trim() ?? "";
  if (name && desc) return `${name}:\n${desc}`;
  return name || desc; // chỉ 1 trong 2 (hoặc không có) → không có dấu ':'
}

// Khóa sắp xếp đề thi theo năm học giảm dần: lấy số năm lớn nhất trong academic_year ("2023-2024" → 2024).
// Không có năm → -1 để đẩy xuống cuối danh sách.
function examYearKey(doc: Document): number {
  const years = (doc.ocr?.academic_year ?? "").match(/\d{4}/g);
  return years ? Math.max(...years.map(Number)) : -1;
}

// Nền avatar khuyết ảnh, kiểu Google: chữ trắng trên một màu đậm chọn theo tên. Hex cụ thể vì
// token app-* không ra màu trong bản build.
const AVATAR_COLORS = [
  "#1a73e8", "#d93025", "#188038", "#e37400", "#8430ce",
  "#007b83", "#e52592", "#3949ab", "#795548", "#689f38",
];

// Băm ổn định: cùng một tên luôn ra cùng một màu, ở mọi trang và mọi lần tải.
function avatarColor(name: string): string {
  let hash = 0;
  for (const ch of name) hash = (hash * 31 + ch.codePointAt(0)!) >>> 0;
  return AVATAR_COLORS[hash % AVATAR_COLORS.length];
}

// Tên gọi là từ CUỐI của tên tiếng Việt: "Nguyễn Minh Quân" → "Q".
function avatarInitial(name: string): string {
  const words = name.split(/\s+/);
  return words[words.length - 1].charAt(0).toUpperCase();
}

// Avatar người đăng — công khai cho mọi người. Rê chuột (title) hiện tên; khuyết ảnh → chữ đầu của
// tên gọi trên nền màu theo tên, khuyết cả tên → icon người chung trên nền xám. `className` để
// override cỡ/viền khi xếp chồng.
export function ContributorAvatar({ name, avatar, className }: { name: string | null; avatar: string | null; className?: string }) {
  const trimmed = name?.trim() ?? "";
  return (
    <Avatar className={`size-6 ${className ?? ""}`} title={name ?? "Không rõ người đăng"}>
      {avatar && <AvatarImage src={avatar} alt={name ?? ""} />}
      {trimmed ? (
        <AvatarFallback className="text-[10px] font-medium text-white" style={{ backgroundColor: avatarColor(trimmed) }}>
          {avatarInitial(trimmed)}
        </AvatarFallback>
      ) : (
        <AvatarFallback className="text-[10px] text-gray-600 bg-gray-100">
          <User size={12} />
        </AvatarFallback>
      )}
    </Avatar>
  );
}

// Cụm avatar người góp xếp chồng — hiện tối đa 3, dư thì badge "+N". Dùng cho cả dòng tài liệu
// (nhiều người gửi bản trùng cứng) lẫn thẻ bộ (gộp người góp xuyên các phần).
export type Contributor = { id: string | null; name: string | null; avatar: string | null };
export function ContributorStack({ contributors }: { contributors: Contributor[] }) {
  if (contributors.length === 0) return null;
  const shown = contributors.slice(0, 3);
  const extra = contributors.length - shown.length;
  // Lúc nghỉ avatar xếp chồng (-ml-2); rê chuột vào cụm (named group "stack") thì dãn ra
  // (ml-1) để mỗi avatar tách rời, rê vào từng cái xem tên (tooltip title).
  return (
    <div className="group/stack flex items-center">
      {shown.map((c, i) => (
        <div key={c.id ?? i} className={`transition-all duration-200 ${i === 0 ? "" : "-ml-2 group-hover/stack:ml-1"}`}>
          <ContributorAvatar name={c.name} avatar={c.avatar} className="ring-2 ring-white" />
        </div>
      ))}
      {extra > 0 && (
        <span className="-ml-2 group-hover/stack:ml-1 transition-all duration-200 inline-flex items-center justify-center size-6 rounded-full bg-gray-200 text-[10px] text-gray-600 ring-2 ring-white">
          +{extra}
        </span>
      )}
    </div>
  );
}

// Hai viên "thuốc" 👍/👎 — hiện dùng riêng cho footer thẻ Bảng tin (Feed/PostCard.tsx), trang môn học
// (CourseModal/DocRow) đã bỏ vote. Cố ý nằm trong dòng chảy (không absolute/z-*): trước đây z-10 bằng
// đúng z-10 của SiteHeader sticky, lại đứng sau trong DOM nên nổi đè lên header khi cuộn.
// Số liệu CÔNG KHAI (hiện cho cả khách chưa đăng nhập); chỉ bấm mới cần đăng nhập — xử lý ở onVote phía
// component gọi. Generic trên T để dùng chung được với Document (trang môn) lẫn FeedDocument (Bảng tin,
// thiếu `ocr` nhưng cùng đủ 4 trường vote) mà không cần một type cha chung.
export function VotePills<T extends { upvotes: number; downvotes: number; my_vote: "up" | "down" | null }>(
  { doc, onVote }: { doc: T; onVote: (doc: T, vote: "up" | "down") => void },
) {
  const pill = (active: boolean, activeClasses: string) =>
    `inline-flex items-center gap-0.5 text-[11px] leading-none px-1.5 py-1 rounded-full border shadow-md transition-colors ${
      active ? activeClasses : "text-gray-500 bg-white border-gray-200 hover:bg-gray-50"
    }`;
  return (
    <div className="flex items-center gap-1">
      <button
        type="button"
        title="Hữu ích"
        onClick={(e) => { e.preventDefault(); e.stopPropagation(); onVote(doc, "up"); }}
        className={pill(doc.my_vote === "up", "text-white bg-[#16a34a] border-[#16a34a]")}
      >
        <ChevronUp size={12} /> {doc.upvotes}
      </button>
      <button
        type="button"
        title="Không hữu ích"
        onClick={(e) => { e.preventDefault(); e.stopPropagation(); onVote(doc, "down"); }}
        className={pill(doc.my_vote === "down", "text-white bg-red-600 border-red-600")}
      >
        <ChevronDown size={12} /> {doc.downvotes}
      </button>
    </div>
  );
}

// Một dòng tài liệu (link mở tệp). `nameOverride` để hiển thị nhãn phần ("Chương 3: …") trong một bộ.
// `onDelete` truyền cho mọi dòng; chính `mine` mới quyết định có hiện nút "x" ngừng chia sẻ hay không.
// Trang môn học không còn vote (xem VotePills — giờ chỉ dùng ở Bảng tin/PostCard.tsx).
function DocRow({ doc, nameOverride, onDelete }: {
  doc: Document; nameOverride?: string | null;
  onDelete?: (doc: Document) => void;
}) {
  const mine = !!doc.is_mine;
  // Đề thi ĐÃ DUYỆT thì khoá gỡ: thưởng điểm-đóng-góp chỉ cấp cho exam đã duyệt, nếu còn gỡ được
  // thì "đăng → được thưởng → tự gỡ → đăng lại" ăn thưởng hai lần cho cùng một tệp. Chỉ exam —
  // giáo trình/note/link không có thưởng nên vẫn rút bài được. Chặn THẬT nằm ở backend
  // (DELETE /documents/{id} → 409); ở đây chỉ ẩn nút cho khỏi bấm hụt.
  const khoaGo = doc.doc_type === "exam" && doc.approval_status === "approved";
  const isLink = doc.doc_type === "link";
  const url = doc.image_url?.toLowerCase() ?? "";
  const isPdf = url.endsWith(".pdf");
  const isImage = IMAGE_EXTS.some((e) => url.endsWith(e));
  const noteKind = doc.metadata?.note_kind ?? null;
  const displayName = nameOverride || docDisplayName(doc);
  const rowClassName = `relative flex items-center justify-between p-3.5 rounded border group transition-all ${
    mine
      ? "border-green-200 hover:border-green-400 hover:bg-green-50/50"
      : "border-gray-100 hover:border-[#0056b3]/30 hover:bg-gray-50"
  }`;
  const rowContent = (
    <>
      {/* Nút ngừng chia sẻ: chỉ tài liệu của chính người xem VÀ chưa bị khoá gỡ, ẩn tới khi hover. */}
      {mine && onDelete && !khoaGo && (
        <button
          type="button"
          title="Ngừng chia sẻ tài liệu"
          onClick={(e) => { e.preventDefault(); e.stopPropagation(); onDelete(doc); }}
          className="absolute -top-2 -right-2 z-10 size-6 rounded-full bg-white border border-gray-300 shadow-md flex items-center justify-center text-gray-500 opacity-0 scale-90 group-hover:opacity-100 group-hover:scale-100 hover:text-red-600 hover:bg-red-50 hover:border-red-300 transition-all"
        >
          <X size={13} />
        </button>
      )}
      <div className="flex items-center gap-3 min-w-0">
        <div
          className="flex-shrink-0 w-8 h-8 rounded flex items-center justify-center"
          style={mine ? { backgroundColor: "#16a34a14", color: "#16a34a" } : { backgroundColor: "#0056b3" + "12", color: "#0056b3" }}
        >
          {isLink
            ? <Link2 size={14} />
            : isPdf
              ? <FileText size={14} />
              : isImage
                ? <ImageIcon size={14} />
                : <FileCode size={14} />}
        </div>
        <div className="min-w-0">
          <p className={`text-sm text-gray-700 truncate transition-colors ${mine ? "group-hover:text-green-700" : "group-hover:text-[#0056b3]"}`}>
            {displayName}
          </p>
          {doc.metadata?.author && (
            <p className="text-xs text-gray-500 truncate">Tác giả: {doc.metadata.author}</p>
          )}
          {/* Link: tác giả tài liệu (nhóm làm bài) — tách bạch với người đăng (avatar bên phải). */}
          {doc.metadata?.authors && doc.metadata.authors.length > 0 && (
            <p className="text-xs text-gray-500 truncate">Tác giả: {doc.metadata.authors.join(", ")}</p>
          )}
          {doc.description && (
            <p className="text-xs text-gray-500 truncate">{doc.description}</p>
          )}
          <p className="text-xs text-gray-400">{docDisplayDate(doc)}</p>
        </div>
      </div>
      <div className="flex items-center gap-2 flex-shrink-0 ml-3">
        {isLink && doc.metadata?.type && (
          <span
            className="inline-flex items-center text-[11px] leading-none px-2 py-1 rounded-full whitespace-nowrap"
            style={{ color: "#0056b3", backgroundColor: "#0056b3" + "12", border: "1px solid " + "#0056b3" + "40" }}
          >
            {LINK_TYPE_LABELS[doc.metadata.type]}
          </span>
        )}
        {/* Tài liệu tự tổng hợp nhiều môn: cùng link được đăng vào N môn → badge giải thích vì sao xuất hiện ở đây. */}
        {isLink && doc.metadata?.multi && (
          <span
            title={doc.metadata.also_courses?.length ? `Cũng thuộc: ${doc.metadata.also_courses.join(", ")}` : undefined}
            className="inline-flex items-center text-[11px] leading-none px-2 py-1 rounded-full whitespace-nowrap"
            style={{ color: "#7c3aed", backgroundColor: "#7c3aed" + "12", border: "1px solid " + "#7c3aed" + "40" }}
          >
            Tổng hợp nhiều môn
          </span>
        )}
        {doc.metadata?.source_kind && (
          <span
            className="inline-flex items-center text-[11px] leading-none px-2 py-1 rounded-full whitespace-nowrap"
            style={{ color: "#0056b3", backgroundColor: "#0056b3" + "12", border: "1px solid " + "#0056b3" + "40" }}
          >
            {SOURCE_KIND_LABELS[doc.metadata.source_kind]}
          </span>
        )}
        {/* Badge loại phần Notes/Code: Ghi chép (xanh dương) / Code (xanh ngọc) để phân biệt nhanh. */}
        {noteKind && (
          <span
            className="inline-flex items-center text-[11px] leading-none px-2 py-1 rounded-full whitespace-nowrap"
            style={
              noteKind === "practice_code"
                ? { color: "#0d9488", backgroundColor: "#0d948814", border: "1px solid #0d948840" }
                : { color: "#0056b3", backgroundColor: "#0056b3" + "12", border: "1px solid " + "#0056b3" + "40" }
            }
          >
            {NOTE_KIND_LABELS[noteKind]}
          </span>
        )}
        <ContributorStack contributors={doc.contributors} />
        <ExternalLink size={14} className={`text-gray-400 transition-colors ${mine ? "group-hover:text-green-700" : "group-hover:text-[#0056b3]"}`} />
      </div>
    </>
  );
  // link: mở URL ngoài ở tab mới. Còn lại: điều hướng client-side (react-router) tới /documents/:id,
  // không còn full-reload (xem PostCard.tsx — cùng quyết định áp dụng cho cả kho môn học ở đây).
  return isLink ? (
    <a href={doc.url ?? "#"} target="_blank" rel="noopener noreferrer" title={docTooltip(displayName, doc.description)} className={rowClassName}>
      {rowContent}
    </a>
  ) : (
    <Link to={`/documents/${doc.id}`} title={docTooltip(displayName, doc.description)} className={rowClassName}>
      {rowContent}
    </Link>
  );
}

// Thẻ "bộ" nhiều phần — gập/mở để xem các phần theo thứ tự (part_order). Nhãn phần dùng metadata.topic.
// `onContribute` (nếu có) → hiện ô "đóng góp thêm vào bộ này" là phần tử cuối khi mở bộ.
function GroupCard({ group, parts, onContribute, onDelete }: {
  group: DocumentGroup; parts: Document[];
  onContribute?: (group: DocumentGroup) => void;
  onDelete?: (doc: Document) => void;
}) {
  const [open, setOpen] = useState(false);
  const ordered = useMemo(
    () => [...parts].sort((a, b) => (a.part_order ?? 0) - (b.part_order ?? 0)),
    [parts],
  );
  // Người đã góp vào bộ — gộp người góp xuyên các phần (mỗi phần có thể do nhiều người gửi
  // bản trùng cứng), gom trùng theo tên để xếp chồng avatar trên header thẻ.
  const contributors = useMemo(() => {
    const seen = new Map<string, Contributor>();
    for (const p of parts)
      for (const c of p.contributors) {
        const key = c.id ?? "__unknown__";
        if (!seen.has(key)) seen.set(key, c);
      }
    return [...seen.values()];
  }, [parts]);
  return (
    <div className="rounded border border-gray-200 overflow-hidden">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="w-full flex items-center justify-between p-3.5 text-left hover:bg-gray-50 transition-colors"
      >
        <div className="flex items-center gap-3 min-w-0">
          <div className="flex-shrink-0 w-8 h-8 rounded flex items-center justify-center" style={{ backgroundColor: "#0056b3" + "12", color: "#0056b3" }}>
            <Layers size={14} />
          </div>
          <div className="min-w-0">
            <p className="text-sm text-gray-700 truncate">{groupDisplayTitle(group)}</p>
            {group.author && <p className="text-xs text-gray-500 truncate">Tác giả: {group.author}</p>}
          </div>
        </div>
        <div className="flex items-center gap-2 flex-shrink-0 ml-3">
          {group.source_kind && (
            <span className="inline-flex items-center text-[11px] leading-none px-2 py-1 rounded-full whitespace-nowrap"
              style={{ color: "#0056b3", backgroundColor: "#0056b3" + "12", border: "1px solid " + "#0056b3" + "40" }}>
              {SOURCE_KIND_LABELS[group.source_kind]}
            </span>
          )}
          <ContributorStack contributors={contributors} />
          <span className="inline-flex items-center text-[11px] leading-none px-2 py-1 rounded-full whitespace-nowrap text-gray-500 bg-gray-100">
            {ordered.length} phần
          </span>
          {open ? <ChevronDown size={16} className="text-gray-400" /> : <ChevronRight size={16} className="text-gray-400" />}
        </div>
      </button>
      {open && (
        <div className="px-3 pb-3 pt-2 space-y-2 border-t border-gray-100 bg-gray-50/40">
          {ordered.map((p) => <DocRow key={p.id} doc={p} nameOverride={p.metadata?.topic ?? null} onDelete={onDelete} />)}
          {/* Phần tử n+1: kêu gọi đóng góp thêm vào chính bộ này (viền đứt + dấu cộng để khác dòng tài liệu thật) */}
          {onContribute && (
            <button
              type="button"
              onClick={() => onContribute(group)}
              className="w-full flex items-center gap-3 p-3.5 rounded border border-dashed border-[#0056b3]/40 text-[#0056b3] hover:bg-[#0056b3]/5 transition-colors"
            >
              <div className="flex-shrink-0 w-8 h-8 rounded flex items-center justify-center" style={{ backgroundColor: "#0056b3" + "12" }}>
                <Plus size={16} />
              </div>
              <div className="min-w-0 text-left">
                <p className="text-sm">Đóng góp thêm vào bộ này</p>
                <p className="text-xs text-[#0056b3]/70 truncate">
                  Thêm phần mới cho “{groupDisplayTitle(group)}”
                </p>
              </div>
            </button>
          )}
        </div>
      )}
    </div>
  );
}

export function CourseModal({ course, onClose, onContribute, onContributeToGroup, currentUserSub, sharedWith, poolFacultyId = null }: CourseModalProps) {
  const { documents, loading: docsLoading, removeDocument } = useDocuments(course?.id ?? null, poolFacultyId, currentUserSub ?? null);
  const { groups } = useDocumentGroups(course?.id ?? null, poolFacultyId, currentUserSub ?? null);

  // Tab theo loại tài liệu; reset về loại đầu tiên có tài liệu khi đổi môn.
  const [activeTab, setActiveTab] = useState<DocType | null>(null);
  useEffect(() => { setActiveTab(null); }, [course?.id]);

  // Ngừng chia sẻ (soft-delete) tài liệu của chính người xem. pendingDelete = tài liệu đang chờ xác nhận.
  const [pendingDelete, setPendingDelete] = useState<Document | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  useEffect(() => { setPendingDelete(null); setDeleteError(null); }, [course?.id]);

  async function confirmDelete() {
    if (!pendingDelete) return;
    setDeleting(true);
    setDeleteError(null);
    try {
      await deleteDocument(pendingDelete.id);
      removeDocument(pendingDelete.id);
      setPendingDelete(null);
    } catch (e) {
      setDeleteError(e instanceof Error ? e.message : "Ngừng chia sẻ thất bại");
    } finally {
      setDeleting(false);
    }
  }

  const presentTypes = useMemo(() => {
    const set = new Set(documents.map((d) => d.doc_type));
    return DOC_TYPE_ORDER.filter((t) => set.has(t));
  }, [documents]);

  // Tab đang xem: tab đã chọn nếu còn hợp lệ, không thì loại đầu tiên có tài liệu.
  const currentTab: DocType =
    (activeTab && presentTypes.includes(activeTab) ? activeTab : presentTypes[0]) ?? "exam";

  // Tab "bộ nhiều phần" (giáo trình/slides/Notes-Code) — gom thẻ bộ; các tab khác hiện danh sách phẳng.
  const isGroupTab = currentTab === "book" || currentTab === "slides" || currentTab === "note";

  const visibleDocs = useMemo(
    () => documents.filter((d) => d.doc_type === currentTab),
    [documents, currentTab],
  );

  // Bộ lọc theo nguồn (tab Giáo trình) + theo loại đề (tab Đề thi). Reset khi đổi môn/tab.
  const [sourceFilter, setSourceFilter] = useState<SourceKind | "all">("all");
  const [examFilter, setExamFilter] = useState<ExamFilter>("all");
  useEffect(() => { setSourceFilter("all"); setExamFilter("all"); }, [course?.id, currentTab]);

  // Map id→bộ để tra nguồn của phần (nguồn sống ở cấp bộ, không ở metadata phần).
  const groupById = useMemo(() => {
    const m = new Map<string, DocumentGroup>();
    for (const g of groups) m.set(g.id, g);
    return m;
  }, [groups]);

  const displayedDocs = useMemo(() => {
    // Tab Đề thi: lọc theo loại đề, rồi sắp theo năm học giảm dần (đề mới lên đầu, đề không có năm xuống cuối).
    if (currentTab === "exam") {
      const filtered = examFilter === "all"
        ? visibleDocs
        : visibleDocs.filter((d) => d.ocr?.exam_type === examFilter);
      return [...filtered].sort((a, b) => {
        const yd = examYearKey(b) - examYearKey(a);
        return yd !== 0 ? yd : new Date(b.uploaded_at).getTime() - new Date(a.uploaded_at).getTime();
      });
    }
    if (currentTab !== "book" || sourceFilter === "all") return visibleDocs;
    // Phần thuộc bộ: nguồn lấy từ bộ (mặc định self_authored); tài liệu lẻ: lấy từ metadata.
    return visibleDocs.filter((d) => {
      const sk = d.group_id
        ? (groupById.get(d.group_id)?.source_kind ?? "self_authored")
        : (d.metadata?.source_kind ?? null);
      return sk === sourceFilter;
    });
  }, [visibleDocs, currentTab, sourceFilter, examFilter, groupById]);

  // Gom phần theo bộ cho tab bộ (giáo trình/slides); phần không thuộc bộ (hoặc bộ chưa nạp) render như tài liệu lẻ.
  const { groupCards, looseDocs } = useMemo(() => {
    if (!isGroupTab) return { groupCards: [] as { group: DocumentGroup; parts: Document[] }[], looseDocs: displayedDocs };
    const partsByGroup = new Map<string, Document[]>();
    const loose: Document[] = [];
    for (const d of displayedDocs) {
      if (d.group_id && groupById.has(d.group_id)) {
        const arr = partsByGroup.get(d.group_id) ?? [];
        arr.push(d);
        partsByGroup.set(d.group_id, arr);
      } else {
        loose.push(d);
      }
    }
    const cards = groups
      .filter((g) => partsByGroup.has(g.id))
      .map((g) => ({ group: g, parts: partsByGroup.get(g.id)! }));
    return { groupCards: cards, looseDocs: loose };
  }, [isGroupTab, displayedDocs, groups, groupById]);

  if (!course) return null;

  const lastUpdated = documents.length > 0
    ? new Date(documents[0].uploaded_at).toLocaleDateString("vi-VN", { month: "2-digit", year: "numeric" })
    : null;

  return (
    <>
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      {/* Backdrop */}
      <div className="absolute inset-0 bg-black/40 backdrop-blur-sm" onClick={onClose} />

      {/* Modal */}
      <div className="relative bg-white rounded-lg shadow-2xl w-full max-w-2xl h-[90vh] overflow-hidden flex flex-col border border-gray-200">
        {/* Header */}
        <div className="px-6 py-5 border-b border-gray-100 shrink-0" style={{ borderTop: "3px solid #0056b3" }}>
          <div className="flex items-start justify-between gap-4">
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2 mb-1">
                <span className="text-xs text-gray-400 tracking-wide">{course.code}</span>
                <span className="text-gray-300">·</span>
                <span className="text-xs text-gray-400">{course.credits} tín chỉ</span>
              </div>
              <h2 className="text-gray-900 pr-4">{course.name}</h2>
              <p className="text-sm text-gray-500 mt-1.5 leading-relaxed">{course.description}</p>
              {sharedWith && sharedWith.length > 0 && (
                <p className="flex items-center gap-1.5 text-xs text-gray-400 mt-2">
                  <Link2 size={12} style={{ color: "#0056b3" }} />
                  Dùng chung tài liệu với: <span className="text-gray-600">{sharedWith.join(", ")}</span>
                </p>
              )}
            </div>
            <button
              onClick={onClose}
              className="flex-shrink-0 p-2 rounded hover:bg-gray-100 text-gray-500 hover:text-gray-700 transition-colors"
            >
              <X size={18} />
            </button>
          </div>

          {/* Tags */}
          <div className="flex flex-wrap gap-2 mt-3">
            {course.tags.map((tag) => (
              <span
                key={tag}
                className="flex items-center gap-1 text-xs px-2.5 py-1 rounded-full border"
                style={{ color: "#0056b3", borderColor: "#0056b3" + "40", backgroundColor: "#0056b3" + "08" }}
              >
                <Tag size={10} />
                {tag}
              </span>
            ))}
          </div>
        </div>

        {/* Stats */}
        <div className="px-6 py-4 bg-gray-50 border-b border-gray-100 flex gap-6 shrink-0">
          <div className="flex items-center gap-2 text-gray-600">
            <FileText size={15} style={{ color: "#0056b3" }} />
            <span className="text-sm">{documents.length} tài liệu</span>
          </div>
          {lastUpdated && (
            <div className="flex items-center gap-2 text-gray-600">
              <Clock size={15} style={{ color: "#0056b3" }} />
              <span className="text-sm">Cập nhật {lastUpdated}</span>
            </div>
          )}
        </div>

        {/* Tab theo loại tài liệu (chỉ hiện loại đang có tài liệu) */}
        {presentTypes.length > 0 && (
          <div className="px-6 flex flex-wrap gap-1 border-b border-gray-100 shrink-0">
            {presentTypes.map((t) => {
              const count = documents.filter((d) => d.doc_type === t).length;
              const active = t === currentTab;
              return (
                <button
                  key={t}
                  onClick={() => setActiveTab(t)}
                  className={`px-3 py-2.5 text-sm whitespace-nowrap border-b-2 -mb-px transition-colors ${
                    active
                      ? "border-[#0056b3] text-[#0056b3]"
                      : "border-transparent text-gray-500 hover:text-gray-700"
                  }`}
                >
                  {DOC_TYPE_LABELS[t]} <span className="text-xs text-gray-400">({count})</span>
                </button>
              );
            })}
          </div>
        )}

        {/* Bộ lọc theo nguồn — chỉ cho tab Giáo trình */}
        {currentTab === "book" && visibleDocs.length > 0 && (
          <div className="px-6 pt-3 flex flex-wrap gap-2 shrink-0">
            {SOURCE_FILTERS.map((f) => {
              const active = sourceFilter === f;
              const label = f === "all" ? "Tất cả" : SOURCE_KIND_LABELS[f];
              return (
                <button
                  key={f}
                  onClick={() => setSourceFilter(f)}
                  className={`px-3 py-1 rounded-full text-xs border transition-colors ${
                    active
                      ? "text-white border-transparent"
                      : "text-gray-500 border-gray-200 bg-white hover:border-[#0056b3]/40 hover:text-[#0056b3]"
                  }`}
                  style={active ? { backgroundColor: "#0056b3", borderColor: "#0056b3" } : {}}
                >
                  {label}
                </button>
              );
            })}
          </div>
        )}

        {/* Bộ lọc theo loại đề — chỉ cho tab Đề thi */}
        {currentTab === "exam" && visibleDocs.length > 0 && (
          <div className="px-6 pt-3 flex flex-wrap gap-2 shrink-0">
            {EXAM_FILTERS.map((f) => {
              const active = examFilter === f;
              const label = f === "all" ? "Tất cả" : f;
              return (
                <button
                  key={f}
                  onClick={() => setExamFilter(f)}
                  className={`px-3 py-1 rounded-full text-xs border transition-colors ${
                    active
                      ? "text-white border-transparent"
                      : "text-gray-500 border-gray-200 bg-white hover:border-[#0056b3]/40 hover:text-[#0056b3]"
                  }`}
                  style={active ? { backgroundColor: "#0056b3", borderColor: "#0056b3" } : {}}
                >
                  {label}
                </button>
              );
            })}
          </div>
        )}

        {/* Document list */}
        <div className="flex-1 overflow-y-auto px-6 py-4">
          <h3 className="text-sm text-gray-500 uppercase tracking-wider mb-3">Danh sách tài liệu</h3>

          {docsLoading ? (
            <div className="flex items-center justify-center py-12">
              <Loader2 size={20} className="animate-spin text-gray-400" />
            </div>
          ) : documents.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-12 text-center">
              <div
                className="w-12 h-12 rounded-full flex items-center justify-center mb-3"
                style={{ backgroundColor: "#0056b3" + "12" }}
              >
                <FileText size={20} style={{ color: "#0056b3" }} />
              </div>
              <p className="text-sm text-gray-500 mb-1">Chưa có tài liệu</p>
              <p className="text-xs text-gray-400">Hãy là người đầu tiên đóng góp!</p>
            </div>
          ) : displayedDocs.length === 0 ? (
            <div className="py-12 text-center text-sm text-gray-400">Không có tài liệu khớp bộ lọc.</div>
          ) : (
            <div className="space-y-2">
              {groupCards.map(({ group, parts }) => (
                <GroupCard key={group.id} group={group} parts={parts} onContribute={onContributeToGroup} onDelete={setPendingDelete} />
              ))}
              {looseDocs.map((doc) => <DocRow key={doc.id} doc={doc} onDelete={setPendingDelete} />)}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="px-6 py-4 border-t border-gray-100 flex items-center justify-between gap-3 shrink-0">
          <p className="text-xs text-gray-400">
            Tài liệu được cung cấp bởi sinh viên HUS
          </p>
          <button
            onClick={onContribute}
            className="flex items-center gap-2 px-4 py-2 rounded text-sm transition-colors border text-[#0056b3] hover:bg-[#0056b3] hover:text-white hover:border-[#0056b3]"
            style={{ borderColor: "#0056b3" }}
          >
            Đóng góp tài liệu
          </button>
        </div>
      </div>
    </div>

    {/* Hộp xác nhận "ngừng chia sẻ" — overlay riêng nổi trên CourseModal (z-[60] > z-50). */}
    {pendingDelete && (
      <div
        className="fixed inset-0 z-[60] flex items-center justify-center bg-black/50 p-4"
        onClick={() => { if (!deleting) setPendingDelete(null); }}
      >
        <div className="bg-white rounded-lg shadow-xl w-full max-w-sm p-5" onClick={(e) => e.stopPropagation()}>
          <h2 className="text-base font-semibold text-gray-800">Ngừng chia sẻ tài liệu này?</h2>
          <p className="text-sm text-gray-500 mt-2 leading-relaxed">
            Tài liệu sẽ được gỡ khỏi trang và không còn hiển thị với bạn và người khác. Bản sao vẫn được giữ trong
            hệ thống 30 ngày để phục vụ phân tích.
          </p>
          {deleteError && <p className="text-xs text-red-500 mt-3">{deleteError}</p>}
          <div className="flex justify-end gap-2 mt-5">
            <button
              type="button"
              onClick={() => setPendingDelete(null)}
              disabled={deleting}
              className="px-3 py-2 rounded text-sm text-gray-600 hover:bg-gray-100 transition-colors disabled:opacity-50"
            >
              Hủy
            </button>
            <button
              type="button"
              onClick={confirmDelete}
              disabled={deleting}
              className="flex items-center gap-2 px-3 py-2 rounded text-sm text-white bg-red-500 hover:bg-red-600 transition-colors disabled:opacity-60"
            >
              {deleting && <Loader2 size={14} className="animate-spin" />}
              Ngừng chia sẻ
            </button>
          </div>
        </div>
      </div>
    )}
    </>
  );
}
