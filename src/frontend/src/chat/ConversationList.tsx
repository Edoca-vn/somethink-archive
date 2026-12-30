// Thanh bên: các hội thoại đã lưu của chính người dùng (F2b; dựng lại theo design 2a ngày 28/09/2026).
//
// Backend lưu vĩnh viễn từ nhóm F1 (06/08/2026) nhưng tới giờ không có cửa nào đi vào — hỏi xong F5
// một cái là mất dấu. Đây là cái cửa đó.
//
// ⚠ Xoá là xoá MỀM và KHÔNG hoàn lại hạn mức token đã tiêu (app/budget.py + migration 043). Chỗ nói
// điều đó là hộp `window.confirm` lúc bấm xoá (ChatPage.xoaCuoc) — đừng hứa ngược lại ở bất kỳ nhãn
// nào.
//
// Hạn mức token và thông báo 🎉 KHÔNG còn ở chân thanh bên (Đợt A, 28/09/2026): hạn mức vào tab Mức
// sử dụng của hộp "Tài khoản & cài đặt" (nút bánh răng ở chân), 🎉 thành băng trên đầu cột chat.
//
// Ghim, đổi tên, xoá gom vào MỘT nút ⋯ trên mỗi dòng (Đợt B, 02/10/2026 — xem ConversationMenu). Nhóm
// "Đã ghim" đứng trên "Hôm nay"; đổi tên ngay trên dòng: Enter hoặc bấm ra ngoài thì lưu, Esc thì huỷ,
// để trống thì giữ tên cũ.
import { useEffect, useMemo, useRef, useState } from "react";
import { Loader2, MessageSquare, Pin, Plus, Search, Settings, X } from "lucide-react";
import { CONVERSATION_TITLE_MAX, MAX_PINNED, type ChatConversation } from "../lib/api";
import type { AuthUser } from "../lib/hooks";
import { groupConversations, matchesTitle } from "./conversationGroups";
import { ConversationMenu } from "./ConversationMenu";
import { UserAvatar } from "./UserAvatar";

// Nhãn gói. Vẫn là hằng số vì hệ thống CHƯA có gói nào khác — "Free" là sự thật, không phải chỗ giữ
// chỗ. Khi hệ điểm-đóng-góp ra đời (xem `budget.han_muc_nguoi`) thì nó mới thành dữ liệu.
export const GOI_MAC_DINH = "Free";

// "3 phút trước" / "hôm qua" / "12/07". Ngày tháng đầy đủ trong một thanh 256px là thứ không ai đọc,
// mà thứ người dùng thật sự dò là "cuộc lúc nãy" hay "cuộc tuần trước".
function khiNao(iso: string): string {
  const giay = (Date.now() - new Date(iso).getTime()) / 1000;
  if (giay < 60) return "vừa xong";
  if (giay < 3600) return `${Math.floor(giay / 60)} phút trước`;
  if (giay < 86400) return `${Math.floor(giay / 3600)} giờ trước`;
  if (giay < 172800) return "hôm qua";
  const d = new Date(iso);
  return `${d.getDate()}/${d.getMonth() + 1}`;
}

export function ConversationList({
  user,
  danhSach,
  ghim,
  dangMo,
  dangTai,
  hasMore,
  onLoadMore,
  onMo,
  onMoi,
  onXoa,
  onRename,
  onTogglePin,
  onOpenSettings,
  onDong,
}: {
  // 🚨 Nhận qua PROP, KHÔNG gọi `useAuth()` ở đây. `auth.py::google_callback` redirect về
  // `{next}?code={code}` mà `_safe_next` cho phép `/chat` ⇒ `/chat?code=…` là URL có thật sau khi
  // đăng nhập Google từ chính trang này. `useAuth` đổi mã đó lấy JWT trong một useEffect, mà mã chỉ
  // dùng được MỘT lần — hai bản useAuth trong cùng cây sẽ cùng gọi `exchangeCode`, một bản thắng và
  // một bản ném lỗi. Chưa kể nhân đôi `/auth/me`.
  user: AuthUser;
  danhSach: ChatConversation[];
  // Danh sách ghim server trả ở trang đầu, ghim sau đứng trên. Đi RIÊNG khỏi `danhSach` — xem ChatPage.
  ghim: ChatConversation[];
  dangMo: string | null;
  dangTai: boolean;
  // Có thể còn cuộc cũ hơn chưa nạp (trang vừa nhận đủ CONVERSATION_PAGE_SIZE cuộc).
  hasMore: boolean;
  // Ném lỗi khi nạp hỏng — nút "Xem thêm" tự đổi thành "thử lại".
  onLoadMore: () => Promise<void>;
  onMo: (id: string) => void;
  onMoi: () => void;
  onXoa: (id: string) => void;
  // Hai hàm này ném Error mang câu báo cho người dùng khi hỏng; danh sách tự hiện câu đó dưới ô tìm.
  onRename: (id: string, title: string) => Promise<void>;
  onTogglePin: (id: string, pinned: boolean) => Promise<void>;
  onOpenSettings: () => void;
  onDong?: () => void;   // chỉ có ở ngăn kéo mobile
}) {
  // Ô tìm CHỈ lọc tiêu đề của những cuộc đã nạp về trình duyệt (chốt 28/09/2026) — backend chưa có
  // API tìm. Khi còn cuộc chưa nạp thì phải nói ra, không để người dùng tưởng "không có" là không có.
  const [query, setQuery] = useState("");
  const [loadingMore, setLoadingMore] = useState(false);
  const [loadMoreFailed, setLoadMoreFailed] = useState(false);
  const [menuId, setMenuId] = useState<string | null>(null);
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [actionError, setActionError] = useState<string | null>(null);
  const renameInput = useRef<HTMLInputElement>(null);
  // Enter lưu rồi ô nhập biến mất, có trình duyệt bắn thêm blur ⇒ không có cờ này là lưu hai lần.
  const renameSettled = useRef(false);

  const filtered = useMemo(() => danhSach.filter((c) => matchesTitle(c.title, query)), [danhSach, query]);
  const filteredPinned = useMemo(() => ghim.filter((c) => matchesTitle(c.title, query)), [ghim, query]);
  const groups = useMemo(() => groupConversations(filtered, filteredPinned), [filtered, filteredPinned]);
  const searching = query.trim() !== "";
  const empty = danhSach.length === 0 && ghim.length === 0;
  // Đếm trên danh sách ghim ĐẦY ĐỦ, không phải bản đã lọc theo ô tìm.
  const pinFull = ghim.length >= MAX_PINNED;

  useEffect(() => {
    if (!renamingId) return;
    renameInput.current?.focus();
    renameInput.current?.select();
  }, [renamingId]);

  useEffect(() => {
    if (!actionError) return;
    const t = setTimeout(() => setActionError(null), 6000);
    return () => clearTimeout(t);
  }, [actionError]);

  async function runAction(action: () => Promise<void>) {
    setActionError(null);
    try {
      await action();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Có lỗi, thử lại nhé.");
    }
  }

  function startRename(c: ChatConversation) {
    renameSettled.current = false;
    setDraft(c.title);
    setRenamingId(c.id);
    setActionError(null);
  }

  function finishRename(c: ChatConversation, save: boolean) {
    if (renameSettled.current) return;
    renameSettled.current = true;
    setRenamingId(null);
    const title = draft.replace(/\s+/g, " ").trim();
    // Để trống hoặc không đổi gì thì coi như huỷ, không gọi server.
    if (!save || !title || title === c.title) return;
    void runAction(() => onRename(c.id, title));
  }

  async function handleLoadMore() {
    setLoadingMore(true);
    setLoadMoreFailed(false);
    try {
      await onLoadMore();
    } catch {
      setLoadMoreFailed(true);
    } finally {
      setLoadingMore(false);
    }
  }

  return (
    <div className="h-full flex flex-col bg-white border-r border-gray-200">
      <div className="flex-none p-3 border-b border-gray-100 flex flex-col gap-2">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onMoi}
            className="flex-1 h-9 flex items-center justify-center gap-1.5 rounded text-sm font-medium text-white bg-[#0056b3] hover:bg-[#004c9e] transition-colors"
          >
            <Plus size={14} strokeWidth={2.2} />
            Hội thoại mới
          </button>
          {onDong && (
            <button
              type="button"
              onClick={onDong}
              title="Đóng"
              aria-label="Đóng danh sách hội thoại"
              className="lg:hidden w-9 h-9 flex items-center justify-center rounded text-gray-400 hover:bg-gray-100"
            >
              <X size={16} />
            </button>
          )}
        </div>
        <label className="flex items-center gap-[7px] h-8 px-[9px] rounded bg-gray-50 border border-gray-200 focus-within:bg-white focus-within:border-[#0056b3] transition-colors">
          <Search size={13} className="flex-none text-gray-400" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              // Đang ghép chữ bằng bộ gõ tiếng Việt thì Esc là của bộ gõ, không phải lệnh xoá ô tìm.
              if (e.key === "Escape" && !e.nativeEvent.isComposing && query) {
                e.preventDefault();
                setQuery("");
              }
            }}
            placeholder="Tìm trong hội thoại…"
            aria-label="Tìm trong hội thoại"
            enterKeyHint="search"
            className="flex-1 min-w-0 bg-transparent text-xs text-gray-700 placeholder:text-gray-400 focus:outline-none"
          />
        </label>
        {/* Lỗi ghim / đổi tên nằm ở phần đầu không cuộn: dòng vừa thao tác có thể ở tít dưới. */}
        {actionError && (
          <p role="alert" className="px-0.5 text-[11px] leading-snug text-red-600">
            {actionError}
          </p>
        )}
      </div>

      <div className="flex-1 overflow-y-auto p-2">
        {dangTai && empty && (
          <p className="text-xs text-gray-400 px-2 py-3">Đang tải…</p>
        )}
        {!dangTai && empty && (
          <p className="text-xs text-gray-400 px-2 py-3 leading-relaxed">
            Chưa có hội thoại nào. Hỏi một câu là nó tự được lưu.
          </p>
        )}
        {searching && !empty && groups.length === 0 && (
          <p className="text-xs text-gray-500 px-2 pt-3 pb-1">Không có hội thoại nào khớp.</p>
        )}

        {groups.map((g, i) => (
          <div key={g.key}>
            <p className={`px-2 pb-1 text-[11px] font-medium text-gray-500 ${i === 0 ? "pt-1.5" : "pt-3"}`}>
              {g.label}
            </p>
            {g.items.map((c) => {
              const mo = c.id === dangMo;
              const renaming = c.id === renamingId;
              const menuOpen = c.id === menuId;
              const Icon = g.key === "pinned" ? Pin : MessageSquare;
              return (
                <div
                  key={c.id}
                  className={`group relative rounded mb-0.5 transition-colors ${
                    mo ? "bg-[#0056b315]" : menuOpen ? "bg-gray-50" : "hover:bg-gray-50"
                  }`}
                >
                  {renaming ? (
                    // Ô nhập THAY nút chứ không nằm trong nút: <input> lồng trong <button> là HTML sai,
                    // và mỗi phím Space sẽ bấm luôn cái nút.
                    <div className="flex items-center gap-2 px-2.5 py-1.5">
                      <Icon size={13} className="flex-shrink-0 text-gray-400" />
                      <input
                        ref={renameInput}
                        type="text"
                        value={draft}
                        maxLength={CONVERSATION_TITLE_MAX}
                        onChange={(e) => setDraft(e.target.value)}
                        onKeyDown={(e) => {
                          // Đang ghép chữ bằng bộ gõ tiếng Việt thì Enter/Esc là của bộ gõ.
                          if (e.nativeEvent.isComposing) return;
                          if (e.key === "Enter") {
                            e.preventDefault();
                            finishRename(c, true);
                          } else if (e.key === "Escape") {
                            e.preventDefault();
                            finishRename(c, false);
                          }
                        }}
                        onBlur={() => finishRename(c, true)}
                        aria-label="Tên mới cho hội thoại"
                        enterKeyHint="done"
                        className="min-w-0 flex-1 h-7 px-1.5 rounded-[3px] border border-[#0056b3] bg-white text-xs text-gray-700 focus:outline-none"
                      />
                    </div>
                  ) : (
                    <button
                      type="button"
                      onClick={() => onMo(c.id)}
                      aria-current={mo ? "true" : undefined}
                      title={c.title}
                      className="w-full text-left flex items-start gap-2 px-2.5 py-2 pr-8"
                    >
                      <Icon
                        size={13}
                        className={`mt-0.5 flex-shrink-0 ${mo ? "text-[#0056b3]" : "text-gray-400"}`}
                      />
                      <span className="min-w-0 flex-1">
                        <span
                          className={`block text-xs leading-[1.35] line-clamp-2 ${mo ? "text-[#0056b3]" : "text-gray-700"}`}
                        >
                          {c.title}
                        </span>
                        <span className="block mt-0.5 text-[11px] text-gray-400 tabular-nums">
                          {c.so_luot} lượt · {khiNao(c.luot_cuoi)}
                        </span>
                      </span>
                    </button>
                  )}
                  {/* Hộp nút nổi ở góc. Máy có chuột: ẩn tới khi rê vào (hoặc Tab tới), và luôn hiện
                      trong lúc menu của dòng đang mở. Màn cảm ứng không có hover: hiện sẵn, chỉ còn
                      icon, không vẽ hộp. Dòng đang đổi tên thì không có nút ⋯. */}
                  {!renaming && (
                    <div
                      className={`absolute right-1.5 top-1.5 flex items-center p-0.5 rounded transition-opacity [@media(hover:hover)]:bg-white [@media(hover:hover)]:shadow-[0_1px_3px_rgba(0,0,0,0.12)] ${
                        menuOpen ? "" : "[@media(hover:hover)]:opacity-0 group-hover:opacity-100 group-focus-within:opacity-100"
                      }`}
                    >
                      <ConversationMenu
                        title={c.title}
                        pinned={c.pinned_at !== null}
                        pinFull={pinFull}
                        open={menuOpen}
                        // Chỉ đóng nếu menu đang mở là của CHÍNH dòng này. Bấm ⋯ của dòng khác khi một
                        // menu đang mở: dòng mới mở trước (pointerdown của nút), menu cũ báo đóng sau
                        // (Radix nghe "bấm ra ngoài" ở document) — đặt thẳng null là đóng luôn menu mới.
                        onOpenChange={(open) =>
                          setMenuId((cur) => (open ? c.id : cur === c.id ? null : cur))
                        }
                        onTogglePin={() => void runAction(() => onTogglePin(c.id, c.pinned_at === null))}
                        onRename={() => startRename(c)}
                        onDelete={() => onXoa(c.id)}
                      />
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        ))}

        {searching && hasMore && (
          <p className="text-[11px] text-gray-400 px-2 pt-2 leading-snug">
            Mới tìm trong {danhSach.length} hội thoại gần nhất — bấm Xem thêm để tìm tiếp.
          </p>
        )}
        {hasMore && (
          <button
            type="button"
            onClick={handleLoadMore}
            disabled={loadingMore}
            className="w-full mt-1 py-2 flex items-center justify-center gap-1.5 rounded text-xs text-gray-500 hover:bg-gray-50 hover:text-[#0056b3] disabled:hover:bg-transparent disabled:hover:text-gray-500 transition-colors"
          >
            {loadingMore && <Loader2 size={12} className="animate-spin" />}
            {loadingMore ? "Đang tải…" : loadMoreFailed ? "Không tải được — bấm để thử lại" : "Xem thêm"}
          </button>
        )}
      </div>

      {/* `flex-shrink-0`: trên màn hình thấp, danh sách (`flex-1`) phải nhường chỗ, không phải khối
          này — bóp nó lại là ảnh đại diện méo và chữ chồng lên nhau. */}
      <div className="flex-shrink-0 p-3 border-t border-gray-100 flex items-center gap-2.5">
        <UserAvatar user={user} size={32} />
        <div className="min-w-0 flex-1">
          {/* `name` chứ không phải `alias`: header cũng hiện `name`, bí danh chỉ sống trong menu hồ
              sơ. Hai chỗ hiện hai tên khác nhau cho cùng một người là tự tạo câu hỏi "ai đây?". */}
          <p className="text-xs font-medium text-gray-700 truncate" title={user.email}>
            {user.name}
          </p>
          <p className="text-[11px] text-gray-400">{GOI_MAC_DINH}</p>
        </div>
        <button
          type="button"
          onClick={onOpenSettings}
          title="Tài khoản & cài đặt"
          aria-label="Tài khoản và cài đặt"
          className="flex-none w-7 h-7 flex items-center justify-center rounded text-gray-400 hover:bg-gray-100 hover:text-gray-700 transition-colors"
        >
          <Settings size={15} />
        </button>
      </div>
    </div>
  );
}
