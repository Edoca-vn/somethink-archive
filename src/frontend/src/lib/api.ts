const API_BASE = (import.meta.env.VITE_API_URL as string) || 'http://localhost:8000'

// ── Token storage ────────────────────────────────────────────────────────────

const TOKEN_KEY = 'auth_token'

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

/** Token trong localStorage còn hạn không? (đọc `exp` trong payload JWT; hỏng/thiếu → coi như chưa
 *  đăng nhập). 🚨 Các trang riêng tư phải gác bằng hàm NÀY chứ không phải `getToken() !== null`:
 *  token hết hạn vẫn nằm nguyên trong localStorage, gác bằng sự-có-mặt là trang qua được cửa rồi
 *  treo mãi ở vòng xoay vì useAuth() từ chối chính token đó. */
export function tokenValid(): boolean {
  const token = getToken()
  if (!token) return false
  try {
    const data = JSON.parse(atob(token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')))
    return !data.exp || data.exp * 1000 > Date.now()
  } catch {
    return false
  }
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token)
}

export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY)
}

// ── HTTP helpers ─────────────────────────────────────────────────────────────

// Lỗi API mang theo mã HTTP để nơi gọi phân biệt được trường hợp (vd 429 rate-limit).
export class ApiError extends Error {
  status: number
  // Số giây chờ theo header Retry-After của 429 — chỉ nơi gọi nào cần mới tự điền (xem submitDemoOcr).
  // Gọi khác origin (dev: localhost → localhost:8000) thì trình duyệt giấu header này ⇒ để trống.
  retryAfterS?: number
  // Mã lỗi máy đọc của các route trả `detail = {code, message}` (hiện chỉ /api/chat/attachments, xem attachError).
  code?: string
  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

async function getJson<T>(path: string): Promise<T> {
  const headers: Record<string, string> = {}
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`

  const res = await fetch(`${API_BASE}${path}`, { headers })
  if (!res.ok) throw new Error(`${res.status} ${res.statusText} on ${path}`)
  return res.json()
}

// Gọi JSON kèm Bearer. Khác getJson: lỗi đi qua buildApiError để nơi gọi đọc được status (vd 409 khi
// doc vừa re-OCR) + `detail` tiếng Việt từ backend.
// 'GET' có mặt ở đây để đường đọc hội thoại (F2b) phân biệt được 401 (hết phiên → /login) với 404
// (hội thoại của người khác / đã xoá → nói ra) — `getJson` ném Error trần nên nuốt mất cả hai.
async function sendJson<T>(path: string, method: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE', body?: unknown): Promise<T> {
  const headers: Record<string, string> = {}
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`
  if (body !== undefined) headers['Content-Type'] = 'application/json'

  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  if (!res.ok) throw await buildApiError(res)
  return res.json()
}

// Tải tài nguyên nhị phân (ảnh trang/crop OCR) từ endpoint CÓ auth — <img src> trần không gửi
// được Bearer header nên phải fetch → blob → URL.createObjectURL ở nơi gọi.
export async function fetchAuthedBlob(path: string): Promise<Blob> {
  const headers: Record<string, string> = {}
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`

  const res = await fetch(`${API_BASE}${path}`, { headers })
  if (!res.ok) throw await buildApiError(res)
  return res.blob()
}

// ── API calls ────────────────────────────────────────────────────────────────

export type MeResponse = { sub: string; email: string; name: string; avatar: string | null; alias: string | null; faculty_id: string | null; school: School | null; major_id: string | null; entry_year: number | null; has_password: boolean; created_at: string | null; is_admin: boolean }

// Thông tin học tập (migration 092). school null = chưa khai ⇒ thẻ bắt buộc hiện (StudyProfileGate).
// hus: đủ khoa + ngành + năm; other: cả ba null. Khoa do backend suy từ ngành.
export type School = 'hus' | 'other'
export type StudyProfile = { school: School; faculty_id: string | null; major_id: string | null; entry_year: number | null }
export type RawMajor = { id: string; name: string; faculty_id: string }

// Số liệu tab "Tổng quan & Thống kê" của admin (khớp /api/admin/stats).
export type DocTypeKey = 'exam' | 'book' | 'slides' | 'note' | 'link' | 'other'

export type MonthlyPoint = {
  month: string   // nhãn trục X (vd "T7")
  period: string  // "MM/YYYY" cho tooltip (vì 12 tháng có thể bắc qua 2 năm)
  users: number
  exam: number
  book: number
  slides: number
  note: number
  link: number
}

export type TopContributor = {
  id: string
  name: string            // tên đầy đủ từ Google (display_name)
  username: string        // bí danh, rỗng thì phần trước @ của email
  avatar: string | null   // ảnh đại diện Google
  count: number           // số tài liệu đã đăng
}

export type AdminStats = {
  total_users: number
  new_users_this_month: number
  total_documents: number
  new_documents_this_month: number
  contributors: number
  user_distribution: { contributed: number; not_contributed: number }
  doc_distribution: Record<DocTypeKey, number>
  monthly: MonthlyPoint[]      // lũy kế 12 tháng gần nhất
  top_contributors: TopContributor[]
}

// Tab "Quota & Chi phí" của admin (khớp GET /api/admin/billing, Đợt 18). Định nghĩa từng con số nằm ở
// src/backend/app/billing.py. Token là số chính; mọi trường *_usd là ƯỚC TÍNH theo bảng giá, null khi
// chưa có token nào để tính giá bình quân.
export type BillingTerm = {
  start: string                    // YYYY-MM-DD, ngày đầu kỳ ngân sách (01/01 hoặc 26/07)
  end: string                      // YYYY-MM-DD, ngày cuối kỳ (tính cả ngày đó)
  label: string                    // "Kỳ 2/2026"
  free_quota_from: string | null   // mốc bắt đầu đếm miễn phí kỳ; null = kỳ chưa có hạn mức theo kỳ
}

export type BillingAmount = { count: number; tokens: number }

export type BillingDay = {
  date: string                     // YYYY-MM-DD giờ VN
  free: number
  reward: number
  admin: number
  usd: { free: number; reward: number; admin: number }
  blocked: { system: number; account: number }
}

export type BillingAccount = {
  id: string
  email: string | null
  name: string | null
  created_at: string | null
  is_admin: boolean
  rewarded_documents: number
  granted: number                  // luỹ kế, kể cả phần đã thu hồi
  revoked: number
  spent: number
  repaid: number                   // miễn phí kỳ đã giữ lại để trả nợ thu hồi, luỹ kế
  debt: number                     // còn phải trừ: đã tiêu từ thưởng bị thu hồi mà chưa trừ xong
  balance: number                  // luôn ≥ 0; đang nợ thì 0
  granted_term: number
  revoked_term: number
  spent_term: number
  repaid_term: number
  chat_tokens_term: number
  free_used: number | null         // null = admin, hoặc kỳ chưa có hạn mức theo kỳ; đã gồm `repaid_term`
  label_calls_term: number         // lượt gọi Gemini lúc upload trong kỳ: gắn nhãn + chọn môn (sổ ai_usage)
  label_usd_term: number
}

// Một dòng bảng "Gọi Gemini ngoài chat" (Đợt 18.1). Các dòng embed là ƯỚC TÍNH quy từ số ký tự
// (`estimated` = true) và không có token ra.
export type BillingUsageRow = {
  kind: 'label' | 'pick_course' | 'extract_chat_attachment' | 'extract_document_read' | 'document_study'
    | 'embed_document' | 'embed_chat_query' | 'embed_chat_attachment' | 'embed_document_read'
  doc_type: DocType | null         // chỉ dòng 'label'; null = lượt không rõ loại (vd script)
  calls: number                    // embed_document / embed_chat_attachment / embed_document_read: số chunk;
                                   // embed_chat_query: số câu hỏi; extract_*: số trang gửi vision (mỗi trang một lượt)
  input_tokens: number
  output_tokens: number | null     // KHÔNG gồm thinking
  thinking_tokens: number | null
  usd: number
  estimated: boolean
}

// `attachment_usd`: PDF đính kèm trong chat (đọc trang scan + embed file), tách khỏi `embed_usd`.
// `document_ai_usd`: đọc tài liệu cho panel Hỏi AI (trang scan + embed bản đọc + tóm tắt/câu gợi ý).
export type BillingOtherTotals = {
  label_usd: number; embed_usd: number; attachment_usd: number; document_ai_usd: number; tokens: number
}

export type BillingReport = {
  term: BillingTerm
  terms: { start: string; label: string }[]   // mới nhất trước
  limits: { daily_input: number; daily_output: number; term_free_quota: number; daily_reward_draw: number }
  prices: {
    per_million: Record<string, { input: number; output: number }>
    rewrite_model: string
    embedding: { model: string; input: number; chars_per_token: number }
    avg_usd_per_million: number | null        // chỉ tính trên chat: quy token QUOTA ra USD
    unpriced_models: (string | null)[]        // null = lượt có token sinh mà không ghi model
  }
  // CHỈ chat. Gắn nhãn, embedding và PDF đính kèm nằm ở `other_usage`.
  cost: { term_usd: number; term_tokens: number; last_30_days_usd: number; last_30_days_tokens: number }
  other_usage: {
    tracked_since: string | null               // ngày (giờ VN) của dòng sổ ai_usage đầu tiên; null = chưa có dòng nào
    term: BillingOtherTotals & { rows: BillingUsageRow[]; thinking_tokens: number }
    last_30_days: BillingOtherTotals
  }
  fund: {
    term: { granted: number; revoked: number; spent: number; repaid: number }
    // Luôn đúng: granted − revoked − spent + repaid = balance − debt
    total: {
      granted: number; revoked: number; spent: number; repaid: number; debt: number; balance: number
      balance_usd: number | null
    }
    max_daily_draw: number
    max_daily_draw_usd: number | null
    accounts_with_balance: number
    admin_accounts: { count: number; balance: number }
    decisions: { count: number; with_suggestion: number; above: BillingAmount; below: BillingAmount }
  }
  usage: { days: BillingDay[]; today: { input: number; output: number } }
  accounts: BillingAccount[]
}

function facultyQuery(facultyId: string | null): string {
  return facultyId ? `?faculty=${encodeURIComponent(facultyId)}` : ''
}

export const api = {
  faculties: () => getJson<RawFaculty[]>('/api/faculties'),
  courses:   () => getJson<RawCourse[]>('/api/courses'),
  majors:    () => getJson<RawMajor[]>('/api/majors'),
  // facultyId = khoa đang xem: backend trả kho document_faculty(môn, khoa) — khoa không học môn hoặc null
  // ⇒ kho khoa phụ trách (migration 079).
  documents: (courseId: string, facultyId: string | null) =>
    getJson<RawDocument[]>(`/api/courses/${courseId}/documents${facultyQuery(facultyId)}`),
  documentGroups: (courseId: string, facultyId: string | null) =>
    getJson<DocumentGroup[]>(`/api/courses/${courseId}/document-groups${facultyQuery(facultyId)}`),
  // cursor=null → trang đầu. Cursor luôn qua encodeURIComponent — chứa "+00:00"/":"/"|" mà `+` trần
  // trong query string bị hiểu thành khoảng trắng, làm hỏng timestamp phía backend. `q` (tìm kiếm) đổi
  // hình dạng cursor phía backend (offset số nguyên thay vì 'ts|uuid') — FE không cần biết, chỉ lưu và
  // gửi lại nguyên văn (xem useFeed).
  feed: (cursor: string | null, limit: number, q?: string) =>
    getJson<FeedResponse>(
      `/api/documents/feed?limit=${limit}` +
      (cursor ? `&cursor=${encodeURIComponent(cursor)}` : "") +
      (q ? `&q=${encodeURIComponent(q)}` : ""),
    ),
  // Trang chi tiết /documents/:id — trả đúng hình dạng 1 phần tử feed (kèm course/faculty).
  documentDetail: (id: string) => getJson<{ document: RawFeedDocument }>(`/api/documents/${id}`),
  // Kích thước (point) từng trang của PDF gốc — để giữ chỗ cho ảnh từng trang (xem pdfPageUrl).
  documentPages: (id: string) =>
    getJson<{ pages: { width: number; height: number }[] }>(`/api/documents/${id}/pages`),
  me:() => getJson<MeResponse>('/auth/me'),
  adminStats: () => getJson<AdminStats>('/api/admin/stats'),
  // sendJson chứ không getJson: kỳ sai trả 400 kèm `detail` tiếng Việt, phải hiện được cho admin.
  adminBilling: (term?: string) =>
    sendJson<BillingReport>(`/api/admin/billing${term ? `?term=${encodeURIComponent(term)}` : ''}`, 'GET'),
}

// Đặt/xóa bí danh hồ sơ (rỗng → xóa). Trả bí danh mới đã chuẩn hóa từ backend.
export async function updateAlias(alias: string | null): Promise<string | null> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`

  const res = await fetch(`${API_BASE}/auth/me`, {
    method: 'PATCH',
    headers,
    body: JSON.stringify({ alias }),
  })
  if (!res.ok) throw await buildApiError(res, 'Lưu bí danh thất bại')
  return ((await res.json()) as { alias: string | null }).alias
}

// Ghi thông tin học tập. Gửi ngành chứ không gửi khoa: backend suy khoa từ ngành. Lỗi 400 mang detail
// tiếng Việt ("Ngành không hợp lệ.", "Năm nhập học không hợp lệ.").
export function updateStudyProfile(body: { school: School; major_id?: string | null; entry_year?: number | null }): Promise<StudyProfile> {
  return sendJson<StudyProfile>('/auth/me/study-profile', 'PUT', body)
}

// `next` = đường dẫn nội bộ muốn quay lại sau đăng nhập (vd '/admin'). Backend validate lại để tránh open-redirect.
export function googleLoginUrl(next?: string): string {
  const base = `${API_BASE}/auth/google`
  return next ? `${base}?next=${encodeURIComponent(next)}` : base
}

// Đổi mã một lần (sau OAuth redirect) lấy JWT — token không còn nằm trong URL.
export async function exchangeCode(code: string): Promise<string> {
  const res = await fetch(`${API_BASE}/auth/exchange`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code }),
  })
  if (!res.ok) throw await buildApiError(res, 'Đổi mã đăng nhập thất bại')
  return ((await res.json()) as { token: string }).token
}

// Dựng lỗi thân thiện cho upload/label/exchange: 401 → nhắc đăng nhập lại; còn lại ưu tiên `detail`
// từ backend (vd câu rate-limit khi 429), thiếu thì dùng `fallback` rồi tới mã trạng thái.
async function buildApiError(res: Response, fallback?: string): Promise<ApiError> {
  if (res.status === 401) {
    return new ApiError(401, 'Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại.')
  }
  let detail = ''
  try {
    detail = ((await res.json()) as { detail?: string })?.detail ?? ''
  } catch {
    /* body không phải JSON — bỏ qua */
  }
  return new ApiError(res.status, detail || fallback || `${res.status} ${res.statusText}`)
}

// Lỗi cho form đăng nhập/đăng ký: KHÔNG dùng buildApiError vì nó ghi đè mọi 401 thành
// "Phiên đăng nhập đã hết hạn…" — sai ngữ cảnh với 401 sai-mật-khẩu. Đọc `detail` thô từ backend.
async function authError(res: Response, fallback: string): Promise<ApiError> {
  let detail = ''
  try {
    detail = ((await res.json()) as { detail?: string })?.detail ?? ''
  } catch {
    /* body không phải JSON — bỏ qua */
  }
  return new ApiError(res.status, detail || fallback)
}

// Đăng ký tài khoản email + mật khẩu. Thành công → backend gửi mail xác nhận, KHÔNG trả JWT (phải bấm
// link trong mail rồi mới đăng nhập). Trả email đã chuẩn hóa để hiển thị + resend. Khoa/ngành không hỏi
// ở đây: khai ở thẻ thông tin học tập sau lần đăng nhập đầu.
export async function registerAccount(name: string, email: string, password: string): Promise<{ email: string }> {
  const res = await fetch(`${API_BASE}/auth/register`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, email, password }),
  })
  if (!res.ok) throw await authError(res, 'Đăng ký thất bại, vui lòng thử lại.')
  const data = (await res.json()) as { status: string; email: string }
  return { email: data.email }
}

// Xác nhận email bằng token trong link mail (dùng 1 lần, hạn 24h). Lỗi mang detail tiếng Việt từ backend.
export async function verifyEmail(token: string): Promise<void> {
  const res = await fetch(`${API_BASE}/auth/verify`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token }),
  })
  if (!res.ok) throw await authError(res, 'Xác nhận email thất bại, vui lòng thử lại.')
}

// Gửi lại mail xác nhận. Backend LUÔN trả câu chung (không lộ email nào tồn tại); chỉ 429 khi quá tần suất.
export async function resendVerification(email: string): Promise<void> {
  const res = await fetch(`${API_BASE}/auth/resend`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email }),
  })
  if (!res.ok) throw await authError(res, 'Gửi lại email thất bại, vui lòng thử lại.')
}

// Đăng nhập bằng email + mật khẩu → trả JWT.
export async function passwordLogin(email: string, password: string): Promise<string> {
  const res = await fetch(`${API_BASE}/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  })
  if (!res.ok) throw await authError(res, 'Đăng nhập thất bại, vui lòng thử lại.')
  return ((await res.json()) as { token: string }).token
}

// Yêu cầu email đặt lại mật khẩu. Backend LUÔN trả câu chung (không lộ email nào tồn tại); chỉ 429 khi quá tần suất.
export async function forgotPassword(email: string): Promise<void> {
  const res = await fetch(`${API_BASE}/auth/forgot-password`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email }),
  })
  if (!res.ok) throw await authError(res, 'Gửi yêu cầu thất bại, vui lòng thử lại.')
}

// Đặt mật khẩu mới bằng token trong link mail (dùng 1 lần, hạn 1h). KHÔNG trả token — không auto-login.
export async function resetPassword(token: string, newPassword: string): Promise<void> {
  const res = await fetch(`${API_BASE}/auth/reset-password`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token, new_password: newPassword }),
  })
  if (!res.ok) throw await authError(res, 'Đặt lại mật khẩu thất bại, vui lòng thử lại.')
}

// change-password có 2 nguồn 401 khác hẳn nhau: JWT hết hạn/thiếu (get_current_user, detail tiếng
// Anh "Token expired"/"Not authenticated") vs sai mật khẩu hiện tại (business logic, detail tiếng Việt
// "Mật khẩu hiện tại không đúng."). KHÔNG dùng buildApiError ở đây — nó ghi đè MỌI 401 thành "phiên hết
// hạn", nuốt mất đúng lỗi người dùng cần thấy nhất (gõ sai mật khẩu hiện tại).
async function changePasswordError(res: Response): Promise<ApiError> {
  let detail = ''
  try {
    detail = ((await res.json()) as { detail?: string })?.detail ?? ''
  } catch {
    /* body không phải JSON — bỏ qua */
  }
  if (res.status === 401 && (detail === 'Token expired' || detail === 'Not authenticated')) {
    return new ApiError(401, 'Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại.')
  }
  return new ApiError(res.status, detail || 'Đổi mật khẩu thất bại, vui lòng thử lại.')
}

// Đổi mật khẩu khi đã đăng nhập (hoặc đặt lần đầu nếu tài khoản Google-only, currentPassword = null).
// Backend bump token_version → JWT cũ bị thu hồi ngay; PHẢI setToken() bằng token mới trả về, nếu
// không request tiếp theo dùng token cũ (đã hết hiệu lực) sẽ tự văng người vừa đổi mật khẩu ra /login.
export async function changePassword(currentPassword: string | null, newPassword: string): Promise<void> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`

  const res = await fetch(`${API_BASE}/auth/change-password`, {
    method: 'POST',
    headers,
    body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
  })
  if (!res.ok) throw await changePasswordError(res)
  const { token: newToken } = (await res.json()) as { token: string }
  setToken(newToken)
}

export async function uploadDocument(
  courseId: string,
  facultyId: string | null,       // kho khoa chọn ở form; backend chuẩn hoá (phần trong bộ luôn theo khoa của bộ)
  file: File,
  title?: string,                 // "Tiêu đề tài liệu" — dùng làm tên hiển thị
  ocrLabel?: ExamLabel | null,    // kết quả Gemini thô (lớp OCR) — chỉ đề thi
  finalLabel?: ExamLabel | null,  // giá trị form cuối (người dùng có thể đã sửa) — chỉ đề thi
  docType: DocType = 'exam',      // loại tài liệu
  description?: string,           // mô tả ngắn (mọi loại)
  author?: string,                // tác giả (chỉ 'book')
  sourceKind?: SourceKind | '',   // nguồn giáo trình (chỉ 'book')
  topic?: string,                 // chủ đề/phần (chỉ 'book' self_authored)
  groupId?: string,               // bộ (giáo trình nhiều phần) — phần này thuộc bộ nào
  partOrder?: number,             // thứ tự phần trong bộ
  noteKind?: NoteKind | '',       // loại phần Notes/Code: ghi chép / code (chỉ 'note')
  asAlias?: boolean,              // đăng dưới bí danh (chỉ 'note') — backend snapshot bí danh vào metadata
  autofill?: Record<string, unknown> | null,  // snapshot AI auto-fill (link/phần bộ) → metadata.autofill
): Promise<{ id: string; doc_type: DocType; file_name: string; faculty_id: string; image_url: string | null; url: string | null }> {
  const formData = new FormData()
  formData.append('course_id', courseId)
  if (facultyId) formData.append('faculty_id', facultyId)
  formData.append('file', file)
  formData.append('doc_type', docType)
  if (title && title.trim()) formData.append('title', title.trim())
  if (description && description.trim()) formData.append('description', description.trim())
  if (author && author.trim()) formData.append('author', author.trim())
  if (sourceKind) formData.append('source_kind', sourceKind)
  if (topic && topic.trim() && topic.trim() !== 'Toàn bộ') formData.append('topic', topic.trim())
  if (noteKind) formData.append('note_kind', noteKind)
  if (asAlias) formData.append('as_alias', 'true')
  if (groupId) formData.append('group_id', groupId)
  if (partOrder != null) formData.append('part_order', String(partOrder))
  if (ocrLabel) formData.append('label_ocr', JSON.stringify(ocrLabel))
  if (finalLabel) formData.append('label_user', JSON.stringify(finalLabel))
  if (autofill) formData.append('autofill', JSON.stringify(autofill))

  const headers: Record<string, string> = {}
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`

  const res = await fetch(`${API_BASE}/api/documents`, {
    method: 'POST',
    headers,
    body: formData,
  })
  if (!res.ok) throw await buildApiError(res)
  return res.json()
}

// Tạo một "bộ" (giáo trình/slides nhiều phần) — trả về id để đính các phần qua uploadDocument.
export async function createDocumentGroup(
  courseId: string,
  facultyId: string | null,  // kho khoa chọn ở form; backend chuẩn hoá và trả lại khoa thực tế
  title: string,
  author: string,
  sourceKind: SourceKind | '',
  docType: 'book' | 'slides' | 'note' = 'book',
  asAlias?: boolean,  // bộ Notes/Code: tác giả = bí danh người tạo (backend tự suy, bỏ qua `author` ở trên)
  autofill?: Record<string, unknown> | null,  // snapshot AI auto-fill CẤP BỘ → cột document_groups.autofill
): Promise<DocumentGroup & { faculty_id: string }> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`

  const res = await fetch(`${API_BASE}/api/document-groups`, {
    method: 'POST',
    headers,
    body: JSON.stringify({
      course_id: courseId,
      title,
      author: author || null,
      // Notes/Code không dùng "nguồn" → null; Giáo trình/Slides mặc định 'self_authored'.
      source_kind: docType === 'note' ? null : (sourceKind || 'self_authored'),
      doc_type: docType,
      as_alias: !!asAlias,
      autofill: autofill || null,
      faculty_id: facultyId || null,
    }),
  })
  if (!res.ok) throw await buildApiError(res, 'Tạo bộ tài liệu thất bại')
  return res.json()
}

// Trích nhãn (Gemini) để pre-fill form — KHÔNG lưu gì.
// 'exam' → ExamLabel (header đề thi); 'book'/'slides' → BookLabel (bìa/trang đầu, DOCX/PPTX convert ở backend).
// 'note' → BookLabel (Notes/Code: vở ảnh/PDF đọc trang đầu, code/notebook trích vài dòng/cell đầu; backend tự chọn vision/text).
export async function labelDocument(file: File, docType?: 'exam'): Promise<ExamLabel>
export async function labelDocument(file: File, docType: 'book' | 'slides' | 'note'): Promise<BookLabel>
export async function labelDocument(file: File, docType: DocType = 'exam'): Promise<ExamLabel | BookLabel> {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('doc_type', docType)

  const headers: Record<string, string> = {}
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`

  const res = await fetch(`${API_BASE}/api/documents/label`, {
    method: 'POST',
    headers,
    body: formData,
  })
  if (!res.ok) throw await buildApiError(res)
  return res.json()
}

// Xếp hạng shortlist môn (frontend đã khớp gần đúng) bằng Gemini — phân biệt cùng họ (Giải tích 1/2/3).
// Dùng cho tab Giáo trình: gọi MỘT lần/bộ sau khi các phần đã đọc nhãn. KHÔNG lưu gì.
// Trả mảng {course_code, confidence} đã validate ∈ ứng viên, không trùng, ≤ 8, giảm dần theo confidence.
export async function pickBookCourse(
  subjects: string[],
  topics: string[],
  candidates: { code: string; name: string }[],
  filenames: string[] = [],
): Promise<CourseSuggestion[]> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`

  const res = await fetch(`${API_BASE}/api/documents/pick-course`, {
    method: 'POST',
    headers,
    body: JSON.stringify({ subjects, topics, filenames, candidates }),
  })
  if (!res.ok) throw await buildApiError(res)
  const data = (await res.json()) as { courses?: CourseSuggestion[] }
  return data.courses ?? []
}

// Đọc link Drive để gợi ý loại (BTL vs tự tổng hợp) + môn + mã môn + tác giả + tiêu đề — KHÔNG lưu gì.
// Không phải Drive → is_drive=false. `linkType` không còn ảnh hưởng việc đọc (giữ tham số cho tương thích).
export async function inspectLink(url: string, linkType?: LinkType): Promise<InspectLinkResult> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`

  const res = await fetch(`${API_BASE}/api/documents/inspect-link`, {
    method: 'POST',
    headers,
    body: JSON.stringify(linkType ? { url, link_type: linkType } : { url }),
  })
  if (!res.ok) throw await buildApiError(res)
  return res.json()
}

// Một sự kiện trong luồng NDJSON (mỗi dòng 1 JSON) từ các route stream của backend.
type StreamEvent = { type?: string; step?: string; detail?: string | null; delay?: number; result?: unknown; message?: string }

// Đọc một Response NDJSON: gọi onEvent cho từng object hợp lệ. Dùng chung cho mọi API stream.
// Ném lỗi nếu không có body (caller tự fallback).
async function readNdjson(res: Response, onEvent: (ev: StreamEvent) => void): Promise<void> {
  if (!res.body) throw new Error('stream unavailable')
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buf = ''
  const flush = (raw: string) => {
    const s = raw.trim()
    if (!s) return
    let ev: StreamEvent
    try { ev = JSON.parse(s) as StreamEvent } catch { return }
    onEvent(ev)
  }
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buf += decoder.decode(value, { stream: true })
    let nl: number
    while ((nl = buf.indexOf('\n')) >= 0) {
      flush(buf.slice(0, nl))
      buf = buf.slice(nl + 1)
    }
  }
  flush(buf) // dòng cuối (nếu không kết thúc bằng \n)
}

// Như inspectLink nhưng đọc STREAM tiến trình (NDJSON) để UI hiện từng bước THẬT (đọc cây/đọc báo cáo…).
// `onProgress(step, detail)` được gọi cho mỗi sự kiện; trả về kết quả cuối cùng (InspectLinkResult).
// Bất kỳ lỗi stream nào (không hỗ trợ body, parse hỏng, mạng) → tự fallback sang inspectLink cũ → vẫn auto-fill.
export async function inspectLinkStream(
  url: string,
  linkType: LinkType | undefined,
  onProgress: (step: string, detail?: string | null) => void,
): Promise<InspectLinkResult> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`

  try {
    const res = await fetch(`${API_BASE}/api/documents/inspect-link/stream`, {
      method: 'POST',
      headers,
      body: JSON.stringify(linkType ? { url, link_type: linkType } : { url }),
    })
    if (!res.ok) throw new Error('stream unavailable')
    let result: InspectLinkResult | null = null
    await readNdjson(res, (ev) => {
      if (ev.type === 'progress' && ev.step) onProgress(ev.step, ev.detail ?? null)
      else if (ev.type === 'retry') onProgress('retry', String(ev.delay ?? 0)) // Gemini 503 → đếm ngược + tự thử lại
      else if (ev.type === 'overloaded') onProgress('overloaded') // hết lượt vẫn 503 → báo & điền tay
      else if (ev.type === 'result' && ev.result) result = ev.result as InspectLinkResult
    })
    if (result) return result
    throw new Error('no result in stream')
  } catch {
    return inspectLink(url, linkType) // fallback: vẫn auto-fill, chỉ mất hiệu ứng từng bước
  }
}

// Như labelDocument nhưng đọc STREAM tiến trình gắn nhãn (NDJSON) để UI hiện từng bước THẬT
// (đọc tệp → chuyển đổi Office / trích mã → nhận diện AI). `onProgress(step)` cho mỗi bước.
// Mở stream lỗi/đứt giữa chừng → fallback labelDocument. Stream trả result=null (convert hỏng / thiếu key)
// → NÉM lỗi (thất bại dứt khoát, không chạy lại) để caller xử lý như labelDocument cũ (vốn raise).
export async function labelDocumentStream(file: File, docType: 'exam', onProgress: (step: string, detail?: string) => void): Promise<ExamLabel>
export async function labelDocumentStream(file: File, docType: 'book' | 'slides' | 'note', onProgress: (step: string, detail?: string) => void): Promise<BookLabel>
export async function labelDocumentStream(
  file: File,
  docType: DocType,
  onProgress: (step: string, detail?: string) => void,
): Promise<ExamLabel | BookLabel> {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('doc_type', docType)
  const headers: Record<string, string> = {}
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`

  let res: Response
  try {
    res = await fetch(`${API_BASE}/api/documents/label/stream`, { method: 'POST', headers, body: formData })
    if (!res.ok) throw new Error('stream unavailable')
  } catch {
    return labelDocument(file, docType as 'exam') // không mở được stream → fallback
  }

  let result: ExamLabel | BookLabel | null = null
  let gotResult = false
  try {
    await readNdjson(res, (ev) => {
      if (ev.type === 'progress' && ev.step) onProgress(ev.step)
      else if (ev.type === 'retry') onProgress('retry', String(ev.delay ?? 0)) // Gemini 503 → đếm ngược + tự thử lại
      else if (ev.type === 'overloaded') onProgress('overloaded') // hết lượt vẫn 503 → báo & điền tay
      else if (ev.type === 'result') { gotResult = true; result = (ev.result ?? null) as ExamLabel | BookLabel | null }
    })
  } catch {
    return labelDocument(file, docType as 'exam') // stream đứt giữa chừng → chạy lại
  }
  if (gotResult) {
    if (result) return result
    throw new Error('no label') // result=null: thất bại dứt khoát (giống labelDocument raise) → caller catch
  }
  return labelDocument(file, docType as 'exam') // không có result event → fallback
}

// Đăng một tài liệu loại 'link' (không có tệp): URL + tiêu đề + tác giả + loại con (drive_btl/self_compiled).
// Tự tổng hợp nhiều môn → gọi hàm này N lần (mỗi môn 1 lần) với multiCourse=true + alsoCourses (mã môn anh em).
export async function uploadLink(
  courseId: string,
  facultyId: string | null,      // kho khoa chọn ở form; môn nào khoa này không học thì backend tự rơi về khoa hợp lệ
  url: string,
  title: string,
  authors: string[],
  linkType: LinkType,
  description?: string,
  multiCourse?: boolean,      // tài liệu tự tổng hợp nhiều môn: bản ghi này thuộc 1 trong N môn
  alsoCourses?: string[],     // mã các môn ANH EM (để badge hiện "cũng thuộc…")
  autofill?: Record<string, unknown> | null,  // snapshot AI auto-fill → metadata.autofill (giống nhau cho mọi bản ghi đa môn)
  thumbnailUrl?: string | null,  // ảnh xem trước đã đọc lúc inspect (thumbnailLink Drive) → metadata.thumbnail, hotlink thẳng
): Promise<{ id: string; doc_type: DocType; file_name: string; faculty_id: string; image_url: string | null; url: string | null; thumbnail_url: string | null }> {
  const formData = new FormData()
  formData.append('course_id', courseId)
  if (facultyId) formData.append('faculty_id', facultyId)
  formData.append('doc_type', 'link')
  formData.append('url', url.trim())
  formData.append('link_type', linkType)
  if (thumbnailUrl) formData.append('thumbnail_url', thumbnailUrl)
  if (title && title.trim()) formData.append('title', title.trim())
  if (description && description.trim()) formData.append('description', description.trim())
  const cleanAuthors = authors.map((a) => a.trim()).filter(Boolean)
  if (cleanAuthors.length) formData.append('authors', JSON.stringify(cleanAuthors))
  if (multiCourse) {
    formData.append('multi_course', 'true')
    const sibs = (alsoCourses ?? []).map((c) => c.trim()).filter(Boolean)
    if (sibs.length) formData.append('also_courses', JSON.stringify(sibs))
  }
  if (autofill) formData.append('autofill', JSON.stringify(autofill))

  const headers: Record<string, string> = {}
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`

  const res = await fetch(`${API_BASE}/api/documents`, {
    method: 'POST',
    headers,
    body: formData,
  })
  if (!res.ok) throw await buildApiError(res)
  return res.json()
}

// Gửi phản hồi về chất lượng auto-fill cho tài liệu/bộ vừa đăng. Backend tự đọc metadata AI dự đoán vs
// user sửa (lớp 2) qua tham chiếu refId rồi snapshot → chỉ cần gửi tham chiếu + sentiment + lý do + nhận xét.
export async function sendAutofillFeedback(
  refKind: 'document' | 'group',
  refId: string,
  sentiment: 'like' | 'dislike',
  reasons: string[],
  comment: string,
): Promise<{ ok: boolean; id: string }> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`

  const res = await fetch(`${API_BASE}/api/autofill-feedback`, {
    method: 'POST',
    headers,
    body: JSON.stringify({
      ref_kind: refKind,
      ref_id: refId,
      sentiment,
      reasons,
      comment: comment.trim() || null,
    }),
  })
  if (!res.ok) throw await buildApiError(res, 'Gửi góp ý thất bại')
  return res.json()
}

// Soft-delete tài liệu ("ngừng chia sẻ"): backend ẩn khỏi mọi trang nhưng giữ bản ghi để phân tích.
// Chỉ chủ sở hữu gọi được; không phải chủ / không tồn tại → 404.
export async function deleteDocument(id: string): Promise<{ ok: boolean }> {
  const headers: Record<string, string> = {}
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`
  const res = await fetch(`${API_BASE}/api/documents/${id}`, { method: 'DELETE', headers })
  if (!res.ok) throw await buildApiError(res, 'Ngừng chia sẻ tài liệu thất bại')
  return res.json()
}

/** Bình chọn 👍/👎 một tài liệu, kể cả tài liệu của chính mình. Bấm lại đúng chiều đang chọn → gỡ
 *  phiếu; bấm chiều còn lại → đổi chiều. Tự vote không được tính vào điểm chọn bản đại diện khi trùng
 *  content_hash (xem routes/documents.py::list_documents). */
export async function voteDocument(
  id: string,
  vote: 'up' | 'down',
): Promise<{ upvotes: number; downvotes: number; my_vote: 'up' | 'down' | null }> {
  return sendJson(`/api/documents/${id}/vote`, 'POST', { vote })
}

// ── Truy hồi RAG (GĐ1b — chỉ admin) ──────────────────────────────────────────

// Tìm tài liệu: backend tách bộ lọc (môn/loại đề/năm/kỳ/mã đề) khỏi câu hỏi bằng luật cứng rồi
// chạy 2 kênh — metadata (SQL, TOÀN thư viện) + vector (chỉ tài liệu đã chunk). Chưa sinh câu trả lời.
// limit bỏ trống → backend dùng mặc định 8 (JSON.stringify tự bỏ key undefined).
export async function searchDocs(query: string, limit?: number): Promise<ChatSearchResult> {
  return sendJson<ChatSearchResult>('/api/chat/search', 'POST', { query, limit })
}

export function fileUrl(relPath: string): string {
  if (relPath.startsWith('http')) return relPath
  if (relPath.startsWith('/files/')) return `${API_BASE}${relPath}`
  return `${API_BASE}/files/${relPath}`
}

// Ảnh trang đầu của 1 tài liệu PDF, dựng trực tiếp từ file gốc (backend: GET /documents/{id}/thumbnail).
// Public, không cần token — giống fileUrl.
export function pdfThumbnailUrl(documentId: string, width = 900): string {
  return `${API_BASE}/api/documents/${documentId}/thumbnail?w=${width}`
}

// Ảnh 1 trang của PDF gốc, pageIdx đếm từ 0 (backend: GET /documents/{id}/pages/{n}). Dùng ở
// /documents/:id trên máy cảm ứng, nơi iframe PDF không cuộn được qua các trang. Public như trên.
export function pdfPageUrl(documentId: string, pageIdx: number, width = 1200): string {
  return `${API_BASE}/api/documents/${documentId}/pages/${pageIdx}?w=${width}`
}

// ── Chat có sinh câu trả lời (GĐ2 + F1) ──────────────────────────────────────

export type ChatTurn = { role: 'user' | 'model'; content: string }

// Sáu sự kiện `/api/chat` phát ra, khớp 1-1 với `routes/chat.py::gen()` và `answering.stream_answer`.
// CỐ Ý không dùng chung `StreamEvent` ở trên: kiểu đó đóng khuôn theo stream label/inspect
// (step/detail/result) và chat không có nổi một trường nào trùng.
export type ChatStreamEvent =
  // Sự kiện ĐẦU TIÊN. Mang cả `budget` lẫn `conversation_id` vì người dùng có thể ngắt giữa chừng —
  // lúc đó `done` không bao giờ tới nhưng lượt dở vẫn đã được ghi sổ và gắn vào hội thoại này.
  | {
      type: 'filters'
      filters: ChatFilters
      relaxed: string[]
      used_vector: boolean
      semantic: string | null
      mode: 'generate' | 'list'
      // null = câu đem đi tìm KHÔNG khác câu đã gõ, tức không có gì để nói thêm. Khác `rewrite_status`:
      // lượt chỉ đổi ô lọc vẫn là "rewritten" ở backend nhưng câu chữ thì y nguyên.
      rewritten: string | null
      budget: 'chung' | 'nguoi' | null  // null = chưa chạm trần chi tiêu
      conversation_id: string
      pham_vi: ChatPhamVi | null        // null CHỈ ở lượt đọc lại; lượt đang chạy luôn có object
    }
  | {
      type: 'sources'
      sources: ChatSource[]
      notice: string | null
      // File đính kèm có đoạn trong lời nhắc lượt này (Plan B). Backend luôn gửi khoá này; `?` chỉ để
      // bản backend cũ không làm vỡ kiểu.
      attachments?: ChatAttachmentSource[]
      // Lượt có file nhưng file không được dùng (hết hạn mức, lượt `list`…). null = không có gì để nói.
      attachment_notice?: string | null
    }
  | { type: 'retry'; delay: number }    // Gemini quá tải — phát TRƯỚC mỗi lần chờ
  | { type: 'delta'; text: string }
  | { type: 'error'; message: string }
  | {
      type: 'done'
      citations: number[]
      dropped: number[]
      model: string | null
      answer_id: string                 // khoá để chấm 👍/👎 (POST /api/chat/feedback)
      finish_reason: string | null      // 'MAX_TOKENS' = câu trả lời BỊ CẮT, phải nói ra
      usage: { prompt_tokens: number | null; output_tokens: number | null; ttft_ms: number | null }
      // Hạn mức còn lại ĐÃ TRỪ chính lượt này. Đi kèm `done` chứ không phải gọi lại
      // `layHanMuc()`: dòng sổ cái của lượt này được ghi SAU khi `done` bay đi, nên hỏi lại ngay
      // lúc đó là đua với backend và đọc phải sổ cũ (xem `budget.cong_luot`).
      han_muc: ChatHanMuc
    }

/** Hạn mức token còn lại của CHÍNH người đang đăng nhập — 2 SỐ TÁCH BIỆT, không có token thô của hệ.
 *
 *  🚨 Từ 21/08/2026: hạn mức CÁ NHÂN không còn theo NGÀY nữa (xem `budget.py` — thay đổi nghiệp vụ
 *  lớn). Giờ có đúng 2 khái niệm, luật chặn khác hẳn nhau nên KHÔNG gộp lại thành một số/một thanh:
 *
 *  `ky`: hạn mức MIỄN PHÍ theo KỲ HỌC (reset đầu kỳ 1: 01/01, đầu kỳ 2: 26/07 — không phải hằng ngày).
 *  `null` khi admin/không giới hạn.
 *
 *  `thuong`: số dư KHO thưởng điểm-đóng-góp (tích luỹ, KHÔNG reset theo kỳ). Kho được TIÊU TRƯỚC free-
 *  kỳ, và KHÔNG bị chặn bởi trần vận hành toàn hệ. `null` khi admin/không giới hạn, `undefined`/thiếu
 *  field ⇒ coi như chưa có gì.
 *
 *  🚨 Bổ sung 28/08/2026 — SUẤT RÚT KHO THEO NGÀY. Kho vẫn miễn trừ trần toàn hệ, nhưng mỗi ngày chỉ
 *  rút được tối đa `tran_ngay` token từ kho (giờ VN, đặt lại nửa đêm). Nên "còn kho" KHÔNG còn đồng
 *  nghĩa với "vẫn hỏi được": điều kiện đúng là **`con_hom_nay > 0`**. Hết suất mà kho vẫn còn tiền thì
 *  lượt đó tự chuyển sang tiêu free-kỳ, không bị chặn hẳn.
 *    · `so_du`          — số dư THẬT, để hiện "Kho đóng góp: X token". Có thể ÂM (Đợt 18.2): đang nợ vì
 *                         thưởng bị thu hồi sau khi đã tiêu; thanh bên chỉ hiện dòng kho khi > 0.
 *    · `da_rut_hom_nay` — đã rút bao nhiêu hôm nay; cùng `tran_ngay` thì vẽ được thanh suất ngày.
 *    · `con_hom_nay`    — `min(so_du, tran_ngay - da_rut_hom_nay)`, backend tính sẵn, đừng tính lại.
 */
export type ChatHanMuc = {
  khong_gioi_han: boolean
  ky: { con_lai: number; tran: number } | null
  thuong: { so_du: number; da_rut_hom_nay: number; con_hom_nay: number; tran_ngay: number } | null
}

/** Thông báo "vừa được cấp thưởng" — CHỈ đi kèm `layHanMuc()` (lúc tải trang), không có ở event
 *  `done`. `null` = không có gì cấp trong 12h gần nhất, đừng hiện banner rỗng. */
export type ChatThongBaoGanDay = { tong: number; so_luong: number } | null

export type ChatRequest = {
  query: string
  history?: ChatTurn[]        // lịch sử NGUYÊN VĂN — backend tự bóc marker (answering._cat_lich_su)
  prev_filters?: unknown      // object `filters` của lượt trước, để giải "năm ngoái" → "2022-2023"
  conversation_id?: string | null  // null/bỏ trống ⇒ mở hội thoại MỚI
  // TÊN các tiêu chí người dùng bỏ bằng cách bấm ✕ trên chip. 🚨 CHỈ tên trường, không bao giờ là
  // giá trị — backend không nhận giá trị lọc do client gửi (xem `ChatBody.prev_filters` ở
  // routes/chat.py). Tên ngoài {exam_type, academic_year, semester, exam_code} bị bỏ qua im lặng.
  bo_qua?: string[]
}

/** Hỏi chatbot, đọc luồng NDJSON, gọi `onEvent` cho từng sự kiện.
 *
 *  🚨 Đường DỪNG nằm ở `fetch(signal)`, không ở `readNdjson`. Khi abort, `reader.read()` ném
 *  AbortError, `readNdjson` để lỗi nổi lên và hàm này nuốt nó rồi trả về bình thường. Nhờ vậy
 *  `readNdjson` KHÔNG phải đổi một dòng nào — `inspectLinkStream` và `labelStream` đang dùng chung.
 *
 *  ⚠ Dừng KHÔNG hoàn lại token. Backend bắt CancelledError, giữ phần đã sinh và vẫn ghi sổ
 *  (`error='client_disconnected'`) — mà sổ cái đó chính là trần chi tiêu. Giao diện đừng ngụ ý ngược lại.
 *
 *  401 ném ApiError để nơi gọi đẩy người dùng sang /login thay vì hiện một lỗi vô nghĩa.
 */
export async function chatStream(
  body: ChatRequest,
  onEvent: (ev: ChatStreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`

  const res = await fetch(`${API_BASE}/api/chat`, {
    method: 'POST',
    headers,
    body: JSON.stringify(body),
    signal,
  })
  if (!res.ok) throw await buildApiError(res, 'Không hỏi được trợ giảng')

  try {
    await readNdjson(res, (ev) => onEvent(ev as unknown as ChatStreamEvent))
  } catch (err) {
    // Người dùng bấm Dừng → kết thúc êm. Mọi lỗi khác vẫn phải nổi lên.
    if (signal?.aborted || (err instanceof DOMException && err.name === 'AbortError')) return
    throw err
  }
}

// ── Hội thoại lưu vĩnh viễn + phản hồi 👍/👎 (F1 backend, F2b giao diện) ─────

export type ChatConversation = {
  id: string
  // Lúc tạo: cắt từ câu hỏi đầu tiên ở BACKEND (conversations.dat_ten) — đừng dựng lại ở client.
  // Người dùng đổi được qua `updateConversation`; hỏi tiếp không ghi đè.
  title: string
  created_at: string
  so_luot: number
  luot_cuoi: string      // thời điểm lượt gần nhất; danh sách xếp theo cột này, không theo created_at
  pinned_at: string | null   // null = chưa ghim; nhóm "Đã ghim" xếp theo cột này, ghim sau đứng trên
}

export type ChatFeedback = {
  sentiment: 'up' | 'down'
  reasons: string[]
  comment: string | null
}

/** Một lượt ĐỌC LẠI từ lịch sử (`GET /api/chat/conversations/{id}`).
 *
 *  Cố ý KHÔNG dùng chung kiểu với lượt đang chạy: lượt cũ đã xong nên không có `delta`/`retry`/
 *  `finish_reason`, còn bù lại nó mang `feedback` và `answer_id` sẵn. Gộp hai thứ vào một kiểu là
 *  đẻ ra một đống trường optional mà không chỗ nào biết khi nào chúng có mặt.
 *
 *  ⚠ `sources[].chunks` rỗng ở lượt trước migration 044 (08/08/2026) — snapshot đoạn trích chỉ có từ
 *  đó trở đi, và CỐ Ý không backfill. Giao diện phải nói ra thay vì hiện một thẻ trống.
 */
export type ChatHistoryTurn = {
  answer_id: string
  query: string
  answer: string | null            // null = lượt 'list', lượt bị trần chặn, hoặc lượt hỏng
  citations: number[]
  dropped: number[]
  source_ids: string[]
  context_ids: string[]
  filters: ChatFilters | null      // bộ lọc ĐÃ GIẢI — gửi ngược lên làm prev_filters cho câu hỏi tiếp
  // Đi CÙNG `filters`, không tách rời: giao diện hiện bộ lọc thành chip, mà tiêu chí trong đây là
  // tiêu chí thang nới lỏng ĐÃ BỎ. Thiếu nó thì cuộc mở lại hiện một bộ lọc chưa từng chạy.
  relaxed: string[]
  mode: 'generate' | 'list'
  used_vector: boolean
  budget: 'chung' | 'nguoi' | null
  ngat_giua_chung: boolean         // người dùng bấm Dừng / đóng tab giữa lượt
  model: string | null
  created_at: string
  sources: ChatSource[]
  feedback: ChatFeedback | null    // null = chưa chấm
  // File có đoạn trong lời nhắc của lượt này, cùng hình dạng với event `sources.attachments`.
  // Lượt trước Plan B không có trường này.
  attachment_sources?: ChatAttachmentSource[]
}

/** Số cuộc backend trả mỗi lần gọi `listConversations`. 🚨 Phải khớp `conversations.MAX_DANH_SACH`:
 *  trang nhận về ĐỦ số này nghĩa là có thể còn cuộc cũ hơn (hiện nút "Xem thêm"), thiếu là đã hết. */
export const CONVERSATION_PAGE_SIZE = 50

/** Độ dài tối đa của tên hội thoại, cả tên tự động lẫn tên đặt tay. 🚨 Phải khớp `conversations.MAX_TITLE`. */
export const CONVERSATION_TITLE_MAX = 80

/** Số cuộc ghim tối đa mỗi người. 🚨 Phải khớp `conversations.MAX_GHIM`: đủ số này thì mục "Ghim" mờ đi,
 *  nếu lệch thì server vẫn trả 409 và người dùng chỉ thấy dòng lỗi. */
export const MAX_PINNED = 10

/** `pinned` chỉ có dữ liệu ở trang đầu (gọi không kèm `before`); trang sau luôn là `[]`. Cuộc đang ghim
 *  VẪN có mặt trong `conversations` của trang chứa nó: con trỏ "Xem thêm" phải đi qua nó như thường. */
export type ConversationPage = {
  conversations: ChatConversation[]
  pinned: ChatConversation[]
}

/** `before` = `luot_cuoi` của cuộc cuối đang có; backend lấy những cuộc CŨ HƠN hẳn mốc đó (`<`). */
export async function listConversations(before?: string): Promise<ConversationPage> {
  const q = before ? `?before=${encodeURIComponent(before)}` : ''
  return sendJson<ConversationPage>(`/api/chat/conversations${q}`, 'GET')
}

/** Đổi tên và/hoặc ghim, bỏ ghim → dòng mới từ server. Lỗi là `ApiError` mang `detail` tiếng Việt:
 *  400 tên không hợp lệ, 404 không thấy hội thoại, 409 đã ghim đủ `MAX_PINNED`. */
export async function updateConversation(
  id: string, patch: { title?: string; pinned?: boolean },
): Promise<ChatConversation> {
  const r = await sendJson<{ conversation: ChatConversation }>(
    `/api/chat/conversations/${id}`, 'PATCH', patch,
  )
  return r.conversation
}

/** Hạn mức còn lại lúc NẠP TRANG. Sau mỗi lượt thì lấy từ event `done` — xem `ChatHanMuc`.
 *
 *  `thong_bao_gan_day` CHỈ có ở đây (không có ở event `done`) — xem `ChatThongBaoGanDay`. */
export async function layHanMuc(): Promise<ChatHanMuc & { thong_bao_gan_day: ChatThongBaoGanDay }> {
  return sendJson<ChatHanMuc & { thong_bao_gan_day: ChatThongBaoGanDay }>('/api/chat/budget/me', 'GET')
}

export async function getConversation(id: string): Promise<ChatHistoryTurn[]> {
  const r = await sendJson<{ id: string; turns: ChatHistoryTurn[] }>(
    `/api/chat/conversations/${id}`, 'GET',
  )
  return r.turns
}

/** Xoá MỀM. Lượt hỏi vẫn nằm nguyên trong sổ cái — xoá hội thoại KHÔNG hoàn lại hạn mức token
 *  (app/budget.py + migration 043). Đừng hứa ngược lại với người dùng ở nhãn nút. */
export async function deleteConversation(id: string): Promise<void> {
  await sendJson<{ ok: boolean }>(`/api/chat/conversations/${id}`, 'DELETE')
}

/** Chấm 👍/👎 một câu trả lời. Gọi lại = đổi ý (backend upsert theo answer_id + người chấm).
 *  Backend tự đọc nội dung câu trả lời từ DB để snapshot — client không gửi lên được. */
export async function sendChatFeedback(
  answerId: string,
  sentiment: 'up' | 'down',
  reasons: string[] = [],
  comment?: string,
): Promise<void> {
  await sendJson<{ ok: boolean }>('/api/chat/feedback', 'POST', {
    answer_id: answerId, sentiment, reasons, comment: comment || null,
  })
}

// ── Panel Hỏi AI trên trang tài liệu (migration 093, routes/document_ai.py) ──

/** Trạng thái bản đọc của tài liệu (`document_reader.read_state`).
 *  `none`: chưa người đăng nhập nào mở panel; khách vào trang KHÔNG kích hoạt đọc. */
export type DocumentReadStatus =
  'ready' | 'updating' | 'unsupported' | 'none' | 'queued' | 'extracting' | 'embedding' | 'failed'

export type DocumentReadState = {
  status: DocumentReadStatus
  source: 'corpus' | 'read' | null
  page_count: number | null     // null: file chữ (không có trang), hoặc chưa đọc xong
  // `unsupported`: link | format. `failed`: mã lỗi của `document_reader.process`. `user_day_cap`: người này đã
  // kích hoạt đủ số tài liệu mới hôm nay (đi kèm status `none`).
  reason: string | null
  partial: boolean              // bản đọc bỏ sót trang (trần vision, trang hỏng) hoặc bị cắt ở trần ký tự
}

/** Tóm tắt + 3 câu gợi ý đã cache (`document_study`). `summary` null khi tài liệu có mô tả: mô tả luôn thắng. */
export type DocumentStudy = {
  status: 'generating' | 'ready' | 'failed'
  summary: string | null
  questions: string[]
}

export type DocumentAiState = { read: DocumentReadState; study: DocumentStudy | null }

/** Một đoạn tài liệu của lượt. Không bao giờ có điểm. `content` chỉ có ở lượt hạ cấp (`mode === 'list'`): khi đó
 *  các đoạn chính là thứ lượt đó giao. */
export type DocumentExcerpt = {
  n: number
  page_from: number | null
  page_to: number | null
  heading_path: string | null
  content?: string
}

/** NDJSON của `POST /api/documents/{id}/ai/chat` (`document_chat.stream_turn`):
 *  `start` → `excerpts` → (`notice` | `delta`* `retry`* `error`?) → `done`. */
export type DocumentChatEvent =
  // ĐẦU TIÊN, mang `conversation_id` vì người dùng ngắt giữa chừng thì `done` không tới.
  | { type: 'start'; conversation_id: string; mode: 'generate' | 'list'; budget: 'chung' | 'nguoi' | null }
  | { type: 'excerpts'; excerpts: DocumentExcerpt[] }
  | { type: 'notice'; message: string }      // chỉ lượt hạ cấp
  | { type: 'retry'; delay: number }
  | { type: 'delta'; text: string }
  | { type: 'error'; message: string }
  | {
      type: 'done'
      answer_id: string
      citations: number[]
      dropped: number[]
      finish_reason: string | null
      han_muc: ChatHanMuc
    }

/** Một lượt đọc lại (`GET /api/documents/{id}/ai/conversation`). Không phơi thông điệp lỗi thô: `failed` = lượt sinh
 *  không ra chữ nào, `interrupted` = người dùng dừng giữa chừng. */
export type DocumentChatTurn = {
  answer_id: string
  query: string
  answer: string | null
  citations: number[]
  dropped: number[]
  mode: 'generate' | 'list'
  finish_reason: string | null
  excerpts: DocumentExcerpt[]
  budget: 'chung' | 'nguoi' | null
  notice: string | null
  interrupted: boolean
  failed: boolean
  feedback: ChatFeedback | null
  created_at: string
}

/** Khách lẫn người đăng nhập. KHÔNG kích hoạt đọc. */
export function documentAi(documentId: string): Promise<DocumentAiState> {
  return sendJson<DocumentAiState>(`/api/documents/${documentId}/ai`, 'GET')
}

/** Panel vừa mở (người đăng nhập): tạo bản đọc nếu chưa có, sinh tóm tắt nếu chưa có. Idempotent. */
export function requestDocumentRead(documentId: string): Promise<DocumentAiState> {
  return sendJson<DocumentAiState>(`/api/documents/${documentId}/ai/read`, 'POST')
}

/** Cuộc gần nhất của chính mình trên tài liệu này; chưa có thì `id` null. */
export function documentAiConversation(documentId: string): Promise<{ id: string | null; turns: DocumentChatTurn[] }> {
  return sendJson<{ id: string | null; turns: DocumentChatTurn[] }>(
    `/api/documents/${documentId}/ai/conversation`, 'GET',
  )
}

/** Một lượt hỏi về tài liệu. Đường dừng và cách nuốt AbortError y như `chatStream`. Lỗi trước khi stream (409 bản
 *  đọc chưa xong, 429 tần suất, 404 hội thoại không hợp lệ, 401) ném `ApiError` mang `detail` tiếng Việt. */
export async function documentAiChatStream(
  documentId: string,
  body: { query: string; conversation_id: string | null },
  onEvent: (ev: DocumentChatEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`

  const res = await fetch(`${API_BASE}/api/documents/${documentId}/ai/chat`, {
    method: 'POST',
    headers,
    body: JSON.stringify(body),
    signal,
  })
  if (!res.ok) throw await buildApiError(res, 'Không hỏi được AI')

  try {
    await readNdjson(res, (ev) => onEvent(ev as unknown as DocumentChatEvent))
  } catch (err) {
    if (signal?.aborted || (err instanceof DOMException && err.name === 'AbortError')) return
    throw err
  }
}

// ── PDF đính kèm trong chat (Plan B, routes/chat_attachments.py) ─────────────

// uploaded → extracting → embedding → ready; hỏng ở bước nào cũng ra failed (kèm error_code/error_message).
export type ChatAttachmentStatus = 'uploaded' | 'extracting' | 'embedding' | 'ready' | 'failed'

// Khớp `attachment_pipeline._new_stats`. `skipped` theo lý do → danh sách số trang (đếm từ 1) bị bỏ.
export type ChatAttachmentStats = {
  pages?: number
  pages_text_layer?: number
  pages_vision?: number
  pages_skipped?: number
  skipped?: Record<string, number[]>
  truncated?: boolean          // chữ vượt trần ký tự của file, phần đuôi bị cắt
  total_chars?: number
  n_chunks?: number
}

// Một dòng `chat_attachments`, khớp `chat_attachments._dong`. `stats` null khi chưa xử lý xong lần nào.
export type ChatAttachment = {
  id: string
  conversation_id: string
  file_name: string
  size_bytes: number
  page_count: number
  status: ChatAttachmentStatus
  error_code: string | null
  error_message: string | null
  stats: ChatAttachmentStats | null
  created_at: string
}

export type ChatAttachmentChunk = {
  chunk_index: number
  page_from: number | null
  page_to: number | null
  heading_path: string | null
  content: string               // có dòng ngữ cảnh `[tên file · tr. a–b · mục]` ở đầu, như lúc embed
}

// Thẻ nguồn của một file trong một lượt (`routes/chat.py::_the_file`). `cite_index` là số `[^n]` BỀN theo
// hội thoại; `deleted` = file đã gỡ sau lượt đó (số vẫn giữ). `file_name` null khi dòng file không còn.
export type ChatAttachmentSource = {
  cite_index: number | null
  attachment_id: string
  file_name: string | null
  deleted: boolean
  chunks: ChatAttachmentChunk[]
}

// Lỗi của /api/chat/attachments: `detail = {code, message}`, message đã có sẵn số trần thật. 401 của
// get_current_user và 429 của ratelimit vẫn là chuỗi. 413 trên prod do Caddy chặn trước, body không phải JSON.
async function attachError(res: Response): Promise<ApiError> {
  if (res.status === 401) {
    return new ApiError(401, 'Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại.')
  }
  let detail: unknown = null
  try {
    detail = ((await res.json()) as { detail?: unknown })?.detail ?? null
  } catch {
    /* body không phải JSON — bỏ qua */
  }
  if (detail && typeof detail === 'object') {
    const d = detail as { code?: string; message?: string }
    const err = new ApiError(res.status, d.message || `${res.status} ${res.statusText}`)
    err.code = d.code
    return err
  }
  if (typeof detail === 'string' && detail) return new ApiError(res.status, detail)
  if (res.status === 413) return new ApiError(413, 'File quá lớn.')
  return new ApiError(res.status, `${res.status} ${res.statusText}`)
}

async function attachRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {}
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`
  const res = await fetch(`${API_BASE}${path}`, { ...init, headers })
  if (!res.ok) throw await attachError(res)
  return res.json()
}

/** Gửi một PDF. `conversationId` null ⇒ backend tạo hội thoại mới tên = tên file. 202 rồi xử lý nền;
 *  `duplicate` = file này đã có trong hội thoại (200, không xử lý lại, `attachment` là dòng cũ). */
export async function uploadChatAttachment(
  file: File, conversationId: string | null,
): Promise<{ conversation_id: string; attachment: ChatAttachment; duplicate: boolean }> {
  const formData = new FormData()
  formData.append('file', file)
  if (conversationId) formData.append('conversation_id', conversationId)
  return attachRequest('/api/chat/attachments', { method: 'POST', body: formData })
}

/** File chưa gỡ của một hội thoại, cũ trước. */
export async function listChatAttachments(conversationId: string): Promise<ChatAttachment[]> {
  const r = await attachRequest<{ attachments: ChatAttachment[] }>(
    `/api/chat/attachments?conversation_id=${encodeURIComponent(conversationId)}`,
  )
  return r.attachments
}

/** Gỡ MỀM. Không trả lại lượt tải trong ngày, số `[^n]` của file vẫn giữ trong các câu trả lời cũ. */
export async function deleteChatAttachment(id: string): Promise<void> {
  await attachRequest<{ ok: boolean }>(`/api/chat/attachments/${id}`, { method: 'DELETE' })
}

/** PDF gốc, cần Bearer nên phải tải thành blob rồi mới mở được. Không đi qua `fetchAuthedBlob`: lỗi 404
 *  ở đây là `detail` object, `buildApiError` sẽ in ra "[object Object]". */
export async function fetchChatAttachmentFile(id: string): Promise<Blob> {
  const headers: Record<string, string> = {}
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`
  const res = await fetch(`${API_BASE}/api/chat/attachments/${id}/file`, { headers })
  if (!res.ok) throw await attachError(res)
  return res.blob()
}

// ── Types ────────────────────────────────────────────────────────────────────

// Loại tài liệu (khớp CHECK doc_type ở backend). 'link' không có tệp; còn lại file-based.
export type DocType = 'exam' | 'book' | 'note' | 'link' | 'slides' | 'other'

// Một chunk (= 1 bài) của tài liệu — trả nguyên văn để soi được TẠI SAO nó khớp.
export type ChatChunk = {
  bai_label: string | null
  section: string | null
  chunk_index: number
  content: string
  // true = đúng đoạn mà kênh vector đã khớp. Giao diện mở sẵn đoạn này thay vì đoạn đầu tài liệu;
  // không có nó thì thẻ nguồn hiện câu 1 của đề trong khi sinh viên đang hỏi về câu 4.
  // Vắng mặt ở nguồn chỉ khớp metadata (không đoạn nào được đánh dấu) và ở /api/chat/search.
  khop?: boolean
}

// Kênh đã tìm ra tài liệu này: 'both' = khớp cả bộ lọc lẫn ngữ nghĩa (mạnh nhất) · 'vector' = chỉ
// khớp ngữ nghĩa · 'metadata' = chỉ khớp bộ lọc.
// ⚠ 'metadata' KHÔNG có nghĩa "tài liệu chưa chunk" (sửa 08/08/2026 — 99/119 tài liệu đã chunk).
//   Nó nghĩa là "khớp kênh metadata nhưng trượt kết quả kênh vector", và nhóm đó thường CÓ nội dung.
export type ChatMatch = 'both' | 'vector' | 'metadata'

// 1 tài liệu trong kết quả truy hồi. score = cosine similarity, CÀNG CAO CÀNG KHỚP.
// ⚠ score = null khi kênh vector không chạy (câu thuần metadata) — lúc đó không có gì để chấm.
//   `chunks` rỗng = tài liệu thật sự chưa được chunk, hoặc là nguồn dựng lại của lượt cũ.
export type ChatSource = {
  id: string
  doc_type: DocType
  file_name: string | null
  description: string | null
  image_url: string | null
  url: string | null
  uploaded_at: string
  course: { name: string | null; code: string | null }
  ocr: Record<string, string | number | null> | null
  match: ChatMatch
  score: number | null
  // TOÀN BỘ chunk của tài liệu, theo thứ tự đọc (đổi từ một chunk sang danh sách 08/08/2026, nhóm G).
  // Trung bình 4,6 đoạn/tài liệu; trước đó chỉ đoạn khớp nhất được trả về và đưa vào prompt.
  chunks: ChatChunk[]
  // 🚨 Số dùng trong marker `[^n]` — CHỈ có ở /api/chat (do answering.gan_cite_index đóng dấu),
  // /api/chat/search không gọi hàm đó nên trường này vắng mặt. null = nguồn KHÔNG được phép trích
  // dẫn (chưa chunk, bị cổng liên quan chặn, hoặc bị ngân sách ngữ cảnh cắt).
  // ⚠ Đây KHÔNG phải thứ tự thẻ trên màn hình, và từ 14/08/2026 cũng KHÔNG phải thứ tự trong
  //   context_ids nữa: nó là số BỀN của tài liệu trong cả hội thoại (migration 046). Lượt 3 có thể
  //   mang 2, 7, 9 — không liền mạch, không bắt đầu từ 1. Dò bằng `find(s => s.cite_index === n)`,
  //   đừng đếm thẻ và đừng giả định dải 1..n.
  cite_index?: number | null
  // Chỉ có ở nguồn DỰNG LẠI của lượt cũ (F2b): false = tài liệu không còn trong thư viện.
  available?: boolean
  // true = tài liệu này đến từ lượt TRƯỚC trong cùng hội thoại, không phải kết quả truy hồi của lượt
  // này (14/08/2026). Chỉ để dán nhãn; mọi thứ khác của thẻ nguồn hoạt động y hệt.
  mang_sang?: boolean
}

// Bộ lọc backend tách được từ câu hỏi. Trường null = không nhận ra (⇒ không lọc theo trường đó).
export type ChatFilters = {
  course: { key: string; name: string; code: string } | null
  exam_type: string | null
  academic_year: string | null
  semester: string | null
  exam_code: string | null
}

/** Kho có bao nhiêu tài liệu cho môn này, và bộ lọc giữ lại bao nhiêu (`routes/chat._dem_pham_vi`).
 *
 *  Đây là kênh THỨ HAI, độc lập với câu trả lời của model. Model chỉ nhìn thấy các nguồn lọt bộ lọc
 *  nên nó hay phát biểu về "kho" bằng đúng cái lát cắt đó — đo ngày 10/08/2026: bộ lọc giữ 1/7 đề
 *  Tối ưu hóa, câu trả lời tuyên bố "Kho tài liệu hiện chỉ có…". Backend có dặn model trong
 *  `<pham_vi_tim_kiem>`, nhưng hai con số hiện thẳng trên giao diện thì không phụ thuộc vào việc
 *  model có nghe lời hay không. Chính vì độc lập nên nó mới đáng giá.
 *
 *  ⚠ KHÔNG lưu DB ⇒ lượt ĐỌC LẠI không có. Con số là trạng thái của kho LÚC HỎI; hiện lại số cũ ở
 *  lần đọc sau là một lời nói dối mới, nên thà không hiện.
 */
export type ChatPhamVi = {
  ten_mon: string | null
  tong_mon: number | null  // tổng tài liệu của môn, KHÔNG lọc gì. null = không lọc theo môn
  sau_loc: number | null   // còn lại sau bộ lọc THẬT SỰ đã chạy (tức sau nới lỏng)
  /** false = KHÔNG có tiêu chí nào đang áp. Ba khoá trên khi đó đều null: một con số trên toàn kho
   *  (115 đề) chẳng nói lên điều gì cho người đọc, nên backend cố ý không đếm. Khoá này tồn tại vì
   *  chính ca đó là ca model hay bịa ra một bộ lọc rồi tự thi hành nó. */
  co_loc: boolean
}

export type ChatSearchResult = {
  query: string
  filters: ChatFilters
  relaxed: string[]        // bộ lọc đã phải BỎ vì lọc đủ thì 0 kết quả
  used_vector: boolean     // false = câu thuần metadata, trả bằng SQL, KHÔNG gọi AI
  semantic: string | null  // phần dư ngữ nghĩa sau khi bóc bộ lọc
  notice: string | null    // lời giải thích khi rỗng (vd kho chưa có tài liệu môn đó)
  sources: ChatSource[]
}

// Nguồn của giáo trình (khớp source_kind ở backend).
export type SourceKind = 'published' | 'self_authored'

// Dự đoán "loại tài liệu trông giống gì" (khớp DocTypeGuess ở backend) — Gemini LUÔN điền loại giống
// nhất, kể cả khi nó khớp đúng danh nghĩa đang phân tích; null CHỈ khi nội dung không đủ manh mối để
// nhận dạng bất kỳ loại nào. Nơi tiêu thụ phải tự so sánh với tab/loại hiện tại để biết có lệch hay
// không (xem unanimousDocTypeGuess trong lib/docTypeGuess.ts). KHÔNG gồm 'link' (cơ chế phân tích khác
// hẳn, ngoài phạm vi tính năng này) và KHÔNG gồm 'note' (Notes/Code không tham gia phân loại + cảnh báo
// chuyển tab — backend luôn trả null cho field này khi doc_type='note').
export type PredictedDocType = 'exam' | 'book' | 'slides'

// Loại con của 'link' (khớp metadata.type ở backend): BTL Drive (cây CÓ báo cáo) vs tài liệu tự tổng hợp
// (cây KHÔNG báo cáo) vs 'other' (link ngoài Drive, không auto-fill). 'web' là giá trị CŨ (đã bỏ crawl
// web) — giữ để render bản ghi cũ.
export type LinkType = 'drive_btl' | 'self_compiled' | 'web' | 'other'

// Kết quả đọc link (Drive) để pre-fill form — khớp /documents/inspect-link ở backend.
export type InspectLinkResult = {
  type: LinkType                // tag suy TỪ NỘI DUNG: có báo cáo → drive_btl; không → self_compiled
  is_drive: boolean             // false = URL không phải Drive → FE chặn submit (chỉ nhận link Drive)
  title: string | null
  thumbnail: string | null
  subject_name: string | null   // tên môn Gemini suy → chạy khớp môn như Giáo trình
  subject_terms: string[]       // tên môn/lĩnh vực (cụ thể→tổng quát) để mở rộng pool khớp môn
  topic: string | null
  authors: string[]             // tác giả tài liệu (nhóm làm bài) — sửa được trước khi đăng
  course_codes: string[]        // mã môn 7 ký tự đọc từ cây → đoán tài liệu tự tổng hợp nhiều môn
  subject_folders: { name: string; id: string }[]  // thư mục con tầng 1 (tên + id Drive) → điểm danh đa môn + link
  subject_files: string[]       // file lẻ tầng 1 (cùng tầng folder môn) → khớp môn theo TÊN (mã môn đã vào course_codes)
  description: string | null    // mô tả ngắn LLM tự sinh → pre-fill ô Mô tả (chỉ khi đang trống)
  confidence: number
}

// Loại phần trong bộ Notes/Code (khớp note_kind ở backend): ghi chép môn học vs code thực hành.
export type NoteKind = 'lecture_note' | 'practice_code'

// Một "bộ" tài liệu nhiều phần (khớp document_groups ở backend). Tác giả + tên bộ sống ở đây;
// mỗi phần (document) chỉ giữ metadata.topic làm nhãn + part_order để sắp thứ tự.
export type DocumentGroup = {
  id: string
  course_id: string
  doc_type: 'book' | 'slides' | 'note'
  title: string
  author: string | null
  source_kind: SourceKind | null  // nguồn của bộ (mặc định self_authored)
  created_by_name: string | null  // tên người tạo bộ (để hiển thị "do … góp")
  part_count: number
  my_last_contribution_at: string | null  // lần gần nhất user hiện tại tạo/góp phần vào bộ này
}

// Kết quả auto-labeling bìa sách từ Gemini (khớp BookLabel ở backend).
export type BookLabel = {
  title: string | null
  subject_name: string | null  // tên môn học (tách khỏi title) — để ghép tiêu đề + khớp môn
  subject_terms: string[]      // tên môn/lĩnh vực (cụ thể→tổng quát) để mở rộng pool khớp môn — không dùng cho tiêu đề
  author: string | null
  source_kind: SourceKind | null
  topic: string | null         // chủ đề/phần (thầy cô soạn): "Chương 3: …" / "Bài 5: …" — null nếu trọn bộ
  description: string | null   // mô tả ngắn LLM tự sinh → pre-fill ô Mô tả (chỉ khi đang trống)
  predicted_doc_type?: PredictedDocType | null  // Loại giống nhất theo Gemini (luôn điền, kể cả khi khớp danh nghĩa hiện tại) — null chỉ khi không đủ manh mối nhận dạng
  confidence: number
}

// Một môn trong shortlist gợi ý (khớp pick-course ở backend): mã môn đã validate ∈ ứng viên + độ tin
// cậy riêng (0–1). Mảng trả về xếp giảm dần theo confidence, ≤ 8 — người dùng tự bấm chọn 1.
export type CourseSuggestion = {
  course_code: string
  confidence: number
}

export type RawFaculty = {
  id: string
  name: string
  short_name: string
  icon: string
  section: string
  count: number
}

export type RawCourse = {
  id: string
  name: string
  code: string
  credits: number
  faculty_id: string
  faculty_ids: string[]      // mọi khoa có học môn: khoa phụ trách ∪ khoa của các ngành học môn (view course_faculties)
  description: string
  tags: string[]
  docs: number                              // tổng mọi kho khoa (giao diện không dùng: thẻ môn đếm theo kho)
  docs_by_faculty: Record<string, number>   // số tài liệu của từng kho khoa; khoa vắng mặt = 0 (migration 079)
  sync_group: string | null  // khóa nhóm "dùng chung kho tài liệu" (null = không chia sẻ)
}

// Kết quả auto-labeling từ Gemini (khớp ExamLabel ở backend)
export type ExamLabel = {
  subject_name: string | null
  subject_terms?: string[] | null  // tên môn LLM ĐOÁN từ nội dung câu hỏi (kênh gợi ý — khác subject_name chỉ chép tên in trên đề)
  course_code: string | null
  academic_year: string | null
  semester: string | null
  exam_type: string | null
  credits: number | null
  exam_code: string | null
  duration_min: number | null
  student_track: string | null
  description?: string | null  // mô tả ngắn LLM tự sinh → pre-fill ô Mô tả (chỉ khi đang trống)
  predicted_doc_type?: PredictedDocType | null  // Loại giống nhất theo Gemini (luôn điền, kể cả khi khớp danh nghĩa hiện tại) — null chỉ khi không đủ manh mối nhận dạng
  confidence: number
}

// Giá trị hợp lệ cho 3 trường metadata quyết định mức thưởng đề thi (khớp GET /api/exam-options).
//
// BACKEND LÀ NGUỒN SỰ THẬT — KHÔNG tự tính cửa sổ năm học ở đây. Cùng một công thức chạy hai nơi sẽ
// lệch nhau quanh mốc chuyển năm học (26/08) do múi giờ, khiến người dùng chọn được một năm mà backend
// từ chối rồi âm thầm tụt mức thưởng. Danh sách cứng ở courseMatch.ts chỉ là fallback khi API lỗi.
export type ExamOptions = {
  academic_years: string[]                        // mới nhất đứng trước
  semesters_by_year: Record<string, string[]>     // năm học → các kỳ ĐÃ diễn ra
  // ĐỦ ba kỳ, không cắt theo kỳ đã diễn ra. Form NỘP dùng `semesters_by_year` (không cho khai kỳ
  // chưa xảy ra); form SỬA của admin dùng cái này, vì ở đó "kỳ chưa diễn ra" là một nhãn CHẤM ĐIỂM
  // chứ không phải một giá trị bị cấm.
  semesters: string[]
  exam_types: string[]
}

export async function layExamOptions(): Promise<ExamOptions> {
  return getJson<ExamOptions>('/api/exam-options')
}

// ── OCR toàn văn: duyệt block (admin) ────────────────────────────────────────
// Khớp /api/ocr/* ở backend (routes/ocr.py). bbox = [x0,y0,x1,y1] chuẩn hoá 0–1000
// THEO TỪNG TRỤC, gốc trên-trái → overlay đặt theo % (left = x0/10 %...).

export type OcrVerdict = 'keep' | 'remove' | 'replace'
export type OcrReason = 'handwriting' | 'not_content' | 'ocr_error' | 'unparsed_image' | 'other'

export type OcrBlock = {
  type: string                 // 'text' | 'image' | 'equation' | 'table' | 'code' | ... (MinerU content_list)
  text?: string                // equation ĐÃ kèm $$...$$; text có thể chứa $...$ inline
  bbox?: [number, number, number, number]
  page_idx: number
  text_level?: number          // 1|2 = heading
  img_path?: string            // block 'image'/'table'/'chart': "images/<sha>.jpg" trong ZIP
  table_body?: string          // block 'table': HTML <table>. `text` RỖNG → xem blockText()
  code_body?: string           // block 'code': đã bọc ```lang…```. KHÔNG có `text` → xem blockText()
  sub_type?: string            // block 'code': 'code' | ... (MinerU tự phân loại, hiện không dùng)
  // ⚠️ "caption" ở đây KHÔNG phải chú thích mà là ĐỀ BÀI: MinerU hút đoạn văn ngay trên bảng/hình
  // vào *_caption ("Câu 3. X là đại lượng ngẫu nhiên…") và đoạn ngay dưới vào *_footnote
  // ("a) Kiểm định sự độc lập của X và Y"). Bỏ sót là mất đề bài — xem blockText().
  table_caption?: string[]
  table_footnote?: string[]
  image_caption?: string[]
  image_footnote?: string[]
  chart_caption?: string[]
  chart_footnote?: string[]
  code_caption?: string[]
}

// override_text_level: lớp phủ đổi loại NHỊ PHÂN — 1=Header / 0=ép Text / null=theo tự nhiên
// (type:"header" ∨ text_level). Giá trị 2 chỉ còn vì lịch sử (migration 032); UI chỉ ghi 0/1.
export type OverrideTextLevel = 0 | 1 | 2

export type OcrReviewRow = {
  block_index: number
  verdict: OcrVerdict
  reason: OcrReason | null
  replacement_text: string | null
  override_text_level: OverrideTextLevel | null
  block: OcrBlock              // snapshot lúc duyệt
  reviewed_by: string | null
  reviewed_at: string
  stale: boolean               // gắn với bản blocks cũ (doc đã re-OCR) — chỉ tham khảo
  // Ảnh CẮT TAY (migration 035) cho vùng MinerU gán nhầm thành 'text' nên không cắt crop nào.
  // Chỉ có TÊN, bytes tải riêng qua /api/ocr/<doc>/crop/<image_name>. Sinh bằng
  // `python -m scripts.crop_block --doc <uuid> --block <n>`.
  image_name: string | null
  image_page: number | null
  image_bbox: number[] | null   // hệ 0–1000 mỗi trục, ĐÃ cộng --pad
}

// Block chèn thủ công (MinerU sót) — after_block_index: chèn NGAY SAU block gốc này; -1 = đầu tài liệu.
export type OcrInsert = {
  id: string
  after_block_index: number
  text: string
  text_level: 1 | 2 | null     // null = đoạn thường
  created_at: string
  stale: boolean               // gắn với bản blocks cũ (doc đã re-OCR)
}

export type OcrSignoff = { reviewed_at: string; reviewed_by?: string | null; stale: boolean }

// Ranh giới BÀI (segmentation, migration 033): "một bài BẮT ĐẦU tại item này". Neo vào ĐÚNG MỘT
// block gốc (block_index) hoặc block chèn (insert_id). source='auto' = gợi ý máy (chip ᴬᵁᵀᴼ), chưa
// admin chốt. Mọi item từ ranh giới này tới ngay trước ranh giới kế = 1 bài = 1 chunk (bước embed sau).
export type OcrBaiBoundary = {
  block_index: number | null
  insert_id: string | null
  label: string | null         // "Câu 1" (null = UI tự suy từ text)
  section: string | null       // metadata phần: "trắc nghiệm"/"tự luận"…
  source: 'auto' | 'manual'
  // true = cụm này KHÔNG thành chunk RAG (migration 034) — header/footer/số trang MinerU dồn xuống
  // cuối thứ tự đọc, trước đây rơi vào chunk của câu cuối. Block vẫn còn, chỉ chunker bỏ qua.
  dropped: boolean
  // true = mảnh này TIẾP THEO một mục/chương bị trần MUC_TRAN cắt (book, migration 053) — server
  // chèn đuôi ~300 ký tự (MUC_CHONG_LAN, app/blocks.py) của mảnh liền trước vào đầu nội dung chunk.
  continuation: boolean
  stale?: boolean              // ranh giới đã lưu nhưng gắn bản blocks cũ (chỉ ở `boundaries` từ server)
}

export type OcrReviewData = {
  document_id: string
  image_path: string
  // Quyết định luật dò mốc ở server (routes/ocr.py::_goi_y_moc): 'exam' dò "Câu N", 'book' dò
  // chương/mục, 'slides' gom trang liên tiếp cùng tiêu đề slide. UI ranh giới KHÔNG phân biệt loại —
  // gợi ý về đến đây thì cả ba đã cùng một hình dạng.
  doc_type: string
  content_ocr_status: string
  page_count: number
  updated_at: string
  blocks_hash: string          // client PHẢI echo lại khi ghi (optimistic lock, lệch → 409)
  blocks: OcrBlock[]
  // Block CHƯA có quyết định duyệt nào mà mang nhãn rác (footer/số trang) của loại tài liệu có mặc
  // định bỏ — chunker bỏ chúng theo MẶC ĐỊNH (backend app/blocks.py::is_rac). Trang duyệt vẽ y như
  // verdict='remove' để admin bấm "Giữ" lật lại được. Rỗng với đề thi.
  default_removed_blocks: number[]
  signoff: OcrSignoff | null
  reviews: OcrReviewRow[]
  inserts: OcrInsert[]
  boundaries: OcrBaiBoundary[]     // ranh giới bài ĐÃ LƯU (có cờ stale)
  bai_suggestions: OcrBaiBoundary[] // gợi ý auto tính tại chỗ (chưa lưu, source='auto')
}

export type OcrDocListItem = {
  id: string
  file_name: string | null
  image_path: string | null
  // Bảng duyệt nay trộn đề thi (1-2 trang) với giáo trình (~92 trang) — cùng một dòng nhưng khác
  // hẳn cỡ việc, nên phải phân biệt được bằng mắt.
  doc_type: string
  content_ocr_status: 'pending' | 'done' | 'failed' | 'skipped'
  // Chunk+embed tự chạy ngay sau sign-off (app/chunk_embed_trigger.py) — 'pending' trước khi sign-off
  // KHÔNG có nghĩa "đang chờ chunk", chỉ là giá trị mặc định của cột; UI phải nhìn `signoff` trước.
  embed_status: 'pending' | 'processing' | 'done' | 'failed' | 'skipped'
  chunk_count: number
  page_count: number | null
  block_count: number | null   // null = chưa có kết quả OCR toàn văn (chưa duyệt được)
  reviewed_count: number       // số block đã đánh dấu (chỉ đếm row non-stale)
  removed_count: number
  replaced_count: number
  // MinerU đọc HỎNG cả trang dù content_ocr_status='done' (migration 036) — gần như luôn do ảnh
  // nguồn bị xoay 90°. 'empty' = không ra block nào; 'rotated' = hộp chữ cao hơn rộng nên block
  // trích ra thiếu và sai thứ tự. Chữa bằng `python -m scripts.rotate_source` rồi OCR lại.
  ocr_warning: 'empty' | 'rotated' | null
  // ĐẦU CỤM trùng lặp của tài liệu này (documents.duplicate_group_id, xem app/dedup.py) — null khi nó
  // đứng một mình, hoặc khi chính nó là bản nộp sớm nhất của cụm.
  //
  // `of_da_go` (Đợt 10): bản gốc được nêu tên CÓ THỂ đã bị gỡ, nên không nằm trong bất kỳ danh sách
  // nào (mọi tab đều lọc deleted_at). Phải hiện ra, không thì admin đi tìm tệp đó không ra rồi tưởng
  // dữ liệu hỏng.
  //
  // 🚨 `score` CÓ THỂ null ngay cả khi cụm có thật (Đợt 12.5): cụm hình thành bằng mã băm không đi
  // qua phép đo nào. Nhân null với 100 ra 0 và panel sẽ in "Giống 0%" cho hai tệp giống hệt nhau.
  duplicate: {
    of_document_id: string
    of_file_name: string | null
    of_da_go: boolean
    score: number | null
  } | null
  // Header đề có nhận diện được trường không (app/school_check.py). null = chưa xét. 'unclear' KHÔNG
  // phải cảnh báo — ~27% đề HUS thật đo được không có header nhận dạng được (ảnh chụp thiếu đầu trang);
  // chỉ 'other' mới đáng admin để mắt.
  school_match: { result: 'hus' | 'other' | 'unclear'; score: number | null; snippet: string | null } | null
  signoff: { reviewed_at: string; stale: boolean } | null
  updated_at: string | null
}

export type OcrReviewItemPayload = {
  block_index: number
  verdict: OcrVerdict | null   // null = xoá quyết định (về mặc định Giữ)
  reason?: OcrReason | null
  replacement_text?: string | null
  override_text_level?: OverrideTextLevel | null
}

// Kèm theo MỌI lần ghi của trang duyệt (từ 17/09/2026). true = lần ghi này vừa HUỶ chữ ký đang có:
// sửa sau khi ký phải xác nhận lại. Chunk không đổi — chatbot giữ bản đã xác nhận trước cho tới lần
// xác nhận sau (routes/ocr.py::_void_signoff).
export type OcrEditResult = { signoff_voided: boolean }

export const ocrApi = {
  documents: () => getJson<{ documents: OcrDocListItem[] }>('/api/ocr/documents'),
  // "Chạy OCR ngay": retry tài liệu 'failed' hoặc đẩy vượt hàng đợi book/slides đang chờ batch cuối
  // ngày. Trả về NGAY (202) — OCR chạy nền, client tự tải lại danh sách để thấy trạng thái cập nhật.
  run: (id: string) => sendJson<{ document_id: string; content_ocr_status: string }>(`/api/ocr/${id}/run`, 'POST'),
  // "Chunk + Embed ngay": retry tài liệu embed_status='failed', hoặc đẩy vượt quét dọn-sót ~45 phút.
  // 409 nếu tài liệu chưa qua cổng sign-off (khác /run — ở đây không thể no-op âm thầm).
  runChunkEmbed: (id: string) =>
    sendJson<{ document_id: string; embed_status: string }>(`/api/ocr/${id}/chunk-embed`, 'POST'),
  review: (id: string) => getJson<OcrReviewData>(`/api/ocr/${id}/review`),
  saveReview: (id: string, blocksHash: string, item: OcrReviewItemPayload) =>
    sendJson<{ updated: number; deleted: number } & OcrEditResult>(`/api/ocr/${id}/reviews`, 'PUT', {
      blocks_hash: blocksHash,
      items: [item],
    }),
  signoff: (id: string, blocksHash: string) =>
    sendJson<{ reviewed_at: string }>(`/api/ocr/${id}/signoff`, 'POST', { blocks_hash: blocksHash }),
  removeSignoff: (id: string) => sendJson<{ signoff: null }>(`/api/ocr/${id}/signoff`, 'DELETE'),
  addInsert: (
    id: string,
    body: { blocks_hash: string; after_block_index: number; text: string; text_level: 1 | 2 | null },
  ) => sendJson<OcrInsert & OcrEditResult>(`/api/ocr/${id}/inserts`, 'POST', body),
  updateInsert: (id: string, insertId: string, body: { text?: string; text_level: 1 | 2 | null }) =>
    sendJson<OcrInsert & OcrEditResult>(`/api/ocr/${id}/inserts/${insertId}`, 'PATCH', body),
  deleteInsert: (id: string, insertId: string) =>
    sendJson<{ deleted: boolean } & OcrEditResult>(`/api/ocr/${id}/inserts/${insertId}`, 'DELETE'),
  // Ghi đè TOÀN BỘ tập ranh giới bài (bulk replace). Gửi blocks_hash để optimistic-lock (409 khi re-OCR).
  saveBai: (id: string, blocksHash: string, boundaries: OcrBaiBoundary[]) =>
    sendJson<{ count: number } & OcrEditResult>(`/api/ocr/${id}/bai`, 'PUT', {
      blocks_hash: blocksHash,
      boundaries: boundaries.map((b) => ({
        block_index: b.block_index,
        insert_id: b.insert_id,
        label: b.label,
        section: b.section,
        source: b.source,
        dropped: b.dropped,
        continuation: b.continuation,
      })),
    }),
}

// Gate "admin xác nhận tay" cho việc tính điểm đóng góp sau này (CHƯA làm — chỉ ghi trạng thái duyệt,
// xem migration local_055, app/routes/admin.py). Tài liệu 'pending' VẪN hiển thị bình thường cho sinh
// viên khác — đây không phải hàng đợi kiểm duyệt chặn hiển thị, chỉ là cờ nền.
export type ApprovalDocListItem = {
  id: string
  doc_type: string
  file_name: string | null
  description: string | null
  image_url: string | null  // null nếu tài liệu không có tệp (vd loại 'link')
  url: string | null        // có giá trị khi doc_type === 'link'
  course: FeedCourseInfo
  uploaded_by: { name: string; username: string } | null
  uploaded_at: string
  // Dấu admin đã chốt tay metadata (migration 067). Khác null ⇒ lớp admin đang che cả 7 trường, và
  // nút "Hoàn tác về giá trị gốc" hiện ra.
  metadata_edited_by: string | null
  metadata_edited_at: string | null
  // Đa dạng theo doc_type, không có schema cố định: 'exam' → DUAL_FIELDS (subject_name, academic_year,
  // semester, exam_type, exam_code, duration_min[số], student_track); loại khác → documents.metadata
  // (bỏ khoá 'autofill') — có thể chứa mảng (vd subject_terms) hay số (confidence), không chỉ chuỗi.
  // FE hiển thị tổng quát (Object.entries + coerce an toàn), không giả định khoá/kiểu nào cố định.
  metadata: Record<string, unknown>
  school_match: OcrDocListItem['school_match']
  // Khối "Thưởng" (Đợt 11, 09/09/2026) — có ở MỌI doc_type.
  //
  // 🚨 Đợt 11 mở TẦNG CƠ CHẾ (nhập mức thực cấp, approval message, sổ cộng dồn, không hạ mức) cho mọi
  // loại tài liệu; Đợt 19 mở TẦNG GỢI Ý cho giáo trình/slides/notes/link, mỗi loại một thang
  // (`RewardRubric.theo_loai`). Riêng `other` vẫn trả `du_kien: null` — "chưa có thang", và luật bắt
  // buộc giải thích khi lệch không đòi hỏi gì ở nó.
  //
  // 🚨 Bấm "Phê duyệt" KHÔNG còn tự chi tiền. Backend chỉ ghi đúng con số admin gõ vào — xem
  // app/routes/admin.py::approve_document và app/reward_rubric.py cho thang điểm.
  //
  // 🚨 `du_kien` chỉ tính ở tab 'pending'; `da_cap` (số THẬT đã cấp) có ở mọi tab.
  //
  // 🚨 Danh sách bản trùng nằm ở `cum_trung`, MỘT nguồn duy nhất (Đợt 12.5). Trước đợt này nó là
  // ba nguồn rời — `trung_hash` (trùng byte), `duplicate` (con trỏ Jaccard) và `duplicate_nguoc`
  // (chiều ngược) — mà FE phải tự gộp lại; đó chính là lý do trong một cụm ba tệp giống hệt nhau chỉ
  // một hàng có nút gỡ. Quan hệ nay ở documents.duplicate_group_id và cụm KHÔNG CÓ CHIỀU.
  thuong: {
    // Sổ thưởng CỘNG DỒN từ Đợt 11 (local_064 bỏ UNIQUE(document_id)): một tài liệu có nhiều lượt
    // quyết, mỗi lượt một dòng phần chênh. `tong_ghi_so` gồm cả khoản đã thu hồi (nghĩa lịch sử),
    // `con_hieu_luc` là số người đăng đang thật sự giữ. Hiện nhầm cái nào là panel nói dối.
    da_cap: {
      tong_ghi_so: number
      con_hieu_luc: number
      so_luot: number
      co_thu_hoi: boolean
      lan_cuoi_at: string | null
      lich_su: {
        granted_tokens: number
        suggested_tokens: number | null
        score: number | null
        tags: string[] | null
        approval_message: string | null
        // Từ vựng của cây quyết định CŨ ('full'/'reduced'/'expired') — chỉ dòng trước Đợt 11 mới có.
        tier: string | null
        reason: string | null
        granted_at: string
        revoked_at: string | null
      }[]
    } | null
    // `score`/`tokens` null = CHƯA CHẤM XONG (một trục admin chọn chưa tick — chất lượng, mức OCR của đề
    // không trùng, mức hữu ích của notes/link), khác hẳn 0 điểm. Panel phải nói "chưa đủ để đề xuất"
    // chứ không hiện một con số giả vờ đầy đủ.
    du_kien: {
      score: number | null
      tokens: number | null
      breakdown: RewardBreakdown
    } | null
    tags_goi_y: string[]          // phần máy tick sẵn; admin sửa thoải mái
    truong_da_doi: string[]       // trường người đăng gõ đè lên gợi ý AI (chỉ để đối chiếu, không trừ điểm)
    ocr_signoff: 'chua_ocr' | 'chua_sign_off' | 'stale' | 'xong'
    chua_du_dieu_kien: string[]   // mã: 'da_go' | 'khong_ro_nguoi_dang' | 'ocr_chua_xong' | 'ocr_chua_sign_off'
    chan_duyet: string[]          // tập con của trên — những mã THẬT SỰ chặn nút Phê duyệt
    cum_trung: CumTrung
  } | null
  // Mọi thư kháng nghị của tài liệu, cũ trước mới sau (Đợt 14) — có ở MỌI view, không riêng hộp thư
  // kháng nghị: tài liệu về 'Chờ duyệt' sau khi được chấp nhận vẫn mang theo lý do nó quay về.
  appeals: ApprovalAppeal[]
}

/** Thư kháng nghị như ADMIN đọc (Đợt 14). Khác bản của người đóng góp (`AppealLetter`) đúng hai trường:
 *  `snapshot` — THẺ người gửi đã thấy lúc gửi, để đọc thư cạnh đúng quyết định bị kiện chứ không phải
 *  trạng thái hiện tại — và `replied_by`, tên admin thật (người đóng góp chỉ thấy "ADMIN Somethink").
 *  `snapshot` để Partial: backend chụp nguyên thẻ, nhưng panel vẽ phòng thủ từng trường. */
export type ApprovalAppeal = {
  id: string
  subject: string
  body: string
  snapshot: Partial<Omit<DongGopCuaToi, 'appeal'>>
  sent_at: string
  outcome: AppealOutcome | null
  reply: string | null
  replied_at: string | null
  replied_by: string | null
}

/** View của tab Phê duyệt. `appeal` là hộp thư kháng nghị: tài liệu có thư ĐANG MỞ, bất kể trạng thái. */
export type ApprovalView = 'pending' | 'approved' | 'rejected' | 'appeal'

// MỘT thành viên khác trong cụm trùng của tài liệu đang mở.
//
// `qua_hash` (Đợt 12.5): bản này vào cụm vì trùng khít TỪNG BYTE với tài liệu đang mở. Khi nó true
// thì `score` LUÔN null và panel phải vẽ nhãn "trùng khít từng byte" thay cho con số — trùng byte
// không đi qua phép đo nào, và số Jaccard ở đó từng nói sai (0,9621 trên hai tệp giống hệt nhau, vì
// MinerU đọc cùng chuỗi byte ra hai kết quả khác nhau).
//
// `score` null khi `qua_hash` false nghĩa là: cùng cụm nhưng CHƯA AI ĐO đúng cặp này — hai bản có
// thể vào chung cụm qua một thành viên thứ ba, hoặc do admin gắn tay. Vẽ "—", đừng vẽ 0%.
//
// `la_dau_cum`: bản này là đề nộp SỚM NHẤT của cụm, tức là "bản gốc". Cụm không có chiều, nên đây
// là cách duy nhất còn lại để panel nói ai trước ai sau.
//
// `qua_link` (Đợt 19): bản này vào cụm vì CÙNG KHOÁ LINK với tài liệu đang mở (app/link_key.py) — y như
// `qua_hash`, không có phép đo nào nên `score` luôn null. `url` là đường link của thành viên là link:
// không có tệp để mở thì hàng mở chính đường link đó.
//
// `khong_tinh_do_moi` (Đợt 19.1): bản này đã gỡ khi CHƯA TỪNG được duyệt (chủ tự gỡ lúc chờ, hoặc bị từ
// chối ngay). Nó vẫn là thành viên — kể cả làm đầu cụm — nhưng không làm mốc độ mới cho bản nào đăng sau.
export type CumTrungMember = {
  id: string
  file_name: string | null
  approval_status: string
  da_go: boolean
  image_url: string | null
  url: string | null
  la_dau_cum: boolean
  khong_tinh_do_moi: boolean
  qua_hash: boolean
  qua_link: boolean
  score: number | null
  // `da_tung_thuong` là nghĩa LỊCH SỬ (đã từng được cấp TIỀN) — vẫn true sau khi thu hồi, vì cảnh
  // báo "duyệt tiếp là thưởng lần nữa cho cùng một tệp" không vì thế mà sai. `thuong_da_thu_hoi`
  // tách riêng đúng để không đọc nhầm thành "đang giữ tiền".
  da_tung_thuong: boolean
  thuong_da_thu_hoi: boolean
}

// Cụm trùng của tài liệu đang mở. `members` KHÔNG chứa chính nó.
//
// `co_ban_trung_byte` tắt nút "Tách khỏi cụm": trùng khít từng byte là sự thật tính thẳng từ mã băm
// hai tệp, không có cờ nào để xoá và lượt so kế tiếp sẽ gộp lại ngay. `co_ban_trung_link` (Đợt 19) tắt
// nút đó cùng lý do, cho hai link cùng khoá.
//
// `tinh_la_ban_dau` (Đợt 19.1): không có bản nào ĐƯỢC TÍNH nộp trước tài liệu đang mở, nên nó là bản đăng
// đầu tiên ("Đề mới" / "Chưa có trong kho"). Khác `toi_la_dau_cum` đúng ở ca mọi bản nộp trước đều mang
// `khong_tinh_do_moi`.
export type CumTrung = {
  members: CumTrungMember[]
  toi_la_dau_cum: boolean
  tinh_la_ban_dau: boolean
  co_ban_trung_byte: boolean
  co_ban_trung_link: boolean
}

// Định nghĩa thang chấm điểm — NGUỒN DUY NHẤT là backend (app/reward_rubric.py::CATALOG_BY_DOC_TYPE).
// 🚨 KHÔNG hardcode danh sách tag hay trọng số ở frontend: chúng còn là số tạm và sẽ chỉnh bằng .env,
// nên bản sao ở đây nghĩa là mỗi lần chỉnh phải deploy lại cả hai bên, kèm một khoảng thời gian hai
// bên nói hai chuyện khác nhau.
export type RewardTag = {
  key: string
  nhan: string
  diem?: number      // tag chấm điểm
  he_so?: number     // tag bổ nghĩa (nhân vào điểm trục; nhãn của trục 'giam' nhân vào CẢ điểm)
  mo_ta?: string
}

export type RewardTruc = {
  key: string
  nhan: string
  trong_so: number
  // 'chon_mot' = radio; 'cong_don' = checkbox cộng dồn.
  kieu: 'chon_mot' | 'cong_don'
  ai_tick: 'may' | 'admin'
  mo_ta: string
  tags: RewardTag[]
  bo_nghia: RewardTag[]
  // Nhãn HỢP LỆ nhưng không chấm điểm và KHÔNG hiện thành ô bấm — panel bỏ qua danh sách này. Chỗ
  // dành cho nhãn chỉ để ghi vào sổ, ví dụ 'da_doi_goi_y_ai' (trường nào người đăng gõ đè lên gợi ý
  // của Gemini): panel đã in sẵn dòng "Người đăng đã đổi: …" kèm tên từng trường, một ô tick trọng
  // số 0 bên cạnh chỉ nói ít hơn dòng chữ đó.
  ghi_chu: RewardTag[]
}

// Thang của MỘT loại tài liệu (Đợt 19). `tran_tokens` là trần của loại — trần cứng của ô "Thực cấp".
export type RewardScale = {
  truc: RewardTruc[]
  tran_tokens: number
}

export type RewardRubric = {
  // Thang theo loại tài liệu (Đợt 19): đề thi, giáo trình, slides, notes/code, link. Loại VẮNG MẶT
  // (`other`) là loại chưa có thang — panel không vẽ khối đánh giá, trần là `tran_mac_dinh`.
  theo_loai: Partial<Record<string, RewardScale>>
  tran_mac_dinh: number
  ma_chan_duyet: string[]
  // Mã các nhãn CHẶN (điểm về 0) của MỌI loại, KHÔNG suy ra được từ trục: 'trung_ngoai_24h' hiện ở trục
  // độ mới vì nó là một trong ba đáp án loại trừ nhau của câu hỏi đó, nhưng chặn y như bốn nhãn ở trục
  // "Chặn thưởng" ('da_co_trong_kho' của các loại mới cũng vậy). Panel tô màu cảnh báo theo tập này
  // chứ không theo `truc.key`.
  tags_chan: string[]
  // Mã các nhãn TRÙNG (Đợt 17). Bản trùng không duyệt OCR nên trục OCR tính 0 điểm — panel khoá ba ô
  // của trục đó theo tập này, và backend cũng bỏ nhãn OCR khỏi bộ tag của bản trùng.
  tags_trung: string[]
}

// `thieu` là mã các TRỤC chưa có giá trị — đúng lý do `score`/`suggested_tokens` là null. Panel nêu
// đích danh chúng bằng tên trục tra từ rubric.
export type RewardBreakdown = Record<string, unknown> & {
  thieu?: string[]
  chan?: string[]
}

export type RewardPreview = {
  score: number | null
  suggested_tokens: number | null
  breakdown: RewardBreakdown
  ocr_signoff: string
  // Tính lại theo BỘ TAG ĐANG TICK, không phải theo tag máy tick sẵn như `thuong.chan_duyet` của
  // danh sách. Nhãn trùng là lối thoát của luật "đề thi phải duyệt OCR trước khi phê duyệt", nên bỏ
  // tick nghi trùng là luật đó bật lại — panel phải theo kịp, nếu không nút Phê duyệt sáng lên rồi
  // ăn 400.
  chua_du_dieu_kien: string[]
  chan_duyet: string[]
  // Bộ tag SAU khi backend thay ba mã độ mới bằng mã suy từ cụm trùng (Đợt 12) — panel hiển thị
  // trục độ mới theo cái này, không theo cái nó vừa gửi đi.
  tags: string[]
  // Cụm SAU khi gộp/tách thử: dán mã bất kỳ thành viên nào cũng nhận lại đúng cụm đó, và panel vẽ
  // theo đây chứ không theo mã admin vừa dán.
  //
  // 🚨 Backend tính khối này THUẦN ĐỌC (`_thu_gop_cum`), không ghi gì — cú gộp thật chỉ xảy ra khi
  // bấm Phê duyệt.
  cum_trung: CumTrung
}

// Quyết định về cụm trùng, gửi kèm cú xem trước / phê duyệt.
//
// 🚨 VẮNG MẶT và `null` là HAI CHUYỆN KHÁC NHAU. Vắng mặt = admin không đụng vào danh sách trùng,
// giữ nguyên kết luận của máy và để lượt so trùng tự động sau này còn đổi được. `null` = admin bấm
// "Tách khỏi cụm", đóng dấu người quyết và máy vĩnh viễn không ghi đè nữa. Chỉ gửi trường này khi
// admin THẬT SỰ bấm.
//
// Tên trường giữ nguyên `duplicate_of` — giao ước gửi LÊN không đổi ở Đợt 12.5, chỉ nghĩa của UUID
// đổi: nay là "gộp cụm của tôi vào cụm của đề này", và dán mã BẤT KỲ thành viên nào cũng như nhau.
export type ConTroTrung = { duplicate_of: string | null }

export type ApproveBody = {
  tags?: string[]
  // TỔNG mà tài liệu này được hưởng, không phải phần thêm — backend tự tính phần chênh so với các
  // lượt trước. Trần cứng là trần của loại: `RewardRubric.theo_loai[doc_type].tran_tokens`.
  granted_tokens?: number
  approval_message?: string | null
  duplicate_of?: string | null
}

export const approvalApi = {
  documents: (status: ApprovalView = 'pending') =>
    getJson<{ documents: ApprovalDocListItem[]; counts: Record<ApprovalView, number> }>(
      `/api/admin/approval/documents?status=${status}`,
    ),
  rewardRubric: () => getJson<RewardRubric>('/api/admin/approval/reward-rubric'),
  // Xem trước mức đề xuất khi admin tick/bỏ tick — TÍNH Ở BACKEND. Hai bản sao công thức sẽ trôi ra
  // khỏi nhau rồi panel hứa một đằng cấp một nẻo.
  //
  // `conTro` bỏ trống ⇒ trường `duplicate_of` KHÔNG có trong body (JSON.stringify bỏ khoá undefined),
  // đúng nghĩa "admin chưa đụng vào danh sách trùng" — xem `ConTroTrung`.
  rewardPreview: (id: string, tags: string[], conTro?: ConTroTrung) =>
    sendJson<RewardPreview>(`/api/admin/approval/${id}/reward-preview`, 'POST', { tags, ...conTro }),
  approve: (id: string, body: ApproveBody = {}) =>
    sendJson<{
      ok: true; granted_tokens: number; suggested_tokens: number | null; score: number | null
      chenh: number | null; tags: string[]; duplicate_group_id: string | null
    }>(
      `/api/admin/approval/${id}/approve`, 'POST', body,
    ),
  // Từ Đợt 14 từ chối một tài liệu 'pending' ĐANG MANG THƯỞNG (về hàng chờ sau khi chấp nhận kháng
  // nghị) cũng thu hồi như huỷ duyệt — `thu_hoi_ghi_so` > 0 chỉ xảy ra ở ca đó.
  reject: (id: string, reason: string) =>
    sendJson<{ ok: true; thu_hoi_ghi_so: number }>(`/api/admin/approval/${id}/reject`, 'POST', { reason }),
  // Trả lời thư kháng nghị đang mở (Đợt 14). `accepted` đưa tài liệu về 'pending' cho MỌI ca; admin duyệt
  // lại bằng đúng panel cũ. Câu trả lời bắt buộc, hiện trên thẻ người đóng góp dưới tên "ADMIN Somethink".
  answerAppeal: (id: string, outcome: AppealOutcome, reply: string) =>
    sendJson<{ ok: true; outcome: AppealOutcome }>(
      `/api/admin/approval/${id}/appeal/answer`, 'POST', { outcome, reply },
    ),
  // HUỶ DUYỆT (Đợt 9): hạ tài liệu đã duyệt về 'rejected' VÀ thu hồi grant thưởng trong MỘT thao tác.
  // `thu_hoi_ghi_so` là tổng thưởng vừa thu hồi; phần người đăng đã tiêu thành nợ (Đợt 18.2).
  unapprove: (id: string, reason: string) =>
    sendJson<{ ok: true; thu_hoi_ghi_so: number }>(
      `/api/admin/approval/${id}/unapprove`, 'POST', { reason },
    ),
  // Admin chốt tay metadata đề thi — LỚP THỨ BA, không ghi vào lớp người đăng.
  //
  // 🚨 Phải gửi ĐỦ BẢY trường mỗi lượt: backend bật lớp admin bằng một cổng chung che cả bảy, nên
  // trường nào không gửi là ngầm xoá. Backend trả về nhãn máy tick sẵn đã tính lại — panel duyệt
  // phải nạp lại theo, nếu không nó hiện nhãn của bộ metadata cũ.
  setMetadata: (id: string, m: DocumentMetadataBody) =>
    sendJson<MetadataSaved>(`/api/admin/documents/${id}/metadata`, 'PATCH', m),
  // Gỡ lớp admin, trả về đúng giá trị Gemini/người đăng.
  resetMetadata: (id: string) =>
    sendJson<MetadataSaved>(`/api/admin/documents/${id}/metadata`, 'DELETE'),
}

// Bảy trường DUAL_FIELDS của app/labeling.py, đúng thứ tự hiển thị trong panel duyệt.
export type DocumentMetadataBody = {
  subject_name: string | null
  academic_year: string | null
  semester: string | null
  exam_type: string | null
  exam_code: string | null
  duration_min: number | null
  student_track: string | null
}

export type MetadataSaved = {
  ok: true
  metadata: Record<string, unknown>
  tags_goi_y: string[]
  // Dấu người sửa, đọc lại ngay sau khi ghi — panel gộp tại chỗ thay vì tải lại cả danh sách
  // (`load()` blank `docs` nên nó đóng modal đang mở). DELETE trả về null ở cả hai.
  metadata_edited_at: string | null
  metadata_edited_by: string | null
}

export type RawDocument = {
  id: string
  doc_type: DocType
  file_name: string | null
  description: string | null
  metadata: { author?: string; source_kind?: SourceKind; topic?: string; note_kind?: NoteKind; authors?: string[]; type?: LinkType; multi?: boolean; also_courses?: string[]; thumbnail?: string; display_subject?: string } | null  // book: tác giả + nguồn; phần của bộ: topic; Notes/Code: note_kind; link: type + authors (+ multi/also_courses khi tự tổng hợp nhiều môn, thumbnail nếu link Drive file lẻ); đề ngoài danh mục: display_subject = tên môn in trên đề (script nạp ghi)
  group_id: string | null   // bộ mà tài liệu này thuộc về (null = book lẻ)
  part_order: number | null // thứ tự phần trong bộ
  image_url: string | null  // null cho loại 'link' (không có tệp)
  url: string | null        // có cho loại 'link'
  ocr_status: 'pending' | 'done' | 'failed'
  // Trạng thái duyệt của admin. 'rejected' LUÔN kèm deleted_at nên không bao giờ lên danh
  // sách → thực tế chỉ thấy 'pending' | 'approved'. Dùng để ẩn nút gỡ trên đề thi đã duyệt.
  approval_status: 'pending' | 'approved' | 'rejected'
  uploaded_at: string
  ocr: {
    subject_name: string | null
    course_code: string | null
    semester: string | null
    academic_year: string | null
    exam_type: string | null
    credits: number | null
    exam_code: string | null
    duration_min: number | null
    student_track: string | null
    confidence: number | null
  } | null
  is_mine?: boolean               // tài liệu do chính người xem đăng (giữ tô xanh)
  contributors: { id: string | null; name: string | null; avatar: string | null }[]  // người đã gửi bản trùng cứng của tài liệu này (gộp theo content_hash, phân biệt theo id)
  upvotes: number                 // tổng phiếu 👍 — công khai, hiện trên mọi thẻ tài liệu
  downvotes: number                // tổng phiếu 👎
  my_vote: 'up' | 'down' | null    // bình chọn của người xem hiện tại (null = khách hoặc chưa bình chọn)
}

// ── Bảng tin (feed toàn hệ thống) ────────────────────────────────────────────

export type FeedCourseInfo = { id: string; name: string; code: string }
// section 'an' = khoa ẩn (môn "Ngoài danh mục", migration 089): đề vẫn lên Bảng tin nhưng không có kho môn.
export type FeedFacultyInfo = { id: string; name: string; short_name: string; section: 'khoa' | 'khac' | 'an' }

// Tài liệu trong Bảng tin — khớp GET /api/documents/feed. Giống RawDocument nhưng KHÔNG có `ocr`
// (feed không join document_ocr, giữ endpoint nhẹ) và THÊM course/faculty (feed không có URL môn học
// ngầm định như trang môn nên phải mang theo). contributors luôn đúng 1 phần tử (feed không dedupe
// theo content_hash như list_documents).
export type RawFeedDocument = {
  id: string
  doc_type: DocType
  file_name: string | null
  description: string | null
  metadata: RawDocument['metadata']
  group_id: string | null
  part_order: number | null
  image_url: string | null
  url: string | null
  ocr_status: 'pending' | 'done' | 'failed'
  uploaded_at: string
  is_mine: boolean
  contributors: { id: string | null; name: string | null; avatar: string | null }[]
  upvotes: number
  downvotes: number
  my_vote: 'up' | 'down' | null
  course: FeedCourseInfo
  faculty: FeedFacultyInfo
}

export type FeedResponse = {
  documents: RawFeedDocument[]
  // Con trỏ (keyset cursor) cho lần cuộn tiếp theo — chuỗi "uploaded_at|id" của bài cuối trang này,
  // không phải số trang (feed sống, OFFSET lệch dòng khi có bài mới chen vào giữa 2 lần load).
  next_cursor: string | null
  has_more: boolean
  // Chỉ có giá trị ở lần gọi ĐẦU (cursor rỗng) — kho nhỏ nên tính 1 lần/phiên là rẻ, các lần cuộn tiếp
  // theo không tính lại. null ở mọi lần gọi sau; FE tự giữ giá trị đầu (xem hooks.ts::useFeed).
  total: number | null
}

// ── Đóng góp của tôi (Đợt 13) ────────────────────────────────────────────────

/** Mã trạng thái do BACKEND quyết (app/routes/contributions.py::_trang_thai), frontend chỉ tra bảng
 *  câu chữ — cùng nếp `LY_DO_TRUOT` bên panel duyệt: đổi lời không phải deploy lại cả hai bên.
 *
 *  `tu_choi` và `da_go_sau_duyet` khác nhau ở chỗ tài liệu ĐÃ TỪNG vào thư viện hay chưa; cả hai
 *  cùng mang `approval_status = 'rejected'` nên backend mới là chỗ phân biệt được. */
export type TrangThaiDongGop = 'cho_duyet' | 'da_duyet' | 'tu_choi' | 'da_go_sau_duyet' | 'ban_tu_go'

/** Nhãn đã CHỐT trong một lượt quyết, kèm câu chữ dành riêng cho người đóng góp.
 *  `anh_huong` suy từ chính thang điểm: 'chan' xoá trắng mức thưởng, 'khong' không tính điểm. */
export type NhanThuong = {
  key: string
  nhan: string
  mo_ta: string | null
  truc: string | null
  anh_huong: 'tang' | 'giam' | 'chan' | 'khong'
}

/** MỘT lượt quyết. Từ Đợt 11 một tài liệu có thể được quyết nhiều lần, mỗi lần là một phần chênh. */
export type LuotThuong = {
  tokens: number
  luc: string
  message: string | null
  nhan: NhanThuong[]
  da_thu_hoi: boolean
  ly_do_thu_hoi: string | null
}

export type KhoiThuong = {
  tong_da_cap: number     // đã trừ các lượt bị thu hồi
  da_thu_hoi: number
  luot: LuotThuong[]
}

/** Kết quả một thư kháng nghị: giữ nguyên quyết định, hoặc chấp nhận — tài liệu về hàng chờ duyệt. */
export type AppealOutcome = 'upheld' | 'accepted'

/** Một thư kháng nghị như người gửi đọc lại (Đợt 14). `outcome: null` = đang chờ trả lời. Câu trả lời
 *  ký "ADMIN Somethink": payload CỐ Ý không mang tên admin thật. */
export type AppealLetter = {
  subject: string
  body: string
  sent_at: string
  outcome: AppealOutcome | null
  reply: string | null
  replied_at: string | null
}

/** 🚨 `thuong` VẮNG MẶT khác hẳn `thuong.tong_da_cap === 0`:
 *   · vắng = chương trình thưởng chưa từng chạm tới tài liệu này (kho cũ, không hồi tố);
 *   · 0    = đã có lượt quyết thật, với HAI nghĩa: admin QUYẾT cấp 0 (message không phải lúc nào cũng
 *            có — nhãn chặn kéo đề xuất về 0), hoặc đã cấp rồi bị THU HỒI hết (`da_thu_hoi > 0`).
 *            Rẽ nhánh xem profile/rewardBlock.ts::rewardHeadline.
 *  Hiện chung một câu là nói sai một trong hai. */
export type DongGopCuaToi = {
  id: string
  doc_type: DocType
  file_name: string | null
  description: string | null
  url: string | null
  image_url: string | null
  group_id: string | null
  part_order: number | null
  uploaded_at: string
  course: { id: string; name: string; code: string } | null
  trang_thai: TrangThaiDongGop
  quyet_dinh_luc: string | null
  ly_do_tu_choi: string | null
  thuong?: KhoiThuong
  /** Kháng nghị (Đợt 14). `can_send` do BACKEND quyết (app/appeals.py::blocked_reason) — frontend không
   *  tự suy ca nào kiện được, chỉ hiện hoặc ẩn dòng "Đã xảy ra nhầm lẫn?". */
  appeal: { can_send: boolean; letters: AppealLetter[] }
}

export type DongGopResponse = {
  tai_lieu: DongGopCuaToi[]
  tong: {
    so_tai_lieu: number
    so_da_duyet: number
    token_da_nhan: number
  }
}

export function layDongGopCuaToi(): Promise<DongGopResponse> {
  return sendJson<DongGopResponse>('/api/me/contributions', 'GET')
}

/** Gửi MỘT thư kháng nghị về quyết định đang hiện trên thẻ. Không có trường người nhận — thư luôn tới
 *  "ADMIN Somethink". Lỗi 400/409 mang `detail` tiếng Việt; khung soạn in thẳng câu đó ra. */
export function sendAppeal(documentId: string, letter: { subject: string; body: string }): Promise<{ ok: true }> {
  return sendJson<{ ok: true }>(`/api/me/contributions/${documentId}/appeal`, 'POST', letter)
}

// ── Trang demo OCR công khai (/demo/ocr) ────────────────────────────────────
// KHÔNG gửi Bearer: trang dành cho khách, và ảnh demo không gắn với tài khoản nào (backend không lưu).

export type DemoOcrBlock = {
  type: string
  /** Chữ phẳng — bảng HTML đã được backend đổi thành dòng 'ô | ô', không có HTML nào ở đây. */
  text: string
  /** [x0, y0, x1, y1] chuẩn hoá 0–1000 theo từng trục của ảnh. */
  bbox: number[] | null
  level: number | null
}

export type DemoOcrResult = {
  engine: string
  model: string
  image: { width: number; height: number }
  blocks: DemoOcrBlock[]
  /** true ở 3 ảnh mẫu tính sẵn (scripts/build_demo_samples.py). */
  sample?: boolean
}

export type DemoOcrJob = {
  state: 'queued' | 'running' | 'done' | 'failed'
  elapsed_ms: number
  result: DemoOcrResult | null
  error: string | null
}

export type DemoOcrSubmitted = {
  job_id: string
  /** Số trang khi file là PDF (chỉ trang 1 được nhận dạng), null khi là ảnh. */
  pdf_pages: number | null
}

export async function submitDemoOcr(file: File): Promise<DemoOcrSubmitted> {
  const formData = new FormData()
  formData.append('file', file)
  const res = await fetch(`${API_BASE}/api/demo/ocr`, { method: 'POST', body: formData })
  if (!res.ok) {
    const err = await buildApiError(res)
    const retryAfter = Number(res.headers.get('Retry-After'))
    if (retryAfter > 0) err.retryAfterS = retryAfter
    throw err
  }
  return res.json()
}

export async function getDemoOcrJob(jobId: string): Promise<DemoOcrJob> {
  const res = await fetch(`${API_BASE}/api/demo/ocr/${encodeURIComponent(jobId)}`)
  if (!res.ok) throw await buildApiError(res)
  return res.json()
}

/** Ảnh trang 1 của PDF đã upload, đúng ảnh engine nhận — trình duyệt không tự vẽ PDF lên <img>. */
export function demoOcrImageUrl(jobId: string): string {
  return `${API_BASE}/api/demo/ocr/${encodeURIComponent(jobId)}/image`
}
