import { useState } from "react";
import {
  PieChart,
  Pie,
  Cell,
  Tooltip,
  Legend,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  ResponsiveContainer,
} from "recharts";
import { Trophy, TrendingUp, Users, FileText } from "lucide-react";

const EDU_BLUE = "#0056b3";
const COLORS_USER = [EDU_BLUE, "#a8c4e8"];
const COLORS_DOC = ["#0056b3", "#2e86de", "#54a0ff", "#74b9ff"];

const userPieData = [
  { name: "Đã đóng góp", value: 1240 },
  { name: "Chưa đóng góp", value: 3180 },
];

const docPieData = [
  { name: "Đề thi", value: 850 },
  { name: "Sách", value: 320 },
  { name: "Giáo trình & Slides", value: 640 },
  { name: "Notes & Code", value: 490 },
];

const monthlyData = [
  { month: "T1", users: 2800, exams: 520, books: 180, slides: 390, notes: 280 },
  { month: "T2", users: 3050, exams: 580, books: 200, slides: 420, notes: 310 },
  { month: "T3", users: 3200, exams: 630, books: 220, slides: 460, notes: 340 },
  { month: "T4", users: 3380, exams: 680, books: 245, slides: 490, notes: 370 },
  { month: "T5", users: 3520, exams: 720, books: 260, slides: 520, notes: 400 },
  { month: "T6", users: 3690, exams: 760, books: 275, slides: 555, notes: 430 },
  { month: "T7", users: 3810, exams: 790, books: 285, slides: 580, notes: 450 },
  { month: "T8", users: 3950, exams: 815, books: 295, slides: 605, notes: 462 },
  { month: "T9", users: 4080, exams: 828, books: 305, slides: 618, notes: 472 },
  { month: "T10", users: 4200, exams: 840, books: 315, slides: 628, notes: 480 },
  { month: "T11", users: 4340, exams: 845, books: 318, slides: 635, notes: 487 },
  { month: "T12", users: 4420, exams: 850, books: 320, slides: 640, notes: 490 },
];

const topContributors = [
  { rank: 1, name: "Nguyễn Minh Tuấn", username: "minhtuannguyen", count: 142, avatar: "NT" },
  { rank: 2, name: "Trần Thị Hoa", username: "hoatran_edu", count: 118, avatar: "TH" },
  { rank: 3, name: "Lê Văn Dũng", username: "dunglevn", count: 97, avatar: "LD" },
  { rank: 4, name: "Phạm Thùy Linh", username: "linhpham99", count: 85, avatar: "PL" },
  { rank: 5, name: "Hoàng Anh Khoa", username: "khoaha_dev", count: 73, avatar: "HK" },
  { rank: 6, name: "Võ Thị Mai", username: "maivotech", count: 68, avatar: "VM" },
  { rank: 7, name: "Đặng Quốc Bảo", username: "baodang2k3", count: 61, avatar: "DB" },
  { rank: 8, name: "Bùi Thanh Hằng", username: "hangbui_it", count: 57, avatar: "BH" },
  { rank: 9, name: "Ngô Xuân Long", username: "longxuanngo", count: 49, avatar: "NL" },
  { rank: 10, name: "Trịnh Khánh Linh", username: "linhtrinh_cs", count: 44, avatar: "TL" },
];

const LINE_CONFIGS = [
  { key: "users", label: "Người dùng", color: "#0056b3", strokeWidth: 2.5 },
  { key: "exams", label: "Đề thi", color: "#e74c3c", strokeWidth: 1.5 },
  { key: "books", label: "Sách", color: "#27ae60", strokeWidth: 1.5 },
  { key: "slides", label: "Giáo trình & Slides", color: "#f39c12", strokeWidth: 1.5 },
  { key: "notes", label: "Notes & Code", color: "#8e44ad", strokeWidth: 1.5 },
];

interface CustomTooltipProps {
  active?: boolean;
  payload?: Array<{ name: string; value: number; color: string; dataKey: string }>;
  label?: string;
}

function GrowthTooltip({ active, payload, label }: CustomTooltipProps) {
  if (!active || !payload || payload.length === 0) return null;

  const monthIndex = monthlyData.findIndex((d) => d.month === label);

  return (
    <div className="bg-white border border-gray-200 shadow-lg p-3 text-sm" style={{ minWidth: 200 }}>
      <p className="font-semibold text-gray-700 mb-2 pb-2 border-b border-gray-100">{label}/2025</p>
      {payload.map((entry) => {
        const prevVal =
          monthIndex > 0
            ? (monthlyData[monthIndex - 1] as Record<string, number>)[entry.dataKey]
            : null;
        const delta = prevVal !== null ? entry.value - prevVal : null;
        const pct = prevVal !== null && prevVal > 0 ? ((delta! / prevVal) * 100).toFixed(1) : null;
        return (
          <div key={entry.dataKey} className="flex justify-between items-center gap-4 py-0.5">
            <span className="flex items-center gap-1.5">
              <span
                className="inline-block w-2.5 h-2.5 rounded-full"
                style={{ backgroundColor: entry.color }}
              />
              <span className="text-gray-600">{entry.name}:</span>
            </span>
            <span className="text-right">
              <span className="font-semibold text-gray-800">{entry.value.toLocaleString()}</span>
              {delta !== null && (
                <span
                  className="ml-2 text-xs"
                  style={{ color: delta >= 0 ? "#16a34a" : "#dc2626" }}
                >
                  {delta >= 0 ? "+" : ""}
                  {delta.toLocaleString()} ({delta >= 0 ? "+" : ""}{pct}%)
                </span>
              )}
            </span>
          </div>
        );
      })}
    </div>
  );
}

function PieTooltip({ active, payload }: { active?: boolean; payload?: Array<{ name: string; value: number }> }) {
  if (!active || !payload || payload.length === 0) return null;
  const total = payload[0]?.value;
  return (
    <div className="bg-white border border-gray-200 shadow-lg p-2 text-sm">
      <p className="font-semibold text-gray-700">{payload[0]?.name}</p>
      <p className="text-gray-600">{total?.toLocaleString()}</p>
    </div>
  );
}

const RANK_COLORS: Record<number, string> = {
  1: "#d4a017",
  2: "#9e9e9e",
  3: "#a0522d",
};

export function StatsTab() {
  const [activeLines, setActiveLines] = useState<Set<string>>(
    new Set(LINE_CONFIGS.map((l) => l.key))
  );

  const toggleLine = (key: string) => {
    setActiveLines((prev) => {
      const next = new Set(prev);
      if (next.has(key)) {
        if (next.size === 1) return next;
        next.delete(key);
      } else {
        next.add(key);
      }
      return next;
    });
  };

  return (
    <div className="space-y-6">
      {/* Summary cards */}
      <div className="grid grid-cols-4 gap-4">
        {[
          { label: "Tổng người dùng", value: "4,420", sub: "+80 tháng này", icon: Users, color: EDU_BLUE },
          { label: "Tổng tài liệu", value: "2,300", sub: "+34 tháng này", icon: FileText, color: "#27ae60" },
          { label: "Người đóng góp", value: "1,240", sub: "28% tổng users", icon: TrendingUp, color: "#8e44ad" },
          { label: "Chờ duyệt", value: "17", sub: "Cần xem xét", icon: Trophy, color: "#e67e22" },
        ].map((card) => (
          <div key={card.label} className="bg-white border border-gray-200 p-4">
            <div className="flex items-start justify-between">
              <div>
                <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">{card.label}</p>
                <p className="text-2xl font-bold" style={{ color: card.color }}>
                  {card.value}
                </p>
                <p className="text-xs text-gray-400 mt-0.5">{card.sub}</p>
              </div>
              <div className="p-2 rounded" style={{ backgroundColor: card.color + "15" }}>
                <card.icon size={18} style={{ color: card.color }} />
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* Pie charts row */}
      <div className="grid grid-cols-2 gap-4">
        <div className="bg-white border border-gray-200 p-5">
          <h3 className="text-sm font-semibold text-gray-700 uppercase tracking-wide mb-4">
            Phân bố Người dùng
          </h3>
          <ResponsiveContainer width="100%" height={220}>
            <PieChart>
              <Pie
                key="user-pie"
                data={userPieData}
                cx="50%"
                cy="50%"
                innerRadius={55}
                outerRadius={85}
                paddingAngle={3}
                dataKey="value"
              >
                {userPieData.map((_, i) => (
                  <Cell key={i} fill={COLORS_USER[i]} />
                ))}
              </Pie>
              <Tooltip key="user-tooltip" content={<PieTooltip />} />
              <Legend
                key="user-legend"
                iconType="circle"
                iconSize={8}
                formatter={(value) => (
                  <span className="text-xs text-gray-600">{value}</span>
                )}
              />
            </PieChart>
          </ResponsiveContainer>
        </div>

        <div className="bg-white border border-gray-200 p-5">
          <h3 className="text-sm font-semibold text-gray-700 uppercase tracking-wide mb-4">
            Phân bố Tài liệu
          </h3>
          <ResponsiveContainer width="100%" height={220}>
            <PieChart>
              <Pie
                key="doc-pie"
                data={docPieData}
                cx="50%"
                cy="50%"
                innerRadius={55}
                outerRadius={85}
                paddingAngle={3}
                dataKey="value"
              >
                {docPieData.map((_, i) => (
                  <Cell key={i} fill={COLORS_DOC[i]} />
                ))}
              </Pie>
              <Tooltip key="doc-tooltip" content={<PieTooltip />} />
              <Legend
                key="doc-legend"
                iconType="circle"
                iconSize={8}
                formatter={(value) => (
                  <span className="text-xs text-gray-600">{value}</span>
                )}
              />
            </PieChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Growth line chart */}
      <div className="bg-white border border-gray-200 p-5">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-semibold text-gray-700 uppercase tracking-wide">
            Tăng trưởng theo Tháng — 2025
          </h3>
          <div className="flex gap-2 flex-wrap justify-end">
            {LINE_CONFIGS.map((l) => (
              <button
                key={l.key}
                onClick={() => toggleLine(l.key)}
                className="flex items-center gap-1.5 px-2 py-1 text-xs border transition-all"
                style={{
                  borderColor: activeLines.has(l.key) ? l.color : "#e5e7eb",
                  backgroundColor: activeLines.has(l.key) ? l.color + "12" : "transparent",
                  color: activeLines.has(l.key) ? l.color : "#9ca3af",
                }}
              >
                <span
                  className="inline-block w-2 h-2 rounded-full"
                  style={{ backgroundColor: activeLines.has(l.key) ? l.color : "#d1d5db" }}
                />
                {l.label}
              </button>
            ))}
          </div>
        </div>
        <ResponsiveContainer width="100%" height={280}>
          <LineChart data={monthlyData} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
            <CartesianGrid key="grid" strokeDasharray="3 3" stroke="#f0f0f0" />
            <XAxis
              key="xaxis"
              dataKey="month"
              tick={{ fontSize: 12, fill: "#6b7280" }}
              axisLine={{ stroke: "#e5e7eb" }}
              tickLine={false}
            />
            <YAxis
              key="yaxis"
              tick={{ fontSize: 11, fill: "#6b7280" }}
              axisLine={false}
              tickLine={false}
              tickFormatter={(v) => v >= 1000 ? `${(v / 1000).toFixed(1)}k` : v}
            />
            <Tooltip key="tooltip" content={<GrowthTooltip />} />
            {LINE_CONFIGS.filter((l) => activeLines.has(l.key)).map((l) => (
              <Line
                key={l.key}
                type="monotone"
                dataKey={l.key}
                name={l.label}
                stroke={l.color}
                strokeWidth={l.strokeWidth}
                dot={{ r: 3, fill: l.color, strokeWidth: 0 }}
                activeDot={{ r: 5, strokeWidth: 2, stroke: "#fff" }}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>

      {/* Top 10 contributors */}
      <div className="bg-white border border-gray-200 p-5">
        <h3 className="text-sm font-semibold text-gray-700 uppercase tracking-wide mb-4">
          Top 10 Người đóng góp nhiều nhất
        </h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-gray-100">
                <th className="text-left py-2 px-3 text-xs text-gray-500 font-semibold uppercase tracking-wide w-12">Hạng</th>
                <th className="text-left py-2 px-3 text-xs text-gray-500 font-semibold uppercase tracking-wide">Người dùng</th>
                <th className="text-left py-2 px-3 text-xs text-gray-500 font-semibold uppercase tracking-wide">Username</th>
                <th className="text-right py-2 px-3 text-xs text-gray-500 font-semibold uppercase tracking-wide">Tài liệu</th>
                <th className="text-right py-2 px-3 text-xs text-gray-500 font-semibold uppercase tracking-wide w-32">Tỉ lệ</th>
              </tr>
            </thead>
            <tbody>
              {topContributors.map((user) => {
                const maxCount = topContributors[0].count;
                const pct = (user.count / maxCount) * 100;
                return (
                  <tr key={user.rank} className="border-b border-gray-50 hover:bg-gray-50 transition-colors">
                    <td className="py-2.5 px-3">
                      <span
                        className="inline-flex items-center justify-center w-6 h-6 text-xs font-bold"
                        style={{
                          color: RANK_COLORS[user.rank] ?? "#6b7280",
                          backgroundColor: RANK_COLORS[user.rank]
                            ? RANK_COLORS[user.rank] + "20"
                            : "transparent",
                          borderRadius: 2,
                        }}
                      >
                        {user.rank}
                      </span>
                    </td>
                    <td className="py-2.5 px-3">
                      <div className="flex items-center gap-2.5">
                        <div
                          className="w-7 h-7 flex items-center justify-center text-xs font-bold text-white flex-shrink-0"
                          style={{ backgroundColor: EDU_BLUE, borderRadius: 2 }}
                        >
                          {user.avatar}
                        </div>
                        <span className="text-gray-800 font-medium">{user.name}</span>
                      </div>
                    </td>
                    <td className="py-2.5 px-3 text-gray-500">@{user.username}</td>
                    <td className="py-2.5 px-3 text-right font-semibold text-gray-800">
                      {user.count}
                    </td>
                    <td className="py-2.5 px-3">
                      <div className="flex items-center gap-2 justify-end">
                        <div className="flex-1 bg-gray-100 h-1.5 rounded-full overflow-hidden">
                          <div
                            className="h-full rounded-full"
                            style={{ width: `${pct}%`, backgroundColor: EDU_BLUE }}
                          />
                        </div>
                        <span className="text-xs text-gray-400 w-8 text-right">{pct.toFixed(0)}%</span>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
