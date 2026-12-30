// Trạng thái bản đọc + tóm tắt/gợi ý của một tài liệu, cho panel Hỏi AI. Gọi MỘT lần ở DocumentDetailPage rồi
// truyền xuống: panel desktop và lối vào điện thoại dùng chung một bản, không mỗi bố cục tự poll riêng.
//
//   · Vào trang: chỉ GET (khách và bot không kích hoạt đọc, không tốn đồng nào).
//   · `trigger()`: panel thật sự mở với người đăng nhập ⇒ POST /ai/read (idempotent), rồi poll tới khi xong.
//   · Poll theo `studyView.pollDelay`; hết 10 phút thì dừng, `stalled` bật để giao diện hiện nút "Tải lại".
import { useCallback, useEffect, useRef, useState } from "react";
import { documentAi, requestDocumentRead, type DocumentAiState } from "../../lib/api";
import { needsPoll, pollDelay } from "./studyView";

export function useDocumentAi(documentId: string, loggedIn: boolean) {
  const [ai, setAi] = useState<DocumentAiState | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [stalled, setStalled] = useState(false);
  // Poll hỏng một nhịp (mạng chập chờn) thì `ai` không đổi và effect poll không chạy lại: nhịp này đẩy nó đi tiếp.
  const [tick, setTick] = useState(0);
  const triggered = useRef(false);
  const pollFrom = useRef<number | null>(null);
  // Số thứ tự yêu cầu: GET lúc vào trang có thể về SAU POST của `trigger()`, và không được đè trạng thái mới hơn.
  const seq = useRef(0);
  const applied = useRef(0);

  const apply = useCallback((n: number, r: DocumentAiState) => {
    if (n < applied.current) return;
    applied.current = n;
    setAi(r);
  }, []);

  useEffect(() => {
    let cancelled = false;
    setAi(null);
    setLoadFailed(false);
    setStalled(false);
    triggered.current = false;
    pollFrom.current = null;
    const n = ++seq.current;
    documentAi(documentId)
      .then((r) => { if (!cancelled) apply(n, r); })
      .catch(() => { if (!cancelled) setLoadFailed(true); });
    return () => { cancelled = true; };
  }, [documentId, apply]);

  const trigger = useCallback(() => {
    if (!loggedIn || triggered.current) return;
    triggered.current = true;
    pollFrom.current = Date.now();
    const n = ++seq.current;
    requestDocumentRead(documentId)
      .then((r) => { setLoadFailed(false); apply(n, r); })
      // 401 (phiên hết hạn) hay lỗi mạng: để lần mở sau thử lại, phần còn lại của trang vẫn chạy như khách.
      .catch(() => { triggered.current = false; });
  }, [documentId, loggedIn, apply]);

  useEffect(() => {
    if (stalled || !needsPoll(ai, loggedIn)) return;
    if (pollFrom.current == null) pollFrom.current = Date.now();
    const delay = pollDelay(Date.now() - pollFrom.current);
    if (delay == null) {
      setStalled(true);
      return;
    }
    let cancelled = false;
    const t = window.setTimeout(() => {
      const n = ++seq.current;
      documentAi(documentId)
        .then((r) => { if (!cancelled) apply(n, r); })
        .catch(() => { if (!cancelled) setTick((x) => x + 1); });
    }, delay);
    return () => { cancelled = true; window.clearTimeout(t); };
  }, [ai, loggedIn, stalled, tick, documentId, apply]);

  /** Nút "Tải lại": POST lại (đánh thức bản đọc kẹt sau khi backend khởi động lại) rồi poll lại từ đầu. */
  const reload = useCallback(() => {
    setStalled(false);
    setLoadFailed(false);
    pollFrom.current = Date.now();
    const n = ++seq.current;
    (loggedIn ? requestDocumentRead(documentId) : documentAi(documentId))
      .then((r) => apply(n, r))
      .catch(() => setLoadFailed(true));
  }, [documentId, loggedIn, apply]);

  return { ai, loadFailed, stalled, trigger, reload };
}

export type DocumentAi = ReturnType<typeof useDocumentAi>;
