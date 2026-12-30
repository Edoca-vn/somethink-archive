// Khung soạn thư kháng nghị (Đợt 14) — kiểu Gmail, người đóng góp TỰ viết lá thư của mình.
//
// Chốt với người dùng 13/09/2026:
//   · Không có nút to làm hộ mọi thứ. Thư có "Người nhận" và "Tiêu đề" như một lá đơn thật: vừa trân
//     trọng, vừa bắt người kiện tự nói ra chỗ sai thay vì đẩy việc lập luận cho hệ thống và admin.
//   · Người nhận: chip CỐ ĐỊNH "ADMIN Somethink". Không có ô chọn người nhận — API cũng không có trường đó.
//   · Tiêu đề bắt buộc (≤ 150 ký tự), nội dung tối thiểu 50 ký tự. Không đính kèm tệp.
//   · Chip tài liệu cố định ở cuối thư, tô xanh (chữ, viền, nền nhạt): không xoá được, bấm thì mở tệp
//     đã nộp.
//   · Máy tính: neo góc dưới phải, người viết vẫn đọc được lý do và nhãn trên thẻ phía sau — đó là cái
//     lợi thật của kiểu Gmail so với một hộp thoại giữa màn hình. Điện thoại: phủ toàn màn hình, nút Gửi
//     lên thanh trên, và một dòng thu gọn nhắc lại quyết định vì thẻ đã bị che.
//   · ✕ giữ nháp trên trình duyệt; icon thùng rác ("Bỏ nháp") mới xoá. Gửi rồi thì không sửa được.
//
// Tỉ lệ bám khung soạn thư của Gmail: thanh tiêu đề và hai hàng Người nhận / Tiêu đề cao 40px, vạch kẻ
// thụt vào đúng lề chữ, "Tiêu đề" là placeholder ngay trong ô (không có cột nhãn), chân khung chỉ còn nút
// Gửi và icon.
//
// 🚨 theme.css đặt sẵn 16px cho `label`/`button`/`input` ở lớp base: cỡ chữ PHẢI đặt trên chính phần tử
// đó, `text-sm` của thẻ cha không truyền xuống. Từng làm nhãn "Tiêu đề" to hơn chữ quanh nó và gãy thành
// hai dòng.
import { useEffect, useState } from "react";
import { FileText, Loader2, Trash2, X } from "lucide-react";
import { sendAppeal } from "../lib/api";
import type { DongGopCuaToi } from "../lib/api";
import { rewardHeadline } from "./rewardBlock";
import { IconButton } from "./IconButton";
import {
  APPEAL_RECIPIENT, SUBJECT_MAX_CHARS,
  appealProblem, bodyCharsMissing, clearDraft, composerTitle, loadDraft, saveDraft,
} from "./appeal";

const EDU_BLUE = "#0056b3";

// Bóng đổ của khung soạn thư Gmail: khung nổi hẳn lên trang nên không cần viền.
const COMPOSER_SHADOW =
  "0 8px 10px 1px rgba(0,0,0,0.14), 0 3px 14px 2px rgba(0,0,0,0.12), 0 5px 5px -3px rgba(0,0,0,0.2)";

// Chip tài liệu: cùng màu xanh của trang, viền và nền là chính màu đó pha nhạt.
const DOCUMENT_CHIP =
  "inline-flex max-w-full items-center gap-1.5 px-2.5 py-1 rounded border border-[#0056b3]/25 bg-[#0056b3]/5 text-xs font-medium text-[#0056b3]";

// Một dòng tóm tắt khối thưởng cho phần "Xem quyết định" trên điện thoại — cùng ba nhánh với tiêu đề khối
// thưởng trên thẻ (rewardBlock.ts), để hai chỗ không kể hai chuyện khác nhau.
function rewardSummary(doc: DongGopCuaToi): string | null {
  if (!doc.thuong) return null;
  const h = rewardHeadline(doc.thuong);
  if (h.kind === "granted") return `+ ${h.tokens.toLocaleString("vi-VN")} token`;
  if (h.kind === "revoked") return `Đã thu hồi ${h.tokens.toLocaleString("vi-VN")} token`;
  return "Không có thưởng quota cho tài liệu này";
}

export function AppealComposer({
  doc, documentName, statusLabel, onClose, onSent,
}: {
  doc: DongGopCuaToi;
  documentName: string;
  statusLabel: string;
  onClose: () => void;
  onSent: () => void;
}) {
  // Nháp đọc MỘT lần lúc mở. Nơi gọi đặt `key={doc.id}` nên đổi tài liệu là dựng lại từ đầu, không mang
  // chữ của thư này sang thư kia.
  const [subject, setSubject] = useState(() => loadDraft(doc.id).subject);
  const [body, setBody] = useState(() => loadDraft(doc.id).body);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    saveDraft(doc.id, { subject, body });
  }, [doc.id, subject, body]);

  const problem = appealProblem(subject, body);
  const missing = bodyCharsMissing(body);
  const link = doc.doc_type === "link" ? doc.url : doc.image_url;
  const summary = rewardSummary(doc);

  async function send() {
    if (problem || sending) return;
    setSending(true);
    setError(null);
    try {
      await sendAppeal(doc.id, { subject: subject.trim(), body: body.trim() });
      clearDraft(doc.id);
      onSent();
    } catch (e) {
      // 400/409 mang câu tiếng Việt của backend. Thư vẫn nằm nguyên trong ô và trong nháp.
      setError(e instanceof Error ? e.message : "Không gửi được kháng nghị.");
      setSending(false);
    }
  }

  function discard() {
    clearDraft(doc.id);
    onClose();
  }

  // `layout` mang cả `display`: nút ở thanh trên chỉ hiện trên điện thoại, nút ở chân khung chỉ hiện trên
  // máy tính.
  const sendButton = (layout: string) => (
    <button
      type="button"
      onClick={send}
      disabled={!!problem || sending}
      title={problem ?? undefined}
      className={`items-center justify-center gap-1.5 rounded-full text-sm font-medium text-white transition-opacity disabled:opacity-40 disabled:cursor-not-allowed ${layout}`}
      style={{ backgroundColor: EDU_BLUE }}
    >
      {sending && <Loader2 size={14} className="animate-spin" />}
      Gửi
    </button>
  );

  return (
    <div
      role="dialog"
      aria-label="Soạn kháng nghị"
      className="fixed z-50 inset-0 sm:inset-auto sm:bottom-0 sm:right-6 sm:w-[540px] sm:h-[520px] sm:max-h-[85vh] flex flex-col bg-white sm:rounded-t-lg"
      style={{ boxShadow: COMPOSER_SHADOW }}
    >
      <div className="flex-none flex items-center gap-1 h-10 pl-4 pr-1.5 bg-[#f2f6fc] sm:rounded-t-lg">
        <p className="flex-1 min-w-0 truncate text-sm font-medium text-[#041e49]">{composerTitle(subject)}</p>
        {sendButton("inline-flex sm:hidden h-8 px-4 mr-1")}
        <IconButton
          hint="Lưu nháp và đóng"
          hintSide="bottom"
          hintAlign="end"
          onClick={onClose}
          className="w-8 h-8 rounded-full text-gray-600 hover:bg-black/5"
        >
          <X size={18} />
        </IconButton>
      </div>

      <div className="flex-none mx-4 flex items-center gap-2 h-10 border-b border-gray-200">
        <span className="flex-none text-sm text-gray-500">Người nhận</span>
        <span className="inline-flex items-center px-2.5 py-0.5 rounded-full bg-gray-100 text-[13px] text-gray-700">
          {APPEAL_RECIPIENT}
        </span>
      </div>

      <input
        value={subject}
        maxLength={SUBJECT_MAX_CHARS}
        onChange={(e) => setSubject(e.target.value)}
        placeholder="Tiêu đề"
        aria-label="Tiêu đề"
        autoFocus
        className="flex-none mx-4 h-10 border-b border-gray-200 bg-transparent text-sm text-gray-800 placeholder:text-gray-500 outline-none"
      />

      <textarea
        value={body}
        onChange={(e) => setBody(e.target.value)}
        placeholder="Bạn thấy chỗ nào chưa đúng, vì sao?"
        aria-label="Nội dung kháng nghị"
        className="flex-1 min-h-[120px] mx-4 py-3 bg-transparent text-sm text-gray-800 placeholder:text-gray-400 outline-none resize-none"
      />

      <div className="flex-none mx-4 space-y-2">
        {/* Tài liệu đi kèm lá thư: cố định, không có nút xoá — thư luôn nói về đúng thẻ vừa bấm. */}
        {link ? (
          <a
            href={link}
            target="_blank"
            rel="noopener noreferrer"
            className={`${DOCUMENT_CHIP} hover:bg-[#0056b3]/10 transition-colors`}
          >
            <FileText size={12} className="flex-none" />
            <span className="truncate">{documentName}</span>
          </a>
        ) : (
          <span className={DOCUMENT_CHIP}>
            <FileText size={12} className="flex-none" />
            <span className="truncate">{documentName}</span>
          </span>
        )}

        <details className="sm:hidden text-xs text-gray-500">
          <summary className="cursor-pointer select-none">Xem quyết định đang kháng nghị</summary>
          <div className="mt-2 space-y-1 border-l-2 border-gray-200 pl-3">
            <p className="font-medium text-gray-600">{statusLabel}</p>
            {doc.ly_do_tu_choi && (
              <p className="whitespace-pre-wrap break-words">Lý do từ admin: {doc.ly_do_tu_choi}</p>
            )}
            {summary && <p>{summary}</p>}
          </div>
        </details>

        {error && <p className="text-xs text-red-600">{error}</p>}
      </div>

      <div className="flex-none flex items-center gap-3 px-4 py-3">
        {sendButton("hidden sm:inline-flex h-9 px-6")}
        {missing > 0 && <span className="min-w-0 text-xs text-gray-400">Còn {missing} ký tự nữa</span>}
        <IconButton
          hint="Bỏ nháp"
          onClick={discard}
          className="ml-auto w-9 h-9 rounded-full text-gray-500 hover:bg-gray-100 hover:text-red-600"
        >
          <Trash2 size={18} />
        </IconButton>
      </div>
    </div>
  );
}
