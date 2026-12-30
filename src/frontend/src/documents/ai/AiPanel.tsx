// Panel AI bên phải trang /documents/:id trên màn ≥ 1024px: mockup 1b (màn mở đầu) ghép với hội thoại 1a, ba tab
// Hỏi AI / Ghi chú của tôi / Ôn tập. Hai tab sau chưa làm (người dùng chốt 26/10/2026), hiện màn "Sắp ra mắt".
// Dưới 1024px là MobileAi (2a/2b/2c); phần chung giữa hai bản nằm ở AskParts.
//
// Panel luôn mở trên desktop nên mount = "người dùng đã mở panel": người đăng nhập kích hoạt đọc ngay lúc này
// (`trigger`). Khách chỉ xem cache.
//
// Mép trái kéo được (01/11/2026): panel ≥320px, cột xem tài liệu ≥480px, độ rộng nhớ theo máy, chung cho mọi tài
// liệu (`aiPanelPreference.ts`, mép kéo dùng chung với /chat ở `lib/resizablePanel.tsx`).
import { useEffect, useState } from "react";
import { BookOpenCheck, NotebookPen, SquarePen } from "lucide-react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../../app/components/ui/tabs";
import { IconButton } from "../../profile/IconButton";
import { AskBody, ComingSoon, FollowUpChips, NOTES_SOON, QUIZ_SOON, useAskView } from "./AskParts";
import { ResizeHandle, useResizablePanel } from "../../lib/resizablePanel";
import { AI_PANEL, AI_PANEL_MIN } from "./aiPanelPreference";
import { DocComposer } from "./DocComposer";
import { loginHref, threadSubtitle } from "./docChat";
import type { DocumentAi } from "./useDocumentAi";
import type { DocumentChat } from "./useDocumentChat";

type AiPanelProps = {
  documentId: string;
  description: string | null;
  courseName: string | null;
  fileName: string | null;
  loggedIn: boolean;
  docAi: DocumentAi;
  chat: DocumentChat;
  onJump?: (page: number) => void;
};

/** Nội dung tab Hỏi AI. Hai màn (mở đầu / hội thoại) chung MỘT cây: ô hỏi phải giữ nguyên chỗ (xem DocComposer). */
function AskTab({ documentId, description, courseName, fileName, loggedIn, docAi, chat, onJump }: AiPanelProps) {
  const view = useAskView(docAi, chat, description, loggedIn);
  const { anchored } = view;

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      {anchored && (
        <div className="flex h-14 flex-none items-center gap-2.5 border-b border-gray-200 px-4">
          <span className="flex h-7 w-7 flex-none items-center justify-center rounded-lg bg-[#e8f0fb] text-sm text-[#0056b3]" aria-hidden>
            ✦
          </span>
          <div className="flex min-w-0 flex-col">
            <span className="text-sm font-semibold text-gray-900">Hỏi đáp tài liệu</span>
            <span className="truncate text-xs text-gray-500">{threadSubtitle(docAi.ai?.read.page_count)}</span>
          </div>
          <IconButton
            hint="Cuộc hỏi đáp mới"
            hintSide="bottom"
            hintAlign="end"
            onClick={chat.newConversation}
            disabled={chat.running}
            className="ml-auto h-8 w-8 rounded-md text-gray-500 hover:bg-gray-100 hover:text-gray-700 disabled:opacity-40"
          >
            <SquarePen size={16} />
          </IconButton>
        </div>
      )}

      <div ref={view.scroller} className={`min-h-0 flex-1 overflow-y-auto ${anchored ? "px-4 py-5" : "px-5 py-6"}`}>
        <AskBody view={view} docAi={docAi} chat={chat} courseName={courseName} fileName={fileName} onJump={onJump} />
      </div>

      <div className={`flex flex-none flex-col gap-2.5 px-4 pb-4 pt-3 ${anchored ? "border-t border-gray-200" : ""}`}>
        <FollowUpChips questions={view.followUps} disabled={!view.canAsk || chat.running} onAsk={chat.send} />
        <DocComposer
          state={view.composer}
          anchored={anchored}
          running={chat.running}
          busy={chat.loading}
          onSend={chat.send}
          onStop={chat.stop}
          loginHref={loginHref(documentId)}
          showReason={view.showLockReason}
        />
      </div>
    </div>
  );
}

export function AiPanel(props: AiPanelProps) {
  const { loggedIn, docAi } = props;
  const [tab, setTab] = useState("chat");
  const { trigger } = docAi;
  const panel = useResizablePanel(AI_PANEL);

  useEffect(() => {
    if (loggedIn) trigger();
  }, [loggedIn, trigger]);

  // Không `flex-none`: chỗ không đủ thì panel co trước, cột xem giữ đủ VIEWER_MIN. `minWidth` thắng `width`.
  return (
    <aside
      ref={panel.panelRef}
      id={panel.panelId}
      className="relative flex flex-col border-l border-gray-200 bg-white min-h-0"
      style={{ width: panel.width, minWidth: AI_PANEL_MIN }}
    >
      <ResizeHandle panel={panel} label="Độ rộng panel Hỏi AI" />
      <Tabs value={tab} onValueChange={setTab} className="min-h-0 flex-1 gap-0">
        <div className="flex-none border-b border-gray-200 px-4 py-2.5">
          <TabsList className="w-full bg-gray-100">
            <TabsTrigger value="chat" className="text-sm data-[state=active]:bg-white data-[state=active]:shadow-sm">
              Hỏi AI
            </TabsTrigger>
            <TabsTrigger value="notes" className="text-sm data-[state=active]:bg-white data-[state=active]:shadow-sm">
              Ghi chú của tôi
            </TabsTrigger>
            <TabsTrigger value="quiz" className="text-sm data-[state=active]:bg-white data-[state=active]:shadow-sm">
              Ôn tập
            </TabsTrigger>
          </TabsList>
        </div>
        {/* `forceMount`: rời tab rồi quay lại thì ô hỏi giữ chữ đang gõ và thread giữ chỗ cuộn. */}
        <TabsContent value="chat" forceMount className="flex min-h-0 flex-col data-[state=inactive]:hidden">
          <AskTab {...props} />
        </TabsContent>
        <TabsContent value="notes" className="min-h-0 overflow-y-auto">
          <ComingSoon icon={<NotebookPen size={18} />} {...NOTES_SOON} />
        </TabsContent>
        <TabsContent value="quiz" className="min-h-0 overflow-y-auto">
          <ComingSoon icon={<BookOpenCheck size={18} />} {...QUIZ_SOON} />
        </TabsContent>
      </Tabs>
    </aside>
  );
}
