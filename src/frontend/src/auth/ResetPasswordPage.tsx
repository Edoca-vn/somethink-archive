import { useEffect, useState } from "react";
import { CheckCircle2, Eye, EyeOff, GraduationCap, Loader2, XCircle } from "lucide-react";
import { resetPassword } from "../lib/api";

const EDU_BLUE = "#0056b3";
const FONT = "'Inter', 'Segoe UI', system-ui, sans-serif";

const INPUT_CLS =
  "w-full px-3.5 py-2.5 border border-gray-200 rounded text-sm text-gray-700 bg-white " +
  "placeholder:text-gray-400 focus:outline-none focus:border-[#0056b3] transition-colors";

/**
 * Trang /reset-password?token=... — đích của link trong mail quên mật khẩu.
 * Khác VerifyPage: cần người dùng NHẬP mật khẩu mới trước khi gọi API (state "form" đầu tiên),
 * token chỉ đọc từ URL lúc mount. Thành công → hiện link /login, KHÔNG auto-login (giữ nguyên tắc
 * "link mail không phải magic-link" của VerifyPage) — token đặt lại đã bị hủy dùng ngay sau khi dùng.
 */
export default function ResetPasswordPage() {
  const [state, setState] = useState<"form" | "submitting" | "success" | "error">("form");
  const [token, setToken] = useState<string | null>(null);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [showPw2, setShowPw2] = useState(false);
  const [formError, setFormError] = useState("");
  const [errorMsg, setErrorMsg] = useState("");

  useEffect(() => {
    const t = new URLSearchParams(window.location.search).get("token");
    if (!t) {
      setState("error");
      setErrorMsg("Liên kết đặt lại mật khẩu không hợp lệ (thiếu mã).");
      return;
    }
    setToken(t);
  }, []);

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setFormError("");
    if (password.length < 8) { setFormError("Mật khẩu phải có ít nhất 8 ký tự."); return; }
    if (password !== confirm) { setFormError("Mật khẩu xác nhận không khớp."); return; }
    if (!token) return;
    setState("submitting");
    try {
      await resetPassword(token, password);
      setState("success");
    } catch (err) {
      setState("error");
      setErrorMsg(err instanceof Error ? err.message : "Đặt lại mật khẩu thất bại, vui lòng thử lại.");
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-gray-50" style={{ fontFamily: FONT }}>
      <div className="w-full max-w-sm text-center">
        <div className="flex items-center justify-center gap-2 mb-8">
          <div className="w-8 h-8 rounded flex items-center justify-center" style={{ backgroundColor: EDU_BLUE }}>
            <GraduationCap size={17} className="text-white" />
          </div>
          <span className="font-semibold" style={{ color: EDU_BLUE }}>Some think</span>
          <span className="text-sm text-gray-400">– tài liệu HUS</span>
        </div>

        {(state === "form" || state === "submitting") && token && (
          <>
            <h1 className="text-2xl font-bold text-gray-900">Đặt mật khẩu mới</h1>
            <p className="text-sm text-gray-500 mt-2 mb-6">Nhập mật khẩu mới cho tài khoản của bạn.</p>

            <form onSubmit={handleSubmit} className="space-y-4 text-left">
              <div>
                <label className="block text-sm text-gray-700 mb-1.5">Mật khẩu mới</label>
                <div className="relative">
                  <input
                    type={showPw ? "text" : "password"} required value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••" className={`${INPUT_CLS} pr-10`}
                    autoComplete="new-password" autoFocus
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

              {formError && (
                <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-600">
                  {formError}
                </div>
              )}

              <button
                type="submit" disabled={state === "submitting"}
                className="w-full flex items-center justify-center gap-2 px-4 py-2.5 rounded text-sm text-white transition-colors hover:opacity-90 disabled:opacity-50 disabled:cursor-not-allowed"
                style={{ backgroundColor: EDU_BLUE }}
              >
                {state === "submitting" && <Loader2 size={14} className="animate-spin" />}
                Đặt lại mật khẩu
              </button>
            </form>
          </>
        )}

        {state === "success" && (
          <>
            <div className="w-12 h-12 mx-auto rounded-full bg-green-50 border border-green-200 flex items-center justify-center mb-4">
              <CheckCircle2 size={24} className="text-green-600" />
            </div>
            <h1 className="text-2xl font-bold text-gray-900">Đặt lại mật khẩu thành công!</h1>
            <p className="text-sm text-gray-500 mt-2 mb-6">Vui lòng đăng nhập bằng mật khẩu mới.</p>
            <a
              href="/login"
              className="inline-flex items-center justify-center w-full px-4 py-2.5 rounded text-sm text-white transition-colors hover:opacity-90"
              style={{ backgroundColor: EDU_BLUE }}
            >
              Đăng nhập
            </a>
          </>
        )}

        {state === "error" && (
          <>
            <div className="w-12 h-12 mx-auto rounded-full bg-red-50 border border-red-200 flex items-center justify-center mb-4">
              <XCircle size={24} className="text-red-500" />
            </div>
            <h1 className="text-2xl font-bold text-gray-900">Không thành công</h1>
            <p className="text-sm text-red-600 mt-2">{errorMsg}</p>
            <p className="text-sm text-gray-500 mt-3 mb-6">
              Nếu liên kết đã hết hạn hoặc đã được dùng, hãy yêu cầu một liên kết mới.
            </p>
            <a
              href="/forgot-password"
              className="inline-flex items-center justify-center w-full px-4 py-2.5 rounded text-sm text-white transition-colors hover:opacity-90"
              style={{ backgroundColor: EDU_BLUE }}
            >
              Yêu cầu liên kết mới
            </a>
          </>
        )}
      </div>
    </div>
  );
}
