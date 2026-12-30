// Hộp "Tài khoản & cài đặt" của /chat — design 2a người dùng chốt 28/09/2026. Mở từ nút bánh răng ở
// chân thanh bên, mặc định vào tab Mức sử dụng.
//
// Hạn mức token trước đây nằm ở chân thanh bên; nay chuyển vào tab Mức sử dụng. Luật hiển thị giữ
// nguyên — xem `usageView.ts`.
//
// 🚨 Hai điều không được đổi khi sửa file này:
//   · KHÔNG gọi `useAuth()` ở đây: `user`, lưu bí danh, báo đã đặt mật khẩu đều đi qua prop từ
//     ChatPage (lý do ở chú thích prop `user` của ConversationList).
//   · KHÔNG gọi lại `layHanMuc()` lúc mở hộp. `hanMuc` là state của ChatPage: nạp lúc vào trang, cập
//     nhật từ event `done` của mỗi lượt. Hỏi lại backend ngay sau một lượt là đua với `_ghi_log` và
//     đọc phải sổ cũ, rồi đè con số cũ lên con số đúng.
import { useEffect, useRef, type ReactNode } from "react";
import { ChartColumnIncreasing, KeyRound, User, X } from "lucide-react";
import type { ChatHanMuc } from "../lib/api";
import type { AuthUser } from "../lib/hooks";
import { AliasSection, PasswordSection } from "../account/AccountSections";
import { UserAvatar } from "./UserAvatar";
import { usageView, type UsageMeter } from "./usageView";

export type SettingsTab = "account" | "usage" | "password";

const fmt = (n: number) => n.toLocaleString("vi-VN");

export function ChatSettingsDialog({
  user,
  hanMuc,
  tab,
  onTabChange,
  onClose,
  onSaveAlias,
  onPasswordChanged,
}: {
  user: AuthUser;
  hanMuc: ChatHanMuc | null;
  tab: SettingsTab;
  onTabChange: (tab: SettingsTab) => void;
  onClose: () => void;
  onSaveAlias: (alias: string | null) => Promise<unknown>;
  onPasswordChanged: () => void;
}) {
  const closeButton = useRef<HTMLButtonElement | null>(null);
  // Bấm chuột BẮT ĐẦU trên lớp phủ mới được tính là bấm ra ngoài. Chỉ xét `click` thì kéo bôi đen chữ
  // trong hộp rồi thả chuột ra ngoài cũng đóng hộp — `click` rơi vào tổ tiên chung là lớp phủ.
  const pressedOnScrim = useRef(false);

  // Mở hộp: đưa focus vào nút Đóng để phím Tab/Esc có chỗ bắt đầu. Đóng hộp: trả focus về nút đã mở
  // nó (bánh răng), không để người dùng bàn phím rơi về đầu trang. Chưa làm bẫy focus đầy đủ.
  useEffect(() => {
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    closeButton.current?.focus();
    return () => {
      if (opener?.isConnected) opener.focus();
    };
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      // Đang ghép chữ bằng bộ gõ tiếng Việt thì Esc là để huỷ phần đang ghép, không phải để đóng hộp.
      if (e.key === "Escape" && !e.isComposing) onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  const passwordLabel = user.hasPassword === false ? "Đặt mật khẩu" : "Đổi mật khẩu";
  const tabs: { key: SettingsTab; label: string; icon: ReactNode }[] = [
    { key: "account", label: "Tài khoản", icon: <User size={15} /> },
    { key: "usage", label: "Mức sử dụng", icon: <ChartColumnIncreasing size={15} /> },
    { key: "password", label: passwordLabel, icon: <KeyRound size={15} /> },
  ];

  return (
    <div
      className="fixed inset-0 z-40 flex items-center justify-center bg-[rgba(17,24,39,0.45)] md:p-6"
      onMouseDown={(e) => { pressedOnScrim.current = e.target === e.currentTarget; }}
      onClick={(e) => {
        if (pressedOnScrim.current && e.target === e.currentTarget) onClose();
      }}
    >
      {/* Dưới 768px (chưa có design mobile): phủ kín màn hình, ba tab xếp thành một hàng ngang. */}
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Tài khoản và cài đặt"
        className="flex flex-col md:flex-row w-full h-full md:w-[880px] md:h-[660px] md:max-w-full md:max-h-full md:rounded-lg overflow-hidden bg-white md:shadow-[0_20px_50px_rgba(0,0,0,0.22)]"
      >
        <div className="flex-none flex md:flex-col items-center md:items-stretch gap-1 md:gap-0 px-2 py-2 md:p-0 md:w-[236px] bg-gray-50 border-b md:border-b-0 md:border-r border-gray-200 overflow-x-auto">
          <div className="flex-none md:px-3 md:pt-3.5 md:pb-2.5">
            <button
              ref={closeButton}
              type="button"
              onClick={onClose}
              title="Đóng"
              aria-label="Đóng"
              className="w-[30px] h-[30px] flex items-center justify-center rounded border border-gray-200 bg-white text-gray-500 hover:bg-gray-100 hover:text-gray-700 transition-colors"
            >
              <X size={15} />
            </button>
          </div>

          <nav aria-label="Mục cài đặt" className="flex md:flex-col gap-0.5 md:px-2">
            {tabs.map((t) => {
              const active = t.key === tab;
              return (
                <button
                  key={t.key}
                  type="button"
                  onClick={() => onTabChange(t.key)}
                  aria-current={active ? "true" : undefined}
                  className={`flex items-center gap-[9px] px-2 md:px-2.5 py-2 rounded text-sm whitespace-nowrap transition-colors ${
                    active ? "bg-[#0056b315] text-[#0056b3] font-medium" : "text-gray-600 hover:bg-gray-100"
                  }`}
                >
                  <span className="flex-none max-md:hidden">{t.icon}</span>
                  {t.label}
                </button>
              );
            })}
          </nav>

          <div className="hidden md:block flex-1" />
          <div className="hidden md:flex items-center gap-[9px] p-3 border-t border-gray-200">
            <UserAvatar user={user} size={28} />
            <div className="min-w-0">
              <p className="text-xs font-medium text-gray-700 truncate">{user.name}</p>
              <p className="text-[11px] text-gray-400 truncate">{user.email}</p>
            </div>
          </div>
        </div>

        <div className="flex-1 min-w-0 overflow-y-auto px-4 py-5 md:px-[30px] md:py-[26px]">
          {tab === "account" && (
            <>
              <h2 className="text-base font-semibold text-gray-800">Tài khoản</h2>
              <div className="mt-[22px] border border-gray-200 rounded-lg p-5 flex items-center gap-3">
                <UserAvatar user={user} size={48} />
                <div className="min-w-0">
                  <p className="text-sm font-medium text-gray-800 truncate">{user.name}</p>
                  <p className="mt-0.5 text-xs text-gray-500 truncate">{user.email}</p>
                </div>
              </div>
              <div className="mt-4">
                <AliasSection alias={user.alias} onSave={onSaveAlias} />
              </div>
            </>
          )}

          {tab === "usage" && <UsagePanel hanMuc={hanMuc} />}

          {tab === "password" && (
            <>
              <h2 className="text-base font-semibold text-gray-800">{passwordLabel}</h2>
              <div className="mt-[22px]">
                <PasswordSection hasPassword={user.hasPassword} onChanged={onPasswordChanged} />
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

function UsagePanel({ hanMuc }: { hanMuc: ChatHanMuc | null }) {
  const view = usageView(hanMuc);
  return (
    <>
      <h2 className="text-base font-semibold text-gray-800">Mức sử dụng</h2>

      {view.kind === "unknown" && (
        // Đang nạp hoặc lần gọi lúc vào trang đã hỏng — không đoán một con số.
        <p className="mt-[22px] text-sm text-gray-500 leading-relaxed">
          Chưa tải được mức sử dụng. Nếu vẫn thế sau vài giây, tải lại trang để thử lại.
        </p>
      )}

      {view.kind === "unlimited" && (
        <div className="mt-[22px] border border-gray-200 rounded-lg px-4 py-3.5">
          <p className="text-sm font-medium text-gray-800">Không giới hạn</p>
          <p className="mt-0.5 text-xs text-gray-500">Tài khoản này hỏi trợ giảng không bị trừ hạn mức token.</p>
        </div>
      )}

      {view.kind === "limited" && (
        <div className="mt-[22px] space-y-[26px]">
          {/* Kho TRƯỚC miễn phí kỳ — đúng thứ tự tiêu. Chỉ có khi số dư > 0 (xem usageView). */}
          {view.bank && (
            <section>
              <SectionHeading
                title="Kho đóng góp"
                description="Token thưởng từ tài liệu bạn đóng góp. Kho được tiêu trước hạn mức miễn phí của kỳ và không bị chặn bởi trần vận hành chung, nhưng mỗi ngày chỉ rút được một suất nhất định."
              />
              <div className="mt-3 border border-gray-200 rounded-lg overflow-hidden">
                <div className="flex items-center justify-between gap-4 px-4 py-3.5">
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-gray-800">Số dư kho</p>
                    <p className="mt-0.5 text-xs text-gray-500">Tích luỹ, không đặt lại theo kỳ</p>
                  </div>
                  <span className="flex-none text-sm font-semibold text-gray-800 tabular-nums">
                    {fmt(view.bank.balance)} token
                  </span>
                </div>
                <div className="h-px bg-gray-100" />
                <MeterRow
                  title="Suất rút hôm nay"
                  hint="Đặt lại vào nửa đêm, giờ Việt Nam"
                  meter={view.bank.today}
                />
                {/* Chỉ nói khi CÓ tin để nói — người còn suất không cần đọc lời giải thích này. */}
                {view.bank.today.exhausted && (
                  <p className="px-4 pb-3.5 -mt-1 text-xs text-amber-600 leading-snug">
                    Hết suất rút kho hôm nay — đặt lại vào nửa đêm. Trong lúc đó bạn dùng hạn mức miễn phí
                    của kỳ.
                  </p>
                )}
              </div>
            </section>
          )}

          {view.term && (
            <section>
              <SectionHeading
                title="Miễn phí kỳ này"
                description="Hạn mức miễn phí áp cho mọi tài khoản trong kỳ. Được dùng khi kho đóng góp đã hết hoặc đã hết suất rút trong ngày."
              />
              <div className="mt-3 border border-gray-200 rounded-lg">
                <MeterRow title="Hạn mức kỳ này" hint="Đặt lại khi sang kỳ mới" meter={view.term} />
              </div>
            </section>
          )}

          <section>
            <SectionHeading title="Tăng hạn mức" />
            <div className="mt-3 border border-gray-200 rounded-lg px-4 py-3.5 flex items-center justify-between gap-4">
              <div className="min-w-0">
                <p className="text-sm font-medium text-gray-800">Đóng góp tài liệu vào kho</p>
                <p className="mt-0.5 text-xs text-gray-500">
                  Tài liệu được duyệt sẽ được cộng token vào kho đóng góp của bạn
                </p>
              </div>
              <a
                href="/contribute"
                className="flex-none inline-flex items-center px-3.5 py-2 rounded text-sm font-medium text-white bg-[#0056b3] hover:bg-[#004c9e] transition-colors"
              >
                Đóng góp
              </a>
            </div>
          </section>
        </div>
      )}
    </>
  );
}

function SectionHeading({ title, description }: { title: string; description?: string }) {
  return (
    <>
      <h3 className="text-sm font-semibold text-gray-800">{title}</h3>
      {description && (
        <p className="mt-[5px] text-xs leading-[1.55] text-gray-500 max-w-[480px]">{description}</p>
      )}
    </>
  );
}

/** Một dòng số + thanh. Chữ và thanh cùng đo phần CÒN LẠI (như thanh suất ngày cũ ở thanh bên): hai
 *  chỉ số cạnh nhau mà một cái đo phần còn, một cái đo phần đã dùng là cách chắc chắn gây đọc nhầm. */
function MeterRow({ title, hint, meter }: { title: string; hint: string; meter: UsageMeter }) {
  return (
    <div className="px-4 py-3.5">
      <div className="flex items-center justify-between gap-4">
        <div className="min-w-0">
          <p className="text-sm font-medium text-gray-800">{title}</p>
          <p className="mt-0.5 text-xs text-gray-500">{hint}</p>
        </div>
        <span className="flex-none text-xs text-gray-500 tabular-nums">
          Còn{" "}
          <span className={`font-semibold ${meter.exhausted ? "text-amber-600" : "text-gray-800"}`}>
            {fmt(meter.remaining)}
          </span>{" "}
          / {fmt(meter.total)} token
        </span>
      </div>
      <div className="mt-2.5 h-1.5 w-full rounded-full bg-gray-100 overflow-hidden">
        <div
          className="h-full rounded-full"
          style={{ width: `${meter.percent}%`, backgroundColor: meter.exhausted ? "#d97706" : "#0056b3" }}
        />
      </div>
    </div>
  );
}
