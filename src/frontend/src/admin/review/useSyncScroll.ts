// Cuộn ĐỒNG BỘ 2 pane trang duyệt OCR: cuộn bên nào thì bên kia đứng đúng chỗ tương ứng.
// Luật ánh xạ nằm ở syncScroll.ts; tệp này chỉ lo phần hình học DOM + chống dội.
//
// Neo của pane TRÁI là KHUNG TRANG chứ không phải box overlay: PagePane lazy-render khi tài liệu
// > 4 trang, nên box của trang chưa hiện KHÔNG có trong `boxRefs` — còn khung trang thì luôn có
// (trang chưa tải vẫn là placeholder). Nhờ vậy cuộn nhanh qua vùng ảnh chưa tải vẫn tới đúng chỗ.
import { useEffect, useMemo } from "react";
import type { MutableRefObject } from "react";
import type { OcrBlock } from "../../lib/api";
import { blockAtPos, buildAnchors, clamp01, nearestRegistered, posOfBlock, type Pos } from "./syncScroll";

type ElMap = MutableRefObject<Map<number, HTMLDivElement>>;

const LOCK_MS = 200; // khoá pane vừa BỊ CODE cuộn, để scroll event vọng lại không kéo ngược pane nguồn
const KEEP_MS = 120; // gia hạn khoá khi event vẫn còn bắn ra (hover-jump cuộn `smooth` kéo dài 300–500ms)

export function useSyncScroll({
  enabled,
  blocks,
  pageScrollRef,
  cardScrollRef,
  pageEls,
  cardEls,
  suppressRef,
}: {
  enabled: boolean;
  blocks: OcrBlock[];
  pageScrollRef: MutableRefObject<HTMLDivElement | null>;
  cardScrollRef: MutableRefObject<HTMLDivElement | null>;
  pageEls: ElMap; // khung từng trang bên trái, khoá = page_idx
  cardEls: ElMap; // thẻ từng block bên phải, khoá = block_index (dùng chung với hover sync)
  suppressRef: MutableRefObject<{ page: number; cards: number }>;
}) {
  const anchors = useMemo(() => buildAnchors(blocks), [blocks]);

  useEffect(() => {
    if (!enabled) return;
    const pageBox = pageScrollRef.current;
    const cardBox = cardScrollRef.current;
    if (!pageBox || !cardBox || anchors.length === 0) return;

    let frame = 0;

    const sortedEntries = (m: Map<number, HTMLDivElement>): [number, HTMLDivElement][] =>
      [...m.entries()].sort((a, b) => a[0] - b[0]);

    // Chỉ số (trong `entries`) của phần tử ĐẦU TIÊN còn chạm mép trên khung cuộn. Nhị phân được
    // vì các phần tử xếp dọc theo đúng thứ tự khoá; -1 = đã cuộn qua hết.
    const firstAtTop = (entries: [number, HTMLDivElement][], top: number): number => {
      let lo = 0;
      let hi = entries.length - 1;
      let ans = -1;
      while (lo <= hi) {
        const mid = (lo + hi) >> 1;
        if (entries[mid][1].getBoundingClientRect().bottom > top) {
          ans = mid;
          hi = mid - 1;
        } else {
          lo = mid + 1;
        }
      }
      return ans;
    };

    const posFromPages = (): Pos | null => {
      const entries = sortedEntries(pageEls.current);
      if (entries.length === 0) return null;
      const top = pageBox.getBoundingClientRect().top;
      const at = firstAtTop(entries, top);
      const [page, el] = entries[at >= 0 ? at : entries.length - 1];
      const r = el.getBoundingClientRect();
      return { page, frac: clamp01((top - r.top) / Math.max(r.height, 1)) };
    };

    const posFromCards = (): Pos | null => {
      const entries = sortedEntries(cardEls.current);
      if (entries.length === 0) return null;
      const top = cardBox.getBoundingClientRect().top;
      const at = firstAtTop(entries, top);
      return posOfBlock(anchors, entries[at >= 0 ? at : entries.length - 1][0]);
    };

    // Gán scrollTop TỨC THÌ (không `smooth`): bám sát tay người dùng, và chỉ bắn đúng 1 scroll event.
    const applyScroll = (box: HTMLElement, delta: number, side: "page" | "cards") => {
      if (Math.abs(delta) < 1) return; // đã đúng chỗ → đừng khoá pane kia vô cớ
      suppressRef.current[side] = Date.now() + LOCK_MS;
      box.scrollTop += delta;
    };

    const scrollPagesTo = (pos: Pos) => {
      const el = pageEls.current.get(pos.page);
      if (!el) return;
      const r = el.getBoundingClientRect();
      const delta = r.top + pos.frac * r.height - pageBox.getBoundingClientRect().top;
      applyScroll(pageBox, delta, "page");
    };

    const scrollCardsTo = (pos: Pos) => {
      const want = blockAtPos(anchors, pos);
      if (want < 0) return;
      const index = nearestRegistered([...cardEls.current.keys()].sort((a, b) => a - b), want);
      const el = index == null ? undefined : cardEls.current.get(index);
      if (!el) return;
      const delta = el.getBoundingClientRect().top - cardBox.getBoundingClientRect().top;
      applyScroll(cardBox, delta, "cards");
    };

    const makeHandler = (from: "page" | "cards") => () => {
      const now = Date.now();
      // Pane này vừa bị CODE cuộn → bỏ qua. Phải GIA HẠN chứ không chỉ return: hover-jump cuộn
      // `behavior:"smooth"` bắn event suốt 300–500ms, cửa cố định hết hạn giữa chừng là sinh vòng lặp.
      if (now < suppressRef.current[from]) {
        suppressRef.current[from] = now + KEEP_MS;
        return;
      }
      if (frame) return; // gộp: mỗi frame xử lý nhiều nhất một lần
      frame = requestAnimationFrame(() => {
        frame = 0;
        const pos = from === "page" ? posFromPages() : posFromCards();
        if (!pos) return;
        if (from === "page") scrollCardsTo(pos);
        else scrollPagesTo(pos);
      });
    };

    const onPage = makeHandler("page");
    const onCards = makeHandler("cards");
    pageBox.addEventListener("scroll", onPage, { passive: true });
    cardBox.addEventListener("scroll", onCards, { passive: true });
    return () => {
      if (frame) cancelAnimationFrame(frame);
      pageBox.removeEventListener("scroll", onPage);
      cardBox.removeEventListener("scroll", onCards);
    };
  }, [enabled, anchors, pageScrollRef, cardScrollRef, pageEls, cardEls, suppressRef]);
}
