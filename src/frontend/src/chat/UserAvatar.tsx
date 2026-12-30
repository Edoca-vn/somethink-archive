import type { AuthUser } from "../lib/hooks";

/** Ảnh đại diện trên /chat — cùng khuôn với menu người dùng ở header (app/App.tsx): có ảnh thì dùng
 *  ảnh, không thì hình tròn xanh mang chữ cái đầu. Tài khoản đăng ký bằng email không có avatar Google. */
export function UserAvatar({ user, size }: { user: AuthUser; size: number }) {
  if (user.avatar) {
    return (
      <img
        src={user.avatar}
        alt=""
        className="rounded-full object-cover flex-shrink-0"
        style={{ width: size, height: size }}
      />
    );
  }
  return (
    <div
      className="rounded-full flex items-center justify-center text-white font-semibold flex-shrink-0 bg-[#0056b3]"
      style={{ width: size, height: size, fontSize: size >= 40 ? 18 : 12 }}
    >
      {user.name.charAt(0).toUpperCase()}
    </div>
  );
}
