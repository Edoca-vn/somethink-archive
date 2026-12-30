// Google Analytics 4 (GA4) — đếm lượt truy cập / khách của somethink.top.
// Measurement ID (G-XXXXXXX) lấy từ biến môi trường, NUNG vào bundle lúc build
// (xem build arg VITE_GA_MEASUREMENT_ID trong Dockerfile + docker-compose.prod.yml)
// → đổi ID là phải build lại frontend.
//
// Chỉ nạp khi: (1) có ID, và (2) đang ở bản build production.
//   - ID rỗng (chưa cấu hình) → không gọi mạng, không làm gì.
//   - Bản dev / localhost → bỏ qua, tránh làm nhiễu số liệu thật.
const GA_ID = (import.meta.env.VITE_GA_MEASUREMENT_ID as string | undefined)?.trim();

declare global {
  interface Window {
    dataLayer: unknown[];
    gtag: (...args: unknown[]) => void;
  }
}

export function initAnalytics(): void {
  if (!GA_ID || !import.meta.env.PROD) return;

  // Nạp thư viện gtag.js của Google.
  const s = document.createElement("script");
  s.async = true;
  s.src = `https://www.googletagmanager.com/gtag/js?id=${GA_ID}`;
  document.head.appendChild(s);

  // Đoạn khởi tạo chuẩn của GA4: phải đẩy chính `arguments` vào dataLayer.
  window.dataLayer = window.dataLayer || [];
  window.gtag = function gtag() {
    window.dataLayer.push(arguments);
  };
  window.gtag("js", new Date());
  window.gtag("config", GA_ID);
}
