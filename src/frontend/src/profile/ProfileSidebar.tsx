// Cột trái của /profile: danh tính + vài dòng meta + ba số tổng. Nằm ngoài thanh tab nên số tài
// liệu và số token đã nhận thấy được ở CẢ hai tab — người bấm từ dòng "+N token" ở /chat sang vẫn
// gặp ngay con số, dù họ rơi thẳng vào tab Tài liệu.
import { useEffect, useState, type ReactNode } from "react";
import { Pencil } from "lucide-react";
import { api, type DongGopResponse, type RawMajor } from "../lib/api";
import { useCategories, type AuthUser } from "../lib/hooks";
import { studyLines } from "../account/studyProfile";

const EDU_BLUE = "#0056b3";

/** "Tham gia từ tháng 9/2026". Chỉ tới tháng: ngày chính xác không nói thêm điều gì trên hồ sơ. */
function thangThamGia(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return `Tham gia từ tháng ${d.getMonth() + 1}/${d.getFullYear()}`;
}

function DongMeta({ children }: { children: ReactNode }) {
  return <p className="text-[13px] text-gray-500">{children}</p>;
}

function DongSo({ nhan, so, mau }: { nhan: string; so: string; mau?: string }) {
  return (
    <div className="flex items-baseline gap-2">
      <span className="text-base font-semibold" style={{ color: mau ?? "#1f2937" }}>{so}</span>
      <span className="text-[13px] text-gray-500">{nhan}</span>
    </div>
  );
}

export function ProfileSidebar({ user, tong }: { user: AuthUser; tong: DongGopResponse["tong"] }) {
  const { categories } = useCategories();
  const [majors, setMajors] = useState<RawMajor[]>([]);

  useEffect(() => {
    if (!user.majorId) return;
    let cancelled = false;
    api.majors().then((rows) => { if (!cancelled) setMajors(rows); }).catch(() => {});
    return () => { cancelled = true; };
  }, [user.majorId]);

  // 🚨 alias/thông tin học tập/createdAt đến từ /auth/me, MUỘN hơn lần render đầu (useAuth dựng user từ
  // JWT trước). Mọi dòng dưới đây phải tự ẩn khi còn null, đừng hiện khung rỗng rồi nhảy vào sau.
  // Chỉ hiện trên hồ sơ của chính mình; Trường khác thì không có dòng nào.
  const { place, cohort } = studyLines(
    user,
    categories.find((c) => c.id === user.facultyId)?.name ?? null,
    majors.find((m) => m.id === user.majorId)?.name ?? null,
  );

  return (
    <div className="space-y-4">
      <div>
        {user.avatar ? (
          <img
            src={user.avatar}
            alt=""
            className="w-28 h-28 sm:w-36 sm:h-36 rounded-full object-cover border border-gray-200"
          />
        ) : (
          <div
            className="w-28 h-28 sm:w-36 sm:h-36 rounded-full flex items-center justify-center text-white text-4xl font-semibold"
            style={{ backgroundColor: EDU_BLUE }}
          >
            {user.name.charAt(0).toUpperCase()}
          </div>
        )}
      </div>

      <div className="space-y-1">
        <h1 className="text-2xl font-bold text-gray-900 tracking-tight break-words">{user.name}</h1>
        <p className="text-sm text-gray-500 break-all">{user.email}</p>
      </div>

      <div className="space-y-1.5">
        {user.alias && <DongMeta>Bí danh: {user.alias}</DongMeta>}
        {place && <DongMeta>{place}</DongMeta>}
        {cohort && <DongMeta>{cohort}</DongMeta>}
        {user.createdAt && <DongMeta>{thangThamGia(user.createdAt)}</DongMeta>}
      </div>

      <a
        href="/account"
        className="flex items-center justify-center gap-1.5 w-full py-2 rounded border text-sm transition-colors border-gray-300 text-gray-700 hover:bg-gray-50"
      >
        <Pencil size={13} />
        Sửa hồ sơ
      </a>

      <div className="pt-4 border-t border-gray-200 space-y-2">
        <DongSo nhan="tài liệu đã gửi" so={tong.so_tai_lieu.toLocaleString("vi-VN")} />
        <DongSo nhan="đang ở thư viện" so={tong.so_da_duyet.toLocaleString("vi-VN")} />
        <DongSo
          nhan="token đã nhận"
          so={tong.token_da_nhan.toLocaleString("vi-VN")}
          mau={tong.token_da_nhan > 0 ? "#16a34a" : undefined}
        />
      </div>
    </div>
  );
}
