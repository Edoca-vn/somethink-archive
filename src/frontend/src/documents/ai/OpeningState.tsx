// Màn mở đầu của tab Hỏi AI (mockup 1b): tóm tắt, 3 câu gợi ý, lưới công cụ. `variant="sheet"` là bản trong bottom
// sheet điện thoại (2b): công cụ thành một hàng cuộn ngang.
import { Loader2, RotateCw } from "lucide-react";
import type { SummaryBlock } from "./studyView";

// Chưa làm (người dùng chốt 26/10/2026): hiện để sinh viên biết sắp có, không bấm được.
const TOOLS = [
  { title: "Tạo flashcard", hint: "Thẻ ghi nhớ từ nội dung tài liệu" },
  { title: "Câu hỏi ôn tập", hint: "Trắc nghiệm nhanh theo tài liệu" },
  { title: "Lập lịch ôn", hint: "Theo ngày thi của bạn" },
  { title: "Giải thích thuật ngữ", hint: "Khái niệm khó trong tài liệu" },
];

const SECTION_LABEL = "text-xs font-semibold uppercase tracking-[0.06em] text-gray-500";

function SoonBadge() {
  return (
    <span className="flex-none rounded-full bg-gray-100 px-1.5 py-0.5 text-[10px] font-medium leading-none text-gray-500">
      Sắp có
    </span>
  );
}

export function OpeningState({
  summary,
  questions,
  questionsLoading,
  stalled,
  onReload,
  onAsk,
  askDisabled = false,
  variant = "panel",
}: {
  summary: SummaryBlock;
  questions: string[];
  questionsLoading: boolean;
  stalled: boolean;               // poll đã hết giờ mà việc nền chưa xong
  onReload: () => void;
  onAsk: (q: string) => void;
  askDisabled?: boolean;          // ô hỏi đang khoá (tài liệu đang cập nhật…): câu gợi ý cũng không gửi được
  variant?: "panel" | "sheet";
}) {
  const sheet = variant === "sheet";
  return (
    <div className={`flex flex-col ${sheet ? "gap-[18px]" : "gap-[22px]"}`}>
      <section className="flex flex-col gap-1.5">
        <h2 className={`${sheet ? "text-lg" : "text-xl"} font-semibold tracking-[-0.01em] text-gray-900`}>
          Tài liệu này nói về gì?
        </h2>
        {summary.kind === "text" && (
          <>
            <p className="text-sm leading-[1.6] text-[#3a3a46] whitespace-pre-line break-words">{summary.text}</p>
            <p className="text-xs text-gray-500">{summary.caption}</p>
          </>
        )}
        {summary.kind === "loading" && (
          <>
            <div className="flex flex-col gap-2 py-1" aria-hidden>
              <div className="h-3.5 w-full rounded bg-gray-100 animate-pulse" />
              <div className="h-3.5 w-11/12 rounded bg-gray-100 animate-pulse" />
              <div className="h-3.5 w-2/3 rounded bg-gray-100 animate-pulse" />
            </div>
            {summary.caption && (
              <p className="flex items-center gap-1.5 text-xs text-gray-500">
                {!stalled && <Loader2 size={12} className="animate-spin" />}
                {stalled ? "Việc đọc đang lâu hơn thường lệ." : summary.caption}
                {stalled && (
                  <button
                    type="button"
                    onClick={onReload}
                    className="inline-flex items-center gap-1 text-xs font-medium text-[#0056b3] hover:underline"
                  >
                    <RotateCw size={11} />
                    Tải lại
                  </button>
                )}
              </p>
            )}
          </>
        )}
        {summary.kind === "message" && <p className="text-sm leading-[1.6] text-gray-500">{summary.text}</p>}
      </section>

      {(questions.length > 0 || questionsLoading) && (
        <section className="flex flex-col gap-2">
          <h3 className={SECTION_LABEL}>Gợi ý câu hỏi</h3>
          <div className="flex flex-col overflow-hidden rounded-lg border border-gray-200 divide-y divide-gray-200">
            {questions.length > 0
              ? questions.map((q) => (
                  <button
                    key={q}
                    type="button"
                    onClick={() => onAsk(q)}
                    disabled={askDisabled}
                    // Sheet: hàng cao tối thiểu 48px như mockup 2b, đủ một chạm ngón tay.
                    className={`flex items-center justify-between gap-3 px-3.5 py-[11px] text-left text-sm font-normal ${sheet ? "min-h-12" : ""} text-gray-800 transition-colors hover:bg-[#f6f7f9] disabled:cursor-not-allowed disabled:opacity-60 disabled:hover:bg-transparent`}
                  >
                    <span className="min-w-0">{q}</span>
                    <span className="flex-none text-gray-400" aria-hidden>→</span>
                  </button>
                ))
              : [0, 1, 2].map((i) => (
                  <div key={i} className="px-3.5 py-[15px]" aria-hidden>
                    <div className={`h-3 rounded bg-gray-100 animate-pulse ${i === 1 ? "w-3/4" : "w-5/6"}`} />
                  </div>
                ))}
          </div>
        </section>
      )}

      <section className="flex flex-col gap-2">
        <div className="flex items-center gap-2">
          <h3 className={SECTION_LABEL}>Công cụ</h3>
          <SoonBadge />
        </div>
        <div className={sheet ? "-mx-4 flex gap-2 overflow-x-auto px-4 pb-1" : "grid grid-cols-2 gap-2"}>
          {TOOLS.map((t) => (
            <div
              key={t.title}
              aria-disabled
              className={`flex cursor-default flex-col gap-1 rounded-lg border border-gray-200 p-3 ${sheet ? "w-[140px] flex-none" : ""}`}
            >
              <span className="text-sm font-semibold text-gray-800">{t.title}</span>
              <span className="text-xs text-gray-500">{t.hint}</span>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
