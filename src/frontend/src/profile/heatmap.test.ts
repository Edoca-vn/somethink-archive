// Chạy: npm --prefix src/frontend test
import { describe, expect, it } from "vitest";
import { HEATMAP_WEEKS, buildHeatmap, dayKey, levelFor, monthLabels } from "./heatmap";

// Thứ bảy 12/09/2026 — cùng ngày với đợt dựng trang, chọn cố định để test không phụ thuộc đồng hồ.
// Thứ bảy là hàng CUỐI của cột cuối nên lưới không còn ô tương lai nào; muốn thử nhánh đó phải lấy
// một ngày giữa tuần, xem GIUA_TUAN.
const HOM_NAY = new Date(2026, 8, 12, 15, 30);
const GIUA_TUAN = new Date(2026, 8, 9, 15, 30); // thứ tư

describe("dayKey", () => {
  it("theo giờ địa phương, không quy về UTC", () => {
    // 00:30 giờ VN vẫn phải là ngày 12, toISOString() sẽ trả ngày 11.
    expect(dayKey(new Date(2026, 8, 12, 0, 30))).toBe("2026-09-12");
  });
});

describe("levelFor", () => {
  it("bậc thang tuyệt đối 0/1/2/3-4/5+", () => {
    expect([0, 1, 2, 3, 4, 5, 12].map(levelFor)).toEqual([0, 1, 2, 3, 3, 4, 4]);
  });
});

describe("buildHeatmap", () => {
  it("luôn đủ 53 cột × 7 hàng", () => {
    expect(buildHeatmap([], HOM_NAY).cells).toHaveLength(HEATMAP_WEEKS * 7);
  });

  it("ô đầu tiên là Chủ nhật, ô của hôm nay không phải tương lai", () => {
    const { cells } = buildHeatmap([], HOM_NAY);
    expect(new Date(cells[0].day + "T00:00:00").getDay()).toBe(0);
    const homNay = cells.find((c) => c.day === "2026-09-12");
    expect(homNay?.future).toBe(false);
  });

  it("ngày sau hôm nay được đánh dấu future và không có tooltip", () => {
    const { cells } = buildHeatmap([], GIUA_TUAN);
    const mai = cells.find((c) => c.day === "2026-09-10");
    expect(mai?.future).toBe(true);
    expect(mai?.title).toBe("");
    expect(cells.filter((c) => c.future)).toHaveLength(3); // 10, 11, 12 tháng 9
  });

  it("hôm nay là thứ bảy thì lưới không còn ô tương lai nào", () => {
    expect(buildHeatmap([], HOM_NAY).cells.filter((c) => c.future)).toHaveLength(0);
  });

  it("cộng dồn nhiều tài liệu trong cùng một ngày", () => {
    const { cells, total } = buildHeatmap(
      [
        new Date(2026, 8, 10, 9, 0).toISOString(),
        new Date(2026, 8, 10, 21, 0).toISOString(),
        new Date(2026, 8, 1, 8, 0).toISOString(),
      ],
      HOM_NAY,
    );
    const o = cells.find((c) => c.day === "2026-09-10");
    expect(o?.count).toBe(2);
    expect(o?.level).toBe(2);
    expect(o?.title).toBe("2 tài liệu · 10/9/2026");
    expect(total).toBe(3);
  });

  it("tài liệu cũ hơn cửa sổ 53 tuần không được tính vào tổng", () => {
    const { total } = buildHeatmap([new Date(2024, 0, 5).toISOString()], HOM_NAY);
    expect(total).toBe(0);
  });

  it("bỏ qua mốc thời gian hỏng thay vì ném lỗi", () => {
    expect(buildHeatmap(["không phải ngày"], HOM_NAY).total).toBe(0);
  });
});

describe("monthLabels", () => {
  it("tổng span đúng bằng số cột", () => {
    const start = new Date(2025, 8, 14); // một Chủ nhật
    expect(monthLabels(start).reduce((s, m) => s + m.span, 0)).toBe(HEATMAP_WEEKS);
  });

  it("tháng chỉ chiếm 1 cột thì bỏ nhãn nhưng vẫn giữ chỗ", () => {
    const months = monthLabels(new Date(2025, 8, 14));
    for (const m of months) {
      if (m.span === 1) expect(m.label).toBe("");
      else expect(m.label).toMatch(/^Th\d{1,2}$/);
    }
  });
});
