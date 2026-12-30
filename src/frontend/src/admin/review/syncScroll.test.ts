// Bảng neo + tra cứu vị trí dùng cho cuộn đồng bộ 2 pane trang duyệt.
//
// Phần hình học (getBoundingClientRect) không test được: vitest của dự án chạy môi trường `node`,
// không có DOM. Nên bất biến sống còn phải khoá ở đây là dãy neo KHÔNG GIẢM — mất nó thì tìm nhị
// phân trả sai và pane kia giật ngược giữa lúc admin đang cuộn xuôi.
import { describe, expect, it } from "vitest";
import type { OcrBlock } from "../../lib/api";
import { blockAtPos, buildAnchors, nearestRegistered, posOfBlock } from "./syncScroll";

const block = (page: number, y0: number | null): OcrBlock =>
  y0 == null
    ? { type: "text", page_idx: page }
    : { type: "text", page_idx: page, bbox: [100, y0, 900, y0 + 50] };

// 0: trang 0, y0 100 · 1: trang 0, y0 400 · 2: trang 0 KHÔNG bbox · 3: trang 0, y0 200 (cột phải
// tụt ngược lên đỉnh) · 4: trang 1, y0 50 · 5: trang 1, y0 900
const BLOCKS: OcrBlock[] = [
  block(0, 100),
  block(0, 400),
  block(0, null),
  block(0, 200),
  block(1, 50),
  block(1, 900),
];
const ANCHORS = buildAnchors(BLOCKS);

describe("buildAnchors", () => {
  it("block thiếu bbox kế thừa mốc của block liền trước", () => {
    expect(ANCHORS[2]).toEqual({ page: 0, y0: 0.4 });
  });

  it("bố cục 2 cột: bbox tụt ngược lên đỉnh vẫn bị kẹp về mốc chạy, không phá thứ tự", () => {
    expect(ANCHORS[3]).toEqual({ page: 0, y0: 0.4 });
  });

  it("sang trang mới thì mốc chạy về đầu trang", () => {
    expect(ANCHORS[4]).toEqual({ page: 1, y0: 0.05 });
  });

  it("dãy (page, y0) không bao giờ giảm", () => {
    for (let i = 1; i < ANCHORS.length; i++) {
      const prev = ANCHORS[i - 1];
      const cur = ANCHORS[i];
      expect(cur.page >= prev.page).toBe(true);
      if (cur.page === prev.page) expect(cur.y0 >= prev.y0).toBe(true);
    }
  });

  it("blocks rỗng → bảng rỗng", () => {
    expect(buildAnchors([])).toEqual([]);
  });
});

describe("blockAtPos", () => {
  it("trả block cuối cùng nằm tại/trước vị trí", () => {
    expect(blockAtPos(ANCHORS, { page: 0, frac: 0.3 })).toBe(0);
    expect(blockAtPos(ANCHORS, { page: 1, frac: 0.5 })).toBe(4);
  });

  it("nhiều block cùng mốc → lấy cái CUỐI, để cuộn xuôi không lùi lại", () => {
    expect(blockAtPos(ANCHORS, { page: 0, frac: 0.5 })).toBe(3);
  });

  it("đúng đỉnh trang sau → vẫn là block cuối của trang trước (nội dung gần nhất phía trên)", () => {
    expect(blockAtPos(ANCHORS, { page: 1, frac: 0 })).toBe(3);
  });

  it("vị trí trước block đầu → block 0; quá cuối tài liệu → block cuối", () => {
    expect(blockAtPos(ANCHORS, { page: 0, frac: 0 })).toBe(0);
    expect(blockAtPos(ANCHORS, { page: 9, frac: 0.9 })).toBe(ANCHORS.length - 1);
  });

  it("bảng rỗng → -1", () => {
    expect(blockAtPos([], { page: 0, frac: 0 })).toBe(-1);
  });
});

describe("posOfBlock", () => {
  it("khứ hồi ổn định: vị trí của block nào tra ngược lại cũng ra đúng vị trí đó", () => {
    for (let i = 0; i < ANCHORS.length; i++) {
      const pos = posOfBlock(ANCHORS, i)!;
      expect(posOfBlock(ANCHORS, blockAtPos(ANCHORS, pos))).toEqual(pos);
    }
  });

  it("index ngoài bảng → null", () => {
    expect(posOfBlock(ANCHORS, 99)).toBeNull();
    expect(posOfBlock(ANCHORS, -1)).toBeNull();
  });
});

describe("nearestRegistered", () => {
  // [0,1,5,6] = block 2,3,4 nằm trong một cụm đang thu gọn nên không có thẻ trong DOM.
  const SORTED = [0, 1, 5, 6];

  it("index bị thu gọn → lùi về thẻ ngay TRÊN nó", () => {
    expect(nearestRegistered(SORTED, 3)).toBe(1);
  });

  it("index còn thẻ → chính nó", () => {
    expect(nearestRegistered(SORTED, 5)).toBe(5);
  });

  it("không có thẻ nào phía trên → lấy thẻ đầu tiên", () => {
    expect(nearestRegistered([3, 4], 1)).toBe(3);
  });

  it("quá cuối → thẻ cuối cùng", () => {
    expect(nearestRegistered(SORTED, 99)).toBe(6);
  });

  it("chưa có thẻ nào → null", () => {
    expect(nearestRegistered([], 0)).toBeNull();
  });
});
