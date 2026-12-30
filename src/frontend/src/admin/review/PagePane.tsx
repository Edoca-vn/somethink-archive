// Pane trái: các trang tài liệu xếp dọc CUỘN LIÊN TỤC (render từ origin.pdf qua backend),
// mỗi trang phủ box overlay theo bbox block. bbox = 0–1000/trục nên vị trí đặt bằng % thuần
// (left = x0/10 %...) — không cần đo kích thước ảnh.
import { useEffect, useMemo, useRef, useState } from "react";
import type { MutableRefObject } from "react";
import { Loader2, ImageOff } from "lucide-react";
import type { OcrBlock } from "../../lib/api";
import { effectiveBadge, effectiveVerdict, type LocalReview } from "./meta";
import { useAuthedImage } from "./useAuthedImage";

type PagePaneProps = {
  documentId: string;
  pageCount: number;
  blocks: OcrBlock[];
  localReviews: Map<number, LocalReview>;
  defaultRemoved: Set<number>;
  hoveredIndex: number | null;
  onHover: (index: number | null) => void;
  registerBox: (index: number, el: HTMLDivElement | null) => void;
  // Cuộn đồng bộ (useSyncScroll): vùng cuộn của pane + khung TỪNG TRANG. Neo theo khung trang chứ
  // không theo box overlay vì trang lazy chưa hiện thì không có box nào để neo.
  scrollRef: MutableRefObject<HTMLDivElement | null>;
  registerPage: (pageIdx: number, el: HTMLDivElement | null) => void;
};

export function PagePane({
  documentId,
  pageCount,
  blocks,
  localReviews,
  defaultRemoved,
  hoveredIndex,
  onHover,
  registerBox,
  scrollRef,
  registerPage,
}: PagePaneProps) {
  // Gom block theo trang, giữ index gốc (= block_index trong DB).
  const byPage = useMemo(() => {
    const m = new Map<number, { block: OcrBlock; index: number }[]>();
    blocks.forEach((block, index) => {
      if (!block.bbox) return; // không có vị trí → không vẽ overlay được
      const list = m.get(block.page_idx) ?? [];
      list.push({ block, index });
      m.set(block.page_idx, list);
    });
    return m;
  }, [blocks]);

  // Đề thi thường 1–3 trang → tải hết ngay; tài liệu dài mới lazy bằng IntersectionObserver.
  const lazy = pageCount > 4;

  return (
    <div ref={scrollRef} className="h-full overflow-y-auto bg-gray-200 p-4" onMouseLeave={() => onHover(null)}>
      <div className="max-w-4xl mx-auto flex flex-col gap-4">
        {Array.from({ length: pageCount }, (_, pageIdx) => (
          <Page
            key={pageIdx}
            documentId={documentId}
            pageIdx={pageIdx}
            lazy={lazy}
            items={byPage.get(pageIdx) ?? []}
            localReviews={localReviews}
            defaultRemoved={defaultRemoved}
            hoveredIndex={hoveredIndex}
            onHover={onHover}
            registerBox={registerBox}
            registerPage={registerPage}
          />
        ))}
      </div>
    </div>
  );
}

type PageProps = {
  documentId: string;
  pageIdx: number;
  lazy: boolean;
  items: { block: OcrBlock; index: number }[];
  localReviews: Map<number, LocalReview>;
  defaultRemoved: Set<number>;
  hoveredIndex: number | null;
  onHover: (index: number | null) => void;
  registerBox: (index: number, el: HTMLDivElement | null) => void;
  registerPage: (pageIdx: number, el: HTMLDivElement | null) => void;
};

function Page(props: PageProps) {
  const { lazy, pageIdx, registerPage } = props;
  const holderRef = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(!lazy);

  // Khung trang tồn tại kể cả lúc chưa tải ảnh (placeholder) → cuộn đồng bộ luôn có mốc để neo.
  useEffect(() => {
    registerPage(pageIdx, holderRef.current);
    return () => registerPage(pageIdx, null);
  }, [pageIdx, registerPage]);

  useEffect(() => {
    if (!lazy || visible) return;
    const el = holderRef.current;
    if (!el) return;
    const obs = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) setVisible(true);
      },
      { rootMargin: "600px" },
    );
    obs.observe(el);
    return () => obs.disconnect();
  }, [lazy, visible]);

  return (
    <div ref={holderRef}>
      {visible ? (
        <PageImage {...props} />
      ) : (
        <div className="bg-white shadow-sm min-h-[900px] flex items-center justify-center text-xs text-gray-400">
          Trang {pageIdx + 1}
        </div>
      )}
    </div>
  );
}

function PageImage({
  documentId,
  pageIdx,
  items,
  localReviews,
  defaultRemoved,
  hoveredIndex,
  onHover,
  registerBox,
}: PageProps) {
  const { url, loading, error } = useAuthedImage(`/api/ocr/${documentId}/page/${pageIdx}?w=1600`);

  if (loading) {
    return (
      <div className="bg-white shadow-sm min-h-[600px] flex flex-col items-center justify-center gap-2">
        <Loader2 size={22} className="animate-spin text-gray-400" />
        <span className="text-xs text-gray-400">Đang tải trang {pageIdx + 1}…</span>
      </div>
    );
  }
  if (error || !url) {
    return (
      <div className="bg-white shadow-sm min-h-[300px] flex flex-col items-center justify-center gap-2 p-6 text-center">
        <ImageOff size={22} className="text-gray-400" />
        <span className="text-xs text-gray-500">Trang {pageIdx + 1}: {error ?? "không tải được ảnh"}</span>
      </div>
    );
  }

  return (
    <div className="relative bg-white shadow-sm select-none">
      <img src={url} alt={`Trang ${pageIdx + 1}`} className="block w-full h-auto" draggable={false} />
      {items.map(({ block, index }) => {
        const [x0, y0, x1, y1] = block.bbox!;
        const review = localReviews.get(index);
        const hovered = hoveredIndex === index;
        const { label, color } = effectiveBadge(block, review);
        // Verdict HIỆU LỰC (gồm cả mặc định bỏ theo nhãn) — dùng chung hàm với BlockCard để ô trên
        // ảnh và thẻ bên phải không bao giờ nói khác nhau.
        const verdict = effectiveVerdict(index, review, defaultRemoved);
        // Tint theo verdict để nhìn lướt cũng biết block nào đã bỏ/sửa.
        const tint =
          verdict === "remove"
            ? "rgba(220,38,38,0.18)"
            : verdict === "replace"
              ? "rgba(217,119,6,0.16)"
              : hovered
                ? `${color}26` // ~15% alpha
                : "transparent";
        return (
          <div
            key={index}
            ref={(el) => registerBox(index, el)}
            onMouseEnter={() => onHover(index)}
            className="absolute"
            style={{
              left: `${x0 / 10}%`,
              top: `${y0 / 10}%`,
              width: `${(x1 - x0) / 10}%`,
              height: `${(y1 - y0) / 10}%`,
              border: `${hovered ? 2 : 1}px solid ${verdict === "remove" ? "#dc2626" : verdict === "replace" ? "#d97706" : color}`,
              backgroundColor: tint,
              zIndex: hovered ? 20 : 10,
              scrollMarginTop: 64, // scrollIntoView không dán sát mép trên
            }}
          >
            {hovered && (
              <span
                className="absolute left-0 px-1.5 py-0.5 text-[11px] font-medium text-white whitespace-nowrap"
                style={{ top: 0, transform: "translateY(-100%)", backgroundColor: color }}
              >
                {label} · #{index}
              </span>
            )}
          </div>
        );
      })}
    </div>
  );
}
