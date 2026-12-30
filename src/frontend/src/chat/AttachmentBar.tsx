// Hàng chip file đính kèm, nằm NGAY TRÊN viên thuốc, ngoài khung (chốt 25/10/2026). File gắn với cả hội thoại chứ
// không với một tin nhắn, nên nó không chui vào trong ô nhập như ảnh đính kèm của ChatGPT — và nhờ vậy cây
// `form > … > textarea` của ChatPage không đổi một nút nào (xem 🚨 ở đó).
//
// Màu viết thẳng (#0056b3, gray-*, amber-*): token `app-*` không vào bản build. Cỡ chữ đặt trên chính từng
// `button`: theme.css gán sẵn 16px cho button, `text-xs` ở thẻ cha không truyền xuống.
import { useState } from "react";
import { AlertTriangle, FileText, Loader2, X } from "lucide-react";
import type { ChatAttachment } from "../lib/api";
import { isProcessing, skippedSummary } from "./attachments";
import type { AttachMessage, UploadingFile } from "./useAttachments";

const CHIP =
  "flex-none max-w-[16rem] h-8 pl-2.5 pr-1 rounded-full bg-white border border-gray-200 flex items-center gap-1.5 text-xs text-gray-600";

function Chip({
  a,
  warnOpen,
  onToggleWarn,
  onOpen,
  onRemove,
}: {
  a: ChatAttachment;
  warnOpen: boolean;
  onToggleWarn: () => void;
  onOpen: () => void;
  onRemove: () => void;
}) {
  const dangDoc = isProcessing(a);
  const hong = a.status === "failed";
  const canhBao = a.status === "ready" ? skippedSummary(a.stats) : null;
  return (
    <div className={`${CHIP} ${hong ? "border-red-200" : ""}`}>
      {dangDoc ? (
        <Loader2 size={14} className="flex-none animate-spin text-gray-400" />
      ) : (
        <FileText size={14} className={`flex-none ${hong ? "text-red-500" : "text-gray-500"}`} />
      )}
      <button
        type="button"
        onClick={onOpen}
        title={`Mở ${a.file_name}`}
        className="min-w-0 truncate text-xs text-gray-700 hover:text-[#0056b3] transition-colors"
      >
        {a.file_name}
      </button>
      <span className="flex-none text-gray-400">· {a.page_count} tr.</span>
      {dangDoc && <span className="flex-none text-gray-400">· Đang đọc…</span>}
      {hong && <span className="flex-none text-red-600">· Lỗi</span>}
      {canhBao && (
        <button
          type="button"
          onClick={onToggleWarn}
          aria-expanded={warnOpen}
          aria-label="Có phần trợ giảng không đọc được"
          title={canhBao}
          className="flex-none w-6 h-6 rounded-full flex items-center justify-center text-xs text-amber-600 hover:bg-amber-50 transition-colors"
        >
          <AlertTriangle size={13} />
        </button>
      )}
      <button
        type="button"
        onClick={onRemove}
        aria-label={`Gỡ ${a.file_name} khỏi hội thoại`}
        title="Gỡ file khỏi hội thoại"
        className="flex-none w-6 h-6 rounded-full flex items-center justify-center text-xs text-gray-400 hover:bg-gray-100 hover:text-gray-600 transition-colors"
      >
        <X size={13} />
      </button>
    </div>
  );
}

export function AttachmentBar({
  files,
  uploading,
  messages,
  slow,
  className,
  onOpen,
  onRemove,
  onDismiss,
}: {
  files: ChatAttachment[];
  uploading: UploadingFile[];
  messages: AttachMessage[];
  slow: boolean;
  // Bề ngang và đệm ngang, cùng số với `<form>` để chip thẳng mép viên thuốc.
  className: string;
  onOpen: (id: string) => void;
  onRemove: (id: string) => void;
  onDismiss: (key: number) => void;
}) {
  // Câu cảnh báo trang bị bỏ đang mở dưới hàng chip. `title` không hiện trên màn cảm ứng, nên chạm ⚠ thì nói ra.
  const [warnFor, setWarnFor] = useState<string | null>(null);
  const warnFile = files.find((a) => a.id === warnFor);
  const warn = warnFile ? skippedSummary(warnFile.stats) : null;
  const failed = files.filter((a) => a.status === "failed" && a.error_message);

  return (
    <div className={`${className} pb-2`}>
      {(files.length > 0 || uploading.length > 0) && (
        // Cuộn ngang khi hẹp thay vì xuống dòng: tối đa 5 file, xuống dòng là đẩy cả vùng lượt lên.
        <div className="flex gap-2 overflow-x-auto pb-0.5">
          {files.map((a) => (
            <Chip
              key={a.id}
              a={a}
              warnOpen={warnFor === a.id}
              onToggleWarn={() => setWarnFor((cu) => (cu === a.id ? null : a.id))}
              onOpen={() => onOpen(a.id)}
              onRemove={() => onRemove(a.id)}
            />
          ))}
          {uploading.map((u) => (
            <div key={u.key} className={`${CHIP} pr-3`}>
              <Loader2 size={14} className="flex-none animate-spin text-gray-400" />
              <span className="min-w-0 truncate text-gray-700">{u.name}</span>
              <span className="flex-none text-gray-400">· Đang tải lên…</span>
            </div>
          ))}
        </div>
      )}
      {warn && (
        <p className="mt-1.5 px-1 text-xs leading-snug text-amber-700 whitespace-pre-line">
          {warnFile?.file_name}: {warn}
        </p>
      )}
      {/* File hỏng ở bước xử lý nền: câu báo nằm ngay đây chứ không chỉ trong `title` của chip — nó nói người
          dùng phải làm gì tiếp (gỡ rồi gửi lại, hay đợi tới mai). */}
      {failed.map((a) => (
        <p key={a.id} className="mt-1.5 px-1 text-xs leading-snug text-red-600">
          {a.file_name}: {a.error_message}
        </p>
      ))}
      {slow && (
        <p className="mt-1.5 px-1 text-xs leading-snug text-gray-500">
          File đang đọc lâu hơn thường lệ. Tải lại trang sau ít phút để xem kết quả.
        </p>
      )}
      {messages.map((m) => (
        <div
          key={m.key}
          role={m.tone === "error" ? "alert" : "status"}
          className={`mt-1.5 pl-1 flex items-start gap-1.5 text-xs leading-snug ${
            m.tone === "error" ? "text-red-600" : "text-gray-500"
          }`}
        >
          <p className="flex-1 min-w-0">{m.text}</p>
          <button
            type="button"
            onClick={() => onDismiss(m.key)}
            aria-label="Đóng thông báo"
            title="Đóng"
            className="flex-none -mt-0.5 w-5 h-5 rounded flex items-center justify-center text-xs text-gray-400 hover:bg-gray-100 hover:text-gray-600 transition-colors"
          >
            <X size={12} />
          </button>
        </div>
      ))}
    </div>
  );
}
