import { useState, useEffect, useLayoutEffect, useRef } from 'react'
import { api, getToken, setToken, clearToken, exchangeCode, updateAlias, updateStudyProfile, layExamOptions, type ExamOptions, type RawDocument, type RawFeedDocument, type DocumentGroup, type School } from './api'
import type { Course, Category, CategorySection } from '../app/components/data'

// ── Auth ─────────────────────────────────────────────────────────────────────

export type AuthUser = {
  sub: string
  email: string
  name: string
  avatar: string | null
  alias: string | null            // bí danh hồ sơ — không nằm trong JWT, nạp qua /auth/me (đổi được runtime)
  facultyId: string | null        // Khoa = khoa của ngành (thẻ thông tin học tập); tài khoản mật khẩu cũ có khoa từ form đăng ký mà chưa có ngành
  school: School | null           // null = chưa khai thông tin học tập ⇒ StudyProfileGate hiện (chỉ tin khi profileLoaded)
  majorId: string | null
  entryYear: number | null        // năm nhập học; khoá HUS = năm − 1955
  hasPassword: boolean | null     // đã đặt mật khẩu chưa (null = chưa nạp xong /auth/me) — quyết định AccountSettingsPage hỏi "mật khẩu hiện tại" hay không
  createdAt: string | null        // ngày lập tài khoản (ISO) — không nằm trong JWT, nạp qua /auth/me; trang hồ sơ hiện "Tham gia từ tháng M/YYYY"
  profileLoaded: boolean          // đã nạp xong /auth/me. Trước đó các trường hồ sơ ở trên chỉ là null tạm, thẻ bắt buộc không được hiện
}

// Các trường nạp từ /auth/me (JWT không chở).
type ProfileFields = Pick<AuthUser, 'alias' | 'facultyId' | 'school' | 'majorId' | 'entryYear' | 'hasPassword' | 'createdAt' | 'profileLoaded'>

const EMPTY_PROFILE: ProfileFields = {
  alias: null, facultyId: null, school: null, majorId: null, entryYear: null, hasPassword: null, createdAt: null, profileLoaded: false,
}

function decodeJwt(token: string): AuthUser | null {
  try {
    const payload = token.split('.')[1]
    const data = JSON.parse(atob(payload.replace(/-/g, '+').replace(/_/g, '/')))
    // Reject if expired
    if (data.exp && data.exp * 1000 < Date.now()) return null
    // Trường hồ sơ = null tạm thời; useAuth sẽ nạp từ /auth/me ngay sau đó (JWT không có các trường này).
    return { sub: data.sub, email: data.email, name: data.name, avatar: data.avatar ?? null, ...EMPTY_PROFILE }
  } catch {
    return null
  }
}

export function useAuth() {
  const [user, setUser] = useState<AuthUser | null>(() => {
    const token = getToken()
    return token ? decodeJwt(token) : null
  })

  useEffect(() => {
    // Đọc ?code= sau Google OAuth redirect, đổi lấy JWT (one-time). Token không nằm trong URL.
    const params = new URLSearchParams(window.location.search)
    const code = params.get('code')
    if (!code) return
    // Xoá code khỏi URL ngay (đồng bộ) để không đổi lại khi re-render / chia sẻ link.
    params.delete('code')
    const newUrl = params.toString()
      ? `${window.location.pathname}?${params}`
      : window.location.pathname
    window.history.replaceState({}, '', newUrl)
    exchangeCode(code)
      .then(token => {
        setToken(token)
        // Cùng người (đăng nhập lại khi đang đăng nhập) thì sub không đổi ⇒ effect nạp /auth/me không chạy
        // lại, nên giữ các trường hồ sơ đã nạp thay vì đặt về null tạm.
        const next = decodeJwt(token)
        setUser(u => (next && u && u.sub === next.sub ? { ...next, ...pickProfile(u) } : next))
      })
      .catch(err => console.error('exchangeCode:', err))
  }, [])

  // Nạp bí danh + thông tin học tập + has_password + ngày tham gia từ /auth/me mỗi khi đăng nhập (không
  // có trong JWT). Chạy 1 lần mỗi phiên user.
  useEffect(() => {
    if (!user?.sub) return
    let cancelled = false
    api.me()
      .then(me => {
        if (cancelled) return
        setUser(u => (u ? {
          ...u,
          alias: me.alias,
          facultyId: me.faculty_id,
          school: me.school,
          majorId: me.major_id,
          entryYear: me.entry_year,
          hasPassword: me.has_password,
          createdAt: me.created_at,
          profileLoaded: true,
        } : u))
      })
      .catch(() => { /* lỗi mạng — giữ alias/hasPassword null, người dùng vẫn đặt lại được trong hồ sơ */ })
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user?.sub])

  // Đăng nhập đi qua trang /login (auth/LoginPage.tsx) — email/mật khẩu hoặc Google đều ở đó.

  function logout() {
    clearToken()
    setUser(null)
  }

  // Đặt/xóa bí danh (rỗng → xóa); cập nhật state cục bộ theo giá trị backend đã chuẩn hóa.
  async function setAlias(value: string | null): Promise<string | null> {
    const saved = await updateAlias(value)
    setUser(u => (u ? { ...u, alias: saved } : u))
    return saved
  }

  // Gọi ngay sau changePassword() thành công để AccountSettingsPage chuyển form "đặt lần đầu" (Google-only)
  // sang "đổi mật khẩu" (hỏi mật khẩu hiện tại) tại chỗ, không cần tải lại trang.
  function markPasswordSet() {
    setUser(u => (u ? { ...u, hasPassword: true } : u))
  }

  // Ghi thông tin học tập (thẻ bắt buộc hoặc /account); cập nhật state theo giá trị backend trả về, kể cả
  // khoa backend suy từ ngành. Lỗi (400 kèm detail tiếng Việt) ném ra cho nơi gọi hiện.
  async function saveStudyProfile(school: School, majorId: string | null, entryYear: number | null): Promise<void> {
    const saved = await updateStudyProfile(
      school === 'hus' ? { school, major_id: majorId, entry_year: entryYear } : { school },
    )
    setUser(u => (u ? {
      ...u,
      school: saved.school,
      facultyId: saved.faculty_id,
      majorId: saved.major_id,
      entryYear: saved.entry_year,
    } : u))
  }

  return { user, logout, setAlias, markPasswordSet, saveStudyProfile }
}

function pickProfile(u: AuthUser): ProfileFields {
  const { alias, facultyId, school, majorId, entryYear, hasPassword, createdAt, profileLoaded } = u
  return { alias, facultyId, school, majorId, entryYear, hasPassword, createdAt, profileLoaded }
}

export type Document = RawDocument

export function useCourses() {
  const [courses, setCourses] = useState<Course[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api.courses()
      .then(rows => {
        setCourses(rows.map(c => ({
          id: c.id,
          name: c.name,
          code: c.code,
          credits: c.credits,
          category: c.faculty_id,
          faculties: c.faculty_ids,
          description: c.description,
          tags: c.tags,
          docsByFaculty: c.docs_by_faculty,
          syncGroup: c.sync_group,
        })))
      })
      .catch(err => console.error('useCourses:', err))
      .finally(() => setLoading(false))
  }, [])

  return { courses, loading }
}

export function useCategories() {
  const [categories, setCategories] = useState<Category[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api.faculties()
      .then(rows => {
        setCategories(rows.map(f => ({
          id: f.id,
          name: f.name,
          shortName: f.short_name,
          count: f.count,
          section: f.section as CategorySection,
        })))
      })
      .catch(err => console.error('useCategories:', err))
      .finally(() => setLoading(false))
  }, [])

  return { categories, loading }
}

// Giá trị hợp lệ cho năm học / kỳ / loại đề, LẤY TỪ BACKEND (GET /api/exam-options).
//
// Vì sao không tự tính cửa sổ năm học ở frontend: backend mới là bên chấm mức thưởng, và cùng công thức
// chạy hai nơi sẽ lệch nhau quanh mốc chuyển năm học (26/08) do múi giờ — người dùng chọn được một năm
// mà backend từ chối rồi âm thầm tụt mức thưởng, không ai debug được từ phía người dùng.
//
// API lỗi → trả null, nơi gọi tự lùi về danh sách cứng ở courseMatch.ts (form vẫn dùng được, chỉ mất
// phần lọc năm/kỳ). Cửa sổ chỉ đổi mỗi năm một lần nên nạp một lần mỗi phiên là đủ.
export function useExamOptions() {
  const [options, setOptions] = useState<ExamOptions | null>(null)

  useEffect(() => {
    layExamOptions()
      .then(setOptions)
      .catch(err => console.error('useExamOptions:', err))
  }, [])

  return options
}

// facultyId: kho khoa cần xem (poolFaculty trong coursePool.ts) — mỗi khoa một kho trên cùng dòng môn.
// userSub: chỉ để refetch khi đổi đăng nhập (login/logout không reload trang); token tự gửi trong getJson.
export function useDocuments(courseId: string | null, facultyId: string | null, userSub: string | null = null) {
  const [documents, setDocuments] = useState<Document[]>([])
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (!courseId) { setDocuments([]); return }
    setLoading(true)
    api.documents(courseId, facultyId)
      .then(setDocuments)
      .catch(err => console.error('useDocuments:', err))
      .finally(() => setLoading(false))
  }, [courseId, facultyId, userSub])

  // Gỡ 1 tài liệu khỏi danh sách tại chỗ (cập nhật lạc quan sau khi soft-delete thành công).
  const removeDocument = (id: string) => setDocuments(docs => docs.filter(d => d.id !== id))

  return { documents, loading, removeDocument }
}

export type FeedDocument = RawFeedDocument

// Cache Bảng tin SỐNG NGOÀI vòng đời component (module-scope) — khác cursorRef (chỉ sống trong 1 lần
// mount). Mục đích: điều hướng client-side (react-router, xem PostCard.tsx/CourseModal.tsx) sang
// /documents/:id rồi quay lại không làm Feed unmount rồi mount lại từ đầu mất hết bài đã tải + vị trí
// cuộn — chỉ "Back trong app" mới giữ; F5/mở tab mới vẫn nạp sạch từ đầu vì biến này reset theo phiên JS.
type FeedCache = {
  key: string
  documents: FeedDocument[]
  total: number | null
  hasMore: boolean
  cursor: string | null
  scrollY: number
  q: string
}
let feedCache: FeedCache | null = null

// Đọc lại câu tìm kiếm đã cache (nếu khớp key) — dùng để Feed.tsx khởi tạo ô search NGAY từ cache lúc
// mount, tránh Back từ trang chi tiết về Bảng tin làm mất câu tìm kiếm đang gõ dở (feedCache vẫn còn
// nguyên nhưng state cục bộ query trong Feed.tsx mặc định reset về rỗng nếu không đọc từ đây).
export function getFeedCachedQuery(limit: number, userSub: string | null): string {
  const key = `${limit}:${userSub ?? ''}`
  return feedCache && feedCache.key.startsWith(`${key}:`) ? feedCache.q : ''
}

// Bảng tin: cuộn vô hạn TOÀN hệ thống, không scope theo môn — cursor pagination (xem
// api.ts::FeedResponse), không phải số trang. userSub đổi → nạp lại từ đầu (is_mine/my_vote đổi theo),
// giống useDocuments.
export function useFeed(limit: number, userSub: string | null = null, q: string = '') {
  const cacheKey = `${limit}:${userSub ?? ''}:${q}`
  // Đọc 1 lần lúc mount (giá trị ban đầu của useRef chỉ có tác dụng ở lần gọi đầu) — có khớp cache lúc
  // NÀY thì mới coi là "hydrate", tránh set nhầm nếu feedCache đổi chủ về sau trong cùng phiên mount.
  const wasHydratedRef = useRef(feedCache?.key === cacheKey)

  const [documents, setDocuments] = useState<FeedDocument[]>(() =>
    feedCache?.key === cacheKey ? feedCache.documents : [])
  // "Sticky": chỉ ghi đè khi backend trả khác null (backend chỉ tính total ở lần gọi đầu, xem
  // routes/documents.py::list_feed) — giữ nguyên số cũ qua các lần cuộn tiếp theo thay vì nhấp nháy về 0.
  const [total, setTotal] = useState<number | null>(() =>
    feedCache?.key === cacheKey ? feedCache.total : null)
  const [hasMore, setHasMore] = useState(() =>
    feedCache?.key === cacheKey ? feedCache.hasMore : true)
  const [loadingInitial, setLoadingInitial] = useState(() => feedCache?.key !== cacheKey)
  const [loadingMore, setLoadingMore] = useState(false)

  // Cursor KHÔNG phải state — đổi nó không cần vẽ lại UI, chỉ đọc lúc gọi loadMore tiếp theo.
  const cursorRef = useRef<string | null>(feedCache?.key === cacheKey ? feedCache.cursor : null)
  // Chặn gọi trùng khi observer bắn nhiều lần trong lúc request trước còn đang chạy (xem Feed.tsx).
  const loadingMoreRef = useRef(false)

  useEffect(() => {
    if (wasHydratedRef.current) {
      // Chỉ bỏ qua ĐÚNG 1 lần (lúc hydrate từ cache khi mount) — userSub đổi sau đó trong cùng phiên
      // mount (đăng nhập/đăng xuất) vẫn phải nạp lại như hành vi gốc, không bị khoá "skip" mãi mãi.
      wasHydratedRef.current = false
      return
    }
    setLoadingInitial(true)
    cursorRef.current = null
    setHasMore(true)
    api.feed(null, limit, q || undefined)
      .then(res => {
        setDocuments(res.documents)
        setTotal(res.total)
        setHasMore(res.has_more)
        cursorRef.current = res.next_cursor
      })
      .catch(err => console.error('useFeed:', err))
      .finally(() => setLoadingInitial(false))
  }, [limit, userSub, q])

  // Khôi phục vị trí cuộn NGAY sau khi DOM đã có nội dung từ cache (trước khi trình duyệt vẽ khung
  // hình), tránh nháy về đầu trang rồi mới nhảy xuống. Ảnh/thumbnail PDF trong PostCard dùng
  // loading="lazy" và không có chiều cao cố định trước khi tải xong — lúc gọi scrollTo lần đầu, viewport
  // còn đang ở 0 nên các ảnh nằm xa chưa được trình duyệt coi là "gần viewport" để tải, khiến trang lúc
  // đó ngắn hơn thật, scrollTo bị kẹp gần đầu trang. Cuộn lại nhiều lần trong ~0.5s đầu để nhường thời
  // gian cho ảnh tải + trang nở ra; dừng ngay nếu người dùng tự cuộn tay.
  useLayoutEffect(() => {
    if (!wasHydratedRef.current || !feedCache) return
    const targetY = feedCache.scrollY
    window.scrollTo(0, targetY)

    let cancelled = false
    function stopReapplying() { cancelled = true }
    window.addEventListener('wheel', stopReapplying, { once: true, passive: true })
    window.addEventListener('touchstart', stopReapplying, { once: true, passive: true })

    // 3s thực (không đếm khung hình) — ảnh tải qua mạng chậm hơn nhiều so với tốc độ khung hình, đếm
    // khung dễ hết hạn quá sớm trước khi ảnh kịp tải xong.
    const deadline = Date.now() + 3000
    function reapply() {
      if (cancelled) return
      if (Math.abs(window.scrollY - targetY) > 2) window.scrollTo(0, targetY)
      if (Date.now() < deadline) requestAnimationFrame(reapply)
    }
    const raf = requestAnimationFrame(reapply)

    return () => {
      cancelAnimationFrame(raf)
      window.removeEventListener('wheel', stopReapplying)
      window.removeEventListener('touchstart', stopReapplying)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Ghi nhớ vị trí cuộn LIÊN TỤC trong lúc Bảng tin còn hiển thị — không thể đọc window.scrollY tại
  // thời điểm cleanup bên dưới, vì lúc cleanup chạy thì DOM đã chuyển sang trang mới (thường ngắn hơn,
  // không cuộn được) nên window.scrollY lúc đó đã bị trình duyệt đưa về 0 từ trước, không còn phản ánh
  // vị trí thật lúc rời Bảng tin. Chốt "đang ở '/'" trong onScroll: DOM co lại lúc chuyển trang tự bắn
  // thêm 1 sự kiện scroll với giá trị đã bị trình duyệt kẹp theo layout MỚI (đã đo được: sự kiện này lọt
  // vào TRƯỚC khi effect này kịp gỡ listener) — window.location.pathname đã đổi sang path mới đồng bộ
  // trước đó (history.pushState của react-router chạy ngay trong handler click, sớm hơn commit DOM), nên
  // lọc bỏ đúng sự kiện giả này bằng path thay vì tin mọi sự kiện scroll.
  const scrollYRef = useRef(0)
  useEffect(() => {
    function onScroll() {
      if (window.location.pathname === '/') scrollYRef.current = window.scrollY
    }
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  // Chụp lại state hiện tại + vị trí cuộn vào cache lúc unmount (rời Bảng tin) — luôn ghi đè bằng bản
  // mới nhất, để lần "Back" kế tiếp thấy đúng những gì đã tải/cuộn tới lúc rời đi.
  const latestRef = useRef({ documents, total, hasMore })
  latestRef.current = { documents, total, hasMore }
  useEffect(() => {
    return () => {
      feedCache = {
        key: cacheKey,
        documents: latestRef.current.documents,
        total: latestRef.current.total,
        hasMore: latestRef.current.hasMore,
        cursor: cursorRef.current,
        scrollY: scrollYRef.current,
        q,
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cacheKey])

  async function loadMore() {
    if (loadingMoreRef.current || !hasMore) return
    loadingMoreRef.current = true
    setLoadingMore(true)
    try {
      const res = await api.feed(cursorRef.current, limit, q || undefined)
      setDocuments(docs => [...docs, ...res.documents])
      if (res.total !== null) setTotal(res.total)
      setHasMore(res.has_more)
      cursorRef.current = res.next_cursor
    } catch (err) {
      console.error('useFeed.loadMore:', err)
    } finally {
      loadingMoreRef.current = false
      setLoadingMore(false)
    }
  }

  // Cập nhật số phiếu + bình chọn của tôi cho 1 tài liệu tại chỗ (vote lạc quan + đồng bộ server) —
  // tránh refetch cả danh sách chỉ để đổi 2 con số.
  const updateFeedVote = (
    id: string,
    patch: { upvotes: number; downvotes: number; my_vote: 'up' | 'down' | null },
  ) => setDocuments(docs => docs.map(d => (d.id === id ? { ...d, ...patch } : d)))

  return { documents, total, hasMore, loadingInitial, loadingMore, loadMore, updateFeedVote }
}

// Các "bộ" (giáo trình/slides nhiều phần) của môn — để gom phần khi hiển thị + chọn "thêm vào bộ đã có".
export function useDocumentGroups(courseId: string | null, facultyId: string | null, userSub: string | null = null) {
  const [groups, setGroups] = useState<DocumentGroup[]>([])
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (!courseId) { setGroups([]); return }
    setLoading(true)
    api.documentGroups(courseId, facultyId)
      .then(setGroups)
      .catch(err => console.error('useDocumentGroups:', err))
      .finally(() => setLoading(false))
  }, [courseId, facultyId, userSub])

  return { groups, loading }
}
