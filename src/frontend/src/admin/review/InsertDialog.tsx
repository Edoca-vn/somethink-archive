// Dialog "Thêm block" / "Sửa block chèn" (MinerU sót nội dung): textarea + chọn loại Text/H1/H2
// + preview KaTeX sống. Lưu → OcrReviewPage gọi POST (thêm) hoặc PATCH (sửa). Backend chặn 422 khi rỗng.
import { useState } from "react";
import { X } from "lucide-react";
import type { OcrInsert } from "../../lib/api";
import { EDU_BLUE } from "./meta";
import { RichText } from "../../lib/math";

type Level = 1 | 2 | null;

type InsertDialogProps = {
  afterIndex: number;              // chèn sau block gốc index này (-1 = đầu tài liệu)
  insert?: OcrInsert;              // có = sửa block chèn sẵn có; không = thêm mới
  onClose: () => void;
  onSave: (text: string, textLevel: Level) => void;
};

// UI nhị phân Text ↔ Header ("Header" lưu level 1; MinerU gán H1/H2 không nhất quán nên gom lại).
const LEVEL_OPTIONS: { value: Level; label: string }[] = [
  { value: null, label: "Text" },
  { value: 1, label: "Tiêu đề" },
];

export function InsertDialog({ afterIndex, insert, onClose, onSave }: InsertDialogProps) {
  const [draft, setDraft] = useState(insert?.text ?? "");
  // Chuẩn hoá mọi header (1 hoặc 2 cũ) về Header=1.
  const [level, setLevel] = useState<Level>(insert?.text_level ? 1 : null);
  const canSave = draft.trim().length > 0;

  const where = afterIndex < 0 ? "đầu tài liệu" : `sau block #${afterIndex}`;

  return (
    <div
      className="absolute inset-0 z-40 flex items-center justify-center p-4"
      style={{ backgroundColor: "rgba(0,0,0,0.4)" }}
      onMouseDown={onClose}
    >
      <div className="bg-white shadow-xl w-full max-w-2xl flex flex-col max-h-full" onMouseDown={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between px-4 py-3 border-b border-gray-200">
          <h3 className="text-sm font-bold text-gray-800">
            {insert ? "Sửa block chèn" : "Thêm block"} <span className="font-normal text-gray-400">({where})</span>
          </h3>
          <button onClick={onClose} className="p-1 text-gray-400 hover:text-gray-600">
            <X size={16} />
          </button>
        </div>

        <div className="p-4 overflow-y-auto flex flex-col gap-3">
          {/* Chọn loại */}
          <div className="flex items-center gap-1 shrink-0">
            {LEVEL_OPTIONS.map((opt) => {
              const active = level === opt.value;
              return (
                <button
                  key={opt.label}
                  onClick={() => setLevel(opt.value)}
                  className="px-2.5 py-1 text-xs font-medium border transition-colors"
                  style={{
                    color: active ? "#fff" : "#4b5563",
                    backgroundColor: active ? EDU_BLUE : "#fff",
                    borderColor: active ? EDU_BLUE : "#d1d5db",
                    borderRadius: 3,
                  }}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>

          <textarea
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            rows={8}
            autoFocus
            className="w-full shrink-0 resize-none border border-gray-300 px-3 py-2 text-sm font-mono focus:outline-none"
            style={{ borderRadius: 3 }}
            placeholder="Nội dung block (hỗ trợ $...$ inline và $$...$$ cả khối)"
          />
          <div className="shrink-0">
            <p className="text-[11px] text-gray-400 uppercase tracking-wide mb-1">Xem trước</p>
            <div className="border border-gray-200 bg-gray-50 px-3 py-2 text-sm text-gray-700 min-h-[48px] max-h-[240px] overflow-y-auto">
              <div className={level ? "text-base font-bold text-gray-900" : ""}>
                <RichText text={draft} />
              </div>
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
            onClick={() => canSave && onSave(draft, level)}
            disabled={!canSave}
            className="px-4 py-1.5 text-sm font-medium text-white disabled:opacity-40"
            style={{ backgroundColor: EDU_BLUE, borderRadius: 3 }}
          >
            {insert ? "Lưu" : "Thêm block"}
          </button>
        </div>
      </div>
    </div>
  );
}
