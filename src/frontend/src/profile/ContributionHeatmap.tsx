// Lưới đóng góp 53 tuần. Cấu trúc lấy từ nhánh `isSingleYear` của bản thiết kế
// (design/user-profile/markup.html): cột nhãn thứ bên trái, hàng nhãn tháng bên trên, lưới ô vuông
// đổ theo cột, chú giải Ít → Nhiều bên dưới.
//
// Khác bản thiết kế ở ba chỗ, đều có lý do: dải màu là hex cố định dẫn từ #0056b3 thay cho
// color-mix() với màu xanh mòng két; bỏ cột nút chọn năm và nhánh lưới 4 năm (kho còn quá thưa);
// lưới nằm trong khung cuộn ngang riêng để trang không bao giờ cuộn ngang trên điện thoại.
import { HEATMAP_COLORS, type Heatmap } from "./heatmap";

// Hàng 0 là Chủ nhật nên T2/T4/T6 rơi vào hàng 1/3/5 — đúng bản thiết kế.
const NHAN_THU = ["", "T2", "", "T4", "", "T6", ""];

export function ContributionHeatmap({ data }: { data: Heatmap }) {
  return (
    <div>
      <div className="overflow-x-auto pb-1">
        {/* Lưới 53 cột không co xuống dưới ~640px mà vẫn đọc được, nên cho cuộn trong khung này. */}
        <div className="flex items-stretch gap-1.5 min-w-[640px]">
          <div
            className="flex-none w-[22px] grid gap-[2px] mt-[17px] text-[10px] leading-none text-gray-400"
            style={{ gridTemplateRows: "repeat(7, 1fr)" }}
          >
            {NHAN_THU.map((t, i) => (
              <div key={i} className="flex items-center justify-end">{t}</div>
            ))}
          </div>

          <div className="flex-1 min-w-0">
            <div
              className="grid gap-[2px] h-[13px] mb-1 text-[11px] leading-[13px] text-gray-400"
              style={{ gridTemplateColumns: "repeat(53, minmax(0, 1fr))" }}
            >
              {data.months.map((m, i) => (
                <span key={i} className="overflow-hidden whitespace-nowrap" style={{ gridColumn: `span ${m.span}` }}>
                  {m.label}
                </span>
              ))}
            </div>

            <div
              className="grid gap-[2px]"
              style={{
                gridTemplateColumns: "repeat(53, minmax(0, 1fr))",
                gridTemplateRows: "repeat(7, auto)",
                gridAutoFlow: "column",
              }}
            >
              {data.cells.map((c) => (
                <div
                  key={c.day}
                  title={c.title || undefined}
                  className="w-full rounded-[2px]"
                  style={{
                    aspectRatio: "1",
                    backgroundColor: c.future ? "transparent" : HEATMAP_COLORS[c.level],
                    outline: c.future ? "none" : "1px solid rgba(127,127,127,.07)",
                    outlineOffset: "-1px",
                  }}
                />
              ))}
            </div>
          </div>
        </div>
      </div>

      <div className="flex items-center justify-end gap-1 mt-3.5 text-[11px] text-gray-400">
        <span className="mr-0.5">Ít</span>
        {HEATMAP_COLORS.map((mau, i) => (
          <span
            key={i}
            className="w-[11px] h-[11px] rounded-[2px]"
            style={{ backgroundColor: mau, outline: "1px solid rgba(127,127,127,.07)", outlineOffset: "-1px" }}
          />
        ))}
        <span className="ml-0.5">Nhiều</span>
      </div>
    </div>
  );
}
