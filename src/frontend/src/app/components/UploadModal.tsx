import { useState, useRef, useLayoutEffect, useEffect } from "react";
import { X, Upload, FileText, CheckCircle, AlertCircle, Loader2, Sparkles, Camera, ChevronUp, ChevronDown, ArrowDownAZ, Layers, Link2, Plus, ThumbsUp, ThumbsDown, Send, Check, MessageSquare } from "lucide-react";
import type { Course } from "./data";
import { api, uploadDocument, uploadLink, inspectLinkStream, labelDocumentStream, createDocumentGroup, pickBookCourse, sendAutofillFeedback, ApiError, type ExamLabel, type BookLabel, type DocType, type SourceKind, type NoteKind, type LinkType, type DocumentGroup } from "../../lib/api";
import { useCategories, useExamOptions, type AuthUser } from "../../lib/hooks";
import { BatchUploadQueue, type IncomingExam } from "./BatchUploadQueue";
import { defaultUploadFaculty, uploadFacultyChoices } from "./coursePool";
import { CameraScanModal } from "./CameraScanModal";
import { imagesToPdf, normalizeImagesForGroup } from "../../lib/pdf";
import { matchCourses, matchCoursesLoose, matchFolderCourse, settleTwin, orderTwinsByFaculty, twinFacultyCourses, twinFacultyLabel, courseLabel, resolveCourseByLabel, buildTitle, buildBookTitle, buildNoteTitle, buildTitleParts, EXAM_TYPES, SEMESTERS, NAM_HOC_KHONG_RO, namHocGuiLen } from "./courseMatch";
import { DOC_TYPE_TAB_LABEL, docTypeSwitchParts, docTypeWarningLine, unanimousDocTypeGuess } from "../../lib/docTypeGuess";

// ── Bộ giáo trình nhiều phần (tab "Giáo trình") ─────────────────────────────
// Một phần = một tệp. Auto-label 'book' để lấy nhãn phần (topic) + seed thông tin bộ từ phần đầu.
type PartStatus = "analyzing" | "ready" | "uploading" | "done" | "error";
type Part = {
  id: string;
  file: File;
  status: PartStatus;
  topic: string;          // nhãn phần ("Chương 3: …")
  label: BookLabel | null;
  noteKind?: NoteKind;    // chỉ bộ Notes/Code: phần này là Ghi chép môn học hay Code thực hành
  step?: string;          // bước auto-fill hiện tại (stream) khi status "analyzing" — đổi mượt theo từng bước thật
  retry?: { seconds: number; at: number };  // đang chờ thử lại Gemini 503: seconds=đếm ngược, at=mốc remount
  overload?: boolean;     // Gemini hết lượt vẫn 503 → hiện nhắc "điền tay" (tự ẩn sau ít giây)
  errorMsg?: string;
};

// Bộ nhiều phần (Giáo trình/Slides) là tài liệu văn bản → chỉ nhận tệp văn bản khi chọn/thả.
// (Ảnh chụp dùng nút camera, được ghép thành PDF trước khi thành một phần.)
// Giáo trình: PDF/DOCX; Slides: PDF/PPTX; Notes/Code: MỌI định dạng (.py/.ipynb/.zip…).
const BOOK_EXTS = [".pdf", ".docx"];
const SLIDES_EXTS = [".pdf", ".pptx"];
const BOOK_EXTS_LABEL = "PDF, DOCX";
const SLIDES_EXTS_LABEL = "PDF, PPTX";
const NOTE_EXTS_LABEL = "Mọi định dạng";
// Định dạng hợp lệ cho loại bộ đang chọn — gom thành helper để JSX/định tuyến dùng chung.
// Notes/Code: trả [] = không lọc (nhận mọi tệp); JSX dùng `accept` rỗng cho loại này.
const groupExts = (t: DocType) => (t === "note" ? [] : t === "slides" ? SLIDES_EXTS : BOOK_EXTS);
const isGroupFile = (t: DocType, f: File) =>
  t === "note" || groupExts(t).some((ext) => f.name.toLowerCase().endsWith(ext));
const groupExtsLabel = (t: DocType) => (t === "note" ? NOTE_EXTS_LABEL : t === "slides" ? SLIDES_EXTS_LABEL : BOOK_EXTS_LABEL);
// ── Notes/Code: phân loại đuôi tệp để (a) đoán Loại mặc định mỗi phần, (b) chọn cách auto-fill ──────
// Đuôi code/notebook → mặc định "Code thực hành"; vở ảnh/PDF/Word → "Ghi chép môn học"; còn lại giữ
// "Loại mặc định" của bộ. Người dùng vẫn đổi từng phần được.
const CODE_EXTS = [
  ".py", ".ipynb", ".java", ".cpp", ".cc", ".cxx", ".c", ".h", ".hpp", ".cs", ".js", ".jsx", ".ts",
  ".tsx", ".rb", ".go", ".rs", ".r", ".rmd", ".php", ".swift", ".kt", ".scala", ".sql", ".sh", ".m",
  ".jl", ".lua", ".pl", ".dart", ".html", ".css", ".json", ".xml", ".yml", ".yaml",
];
// Đuôi note đi đường VISION (Gemini đọc thẳng) hoặc Office (convert→vision) khi auto-fill; phải GỬI NGUYÊN
// tệp. Đuôi khác (code/notebook) đi đường TEXT → chỉ cần gửi phần đầu.
const NOTE_VISION_OR_OFFICE_EXTS = [".pdf", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".docx", ".pptx"];
// Lưu trữ vẫn nhận, nhưng KHÔNG auto-fill (nhị phân nén → không có manh mối text/ảnh để đọc).
const ARCHIVE_EXTS = [".zip", ".rar", ".7z", ".tar", ".gz", ".tgz", ".bz2", ".xz"];
const hasExt = (f: File, exts: string[]) => exts.some((ext) => f.name.toLowerCase().endsWith(ext));
const guessNoteKind = (f: File, fallback: NoteKind): NoteKind =>
  hasExt(f, CODE_EXTS) ? "practice_code" : hasExt(f, NOTE_VISION_OR_OFFICE_EXTS) ? "lecture_note" : fallback;

// Đề thi: PDF hoặc ảnh (ảnh chụp đề rất phổ biến), KHÔNG nhận DOCX.
const EXAM_EXTS = [".pdf", ".jpg", ".jpeg", ".png", ".webp"];
const isExamFile = (f: File) => EXAM_EXTS.some((ext) => f.name.toLowerCase().endsWith(ext));
// Nhãn định dạng hiển thị dưới vùng thả tệp (gộp jpg/jpeg → JPG) — phải khớp *_EXTS ở trên.
const EXAM_EXTS_LABEL = "PDF, JPG, PNG, WEBP";
const PART_CONCURRENCY = 3;

const partUid = () =>
  typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(36).slice(2)}`;

// Số chương/bài đầu tiên trong nhãn phần (để "sắp theo số chương"); không có → +∞ (đẩy xuống cuối).
const partSeq = (topic: string): number => {
  const m = topic.match(/\d+/);
  return m ? Number(m[0]) : Number.POSITIVE_INFINITY;
};

// Mọi loại bộ → "analyzing" để worker đọc nhãn AI (kể cả Notes/Code nay đã bật auto-fill).
// `noteKind` gắn sẵn cho phần Notes/Code (đoán theo đuôi tệp); người dùng đổi từng phần được.
const makePart = (file: File, opts?: { status?: PartStatus; noteKind?: NoteKind }): Part =>
  ({ id: partUid(), file, status: opts?.status ?? "analyzing", topic: "", label: null, noteKind: opts?.noteKind });

type Props = {
  courses: Course[];
  user: AuthUser;                    // người đăng hiện tại — nguồn tên thật + bí danh cho ô danh tính Notes/Code
  setAlias: (v: string | null) => Promise<string | null>; // lưu bí danh hồ sơ khi người dùng đặt ngay tại form
  defaultCourseId?: string | null;
  defaultDocType?: DocType | null;   // mở thẳng tab Giáo trình/Slides (vd từ "đóng góp thêm vào bộ này")
  defaultGroupId?: string | null;    // chọn sẵn "Thêm vào bộ đã có" = bộ này
  contextFacultyId?: string | null;  // khoa nơi mở form (tab, hoặc kho đang xem trong trang môn) → kho điền sẵn
  onClose: () => void;
  onUploaded?: (courseId: string) => void;
};

// Các loại tài liệu cho người dùng chọn (đề thi + giáo trình + slides + Notes/Code). Thêm loại mới chỉ cần nối vào đây.
const DOC_TYPE_OPTIONS: { value: DocType; label: string }[] = [
  { value: "exam", label: "Đề thi" },
  { value: "book", label: "Giáo trình" },
  { value: "slides", label: "Slides" },
  { value: "note", label: "Notes/Code" },
  { value: "link", label: "Đường link" },
];

// Nhãn loại con của 'link' (hiện pill): cây Drive CÓ báo cáo → BTL; KHÔNG → tài liệu tự tổng hợp;
// 'other' → link ngoài Drive (không auto-fill). 'web' là giá trị CŨ (đã bỏ crawl web) — giữ key để TS
// không kêu khi map nhãn bản ghi cũ.
const LINK_TYPE_LABELS: Record<LinkType, string> = {
  drive_btl: "Bài tập lớn (Drive)",
  self_compiled: "Tài liệu tự tổng hợp (Drive)",
  other: "Khác",
  web: "Blog / Trang web",
};
// 3 loại được CHỌN khi đăng mới (web là legacy, không cho chọn).
const LINK_TYPE_CHOICES: LinkType[] = ["drive_btl", "self_compiled", "other"];

// Checklist "điểm chưa tốt" cho feedback auto-fill — theo từng loại tài liệu (trường auto-fill khác nhau).
// Hiện khi người dùng bấm Dislike → "Gửi góp ý". Mục đã tick + nhận xét tự do gửi về backend.
const FEEDBACK_REASONS: Partial<Record<DocType, string[]>> = {
  exam: ["Sai môn học", "Sai loại đề (giữa kỳ/cuối kỳ)", "Sai học kỳ/năm học", "Sai mã đề/thời lượng", "Sai hệ đào tạo", "Tiêu đề chưa đúng"],
  link: ["Sai môn học", "Sai loại link (BTL/tự tổng hợp)", "Sai/thiếu tác giả", "Thiếu hoặc nhầm môn (đa môn)", "Tiêu đề chưa đúng"],
  book: ["Sai môn học", "Sai tác giả", "Sai nguồn (xuất bản/tự soạn)", "Sai chủ đề/chương", "Tiêu đề chưa đúng"],
  slides: ["Sai môn học", "Sai tác giả", "Sai nguồn (xuất bản/tự soạn)", "Sai chủ đề/chương", "Tiêu đề chưa đúng"],
  note: ["Sai môn học", "Sai loại (ghi chép/code)", "Sai chủ đề/phần", "Tiêu đề chưa đúng"],
};

// Nhãn tiếng Việt (hardcode) cho mỗi bước auto-fill link — map từ `step` key backend stream về.
// `detail` (tên file/zip thật) sẽ được nối vào sau nhãn khi có.
const LINK_STEP_LABEL: Record<string, string> = {
  reading_url: "Đang mở đường link…",
  reading_tree: "Đang đọc cây thư mục…",
  reading_zip: "Đang đọc thư mục nén",
  reading_report: "Đang đọc báo cáo",
  extracting: "Đang trích xuất thông tin…",
  recognizing: "Đang nhận diện thông tin…",
  matching_course: "Đang gợi ý môn học phù hợp…",
};
// Ghép nhãn + chi tiết (tên file thật) thành câu hiển thị 1 dòng.
const linkStepText = (step: string, detail?: string | null): string => {
  const base = LINK_STEP_LABEL[step] ?? "Đang xử lý…";
  return detail ? `${base} ${detail}…` : base;
};

// Nhãn tiếng Việt (hardcode) cho mỗi bước gắn nhãn tài liệu — map từ `step` key của /documents/label/stream.
// Dùng cho cả Đề thi (1 dòng) lẫn từng PHẦN của bộ tài liệu.
const LABEL_STEP_LABEL: Record<string, string> = {
  reading: "Đang đọc tệp…",
  converting: "Đang chuyển đổi tài liệu Office…",
  extracting: "Đang trích nội dung mã nguồn…",
  recognizing: "Đang nhận diện môn học phù hợp…",
};
// Từng PHẦN trong bộ giáo trình/slides/notes: bước "recognizing" là xác định Chủ đề/chương của phần đó,
// không phải khớp môn học (khác với Đề thi, nơi "recognizing" đúng nghĩa là nhận diện môn học).
const PART_STEP_LABEL: Record<string, string> = { ...LABEL_STEP_LABEL, recognizing: "Đang xác định chủ đề…" };
const labelStepText = (step: string, forPart = false): string =>
  (forPart ? PART_STEP_LABEL : LABEL_STEP_LABEL)[step] ?? "Đang phân tích…";

// Dòng tiến trình 1 dòng: spinner + chữ bước; đổi chữ có hiệu ứng mượt (key đổi → span remount, animation enter chạy lại).
function StepLine({ text, color = "#0056b3" }: { text: string; color?: string }) {
  if (!text) return null;
  return (
    <div className="flex items-center gap-2 mt-2 text-xs" style={{ color }}>
      <Loader2 size={13} className="animate-spin flex-shrink-0" />
      <span key={text} className="animate-in fade-in slide-in-from-bottom-1 duration-300">{text}</span>
    </div>
  );
}

// Đếm ngược SỐNG khi Gemini 503: backend đã chờ đúng N giây rồi tự thử lại; dòng này là gương đồng bộ.
// Đặt key={retry.at} ở nơi gọi để mỗi lần retry remount → interval chạy lại (kể cả khi seconds trùng).
function CountdownLine({ seconds }: { seconds: number }) {
  const [remaining, setRemaining] = useState(seconds);
  useEffect(() => {
    setRemaining(seconds);
    const id = setInterval(() => setRemaining((r) => (r > 1 ? r - 1 : 0)), 1000);
    return () => clearInterval(id);
  }, [seconds]);
  const text = remaining > 0
    ? `Máy chủ đang quá tải, đây là vấn đề tạm thời. Thử lại sau ${remaining} giây`
    : "Đang nhận diện thông tin…";
  // KHÔNG keyed theo chữ: hiệu ứng vào chỉ chạy 1 lần lúc dòng xuất hiện (div remount theo key={retry.at}),
  // còn số giây cập nhật TẠI CHỖ → không nhảy mượt mỗi giây.
  return (
    <div
      className="flex items-center gap-2 mt-2 text-xs animate-in fade-in slide-in-from-bottom-1 duration-300"
      style={{ color: "#b45309" }} // amber: trạng thái chờ/cảnh báo
    >
      <Loader2 size={13} className="animate-spin flex-shrink-0" />
      <span>{text}</span>
    </div>
  );
}

// Nhắc khi Gemini hết lượt vẫn 503 — form vẫn để trống cho người dùng tự nhập (tự ẩn sau ít giây).
function OverloadNote() {
  return (
    <span className="flex items-center gap-1 text-xs text-amber-600 mt-1 animate-in fade-in duration-300">
      <AlertCircle size={12} className="flex-shrink-0" /> AI đang quá tải, vui lòng thử lại sau hoặc điền thủ công.
    </span>
  );
}

// Nhãn loại phần Notes/Code (cho select mặc định + toggle từng phần).
const NOTE_KIND_OPTIONS: { value: NoteKind; label: string }[] = [
  { value: "lecture_note", label: "Ghi chép môn học" },
  { value: "practice_code", label: "Code thực hành" },
];

const FACULTY_MISSING_MSG = "Vui lòng chọn khoa để đăng tài liệu.";

type FormData = {
  courseId: string;
  title: string;
  titleDirty: boolean; // người dùng đã tự sửa tiêu đề → ngừng auto-ghép theo Loại đề/Học kỳ/Năm học
  description: string;
  file: File | null;
  // Metadata Gemini (sửa được) — lưu dạng string cho ô input, ép kiểu lúc submit
  studentTrack: string;
  academicYear: string;
  semester: string;
  examType: string;
  examCode: string;
  durationMin: string;
  // Metadata sách (giáo trình)
  author: string;
  sourceKind: string; // "" | "published" | "self_authored"
  topic: string;      // chủ đề/phần (chỉ thầy cô soạn): "Toàn bộ" | "Chương 3: …" | "Bài 5: …"
  noteKind: NoteKind; // loại MẶC ĐỊNH cho phần mới của bộ Notes/Code (mỗi phần đổi riêng được)
  noteKindDirty: boolean; // người dùng đã tự chọn ô "Loại" → ngừng tự bám theo loại các phần đã nhận diện
  asAlias: boolean;   // Notes/Code: đăng dưới bí danh (true) thay vì tên thật (mặc định false)
  aliasInput: string; // Notes/Code: bí danh gõ tại form (khi asAlias) — lưu hồ sơ trước khi upload
  // Đường link
  url: string;        // 'link': URL đích
  authors: string[];  // 'link': tác giả tài liệu (nhóm làm bài) — tách bạch với người đăng
  linkType: LinkType | null; // 'link': drive_btl | self_compiled (tự nhận từ nội dung); null = chưa nhận diện
};

// Các trường nhận diện hiển-thị-xuyên-tab (dễ dính nhau) — lưu/khôi phục theo từng tab loại tài liệu.
// Nội dung (file/parts/url) & metadata riêng tab (examType/sourceKind/noteKind…) không cần vì vốn đã tách biệt.
type TabSnapshot = {
  title: string;
  titleDirty: boolean;
  courseId: string;
  courseQuery: string;
  description: string;
  author: string;
  authors: string[];
  courseShortlist: Course[];
  bookCourseStatus: "idle" | "analyzing" | "done" | "no_course";
};

export function UploadModal({ courses, user, setAlias, defaultCourseId, defaultDocType, defaultGroupId, contextFacultyId = null, onClose, onUploaded }: Props) {
  const { categories } = useCategories();

  const defaultCourse = defaultCourseId ? courses.find((c) => c.id === defaultCourseId) : null;
  // Đảm bảo môn preselect (mở từ CourseModal) luôn có mặt trong checklist đa-môn của tab Đường link
  // (self_compiled), kể cả khi nội dung Drive phát hiện môn khác — tương đương cách ô "Tên môn học" (drive_btl)
  // giữ nguyên môn preselect. Không đổi list nếu không có defaultCourse hoặc đã có sẵn trong list.
  const withDefaultCourse = (list: Course[]): Course[] =>
    defaultCourse && !list.some((c) => c.id === defaultCourse.id) ? [defaultCourse, ...list] : list;

  const [formData, setFormData] = useState<FormData>({
    courseId: defaultCourseId ?? "",
    title: "",
    titleDirty: false,
    description: "",
    file: null,
    studentTrack: "",
    academicYear: "",
    semester: "",
    examType: "",
    examCode: "",
    durationMin: "",
    author: "",
    sourceKind: "",
    topic: "",
    noteKind: "lecture_note",
    noteKindDirty: false,
    asAlias: false,
    aliasInput: "",
    url: "",
    authors: [],
    linkType: null,
  });
  const [status, setStatus] = useState<"idle" | "uploading" | "success" | "error">("idle");
  const [errorMsg, setErrorMsg] = useState("");
  const [docType, setDocType] = useState<DocType>(defaultDocType ?? "exam");
  const docTypeRef = useRef(docType);
  docTypeRef.current = docType; // luôn phản ánh tab hiện tại — dùng trong callback bất đồng bộ
                                 // (seedGroupFromLabel, resolveGroupCourse) có thể chạy với closure
                                 // "đóng băng" ở tab cũ (xem processPart/pumpParts).
  const isExam = docType === "exam";
  const isBook = docType === "book";
  const isSlides = docType === "slides";
  const isNote = docType === "note";
  const isLink = docType === "link";
  const isGroup = isBook || isSlides || isNote;   // book/slides/note dùng chung máy móc "bộ nhiều phần"
  const isAutoLabeled = isGroup;                  // mọi loại bộ đọc nhãn AI (label từng phần + đoán môn)
  const isAutoTitled = isBook || isSlides;        // CHỈ book/slides auto-ghép tiêu đề; Notes/Code giữ Tên bộ thủ công
  const groupNoun = isNote ? "Notes/Code" : isSlides ? "Slides" : "Giáo trình"; // văn phong: tiêu đề/nhãn theo loại bộ

  // Tab "loại tài liệu": đo vị trí + bề rộng option đang chọn để đường gạch chân trượt mượt sang loại đó.
  const docTypeTabs = useRef<Partial<Record<DocType, HTMLButtonElement | null>>>({});
  const [docTypeUnderline, setDocTypeUnderline] = useState({ left: 0, width: 0 });
  useLayoutEffect(() => {
    const el = docTypeTabs.current[docType];
    if (el) setDocTypeUnderline({ left: el.offsetLeft, width: el.offsetWidth });
  }, [docType]);

  // Năm học / kỳ hợp lệ lấy từ backend — xem useExamOptions. null = chưa nạp xong hoặc API lỗi, khi đó
  // ô năm học lùi về input tự do và kỳ dùng danh sách cứng (form vẫn dùng được bình thường).
  const examOptions = useExamOptions();
  // Kỳ hiển thị co theo năm học đang chọn: năm đã qua thì đủ 3 kỳ, năm hiện tại chỉ những kỳ ĐÃ diễn ra
  // — không nộp được đề của kỳ chưa xảy ra.
  const semesterOptions =
    examOptions?.semesters_by_year[formData.academicYear] ?? [...SEMESTERS];

  const [label, setLabel] = useState<ExamLabel | null>(null);
  const [bookLabel, setBookLabel] = useState<BookLabel | null>(null); // nhãn sách (giữ subject_name/title để ghép lại tiêu đề khi sửa)
  // "ambiguous": tên môn trên đề khớp môn sinh đôi ở nhiều khoa mà khoa người đăng không chốt được → ô môn
  // để trống, gợi ý các môn đó kèm tên khoa (không banner — danh sách gợi ý đã đủ rõ).
  const [labelStatus, setLabelStatus] = useState<"idle" | "analyzing" | "done" | "no_course" | "ambiguous" | "failed" | "rate_limited">("idle");
  // Trạng thái ĐOÁN MÔN cho bộ giáo trình (chạy một lần/bộ sau khi các phần đọc nhãn xong).
  // "done" = đã có shortlist gợi ý chờ người dùng bấm (KHÔNG tự điền môn).
  const [bookCourseStatus, setBookCourseStatus] = useState<"idle" | "analyzing" | "done" | "no_course">("idle");
  // Shortlist môn gợi ý cho bộ (xếp giảm dần theo mức khớp do LLM sắp) — hiện trong dropdown ô "Tên môn
  // học" để người dùng tự bấm chọn 1. KHÔNG hiển thị độ tin cậy (số % do mô hình sinh trông không tự nhiên).
  const [courseShortlist, setCourseShortlist] = useState<Course[]>([]);
  const [dragOver, setDragOver] = useState(false);
  // Trạng thái auto-fill cho đường link (đọc Drive) + ô gõ thêm tác giả. 'other' = URL ngoài Drive (tự
  // chọn pill "Khác", KHÔNG auto-fill).
  const [linkStatus, setLinkStatus] = useState<"idle" | "analyzing" | "done" | "no_course" | "failed" | "other">("idle");
  // Tài liệu tự tổng hợp NHIỀU MÔN: các môn phát hiện (mã môn ưu tiên, rồi tên môn) + tập đang tick để đăng N
  // bản ghi. multiCourses.length ≥ 2 → form đổi ô "Tên môn học" thành checklist (tick sẵn tất cả).
  const [multiCourses, setMultiCourses] = useState<Course[]>(() => withDefaultCourse([]));
  // Thư mục cấp 1 KHÔNG khớp được môn nào (bí danh ngữ nghĩa / rác) → hiện dưới ô "Thêm môn khác" để user tự thêm.
  const [unmatchedFolders, setUnmatchedFolders] = useState<{ name: string; id: string }[]>([]);
  const [checkedCourseIds, setCheckedCourseIds] = useState<Set<string>>(() => new Set(withDefaultCourse([]).map((c) => c.id)));
  const [multiAddQuery, setMultiAddQuery] = useState(""); // ô gõ để THÊM môn thủ công vào checklist
  // Chữ BƯỚC hiện tại của mỗi luồng auto-fill (hiện 1 dòng, đổi mượt). "" = chưa có bước nào.
  // link: stream bước thật từ backend; exam/book: đổi tại ranh giới await thật ở frontend.
  const [linkStep, setLinkStep] = useState("");
  const [examStep, setExamStep] = useState("");
  const [bookStep, setBookStep] = useState("");
  // Đếm ngược thử-lại Gemini 503 (null = không chờ) + nhắc "quá tải" khi hết lượt — cho luồng link & đề thi.
  const [linkRetry, setLinkRetry] = useState<{ seconds: number; at: number } | null>(null);
  const [examRetry, setExamRetry] = useState<{ seconds: number; at: number } | null>(null);
  const [linkOverload, setLinkOverload] = useState(false);
  const [examOverload, setExamOverload] = useState(false);
  const [authorInput, setAuthorInput] = useState("");
  // Cache auto-fill theo URL để không đọc Drive lặp (loại tag giờ suy từ nội dung, không theo tab); reset khi đổi URL.
  const linkInspectedRef = useRef<{ url: string; done: boolean }>({ url: "", done: false });
  // Lớp 2: snapshot AI auto-fill (bản THÔ lúc prefill) — gửi kèm submit để lưu cạnh giá trị user sửa, phục vụ
  // feedback "AI đoán vs user sửa" sau này (song song lớp ocr/user của đề thi).
  const linkAutofillRef = useRef<Record<string, unknown> | null>(null);   // tab Đường link
  // Ảnh xem trước (thumbnailLink Drive) đọc được lúc inspect — chỉ có khi URL trỏ tới 1 FILE Drive lẻ
  // (link thư mục không có thumbnailLink). Giữ tới lúc submit để hotlink thẳng, không gọi lại Drive API.
  const linkThumbnailRef = useRef<string | null>(null);
  // Kết quả nhận diện môn của lần đọc link gần nhất — nay CHỈ dùng làm fallback gợi ý AI cho ô 1 môn khi ĐỔI TAY
  // sang pill drive_btl mà người dùng chưa chọn/tick môn nào (đổi pill KHÔNG còn re-seed checklist — xem selectLinkType).
  const linkDetectionRef = useRef<{ detected: Course[]; unmatched: { name: string; id: string }[]; structural: Course[] }>({ detected: [], unmatched: [], structural: [] });
  const groupAutofillRef = useRef<Record<string, unknown> | null>(null);  // cấp BỘ (chỉ book/slides)
  // Feedback chất lượng auto-fill: hiện sau submit thành công. fbPhase điều khiển luồng like/dislike →
  // checklist + nhận xét. lastSubmitRef giữ THAM CHIẾU tài liệu/bộ vừa đăng để gửi feedback (backend tự đọc
  // predicted/edited từ lớp 2 qua tham chiếu này). KHÔNG bị resetForm dọn → khối feedback còn sau khi reset.
  const [fbPhase, setFbPhase] = useState<"ask" | "liked" | "disliked" | "form" | "sent">("ask");
  const [fbReasons, setFbReasons] = useState<Set<string>>(new Set());
  const [fbComment, setFbComment] = useState("");
  const [fbSending, setFbSending] = useState(false);
  const [fbDismissed, setFbDismissed] = useState(false); // bấm ✕ → ẩn riêng khung feedback (banner/nút form vẫn còn)
  const fbDislikeActive = fbPhase === "disliked" || fbPhase === "form"; // 👎 đã chọn → 👍/👎 trượt trái, hiện nút Phản hồi
  const lastSubmitRef = useRef<{ kind: "document" | "group"; id: string; docType: DocType } | null>(null);
  const linkTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null); // debounce gọi auto-fill khi gõ URL
  const linkPasteRef = useRef(false); // vừa paste → chạy auto-fill ngay (delay 0) thay vì chờ debounce
  // Snapshot các trường nhận diện THEO TỪNG tab loại tài liệu: rời tab thì lưu, vào lại thì khôi phục
  // → mỗi tab nhớ dữ liệu riêng, tab mới không dính dữ liệu tab cũ. Dọn sạch ở resetForm.
  const tabStateRef = useRef<Partial<Record<DocType, TabSnapshot>>>({});

  // Chế độ: form đơn (đề thi lẻ + tab Giáo trình) hoặc hàng đợi loạt (nhiều đề thi).
  const [mode, setMode] = useState<"single" | "batch">("single");
  const [batchFiles, setBatchFiles] = useState<File[]>([]);

  // Bộ giáo trình (tab "Giáo trình" = danh sách phần). Tên bộ/Tác giả/Nguồn tái dùng formData.title/author/sourceKind.
  const [parts, setParts] = useState<Part[]>([]);
  const [groupMode, setGroupMode] = useState<"new" | "existing">(defaultGroupId ? "existing" : "new");
  const [existingGroupId, setExistingGroupId] = useState(defaultGroupId ?? "");
  const [bookGroups, setBookGroups] = useState<DocumentGroup[]>([]);
  const partsRef = useRef<Part[]>(parts);
  partsRef.current = parts;
  const partQueueRef = useRef<{ file: File; id: string; type: DocType }[]>([]);
  const partRunningRef = useRef(0);
  const createdGroupIdRef = useRef<string | null>(null); // tránh tạo bộ trùng khi bấm tải lại sau lỗi
  const seededGroupRef = useRef(false); // đã seed bộ preselect (defaultGroupId) từ bookGroups chưa — chỉ chạy 1 lần
  // Các docType mà người dùng đã TỰ TAY chọn Tạo bộ mới/Thêm vào bộ đã có trong phiên này — auto-select
  // theo my_last_contribution_at chỉ áp dụng cho docType CHƯA có trong set này (không ghi đè lựa chọn thủ công).
  const groupTouchedRef = useRef<Set<DocType>>(new Set());
  // Manh mối gom từ MỌI phần (subject guess + tên chương) để đoán môn một lần/bộ — dùng ref vì state
  // chưa flush kịp lúc hàng đợi cạn. courseIdRef đọc môn mới nhất; busy chống chạy trùng resolveGroupCourse.
  const cluesRef = useRef<{ subjects: Set<string>; topics: Set<string>; files: Set<string> }>({ subjects: new Set(), topics: new Set(), files: new Set() });
  const groupResolveBusyRef = useRef(false);
  const [batchExams, setBatchExams] = useState<IncomingExam[]>([]); // các đề khi escalate sang batch (đề đầu kèm prefill)

  // Đề đang quét bằng camera (các trang ảnh). Khi tải lên: ≥2 trang → ghép PDF.
  const [examPages, setExamPages] = useState<File[]>([]);
  const [cameraOpen, setCameraOpen] = useState(false);

  const [courseQuery, setCourseQuery] = useState(defaultCourse ? courseLabel(defaultCourse) : "");
  const [showSuggestions, setShowSuggestions] = useState(false);

  const selectedCourse = courses.find((c) => c.id === formData.courseId) ?? null;
  // Các môn sắp đăng: link tự thu thập đăng theo checklist, các tab còn lại theo ô "Tên môn học".
  const uploadCourses = isLink && formData.linkType !== "drive_btl"
    ? multiCourses.filter((c) => checkedCourseIds.has(c.id))
    : selectedCourse ? [selectedCourse] : [];
  // Kho khoa sẽ đăng vào — mỗi khoa một kho trên cùng dòng môn (migration 079). Có ≥ 2 kho thì hiện ô chọn;
  // lựa chọn tay giữ tới khi đổi môn, đổi môn ⇒ về kho điền sẵn. Đăng dưới bí danh vẫn điền sẵn khoa người
  // đăng (bí danh chỉ che tên, không che khoa).
  const facultyChoices = uploadFacultyChoices(uploadCourses);
  const facultyChoicesKey = uploadCourses.map((c) => c.id).join(",");
  // Góp thêm vào bộ mở từ trang môn: bộ nằm ở kho đang xem nên điền sẵn kho đó, không theo khoa người đăng.
  const contributingToViewedGroup = isGroup && !!defaultGroupId && formData.courseId === defaultCourseId;
  const defaultFacultyId = defaultUploadFaculty(
    facultyChoices, contributingToViewedGroup ? null : user.facultyId, contextFacultyId,
  );
  const [pickedFaculty, setPickedFaculty] = useState<{ key: string; facultyId: string } | null>(null);
  const uploadFacultyId = pickedFaculty?.key === facultyChoicesKey ? pickedFaculty.facultyId : defaultFacultyId;
  const facultyMissing = facultyChoices.length >= 2 && !uploadFacultyId;
  const facultyName = facultyChoices.length === 1
    ? categories.find((cat) => cat.id === facultyChoices[0])?.name ?? null
    : null;
  // Ô một môn ("Tên môn học"): ô Khoa liệt kê thêm khoa của các môn sinh đôi — chọn khoa đó ⇒ đổi sang môn sinh đôi
  // của khoa đó. Checklist link nhiều môn dùng chung một ô Khoa cho cả danh sách nên vẫn chỉ chọn kho.
  const facultyCourse = !(isLink && formData.linkType !== "drive_btl") && selectedCourse
    ? twinFacultyCourses(courses, selectedCourse)
    : null;
  const facultyOptions = facultyCourse ? [...facultyCourse.keys()] : facultyChoices;
  const courseMatches = matchCourses(courses, courseQuery);
  // Môn trùng tên ở khoa khác: thêm " · <khoa>" sau mã trong mọi danh sách chọn môn (chữ điền vào ô giữ nguyên).
  const twinSuffix = (c: Course) => {
    const f = twinFacultyLabel(c, courses, categories);
    return f ? <span className="text-gray-400"> · {f}</span> : null;
  };
  // Gợi ý THÊM môn vào checklist nhiều môn (loại các môn đã có); chỉ khi đang gõ.
  const multiAddMatches = multiAddQuery.trim()
    ? matchCourses(courses, multiAddQuery).filter((c) => !multiCourses.some((x) => x.id === c.id)).slice(0, 6)
    : [];
  const courseIdRef = useRef(formData.courseId); // đọc môn mới nhất trong callback bất đồng bộ
  courseIdRef.current = formData.courseId;
  const courseInputRef = useRef<HTMLInputElement>(null);

  // Dropdown ô "Tên môn học" hiện list gợi ý AI khi: bộ giáo trình / link / đề thi (tầng 2 — mã+tên trượt,
  // đoán từ nội dung) + đã có shortlist + ô đang TRỐNG (người dùng chưa gõ/chưa chọn).
  // Có chữ trong ô → trở lại matching cũ (courseMatches).
  const showAiList = (isAutoLabeled || isLink || isExam) && bookCourseStatus === "done" && courseShortlist.length > 0 && !courseQuery.trim();

  const selectCourse = (c: Course) => {
    setFormData((prev) => {
      const next = { ...prev, courseId: c.id };
      // Bộ (giáo trình/slides): chọn môn → ghép lại tiêu đề bằng môn MỚI chọn (selectedCourse còn stale trong render này).
      // Notes/Code ghép Tên bộ theo Loại phần + Môn ở effect riêng (không qua đây) → bỏ qua.
      if (isAutoTitled && !prev.titleDirty) {
        next.title = buildBookTitle(prev.sourceKind || null, c.name, prev.author || null, bookLabel?.title ?? null, prev.topic || null, groupNoun) || prev.title;
      }
      return next;
    });
    setCourseQuery(courseLabel(c));
    setShowSuggestions(false);
    setErrorMsg("");
  };

  // Banner "chuyển tab" cho tab Đề thi đơn: N=1 luôn (1 tài liệu duy nhất) → tự động "đồng thuận".
  const examDocTypeGuess =
    isExam && labelStatus !== "analyzing" && label?.predicted_doc_type && label.predicted_doc_type !== "exam"
      ? label.predicted_doc_type
      : null;

  // Banner "chuyển tab" cho bộ nhiều phần: bỏ qua phần đã tải/đang tải; chờ hết phần "analyzing" mới tính
  // (tránh nhấp nháy khi vài phần còn đang phân tích).
  const activeParts = parts.filter((p) => p.status !== "uploading" && p.status !== "done");
  const partsStillAnalyzing = activeParts.some((p) => p.status === "analyzing");
  const groupDocTypeGuess = !partsStillAnalyzing
    ? unanimousDocTypeGuess(activeParts.map((p) => p.label?.predicted_doc_type ?? null), docType)
    : null;
  // Biên đích="exam" + N>1 phần: tab Đề thi đơn không nhận N>1 tài liệu cùng lúc — dùng hàng đợi tải loạt
  // (nhận N đề cùng lúc) thay cho `selectDocType` tại chỗ, NHƯNG chỉ khi mọi phần đúng định dạng batch
  // nhận (PDF/ảnh — DOCX/PPTX của Giáo trình/Slides không migrate được, ẩn hẳn banner để không mất dữ liệu).
  const groupTargetIsExamBatch = groupDocTypeGuess === "exam" && activeParts.length > 1;
  const groupExamBatchPossible = groupTargetIsExamBatch && activeParts.every((p) => isExamFile(p.file));
  const groupBannerVisible = !!groupDocTypeGuess && (!groupTargetIsExamBatch || groupExamBatchPossible);

  // Đoán môn xong (bộ / link / đề thi tầng 2) → TỰ MỞ dropdown ô "Tên môn học" (focus để onBlur tự đóng
  // khi bấm ra ngoài), hiện list gợi ý AI ngay + cuộn mượt tới ô đó. Chỉ mở khi ô còn trống & người dùng
  // chưa chọn (không cướp focus nếu đã gõ). BỎ QUA hẳn khi đang hiện banner "chuyển tab" (nhóm hoặc đề thi
  // đơn) — cảnh báo lẻ từng phần (không đủ đồng thuận cả nhóm) vẫn cho cuộn bình thường.
  useEffect(() => {
    const tabSwitchBannerVisible = (isAutoLabeled && groupBannerVisible) || (isExam && !!examDocTypeGuess);
    if (tabSwitchBannerVisible) return;
    if ((isAutoLabeled || isLink || isExam) && bookCourseStatus === "done" && courseShortlist.length > 0 && !courseIdRef.current && !courseQuery.trim()) {
      setShowSuggestions(true);
      courseInputRef.current?.focus({ preventScroll: true });
      courseInputRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
    }
    // Cố ý chỉ phụ thuộc các biến dưới — đừng thêm courseQuery kẻo mở lại mỗi lần gõ.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bookCourseStatus, courseShortlist, groupBannerVisible, examDocTypeGuess]);

  // Sau khi like ("Cảm ơn phản hồi của bạn!") hoặc gửi góp ý xong ("Đã gửi góp ý — cảm ơn bạn!"),
  // tự ẩn khung feedback sau 3s.
  useEffect(() => {
    if (fbPhase !== "sent" && fbPhase !== "liked") return;
    const t = setTimeout(() => setFbDismissed(true), 3000);
    return () => clearTimeout(t);
  }, [fbPhase]);

  // Notes/Code: tự ghép "Tên bộ" từ Loại các phần + Môn đã chọn (deterministic, KHÔNG gọi AI) — gộp các trường
  // sẵn có. Toàn Ghi chép → "Ghi chép môn X"; toàn Code → "Code thực hành môn X"; trộn → "Ghi chép + thực hành
  // môn X". Chạy lại khi thêm/bớt phần, đổi loại phần, hay chọn môn; dừng ngay khi người dùng tự sửa Tên bộ.
  useEffect(() => {
    if (!isNote || groupMode === "existing" || formData.titleDirty || parts.length === 0) return;
    const subject = selectedCourse?.name ?? null;
    if (!subject?.trim()) return; // chưa chọn môn → giữ ô như cũ, chờ người dùng bấm chọn môn
    const kinds = parts.map((p) => p.noteKind ?? formData.noteKind);
    const next = buildNoteTitle(kinds.includes("lecture_note"), kinds.includes("practice_code"), subject);
    setFormData((prev) => (prev.titleDirty || prev.title === next ? prev : { ...prev, title: next }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isNote, groupMode, formData.titleDirty, formData.noteKind, formData.courseId, parts]);

  // Notes/Code: ô "Loại" (mặc định bộ) tự bám theo loại ĐA SỐ các phần đã nhận diện (pill mỗi phần đoán theo đuôi
  // tệp) — để ô không lệch với những gì hiển thị ở danh sách. Dừng ngay khi người dùng tự chọn ô (noteKindDirty).
  useEffect(() => {
    if (!isNote || formData.noteKindDirty || parts.length === 0) return;
    const code = parts.filter((p) => (p.noteKind ?? "lecture_note") === "practice_code").length;
    const note = parts.length - code;
    if (code === note) return; // hòa (bộ trộn đều) → giữ nguyên ô
    const dominant: NoteKind = code > note ? "practice_code" : "lecture_note";
    setFormData((prev) => (prev.noteKindDirty || prev.noteKind === dominant ? prev : { ...prev, noteKind: dominant }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isNote, formData.noteKindDirty, parts]);

  // Ghép lại tiêu đề từ Loại đề/Học kỳ/Năm học sau khi áp `over` — bỏ qua nếu người dùng đã tự sửa tiêu đề.
  const rebuildTitle = (over: Partial<FormData>) =>
    setFormData((prev) => {
      const m = { ...prev, ...over };
      if (m.titleDirty) return m;
      const subject = selectedCourse?.name ?? label?.subject_name ?? null;
      return { ...m, title: buildTitleParts(m.examType || null, m.semester || null, namHocGuiLen(m.academicYear), subject) };
    });

  // Ghép lại tiêu đề GIÁO TRÌNH từ Nguồn/Môn/Tác giả sau khi áp `over` — song song rebuildTitle của đề thi.
  // Môn ưu tiên môn đã chọn, fallback tên môn Gemini đọc; "" → giữ tiêu đề cũ (không xóa trắng).
  const rebuildBookTitle = (over: Partial<FormData>) =>
    setFormData((prev) => {
      const m = { ...prev, ...over };
      if (m.titleDirty) return m;
      const subject = selectedCourse?.name ?? bookLabel?.subject_name ?? null;
      const next = buildBookTitle(m.sourceKind || null, subject, m.author || null, bookLabel?.title ?? null, m.topic || null, groupNoun);
      return { ...m, title: next || m.title };
    });

  // ── Bộ giáo trình: seed thông tin bộ + worker auto-label từng phần + thao tác danh sách ──────
  // Seed Tác giả/Nguồn/Tên bộ (tạm) từ phần Gemini đọc được — chỉ điền ô đang trống (không đè người dùng).
  // KHÔNG đụng MÔN HỌC ở đây: việc đoán môn chạy MỘT lần/bộ trong resolveGroupCourse (sau khi gom manh mối).
  const seedGroupFromLabel = (b: BookLabel) => {
    // Đọc loại ĐÍCH từ ref (không phải const `isAutoTitled`/`groupNoun` closure) — hàm này có thể được
    // gọi từ chuỗi processPart/pumpParts với closure "đóng băng" ở tab cũ (vd vừa bấm "chuyển tab" từ
    // Đề thi sang Giáo trình), lúc đó `isAutoTitled` tính theo tab CŨ sẽ sai (luôn false).
    const t = docTypeRef.current;
    const autoTitled = t === "book" || t === "slides";
    // Lớp 2: chụp snapshot AI THÔ cấp bộ ở LẦN seed ĐẦU (book/slides; Notes/Code không auto-fill cấp bộ).
    // Môn dự đoán bổ sung lúc submit từ courseShortlist[0] (đoán một lần/bộ ở resolveGroupCourse).
    if (autoTitled && groupAutofillRef.current === null) {
      groupAutofillRef.current = {
        title: b.title ?? null,
        author: b.author ?? null,
        source_kind: b.source_kind ?? null,
        subject_name: b.subject_name ?? null,
        description: b.description ?? null,
      };
    }
    setFormData((prev) => {
      const next = { ...prev };
      // Tên bộ + Nguồn seed từ nhãn AI CHỈ cho giáo trình/slides. Notes/Code ghép Tên bộ ở effect riêng
      // (theo Loại phần + Môn đã chọn), không seed từ nhãn AI và không có Nguồn.
      if (autoTitled) {
        // Tên bộ (chỉ điền khi ô trống, chưa sửa tay): sách xuất bản → CHÍNH XÁC tên sách (b.title);
        // thầy cô soạn → "Giáo trình <môn>" (b.title của loại này thực ra là chương/bài, không dùng).
        if (!prev.titleDirty && !prev.title.trim()) {
          const sk = prev.sourceKind || b.source_kind || "";
          if (sk === "published" && b.title?.trim()) next.title = b.title.trim();
          else if (b.subject_name) next.title = `${t === "slides" ? "Slides" : "Giáo trình"} ${b.subject_name}`;
        }
        if (!prev.sourceKind && b.source_kind) next.sourceKind = b.source_kind;
      }
      // Tác giả: CHỈ seed cho giáo trình/slides (bên thứ ba). Notes/Code suy tác giả từ danh tính người
      // đăng (toggle Tên thật/Bí danh), không lấy từ nội dung tệp.
      if (autoTitled && !prev.author.trim() && b.author) next.author = b.author;
      // Mô tả: áp cho MỌI loại bộ (gồm Notes/Code), chỉ điền khi ô đang trống (phần đầu đọc được thắng).
      if (!prev.description.trim() && b.description) next.description = b.description;
      return next;
    });
  };

  const patchPart = (id: string, p: Partial<Part>) =>
    setParts((prev) => prev.map((it) => (it.id === id ? { ...it, ...p } : it)));

  // Hiện nhắc "Gemini quá tải" rồi tự ẩn sau ít giây (form vẫn để trống cho người dùng tự nhập).
  const flashOverload = (setter: (v: boolean) => void) => { setter(true); setTimeout(() => setter(false), 6000); };

  // `type` là loại ĐÍCH truyền tường minh từ addParts (qua hàng đợi) — KHÔNG đọc `docType`/`isNote` (state)
  // qua closure: lúc chuyển tab kèm migrate file, addParts/pumpParts/processPart chạy đồng bộ ngay sau
  // `setDocType(t)` nhưng TRƯỚC khi React re-render, nên closure vẫn thấy `docType` CŨ → gửi nhầm
  // doc_type lên backend (từng gây auto-fill trống ở tab đích sau khi bấm banner "chuyển tab").
  const processPart = async (file: File, id: string, type: DocType) => {
    let lb: BookLabel | null = null;
    // Bước thật theo từng phần; "retry"/"overloaded" (Gemini 503) → đếm ngược / nhắc điền tay.
    const onStep = (step: string, detail?: string) => {
      if (step === "retry") patchPart(id, { retry: { seconds: Number(detail), at: Date.now() } });
      else if (step === "overloaded") {
        patchPart(id, { overload: true, retry: undefined });
        setTimeout(() => patchPart(id, { overload: false }), 6000);
      } else patchPart(id, { step: labelStepText(step, true), retry: undefined });
    };
    if (type === "note") {
      // Notes/Code: bỏ auto-fill cho zip/nhị phân (không có manh mối đọc được). Vở ảnh/PDF/Word → gửi
      // nguyên (vision/convert ở backend); code/notebook → chỉ gửi 64KB đầu (backend trích 40 dòng/4 cell).
      if (!hasExt(file, ARCHIVE_EXTS)) {
        const payload = hasExt(file, NOTE_VISION_OR_OFFICE_EXTS)
          ? file
          : new File([file.slice(0, 65536)], file.name, { type: file.type });
        try { lb = await labelDocumentStream(payload, "note", onStep); } catch { /* lỗi/giới hạn → để điền tay */ }
      }
    } else {
      try { lb = await labelDocumentStream(file, type as "book" | "slides", onStep); } catch { /* lỗi/giới hạn → để điền tay */ }
    }
    if (lb) seedGroupFromLabel(lb);
    const got = lb;
    // Gom manh mối để đoán môn một lần/bộ (subject guess + tên chương + tên tệp) — bất kể thứ tự phần về.
    if (got?.subject_name?.trim()) cluesRef.current.subjects.add(got.subject_name.trim());
    // Thêm các tên môn/domain Gemini suy ra (cụ thể→tổng quát) để mở rộng pool khớp môn.
    for (const t of got?.subject_terms ?? []) { const s = t.trim(); if (s) cluesRef.current.subjects.add(s); }
    if (got?.topic?.trim()) cluesRef.current.topics.add(got.topic.trim());
    if (file.name.trim()) cluesRef.current.files.add(file.name.trim());
    setParts((prev) => prev.map((it) => {
      if (it.id !== id) return it;
      if (it.status === "done" || it.status === "uploading") return it;
      if (!got) return { ...it, status: "ready", step: undefined, retry: undefined };
      // Tự soạn: 'title' Gemini đoán thường CHÍNH LÀ chủ đề tài liệu (không phải tên sách) khi không có
      // tín hiệu "phần thứ mấy" rõ ràng cho topic — dùng làm topic dự phòng. KHÔNG áp dụng cho published
      // (đã dùng title làm tên BỘ, sẽ trùng lặp) hay note (title luôn null).
      const topicFallback = got.source_kind === "self_authored" ? (got.title ?? "").trim() : "";
      return { ...it, label: got, topic: it.topic || got.topic || topicFallback, status: "ready", step: undefined, retry: undefined };
    }));
  };

  // Gợi ý môn cho cả BỘ một lần: dựng pool ứng viên từ subject guess (deterministic) → nếu mơ hồ thì
  // nhờ LLM XẾP HẠNG. KHÔNG tự điền môn — chỉ set shortlist để hiện chip; người dùng tự bấm chọn 1.
  const resolveGroupCourse = async () => {
    // Đọc loại ĐÍCH từ ref, không phải const `isAutoLabeled` (closure) — cùng lý do như seedGroupFromLabel:
    // hàm này chạy ở cuối chuỗi processPart/pumpParts, có thể vẫn mang closure "đóng băng" ở tab cũ.
    const autoLabeled = docTypeRef.current === "book" || docTypeRef.current === "slides" || docTypeRef.current === "note";
    if (!autoLabeled || groupResolveBusyRef.current) return;
    const subjects = [...cluesRef.current.subjects].filter(Boolean);
    const topics = [...cluesRef.current.topics].filter(Boolean);
    if (subjects.length === 0) { setCourseShortlist([]); setBookCourseStatus("no_course"); return; }

    // Pool: hợp các kết quả matchCourses cho từng subject guess (dedupe theo id).
    const pool: Course[] = [];
    const seen = new Set<string>();
    for (const s of subjects) {
      for (const c of matchCoursesLoose(courses, s)) {
        if (!seen.has(c.id)) { seen.add(c.id); pool.push(c); }
      }
    }
    if (pool.length === 0) { setCourseShortlist([]); setBookCourseStatus("no_course"); return; }
    // 1 ứng viên → vẫn hiện 1 dòng (không tự điền, buộc bấm có ý thức).
    if (pool.length === 1) { setCourseShortlist([pool[0]]); setBookCourseStatus("done"); return; }

    // Nhiều ứng viên cùng họ → nhờ LLM xếp hạng top-8 theo nội dung chương (một lần/bộ).
    groupResolveBusyRef.current = true;
    setBookStep("Đang xếp hạng môn học phù hợp…"); // bước THẬT: đang gọi LLM xếp hạng (manh mối đã gom khi đọc từng phần)
    setBookCourseStatus("analyzing");
    const fallback = pool.slice(0, 8);
    try {
      const cands = pool.slice(0, 25).map((c) => ({ code: c.code, name: c.name }));
      const filenames = [...cluesRef.current.files];
      const suggestions = await pickBookCourse(subjects, topics, cands, filenames);
      // Map mã → Course (giữ thứ tự LLM, bỏ mã không khớp). Rỗng → fallback pool top-8.
      const ranked = suggestions
        .map((s) => courses.find((c) => c.code === s.course_code))
        .filter((c): c is Course => c != null);
      setCourseShortlist(orderTwinsByFaculty(ranked.length > 0 ? ranked : fallback, user.facultyId));
      setBookCourseStatus("done");
    } catch {
      // lỗi/giới hạn → vẫn cho bộ deterministic top-8 để bấm
      setCourseShortlist(orderTwinsByFaculty(fallback, user.facultyId));
      setBookCourseStatus("done");
    } finally {
      groupResolveBusyRef.current = false;
      setBookStep("");
    }
  };

  // Dựng shortlist môn từ một bộ subject/topic/filename bất kỳ (tái dùng đúng cơ chế của bộ giáo trình:
  // pool deterministic từ matchCoursesLoose → nếu mơ hồ thì nhờ LLM xếp hạng). KHÔNG tự điền môn.
  // Dùng cho luồng Đường link 1 môn (Bài tập lớn): tự đoán 1 môn vào ô "Tên môn học".
  const matchCourseShortlist = async (subjects: string[], topics: string[], filenames: string[]) => {
    const subs = subjects.filter(Boolean);
    if (subs.length === 0) { setCourseShortlist([]); setBookCourseStatus("no_course"); return; }
    const pool: Course[] = [];
    const seen = new Set<string>();
    for (const s of subs) {
      for (const c of matchCoursesLoose(courses, s)) {
        if (!seen.has(c.id)) { seen.add(c.id); pool.push(c); }
      }
    }
    if (pool.length === 0) { setCourseShortlist([]); setBookCourseStatus("no_course"); return; }
    if (pool.length === 1) { setCourseShortlist([pool[0]]); setBookCourseStatus("done"); return; }
    setBookStep("Đang xếp hạng môn học phù hợp…"); // bước THẬT đang gọi LLM xếp hạng
    setBookCourseStatus("analyzing");
    const fallback = pool.slice(0, 8);
    try {
      const cands = pool.slice(0, 25).map((c) => ({ code: c.code, name: c.name }));
      const suggestions = await pickBookCourse(subs, topics.filter(Boolean), cands, filenames.filter(Boolean));
      const ranked = suggestions
        .map((s) => courses.find((c) => c.code === s.course_code))
        .filter((c): c is Course => c != null);
      setCourseShortlist(orderTwinsByFaculty(ranked.length > 0 ? ranked : fallback, user.facultyId));
      setBookCourseStatus("done");
    } catch {
      setCourseShortlist(orderTwinsByFaculty(fallback, user.facultyId));
      setBookCourseStatus("done");
    } finally {
      setBookStep("");
    }
  };

  // Tab Đường link CHỈ nhận link Google Drive (đã bỏ crawl web). True nếu URL là Drive/Docs.
  const isDriveUrl = (u: string): boolean => /drive\.google\.com|docs\.google\.com/.test(u);

  // Drive: đọc nội dung → suy LOẠI tag (BTL nếu cây có báo cáo, ngược lại tài liệu tự tổng hợp) + đổ tiêu đề/
  // tác giả + khớp môn. drive_btl (bài tập lớn) → CHỈ 1 môn (ô "Tên môn học"); self_compiled → checklist
  // đa-môn (mã môn ưu tiên, rồi tên môn). Link ngoài Drive: chỉ cố lấy preview NHẸ (og:title/description) đổ
  // vào tiêu đề/mô tả, không đoán tác giả/môn (xem nhánh !r.is_drive bên dưới). KHÔNG ghi đè trường đã có.
  // Cache theo URL; lỗi → degrade êm.
  const inspectFor = async () => {
    const u = formData.url.trim();
    const cache = linkInspectedRef.current;
    if (cache.url === u && cache.done) return;  // đã auto-fill URL này → bỏ qua (giữ snapshot đã chụp)
    if (linkStatus === "analyzing") return;     // tránh gọi chồng
    linkAutofillRef.current = null;             // lần đọc MỚI → bỏ snapshot cũ (sẽ set lại khi đọc xong)
    linkThumbnailRef.current = null;
    setErrorMsg("");
    setLinkStatus("analyzing");
    setLinkStep("Đang đọc nội dung link…"); // hiện ngay; stream sẽ thay bằng bước THẬT (đọc cây/đọc báo cáo…)
    setLinkRetry(null);
    try {
      // Stream tiến trình từ backend → cập nhật chữ bước real-time (kèm tên file thật); lỗi stream tự fallback.
      // "retry"/"overloaded" (Gemini 503) → đếm ngược / nhắc điền tay. (link_type không còn ảnh hưởng việc đọc.)
      const r = await inspectLinkStream(u, undefined, (step, detail) => {
        if (step === "retry") setLinkRetry({ seconds: Number(detail), at: Date.now() });
        else if (step === "overloaded") flashOverload(setLinkOverload);
        else { setLinkRetry(null); setLinkStep(linkStepText(step, detail)); }
      });
      if (!r.is_drive) {
        // Backend xác nhận không phải Drive → luôn pill "Khác". Vẫn có thể đã lấy được og:title/
        // description (preview nhẹ, xem webpreview.resolve ở backend) — điền vào ô đang TRỐNG, im lặng
        // nếu không lấy được gì (không phân biệt lý do, đã chốt).
        setFormData((prev) => ({
          ...prev,
          linkType: "other",
          title: !prev.title.trim() && r.title ? r.title : prev.title,
          titleDirty: prev.titleDirty || (!prev.title.trim() && !!r.title),
          description: !prev.description.trim() && r.description ? r.description : prev.description,
        }));
        setLinkStatus("other");
        // Coi là auto-fill THẬT SỰ (bật khung hỏi feedback sau khi đăng, giống Drive) chỉ khi lấy được
        // ít nhất 1 trong 2 field; không lấy được gì → giữ null, hệt hành vi cũ (không hỏi feedback).
        if (r.title || r.description) {
          linkAutofillRef.current = {
            type: "other",
            authors: [],
            title: r.title,
            subject_name: null,
            topic: null,
            description: r.description ?? null,
            course_codes: [],
            courses: [],
          };
        }
        if (linkInspectedRef.current.url === u || !linkInspectedRef.current.url) {
          linkInspectedRef.current = { url: u, done: true };
        }
        return;
      }
      setFormData((prev) => ({
        ...prev,
        linkType: r.type, // tag tự nhận TỪ NỘI DUNG (người dùng vẫn bấm pill đổi tay được)
        // Không ghi đè: chỉ điền tiêu đề/tác giả khi ô đang trống.
        title: !prev.title.trim() && r.title ? r.title : prev.title,
        titleDirty: prev.titleDirty || (!prev.title.trim() && !!r.title),
        authors: prev.authors.length === 0 && r.authors.length ? r.authors : prev.authors,
        // Mô tả AI tự sinh: chỉ điền khi ô đang trống (không đè bản người dùng đã gõ).
        description: !prev.description.trim() && r.description ? r.description : prev.description,
      }));

      // Phát hiện nhiều môn theo thứ tự TIN CẬY: mã môn (khớp chính xác courses.code) → tên thư mục con
      // tầng 1 ('1 thư mục = 1 môn', điểm danh tất định) → tên môn LLM (top-1 mỗi tên, bị trần subject_terms=5).
      const codeCourses = (r.course_codes ?? [])
        .map((code) => courses.find((c) => c.code.toUpperCase() === code.toUpperCase()))
        .filter((c): c is Course => !!c);
      // Khớp 1 lần rồi tách 2 nhóm: đã khớp môn (folderCourses) vs CHƯA khớp (thư mục để user tự thêm).
      // Môn sinh đôi ở khoa khác chốt theo khoa người đăng; không chốt được → coi như thư mục chưa khớp.
      const folderHits = (r.subject_folders ?? [])
        .map((f) => ({ f, c: matchFolderCourse(courses, f.name, user.facultyId) }));  // bỏ tiền tố số + fallback 'môn ⊆ thư mục'
      const folderCourses = folderHits
        .filter((h): h is { f: { name: string; id: string }; c: Course } => !!h.c)
        .map((h) => h.c);
      const unmatched = folderHits.filter((h) => !h.c).map((h) => h.f);
      // File lẻ tầng 1 đặt tên NHƯ folder môn → tính là môn (dùng chính matchFolderCourse, bỏ đuôi file).
      // Mã môn trong tên file đã vào codeCourses; file không khớp tên môn → bỏ qua (file lạc, không hiện).
      const fileCourses = (r.subject_files ?? [])
        .map((nm) => matchFolderCourse(courses, nm.replace(/\.[^.]+$/, ""), user.facultyId))
        .filter((c): c is Course => !!c);
      const subjects = [r.subject_name, ...r.subject_terms].filter((s): s is string => !!s);
      // Top-1 mỗi tên; môn sinh đôi không chốt được theo khoa → bỏ (người dùng tự thêm).
      const nameCourses = subjects
        .map((s) => {
          const top = matchCourses(courses, s)[0];
          return top ? settleTwin(courses, top, user.facultyId).course : null;
        })
        .filter((c): c is Course => !!c);
      // Tín hiệu CẤU TRÚC (tất định: mã môn ∪ folder môn ∪ file lẻ mạnh) là CHÂN LÝ để đếm đa môn khi có.
      const structural: Course[] = [];
      const seenC = new Set<string>();
      for (const c of [...codeCourses, ...folderCourses, ...fileCourses])
        if (!seenC.has(c.id)) { seenC.add(c.id); structural.push(c); }
      // nameCourses (LLM, khớp lỏng substring/fuzzy) CHỈ là fallback khi KHÔNG có tín hiệu cấu trúc nào →
      // tránh thổi phồng số môn và tránh 'thêm lại' chính thư mục mà matchFolderCourse đã từ chối.
      let detected: Course[] = structural;
      if (structural.length === 0) {
        const seenN = new Set<string>();
        const fb: Course[] = [];
        for (const c of nameCourses) if (!seenN.has(c.id)) { seenN.add(c.id); fb.push(c); }
        detected = fb;
      }

      // Lưu kết quả nhận diện môn để làm fallback gợi ý AI cho ô 1 môn khi ĐỔI TAY sang pill BTL (xem selectLinkType).
      linkDetectionRef.current = { detected, unmatched, structural };
      linkThumbnailRef.current = r.thumbnail ?? null;

      const isBtl = r.type === "drive_btl";
      // Lớp 2: chụp snapshot AI THÔ cho link (type/tác giả/tiêu đề/môn nhận diện) — gửi kèm submit, lưu cạnh giá
      // trị user sửa. Môn dự đoán: BTL chỉ 1 môn (top-1), self_compiled cả tập detected (như exam course_code).
      linkAutofillRef.current = {
        type: r.type,
        authors: r.authors,
        title: r.title,
        subject_name: r.subject_name,
        topic: r.topic,
        description: r.description ?? null,
        course_codes: r.course_codes,
        courses: (isBtl ? detected.slice(0, 1) : detected).map((c) => c.id),
      };

      if (isBtl) {
        // Bài tập lớn (Drive) = 1 môn → KHÔNG checklist. Gợi ý 1 môn vào ô "Tên môn học" (dùng chung tab tệp):
        // có tín hiệu cấu trúc đơn nhất → set thẳng; ngược lại nhờ matchCourseShortlist (tên môn LLM) xếp hạng.
        clearMultiCourses();
        if (structural.length === 1 && !courseIdRef.current) {
          setCourseShortlist(structural);
          setBookCourseStatus("done");
          setLinkStatus("done");
        } else if (subjects.length > 0 && !courseIdRef.current) {
          setLinkStep(linkStepText("matching_course"));
          await matchCourseShortlist(subjects, r.topic ? [r.topic] : [], []);
          setLinkStatus("done");
        } else {
          setCourseShortlist([]);
          setBookCourseStatus(courseIdRef.current ? "done" : "no_course");
          setLinkStatus(courseIdRef.current ? "done" : "no_course");
        }
      } else {
        // Tài liệu tự thu thập: checklist đa-môn — seed tập môn đã resolve (cấu trúc là CHÂN LÝ, nameCourses
        // chỉ fallback) CỘNG môn preselect (nếu mở từ CourseModal), tick sẵn tất cả; ô "Thêm môn khác…" để bổ
        // sung. Rỗng (và không có preselect) → "no_course" để user tự thêm.
        setCourseShortlist([]); // dọn shortlist 1-môn (nếu trước đó là BTL) để không lẫn UI
        const seeded = withDefaultCourse(detected);
        setMultiCourses(seeded);
        setCheckedCourseIds(new Set(seeded.map((c) => c.id)));
        setUnmatchedFolders(detected.length >= 2 ? unmatched : []); // chỉ đa môn mới liệt kê thư mục chưa khớp
        setLinkStatus(seeded.length > 0 ? "done" : "no_course");
      }
      // Đánh dấu đã auto-fill URL hiện tại (chỉ khi URL không đổi giữa chừng).
      if (linkInspectedRef.current.url === u || !linkInspectedRef.current.url) {
        linkInspectedRef.current = { url: u, done: true };
      }
    } catch {
      setLinkStatus("failed"); // KHÔNG đánh dấu đã-làm → đổi URL/bấm lại sẽ thử lại
    } finally {
      setLinkStep("");
      setLinkRetry(null);
    }
  };

  // Bấm pill loại link = ĐỔI TAY tag (override) — chỉ đổi nhãn lưu, KHÔNG đọc lại Drive (nội dung không đổi).
  // NGUYÊN TẮC: LUÔN GIỮ NGUYÊN lựa chọn môn của người dùng khi đổi pill (AI chỉ seed 1 lần ở inspectFor).
  // Chỉ khi CHUYỂN KIỂU chọn môn (1 môn ↔ nhiều môn) mới "mang" đúng lựa chọn sang cho khớp UI mới.
  const selectLinkType = (type: LinkType) => {
    const wasSingle = formData.linkType === "drive_btl";
    const isSingle = type === "drive_btl";
    setFormData((prev) => ({ ...prev, linkType: type }));
    if (wasSingle === isSingle) return; // cùng kiểu UI (self_compiled ↔ other) → không đụng lựa chọn môn
    if (isSingle) {
      // nhiều môn → 1 môn: lấy môn được TICK đầu tiên làm môn đơn; chưa tick gì (và chưa có courseId) → giữ gợi ý AI.
      const firstChecked = multiCourses.find((c) => checkedCourseIds.has(c.id));
      if (firstChecked) selectCourse(firstChecked);
      else if (!courseIdRef.current) {
        const det = linkDetectionRef.current;
        const single = det.structural.length === 1 ? det.structural : det.detected.slice(0, 1);
        if (single.length > 0) { setCourseShortlist(single); setBookCourseStatus("done"); }
      }
      // GIỮ NGUYÊN multiCourses/checkedCourseIds (ẩn ở UI 1 môn) → đổi lại còn nguyên vẹn.
    } else {
      // 1 môn → nhiều môn: mang môn đang chọn vào checklist + tick; phần còn lại giữ nguyên (KHÔNG seed lại AI).
      setCourseShortlist([]); // chỉ dọn danh sách gợi ý của ô 1 môn (không phải dữ liệu người dùng)
      const cur = formData.courseId ? courses.find((c) => c.id === formData.courseId) : null;
      if (cur) {
        setMultiCourses((prev) => (prev.some((c) => c.id === cur.id) ? prev : [...prev, cur]));
        setCheckedCourseIds((prev) => new Set(prev).add(cur.id));
      }
    }
  };

  // Checklist nhiều môn: bật/tắt 1 môn; thêm môn thủ công (luôn tick môn vừa thêm).
  const toggleCheckedCourse = (id: string) =>
    setCheckedCourseIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id); else next.add(id);
      return next;
    });
  const addMultiCourse = (c: Course) => {
    setMultiCourses((prev) => (prev.some((x) => x.id === c.id) ? prev : [...prev, c]));
    setCheckedCourseIds((prev) => new Set(prev).add(c.id));
    setMultiAddQuery("");
  };
  // Về baseline chứ không phải rỗng hẳn — giữ môn preselect (nếu mở từ CourseModal) để không mất pre-fill khi
  // đổi qua pill "Bài tập lớn (Drive)" (không dùng checklist) rồi đổi lại, hay khi resetForm sau khi đăng xong.
  const clearMultiCourses = () => {
    const seeded = withDefaultCourse([]);
    setMultiCourses(seeded);
    setUnmatchedFolders([]);
    setCheckedCourseIds(new Set(seeded.map((c) => c.id)));
    setMultiAddQuery("");
  };

  // Tab Đường link: tự auto-fill khi gõ/paste URL — debounce ~0.7s (paste → chạy ngay). Link Drive đọc đầy
  // đủ (cây/báo cáo/môn); link ngoài Drive tự gán pill "Khác" ngay (phản hồi nhanh) rồi VẪN gọi inspectFor
  // để cố lấy preview nhẹ (og:title/description, xem inspectFor) — không đọc nội dung/đoán môn như Drive.
  useEffect(() => {
    if (!isLink) return;
    const u = formData.url.trim();
    if (!(u.startsWith("http://") || u.startsWith("https://"))) return;
    if (!isDriveUrl(u)) {
      setFormData((prev) => (prev.linkType === "other" ? prev : { ...prev, linkType: "other" }));
      setLinkStatus("other");
    }
    const delay = linkPasteRef.current ? 0 : 700;
    linkPasteRef.current = false;
    if (linkTimerRef.current) clearTimeout(linkTimerRef.current);
    linkTimerRef.current = setTimeout(() => { void inspectFor(); }, delay);
    return () => { if (linkTimerRef.current) { clearTimeout(linkTimerRef.current); linkTimerRef.current = null; } };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [formData.url, isLink]);

  const addAuthor = () => {
    const a = authorInput.trim();
    if (!a) return;
    if (!formData.authors.includes(a)) setFormData((prev) => ({ ...prev, authors: [...prev.authors, a] }));
    setAuthorInput("");
  };
  const removeAuthor = (name: string) =>
    setFormData((prev) => ({ ...prev, authors: prev.authors.filter((x) => x !== name) }));

  const pumpParts = () => {
    while (partRunningRef.current < PART_CONCURRENCY && partQueueRef.current.length > 0) {
      const job = partQueueRef.current.shift()!;
      partRunningRef.current++;
      processPart(job.file, job.id, job.type).finally(() => { partRunningRef.current--; pumpParts(); });
    }
    // Hàng đợi cạn + không còn worker → mọi phần đã đọc nhãn xong → đoán môn MỘT lần cho cả bộ.
    if (partRunningRef.current === 0 && partQueueRef.current.length === 0) void resolveGroupCourse();
  };

  // Thêm các tệp thành phần của bộ + nạp vào hồ worker auto-label. `type` để gọi từ selectDocType
  // (lúc setDocType chưa flush) truyền loại đích; mặc định dùng loại đang chọn.
  const addParts = (fs: File[], type: DocType = docType) => {
    const valid = fs.filter((f) => isGroupFile(type, f));
    if (valid.length === 0) return;
    setErrorMsg("");
    // Notes/Code: gắn Loại mặc định mỗi phần đoán theo đuôi tệp (fallback = "Loại mặc định" của bộ); rồi
    // vào hồ worker auto-label như giáo trình/slides.
    const newParts = valid.map((f) =>
      type === "note" ? makePart(f, { noteKind: guessNoteKind(f, formData.noteKind) }) : makePart(f),
    );
    setParts((prev) => [...prev, ...newParts]);
    partQueueRef.current.push(...newParts.map((p) => ({ file: p.file, id: p.id, type })));
    pumpParts();
  };

  const removePart = (id: string) => {
    // Xóa phần cuối → đưa tab giáo trình về trạng thái mới (reset môn auto-đoán + manh mối + banner).
    const willBeEmpty = partsRef.current.filter((p) => p.id !== id).length === 0;
    if (willBeEmpty) { resetForm(); return; }
    setParts((prev) => prev.filter((p) => p.id !== id));
  };

  // Đổi chỗ 2 phần (thứ tự đọc → part_order khi tải lên).
  const movePart = (idx: number, dir: -1 | 1) =>
    setParts((prev) => {
      const j = idx + dir;
      if (j < 0 || j >= prev.length) return prev;
      const next = prev.slice();
      [next[idx], next[j]] = [next[j], next[idx]];
      return next;
    });

  const sortPartsBySeq = () =>
    setParts((prev) => prev
      .map((it, i) => ({ it, i }))
      .sort((a, b) => partSeq(a.it.topic) - partSeq(b.it.topic) || a.i - b.i)
      .map((x) => x.it));

  // Chọn khoa ở form. Khoa của môn sinh đôi ⇒ đổi sang môn đó, kho = khoa vừa chọn (lựa chọn gắn với môn mới).
  // Bộ đang chọn thuộc kho cũ (danh sách bộ nạp lại theo kho mới) ⇒ về Tạo bộ mới.
  const pickFaculty = (facultyId: string) => {
    const twin = facultyCourse?.get(facultyId);
    if (twin && twin.id !== formData.courseId) {
      selectCourse(twin);
      setPickedFaculty({ key: twin.id, facultyId });
    } else {
      setPickedFaculty({ key: facultyChoicesKey, facultyId });
    }
    if (groupMode === "existing") { setGroupMode("new"); setExistingGroupId(""); }
  };

  // Chọn "thêm vào bộ đã có" → khóa Tên bộ/Tác giả/Nguồn theo bộ đã chọn.
  const selectExistingGroup = (gid: string) => {
    groupTouchedRef.current.add(docType);
    setExistingGroupId(gid);
    const g = bookGroups.find((x) => x.id === gid);
    if (g) setFormData((prev) => ({ ...prev, title: g.title, author: g.author ?? "", sourceKind: g.source_kind ?? "", titleDirty: true }));
  };

  // Nạp các bộ của môn (tab Giáo trình) để chọn "thêm vào bộ đã có" — chỉ bộ trong kho khoa đang chọn;
  // chưa chọn kho thì chưa có bộ nào để chọn.
  useEffect(() => {
    if (!isGroup || !formData.courseId || !uploadFacultyId) { setBookGroups([]); return; }
    let alive = true;
    api.documentGroups(formData.courseId, uploadFacultyId)
      .then((gs) => { if (alive) setBookGroups(gs.filter((g) => g.doc_type === docType)); })
      .catch((err) => console.error("documentGroups:", err));
    return () => { alive = false; };
  }, [isGroup, docType, formData.courseId, uploadFacultyId]);

  // Tự chọn "bộ đã có" nếu người dùng từng tạo/góp vào 1 bộ của môn+loại này — ưu tiên bộ họ đóng
  // góp gần nhất (my_last_contribution_at). Bỏ qua khi mở từ "Đóng góp thêm vào bộ này" (đã có bộ
  // chỉ định sẵn qua defaultGroupId) hoặc khi người dùng đã tự tay chọn cho tab loại tài liệu này rồi.
  useEffect(() => {
    if (defaultGroupId || groupTouchedRef.current.has(docType)) return;
    const mine = bookGroups
      .filter((g) => g.my_last_contribution_at)
      .sort((a, b) => (b.my_last_contribution_at as string).localeCompare(a.my_last_contribution_at as string));
    if (mine.length > 0) {
      setGroupMode("existing");
      selectExistingGroup(mine[0].id); // khớp hành vi chọn tay: khóa Tên bộ/Tác giả/Nguồn theo bộ + đánh dấu đã quyết cho tab này
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bookGroups, docType, defaultGroupId]);

  // Mở từ "đóng góp thêm vào bộ này": khi danh sách bộ nạp xong & có bộ preselect → seed Tên bộ/Tác giả/Nguồn
  // MỘT lần (existingGroupId đã set sẵn lúc khởi tạo; seed chỉ để hiển thị nhất quán nếu người dùng xem chi tiết).
  useEffect(() => {
    if (!defaultGroupId || seededGroupRef.current) return;
    if (bookGroups.some((g) => g.id === defaultGroupId)) {
      selectExistingGroup(defaultGroupId);
      seededGroupRef.current = true;
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bookGroups, defaultGroupId]);

  // Đưa form về trạng thái lúc mới mở (giữ môn preselect nếu có) để tải tiếp file khác.
  // KHÔNG đụng `status` → banner xanh "thành công" vẫn hiện cho tới khi người dùng thả file mới.
  const resetForm = () => {
    setFormData({
      courseId: defaultCourseId ?? "",
      title: "",
      titleDirty: false,
      description: "",
      file: null,
      studentTrack: "",
      academicYear: "",
      semester: "",
      examType: "",
      examCode: "",
      durationMin: "",
      author: "",
      sourceKind: "",
      topic: "",
      noteKind: "lecture_note",
      noteKindDirty: false,
      asAlias: false,
      aliasInput: "",
      url: "",
      authors: [],
      linkType: null,
    });
    linkInspectedRef.current = { url: "", done: false };
    clearMultiCourses();
    tabStateRef.current = {}; // quên snapshot từng tab → lần mở modal sau bắt đầu sạch
    if (linkTimerRef.current) { clearTimeout(linkTimerRef.current); linkTimerRef.current = null; }
    setCourseQuery(defaultCourse ? courseLabel(defaultCourse) : "");
    setShowSuggestions(false);
    setLabel(null);
    setBookLabel(null);
    linkAutofillRef.current = null;   // dọn snapshot auto-fill lớp 2 (link + bộ) cho lần đăng kế tiếp
    linkThumbnailRef.current = null;
    linkDetectionRef.current = { detected: [], unmatched: [], structural: [] }; // quên nhận diện môn của link cũ
    groupAutofillRef.current = null;
    setLabelStatus("idle");
    setBookCourseStatus("idle");
    setCourseShortlist([]);
    setLinkStatus("idle");
    setLinkStep(""); setExamStep(""); setBookStep(""); // dọn chữ-bước auto-fill
    setLinkRetry(null); setExamRetry(null); setLinkOverload(false); setExamOverload(false); // dọn đếm ngược/nhắc 503
    setAuthorInput("");
    setErrorMsg("");
    setExamPages([]);
    // Bộ giáo trình — giữ nguyên bộ preselect (nếu mở từ "đóng góp thêm vào bộ này") để góp tiếp.
    setParts([]);
    setGroupMode(defaultGroupId ? "existing" : "new");
    setExistingGroupId(defaultGroupId ?? "");
    partQueueRef.current = [];
    partRunningRef.current = 0;
    createdGroupIdRef.current = null;
    seededGroupRef.current = false;
    cluesRef.current = { subjects: new Set(), topics: new Set(), files: new Set() };
    groupResolveBusyRef.current = false;
  };

  // Tự điền form từ nhãn Gemini — khớp môn tầng 0+1 (resolveCourseByLabel: MÃ MÔN khớp khít trước,
  // fallback TÊN môn). Trả về courseId đã chốt ("" nếu vẫn chưa xác định được môn) để quyết định
  // thông báo + kích hoạt tầng 2 (gợi ý AI từ subject_terms) ở nơi gọi.
  // `ambiguous`: tên môn khớp môn sinh đôi ở nhiều khoa mà khoa người đăng không chốt được — ô môn đã để trống.
  const applyLabel = (r: ExamLabel): { courseId: string; ambiguous?: Course[] } => {
    // Chỉ đụng ô môn khi nhãn CÓ tín hiệu tường minh (mã hoặc tên in trên đề); không tín hiệu →
    // giữ môn hiện tại (vd đã seed từ "Đóng góp tài liệu").
    let resolvedId = formData.courseId; // mặc định giữ môn hiện tại (vd đã seed sẵn)
    let ambiguous: Course[] | undefined;
    if ((r.course_code ?? "").trim() || (r.subject_name ?? "").trim()) {
      const res = resolveCourseByLabel(courses, r, formData.courseId || undefined, user.facultyId);
      const chosen = res.candidates.find((c) => c.id === res.courseId)
        ?? courses.find((c) => c.id === res.courseId) ?? null;
      if (chosen) {
        resolvedId = chosen.id;
        setFormData((prev) => ({ ...prev, courseId: chosen.id }));
        setCourseQuery(courseLabel(chosen));
      } else if (res.ambiguous) {
        // Môn sinh đôi chưa chốt được → bỏ cả môn đang có trong form (nó không khớp tên trên đề), để trống
        // ô môn; nơi gọi đưa các môn sinh đôi vào danh sách gợi ý.
        ambiguous = res.ambiguous;
        resolvedId = "";
        setFormData((prev) => ({ ...prev, courseId: "" }));
        setCourseQuery("");
      } else {
        // Không khớp được môn nào → ĐỂ TRỐNG ô (không đổ tên OCR vào, tránh hiện môn không có
        // trong danh sách) và MỞ gợi ý để người dùng tự chọn. Chưa seed môn → courseId "" → banner
        // "no_course" + tầng 2 (gợi ý AI) kích hoạt ở labelAsExam.
        setCourseQuery("");
        setShowSuggestions(true);
      }
    }

    const title = buildTitle(r);

    // Điền các trường metadata (số → string, null → "")
    setFormData((prev) => ({
      ...prev,
      title: prev.titleDirty ? prev.title : title, // auto-label không tính là "sửa tay" → đổi dropdown sau vẫn ghép lại
      studentTrack: r.student_track ?? "",
      academicYear: r.academic_year ?? "",
      semester: r.semester ?? "",
      examType: r.exam_type ?? "",
      examCode: r.exam_code ?? "",
      durationMin: r.duration_min != null ? String(r.duration_min) : "",
      // Mô tả AI tự sinh: chỉ điền khi ô đang trống (không đè bản người dùng đã gõ).
      description: !prev.description.trim() && r.description ? r.description : prev.description,
    }));

    return { courseId: resolvedId, ambiguous };
  };

  // Label trang đầu theo ĐÚNG loại người dùng đã chọn (Đề thi) — không đoán loại, không nhảy tab.
  // Dùng cho file đề thi lẻ + tài liệu quét bằng camera (camera chỉ dành cho đề thi).
  const labelAsExam = async (firstPage: File) => {
    setErrorMsg("");
    setStatus("idle");
    setLabel(null);
    setCourseShortlist([]);        // dọn gợi ý AI của đề trước (nếu đổi file) — tránh shortlist stale
    setBookCourseStatus("idle");
    setLabelStatus("analyzing");
    setExamStep(labelStepText("reading")); // hiện ngay; stream sẽ thay bằng các bước thật (đọc → nhận diện)
    setExamRetry(null);
    try {
      // Stream bước thật gắn nhãn (đọc tệp → nhận diện AI); lỗi stream tự fallback labelDocument.
      // "retry"/"overloaded" (Gemini 503) → đếm ngược / nhắc điền tay.
      const ex = await labelDocumentStream(firstPage, "exam", (step, detail) => {
        if (step === "retry") setExamRetry({ seconds: Number(detail), at: Date.now() });
        else if (step === "overloaded") flashOverload(setExamOverload);
        else { setExamRetry(null); setExamStep(labelStepText(step)); }
      });
      setLabel(ex);
      setExamRetry(null);
      setExamStep("Đang khớp môn học…");
      const { courseId, ambiguous } = applyLabel(ex);
      if (ambiguous) {
        // Môn sinh đôi chưa chốt được theo khoa: gợi ý đúng các môn đó (effect sẵn có tự mở danh sách) và
        // BỎ tầng 2 — tên trên đề đã rõ, chỉ không rõ khoa; tầng 2 sẽ ghi đè danh sách này.
        setCourseShortlist(ambiguous);
        setBookCourseStatus("done");
        setLabelStatus("ambiguous");
        return;
      }
      setLabelStatus(courseId ? "done" : "no_course");
      // Tầng 2 — mã/tên đều trượt: gợi ý môn từ kênh ĐOÁN của LLM (subject_terms đoán từ nội dung đề,
      // kèm subject_name/description làm manh mối). CHỈ gợi ý dropdown (matchCourseShortlist), KHÔNG tự điền.
      if (!courseId) {
        const subs = [ex.subject_name ?? "", ...(ex.subject_terms ?? [])].filter(Boolean);
        if (subs.length > 0) {
          await matchCourseShortlist(subs, ex.description ? [ex.description] : [], [firstPage.name]);
        }
      }
    } catch (err) {
      setLabelStatus(err instanceof ApiError && err.status === 429 ? "rate_limited" : "failed");
    } finally {
      setExamStep("");
      setExamRetry(null);
    }
  };

  // Nhận file đề thi (click chọn/kéo thả) → gọi Gemini ngay để pre-fill theo loại đề thi.
  const handleFile = async (f: File) => {
    setExamPages([]); // chuyển về tệp lẻ, bỏ đề camera (nếu có) — hai luồng loại trừ nhau
    setFormData((prev) => ({ ...prev, file: f }));
    await labelAsExam(f);
  };

  // Đề #1 (đang ở form đơn) kèm prefill để batch KHÔNG label lại; còn "analyzing" → để batch tự label (tránh mất nhãn).
  const buildFirstExam = (): IncomingExam => {
    const firstPages = examPages.length > 0 ? examPages : formData.file ? [formData.file] : [];
    return labelStatus !== "analyzing"
      ? {
          pages: firstPages,
          prefill: {
            label,
            courseId: formData.courseId,
            title: formData.title,
            titleDirty: formData.titleDirty,
            academicYear: formData.academicYear,
            semester: formData.semester,
            examType: formData.examType,
            examCode: formData.examCode,
            studentTrack: formData.studentTrack,
            durationMin: formData.durationMin,
            labelFailed: labelStatus === "failed" || labelStatus === "rate_limited",
            labelRateLimited: labelStatus === "rate_limited",
          },
        }
      : { pages: firstPages };
  };

  // Chuyển sang hàng đợi loạt: giữ đề #1 (form đơn) + các đề mới (mỗi phần tử trong newExams = 1 đề).
  const escalateToBatch = (newExams: File[][]) => {
    setBatchExams([buildFirstExam(), ...newExams.map((pages) => ({ pages }))]);
    setMode("batch");
  };

  // Camera trả về 1 tài liệu (các trang). Giáo trình: các trang quét = MỘT phần (ghép PDF). Đề thi: đang có
  // đề sẵn → "chụp đề khác" ⇒ hàng đợi loạt; còn lại → nhận các trang làm nội dung + label đề thi từ trang đầu.
  const handleCameraDone = async (pages: File[]) => {
    setCameraOpen(false);
    if (pages.length === 0) return;
    if (isGroup) {
      try { addParts([await imagesToPdf(pages, formData.title || "tai-lieu")]); }
      catch (err) { setErrorMsg(err instanceof Error ? err.message : "Không tạo được PDF từ ảnh."); }
      return;
    }
    const hasCurrent = examPages.length > 0 || !!formData.file;
    if (hasCurrent) {
      escalateToBatch([pages]); // đề camera (nhiều trang) = 1 đề mới; đề #1 giữ nguyên prefill
      return;
    }
    setFormData((prev) => ({ ...prev, file: null }));
    setExamPages(pages);
    void labelAsExam(pages[0]);
  };

  // Đổi loại tài liệu → GIỮ toàn bộ tệp + môn + mọi metadata đã điền (Gemini hoặc người dùng) xuyên
  // suốt: trường của đề thi và sách nằm ở key riêng + ẩn/hiện theo tab nên không lẫn nhau, và submit chỉ
  // gửi đúng trường của loại đang chọn. Chỉ dựng lại Tiêu đề cho loại mới từ chính các trường đang có
  // (trừ khi người dùng đã tự sửa tiêu đề → giữ nguyên).
  // Trường nhận diện "sạch" cho một tab CHƯA từng mở — theo mặc định ngữ cảnh mở modal.
  const blankTab = (): TabSnapshot => ({
    title: "",
    titleDirty: false,
    courseId: defaultCourseId ?? "",
    courseQuery: defaultCourse ? courseLabel(defaultCourse) : "",
    description: "",
    author: "",
    authors: [],
    courseShortlist: [],
    bookCourseStatus: "idle",
  });

  // Snapshot "kế thừa" cho tab đích lần đầu mở khi parts được GIỮ NGUYÊN (đổi loại bộ, không đổi file) —
  // vẫn là cùng nội dung Gemini đã đọc, chỉ đổi "ngăn" chứa. Giữ nguyên Môn/Tác giả/Mô tả/gợi ý môn (không
  // gắn với loại tài liệu). Riêng Tên bộ: nếu người dùng CHƯA tự sửa và CẢ 2 chiều đều thuộc book/slides
  // (loại có auto-ghép tên theo nhãn AI) thì dựng lại bằng văn phong loại ĐÍCH (groupNoun mới) từ snapshot
  // AI thô — tránh dính chữ "Slides"/"Giáo trình" sai chỗ. Note không auto-ghép tên theo nhãn AI (đã có
  // effect riêng ghép theo Loại phần + Môn) nên giữ nguyên Tên bộ, effect đó sẽ tự dựng lại.
  //
  // Lưu ý `titleDirty`: `selectExistingGroup` (dòng ~938) cũng ép `titleDirty=true` khi tự động khoá tên
  // theo "bộ đã có" của tab NGUỒN — không phải người dùng tự gõ. Bộ đã chọn đó không còn ý nghĩa ở loại
  // ĐÍCH (khác docType, `groupMode`/`existingGroupId` đã bị reset về "new" ngay trên) nên KHÔNG coi là
  // dirty khi kế thừa; chỉ giữ `titleDirty` nếu tab nguồn đang ở "new" (dirty khi đó chắc chắn do tự gõ).
  const carrySnapshotFor = (t: DocType): TabSnapshot => {
    const titleDirty = groupMode === "existing" ? false : formData.titleDirty;
    let title = formData.title;
    const af = groupAutofillRef.current as
      | { title?: string | null; source_kind?: string | null; subject_name?: string | null }
      | null;
    if (isAutoTitled && (t === "book" || t === "slides") && !titleDirty && af) {
      const newNoun = t === "slides" ? "Slides" : "Giáo trình";
      const sk = formData.sourceKind || af.source_kind || "";
      if (sk === "published" && af.title?.trim()) title = af.title.trim();
      else if (af.subject_name) title = `${newNoun} ${af.subject_name}`;
    }
    return {
      title,
      titleDirty,
      courseId: formData.courseId,
      courseQuery,
      description: formData.description,
      author: formData.author,
      authors: formData.authors,
      courseShortlist,
      bookCourseStatus,
    };
  };

  // `filesToMigrate`: dùng khi bấm nút gợi ý "chuyển tab" (banner dự đoán loại tài liệu) — luôn migrate
  // ĐÚNG mảng file này vào bộ đích (bất kể `parts`/`formData.file` hiện có gì). Bỏ trống (tự bấm tab bar,
  // không qua banner) → KHÔNG migrate gì, `formData.file` giữ nguyên — tự suy đoán migrate theo tab bar
  // từng gây mất file (di cư ngoài ý muốn, hoặc mất trắng nếu sai định dạng bộ đích, vd ảnh jpg sang
  // Giáo trình chỉ nhận PDF/DOCX).
  const selectDocType = (t: DocType, filesToMigrate?: File[]) => {
    if (t === docType) {
      // Tab không đổi (VD: batch tự đề xuất "chuyển tab" về đúng loại đang mở) — vẫn nhận file, bỏ qua
      // phần đổi tab (snapshot/reset) vì không có gì để đổi.
      const isGroupTarget = t === "book" || t === "slides" || t === "note";
      if (isGroupTarget && filesToMigrate?.length) addParts(filesToMigrate, t);
      return;
    }
    // Lưu snapshot tab đang rời để quay lại còn nguyên — BỎ QUA nếu tab đang rời là bộ (Giáo trình/Slides/
    // Notes) nhưng CHƯA từng có phần nào và người dùng cũng chưa đụng gì vào form: snapshot "trắng" kiểu này
    // không mang thông tin gì, nếu lưu lại sẽ đè nhầm lên carrySnapshotFor sau này — lúc 1 bộ Ở TAB KHÁC đã
    // có dữ liệu thật bị đổi loại VỀ ĐÚNG tab từng-lướt-qua-lúc-trống này (banner "chuyển tab" hoặc tự bấm
    // tab bar), dòng ưu tiên tabStateRef cũ (dòng ~1330) sẽ chọn nhầm bản trắng thay vì dữ liệu vừa đọc được
    // (vd: upload xong ở Slides, auto-fill đúng, bấm "chuyển tab Giáo trình" → mất sạch).
    const isPristineGroupTab = isGroup && parts.length === 0
      && !formData.titleDirty && !formData.courseId && !formData.description.trim() && !formData.author.trim();
    if (!isPristineGroupTab) {
      tabStateRef.current[docType] = {
        title: formData.title,
        titleDirty: formData.titleDirty,
        courseId: formData.courseId,
        courseQuery,
        description: formData.description,
        author: formData.author,
        authors: formData.authors,
        courseShortlist,
        bookCourseStatus,
      };
    }
    setDocType(t);
    // "Bộ đã có" chọn ở tab nguồn (nếu có) gắn với ĐÚNG loại tài liệu cũ — không còn ý nghĩa ở loại mới,
    // reset về "new" để effect tự-chọn-bộ-đã-có (dòng ~958) tự chạy lại đúng theo loại ĐÍCH (tự khôi phục
    // "existing" nếu bạn cũng có bộ của loại đó cho môn này). Không reset sẽ để `existingGroupId` trỏ
    // nhầm sang bộ khác loại — rủi ro nộp tài liệu vào nhầm bộ.
    setGroupMode("new");
    setExistingGroupId("");
    // Sang bộ (Giáo trình/Slides/Notes-Code): CHỈ đưa file thành phần đầu của bộ khi có filesToMigrate
    // tường minh (banner) — tự bấm tab bar không migrate (xem comment filesToMigrate ở trên).
    const isGroupTarget = t === "book" || t === "slides" || t === "note";
    const migrateFile = isGroupTarget && !!filesToMigrate?.length;
    if (migrateFile) addParts(filesToMigrate!, t);
    // Khôi phục snapshot tab đích: đã từng mở → snapshot cũ của nó; chưa từng mở nhưng parts được GIỮ
    // NGUYÊN (đổi loại, không đổi file — banner hoặc tự bấm tab bar đều qua đây) → kế thừa thay vì trắng;
    // còn lại (chưa từng mở + đổi cả file) → "sạch" theo mặc định ngữ cảnh mở modal.
    const carryGroupData = isGroupTarget && isGroup && !migrateFile && parts.length > 0 && !tabStateRef.current[t];
    const s = tabStateRef.current[t] ?? (carryGroupData ? carrySnapshotFor(t) : blankTab());
    setFormData((prev) => ({
      ...prev,
      title: s.title,
      titleDirty: s.titleDirty,
      courseId: s.courseId,
      description: s.description,
      author: s.author,
      authors: s.authors,
      file: migrateFile ? null : prev.file,
    }));
    setCourseQuery(s.courseQuery);
    setCourseShortlist(s.courseShortlist);
    setBookCourseStatus(s.bookCourseStatus);
    setShowSuggestions(false);
    setErrorMsg("");
    setStatus("idle");
  };

  // Bấm nút banner "Có vẻ như đây là …, chuyển đến tab … chứ?" ở tab Đề thi đơn (mode "single") — `target`
  // LUÔN khác "exam" (đang đứng ở tab Đề thi thì Gemini không thể "đồng thuận" ngược lại chính nó). Nguồn
  // file khả dĩ: `examPages` (quét camera nhiều trang — gộp PDF trước) HOẶC `formData.file` (chọn/thả tệp
  // thường, có thể là ảnh trần → chuẩn hoá qua normalizeImagesForGroup trước khi migrate sang nhóm đích).
  const acceptDocTypeSuggestion = async (target: DocType) => {
    try {
      const raw = examPages.length > 0
        ? [await imagesToPdf(examPages, formData.title || "de-thi")]
        : formData.file ? [formData.file] : [];
      if (raw.length === 0) return;
      const files = await normalizeImagesForGroup(raw);
      setExamPages([]);
      selectDocType(target, files);
    } catch {
      setErrorMsg("Không chuyển được sang tab khác — vui lòng thử lại hoặc tự chọn tab.");
    }
  };

  // Bấm nút banner ở bộ nhiều phần (Giáo trình/Slides/Notes) khi N>1 phần đồng thuận đích là "exam" — tab
  // Đề thi đơn chỉ nhận 1 tài liệu nên không `selectDocType` tại chỗ được; đưa cả bộ sang hàng đợi tải
  // loạt (nhận N đề cùng lúc) thay thế. Mỗi phần đã LÀ đúng 1 File sẵn (không cần gộp/chuẩn hoá như chiều
  // đơn→bộ) nên đồng bộ, không có nhánh lỗi. Phải lọc bớt `parts` (không chỉ đọc rồi bỏ qua) — nếu không,
  // các phần vừa chuyển vẫn còn trong bộ, dễ dẫn tới tải lên trùng 2 nơi khi mode quay lại "single".
  const escalateGroupToBatchExam = () => {
    const files = activeParts.map((p) => p.file);
    setParts((prev) => prev.filter((p) => p.status === "uploading" || p.status === "done"));
    setBatchExams([]); // dọn tàn dư escalate camera trước đó (nếu có) — ưu tiên batchFiles mới set ngay dưới
    setBatchFiles(files);
    setMode("batch");
  };

  // Nhận tệp mới (click chọn/kéo thả). Lọc theo loại đang chọn (chặn kéo–thả sai định dạng) rồi định tuyến.
  const handleNewFiles = (fs: File[]) => {
    if (fs.length === 0) return;
    const valid = fs.filter(isGroup ? (f) => isGroupFile(docType, f) : isExamFile);
    if (valid.length === 0) {
      setErrorMsg(isGroup
        ? `Tab ${groupNoun} chỉ nhận ${groupExtsLabel(docType)} (ảnh: dùng nút quét camera).`
        : "Tab Đề thi nhận PDF hoặc ảnh (JPG, PNG, WEBP).");
      return;
    }
    if (isGroup) { addParts(valid); return; } // tab bộ (Giáo trình/Slides): mỗi tệp = 1 phần của bộ
    const hasCurrent = examPages.length > 0 || !!formData.file;
    if (hasCurrent) { escalateToBatch(valid.map((f) => [f])); return; } // gộp thêm đề vào hàng đợi loạt, giữ đề #1
    if (valid.length >= 2) { setBatchFiles(valid); setMode("batch"); return; } // chưa có gì + nhiều tệp → batch legacy
    handleFile(valid[0]); // chưa có gì + 1 tệp → form đơn + label đề thi
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    handleNewFiles(Array.from(e.target.files ?? []));
    e.target.value = ""; // reset để chọn lại cùng tệp vẫn kích hoạt onChange
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragOver(false);
    handleNewFiles(Array.from(e.dataTransfer.files ?? []));
  };

  // ── Feedback chất lượng auto-fill (sau submit) ──────────────────────────────
  // Dọn về trạng thái hỏi (👍/👎) cho lần auto-fill kế — gọi ở đầu mỗi submit, KHÔNG nằm trong resetForm.
  const resetFeedback = () => { setFbPhase("ask"); setFbReasons(new Set()); setFbComment(""); setFbDismissed(false); };
  const dismissFeedback = () => setFbDismissed(true);
  const toggleFbReason = (r: string) =>
    setFbReasons((prev) => { const next = new Set(prev); next.has(r) ? next.delete(r) : next.add(r); return next; });
  // Like: ghi tín hiệu tích cực (fire-and-forget — không chặn UI, nuốt lỗi mạng). Dislike: chỉ mở nút góp ý.
  const onLike = () => {
    setFbPhase("liked");
    const ref = lastSubmitRef.current;
    if (ref) void sendAutofillFeedback(ref.kind, ref.id, "like", [], "").catch(() => {});
  };
  const onSendFeedback = async () => {
    const ref = lastSubmitRef.current;
    if (!ref) return;
    setFbSending(true);
    try {
      const comment = fbReasons.has("Khác") ? fbComment.trim() : ""; // free-text chỉ gắn với mục "Khác"
      await sendAutofillFeedback(ref.kind, ref.id, "dislike", [...fbReasons], comment);
      setFbPhase("sent");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gửi góp ý thất bại");
    } finally {
      setFbSending(false);
    }
  };

  // Tải lên bộ giáo trình: tạo/chọn bộ rồi tải tuần tự từng phần (giữ trạng thái done/error mỗi phần).
  const submitBookSeries = async () => {
    if (!formData.courseId) { setErrorMsg("Vui lòng chọn môn học từ danh sách gợi ý."); return; }
    if (facultyMissing) { setErrorMsg(FACULTY_MISSING_MSG); return; }
    if (partsRef.current.length === 0) { setErrorMsg("Hãy thêm ít nhất một tệp cho bộ."); return; }
    if (groupMode === "new" && !formData.title.trim() && !createdGroupIdRef.current) { setErrorMsg("Hãy nhập Tên bộ."); return; }
    if (groupMode === "existing" && !existingGroupId) { setErrorMsg("Hãy chọn bộ để thêm vào."); return; }
    // Notes/Code đăng dưới bí danh: lưu bí danh hồ sơ TRƯỚC khi upload để backend snapshot đúng (đọc từ DB).
    // Điền bí danh ở form = đặt bí danh hồ sơ luôn (lần sau hiện sẵn).
    if (isNote && formData.asAlias) {
      const a = formData.aliasInput.trim();
      if (!a) { setErrorMsg("Vui lòng nhập bí danh."); return; }
      if (a !== (user.alias ?? "")) {
        try { await setAlias(a); }
        catch { setErrorMsg("Lưu bí danh thất bại — vui lòng thử lại."); return; }
      }
    }
    setStatus("uploading");
    setErrorMsg("");
    resetFeedback();
    try {
      let gid: string;
      let gtitle: string;
      let baseOrder: number;
      if (groupMode === "existing") {
        const g = bookGroups.find((x) => x.id === existingGroupId);
        gid = existingGroupId;
        gtitle = g?.title ?? formData.title;
        baseOrder = g?.part_count ?? 0;
      } else if (createdGroupIdRef.current) {
        gid = createdGroupIdRef.current;
        gtitle = formData.title.trim();
        baseOrder = partsRef.current.filter((p) => p.status === "done").length;
      } else {
        // Lớp 2: snapshot AI cấp bộ = các trường seed (title/author/source_kind/subject) + MÔN dự đoán
        // (courseShortlist[0] — đoán một lần/bộ). Notes/Code không auto-fill cấp bộ → null (backend cũng bỏ).
        const af = groupAutofillRef.current;
        const predCourse = courseShortlist[0]?.id ?? null;
        const groupAutofill = (!isNote && (af || predCourse)) ? { ...(af ?? {}), course: predCourse } : null;
        const g = await createDocumentGroup(formData.courseId, uploadFacultyId, formData.title.trim(), formData.author.trim(), formData.sourceKind as SourceKind | "", docType as "book" | "slides" | "note", isNote && formData.asAlias, groupAutofill);
        createdGroupIdRef.current = g.id;
        gid = g.id;
        gtitle = g.title;
        baseOrder = 0;
      }
      const targets = partsRef.current.filter((p) => p.status === "ready" || p.status === "error");
      let i = 0;
      let ok = 0;
      for (const p of targets) {
        patchPart(p.id, { status: "uploading", errorMsg: undefined });
        const order = baseOrder + i + 1;
        // Có nhãn phần → "<bộ> — <nhãn>". Không có nhãn → gửi title rỗng để backend lấy tên file gốc (bỏ đuôi).
        const partTitle = p.topic.trim() ? `${gtitle} — ${p.topic.trim()}` : "";
        // Notes/Code: gửi loại từng phần (Ghi chép/Code); loại khác bỏ trống.
        const partNoteKind: NoteKind | "" = isNote ? (p.noteKind ?? "lecture_note") : "";
        // Lớp 2: snapshot AI THÔ của phần này (nhãn đọc được) → metadata.autofill của phần.
        const partAutofill = p.label
          ? { topic: p.label.topic ?? null, subject_name: p.label.subject_name ?? null, title: p.label.title ?? null }
          : null;
        try {
          await uploadDocument(formData.courseId, uploadFacultyId, p.file, partTitle, null, null, docType, formData.description, "", "", p.topic.trim(), gid, order, partNoteKind, isNote && formData.asAlias, partAutofill);
          patchPart(p.id, { status: "done" });
          ok++;
        } catch (err) {
          patchPart(p.id, { status: "error", errorMsg: err instanceof Error ? err.message : "Tải lên thất bại" });
        }
        i++;
      }
      if (ok > 0) onUploaded?.(formData.courseId);
      if (ok === targets.length) {
        // Tham chiếu CẤP BỘ cho feedback (rate auto-fill môn/tên/tác giả/nguồn cấp bộ).
        lastSubmitRef.current = { kind: "group", id: gid, docType };
        setStatus("success");
        resetForm();
      }
      else { setStatus("idle"); if (ok === 0) setErrorMsg("Không tải lên được phần nào."); }
    } catch (err) {
      setStatus("error");
      setErrorMsg(err instanceof Error ? err.message : "Tạo bộ thất bại");
    }
  };

  // Đăng đường link (không có tệp): URL + tác giả tài liệu + loại con → 1 mục độc lập.
  const submitLink = async () => {
    const u = formData.url.trim();
    if (!(u.startsWith("http://") || u.startsWith("https://"))) {
      setErrorMsg("Đường link phải bắt đầu bằng http:// hoặc https://"); return;
    }
    // Nhận MỌI đường link: Drive (auto-fill drive_btl/self_compiled) hoặc ngoài Drive (loại "Khác").
    if (!formData.title.trim()) { setErrorMsg("Hãy nhập tiêu đề cho đường link."); return; }
    const lt = formData.linkType ?? "self_compiled"; // chưa nhận diện xong → mặc định tự tổng hợp
    // Hỏi feedback CHỈ khi auto-fill thực sự đã chạy (có snapshot AI), KHÔNG theo pill/loại link.
    // → đổi tay pill "Khác" sau khi đã auto-fill vẫn giữ feedback; pill non-"other" mà không auto-fill thì không hỏi.
    // Chụp TRƯỚC mọi nhánh vì resetForm sau khi đăng sẽ xoá linkAutofillRef.
    const didAutofill = linkAutofillRef.current != null;

    // Bài tập lớn (Drive) = 1 môn: đăng 1 bản ghi theo môn đã chọn ở ô "Tên môn học" (KHÔNG dùng checklist).
    if (lt === "drive_btl") {
      if (!formData.courseId) { setErrorMsg("Vui lòng chọn môn học từ danh sách gợi ý."); return; }
      if (facultyMissing) { setErrorMsg(FACULTY_MISSING_MSG); return; }
      setStatus("uploading");
      setErrorMsg("");
      resetFeedback();
      try {
        const res = await uploadLink(formData.courseId, uploadFacultyId, u, formData.title, formData.authors, lt, formData.description, undefined, undefined, linkAutofillRef.current, linkThumbnailRef.current);
        lastSubmitRef.current = didAutofill ? { kind: "document", id: res.id, docType: "link" } : null;
        setStatus("success");
        onUploaded?.(formData.courseId);
        resetForm();
      } catch (err) {
        setStatus("error");
        setErrorMsg(err instanceof Error ? err.message : "Đăng đường link thất bại");
      }
      return;
    }

    // Tài liệu tự thu thập: checklist — đăng theo các môn được tick.
    const targets = multiCourses.filter((c) => checkedCourseIds.has(c.id));
    if (targets.length === 0) {
      setErrorMsg(multiCourses.length === 0 ? "Hãy thêm ít nhất một môn để đăng." : "Hãy tick ít nhất một môn để đăng.");
      return;
    }
    if (facultyMissing) { setErrorMsg(FACULTY_MISSING_MSG); return; }
    setStatus("uploading");
    setErrorMsg("");
    resetFeedback();

    // 1 môn → đăng 1 bản ghi (ngữ nghĩa đơn môn, không gắn cờ đa môn).
    if (targets.length === 1) {
      try {
        const res = await uploadLink(targets[0].id, uploadFacultyId, u, formData.title, formData.authors, lt, formData.description, undefined, undefined, linkAutofillRef.current, linkThumbnailRef.current);
        // Chỉ hỏi feedback khi auto-fill đã chạy (có snapshot AI) — không dựa vào pill loại link.
        lastSubmitRef.current = didAutofill ? { kind: "document", id: res.id, docType: "link" } : null;
        setStatus("success");
        onUploaded?.(targets[0].id);
        resetForm();
      } catch (err) {
        setStatus("error");
        setErrorMsg(err instanceof Error ? err.message : "Đăng đường link thất bại");
      }
      return;
    }

    // ≥2 môn → đăng N bản ghi (mỗi môn 1 bản ghi cùng URL), kèm mã các môn anh em.
    let ok = 0;
    let firstCourseId = "";
    let firstDocId = ""; // id bản ghi thành công đầu — tham chiếu feedback (mọi bản ghi cùng 1 snapshot AI)
    for (const c of targets) {
      const others = targets.filter((x) => x.id !== c.id).map((x) => x.code); // mã các môn anh em
      try {
        const res = await uploadLink(c.id, uploadFacultyId, u, formData.title, formData.authors, lt, formData.description, true, others, linkAutofillRef.current, linkThumbnailRef.current);
        ok++;
        if (!firstCourseId) firstCourseId = c.id;
        if (!firstDocId) firstDocId = res.id;
      } catch { /* lỗi 1 môn không chặn các môn còn lại */ }
    }
    if (ok > 0) onUploaded?.(firstCourseId);
    if (ok === targets.length) {
      // Chỉ hỏi feedback khi auto-fill đã chạy (có snapshot AI) — không dựa vào pill loại link.
      lastSubmitRef.current = (firstDocId && didAutofill) ? { kind: "document", id: firstDocId, docType: "link" } : null;
      setStatus("success");
      resetForm();
    }
    else {
      setStatus("error");
      setErrorMsg(ok === 0 ? "Đăng đường link thất bại." : `Chỉ đăng được ${ok}/${targets.length} môn — thử lại các môn còn lại.`);
    }
  };

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (isLink) { await submitLink(); return; }           // tab Đường link: 1 mục độc lập, không tệp
    if (isGroup) { await submitBookSeries(); return; } // tab bộ (Giáo trình/Slides): luồng bộ nhiều phần
    if (!formData.file && examPages.length === 0) {
      setErrorMsg("Vui lòng chọn tệp tài liệu trước khi tải lên.");
      return;
    }
    if (!formData.courseId) {
      setErrorMsg("Vui lòng chọn môn học từ danh sách gợi ý.");
      return;
    }
    if (facultyMissing) {
      setErrorMsg(FACULTY_MISSING_MSG);
      return;
    }
    // Ba ô thông tin đề thi giờ là trường bắt buộc (khớp dấu sao đỏ trên nhãn). Kiểm theo thứ tự mắt
    // đọc form để lỗi luôn trỏ về ô cao nhất còn trống.
    //
    // 🚨 Năm học so với chuỗi rỗng, KHÔNG so với NAM_HOC_KHONG_RO: "Cũ hơn / không rõ" là một câu trả
    // lời hợp lệ, chỉ "— Chọn —" mới là chưa trả lời. Đề cũ hơn cửa sổ 5 năm của dropdown vẫn phải
    // đăng được — xem business_documentation.md, mục chốt 27/08/2026.
    if (!formData.academicYear) {
      setErrorMsg("Vui lòng chọn Năm học. Không nhớ năm thì chọn 'Cũ hơn / không rõ'.");
      return;
    }
    if (!formData.semester) {
      setErrorMsg("Vui lòng chọn Học kỳ.");
      return;
    }
    if (!formData.examType) {
      setErrorMsg("Vui lòng chọn Loại đề.");
      return;
    }
    if (!formData.title.trim()) {
      setErrorMsg("Vui lòng nhập Tiêu đề tài liệu.");
      return;
    }
    setStatus("uploading");
    setErrorMsg("");
    resetFeedback();

    // Dựng lại nhãn từ form để lưu đúng giá trị người dùng đã chỉnh (giữ confidence gốc).
    const num = (s: string) => (s.trim() ? Number(s) : null);
    const hasAnyMeta =
      formData.studentTrack || formData.academicYear || formData.semester ||
      formData.examType || formData.examCode || formData.durationMin;
    const payload: ExamLabel | null =
      label || hasAnyMeta
        ? {
            subject_name: selectedCourse?.name ?? label?.subject_name ?? null,
            // course_code / credits suy từ môn đã chọn (không còn ô nhập trên form)
            course_code: selectedCourse?.code ?? label?.course_code ?? null,
            academic_year: namHocGuiLen(formData.academicYear),
            semester: formData.semester || null,
            exam_type: formData.examType || null,
            credits: selectedCourse?.credits ?? label?.credits ?? null,
            exam_code: formData.examCode || null,
            duration_min: num(formData.durationMin),
            student_track: formData.studentTrack || null,
            confidence: label?.confidence ?? 1.0,
          }
        : null;

    try {
      // Đề camera: ≥2 trang → ghép PDF; 1 trang → tải thẳng ảnh; còn lại → tệp lẻ đã chọn.
      const file =
        examPages.length >= 2 ? await imagesToPdf(examPages, formData.title || "de-thi")
          : examPages.length === 1 ? examPages[0]
            : formData.file!;
      // label = Gemini thô (lớp OCR); payload = giá trị cuối (đã có thể sửa)
      const res = await uploadDocument(formData.courseId, uploadFacultyId, file, formData.title, label, payload, "exam", formData.description);
      lastSubmitRef.current = { kind: "document", id: res.id, docType: "exam" };
      setStatus("success");
      onUploaded?.(formData.courseId); // lấy courseId trước khi reset
      resetForm();                     // sẵn sàng cho file kế tiếp; banner xanh vẫn hiện
    } catch (err) {
      setStatus("error");
      setErrorMsg(err instanceof Error ? err.message : "Upload thất bại");
    }
  };

  // Chọn khoa — chỉ khi có ≥ 2 khoa để chọn (kho của môn, cộng khoa của môn sinh đôi); xếp theo thứ tự khoa ở thanh
  // bên. Trông như dòng "Khoa: X" thường kèm mũi tên; <select> thật phủ trong suốt lên cả dòng: bấm mở danh sách gốc
  // của trình duyệt, và luật 16px của màn cảm ứng (theme.css) chỉ áp vào ô vô hình, chữ hiện ra vẫn cỡ xs.
  const uploadFacultyName = categories.find((cat) => cat.id === uploadFacultyId)?.name ?? null;
  const facultySelect = facultyOptions.length >= 2 && (
    <div
      className="relative mt-1.5 flex w-fit items-center gap-1 text-xs text-gray-400 hover:text-[#0056b3] focus-within:text-[#0056b3] transition-colors"
      title={facultyOptions.length > facultyChoices.length
        ? "Môn cùng tên có ở nhiều khoa — chọn khoa khác sẽ đổi sang môn của khoa đó."
        : "Mỗi khoa một kho tài liệu riêng — tài liệu chỉ hiện ở trang môn của khoa được chọn."}
    >
      <span>Khoa: {uploadFacultyName ?? <span className="text-red-500">chọn khoa</span>}</span>
      <ChevronDown size={12} aria-hidden="true" />
      <select
        value={uploadFacultyId ?? ""}
        onChange={(e) => pickFaculty(e.target.value)}
        aria-label="Khoa đăng tài liệu"
        className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
      >
        <option value="" disabled>— Chọn khoa —</option>
        {categories.filter((cat) => facultyOptions.includes(cat.id)).map((cat) => (
          <option key={cat.id} value={cat.id}>{cat.name}</option>
        ))}
      </select>
    </div>
  );

  if (mode === "batch") {
    return (
      <BatchUploadQueue
        files={batchFiles}
        exams={batchExams.length ? batchExams : undefined}
        courses={courses}
        categories={categories}
        defaultCourseId={defaultCourseId}
        userFacultyId={user.facultyId}
        contextFacultyId={contextFacultyId}
        onClose={onClose}
        onUploaded={onUploaded}
        onConvertToGroup={(files, target) => { setMode("single"); selectDocType(target, files); }}
      />
    );
  }

  return (
    <>
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-[60] p-4" onClick={onClose}>
      <div className="bg-white rounded-lg shadow-xl max-w-2xl w-full max-h-[90vh] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
        {/* Header */}
        <div className="sticky top-0 z-20 bg-white border-b border-gray-200 px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div
              className="w-10 h-10 rounded flex items-center justify-center"
              style={{ backgroundColor: "#0056b3" + "12" }}
            >
              <FileText size={20} style={{ color: "#0056b3" }} />
            </div>
            <div>
              <h2 className="text-gray-900">Thêm tài liệu mới</h2>
              <p className="text-xs text-gray-500 mt-0.5">
                Chia sẻ tài liệu với cộng đồng sinh viên
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-2 rounded hover:bg-gray-100 text-gray-500 transition-colors"
          >
            <X size={20} />
          </button>
        </div>

        {/* Form */}
        <form onSubmit={handleSubmit} className="p-6 space-y-5">
          {/* Loại tài liệu (chọn TRƯỚC — quyết định loại label + bố cục form bên dưới) */}
          <div>
            <label className="block text-sm text-gray-700 mb-2">Loại tài liệu</label>
            {/* Tab gạch chân: chữ đen, đường xanh trượt mượt sang option đang chọn */}
            <div className="relative inline-flex gap-8">
              {DOC_TYPE_OPTIONS.map((opt) => {
                const active = docType === opt.value;
                return (
                  <button
                    key={opt.value}
                    ref={(el) => { docTypeTabs.current[opt.value] = el; }}
                    type="button"
                    onClick={() => selectDocType(opt.value)}
                    className={`pb-2 text-sm transition-colors ${
                      active ? "text-gray-900" : "text-gray-400 hover:text-gray-600"
                    }`}
                  >
                    {opt.label}
                  </button>
                );
              })}
              <span
                className="absolute bottom-0 h-0.5 rounded-full transition-all duration-300 ease-out"
                style={{ left: docTypeUnderline.left, width: docTypeUnderline.width, backgroundColor: "#0056b3" }}
              />
            </div>
          </div>

          {/* Đường link: dán URL Drive (thay cho khối tải tệp) + 2 pill loại. Auto-fill chạy tự động (debounce/paste):
              đọc cây Drive → tự suy loại (CÓ báo cáo = BTL, KHÔNG = tự tổng hợp). Pill vẫn bấm đổi tay được. */}
          {isLink && (
          <div>
            <label className="block text-sm text-gray-700 mb-2">
              Đường link<span className="text-red-500 ml-1">*</span>
            </label>
            <input
              type="url"
              value={formData.url}
              onChange={(e) => {
                const v = e.target.value;
                setFormData({ ...formData, url: v, linkType: null }); // loại sẽ tự nhận sau khi đọc nội dung
                linkInspectedRef.current = { url: v.trim(), done: false };
                clearMultiCourses();
                if (linkStatus !== "idle") setLinkStatus("idle");
              }}
              onPaste={() => { linkPasteRef.current = true; }}
              placeholder="Dán đường link…"
              className="w-full px-3.5 py-2.5 border border-gray-200 rounded text-sm text-gray-700 placeholder:text-gray-400 focus:outline-none focus:border-[#0056b3] transition-colors"
            />
            {/* 3 pill loại link — luôn hiện cả ba. Đang phân tích → pulse "đang tự chọn" (vẫn bấm override được).
                BTL = xanh dương, Tự tổng hợp = xanh ngọc (teal), Khác = xám (slate, link ngoài Drive). */}
            <div className={`flex gap-1 mt-2 ${linkStatus === "analyzing" ? "animate-pulse" : ""}`}>
              {LINK_TYPE_CHOICES.map((t) => {
                const active = formData.linkType === t;
                return (
                  <button
                    key={t}
                    type="button"
                    onClick={() => selectLinkType(t)}
                    title="Bấm để đổi loại nếu nhận diện chưa đúng"
                    className={`px-2 py-0.5 rounded-full text-[11px] whitespace-nowrap border transition-colors ${
                      active ? "text-white border-transparent" : "text-gray-500 border-gray-200 hover:border-[#0056b3]/40"
                    }`}
                    style={active ? { backgroundColor: t === "self_compiled" ? "#0d9488" : t === "other" ? "#64748b" : "#0056b3" } : {}}
                  >
                    {LINK_TYPE_LABELS[t]}
                  </button>
                );
              })}
            </div>
            {/* Bước auto-fill (đổi mượt) khi đang phân tích; Gemini 503 → đếm ngược; còn lại hiện kết quả/lỗi như cũ. */}
            {linkStatus === "analyzing" ? (
              linkRetry ? <CountdownLine key={linkRetry.at} seconds={linkRetry.seconds} /> : <StepLine text={linkStep} />
            ) : (
              <div className="flex items-center gap-2 mt-2">
                {linkStatus === "idle" && (
                  <span className="flex items-center gap-1 text-xs" style={{ color: "#0056b3" }}>
                    <Sparkles size={12} /> Vibe Contributing - One click is all you need.
                  </span>
                )}
                {linkStatus === "done" && (
                  multiCourses.length >= 2 ? (
                    <span className="flex items-center gap-1 text-xs" style={{ color: "#7c3aed" }}>
                      <Sparkles size={12} /> Phát hiện nhiều môn — tick các môn để đăng đồng thời.
                    </span>
                  ) : (
                    <span className="flex items-center gap-1 text-xs text-green-700">
                      <Sparkles size={12} /> Đã gợi ý — kiểm tra lại trước khi đăng.
                    </span>
                  )
                )}
                {linkStatus === "no_course" && (
                  <span className="flex items-center gap-1 text-xs text-amber-600">
                    <AlertCircle size={12} /> Chưa đoán được môn — bạn chọn môn giúp nhé.
                  </span>
                )}
                {linkStatus === "other" && (
                  <span className="flex items-center gap-1 text-xs" style={{ color: "#64748b" }}>
                    <Link2 size={12} /> Link ngoài Drive — kiểm tra tiêu đề, chọn môn rồi đăng.
                  </span>
                )}
                {linkStatus === "failed" && (
                  <span className="flex items-center gap-1 text-xs text-gray-400">
                    <AlertCircle size={12} /> Chưa đọc được tự động (cần link public).
                  </span>
                )}
              </div>
            )}
            {linkOverload && <OverloadNote />}
          </div>
          )}

          {/* File Upload (thả tệp để tự điền các trường bên dưới) */}
          {!isLink && (
          <div>
            <label className="block text-sm text-gray-700 mb-2">
              Tệp tài liệu<span className="text-red-500 ml-1">*</span>
            </label>
            <div
              onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
              onDragLeave={() => setDragOver(false)}
              onDrop={handleDrop}
              className={`border-2 border-dashed rounded p-6 text-center transition-colors ${
                dragOver ? "border-[#0056b3] bg-[#0056b3]/5" : "border-gray-200 hover:border-[#0056b3]/40"
              }`}
            >
              <input
                type="file"
                multiple
                onChange={handleFileChange}
                accept={(isGroup ? groupExts(docType) : EXAM_EXTS).join(",")}
                className="hidden"
                id="file-upload"
              />
              <label
                htmlFor="file-upload"
                className="cursor-pointer flex flex-col items-center gap-2"
              >
                <div
                  className="w-12 h-12 rounded-full flex items-center justify-center"
                  style={{ backgroundColor: "#0056b3" + "12" }}
                >
                  <Upload size={20} style={{ color: "#0056b3" }} />
                </div>
                <div>
                  <p className="text-sm text-gray-700">
                    {isGroup ? (
                      parts.length > 0
                        ? <span style={{ color: "#0056b3" }}>{parts.length} phần — kéo thả thêm để bổ sung</span>
                        : <><span style={{ color: "#0056b3" }}>Chọn tệp</span> — mỗi tệp là một phần (chương/bài)</>
                    ) : examPages.length > 0 ? (
                      <span style={{ color: "#0056b3" }}>Tài liệu đã quét — {examPages.length} trang</span>
                    ) : formData.file ? (
                      <span style={{ color: "#0056b3" }}>{formData.file.name}</span>
                    ) : (
                      <>
                        <span style={{ color: "#0056b3" }}>Chọn tệp</span> hoặc kéo thả vào đây
                      </>
                    )}
                  </p>
                  <p className="text-xs text-gray-400 mt-1">{isGroup ? groupExtsLabel(docType) : EXAM_EXTS_LABEL}</p>
                </div>
              </label>
            </div>

            {/* Danh sách phần của bộ (tab Giáo trình/Slides): file + nhãn phần + sắp thứ tự */}
            {isGroup && parts.length > 0 && (
              <div className="mt-3 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs text-gray-500">{parts.length} phần</span>
                  {/* "Sắp theo số chương" chỉ hợp với Giáo trình/Slides; Notes/Code không có số chương → ẩn. */}
                  {!isNote && (
                    <button
                      type="button"
                      onClick={sortPartsBySeq}
                      disabled={parts.length < 2}
                      className="flex items-center gap-1 text-xs text-gray-500 hover:text-[#0056b3] disabled:opacity-40"
                    >
                      <ArrowDownAZ size={13} /> Sắp theo số chương
                    </button>
                  )}
                </div>
                {/* Banner "chuyển tab": CHỈ khi toàn bộ phần (bỏ null) đồng thuận cùng 1 loại khác tab hiện tại. */}
                {groupBannerVisible && groupDocTypeGuess && (() => {
                  const parts = docTypeSwitchParts(groupDocTypeGuess, DOC_TYPE_TAB_LABEL[groupDocTypeGuess], activeParts.length);
                  return (
                    <p className="text-xs text-gray-600">
                      {parts.prefix}
                      <button
                        type="button"
                        onClick={() => (groupTargetIsExamBatch ? escalateGroupToBatchExam() : selectDocType(groupDocTypeGuess))}
                        className="text-xs text-blue-600 underline underline-offset-2 font-medium hover:text-blue-800"
                      >
                        {parts.linkText}
                      </button>
                      {parts.suffix}
                    </p>
                  );
                })()}
                {parts.map((p, idx) => (
                  <div key={p.id} className={`flex items-center gap-2 border rounded p-2 ${p.status === "error" ? "border-red-300 bg-red-50/40" : "border-gray-200"}`}>
                    <div className="flex flex-col">
                      <button type="button" onClick={() => movePart(idx, -1)} disabled={idx === 0}
                        className="text-gray-400 hover:text-[#0056b3] disabled:opacity-30" aria-label="Lên"><ChevronUp size={14} /></button>
                      <button type="button" onClick={() => movePart(idx, 1)} disabled={idx === parts.length - 1}
                        className="text-gray-400 hover:text-[#0056b3] disabled:opacity-30" aria-label="Xuống"><ChevronDown size={14} /></button>
                    </div>
                    <span className="text-xs text-gray-400 w-4 text-center flex-shrink-0">{idx + 1}</span>
                    <div className="flex-1 min-w-0">
                      <p className="text-xs text-gray-600 truncate" title={p.file.name}>{p.file.name}</p>
                      {p.status === "analyzing" ? (
                        p.retry ? (
                          // Gemini 503 → đếm ngược sống rồi tự thử lại (đồng bộ với backend).
                          <CountdownLine key={p.retry.at} seconds={p.retry.seconds} />
                        ) : (
                          <span className="text-xs text-[#0056b3] flex items-center gap-1">
                            <Loader2 size={11} className="animate-spin flex-shrink-0" />
                            {/* Bước thật của phần (stream); đổi mượt nhờ key đổi → remount, animation enter chạy lại. */}
                            <span key={p.step ?? ""} className="animate-in fade-in slide-in-from-bottom-1 duration-300">{p.step || "Đang phân tích…"}</span>
                          </span>
                        )
                      ) : (
                        <input
                          type="text"
                          value={p.topic}
                          onChange={(e) => patchPart(p.id, { topic: e.target.value })}
                          placeholder="VD: Bài 3: Đơn hình, ... (có thể để trống nếu tên file đã rõ ràng)"
                          className="mt-0.5 w-full px-2 py-1 border border-gray-200 rounded text-xs text-gray-700 placeholder:text-gray-400 focus:outline-none focus:border-[#0056b3]"
                        />
                      )}
                      {/* Cảnh báo lẻ: dự đoán của RIÊNG phần này lệch tab hiện tại, nhưng cả bộ KHÔNG đồng
                          thuận (nếu đồng thuận thì đã lên banner tổng ở trên, không lặp lại ở đây). */}
                      {p.status !== "analyzing" && p.label?.predicted_doc_type && p.label.predicted_doc_type !== docType && !groupDocTypeGuess && (
                        <p className="text-xs text-amber-600 mt-0.5 flex items-center gap-1">
                          <AlertCircle size={11} className="flex-shrink-0" />
                          {docTypeWarningLine(p.label.predicted_doc_type)}
                        </p>
                      )}
                      {p.overload && <OverloadNote />}
                      {/* Notes/Code: chọn loại RIÊNG cho từng phần (mặc định theo "Loại" của bộ) — một bộ trộn được cả hai. */}
                      {isNote && (
                        <div className="mt-1 flex gap-1">
                          {NOTE_KIND_OPTIONS.map((opt) => {
                            const active = (p.noteKind ?? "lecture_note") === opt.value;
                            return (
                              <button
                                key={opt.value}
                                type="button"
                                onClick={() => patchPart(p.id, { noteKind: opt.value })}
                                className={`px-2 py-0.5 rounded-full text-[11px] border transition-colors ${
                                  active ? "text-white border-transparent" : "text-gray-500 border-gray-200 hover:border-[#0056b3]/40"
                                }`}
                                style={active ? { backgroundColor: opt.value === "practice_code" ? "#0d9488" : "#0056b3" } : {}}
                              >
                                {opt.label}
                              </button>
                            );
                          })}
                        </div>
                      )}
                      {p.status === "error" && <p className="text-xs text-red-600 mt-0.5 truncate">{p.errorMsg}</p>}
                    </div>
                    {p.status === "done" ? (
                      <CheckCircle size={14} className="text-green-600 flex-shrink-0" />
                    ) : p.status === "uploading" ? (
                      <Loader2 size={14} className="animate-spin text-[#0056b3] flex-shrink-0" />
                    ) : (
                      <button type="button" onClick={() => removePart(p.id)} className="p-1 text-gray-400 hover:text-red-500 flex-shrink-0" aria-label="Bỏ phần"><X size={14} /></button>
                    )}
                  </div>
                ))}
              </div>
            )}

            {/* Lối vào camera — cả đề thi lẫn giáo trình (giáo trình: các trang quét = 1 phần) */}
            <button
              type="button"
              onClick={() => setCameraOpen(true)}
              className="mt-2 w-full flex items-center justify-center gap-2 px-4 py-2 rounded border border-[#0056b3]/30 text-sm text-[#0056b3] hover:bg-[#0056b3]/5 transition-colors"
            >
              <Camera size={15} />
              Quét tài liệu bằng camera
            </button>

            {/* Câu mời đóng góp (idle) — đề thi: chưa có tệp; giáo trình: chưa có phần nào */}
            {/* Banner trạng thái auto-detect — chỉ cho đề thi; giáo trình hiển thị trạng thái từng phần */}
            {(isExam ? labelStatus === "idle" : parts.length === 0) && (
              <div className="flex items-center gap-2 mt-2 text-xs" style={{ color: "#0056b3" }}>
                <Sparkles size={13} className="flex-shrink-0" />
                Vibe Contributing - One click is all you need.
              </div>
            )}
            {isExam && labelStatus === "analyzing" && (
              examRetry ? <CountdownLine key={examRetry.at} seconds={examRetry.seconds} /> : <StepLine text={examStep} />
            )}
            {isExam && examOverload && <OverloadNote />}
            {isExam && labelStatus === "done" && (
              <div className="flex items-center gap-2 mt-2 text-xs text-green-700">
                <Sparkles size={13} className="flex-shrink-0" />
                Đã tự động điền thông tin từ tài liệu — hãy kiểm tra lại trước khi tải lên.
              </div>
            )}
            {isExam && labelStatus === "no_course" && (
              <div className="flex items-center gap-2 mt-2 text-xs text-amber-600">
                <AlertCircle size={13} className="flex-shrink-0" />
                Chưa xác định được môn học từ đề thi — bạn vui lòng chọn môn và điền thông tin nhé.
              </div>
            )}
            {isExam && labelStatus === "failed" && !examOverload && (
              <div className="flex items-center gap-2 mt-2 text-xs text-gray-400">
                <AlertCircle size={13} className="flex-shrink-0" />
                Không nhận diện được tự động, vui lòng điền thủ công.
              </div>
            )}
            {isExam && labelStatus === "rate_limited" && (
              <div className="flex items-center gap-2 mt-2 text-xs text-amber-600">
                <AlertCircle size={13} className="flex-shrink-0" />
                Đã đạt giới hạn trích xuất thông tin tự động trong ngày — bạn vui lòng điền thông tin thủ công nhé.
              </div>
            )}
            {/* Banner "chuyển tab": chỉ 1 tài liệu ở tab Đề thi → tự động "đồng thuận" (N=1). */}
            {examDocTypeGuess && (() => {
              const parts = docTypeSwitchParts(examDocTypeGuess, DOC_TYPE_TAB_LABEL[examDocTypeGuess], 1);
              return (
                <p className="mt-2 text-xs text-gray-600">
                  {parts.prefix}
                  <button
                    type="button"
                    onClick={() => acceptDocTypeSuggestion(examDocTypeGuess)}
                    className="text-xs text-blue-600 underline underline-offset-2 font-medium hover:text-blue-800"
                  >
                    {parts.linkText}
                  </button>
                  {parts.suffix}
                </p>
              );
            })()}

            {/* Trạng thái đoán môn cho bộ (giáo trình/slides) — chạy một lần sau khi các phần đọc nhãn xong.
                Notes/Code không auto-label nên không hiện các trạng thái này. */}
            {isAutoLabeled && parts.length > 0 && bookCourseStatus === "analyzing" && <StepLine text={bookStep} />}
            {isAutoLabeled && parts.length > 0 && bookCourseStatus === "done" && courseShortlist.length > 0 && (
              <div className="flex items-center gap-2 mt-2 text-xs text-green-700">
                <Sparkles size={13} className="flex-shrink-0" />
                Đã gợi ý môn học từ nội dung — bấm ô Tên môn học để chọn.
              </div>
            )}
            {isAutoLabeled && parts.length > 0 && bookCourseStatus === "no_course" && (
              <div className="flex items-center gap-2 mt-2 text-xs text-amber-600">
                <AlertCircle size={13} className="flex-shrink-0" />
                Chưa đoán được môn học từ nội dung — bạn vui lòng chọn môn nhé.
              </div>
            )}

          </div>
          )}

          {/* Tab Đường link — TÀI LIỆU TỰ THU THẬP: ô chọn môn là checklist (môn đoán tick sẵn, ô "Thêm môn
              khác…" bổ sung; đăng N bản ghi). BÀI TẬP LỚN (drive_btl) & các tab tệp: ô chọn 1 môn "Tên môn học". */}
          {isLink && formData.linkType !== "drive_btl" ? (
          <div>
            <label className="block text-sm text-gray-700 mb-2">
              Các môn của tài liệu<span className="text-red-500 ml-1">*</span>
              {multiCourses.filter((c) => checkedCourseIds.has(c.id)).length > 0 && (
                <span className="text-xs text-gray-400 ml-2">{multiCourses.filter((c) => checkedCourseIds.has(c.id)).length} môn — đường link này sẽ đăng vào các môn được tick</span>
              )}
            </label>
            {/* >10 môn → giới hạn chiều cao + cuộn để khỏi chiếm hết modal (pr-1 chừa chỗ thanh cuộn). */}
            <div className={`space-y-1.5${multiCourses.length > 10 ? " max-h-80 overflow-y-auto pr-1" : ""}`}>
              {multiCourses.map((c) => {
                const checked = checkedCourseIds.has(c.id);
                return (
                  <label key={c.id} className="flex items-center gap-2 px-3 py-2 border border-gray-200 rounded cursor-pointer hover:border-[#0056b3]/40 transition-colors">
                    <input type="checkbox" checked={checked} onChange={() => toggleCheckedCourse(c.id)} className="accent-[#0056b3]" />
                    <span className="text-sm text-gray-700">{c.name} <span className="text-gray-400">({c.code})</span>{twinSuffix(c)}</span>
                  </label>
                );
              })}
            </div>
            {/* Thêm môn thủ công vào checklist */}
            <div className="relative mt-2">
              <input
                type="text"
                value={multiAddQuery}
                onChange={(e) => setMultiAddQuery(e.target.value)}
                placeholder={multiCourses.length === 0 ? "Nhập tên môn học…" : "Thêm môn khác…"}
                autoComplete="off"
                className="w-full px-3.5 py-2 border border-gray-200 rounded text-sm text-gray-700 placeholder:text-gray-400 focus:outline-none focus:border-[#0056b3] transition-colors"
              />
              {multiAddMatches.length > 0 && (
                <ul className="absolute z-10 left-0 right-0 mt-1 bg-white border border-gray-200 rounded shadow-lg max-h-60 overflow-y-auto">
                  {multiAddMatches.map((c) => (
                    <li key={c.id}>
                      <button
                        type="button"
                        onMouseDown={(e) => { e.preventDefault(); addMultiCourse(c); }}
                        className="w-full text-left px-3.5 py-2 text-sm text-gray-700 hover:bg-[#0056b3]/10 hover:text-[#0056b3] transition-colors"
                      >
                        {c.name} <span className="text-gray-400">({c.code})</span>{twinSuffix(c)}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
            {/* Thư mục cấp 1 CHƯA khớp môn nào (bí danh ngữ nghĩa / rác): chữ xám, mỗi dòng 1 thư mục, bấm mở Drive. */}
            {unmatchedFolders.length > 0 && (
              <div className="mt-2 text-xs text-gray-400">
                <div className="mb-1">Thư mục chưa khớp môn:</div>
                {unmatchedFolders.map((f) => (
                  <div key={f.id || f.name} className="truncate">
                    {f.id ? (
                      <a href={`https://drive.google.com/drive/folders/${f.id}`} target="_blank" rel="noopener noreferrer"
                         className="hover:text-[#0056b3] hover:underline">{f.name}</a>
                    ) : f.name}
                  </div>
                ))}
              </div>
            )}
            {facultySelect}
          </div>
          ) : (
          /* Course (autocomplete) */
          <div className="relative">
            <label className="block text-sm text-gray-700 mb-2">
              Tên môn học<span className="text-red-500 ml-1">*</span>
            </label>
            <input
              ref={courseInputRef}
              type="text"
              value={courseQuery}
              onChange={(e) => {
                setCourseQuery(e.target.value);
                setShowSuggestions(true);
                if (formData.courseId) setFormData((prev) => ({ ...prev, courseId: "" }));
              }}
              onFocus={() => setShowSuggestions(true)}
              onBlur={() => setTimeout(() => setShowSuggestions(false), 120)}
              placeholder="Gõ tên môn, ví dụ: giải tích 1"
              autoComplete="off"
              className="w-full px-3.5 py-2.5 border border-gray-200 rounded text-sm text-gray-700 placeholder:text-gray-400 focus:outline-none focus:border-[#0056b3] transition-colors"
            />
            {showSuggestions && (showAiList ? courseShortlist.length > 0 : courseMatches.length > 0) && (
              <ul className="absolute z-10 left-0 right-0 mt-1 bg-white border border-gray-200 rounded shadow-lg max-h-60 overflow-y-auto">
                {showAiList
                  ? courseShortlist.map((course) => (
                      <li key={course.id}>
                        <button
                          type="button"
                          onMouseDown={(e) => { e.preventDefault(); selectCourse(course); }}
                          className="w-full text-left px-3.5 py-2 text-sm text-gray-700 hover:bg-[#0056b3]/10 hover:text-[#0056b3] transition-colors"
                        >
                          {course.name} <span className="text-gray-400">({course.code})</span>{twinSuffix(course)}
                        </button>
                      </li>
                    ))
                  : courseMatches.map((c) => (
                      <li key={c.id}>
                        <button
                          type="button"
                          onMouseDown={(e) => { e.preventDefault(); selectCourse(c); }}
                          className="w-full text-left px-3.5 py-2 text-sm text-gray-700 hover:bg-[#0056b3]/10 hover:text-[#0056b3] transition-colors"
                        >
                          {c.name} <span className="text-gray-400">({c.code})</span>{twinSuffix(c)}
                        </button>
                      </li>
                    ))}
              </ul>
            )}
            {facultySelect || (facultyName && (
              <p className="text-xs text-gray-400 mt-1.5">Khoa: {facultyName}</p>
            ))}
          </div>
          )}

          {/* Thông tin đề thi (Gemini tự điền — có thể chỉnh) — chỉ áp dụng cho đề thi */}
          {isExam && (
          <div>
            <label className="block text-sm text-gray-700 mb-2">Thông tin đề thi</label>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-xs text-gray-500 mb-1.5">Năm học<span className="text-red-500 ml-1">*</span></label>
                {examOptions ? (
                  <select
                    value={formData.academicYear}
                    /* Đổi năm → xoá kỳ đang chọn nếu kỳ đó không thuộc năm mới (vd đang 'Học kỳ hè' của
                       năm cũ rồi đổi sang năm hiện tại mới tới Học kỳ I) — tránh để lại giá trị mà
                       backend sẽ từ chối trong khi ô vẫn trông như đã điền đúng.
                       Fallback PHẢI khớp `semesterOptions` ở trên: năm không có trong bảng tra (rỗng
                       hoặc "cũ hơn / không rõ") thì mọi kỳ đều hợp lệ. Dùng `?? []` ở đây là chọn
                       "Cũ hơn / không rõ" lại xoá trắng học kỳ vừa chọn — mà học kỳ nay bắt buộc. */
                    onChange={(e) => {
                      const nam = e.target.value;
                      const kyHopLe = examOptions.semesters_by_year[nam] ?? [...SEMESTERS];
                      rebuildTitle({
                        academicYear: nam,
                        ...(formData.semester && !kyHopLe.includes(formData.semester) ? { semester: "" } : {}),
                      });
                    }}
                    className="w-full px-3.5 py-2.5 border border-gray-200 rounded text-sm text-gray-700 bg-white focus:outline-none focus:border-[#0056b3] transition-colors"
                  >
                    <option value="">— Chọn —</option>
                    {examOptions.academic_years.map((y) => <option key={y} value={y}>{y}</option>)}
                    <option value={NAM_HOC_KHONG_RO}>Cũ hơn / không rõ</option>
                  </select>
                ) : (
                  /* Chưa nạp xong options (hoặc API lỗi) → input tự do như trước, không chặn người dùng. */
                  <input
                    type="text"
                    value={formData.academicYear}
                    onChange={(e) => setFormData({ ...formData, academicYear: e.target.value })}
                    onBlur={() => rebuildTitle({})}
                    placeholder="VD: 2023-2024"
                    className="w-full px-3.5 py-2.5 border border-gray-200 rounded text-sm text-gray-700 placeholder:text-gray-400 focus:outline-none focus:border-[#0056b3] transition-colors"
                  />
                )}
              </div>
              <div>
                <label className="block text-xs text-gray-500 mb-1.5">Học kỳ<span className="text-red-500 ml-1">*</span></label>
                <select
                  value={formData.semester}
                  onChange={(e) => rebuildTitle({ semester: e.target.value })}
                  className="w-full px-3.5 py-2.5 border border-gray-200 rounded text-sm text-gray-700 bg-white focus:outline-none focus:border-[#0056b3] transition-colors"
                >
                  <option value="">— Chọn —</option>
                  {semesterOptions.map((s) => <option key={s} value={s}>{s}</option>)}
                  {formData.semester && !semesterOptions.includes(formData.semester) && (
                    <option value={formData.semester}>{formData.semester}</option>
                  )}
                </select>
              </div>
              <div>
                <label className="block text-xs text-gray-500 mb-1.5">Loại đề<span className="text-red-500 ml-1">*</span></label>
                <select
                  value={formData.examType}
                  onChange={(e) => rebuildTitle({ examType: e.target.value })}
                  className="w-full px-3.5 py-2.5 border border-gray-200 rounded text-sm text-gray-700 bg-white focus:outline-none focus:border-[#0056b3] transition-colors"
                >
                  <option value="">— Chọn —</option>
                  {(examOptions?.exam_types ?? [...EXAM_TYPES]).map((t) => <option key={t} value={t}>{t}</option>)}
                  {formData.examType && !(examOptions?.exam_types ?? [...EXAM_TYPES]).includes(formData.examType) && (
                    <option value={formData.examType}>{formData.examType}</option>
                  )}
                </select>
              </div>
              <div>
                <label className="block text-xs text-gray-500 mb-1.5">Đề số</label>
                <input
                  type="text"
                  value={formData.examCode}
                  onChange={(e) => setFormData({ ...formData, examCode: e.target.value })}
                  placeholder="VD: 1"
                  className="w-full px-3.5 py-2.5 border border-gray-200 rounded text-sm text-gray-700 placeholder:text-gray-400 focus:outline-none focus:border-[#0056b3] transition-colors"
                />
              </div>
              <div>
                <label className="block text-xs text-gray-500 mb-1.5">Dành cho sinh viên hệ</label>
                <input
                  type="text"
                  value={formData.studentTrack}
                  onChange={(e) => setFormData({ ...formData, studentTrack: e.target.value })}
                  placeholder="VD: Chuẩn, CLC, KTKT"
                  className="w-full px-3.5 py-2.5 border border-gray-200 rounded text-sm text-gray-700 placeholder:text-gray-400 focus:outline-none focus:border-[#0056b3] transition-colors"
                />
              </div>
              <div>
                <label className="block text-xs text-gray-500 mb-1.5">Thời gian làm bài (phút)</label>
                <input
                  type="number"
                  value={formData.durationMin}
                  onChange={(e) => setFormData({ ...formData, durationMin: e.target.value })}
                  placeholder="VD: 90"
                  className="w-full px-3.5 py-2.5 border border-gray-200 rounded text-sm text-gray-700 placeholder:text-gray-400 focus:outline-none focus:border-[#0056b3] transition-colors"
                />
              </div>
            </div>
          </div>
          )}

          {/* Thông tin bộ (AI tự điền — có thể chỉnh) — chỉ cho bộ (Giáo trình/Slides) */}
          {isGroup && (
          <div>
            <label className="block text-sm text-gray-700 mb-2">Thông tin bộ {groupNoun.toLowerCase()}</label>
            {/* Tạo bộ mới / Thêm vào bộ đã có */}
            <div className="flex items-center gap-3.5 text-[11px] text-gray-700 mb-3">
              <label className="flex items-center gap-1 text-xs font-normal cursor-pointer">
                <input type="radio" className="h-3 w-3 accent-[#0056b3]" checked={groupMode === "new"} onChange={() => { groupTouchedRef.current.add(docType); setGroupMode("new"); setExistingGroupId(""); }} />
                Tạo bộ mới
              </label>
              <label className={`flex items-center gap-1 text-xs font-normal ${bookGroups.length === 0 ? "opacity-50" : "cursor-pointer"}`}>
                <input type="radio" className="h-3 w-3 accent-[#0056b3]" checked={groupMode === "existing"} disabled={bookGroups.length === 0} onChange={() => { groupTouchedRef.current.add(docType); setGroupMode("existing"); }} />
                Thêm vào bộ đã có {bookGroups.length === 0 && <span className="text-gray-400">(Chưa có bộ {groupNoun.toLowerCase()} nào)</span>}
              </label>
            </div>

            {groupMode === "existing" ? (
              <div>
                <label className="block text-xs text-gray-500 mb-1.5">Chọn bộ</label>
                <select
                  value={existingGroupId}
                  onChange={(e) => selectExistingGroup(e.target.value)}
                  className="w-full px-3.5 py-2.5 border border-gray-200 rounded text-sm text-gray-700 bg-white focus:outline-none focus:border-[#0056b3] transition-colors"
                >
                  <option value="">— Chọn bộ —</option>
                  {bookGroups.map((g) => <option key={g.id} value={g.id}>{g.title} ({g.part_count} phần){g.created_by_name ? ` -- do ${g.created_by_name} góp` : ""}</option>)}
                </select>
              </div>
            ) : (
              <div className="space-y-4">
                <div>
                  <label className="block text-xs text-gray-500 mb-1.5">Tên bộ<span className="text-red-500 ml-1">*</span></label>
                  <input
                    type="text"
                    value={formData.title}
                    onChange={(e) => setFormData({ ...formData, title: e.target.value, titleDirty: true })}
                    placeholder={isNote ? "VD: Ghi chép & code môn Lập trình" : `VD: ${groupNoun} Đại số tuyến tính`}
                    className="w-full px-3.5 py-2.5 border border-gray-200 rounded text-sm text-gray-700 placeholder:text-gray-400 focus:outline-none focus:border-[#0056b3] transition-colors"
                  />
                </div>
                <div className="grid grid-cols-2 gap-4">
                  {isNote ? (
                    <div>
                      {/* Notes/Code là tài liệu của chính người đăng → mặc định hiện tên thật (mờ, không sửa).
                          Tích "Bí danh" để gõ bí danh ngay tại đây; điền = đặt bí danh hồ sơ luôn (lần sau hiện
                          sẵn). Bí danh ẩn cả tên lẫn ảnh đại diện. */}
                      <label className="block text-xs text-gray-500 mb-1.5">Tác giả</label>
                      <div className="flex items-center gap-2">
                        <input
                          type="text"
                          value={formData.asAlias ? formData.aliasInput : user.name}
                          disabled={!formData.asAlias}
                          maxLength={50}
                          onChange={(e) => setFormData({ ...formData, aliasInput: e.target.value })}
                          placeholder={formData.asAlias ? "Nhập bí danh" : ""}
                          className="flex-1 min-w-0 px-3.5 py-2.5 border border-gray-200 rounded text-sm text-gray-700 placeholder:text-gray-400 focus:outline-none focus:border-[#0056b3] transition-colors disabled:bg-gray-50 disabled:text-gray-400 disabled:cursor-not-allowed"
                        />
                        <label className="flex items-center gap-1.5 text-xs text-gray-600 cursor-pointer whitespace-nowrap">
                          <input
                            type="checkbox"
                            className="h-4 w-4 rounded-full accent-[#0056b3]"
                            checked={formData.asAlias}
                            onChange={(e) => setFormData(e.target.checked
                              ? { ...formData, asAlias: true, aliasInput: formData.aliasInput || (user.alias ?? "") }
                              : { ...formData, asAlias: false })}
                          />
                          Bí danh
                        </label>
                      </div>
                    </div>
                  ) : (
                    <div>
                      <label className="block text-xs text-gray-500 mb-1.5">Tác giả</label>
                      <input
                        type="text"
                        value={formData.author}
                        // Giáo trình/Slides: tác giả là bên thứ ba → ghép lại tiêu đề theo tác giả.
                        onChange={(e) => rebuildBookTitle({ author: e.target.value })}
                        placeholder="VD: Nguyễn Đình Trí"
                        className="w-full px-3.5 py-2.5 border border-gray-200 rounded text-sm text-gray-700 placeholder:text-gray-400 focus:outline-none focus:border-[#0056b3] transition-colors"
                      />
                    </div>
                  )}
                  {isNote ? (
                    <div>
                      {/* Loại MẶC ĐỊNH cho phần mới — mỗi phần vẫn đổi riêng được trong danh sách (một bộ trộn được cả hai). */}
                      <label className="block text-xs text-gray-500 mb-1.5">Loại</label>
                      <select
                        value={formData.noteKind}
                        onChange={(e) => setFormData({ ...formData, noteKind: e.target.value as NoteKind, noteKindDirty: true })}
                        className="w-full px-3.5 py-2.5 border border-gray-200 rounded text-sm text-gray-700 bg-white focus:outline-none focus:border-[#0056b3] transition-colors"
                      >
                        {NOTE_KIND_OPTIONS.map((opt) => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
                      </select>
                    </div>
                  ) : (
                    <div>
                      <label className="block text-xs text-gray-500 mb-1.5">Nguồn</label>
                      <select
                        value={formData.sourceKind || "self_authored"}
                        onChange={(e) => setFormData({ ...formData, sourceKind: e.target.value })}
                        className="w-full px-3.5 py-2.5 border border-gray-200 rounded text-sm text-gray-700 bg-white focus:outline-none focus:border-[#0056b3] transition-colors"
                      >
                        <option value="self_authored">Thầy cô biên soạn</option>
                        <option value="published">Sách xuất bản</option>
                      </select>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
          )}

          {/* Tiêu đề tài liệu — chỉ cho đề thi (giáo trình dùng "Tên bộ" trong khối Bộ) */}
          {isExam && (
          <div>
            <label className="block text-sm text-gray-700 mb-2">
              Tiêu đề tài liệu<span className="text-red-500 ml-1">*</span>
            </label>
            <input
              type="text"
              value={formData.title}
              onChange={(e) => setFormData({ ...formData, title: e.target.value, titleDirty: true })}
              placeholder="Ví dụ: Giữa kỳ - Học kỳ II (2025-2026)"
              className="w-full px-3.5 py-2.5 border border-gray-200 rounded text-sm text-gray-700 placeholder:text-gray-400 focus:outline-none focus:border-[#0056b3] transition-colors"
            />
          </div>
          )}

          {/* Đường link: Tiêu đề + Tác giả tài liệu (nhóm làm bài) — tách bạch với người đăng */}
          {isLink && (
          <>
            <div>
              <label className="block text-sm text-gray-700 mb-2">
                Tiêu đề<span className="text-red-500 ml-1">*</span>
              </label>
              <input
                type="text"
                value={formData.title}
                onChange={(e) => setFormData({ ...formData, title: e.target.value, titleDirty: true })}
                placeholder="VD: BTL OOP - Quản lý thư viện"
                className="w-full px-3.5 py-2.5 border border-gray-200 rounded text-sm text-gray-700 placeholder:text-gray-400 focus:outline-none focus:border-[#0056b3] transition-colors"
              />
            </div>
            <div>
              <label className="block text-sm text-gray-700 mb-1">Tác giả tài liệu (tùy chọn)</label>
              <p className="text-xs text-gray-400 mb-2">Nhóm thực hiện tài liệu — khác với bạn (người đăng).</p>
              {formData.authors.length > 0 && (
                <div className="flex flex-wrap gap-1.5 mb-2">
                  {formData.authors.map((a) => (
                    <span key={a} className="inline-flex items-center gap-1 text-xs text-gray-700 bg-gray-100 border border-gray-200 rounded-full pl-2.5 pr-1 py-1">
                      {a}
                      <button type="button" onClick={() => removeAuthor(a)} className="p-0.5 text-gray-400 hover:text-red-500" aria-label="Bỏ tác giả">
                        <X size={11} />
                      </button>
                    </span>
                  ))}
                </div>
              )}
              <div className="flex items-center gap-2">
                <input
                  type="text"
                  value={authorInput}
                  maxLength={100}
                  onChange={(e) => setAuthorInput(e.target.value)}
                  onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); addAuthor(); } }}
                  placeholder="Nhập tên rồi Enter"
                  className="flex-1 min-w-0 px-3.5 py-2.5 border border-gray-200 rounded text-sm text-gray-700 placeholder:text-gray-400 focus:outline-none focus:border-[#0056b3] transition-colors"
                />
                <button
                  type="button"
                  onClick={addAuthor}
                  disabled={!authorInput.trim()}
                  className="flex items-center gap-1 px-3.5 py-2.5 rounded text-sm border border-[#0056b3]/30 text-[#0056b3] hover:bg-[#0056b3]/5 transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
                >
                  <Plus size={14} /> Thêm
                </button>
              </div>
            </div>
          </>
          )}

          {/* Mô tả — đề thi: của tài liệu; giáo trình: của cả bộ (áp cho mọi phần) */}
          <div>
            <label className="block text-sm text-gray-700 mb-2">
              Mô tả (tùy chọn)
            </label>
            <textarea
              value={formData.description}
              onChange={(e) => setFormData({ ...formData, description: e.target.value })}
              placeholder={isGroup ? `Mô tả ngắn về bộ ${groupNoun.toLowerCase()}...` : "Mô tả ngắn về tài liệu..."}
              rows={3}
              className="w-full px-3.5 py-2.5 border border-gray-200 rounded text-sm text-gray-700 placeholder:text-gray-400 focus:outline-none focus:border-[#0056b3] transition-colors resize-none"
            />
          </div>

          {/* Error */}
          {(errorMsg || status === "error") && (
            <div className="flex items-center gap-2 text-xs text-red-600 bg-red-50 border border-red-100 px-3 py-2 rounded">
              <AlertCircle size={13} className="flex-shrink-0" />
              {errorMsg || "Upload thất bại, vui lòng thử lại."}
            </div>
          )}

          {/* Success */}
          {status === "success" && (
            <div className="flex items-center gap-2 text-xs text-green-700 bg-green-50 border border-green-100 px-3 py-2 rounded">
              <CheckCircle size={13} className="flex-shrink-0" />
              Đã đóng góp thành công! Cảm ơn bạn — có thể tiếp tục tải file khác.
            </div>
          )}

          {/* Feedback chất lượng auto-fill — chỉ hiện sau khi đăng thành công (ban đầu ẩn) */}
          {status === "success" && lastSubmitRef.current && !fbDismissed && (
            <div className="rounded-lg border border-neutral-700 bg-neutral-800 px-3 py-2.5 text-xs text-neutral-200 space-y-2 animate-in fade-in slide-in-from-bottom-1 duration-300">
              {(fbPhase === "ask" || fbPhase === "disliked" || fbPhase === "form") && (
                <div className="flex items-center gap-2">
                  <span className="flex-1 min-w-0 truncate text-neutral-200">Phần tự động điền vừa rồi ổn chứ?</span>
                  <button type="button" onClick={onLike} title="Ưng"
                    className="flex-shrink-0 p-1.5 rounded text-neutral-300 hover:text-green-400 hover:bg-neutral-700 transition-colors">
                    <ThumbsUp size={15} />
                  </button>
                  <button type="button" onClick={() => setFbPhase("disliked")} title="Chưa ổn"
                    className={`flex-shrink-0 p-1.5 rounded transition-colors ${fbDislikeActive ? "text-red-400 bg-neutral-700" : "text-neutral-300 hover:text-red-400 hover:bg-neutral-700"}`}>
                    <ThumbsDown size={15} />
                  </button>
                  {/* Pill "Phản hồi" trượt hiện ra khi dislike; 👍/👎 dịch trái nhường chỗ */}
                  <div className={`overflow-hidden transition-all duration-300 ease-out ${fbDislikeActive ? "max-w-[120px] opacity-100" : "max-w-0 opacity-0 -ml-2"}`}>
                    <button type="button" onClick={() => setFbPhase("form")}
                      className="flex items-center gap-1 whitespace-nowrap px-2 py-0.5 rounded-full border border-neutral-600 text-[11px] text-neutral-200 hover:bg-neutral-700 hover:border-neutral-500 transition-colors">
                      <MessageSquare size={11} /> Phản hồi
                    </button>
                  </div>
                  <div className="w-px h-5 bg-neutral-700 flex-shrink-0" />
                  <button type="button" onClick={dismissFeedback} title="Đóng"
                    className="flex-shrink-0 p-1 rounded text-neutral-400 hover:text-white hover:bg-neutral-700 transition-colors">
                    <X size={15} />
                  </button>
                </div>
              )}
              {fbPhase === "liked" && (
                <div className="flex items-center justify-between gap-2">
                  <span className="flex items-center gap-1.5 text-green-400">
                    <ThumbsUp size={13} className="flex-shrink-0" /> Cảm ơn phản hồi của bạn!
                  </span>
                  <button type="button" onClick={dismissFeedback} title="Đóng"
                    className="p-1 rounded text-neutral-400 hover:text-white hover:bg-neutral-700 transition-colors">
                    <X size={15} />
                  </button>
                </div>
              )}
              {fbPhase === "sent" && (
                <div className="flex items-center justify-between gap-2">
                  <span className="flex items-center gap-1.5 text-green-400">
                    <CheckCircle size={13} className="flex-shrink-0" /> Đã gửi góp ý — cảm ơn bạn!
                  </span>
                  <button type="button" onClick={dismissFeedback} title="Đóng"
                    className="p-1 rounded text-neutral-400 hover:text-white hover:bg-neutral-700 transition-colors">
                    <X size={15} />
                  </button>
                </div>
              )}
            </div>
          )}

          <div className="flex items-center gap-3 pt-4">
            <button
              type="submit"
              disabled={status === "uploading" || status === "success"}
              className="group flex-1 flex items-center justify-center gap-2 px-4 py-2.5 rounded text-sm text-white transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
              style={{ backgroundColor: "#0056b3" }}
            >
              {status === "uploading" ? (
                <><Loader2 size={14} className="animate-spin" /> Đang tải...</>
              ) : (
                <>
                  {/* icon theo loại tài liệu: bộ (Giáo trình/Slides) → Layers; link → Link2; còn lại → FileText */}
                  {isGroup ? <Layers size={15} className="flex-shrink-0" /> : isLink ? <Link2 size={15} className="flex-shrink-0" /> : <FileText size={15} className="flex-shrink-0" />}
                  <span className="transition-transform duration-200 group-hover:translate-x-1">
                    {isGroup ? `Tải lên bộ (${parts.length} phần)` : isLink ? "Đăng đường link" : "Tải lên tài liệu"}
                  </span>
                </>
              )}
            </button>
            <button
              type="button"
              onClick={onClose}
              className="flex-1 px-4 py-2.5 rounded text-sm border border-gray-200 text-gray-600 hover:bg-gray-50 transition-colors"
            >
              Hủy
            </button>
          </div>
        </form>
      </div>
    </div>

    {/* Popup feedback chi tiết — overlay RIÊNG nổi trên upload modal (z-[70] > z-[60]), mở khi fbPhase==="form" */}
    {status === "success" && lastSubmitRef.current && fbPhase === "form" && (
      <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-[70] p-4"
        onClick={() => setFbPhase("disliked")}>
        <div className="bg-neutral-900 border border-neutral-800 rounded-xl shadow-2xl w-full max-w-md max-h-[85vh] overflow-y-auto"
          onClick={(e) => e.stopPropagation()}>
          <div className="flex items-start justify-between px-5 pt-5 pb-3">
            <div>
              <h3 className="text-neutral-100 text-sm font-medium">Bạn muốn phản hồi điều gì?</h3>
              <p className="text-xs text-neutral-500 mt-0.5">Có thể chọn nhiều lựa chọn</p>
            </div>
            <button type="button" onClick={() => setFbPhase("disliked")}
              className="p-1 -mr-1 rounded text-neutral-400 hover:text-white hover:bg-neutral-800 transition-colors">
              <X size={18} />
            </button>
          </div>
          <div className="px-5 pb-2">
            {[...(FEEDBACK_REASONS[lastSubmitRef.current?.docType ?? "exam"] ?? []), "Khác"].map((r) => {
              const on = fbReasons.has(r);
              return (
                <div key={r}>
                  <button type="button" onClick={() => toggleFbReason(r)}
                    className="w-full flex items-center gap-3 py-2 text-left text-sm text-neutral-200 hover:text-white transition-colors">
                    <span className={`flex-shrink-0 w-4 h-4 rounded border flex items-center justify-center ${on ? "bg-blue-600 border-blue-500" : "border-neutral-600"}`}>
                      {on && <Check size={12} className="text-white" />}
                    </span>
                    {r}
                  </button>
                  {r === "Khác" && on && (
                    <textarea value={fbComment} onChange={(e) => setFbComment(e.target.value)} autoFocus
                      rows={3} placeholder="Thêm nội dung phản hồi của bạn…"
                      className="w-full mt-1 mb-2 px-3 py-2 rounded-lg bg-neutral-800 border border-neutral-700 text-sm text-neutral-100 placeholder-neutral-500 resize-none focus:outline-none focus:border-blue-400" />
                  )}
                </div>
              );
            })}
          </div>
          <div className="px-5 pb-5 pt-2">
            <button type="button" onClick={onSendFeedback} disabled={fbSending || fbReasons.size === 0}
              className="w-full flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg text-sm text-white transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
              style={{ backgroundColor: "#0056b3" }}>
              {fbSending ? <Loader2 size={14} className="animate-spin" /> : <Send size={14} />} Gửi phản hồi
            </button>
          </div>
        </div>
      </div>
    )}

    {cameraOpen && (
      <CameraScanModal
        onClose={() => setCameraOpen(false)}
        onFallback={() => setCameraOpen(false)}
        onDone={handleCameraDone}
      />
    )}
    </>
  );
}
