// Ánh xạ vị trí giữa 2 pane của trang duyệt OCR. Hai pane cao khác nhau và KHÔNG tuyến tính: một
// trang toàn ảnh chiếm trọn một trang bên trái nhưng gần như không có thẻ nào bên phải, còn trang
// dày chữ thì ngược lại — nên đồng bộ cuộn theo tỉ lệ % sẽ càng cuộn sâu càng lệch. Ở đây mọi thứ
// quy về "vị trí trong tài liệu" = (trang thứ mấy, ở đâu theo chiều dọc trang đó), tính từ
// `page_idx` + `bbox` vốn đã có sẵn trong mỗi block.
//
// Tệp này CỐ Ý không đụng DOM: vitest của dự án chạy môi trường `node` (vite.config.ts không khai
// báo khối `test`) nên chỉ phần thuần này mới test tự động được — phần hình học ở useSyncScroll.ts.
import type { OcrBlock } from "../../lib/api";

/** Vị trí trong tài liệu: trang `page`, ở `frac` (0..1) tính theo chiều dọc của chính trang đó. */
export type Pos = { page: number; frac: number };

/** Neo của MỘT block. Mảng neo DÀY ĐẶC theo block_index: `anchors[i]` ứng với `blocks[i]`. */
export type Anchor = { page: number; y0: number };

export function clamp01(v: number): number {
  return v < 0 ? 0 : v > 1 ? 1 : v;
}

/**
 * Dựng bảng neo từ blocks (vốn đã theo thứ tự đọc). Bảo đảm dãy `(page, y0)` KHÔNG GIẢM — đó là
 * điều kiện để `blockAtPos` tìm nhị phân được, và cũng là điều kiện để cuộn xuôi thì pane kia
 * không giật ngược.
 */
export function buildAnchors(blocks: OcrBlock[]): Anchor[] {
  const anchors: Anchor[] = [];
  let page = -1;
  let y0 = 0;
  for (const block of blocks) {
    const p = Math.max(page, block.page_idx);
    if (p !== page) {
      page = p;
      y0 = 0; // sang trang mới → mốc chạy về đầu trang
    }
    // Block thiếu bbox kế thừa mốc của block liền trước (không có gì tốt hơn để đoán).
    // `Math.max` là chỗ trả giá cho bố cục 2 CỘT: sang cột phải, bbox tụt ngược lên đỉnh trang.
    // Thà cả cột phải neo ở đáy cột trái — vẫn ĐÚNG TRANG — còn hơn để dãy giảm rồi pane kia
    // giật ngược giữa lúc admin đang cuộn xuôi.
    if (block.bbox) y0 = Math.max(y0, clamp01(block.bbox[1] / 1000));
    anchors.push({ page, y0 });
  }
  return anchors;
}

/** Neo `a` nằm tại/trước vị trí `pos`? (`Anchor.y0` và `Pos.frac` là cùng một thang 0..1.) */
function beforeOrAt(a: Anchor, pos: Pos): boolean {
  return a.page !== pos.page ? a.page < pos.page : a.y0 <= pos.frac;
}

/** Vị trí của block thứ `index` (null nếu index nằm ngoài bảng). */
export function posOfBlock(anchors: Anchor[], index: number): Pos | null {
  const a = anchors[index];
  return a ? { page: a.page, frac: a.y0 } : null;
}

/**
 * Block CUỐI CÙNG nằm tại/trước `pos` — tức block đang chứa điểm đó theo thứ tự đọc.
 * Trả -1 khi bảng rỗng; `pos` nằm trước cả block đầu thì trả 0.
 */
export function blockAtPos(anchors: Anchor[], pos: Pos): number {
  if (anchors.length === 0) return -1;
  let lo = 0;
  let hi = anchors.length - 1;
  let ans = 0;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (beforeOrAt(anchors[mid], pos)) {
      ans = mid;
      lo = mid + 1;
    } else {
      hi = mid - 1;
    }
  }
  return ans;
}

/**
 * Index còn THẺ trong DOM gần `target` nhất, ưu tiên phía TRÊN. Cần vì cụm thu gọn thì cả một
 * quãng block không render thẻ nào — lúc đó dừng ở thẻ ngay trước cụm (đầu cụm hiện ngay dưới)
 * là chỗ đúng nhất, và ưu tiên một chiều thì cuộn mới không giật.
 */
export function nearestRegistered(sorted: number[], target: number): number | null {
  if (sorted.length === 0) return null;
  let lo = 0;
  let hi = sorted.length - 1;
  let below: number | null = null;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (sorted[mid] <= target) {
      below = sorted[mid];
      lo = mid + 1;
    } else {
      hi = mid - 1;
    }
  }
  return below ?? sorted[0];
}
