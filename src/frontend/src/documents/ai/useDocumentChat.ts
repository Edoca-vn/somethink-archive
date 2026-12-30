// Hội thoại của panel Hỏi AI trên trang tài liệu. Gọi MỘT lần ở DocumentDetailPage rồi truyền xuống, để đổi bố cục
// (xoay iPad qua mốc 1024px) không làm mất cuộc đang chạy.
//
//   · Vào trang (đã đăng nhập): nạp cuộc GẦN NHẤT của chính mình trên tài liệu này và tiếp tục nó.
//   · Lịch sử KHÔNG gửi lên: backend tự đọc từ sổ của hội thoại (`document_chat._history`). Client chỉ giữ id.
//   · Delta gom theo nhịp khung hình như ChatPage: vẽ lại thẳng tay trên mỗi mẩu là vài nghìn lệnh gọi KaTeX.
//   · Câu đầu tiên của người chưa khai thông tin học tập: mở `StudyProfileGate` trước, khai xong câu đó gửi tiếp.
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, documentAiChatStream, documentAiConversation, type ChatFeedback } from "../../lib/api";
import type { AuthUser } from "../../lib/hooks";
import { needsStudyProfile } from "../../account/StudyProfileGate";
import { loginHref, newTurn, turnFromHistory, type DocTurn } from "./docChat";

export function useDocumentChat(documentId: string, user: AuthUser | null) {
  const [turns, setTurns] = useState<DocTurn[]>([]);
  const [running, setRunning] = useState(false);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [gateOpen, setGateOpen] = useState(false);
  // 🚨 Id ở ref, không ở state: event `start` đặt nó giữa lúc stream, và lượt sau phải đọc được NGAY giá trị mới.
  const conv = useRef<string | null>(null);
  const abort = useRef<AbortController | null>(null);
  const pending = useRef<string | null>(null);
  const buffer = useRef("");
  const raf = useRef<number | null>(null);
  const sub = user?.sub ?? null;

  const patchLast = (v: Partial<DocTurn>) =>
    setTurns((ts) => ts.map((t, i) => (i === ts.length - 1 ? { ...t, ...v } : t)));

  const flush = () => {
    raf.current = null;
    const more = buffer.current;
    buffer.current = "";
    if (!more) return;
    setTurns((ts) => ts.map((t, i) => (i === ts.length - 1 ? { ...t, answer: t.answer + more } : t)));
  };

  // Đổi tài liệu (hoặc đổi người) thì bỏ hết: cuộc của tài liệu cũ không được nối sang tài liệu mới.
  useEffect(() => {
    abort.current?.abort();
    conv.current = null;
    setTurns([]);
    setLoadError(null);
    if (!sub) return;
    let cancelled = false;
    setLoading(true);
    documentAiConversation(documentId)
      .then((r) => {
        if (cancelled) return;
        conv.current = r.id;
        setTurns(r.turns.map(turnFromHistory));
      })
      .catch(() => { if (!cancelled) setLoadError("Không mở được cuộc hỏi đáp trước đó."); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [documentId, sub]);

  useEffect(() => () => {
    if (raf.current != null) cancelAnimationFrame(raf.current);
    abort.current?.abort();
  }, []);

  const run = useCallback(async (q: string) => {
    setTurns((ts) => [...ts, newTurn(q)]);
    setRunning(true);
    const ac = new AbortController();
    abort.current = ac;
    let gotText = false;
    try {
      await documentAiChatStream(
        documentId,
        { query: q, conversation_id: conv.current },
        (ev) => {
          switch (ev.type) {
            case "start":
              conv.current = ev.conversation_id;
              patchLast({ mode: ev.mode });
              break;
            case "excerpts":
              patchLast({ excerpts: ev.excerpts });
              break;
            case "notice":
              patchLast({ notice: ev.message });
              break;
            case "retry":
              patchLast({ retryDelay: ev.delay });
              break;
            case "delta":
              if (!gotText) {
                gotText = true;
                patchLast({ retryDelay: null });
              }
              buffer.current += ev.text;
              if (raf.current == null) raf.current = requestAnimationFrame(flush);
              break;
            case "error":
              patchLast({ error: ev.message });
              break;
            case "done":
              flush();
              patchLast({ answerId: ev.answer_id, finishReason: ev.finish_reason, retryDelay: null, done: true });
              break;
          }
        },
        ac.signal,
      );
      if (ac.signal.aborted) {
        flush();
        patchLast({ interrupted: true, retryDelay: null });
      }
    } catch (err) {
      flush();
      if (err instanceof ApiError && err.status === 401) {
        window.location.replace(loginHref(documentId));
        return;
      }
      patchLast({ error: err instanceof Error ? err.message : "Không hỏi được AI.", retryDelay: null });
    } finally {
      if (raf.current != null) {
        cancelAnimationFrame(raf.current);
        raf.current = null;
      }
      flush();
      // Luồng đứt mà không có `done` (mạng rớt, bấm Dừng) vẫn là lượt đã xong.
      patchLast({ done: true });
      abort.current = null;
      setRunning(false);
    }
  }, [documentId]);

  /** → true nếu câu đã được nhận (ô hỏi xoá chữ đi), false nếu bị bỏ qua. */
  function send(raw: string): boolean {
    const q = raw.trim();
    if (!q || running || loading) return false;
    if (!user) {
      window.location.href = loginHref(documentId);
      return false;
    }
    if (needsStudyProfile(user)) {
      pending.current = q;
      setGateOpen(true);
      return true;
    }
    void run(q);
    return true;
  }

  // Khai xong thẻ thông tin học tập (`school` hết null) ⇒ gỡ thẻ và gửi câu đang chờ.
  useEffect(() => {
    if (!gateOpen || !user || needsStudyProfile(user)) return;
    setGateOpen(false);
    const q = pending.current;
    pending.current = null;
    if (q) void run(q);
  }, [gateOpen, user, run]);

  function stop() {
    abort.current?.abort();
  }

  /** Nút ✎: cuộc mới. Cuộc cũ vẫn nằm trong sổ; mở lại trang thì cuộc gần nhất (là cuộc mới này, nếu đã hỏi) hiện. */
  function newConversation() {
    if (running) return;
    conv.current = null;
    setTurns([]);
    setLoadError(null);
  }

  // Bền tham chiếu: các lượt bọc `memo` (DocChatThread) nhận nó làm prop.
  const setFeedback = useCallback((index: number, fb: ChatFeedback) => {
    setTurns((ts) => ts.map((t, i) => (i === index ? { ...t, feedback: fb } : t)));
  }, []);

  return { turns, running, loading, loadError, gateOpen, send, stop, newConversation, setFeedback };
}

export type DocumentChat = ReturnType<typeof useDocumentChat>;
