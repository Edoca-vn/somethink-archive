import { useEffect, useState } from "react";
import { ArrowRight, Eye, EyeOff, GraduationCap, Loader2, MailCheck } from "lucide-react";
import {
  ApiError, tokenValid, setToken, googleLoginUrl, passwordLogin, registerAccount, resendVerification,
} from "../lib/api";

const EDU_BLUE = "#0056b3";
const FONT = "'Inter', 'Segoe UI', system-ui, sans-serif";

// Ô nhập chuẩn của app (giống UploadModal/AliasModal).
const INPUT_CLS =
  "w-full px-3.5 py-2.5 border border-gray-200 rounded text-sm text-gray-700 bg-white " +
  "placeholder:text-gray-400 focus:outline-none focus:border-[#0056b3] transition-colors";

// Logo "G" 4 màu chính thức của Google (nhúng SVG để nút giữ đúng thương hiệu, không phụ thuộc mạng).
function GoogleIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true">
      <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
      <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
      <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
      <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
    </svg>
  );
}

/** Đích quay về sau đăng nhập, đọc từ `?next=` (vd `/login?next=/chat`).
 *
 *  🚨 Chỉ nhận đường dẫn NỘI BỘ: phải bắt đầu bằng một `/` và không được bắt đầu bằng `//` — `//evil.com`
 *  là URL tuyệt đối với trình duyệt, tức một open-redirect mở sẵn để dựng trang đăng nhập giả.
 *  Backend đã có `auth.py::_safe_next()` làm đúng phép kiểm này cho đường Google; hàm đây là lớp thứ
 *  hai cho đường mật khẩu, nơi backend không nhìn thấy `next` bao giờ.
 */
function nextAnToan(): string {
  const raw = new URLSearchParams(window.location.search).get("next");
  return raw && raw.startsWith("/") && !raw.startsWith("//") ? raw : "/";
}

/**
 * Trang /login: đăng nhập / đăng ký (email + mật khẩu) song song nút Google.
 * Split layout: trái = panel thương hiệu (ẩn dưới lg), phải = form. Không router —
 * được mount qua path-check ở main.tsx (giống /admin); "Bỏ qua" quay về trang chủ (chế độ khách).
 */
export default function LoginPage() {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [showPw2, setShowPw2] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  // Xác nhận email: đăng ký xong KHÔNG tự đăng nhập — hiện panel "kiểm tra hộp thư" (sentEmail ≠ null).
  const [sentEmail, setSentEmail] = useState<string | null>(null);
  const [unverified, setUnverified] = useState(false); // login bị 403 (email chưa xác nhận) → hiện nút gửi lại
  const [cooldown, setCooldown] = useState(0);         // đếm ngược giây trước khi cho gửi lại (khớp limit 1/phút/email)
  const [resendNotice, setResendNotice] = useState("");

  // Đã đăng nhập (token còn hạn) → về thẳng nơi người dùng đang muốn tới, không hiện form.
  useEffect(() => {
    if (tokenValid()) window.location.replace(nextAnToan());
  }, []);

  // Backend redirect về đây kèm ?error=google_cancelled khi người dùng bấm "Hủy" ở consent Google
  // (auth.py::google_callback). Hiện thông báo bằng ô lỗi có sẵn, rồi xoá param khỏi URL ngay để
  // không hiện lại khi F5/chia sẻ link — cùng cách hooks.ts::useAuth() xoá ?code=.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.get("error") !== "google_cancelled") return;
    setError("Bạn đã hủy đăng nhập bằng Google. Vui lòng thử lại nếu muốn tiếp tục.");
    params.delete("error");
    const newUrl = params.toString() ? `${window.location.pathname}?${params}` : window.location.pathname;
    window.history.replaceState({}, "", newUrl);
  }, []);

  // Đếm ngược nút "Gửi lại" mỗi giây (giữ chạy cả khi đổi mode — khớp rate limit 1/phút/email backend).
  useEffect(() => {
    if (cooldown <= 0) return;
    const t = setInterval(() => setCooldown((c) => c - 1), 1000);
    return () => clearInterval(t);
  }, [cooldown > 0]);

  const switchMode = (m: "login" | "register") => {
    setMode(m); setError(""); setSentEmail(null); setUnverified(false); setResendNotice("");
  };

  // Gửi lại mail xác nhận (từ panel "sent" hoặc từ lỗi 403 khi login). Backend luôn trả câu chung.
  const handleResend = async (target: string) => {
    if (cooldown > 0) return;
    setResendNotice("");
    try {
      await resendVerification(target);
      setCooldown(60);
      setResendNotice("Đã gửi lại email xác nhận — vui lòng kiểm tra hộp thư (kể cả mục Spam).");
    } catch (err) {
      setResendNotice(err instanceof Error ? err.message : "Gửi lại thất bại, vui lòng thử lại.");
    }
  };

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setError("");
    setUnverified(false);
    setResendNotice("");
    if (mode === "register") {
      if (!name.trim()) { setError("Vui lòng nhập họ và tên."); return; }
      if (password.length < 8) { setError("Mật khẩu phải có ít nhất 8 ký tự."); return; }
      if (password !== confirm) { setError("Mật khẩu xác nhận không khớp."); return; }
    }
    setSubmitting(true);
    try {
      if (mode === "login") {
        const token = await passwordLogin(email, password);
        setToken(token);
        window.location.href = nextAnToan(); // điều hướng thật để App re-mount và useAuth đọc token mới
      } else {
        // Xác nhận mật khẩu chỉ kiểm tra ở client — không gửi lên backend.
        // Đăng ký xong KHÔNG có token — backend gửi mail xác nhận, hiện panel "kiểm tra hộp thư".
        // Khoa/ngành không hỏi ở đây: thẻ thông tin học tập hỏi sau lần đăng nhập đầu (StudyProfileGate).
        const { email: sent } = await registerAccount(name.trim(), email, password);
        setSentEmail(sent);
        setCooldown(60); // mail đầu vừa gửi — chờ 60s mới cho gửi lại (khớp limit backend)
        setSubmitting(false);
      }
    } catch (err) {
      // 403 = tài khoản tồn tại + đúng mật khẩu nhưng email chưa xác nhận → mở nút "Gửi lại".
      if (err instanceof ApiError && err.status === 403) setUnverified(true);
      setError(err instanceof Error ? err.message : "Có lỗi xảy ra, vui lòng thử lại.");
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex" style={{ fontFamily: FONT }}>
      {/* ── Panel trái: thương hiệu (ẩn trên màn hình nhỏ) ── */}
      <div
        className="hidden lg:flex lg:w-1/2 flex-col justify-between p-12 text-white"
        style={{ backgroundColor: EDU_BLUE }}
      >
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded bg-white/15 flex items-center justify-center">
            <GraduationCap size={22} className="text-white" />
          </div>
          <div className="flex flex-col leading-tight">
            <span className="text-xl font-bold tracking-tight">Some think</span>
            <span className="text-xs text-white/70">tài liệu HUS</span>
          </div>
        </div>

        <div>
          <p className="text-2xl font-semibold leading-relaxed">
            Tìm tài liệu môn học,<br />
            Xem đề thi các năm trước,<br />
            Đóng góp cho cộng đồng,<br />
            Và cùng nhau học tốt hơn!
          </p>
          <div className="w-28 h-px bg-white/50 mt-6" />
        </div>

        <p className="text-sm text-white/60">Kho tài liệu học tập của sinh viên HUS.</p>
      </div>

      {/* ── Panel phải: form ── */}
      <div className="relative flex-1 flex items-center justify-center p-4 bg-gray-50">
        <div className="w-full max-w-sm">
          {/* Brand nhỏ cho mobile (panel trái đang ẩn) */}
          <div className="lg:hidden flex items-center justify-center gap-2 mb-8">
            <div className="w-8 h-8 rounded flex items-center justify-center" style={{ backgroundColor: EDU_BLUE }}>
              <GraduationCap size={17} className="text-white" />
            </div>
            <span className="font-semibold" style={{ color: EDU_BLUE }}>Some think</span>
            <span className="text-sm text-gray-400">– tài liệu HUS</span>
          </div>

          {sentEmail ? (
            /* ── Panel sau đăng ký: chờ xác nhận email (KHÔNG tự đăng nhập) ── */
            <>
              <div className="w-12 h-12 mx-auto rounded-full bg-green-50 border border-green-200 flex items-center justify-center mb-4">
                <MailCheck size={22} className="text-green-600" />
              </div>
              <h1 className="text-2xl font-bold text-gray-900 text-center">Kiểm tra hộp thư của bạn</h1>
              <p className="text-sm text-gray-500 text-center mt-2 mb-6">
                Chúng tôi đã gửi liên kết xác nhận đến{" "}
                <span className="font-medium text-gray-700">{sentEmail}</span>. Liên kết có hiệu lực
                trong 24 giờ. Nếu không thấy, hãy kiểm tra mục <span className="font-medium">Spam</span>.
              </p>
              {resendNotice && (
                <div className="rounded border border-gray-200 bg-gray-50 px-3 py-2 text-sm text-gray-600 mb-4">
                  {resendNotice}
                </div>
              )}
              <button
                type="button" disabled={cooldown > 0} onClick={() => handleResend(sentEmail)}
                className="w-full px-4 py-2.5 rounded border border-gray-200 bg-white text-sm text-gray-700 hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
              >
                {cooldown > 0 ? `Gửi lại email xác nhận (${cooldown}s)` : "Gửi lại email xác nhận"}
              </button>
              <p className="text-sm text-gray-500 text-center mt-5">
                Đã xác nhận xong?{" "}
                <button type="button" onClick={() => switchMode("login")} className="font-medium hover:underline" style={{ color: EDU_BLUE }}>
                  Đăng nhập
                </button>
              </p>
            </>
          ) : (
            <>
          <h1 className="text-2xl font-bold text-gray-900 text-center">
            {mode === "login" ? "Chào mừng trở lại!" : "Tạo tài khoản mới"}
          </h1>
          <p className="text-sm text-gray-500 text-center mt-2 mb-6">
            {mode === "login"
              ? "Đăng nhập bằng Google hoặc điền thông tin của bạn."
              : "Đăng ký bằng Google hoặc điền thông tin bên dưới."}
          </p>

          <button
            type="button"
            onClick={() => { window.location.href = googleLoginUrl(nextAnToan()); }}
            className="w-full flex items-center justify-center gap-3 px-4 h-10 rounded border border-[#dadce0] bg-white text-sm font-medium text-[#3c4043] hover:bg-gray-50 transition-colors"
          >
            <GoogleIcon />
            {mode === "login" ? "Đăng nhập bằng Google" : "Đăng ký bằng Google"}
          </button>

          <div className="flex items-center gap-3 my-5">
            <div className="flex-1 h-px bg-gray-200" />
            <span className="text-xs text-gray-400">hoặc</span>
            <div className="flex-1 h-px bg-gray-200" />
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === "register" && (
              <div>
                <label className="block text-sm text-gray-700 mb-1.5">Họ và tên</label>
                <input
                  type="text" value={name} onChange={(e) => setName(e.target.value)}
                  placeholder="Nguyễn Văn A" className={INPUT_CLS} autoComplete="name"
                />
              </div>
            )}

            <div>
              <label className="block text-sm text-gray-700 mb-1.5">Email</label>
              <input
                type="email" required value={email} onChange={(e) => setEmail(e.target.value)}
                placeholder="example@gmail.com" className={INPUT_CLS} autoComplete="email"
              />
            </div>

            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label className="block text-sm text-gray-700">Mật khẩu</label>
                {mode === "login" && (
                  <a href="/forgot-password" className="text-xs font-medium hover:underline" style={{ color: EDU_BLUE }}>
                    Quên mật khẩu?
                  </a>
                )}
              </div>
              <div className="relative">
                <input
                  type={showPw ? "text" : "password"} required value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••" className={`${INPUT_CLS} pr-10`}
                  autoComplete={mode === "login" ? "current-password" : "new-password"}
                />
                <button
                  type="button" onClick={() => setShowPw((v) => !v)} tabIndex={-1}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600 transition-colors"
                  title={showPw ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
                >
                  {showPw ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </div>

            {mode === "register" && (
              <div>
                <label className="block text-sm text-gray-700 mb-1.5">Xác nhận mật khẩu</label>
                <div className="relative">
                  <input
                    type={showPw2 ? "text" : "password"} required value={confirm}
                    onChange={(e) => setConfirm(e.target.value)}
                    placeholder="••••••••" className={`${INPUT_CLS} pr-10`} autoComplete="new-password"
                  />
                  <button
                    type="button" onClick={() => setShowPw2((v) => !v)} tabIndex={-1}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600 transition-colors"
                    title={showPw2 ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
                  >
                    {showPw2 ? <EyeOff size={16} /> : <Eye size={16} />}
                  </button>
                </div>
              </div>
            )}

            {error && (
              <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-600">
                {error}
              </div>
            )}

            {/* Login bị 403 (email chưa xác nhận) → cho gửi lại mail ngay tại chỗ */}
            {unverified && (
              <button
                type="button" disabled={cooldown > 0} onClick={() => handleResend(email)}
                className="w-full px-4 py-2.5 rounded border border-gray-200 bg-white text-sm text-gray-700 hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
              >
                {cooldown > 0 ? `Gửi lại email xác nhận (${cooldown}s)` : "Gửi lại email xác nhận"}
              </button>
            )}
            {unverified && resendNotice && (
              <div className="rounded border border-gray-200 bg-gray-50 px-3 py-2 text-sm text-gray-600">
                {resendNotice}
              </div>
            )}

            <button
              type="submit" disabled={submitting}
              className="w-full flex items-center justify-center gap-2 px-4 py-2.5 rounded text-sm text-white transition-colors hover:opacity-90 disabled:opacity-50 disabled:cursor-not-allowed"
              style={{ backgroundColor: EDU_BLUE }}
            >
              {submitting && <Loader2 size={14} className="animate-spin" />}
              {mode === "login" ? "Đăng nhập" : "Đăng ký"}
            </button>
          </form>

          <p className="text-sm text-gray-500 text-center mt-5">
            {mode === "login" ? (
              <>Chưa có tài khoản?{" "}
                <button type="button" onClick={() => switchMode("register")} className="font-medium hover:underline" style={{ color: EDU_BLUE }}>
                  Đăng ký miễn phí
                </button>
              </>
            ) : (
              <>Đã có tài khoản?{" "}
                <button type="button" onClick={() => switchMode("login")} className="font-medium hover:underline" style={{ color: EDU_BLUE }}>
                  Đăng nhập
                </button>
              </>
            )}
          </p>
            </>
          )}
        </div>

        {/* Bỏ qua đăng nhập → về trang chủ ở chế độ khách */}
        <a
          href="/"
          className="absolute bottom-6 right-8 flex items-center gap-1 text-sm text-gray-400 hover:text-gray-600 transition-colors"
        >
          Bỏ qua <ArrowRight size={14} />
        </a>
      </div>
    </div>
  );
}
