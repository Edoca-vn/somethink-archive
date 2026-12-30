import { useEffect, useRef, useState } from "react";
import { X, Upload, FileText, CheckCircle, AlertCircle, Loader2, Camera } from "lucide-react";
import type { Category, Course } from "./data";
import { uploadDocument, labelDocument, ApiError, type ExamLabel, type DocType } from "../../lib/api";
import { matchCourses, courseLabel, resolveCourseByLabel, twinFacultyLabel, buildTitle, buildTitleParts, EXAM_TYPES, SEMESTERS, NAM_HOC_KHONG_RO, namHocGuiLen } from "./courseMatch";
import { useExamOptions } from "../../lib/hooks";
import { imagesToPdf, normalizeImagesForGroup } from "../../lib/pdf";
import { DOC_TYPE_TAB_LABEL, docTypeSwitchParts, docTypeWarningLine, unanimousDocTypeGuess } from "../../lib/docTypeGuess";
import { CameraScanModal } from "./CameraScanModal";
import { defaultUploadFaculty, uploadFacultyChoices } from "./coursePool";

// 1 đề đưa vào hàng đợi. Có `prefill` nghĩa là đã auto-label ở form đơn → KHÔNG label lại.
export type IncomingExam = {
  pages: File[];
  prefill?: {
    label: ExamLabel | null;
    courseId: string;
    title: string;
    titleDirty: boolean;
    academicYear: string;
    semester: string;
    examType: string;
    examCode: string;
    studentTrack: string;
    durationMin: string;
    labelFailed: boolean;
    labelRateLimited: boolean;
  };
};

type Props = {
  files?: File[];          // legacy: mỗi tệp = 1 tài liệu (kéo-thả / chọn nhiều)
  exams?: IncomingExam[];  // mỗi phần tử = 1 đề nhiều trang (từ camera) → ghép PDF khi tải lên
  courses: Course[];
  categories: Category[];           // tên khoa, để phân biệt môn trùng tên ở khoa khác trong ô chọn môn
  defaultCourseId?: string | null;
  userFacultyId: string | null;     // khoa người đăng — kho điền sẵn khi khoa đó học môn; chốt môn trùng tên
  contextFacultyId: string | null;  // khoa nơi mở form (tab, hoặc kho đang xem trong trang môn)
  onClose: () => void;
  onUploaded?: (courseId: string) => void;
  // Bấm nút banner "Có vẻ như đây là một bộ …, chuyển đến tab … chứ?" khi TOÀN BỘ dòng đồng thuận cùng
  // 1 loại khác "exam" (batch luôn ngầm định đang phân tích với danh nghĩa 'exam'). Cầu nối ra UploadModal
  // (nơi có tab bar) — UploadModal tự đóng batch (chuyển `mode` về "single") rồi mở tab đích với `files`.
  onConvertToGroup?: (files: File[], docType: DocType) => void;
};

type Status = "analyzing" | "ready" | "unmatched" | "uploading" | "done" | "error";

type QueueItem = {
  id: string;
  pages: File[];             // các trang của 1 đề (1 phần tử = tệp lẻ; ≥2 = ghép PDF khi tải lên)
  previewUrl: string | null; // object URL cho ảnh trang đầu; null cho PDF
  status: Status;
  courseId: string;
  courseQuery: string;
  label: ExamLabel | null; // nhãn Gemini thô (lớp OCR)
  labelFailed: boolean;
  labelRateLimited: boolean; // label lỗi do vượt giới hạn OCR/ngày (HTTP 429)
  title: string;
  titleDirty: boolean; // người dùng đã tự sửa tiêu đề → ngừng auto-ghép theo Loại đề/Học kỳ/Năm học
  academicYear: string;
  semester: string;
  examType: string;
  examCode: string;
  studentTrack: string;
  durationMin: string;
  expanded: boolean;
  errorMsg?: string;
};

const ALLOWED = [".jpg", ".jpeg", ".png", ".webp", ".pdf"];
const isAllowed = (f: File) => ALLOWED.some((ext) => f.name.toLowerCase().endsWith(ext));
const MAX_CONCURRENCY = 3;

// crypto.randomUUID chỉ chạy ở secure context (localhost OK; truy cập qua IP LAN có thể không) → fallback.
const uid = () =>
  typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(36).slice(2)}`;

function makeItem(pages: File[], courses: Course[], defaultCourseId?: string | null): QueueItem {
  const first = pages[0];
  const isImage = first.type.startsWith("image/") || /\.(jpe?g|png|webp)$/i.test(first.name);
  const seeded = defaultCourseId ? courses.find((c) => c.id === defaultCourseId) ?? null : null;
  return {
    id: uid(),
    pages,
    previewUrl: isImage ? URL.createObjectURL(first) : null,
    status: "analyzing",
    courseId: seeded?.id ?? "",
    courseQuery: seeded ? courseLabel(seeded) : "",
    label: null,
    labelFailed: false,
    labelRateLimited: false,
    title: "",
    titleDirty: false,
    academicYear: "",
    semester: "",
    examType: "",
    examCode: "",
    studentTrack: "",
    durationMin: "",
    expanded: false,
  };
}

// Autocomplete chọn môn (dùng chung cho từng dòng + ô "đặt môn cho tất cả").
function CoursePicker({
  courses,
  categories,
  query,
  onQueryChange,
  onSelect,
  placeholder,
  disabled,
}: {
  courses: Course[];
  categories: Category[];
  query: string;
  onQueryChange: (q: string) => void;
  onSelect: (c: Course) => void;
  placeholder?: string;
  disabled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const matches = matchCourses(courses, query);
  return (
    <div className="relative">
      <input
        type="text"
        value={query}
        disabled={disabled}
        onChange={(e) => { onQueryChange(e.target.value); setOpen(true); }}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 120)}
        placeholder={placeholder ?? "Gõ tên môn…"}
        autoComplete="off"
        className="w-full px-3 py-1.5 border border-gray-200 rounded text-sm text-gray-700 placeholder:text-gray-400 focus:outline-none focus:border-[#0056b3] transition-colors disabled:bg-gray-50"
      />
      {open && matches.length > 0 && (
        <ul className="absolute z-30 left-0 right-0 mt-1 bg-white border border-gray-200 rounded shadow-lg max-h-56 overflow-y-auto">
          {matches.map((c) => (
            <li key={c.id}>
              <button
                type="button"
                onMouseDown={(e) => { e.preventDefault(); onSelect(c); setOpen(false); }}
                className="w-full text-left px-3 py-2 text-sm text-gray-700 hover:bg-[#0056b3]/10 hover:text-[#0056b3] transition-colors"
              >
                {c.name} <span className="text-gray-400">({c.code})</span>
                {twinFacultyLabel(c, courses, categories) && (
                  <span className="text-gray-400"> · {twinFacultyLabel(c, courses, categories)}</span>
                )}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

// Dấu sao đỏ của trường bắt buộc — dùng chung cho cả ô nhập lẫn ô chọn để hai kiểu ô không lệch nhau.
const SaoDo = () => <span className="text-red-500 ml-1">*</span>;

// Ô nhập metadata trong phần "Chi tiết".
function DetailInput({
  label, value, onChange, onBlur, type = "text", placeholder, disabled, full, required,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  onBlur?: () => void;
  type?: string;
  placeholder?: string;
  disabled?: boolean;
  full?: boolean;
  required?: boolean;
}) {
  return (
    <div className={full ? "col-span-2" : ""}>
      <label className="block text-xs text-gray-500 mb-1">{label}{required && <SaoDo />}</label>
      <input
        type={type}
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
        onBlur={onBlur}
        placeholder={placeholder}
        className="w-full px-3 py-2 border border-gray-200 rounded text-sm text-gray-700 placeholder:text-gray-400 focus:outline-none focus:border-[#0056b3] transition-colors disabled:bg-gray-50"
      />
    </div>
  );
}

// Ô chọn metadata (dropdown) trong phần "Chi tiết". `options` PHẢI khớp chuỗi Gemini trả về.
// Giá trị lạ ngoài danh sách (prefill/OCR cũ) vẫn được render thành 1 option để không bị nuốt.
function DetailSelect({
  label, value, onChange, options, disabled, required, tailOption,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  options: readonly string[];
  disabled?: boolean;
  required?: boolean;
  // Đáp án đứng CUỐI danh sách, ngoài tập `options` — ô Năm học dùng cho "Cũ hơn / không rõ". Nó là
  // một câu trả lời thật, khác hẳn option rỗng "— Chọn —" nghĩa là chưa trả lời.
  tailOption?: { value: string; label: string };
}) {
  const hasValue = value !== "" && value !== tailOption?.value && !options.includes(value);
  return (
    <div>
      <label className="block text-xs text-gray-500 mb-1">{label}{required && <SaoDo />}</label>
      <select
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
        className="w-full px-3 py-2 border border-gray-200 rounded text-sm text-gray-700 bg-white focus:outline-none focus:border-[#0056b3] transition-colors disabled:bg-gray-50"
      >
        <option value="">— Chọn —</option>
        {options.map((o) => <option key={o} value={o}>{o}</option>)}
        {hasValue && <option value={value}>{value}</option>}
        {tailOption && <option value={tailOption.value}>{tailOption.label}</option>}
      </select>
    </div>
  );
}

// Các trường bắt buộc còn trống của MỘT dòng, trả về đúng tên nhãn để ghép thẳng vào câu báo.
//
// Cố ý KHÔNG đụng vào kiểu `Status`: trạng thái đang lái badge, nút, bộ đếm và cả banner đổi tab, nên
// thêm một trạng thái nữa là phải rà lại từng nhánh. Đây là phép kiểm dẫn xuất, đọc lúc nào cũng được.
//
// 🚨 Năm học chỉ cần KHÁC RỖNG. `NAM_HOC_KHONG_RO` là một đáp án hợp lệ — đề cũ hơn cửa sổ 5 năm của
// dropdown vẫn phải đăng được (business_documentation.md, mục chốt 27/08/2026).
const thieuTruongBatBuoc = (it: QueueItem): string[] => {
  const thieu: string[] = [];
  if (!it.academicYear) thieu.push("Năm học");
  if (!it.semester) thieu.push("Học kỳ");
  if (!it.examType) thieu.push("Loại đề");
  if (!it.title.trim()) thieu.push("Tiêu đề");
  return thieu;
};

const STATUS_BADGE: Record<Status, { text: string; cls: string; spin?: boolean; icon: "check" | "alert" | "loader" }> = {
  analyzing: { text: "Phân tích", cls: "bg-gray-100 text-gray-500", spin: true, icon: "loader" },
  ready:     { text: "Sẵn sàng", cls: "bg-green-50 text-green-700", icon: "check" },
  unmatched: { text: "Chưa khớp môn", cls: "bg-amber-100 text-amber-700", icon: "alert" },
  uploading: { text: "Đang tải…", cls: "bg-blue-50 text-[#0056b3]", spin: true, icon: "loader" },
  done:      { text: "Đã tải lên", cls: "bg-green-100 text-green-700", icon: "check" },
  error:     { text: "Lỗi", cls: "bg-red-50 text-red-600", icon: "alert" },
};

// `thieu` = dòng đã khớp môn nhưng chưa đủ trường bắt buộc. Không phải một `Status` riêng, chỉ là một
// mặt nạ đè lên huy hiệu: để nguyên "Sẵn sàng" màu xanh cho một dòng chưa tải lên được là nói dối.
function Badge({ status, thieu }: { status: Status; thieu?: boolean }) {
  if (status === "ready" && thieu) {
    return (
      <span className="text-xs px-2 py-0.5 rounded-full flex items-center gap-1 whitespace-nowrap bg-amber-100 text-amber-700">
        <AlertCircle size={11} />
        Thiếu thông tin
      </span>
    );
  }
  const b = STATUS_BADGE[status];
  const Icon = b.icon === "check" ? CheckCircle : b.icon === "alert" ? AlertCircle : Loader2;
  return (
    <span className={`text-xs px-2 py-0.5 rounded-full flex items-center gap-1 whitespace-nowrap ${b.cls}`}>
      <Icon size={11} className={b.spin ? "animate-spin" : ""} />
      {b.text}
    </span>
  );
}

export function BatchUploadQueue({ files, exams, courses, categories, defaultCourseId, userFacultyId, contextFacultyId, onClose, onUploaded, onConvertToGroup }: Props) {
  // Năm học / kỳ hợp lệ từ backend (xem useExamOptions). null = chưa nạp xong hoặc API lỗi → lùi về ô
  // nhập tự do + danh sách cứng, giống hệt hành vi trước đợt này.
  const examOptions = useExamOptions();

  const [items, setItems] = useState<QueueItem[]>(() => {
    // exams: mỗi phần tử là 1 đề (có thể kèm prefill — đã auto-label sẵn, không label lại).
    if (exams && exams.length) {
      return exams
        .map((ex) => ({ ...ex, pages: ex.pages.filter(isAllowed) }))
        .filter((ex) => ex.pages.length > 0)
        .map((ex) => {
          const item = makeItem(ex.pages, courses, defaultCourseId);
          if (!ex.prefill) return item; // cần auto-label → giữ status "analyzing"
          const p = ex.prefill;
          const course = courses.find((c) => c.id === p.courseId) ?? null;
          return {
            ...item,
            label: p.label,
            labelFailed: p.labelFailed,
            labelRateLimited: p.labelRateLimited,
            courseId: p.courseId,
            courseQuery: course ? courseLabel(course) : (p.label?.subject_name ?? ""),
            title: p.title,
            titleDirty: p.titleDirty,
            academicYear: p.academicYear,
            semester: p.semester,
            examType: p.examType,
            examCode: p.examCode,
            studentTrack: p.studentTrack,
            durationMin: p.durationMin,
            status: p.courseId ? "ready" : "unmatched",
          } as QueueItem;
        });
    }
    // files: legacy, mỗi tệp 1 dòng (đều cần auto-label).
    return (files ?? []).filter(isAllowed).map((f) => makeItem([f], courses, defaultCourseId));
  });
  const [allQuery, setAllQuery] = useState("");
  const [uploading, setUploading] = useState(false);
  const [bannerCount, setBannerCount] = useState(0);
  const [dragOver, setDragOver] = useState(false);
  const [cameraOpen, setCameraOpen] = useState(false);

  // Ref giữ items hiện tại (để cleanup revoke + đọc snapshot lúc upload).
  const itemsRef = useRef<QueueItem[]>(items);
  itemsRef.current = items;

  // Hồ worker auto-label (giới hạn đồng thời).
  const queueRef = useRef<{ file: File; id: string }[]>([]);
  const runningRef = useRef(0);

  const patch = (id: string, p: Partial<QueueItem>) =>
    setItems((prev) => prev.map((it) => (it.id === id ? { ...it, ...p } : it)));

  // Như patch nhưng ghép lại tiêu đề từ Loại đề/Học kỳ/Năm học — bỏ qua nếu người dùng đã tự sửa tiêu đề.
  const patchTitleFields = (id: string, p: Partial<QueueItem>) =>
    setItems((prev) => prev.map((it) => {
      if (it.id !== id) return it;
      const m = { ...it, ...p };
      if (m.titleDirty) return m;
      const course = courses.find((c) => c.id === m.courseId) ?? null;
      const subject = course?.name ?? m.label?.subject_name ?? null;
      return { ...m, title: buildTitleParts(m.examType || null, m.semester || null, namHocGuiLen(m.academicYear), subject) };
    }));

  async function processItem(file: File, id: string) {
    let label: ExamLabel | null = null;
    let rateLimited = false;
    try {
      label = await labelDocument(file);
    } catch (err) {
      if (err instanceof ApiError && err.status === 429) rateLimited = true;
    }
    setItems((prev) => prev.map((it) => {
      if (it.id !== id) return it;
      if (it.status === "done" || it.status === "uploading") return it;
      if (!label) {
        // Gemini lỗi/không khả dụng → cho điền tay; có môn (seed) thì sẵn sàng, không thì chưa khớp.
        return { ...it, labelFailed: true, labelRateLimited: rateLimited, status: it.courseId ? "ready" : "unmatched" };
      }
      const subject = label.subject_name ?? "";
      let cid = it.courseId;
      // Khớp môn tầng 0+1 (mã khớp khít → tên) — batch KHÔNG có tầng gợi ý AI: item trượt thành "unmatched"
      // để người dùng chọn tay. Nhãn không có tín hiệu (mã + tên đều rỗng) → giữ môn seed.
      // Môn trùng tên ở khoa khác mà khoa người đăng không chốt được → cũng "unmatched"; ô môn mang tên môn
      // để danh sách chọn hiện sẵn các môn đó kèm tên khoa.
      let twinName = "";
      if ((label.course_code ?? "").trim() || subject.trim()) {
        const res = resolveCourseByLabel(courses, label, it.courseId || undefined, userFacultyId);
        cid = res.courseId;
        twinName = res.ambiguous?.[0]?.name ?? "";
      }
      const course = courses.find((c) => c.id === cid) ?? null;
      return {
        ...it,
        label,
        courseId: cid,
        courseQuery: course ? courseLabel(course) : (twinName || it.courseQuery || subject),
        title: it.titleDirty ? it.title : buildTitle(label), // auto-label không tính là "sửa tay"
        academicYear: it.academicYear || (label.academic_year ?? ""),
        semester: it.semester || (label.semester ?? ""),
        examType: it.examType || (label.exam_type ?? ""),
        examCode: it.examCode || (label.exam_code ?? ""),
        studentTrack: it.studentTrack || (label.student_track ?? ""),
        durationMin: it.durationMin || (label.duration_min != null ? String(label.duration_min) : ""),
        status: cid ? "ready" : "unmatched",
      };
    }));
  }

  const pump = () => {
    while (runningRef.current < MAX_CONCURRENCY && queueRef.current.length > 0) {
      const job = queueRef.current.shift()!;
      runningRef.current++;
      processItem(job.file, job.id).finally(() => {
        runningRef.current--;
        pump();
      });
    }
  };

  // Mount: nạp các tệp ban đầu vào hồ worker. Unmount: thu hồi object URL.
  useEffect(() => {
    // Chỉ label dòng đang cần (status "analyzing"); dòng prefilled (ready/unmatched) bỏ qua → không gọi Gemini lại.
    queueRef.current.push(
      ...itemsRef.current
        .filter((it) => it.status === "analyzing")
        .map((it) => ({ file: it.pages[0], id: it.id })),
    );
    pump();
    return () => {
      itemsRef.current.forEach((it) => it.previewUrl && URL.revokeObjectURL(it.previewUrl));
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const addFiles = (fs: File[]) => {
    const valid = fs.filter(isAllowed);
    if (valid.length === 0) return;
    const newItems = valid.map((f) => makeItem([f], courses, defaultCourseId));
    setItems((prev) => [...prev, ...newItems]);
    queueRef.current.push(...newItems.map((it) => ({ file: it.pages[0], id: it.id })));
    pump();
  };

  // Thêm 1 ĐỀ nhiều trang (từ camera) thành 1 dòng; ghép PDF lúc tải lên.
  const addExam = (pages: File[]) => {
    const valid = pages.filter(isAllowed);
    if (valid.length === 0) return;
    const item = makeItem(valid, courses, defaultCourseId);
    setItems((prev) => [...prev, item]);
    queueRef.current.push({ file: item.pages[0], id: item.id });
    pump();
  };

  const removeItem = (id: string) =>
    setItems((prev) => {
      const target = prev.find((it) => it.id === id);
      if (target?.previewUrl) URL.revokeObjectURL(target.previewUrl);
      return prev.filter((it) => it.id !== id);
    });

  const setRowCourse = (id: string, c: Course) =>
    setItems((prev) => prev.map((it) =>
      it.id === id
        ? { ...it, courseId: c.id, courseQuery: courseLabel(c), status: it.status === "done" || it.status === "uploading" ? it.status : "ready" }
        : it,
    ));

  const setRowQuery = (id: string, q: string) =>
    setItems((prev) => prev.map((it) =>
      it.id === id
        ? { ...it, courseQuery: q, courseId: "", status: it.status === "done" || it.status === "uploading" ? it.status : "unmatched" }
        : it,
    ));

  // "Đặt môn cho tất cả": ghi đè mọi dòng (kể cả đã khớp), trừ dòng đã tải/đang tải.
  const applyCourseToAll = (c: Course) => {
    setItems((prev) => prev.map((it) =>
      it.status === "done" || it.status === "uploading"
        ? it
        : { ...it, courseId: c.id, courseQuery: courseLabel(c), status: "ready" },
    ));
    setAllQuery(courseLabel(c));
  };

  const buildPayload = (it: QueueItem, course: Course | null): ExamLabel | null => {
    const num = (s: string) => (s.trim() ? Number(s) : null);
    const hasAnyMeta =
      it.studentTrack || it.academicYear || it.semester || it.examType || it.examCode || it.durationMin;
    if (!it.label && !hasAnyMeta) return null;
    return {
      subject_name: course?.name ?? it.label?.subject_name ?? null,
      course_code: course?.code ?? it.label?.course_code ?? null,
      academic_year: namHocGuiLen(it.academicYear),
      semester: it.semester || null,
      exam_type: it.examType || null,
      credits: course?.credits ?? it.label?.credits ?? null,
      exam_code: it.examCode || null,
      duration_min: num(it.durationMin),
      student_track: it.studentTrack || null,
      confidence: it.label?.confidence ?? 1.0,
    };
  };

  const uploadOne = async (it: QueueItem) => {
    // Lớp chặn đặt ở ĐÂY chứ không ở `uploadAll`, vì `retryItem` cũng gọi thẳng vào hàm này — chặn ở
    // vòng lặp thì nút "Thử lại" của một dòng thiếu trường sẽ lọt.
    const thieu = thieuTruongBatBuoc(it);
    if (thieu.length) {
      patch(it.id, { status: "error", errorMsg: `Còn thiếu ${thieu.join(", ")} — mở Chi tiết để điền.` });
      return false;
    }
    const course = courses.find((c) => c.id === it.courseId) ?? null;
    patch(it.id, { status: "uploading", errorMsg: undefined });
    try {
      // ≥2 trang → ghép thành 1 PDF; 1 trang → tải thẳng tệp gốc.
      const file = it.pages.length >= 2 ? await imagesToPdf(it.pages, it.title || "de-thi") : it.pages[0];
      // Đăng loạt không có ô chọn khoa: mỗi đề vào kho điền sẵn của môn nó (null ⇒ backend chọn).
      const facultyId = course
        ? defaultUploadFaculty(uploadFacultyChoices([course]), userFacultyId, contextFacultyId)
        : null;
      await uploadDocument(it.courseId, facultyId, file, it.title, it.label, buildPayload(it, course));
      patch(it.id, { status: "done" });
      onUploaded?.(it.courseId);
      return true;
    } catch (err) {
      patch(it.id, { status: "error", errorMsg: err instanceof Error ? err.message : "Tải lên thất bại" });
      return false;
    }
  };

  // Tải tuần tự các dòng sẵn sàng (giữ hậu tố " (n)" của tên không bị đua).
  //
  // Dòng thiếu trường bắt buộc bị loại khỏi lượt này, và việc đó KHÔNG âm thầm: huy hiệu của nó đã là
  // "Thiếu thông tin", dải nhắc màu hổ phách đếm đúng số dòng như vậy, còn số trên nút chỉ đếm dòng đi
  // được. Bấm "Tải lên tất cả" mà vài dòng lặng lẽ không chạy còn tệ hơn không chặn.
  const uploadAll = async () => {
    setUploading(true);
    setBannerCount(0);
    let success = 0;
    const targets = itemsRef.current.filter(
      (it) => it.status === "ready" && thieuTruongBatBuoc(it).length === 0,
    );
    for (const it of targets) {
      if (await uploadOne(it)) success++;
    }
    setBannerCount(success);
    setUploading(false);
  };

  const retryItem = async (id: string) => {
    const it = itemsRef.current.find((x) => x.id === id);
    if (it) await uploadOne(it);
  };

  // `ready` = đã khớp môn VÀ đã đủ trường bắt buộc. Nút "Tải lên tất cả" đếm theo con số này, nên nó
  // không bao giờ hứa một số rồi tải lên ít hơn. `thieuMeta` là phần còn lại, để nói cho người dùng
  // biết vì sao nút chưa cộng thêm.
  const readyItems = items.filter((it) => it.status === "ready");
  const counts = {
    total: items.length,
    ready: readyItems.filter((it) => thieuTruongBatBuoc(it).length === 0).length,
    thieuMeta: readyItems.filter((it) => thieuTruongBatBuoc(it).length > 0).length,
    analyzing: items.filter((it) => it.status === "analyzing").length,
    error: items.filter((it) => it.status === "error").length,
    loaded: items.filter((it) => it.status === "done").length,
  };

  // Banner "chuyển tab": batch luôn ngầm định danh nghĩa 'exam' (labelDocument gọi mặc định docType='exam').
  // Bỏ qua dòng đã tải/đang tải; chờ hết dòng "analyzing" mới tính (tránh nhấp nháy khi vài dòng còn chạy).
  const activeItems = items.filter((it) => it.status !== "done" && it.status !== "uploading");
  const itemsStillAnalyzing = activeItems.some((it) => it.status === "analyzing");
  const docTypeGuess = onConvertToGroup && !itemsStillAnalyzing
    ? unanimousDocTypeGuess(activeItems.map((it) => it.label?.predicted_doc_type ?? null), "exam")
    : null;

  const handleConvertToGroup = async () => {
    if (!docTypeGuess || !onConvertToGroup) return;
    try {
      const filesOut = await Promise.all(activeItems.map(async (it) => {
        // ≥2 trang (đề camera) → gộp PDF; 1 trang → chuẩn hoá ảnh trần → PDF nếu cần (bộ không nhận ảnh trần).
        if (it.pages.length >= 2) return imagesToPdf(it.pages, it.title || "de-thi");
        const [normalized] = await normalizeImagesForGroup([it.pages[0]]);
        return normalized;
      }));
      onConvertToGroup(filesOut, docTypeGuess);
    } catch {
      // Ảnh hỏng/không giải mã được toàn bộ 1 dòng nào đó → giữ nguyên banner, người dùng bấm lại hoặc tự xử lý dòng lỗi.
    }
  };

  return (
    <>
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-[60] p-4" onClick={onClose}>
      <div
        className="bg-white rounded-lg shadow-xl max-w-3xl w-full max-h-[90vh] flex flex-col"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="bg-white border-b border-gray-200 px-6 py-4 flex items-center justify-between rounded-t-lg">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded flex items-center justify-center" style={{ backgroundColor: "#0056b3" + "12" }}>
              <FileText size={20} style={{ color: "#0056b3" }} />
            </div>
            <div>
              <h2 className="text-gray-900">Thêm tài liệu </h2>
              <p className="text-xs text-gray-500 mt-0.5">Xem lại từng tệp rồi tải lên hàng loạt</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setCameraOpen(true)}
              disabled={uploading}
              className="flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded border border-[#0056b3]/30 text-[#0056b3] hover:bg-[#0056b3]/5 transition-colors disabled:opacity-40 whitespace-nowrap"
            >
              <Camera size={14} /> Chụp đề khác
            </button>
            <button onClick={onClose} className="p-2 rounded hover:bg-gray-100 text-gray-500 transition-colors">
              <X size={20} />
            </button>
          </div>
        </div>

        {/* Thanh tổng + đặt môn cho tất cả */}
        <div className="px-6 py-3 border-b border-gray-200 bg-gray-50 space-y-2">
          <div className="text-xs text-gray-600">
            {counts.total} tệp · {counts.ready} sẵn sàng
            {counts.loaded > 0 && ` · ${counts.loaded} đã tải lên`}
            {counts.analyzing > 0 && ` · ${counts.analyzing} đang phân tích`}
            {counts.error > 0 && ` · ${counts.error} lỗi`}
          </div>
          <div className="flex items-center gap-2">
            <span className="text-sm text-gray-700 whitespace-nowrap">Đặt môn cho tất cả:</span>
            <div className="flex-1">
              <CoursePicker
                courses={courses}
                categories={categories}
                query={allQuery}
                onQueryChange={setAllQuery}
                onSelect={applyCourseToAll}
                placeholder="Chọn một môn áp cho mọi tệp…"
                disabled={uploading}
              />
            </div>
          </div>
          {/* Banner "chuyển tab": CHỈ khi toàn bộ dòng (bỏ null) đồng thuận cùng 1 loại khác "exam". */}
          {docTypeGuess && (() => {
            const parts = docTypeSwitchParts(docTypeGuess, DOC_TYPE_TAB_LABEL[docTypeGuess], activeItems.length);
            return (
              <p className="text-xs text-gray-600">
                {parts.prefix}
                <button
                  type="button"
                  onClick={handleConvertToGroup}
                  className="text-xs text-blue-600 underline underline-offset-2 font-medium hover:text-blue-800"
                >
                  {parts.linkText}
                </button>
                {parts.suffix}
              </p>
            );
          })()}
        </div>

        {/* Danh sách tệp */}
        <div
          className={`flex-1 overflow-y-auto px-6 py-4 space-y-2 ${dragOver ? "bg-[#0056b3]/5" : ""}`}
          onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => { e.preventDefault(); setDragOver(false); addFiles(Array.from(e.dataTransfer.files ?? [])); }}
        >
          {items.map((it) => {
            const course = courses.find((c) => c.id === it.courseId) ?? null;
            const highlight = it.status === "unmatched" || it.status === "error";
            const locked = uploading || it.status === "uploading" || it.status === "done";
            return (
              <div
                key={it.id}
                className={`border rounded-lg p-3 ${highlight ? "border-amber-300 bg-amber-50/40" : "border-gray-200"}`}
              >
                <div className="flex items-center gap-3">
                  {/* Thumbnail */}
                  <div className="w-10 h-10 rounded bg-gray-100 flex items-center justify-center overflow-hidden flex-shrink-0">
                    {it.previewUrl ? (
                      <img src={it.previewUrl} alt="" className="w-full h-full object-cover" />
                    ) : (
                      <FileText size={18} className="text-gray-400" />
                    )}
                  </div>

                  {/* Tên + chọn môn */}
                  <div className="flex-1 min-w-0">
                    <p className="text-sm text-gray-700 truncate flex items-center gap-1.5" title={it.pages[0].name}>
                      <span className="truncate">{it.pages[0].name}</span>
                      {it.pages.length > 1 && (
                        <span className="flex-shrink-0 text-[11px] text-[#0056b3] bg-[#0056b3]/10 px-1.5 py-0.5 rounded-full">
                          {it.pages.length} trang
                        </span>
                      )}
                    </p>
                    <div className="mt-1">
                      {it.status === "analyzing" ? (
                        <span className="text-xs text-[#0056b3] flex items-center gap-1">
                          <Loader2 size={12} className="animate-spin" /> Đang phân tích để tự điền…
                        </span>
                      ) : it.status === "done" ? (
                        <span className="text-xs text-green-700 truncate block">
                          {course ? courseLabel(course) : "Đã tải lên"}
                        </span>
                      ) : (
                        <CoursePicker
                          courses={courses}
                          categories={categories}
                          query={it.courseQuery}
                          onQueryChange={(q) => setRowQuery(it.id, q)}
                          onSelect={(c) => setRowCourse(it.id, c)}
                          placeholder="Chọn môn học…"
                          disabled={locked}
                        />
                      )}
                    </div>
                    {/* Cảnh báo lẻ: dự đoán của RIÊNG dòng này lệch "exam", nhưng cả lô KHÔNG đồng thuận
                        (nếu đồng thuận thì đã lên banner tổng ở trên, không lặp lại ở đây). */}
                    {it.status !== "analyzing" && it.label?.predicted_doc_type && it.label.predicted_doc_type !== "exam" && !docTypeGuess && (
                      <p className="text-xs text-amber-600 mt-0.5 flex items-center gap-1">
                        <AlertCircle size={11} className="flex-shrink-0" />
                        {docTypeWarningLine(it.label.predicted_doc_type)}
                      </p>
                    )}
                  </div>

                  {/* Badge + thao tác */}
                  <div className="flex items-center gap-2 flex-shrink-0">
                    <Badge status={it.status} thieu={thieuTruongBatBuoc(it).length > 0} />
                    {it.status !== "done" && (
                      <button
                        type="button"
                        onClick={() => patch(it.id, { expanded: !it.expanded })}
                        className="text-xs text-gray-500 hover:text-[#0056b3] whitespace-nowrap"
                      >
                        Chi tiết
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => removeItem(it.id)}
                      disabled={uploading || it.status === "uploading"}
                      className="p-1 text-gray-400 hover:text-red-500 disabled:opacity-40"
                      aria-label="Bỏ khỏi danh sách"
                    >
                      <X size={16} />
                    </button>
                  </div>
                </div>

                {/* Lỗi tải lên + thử lại */}
                {it.status === "error" && (
                  <div className="mt-2 flex items-center gap-2 text-xs text-red-600">
                    <AlertCircle size={12} className="flex-shrink-0" />
                    <span className="truncate">{it.errorMsg || "Tải lên thất bại"}</span>
                    <button type="button" onClick={() => retryItem(it.id)} className="underline whitespace-nowrap" disabled={uploading}>
                      Thử lại
                    </button>
                  </div>
                )}

                {/* Chi tiết metadata */}
                {it.expanded && it.status !== "done" && (
                  <div className="mt-3 pt-3 border-t border-gray-100 grid grid-cols-2 gap-3">
                    {it.labelFailed && (
                      <p className={`col-span-2 text-xs flex items-center gap-1 ${it.labelRateLimited ? "text-amber-600" : "text-gray-400"}`}>
                        <AlertCircle size={12} />
                        {it.labelRateLimited
                          ? "Đã đạt giới hạn trích xuất tự động trong ngày — vui lòng điền thủ công."
                          : "Không tự nhận diện được — điền thủ công nếu cần."}
                      </p>
                    )}
                    <DetailInput full required label="Tiêu đề" value={it.title}
                      onChange={(v) => patch(it.id, { title: v, titleDirty: true })} placeholder="VD: Cuối kỳ - Học kỳ I (2023-2024)" disabled={locked} />
                    {examOptions ? (
                      <DetailSelect required label="Năm học" value={it.academicYear}
                        options={examOptions.academic_years} disabled={locked}
                        tailOption={{ value: NAM_HOC_KHONG_RO, label: "Cũ hơn / không rõ" }}
                        /* Đổi năm → bỏ kỳ đang chọn nếu kỳ đó chưa diễn ra trong năm mới, tránh để lại
                           giá trị mà backend sẽ từ chối trong khi ô trông vẫn như đã điền đúng.
                           Fallback PHẢI khớp ô Học kỳ ngay dưới: năm ngoài bảng tra (rỗng hoặc "cũ hơn /
                           không rõ") thì mọi kỳ đều hợp lệ, chứ `?? []` là chọn "Cũ hơn / không rõ" lại
                           xoá trắng học kỳ vừa chọn — mà học kỳ nay bắt buộc. */
                        onChange={(v) => patchTitleFields(it.id, {
                          academicYear: v,
                          ...(it.semester && !(examOptions.semesters_by_year[v] ?? SEMESTERS).includes(it.semester)
                            ? { semester: "" } : {}),
                        })} />
                    ) : (
                      <DetailInput required label="Năm học" value={it.academicYear}
                        onChange={(v) => patch(it.id, { academicYear: v })} onBlur={() => patchTitleFields(it.id, {})} placeholder="VD: 2023-2024" disabled={locked} />
                    )}
                    <DetailSelect required label="Học kỳ" value={it.semester}
                      onChange={(v) => patchTitleFields(it.id, { semester: v })}
                      options={examOptions?.semesters_by_year[it.academicYear] ?? SEMESTERS} disabled={locked} />
                    <DetailSelect required label="Loại đề" value={it.examType}
                      onChange={(v) => patchTitleFields(it.id, { examType: v })}
                      options={examOptions?.exam_types ?? EXAM_TYPES} disabled={locked} />
                    <DetailInput label="Đề số" value={it.examCode}
                      onChange={(v) => patch(it.id, { examCode: v })} placeholder="VD: 1" disabled={locked} />
                    <DetailInput label="Dành cho sinh viên hệ" value={it.studentTrack}
                      onChange={(v) => patch(it.id, { studentTrack: v })} placeholder="VD: Chuẩn, CLC" disabled={locked} />
                    <DetailInput type="number" label="Thời gian làm bài (phút)" value={it.durationMin}
                      onChange={(v) => patch(it.id, { durationMin: v })} placeholder="VD: 90" disabled={locked} />
                  </div>
                )}
              </div>
            );
          })}

          {items.length === 0 && (
            <div className="text-center text-sm text-gray-400 py-8">
              Danh sách trống — kéo-thả thêm tệp vào đây.
            </div>
          )}

          {/* Gợi ý thả thêm */}
          <div className="flex items-center justify-center gap-2 text-xs text-gray-400 pt-2">
            <Upload size={13} /> Kéo-thả thêm tệp để bổ sung vào lô
          </div>
        </div>

        {/* Footer */}
        <div className="border-t border-gray-200 px-6 py-4 space-y-3">
          {bannerCount > 0 && !uploading && (
            <div className="flex items-center gap-2 text-xs text-green-700 bg-green-50 border border-green-100 px-3 py-2 rounded">
              <CheckCircle size={13} className="flex-shrink-0" />
              Đã tải lên {bannerCount} tệp. Cảm ơn bạn — có thể tiếp tục với các tệp còn lại.
            </div>
          )}
          {counts.thieuMeta > 0 && !uploading && (
            <div className="flex items-center gap-2 text-xs text-amber-700 bg-amber-50 border border-amber-100 px-3 py-2 rounded">
              <AlertCircle size={13} className="flex-shrink-0" />
              {counts.thieuMeta} đề còn thiếu trường bắt buộc — mở Chi tiết của từng dòng để điền nốt.
            </div>
          )}
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={uploadAll}
              disabled={uploading || counts.ready === 0}
              className="flex-1 flex items-center justify-center gap-2 px-4 py-2.5 rounded text-sm text-white transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
              style={{ backgroundColor: "#0056b3" }}
            >
              {uploading ? (
                <><Loader2 size={14} className="animate-spin" /> Đang tải…</>
              ) : (
                `Tải lên tất cả (${counts.ready})`
              )}
            </button>
            <button
              type="button"
              onClick={onClose}
              className="flex-1 px-4 py-2.5 rounded text-sm border border-gray-200 text-gray-600 hover:bg-gray-50 transition-colors"
            >
              Đóng
            </button>
          </div>
        </div>
      </div>
    </div>

    {cameraOpen && (
      <CameraScanModal
        onClose={() => setCameraOpen(false)}
        onFallback={() => setCameraOpen(false)}
        onDone={(pages) => { addExam(pages); setCameraOpen(false); }}
      />
    )}
    </>
  );
}
