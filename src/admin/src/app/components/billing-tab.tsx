import { useState } from "react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from "recharts";
import { Server, Cpu, AlertTriangle, TrendingUp, DollarSign, Zap } from "lucide-react";

const EDU_BLUE = "#0056b3";

const ec2MonthlyCost = [
  { month: "T7", cost: 142.3 },
  { month: "T8", cost: 138.7 },
  { month: "T9", cost: 155.2 },
  { month: "T10", cost: 161.8 },
  { month: "T11", cost: 148.4 },
  { month: "T12", cost: 167.9 },
];

const geminiMonthlyCost = [
  { month: "T7", inputTokens: 1.24, outputTokens: 4.85, cached: 0.31 },
  { month: "T8", inputTokens: 1.58, outputTokens: 5.92, cached: 0.41 },
  { month: "T9", inputTokens: 1.87, outputTokens: 7.13, cached: 0.52 },
  { month: "T10", inputTokens: 2.14, outputTokens: 8.42, cached: 0.64 },
  { month: "T11", inputTokens: 1.96, outputTokens: 7.88, cached: 0.59 },
  { month: "T12", inputTokens: 2.31, outputTokens: 9.17, cached: 0.72 },
];

const ec2Instances = [
  {
    id: "i-0a1b2c3d4e",
    type: "t3.medium",
    purpose: "Web Server (Nginx + Node.js)",
    region: "ap-southeast-1",
    state: "running",
    monthlyCost: 29.6,
    cpu: 34,
    mem: 61,
  },
  {
    id: "i-0f5e6d7c8b",
    type: "t3.large",
    purpose: "Application Server",
    region: "ap-southeast-1",
    state: "running",
    monthlyCost: 58.4,
    cpu: 52,
    mem: 78,
  },
  {
    id: "i-0g9h0i1j2k",
    type: "t3.small",
    purpose: "Worker / Background Jobs",
    region: "ap-southeast-1",
    state: "running",
    monthlyCost: 15.2,
    cpu: 18,
    mem: 44,
  },
  {
    id: "i-0l3m4n5o6p",
    type: "t3.micro",
    purpose: "Monitoring (Prometheus)",
    region: "ap-southeast-1",
    state: "running",
    monthlyCost: 8.4,
    cpu: 7,
    mem: 29,
  },
  {
    id: "i-0q7r8s9t0u",
    type: "db.t3.medium",
    purpose: "RDS PostgreSQL",
    region: "ap-southeast-1",
    state: "running",
    monthlyCost: 56.3,
    cpu: 12,
    mem: 55,
  },
];

const currentGemini = {
  model: "Gemini 2.5 Flash-Lite",
  period: "Tháng 12/2025",
  inputTokens: 231_480_000,
  outputTokens: 48_920_000,
  cachedTokens: 72_400_000,
  inputCost: 2.31,
  outputCost: 9.17,
  cachedCost: 0.72,
  requests: 184_230,
  avgLatency: "1.34s",
};

function UsageBar({ value, warn = 70, danger = 90 }: { value: number; warn?: number; danger?: number }) {
  const color = value >= danger ? "#dc2626" : value >= warn ? "#f59e0b" : "#16a34a";
  return (
    <div className="flex items-center gap-2">
      <div className="flex-1 bg-gray-100 h-1.5 rounded-full overflow-hidden">
        <div className="h-full rounded-full transition-all" style={{ width: `${value}%`, backgroundColor: color }} />
      </div>
      <span className="text-xs w-8 text-right" style={{ color }}>{value}%</span>
    </div>
  );
}

interface CostTooltipProps {
  active?: boolean;
  payload?: Array<{ name: string; value: number; color: string }>;
  label?: string;
}

function CostTooltip({ active, payload, label }: CostTooltipProps) {
  if (!active || !payload || payload.length === 0) return null;
  return (
    <div className="bg-white border border-gray-200 shadow-lg p-3 text-sm">
      <p className="font-semibold text-gray-700 mb-1">{label}/2025</p>
      {payload.map((p) => (
        <p key={p.name} className="text-gray-600">
          {p.name}: <span className="font-semibold" style={{ color: p.color }}>${p.value.toFixed(2)}</span>
        </p>
      ))}
      {payload.length > 1 && (
        <p className="text-gray-700 font-semibold border-t border-gray-100 mt-1 pt-1">
          Tổng: ${payload.reduce((s, p) => s + p.value, 0).toFixed(2)}
        </p>
      )}
    </div>
  );
}

function MetricCard({ label, value, sub, icon: Icon, color }: { label: string; value: string; sub?: string; icon: React.ElementType; color: string }) {
  return (
    <div className="bg-white border border-gray-200 p-4">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">{label}</p>
          <p className="text-xl font-bold" style={{ color }}>{value}</p>
          {sub && <p className="text-xs text-gray-400 mt-0.5">{sub}</p>}
        </div>
        <div className="p-2 rounded" style={{ backgroundColor: color + "15" }}>
          <Icon size={16} style={{ color }} />
        </div>
      </div>
    </div>
  );
}

export function BillingTab() {
  const [activeSection, setActiveSection] = useState<"ec2" | "gemini">("ec2");

  const totalEC2 = ec2Instances.reduce((s, i) => s + i.monthlyCost, 0);
  const totalGemini = currentGemini.inputCost + currentGemini.outputCost + currentGemini.cachedCost;

  return (
    <div className="space-y-6">
      {/* Section toggle */}
      <div className="flex gap-0 border border-gray-200 w-fit">
        {([
          { key: "ec2", label: "AWS EC2", icon: Server },
          { key: "gemini", label: "Gemini 2.5 Flash-Lite", icon: Zap },
        ] as const).map(({ key, label, icon: Icon }) => (
          <button
            key={key}
            onClick={() => setActiveSection(key)}
            className="flex items-center gap-2 px-5 py-2.5 text-sm font-medium transition-all"
            style={{
              backgroundColor: activeSection === key ? EDU_BLUE : "white",
              color: activeSection === key ? "white" : "#6b7280",
            }}
          >
            <Icon size={14} />
            {label}
          </button>
        ))}
      </div>

      {activeSection === "ec2" && (
        <>
          {/* EC2 summary cards */}
          <div className="grid grid-cols-4 gap-4">
            <MetricCard label="Chi phí tháng này" value={`$${totalEC2.toFixed(2)}`} sub="Tháng 12/2025" icon={DollarSign} color={EDU_BLUE} />
            <MetricCard label="Instances đang chạy" value="5" sub="ap-southeast-1" icon={Server} color="#16a34a" />
            <MetricCard label="Chi phí cao nhất" value="$58.40" sub="t3.large — App Server" icon={AlertTriangle} color="#f59e0b" />
            <MetricCard label="Tăng so với T11" value="+13.1%" sub="$148.40 → $167.90" icon={TrendingUp} color="#8e44ad" />
          </div>

          {/* EC2 cost chart */}
          <div className="bg-white border border-gray-200 p-5">
            <h3 className="text-sm font-semibold text-gray-700 uppercase tracking-wide mb-4">Chi phí EC2 theo Tháng (USD)</h3>
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={ec2MonthlyCost} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
                <CartesianGrid key="ec2-grid" strokeDasharray="3 3" stroke="#f0f0f0" />
                <XAxis key="ec2-xaxis" dataKey="month" tick={{ fontSize: 12, fill: "#6b7280" }} axisLine={{ stroke: "#e5e7eb" }} tickLine={false} />
                <YAxis key="ec2-yaxis" tick={{ fontSize: 11, fill: "#6b7280" }} axisLine={false} tickLine={false} tickFormatter={(v) => `$${v}`} />
                <Tooltip key="ec2-tooltip" content={<CostTooltip />} />
                <Bar key="ec2-cost" dataKey="cost" name="Chi phí EC2" fill={EDU_BLUE} radius={[2, 2, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>

          {/* EC2 instance table */}
          <div className="bg-white border border-gray-200 p-5">
            <h3 className="text-sm font-semibold text-gray-700 uppercase tracking-wide mb-4">
              Chi tiết Instances
            </h3>
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-100">
                  {["Instance ID", "Loại", "Mục đích", "Region", "CPU", "RAM", "Chi phí/tháng", "Trạng thái"].map((h) => (
                    <th key={h} className="text-left py-2 px-3 text-xs text-gray-500 font-semibold uppercase tracking-wide">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {ec2Instances.map((inst) => (
                  <tr key={inst.id} className="border-b border-gray-50 hover:bg-gray-50 transition-colors">
                    <td className="py-2.5 px-3 font-mono text-xs text-gray-600">{inst.id}</td>
                    <td className="py-2.5 px-3">
                      <span className="px-2 py-0.5 text-xs font-medium bg-blue-50 text-blue-700 border border-blue-100">
                        {inst.type}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 text-gray-700">{inst.purpose}</td>
                    <td className="py-2.5 px-3 text-gray-500 text-xs">{inst.region}</td>
                    <td className="py-2.5 px-3 w-28"><UsageBar value={inst.cpu} /></td>
                    <td className="py-2.5 px-3 w-28"><UsageBar value={inst.mem} /></td>
                    <td className="py-2.5 px-3 font-semibold text-gray-800">${inst.monthlyCost.toFixed(2)}</td>
                    <td className="py-2.5 px-3">
                      <span className="inline-flex items-center gap-1.5 text-xs text-green-700">
                        <span className="w-1.5 h-1.5 rounded-full bg-green-500 inline-block" />
                        Running
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr className="border-t-2 border-gray-200">
                  <td colSpan={6} className="py-2.5 px-3 text-sm font-semibold text-gray-700">Tổng cộng</td>
                  <td className="py-2.5 px-3 font-bold text-gray-900" style={{ color: EDU_BLUE }}>${totalEC2.toFixed(2)}</td>
                  <td />
                </tr>
              </tfoot>
            </table>
          </div>
        </>
      )}

      {activeSection === "gemini" && (
        <>
          {/* Gemini summary cards */}
          <div className="grid grid-cols-4 gap-4">
            <MetricCard label="Chi phí tổng" value={`$${totalGemini.toFixed(2)}`} sub={currentGemini.period} icon={DollarSign} color={EDU_BLUE} />
            <MetricCard label="Tổng requests" value={currentGemini.requests.toLocaleString()} sub="~6,140/ngày" icon={Cpu} color="#16a34a" />
            <MetricCard label="Latency trung bình" value={currentGemini.avgLatency} sub="p50 measured" icon={Zap} color="#f59e0b" />
            <MetricCard label="Token đầu vào" value={`${(currentGemini.inputTokens / 1e6).toFixed(1)}M`} sub="+ cache hit" icon={TrendingUp} color="#8e44ad" />
          </div>

          {/* Gemini cost chart */}
          <div className="bg-white border border-gray-200 p-5">
            <h3 className="text-sm font-semibold text-gray-700 uppercase tracking-wide mb-4">
              Chi phí Gemini 2.5 Flash-Lite theo Tháng (USD)
            </h3>
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={geminiMonthlyCost} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
                <CartesianGrid key="gem-grid" strokeDasharray="3 3" stroke="#f0f0f0" />
                <XAxis key="gem-xaxis" dataKey="month" tick={{ fontSize: 12, fill: "#6b7280" }} axisLine={{ stroke: "#e5e7eb" }} tickLine={false} />
                <YAxis key="gem-yaxis" tick={{ fontSize: 11, fill: "#6b7280" }} axisLine={false} tickLine={false} tickFormatter={(v) => `$${v}`} />
                <Tooltip key="gem-tooltip" content={<CostTooltip />} />
                <Legend key="gem-legend" iconType="square" iconSize={8} formatter={(v) => <span className="text-xs text-gray-600">{v}</span>} />
                <Bar key="gem-input" dataKey="inputTokens" name="Input tokens" fill={EDU_BLUE} stackId="a" radius={[0, 0, 0, 0]} />
                <Bar key="gem-output" dataKey="outputTokens" name="Output tokens" fill="#54a0ff" stackId="a" radius={[0, 0, 0, 0]} />
                <Bar key="gem-cached" dataKey="cached" name="Cached tokens" fill="#a8c4e8" stackId="a" radius={[2, 2, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>

          {/* Gemini breakdown */}
          <div className="bg-white border border-gray-200 p-5">
            <h3 className="text-sm font-semibold text-gray-700 uppercase tracking-wide mb-4">
              Chi tiết Token & Chi phí — {currentGemini.period}
            </h3>
            <div className="grid grid-cols-3 gap-4 mb-6">
              {[
                {
                  label: "Input Tokens",
                  tokens: currentGemini.inputTokens,
                  cost: currentGemini.inputCost,
                  rate: "$0.01 / 1M tokens",
                  color: EDU_BLUE,
                },
                {
                  label: "Output Tokens",
                  tokens: currentGemini.outputTokens,
                  cost: currentGemini.outputCost,
                  rate: "$0.04 / 1M tokens (non-thinking)",
                  color: "#2e86de",
                },
                {
                  label: "Cached Tokens",
                  tokens: currentGemini.cachedTokens,
                  cost: currentGemini.cachedCost,
                  rate: "$0.01 / 1M tokens",
                  color: "#74b9ff",
                },
              ].map((item) => (
                <div key={item.label} className="border border-gray-100 p-4 bg-gray-50">
                  <p className="text-xs text-gray-500 uppercase tracking-wide mb-2">{item.label}</p>
                  <p className="text-lg font-bold" style={{ color: item.color }}>
                    {(item.tokens / 1e6).toFixed(1)}M
                  </p>
                  <p className="text-sm font-semibold text-gray-800 mt-1">${item.cost.toFixed(2)}</p>
                  <p className="text-xs text-gray-400 mt-0.5">{item.rate}</p>
                </div>
              ))}
            </div>
            <div className="border-t border-gray-100 pt-4 flex items-center justify-between">
              <div>
                <p className="text-xs text-gray-500 uppercase tracking-wide">Model</p>
                <p className="font-semibold text-gray-800">{currentGemini.model}</p>
                <p className="text-xs text-gray-400">Google DeepMind · Multimodal</p>
              </div>
              <div className="text-right">
                <p className="text-xs text-gray-500 uppercase tracking-wide">Tổng chi phí tháng</p>
                <p className="text-2xl font-bold" style={{ color: EDU_BLUE }}>${totalGemini.toFixed(2)}</p>
                <p className="text-xs text-gray-400">{currentGemini.period}</p>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
