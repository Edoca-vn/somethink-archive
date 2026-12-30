// Phần chung của tab Hỏi AI giữa panel desktop (AiPanel, mockup 1b/1a) và lớp phủ điện thoại (MobileAi, 2b/2c):
// trạng thái suy ra từ hai hook cấp trang, thân khung cuộn, chip hỏi tiếp, màn "Sắp ra mắt" của hai tab chưa làm.
import { useEffect, useRef, type ReactNode } from "react";
import { Loader2 } from "lucide-react";
import { DocChatThread } from "./DocChatThread";
import { OpeningState } from "./OpeningState";
import { remainingSuggestions } from "./docChat";
import { composerState, suggestionsView, summaryBlock, type ComposerState, type SummaryBlock } from "./studyView";
import type { DocumentAi } from "./useDocumentAi";
import type { DocumentChat } from "./useDocumentChat";

const LOAD_FAILED: SummaryBlock = { kind: "message", text: "Không tải được phần AI của tài liệu này." };
const LOAD_FAILED_LOCK: ComposerState = { kind: "locked", reason: "Không tải được phần AI, mời tải lại trang." };

export const NOTES_SOON = {
  title: "Ghi chú của tôi",
  text: "Ghi chú riêng của bạn cho tài liệu này, chỉ mình bạn thấy.",
};
export const QUIZ_SOON = {
  title: "Ôn tập",
  text: "Câu hỏi ôn tập và flashcard sinh từ chính tài liệu này.",
};

export function useAskView(docAi: DocumentAi, chat: DocumentChat, description: string | null, loggedIn: boolean) {
  const { ai, loadFailed } = docAi;
  const anchored = chat.turns.length > 0;
  const failedNoData = loadFailed && !ai;
  const summary = failedNoData ? LOAD_FAILED : summaryBlock(ai, description, loggedIn);
  const suggestions = suggestionsView(ai, loggedIn);
  const composer = failedNoData && loggedIn ? LOAD_FAILED_LOCK : composerState(ai, loggedIn);
  const canAsk = composer.kind !== "locked";
  // Hiện cả lúc đang chạy (mờ đi): ẩn rồi hiện lại là ô đáy đổi cao, khung lượt co lại và đẩy câu vừa hỏi khuất đáy.
  const followUps = anchored ? remainingSuggestions(suggestions.questions, chat.turns) : [];

  // Như ChatPage: xuống đáy khi có lượt mới (cả lúc mở lại cuộc cũ) và khi lượt chạy xong, KHÔNG bám theo chữ đang
  // stream: trôi theo từng mẩu là kéo mất chỗ người dùng đang đọc. Chưa có lượt (vừa bấm ✎) thì màn mở đầu đọc từ
  // đầu: sheet điện thoại thấp hơn màn mở đầu, xuống đáy là tiêu đề tóm tắt khuất sau hàng tab.
  const scroller = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    const el = scroller.current;
    if (el) el.scrollTop = chat.turns.length ? el.scrollHeight : 0;
  }, [chat.turns.length, chat.running]);

  return {
    anchored,
    summary,
    suggestions,
    composer,
    canAsk,
    followUps,
    scroller,
    // Màn mở đầu mà khối tóm tắt đã nói lý do khoá (đang đọc, link, lỗi…) thì ô hỏi không lặp lại câu đó.
    showLockReason: anchored || summary.kind === "text",
  };
}

export type AskView = ReturnType<typeof useAskView>;

/** Thân khung cuộn của tab Hỏi AI: đang mở cuộc cũ / các lượt / màn mở đầu. */
export function AskBody({
  view,
  docAi,
  chat,
  courseName,
  fileName,
  onJump,
  variant = "panel",
}: {
  view: AskView;
  docAi: DocumentAi;
  chat: DocumentChat;
  courseName: string | null;
  fileName: string | null;
  onJump?: (page: number) => void;
  variant?: "panel" | "sheet";
}) {
  return (
    <>
      {chat.loading ? (
        <p className="flex items-center gap-1.5 py-8 text-xs text-gray-400">
          <Loader2 size={13} className="animate-spin" />
          Đang mở cuộc hỏi đáp trước…
        </p>
      ) : view.anchored ? (
        <DocChatThread
          turns={chat.turns}
          running={chat.running}
          courseName={courseName}
          fileName={fileName}
          onJump={onJump}
          onFeedback={chat.setFeedback}
        />
      ) : (
        <OpeningState
          summary={view.summary}
          questions={view.suggestions.questions}
          questionsLoading={view.suggestions.loading}
          stalled={docAi.stalled}
          onReload={docAi.reload}
          onAsk={(q) => { if (view.canAsk) chat.send(q); }}
          askDisabled={!view.canAsk}
          variant={variant}
        />
      )}
      {chat.loadError && <p className="mt-3 text-xs text-red-600">{chat.loadError}</p>}
    </>
  );
}

/** Các câu gợi ý chưa hỏi, đặt trên ô hỏi của màn hội thoại. Desktop xuống dòng; điện thoại một hàng cuộn ngang
 *  (2c) để ô đáy không cao thêm trên màn hẹp. */
export function FollowUpChips({
  questions,
  disabled,
  onAsk,
  variant = "wrap",
}: {
  questions: string[];
  disabled: boolean;
  onAsk: (q: string) => void;
  variant?: "wrap" | "scroll";
}) {
  if (questions.length === 0) return null;
  const scroll = variant === "scroll";
  return (
    <div className={scroll ? "-mx-4 flex gap-1.5 overflow-x-auto px-4" : "flex flex-wrap gap-1.5"}>
      {questions.map((q) => (
        <button
          key={q}
          type="button"
          onClick={() => onAsk(q)}
          disabled={disabled}
          title={q}
          className={`truncate border border-gray-200 font-medium text-gray-700 transition-colors hover:bg-gray-50 disabled:opacity-50 ${
            scroll
              ? "h-8 max-w-[75%] flex-none rounded-full px-3 text-[13px]"
              : "max-w-full rounded-md px-2 py-0.5 text-xs"
          }`}
        >
          {q}
        </button>
      ))}
    </div>
  );
}

export function ComingSoon({ icon, title, text }: { icon: ReactNode; title: string; text: string }) {
  return (
    <div className="flex flex-col items-center gap-2 px-10 py-16 text-center">
      <span className="flex h-10 w-10 items-center justify-center rounded-full bg-[#e8f0fb] text-[#0056b3]">{icon}</span>
      <p className="text-sm font-semibold text-gray-800">{title}</p>
      <p className="text-xs leading-relaxed text-gray-500">{text}</p>
      <span className="mt-1 rounded-full bg-gray-100 px-2 py-0.5 text-[11px] font-medium text-gray-500">Sắp ra mắt</span>
    </div>
  );
}
