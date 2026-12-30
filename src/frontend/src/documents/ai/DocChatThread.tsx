// Các lượt hỏi đáp của panel Hỏi AI (mockup 1a). Chip `[^n]` thành chip trang "tr. a–b"; bấm thì khung xem bên trái
// nhảy tới trang đó (nếu khung xem nhảy được).
import { memo, useMemo, useState } from "react";
import { Check, Copy, Loader2 } from "lucide-react";
import type { ChatFeedback, DocumentExcerpt } from "../../lib/api";
import { RichText } from "../../lib/math";
import { AnswerText } from "../../chat/AnswerText";
import { FeedbackButtons } from "../../chat/FeedbackButtons";
import { boNguCanh } from "../../chat/chunkText";
import { pageLabel } from "../../chat/attachments";
import { IconButton } from "../../profile/IconButton";
import { citeLabels, citePage, copyText, waitingLine, type DocTurn } from "./docChat";

// Mỗi mục trỏ về một tầng của đường ống, như checklist của /chat: nội dung (model đọc sai) · trích dẫn (số trang) ·
// lạc đề · chọn đoạn (ngưỡng `ATTACH_MIN_SIM` bỏ sót phần liên quan) · trình bày.
const DOC_REASONS = [
  "Sai so với tài liệu",
  "Trích sai trang",
  "Không đúng câu hỏi",
  "Bỏ sót phần có trong tài liệu",
  "Trình bày khó đọc",
];

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <IconButton
      hint={copied ? "Đã sao chép" : "Sao chép"}
      onClick={() => {
        void navigator.clipboard?.writeText(text).then(() => {
          setCopied(true);
          window.setTimeout(() => setCopied(false), 1500);
        });
      }}
      className="w-[26px] h-[26px] rounded text-gray-400 hover:bg-gray-100 hover:text-gray-600"
    >
      {copied ? <Check size={14} /> : <Copy size={14} />}
    </IconButton>
  );
}

/** Bỏ dòng ngữ cảnh `[…]` đầu đoạn (khoá chỉ mục cho embedding, không phải nội dung). Chunk kho mở dòng đó bằng tên
 *  môn (`chunking._context_prefix`), chunk bản đọc bằng tên file (`attachment_chunking`, tên trống thì "Tài liệu" như
 *  `document_reader`): thử cả hai, tên nào khớp thì bóc. */
function stripPrefix(content: string, courseName: string | null, fileName: string | null): string {
  return boNguCanh(boNguCanh(content, courseName ?? undefined), fileName || "Tài liệu");
}

/** Đoạn của lượt hạ cấp (hết hạn mức): chính các đoạn là thứ lượt đó giao. */
function ExcerptCard({ excerpt, courseName, fileName, onJump }: {
  excerpt: DocumentExcerpt;
  courseName: string | null;
  fileName: string | null;
  onJump?: (page: number) => void;
}) {
  const label = pageLabel(excerpt.page_from, excerpt.page_to);
  const chip = "rounded px-1.5 text-xs font-medium leading-[1.5] text-[#0056b3] bg-[#e8f0fb]";
  return (
    <div className="rounded-lg border border-gray-200 p-3">
      {(label || excerpt.heading_path) && (
        <div className="flex items-center gap-2 min-w-0">
          {label && (onJump && excerpt.page_from != null ? (
            <button
              type="button"
              onClick={() => onJump(excerpt.page_from!)}
              className={`${chip} flex-none transition-colors hover:brightness-95`}
            >
              {label}
            </button>
          ) : (
            <span className={`${chip} flex-none`}>{label}</span>
          ))}
          {excerpt.heading_path && <span className="truncate text-xs text-gray-500">{excerpt.heading_path}</span>}
        </div>
      )}
      {excerpt.content && (
        <div className="mt-1.5 max-h-[9.5rem] overflow-auto overscroll-contain text-[13px] leading-relaxed text-gray-700">
          <RichText text={stripPrefix(excerpt.content, courseName, fileName)} />
        </div>
      )}
    </div>
  );
}

/** Một lượt. Bọc `memo`: chỉ lượt cuối đổi trong lúc stream, các lượt trên (đầy KaTeX) đứng yên. */
const TurnView = memo(function TurnView({
  turn,
  index,
  live,
  courseName,
  fileName,
  onJump,
  onFeedback,
}: {
  turn: DocTurn;
  index: number;
  live: boolean;                    // lượt cuối, đang stream
  courseName: string | null;
  fileName: string | null;
  onJump?: (page: number) => void;
  onFeedback: (index: number, fb: ChatFeedback) => void;
}) {
  const t = turn;
  const labels = useMemo(() => citeLabels(t.excerpts), [t.excerpts]);
  const waiting = live && !t.answer && t.mode !== "list" && t.retryDelay == null && !t.error;
  const canRate = t.done && !!t.answerId && !!t.answer;

  return (
    <div className="flex flex-col gap-2.5">
      <div className="self-end max-w-[85%] rounded-[14px_14px_4px_14px] bg-gray-100 px-3.5 py-2.5 text-sm leading-[1.55] text-gray-800 whitespace-pre-wrap break-words">
        {t.query}
      </div>

      {t.mode === "list" && (
        <div className="flex flex-col gap-2">
          {t.notice && (
            <p className="rounded px-3 py-2 text-xs leading-relaxed text-[#b45309] bg-[#fffbeb]">{t.notice}</p>
          )}
          {t.excerpts.map((e) => (
            <ExcerptCard key={e.n} excerpt={e} courseName={courseName} fileName={fileName} onJump={onJump} />
          ))}
          {t.done && t.excerpts.length === 0 && (
            <p className="text-xs text-gray-500">Không tìm thấy đoạn nào khớp câu hỏi.</p>
          )}
        </div>
      )}

      {waiting && (
        <p className="flex items-center gap-2 text-[13px] text-gray-500">
          <span className="h-1.5 w-1.5 flex-none rounded-full bg-[#0056b3] animate-pulse" />
          {waitingLine(t)}
        </p>
      )}
      {t.retryDelay != null && (
        <p className="flex items-center gap-1.5 text-xs text-gray-500">
          <Loader2 size={13} className="animate-spin" />
          AI đang quá tải, thử lại sau {t.retryDelay}s…
        </p>
      )}

      {t.answer && (
        <AnswerText
          text={t.answer}
          pageCites={labels}
          onCite={onJump ? (n) => { const p = citePage(t.excerpts, n); if (p != null) onJump(p); } : undefined}
        />
      )}

      {t.finishReason === "MAX_TOKENS" && (
        <p className="text-xs text-[#b45309]">
          Câu trả lời bị cắt vì chạm giới hạn độ dài. Hỏi lại một ý nhỏ hơn để xem tiếp.
        </p>
      )}
      {t.interrupted && <p className="text-xs text-gray-400">Đã dừng. Phần đã sinh vẫn tính vào hạn mức.</p>}
      {t.error && <p className="text-xs text-red-600">{t.error}</p>}

      {canRate && (
        <FeedbackButtons
          answerId={t.answerId!}
          daCham={t.feedback}
          onCham={(fb) => onFeedback(index, fb)}
          reasons={DOC_REASONS}
          before={<CopyButton text={copyText(t.answer, t.excerpts)} />}
        />
      )}
    </div>
  );
});

export function DocChatThread({
  turns,
  running,
  courseName,
  fileName,
  onJump,
  onFeedback,
}: {
  turns: DocTurn[];
  running: boolean;
  courseName: string | null;
  fileName: string | null;
  onJump?: (page: number) => void;
  onFeedback: (index: number, fb: ChatFeedback) => void;
}) {
  return (
    <div className="flex flex-col gap-[18px]">
      {turns.map((t, i) => (
        <TurnView
          key={i}
          turn={t}
          index={i}
          live={running && i === turns.length - 1}
          courseName={courseName}
          fileName={fileName}
          onJump={onJump}
          onFeedback={onFeedback}
        />
      ))}
    </div>
  );
}
