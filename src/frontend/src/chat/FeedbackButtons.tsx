// 👍/👎 cho một câu trả lời (backend đã có từ nhóm E, 06/08/2026: POST /api/chat/feedback).
//
// Vì sao nút này đáng có mặt ở đợt mở cửa chứ không để GĐ3: CẢ HAI làn eval đều mù đúng ở mối nối
// truy hồi→sinh (làn truy hồi dừng trước khi sinh; làn sinh chạy trên context đóng băng), mà
// `tach_citation()` cũng chỉ kiểm marker nằm trong dải số chứ không kiểm đúng ĐÍCH. Người dùng thật
// là dụng cụ duy nhất nhìn được vào khe đó — xem docs/RAG.md §12.
//
// 👍 gửi ngay một cú bấm. 👎 mở panel: checklist + ô nhận xét. Chỗ có tín hiệu thật là ô nhận xét
// (routes/chat.py::ChatFeedbackBody), checklist chỉ để người ngại gõ vẫn nói được điều gì đó.
import { useState, type ReactNode } from "react";
import { ThumbsDown, ThumbsUp } from "lucide-react";
import { sendChatFeedback, type ChatFeedback } from "../lib/api";

const EDU_BLUE = "#0056b3";

// Ngắn, rời nhau, và mỗi mục trỏ tới một tầng khác nhau của đường ống — để đọc thống kê còn biết
// phải đi sửa chỗ nào: kiến thức (model) · trích dẫn (tach_citation/prompt) · lạc đề (rewrite) ·
// thiếu tài liệu (kho) · trình bày (SYSTEM_PROMPT).
const LY_DO = [
  "Sai kiến thức",
  "Trích dẫn sai hoặc thiếu",
  "Không đúng câu hỏi",
  "Kho thiếu tài liệu",
  "Trình bày khó đọc",
];

export function FeedbackButtons({
  answerId,
  daCham,
  onCham,
  reasons = LY_DO,
  before,
}: {
  answerId: string;
  daCham: ChatFeedback | null;
  onCham: (fb: ChatFeedback) => void;
  // Checklist riêng của nơi dùng (panel Hỏi AI trên trang tài liệu không có "kho"). Mặc định là của /chat.
  reasons?: string[];
  // Nút đứng trước 👍 trong cùng hàng (vd Sao chép ở panel tài liệu).
  before?: ReactNode;
}) {
  const [moPanel, setMoPanel] = useState(false);
  const [chon, setChon] = useState<string[]>(daCham?.reasons ?? []);
  const [ghiChu, setGhiChu] = useState(daCham?.comment ?? "");
  const [dangGui, setDangGui] = useState(false);
  const [loi, setLoi] = useState<string | null>(null);

  async function gui(sentiment: "up" | "down", reasons: string[], comment: string) {
    setDangGui(true);
    setLoi(null);
    try {
      await sendChatFeedback(answerId, sentiment, reasons, comment);
      onCham({ sentiment, reasons, comment: comment || null });
      setMoPanel(false);
    } catch {
      // Chấm hỏng KHÔNG được nuốt im: người dùng vừa bỏ công gõ nhận xét, mà nút thì không đổi gì cả.
      setLoi("Chưa gửi được, thử lại nhé.");
    } finally {
      setDangGui(false);
    }
  }

  // 26×26, icon 14px theo design 2a (28/09/2026). Rê chuột thì 👍 ngả xanh, 👎 ngả đỏ — báo trước
  // nút sẽ làm gì. Đã chấm thì giữ khối màu đặc như cũ.
  const nut = (dang: "up" | "down") => {
    const bat = daCham?.sentiment === dang;
    const hoverColor = dang === "up" ? "hover:text-[#0056b3]" : "hover:text-[#dc2626]";
    return `w-[26px] h-[26px] flex items-center justify-center rounded transition-colors ${
      bat ? "text-white" : `text-gray-400 hover:bg-gray-100 ${hoverColor}`
    }`;
  };

  return (
    <div className="mt-2.5">
      <div className="flex items-center gap-1">
        {before}
        <button
          type="button"
          onClick={() => gui("up", [], "")}
          disabled={dangGui}
          className={nut("up")}
          style={daCham?.sentiment === "up" ? { backgroundColor: EDU_BLUE } : undefined}
          title="Câu trả lời này hữu ích"
        >
          <ThumbsUp size={14} />
        </button>
        <button
          type="button"
          onClick={() => setMoPanel((v) => !v)}
          disabled={dangGui}
          className={nut("down")}
          style={daCham?.sentiment === "down" ? { backgroundColor: "#b45309" } : undefined}
          title="Câu trả lời này có vấn đề"
        >
          <ThumbsDown size={14} />
        </button>
        {daCham && !moPanel && (
          <span className="text-[11px] text-gray-400 ml-1">Đã gửi, cảm ơn bạn.</span>
        )}
      </div>

      {moPanel && (
        <div className="mt-2 p-3 bg-gray-50 border border-gray-200 rounded">
          <p className="text-xs text-gray-500 mb-2">Chưa ổn ở chỗ nào?</p>
          <div className="flex flex-wrap gap-1.5">
            {reasons.map((r) => {
              const bat = chon.includes(r);
              return (
                <button
                  key={r}
                  onClick={() => setChon((c) => (bat ? c.filter((x) => x !== r) : [...c, r]))}
                  className="text-[11px] px-2 py-1 rounded-full border transition-colors"
                  style={
                    bat
                      ? { color: "#fff", backgroundColor: EDU_BLUE, borderColor: EDU_BLUE }
                      : { color: "#6b7280", borderColor: "#e5e7eb" }
                  }
                >
                  {r}
                </button>
              );
            })}
          </div>
          <textarea
            value={ghiChu}
            onChange={(e) => setGhiChu(e.target.value)}
            rows={2}
            maxLength={2000}
            placeholder="Cụ thể hơn thì càng tốt (không bắt buộc)…"
            className="mt-2 w-full resize-none px-2.5 py-2 bg-white border border-gray-200 rounded text-xs text-gray-700 placeholder-gray-400 focus:outline-none focus:border-[#0056b3]"
          />
          <div className="mt-2 flex items-center gap-2">
            <button
              onClick={() => gui("down", chon, ghiChu)}
              disabled={dangGui}
              className="px-3 py-1.5 rounded text-xs font-medium text-white disabled:opacity-40"
              style={{ backgroundColor: EDU_BLUE }}
            >
              Gửi
            </button>
            <button
              onClick={() => setMoPanel(false)}
              className="text-xs text-gray-400 hover:text-gray-600"
            >
              Bỏ qua
            </button>
            {loi && <span className="text-xs text-red-600">{loi}</span>}
          </div>
        </div>
      )}
      {loi && !moPanel && <p className="text-xs text-red-600 mt-1">{loi}</p>}
    </div>
  );
}
