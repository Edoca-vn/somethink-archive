// Hai nửa của một kết quả OCR trên trang demo: ảnh có khung block (trái) và danh sách block (phải).
// Hover một bên thì bên kia sáng theo — state `hovered` nằm ở OcrDemoPage, truyền xuống cả hai.
// bbox = 0–1000 theo từng trục nên khung đặt bằng % thuần (left = x0/10 %), như admin/review/PagePane.tsx:
// không cần biết ảnh đang hiển thị to nhỏ bao nhiêu.
import { useEffect, useRef, useState } from "react";
import type { RefObject } from "react";
import type { DemoOcrBlock, DemoOcrResult } from "../lib/api";
import { RichText } from "../lib/math";
import type { Strings } from "./i18n";

type Kind = keyof Strings["blockType"];

export type Hovered = { index: number; from: "image" | "list" } | null;

const COLORS: Record<Kind, string> = {
  text: "#0056b3",
  title: "#0056b3",
  list: "#0056b3",
  equation: "#7c3aed",
  table: "#059669",
  code: "#d97706",
  image: "#6b7280",
  chart: "#6b7280",
  other: "#9ca3af",
};

function kindOf(block: DemoOcrBlock): Kind {
  switch (block.type) {
    case "text":
      return block.level ? "title" : "text";
    case "equation":
    case "table":
    case "code":
    case "list":
    case "image":
    case "chart":
      return block.type;
    default:
      return "other"; // header, footer, page_number, aside_text…
  }
}

const isFigure = (kind: Kind) => kind === "image" || kind === "chart";

/** Văn bản thuần của cả kết quả — thứ nút "Chép" ở tab Văn bản đưa vào clipboard. */
export function resultToText(result: DemoOcrResult, t: Strings): string {
  return result.blocks
    .map((b) => (isFigure(kindOf(b)) ? [t.figure, b.text].filter(Boolean).join("\n") : b.text))
    .filter((s) => s.trim())
    .join("\n\n");
}

type ImageProps = {
  src: string;
  alt: string;
  blocks: DemoOcrBlock[] | null;
  hovered: Hovered;
  onHover: (h: Hovered) => void;
};

export function ImageWithBoxes({ src, alt, blocks, hovered, onHover }: ImageProps) {
  // Nhớ ảnh NÀO đã tải xong thay vì một cờ true/false: đổi ảnh thì khung cũ không được vẽ lên ảnh mới
  // trước khi ảnh mới hiện ra, và không phụ thuộc thứ tự giữa sự kiện load với effect reset cờ.
  const [loadedSrc, setLoadedSrc] = useState<string | null>(null);
  const loaded = loadedSrc === src;

  return (
    <div className="relative select-none" onMouseLeave={() => onHover(null)}>
      <img
        src={src}
        alt={alt}
        className="block w-full h-auto rounded"
        draggable={false}
        onLoad={() => setLoadedSrc(src)}
      />
      {loaded &&
        blocks?.map((block, index) => {
          if (!block.bbox || block.bbox.length !== 4) return null;
          const [x0, y0, x1, y1] = block.bbox;
          const kind = kindOf(block);
          const color = COLORS[kind];
          const on = hovered?.index === index;
          return (
            <div
              key={index}
              className="absolute cursor-pointer"
              onMouseEnter={() => onHover({ index, from: "image" })}
              onClick={() => onHover({ index, from: "image" })}
              style={{
                left: `${x0 / 10}%`,
                top: `${y0 / 10}%`,
                width: `${(x1 - x0) / 10}%`,
                height: `${(y1 - y0) / 10}%`,
                border: `${on ? 2 : 1}px ${isFigure(kind) ? "dashed" : "solid"} ${color}`,
                backgroundColor: on ? `${color}26` : `${color}0d`,
                zIndex: on ? 20 : 10,
              }}
            >
              {on && (
                <span
                  className="absolute left-0 px-1.5 py-0.5 text-[11px] font-semibold text-white leading-none"
                  style={{ top: 0, transform: "translateY(-100%)", backgroundColor: color }}
                >
                  {index + 1}
                </span>
              )}
            </div>
          );
        })}
    </div>
  );
}

type ListProps = {
  blocks: DemoOcrBlock[];
  hovered: Hovered;
  onHover: (h: Hovered) => void;
  t: Strings;
  /** Vùng cuộn chứa danh sách — hover trên ảnh thì cuộn block tương ứng vào tầm nhìn TRONG vùng này. */
  scrollRef: RefObject<HTMLDivElement | null>;
};

export function BlockList({ blocks, hovered, onHover, t, scrollRef }: ListProps) {
  const itemRefs = useRef<(HTMLLIElement | null)[]>([]);

  // Tự cuộn trong khung chứ không dùng scrollIntoView: cái đó cuộn luôn cả trang khi khung nằm lệch
  // màn hình. Chỉ cuộn khi hover đến từ ẢNH — đang rê trên danh sách mà nó tự chạy là mất chỗ đọc.
  // Trên điện thoại hai khung xếp chồng, danh sách không có thanh cuộn riêng ⇒ không làm gì.
  useEffect(() => {
    if (hovered?.from !== "image") return;
    const box = scrollRef.current;
    const el = itemRefs.current[hovered.index];
    if (!box || !el || box.scrollHeight <= box.clientHeight) return;
    const top = el.offsetTop;
    const bottom = top + el.offsetHeight;
    if (top < box.scrollTop) box.scrollTo({ top: top - 8, behavior: "smooth" });
    else if (bottom > box.scrollTop + box.clientHeight)
      box.scrollTo({ top: bottom - box.clientHeight + 8, behavior: "smooth" });
  }, [hovered, scrollRef]);

  if (blocks.length === 0) {
    return <p className="text-sm text-gray-500 py-6 text-center">{t.noBlocks}</p>;
  }

  return (
    <ol className="flex flex-col gap-0.5" onMouseLeave={() => onHover(null)}>
      {blocks.map((block, index) => {
        const kind = kindOf(block);
        const color = COLORS[kind];
        const on = hovered?.index === index;
        return (
          <li
            key={index}
            ref={(el) => {
              itemRefs.current[index] = el;
            }}
            onMouseEnter={() => onHover({ index, from: "list" })}
            className="flex gap-3 rounded px-2 py-2 transition-colors"
            style={{ backgroundColor: on ? `${color}14` : undefined }}
          >
            <span
              className="shrink-0 mt-0.5 h-5 min-w-5 px-1 rounded text-[11px] font-semibold text-white flex items-center justify-center"
              style={{ backgroundColor: color }}
            >
              {index + 1}
            </span>
            <div className="min-w-0 flex-1">
              <div className="text-[11px] uppercase tracking-wide text-gray-400">{t.blockType[kind]}</div>
              <BlockBody block={block} kind={kind} t={t} />
            </div>
          </li>
        );
      })}
    </ol>
  );
}

function BlockBody({ block, kind, t }: { block: DemoOcrBlock; kind: Kind; t: Strings }) {
  if (isFigure(kind)) {
    return (
      <div className="text-sm text-gray-500">
        <span className="italic">{t.figure}</span>
        {block.text && (
          <div className="mt-1 text-gray-800">
            <RichText text={block.text} />
          </div>
        )}
      </div>
    );
  }
  if (kind === "code") {
    return <pre className="text-[13px] text-gray-800 whitespace-pre-wrap break-words font-mono">{block.text}</pre>;
  }
  return (
    <div className={`text-sm text-gray-800 break-words ${kind === "title" ? "font-semibold" : ""}`}>
      <RichText text={block.text} />
    </div>
  );
}
