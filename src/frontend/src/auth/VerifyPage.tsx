import { useEffect, useRef, useState } from "react";
import { CheckCircle2, GraduationCap, Loader2, XCircle } from "lucide-react";
import { verifyEmail } from "../lib/api";

const EDU_BLUE = "#0056b3";
const FONT = "'Inter', 'Segoe UI', system-ui, sans-serif";

/**
 * Trang /verify?token=... — đích của link trong mail xác nhận đăng ký.
 * Gọi POST /auth/verify lúc mount rồi hiện kết quả; KHÔNG auto-login (link mail không phải magic-link).
 * Trade-off chấp nhận: token nằm trong query string (lộ trong access log/history) — giảm nhẹ bằng
 * DB chỉ lưu SHA-256 hash, hạn 24h, dùng 1 lần.
 */
export default function VerifyPage() {
  const [state, setState] = useState<"verifying" | "success" | "error">("verifying");
  const [errorMsg, setErrorMsg] = useState("");
  // Token dùng 1 lần → chặn StrictMode double-mount (dev): gọi POST lần 2 sẽ biến success thành "đã sử dụng".
  const ran = useRef(false);

  useEffect(() => {
    if (ran.current) return;
    ran.current = true;
    const token = new URLSearchParams(window.location.search).get("token");
    if (!token) {
      setState("error");
      setErrorMsg("Liên kết xác nhận không hợp lệ (thiếu mã xác nhận).");
      return;
    }
    verifyEmail(token)
      .then(() => setState("success"))
      .catch((err) => {
        setState("error");
        setErrorMsg(err instanceof Error ? err.message : "Xác nhận email thất bại, vui lòng thử lại.");
      });
  }, []);

  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-gray-50" style={{ fontFamily: FONT }}>
      <div className="w-full max-w-sm text-center">
        {/* Brand nhỏ đồng bộ trang /login */}
        <div className="flex items-center justify-center gap-2 mb-8">
          <div className="w-8 h-8 rounded flex items-center justify-center" style={{ backgroundColor: EDU_BLUE }}>
            <GraduationCap size={17} className="text-white" />
          </div>
          <span className="font-semibold" style={{ color: EDU_BLUE }}>Some think</span>
          <span className="text-sm text-gray-400">– tài liệu HUS</span>
        </div>

        {state === "verifying" && (
          <>
            <Loader2 size={32} className="animate-spin mx-auto text-gray-400 mb-4" />
            <p className="text-sm text-gray-500">Đang xác nhận email của bạn…</p>
          </>
        )}

        {state === "success" && (
          <>
            <div className="w-12 h-12 mx-auto rounded-full bg-green-50 border border-green-200 flex items-center justify-center mb-4">
              <CheckCircle2 size={24} className="text-green-600" />
            </div>
            <h1 className="text-2xl font-bold text-gray-900">Email đã được xác nhận!</h1>
            <p className="text-sm text-gray-500 mt-2 mb-6">Bạn có thể đăng nhập ngay bây giờ.</p>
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
            <h1 className="text-2xl font-bold text-gray-900">Xác nhận không thành công</h1>
            <p className="text-sm text-red-600 mt-2">{errorMsg}</p>
            <p className="text-sm text-gray-500 mt-3 mb-6">
              Nếu liên kết đã hết hạn, hãy đăng nhập — hệ thống sẽ hiện nút{" "}
              <span className="font-medium">"Gửi lại email xác nhận"</span>.
            </p>
            <a
              href="/login"
              className="inline-flex items-center justify-center w-full px-4 py-2.5 rounded text-sm text-white transition-colors hover:opacity-90"
              style={{ backgroundColor: EDU_BLUE }}
            >
              Về trang đăng nhập
            </a>
          </>
        )}
      </div>
    </div>
  );
}
