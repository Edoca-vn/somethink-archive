import type { Category, Course } from "./data";
import type { ExamLabel } from "../../lib/api";

// Chuẩn hóa chuỗi: bỏ dấu tiếng Việt + gộp i↔y + lowercase để khớp không phân biệt dấu/biến thể.
export const norm = (s: string) =>
  s.normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/g, "d").replace(/Đ/g, "D")
    .toLowerCase().replace(/y/g, "i").trim(); // gộp biến thể chính tả i↔y (Kĩ/Kỹ, lí/lý, quy/qui…)

// Khoảng cách Levenshtein (2 hàng) — dùng cho so khớp gần đúng khi token-match thất bại.
export function levenshtein(a: string, b: string): number {
  const m = a.length, n = b.length;
  if (m === 0) return n;
  if (n === 0) return m;
  let prev = Array.from({ length: n + 1 }, (_, i) => i);
  const cur = new Array<number>(n + 1);
  for (let i = 1; i <= m; i++) {
    cur[0] = i;
    for (let j = 1; j <= n; j++) {
      const cost = a.charCodeAt(i - 1) === b.charCodeAt(j - 1) ? 0 : 1;
      cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost);
    }
    prev = cur.slice();
  }
  return prev[n];
}

// Xếp hạng môn theo độ tương tự (1 − dist/maxLen) trên tên đã chuẩn hóa; chỉ giữ cái đủ gần (≥ 0.72).
export function fuzzyRank(courses: Course[], q: string): Course[] {
  const nq = norm(q);
  if (!nq) return [];
  return courses
    .map((c) => {
      const nc = norm(c.name);
      const sim = 1 - levenshtein(nq, nc) / Math.max(nq.length, nc.length);
      return { c, sim };
    })
    .filter((s) => s.sim >= 0.72)
    .sort((a, b) => b.sim - a.sim)
    .map((s) => s.c);
}

// Lọc môn theo từ khóa: mọi token phải xuất hiện trong "tên + mã".
// Hết kết quả → fallback so khớp gần đúng (bắt lỗi OCR/biến thể chính tả). Cắt còn 8.
export function matchCourses(courses: Course[], q: string): Course[] {
  const tokens = norm(q).split(/\s+/).filter(Boolean);
  if (tokens.length === 0) return courses.slice(0, 8);
  const pool = courses.filter((c) => {
    const hay = norm(`${c.name} ${c.code}`);
    return tokens.every((t) => hay.includes(t));
  });
  if (pool.length > 0) return pool.slice(0, 8);
  return fuzzyRank(courses, q).slice(0, 8);
}

// Trọng số token theo độ HIẾM trong catalog (IDF): token ở càng ít tên môn → càng đặc trưng.
// Memo theo tham chiếu `courses` (catalog ổn định trong phiên) để khỏi tính lại mỗi lần gọi.
let _wCache: { courses: Course[]; w: Map<string, number>; n: number } | null = null;
function tokenWeights(courses: Course[]) {
  if (_wCache && _wCache.courses === courses) return _wCache;
  const df = new Map<string, number>();
  for (const c of courses)
    for (const t of new Set(norm(`${c.name} ${c.code}`).split(/\s+/).filter(Boolean)))
      df.set(t, (df.get(t) ?? 0) + 1);
  const n = courses.length || 1;
  const w = new Map<string, number>();
  for (const [t, f] of df) w.set(t, Math.log(n / f)); // IDF
  return (_wCache = { courses, w, n });
}

// Khớp khoan dung cho POOL GIÁO TRÌNH (không dùng cho dropdown gõ tay): thử AND-token + fuzzy
// (matchCourses) TRƯỚC; nếu rỗng → xếp theo OVERLAP CÓ TRỌNG SỐ, chỉ giữ môn chia sẻ ≥1 token ĐẶC TRƯNG
// (token xuất hiện ở < 25% số môn) — nhờ đó 'phương pháp lấy mẫu' vẫn bắt 'Kĩ thuật lấy mẫu khảo sát'
// qua 'lấy'+'mẫu', còn token chung chung ('phương','pháp') tự nhẹ nên không kéo nhiễu. Cắt 8.
export function matchCoursesLoose(courses: Course[], q: string): Course[] {
  const strict = matchCourses(courses, q);
  if (strict.length > 0) return strict;
  const { w } = tokenWeights(courses);
  const rare = Math.log(1 / 0.25); // ngưỡng "đặc trưng": token ở < 25% số môn
  const qtok = new Set(norm(q).split(/\s+/).filter(Boolean));
  return courses
    .map((c) => {
      const hay = new Set(norm(`${c.name} ${c.code}`).split(/\s+/).filter(Boolean));
      let score = 0;
      let distinct = false;
      for (const t of qtok)
        if (hay.has(t)) { const x = w.get(t) ?? 0; score += x; if (x >= rare) distinct = true; }
      return { c, score, distinct };
    })
    .filter((s) => s.distinct)
    .sort((a, b) => b.score - a.score)
    .slice(0, 8)
    .map((s) => s.c);
}

// ── Môn trùng tên giữa các khoa ("môn sinh đôi") ──────────────────────────────────────────────
// Cùng tên (sau chuẩn hoá) nhưng KHÁC nhóm kho (syncGroup ?? id), vd "Học máy" MAT3533 (Toán) và PHY3638
// (Vật lí). Các bộ khớp theo tên không phân biệt được hai môn này, nên kết quả cuối phải chốt bằng khoa
// NGƯỜI ĐĂNG; không chốt được thì để người dùng tự chọn. Đo 16/10/2026: trong cùng một khoa, mỗi tên trùng
// chỉ còn đúng một nhóm, nên khoa là đủ. Xem documentation/business_documentation.md, mục "Môn trùng tên
// giữa các khoa".
const groupOf = (c: Course) => c.syncGroup ?? c.id;

// Chỉ mục tên đã chuẩn hoá → các môn mang tên đó. Memo theo tham chiếu `courses` như tokenWeights.
let _nameCache: { courses: Course[]; byName: Map<string, Course[]> } | null = null;
function nameIndex(courses: Course[]) {
  if (_nameCache && _nameCache.courses === courses) return _nameCache.byName;
  const byName = new Map<string, Course[]>();
  for (const c of courses) {
    const k = norm(c.name);
    const list = byName.get(k);
    if (list) list.push(c); else byName.set(k, [c]);
  }
  _nameCache = { courses, byName };
  return byName;
}

// Mọi môn cùng tên với `c` (kể cả chính `c`) khi chúng thuộc ≥ 2 nhóm kho; không có môn sinh đôi → [c].
// Hai mã cùng một nhóm (bí danh) không tính là sinh đôi.
export function sameNameCourses(courses: Course[], c: Course): Course[] {
  const all = nameIndex(courses).get(norm(c.name)) ?? [c];
  return new Set(all.map(groupOf)).size > 1 ? all : [c];
}

// Môn của nhóm DUY NHẤT có khoa người đăng trong `faculties`. Không nhóm nào, ≥ 2 nhóm, hoặc người dùng
// không có khoa (Trường khác) → null.
export function pickTwinByFaculty(twins: Course[], userFacultyId: string | null): Course | null {
  if (!userFacultyId) return null;
  const mine = twins.filter((c) => c.faculties.includes(userFacultyId));
  return new Set(mine.map(groupOf)).size === 1 ? mine[0] : null;
}

// Chốt môn đã khớp theo tên: không có môn sinh đôi → giữ nguyên; có → chọn theo khoa người đăng (giữ
// đúng mã đã khớp nếu nó thuộc nhóm được chọn); không chọn được → course null kèm danh sách sinh đôi.
export function settleTwin(
  courses: Course[],
  chosen: Course,
  userFacultyId: string | null,
): { course: Course | null; twins: Course[] } {
  const twins = sameNameCourses(courses, chosen);
  if (twins.length <= 1) return { course: chosen, twins };
  const picked = pickTwinByFaculty(twins, userFacultyId);
  if (!picked) return { course: null, twins };
  return { course: groupOf(picked) === groupOf(chosen) ? chosen : picked, twins };
}

// Danh sách môn do AI xếp hạng: AI chỉ thấy "mã — tên" nên không phân biệt được hai môn sinh đôi. Đưa môn
// thuộc khoa người đăng lên ngay trước môn sinh đôi đầu tiên của nó; còn lại giữ nguyên thứ tự.
export function orderTwinsByFaculty(list: Course[], userFacultyId: string | null): Course[] {
  if (!userFacultyId) return list;
  const mine = (c: Course) => c.faculties.includes(userFacultyId);
  const out: Course[] = [];
  const placed = new Set<string>();
  for (const c of list) {
    if (placed.has(c.id)) continue;
    if (!mine(c)) {
      const k = norm(c.name);
      for (const t of list) {
        if (!placed.has(t.id) && t.id !== c.id && mine(t) && norm(t.name) === k && groupOf(t) !== groupOf(c)) {
          out.push(t);
          placed.add(t.id);
        }
      }
    }
    out.push(c);
    placed.add(c.id);
  }
  return out;
}

// Tên ngắn các khoa có học môn, để phân biệt môn sinh đôi trong danh sách chọn ("Học máy (MAT3533) ·
// Toán - Cơ - Tin"). Môn không có sinh đôi → null (không thêm hậu tố).
export function twinFacultyLabel(c: Course, courses: Course[], categories: Category[]): string | null {
  if (sameNameCourses(courses, c).length <= 1) return null;
  const names = categories.filter((cat) => c.faculties.includes(cat.id)).map((cat) => cat.shortName);
  return names.length > 0 ? names.join(", ") : null;
}

// Ô "Khoa" của form một môn: mỗi khoa chọn được → môn sẽ đăng. Khoa của chính môn đang chọn ứng với nó (chỉ đổi
// kho); khoa của môn sinh đôi ứng với môn sinh đôi đó (chọn ⇒ đổi môn). Trong một khoa mỗi tên trùng chỉ có một
// nhóm (đo ở trên) ⇒ mỗi khoa ứng với đúng một môn. Bí danh cùng nhóm với môn đang chọn không phải sinh đôi.
export function twinFacultyCourses(courses: Course[], c: Course): Map<string, Course> {
  const byFaculty = new Map<string, Course>(c.faculties.map((f): [string, Course] => [f, c]));
  for (const twin of sameNameCourses(courses, c)) {
    if (groupOf(twin) === groupOf(c)) continue;
    for (const f of twin.faculties) if (!byFaculty.has(f)) byFaculty.set(f, twin);
  }
  return byFaculty;
}

// Bỏ tiền tố đánh số đầu tên thư mục: "12. ", "5) ", "03 - "… (số + dấu ngăn + khoảng trắng).
const INDEX_PREFIX = /^\s*\d+\s*[.)\-]\s*/;
export const stripIndexPrefix = (s: string) => s.replace(INDEX_PREFIX, "").trim();

// Khớp môn từ TÊN THƯ MỤC tầng 1 (điểm danh đa môn). Trả 1 Course tốt nhất hoặc undefined.
// KHÔNG dùng matchCourses ở đây: nó khớp SUBSTRING trên "name+code" nên sau khi bỏ tiền tố, token số "1" của
// 'Giải tích 1' lọt vào mã 'MAT3413' (Cơ học giải tích) và token ngắn 'ma'/'an' lọt vào 'MAT3514'/'toán' →
// khớp NHẦM môn (đã thấy trên dữ liệu thật). Ở đây khớp theo TỪ NGUYÊN (token set) + ưu tiên đúng đắn:
//  1) tên trùng khít (sau chuẩn hoá);
//  2) AND-token từ-nguyên trên name+code (mã vẫn khớp được, nhưng '1' không còn lọt vào 'mat3413'); trong các
//     môn phủ đủ token, chọn tên NGẮN nhất (vd 'Giải tích 1' hơn 'Giải tích 1 (KHMT/KHDL)');
//  3) fuzzy trên tên (sai khác chính tả: 'và giải thuật' ~ 'và thuật toán');
//  4) fallback 'tên môn ⊆ token thư mục' (thư mục là cách gọi CHI TIẾT HƠN, vd 'Lập trình Python cho KHDL'
//     ⊇ 'Lập trình Python'); chỉ nhận môn ≥2 token, tên DÀI nhất.
// Môn tìm được có môn sinh đôi ở khoa khác → chốt theo khoa người đăng (settleTwin); không chốt được →
// undefined, thư mục rơi vào danh sách "Thư mục chưa khớp môn" để người dùng tự thêm.
export function matchFolderCourse(
  courses: Course[],
  folderName: string,
  userFacultyId: string | null = null,
): Course | undefined {
  const found = folderCandidate(courses, folderName);
  return found ? settleTwin(courses, found, userFacultyId).course ?? undefined : undefined;
}

function folderCandidate(courses: Course[], folderName: string): Course | undefined {
  const nq = norm(stripIndexPrefix(folderName));
  if (!nq) return undefined;
  const qtok = nq.split(/\s+/).filter(Boolean);

  const exact = courses.find((c) => norm(c.name) === nq);
  if (exact) return exact;

  let tokBest: Course | undefined, tokLen = Infinity;
  for (const c of courses) {
    const hay = new Set(norm(`${c.name} ${c.code}`).split(/\s+/).filter(Boolean));
    const nameLen = new Set(norm(c.name).split(/\s+/).filter(Boolean)).size;
    if (nameLen < tokLen && qtok.every((t) => hay.has(t))) { tokBest = c; tokLen = nameLen; }
  }
  if (tokBest) return tokBest;

  const fz = fuzzyRank(courses, nq);
  if (fz.length > 0) return fz[0];

  const qset = new Set(qtok);
  let subBest: Course | undefined, subLen = 0;
  for (const c of courses) {
    const ct = norm(c.name).split(/\s+/).filter(Boolean);
    if (ct.length >= 2 && ct.length > subLen && ct.every((t) => qset.has(t))) { subBest = c; subLen = ct.length; }
  }
  return subBest;
}

export const courseLabel = (c: Course) => `${c.name} (${c.code})`;

// Khớp môn từ tên (OCR): trùng tuyệt đối → fuzzy; giữ môn hiện tại nếu nó cũng nằm trong ứng viên.
// Môn tìm được có môn sinh đôi ở khoa khác → chốt theo khoa người đăng; không chốt được → courseId ""
// kèm `ambiguous` (các môn sinh đôi) để nơi gọi gợi ý cho người dùng chọn.
// `courseId` = "" nếu không tìm được ứng viên nào. Tách từ logic applyLabel để dùng chung form đơn + lô.
export function resolveCourse(
  courses: Course[],
  subject: string,
  currentCourseId?: string,
  userFacultyId: string | null = null,
): { courseId: string; candidates: Course[]; ambiguous?: Course[] } {
  if (!subject.trim()) return { courseId: "", candidates: [] };
  const exact = courses.filter((c) => norm(c.name) === norm(subject));
  const candidates = exact.length > 0 ? exact : matchCourses(courses, subject);
  const current = currentCourseId ? courses.find((c) => c.id === currentCourseId) : undefined;
  if (current && candidates.some((c) => c.id === current.id)) return { courseId: current.id, candidates };
  if (!candidates[0]) return { courseId: "", candidates };
  const { course, twins } = settleTwin(courses, candidates[0], userFacultyId);
  return course ? { courseId: course.id, candidates } : { courseId: "", candidates, ambiguous: twins };
}

// Khớp môn từ NHÃN đề thi (tầng 0+1 của cascade nhận diện môn) — MỘT nguồn chân lý dùng chung form đơn + batch:
//  Tầng 0: course_code khớp KHÍT courses.code (upper+trim, KHÔNG fuzzy — mã lệch 1 ký tự thường là môn khác,
//          thà không khớp rồi rơi xuống tên còn hơn khớp sai). Mã thắng khi xung đột với tên; ứng viên theo tên
//          vẫn giữ trong candidates (mã đứng đầu) để dropdown cho người dùng lật lại.
//  Tầng 1: fallback resolveCourse theo subject_name (trùng khít → token → fuzzy; giữ môn hiện tại nếu ∈ ứng viên;
//          môn sinh đôi → chốt theo khoa người đăng, không chốt được → `ambiguous`).
// Không khớp gì → courseId = "" (tầng 2 gợi ý AI / tầng 3 chọn tay do NƠI GỌI quyết).
export function resolveCourseByLabel(
  courses: Course[],
  label: { subject_name?: string | null; course_code?: string | null },
  currentCourseId?: string,
  userFacultyId: string | null = null,
): { courseId: string; candidates: Course[]; ambiguous?: Course[] } {
  const subject = label.subject_name ?? "";
  const nameRes = subject.trim()
    ? resolveCourse(courses, subject, currentCourseId, userFacultyId)
    : { courseId: "", candidates: [] as Course[] };
  const code = (label.course_code ?? "").trim().toUpperCase();
  const byCode = code ? courses.find((c) => (c.code || "").trim().toUpperCase() === code) : undefined;
  if (byCode) {
    return { courseId: byCode.id, candidates: [byCode, ...nameRes.candidates.filter((c) => c.id !== byCode.id)] };
  }
  return nameRes;
}

// Lõi ghép tiêu đề từ các trường rời: "loại đề - học kỳ (năm học)", fallback về tên môn.
// Tách riêng để các handler auto-update (dropdown realtime / onBlur) gọi mà khỏi dựng cả ExamLabel.
export function buildTitleParts(
  examType: string | null,
  semester: string | null,
  academicYear: string | null,
  subjectName: string | null,
): string {
  const parts = [examType, semester].filter(Boolean) as string[];
  let title = parts.join(" - ");
  if (academicYear) title += `${title ? " " : ""}(${academicYear})`;
  if (!title) title = subjectName ?? "";
  return title;
}

// Tiêu đề gợi ý từ nhãn Gemini (giữ chữ ký cũ — các nơi đang gọi không phải sửa).
export function buildTitle(r: ExamLabel): string {
  return buildTitleParts(r.exam_type ?? null, r.semester ?? null, r.academic_year ?? null, r.subject_name ?? null);
}

// Ghép tiêu đề bộ (giáo trình/slides): published → tên sách; còn lại → "<noun> <môn> — <tác giả>" /
// "<noun> <môn>"; không có môn → tên sách (gợi ý Gemini). Trả "" nếu rỗng để nơi gọi fallback tên tệp.
// `noun` = tiền tố theo loại bộ ("Giáo trình" mặc định, "Slides" cho tab Slides).
// Chủ đề (chương/bài) chỉ nối đuôi cho 'self_authored' và khi khác "Toàn bộ" — khớp việc ô Chủ đề chỉ
// hiện ở nguồn này.
export function buildBookTitle(
  sourceKind: string | null,
  subjectName: string | null,
  author: string | null,
  bookTitle: string | null,
  topic?: string | null,
  noun: string = "Giáo trình",
): string {
  const subject = subjectName?.trim() ?? "";
  const auth = author?.trim() ?? "";
  const book = bookTitle?.trim() ?? "";
  if (sourceKind === "published") return book;
  // Thầy cô soạn: KHÔNG fallback về book.title (với loại này, "title" Gemini đoán thực chất là chủ đề,
  // đã đưa vào ô Chủ đề) → không có môn thì để trống, chờ người dùng chọn Tên môn học rồi ghép.
  let base = subject && auth ? `${noun} ${subject} — ${auth}`
    : subject ? `${noun} ${subject}`
      : (sourceKind === "self_authored" ? "" : book);
  if (!base) return "";
  const tp = topic?.trim() ?? "";
  if (sourceKind === "self_authored" && tp && tp !== "Toàn bộ") base += ` — ${tp}`;
  return base;
}

// Ghép "Tên bộ" cho Notes/Code (deterministic, KHÔNG dùng AI) từ loại các phần + tên môn đã chọn:
// chỉ Ghi chép → "Ghi chép môn X"; chỉ Code → "Code thực hành môn X"; có cả hai → "Ghi chép + thực hành môn X".
// Trả "" khi chưa có môn (chưa đủ dữ kiện để ghép) → nơi gọi giữ nguyên ô cũ.
export function buildNoteTitle(
  hasLectureNote: boolean,
  hasPracticeCode: boolean,
  subjectName: string | null,
): string {
  const subject = subjectName?.trim() ?? "";
  if (!subject) return "";
  const prefix = hasLectureNote && hasPracticeCode
    ? "Ghi chép + thực hành môn"
    : hasPracticeCode
      ? "Code thực hành môn"
      : "Ghi chép môn";
  return `${prefix} ${subject}`;
}

// Tập giá trị hợp lệ cho dropdown — PHẢI khớp đúng chuỗi Gemini trả về để không phá dedup metadata.
export const EXAM_TYPES = ["Giữa kỳ", "Cuối kỳ"] as const;
export const SEMESTERS = ["Học kỳ I", "Học kỳ II", "Học kỳ hè"] as const;

// Đáp án "tôi không biết năm nào" của ô Năm học. Cần một giá trị RIÊNG vì ô này giờ bắt buộc chọn:
// chuỗi rỗng nghĩa là chưa trả lời (chặn submit), còn hằng số này là đã trả lời (cho qua). Dropdown
// chỉ liệt kê 5 năm gần nhất, nên không có nó thì đề 2015 hết đường đăng — xem
// documentation/business_documentation.md, mục chốt 27/08/2026.
//
// 🚨 KHÔNG BAO GIỜ gửi hằng số này xuống backend, luôn đi qua namHocGuiLen() trước. Backend đọc phải
// chuỗi lạ sẽ gắn tag "Sai định dạng" (−0,7) thay cho "Thiếu trường bắt buộc" (−1,0) — hai lời buộc
// tội khác nhau, và người đã tự khai "không rõ" đáng nhận cái sau.
export const NAM_HOC_KHONG_RO = "__khong_ro__";

// Giá trị năm học đem gửi đi / đem ghép tiêu đề: "không rõ" và "chưa chọn" đều quy về null, để mọi
// thứ backend nhìn thấy giống hệt thời ô này còn cho bỏ trống.
export const namHocGuiLen = (v: string | null | undefined): string | null =>
  !v || v === NAM_HOC_KHONG_RO ? null : v;
