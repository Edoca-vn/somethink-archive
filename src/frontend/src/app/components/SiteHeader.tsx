import { useEffect, useRef, useState } from "react";
import { LogOut, Menu, Settings, UserRound } from "lucide-react";
import type { AuthUser } from "../../lib/hooks";

// Nhãn nav + trang tương ứng. "Trang chủ" và "Đóng góp" đều nằm trong 1 danh sách vì cùng chung
// quy ước: trang đang đứng thì hiện span bất động (đánh dấu vị trí hiện tại, không phải link
// chết), trang còn lại thì hiện link thật.
const NAV_PAGES: { key: "home" | "contribute"; label: string; href: string }[] = [
  { key: "home", label: "Trang chủ", href: "/" },
  { key: "contribute", label: "Đóng góp", href: "/contribute" },
];

type SiteHeaderProps = {
  user: AuthUser | null;
  onLogout: () => void;
  /** Trang hiện tại — quyết định mục nào trong NAV_PAGES là span bất động vs link thật.
   *  "profile" (/profile) CỐ Ý không có trong NAV_PAGES: nó là trang riêng của từng người, không
   *  phải một mục điều hướng chung. Giá trị không khớp mục nào thì cả hai mục nav đều hiện thành
   *  link thật — đúng ý. Đường vào nằm ở menu người dùng bên dưới. */
  active: "home" | "contribute" | "profile";
  /** Có thì hiện nút hamburger mobile (App.tsx dùng để mở Sidebar danh mục); không có thì ẩn. */
  onMenuClick?: () => void;
};

// Header dùng chung cho trang chủ (App.tsx) và các trang tĩnh có header đầy đủ (vd /contribute).
// Tách ra từ App.tsx để 2 nơi không lặp lại state dropdown + JSX; user/logout truyền qua props
// (KHÔNG tự gọi useAuth() ở đây) để tránh 2 instance useAuth() cùng chạy trên trang chủ — hook đó
// có effect đổi ?code= OAuth lấy JWT một lần, gọi đồng thời 2 lần dễ trao đổi mã trùng lặp.
export function SiteHeader({ user, onLogout, active, onMenuClick }: SiteHeaderProps) {
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const userMenuRef = useRef<HTMLDivElement>(null);

  // Close user menu on outside click
  useEffect(() => {
    function handler(e: MouseEvent) {
      if (userMenuRef.current && !userMenuRef.current.contains(e.target as Node)) {
        setUserMenuOpen(false);
      }
    }
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, []);

  const brand = (
    <>
      <img
        src="/logo-mark.svg"
        alt="Somethink"
        className="h-8 w-auto flex-shrink-0"
      />
      <div className="hidden sm:flex items-baseline gap-1.5">
        <span
          className="text-base font-semibold tracking-tight"
          style={{ color: "#0056b3" }}
        >
          Some think
        </span>
        <span className="text-gray-300 text-sm">–</span>
        <span className="text-sm text-gray-600">
          tài liệu HUS
        </span>
      </div>
    </>
  );

  return (
    <header className="bg-white border-b border-gray-200 sticky top-0 z-10">
      <div className="max-w-screen-xl mx-auto px-4 sm:px-6 h-16 flex items-center gap-2 sm:gap-4">
        {/* Mobile menu toggle — chỉ hiện khi có sidebar để mở (trang chủ). Dưới 640px `-ml-2` cho
            phần đệm của nút lấn vào lề: icon thẳng hàng với lề 16px, vùng bấm giữ nguyên, và trả lại
            8px mà khổ 320px cần (khách ở trang chủ là ca chật nhất của header). */}
        {onMenuClick && (
          <button
            onClick={onMenuClick}
            className="lg:hidden p-2 max-sm:-ml-2 rounded hover:bg-gray-100 text-gray-500 flex-shrink-0"
          >
            <Menu size={20} />
          </button>
        )}

        {/* Logo / Brand. Trang chủ thì bất động, trang khác thì là link về trang chủ — cùng quy ước
            "trang đang đứng thì bất động" với NAV_PAGES. Dưới 640px chỉ còn logo: chữ thương hiệu
            nhường chỗ cho link "Trợ giảng AI" (đo 19/09/2026: giữ cả hai thì khổ 360–390px hết chỗ,
            nút "Đăng nhập" gãy 2 dòng, 320px tràn ngang). */}
        {active === "home" ? (
          <div className="flex items-center gap-3 flex-shrink-0">{brand}</div>
        ) : (
          <a href="/" className="flex items-center gap-3 flex-shrink-0">{brand}</a>
        )}

        {/* Nav links. `ml-auto` đẩy cả cụm sang phải, thay cho spacer `flex-1` trước đây: bớt được
            một khoảng gap. Dưới 768px chỉ còn link AI, các mục khác vẫn ẩn như cũ. */}
        <nav className="ml-auto flex items-center gap-5 text-sm text-gray-500">
          {/* Cửa vào chatbot, hiện ở MỌI khổ màn hình: trên điện thoại đây là cửa duy nhất vào /chat
              (ngăn ☰ không có link này). Hiện cho CẢ khách: /chat cho xem trang và khoá ô nhập, rồi
              đưa sang /login?next=/chat — bấm vào một link rồi bị đá đi không lời nào là cách chắc
              chắn để người ta không bấm lần thứ hai.

              Dưới 768px: `py-3` cho vùng bấm cao 44px (chữ chỉ cao 20px). Chỉ đệm dọc, vì gradient
              chạy ngang: đệm ngang sẽ kéo giãn nó và đổi dải màu trên chữ. `whitespace-nowrap` chặn
              gãy "Trợ giảng / AI". Từ 768px CỐ Ý không khoá: trang chủ ở 768–900px vốn đã chật (thêm
              nút ☰), khoá thì hàng tràn ngang khi đã đăng nhập (đo 19/09/2026).

              🚨 KHÔNG thêm lại `style={{ color }}` hay class `text-*` vào đây: `.chu-cau-vong`
              sống bằng `color: transparent` (gradient xén theo hình chữ), mà style inline thắng
              mọi class — nhét màu vào là chữ trở lại xanh đặc và cầu vồng nằm dưới không lối ra.
              Cả phần hover cũng đã chuyển sang CSS, xem `theme.css`. */}
          <a href="/chat" className="chu-cau-vong font-medium max-md:py-3 max-md:whitespace-nowrap">
            Trợ giảng AI
          </a>
          {/* Mục đang đứng tô xanh HUS (DESIGN.md: màu nhấn cho trạng thái đang chọn), trùng màu
              hover của các link còn lại. Viết thẳng hex vì token `text-app-brand` không ra CSS. */}
          {NAV_PAGES.map(({ key, label, href }) =>
            key === active ? (
              <span key={key} className="max-md:hidden text-[#0056b3] font-medium cursor-default">
                {label}
              </span>
            ) : (
              <a key={key} href={href} className="max-md:hidden hover:text-[#0056b3] transition-colors">
                {label}
              </a>
            )
          )}
          <a href="https://mail.google.com/mail/u/0/?to=somethink.services@gmail.com&fs=1&tf=cm" target="_blank" rel="noopener noreferrer" className="max-md:hidden hover:text-[#0056b3] transition-colors">Liên hệ</a>
        </nav>

        {/* Auth. Dưới 640px bỏ `ml-4` và thu đệm nút "Đăng nhập" (dưới 360px thu thêm): header điện
            thoại không dư chỗ. `max-md:min-w-0` để tên thật sự co lại được khi chật: thiếu nó thì khối
            này không nhỏ hơn bề rộng tên, và `truncate` không bao giờ có dịp chạy — ở 640px tên chạm
            trần 120px lấn 13px vào lề phải (đo 19/09/2026). Từ 768px cố ý giữ như cũ. */}
        {user ? (
          <div className="relative sm:ml-4 max-md:min-w-0" ref={userMenuRef}>
            <button
              onClick={() => setUserMenuOpen((v) => !v)}
              className="flex items-center gap-2 px-2 py-1.5 rounded hover:bg-gray-100 transition-colors"
            >
              {user.avatar ? (
                <img src={user.avatar} alt="" className="w-7 h-7 rounded-full object-cover flex-shrink-0" />
              ) : (
                <div
                  className="w-7 h-7 rounded-full flex items-center justify-center text-white text-xs font-semibold flex-shrink-0"
                  style={{ backgroundColor: "#0056b3" }}
                >
                  {user.name.charAt(0).toUpperCase()}
                </div>
              )}
              <span className="text-sm text-gray-700 hidden sm:inline max-w-[120px] truncate">
                {user.name}
              </span>
            </button>

            {userMenuOpen && (
              <div className="absolute right-0 top-full mt-1 bg-white border border-gray-200 rounded shadow-lg z-20 min-w-[180px] overflow-hidden">
                <div className="px-4 py-3 border-b border-gray-100">
                  <p className="text-sm font-medium text-gray-800 truncate">{user.name}</p>
                  <p className="text-xs text-gray-400 truncate">{user.email}</p>
                </div>
                <button
                  onClick={() => { window.location.href = "/profile"; }}
                  className="w-full flex items-center gap-2 px-4 py-2.5 text-sm text-gray-600 hover:bg-gray-50 transition-colors"
                >
                  <UserRound size={14} />
                  Hồ sơ của tôi
                </button>
                <button
                  onClick={() => { window.location.href = "/account"; }}
                  className="w-full flex items-center gap-2 px-4 py-2.5 text-sm text-gray-600 hover:bg-gray-50 transition-colors border-t border-gray-100"
                >
                  <Settings size={14} />
                  Cài đặt tài khoản
                </button>
                <button
                  onClick={() => { onLogout(); setUserMenuOpen(false); }}
                  className="w-full flex items-center gap-2 px-4 py-2.5 text-sm text-gray-600 hover:bg-gray-50 transition-colors border-t border-gray-100"
                >
                  <LogOut size={14} />
                  Đăng xuất
                </button>
              </div>
            )}
          </div>
        ) : (
          <button
            onClick={() => { window.location.href = "/login"; }}
            className="sm:ml-4 px-2 min-[360px]:px-3 sm:px-4 py-2 rounded text-sm border whitespace-nowrap transition-colors text-[#0056b3] border-[#0056b3] hover:bg-[#0056b3] hover:text-white"
          >
            Đăng nhập
          </button>
        )}
      </div>
    </header>
  );
}
