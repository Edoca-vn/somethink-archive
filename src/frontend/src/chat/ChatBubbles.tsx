// Bong bóng nền của /chat — thuần trang trí. Ba bộ: 1a (màn trống lúc mới vào, người dùng chốt 02/10/2026),
// 2b (màn trống khi sidebar đang mở) và 2a (đang chat) theo design chốt 28/09/2026. Keyframes và luật
// giảm-chuyển-động ở styles/theme.css (`.chat-bubble`).
import type { CSSProperties } from "react";

type Drift = "a" | "b" | "c" | "d";

type Bubble = {
  size: number;
  pos: CSSProperties;   // neo theo GÓC khung — xem chú thích ở EMPTY
  rgb?: string;         // màu "r, g, b"; bỏ trống = xanh thương hiệu #0056b3
  alpha: number;        // độ đậm ở tâm sáng
  focus: string;        // tâm sáng của radial-gradient, lệch lên trên-trái cho có khối
  fade: number;         // % bán kính nơi màu tan hết
  drift: Drift;
  dur: number;          // giây mỗi vòng
  delay?: number;       // giây; ÂM = vào trang là bóng đã ở giữa quỹ đạo, không cùng xuất phát
};

const BRAND_RGB = "0, 86, 179";

// Màn đang chat (2a): 4 bóng nhạt, neo bốn góc cột chat — đúng số đo design.
const CHAT: Bubble[] = [
  { size: 340, pos: { left: -120, top: -40 }, alpha: 0.09, focus: "36% 32%", fade: 70, drift: "a", dur: 29 },
  { size: 300, pos: { right: -90, top: 180 }, alpha: 0.08, focus: "40% 36%", fade: 70, drift: "c", dur: 34, delay: -11 },
  { size: 260, pos: { left: 40, bottom: 60 }, alpha: 0.07, focus: "38% 34%", fade: 70, drift: "b", dur: 26, delay: -6 },
  { size: 220, pos: { right: 180, bottom: -70 }, alpha: 0.06, focus: "40% 36%", fade: 70, drift: "d", dur: 21, delay: -3 },
];

// Màn trống (2b): 5 bóng đậm hơn. Design đặt chúng bằng toạ độ tuyệt đối trong khung 1240×804; ở đây
// đổi sang neo theo góc gần nhất (cùng vị trí ở đúng khổ đó) để trên màn rộng hơn bóng không dồn hết
// về nửa trái. Bóng nhỏ giữa khung neo theo %, vì nó là bóng duy nhất không thuộc về góc nào.
const EMPTY: Bubble[] = [
  { size: 360, pos: { left: -70, top: 60 }, alpha: 0.13, focus: "34% 30%", fade: 70, drift: "a", dur: 23 },
  { size: 420, pos: { right: 120, top: -80 }, alpha: 0.1, focus: "42% 40%", fade: 70, drift: "c", dur: 34, delay: -11 },
  { size: 300, pos: { left: 120, bottom: 84 }, alpha: 0.09, focus: "40% 34%", fade: 70, drift: "b", dur: 29, delay: -6 },
  { size: 340, pos: { right: 140, bottom: 34 }, alpha: 0.08, focus: "36% 32%", fade: 70, drift: "d", dur: 26, delay: -3 },
  { size: 170, pos: { left: "34%", bottom: 114 }, alpha: 0.07, focus: "38% 34%", fade: 68, drift: "b", dur: 19, delay: -8 },
];

// Màn trống lúc mới vào (1a): 8 bóng xanh/chàm/tím đậm hơn hẳn, phủ CẢ TRANG — tràn lên sau header đang
// trong suốt. Design đặt chúng trong khung 1240×780 tính cả header; neo góc như EMPTY, ba bóng giữa khung
// neo theo %.
const HERO: Bubble[] = [
  { size: 360, pos: { left: -70, top: 90 }, rgb: "96, 165, 250", alpha: 0.34, focus: "34% 30%", fade: 70, drift: "a", dur: 23 },
  { size: 280, pos: { left: 180, bottom: 70 }, rgb: "167, 139, 250", alpha: 0.3, focus: "40% 34%", fade: 70, drift: "b", dur: 29, delay: -6 },
  { size: 420, pos: { right: 0, top: -60 }, rgb: "129, 140, 248", alpha: 0.28, focus: "42% 40%", fade: 70, drift: "c", dur: 34, delay: -11 },
  { size: 340, pos: { right: -40, bottom: 40 }, rgb: "96, 165, 250", alpha: 0.26, focus: "36% 32%", fade: 70, drift: "d", dur: 26, delay: -3 },
  { size: 170, pos: { left: "34%", top: 110 }, rgb: "192, 132, 252", alpha: 0.22, focus: "38% 34%", fade: 68, drift: "b", dur: 19, delay: -8 },
  { size: 210, pos: { left: "53%", bottom: 10 }, rgb: "147, 197, 253", alpha: 0.3, focus: "40% 36%", fade: 70, drift: "a", dur: 21, delay: -14 },
  { size: 150, pos: { left: 70, bottom: -10 }, rgb: "167, 139, 250", alpha: 0.24, focus: "40% 36%", fade: 68, drift: "c", dur: 17, delay: -5 },
  { size: 120, pos: { left: "45%", top: "37%" }, rgb: "96, 165, 250", alpha: 0.2, focus: "38% 34%", fade: 66, drift: "d", dur: 15, delay: -2 },
];

const SETS: Record<"hero" | "empty" | "chat", Bubble[]> = { hero: HERO, empty: EMPTY, chat: CHAT };

/** Một lớp bóng phủ kín khung cha (`relative`). ChatPage vẽ CẢ BA lớp và chỉ đổi `visible`, để lúc
 *  chuyển màn các bộ bóng hoà vào nhau thay vì nhảy vị trí; lớp đang ẩn tự dừng animation. */
export function ChatBubbles({
  variant,
  visible,
  className = "",
}: {
  variant: "hero" | "empty" | "chat";
  visible: boolean;
  className?: string;
}) {
  return (
    <div
      aria-hidden="true"
      data-paused={visible ? undefined : ""}
      className={`chat-bubbles absolute inset-0 overflow-hidden pointer-events-none transition-opacity duration-700 motion-reduce:transition-none ${
        visible ? "opacity-100" : "opacity-0"
      } ${className}`}
    >
      {SETS[variant].map((b, i) => {
        const rgb = b.rgb ?? BRAND_RGB;
        return (
          <div
            key={i}
            className="chat-bubble"
            style={{
              ...b.pos,
              width: b.size,
              height: b.size,
              background: `radial-gradient(circle at ${b.focus}, rgba(${rgb}, ${b.alpha}), rgba(${rgb}, 0) ${b.fade}%)`,
              // Biến CSS chứ không phải `animation` inline — xem chú thích `.chat-bubble` ở theme.css.
              ["--drift" as string]: `chat-drift-${b.drift}`,
              ["--dur" as string]: `${b.dur}s`,
              ["--delay" as string]: `${b.delay ?? 0}s`,
            }}
          />
        );
      })}
    </div>
  );
}
