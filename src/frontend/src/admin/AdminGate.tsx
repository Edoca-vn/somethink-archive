import { useEffect, useState, lazy, Suspense } from "react";
import { ShieldAlert, LogIn, GraduationCap, Loader2, ServerCrash } from "lucide-react";
import { api, getToken, setToken, clearToken, exchangeCode, googleLoginUrl } from "../lib/api";

// Dashboard nặng (recharts) — chỉ lazy-load SAU khi xác nhận là admin để không lọt vào bundle người chưa-admin.
const AdminApp = lazy(() => import("./AdminApp"));
// Trang duyệt block OCR (katex) — chunk lazy RIÊNG để katex không lọt vào bundle dashboard.
const OcrReviewPage = lazy(() => import("./review/OcrReviewPage"));
// Trang nghiệm thu truy hồi RAG — chunk lazy riêng, không lọt vào bundle dashboard.
const ChatSearchPage = lazy(() => import("./chat/ChatSearchPage"));

// /admin/review/<uuid> → trang duyệt block full-screen; /admin/chat → trang thử truy hồi RAG;
// mọi path /admin* khác → dashboard.
const REVIEW_PATH_RE = /^\/admin\/review\/([0-9a-fA-F-]{36})\/?$/;
const CHAT_PATH_RE = /^\/admin\/chat\/?$/;

const EDU_BLUE = "#0056b3";
const FONT = "'Inter', 'Segoe UI', system-ui, sans-serif";

type Phase = "loading" | "login" | "denied" | "error" | "admin";

/**
 * Cổng xác thực + phân quyền cho /admin (lớp UX — bảo mật thật nằm ở require_admin phía backend).
 * Luồng: đổi ?code= (nếu vừa OAuth về) → kiểm token → hỏi /auth/me.is_admin → cho vào / 403 / đăng nhập.
 */
export default function AdminGate() {
  const [phase, setPhase] = useState<Phase>("loading");

  useEffect(() => {
    let cancelled = false;

    async function run() {
      // 1) Vừa từ Google OAuth quay lại /admin với ?code= → đổi lấy JWT (một lần) rồi xóa khỏi URL.
      const params = new URLSearchParams(window.location.search);
      const code = params.get("code");
      if (code) {
        params.delete("code");
        const newUrl = params.toString()
          ? `${window.location.pathname}?${params}`
          : window.location.pathname;
        window.history.replaceState({}, "", newUrl);
        try {
          setToken(await exchangeCode(code));
        } catch {
          /* đổi mã thất bại → rơi xuống bước kiểm token (sẽ ra màn hình đăng nhập) */
        }
      }

      // 2) Không có token → yêu cầu đăng nhập.
      if (!getToken()) {
        if (!cancelled) setPhase("login");
        return;
      }

      // 3) Có token → hỏi /auth/me xem có phải admin không.
      try {
        const me = await api.me();
        if (!cancelled) setPhase(me.is_admin ? "admin" : "denied");
      } catch (err) {
        if (cancelled) return;
        // getJson ném Error("<status> <statusText> on ...") → đọc mã trạng thái ở đầu chuỗi.
        const status = parseInt(String((err as Error).message), 10);
        if (status === 401) {
          clearToken();        // token hết hạn/không hợp lệ → đăng nhập lại
          setPhase("login");
        } else {
          setPhase("error");   // backend lỗi/mạng → cho thử lại
        }
      }
    }

    run();
    return () => { cancelled = true; };
  }, []);

  if (phase === "admin") {
    const path = window.location.pathname;
    const reviewMatch = path.match(REVIEW_PATH_RE);
    return (
      <Suspense fallback={<Shell><Spinner label="Đang tải bảng quản trị…" /></Shell>}>
        {reviewMatch ? <OcrReviewPage documentId={reviewMatch[1]} />
          : CHAT_PATH_RE.test(path) ? <ChatSearchPage />
          : <AdminApp />}
      </Suspense>
    );
  }

  if (phase === "loading") {
    return <Shell><Spinner label="Đang kiểm tra quyền truy cập…" /></Shell>;
  }

  if (phase === "login") {
    return (
      <Shell>
        <Brand />
        <div className="mt-6 flex flex-col items-center text-center">
          <h1 className="text-lg font-bold text-gray-800">Khu vực quản trị</h1>
          <p className="text-sm text-gray-500 mt-1 max-w-xs">
            Bạn cần đăng nhập bằng tài khoản quản trị để tiếp tục.
          </p>
          <button
            onClick={() => { window.location.href = googleLoginUrl("/admin"); }}
            className="mt-6 flex items-center gap-2 px-5 py-2.5 text-sm font-medium text-white transition-colors"
            style={{ backgroundColor: EDU_BLUE }}
          >
            <LogIn size={16} />
            Đăng nhập với Google
          </button>
        </div>
      </Shell>
    );
  }

  if (phase === "denied") {
    return (
      <Shell>
        <div className="flex flex-col items-center text-center">
          <div className="p-3 rounded-full" style={{ backgroundColor: "#fef2f2" }}>
            <ShieldAlert size={28} style={{ color: "#dc2626" }} />
          </div>
          <h1 className="text-lg font-bold text-gray-800 mt-4">Không có quyền truy cập</h1>
          <p className="text-sm text-gray-500 mt-1 max-w-xs">
            Tài khoản của bạn không nằm trong danh sách quản trị viên.
          </p>
          <div className="mt-6 flex flex-col items-center gap-3">
            <button
              onClick={() => { window.location.href = "/"; }}
              className="flex items-center gap-2 px-5 py-2.5 text-sm font-medium text-white transition-colors"
              style={{ backgroundColor: EDU_BLUE }}
            >
              Về trang chủ
            </button>
            <button
              onClick={() => { clearToken(); window.location.href = googleLoginUrl("/admin"); }}
              className="text-xs text-gray-400 hover:text-gray-600 transition-colors underline"
            >
              Đăng nhập bằng tài khoản khác
            </button>
          </div>
        </div>
      </Shell>
    );
  }

  // phase === "error"
  return (
    <Shell>
      <div className="flex flex-col items-center text-center">
        <div className="p-3 rounded-full" style={{ backgroundColor: "#fffbeb" }}>
          <ServerCrash size={28} style={{ color: "#d97706" }} />
        </div>
        <h1 className="text-lg font-bold text-gray-800 mt-4">Không kết nối được máy chủ</h1>
        <p className="text-sm text-gray-500 mt-1 max-w-xs">
          Đã xảy ra lỗi khi xác minh quyền truy cập. Vui lòng thử lại.
        </p>
        <button
          onClick={() => window.location.reload()}
          className="mt-6 flex items-center gap-2 px-5 py-2.5 text-sm font-medium text-white transition-colors"
          style={{ backgroundColor: EDU_BLUE }}
        >
          Thử lại
        </button>
      </div>
    </Shell>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  return (
    <div
      className="min-h-screen bg-gray-50 flex items-center justify-center p-4"
      style={{ fontFamily: FONT }}
    >
      <div className="bg-white border border-gray-200 shadow-sm px-8 py-10 w-full max-w-sm flex flex-col items-center">
        {children}
      </div>
    </div>
  );
}

function Brand() {
  return (
    <div className="flex items-center gap-3">
      <div className="flex items-center justify-center w-9 h-9" style={{ backgroundColor: EDU_BLUE }}>
        <GraduationCap size={20} className="text-white" />
      </div>
      <div className="flex flex-col leading-none">
        <span className="text-base font-bold tracking-tight" style={{ color: EDU_BLUE }}>EduDocs</span>
        <span className="text-xs text-gray-400 tracking-wide">Admin Dashboard</span>
      </div>
    </div>
  );
}

function Spinner({ label }: { label: string }) {
  return (
    <div className="flex flex-col items-center text-center">
      <Loader2 size={28} className="animate-spin" style={{ color: EDU_BLUE }} />
      <p className="text-sm text-gray-500 mt-3">{label}</p>
    </div>
  );
}
