import { useEffect, useState } from "react";
import { Loader2, AlertCircle, FileSearch, CheckCircle2, RefreshCw, Play, Copy, Flag } from "lucide-react";
import { ocrApi, type OcrDocListItem } from "../../lib/api";

const EDU_BLUE = "#0056b3";

// Badge trạng thái OCR toàn văn (documents.content_ocr_status).
const OCR_STATUS: Record<string, { label: string; color: string; bg: string }> = {
  done:    { label: "Hoàn tất",  color: "#16a34a", bg: "#dcfce7" },
  pending: { label: "Đang chờ",  color: "#6b7280", bg: "#f3f4f6" },
  failed:  { label: "Lỗi",       color: "#dc2626", bg: "#fee2e2" },
  skipped: { label: "Bỏ qua",    color: "#b45309", bg: "#fef3c7" },
};

// Badge PHỤ, đứng CẠNH badge trên chứ không thay nó: OCR đúng là đã chạy xong ("Hoàn tất" không hề
// sai) — cái hỏng là nội dung. Xem migration 036 + _ocr_warning() ở backend.
const OCR_WARNING: Record<string, { label: string; title: string }> = {
  empty: {
    label: "OCR rỗng",
    title:
      "MinerU không nhận ra vùng nội dung nào — gần như luôn do ảnh nguồn bị xoay 90°. " +
      "Xoay ảnh (scripts/rotate_source.py) rồi OCR lại.",
  },
  rotated: {
    label: "Nghi xoay trang",
    title:
      "Hộp chữ cao hơn rộng (trung vị w/h < 0.35) — dấu hiệu trang bị xoay 90°. Block trích ra " +
      "nhiều khả năng thiếu và sai thứ tự đọc. Xoay ảnh (scripts/rotate_source.py) rồi OCR lại.",
  },
};

// Badge trạng thái chunk+embed (documents.embed_status) — CÓ đủ 5 trạng thái kể cả 'processing' (khác
// OCR_STATUS ở trên, hiện thiếu 'processing' và fallback nhầm về badge 'pending').
const EMBED_STATUS: Record<string, { label: string; color: string; bg: string }> = {
  done:       { label: "Đã embed",   color: "#16a34a", bg: "#dcfce7" },
  processing: { label: "Đang xử lý", color: EDU_BLUE,   bg: "#e0f2fe" },
  pending:    { label: "Đang chờ",   color: "#6b7280", bg: "#f3f4f6" },
  failed:     { label: "Lỗi",        color: "#dc2626", bg: "#fee2e2" },
  skipped:    { label: "Bỏ qua",     color: "#b45309", bg: "#fef3c7" },
};

// Nhãn loại tài liệu. CỐ Ý không có 'exam': đề chiếm gần hết bảng, gắn nhãn cho cả trăm dòng chỉ
// làm loãng đúng dòng cần chú ý — nên vắng nhãn ở đây NGHĨA LÀ đề thi. Tím của slides lấy theo
// approval-tab.tsx để cùng một loại không mang hai màu ở hai trang admin.
const NHAN_LOAI: Record<string, { label: string; color: string; bg: string }> = {
  book:   { label: "Giáo trình", color: "#92400e", bg: "#fef3c7" },
  slides: { label: "Slides",     color: "#6b21a8", bg: "#f3e8ff" },
};

function fmtDate(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleDateString("vi-VN") + " " + d.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });
}

/**
 * Tab "Duyệt OCR": danh sách tài liệu đã/đang OCR toàn văn + tiến độ duyệt block.
 * Click 1 dòng có kết quả OCR → mở trang duyệt full-screen /admin/review/<id>.
 *
 * Server trả các loại trong REVIEW_DOC_TYPES (đề thi + giáo trình + slides) và đã sắp sẵn "cần duyệt
 * lên đầu" (xem list_ocr_documents) — component KHÔNG sort lại, chỉ đếm để hiện tiến độ ở header.
 */
export function OcrReviewTab() {
  const [docs, setDocs] = useState<OcrDocListItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  // id đang chờ phản hồi "Chạy OCR ngay" — chặn double-click + hiện spinner đúng dòng đó.
  const [running, setRunning] = useState<string | null>(null);
  // Song sinh với `running` nhưng cho nút "Chunk + Embed ngay" — 2 nút độc lập trên cùng 1 dòng nên
  // cần state riêng, không chung chặn double-click với nút OCR.
  const [runningEmbed, setRunningEmbed] = useState<string | null>(null);

  const load = () => {
    setDocs(null);
    setError(null);
    ocrApi
      .documents()
      .then((res) => setDocs(res.documents))
      .catch((err) => setError(err instanceof Error ? err.message : "Không tải được danh sách"));
  };

  useEffect(load, []);

  // Retry tài liệu 'failed' hoặc đẩy vượt hàng đợi book/slides đang chờ batch cuối ngày (xem
  // routes/ocr.py::enqueue_ocr). Backend trả 202 ngay — tải lại danh sách sau một nhịp ngắn để
  // người dùng thấy trạng thái chuyển 'processing' (OCR thật thường mất vài giây tới vài phút).
  const runNow = (id: string) => {
    setRunning(id);
    ocrApi
      .run(id)
      .then(() => { setTimeout(load, 1500); })
      .catch((err) => setError(err instanceof Error ? err.message : "Không chạy được OCR"))
      .finally(() => setRunning(null));
  };

  // Retry tài liệu embed_status='failed' hoặc đẩy vượt quét dọn-sót ~45 phút (routes/ocr.py::
  // enqueue_chunk_embed). 409 nếu tài liệu chưa qua cổng sign-off — hiện thành lỗi chung của trang.
  const runChunkEmbed = (id: string) => {
    setRunningEmbed(id);
    ocrApi
      .runChunkEmbed(id)
      .then(() => { setTimeout(load, 1500); })
      .catch((err) => setError(err instanceof Error ? err.message : "Không chạy được chunk+embed"))
      .finally(() => setRunningEmbed(null));
  };

  if (error) {
    return (
      <div className="bg-white border border-gray-200 p-8 flex flex-col items-center text-center">
        <AlertCircle size={28} style={{ color: "#dc2626" }} />
        <p className="text-sm text-gray-600 mt-3">{error}</p>
        <button
          onClick={load}
          className="mt-4 flex items-center gap-2 px-4 py-2 text-sm font-medium text-white"
          style={{ backgroundColor: EDU_BLUE }}
        >
          <RefreshCw size={14} /> Thử lại
        </button>
      </div>
    );
  }

  if (docs === null) {
    return (
      <div className="bg-white border border-gray-200 p-12 flex flex-col items-center">
        <Loader2 size={26} className="animate-spin" style={{ color: EDU_BLUE }} />
        <p className="text-sm text-gray-500 mt-3">Đang tải danh sách tài liệu…</p>
      </div>
    );
  }

  // Cùng cách phân loại với review_rank ở server — chỉ để hiện số, không đổi thứ tự.
  const todo = docs.filter((d) => d.block_count != null && (d.signoff == null || d.signoff.stale)).length;
  const done = docs.filter((d) => d.signoff != null && !d.signoff.stale).length;
  const noOcr = docs.filter((d) => d.block_count == null).length;
  const broken = docs.filter((d) => d.ocr_warning != null).length;
  const dup = docs.filter((d) => d.duplicate != null).length;
  const otherSchool = docs.filter((d) => d.school_match?.result === "other").length;

  return (
    <div className="bg-white border border-gray-200">
      <div className="px-5 py-4 border-b border-gray-200 flex items-center justify-between">
        <div>
          <h2 className="text-sm font-bold text-gray-800">Duyệt block OCR toàn văn</h2>
          <p className="text-xs text-gray-400 mt-0.5">
            Chỉ hiện <b className="font-medium">đề thi</b> (loại tài liệu duy nhất đang nạp cho chatbot),
            tài liệu <b className="font-medium">cần duyệt xếp lên đầu</b>.
          </p>
          <p className="text-xs mt-1">
            <span style={{ color: todo > 0 ? "#b45309" : "#9ca3af" }}>{todo} cần duyệt</span>
            <span className="text-gray-300"> · </span>
            <span className="text-gray-500">{done} đã xác nhận</span>
            {noOcr > 0 && (
              <>
                <span className="text-gray-300"> · </span>
                <span className="text-gray-400">{noOcr} chưa có OCR</span>
              </>
            )}
            {broken > 0 && (
              <>
                <span className="text-gray-300"> · </span>
                <span style={{ color: "#dc2626" }}>{broken} nghi lỗi OCR</span>
              </>
            )}
            {dup > 0 && (
              <>
                <span className="text-gray-300"> · </span>
                <span style={{ color: "#b45309" }}>{dup} nghi trùng đề</span>
              </>
            )}
            {otherSchool > 0 && (
              <>
                <span className="text-gray-300"> · </span>
                <span style={{ color: "#b45309" }}>{otherSchool} nghi trường khác</span>
              </>
            )}
          </p>
        </div>
        <button onClick={load} className="p-1.5 text-gray-400 hover:text-gray-600 transition-colors" title="Tải lại">
          <RefreshCw size={15} />
        </button>
      </div>

      <table className="w-full text-sm">
        <thead>
          <tr className="text-xs text-gray-400 uppercase tracking-wide border-b border-gray-100">
            <th className="text-left font-medium px-5 py-2.5">Tên tệp</th>
            <th className="text-left font-medium px-3 py-2.5">Trạng thái OCR</th>
            <th className="text-right font-medium px-3 py-2.5">Trang</th>
            <th className="text-right font-medium px-3 py-2.5">Block</th>
            <th className="text-left font-medium px-3 py-2.5">Đã duyệt</th>
            <th className="text-left font-medium px-3 py-2.5">Xác nhận</th>
            <th className="text-left font-medium px-3 py-2.5">Chunk/Embed</th>
            <th className="text-left font-medium px-5 py-2.5">Cập nhật</th>
          </tr>
        </thead>
        <tbody>
          {docs.map((doc) => {
            const status = OCR_STATUS[doc.content_ocr_status] ?? OCR_STATUS.pending;
            const warning = doc.ocr_warning ? OCR_WARNING[doc.ocr_warning] : null;
            const openable = doc.block_count != null;
            const nhan = NHAN_LOAI[doc.doc_type];
            return (
              <tr
                key={doc.id}
                onClick={() => { if (openable) window.location.href = `/admin/review/${doc.id}`; }}
                className={`border-b border-gray-50 ${openable ? "cursor-pointer hover:bg-gray-50" : "opacity-50"}`}
                title={openable ? "Mở trang duyệt block" : "Chưa có kết quả OCR toàn văn"}
              >
                <td className="px-5 py-3">
                  <div className="flex items-center gap-2 text-gray-700">
                    <FileSearch size={15} className="flex-shrink-0" style={{ color: openable ? EDU_BLUE : "#9ca3af" }} />
                    <span className="font-medium truncate max-w-md">{doc.file_name ?? doc.image_path ?? doc.id}</span>
                    {nhan && (
                      <span
                        className="inline-flex flex-shrink-0 px-1.5 py-0.5 text-[10px] font-medium"
                        style={{ backgroundColor: nhan.bg, color: nhan.color, borderRadius: 3 }}
                      >
                        {nhan.label}
                      </span>
                    )}
                  </div>
                </td>
                <td className="px-3 py-3">
                  <div className="flex flex-wrap items-center gap-1">
                    <span
                      className="inline-flex px-2 py-0.5 text-xs font-medium"
                      style={{ color: status.color, backgroundColor: status.bg, borderRadius: 3 }}
                    >
                      {status.label}
                    </span>
                    {warning && (
                      <span
                        className="inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium"
                        style={{ color: "#dc2626", backgroundColor: "#fee2e2", borderRadius: 3 }}
                        title={warning.title}
                      >
                        <AlertCircle size={11} /> {warning.label}
                      </span>
                    )}
                    {doc.duplicate && (
                      <span
                        className="inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium"
                        style={{ color: "#b45309", backgroundColor: "#fef3c7", borderRadius: 3 }}
                        title={
                          (doc.duplicate.score === null
                            // Cụm dựng từ mã băm: không có phép đo nào, và in "Giống 0%" ở đây là
                            // nói ngược hẳn sự thật (hai tệp giống nhau TỪNG BYTE).
                            ? `Trùng khít từng byte với `
                            : `Giống ${Math.round(doc.duplicate.score * 100)}% (so khớp OCR toàn văn) với `) +
                          `${doc.duplicate.of_file_name ?? doc.duplicate.of_document_id}` +
                          // Đã gỡ ⇒ bản gốc KHÔNG có trong bảng này (câu truy vấn lọc deleted_at),
                          // nên "soi bằng mắt" là việc không làm được nếu không nói ra.
                          (doc.duplicate.of_da_go
                            ? " (bản gốc ĐÃ BỊ GỠ, không có trong bảng này — có thể là bản đăng lại)"
                            : "") +
                          ` — có thể là ảnh chụp/scan khác của cùng 1 đề. Ngưỡng còn tạm, cần soi ` +
                          `bằng mắt trước khi xử lý.`
                        }
                      >
                        <Copy size={11} /> Nghi trùng đề
                      </span>
                    )}
                    {doc.school_match?.result === "other" && (
                      <span
                        className="inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium"
                        style={{ color: "#b45309", backgroundColor: "#fef3c7", borderRadius: 3 }}
                        title={
                          `Header đọc được không khớp tên trường HUS` +
                          (doc.school_match.snippet ? `: "${doc.school_match.snippet}"` : "") +
                          `. Tín hiệu còn mới, chưa có ca thật nào kiểm chứng — cần soi bằng mắt trước khi xử lý.`
                        }
                      >
                        <Flag size={11} /> Nghi trường khác
                      </span>
                    )}
                    {(doc.content_ocr_status === "pending" || doc.content_ocr_status === "failed") && (
                      <button
                        onClick={(e) => { e.stopPropagation(); runNow(doc.id); }}
                        disabled={running === doc.id}
                        className="inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium border border-gray-200 text-gray-600 hover:bg-gray-50 disabled:opacity-50"
                        style={{ borderRadius: 3 }}
                        title={doc.content_ocr_status === "failed" ? "Thử OCR lại" : "Chạy OCR ngay, không chờ lượt quét tự động"}
                      >
                        {running === doc.id ? <Loader2 size={11} className="animate-spin" /> : <Play size={11} />}
                        Chạy OCR ngay
                      </button>
                    )}
                  </div>
                </td>
                <td className="px-3 py-3 text-right text-gray-600">{doc.page_count ?? "—"}</td>
                <td className="px-3 py-3 text-right text-gray-600">{doc.block_count ?? "—"}</td>
                <td className="px-3 py-3">
                  {doc.block_count == null ? (
                    <span className="text-gray-400">—</span>
                  ) : (
                    <div>
                      <span className={doc.reviewed_count > 0 ? "text-gray-700 font-medium" : "text-gray-400"}>
                        {doc.reviewed_count}/{doc.block_count} block
                      </span>
                      {(doc.removed_count > 0 || doc.replaced_count > 0) && (
                        <div className="text-xs text-gray-400 mt-0.5">
                          {doc.removed_count > 0 && `${doc.removed_count} bỏ`}
                          {doc.removed_count > 0 && doc.replaced_count > 0 && " · "}
                          {doc.replaced_count > 0 && `${doc.replaced_count} sửa`}
                        </div>
                      )}
                    </div>
                  )}
                </td>
                <td className="px-3 py-3">
                  {doc.signoff == null ? (
                    <span className="text-xs text-gray-400">Chưa</span>
                  ) : doc.signoff.stale ? (
                    <span
                      className="inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium"
                      style={{ color: "#b45309", backgroundColor: "#fef3c7", borderRadius: 3 }}
                      title="Đã xác nhận trên bản blocks cũ — tài liệu đã re-OCR, cần duyệt lại"
                    >
                      <AlertCircle size={11} /> Bản cũ
                    </span>
                  ) : (
                    <span
                      className="inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium"
                      style={{ color: "#16a34a", backgroundColor: "#dcfce7", borderRadius: 3 }}
                    >
                      <CheckCircle2 size={11} /> Đã xác nhận
                    </span>
                  )}
                </td>
                <td className="px-3 py-3">
                  {doc.signoff == null ? (
                    // Chưa xác nhận mà còn chunk: tài liệu bị sửa (hoặc bấm Hủy xác nhận) SAU lần xác
                    // nhận trước. Sửa không rút chunk (routes/ocr.py::_void_signoff), nên chatbot vẫn
                    // đang trả lời bằng bản đó — hiện "—" ở đây là nói sai.
                    doc.chunk_count > 0 ? (
                      <span
                        className="text-xs text-gray-500 whitespace-nowrap"
                        title="Chatbot vẫn dùng bản xác nhận lần trước cho tới khi xác nhận lại"
                      >
                        {doc.chunk_count} chunk · bản trước
                      </span>
                    ) : (
                      <span className="text-gray-400">—</span>
                    )
                  ) : (
                    <div className="flex flex-wrap items-center gap-1">
                      {(() => {
                        const embed = EMBED_STATUS[doc.embed_status] ?? EMBED_STATUS.pending;
                        return (
                          <span
                            className="inline-flex px-2 py-0.5 text-xs font-medium"
                            style={{ color: embed.color, backgroundColor: embed.bg, borderRadius: 3 }}
                          >
                            {embed.label}
                          </span>
                        );
                      })()}
                      <span className="text-xs text-gray-400">{doc.chunk_count} chunk</span>
                      {doc.embed_status === "failed" && (
                        <button
                          onClick={(e) => { e.stopPropagation(); runChunkEmbed(doc.id); }}
                          disabled={runningEmbed === doc.id}
                          className="inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium border border-gray-200 text-gray-600 hover:bg-gray-50 disabled:opacity-50"
                          style={{ borderRadius: 3 }}
                          title="Thử chunk + embed lại"
                        >
                          {runningEmbed === doc.id ? <Loader2 size={11} className="animate-spin" /> : <Play size={11} />}
                          Chunk + Embed ngay
                        </button>
                      )}
                    </div>
                  )}
                </td>
                <td className="px-5 py-3 text-xs text-gray-400 whitespace-nowrap">{fmtDate(doc.updated_at)}</td>
              </tr>
            );
          })}
          {docs.length === 0 && (
            <tr>
              <td colSpan={8} className="px-5 py-10 text-center text-sm text-gray-400">
                Chưa có đề thi nào được OCR toàn văn.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
