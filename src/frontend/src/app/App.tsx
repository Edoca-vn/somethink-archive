import { useState, useMemo, useRef, useEffect } from "react";
import { ChevronDown, ChevronLeft, ChevronRight, BookMarked, Plus } from "lucide-react";
import { Sidebar } from "./components/Sidebar";
import { SiteHeader } from "./components/SiteHeader";
import { CourseCard } from "./components/CourseCard";
import { SearchBar } from "./components/SearchBar";
import { CourseModal } from "./components/CourseModal";
import { UploadModal } from "./components/UploadModal";
import { WelcomeIntro } from "./components/WelcomeIntro";
import { MaintenanceBanner } from "./components/MaintenanceBanner";
import { Feed } from "./components/Feed";
import { ScrollToTopButton } from "./components/ScrollToTopButton";
import type { Course } from "./components/data";
import { poolDocCount, poolFaculty } from "./components/coursePool";
import type { DocType } from "../lib/api";
import { useCourses, useCategories, useAuth, type AuthUser } from "../lib/hooks";
import { StudyProfileGate, needsStudyProfile } from "../account/StudyProfileGate";
import { getPageNumbers } from "../lib/pagination";
import {
  Pagination,
  PaginationContent,
  PaginationItem,
  PaginationEllipsis,
} from "./components/ui/pagination";

type SortOption = "name" | "docs" | "credits";

// Tag "cấp độ" được ưu tiên hiển thị trước (theo trình tự này); các tag chủ đề còn lại xếp A–Z.
const LEVEL_TAGS = ["Đại cương", "Chuyên ngành", "Nâng cao"];

// Cờ "ý định đóng góp" sống sót qua redirect OAuth (login làm mới toàn trang).
// Giá trị = JSON { courseId, docType, groupId, facultyId } — courseId rỗng/null cho nút thêm tài liệu chung;
// docType/groupId có khi mở từ "đóng góp thêm vào bộ này" (preselect tab + bộ); facultyId = khoa nơi mở
// form (tab, hoặc kho đang xem trong trang môn). Tương thích ngược: chuỗi cũ = courseId.
const PENDING_UPLOAD_KEY = "pending_upload";

// Khối kiến thức chung: các môn `faculty_id='chung'` cũng hiển thị & tìm kiếm được trong mọi Khoa
// học thuật (section='khoa'), không chỉ ở tab "Chung". LOẠI TRỪ nhóm "Khác" (vd Ngoại ngữ, section='khac').
const CHUNG_ID = "chung";

// Ý định đóng góp (môn + loại tài liệu + bộ + khoa nơi mở form) — dùng cho cả mở ngay lẫn nhớ qua redirect OAuth.
type UploadIntent = {
  courseId: string | null; docType?: DocType | null; groupId?: string | null; facultyId?: string | null;
};

// Cờ "đã xem giới thiệu lần đầu" — sống vĩnh viễn ở localStorage để intro chỉ hiện 1 lần/máy.
const INTRO_SEEN_KEY = "somethink_intro_seen";

// Chuẩn hóa chuỗi: bỏ dấu tiếng Việt + gộp i↔y + lowercase để tìm kiếm không phân biệt dấu/biến thể.
const norm = (s: string) =>
  s.normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/g, "d").replace(/Đ/g, "D")
    .toLowerCase().replace(/y/g, "i").trim();

export default function App() {
  const { courses, loading } = useCourses();
  const { categories } = useCategories();
  const { user, logout, setAlias, saveStudyProfile } = useAuth();

  // Sau khi đăng nhập từ lời mời "đóng góp" (redirect OAuth làm mới trang): tự mở lại form upload.
  // Chờ `loading=false` để danh sách môn sẵn sàng cho prefill; tiêu thụ cờ 1 lần rồi xoá.
  useEffect(() => {
    if (!user || loading) return;
    const raw = sessionStorage.getItem(PENDING_UPLOAD_KEY);
    if (raw === null) return;
    sessionStorage.removeItem(PENDING_UPLOAD_KEY);
    // JSON { courseId, docType, groupId, facultyId }; fallback coi chuỗi cũ là courseId thuần.
    let intent: UploadIntent = { courseId: null };
    try {
      const p = JSON.parse(raw);
      intent = {
        courseId: p.courseId ?? null, docType: p.docType ?? null, groupId: p.groupId ?? null,
        facultyId: p.facultyId ?? null,
      };
    } catch {
      intent = { courseId: raw || null };
    }
    setUploadCourseId(intent.courseId);
    setUploadDocType(intent.docType ?? null);
    setUploadGroupId(intent.groupId ?? null);
    setUploadFacultyId(intent.facultyId ?? null);
    setUploadModalOpen(true);
  }, [user, loading]);

  // Lần đầu vào trang (chưa có cờ) → mở giới thiệu. Bỏ qua nếu vừa redirect OAuth về (đang chờ mở
  // lại form upload) để không chồng 2 lớp modal.
  useEffect(() => {
    if (localStorage.getItem(INTRO_SEEN_KEY)) return;
    if (sessionStorage.getItem(PENDING_UPLOAD_KEY) !== null) return;
    setIntroOpen(true);
  }, []);

  // Đóng giới thiệu: ghi cờ (không hiện lại) rồi nhá sáng nút "+" ~3.5s để mời người dùng đóng góp.
  function dismissIntro() {
    localStorage.setItem(INTRO_SEEN_KEY, "1");
    setIntroOpen(false);
    setHighlightUpload(true);
    setTimeout(() => setHighlightUpload(false), 3500);
  }

  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [selectedCategory, setSelectedCategory] = useState("all");
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState<SortOption>("docs");
  const [filterTag, setFilterTag] = useState<string>("all");
  const [selectedCourse, setSelectedCourse] = useState<Course | null>(null);
  // Khoa đang xem khi mở trang môn: tab khoa đang chọn, hoặc khoa của bài post nếu mở từ Bảng tin.
  // Trang môn hiện kho poolFaculty(môn, khoa này) — mỗi khoa một kho tài liệu (coursePool.ts).
  const [courseViewFacultyId, setCourseViewFacultyId] = useState<string | null>(null);
  const [sortDropdownOpen, setSortDropdownOpen] = useState(false);
  const [uploadModalOpen, setUploadModalOpen] = useState(false);
  const [uploadCourseId, setUploadCourseId] = useState<string | null>(null);
  const [uploadDocType, setUploadDocType] = useState<DocType | null>(null); // preselect tab khi mở (vd góp thêm vào bộ)
  const [uploadGroupId, setUploadGroupId] = useState<string | null>(null);  // preselect bộ "Thêm vào bộ đã có"
  const [uploadFacultyId, setUploadFacultyId] = useState<string | null>(null); // khoa nơi mở form → kho điền sẵn
  const [introOpen, setIntroOpen] = useState(false);
  const [highlightUpload, setHighlightUpload] = useState(false);

  const PAGE_SIZE = 12;
  const [currentPage, setCurrentPage] = useState(1);
  const scrollOnPageChange = useRef(false);

  const currentCategory =
    selectedCategory === "all"
      ? null
      : categories.find((c) => c.id === selectedCategory);

  // Chèn môn Khối kiến thức chung vào Khoa học thuật (section 'khoa'). Với tab "Chung" đang chọn: cờ
  // true nhưng điều kiện lọc rút gọn về đúng môn Chung nên tab không đổi. 'ngoai-ngu' (khac) → không chèn.
  const includeChung = selectedCategory !== "all" && currentCategory?.section === "khoa";

  const filteredCourses = useMemo(() => {
    let result = courses;

    // Category filter: môn hiện ở mọi khoa có học nó (khoa phụ trách ∪ khoa của ngành — `faculties`).
    // Khoa học thuật kèm luôn môn Chung; tab "Chung" và nhóm "Khác" giữ nguyên chỉ môn của mình.
    if (selectedCategory !== "all") {
      result = result.filter((c) => c.faculties.includes(selectedCategory) || (includeChung && c.category === CHUNG_ID));
    }

    // Search filter (chuẩn hóa: bỏ dấu, i↔y, không phân biệt hoa/thường)
    if (search.trim()) {
      const q = norm(search);
      result = result.filter(
        (c) => norm(c.name).includes(q) || norm(c.code).includes(q)
      );
    }

    // Tag filter
    if (filterTag !== "all") {
      result = result.filter((c) => c.tags.includes(filterTag));
    }

    // Sort
    result = [...result].sort((a, b) => {
      if (sort === "name") return a.name.localeCompare(b.name, "vi");
      if (sort === "docs") return poolDocCount(b, selectedCategory) - poolDocCount(a, selectedCategory);
      if (sort === "credits") return b.credits - a.credits;
      return 0;
    });

    return result;
  }, [courses, selectedCategory, includeChung, search, filterTag, sort]);

  useEffect(() => {
    setCurrentPage(1);
  }, [selectedCategory, search, filterTag, sort]);

  // Tag khả dụng = các tag thực có trong môn của khoa đang chọn (cấp độ trước, rồi A–Z).
  const availableTags = useMemo(() => {
    const scope =
      selectedCategory === "all"
        ? courses
        : courses.filter((c) => c.faculties.includes(selectedCategory) || (includeChung && c.category === CHUNG_ID));
    const set = new Set<string>();
    for (const c of scope) for (const t of c.tags) set.add(t);
    const levels = LEVEL_TAGS.filter((t) => set.has(t));
    const topics = [...set]
      .filter((t) => !LEVEL_TAGS.includes(t))
      .sort((a, b) => a.localeCompare(b, "vi"));
    return ["all", ...levels, ...topics];
  }, [courses, selectedCategory, includeChung]);

  // Đổi khoa → bộ lọc tag có thể không còn hợp lệ, đưa về "Tất cả".
  useEffect(() => {
    setFilterTag("all");
  }, [selectedCategory]);

  const totalPages = Math.ceil(filteredCourses.length / PAGE_SIZE);
  const paginatedCourses = filteredCourses.slice(
    (currentPage - 1) * PAGE_SIZE,
    currentPage * PAGE_SIZE
  );

  function goToPage(n: number) {
    scrollOnPageChange.current = true;
    setCurrentPage(n);
  }

  useEffect(() => {
    if (scrollOnPageChange.current) {
      scrollOnPageChange.current = false;
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  }, [currentPage]);

  const sortLabels: Record<SortOption, string> = {
    name: "Tên môn",
    docs: "Số tài liệu",
    credits: "Tín chỉ",
  };

  // Chỉ mở form đóng góp khi đã đăng nhập; chưa thì dẫn THẲNG tới trang đăng nhập (bỏ bước hỏi).
  // Nhớ môn + loại + bộ + khoa qua sessionStorage để tự mở lại form sau khi đăng nhập xong.
  // `facultyId` = khoa nơi mở form (tab, hoặc kho đang xem trong trang môn) — form dùng nó điền sẵn kho
  // khi khoa người đăng không học môn. `opts` có khi mở từ "đóng góp thêm vào bộ này": preselect tab
  // (docType) + bộ (groupId).
  function requestUpload(
    courseId: string | null, facultyId: string | null, opts?: { docType?: DocType; groupId?: string },
  ) {
    if (!user) {
      // Cờ sessionStorage sống qua điều hướng cùng tab → sau đăng nhập (mật khẩu lẫn Google)
      // quay về "/" sẽ tự mở lại form upload (effect tiêu thụ PENDING_UPLOAD_KEY).
      sessionStorage.setItem(
        PENDING_UPLOAD_KEY,
        JSON.stringify({ courseId, docType: opts?.docType ?? null, groupId: opts?.groupId ?? null, facultyId }),
      );
      window.location.href = "/login";
      return;
    }
    setUploadCourseId(courseId);
    setUploadDocType(opts?.docType ?? null);
    setUploadGroupId(opts?.groupId ?? null);
    setUploadFacultyId(facultyId);
    setUploadModalOpen(true);
  }

  // Kho đang xem trong trang môn đang mở (null khi chưa mở môn nào).
  const viewedPool = selectedCourse ? poolFaculty(selectedCourse, courseViewFacultyId) : null;

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col">
      {/* ── Thông báo bảo trì (tự ẩn sau 22/6, đóng được) ── */}
      <MaintenanceBanner />

      {/* ── Top Header ── */}
      <SiteHeader user={user} onLogout={logout} active="home" onMenuClick={() => setSidebarOpen(true)} />

      {/* ── Body ── */}
      <div className="flex-1">
      <div className="flex max-w-screen-xl mx-auto w-full">
        {/* Sidebar */}
        <Sidebar
          categories={categories}
          selectedCategory={selectedCategory}
          onSelectCategory={setSelectedCategory}
          isOpen={sidebarOpen}
          onClose={() => setSidebarOpen(false)}
        />

        {/* Main content */}
        <main className="flex-1 min-w-0 px-4 sm:px-6 py-6">
          {/* ── Section title ── */}
          <div className="mb-6">
            <div className="flex items-end gap-3 mb-1">
              <BookMarked size={20} style={{ color: "#0056b3" }} className="mb-0.5" />
              <h1 className="text-gray-900">
                {currentCategory ? currentCategory.name : "Bảng tin"}
              </h1>
            </div>
            {/* Underline accent */}
            <div className="h-px bg-gray-200 relative mt-2">
              <div
                className="absolute left-0 top-0 h-px w-24 rounded"
                style={{ backgroundColor: "#0056b3" }}
              />
            </div>
          </div>

          {selectedCategory === "all" ? (
            <Feed
              currentUserSub={user?.sub ?? null}
              onOpenCourse={(courseId, facultyId) => {
                const c = courses.find((c) => c.id === courseId);
                if (c) {
                  setSelectedCourse(c);
                  setCourseViewFacultyId(facultyId);
                }
              }}
            />
          ) : (
          <>
          {/* ── Search + Filters ── */}
          <div className="flex flex-col sm:flex-row gap-3 mb-6">
            <SearchBar value={search} onChange={setSearch} />

            {/* Sort dropdown */}
            <div className="relative flex-shrink-0">
              <button
                onClick={() => setSortDropdownOpen((v) => !v)}
                className="flex items-center gap-2 px-3.5 py-2.5 bg-white border border-gray-200 rounded text-sm text-gray-600 hover:border-[#0056b3]/50 transition-colors min-w-[150px] justify-between"
              >
                <span>Sắp xếp: {sortLabels[sort]}</span>
                <ChevronDown size={14} className={`transition-transform ${sortDropdownOpen ? "rotate-180" : ""}`} />
              </button>
              {sortDropdownOpen && (
                <div className="absolute right-0 top-full mt-1 bg-white border border-gray-200 rounded shadow-lg z-10 min-w-full overflow-hidden">
                  {(["docs", "name", "credits"] as SortOption[]).map((s) => (
                    <button
                      key={s}
                      onClick={() => { setSort(s); setSortDropdownOpen(false); }}
                      className={`w-full text-left px-4 py-2.5 text-sm transition-colors ${
                        sort === s ? "text-[#0056b3] bg-[#0056b3]/05" : "text-gray-600 hover:bg-gray-50"
                      }`}
                    >
                      {sortLabels[s]}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* ── Tag filter pills ── */}
          <div className="flex flex-wrap gap-2 mb-6">
            {availableTags.map((tag) => (
              <button
                key={tag}
                onClick={() => setFilterTag(tag)}
                className={`px-3.5 py-1.5 rounded-full text-xs border transition-all ${
                  filterTag === tag
                    ? "text-white border-transparent"
                    : "text-gray-500 border-gray-200 bg-white hover:border-[#0056b3]/40 hover:text-[#0056b3]"
                }`}
                style={filterTag === tag ? { backgroundColor: "#0056b3", borderColor: "#0056b3" } : {}}
              >
                {tag === "all" ? "Tất cả" : tag}
              </button>
            ))}
          </div>

          {/* ── Results count ── */}
          <div className="flex items-center justify-between mb-4">
            <p className="text-xs text-gray-400">
              {filteredCourses.length} môn học
              {search ? ` cho "${search}"` : ""}
              {totalPages > 1 ? ` – trang ${currentPage}/${totalPages}` : ""}
            </p>
          </div>

          {/* ── Course Grid ── */}
          {loading ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {Array.from({ length: 6 }).map((_, i) => (
                <div key={i} className="h-40 bg-gray-100 rounded animate-pulse" />
              ))}
            </div>
          ) : filteredCourses.length > 0 ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {paginatedCourses.map((course) => (
                <CourseCard
                  key={course.id}
                  course={course}
                  docCount={poolDocCount(course, selectedCategory)}
                  onClick={(c) => {
                    setSelectedCourse(c);
                    setCourseViewFacultyId(selectedCategory);
                  }}
                />
              ))}
            </div>
          ) : (
            <div className="flex flex-col items-center justify-center py-20 text-center">
              <div
                className="w-14 h-14 rounded-full flex items-center justify-center mb-4"
                style={{ backgroundColor: "#0056b3" + "12" }}
              >
                <BookMarked size={24} style={{ color: "#0056b3" }} />
              </div>
              <p className="text-gray-500 text-sm mb-1">Không tìm thấy môn học</p>
              <p className="text-gray-400 text-xs">Thử thay đổi từ khóa hoặc bộ lọc</p>
            </div>
          )}

          {/* ── Pagination ── */}
          {totalPages > 1 && (
            <div className="mt-8">
              <Pagination>
                <PaginationContent className="gap-1">
                  {/* Prev */}
                  <PaginationItem>
                    <button
                      onClick={() => goToPage(Math.max(1, currentPage - 1))}
                      disabled={currentPage === 1}
                      className={`flex items-center gap-1 px-3 h-9 rounded text-sm border transition-colors ${
                        currentPage === 1
                          ? "border-gray-200 text-gray-300 cursor-not-allowed"
                          : "border-gray-200 text-gray-600 hover:border-[#0056b3]/40 hover:text-[#0056b3]"
                      }`}
                    >
                      <ChevronLeft size={15} />
                      <span className="hidden sm:inline"></span>
                    </button>
                  </PaginationItem>

                  {/* Page numbers */}
                  {getPageNumbers(currentPage, totalPages).map((p, i) =>
                    p === "..." ? (
                      <PaginationItem key={`ellipsis-${i}`}>
                        <PaginationEllipsis />
                      </PaginationItem>
                    ) : (
                      <PaginationItem key={p}>
                        <button
                          onClick={() => goToPage(p)}
                          className={`w-9 h-9 rounded text-sm border transition-colors ${
                            currentPage === p
                              ? "text-white border-transparent"
                              : "border-gray-200 text-gray-600 hover:border-[#0056b3]/40 hover:text-[#0056b3]"
                          }`}
                          style={currentPage === p ? { backgroundColor: "#0056b3" } : {}}
                        >
                          {p}
                        </button>
                      </PaginationItem>
                    )
                  )}

                  {/* Next */}
                  <PaginationItem>
                    <button
                      onClick={() => goToPage(Math.min(totalPages, currentPage + 1))}
                      disabled={currentPage === totalPages}
                      className={`flex items-center gap-1 px-3 h-9 rounded text-sm border transition-colors ${
                        currentPage === totalPages
                          ? "border-gray-200 text-gray-300 cursor-not-allowed"
                          : "border-gray-200 text-gray-600 hover:border-[#0056b3]/40 hover:text-[#0056b3]"
                      }`}
                    >
                      <span className="hidden sm:inline"></span>
                      <ChevronRight size={15} />
                    </button>
                  </PaginationItem>
                </PaginationContent>
              </Pagination>
            </div>
          )}
          </>
          )}
        </main>
      </div>
      </div>

      {/* ── Footer ── */}
      <footer className="bg-white border-t border-gray-200 py-5 mt-8">
        <div className="max-w-screen-xl mx-auto px-6 flex flex-col sm:flex-row items-center justify-between gap-2">
          <p className="text-xs text-gray-400">
            © 2026 Some think – Dành cho sinh viên Trường ĐH Khoa học Tự nhiên. Bản quyền hệ thống website đã được bảo lưu.
          </p>
          <div className="flex items-center gap-4 text-xs text-gray-400">
            {["Điều khoản", "Quyền riêng tư"].map((label) => (
              <span key={label} className="relative group">
                <span className="hover:text-[#0056b3] transition-colors cursor-default">
                  {label}
                </span>
                <span className="pointer-events-none absolute left-1/2 bottom-full mb-2 -translate-x-1/2 whitespace-nowrap rounded bg-gray-900 px-2.5 py-1.5 text-xs text-white opacity-0 shadow-lg transition-opacity duration-150 group-hover:opacity-100 z-50">
                  Nội dung này sẽ sớm được triển khai nhé 😘
                </span>
              </span>
            ))}
            <span className="relative group">
              <a href="https://github.com/Dr-Vphuc" target="_blank" rel="noopener noreferrer" className="hover:text-[#0056b3] transition-colors">Về tôi</a>
              <span className="pointer-events-none absolute right-0 bottom-full mb-2 whitespace-nowrap rounded bg-gray-900 px-2.5 py-1.5 text-xs text-white text-center opacity-0 shadow-lg transition-opacity duration-150 group-hover:opacity-100 z-50">
                Hãy star cho tôi 1 vài repo nếu bạn thấy<br />đóng góp của tôi có ý nghĩa nhé. 🌟
              </span>
            </span>
          </div>
        </div>
      </footer>

      {/* ── Floating Upload Button ── */}
      <div className="fixed bottom-6 right-6 z-20">
        <span
          className="absolute inset-0 rounded-full animate-ping opacity-40"
          style={{ backgroundColor: "#0056b3" }}
        />
        <button
          onClick={() => requestUpload(null, selectedCategory === "all" ? null : selectedCategory)}
          className={`relative w-14 h-14 rounded-full shadow-lg flex items-center justify-center transition-all hover:scale-110 hover:shadow-xl ${
            highlightUpload ? "scale-110 ring-4 ring-offset-2 ring-[#0056b3]/40" : ""
          }`}
          style={{ backgroundColor: "#0056b3" }}
          aria-label="Thêm tài liệu"
        >
          <Plus size={24} className="text-white" />
        </button>
      </div>

      {/* ── Lên đầu trang: chỉ Bảng tin (tab khoa đã phân trang) ──
          Cùng hàng với nút "+", tâm ngang nhau: nút "+" 56px ở đáy 24px ⇒ tâm cách đáy 52px, nút này 44px ⇒
          đáy 30px. Mép phải nút thẳng mép phải bài đăng: cột max-w-screen-xl (1280px) căn giữa, main px-6
          ⇒ mép bài đăng cách mép phải màn 50% − 640 + 24 = 50% − 616px (`right` % của fixed tính theo
          khung nhìn không gồm thanh cuộn, đúng bề rộng cột được căn). Màn hẹp hơn ~1416px thì mép bài đăng
          chui dưới nút "+" ⇒ max() lùi nút về cách trái nút "+" 12px: 24 + 56 + 12 = 92px.
          Đứng SAU nút "+" trong DOM: cùng z-20, đứng trước thì vòng animate-ping của nút "+" vẽ đè lên. */}
      {selectedCategory === "all" && (
        <ScrollToTopButton className="bottom-[30px] right-[max(92px,calc(50%_-_616px))]" />
      )}

      {/* ── Course Modal ── */}
      <CourseModal
        course={selectedCourse}
        // Môn cùng nhóm chỉ thực sự chung kho khi khoa của kho đang xem cũng học môn đó: tài liệu của
        // môn kia ở kho này phải có document_faculty(môn kia, kho) = kho.
        sharedWith={
          selectedCourse?.syncGroup && viewedPool
            ? courses
                .filter((c) => c.syncGroup === selectedCourse.syncGroup && c.id !== selectedCourse.id
                  && c.faculties.includes(viewedPool))
                .map((c) => c.code)
            : []
        }
        poolFacultyId={viewedPool}
        onClose={() => setSelectedCourse(null)}
        onContribute={() => requestUpload(selectedCourse ? selectedCourse.id : null, viewedPool)}
        onContributeToGroup={(g) => requestUpload(selectedCourse?.id ?? null, viewedPool, { docType: g.doc_type, groupId: g.id })}
        currentUserSub={user?.sub ?? null}
      />

      {/* ── Giới thiệu lần đầu (auto-labeling AI) ──
          Nhường thẻ thông tin học tập: chờ nạp xong /auth/me và khai xong mới hiện, không chồng hai lớp. */}
      {introOpen && !(user && (!user.profileLoaded || needsStudyProfile(user))) && <WelcomeIntro onClose={dismissIntro} />}

      {/* ── Upload Modal ── */}
      {uploadModalOpen && user && (
        <UploadModal
          courses={courses}
          user={user}
          setAlias={setAlias}
          defaultCourseId={uploadCourseId}
          defaultDocType={uploadDocType}
          defaultGroupId={uploadGroupId}
          contextFacultyId={uploadFacultyId}
          onClose={() => setUploadModalOpen(false)}
        />
      )}

      {/* ── Thông tin học tập bắt buộc (phủ lên mọi thứ, kể cả form upload tự mở sau OAuth) ── */}
      {needsStudyProfile(user) && <StudyProfileGate user={user} onSave={saveStudyProfile} />}

    </div>
  );
}
