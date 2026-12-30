import { useState } from "react";
import { GraduationCap, Loader2, MailCheck } from "lucide-react";
import { forgotPassword } from "../lib/api";

const EDU_BLUE = "#0056b3";
const FONT = "'Inter', 'Segoe UI', system-ui, sans-serif";

const INPUT_CLS =
  "w-full px-3.5 py-2.5 border border-gray-200 rounded text-sm text-gray-700 bg-white " +
  "placeholder:text-gray-400 focus:outline-none focus:border-[#0056b3] transition-colors";

/**
 * Trang /forgot-password: nhập email → yêu cầu link đặt lại mật khẩu.
 * Backend LUÔN trả câu chung dù email có tồn tại hay không (chống dò email) — giao diện làm y hệt,
 * không phân biệt thành công/thất bại theo email tồn tại, chỉ phân biệt lỗi mạng/429 thật sự.
 */
export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await forgotPassword(email);
      setSent(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Có lỗi xảy ra, vui lòng thử lại.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-gray-50" style={{ fontFamily: FONT }}>
      <div className="w-full max-w-sm">
        <div className="flex items-center justify-center gap-2 mb-8">
          <div className="w-8 h-8 rounded flex items-center justify-center" style={{ backgroundColor: EDU_BLUE }}>
            <GraduationCap size={17} className="text-white" />
          </div>
          <span className="font-semibold" style={{ color: EDU_BLUE }}>Some think</span>
          <span className="text-sm text-gray-400">– tài liệu HUS</span>
        </div>

        {sent ? (
          <div className="text-center">
            <div className="w-12 h-12 mx-auto rounded-full bg-green-50 border border-green-200 flex items-center justify-center mb-4">
              <MailCheck size={22} className="text-green-600" />
            </div>
            <h1 className="text-2xl font-bold text-gray-900">Kiểm tra hộp thư của bạn</h1>
            <p className="text-sm text-gray-500 mt-2 mb-6">
              Nếu <span className="font-medium text-gray-700">{email}</span> có tài khoản trên Some
              think, chúng tôi đã gửi liên kết đặt lại mật khẩu. Liên kết có hiệu lực trong 1 giờ. Nếu
              không thấy, hãy kiểm tra mục <span className="font-medium">Spam</span>.
            </p>
            <a
              href="/login"
              className="inline-flex items-center justify-center w-full px-4 py-2.5 rounded text-sm text-white transition-colors hover:opacity-90"
              style={{ backgroundColor: EDU_BLUE }}
            >
              Về trang đăng nhập
            </a>
          </div>
        ) : (
          <>
            <h1 className="text-2xl font-bold text-gray-900 text-center">Quên mật khẩu?</h1>
            <p className="text-sm text-gray-500 text-center mt-2 mb-6">
              Nhập email đã đăng ký, chúng tôi sẽ gửi liên kết đặt lại mật khẩu.
            </p>

            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className="block text-sm text-gray-700 mb-1.5">Email</label>
                <input
                  type="email" required value={email} onChange={(e) => setEmail(e.target.value)}
                  placeholder="example@gmail.com" className={INPUT_CLS} autoComplete="email" autoFocus
                />
              </div>

              {error && (
                <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-600">
                  {error}
                </div>
              )}

              <button
                type="submit" disabled={submitting}
                className="w-full flex items-center justify-center gap-2 px-4 py-2.5 rounded text-sm text-white transition-colors hover:opacity-90 disabled:opacity-50 disabled:cursor-not-allowed"
                style={{ backgroundColor: EDU_BLUE }}
              >
                {submitting && <Loader2 size={14} className="animate-spin" />}
                Gửi liên kết đặt lại mật khẩu
              </button>
            </form>

            <p className="text-sm text-gray-500 text-center mt-5">
              Nhớ ra mật khẩu rồi?{" "}
              <a href="/login" className="font-medium hover:underline" style={{ color: EDU_BLUE }}>
                Đăng nhập
              </a>
            </p>
          </>
        )}
      </div>
    </div>
  );
}
