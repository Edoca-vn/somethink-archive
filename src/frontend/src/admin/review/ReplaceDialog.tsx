// Dialog "Sửa" block: textarea prefill (replacement đang có ?? text gốc) + preview KaTeX sống.
// Lưu → OcrReviewPage auto-save verdict='replace'. Backend chặn 422 khi text rỗng (lớp 2).
import { useState } from "react";
import { X } from "lucide-react";
import type { OcrBlock } from "../../lib/api";
import { EDU_BLUE } from "./meta";
import { RichText } from "../../lib/math";

type ReplaceDialogProps = {
  block: OcrBlock;
  index: number;
  initial: string;
  onSave: (text: string) => void;
  onClose: () => void;
};

export function ReplaceDialog({ block, index, initial, onSave, onClose }: ReplaceDialogProps) {
  const [draft, setDraft] = useState(initial);
  const canSave = draft.trim().length > 0;

  return (
    <div className="absolute inset-0 z-40 flex items-center justify-center p-4" style={{ backgroundColor: "rgba(0,0,0,0.4)" }} onMouseDown={onClose}>
      <div
        className="bg-white shadow-xl w-full max-w-2xl flex flex-col max-h-full"
        onMouseDown={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between px-4 py-3 border-b border-gray-200">
          <h3 className="text-sm font-bold text-gray-800">
            Sửa nội dung block #{index} <span className="font-normal text-gray-400">({block.type}, trang {block.page_idx + 1})</span>
          </h3>
          <button onClick={onClose} className="p-1 text-gray-400 hover:text-gray-600">
            <X size={16} />
          </button>
        </div>

        <div className="p-4 overflow-y-auto flex flex-col gap-3">
          <textarea
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            rows={8}
            autoFocus
            className="w-full shrink-0 resize-none border border-gray-300 px-3 py-2 text-sm font-mono focus:outline-none"
            style={{ borderRadius: 3 }}
            placeholder="Nội dung thay thế (hỗ trợ $...$ inline và $$...$$ cả khối)"
          />
          <div className="shrink-0">
            <p className="text-[11px] text-gray-400 uppercase tracking-wide mb-1">Xem trước</p>
            <div className="border border-gray-200 bg-gray-50 px-3 py-2 text-sm text-gray-700 min-h-[48px] max-h-[240px] overflow-y-auto">
              <RichText text={draft} />
            </div>
          </div>
        </div>

        <div className="flex items-center justify-end gap-2 px-4 py-3 border-t border-gray-200">
          <button
            onClick={onClose}
            className="px-4 py-1.5 text-sm text-gray-600 border border-gray-300 hover:bg-gray-50"
            style={{ borderRadius: 3 }}
          >
            Hủy
          </button>
          <button
            onClick={() => canSave && onSave(draft)}
            disabled={!canSave}
            className="px-4 py-1.5 text-sm font-medium text-white disabled:opacity-40"
            style={{ backgroundColor: EDU_BLUE, borderRadius: 3 }}
          >
            Lưu thay thế
          </button>
        </div>
      </div>
    </div>
  );
}
