// Độ rộng của một khung bên phải kéo được, nhớ theo máy. Dùng chung cho khung tài liệu ở /chat
// (`chat/docPanelPreference.ts`) và panel Hỏi AI ở trang tài liệu (`documents/ai/aiPanelPreference.ts`).
//
// Chỉ lưu khi người dùng TỰ kéo, bấm phím hay nhấp đúp. Lúc CSS co khung lại (mở thanh bên, cửa sổ hẹp
// đi) thì không lưu gì: đó không phải lựa chọn của ai cả, và cửa sổ rộng lại thì khung phải về đúng độ
// rộng đã chọn. Cũng không lưu lúc mới mở khung: ai chưa từng kéo thì cứ theo mặc định, kể cả khi mặc
// định sau này đổi.
import { browserStorage, type PreferenceStorage } from "./preferenceStorage";

export type PanelWidthConfig = {
  /** Khoá localStorage. */
  key: string;
  /** Độ rộng khi chưa ai kéo; nhấp đúp hoặc phím Home quay về số này. */
  defaultWidth: number;
  min: number;
  /** Cột đứng cạnh khung không hẹp hơn số này khi khung đang mở. */
  neighborMin: number;
};

/** Một lần bấm ←/→ khi mép kéo có focus. Giữ Shift thì gấp 4. */
export const PANEL_STEP = 16;

/** Khung được rộng tới đâu mà cột bên cạnh còn đủ `neighborMin`. Nhận độ rộng ĐANG VẼ của hai cột: tổng
 *  của chúng không đổi khi kéo, chỉ đổi khi thanh bên mở/đóng hay cửa sổ đổi cỡ. */
export function maxPanelWidth(config: PanelWidthConfig, panelWidth: number, neighborWidth: number): number {
  return Math.max(config.min, Math.floor(panelWidth + neighborWidth - config.neighborMin));
}

/** Làm tròn tới px rồi kẹp vào [min, max]. Chỗ còn lại hẹp hơn mức tối thiểu thì mức tối thiểu thắng,
 *  giống CSS: `min-width` của khung thắng `width`. */
export function clampPanelWidth(config: PanelWidthConfig, width: number, max: number): number {
  return Math.max(config.min, Math.min(Math.round(width), max));
}

/** Độ rộng đã lưu. Chưa lưu, giá trị hỏng hay storage bị chặn thì ra mặc định.
 *  KHÔNG kẹp theo màn ở đây: số đã lưu có thể lớn hơn chỗ màn này đang có, CSS co khung lại lúc vẽ,
 *  còn màn rộng hơn thì vẫn dùng đủ số. */
export function loadPanelWidth(
  config: PanelWidthConfig,
  storage: PreferenceStorage | null = browserStorage(),
): number {
  try {
    const raw = storage?.getItem(config.key);
    if (raw == null) return config.defaultWidth;
    const width = Number(raw);
    return Number.isFinite(width) && width >= config.min ? Math.round(width) : config.defaultWidth;
  } catch {
    return config.defaultWidth;
  }
}

export function savePanelWidth(
  config: PanelWidthConfig,
  width: number,
  storage: PreferenceStorage | null = browserStorage(),
): void {
  try {
    storage?.setItem(config.key, String(Math.round(width)));
  } catch {
    /* xem browserStorage() trong preferenceStorage.ts */
  }
}
