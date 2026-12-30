// Trang NGHIỆM THU truy hồi RAG (/admin/chat) — GĐ1b: gõ câu hỏi → xem backend TÁCH ĐƯỢC BỘ LỌC GÌ,
// rồi xem tài liệu nào được trả về và vì sao (kênh nào, điểm bao nhiêu, khớp ở đoạn nào).
//
// Hàng chip bộ lọc là tính năng CHÍNH của trang: parser sai (khớp nhầm môn) sẽ lọc sạch kết quả một
// cách im lặng — nhìn thấy nó nghĩ gì mới bắt được lỗi.
//
// Cố ý KHÔNG render KaTeX: 80% chunk chứa $…$, mục đích của trang này là nhìn thấy đúng chuỗi mà
// embedder đã ăn vào. Render đẹp là che mất khuyết tật đang đi săn — OCR sinh LaTeX hỏng thì KaTeX
// vẫn vẽ ra một thứ trông hợp lý.
//
// ⚠ Từ 14/08/2026 thẻ nguồn ở /chat (`chat/SourceCard.tsx`) thì CÓ render, và cũng bỏ luôn dòng
// ngữ cảnh `[Môn · Mã · …]` ở đầu chunk. Hai trang lệch nhau là CỐ Ý: ở đó sinh viên đối chiếu nội
// dung đề, ở đây admin soi chính cái chuỗi đã đi vào embedding. Đừng "đồng bộ" lại.
import { useState } from "react";
import { ArrowLeft, ExternalLink, Loader2, Search } from "lucide-react";
import { fileUrl, searchDocs, type ChatSearchResult, type ChatSource } from "../../lib/api";

const EDU_BLUE = "#0056b3";
const FONT = "'Inter', 'Segoe UI', system-ui, sans-serif";

// Câu hỏi mẫu soạn theo đúng corpus. Nhóm 1 = hai ca GĐ1a trả SAI (1b phải đảo chiều);
// nhóm 2 = hồi quy nội dung/LaTeX (không được đổi hành vi); nhóm 3 = chốt chặn dương tính giả.
const SAMPLE_QUERIES = [
  "đề thi giữa kỳ Giải tích 1",
  "phương trình vi phân",
  "đề cuối kỳ Xác suất thống kê 2023-2024",
  "đề 2 đại số tuyến tính học kỳ II",
  "MAT1101 giữa kỳ",
  "tính định thức của ma trận cấp 3",
  "cho X ~ B(3; 0.5), tính kỳ vọng và phương sai",
  "tính tổ hợp chập k của n",
];

// Tên tiếng Việt của các bộ lọc, dùng cho băng "đã nới lỏng".
const FILTER_LABELS: Record<string, string> = {
  exam_code: "mã đề",
  semester: "học kỳ",
  academic_year: "năm học",
  exam_type: "loại đề",
};

export default function ChatSearchPage() {
  const [query, setQuery] = useState("");
  const [limit, setLimit] = useState(8);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<ChatSearchResult | null>(null);

  async function run(q: string) {
    const text = q.trim();
    if (!text || loading) return;
    setLoading(true);
    setError("");
    try {
      setResult(await searchDocs(text, limit));
    } catch (err) {
      setResult(null);
      setError(err instanceof Error ? err.message : "Tìm kiếm thất bại.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen bg-gray-50" style={{ fontFamily: FONT }}>
      <div className="max-w-3xl mx-auto px-4 py-6">
        <a
          href="/admin"
          className="inline-flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-700 transition-colors"
        >
          <ArrowLeft size={15} />
          Về bảng quản trị
        </a>

        <h1 className="text-lg font-bold text-gray-800 mt-4">Thử truy hồi RAG (GĐ1b)</h1>
        <p className="text-sm text-gray-500 mt-1">
          Tách bộ lọc bằng luật cứng (không gọi AI) → tìm song song theo metadata và theo vector.
          Chưa sinh câu trả lời.
        </p>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            run(query);
          }}
          className="mt-5 flex items-center gap-2"
        >
          <div className="relative flex-1 min-w-0">
            <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 pointer-events-none" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Hỏi bằng tiếng Việt, ví dụ: đề cuối kỳ Giải tích 1 năm 2023-2024…"
              className="w-full pl-9 pr-3 py-2.5 bg-white border border-gray-200 rounded text-sm text-gray-700 placeholder-gray-400 focus:outline-none focus:border-[#0056b3] focus:ring-2 focus:ring-[#0056b3]/20 transition-all"
            />
          </div>
          <select
            value={limit}
            onChange={(e) => setLimit(Number(e.target.value))}
            className="py-2.5 px-2 bg-white border border-gray-200 rounded text-sm text-gray-600 focus:outline-none focus:border-[#0056b3]"
            title="Số tài liệu trả về"
          >
            {[5, 8, 12, 20].map((n) => (
              <option key={n} value={n}>{n}</option>
            ))}
          </select>
          <button
            type="submit"
            disabled={loading || !query.trim()}
            className="px-5 py-2.5 text-sm font-medium text-white rounded transition-colors disabled:opacity-40"
            style={{ backgroundColor: EDU_BLUE }}
          >
            Tìm
          </button>
        </form>

        {!result && !loading && !error && (
          <div className="mt-5">
            <p className="text-xs text-gray-400 mb-2">Câu hỏi mẫu (bấm để chạy):</p>
            <div className="flex flex-wrap gap-2">
              {SAMPLE_QUERIES.map((s) => (
                <button
                  key={s}
                  onClick={() => { setQuery(s); run(s); }}
                  className="text-xs px-2.5 py-1.5 rounded-full border transition-colors hover:bg-gray-50"
                  style={{ color: EDU_BLUE, borderColor: EDU_BLUE + "40" }}
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {loading && (
          <div className="flex items-center justify-center py-12">
            <Loader2 size={20} className="animate-spin text-gray-400" />
          </div>
        )}

        {error && <p className="mt-5 text-sm text-red-600">{error}</p>}

        {result && !loading && (
          <>
            <FilterBar result={result} />

            {result.sources.length === 0 ? (
              <p className="mt-8 text-sm text-gray-500 text-center">
                {result.notice ?? "Không tìm thấy tài liệu phù hợp."}
              </p>
            ) : (
              <>
                <p className="mt-5 mb-3 text-sm text-gray-500 uppercase tracking-wider">
                  {result.sources.length} tài liệu
                </p>
                <div className="space-y-2">
                  {result.sources.map((s, i) => (
                    <ResultRow key={s.id} rank={i + 1} source={s} />
                  ))}
                </div>
              </>
            )}

            <p className="mt-6 text-xs text-gray-400 leading-relaxed">
              Kênh <b>metadata</b> quét toàn bộ đề thi trong thư viện nên thấy cả tài liệu chưa được
              chunk; kênh <b>vector</b> chỉ thấy tài liệu đã chunk. Nhãn <b>metadata</b> KHÔNG có
              nghĩa là chưa chunk — nó chỉ nghĩa là tài liệu đó trượt kết quả kênh vector, và phần lớn
              nhóm đó vẫn có đoạn trích. Mỗi tài liệu hiện <b>toàn bộ</b> đoạn của nó (bấm{" "}
              <i>Xem thêm</i>), đúng bằng những gì đi vào prompt. Điểm = cosine similarity (1.0 =
              trùng khớp hoàn toàn); mọi chunk cùng môn đều mang cùng dòng ngữ cảnh đầu chunk nên điểm
              bị đẩy cao — chỉ so <b>thứ hạng TRONG một lần tìm</b>, đừng dùng ngưỡng tuyệt đối.
            </p>
          </>
        )}
      </div>
    </div>
  );
}

// Hiện đúng những gì parser hiểu được — chỗ bắt lỗi khớp nhầm môn nhanh nhất.
function FilterBar({ result }: { result: ChatSearchResult }) {
  const f = result.filters;
  const chips: string[] = [];
  if (f.course) chips.push(`Môn: ${f.course.name} · ${f.course.key}`);
  if (f.exam_type) chips.push(`Loại: ${f.exam_type}`);
  if (f.academic_year) chips.push(`Năm: ${f.academic_year}`);
  if (f.semester) chips.push(`Kỳ: ${f.semester}`);
  if (f.exam_code) chips.push(`Đề số: ${f.exam_code}`);

  return (
    <div className="mt-5 space-y-2">
      {chips.length > 0 ? (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-xs text-gray-400">Bộ lọc tách được:</span>
          {chips.map((c) => (
            <span
              key={c}
              className="text-[11px] px-2 py-0.5 rounded-full"
              style={{ color: EDU_BLUE, backgroundColor: EDU_BLUE + "12" }}
            >
              {c}
            </span>
          ))}
        </div>
      ) : (
        <p className="text-xs text-gray-400">Không tách được bộ lọc nào — tìm thuần ngữ nghĩa.</p>
      )}

      {result.relaxed.length > 0 && (
        <p className="text-xs px-2.5 py-1.5 rounded" style={{ color: "#b45309", backgroundColor: "#fffbeb" }}>
          Lọc đủ thì không có kết quả nào — đã bỏ bớt bộ lọc:{" "}
          <b>{result.relaxed.map((k) => FILTER_LABELS[k] ?? k).join(", ")}</b>.
        </p>
      )}

      {!result.used_vector && (
        <p className="text-xs text-gray-400">
          Câu hỏi thuần metadata — trả bằng SQL trên toàn thư viện, <b>không gọi AI</b>.
        </p>
      )}
    </div>
  );
}

// Dải màu điểm — TẠM, chưa hiệu chỉnh (xem ghi chú cuối trang).
function scoreStyle(score: number): { color: string; bg: string } {
  if (score >= 0.75) return { color: "#15803d", bg: "#f0fdf4" };
  if (score >= 0.60) return { color: "#b45309", bg: "#fffbeb" };
  return { color: "#6b7280", bg: "#f9fafb" };
}

const MATCH_BADGE: Record<ChatSource["match"], { text: string; color: string; bg: string }> = {
  both:     { text: "cả hai",   color: EDU_BLUE, bg: EDU_BLUE + "12" },
  vector:   { text: "vector",   color: "#15803d", bg: "#f0fdf4" },
  metadata: { text: "metadata", color: "#6b7280", bg: "#f3f4f6" },
};

function ResultRow({ rank, source }: { rank: number; source: ChatSource }) {
  const [expanded, setExpanded] = useState(false);
  const href = source.doc_type === "link" ? (source.url ?? "#") : fileUrl(source.image_url ?? "");
  const badge = MATCH_BADGE[source.match];

  // Metadata hiển thị đọc TƯƠI từ document_ocr (backend đã COALESCE bản sửa tay / bản OCR).
  const meta = [source.ocr?.exam_type, source.ocr?.academic_year, source.ocr?.exam_code, source.ocr?.semester]
    .filter(Boolean)
    .join(" · ");

  // Đoạn kênh vector đã khớp (nguồn chỉ khớp metadata thì không có) → lấy đoạn đầu làm đại diện.
  const doan = source.chunks ?? [];
  const chinh = doan.find((c) => c.khop) ?? doan[0] ?? null;
  const conLai = doan.filter((c) => c !== chinh);

  // bai_label khi không nhận diện được "Câu N" sẽ rơi về dòng đầu cắt 60 ký tự → cắt lại cho gọn.
  const raw = chinh?.bai_label;
  const label = raw ? (raw.length > 40 ? raw.slice(0, 40) + "…" : raw) : null;

  return (
    <div className="p-3.5 bg-white rounded border border-gray-100">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-xs text-gray-400">#{rank}</span>
            <span
              className="text-[11px] px-2 py-0.5 rounded-full"
              style={{ color: badge.color, backgroundColor: badge.bg }}
              title="kênh đã tìm ra tài liệu này"
            >
              {badge.text}
            </span>
            {label && (
              <span
                className="text-[11px] px-2 py-0.5 rounded-full"
                style={{ color: EDU_BLUE, backgroundColor: EDU_BLUE + "12" }}
              >
                {label}
              </span>
            )}
            {chinh?.section && (
              <span className="text-[11px] px-2 py-0.5 rounded-full bg-gray-100 text-gray-500">
                {chinh.section}
              </span>
            )}
            {doan.length > 1 && (
              <span
                className="text-[11px] px-2 py-0.5 rounded-full bg-gray-100 text-gray-500"
                title="số đoạn của tài liệu này được nạp vào prompt"
              >
                {doan.length} đoạn
              </span>
            )}
          </div>
          <p className="text-sm text-gray-700 truncate mt-1.5">{source.file_name ?? "(không có tên)"}</p>
          <p className="text-xs text-gray-500 mt-0.5 truncate">
            {[source.course.name, source.course.code].filter(Boolean).join(" · ")}
            {meta && <span className="text-gray-400"> — {meta}</span>}
          </p>
        </div>
        <div className="flex items-center gap-2 flex-shrink-0">
          {source.score !== null && (
            <span
              className="text-xs font-mono px-2 py-1 rounded"
              style={{ color: scoreStyle(source.score).color, backgroundColor: scoreStyle(source.score).bg }}
              title="cosine similarity — càng cao càng khớp"
            >
              {source.score.toFixed(4)}
            </span>
          )}
          <a
            href={href}
            target="_blank"
            rel="noopener noreferrer"
            className="text-gray-400 hover:text-[#0056b3] transition-colors"
            title="Mở tệp"
          >
            <ExternalLink size={15} />
          </a>
        </div>
      </div>

      {chinh ? (
        <>
          <pre
            className={`mt-2.5 whitespace-pre-wrap break-words font-mono text-xs text-gray-600 bg-gray-50 rounded p-2.5 ${
              expanded ? "" : "line-clamp-3"
            }`}
          >
            {chinh.content}
          </pre>
          {/* Các đoạn còn lại của cùng tài liệu — đây là trang nghiệm thu, phải soi được ĐÚNG những
              gì đi vào prompt, không chỉ đoạn khớp nhất. */}
          {expanded &&
            conLai.map((c) => (
              <pre
                key={c.chunk_index}
                className="mt-1.5 whitespace-pre-wrap break-words font-mono text-xs text-gray-600 bg-gray-50 rounded p-2.5"
              >
                {c.bai_label && <span className="text-gray-400">{c.bai_label}{"\n"}</span>}
                {c.content}
              </pre>
            ))}
          <button
            onClick={() => setExpanded((v) => !v)}
            className="mt-1.5 text-xs text-gray-400 hover:text-gray-600 transition-colors"
          >
            {expanded ? "Thu gọn" : conLai.length ? `Xem thêm ${conLai.length} đoạn` : "Xem thêm"}
          </button>
        </>
      ) : (
        // Không đoạn nào = tài liệu thật sự chưa được chunk (còn 20 tài liệu như vậy, 08/08/2026).
        <p className="mt-2.5 text-xs text-gray-400 italic">
          Tài liệu chưa được chunk — chưa soi được nội dung, chỉ khớp theo metadata.
        </p>
      )}
    </div>
  );
}
