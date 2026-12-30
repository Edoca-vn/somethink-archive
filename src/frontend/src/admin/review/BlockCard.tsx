// Một block trong pane Markdown: nội dung render đẹp (heading/text+$..$/công thức/ảnh crop/bảng)
// + bộ nút verdict [Header | Bỏ ▾lý do | Sửa]; nút "Giữ" chỉ hiện khi block đang Bỏ (để hủy Bỏ).
// Auto-save: mỗi click gọi thẳng lên OcrReviewPage.
import { useEffect, useRef, useState } from "react";
import { Check, X, Pencil, Loader2, ChevronDown, AlertTriangle, ImageOff, Heading } from "lucide-react";
import type { OcrBlock, OcrReason, OcrReviewRow, OverrideTextLevel } from "../../lib/api";
import {
  EDU_BLUE,
  effectiveBadge,
  effectiveVerdict,
  naturalIsHeader,
  REASON_KEYS,
  REASON_LABELS,
  type LocalReview,
} from "./meta";
import { MathBlock, RichText } from "../../lib/math";
import { stripCodeFence } from "./blockText";
import { useAuthedImage } from "./useAuthedImage";

type BlockCardProps = {
  documentId: string;
  block: OcrBlock;
  index: number;
  review: LocalReview | undefined;        // quyết định hiện hành (non-stale)
  defaultRemoved: Set<number>;            // block chưa duyệt mà chunker bỏ theo mặc định nhãn (meta.ts)
  staleReview: OcrReviewRow | undefined;  // quyết định trên bản blocks cũ — chỉ tham khảo
  saving: boolean;
  disabled: boolean;                      // staleConflict → khoá mọi thao tác
  hovered: boolean;
  onHover: (index: number | null) => void;
  registerCard: (index: number, el: HTMLDivElement | null) => void;
  onVerdict: (index: number, verdict: "remove" | null, reason?: OcrReason) => void;
  onSetLevel: (index: number, override: OverrideTextLevel | null) => void;
  onEdit: (index: number) => void;
};

export function BlockCard({
  documentId,
  block,
  index,
  review,
  defaultRemoved,
  staleReview,
  saving,
  disabled,
  hovered,
  onHover,
  registerCard,
  onVerdict,
  onSetLevel,
  onEdit,
}: BlockCardProps) {
  // Quyết định của admin nếu có; chưa duyệt mà mang nhãn rác thì MẶC ĐỊNH là "Bỏ" (meta.ts). Vẽ y
  // như nhau và KHÔNG khoá nút: nút "Giữ" bên dưới chính là đường admin lật lại mặc định.
  const verdict = effectiveVerdict(index, review, defaultRemoved);
  // Chỉ block text/header mới đổi loại được (equation/image/table/footer/... giữ nguyên).
  const toggleable = block.type === "text" || block.type === "header";
  // Badge theo LOẠI HIỆU LỰC (dùng chung với overlay ở PagePane để 2 pane đồng bộ).
  const { label: badgeLabel, color: badgeColor, header } = effectiveBadge(block, review);

  const bg =
    verdict === "remove"
      ? "#fef2f2"
      : verdict === "replace"
        ? "#fffbeb"
        : hovered
          ? "#eff6ff"
          : "#ffffff";

  return (
    <div
      ref={(el) => registerCard(index, el)}
      onMouseEnter={() => onHover(index)}
      className="group border-b border-gray-100 px-4 py-2.5 transition-colors"
      style={{ backgroundColor: bg, borderLeft: `3px solid ${hovered ? badgeColor : "transparent"}`, scrollMarginTop: 48 }}
    >
      {/* Hàng meta: loại block + trang + trạng thái duyệt + nút verdict (hiện khi hover/đã duyệt) */}
      <div className="flex items-center gap-2 mb-1 min-h-[22px]">
        <span
          className="inline-flex items-center gap-0.5 px-1.5 py-px text-[10px] font-semibold uppercase tracking-wide text-white"
          style={{ backgroundColor: badgeColor, borderRadius: 2 }}
          title={header ? "Block tiêu đề (header)" : undefined}
        >
          {header && <Heading size={10} />}
          {badgeLabel}
        </span>
        <span className="text-[11px] text-gray-400">#{index} · trang {block.page_idx + 1}</span>
        {!block.bbox && <span className="text-[11px] text-gray-300 italic">không có vị trí</span>}
        {verdict === "remove" && (
          <span className="text-[11px] font-medium" style={{ color: "#dc2626" }}>
            Bỏ{review?.reason ? ` · ${REASON_LABELS[review.reason]}` : ""}
          </span>
        )}
        {verdict === "replace" && (
          <span className="text-[11px] font-medium" style={{ color: "#d97706" }}>Đã sửa</span>
        )}
        {!verdict && staleReview && (
          <span
            className="inline-flex items-center gap-1 text-[11px]"
            style={{ color: "#b45309" }}
            title={`Bản cũ: ${staleReview.verdict}${staleReview.reason ? ` (${REASON_LABELS[staleReview.reason]})` : ""} — tài liệu đã re-OCR, quyết định không còn hiệu lực`}
          >
            <AlertTriangle size={11} /> duyệt trên bản cũ
          </span>
        )}
        {saving && <Loader2 size={12} className="animate-spin text-gray-400" />}

        <div
          className={`ml-auto flex items-center gap-1 transition-opacity ${
            hovered || verdict || review?.override_text_level != null ? "opacity-100" : "opacity-0 group-hover:opacity-100"
          }`}
        >
          {toggleable && (
            <HeadingToggle
              active={header}
              disabled={disabled || saving || verdict === "remove"}
              onToggle={() => {
                const makeHeader = !header;
                const natural = naturalIsHeader(block);
                // Trùng loại tự nhiên → bỏ override (null); khác → ép Header(1) hoặc Text(0).
                const override: OverrideTextLevel | null =
                  makeHeader === natural ? null : makeHeader ? 1 : 0;
                onSetLevel(index, override);
              }}
            />
          )}
          {/* "Giữ" = đối nghịch của "Bỏ" — CHỈ hiện khi block đang Bỏ, để hủy Bỏ (không phải reset
              về bản MinerU gốc; nội dung đã sửa trước đó được bảo toàn — xem onVerdict). */}
          {verdict === "remove" && (
            <VerdictButton
              label="Giữ"
              icon={<Check size={12} />}
              active={false}
              activeColor="#16a34a"
              disabled={disabled || saving}
              onClick={() => onVerdict(index, null)}
              title="Hủy Bỏ — đưa block trở lại nội dung (giữ nguyên nội dung đã sửa nếu có)"
            />
          )}
          <RemoveButton
            active={verdict === "remove"}
            disabled={disabled || saving}
            onPick={(reason) => onVerdict(index, "remove", reason)}
          />
          <VerdictButton
            label="Sửa"
            icon={<Pencil size={12} />}
            active={verdict === "replace"}
            activeColor="#d97706"
            disabled={disabled || saving}
            onClick={() => onEdit(index)}
            title="Thay nội dung block bằng text admin nhập"
          />
        </div>
      </div>

      {/* Nội dung block */}
      <div className={verdict === "remove" ? "opacity-50 line-through" : ""}>
        <BlockContent
          documentId={documentId}
          block={block}
          header={header}
          replacement={verdict === "replace" ? review?.replacement_text : null}
          manualImage={review?.image_name ?? null}
        />
      </div>
    </div>
  );
}

function VerdictButton({
  label,
  icon,
  active,
  activeColor,
  disabled,
  onClick,
  title,
}: {
  label: string;
  icon: React.ReactNode;
  active: boolean;
  activeColor: string;
  disabled: boolean;
  onClick: () => void;
  title: string;
}) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      title={title}
      className="flex items-center gap-1 px-1.5 py-0.5 text-[11px] font-medium border transition-colors disabled:opacity-40"
      style={{
        color: active ? "#fff" : "#4b5563",
        backgroundColor: active ? activeColor : "#fff",
        borderColor: active ? activeColor : "#d1d5db",
        borderRadius: 3,
      }}
    >
      {icon}
      {label}
    </button>
  );
}

/** Nút "Bỏ" kèm menu 5 lý do (đóng khi click ra ngoài). Chọn lý do → auto-save remove ngay. */
function RemoveButton({
  active,
  disabled,
  onPick,
}: {
  active: boolean;
  disabled: boolean;
  onPick: (reason: OcrReason) => void;
}) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);

  return (
    <div ref={rootRef} className="relative">
      <button
        onClick={() => setOpen((v) => !v)}
        disabled={disabled}
        title="Loại block khỏi nội dung (chọn lý do)"
        className="flex items-center gap-1 px-1.5 py-0.5 text-[11px] font-medium border transition-colors disabled:opacity-40"
        style={{
          color: active ? "#fff" : "#4b5563",
          backgroundColor: active ? "#dc2626" : "#fff",
          borderColor: active ? "#dc2626" : "#d1d5db",
          borderRadius: 3,
        }}
      >
        <X size={12} />
        Bỏ
        <ChevronDown size={10} />
      </button>
      {open && (
        <div className="absolute right-0 top-full mt-1 z-30 bg-white border border-gray-200 shadow-lg py-1 min-w-[190px]">
          {REASON_KEYS.map((reason) => (
            <button
              key={reason}
              onClick={() => {
                setOpen(false);
                onPick(reason);
              }}
              className="block w-full text-left px-3 py-1.5 text-xs text-gray-700 hover:bg-gray-50"
            >
              {REASON_LABELS[reason]}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/** Nút bật/tắt Header cho block text/header: active = đang là header. Bấm để chuyển Text ↔ Header.
 *  (MinerU đánh dấu header theo type:"header" lẫn text_level — UI gom về nhị phân, xem meta.ts isHeader.) */
function HeadingToggle({
  active,
  disabled,
  onToggle,
}: {
  active: boolean;
  disabled: boolean;
  onToggle: () => void;
}) {
  return (
    <button
      onClick={onToggle}
      disabled={disabled}
      title={active ? "Đang là Header — bấm để chuyển về Text" : "Đánh dấu block này là Header"}
      className="flex items-center gap-1 px-1.5 py-0.5 text-[11px] font-medium border transition-colors disabled:opacity-40"
      style={{
        color: active ? "#fff" : "#4b5563",
        backgroundColor: active ? EDU_BLUE : "#fff",
        borderColor: active ? EDU_BLUE : "#d1d5db",
        borderRadius: 3,
      }}
    >
      <Heading size={12} />
      Header
    </button>
  );
}

/** Nội dung block theo loại; nếu có replacement (verdict='replace') thì render text thay thế.
 *  header = block text có phải tiêu đề không (đã áp override) — chỉ áp cho block text.
 *
 *  ⚠️ PHẢI hiện ĐỦ những gì blockText() trả về, kể cả caption/footnote — lệch một chỗ là admin duyệt
 *  một đằng còn chunk/RAG nhận một nẻo. */
function BlockContent({
  documentId,
  block,
  header,
  replacement,
  manualImage,
}: {
  documentId: string;
  block: OcrBlock;
  header: boolean;
  replacement: string | null | undefined;
  manualImage: string | null;
}) {
  // Ảnh CẮT TAY (035): vùng MinerU gán nhầm thành 'text' nên không có crop nào. Hiện ra để admin
  // KIỂM được bbox có cắt đúng không — bbox lệch thì phải chạy lại crop_block với --pad.
  const manual = manualImage ? (
    <CropImage documentId={documentId} imgPath={manualImage} manual />
  ) : null;

  if (replacement != null) {
    // Text admin nhập có thể chứa $...$ và/hoặc $$...$$ xen giữa chữ — thay TOÀN BỘ block, kể cả
    // caption. RichText tự tách, không cần biết chuỗi mở đầu bằng gì.
    return (
      <>
        <ParagraphText text={replacement} />
        {manual}
      </>
    );
  }

  // MinerU tách đoạn văn phía TRÊN bảng/hình ra mảng riêng (thường là đề bài "Câu 3…") — khớp
  // blockText(). Cố ý KHÔNG hiện *_footnote vì nó cũng không vào chunk: hiện ra chỉ khiến admin
  // tưởng nội dung đó đã được nạp.
  const caption = sideText(block, `${block.type}_caption`);

  return (
    <>
      {caption && <ParagraphText text={caption} />}
      <BlockCore documentId={documentId} block={block} header={header} />
      {manual}
    </>
  );
}

/** Đọc mảng string phụ của MinerU → text nhiều dòng (khớp joined() trong blockText.ts). */
function sideText(block: OcrBlock, key: string): string {
  const v = (block as unknown as Record<string, unknown>)[key];
  if (!Array.isArray(v)) return "";
  return v.filter((s): s is string => typeof s === "string" && !!s.trim()).map((s) => s.trim()).join("\n");
}

/** Phần thân theo loại block, CHƯA gồm caption/footnote. */
function BlockCore({
  documentId,
  block,
  header,
}: {
  documentId: string;
  block: OcrBlock;
  header: boolean;
}) {
  if (block.type === "image") {
    return <CropImage documentId={documentId} imgPath={block.img_path} />;
  }
  if (block.type === "equation") {
    return <MathBlock latex={block.text ?? ""} />;
  }
  if (block.type === "table") {
    // MinerU trả bảng dạng HTML trong table_body hoặc text; render thô có khung cuộn.
    const html = block.table_body;
    if (html && html.includes("<table")) {
      return (
        <div
          className="overflow-x-auto text-sm [&_table]:border-collapse [&_td]:border [&_td]:border-gray-300 [&_td]:px-2 [&_td]:py-1 [&_th]:border [&_th]:border-gray-300 [&_th]:px-2 [&_th]:py-1"
          dangerouslySetInnerHTML={{ __html: html }}
        />
      );
    }
    return <pre className="text-xs text-gray-600 whitespace-pre-wrap font-mono">{block.text ?? ""}</pre>;
  }
  if (block.type === "code") {
    // Nội dung ở code_body chứ không phải text. Bỏ fence ```lang vì nhãn ngôn ngữ MinerU đoán sai
    // (code R gắn 'julia', pseudo-code Java gắn 'solidity') — hiện ra chỉ làm admin phân tâm.
    return (
      <pre className="overflow-x-auto rounded border border-gray-200 bg-gray-50 px-2 py-1.5 text-xs text-gray-800 whitespace-pre-wrap font-mono">
        {stripCodeFence(block.code_body ?? "")}
      </pre>
    );
  }

  const text = block.text ?? "";
  if (header) {
    return (
      <div className="text-base font-bold text-gray-900">
        <RichText text={text} />
      </div>
    );
  }
  return <ParagraphText text={text} />;
}

/** Khung chữ chung của đoạn text; RichText lo phần tách $...$ inline và $$...$$ cả khối. */
function ParagraphText({ text }: { text: string }) {
  return (
    <div className="text-sm text-gray-700 leading-relaxed">
      <RichText text={text} />
    </div>
  );
}

/** Ảnh crop 1 vùng — tải qua endpoint có auth. `manual`: ảnh do admin cắt tay (migration 035),
 *  cùng URL nhưng bytes lấy từ DB thay vì ZIP. */
function CropImage({
  documentId,
  imgPath,
  manual = false,
}: {
  documentId: string;
  imgPath: string | undefined;
  manual?: boolean;
}) {
  const name = imgPath?.split("/").pop();
  const { url, loading, error } = useAuthedImage(
    name ? `/api/ocr/${documentId}/crop/${name}` : undefined,
  );

  if (!name) return <span className="text-xs text-gray-400 italic">Block ảnh không có img_path</span>;
  if (loading) {
    return (
      <div className="h-16 flex items-center gap-2 text-xs text-gray-400">
        <Loader2 size={14} className="animate-spin" /> Đang tải ảnh crop…
      </div>
    );
  }
  if (error || !url) {
    return (
      <div className="flex items-center gap-2 text-xs text-gray-500 bg-gray-50 border border-gray-200 px-3 py-2">
        <ImageOff size={14} className="flex-shrink-0" /> {error ?? "Không tải được ảnh crop"}
      </div>
    );
  }
  return (
    <div className={manual ? "mt-1.5" : undefined}>
      <img src={url} alt={`Vùng ảnh block`} className="max-w-full max-h-64 border border-gray-200" />
      <p className="text-[11px] text-gray-400 mt-1">
        {manual
          ? "Ảnh cắt tay theo bbox (MinerU nhận nhầm vùng này là text) — cắt lệch thì chạy lại scripts/crop_block.py với --pad"
          : "Vùng MinerU không nhận dạng được (trả về ảnh crop)"}
      </p>
    </div>
  );
}
