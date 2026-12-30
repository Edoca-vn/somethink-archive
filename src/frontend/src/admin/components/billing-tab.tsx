import { useEffect, useState, type ReactNode } from "react";
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from "recharts";
import { AlertTriangle } from "lucide-react";
import { api, type BillingAccount, type BillingDay, type BillingReport } from "../../lib/api";
import {
  blockedTotals,
  bottomSegment,
  compareToDailyCap,
  costBreakdown,
  dayTotal,
  decisionSummary,
  formatDate,
  formatDayMonth,
  formatTimestampDate,
  formatTokens,
  formatUsd,
  freeQuotaUsage,
  labelCallsHint,
  modelLabel,
  otherTotalUsd,
  outputWithThinking,
  repaidNote,
  splitAccounts,
  termRange,
  todaySummary,
  topSegment,
  trackedSinceNote,
  usageCountLabel,
  usageRowLabel,
  usageTokens,
  type SourceKey,
} from "../billing/billingView";

// Tab "Quota & Chi phí" (Đợt 18, khối D từ Đợt 18.1) — CHỈ ĐỌC. Mọi con số đến từ GET /api/admin/billing,
// định nghĩa ở src/backend/app/billing.py. Tab không có nút ghi nào: đo, không phanh.

const EDU_BLUE = "#0056b3";

// Ba slot đầu của bảng màu phân loại (skill dataviz), thứ tự CỐ ĐỊNH — thứ tự chính là cơ chế an toàn mù
// màu, đừng đảo. Validator trên nền trắng (16/09/2026): đạt mọi cổng cứng; aqua chỉ 2,82:1 nên biểu đồ
// BẮT BUỘC đi kèm bảng số liệu (khối <details> bên dưới). Thứ tự khai báo cũng là thứ tự chồng cột.
const SOURCES: { key: SourceKey; label: string; color: string }[] = [
  { key: "free", label: "Miễn phí kỳ", color: "#2a78d6" },
  { key: "reward", label: "Kho thưởng", color: "#eb6834" },
  { key: "admin", label: "Admin", color: "#1baf7a" },
];

const GRID_COLOR = "#eceae4";
const AXIS_COLOR = "#c3c2b7";
const TICK_COLOR = "#898781";
const SEGMENT_GAP = 2;   // khe màu nền giữa hai đoạn chồng — thay cho viền
const CORNER = 4;        // bo đầu cột, vuông ở đường gốc

const DEBT_HINT =
  "Token đã tiêu từ phần thưởng bị thu hồi mà chưa trừ xong. Trừ vào lần cấp thưởng mới, rồi vào miễn phí " +
  "kỳ mỗi khi người đó dùng chat, mỗi kỳ tối đa trọn hạn mức kỳ.";
const REPAID_HINT = "Miễn phí kỳ đã giữ lại để trả nợ thu hồi — người dùng không được dùng số token này.";
const BALANCE_HINT = "Token người dùng còn rút được từ kho: khoản trường đã hứa mà chưa chi.";

function segmentPath(x: number, y: number, w: number, h: number, r: number): string {
  if (r <= 0) return `M${x},${y}h${w}v${h}h${-w}Z`;
  return `M${x},${y + h}V${y + r}A${r},${r} 0 0 1 ${x + r},${y}H${x + w - r}A${r},${r} 0 0 1 ${x + w},${y + r}V${y + h}Z`;
}

// Một đoạn của cột chồng. Chỉ đoạn trên cùng CÓ token được bo góc; mọi đoạn trừ đoạn sát đường gốc chừa
// khe 2px ở đáy để tách khỏi đoạn bên dưới.
function segmentShape(key: SourceKey) {
  return function Segment(props: unknown) {
    const { x, y, width, height, fill, payload } = props as {
      x: number; y: number; width: number; height: number; fill: string; payload: BillingDay;
    };
    const h = height - (bottomSegment(payload) === key ? 0 : SEGMENT_GAP);
    if (!(h > 0) || !(width > 0)) return <g />;
    const r = topSegment(payload) === key ? Math.min(CORNER, h, width / 2) : 0;
    return <path d={segmentPath(x, y, width, h, r)} fill={fill} />;
  };
}

function UsageTooltip({ active, payload }: { active?: boolean; payload?: Array<{ payload: BillingDay }> }) {
  if (!active || !payload || payload.length === 0) return null;
  const day = payload[0].payload;
  const blocked = day.blocked.system + day.blocked.account;
  return (
    <div className="bg-white border border-gray-200 shadow-lg px-3 py-2 text-sm" style={{ minWidth: 240 }}>
      <p className="text-xs text-gray-500 mb-1.5">{formatDate(day.date)}</p>
      {SOURCES.map((s) => (
        <div key={s.key} className="flex items-center justify-between gap-4 py-0.5">
          <span className="flex items-center gap-2 text-xs text-gray-500">
            <span className="inline-block" style={{ width: 12, height: 2, backgroundColor: s.color }} />
            {s.label}
          </span>
          <span className="tabular-nums">
            <span className="font-semibold text-gray-900">{formatTokens(day[s.key])}</span>
            <span className="text-xs text-gray-400 ml-1.5">≈ {formatUsd(day.usd[s.key])}</span>
          </span>
        </div>
      ))}
      <div className="flex justify-between border-t border-gray-100 mt-1 pt-1">
        <span className="text-xs text-gray-500">Tổng</span>
        <span className="font-semibold text-gray-900 tabular-nums">{formatTokens(dayTotal(day))}</span>
      </div>
      {blocked > 0 && (
        <p className="text-xs text-gray-500 mt-1">
          Bị chặn: {day.blocked.system} lượt do trần chung · {day.blocked.account} lượt do hết hạn mức
        </p>
      )}
    </div>
  );
}

function Section({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return (
    <section className="bg-white border border-gray-200 p-5">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1 mb-4">
        <h3 className="text-sm font-semibold text-gray-700 uppercase tracking-wide">{title}</h3>
        {note && <span className="text-xs text-gray-400">{note}</span>}
      </div>
      {children}
    </section>
  );
}

function StatTile({ label, value, sub, detail }: { label: string; value: string; sub: string; detail?: string }) {
  return (
    <div className="bg-white border border-gray-200 p-4">
      <p className="text-xs text-gray-500">{label}</p>
      <p className="text-2xl font-semibold text-gray-900 mt-1">{value}</p>
      <p className="text-xs text-gray-400 mt-0.5">{sub}</p>
      {detail && <p className="text-xs text-gray-400">{detail}</p>}
    </div>
  );
}

function Figure({ label, value, sub, hint }: { label: string; value: string; sub?: string; hint?: string }) {
  return (
    <div>
      <p className="text-xs text-gray-500">
        {hint ? (
          <span className="border-b border-dotted border-gray-400 cursor-help" title={hint}>{label}</span>
        ) : (
          label
        )}
      </p>
      <p className="text-lg font-semibold text-gray-900 mt-0.5">{value}</p>
      {sub && <p className="text-xs text-gray-400">{sub}</p>}
    </div>
  );
}

const TH = "py-2 px-3 text-xs text-gray-500 font-semibold whitespace-nowrap";
const TD_NUM = "py-2 px-3 text-right tabular-nums whitespace-nowrap text-gray-800";

function FreeQuotaCell({ account, quota }: { account: BillingAccount; quota: number }) {
  const usage = freeQuotaUsage(account.free_used, quota);
  const note = repaidNote(account.repaid_term);
  return (
    <td className={TD_NUM}>
      {note ? (
        <span className="border-b border-dotted border-gray-400 cursor-help" title={note}>{usage}</span>
      ) : (
        usage
      )}
    </td>
  );
}

function AccountTable({
  accounts,
  quota,
  showFreeQuota,
  trackedSince,
  empty,
}: {
  accounts: BillingAccount[];
  quota: number;
  showFreeQuota: boolean;
  trackedSince: string | null;
  empty: string;
}) {
  if (accounts.length === 0) return <p className="text-sm text-gray-500">{empty}</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-gray-100">
            <th className={`${TH} text-left`}>Tài khoản</th>
            <th className={`${TH} text-left`}>Ngày tạo</th>
            <th className={`${TH} text-right`}>Tài liệu mang thưởng</th>
            <th className={`${TH} text-right`}>Đã cấp</th>
            <th className={`${TH} text-right`}>Thu hồi</th>
            <th className={`${TH} text-right`}>Đã tiêu</th>
            <th className={`${TH} text-right`}>
              <span className="border-b border-dotted border-gray-400 cursor-help" title={DEBT_HINT}>Còn phải trừ</span>
            </th>
            <th className={`${TH} text-right`}>
              <span className="border-b border-dotted border-gray-400 cursor-help" title={BALANCE_HINT}>Số dư</span>
            </th>
            <th className={`${TH} text-right`}>Cấp trong kỳ</th>
            <th className={`${TH} text-right`}>Token chat trong kỳ</th>
            {showFreeQuota && <th className={`${TH} text-right`}>Miễn phí kỳ đã dùng</th>}
            <th className={`${TH} text-right`}>
              <span className="border-b border-dotted border-gray-400 cursor-help" title={labelCallsHint(trackedSince)}>
                Gắn nhãn trong kỳ
              </span>
            </th>
          </tr>
        </thead>
        <tbody>
          {accounts.map((a) => (
            <tr key={a.id} className="border-b border-gray-50 hover:bg-gray-50 transition-colors">
              <td className="py-2 px-3 align-top">
                <div className="text-gray-800">{a.name || "—"}</div>
                <div className="text-xs text-gray-500">{a.email || "—"}</div>
              </td>
              <td className="py-2 px-3 text-gray-600 whitespace-nowrap">{formatTimestampDate(a.created_at)}</td>
              <td className={TD_NUM}>{formatTokens(a.rewarded_documents)}</td>
              <td className={TD_NUM}>{formatTokens(a.granted)}</td>
              <td className={TD_NUM}>{formatTokens(a.revoked)}</td>
              <td className={TD_NUM}>{formatTokens(a.spent)}</td>
              <td className={TD_NUM}>{formatTokens(a.debt)}</td>
              <td className={`${TD_NUM} font-semibold`}>{formatTokens(a.balance)}</td>
              <td className={TD_NUM}>{formatTokens(a.granted_term)}</td>
              <td className={TD_NUM}>{formatTokens(a.chat_tokens_term)}</td>
              {showFreeQuota && <FreeQuotaCell account={a} quota={quota} />}
              <td className={TD_NUM}>
                {a.label_calls_term > 0 ? (
                  <span
                    className="border-b border-dotted border-gray-400 cursor-help"
                    title={`≈ ${formatUsd(a.label_usd_term)}`}
                  >
                    {formatTokens(a.label_calls_term)}
                  </span>
                ) : (
                  "0"
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function OtherUsageTable({ other }: { other: BillingReport["other_usage"] }) {
  const { rows } = other.term;
  if (rows.length === 0) return <p className="text-sm text-gray-500">Chưa có lượt gọi nào trong kỳ.</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-gray-100">
            <th className={`${TH} text-left`}>Khoản</th>
            <th className={`${TH} text-right`}>Số lượt</th>
            <th className={`${TH} text-right`}>Token vào</th>
            <th className={`${TH} text-right`}>Token ra (kể cả thinking)</th>
            <th className={`${TH} text-right`}>≈ USD</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={`${r.kind}:${r.doc_type ?? ""}`} className="border-b border-gray-50">
              <td className="py-2 px-3 text-gray-800 whitespace-nowrap">{usageRowLabel(r)}</td>
              <td className={TD_NUM}>{usageCountLabel(r)}</td>
              <td className={TD_NUM}>{usageTokens(r.input_tokens, r.estimated)}</td>
              <td className={TD_NUM}>{usageTokens(outputWithThinking(r), false)}</td>
              <td className={TD_NUM}>{formatUsd(r.usd)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <td className="py-2 px-3 text-xs font-semibold text-gray-600" colSpan={4}>Tổng</td>
            <td className={`${TD_NUM} font-semibold`}>{formatUsd(otherTotalUsd(other.term))}</td>
          </tr>
        </tfoot>
      </table>
    </div>
  );
}

function Report({ report }: { report: BillingReport }) {
  const { term, limits, prices, cost, fund, usage } = report;
  const other = report.other_usage;
  const { users, admins } = splitAccounts(report.accounts);
  const today = usage.days[usage.days.length - 1];
  const blocked = blockedTotals(usage.days);

  return (
    <div className="space-y-6">
      {/* Chi phí ước tính: chat + gắn nhãn + embedding + PDF đính kèm + đọc tài liệu cho Hỏi AI */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <StatTile
          label="Ước tính trong kỳ"
          value={formatUsd(cost.term_usd + otherTotalUsd(other.term))}
          sub={costBreakdown(cost.term_usd, other.term.label_usd, other.term.embed_usd, other.term.attachment_usd,
            other.term.document_ai_usd)}
          detail={`${formatTokens(cost.term_tokens)} token chat · ${term.label}`}
        />
        <StatTile
          label="Ước tính 30 ngày gần nhất"
          value={formatUsd(cost.last_30_days_usd + otherTotalUsd(other.last_30_days))}
          sub={costBreakdown(cost.last_30_days_usd, other.last_30_days.label_usd, other.last_30_days.embed_usd,
            other.last_30_days.attachment_usd, other.last_30_days.document_ai_usd)}
          detail={`${formatTokens(cost.last_30_days_tokens)} token chat`}
        />
        <StatTile label="Giá bình quân" value={formatUsd(prices.avg_usd_per_million)} sub="cho 1 triệu token quota (vào + ra gộp)" />
      </div>
      {prices.unpriced_models.length > 0 && (
        <div className="flex items-start gap-2 border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">
          <AlertTriangle size={16} className="mt-0.5 flex-shrink-0" />
          <span>
            Chưa có giá cho model: {prices.unpriced_models.map(modelLabel).join(", ")}. Các lượt này đang tạm tính
            theo giá cao nhất — thêm giá vào GEMINI_PRICES (src/backend/app/billing.py).
          </span>
        </div>
      )}

      <Section title="A. Quỹ thưởng đóng góp" note="Chỉ tài khoản người dùng; admin tách riêng">
        <div className="space-y-4">
          <div>
            <p className="text-xs font-semibold text-gray-600 mb-2">Trong {term.label}</p>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4">
              <Figure label="Đã cấp" value={formatTokens(fund.term.granted)} />
              <Figure label="Đã thu hồi" value={formatTokens(fund.term.revoked)} />
              <Figure label="Đã tiêu từ kho" value={formatTokens(fund.term.spent)} />
              <Figure label="Trừ nợ vào miễn phí kỳ" value={formatTokens(fund.term.repaid)} hint={REPAID_HINT} />
            </div>
          </div>
          <div className="border-t border-gray-100 pt-4">
            <p className="text-xs font-semibold text-gray-600 mb-2">Luỹ kế đến hôm nay</p>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4">
              <Figure label="Đã cấp" value={formatTokens(fund.total.granted)} />
              <Figure label="Đã thu hồi" value={formatTokens(fund.total.revoked)} />
              <Figure label="Đã tiêu" value={formatTokens(fund.total.spent)} />
              <Figure label="Đã trừ nợ" value={formatTokens(fund.total.repaid)} hint={REPAID_HINT} />
              <Figure label="Còn phải trừ" value={formatTokens(fund.total.debt)} hint={DEBT_HINT} />
              <Figure
                label="Số dư còn nợ"
                value={formatTokens(fund.total.balance)}
                sub={`≈ ${formatUsd(fund.total.balance_usd)}`}
                hint={BALANCE_HINT}
              />
            </div>
          </div>
          <div className="border-l-4 px-4 py-3 text-sm text-gray-800" style={{ borderColor: EDU_BLUE, backgroundColor: `${EDU_BLUE}0d` }}>
            {fund.max_daily_draw > 0 ? (
              <>
                Sức rút tối đa một ngày: <strong>{formatTokens(fund.max_daily_draw)} token</strong> (≈{" "}
                {formatUsd(fund.max_daily_draw_usd)}) từ {fund.accounts_with_balance} tài khoản còn kho —{" "}
                {compareToDailyCap(fund.max_daily_draw, limits)} trần chung ({formatTokens(limits.daily_input)} vào +{" "}
                {formatTokens(limits.daily_output)} ra). Kho không bị trần chung chặn; mỗi tài khoản rút tối đa{" "}
                {formatTokens(limits.daily_reward_draw)} token/ngày.
              </>
            ) : (
              "Chưa tài khoản nào còn kho — không có token nào rút được ngoài trần chung."
            )}
          </div>
          {fund.admin_accounts.count > 0 && (
            <p className="text-xs text-gray-500">
              Không tính {fund.admin_accounts.count} tài khoản admin (số dư {formatTokens(fund.admin_accounts.balance)} token):
              admin không bị chặn và không tiêu kho.
            </p>
          )}
          <p className="text-sm text-gray-700">{decisionSummary(fund.decisions, term.label)}</p>
        </div>
      </Section>

      <Section title="B. Token chat 30 ngày gần nhất" note="Không đổi theo kỳ đang chọn">
        <div className="flex flex-wrap gap-4 mb-3">
          {SOURCES.map((s) => (
            <span key={s.key} className="flex items-center gap-1.5 text-xs text-gray-600">
              <span className="inline-block w-2.5 h-2.5" style={{ backgroundColor: s.color, borderRadius: 2 }} />
              {s.label}
            </span>
          ))}
        </div>
        <ResponsiveContainer width="100%" height={260}>
          <BarChart data={usage.days} margin={{ top: 8, right: 8, left: 0, bottom: 0 }} accessibilityLayer>
            <CartesianGrid vertical={false} stroke={GRID_COLOR} />
            <XAxis
              dataKey="date"
              tickFormatter={formatDayMonth}
              tick={{ fontSize: 11, fill: TICK_COLOR }}
              axisLine={{ stroke: AXIS_COLOR }}
              tickLine={false}
              interval="preserveStartEnd"
              minTickGap={16}
            />
            <YAxis
              tickFormatter={(v: number) => formatTokens(v)}
              tick={{ fontSize: 11, fill: TICK_COLOR }}
              axisLine={false}
              tickLine={false}
              allowDecimals={false}
              width={72}
            />
            <Tooltip content={<UsageTooltip />} cursor={{ fill: EDU_BLUE, fillOpacity: 0.06 }} />
            {SOURCES.map((s) => (
              <Bar
                key={s.key}
                dataKey={s.key}
                name={s.label}
                stackId="usage"
                fill={s.color}
                maxBarSize={24}
                shape={segmentShape(s.key)}
                isAnimationActive={false}
              />
            ))}
          </BarChart>
        </ResponsiveContainer>
        <p className="text-sm text-gray-700 mt-3">{todaySummary(usage.today, today, limits)}</p>
        <p className="text-xs text-gray-500 mt-1">
          Lượt bị chặn trong 30 ngày: {blocked.system} do trần chung · {blocked.account} do hết cả kho lẫn miễn phí kỳ.
        </p>
        <details className="mt-3">
          <summary className="text-xs text-gray-600 cursor-pointer select-none">Xem bảng số liệu 30 ngày</summary>
          <div className="overflow-x-auto mt-2">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-gray-100">
                  <th className={`${TH} text-left`}>Ngày</th>
                  {SOURCES.map((s) => (
                    <th key={s.key} className={`${TH} text-right`}>{s.label}</th>
                  ))}
                  <th className={`${TH} text-right`}>Tổng</th>
                  <th className={`${TH} text-right`}>≈ USD</th>
                  <th className={`${TH} text-right`}>Bị chặn (trần chung / hạn mức)</th>
                </tr>
              </thead>
              <tbody>
                {[...usage.days].reverse().map((d) => (
                  <tr key={d.date} className="border-b border-gray-50">
                    <td className="py-1.5 px-3 text-gray-600 whitespace-nowrap">{formatDate(d.date)}</td>
                    {SOURCES.map((s) => (
                      <td key={s.key} className={TD_NUM}>{formatTokens(d[s.key])}</td>
                    ))}
                    <td className={TD_NUM}>{formatTokens(dayTotal(d))}</td>
                    <td className={TD_NUM}>{formatUsd(d.usd.free + d.usd.reward + d.usd.admin)}</td>
                    <td className={TD_NUM}>{d.blocked.system} / {d.blocked.account}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      </Section>

      <Section title="C. Theo tài khoản" note={`Luỹ kế đến hôm nay; các cột "trong kỳ" theo ${term.label}`}>
        <AccountTable
          accounts={users}
          quota={limits.term_free_quota}
          showFreeQuota
          trackedSince={other.tracked_since}
          empty="Chưa tài khoản nào có thưởng, tiêu kho, token chat hay lượt gắn nhãn trong kỳ."
        />
        {admins.length > 0 && (
          <div className="mt-6">
            <h4 className="text-xs font-semibold text-gray-600 mb-2">Tài khoản admin (không bị chặn, không tiêu kho)</h4>
            <AccountTable
              accounts={admins}
              quota={limits.term_free_quota}
              showFreeQuota={false}
              trackedSince={other.tracked_since}
              empty=""
            />
          </div>
        )}
      </Section>

      <Section title="D. Gọi Gemini ngoài chat" note={`Theo ${term.label} · chỉ đo, không tính vào trần token nào`}>
        <div className="space-y-3">
          <p className="text-xs text-gray-500">{trackedSinceNote(other.tracked_since)}</p>
          {other.term.thinking_tokens > 0 && (
            <div className="flex items-start gap-2 border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">
              <AlertTriangle size={16} className="mt-0.5 flex-shrink-0" />
              <span>
                Gắn nhãn trong kỳ tốn {formatTokens(other.term.thinking_tokens)} token thinking (tính theo giá đầu ra),
                dù labeling.py đặt THINKING_BUDGET = 0 — kiểm tra lại cấu hình gắn nhãn.
              </span>
            </div>
          )}
          <OtherUsageTable other={other} />
          <p className="text-xs text-gray-500">
            Số có dấu ≈: Google không trả số token embed, nên quy từ số ký tự (
            {prices.embedding.chars_per_token.toLocaleString("vi-VN")} ký tự/token, đo trên chunk đề thi) theo giá{" "}
            {prices.embedding.model} {formatUsd(prices.embedding.input)} / 1 triệu token vào. Gắn nhãn gồm cả lượt
            người dùng không đăng tài liệu.
          </p>
        </div>
      </Section>

      <footer className="border-t border-gray-200 pt-4 space-y-1 text-xs text-gray-500">
        <p>
          <span className="font-semibold text-gray-600">Không đo:</span> tìm kiếm trên Bảng tin (mỗi lượt một câu
          ngắn, không đáng kể) · lượt chạy eval dùng chung khoá API. Các khoản này không nằm trong con số nào ở trên.
        </p>
        <p>
          <span className="font-semibold text-gray-600">Bảng giá đang dùng (mỗi 1 triệu token):</span>{" "}
          {Object.entries(prices.per_million)
            .map(([model, p]) => `${model} vào ${formatUsd(p.input)} · ra ${formatUsd(p.output)}`)
            .join("; ")}
          ; {prices.embedding.model} vào {formatUsd(prices.embedding.input)}. Bước viết lại câu hỏi tính theo giá{" "}
          {prices.rewrite_model}.
        </p>
      </footer>
    </div>
  );
}

export function BillingTab() {
  const [term, setTerm] = useState<string | undefined>(undefined); // undefined = kỳ hiện tại
  const [report, setReport] = useState<BillingReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    api
      .adminBilling(term)
      .then((r) => {
        if (cancelled) return;
        setReport(r);
        setError(null);
      })
      .catch((e: unknown) => {
        if (!cancelled) setError(e instanceof Error ? e.message : String(e));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [term]);

  if (!report) {
    return error ? (
      <div className="border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">Không tải được số liệu: {error}</div>
    ) : (
      <p className="text-sm text-gray-500">Đang tải…</p>
    );
  }

  return (
    <div className="space-y-4">
      <div className="space-y-1">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <label className="flex items-center gap-2 text-sm text-gray-600">
            Kỳ ngân sách
            <select
              className="text-sm border border-gray-300 bg-white px-2 py-1.5 text-gray-800"
              value={term ?? report.term.start}
              onChange={(e) => setTerm(e.target.value)}
              disabled={loading}
            >
              {report.terms.map((t) => (
                <option key={t.start} value={t.start} className="text-sm">
                  {t.label}
                </option>
              ))}
            </select>
          </label>
          <span className="text-sm text-gray-600">
            {termRange(report.term)}
            {report.term.free_quota_from
              ? ` · miễn phí kỳ đếm từ ${formatDate(report.term.free_quota_from)}`
              : " · kỳ này chưa có hạn mức miễn phí theo kỳ"}
          </span>
          {loading && <span className="text-xs text-gray-400">Đang tải…</span>}
        </div>
        <p className="text-xs text-gray-500">
          Token đọc thẳng từ sổ. USD là ước tính theo bảng giá Gemini, không phải hoá đơn Google.
        </p>
        {error && <p className="text-sm text-red-700">Không tải được kỳ này: {error}</p>}
      </div>
      {/* Tải lại giữ nguyên khung cũ, chỉ mờ đi — không nháy trắng, không nhảy bố cục. */}
      <div className={`transition-opacity ${loading ? "opacity-60" : ""}`}>
        <Report report={report} />
      </div>
    </div>
  );
}
