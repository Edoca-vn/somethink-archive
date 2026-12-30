// Hỏi AI trên /documents/:id dưới 1024px, theo mockup 2a → 2b → 2c:
//   · 2a: nút nổi "✦ Hỏi AI" trên khung xem. Vào trang chỉ GET; bấm nút lần đầu mới kích hoạt đọc (`trigger`).
//   · 2b: bottom sheet 76dvh, nền mờ, thanh kéo (vuốt xuống để đóng), ba tab, màn mở đầu bản `sheet`.
//   · 2c: gửi câu hỏi thì sheet kéo lên toàn màn hình, tài liệu thu thành một dải nhỏ. ⌄ thu về khung xem, giữ cuộc;
//         ✎ mở cuộc mới và lùi về 2b. Bấm chip trang thì thu về khung xem và nhảy tới trang đó.
// Có cuộc dở (mở lại trang, hoặc vừa thu về) thì nút nổi mở thẳng 2c: màn nào là do có lượt hay chưa, không lưu riêng.
//
// 🚨 2b và 2c là MỘT khung, đổi bằng className. Ô hỏi phải giữ nguyên chỗ trong cây lúc sheet kéo lên (xem
// DocComposer): người dùng vừa bấm gửi bằng bàn phím đang mở. Khung cũng mount sẵn từ đầu và chỉ ẩn bằng
// `invisible` + trượt xuống chứ không bỏ khỏi cây: đóng rồi mở lại vẫn còn chữ đang gõ và chỗ đang cuộn.
//
// Lớp phủ tự viết (không dùng vaul), như ngăn kéo của ChatPage. z-40: trên nút nổi (z-30) và menu ⋯ (z-30), dưới
// StudyProfileGate (z-[60]) vì thẻ đó mở ra từ chính ô hỏi ở đây.
import { useCallback, useEffect, useRef, useState } from "react";
import { BookOpenCheck, ChevronDown, FileText, NotebookPen, SquarePen } from "lucide-react";
import { Tabs, TabsList, TabsTrigger } from "../../app/components/ui/tabs";
import { IconButton } from "../../profile/IconButton";
import { AskBody, ComingSoon, FollowUpChips, NOTES_SOON, QUIZ_SOON, useAskView } from "./AskParts";
import { DocComposer } from "./DocComposer";
import { loginHref } from "./docChat";
import { SHEET_CLOSE_DRAG_PX, stripLine } from "./mobileView";
import type { DocumentAi } from "./useDocumentAi";
import type { DocumentChat } from "./useDocumentChat";

const TAB = "text-sm data-[state=active]:bg-white data-[state=active]:shadow-sm";

export function MobileAi({
  documentId,
  description,
  courseName,
  fileName,
  title,
  thumbUrl,
  pageCount,
  loggedIn,
  docAi,
  chat,
  onJump,
}: {
  documentId: string;
  description: string | null;
  courseName: string | null;
  fileName: string | null;
  title: string;                 // tên hiện trên dải tài liệu thu gọn (2c)
  thumbUrl: string | null;       // ảnh trang đầu (PDF) hoặc chính ảnh; null thì vẽ icon
  pageCount: number | null;
  loggedIn: boolean;
  docAi: DocumentAi;
  chat: DocumentChat;
  onJump?: (page: number) => void;
}) {
  const view = useAskView(docAi, chat, description, loggedIn);
  const [open, setOpen] = useState(false);
  const [tab, setTab] = useState("chat");
  // Khoảng đã vuốt thanh kéo xuống (px). Khác 0 thì sheet đi theo ngón tay, tắt chuyển động.
  const [dragY, setDragY] = useState(0);
  const dragFrom = useRef<number | null>(null);
  const full = view.anchored;
  const shownTab = full ? "chat" : tab;
  const { trigger } = docAi;

  const openAi = () => {
    if (loggedIn) trigger();
    setOpen(true);
  };
  const close = () => setOpen(false);

  // Bền tham chiếu: các lượt bọc `memo` (DocChatThread) nhận nó làm prop, hàm mới mỗi lần vẽ là cả thread vẽ lại
  // theo từng mẩu stream.
  const jumpAndClose = useCallback((page: number) => {
    setOpen(false);
    onJump?.(page);
  }, [onJump]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  const endDrag = (dy: number) => {
    dragFrom.current = null;
    setDragY(0);
    if (dy > SHEET_CLOSE_DRAG_PX) close();
  };

  return (
    <>
      {!open && (
        <button
          type="button"
          onClick={openAi}
          className="fixed right-4 bottom-[calc(40px+env(safe-area-inset-bottom))] z-30 flex h-[52px] items-center gap-2 rounded-full bg-[#0056b3] pl-4 pr-5 text-[15px] font-medium text-white shadow-[0_8px_24px_rgba(0,0,0,0.25)] transition-colors hover:bg-[#004494]"
        >
          <span className="text-[#8fb8ef]" aria-hidden>✦</span>
          Hỏi AI
        </button>
      )}

      <div className={`fixed inset-0 z-40 ${open ? "" : "pointer-events-none"}`}>
        {/* Nền mờ của 2b; 2c phủ kín nên không cần. */}
        {!full && (
          <div
            aria-hidden
            onClick={close}
            className={`absolute inset-0 bg-black/45 transition-opacity duration-200 motion-reduce:transition-none ${
              open ? "opacity-100" : "opacity-0"
            }`}
          />
        )}
        <section
          role="dialog"
          aria-modal={open}
          aria-label="Hỏi AI"
          style={dragY ? { transform: `translateY(${dragY}px)` } : undefined}
          // `top` đổi giữa 24dvh (sheet) và 0 (toàn màn) chính là cú "kéo lên" lúc gửi câu đầu.
          className={`absolute inset-x-0 bottom-0 flex flex-col bg-white ${
            dragY ? "" : "transition-[top,translate,transform,border-radius,visibility] duration-200 ease-out motion-reduce:transition-none"
          } ${
            full
              ? "top-0 rounded-none"
              : "top-[24vh] supports-[height:100dvh]:top-[24dvh] rounded-t-[20px] shadow-[0_-8px_30px_rgba(0,0,0,0.2)]"
          } ${open ? "visible translate-y-0" : "invisible translate-y-full"}`}
        >
          {!full && (
            // Thanh kéo: cả dải cao 24px nhận vuốt (cái gạch 36px quá nhỏ cho ngón tay).
            <div
              onPointerDown={(e) => {
                dragFrom.current = e.clientY;
                e.currentTarget.setPointerCapture(e.pointerId);
              }}
              onPointerMove={(e) => {
                if (dragFrom.current != null) setDragY(Math.max(0, e.clientY - dragFrom.current));
              }}
              onPointerUp={(e) => {
                if (dragFrom.current != null) endDrag(e.clientY - dragFrom.current);
              }}
              onPointerCancel={() => endDrag(0)}
              className="flex h-6 flex-none cursor-grab touch-none items-center justify-center"
            >
              <span className="h-[5px] w-9 rounded-full bg-[#d4d4d8]" />
            </div>
          )}
          {!full && (
            <div className="flex-none px-4 pb-3 pt-1">
              <Tabs value={tab} onValueChange={setTab}>
                <TabsList className="w-full bg-gray-100">
                  <TabsTrigger value="chat" className={TAB}>Hỏi AI</TabsTrigger>
                  <TabsTrigger value="notes" className={TAB}>Ghi chú</TabsTrigger>
                  <TabsTrigger value="quiz" className={TAB}>Ôn tập</TabsTrigger>
                </TabsList>
              </Tabs>
            </div>
          )}
          {full && (
            <div className="flex h-[52px] flex-none items-center gap-1.5 border-b border-gray-200 px-2">
              <IconButton
                hint="Thu về tài liệu"
                hintSide="bottom"
                hintAlign="start"
                onClick={close}
                className="h-11 w-11 rounded-md text-gray-700 hover:bg-gray-100"
              >
                <ChevronDown size={22} />
              </IconButton>
              <h2 className="flex-1 text-center text-base font-semibold text-gray-900">Hỏi AI</h2>
              <IconButton
                hint="Cuộc hỏi đáp mới"
                hintSide="bottom"
                hintAlign="end"
                onClick={chat.newConversation}
                disabled={chat.running}
                className="h-11 w-11 rounded-md text-gray-700 hover:bg-gray-100 disabled:opacity-40"
              >
                <SquarePen size={19} />
              </IconButton>
            </div>
          )}
          {full && (
            // Dải tài liệu thu gọn: vẫn biết đang hỏi về tài liệu nào; chạm để thu về khung xem.
            <button
              type="button"
              onClick={close}
              className="mx-4 mt-2.5 flex h-14 flex-none items-center gap-2.5 rounded-lg border border-gray-200 bg-gray-50 px-2.5 text-left transition-colors hover:bg-gray-100"
            >
              <span className="flex h-10 w-[30px] flex-none items-center justify-center overflow-hidden rounded-[3px] border border-gray-200 bg-white">
                {thumbUrl ? (
                  <img src={thumbUrl} alt="" className="h-full w-full object-cover object-top" />
                ) : (
                  <FileText size={16} className="text-gray-400" />
                )}
              </span>
              <span className="flex min-w-0 flex-1 flex-col">
                <span className="truncate text-[13px] font-medium text-gray-900">{title}</span>
                <span className="text-xs font-normal text-gray-500">{stripLine(pageCount)}</span>
              </span>
            </button>
          )}

          <div ref={view.scroller} className={`min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 ${full ? "py-[18px]" : "pb-4 pt-1"}`}>
            {shownTab === "chat" ? (
              <AskBody
                view={view}
                docAi={docAi}
                chat={chat}
                courseName={courseName}
                fileName={fileName}
                onJump={onJump ? jumpAndClose : undefined}
                variant="sheet"
              />
            ) : shownTab === "notes" ? (
              <ComingSoon icon={<NotebookPen size={18} />} {...NOTES_SOON} />
            ) : (
              <ComingSoon icon={<BookOpenCheck size={18} />} {...QUIZ_SOON} />
            )}
          </div>

          {/* Hai tab chưa làm không có ô hỏi; ẩn bằng class để ô hỏi không rời cây (🚨 ở đầu file). */}
          <div
            className={`flex flex-none flex-col gap-2.5 px-4 pt-2.5 pb-[calc(16px+env(safe-area-inset-bottom))] ${
              full ? "" : "border-t border-gray-200"
            } ${shownTab === "chat" ? "" : "hidden"}`}
          >
            <FollowUpChips
              questions={view.followUps}
              disabled={!view.canAsk || chat.running}
              onAsk={chat.send}
              variant="scroll"
            />
            <DocComposer
              state={view.composer}
              anchored={full}
              running={chat.running}
              busy={chat.loading}
              onSend={chat.send}
              onStop={chat.stop}
              loginHref={loginHref(documentId)}
              showReason={view.showLockReason}
              variant="pill"
            />
          </div>
        </section>
      </div>
    </>
  );
}
