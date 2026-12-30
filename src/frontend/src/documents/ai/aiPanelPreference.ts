// Nhớ độ rộng panel Hỏi AI ở trang tài liệu (≥1024px) — chốt 01/11/2026: kéo mép trái của panel để đổi,
// một số chung cho mọi tài liệu trên máy đó. Luật lưu và kẹp ở `lib/panelWidth.ts`, dùng chung với khung
// tài liệu ở /chat.
import type { PanelWidthConfig } from "../../lib/panelWidth";

/** Bằng `w-[400px]`, độ rộng cố định trước khi kéo được. */
export const AI_PANEL_DEFAULT = 400;
export const AI_PANEL_MIN = 320;

/** Cột xem tài liệu không hẹp hơn số này khi panel đang mở.
 *  🚨 Đổi số này thì đổi cả class `lg:min-w-[30rem]` trên cột trái (DocumentDetailPage): Tailwind không
 *  ghép class từ hằng số được, nên số phải viết ở hai nơi. */
export const VIEWER_MIN = 480;

export const AI_PANEL: PanelWidthConfig = {
  key: "doc:ai-panel-width",
  defaultWidth: AI_PANEL_DEFAULT,
  min: AI_PANEL_MIN,
  neighborMin: VIEWER_MIN,
};
