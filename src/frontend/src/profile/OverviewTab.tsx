// Tab "Tổng quan" của /profile: bảng nhiệt đóng góp + dòng thời gian hoạt động theo tháng. Cả hai
// tính từ `tai_lieu` của /api/me/contributions, không gọi thêm API nào.
import { useMemo, useState } from "react";
import { FileText } from "lucide-react";
import type { DongGopResponse } from "../lib/api";
import { ContributionHeatmap } from "./ContributionHeatmap";
import { buildHeatmap } from "./heatmap";
import { groupByMonth, monthSummary } from "./activity";

const EDU_BLUE = "#0056b3";

// Số mốc tháng hiện ngay; phần còn lại nằm sau nút "Xem thêm hoạt động" như bản thiết kế.
const SO_MOC_DAU = 3;

export function OverviewTab({ data }: { data: DongGopResponse }) {
  const [moRong, setMoRong] = useState(false);

  const heatmap = useMemo(
    () => buildHeatmap(data.tai_lieu.map((d) => d.uploaded_at)),
    [data.tai_lieu],
  );
  const mocThang = useMemo(() => groupByMonth(data.tai_lieu), [data.tai_lieu]);
  const hienThi = moRong ? mocThang : mocThang.slice(0, SO_MOC_DAU);

  return (
    <div className="space-y-10">
      <section>
        <h2 className="text-base font-normal text-gray-800 mb-4">
          {heatmap.total.toLocaleString("vi-VN")} tài liệu trong 12 tháng qua
        </h2>
        <div className="bg-white border border-gray-200 rounded-lg p-4">
          <ContributionHeatmap data={heatmap} />
          {heatmap.total === 0 && (
            <p className="text-xs text-gray-400 mt-3">
              Chưa có đóng góp nào trong 12 tháng qua.
            </p>
          )}
        </div>
        <p className="text-xs text-gray-400 mt-2">
          Mỗi ô là một ngày, đếm mọi tài liệu bạn đã gửi trong ngày đó, kể cả tài liệu không được
          duyệt hoặc bạn đã tự gỡ.
        </p>
      </section>

      {mocThang.length > 0 && (
        <section>
          <h2 className="text-base font-normal text-gray-800 mb-4">Hoạt động đóng góp</h2>

          {hienThi.map((m) => (
            <div key={m.key}>
              <div className="text-sm font-semibold text-gray-700 pb-2.5 border-b border-gray-200 mb-5">
                {m.label}
              </div>

              <div className="flex gap-4 pb-6 border-l border-gray-200 ml-[15px] pl-6 relative">
                <span className="absolute -left-4 top-0 w-8 h-8 rounded-full bg-gray-100 flex items-center justify-center text-gray-400">
                  <FileText size={15} />
                </span>
                <div className="flex-1 min-w-0 pl-[26px]">
                  <div className="text-base font-semibold text-gray-800 mb-3">{monthSummary(m)}</div>
                  <div className="flex flex-col gap-2">
                    {m.courses.map((c) => (
                      // Chữ thường, KHÔNG phải link: ứng dụng chưa có URL cho một môn học (CourseModal
                      // mở bằng state trong App.tsx, không có tham số truy vấn nào để trỏ tới).
                      <div key={c.key} className="flex items-center gap-3 text-[13px]">
                        <span className="text-gray-700 truncate">{c.label}</span>
                        <span className="text-gray-400 flex-none">{c.count} tài liệu</span>
                        <span
                          className="ml-auto h-2 rounded-full flex-none"
                          style={{
                            width: `${(c.count / m.courses[0].count) * 40}%`,
                            minWidth: "24px",
                            backgroundColor: EDU_BLUE,
                          }}
                        />
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          ))}

          {mocThang.length > SO_MOC_DAU && !moRong && (
            <button
              type="button"
              onClick={() => setMoRong(true)}
              className="w-full py-2.5 rounded-lg border border-gray-200 bg-white text-sm font-medium text-gray-700 hover:bg-gray-50 transition-colors"
            >
              Xem thêm hoạt động
            </button>
          )}
        </section>
      )}
    </div>
  );
}
