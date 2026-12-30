// Hàm thuần của bố cục điện thoại trên trang tài liệu (mockup 2a/2b/2c). Tách khỏi component vì vitest chạy môi
// trường `node`, như docChat.ts.

/** Vuốt thanh kéo của sheet xuống quá mức này (px) thì đóng sheet; chưa tới thì sheet bật về chỗ cũ. */
export const SHEET_CLOSE_DRAG_PX = 80;

/** Dòng phụ dưới tên tài liệu ở header 2a. "Trang x/N" chỉ khi khung xem báo được trang đang đọc (PdfPageList);
 *  iframe PDF không báo nên chỉ còn "N trang", chưa biết số trang thì chỉ tên môn. */
export function headerSubtitle(course: string, page: number | null, pageCount: number | null): string {
  const parts = [course.trim()];
  if (pageCount) parts.push(page ? `Trang ${Math.min(page, pageCount)}/${pageCount}` : `${pageCount} trang`);
  return parts.filter(Boolean).join(" · ");
}

/** Dòng phụ của dải tài liệu thu gọn trên đầu màn hội thoại (2c). */
export function stripLine(pageCount: number | null): string {
  return pageCount ? `${pageCount} trang · Chạm để xem` : "Chạm để xem";
}

/** Tên file khi bấm "Tải file" ở menu ⋯. `file_name` người đăng đặt có thể thiếu đuôi ("ann"): điện thoại lưu ra một
 *  file không biết mở bằng gì. Thiếu thì mượn đuôi của file gốc trên server. */
export function downloadName(name: string, href: string): string {
  const last = href.split(/[?#]/)[0].split("/").pop() ?? "";
  const ext = /\.([a-z0-9]{1,8})$/i.exec(last)?.[1];
  if (!ext || name.toLowerCase().endsWith(`.${ext.toLowerCase()}`)) return name;
  return `${name}.${ext}`;
}
