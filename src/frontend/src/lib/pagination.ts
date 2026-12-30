// Danh sách số trang hiện trên thanh phân trang: luôn hiện trang đầu/cuối + 2 trang quanh trang hiện
// tại, còn lại rút gọn bằng "...". Dùng chung cho lưới môn học (App.tsx) và Bảng tin (Feed.tsx).
export function getPageNumbers(current: number, total: number): (number | "...")[] {
  if (total <= 7) return Array.from({ length: total }, (_, i) => i + 1);
  const around = new Set(
    [1, total, current - 1, current, current + 1].filter((p) => p >= 1 && p <= total)
  );
  const sorted = [...around].sort((a, b) => a - b);
  const pages: (number | "...")[] = [];
  let prev = 0;
  for (const p of sorted) {
    if (p - prev > 1) pages.push("...");
    pages.push(p);
    prev = p;
  }
  return pages;
}
