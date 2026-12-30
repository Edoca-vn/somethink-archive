import { useEffect, useRef } from "react";
import { waveSlots } from "./dictation";

// Sóng lúc nói vào mic, theo ảnh ChatGPT người dùng đưa (07/10/2026): hàng chấm khi im lặng, vạch cao
// theo tiếng nói, mới nhất ở mép phải rồi trôi dần sang trái. Nó là THÔNG TIN (micro có thu được tiếng
// không), không phải trang trí ⇒ vẫn chạy khi bật giảm chuyển động.
const STEP_PX = 4; // mỗi ô: vạch 2px + khe 2px
const BAR_PX = 2;
const DOT_RADIUS_PX = 0.75;
const MIN_BAR_PX = 4;
const MAX_BAR_PX = 28;
const QUIET = 0.08; // dưới mức này vẽ chấm
const SAMPLE_MS = 70;
const MAX_SAMPLES = 600; // đủ cho khung rộng 2400px
// gray-300 / gray-500 của Tailwind v4 viết ra hex — canvas không đọc được biến CSS.
const DOT_COLOR = "#d1d5dc";
const BAR_COLOR = "#6a7282";

export function DictationWave({ readLevel }: { readLevel: () => number }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const readRef = useRef(readLevel);
  readRef.current = readLevel;

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    const samples: number[] = [];
    let width = 0;
    let height = 0;
    let peak = 0;
    let lastSample = performance.now();
    let raf = 0;

    const resize = () => {
      const dpr = window.devicePixelRatio || 1;
      width = canvas.clientWidth;
      height = canvas.clientHeight;
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    const observer = new ResizeObserver(resize);
    observer.observe(canvas);
    resize();

    const draw = (now: number) => {
      // Giữ mức cao nhất giữa hai lần lấy mẫu: một tiếng ngắn rơi giữa hai mẫu vẫn hiện thành vạch.
      peak = Math.max(peak, readRef.current());
      if (now - lastSample >= SAMPLE_MS) {
        samples.push(peak);
        if (samples.length > MAX_SAMPLES) samples.splice(0, samples.length - MAX_SAMPLES);
        peak = 0;
        lastSample = now;
      }
      // Trôi mượt giữa hai mẫu thay vì nhảy cóc từng ô 4px.
      const shift = Math.min(1, (now - lastSample) / SAMPLE_MS) * STEP_PX;
      const count = Math.floor(width / STEP_PX);
      const mid = height / 2;
      ctx.clearRect(0, 0, width, height);
      waveSlots(samples, count).forEach((level, i) => {
        const x = i * STEP_PX + STEP_PX / 2 - shift;
        if (x < 0) return;
        if (level == null || level < QUIET) {
          ctx.fillStyle = DOT_COLOR;
          ctx.beginPath();
          ctx.arc(x, mid, DOT_RADIUS_PX, 0, Math.PI * 2);
          ctx.fill();
          return;
        }
        const h = Math.max(MIN_BAR_PX, level * MAX_BAR_PX);
        ctx.fillStyle = BAR_COLOR;
        ctx.beginPath();
        ctx.roundRect(x - BAR_PX / 2, mid - h / 2, BAR_PX, h, BAR_PX / 2);
        ctx.fill();
      });
      raf = requestAnimationFrame(draw);
    };
    raf = requestAnimationFrame(draw);

    return () => {
      cancelAnimationFrame(raf);
      observer.disconnect();
    };
  }, []);

  return (
    <div className="relative flex-1 min-w-0 h-10">
      <canvas ref={canvasRef} aria-hidden="true" className="block w-full h-full" />
      <span role="status" className="sr-only">
        Đang nghe…
      </span>
    </div>
  );
}
