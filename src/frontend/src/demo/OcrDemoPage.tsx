// Trang demo OCR công khai /demo/ocr — dành cho nhà tuyển dụng, không cần đăng nhập.
// Bố cục theo mockup của người dùng (27/09/2026): tiêu đề + lời mời + link Hugging Face → 3 ảnh mẫu →
// khung ảnh (trái) + khung nội dung OCR (phải).
//
// Ảnh hoặc PDF tải lên đi qua POST /api/demo/ocr (backend không lưu gì), rồi trang hỏi lại kết quả mỗi
// 2 giây. PDF chỉ nhận dạng trang 1; ảnh trang đó do backend render nên lấy từ backend về hiển thị.
// Ảnh mẫu thì đọc thẳng JSON tính sẵn trong public/demo-assets/ocr/, không gọi backend.
//
// Trang này được thoáng hơn luật mật độ của DESIGN.md vì là trang giới thiệu, không phải công cụ.
// Màu viết thẳng giá trị (#0056b3, gray-*) — token app-* không ra gì trong bản build thật.
import { useEffect, useRef, useState } from "react";
import type { DragEvent } from "react";
import { AlertCircle, Check, Copy, ExternalLink, Loader2, Upload } from "lucide-react";
import { ApiError, demoOcrImageUrl, getDemoOcrJob, submitDemoOcr } from "../lib/api";
import type { DemoOcrResult, DemoOcrSubmitted } from "../lib/api";
import { ACCEPTED_TYPES, HUGGINGFACE_URL, MAX_UPLOAD_BYTES, POLL_INTERVAL_MS, POLL_TIMEOUT_MS } from "./config";
import { useLang, type Lang, type Strings } from "./i18n";
import { BlockList, ImageWithBoxes, resultToText, type Hovered } from "./ResultView";
import { SAMPLES, sampleImage, sampleResult, sampleThumb } from "./samples";

type Phase = "idle" | "loadingSample" | "uploading" | "queued" | "running" | "done" | "error";

type ErrKind = "tooLarge" | "type" | "unreadable" | "rateLimited" | "failed" | "timeout" | "expired" | "network" | "sample";
type ErrInfo = { kind: ErrKind; retryAfterS?: number };

type Source = { kind: "sample"; slug: string } | { kind: "upload" } | null;

const ENGINE_NAMES: Record<string, string> = { mineru: "MinerU", paddleocr: "PaddleOCR" };

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

function errorFromApi(e: unknown): ErrInfo {
  if (e instanceof ApiError) {
    if (e.status === 413) return { kind: "tooLarge" };
    if (e.status === 415) return { kind: "type" };
    if (e.status === 422) return { kind: "unreadable" };
    if (e.status === 429) return { kind: "rateLimited", retryAfterS: e.retryAfterS };
    return { kind: "failed" };
  }
  return { kind: "network" }; // fetch ném TypeError khi không tới được máy chủ
}

function errorText(t: Strings, err: ErrInfo): string {
  switch (err.kind) {
    case "tooLarge":
      return t.errTooLarge;
    case "type":
      return t.errType;
    case "unreadable":
      return t.errUnreadable;
    case "rateLimited": {
      const s = err.retryAfterS;
      const when = !s ? t.aWhile : s >= 90 * 60 ? t.inHours(Math.ceil(s / 3600)) : t.inMinutes(Math.max(1, Math.ceil(s / 60)));
      return t.errRateLimited(when);
    }
    case "failed":
      return t.errFailed;
    case "timeout":
      return t.errTimeout;
    case "expired":
      return t.errExpired;
    case "network":
      return t.errNetwork;
    case "sample":
      return t.errSample;
  }
}

export default function OcrDemoPage() {
  const { lang, t, setLang } = useLang();

  const [phase, setPhase] = useState<Phase>("idle");
  const [source, setSource] = useState<Source>(null);
  const [imageUrl, setImageUrl] = useState<string | null>(null);
  const [pdfPages, setPdfPages] = useState<number | null>(null);
  const [result, setResult] = useState<DemoOcrResult | null>(null);
  const [error, setError] = useState<ErrInfo | null>(null);
  const [startedAt, setStartedAt] = useState(0);
  const [engineMs, setEngineMs] = useState<number | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const [hovered, setHovered] = useState<Hovered>(null);

  // Mỗi lần chọn ảnh/mẫu mới là một "lượt"; vòng hỏi kết quả của lượt cũ thấy số lượt đã đổi thì tự dừng.
  const runRef = useRef(0);
  const objectUrlRef = useRef<string | null>(null);
  const workspaceRef = useRef<HTMLElement>(null);

  const releaseObjectUrl = () => {
    if (objectUrlRef.current) URL.revokeObjectURL(objectUrlRef.current);
    objectUrlRef.current = null;
  };

  useEffect(
    () => () => {
      runRef.current++;
      releaseObjectUrl();
    },
    [],
  );

  const waiting = phase === "uploading" || phase === "queued" || phase === "running";
  useEffect(() => {
    if (!waiting) return;
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, [waiting]);

  const startRun = (next: Source, url: string | null, nextPhase: Phase) => {
    const run = ++runRef.current;
    setSource(next);
    setImageUrl(url);
    setPdfPages(null);
    setResult(null);
    setError(null);
    setEngineMs(null);
    setHovered(null);
    setPhase(nextPhase);
    setStartedAt(Date.now());
    setNow(Date.now());
    return run;
  };

  const fail = (run: number, err: ErrInfo) => {
    if (run !== runRef.current) return;
    setError(err);
    setPhase("error");
  };

  const openSample = async (slug: string) => {
    releaseObjectUrl();
    const run = startRun({ kind: "sample", slug }, sampleImage(slug), "loadingSample");
    workspaceRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    try {
      const res = await fetch(sampleResult(slug));
      if (!res.ok) throw new Error(String(res.status));
      // File thiếu thì nginx trả index.html (SPA fallback) với mã 200 ⇒ res.json() ném, rơi xuống catch.
      const data = (await res.json()) as DemoOcrResult;
      if (run !== runRef.current) return;
      setResult(data);
      setPhase("done");
    } catch {
      fail(run, { kind: "sample" });
    }
  };

  const handleFile = async (file: File) => {
    releaseObjectUrl();
    if (file.type && !ACCEPTED_TYPES.includes(file.type)) {
      fail(startRun({ kind: "upload" }, null, "error"), { kind: "type" });
      return;
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      fail(startRun({ kind: "upload" }, null, "error"), { kind: "tooLarge" });
      return;
    }
    // Ảnh: hiển thị chính file gốc — trình duyệt tự xoay theo EXIF, đúng như ảnh backend đã xoay trước
    // khi OCR, nên khung bbox (chuẩn hoá theo từng trục) khớp mà không cần tải lại ảnh từ máy chủ.
    // PDF: <img> không vẽ được, phải chờ backend render trang 1 (khung ảnh hiện chỗ chờ tới lúc đó).
    const isPdf = file.type === "application/pdf" || /\.pdf$/i.test(file.name);
    let url: string | null = null;
    if (!isPdf) {
      url = URL.createObjectURL(file);
      objectUrlRef.current = url;
    }
    const run = startRun({ kind: "upload" }, url, "uploading");

    let submitted: DemoOcrSubmitted;
    try {
      submitted = await submitDemoOcr(file);
    } catch (e) {
      fail(run, errorFromApi(e));
      return;
    }
    if (run !== runRef.current) return;
    const jobId = submitted.job_id;
    if (submitted.pdf_pages != null) {
      // Tin backend (nhận loại theo nội dung) hơn đuôi file: PDF không mang đuôi .pdf cũng vào đây.
      releaseObjectUrl();
      setImageUrl(demoOcrImageUrl(jobId));
      setPdfPages(submitted.pdf_pages);
    }
    setPhase("queued");

    const deadline = Date.now() + POLL_TIMEOUT_MS;
    while (run === runRef.current) {
      await sleep(POLL_INTERVAL_MS);
      if (run !== runRef.current) return;
      if (Date.now() > deadline) {
        fail(run, { kind: "timeout" });
        return;
      }
      let job;
      try {
        job = await getDemoOcrJob(jobId);
      } catch (e) {
        if (e instanceof ApiError && e.status === 404) {
          fail(run, { kind: "expired" });
          return;
        }
        continue; // mạng chập chờn một nhịp thì hỏi lại nhịp sau, tới hạn 5 phút mới bỏ
      }
      if (run !== runRef.current) return;
      if (job.state === "done" && job.result) {
        setResult(job.result);
        setEngineMs(job.elapsed_ms);
        setPhase("done");
        return;
      }
      if (job.state === "failed") {
        fail(run, { kind: "failed" });
        return;
      }
      setPhase(job.state === "running" ? "running" : "queued");
    }
  };

  const pickFile = (files: FileList | null) => {
    const file = files?.[0];
    if (file) void handleFile(file);
  };

  const elapsedS = Math.max(0, Math.round((now - startedAt) / 1000));

  return (
    <div className="min-h-screen bg-white text-gray-800">
      <TopBar lang={lang} setLang={setLang} t={t} />

      <main className="max-w-6xl mx-auto px-4 pb-16">
        <Hero t={t} />

        <section className="mt-12">
          <h2 className="text-lg font-semibold text-gray-900">{t.samplesTitle}</h2>
          <p className="mt-1 text-sm text-gray-500">{t.samplesHint}</p>
          <div className="mt-4 grid grid-cols-3 gap-2 sm:gap-6">
            {SAMPLES.map((s) => {
              const active = source?.kind === "sample" && source.slug === s.slug;
              return (
                <button
                  key={s.slug}
                  type="button"
                  onClick={() => void openSample(s.slug)}
                  // flex-col: <button> tự căn giữa nội dung theo chiều dọc khi bị kéo cao bằng thẻ bên
                  // cạnh (chú thích 2 dòng) ⇒ ảnh các thẻ lệch nhau. Cột flex thì nội dung bám mép trên.
                  className={`group flex flex-col text-left rounded-lg border bg-white overflow-hidden transition-shadow hover:shadow-md ${
                    active ? "border-[#0056b3] ring-2 ring-[#0056b3]/30" : "border-gray-200"
                  }`}
                >
                  <div className="aspect-[3/4] bg-gray-100 overflow-hidden">
                    <img
                      src={sampleThumb(s.slug)}
                      alt={s.title[lang]}
                      loading="lazy"
                      className="h-full w-full object-cover object-top transition-transform group-hover:scale-[1.02]"
                      onError={(e) => {
                        e.currentTarget.style.visibility = "hidden";
                      }}
                    />
                  </div>
                  <div className="p-2 sm:p-3">
                    <div className="text-xs sm:text-sm font-semibold text-gray-900 leading-snug">{s.title[lang]}</div>
                    <div className="hidden sm:block mt-1 text-xs text-gray-500 font-normal leading-snug">{s.caption[lang]}</div>
                  </div>
                </button>
              );
            })}
          </div>
        </section>

        {/* grid-cols-1 KHÔNG thừa: thiếu nó thì cột ngầm định trên điện thoại rộng theo nội dung (ma trận
            KaTeX dài) ⇒ cả trang tràn ngang. grid-cols-1 = minmax(0,1fr) nên cột co về bề rộng màn hình. */}
        <section ref={workspaceRef} className="mt-12 scroll-mt-4 grid grid-cols-1 gap-4 md:grid-cols-2 md:items-start">
          <ImagePanel
            t={t}
            imageUrl={imageUrl}
            preparingPdf={phase === "uploading" && !imageUrl}
            pdfPages={pdfPages}
            result={result}
            hovered={hovered}
            onHover={setHovered}
            onFiles={pickFile}
          />
          <ResultPanel
            t={t}
            phase={phase}
            source={source}
            result={result}
            error={error}
            elapsedS={elapsedS}
            engineMs={engineMs}
            hovered={hovered}
            onHover={setHovered}
          />
        </section>
      </main>

      <footer className="border-t border-gray-100">
        <div className="max-w-6xl mx-auto px-4 py-6 text-xs text-gray-500 space-y-1">
          <p>{t.footerPrivacy}</p>
          <p>{t.footerLimits}</p>
        </div>
      </footer>
    </div>
  );
}

function TopBar({ lang, setLang, t }: { lang: Lang; setLang: (l: Lang) => void; t: Strings }) {
  return (
    <header className="border-b border-gray-100">
      <div className="max-w-6xl mx-auto px-4 h-14 flex items-center justify-between">
        <a href="/" className="flex items-center gap-2" title={t.backHome}>
          <img src="/logo-mark.svg" alt="" className="h-7 w-auto" />
          <span className="text-base font-semibold tracking-tight" style={{ color: "#0056b3" }}>
            Somethink
          </span>
        </a>
        <div className="flex rounded-md border border-gray-200 p-0.5" role="group" aria-label="Language">
          {(["vi", "en"] as const).map((l) => (
            <button
              key={l}
              type="button"
              aria-pressed={lang === l}
              onClick={() => setLang(l)}
              className={`px-2.5 py-1 rounded text-xs font-semibold uppercase ${
                lang === l ? "bg-[#0056b3] text-white" : "text-gray-500 hover:text-gray-800"
              }`}
            >
              {l}
            </button>
          ))}
        </div>
      </div>
    </header>
  );
}

function Hero({ t }: { t: Strings }) {
  return (
    <section className="pt-12 sm:pt-16 text-center">
      <h1 className="text-3xl sm:text-4xl font-semibold tracking-tight text-gray-900 leading-tight">
        {t.heroLine1}
        <br />
        <span className="text-[#0056b3]">{t.heroLine2}</span>
      </h1>
      <p className="mt-6 max-w-2xl mx-auto text-base text-gray-600">{t.invite}</p>
      <div className="mt-5 flex justify-center">
        {HUGGINGFACE_URL ? (
          <a
            href={HUGGINGFACE_URL}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-2 rounded-md bg-[#0056b3] px-4 py-2 text-sm font-semibold text-white hover:bg-[#004494]"
          >
            {t.huggingFace}
            <ExternalLink size={15} />
          </a>
        ) : (
          <span
            aria-disabled="true"
            className="inline-flex items-center gap-2 rounded-md border border-gray-200 bg-gray-50 px-4 py-2 text-sm font-semibold text-gray-400 cursor-not-allowed"
          >
            {t.huggingFace}
            <span className="rounded bg-gray-200 px-1.5 py-0.5 text-[11px] font-medium text-gray-500">
              {t.comingSoon}
            </span>
          </span>
        )}
      </div>
    </section>
  );
}

type ImagePanelProps = {
  t: Strings;
  imageUrl: string | null;
  /** PDF đang tải lên: chưa có ảnh trang 1 để hiện (backend render xong mới có). */
  preparingPdf: boolean;
  pdfPages: number | null;
  result: DemoOcrResult | null;
  hovered: Hovered;
  onHover: (h: Hovered) => void;
  onFiles: (files: FileList | null) => void;
};

function ImagePanel({ t, imageUrl, preparingPdf, pdfPages, result, hovered, onHover, onFiles }: ImagePanelProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  const openPicker = () => inputRef.current?.click();
  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDragging(false);
    onFiles(e.dataTransfer.files);
  };

  return (
    <div className="rounded-lg border border-gray-200 bg-white">
      <div className="flex items-center justify-between gap-2 border-b border-gray-100 px-4 h-12">
        <h3 className="text-sm font-semibold text-gray-900">{t.imagePanel}</h3>
        {imageUrl && (
          <button
            type="button"
            onClick={openPicker}
            className="inline-flex items-center gap-1.5 rounded-md border border-gray-200 px-2.5 py-1 text-xs font-medium text-gray-700 hover:bg-gray-50"
          >
            <Upload size={14} />
            {t.uploadOwn}
          </button>
        )}
      </div>
      {/* Không đặt `capture`: có nó thì điện thoại mở thẳng camera, không chọn được ảnh đã chụp sẵn. */}
      <input
        ref={inputRef}
        type="file"
        accept={ACCEPTED_TYPES.join(",")}
        className="hidden"
        onChange={(e) => {
          onFiles(e.target.files);
          e.target.value = ""; // chọn lại đúng file vừa chọn vẫn phải chạy
        }}
      />
      <div className="p-4">
        {imageUrl ? (
          <>
            <ImageWithBoxes
              src={imageUrl}
              alt={t.imagePanel}
              blocks={result?.blocks ?? null}
              hovered={hovered}
              onHover={onHover}
            />
            {pdfPages != null && pdfPages > 1 && <p className="mt-2 text-xs text-gray-500">{t.pdfFirstPageOnly(pdfPages)}</p>}
          </>
        ) : preparingPdf ? (
          <div className="min-h-[320px] md:min-h-[420px] flex flex-col items-center justify-center gap-3 rounded bg-gray-50 px-6 text-center">
            <Loader2 size={24} className="animate-spin text-[#0056b3]" />
            <span className="text-sm text-gray-600">{t.preparingPdf}</span>
          </div>
        ) : (
          <button
            type="button"
            onClick={openPicker}
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={onDrop}
            className={`w-full min-h-[320px] md:min-h-[420px] flex flex-col items-center justify-center gap-3 rounded border-2 border-dashed px-6 text-center transition-colors ${
              dragging ? "border-[#0056b3] bg-[#0056b3]/5" : "border-gray-300 hover:border-[#0056b3]/60"
            }`}
          >
            <Upload size={28} className="text-[#0056b3]" />
            <span className="text-sm font-semibold text-gray-800">{t.dropTitle}</span>
            <span className="text-xs font-normal text-gray-500">{t.dropHint}</span>
          </button>
        )}
      </div>
    </div>
  );
}

type ResultPanelProps = {
  t: Strings;
  phase: Phase;
  source: Source;
  result: DemoOcrResult | null;
  error: ErrInfo | null;
  elapsedS: number;
  engineMs: number | null;
  hovered: Hovered;
  onHover: (h: Hovered) => void;
};

function ResultPanel({ t, phase, source, result, error, elapsedS, engineMs, hovered, onHover }: ResultPanelProps) {
  const [tab, setTab] = useState<"text" | "json">("text");
  const [copied, setCopied] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => setCopied(false), [result, tab]);

  const copy = async () => {
    if (!result) return;
    const text = tab === "json" ? JSON.stringify(result, null, 2) : resultToText(result, t);
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
    } catch {
      /* trình duyệt chặn clipboard (http thường, iframe) — không có gì để báo thêm */
    }
  };

  const showResult = phase === "done" && result;
  const engine = result ? ENGINE_NAMES[result.engine] ?? result.engine : "";

  return (
    <div className="rounded-lg border border-gray-200 bg-white">
      <div className="flex items-center justify-between gap-2 border-b border-gray-100 px-4 h-12">
        <h3 className="text-sm font-semibold text-gray-900">{t.resultPanel}</h3>
        {showResult && (
          <div className="flex items-center gap-2">
            <div className="flex rounded-md bg-gray-100 p-0.5">
              {(["text", "json"] as const).map((k) => (
                <button
                  key={k}
                  type="button"
                  onClick={() => setTab(k)}
                  className={`px-2.5 py-1 rounded text-xs font-medium ${
                    tab === k ? "bg-white text-gray-900 shadow-sm" : "text-gray-500 hover:text-gray-800"
                  }`}
                >
                  {k === "text" ? t.tabText : t.tabJson}
                </button>
              ))}
            </div>
            <button
              type="button"
              onClick={() => void copy()}
              title={copied ? t.copied : t.copy}
              aria-label={copied ? t.copied : t.copy}
              className="inline-flex h-7 w-7 items-center justify-center rounded-md border border-gray-200 text-gray-600 hover:bg-gray-50"
            >
              {copied ? <Check size={14} className="text-emerald-600" /> : <Copy size={14} />}
            </button>
          </div>
        )}
      </div>

      <div ref={scrollRef} className="relative p-4 md:max-h-[75vh] md:overflow-y-auto">
        {phase === "idle" && (
          <p className="min-h-[280px] md:min-h-[388px] flex items-center justify-center text-center text-sm text-gray-500 px-6">
            {t.emptyResult}
          </p>
        )}

        {(phase === "loadingSample" || phase === "uploading" || phase === "queued" || phase === "running") && (
          <div className="min-h-[280px] md:min-h-[388px] flex flex-col items-center justify-center gap-2 text-center">
            <Loader2 size={24} className="animate-spin text-[#0056b3]" />
            <p className="text-sm font-medium text-gray-800">
              {phase === "loadingSample"
                ? t.loadingSample
                : phase === "uploading"
                  ? t.uploading
                  : phase === "queued"
                    ? t.queued
                    : t.running}
            </p>
            {phase !== "loadingSample" && (
              <p className="text-xs text-gray-500">
                {t.seconds(elapsedS)} · {t.waitHint}
              </p>
            )}
          </div>
        )}

        {phase === "error" && error && (
          <div className="flex gap-2 rounded-md border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-800">
            <AlertCircle size={18} className="shrink-0 mt-0.5 text-red-500" />
            <p>{errorText(t, error)}</p>
          </div>
        )}

        {showResult && (
          <>
            <p className="mb-3 text-xs text-gray-500">
              {source?.kind === "sample" || result.sample
                ? `${t.precomputed} · ${engine} · ${result.model}`
                : `${engine} · ${result.model}${engineMs != null ? ` · ${t.seconds(Math.round(engineMs / 1000))}` : ""}`}
            </p>
            {tab === "text" ? (
              <BlockList blocks={result.blocks} hovered={hovered} onHover={onHover} t={t} scrollRef={scrollRef} />
            ) : (
              <pre className="text-xs text-gray-700 whitespace-pre-wrap break-all font-mono">
                {JSON.stringify(result, null, 2)}
              </pre>
            )}
          </>
        )}
      </div>
    </div>
  );
}
