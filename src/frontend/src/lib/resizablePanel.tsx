// Mép trái kéo được của một khung bên phải (≥1024px). Dùng chung cho khung tài liệu ở /chat (03/10/2026)
// và panel Hỏi AI ở trang tài liệu (01/11/2026). Luật lưu và kẹp ở `panelWidth.ts`.
//
// Khung KHÔNG được `flex-shrink-0`: thanh bên mở hay cửa sổ hẹp đi thì CSS co khung trước (cột bên cạnh
// giữ `min-width` bằng `neighborMin`), nên độ rộng đã nhớ không bị ghi đè và cửa sổ rộng lại thì khung về
// đúng độ rộng cũ. Tự viết, không lấy `react-resizable-panels` (trang duyệt OCR dùng): thư viện đó tính
// bằng phần trăm, mà khung cần giữ đúng số px qua mọi khổ màn, và nó đòi bọc lại cả cột bên cạnh.
import { useId, useRef, useState, type RefObject } from "react";
import {
  PANEL_STEP,
  clampPanelWidth,
  loadPanelWidth,
  maxPanelWidth,
  savePanelWidth,
  type PanelWidthConfig,
} from "./panelWidth";

export type ResizablePanel = ReturnType<typeof useResizablePanel>;

/** `neighborRef`: cột đứng cạnh khung, đo nó để biết khung còn kéo rộng được tới đâu. Bỏ trống thì cột
 *  bên cạnh là phần còn lại của phần tử cha (cha chỉ chứa hai cột). */
export function useResizablePanel(config: PanelWidthConfig, neighborRef?: RefObject<HTMLElement | null>) {
  // Độ rộng người dùng đã chọn. Có thể lớn hơn chỗ màn này đang có, khi đó CSS co khung lại.
  const [width, setWidth] = useState(() => loadPanelWidth(config));
  const [dragging, setDragging] = useState(false);
  // Chỉ để báo cho trình đọc màn hình. Đo lại mỗi khi mép kéo có focus hay bắt đầu một thao tác.
  const [maxWidth, setMaxWidth] = useState<number | null>(null);
  const panelRef = useRef<HTMLElement | null>(null);
  const drag = useRef<{ startX: number; startWidth: number; max: number; width: number; moved: boolean } | null>(
    null,
  );
  const panelId = useId();

  // Đo lúc BẮT ĐẦU mỗi thao tác chứ không đo một lần: thanh bên mở/đóng hay cửa sổ đổi cỡ đều làm số này
  // đổi. Gốc là độ rộng ĐANG VẼ chứ không phải `width`: lúc CSS đang co khung mà lấy `width` làm gốc thì
  // mép giật đi một quãng ngay nhịp kéo đầu tiên.
  const measure = () => {
    const el = panelRef.current;
    const panel = el?.getBoundingClientRect().width ?? width;
    const parent = el?.parentElement;
    const neighbor = neighborRef
      ? neighborRef.current?.getBoundingClientRect().width
      : parent
        ? parent.getBoundingClientRect().width - panel
        : undefined;
    const max = maxPanelWidth(config, panel, neighbor ?? config.neighborMin);
    return { current: clampPanelWidth(config, panel, max), max };
  };

  const onPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0 || !e.isPrimary) return;
    e.preventDefault();
    const { current, max } = measure();
    drag.current = { startX: e.clientX, startWidth: current, max, width: current, moved: false };
    e.currentTarget.setPointerCapture(e.pointerId);
    setMaxWidth(max);
    setDragging(true);
  };

  const endDrag = () => {
    const d = drag.current;
    if (!d) return;
    drag.current = null;
    setDragging(false);
    // Nhấn rồi nhả tại chỗ (kể cả hai nửa của cú nhấp đúp) thì không lưu gì: lưu là ghi đè độ rộng đã
    // nhớ bằng độ rộng CSS đang co.
    if (d.moved) savePanelWidth(config, d.width);
  };

  const onPointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const d = drag.current;
    if (!d) return;
    // Nút chuột đã nhả mà `pointerup` không tới (nhả ngoài cửa sổ rồi chuyển sang app khác): kết thúc,
    // đừng để khung chạy theo con trỏ khi không còn ai giữ chuột.
    if (e.buttons === 0) {
      endDrag();
      return;
    }
    // Mép nằm bên TRÁI khung: kéo sang trái là khung rộng ra.
    const next = clampPanelWidth(config, d.startWidth + d.startX - e.clientX, d.max);
    if (next === d.width) return;
    d.width = next;
    d.moved = true;
    setWidth(next);
  };

  const resetWidth = () => {
    setWidth(config.defaultWidth);
    savePanelWidth(config, config.defaultWidth);
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLDivElement>) => {
    // Home về mặc định, như nhấp đúp (mẫu "window splitter" của WAI-ARIA).
    if (e.key === "Home") {
      e.preventDefault();
      resetWidth();
      return;
    }
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    const { current, max } = measure();
    const step = PANEL_STEP * (e.shiftKey ? 4 : 1);
    const next = clampPanelWidth(config, current + (e.key === "ArrowLeft" ? step : -step), max);
    setMaxWidth(max);
    // Đã chạm giới hạn: đừng ghi đè độ rộng đã nhớ bằng độ rộng CSS đang co.
    if (next === current) return;
    setWidth(next);
    savePanelWidth(config, next);
  };

  return {
    config,
    width,
    dragging,
    maxWidth,
    panelRef,
    panelId,
    onPointerDown,
    onPointerMove,
    endDrag,
    onKeyDown,
    resetWidth,
    onFocus: () => setMaxWidth(measure().max),
  };
}

/** Mép kéo + lớp phủ lúc kéo. Đặt làm con TRỰC TIẾP của khung (khung phải `relative`). */
export function ResizeHandle({ panel, label }: { panel: ResizablePanel; label: string }) {
  const { config, width, maxWidth, dragging, panelId, endDrag } = panel;
  return (
    <>
      {/* Mép kéo: phủ đường viền trái rồi lấn 7px VÀO TRONG khung, không lấn sang cột bên cạnh vì sát đó
          thường là thanh cuộn. Mẫu "window splitter" của WAI-ARIA: Tab tới được, ←/→ đổi độ rộng. */}
      <div
        role="separator"
        aria-orientation="vertical"
        aria-controls={panelId}
        aria-label={label}
        aria-valuenow={maxWidth == null ? width : Math.min(width, maxWidth)}
        aria-valuemin={config.min}
        aria-valuemax={maxWidth ?? width}
        tabIndex={0}
        title="Kéo để đổi độ rộng · Nhấp đúp để về mặc định"
        onPointerDown={panel.onPointerDown}
        onPointerMove={panel.onPointerMove}
        onPointerUp={endDrag}
        onPointerCancel={endDrag}
        onLostPointerCapture={endDrag}
        onKeyDown={panel.onKeyDown}
        onFocus={panel.onFocus}
        onDoubleClick={panel.resetWidth}
        className="group/resize absolute inset-y-0 -left-px w-2 z-10 cursor-col-resize touch-none select-none outline-none"
      >
        {/* Rê chuột qua thì vạch hiện mờ sau 150ms (lướt ngang qua thì không chớp), đang kéo hoặc có focus
            từ bàn phím thì hiện đậm. Màu viết thẳng, không qua token: bẫy `app-*` của theme.css. */}
        <div
          className={`absolute inset-y-0 left-0 w-0.5 transition-colors ${
            dragging
              ? "bg-[#0056b3]"
              : "group-hover/resize:bg-[#0056b3]/40 group-hover/resize:delay-150 group-focus-visible/resize:bg-[#0056b3]"
          }`}
        />
      </div>
      {/* Lớp phủ trong lúc kéo: con trỏ giữ `col-resize` dù đi qua phần tử nào, và không thứ gì bên dưới
          (kể cả iframe PDF) nuốt sự kiện chuột hay bắt hover. z-[60] = --z-modal, viết số thẳng vì khối
          `:root` chứa thang z của theme.css không vào bản build (cùng bẫy với token `app-*`).
          `onPointerUp` là lưới đỡ khi mép kéo mất capture. */}
      {dragging && <div className="fixed inset-0 z-[60] cursor-col-resize" onPointerUp={endDrag} />}
    </>
  );
}
