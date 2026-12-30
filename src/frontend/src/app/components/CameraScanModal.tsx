import { useEffect, useRef, useState } from "react";
import {
  Camera, X, Images, SwitchCamera, Check, RotateCcw, Trash2,
  ChevronLeft, ChevronRight, AlertCircle,
} from "lucide-react";

// Khung camera trực tiếp trên web (getUserMedia) để chụp MỘT đề nhiều trang.
// Trả các trang (ảnh JPEG) qua onDone; việc ghép thành PDF + tải lên do nơi gọi xử lý.

type Page = { id: string; file: File; url: string };

type Props = {
  onClose: () => void;
  onDone: (pages: File[]) => void;     // "Xác nhận đề" → trả các trang của đề hiện tại
  onFallback?: () => void;             // không có camera/từ chối quyền → dùng luồng chọn tệp cũ
};

const uid = () =>
  typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(36).slice(2)}`;

export function CameraScanModal({ onClose, onDone, onFallback }: Props) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [pages, setPages] = useState<Page[]>([]);
  const [shot, setShot] = useState<{ file: File; url: string } | null>(null); // ảnh vừa chụp (chờ xác nhận)
  const [facing, setFacing] = useState<"environment" | "user">("environment");
  const [error, setError] = useState<"denied" | "notfound" | "unsupported" | "failed" | null>(null);
  const [ready, setReady] = useState(false);

  // Ref để cleanup (unmount) đọc giá trị mới nhất mà không phụ thuộc vào closure.
  const pagesRef = useRef<Page[]>(pages); pagesRef.current = pages;
  const shotRef = useRef(shot); shotRef.current = shot;

  const stopStream = () => {
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
  };

  const startCamera = async () => {
    setError(null);
    setReady(false);
    stopStream();
    if (!navigator.mediaDevices?.getUserMedia) {
      setError("unsupported"); // context không an toàn (http qua IP LAN) hoặc trình duyệt in-app
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: facing } },
        audio: false,
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play().catch(() => {});
      }
      setReady(true);
    } catch (err) {
      const name = (err as { name?: string })?.name ?? "";
      setError(
        name === "NotAllowedError" || name === "SecurityError" ? "denied"
          : name === "NotFoundError" || name === "OverconstrainedError" ? "notfound"
            : "failed",
      );
    }
  };

  // Mở/đổi camera khi `facing` đổi. Cleanup chỉ dừng stream (KHÔNG revoke ảnh).
  useEffect(() => {
    startCamera();
    return () => stopStream();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [facing]);

  // Unmount: thu hồi mọi object URL.
  useEffect(() => {
    return () => {
      pagesRef.current.forEach((p) => URL.revokeObjectURL(p.url));
      if (shotRef.current) URL.revokeObjectURL(shotRef.current.url);
    };
  }, []);

  const capture = () => {
    const video = videoRef.current;
    if (!video || !video.videoWidth) return;
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(
      (blob) => {
        if (!blob) return;
        const file = new File([blob], `trang-${Date.now()}.jpg`, { type: "image/jpeg" });
        setShot({ file, url: URL.createObjectURL(file) });
      },
      "image/jpeg",
      0.85,
    );
  };

  const retake = () => {
    if (shot) URL.revokeObjectURL(shot.url);
    setShot(null);
  };

  const usePage = () => {
    if (!shot) return;
    setPages((prev) => [...prev, { id: uid(), file: shot.file, url: shot.url }]); // url chuyển quyền sở hữu cho page
    setShot(null);
  };

  const addFromLibrary = (files: FileList | null) => {
    const imgs = Array.from(files ?? []).filter((f) => f.type.startsWith("image/"));
    if (imgs.length === 0) return;
    setPages((prev) => [...prev, ...imgs.map((f) => ({ id: uid(), file: f, url: URL.createObjectURL(f) }))]);
  };

  const removePage = (id: string) =>
    setPages((prev) => {
      const t = prev.find((p) => p.id === id);
      if (t) URL.revokeObjectURL(t.url);
      return prev.filter((p) => p.id !== id);
    });

  const movePage = (id: string, dir: -1 | 1) =>
    setPages((prev) => {
      const i = prev.findIndex((p) => p.id === id);
      const j = i + dir;
      if (i < 0 || j < 0 || j >= prev.length) return prev;
      const next = prev.slice();
      [next[i], next[j]] = [next[j], next[i]];
      return next;
    });

  const confirm = () => {
    if (pages.length === 0) return;
    onDone(pages.map((p) => p.file));
  };

  const errorMsg =
    error === "denied" ? "Bạn đã từ chối quyền camera (hoặc trình duyệt chặn)."
      : error === "notfound" ? "Không tìm thấy camera trên thiết bị."
        : error === "unsupported" ? "Trình duyệt không mở được camera ở đây (cần HTTPS, không dùng trình duyệt trong ứng dụng khác)."
          : error ? "Không mở được camera, vui lòng thử lại."
            : null;

  return (
    <div className="fixed inset-0 bg-black/70 flex items-center justify-center z-[70] sm:p-4" onClick={onClose}>
      <div
        className="bg-white sm:rounded-lg shadow-xl w-full h-full sm:h-auto sm:max-w-lg sm:max-h-[92vh] flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-4 py-3 border-b border-gray-200">
          <div className="flex items-center gap-2">
            <Camera size={18} style={{ color: "#0056b3" }} />
            <div>
              <h2 className="text-gray-900 text-sm">Quét tài liệu bằng camera</h2>
              <p className="text-xs text-gray-500">{pages.length} trang đã chụp</p>
            </div>
          </div>
          <button onClick={onClose} className="p-2 rounded hover:bg-gray-100 text-gray-500 transition-colors">
            <X size={20} />
          </button>
        </div>

        {/* Khung camera / ảnh vừa chụp / lỗi (video luôn mount để giữ stream) */}
        <div className="relative flex-1 min-h-[260px] bg-black flex items-center justify-center">
          <video
            ref={videoRef}
            playsInline
            muted
            autoPlay
            className={`max-h-full max-w-full object-contain ${shot || errorMsg ? "invisible" : ""}`}
          />
          {shot && (
            <img src={shot.url} alt="Ảnh vừa chụp" className="absolute inset-0 m-auto max-h-full max-w-full object-contain" />
          )}
          {errorMsg && (
            <div className="absolute inset-0 flex flex-col items-center justify-center text-center text-white px-6">
              <AlertCircle className="mb-3 text-amber-400" size={28} />
              <p className="text-sm">{errorMsg}</p>
              {onFallback && (
                <button
                  onClick={onFallback}
                  className="mt-4 px-4 py-2 rounded text-sm text-white"
                  style={{ backgroundColor: "#0056b3" }}
                >
                  Chọn tệp thay thế
                </button>
              )}
            </div>
          )}
        </div>

        {/* Dải thumbnail trang đã chụp */}
        {pages.length > 0 && !errorMsg && (
          <div className="flex gap-2 overflow-x-auto px-4 py-2 border-t border-gray-100 bg-gray-50">
            {pages.map((p, idx) => (
              <div key={p.id} className="relative flex-shrink-0 w-14">
                <img src={p.url} alt="" className="w-14 h-16 object-cover rounded border border-gray-200" />
                <span className="absolute top-0 left-0 bg-black/60 text-white text-[10px] px-1 rounded-br">{idx + 1}</span>
                <button
                  onClick={() => removePage(p.id)}
                  className="absolute top-0 right-0 bg-black/60 text-white rounded-bl p-0.5"
                  aria-label="Xóa trang"
                >
                  <Trash2 size={11} />
                </button>
                <div className="flex justify-between mt-0.5">
                  <button onClick={() => movePage(p.id, -1)} disabled={idx === 0} className="text-gray-400 disabled:opacity-30" aria-label="Sang trái">
                    <ChevronLeft size={14} />
                  </button>
                  <button onClick={() => movePage(p.id, 1)} disabled={idx === pages.length - 1} className="text-gray-400 disabled:opacity-30" aria-label="Sang phải">
                    <ChevronRight size={14} />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Điều khiển chụp */}
        {!errorMsg && (
          <div className="px-4 py-3 border-t border-gray-200">
            {shot ? (
              <div className="flex items-center gap-3">
                <button
                  onClick={retake}
                  className="flex-1 flex items-center justify-center gap-2 px-4 py-2.5 rounded text-sm border border-gray-200 text-gray-700 hover:bg-gray-50 transition-colors"
                >
                  <RotateCcw size={15} /> Chụp lại
                </button>
                <button
                  onClick={usePage}
                  className="flex-1 flex items-center justify-center gap-2 px-4 py-2.5 rounded text-sm text-white"
                  style={{ backgroundColor: "#0056b3" }}
                >
                  <Check size={15} /> Dùng trang
                </button>
              </div>
            ) : (
              <div className="flex items-center justify-between gap-3">
                <button onClick={() => fileInputRef.current?.click()} className="flex flex-col items-center gap-1 text-xs text-gray-600 w-16">
                  <Images size={20} /> Thư viện
                </button>
                <button
                  onClick={capture}
                  disabled={!ready}
                  aria-label="Chụp"
                  className="w-16 h-16 rounded-full border-4 flex items-center justify-center disabled:opacity-40"
                  style={{ borderColor: "#0056b3" }}
                >
                  <span className="w-11 h-11 rounded-full" style={{ backgroundColor: "#0056b3" }} />
                </button>
                <button
                  onClick={() => setFacing((f) => (f === "environment" ? "user" : "environment"))}
                  className="flex flex-col items-center gap-1 text-xs text-gray-600 w-16"
                >
                  <SwitchCamera size={20} /> Đổi cam
                </button>
              </div>
            )}
            <input
              ref={fileInputRef}
              type="file"
              accept="image/*"
              multiple
              className="hidden"
              onChange={(e) => { addFromLibrary(e.target.files); e.target.value = ""; }}
            />
          </div>
        )}

        {/* Footer: xác nhận đề */}
        {!errorMsg && (
          <div className="border-t border-gray-200 px-4 py-3 flex items-center gap-3">
            <button
              onClick={confirm}
              disabled={pages.length === 0}
              className="flex-1 flex items-center justify-center gap-2 px-4 py-2.5 rounded text-sm text-white disabled:opacity-40 disabled:cursor-not-allowed"
              style={{ backgroundColor: "#0056b3" }}
            >
              <Check size={15} /> Xác nhận ({pages.length} trang)
            </button>
            <button
              onClick={onClose}
              className="px-4 py-2.5 rounded text-sm border border-gray-200 text-gray-600 hover:bg-gray-50 transition-colors"
            >
              Hủy
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
