import type { Category } from "./data";
import {
  Atom, Dna, FlaskConical, Gem, GraduationCap, Languages,
  Leaf, Library, Map, Newspaper, Shapes, Sigma, Waves, X, type LucideIcon,
} from "lucide-react";

// Id Khoa "Khối kiến thức chung" — badge các Khoa học thuật cộng thêm số môn của Khoa này (xem CategoryButton).
const CHUNG_ID = "chung";

type SidebarProps = {
  categories: Category[];
  selectedCategory: string;
  onSelectCategory: (id: string) => void;
  isOpen: boolean;
  onClose: () => void;
};

// Icon hardcode theo id Khoa (bỏ qua cột `icon` trong DB — chỉ còn dữ liệu chết, không đọc nữa).
// Khoa mới thêm qua migration mà chưa có mặt ở đây sẽ rơi vào `Shapes` (fallback), không vỡ UI.
const CATEGORY_ICONS: Record<string, LucideIcon> = {
  "chung": Library,
  "toan-co-tin": Sigma,
  "vat-ly": Atom,
  "hoa-hoc": FlaskConical,
  "sinh-hoc": Dna,
  "dia-li": Map,
  "dia-chat": Gem,
  "moi-truong": Leaf,
  "kttv-hd": Waves,
  "ngoai-ngu": Languages,
};

function CategoryButton({ cat, selected, chungCount, onSelect }: { cat: Category; selected: boolean; chungCount: number; onSelect: (id: string) => void }) {
  const Icon = CATEGORY_ICONS[cat.id] ?? Shapes;
  // Khoa học thuật hiển thị kèm môn Chung trong lưới → badge cộng thêm số môn Chung cho khớp.
  // KHÔNG cộng cho chính tab "Chung" và nhóm "Khác" (vd Ngoại ngữ) vì chúng không kèm môn Chung.
  const displayCount = cat.section !== "khac" && cat.id !== "chung" ? cat.count + chungCount : cat.count;
  return (
    <button
      onClick={() => onSelect(cat.id)}
      className={`w-full flex items-center justify-between gap-3 px-3 py-2.5 rounded text-left mb-1 transition-colors ${
        selected
          ? "text-white"
          : "text-gray-600 hover:bg-gray-50"
      }`}
      style={selected ? { backgroundColor: "#0056b3" } : {}}
    >
      <div className="flex items-center gap-3 min-w-0">
        <Icon size={16} className="flex-shrink-0" />
        <span className="text-sm truncate">{cat.shortName}</span>
      </div>
      <span
        className={`text-xs px-2 py-0.5 rounded-full flex-shrink-0 ${
          selected
            ? "bg-white/20 text-white"
            : "bg-gray-100 text-gray-500"
        }`}
      >
        {displayCount}
      </span>
    </button>
  );
}

function CategoryGroup({ title, items, selectedCategory, chungCount, onSelect }: { title: string; items: Category[]; selectedCategory: string; chungCount: number; onSelect: (id: string) => void }) {
  if (items.length === 0) return null;
  return (
    <>
      {/* Divider */}
      <div className="mt-4 mb-3 px-3">
        <p className="text-xs text-gray-400 uppercase tracking-widest">{title}</p>
      </div>

      {items.map((cat) => (
        <CategoryButton key={cat.id} cat={cat} selected={selectedCategory === cat.id} chungCount={chungCount} onSelect={onSelect} />
      ))}
    </>
  );
}

export function Sidebar({ categories, selectedCategory, onSelectCategory, isOpen, onClose }: SidebarProps) {
  const khoaCategories = categories.filter((c) => c.section !== "khac");
  const khacCategories = categories.filter((c) => c.section === "khac");
  // Số môn Khối kiến thức chung — cộng vào badge mỗi Khoa học thuật (chúng kèm luôn môn Chung trong lưới).
  const chungCount = categories.find((c) => c.id === CHUNG_ID)?.count ?? 0;
  const handleSelect = (id: string) => { onSelectCategory(id); onClose(); };
  return (
    <>
      {/* Overlay for mobile */}
      {isOpen && (
        <div
          className="fixed inset-0 bg-black/30 z-20 lg:hidden"
          onClick={onClose}
        />
      )}

      {/* Sidebar */}
      <aside
        className={`
          fixed top-0 left-0 h-full z-30 bg-white border-r border-gray-200 w-72
          transition-transform duration-300 ease-in-out
          lg:relative lg:z-auto lg:h-auto lg:min-h-screen lg:flex lg:flex-col
          ${isOpen ? "max-lg:translate-x-0" : "max-lg:-translate-x-full"}
        `}
      >
        {/* Sidebar Header */}
        <div className="flex items-center justify-between px-6 py-5 border-b border-gray-100">
          <div className="flex items-center gap-2">
            <GraduationCap size={22} style={{ color: "#0056b3" }} />
            <span className="text-sm text-gray-500 tracking-wide uppercase" style={{ letterSpacing: "0.08em" }}>
              Danh mục
            </span>
          </div>
          <button
            onClick={onClose}
            className="lg:hidden p-1 rounded hover:bg-gray-100 text-gray-500"
          >
            <X size={18} />
          </button>
        </div>

        {/* Nav Links — lg:flex-1 cho nav cao bằng cả cột sidebar để phần sticky bên trong có "khoảng chạy";
            lg:pb-16 chừa chỗ cho footer absolute bottom-0 (không đè lên khi cuộn tới đáy) */}
        <nav className="px-4 py-4 lg:flex-1 lg:pb-16">
          {/* Link "Trợ giảng AI" đã bị gỡ khỏi đây (09/08/2026, theo yêu cầu) và không cần phục hồi:
              từ 19/09/2026 link ở header (SiteHeader.tsx) hiện ở mọi khổ màn hình, kể cả điện thoại. */}

          {/* Bảng tin — feed toàn hệ thống, trang chủ mặc định */}
          <button
            onClick={() => { onSelectCategory("all"); onClose(); }}
            className={`w-full flex items-center gap-3 px-3 py-2.5 rounded text-left mb-1 transition-colors ${
              selectedCategory === "all"
                ? "text-white"
                : "text-gray-600 hover:bg-gray-50"
            }`}
            style={selectedCategory === "all" ? { backgroundColor: "#0056b3" } : {}}
          >
            <Newspaper size={16} className="flex-shrink-0" />
            <span className="text-sm">Bảng tin</span>
          </button>

          {/* Ghim nhóm Khoa/Bộ môn + Khác ngay dưới header khi cuộn trang (chỉ desktop, top-16 khớp chiều cao header h-16) */}
          <div className="lg:sticky lg:top-16 lg:max-h-[calc(100vh-4rem)] lg:overflow-y-auto">
            <CategoryGroup title="Khoa / Bộ môn" items={khoaCategories} selectedCategory={selectedCategory} chungCount={chungCount} onSelect={handleSelect} />
            <CategoryGroup title="Khác" items={khacCategories} selectedCategory={selectedCategory} chungCount={chungCount} onSelect={handleSelect} />
          </div>
        </nav>

        {/* Footer */}
        <div className="absolute bottom-0 left-0 right-0 px-6 py-4 border-t border-gray-100 bg-gray-50">
          <p className="text-xs text-gray-400 text-center">
            HUS – Trường ĐH Khoa học Tự nhiên
          </p>
        </div>
      </aside>
    </>
  );
}
