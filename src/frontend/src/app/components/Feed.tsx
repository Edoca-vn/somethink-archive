import { useCallback, useEffect, useRef, useState } from "react";
import { Newspaper } from "lucide-react";
import { useFeed, getFeedCachedQuery, type FeedDocument } from "../../lib/hooks";
import { voteDocument } from "../../lib/api";
import { optimisticVote } from "../../lib/vote";
import { PostCard } from "./PostCard";
import { SearchBar } from "./SearchBar";

const PAGE_SIZE = 12;
const BRAND = "#0056b3";
// Ngưỡng ký tự tối thiểu để coi là "đang tìm kiếm" — phải khớp `search_mode` ở
// routes/documents.py::list_feed (không có hằng số dùng chung FE/BE).
const MIN_QUERY_LENGTH = 2;
const SEARCH_DEBOUNCE_MS = 300;

type FeedProps = {
  currentUserSub: string | null;
  onOpenCourse: (courseId: string, facultyId: string) => void; // facultyId = khoa của bài post → "khoa đang xem" của trang môn
};

// Bảng tin: tài liệu mới nhất TOÀN hệ thống, xếp dọc kiểu Reddit, cuộn đến đâu nạp thêm đến đó (không
// phân trang bấm tay) — nạp qua cursor (xem lib/hooks.ts::useFeed), tự về đầu mỗi lần Feed mount lại,
// tức mỗi lần quay về "Bảng tin". Có ô tìm kiếm (tên tài liệu/mô tả/môn/khoa, không dấu) — khởi tạo từ
// feedCache nếu có (giữ câu tìm kiếm khi Back từ trang chi tiết tài liệu về).
export function Feed({ currentUserSub, onOpenCourse }: FeedProps) {
  const [query, setQuery] = useState(() => getFeedCachedQuery(PAGE_SIZE, currentUserSub));
  const [debouncedQuery, setDebouncedQuery] = useState(query);
  useEffect(() => {
    const t = setTimeout(() => setDebouncedQuery(query.trim()), SEARCH_DEBOUNCE_MS);
    return () => clearTimeout(t);
  }, [query]);
  const effectiveQuery = debouncedQuery.length >= MIN_QUERY_LENGTH ? debouncedQuery : "";
  const isSearching = effectiveQuery.length > 0;

  const { documents, total, hasMore, loadingInitial, loadingMore, loadMore, updateFeedVote } =
    useFeed(PAGE_SIZE, currentUserSub, effectiveQuery);

  // Cùng luồng optimistic-vote với CourseModal::handleVote (xem lib/vote.ts::optimisticVote) — chỉ
  // khác nơi state sống (updateFeedVote thay vì updateDocumentVote).
  async function handleVote(doc: FeedDocument, vote: "up" | "down") {
    if (!currentUserSub) { window.location.href = "/login"; return; }
    const prev = { upvotes: doc.upvotes, downvotes: doc.downvotes, my_vote: doc.my_vote };
    updateFeedVote(doc.id, optimisticVote(prev, vote));
    try {
      const res = await voteDocument(doc.id, vote);
      updateFeedVote(doc.id, res);
    } catch {
      updateFeedVote(doc.id, prev);
    }
  }

  // loadMore đổi identity mỗi render (đóng closure quanh cursorRef/hasMore trong hook) — giữ bản mới
  // nhất trong ref để callback observer luôn gọi đúng bản hiện tại mà không cần huỷ/tạo lại observer.
  const loadMoreRef = useRef(loadMore);
  loadMoreRef.current = loadMore;

  // Sentinel CHỈ tồn tại trong DOM sau khi hết loadingInitial (lúc đang tải trang đầu, Feed render hẳn
  // 1 nhánh skeleton khác, không có sentinel) — một useEffect([]) thường sẽ chạy đúng 1 lần lúc DOM còn
  // chưa có sentinel rồi bỏ cuộc mãi mãi. Callback ref tránh việc này: React tự gọi lại nó đúng lúc
  // sentinel THẬT SỰ được gắn vào cây (dù ở lượt render nào), nên observer luôn khớp với node đang có.
  const observerRef = useRef<IntersectionObserver | null>(null);
  const sentinelCallbackRef = useCallback((el: HTMLDivElement | null) => {
    observerRef.current?.disconnect();
    observerRef.current = null;
    if (!el) return;
    // rootMargin dương: bắt đầu nạp trang kế tiếp TRƯỚC khi người dùng chạm đáy thật ~600px — cảm giác
    // liền mạch, không khựng chờ tải giữa chừng khi cuộn nhanh.
    observerRef.current = new IntersectionObserver(
      (entries) => { if (entries[0].isIntersecting) loadMoreRef.current(); },
      { rootMargin: "600px" },
    );
    observerRef.current.observe(el);
  }, []);

  // SearchBar luôn nằm NGOÀI các nhánh skeleton/empty-state/danh sách bên dưới — nếu đặt trong 1 nhánh
  // sẽ bị unmount mỗi khi debounce set loadingInitial = true, làm mất focus ô input giữa lúc gõ.
  return (
    <div>
      <div className="mb-4">
        <SearchBar value={query} onChange={setQuery} placeholder="Tìm tài liệu, môn học, mã môn..." />
      </div>

      {loadingInitial ? (
        <div className="space-y-3">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="h-40 bg-gray-100 rounded animate-pulse" />
          ))}
        </div>
      ) : documents.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-20 text-center">
          <div
            className="w-14 h-14 rounded-full flex items-center justify-center mb-4"
            style={{ backgroundColor: BRAND + "12" }}
          >
            <Newspaper size={24} style={{ color: BRAND }} />
          </div>
          {isSearching ? (
            <p className="text-gray-500 text-sm mb-1">
              Không tìm thấy tài liệu nào khớp với &quot;{effectiveQuery}&quot;
            </p>
          ) : (
            <>
              <p className="text-gray-500 text-sm mb-1">Chưa có tài liệu nào</p>
              <p className="text-gray-400 text-xs">Hãy là người đầu tiên đóng góp!</p>
            </>
          )}
        </div>
      ) : (
        <>
          {total !== null && (
            <p className="text-xs text-gray-400 mb-4">{total} {isSearching ? "kết quả" : "bài đăng"}</p>
          )}

          <div className="space-y-3">
            {documents.map((doc) => (
              // key={doc.id} ổn định qua các lần nạp thêm (danh sách chỉ NỐI, không sắp lại) → card đã
              // hiện giữ nguyên DOM node, trình duyệt chỉ chạy animate-in cho node THẬT SỰ mới — không
              // cần state phụ để phân biệt "card nào vừa nạp".
              <div key={doc.id} className="animate-in fade-in slide-in-from-bottom-2 duration-300">
                <PostCard doc={doc} onVote={handleVote} onOpenCourse={onOpenCourse} />
              </div>
            ))}
          </div>

          {/* Sentinel cuối danh sách: IntersectionObserver nạp thêm khi phần tử này lọt vào viewport.
              Chỉ gắn khi còn bài — hết bài thì bỏ hẳn (callback ref nhận null → tự disconnect observer). */}
          {hasMore && <div ref={sentinelCallbackRef} className="h-1" />}

          {loadingMore && (
            <div className="flex items-center justify-center gap-1.5 py-6">
              {[0, 1, 2].map((i) => (
                <span
                  key={i}
                  className="w-2 h-2 rounded-full animate-bounce"
                  style={{ backgroundColor: BRAND, animationDelay: `${i * 0.15}s` }}
                />
              ))}
            </div>
          )}

          {!hasMore && !loadingMore && !isSearching && (
            <p className="text-center text-xs text-gray-400 py-6">Đã hết bài đăng mới</p>
          )}
        </>
      )}
    </div>
  );
}
