// Khối bí danh + khối đặt/đổi mật khẩu, dùng chung cho trang /account và hộp "Tài khoản & cài đặt"
// của /chat (chat/ChatSettingsDialog.tsx).
//
// 🚨 Hai khối nhận `onSave`/`onChanged` qua prop, KHÔNG tự gọi `useAuth()`: /chat có thể đang giữ
// `?code=` của Google, mà mã đó chỉ đổi được MỘT lần — xem chú thích ở ConversationList.
import { useState } from "react";
import { AtSign, Eye, EyeOff, KeyRound, Loader2 } from "lucide-react";
import { changePassword } from "../lib/api";

const EDU_BLUE = "#0056b3";

export const INPUT_CLS =
  "w-full px-3.5 py-2.5 border border-gray-200 rounded text-sm text-gray-700 bg-white " +
  "placeholder:text-gray-400 focus:outline-none focus:border-[#0056b3] transition-colors";

// Bí danh dùng khi đăng Notes/Code dưới tên ẩn; để trống = luôn dùng tên thật. Chuyển từ AliasModal
// (App.tsx) sang đây — cùng logic, chỉ đổi từ modal thành khối inline.
export function AliasSection({ alias, onSave }: { alias: string | null; onSave: (v: string | null) => Promise<unknown> }) {
  const [value, setValue] = useState(alias ?? "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedNotice, setSavedNotice] = useState(false);

  async function save(next: string | null) {
    setSaving(true);
    setError(null);
    setSavedNotice(false);
    try {
      await onSave(next);
      setValue(next ?? "");
      setSavedNotice(true);
      setTimeout(() => setSavedNotice(false), 2500);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Lưu bí danh thất bại");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="bg-white border border-gray-200 rounded-lg p-5 mb-5">
      <div className="flex items-center gap-2 mb-1">
        <AtSign size={16} style={{ color: EDU_BLUE }} />
        <h2 className="text-sm font-semibold text-gray-800">Bí danh</h2>
      </div>
      <p className="text-xs text-gray-500 mb-3">
        Khi đăng Notes/Code, bạn có thể chọn hiển thị bí danh thay cho tên thật (ẩn cả ảnh đại diện). Để
        trống nếu muốn luôn dùng tên thật.
      </p>
      <input
        type="text"
        value={value}
        maxLength={50}
        onChange={(e) => setValue(e.target.value)}
        placeholder="VD: Turquoise, HUSer367, ..."
        className={INPUT_CLS}
      />
      {error && <p className="text-xs text-red-500 mt-2">{error}</p>}
      {savedNotice && <p className="text-xs text-green-600 mt-2">Đã lưu.</p>}
      <div className="flex items-center justify-between gap-2 mt-3">
        <button
          type="button"
          disabled={saving || !alias}
          onClick={() => save(null)}
          className="text-sm text-red-500 hover:text-red-600 disabled:text-gray-300 disabled:cursor-not-allowed transition-colors"
        >
          Xóa bí danh
        </button>
        <button
          type="button"
          disabled={saving || !value.trim() || value.trim() === alias}
          onClick={() => save(value.trim())}
          className="px-3.5 py-2 text-sm text-white bg-[#0056b3] rounded hover:bg-[#004494] disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
        >
          {saving ? "Đang lưu…" : "Lưu"}
        </button>
      </div>
    </div>
  );
}

// hasPassword === null lúc /auth/me chưa nạp xong — chưa biết hỏi "mật khẩu hiện tại" hay không nên
// tạm không vẽ form (tránh nháy sai chiều rồi 401 vô lý nếu người dùng gõ nhanh).
export function PasswordSection({ hasPassword, onChanged }: { hasPassword: boolean | null; onChanged: () => void }) {
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showCur, setShowCur] = useState(false);
  const [showNew, setShowNew] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setError("");
    setSuccess(false);
    if (hasPassword && !currentPassword) { setError("Vui lòng nhập mật khẩu hiện tại."); return; }
    if (newPassword.length < 8) { setError("Mật khẩu mới phải có ít nhất 8 ký tự."); return; }
    if (newPassword !== confirmPassword) { setError("Mật khẩu xác nhận không khớp."); return; }
    setSaving(true);
    try {
      await changePassword(hasPassword ? currentPassword : null, newPassword);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setSuccess(true);
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Đổi mật khẩu thất bại, vui lòng thử lại.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="bg-white border border-gray-200 rounded-lg p-5">
      <div className="flex items-center gap-2 mb-1">
        <KeyRound size={16} style={{ color: EDU_BLUE }} />
        <h2 className="text-sm font-semibold text-gray-800">
          {hasPassword === false ? "Đặt mật khẩu" : "Đổi mật khẩu"}
        </h2>
      </div>

      {hasPassword === null ? (
        <p className="text-xs text-gray-400 mt-2">Đang tải…</p>
      ) : (
        <>
          {hasPassword === false && (
            <p className="text-xs text-gray-500 mb-3">
              Tài khoản của bạn đang đăng nhập bằng Google. Đặt mật khẩu để có thể đăng nhập bằng email
              và mật khẩu bất cứ lúc nào.
            </p>
          )}

          <form onSubmit={handleSubmit} className="space-y-3 mt-3">
            {hasPassword && (
              <PasswordInput
                label="Mật khẩu hiện tại"
                value={currentPassword}
                onChange={setCurrentPassword}
                show={showCur}
                onToggleShow={() => setShowCur((v) => !v)}
                autoComplete="current-password"
              />
            )}
            <PasswordInput
              label="Mật khẩu mới"
              value={newPassword}
              onChange={setNewPassword}
              show={showNew}
              onToggleShow={() => setShowNew((v) => !v)}
              autoComplete="new-password"
            />
            <PasswordInput
              label="Xác nhận mật khẩu mới"
              value={confirmPassword}
              onChange={setConfirmPassword}
              show={showConfirm}
              onToggleShow={() => setShowConfirm((v) => !v)}
              autoComplete="new-password"
            />

            {error && (
              <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-600">
                {error}
              </div>
            )}
            {success && (
              <div className="rounded border border-green-200 bg-green-50 px-3 py-2 text-sm text-green-600">
                {hasPassword === false ? "Đã đặt mật khẩu." : "Đã đổi mật khẩu."}
              </div>
            )}

            <button
              type="submit"
              disabled={saving}
              className="w-full flex items-center justify-center gap-2 px-4 py-2.5 rounded text-sm text-white transition-colors hover:opacity-90 disabled:opacity-50 disabled:cursor-not-allowed"
              style={{ backgroundColor: EDU_BLUE }}
            >
              {saving && <Loader2 size={14} className="animate-spin" />}
              {hasPassword === false ? "Đặt mật khẩu" : "Đổi mật khẩu"}
            </button>
          </form>
        </>
      )}
    </div>
  );
}

export function PasswordInput({ label, value, onChange, show, onToggleShow, autoComplete }: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  show: boolean;
  onToggleShow: () => void;
  autoComplete: string;
}) {
  return (
    <div>
      <label className="block text-sm text-gray-700 mb-1.5">{label}</label>
      <div className="relative">
        <input
          type={show ? "text" : "password"}
          required
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder="••••••••"
          className={`${INPUT_CLS} pr-10`}
          autoComplete={autoComplete}
        />
        <button
          type="button"
          onClick={onToggleShow}
          tabIndex={-1}
          className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600 transition-colors"
          title={show ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
        >
          {show ? <EyeOff size={16} /> : <Eye size={16} />}
        </button>
      </div>
    </div>
  );
}
