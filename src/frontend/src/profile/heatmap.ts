// Bảng nhiệt đóng góp 12 tháng cho trang hồ sơ (/profile), tính HOÀN TOÀN ở frontend từ
// `tai_lieu[].uploaded_at` của /api/me/contributions. Không endpoint mới, không cột mới.
//
// 🚨 ĐẾM MỌI TRẠNG THÁI, kể cả `tu_choi` / `da_go_sau_duyet` / `ban_tu_go` (chốt 12/09/2026). Đây là
// trang riêng tư của chính người đóng góp và ô sáng ghi lại CÔNG SỨC ĐÃ BỎ RA, không phải phán quyết
// của admin — lọc bớt là xoá dấu vết của những lần họ đã thật sự ngồi xuống nộp bài. Phần "tài liệu
// này ra sao" đã có tab Tài liệu nói đủ.

/** Số cột của lưới — 53 tuần, đúng thói quen của lưới đóng góp kiểu GitHub. */
export const HEATMAP_WEEKS = 53;

/** Dải màu 5 mức, dẫn từ #0056b3 của site. Cố ý là hex cố định chứ không phải color-mix() như bản
 *  thiết kế: ít mức nên chênh lệch phải nhìn rõ, và không phụ thuộc hỗ trợ color-mix của trình duyệt. */
export const HEATMAP_COLORS = ["#f3f4f6", "#cfe0f1", "#8ab4e0", "#3d82c9", "#0056b3"];

export type HeatmapCell = {
  /** 'YYYY-MM-DD' theo giờ địa phương. */
  day: string;
  count: number;
  /** 0…4, tra vào HEATMAP_COLORS. */
  level: number;
  /** Ngày nằm sau hôm nay (phần đuôi của cột cuối) — vẽ trong suốt, không có tooltip. */
  future: boolean;
  title: string;
};

export type MonthLabel = { label: string; span: number };

export type Heatmap = {
  /** 53 × 7 ô, xếp THEO CỘT (cột 0 từ Chủ nhật xuống Thứ bảy, rồi sang cột 1) để khớp
   *  `grid-auto-flow: column` của lưới. */
  cells: HeatmapCell[];
  months: MonthLabel[];
  /** Tổng tài liệu rơi trong cửa sổ 53 tuần — số hiện ở tiêu đề khối. */
  total: number;
};

/** Khoá ngày theo giờ ĐỊA PHƯƠNG. Không dùng toISOString(): nó quy về UTC nên tài liệu nộp lúc 1h
 *  sáng giờ Việt Nam sẽ nhảy về ngày hôm trước. */
export function dayKey(d: Date): string {
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${m}-${day}`;
}

/** Ngưỡng TUYỆT ĐỐI, không phải phân vị: kho còn thưa (người đóng góp nhiều nhất đang ở mức vài
 *  tài liệu), chia theo phân vị sẽ khiến một ngày 1 tài liệu lúc là mức 1 lúc là mức 4. */
export function levelFor(count: number): number {
  if (count <= 0) return 0;
  if (count === 1) return 1;
  if (count === 2) return 2;
  if (count <= 4) return 3;
  return 4;
}

function viDate(d: Date): string {
  return d.toLocaleDateString("vi-VN");
}

/**
 * Dựng lưới 53×7 kết thúc ở tuần chứa `today`.
 *
 * Hàng đi từ Chủ nhật (hàng 0) xuống Thứ bảy (hàng 6) — khớp nhãn T2/T4/T6 nằm ở hàng 1/3/5 trong
 * bản thiết kế (design/user-profile/markup.html).
 */
export function buildHeatmap(isoDates: string[], today: Date = new Date()): Heatmap {
  const counts = new Map<string, number>();
  for (const iso of isoDates) {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) continue;
    const k = dayKey(d);
    counts.set(k, (counts.get(k) ?? 0) + 1);
  }

  // Ô đầu tiên = Chủ nhật của tuần chứa hôm nay, lùi tiếp 52 tuần.
  const start = new Date(today.getFullYear(), today.getMonth(), today.getDate());
  start.setDate(start.getDate() - start.getDay() - (HEATMAP_WEEKS - 1) * 7);

  const todayKey = dayKey(today);
  const cells: HeatmapCell[] = [];
  let total = 0;

  for (let col = 0; col < HEATMAP_WEEKS; col++) {
    for (let row = 0; row < 7; row++) {
      const d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + col * 7 + row);
      const key = dayKey(d);
      const future = key > todayKey;
      const count = future ? 0 : counts.get(key) ?? 0;
      total += count;
      cells.push({
        day: key,
        count,
        level: levelFor(count),
        future,
        title: future
          ? ""
          : count > 0
            ? `${count} tài liệu · ${viDate(d)}`
            : `Không có tài liệu · ${viDate(d)}`,
      });
    }
  }

  return { cells, months: monthLabels(start), total };
}

/** Nhãn tháng trên đầu lưới: gom các cột liên tiếp cùng tháng (lấy tháng của ô Chủ nhật ở đầu cột).
 *  Bỏ nhãn nào chỉ chiếm 1 cột — chữ sẽ chen vào nhãn bên cạnh. */
export function monthLabels(start: Date): MonthLabel[] {
  const out: MonthLabel[] = [];
  let current = -1;

  for (let col = 0; col < HEATMAP_WEEKS; col++) {
    const d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + col * 7);
    const m = d.getMonth();
    if (m !== current) {
      out.push({ label: `Th${m + 1}`, span: 1 });
      current = m;
    } else {
      out[out.length - 1].span += 1;
    }
  }

  return out.map((m) => (m.span > 1 ? m : { label: "", span: m.span }));
}
