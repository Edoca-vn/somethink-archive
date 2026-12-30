// Thanh bên hội thoại: nhóm theo thời gian, lọc theo tiêu đề, ghép trang (Đợt A dựng lại /chat), nhóm
// "Đã ghim" và sửa tại chỗ khi ghim, đổi tên (Đợt B, 02/10/2026).
//
// Mọi thứ ở đây chỉ làm việc trên những cuộc ĐÃ NẠP về trình duyệt. Backend chưa có API tìm kiếm —
// ô tìm là bộ lọc tại chỗ, và giao diện phải nói ra khi còn cuộc chưa nạp (xem ConversationList).
import { norm } from "../app/components/courseMatch";
import type { ChatConversation } from "../lib/api";

export type RecencyKey = "today" | "week" | "month" | "older";

export type RecencyGroup = {
  key: RecencyKey;
  label: string;
  items: ChatConversation[];
};

export type ConversationGroup = {
  key: RecencyKey | "pinned";
  label: string;
  items: ChatConversation[];
};

const LABELS: Record<RecencyKey, string> = {
  today: "Hôm nay",
  week: "7 ngày qua",
  month: "30 ngày qua",
  older: "Cũ hơn",
};

const ORDER: RecencyKey[] = ["today", "week", "month", "older"];

const DAY_MS = 86_400_000;

function startOfDay(d: Date): number {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
}

/** Số ngày LỊCH (giờ máy người dùng) từ `iso` tới `now`: 0 là cùng ngày, 1 là hôm qua.
 *
 *  Đếm theo ngày lịch chứ không theo 24 giờ: cuộc lúc 23h hôm qua xem lúc 8h sáng nay là "hôm qua",
 *  dù mới cách 9 tiếng. `Math.round` nuốt chênh lệch của những ngày 23/25 giờ ở nơi có giờ mùa hè. */
function calendarDaysAgo(iso: string, now: Date): number {
  return Math.round((startOfDay(now) - startOfDay(new Date(iso))) / DAY_MS);
}

function recencyKey(iso: string, now: Date): RecencyKey {
  const days = calendarDaysAgo(iso, now);
  // Mốc trong TƯƠNG LAI (đồng hồ máy chậm hơn server) vẫn là "Hôm nay", không phải một nhóm lạ.
  if (days <= 0) return "today";
  if (days <= 7) return "week";
  if (days <= 30) return "month";
  // Ngày không đọc được thì `days` là NaN, rơi xuống đây — đáy danh sách là chỗ ít hại nhất.
  return "older";
}

/** Nhóm theo `luot_cuoi` (lượt gần nhất), đúng cột backend dùng để xếp danh sách.
 *
 *  Giữ NGUYÊN thứ tự backend trong từng nhóm, không tự sắp lại. Nhóm rỗng thì bỏ hẳn — một tiêu đề
 *  "30 ngày qua" không có gì bên dưới là tiếng ồn. */
export function groupByRecency(list: ChatConversation[], now: Date = new Date()): RecencyGroup[] {
  const buckets: Record<RecencyKey, ChatConversation[]> = { today: [], week: [], month: [], older: [] };
  for (const c of list) buckets[recencyKey(c.luot_cuoi, now)].push(c);
  return ORDER.filter((k) => buckets[k].length > 0).map((k) => ({
    key: k,
    label: LABELS[k],
    items: buckets[k],
  }));
}

/** Nhóm "Đã ghim" (nếu có) đứng đầu, rồi tới các nhóm thời gian của `groupByRecency`.
 *
 *  `pinned` là danh sách ghim server trả ở trang đầu, giữ NGUYÊN thứ tự đó (ghim sau đứng trên). Cuộc
 *  đang ghim rời hẳn nhóm thời gian của nó, dù nó cũng có mặt trong `loaded`: backend trả nó ở cả hai
 *  nơi để con trỏ "Xem thêm" đi qua nó như thường. */
export function groupConversations(
  loaded: ChatConversation[], pinned: ChatConversation[], now: Date = new Date(),
): ConversationGroup[] {
  const pinnedIds = new Set(pinned.map((c) => c.id));
  const byRecency = groupByRecency(loaded.filter((c) => !pinnedIds.has(c.id)), now);
  if (pinned.length === 0) return byRecency;
  return [{ key: "pinned", label: "Đã ghim", items: pinned }, ...byRecency];
}

function normalizeForSearch(s: string): string {
  return norm(s).replace(/\s+/g, " ");
}

/** Tiêu đề có khớp ô tìm không — bỏ dấu, đ→d, gộp i↔y (dùng chung `norm` với ô tìm môn học).
 *
 *  Từng từ trong ô tìm phải có mặt trong tiêu đề, không cần đúng thứ tự: "de giai tich" vẫn khớp
 *  "Giải tích 1 — đề giữa kỳ". Ô tìm rỗng thì khớp tất cả. */
export function matchesTitle(title: string, query: string): boolean {
  const q = normalizeForSearch(query);
  if (!q) return true;
  const t = normalizeForSearch(title);
  return q.split(" ").every((word) => t.includes(word));
}

/** Nối trang cũ hơn (nút "Xem thêm") vào cuối, bỏ những cuộc đã có. */
export function appendOlderPage(
  loaded: ChatConversation[], page: ChatConversation[],
): ChatConversation[] {
  const seen = new Set(loaded.map((c) => c.id));
  return [...loaded, ...page.filter((c) => !seen.has(c.id))];
}

/** Trang đầu nạp lại sau một lượt hỏi, ghép với phần đã nạp thêm qua "Xem thêm".
 *
 *  Một lượt hỏi chỉ làm MỘT cuộc nhảy lên đầu (cuộc vừa hỏi, hoặc cuộc mới sinh ra). Nên trang đầu mới
 *  + phần còn lại của danh sách cũ (bỏ trùng) vẫn đúng thứ tự `luot_cuoi` giảm dần, và con trỏ "Xem
 *  thêm" (cuộc cuối cùng) không đổi. Thay cả danh sách bằng trang đầu là làm mất những trang người
 *  dùng vừa bấm "Xem thêm" để mở ra.
 *
 *  Trang đầu chưa đầy ⇒ nó đã là TOÀN BỘ danh sách, trả về nguyên nó: những cuộc còn sót trong bản
 *  cũ mà không có ở đây là cuộc đã bị xoá ở nơi khác. */
export function mergeFirstPage(
  page: ChatConversation[], loaded: ChatConversation[], pageSize: number,
): ChatConversation[] {
  if (page.length < pageSize) return page;
  return appendOlderPage(page, loaded);
}

/** Thay một cuộc theo id, giữ nguyên vị trí. Không có trong danh sách thì để nguyên. */
export function replaceConversation(
  list: ChatConversation[], item: ChatConversation,
): ChatConversation[] {
  return list.map((c) => (c.id === item.id ? item : c));
}

/** Ghim tại chỗ, trước khi server trả lời: cuộc mới vào vị trí `at`, mặc định đầu nhóm (ghim sau đứng
 *  trên, như server). Cuộc đang ghim thì giữ chỗ, chỉ thay dữ liệu — server cũng giữ mốc ghim cũ.
 *  `at` khác 0 là để trả cuộc về đúng chỗ cũ khi bỏ ghim hỏng. */
export function pinLocally(
  pinned: ChatConversation[], item: ChatConversation, at = 0,
): ChatConversation[] {
  if (pinned.some((c) => c.id === item.id)) return replaceConversation(pinned, item);
  const i = Math.max(0, Math.min(at, pinned.length));
  return [...pinned.slice(0, i), item, ...pinned.slice(i)];
}

export function unpinLocally(pinned: ChatConversation[], id: string): ChatConversation[] {
  return pinned.filter((c) => c.id !== id);
}
