import { X, Sparkles, FileText, Wand2, ListChecks, ArrowRight, Plus } from "lucide-react";

type Props = {
  onClose: () => void;
};

// Giới thiệu hiển thị MỘT LẦN cho người dùng mới (cờ lưu ở localStorage, xử lý trong App).
// Nhấn nút "điểm nhấn": thả đề thi → Gemini đọc header → tự điền sẵn metadata.
export function WelcomeIntro({ onClose }: Props) {
  return (
    <div
      className="fixed inset-0 bg-black/40 flex items-center justify-center z-[70] p-4"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-lg shadow-xl max-w-lg w-full overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="relative px-6 pt-6 pb-5 text-center" style={{ backgroundColor: "#0056b3" + "0a" }}>
          <button
            onClick={onClose}
            className="absolute top-3 right-3 p-2 rounded hover:bg-gray-100 text-gray-400 transition-colors"
            aria-label="Đóng"
          >
            <X size={18} />
          </button>
          <div
            className="w-12 h-12 rounded-full flex items-center justify-center mx-auto mb-3"
            style={{ backgroundColor: "#0056b3" + "14" }}
          >
            <Sparkles size={22} style={{ color: "#0056b3" }} />
          </div>
          <h2 className="text-gray-900 text-lg font-semibold">Chào mừng đến Somethink</h2>
          <p className="text-sm text-gray-500 mt-1">
            Kho chia sẻ đề thi HUS — đóng góp siêu nhanh nhờ AI.
          </p>
        </div>

        {/* Body */}
        <div className="px-6 py-6 space-y-5">
          {/* Minh hoạ 3 bước: đề thi → AI OCR → tự điền */}
          <div className="flex items-center justify-center gap-2 sm:gap-3">
            <Step icon={<FileText size={20} style={{ color: "#0056b3" }} />} label="Thả đề thi" sub="ảnh / PDF" />
            <ArrowRight size={16} className="text-gray-300 flex-shrink-0" />
            <Step icon={<Wand2 size={20} style={{ color: "#0056b3" }} />} label="AI OCR đọc" sub="header đề" />
            <ArrowRight size={16} className="text-gray-300 flex-shrink-0" />
            <Step icon={<ListChecks size={20} style={{ color: "#0056b3" }} />} label="Tự điền sẵn" sub="metadata" />
          </div>

          <p className="text-sm text-gray-600 leading-relaxed text-center">
            Khi bạn thả ảnh hoặc PDF một đề thi, <span style={{ color: "#0056b3" }} className="font-medium">AI OCR</span> tự
            đọc phần header và <span className="font-medium">điền sẵn</span> tên môn, năm học, học kỳ, loại đề, thời gian
            làm bài… Bạn chỉ việc <span className="font-medium">xác nhận lại</span> rồi lưu. Xong!
          </p>

          {/* Mẹo: nút nổi */}
          <div className="flex items-start gap-2.5 text-xs text-gray-500 bg-gray-50 border border-gray-100 rounded px-3 py-2.5">
            <span
              className="w-6 h-6 rounded-full flex items-center justify-center flex-shrink-0"
              style={{ backgroundColor: "#0056b3" }}
            >
              <Plus size={14} className="text-white" />
            </span>
            <span className="leading-relaxed">
              Bấm nút tròn màu xanh ở <span className="font-medium text-gray-700">góc dưới bên phải</span> bất cứ lúc nào
              để bắt đầu đóng góp tài liệu.
            </span>
          </div>

          {/* CTA */}
          <button
            onClick={onClose}
            className="w-full px-4 py-2.5 rounded text-sm text-white transition-colors hover:opacity-90"
            style={{ backgroundColor: "#0056b3" }}
          >
            Bắt đầu khám phá
          </button>
        </div>
      </div>
    </div>
  );
}

function Step({ icon, label, sub }: { icon: React.ReactNode; label: string; sub: string }) {
  return (
    <div className="flex flex-col items-center text-center w-[88px]">
      <div
        className="w-11 h-11 rounded-lg flex items-center justify-center mb-1.5"
        style={{ backgroundColor: "#0056b3" + "12" }}
      >
        {icon}
      </div>
      <span className="text-xs font-medium text-gray-700 leading-tight">{label}</span>
      <span className="text-[11px] text-gray-400 leading-tight">{sub}</span>
    </div>
  );
}
