// Nhớ độ rộng khung tài liệu bên phải ở /chat (≥1024px) — chốt 03/10/2026: kéo mép trái của khung để
// đổi, lần sau mở lại vẫn đúng độ rộng đó trên máy đó. Luật lưu và kẹp nằm ở `lib/panelWidth.ts` (dùng
// chung với panel Hỏi AI ở trang tài liệu); file này chỉ giữ các con số của /chat.
import {
  PANEL_STEP,
  clampPanelWidth,
  loadPanelWidth,
  maxPanelWidth,
  savePanelWidth,
  type PanelWidthConfig,
} from "../lib/panelWidth";
import type { PreferenceStorage } from "../lib/preferenceStorage";

export const DOC_PANEL_WIDTH_KEY = "chat:doc-panel-width";

/** Bằng `w-[26rem]`, độ rộng cố định trước khi kéo được. */
export const DOC_PANEL_DEFAULT = 416;
export const DOC_PANEL_MIN = 320;
export const DOC_PANEL_STEP = PANEL_STEP;

/** Cột chat không hẹp hơn số này khi khung đang mở.
 *  🚨 Đổi số này thì đổi cả class `lg:min-w-[25rem]` trên `<main>` (ChatPage): Tailwind không ghép class
 *  từ hằng số được, nên số phải viết ở hai nơi. */
export const CHAT_MIN = 400;

export const DOC_PANEL: PanelWidthConfig = {
  key: DOC_PANEL_WIDTH_KEY,
  defaultWidth: DOC_PANEL_DEFAULT,
  min: DOC_PANEL_MIN,
  neighborMin: CHAT_MIN,
};

export function maxDocPanelWidth(panelWidth: number, chatWidth: number): number {
  return maxPanelWidth(DOC_PANEL, panelWidth, chatWidth);
}

export function clampDocPanelWidth(width: number, max: number): number {
  return clampPanelWidth(DOC_PANEL, width, max);
}

export function loadDocPanelWidth(storage?: PreferenceStorage | null): number {
  return loadPanelWidth(DOC_PANEL, storage);
}

export function saveDocPanelWidth(width: number, storage?: PreferenceStorage | null): void {
  savePanelWidth(DOC_PANEL, width, storage);
}
