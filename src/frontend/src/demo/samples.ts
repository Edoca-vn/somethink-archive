// 3 ảnh mẫu tính sẵn — lấy từ tập test của vi-ocr (15 đề), dựng bằng scripts/build_demo_samples.py từ
// ZIP MinerU có sẵn nên không tốn quota. File nằm ở public/demo-assets/ocr/, KHÔNG ở public/demo/ocr/:
// thư mục trùng đường dẫn trang thì nginx (try_files $uri $uri/) trả 403 thay vì mở trang.
import type { Lang } from "./i18n";

export type Sample = {
  slug: string;
  title: Record<Lang, string>;
  caption: Record<Lang, string>;
};

export const SAMPLES: Sample[] = [
  {
    slug: "giai-tich-2",
    title: { vi: "Giải tích 2", en: "Calculus 2" },
    caption: {
      vi: "Cầm tay chụp ngoài trời, giấy cong, có hình vẽ và công thức",
      en: "Hand-held outdoors, curled paper, with a figure and formulas",
    },
  },
  {
    slug: "dai-so-tuyen-tinh",
    title: { vi: "Đại số tuyến tính", en: "Linear algebra" },
    caption: {
      vi: "Chụp xiên, có bóng đổ, nhiều ma trận",
      en: "Shot at an angle, with shadows and many matrices",
    },
  },
  {
    slug: "mat-ma",
    title: { vi: "Mật mã và an toàn dữ liệu", en: "Cryptography and data security" },
    caption: {
      vi: "Chữ tiếng Việt dày đặc",
      en: "Dense Vietnamese text",
    },
  },
];

const BASE = "/demo-assets/ocr";

export const sampleImage = (slug: string) => `${BASE}/${slug}.jpg`;
export const sampleThumb = (slug: string) => `${BASE}/${slug}.thumb.jpg`;
export const sampleResult = (slug: string) => `${BASE}/${slug}.json`;
