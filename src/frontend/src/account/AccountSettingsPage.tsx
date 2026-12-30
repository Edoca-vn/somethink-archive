import { useEffect } from "react";
import { ArrowLeft, GraduationCap, Loader2 } from "lucide-react";
import { getToken } from "../lib/api";
import { useAuth } from "../lib/hooks";
import { AliasSection, PasswordSection } from "./AccountSections";
import { StudyProfileGate, needsStudyProfile } from "./StudyProfileGate";
import { StudySection } from "./StudySection";

const EDU_BLUE = "#0056b3";
const FONT = "'Inter', 'Segoe UI', system-ui, sans-serif";

/**
 * Trang /account: gộp đổi bí danh (trước đây là AliasModal trong App.tsx) + đổi/đặt mật khẩu.
 * Chỉ dành cho người đã đăng nhập — chưa có token (và không đang giữa OAuth code-exchange) thì đá
 * sang /login?next=/account. `useAuth()` tự lo việc đổi ?code= (về từ Google) nên trang này không
 * cần biết chi tiết, chỉ cần đợi `user` khác null trước khi vẽ nội dung thật.
 */
export default function AccountSettingsPage() {
  const { user, setAlias, markPasswordSet, saveStudyProfile } = useAuth();

  // Không có token và cũng không đang giữa lượt đổi ?code= (về từ Google) → chưa từng đăng nhập, đá
  // sang /login. Có ?code= thì để useAuth() tự đổi lấy token trước (xem hooks.ts) rồi render bình
  // thường ở nhánh !user bên dưới, không redirect nhầm giữa chừng.
  useEffect(() => {
    const hasCode = new URLSearchParams(window.location.search).has("code");
    if (!getToken() && !hasCode) {
      window.location.replace("/login?next=/account");
    }
  }, []);

  if (!user) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gray-50" style={{ fontFamily: FONT }}>
        <Loader2 size={24} className="animate-spin" style={{ color: EDU_BLUE }} />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50" style={{ fontFamily: FONT }}>
      <div className="max-w-lg mx-auto px-4 py-10">
        <a href="/" className="inline-flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-700 transition-colors mb-6">
          <ArrowLeft size={15} />
          Về trang chủ
        </a>

        <div className="flex items-center gap-2 mb-8">
          <div className="w-8 h-8 rounded flex items-center justify-center" style={{ backgroundColor: EDU_BLUE }}>
            <GraduationCap size={17} className="text-white" />
          </div>
          <span className="font-semibold" style={{ color: EDU_BLUE }}>Some think</span>
          <span className="text-sm text-gray-400">– cài đặt tài khoản</span>
        </div>

        {/* ── Hồ sơ ── */}
        <div className="bg-white border border-gray-200 rounded-lg p-5 flex items-center gap-3 mb-5">
          {user.avatar ? (
            <img src={user.avatar} alt="" className="w-12 h-12 rounded-full object-cover" />
          ) : (
            <div
              className="w-12 h-12 rounded-full flex items-center justify-center text-white text-lg font-semibold"
              style={{ backgroundColor: EDU_BLUE }}
            >
              {user.name.charAt(0).toUpperCase()}
            </div>
          )}
          <div className="min-w-0">
            <p className="text-sm font-medium text-gray-800 truncate">{user.name}</p>
            <p className="text-xs text-gray-400 truncate">{user.email}</p>
          </div>
        </div>

        {/* Chưa khai thì thẻ bắt buộc phủ lên, khối sửa chưa cần hiện. */}
        {user.profileLoaded && user.school !== null && <StudySection user={user} onSave={saveStudyProfile} />}
        <AliasSection alias={user.alias} onSave={setAlias} />
        <PasswordSection hasPassword={user.hasPassword} onChanged={markPasswordSet} />
      </div>

      {needsStudyProfile(user) && <StudyProfileGate user={user} onSave={saveStudyProfile} />}
    </div>
  );
}
