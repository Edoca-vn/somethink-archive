// Tab "Mức sử dụng" trong hộp Tài khoản & cài đặt: đọc `ChatHanMuc` thành thứ để vẽ.
//
// 🚨 Luật hiển thị giữ nguyên từ thanh bên cũ (Đợt 3, 5, 18.2), chỉ đổi chỗ hiện:
//   · Kho đóng góp và miễn phí kỳ là HAI số riêng, luật chặn khác nhau — không bao giờ gộp thành một.
//   · Kho chỉ hiện khi `so_du > 0`. Người đang nợ (kho âm, Đợt 18.2) chỉ thấy số miễn phí kỳ tụt
//     xuống, "không thêm gì phía người dùng"; người chưa đóng góp thì không cần một dòng "0 token".
//   · Chữ và thanh cùng đo phần CÒN LẠI. Suất ngày vẽ theo `con_hom_nay` (backend đã kẹp và tính
//     sẵn), đừng tính lại từ `da_rut_hom_nay`.
import type { ChatHanMuc } from "../lib/api";

export type UsageMeter = {
  remaining: number;
  total: number;
  percent: number;     // phần CÒN LẠI, 0–100
  exhausted: boolean;  // hết ⇒ thanh đổi màu hổ phách
};

export type BankUsage = { balance: number; today: UsageMeter };

export type UsageView =
  | { kind: "unknown" }       // đang nạp, hoặc lần gọi lúc vào trang hỏng — không đoán số
  | { kind: "unlimited" }     // admin
  | { kind: "limited"; bank: BankUsage | null; term: UsageMeter | null };

export function remainingPercent(remaining: number, total: number): number {
  if (!(total > 0) || !Number.isFinite(remaining)) return 0;
  return Math.max(0, Math.min(100, (remaining / total) * 100));
}

function meter(remaining: number, total: number): UsageMeter {
  return { remaining, total, percent: remainingPercent(remaining, total), exhausted: remaining <= 0 };
}

export function usageView(hanMuc: ChatHanMuc | null): UsageView {
  if (!hanMuc) return { kind: "unknown" };
  if (hanMuc.khong_gioi_han) return { kind: "unlimited" };
  // `thuong` thiếu hẳn (undefined) cũng coi như chưa có gì — xem `ChatHanMuc`.
  const t = hanMuc.thuong;
  return {
    kind: "limited",
    bank: t && t.so_du > 0 ? { balance: t.so_du, today: meter(t.con_hom_nay, t.tran_ngay) } : null,
    term: hanMuc.ky ? meter(hanMuc.ky.con_lai, hanMuc.ky.tran) : null,
  };
}
