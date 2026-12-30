// Trang hồ sơ cá nhân /profile (chốt 12/09/2026). Gom hai mặt của một người đóng góp vào một chỗ:
// "Tổng quan" (bảng nhiệt + hoạt động theo tháng) và "Tài liệu" — vốn là cả trang
// /my-contributions, nay là một tab. Đường cũ vẫn sống, main.tsx chuyển hướng sang đây.
//
// TRANG RIÊNG TƯ, chỉ hồ sơ của CHÍNH người đang đăng nhập. Không có hồ sơ công khai của người khác
// trong đợt này: /api/me/contributions cố ý KHÔNG lọc `deleted_at` (để người đóng góp thấy tài liệu
// bị từ chối của mình) nên tuyệt đối không dùng lại được cho một trang ai cũng xem được.
import { lazy, Suspense, useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { layDongGopCuaToi, tokenValid } from "../lib/api";
import type { DongGopResponse } from "../lib/api";
import { MaintenanceBanner } from "../app/components/MaintenanceBanner";
import { SiteHeader } from "../app/components/SiteHeader";
import { useAuth } from "../lib/hooks";
import { StudyProfileGate, needsStudyProfile } from "../account/StudyProfileGate";
import { ProfileSidebar } from "./ProfileSidebar";
import { ContributionsTab } from "./ContributionsTab";

// Bảng nhiệt + dòng thời gian chỉ cần khi người ta thật sự ở tab Tổng quan; người đến từ dòng
// "+N token" ở /chat rơi thẳng vào tab Tài liệu và không phải tải phần này.
const OverviewTab = lazy(() => import("./OverviewTab").then((m) => ({ default: m.OverviewTab })));

const EDU_BLUE = "#0056b3";

type Tab = "tong-quan" | "tai-lieu";

/** Tab đọc từ `?tab=` để link sâu và cú chuyển hướng từ /my-contributions đáp đúng chỗ. */
function tabTuUrl(): Tab {
  return new URLSearchParams(window.location.search).get("tab") === "tai-lieu" ? "tai-lieu" : "tong-quan";
}

export default function ProfilePage() {
  const { user, logout, saveStudyProfile } = useAuth();
  const [tab, setTab] = useState<Tab>(tabTuUrl);
  const [data, setData] = useState<DongGopResponse | null>(null);
  const [loi, setLoi] = useState<string | null>(null);

  // Gác đăng nhập. Có ?code= (vừa về từ Google) thì để useAuth() đổi lấy token trước, đừng redirect
  // giữa chừng.
  //
  // 🚨 Gác bằng `tokenValid()`, KHÔNG phải `getToken() !== null`: token hết hạn vẫn nằm nguyên trong
  // localStorage nên phép thử sự-có-mặt cho qua cửa, rồi useAuth() từ chối đúng token đó và trang
  // treo mãi ở vòng xoay — không có đường nào ra ngoài trừ tự xoá localStorage.
  useEffect(() => {
    const hasCode = new URLSearchParams(window.location.search).has("code");
    if (!tokenValid() && !hasCode) window.location.replace("/login?next=/profile");
  }, []);

  useEffect(() => {
    if (!user) return;
    let huy = false;
    layDongGopCuaToi()
      .then((r) => { if (!huy) setData(r); })
      .catch((e) => { if (!huy) setLoi(e instanceof Error ? e.message : "Không tải được hồ sơ"); });
    return () => { huy = true; };
  }, [user]);

  // Tải lại sau khi gửi kháng nghị (Đợt 14). 🚨 KHÔNG đặt `data` về null trước: vỏ trang vẽ vòng xoay
  // khi `!data`, và cả tab sẽ nháy trắng ngay dưới tay người vừa bấm Gửi. Lỗi thì giữ dữ liệu đang có.
  function reloadContributions() {
    layDongGopCuaToi().then(setData).catch(() => {});
  }

  // replaceState chứ không pushState: đổi tab không phải một bước lịch sử, nút Back phải đưa người ta
  // về trang trước đó chứ không phải về tab trước đó.
  function doiTab(t: Tab) {
    setTab(t);
    const params = new URLSearchParams(window.location.search);
    params.set("tab", t);
    window.history.replaceState({}, "", `${window.location.pathname}?${params}`);
  }

  const TAB_LIST: { key: Tab; nhan: string; dem?: number }[] = [
    { key: "tong-quan", nhan: "Tổng quan" },
    { key: "tai-lieu", nhan: "Tài liệu", dem: data?.tong.so_tai_lieu },
  ];

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col">
      <MaintenanceBanner />
      <SiteHeader user={user} onLogout={logout} active="profile" />

      <div className="flex-1">
        <div className="max-w-screen-xl mx-auto px-4 sm:px-6">
          <nav className="flex items-center gap-1 border-b border-gray-200">
            {TAB_LIST.map((t) => (
              <button
                key={t.key}
                type="button"
                onClick={() => doiTab(t.key)}
                className={`flex items-center gap-2 px-3.5 py-3 text-sm border-b-2 -mb-px transition-colors ${
                  tab === t.key
                    ? "font-semibold text-gray-900"
                    : "border-transparent text-gray-500 hover:text-gray-800"
                }`}
                style={tab === t.key ? { borderBottomColor: EDU_BLUE } : undefined}
              >
                {t.nhan}
                {t.dem !== undefined && (
                  <span className="px-1.5 py-0.5 rounded-full bg-gray-200 text-gray-600 text-[11px] leading-none">
                    {t.dem}
                  </span>
                )}
              </button>
            ))}
          </nav>

          {!user || (!data && !loi) ? (
            <div className="flex justify-center py-16">
              <Loader2 size={22} className="animate-spin" style={{ color: EDU_BLUE }} />
            </div>
          ) : loi ? (
            <p className="text-sm text-red-600 bg-red-50 border border-red-100 rounded px-4 py-3 my-8">{loi}</p>
          ) : (
            <div className="flex flex-col lg:flex-row gap-8 py-8">
              <aside className="lg:w-[296px] lg:flex-none">
                <ProfileSidebar user={user} tong={data!.tong} />
              </aside>

              <main className="flex-1 min-w-0">
                {tab === "tong-quan" ? (
                  <Suspense fallback={null}>
                    <OverviewTab data={data!} />
                  </Suspense>
                ) : (
                  <ContributionsTab data={data!} onReload={reloadContributions} />
                )}
              </main>
            </div>
          )}
        </div>
      </div>

      {needsStudyProfile(user) && <StudyProfileGate user={user} onSave={saveStudyProfile} />}
    </div>
  );
}
