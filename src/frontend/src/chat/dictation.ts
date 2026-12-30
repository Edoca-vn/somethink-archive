// Nhập bằng giọng nói qua Web Speech API của trình duyệt (chốt 07/10/2026): chỉ frontend, không gọi
// backend, không trừ hạn mức. Đổi lại tiếng nói đi qua máy chủ của hãng trình duyệt (Chrome → Google)
// và Firefox không có API này ⇒ ô nhập ẩn mic. File này chỉ giữ phần thuần để test được; vòng đời
// của một lượt nghe nằm ở `useDictation.ts`, sóng âm ở `DictationWave.tsx`.

/** Phần nhỏ của `SpeechRecognition` mà ô nhập dùng. Tự khai báo thay vì dựa vào lib.dom: kiểu ở đó
 *  thiếu hẳn bản `webkit` mà Chrome/Safari đang dùng. */
export interface Recognition {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((e: { results: TranscriptResults }) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  onsoundstart: (() => void) | null;
  onsoundend: (() => void) | null;
  /** Chrome (đo trên bản 154) nhận thêm một track micro để nghe đúng luồng đó; trình duyệt cũ bỏ qua
   *  tham số và tự mở micro riêng. */
  start(track?: MediaStreamTrack): void;
  stop(): void;
  abort(): void;
}

export type RecognitionCtor = new () => Recognition;

/** Hình dạng của `event.results`: danh sách kết quả, mỗi kết quả có `isFinal` và các phương án mà
 *  phương án đầu (`[0]`) là phương án tốt nhất. */
export interface TranscriptResults {
  readonly length: number;
  readonly [i: number]: { readonly isFinal: boolean; readonly [alt: number]: { readonly transcript: string } };
}

/** Constructor nhận giọng của trình duyệt, hoặc `null` nếu không dùng được. Trang phải là secure
 *  context (https hay localhost): mở dev qua IP LAN bằng http thì Chrome vẫn có constructor nhưng lượt
 *  nghe nào cũng hỏng `not-allowed` ⇒ coi như không có, ẩn mic luôn.
 *
 *  Gọi lại ở mỗi lần render và mỗi lần bấm, KHÔNG cache — rẻ, và để lúc kiểm thử thay được
 *  constructor bằng bản giả ngay trên trang đang mở. */
export function getSpeechRecognition(): RecognitionCtor | null {
  if (typeof window === "undefined" || !window.isSecureContext) return null;
  const w = window as unknown as { SpeechRecognition?: RecognitionCtor; webkitSpeechRecognition?: RecognitionCtor };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

/** Chữ nghe được tới lúc này: mọi phần đã chốt rồi tới phần còn tạm. Ghép lại từ đầu danh sách ở MỖI
 *  sự kiện (không cộng dồn từng mẩu) — phần tạm bị trình duyệt sửa liên tục, cộng dồn là lặp chữ. */
export function collectTranscript(results: TranscriptResults): string {
  let finalText = "";
  let interimText = "";
  for (let i = 0; i < results.length; i++) {
    const r = results[i];
    if (r.isFinal) finalText += r[0].transcript;
    else interimText += r[0].transcript;
  }
  return (finalText + interimText).trim();
}

/** Nối chữ vừa nói vào chữ đã có trong ô. Cách một dấu cách, trừ khi ô trống hoặc đã kết thúc bằng
 *  khoảng trắng (dấu cách, xuống dòng) — không đẻ thêm dấu cách thừa. */
export function joinDictation(base: string, spoken: string): string {
  if (!spoken) return base;
  if (!base || /\s$/.test(base)) return base + spoken;
  return `${base} ${spoken}`;
}

const NO_SPEECH = "Chưa nghe thấy tiếng nói nào.";

/** Câu báo cho người dùng theo mã lỗi của Web Speech API.
 *
 *  `aborted` CÓ báo: ô nhập luôn gỡ handler trước khi tự huỷ (xem `release` trong useDictation), nên
 *  `aborted` nào tới được đây là do trình duyệt tự ngắt. Đo 07/10/2026: Chrome chọn nhầm micro ảo
 *  (DroidCam chưa kết nối) thì tự ngắt sau ~2,5 giây đúng bằng mã này — trước đó ô nhập nuốt mất, người
 *  dùng chỉ thấy ô trống. */
export function dictationErrorMessage(code: string): string {
  switch (code) {
    case "aborted":
      return "Trình duyệt ngắt micro giữa chừng — thử lại.";
    case "not-allowed":
    case "service-not-allowed":
      return "Trình duyệt đang chặn micro cho trang này — bật lại trong quyền của trang rồi thử lại.";
    case "audio-capture":
      return "Không tìm thấy micro.";
    case "network":
      return "Không kết nối được dịch vụ nhận giọng nói của trình duyệt.";
    case "language-not-supported":
      return "Trình duyệt này chưa nhận được tiếng Việt.";
    case "no-speech":
      return NO_SPEECH;
    default:
      return "Nhận giọng nói bị lỗi — thử lại sau.";
  }
}

/** Câu báo lúc một lượt nghe kết thúc, `null` = không báo. Thứ tự ưu tiên:
 *  1. Micro câm suốt lượt mà không ra chữ — micro ảo chưa kết nối trả toàn số 0, lỗi trình duyệt báo
 *     kèm (`aborted`, `no-speech`) chỉ là hệ quả nên câu này thắng.
 *  2. Có mã lỗi thì báo theo mã, kể cả khi đã ra một phần chữ (phần đó vẫn nằm trong ô).
 *  3. Kết thúc êm mà không ra chữ nào (bấm ✓ khi chưa nói) — trước đây im lặng. */
export function dictationEndMessage(o: { error: string | null; gotText: boolean; micSilent: boolean }): string | null {
  if (o.micSilent && !o.gotText) {
    return "Micro đang chọn không thu được tiếng nào — kiểm tra micro trong cài đặt của trình duyệt rồi thử lại.";
  }
  if (o.error != null) return dictationErrorMessage(o.error);
  return o.gotText ? null : NO_SPEECH;
}

/** RMS của một khung mẫu âm thanh (-1..1). */
export function rms(samples: ArrayLike<number>): number {
  if (!samples.length) return 0;
  let sum = 0;
  for (let i = 0; i < samples.length; i++) sum += samples[i] * samples[i];
  return Math.sqrt(sum / samples.length);
}

// Mốc đo 07/10/2026 trên micro laptop (Realtek, tắt AGC): tiếng ồn phòng ~−50 dB, nói thường −45…−35,
// to nhất −27. Sàn −52 để tiếng ồn ra gần 0 (vẽ chấm), trần −22 để giọng to chạm đỉnh.
const LEVEL_FLOOR_DB = -52;
const LEVEL_CEIL_DB = -22;

/** Mức sóng 0..1 từ RMS, theo thang dB — tai nghe theo log, thang tuyến tính thì nói thường chỉ nhú
 *  một vạch. */
export function levelFromRms(value: number): number {
  const db = 20 * Math.log10(Math.max(value, 1e-8));
  return Math.min(1, Math.max(0, (db - LEVEL_FLOOR_DB) / (LEVEL_CEIL_DB - LEVEL_FLOOR_DB)));
}

/** Micro thật luôn có chút nhiễu (~−50 dB); toàn số 0 (dưới −120 dB) là micro ảo/chưa kết nối. Cần đủ
 *  số lần đo để không kết luận vội từ vài khung đầu, khi luồng mới mở. */
export function isSilentMic(peakRms: number, measured: number): boolean {
  return measured >= 30 && peakRms < 1e-6;
}

/** Xếp mẫu vào `count` ô của sóng: mẫu mới nhất ở mép phải, cũ trôi sang trái, ô chưa có mẫu
 *  (đầu lượt nghe) là `null` — vẽ thành chấm như phần im lặng. */
export function waveSlots(samples: readonly number[], count: number): (number | null)[] {
  if (count <= 0) return [];
  const tail = samples.slice(-count);
  return [...Array<null>(count - tail.length).fill(null), ...tail];
}
