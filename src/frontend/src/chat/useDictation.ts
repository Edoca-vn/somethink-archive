import { useCallback, useEffect, useRef, useState } from "react";
import {
  collectTranscript,
  dictationEndMessage,
  getSpeechRecognition,
  isSilentMic,
  joinDictation,
  levelFromRms,
  rms,
  type Recognition,
} from "./dictation";

export interface Dictation {
  /** Trình duyệt này nhận giọng được không (Firefox: không) — `false` thì ô nhập không vẽ mic. */
  supported: boolean;
  listening: boolean;
  /** Đã bấm ✓, đang chờ trình duyệt chốt nốt chữ cuối (thường dưới 1 giây). */
  stopping: boolean;
  /** Câu báo của lượt nghe gần nhất; xoá ở lần bấm mic kế tiếp, khi huỷ hoặc khi gửi. */
  error: string | null;
  /** Bắt đầu nghe. `base` = chữ đang có trong ô; chữ nghe được nối vào SAU nó, không thay nó. */
  start(base: string): void;
  /** ✓ — dừng nghe nhưng vẫn nhận nốt phần chữ cuối. */
  stop(): void;
  /** ✕ — bỏ phần vừa nói, trả ô về đúng chữ lúc bấm mic. */
  discard(): void;
  /** Huỷ ngay, giữ nguyên ô — gửi giữa lúc nghe, mở hội thoại mới. */
  cancel(): void;
  /** Mức âm lúc này (0..1) cho sóng; gọi mỗi khung hình. */
  readLevel(): number;
}

/** Một lượt nghe. Lượt cũ bị huỷ thì mọi callback còn treo của nó (getUserMedia về muộn, `end` tới
 *  muộn) nhìn `closed` hoặc so với lượt hiện tại rồi bỏ qua. */
interface Session {
  base: string;
  rec: Recognition | null;
  stream: MediaStream | null;
  audio: AudioContext | null;
  analyser: AnalyserNode | null;
  frame: Float32Array | null;
  peakRms: number;
  measured: number;
  sound: boolean;
  resultAt: number;
  gotText: boolean;
  error: string | null;
  stopTimer: number | undefined;
  closed: boolean;
}

// Gỡ handler TRƯỚC khi abort: lượt cũ không được ghi chữ, báo lỗi hay tắt cờ `listening` của một lượt
// mới bắt đầu ngay sau đó. Nhờ vậy `aborted` nào còn tới được `onerror` là do trình duyệt tự ngắt.
// Tắt track + đóng AudioContext — sót một cái là chấm đỏ "đang ghi âm" trên tab không tắt.
function release(s: Session) {
  s.closed = true;
  window.clearTimeout(s.stopTimer);
  const rec = s.rec;
  if (rec) {
    rec.onresult = null;
    rec.onerror = null;
    rec.onend = null;
    rec.onsoundstart = null;
    rec.onsoundend = null;
    rec.abort();
  }
  s.stream?.getTracks().forEach((t) => t.stop());
  s.audio?.close().catch(() => {});
}

/** Một lượt nghe tại một thời điểm. Chữ nghe được đẩy vào ô qua `onText` trong lúc nói (ô nhập ẩn đi,
 *  chỉ hiện sóng), KHÔNG tự gửi: sinh viên sửa lại (nhất là công thức) rồi tự bấm gửi.
 *
 *  Sóng trên máy tính là âm lượng THẬT: mở `getUserMedia` rồi đưa CHÍNH track đó cho bộ nhận giọng
 *  (Chrome 154 nhận; đo 07/10/2026 — hai luồng song song cũng chạy) ⇒ sóng phẳng nghĩa là bộ nhận giọng
 *  cũng không nghe thấy gì. Điện thoại KHÔNG mở luồng thứ hai: Android/iOS thường chỉ cho một nơi dùng
 *  micro, mở thêm là có thể hỏng nhận giọng ⇒ sóng ở đó chỉ theo tín hiệu "có tiếng"/"ra chữ" của bộ
 *  nhận giọng, KHÔNG phải âm lượng. */
export function useDictation(onText: (text: string) => void): Dictation {
  const [listening, setListening] = useState(false);
  const [stopping, setStopping] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const sessionRef = useRef<Session | null>(null);
  const onTextRef = useRef(onText);
  onTextRef.current = onText;

  // Rời trang giữa lúc nghe thì tắt micro.
  useEffect(
    () => () => {
      const s = sessionRef.current;
      sessionRef.current = null;
      if (s) release(s);
    },
    [],
  );

  // Kết thúc lượt `s` (trình duyệt báo `end`, hoặc ✓ đợi quá lâu), giữ chữ đang có trong ô.
  const finish = useCallback((s: Session) => {
    if (sessionRef.current !== s) return;
    sessionRef.current = null;
    const micSilent = isSilentMic(s.peakRms, s.measured);
    release(s);
    setListening(false);
    setStopping(false);
    setError(dictationEndMessage({ error: s.error, gotText: s.gotText, micSilent }));
  }, []);

  const start = useCallback(
    (base: string) => {
      const Ctor = getSpeechRecognition();
      if (!Ctor || sessionRef.current) return;
      const s: Session = {
        base,
        rec: null,
        stream: null,
        audio: null,
        analyser: null,
        frame: null,
        peakRms: 0,
        measured: 0,
        sound: false,
        resultAt: -Infinity,
        gotText: false,
        error: null,
        stopTimer: undefined,
        closed: false,
      };
      sessionRef.current = s;
      setError(null);
      setStopping(false);
      setListening(true);

      const coarse = window.matchMedia("(pointer: coarse)").matches;
      const listen = (track?: MediaStreamTrack) => {
        if (s.closed) return;
        const rec = new Ctor();
        s.rec = rec;
        rec.lang = "vi-VN";
        rec.interimResults = true;
        // Điện thoại: nghe MỘT câu rồi tự dừng — Chrome Android bật `continuous` thì mỗi kết quả lại
        // chứa lại toàn bộ chữ trước đó, ghép vào là lặp chữ. Máy tính: nghe tới khi người dùng bấm ✓.
        rec.continuous = !coarse;
        rec.onresult = (e) => {
          const spoken = collectTranscript(e.results);
          if (spoken) s.gotText = true;
          s.resultAt = performance.now();
          onTextRef.current(joinDictation(base, spoken));
        };
        rec.onerror = (e) => {
          s.error = e.error;
        };
        rec.onsoundstart = () => {
          s.sound = true;
        };
        rec.onsoundend = () => {
          s.sound = false;
        };
        rec.onend = () => finish(s);
        try {
          if (track) rec.start(track);
          else rec.start();
        } catch {
          s.error = "";
          finish(s);
        }
      };

      if (coarse || !navigator.mediaDevices?.getUserMedia) {
        listen();
        return;
      }
      // AudioContext tạo NGAY trong cú bấm: tạo sau khi getUserMedia về (lỡ phải chờ hộp hỏi quyền) thì
      // trình duyệt có thể để nó `suspended` ⇒ bộ đo đọc toàn số 0 và báo nhầm là micro câm.
      try {
        s.audio = new AudioContext();
      } catch {
        s.audio = null;
      }
      navigator.mediaDevices
        // Tắt xử lý âm: AGC của Chrome trên Windows tự vặn âm lượng micro của cả hệ điều hành.
        .getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } })
        .then(
          (stream) => {
            if (s.closed) {
              stream.getTracks().forEach((t) => t.stop());
              return;
            }
            s.stream = stream;
            if (s.audio) {
              const analyser = s.audio.createAnalyser();
              analyser.fftSize = 1024;
              s.audio.createMediaStreamSource(stream).connect(analyser);
              s.analyser = analyser;
              s.frame = new Float32Array(analyser.fftSize);
            }
            listen(stream.getAudioTracks()[0]);
          },
          // Không mở được (bị chặn, không có micro): vẫn để bộ nhận giọng thử — nó báo đúng mã lỗi,
          // còn sóng thì quay về theo tín hiệu.
          () => listen(),
        );
    },
    [finish],
  );

  const stop = useCallback(() => {
    const s = sessionRef.current;
    if (!s) return;
    // Còn đang chờ getUserMedia: chưa nghe được gì để chốt.
    if (!s.rec) {
      finish(s);
      return;
    }
    setStopping(true);
    s.rec.stop();
    // Mạng treo thì `end` có thể không bao giờ tới — đợi 3 giây rồi tự đóng, giữ chữ đang có.
    s.stopTimer = window.setTimeout(() => finish(s), 3000);
  }, [finish]);

  const drop = useCallback((restore: boolean) => {
    const s = sessionRef.current;
    sessionRef.current = null;
    if (s) {
      release(s);
      if (restore) onTextRef.current(s.base);
    }
    setListening(false);
    setStopping(false);
    setError(null);
  }, []);
  const discard = useCallback(() => drop(true), [drop]);
  const cancel = useCallback(() => drop(false), [drop]);

  const readLevel = useCallback(() => {
    const s = sessionRef.current;
    if (!s) return 0;
    if (s.analyser && s.frame && s.audio?.state === "running") {
      s.analyser.getFloatTimeDomainData(s.frame);
      const value = rms(s.frame);
      s.peakRms = Math.max(s.peakRms, value);
      s.measured++;
      return levelFromRms(value);
    }
    // Không đo được (điện thoại, bị chặn getUserMedia): nhịp cao ngay sau mỗi lần ra chữ, dao động vừa
    // trong lúc trình duyệt báo có tiếng, còn lại phẳng.
    if (performance.now() - s.resultAt < 250) return 0.6 + Math.random() * 0.3;
    return s.sound ? 0.2 + Math.random() * 0.35 : 0;
  }, []);

  return {
    supported: getSpeechRecognition() != null,
    listening,
    stopping,
    error,
    start,
    stop,
    discard,
    cancel,
    readLevel,
  };
}
