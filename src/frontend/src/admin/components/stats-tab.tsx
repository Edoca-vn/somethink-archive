import { useEffect, useState } from "react";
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
import { api, type AdminStats, type DocTypeKey, type MonthlyPoint } from "../../lib/api";

const EDU_BLUE = "#0056b3";
const COLORS_USER = [EDU_BLUE, "#a8c4e8"];

// Nhãn + màu cho từng loại tài liệu THỰC TẾ (đồng bộ giữa pie phân bố và biểu đồ đường).
const DOC_META: Record<DocTypeKey, { label: string; color: string }> = {
  exam:   { label: "Đề thi",     color: "#e74c3c" },
  book:   { label: "Giáo trình", color: "#27ae60" },
  slides: { label: "Slides",     color: "#f39c12" },
  note:   { label: "Notes/Code", color: "#8e44ad" },
  link:   { label: "Link Drive", color: "#2e86de" },
  other:  { label: "Khác",       color: "#9ca3af" },
};
const DOC_ORDER: DocTypeKey[] = ["exam", "book", "slides", "note", "link", "other"];

// 6 series của biểu đồ tăng trưởng: người dùng + 5 loại tài liệu (key khớp MonthlyPoint).
const LINE_CONFIGS: { key: keyof MonthlyPoint; label: string; color: string; strokeWidth: number }[] = [
  { key: "users",  label: "Người dùng", color: EDU_BLUE,            strokeWidth: 2.5 },
  { key: "exam",   label: DOC_META.exam.label,   color: DOC_META.exam.color,   strokeWidth: 1.5 },
  { key: "book",   label: DOC_META.book.label,   color: DOC_META.book.color,   strokeWidth: 1.5 },
  { key: "slides", label: DOC_META.slides.label, color: DOC_META.slides.color, strokeWidth: 1.5 },
  { key: "note",   label: DOC_META.note.label,   color: DOC_META.note.color,   strokeWidth: 1.5 },
  { key: "link",   label: DOC_META.link.label,   color: DOC_META.link.color,   strokeWidth: 1.5 },
];

interface CustomTooltipProps {
  active?: boolean;
  payload?: Array<{ name: string; value: number; color: string; dataKey: string; payload?: MonthlyPoint }>;
  label?: string;
  monthly?: MonthlyPoint[];
}

function GrowthTooltip({ active, payload, label, monthly = [] }: CustomTooltipProps) {
  if (!active || !payload || payload.length === 0) return null;

  const monthIndex = monthly.findIndex((d) => d.month === label);
  const period = payload[0]?.payload?.period ?? label;

  return (
    <div className="bg-white border border-gray-200 shadow-lg p-3 text-sm" style={{ minWidth: 200 }}>
      <p className="font-semibold text-gray-700 mb-2 pb-2 border-b border-gray-100">{period}</p>
      {payload.map((entry) => {
        const prevVal =
          monthIndex > 0
            ? (monthly[monthIndex - 1] as unknown as Record<string, number>)[entry.dataKey]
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

// Chữ cái đầu (tối đa 2) làm avatar dự phòng khi người dùng chưa có ảnh Google.
function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[parts.length - 2][0] + parts[parts.length - 1][0]).toUpperCase();
}

// "…" khi chưa tải xong; có số thì format dấu phẩy.
const fmt = (n: number | null | undefined) => (n == null ? "…" : n.toLocaleString());

export function StatsTab() {
  const [stats, setStats] = useState<AdminStats | null>(null); // null = đang tải / lỗi
  const [activeLines, setActiveLines] = useState<Set<string>>(
    new Set(LINE_CONFIGS.map((l) => l.key))
  );

  useEffect(() => {
    let cancelled = false;
    api
      .adminStats()
      .then((s) => { if (!cancelled) setStats(s); })
      .catch(() => { /* lỗi mạng/quyền → giữ null, không phá UI */ });
    return () => { cancelled = true; };
  }, []);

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

  // ── Dữ liệu suy ra từ `stats` ───────────────────────────────────────────────
  const contribPct =
    stats && stats.total_users > 0
      ? Math.round((stats.contributors / stats.total_users) * 100)
      : null;

  const summaryCards = [
    { label: "Tổng người dùng", value: fmt(stats?.total_users), sub: stats ? `+${stats.new_users_this_month} tháng này` : " ", icon: Users, color: EDU_BLUE },
    { label: "Tổng tài liệu", value: fmt(stats?.total_documents), sub: stats ? `+${stats.new_documents_this_month} tháng này` : " ", icon: FileText, color: "#27ae60" },
    { label: "Người đóng góp", value: fmt(stats?.contributors), sub: contribPct == null ? " " : `${contribPct}% tổng users`, icon: TrendingUp, color: "#8e44ad" },
    // "Chờ duyệt" giữ mock — chưa có hệ thống phê duyệt.
    { label: "Chờ duyệt", value: "17", sub: "Cần xem xét", icon: Trophy, color: "#e67e22" },
  ];

  const userPieData = stats
    ? [
        { name: "Đã đóng góp", value: stats.user_distribution.contributed },
        { name: "Chưa đóng góp", value: stats.user_distribution.not_contributed },
      ]
    : [];

  // Chỉ hiện lát có count > 0; màu theo loại.
  const docPieData = stats
    ? DOC_ORDER
        .map((k) => ({ name: DOC_META[k].label, value: stats.doc_distribution[k] ?? 0, color: DOC_META[k].color }))
        .filter((d) => d.value > 0)
    : [];

  const monthly = stats?.monthly ?? [];
  const topContributors = stats?.top_contributors ?? [];
  const maxCount = topContributors[0]?.count ?? 1;

  return (
    <div className="space-y-6">
      {/* Summary cards */}
      <div className="grid grid-cols-4 gap-4">
        {summaryCards.map((card) => (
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
                  <Cell key={i} fill={COLORS_USER[i % COLORS_USER.length]} />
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
                {docPieData.map((entry, i) => (
                  <Cell key={i} fill={entry.color} />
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
            Tăng trưởng theo Tháng (12 tháng gần nhất)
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
          <LineChart data={monthly} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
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
            <Tooltip key="tooltip" content={<GrowthTooltip monthly={monthly} />} />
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
              {topContributors.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-sm text-gray-400">
                    {stats ? "Chưa có dữ liệu đóng góp." : "Đang tải…"}
                  </td>
                </tr>
              ) : (
                topContributors.map((user, idx) => {
                  const rank = idx + 1;
                  const pct = (user.count / maxCount) * 100;
                  return (
                    <tr key={user.id} className="border-b border-gray-50 hover:bg-gray-50 transition-colors">
                      <td className="py-2.5 px-3">
                        <span
                          className="inline-flex items-center justify-center w-6 h-6 text-xs font-bold"
                          style={{
                            color: RANK_COLORS[rank] ?? "#6b7280",
                            backgroundColor: RANK_COLORS[rank] ? RANK_COLORS[rank] + "20" : "transparent",
                            borderRadius: 2,
                          }}
                        >
                          {rank}
                        </span>
                      </td>
                      <td className="py-2.5 px-3">
                        <div className="flex items-center gap-2.5">
                          {user.avatar ? (
                            <img
                              src={user.avatar}
                              alt={user.name}
                              referrerPolicy="no-referrer"
                              className="w-7 h-7 object-cover flex-shrink-0"
                              style={{ borderRadius: 2 }}
                            />
                          ) : (
                            <div
                              className="w-7 h-7 flex items-center justify-center text-xs font-bold text-white flex-shrink-0"
                              style={{ backgroundColor: EDU_BLUE, borderRadius: 2 }}
                            >
                              {initials(user.name)}
                            </div>
                          )}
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
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
