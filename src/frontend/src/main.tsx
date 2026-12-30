import { StrictMode, lazy, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Routes, Route } from "react-router";
import "./styles/index.css";
import App from "./app/App";
import { initAnalytics } from "./lib/analytics";

// Đếm lượt truy cập (GA4) — chỉ chạy ở bản production khi đã cấu hình Measurement ID.
initAnalytics();

// Tắt cơ chế tự khôi phục cuộn của trình duyệt cho nút Back/Forward — để lib/hooks.ts::useFeed tự quyết
// định (feedCache + reapply theo layout ảnh lazy-load), tránh 2 cơ chế giành nhau vị trí cuộn.
if ('scrollRestoration' in window.history) {
  window.history.scrollRestoration = 'manual';
}

// Trang admin nằm chung bundle nhưng tách chunk (lazy) để recharts không lọt vào bundle công khai.
// AdminGate (nhẹ) bọc xác thực + phân quyền rồi mới lazy-load dashboard bên trong.
// Điều hướng các trang này đơn giản bằng path-check — không dùng router; nginx prod có SPA-fallback nên
// không path nào 404. Riêng cặp Bảng tin ("/") ↔ /documents/:id dùng react-router thật (xem nhánh dưới
// cùng) để bấm vào 1 tài liệu rồi quay lại không làm mất vị trí cuộn + dữ liệu đã tải của Bảng tin.
const AdminGate = lazy(() => import("./admin/AdminGate"));
const LoginPage = lazy(() => import("./auth/LoginPage"));
const VerifyPage = lazy(() => import("./auth/VerifyPage"));
const ForgotPasswordPage = lazy(() => import("./auth/ForgotPasswordPage"));
const ResetPasswordPage = lazy(() => import("./auth/ResetPasswordPage"));
const AccountSettingsPage = lazy(() => import("./account/AccountSettingsPage"));
const ContributePage = lazy(() => import("./contribute/ContributePage"));
const ProfilePage = lazy(() => import("./profile/ProfilePage"));
// 🚨 ChatPage BẮT BUỘC lazy: nó kéo theo lib/math.tsx, mà file đó import katex.min.css — nạp thẳng
// là KaTeX + CSS của nó rơi vào bundle trang chủ, thứ mà mọi khách vãng lai đều phải tải.
const ChatPage = lazy(() => import("./chat/ChatPage"));
const DocumentDetailPage = lazy(() => import("./documents/DocumentDetailPage"));
// Trang demo OCR công khai cho nhà tuyển dụng. BẮT BUỘC lazy vì cùng lý do với ChatPage (kéo KaTeX).
const OcrDemoPage = lazy(() => import("./demo/OcrDemoPage"));
const path = window.location.pathname;
const isAdmin = path.startsWith("/admin");
const isLogin = path === "/login";
const isVerify = path === "/verify"; // đích của link mail xác nhận đăng ký (?token=...)
const isForgotPassword = path === "/forgot-password";
const isResetPassword = path === "/reset-password"; // đích của link mail quên mật khẩu (?token=...)
const isAccount = path === "/account"; // đổi bí danh + đổi/đặt mật khẩu, yêu cầu đã đăng nhập
const isContribute = path === "/contribute"; // hướng dẫn đóng góp + quyền lợi contributor, xem được cả khi chưa đăng nhập
// Hồ sơ cá nhân: Tổng quan (bảng nhiệt + hoạt động) và Tài liệu (quyết định duyệt + thưởng trên tài
// liệu của CHÍNH người đang xem, Đợt 13). Trang tự đá sang /login khi chưa có token, khác
// /contribute vốn công khai.
const isProfile = path === "/profile";
// /my-contributions là đường CŨ của tab Tài liệu (trước 12/09/2026). Giữ sống vì nó đã đi vào
// bookmark và các mail thông báo; chuyển thẳng sang tab tương ứng.
if (path === "/my-contributions") {
  window.location.replace("/profile?tab=tai-lieu" + window.location.hash);
}
// So trên pathname nên `/chat?c=<id>` (mở lại hội thoại cũ) vẫn khớp. Cửa vào là link ở header
// (SiteHeader, hiện ở mọi khổ màn hình); trang tự xử khách chưa đăng nhập nên không cần chặn ở đây.
const isChat = path === "/chat";
// Công khai, không cần đăng nhập, song ngữ (?lang=vi|en). Ảnh mẫu nằm ở /demo-assets/ocr/ chứ không ở
// /demo/ocr/ — thư mục trùng đường dẫn trang thì nginx (try_files $uri $uri/) trả 403.
const isOcrDemo = path === "/demo/ocr";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    {isAdmin ? (
      <Suspense fallback={null}>
        <AdminGate />
      </Suspense>
    ) : isLogin ? (
      <Suspense fallback={null}>
        <LoginPage />
      </Suspense>
    ) : isVerify ? (
      <Suspense fallback={null}>
        <VerifyPage />
      </Suspense>
    ) : isForgotPassword ? (
      <Suspense fallback={null}>
        <ForgotPasswordPage />
      </Suspense>
    ) : isResetPassword ? (
      <Suspense fallback={null}>
        <ResetPasswordPage />
      </Suspense>
    ) : isAccount ? (
      <Suspense fallback={null}>
        <AccountSettingsPage />
      </Suspense>
    ) : isContribute ? (
      <Suspense fallback={null}>
        <ContributePage />
      </Suspense>
    ) : isProfile ? (
      <Suspense fallback={null}>
        <ProfilePage />
      </Suspense>
    ) : isChat ? (
      <Suspense fallback={null}>
        <ChatPage />
      </Suspense>
    ) : isOcrDemo ? (
      <Suspense fallback={null}>
        <OcrDemoPage />
      </Suspense>
    ) : (
      <Suspense fallback={null}>
        <BrowserRouter>
          <Routes>
            <Route path="/documents/:id" element={<DocumentDetailPage />} />
            <Route path="*" element={<App />} />
          </Routes>
        </BrowserRouter>
      </Suspense>
    )}
  </StrictMode>
);
