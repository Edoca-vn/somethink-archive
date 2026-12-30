// Ảnh từ endpoint CÓ auth (/api/ocr/.../page, /crop): <img src> trần không gửi được Bearer header
// → fetch kèm header → blob → objectURL. Cache per-mount ở OcrReviewPage (dedupe khi nhiều nơi cùng
// xin 1 ảnh), revoke TOÀN BỘ khi rời trang; promise về muộn sau unmount tự revoke ngay (an toàn
// với StrictMode double-mount: cleanup lần 1 revoke + clear, effect lần 2 fetch lại — HTTP cache
// của trình duyệt đỡ chi phí vì backend đặt Cache-Control: private, max-age=3600).
import { createContext, useContext, useEffect, useMemo, useRef, useState } from "react";
import { fetchAuthedBlob } from "../../lib/api";

type BlobCache = { get: (path: string) => Promise<string> };

const BlobCacheContext = createContext<BlobCache | null>(null);
export const BlobCacheProvider = BlobCacheContext.Provider;

/** Gọi 1 lần ở OcrReviewPage: tạo cache + dọn dẹp; truyền xuống qua BlobCacheProvider. */
export function useBlobCacheRoot(): BlobCache {
  const stateRef = useRef<{
    cache: Map<string, Promise<string>>;
    urls: Set<string>;
    dead: boolean;
  }>({ cache: new Map(), urls: new Set(), dead: false });

  useEffect(() => {
    const s = stateRef.current;
    s.dead = false;
    return () => {
      s.dead = true;
      s.urls.forEach((u) => URL.revokeObjectURL(u));
      s.urls.clear();
      s.cache.clear();
    };
  }, []);

  return useMemo<BlobCache>(
    () => ({
      get(path: string): Promise<string> {
        const s = stateRef.current;
        let promise = s.cache.get(path);
        if (!promise) {
          promise = fetchAuthedBlob(path).then((blob) => {
            const url = URL.createObjectURL(blob);
            if (s.dead) URL.revokeObjectURL(url);
            else s.urls.add(url);
            return url;
          });
          // Lỗi (mạng/404) → bỏ khỏi cache để lần hover/reload sau còn thử lại được.
          promise.catch(() => {
            if (s.cache.get(path) === promise) s.cache.delete(path);
          });
          s.cache.set(path, promise);
        }
        return promise;
      },
    }),
    [],
  );
}

/** Hook cho từng <img>: trả {url, loading, error} — error mang `detail` tiếng Việt từ backend (vd thiếu ZIP). */
export function useAuthedImage(path: string | undefined): {
  url: string | null;
  loading: boolean;
  error: string | null;
} {
  const cache = useContext(BlobCacheContext);
  const [state, setState] = useState<{ url: string | null; loading: boolean; error: string | null }>({
    url: null,
    loading: Boolean(path),
    error: null,
  });

  useEffect(() => {
    if (!path || !cache) return;
    let alive = true;
    setState({ url: null, loading: true, error: null });
    cache.get(path).then(
      (url) => {
        if (alive) setState({ url, loading: false, error: null });
      },
      (err: unknown) => {
        if (alive) {
          setState({
            url: null,
            loading: false,
            error: err instanceof Error ? err.message : "Không tải được ảnh",
          });
        }
      },
    );
    return () => {
      alive = false;
    };
  }, [path, cache]);

  return state;
}
