// Ô hỏi của tab Hỏi AI, dùng cho cả màn mở đầu lẫn màn hội thoại. Hai dáng:
//   · `panel` (desktop 1b/1a): hộp `rounded-xl` + nút chữ "Gửi"; màn hội thoại thêm dòng nhắc phím.
//   · `pill` (điện thoại 2b/2c): viên thuốc cao 48px + nút tròn ↑ 40px, như ô nhập của /chat.
//
// 🚨 MỘT cây DOM cho cả hai màn, chỉ đổi className và placeholder (cùng lý do với ChatPage.tsx, khối chú thích trên
// `<main>`): dựng lại `<textarea>` giữa chừng là mất focus và đá vỡ trạng thái ghép chữ của bộ gõ tiếng Việt. Phần
// tử chỉ có ở một màn bật/tắt bằng `{cond && …}` để các em kề phía sau giữ nguyên vị trí. Trên điện thoại sheet 2b
// kéo lên thành 2c ngay lúc gửi, nên luật này giữ cả chữ đang gõ lẫn bàn phím đang mở qua lúc đổi màn.
import { useEffect, useRef, useState } from "react";
import { ArrowUp, Lock, LogIn, Square } from "lucide-react";
import type { ComposerState } from "./studyView";

const MAX_HEIGHT_PX = 160;

export function DocComposer({
  state,
  anchored,
  running,
  busy,
  onSend,
  onStop,
  loginHref,
  showReason = true,
  variant = "panel",
}: {
  state: ComposerState;
  anchored: boolean;            // đang ở màn hội thoại
  running: boolean;             // lượt đang stream ⇒ nút Gửi thành Dừng
  busy: boolean;                // đang nạp cuộc cũ: chưa cho gửi, kẻo lượt đầu đẻ ra cuộc thứ hai
  onSend: (q: string) => boolean;
  onStop: () => void;
  loginHref: string;
  // Màn mở đầu mà khối tóm tắt đã nói lý do (đang đọc, link, lỗi…) thì không lặp lại câu đó trên ô hỏi.
  showReason?: boolean;
  variant?: "panel" | "pill";
}) {
  const [text, setText] = useState("");
  const ref = useRef<HTMLTextAreaElement | null>(null);
  const pill = variant === "pill";

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, MAX_HEIGHT_PX)}px`;
    el.style.overflowY = el.scrollHeight > MAX_HEIGHT_PX ? "auto" : "hidden";
  }, [text, anchored]);

  if (state.kind === "guest") {
    return (
      <a
        href={loginHref}
        className={`flex items-center justify-center gap-1.5 font-medium text-white bg-[#0056b3] transition-colors hover:bg-[#004494] ${
          pill ? "h-12 rounded-full text-[15px]" : "h-11 rounded-xl text-sm"
        }`}
      >
        {pill && <LogIn size={16} />}
        Đăng nhập để hỏi AI
      </a>
    );
  }

  const locked = state.kind === "locked";
  const disabled = locked || busy || running;
  const submit = () => {
    if (disabled) return;
    if (onSend(text)) setText("");
  };

  const placeholder = anchored
    ? (pill ? "Hỏi tiếp…" : "Hỏi bất cứ điều gì về tài liệu…")
    : "Hỏi về tài liệu này…";
  const box = pill
    ? "rounded-[24px] py-1 pr-1 pl-4 flex items-end gap-2 bg-white"
    : anchored
      ? "rounded-xl px-3 py-2.5 flex flex-col gap-2 bg-[#fafafa]"
      : "rounded-xl py-1.5 pr-1.5 pl-3.5 flex items-center gap-2 bg-white shadow-[0_1px_2px_rgba(0,0,0,0.04)]";
  const round = "w-10 h-10 rounded-full flex items-center justify-center text-white bg-[#0056b3] transition-colors hover:bg-[#004494]";

  return (
    <div>
      {locked && showReason && (
        <p className="mb-2 flex items-start gap-1.5 text-xs text-gray-500">
          <Lock size={12} className="flex-none mt-0.5" />
          <span>{state.reason}</span>
        </p>
      )}
      <div
        className={`border border-gray-200 transition-colors focus-within:border-[#0056b3] ${box} ${locked ? "opacity-60" : ""}`}
      >
        <textarea
          ref={ref}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            // `isComposing`: Enter của bộ gõ đang chốt một chữ có dấu, không phải Enter để gửi.
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              submit();
            }
          }}
          rows={1}
          maxLength={1000}
          disabled={locked}
          placeholder={placeholder}
          // Điện thoại: 15px như mockup; máy cảm ứng còn bị theme.css nâng lên 16px để Safari iOS không phóng to.
          className={`block w-full resize-none bg-transparent leading-6 text-gray-800 placeholder-gray-400 focus:outline-none disabled:cursor-not-allowed ${
            pill ? "flex-1 min-w-0 py-2 text-[15px]" : anchored ? "text-sm" : "flex-1 min-w-0 py-1 text-sm"
          }`}
        />
        <div className={anchored && !pill ? "flex items-center justify-between gap-2" : "flex-none"}>
          {anchored && !pill && <span className="text-xs text-gray-400">Enter để gửi · Shift+Enter xuống dòng</span>}
          {running ? (
            pill ? (
              <button key="stop" type="button" onClick={onStop} aria-label="Dừng" title="Dừng" className={round}>
                <Square size={14} fill="currentColor" />
              </button>
            ) : (
              <button
                type="button"
                onClick={onStop}
                className="h-8 px-3 rounded-md text-sm font-medium border border-gray-300 text-gray-700 bg-white hover:bg-gray-50 transition-colors"
              >
                Dừng
              </button>
            )
          ) : pill ? (
            <button
              key="send"
              type="button"
              onClick={submit}
              disabled={disabled || !text.trim()}
              aria-label="Gửi"
              title="Gửi"
              className={`${round} disabled:opacity-40 disabled:hover:bg-[#0056b3]`}
            >
              <ArrowUp size={20} strokeWidth={2.25} />
            </button>
          ) : (
            <button
              type="button"
              onClick={submit}
              disabled={disabled || !text.trim()}
              className="h-8 px-3 rounded-md text-sm font-medium text-white bg-[#0056b3] transition-colors hover:bg-[#004494] disabled:opacity-40 disabled:hover:bg-[#0056b3]"
            >
              Gửi
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
