// Thẻ một tài liệu nguồn dưới câu trả lời chatbot.
//
// Lấy khuôn từ `admin/chat/ChatSearchPage.tsx::ResultRow` — nó đã xử đúng ca không có đoạn trích nào
// (tài liệu khớp bộ lọc nhưng chưa được chunk).
//
// Dùng chung cho lượt ĐANG CHẠY và lượt ĐỌC LẠI: `routes/chat.py::_dung_lai_nguon` trả về đúng hình
// dạng này, và từ migration 044 nó chở cả `chunks` (snapshot) lẫn `cite_index` (suy từ `context_ids`)
// nên hai loại lượt hiện y hệt nhau. Chỉ `luotCu` đổi một câu chữ, cho ca lượt cũ không có snapshot.
//
// 🚨 Một nguồn mang NHIỀU đoạn (nhóm G, 08/08/2026: trung bình 4,6). Thẻ mở sẵn đúng đoạn `khop` —
// mở đoạn đầu là hiện câu 1 của đề trong khi sinh viên đang hỏi về câu 4, và người đọc sẽ tưởng
// trợ giảng trích nhầm.
//
// 🚨 Từ 14/08/2026 `cite_index` thôi là dải 1..n: nó là số BỀN của tài liệu trong cả hội thoại
// (migration 046). Hai hệ quả cho chỗ vẽ: ô số phải chứa được hai chữ số, và đừng bao giờ suy số từ
// vị trí thẻ.
//
// 🚨 KHÔNG vẽ cờ `source.mang_sang` (bỏ 18/08/2026). Từ đợt khung tài liệu, thẻ này chỉ còn phục vụ
// lượt `mode='list'` và lượt bị trần chặn — mà ở đó `_nguon_cu` không chạy, nên đường ĐANG CHẠY
// không bao giờ bật cờ. Đường ĐỌC LẠI thì có: `doc_hoi_thoai` suy cờ bằng `da_gap` cho mọi lượt bất
// kể `mode`. Vẽ nó ra là (1) nhãn chỉ hiện sau khi F5, (2) trên một lượt tra cứu thuần SQL thì chữ
// "từ lượt trước" nói một chuyện chưa hề xảy ra.
//
// Bốn khác biệt so với bản admin, đều có lý do:
//   · nhãn góc là `cite_index` (số trong marker [^n]) chứ không phải thứ hạng #1 #2 — thứ hạng không
//     nói lên điều gì với sinh viên, còn cite_index là thứ họ vừa bấm vào;
//   · BỎ pill điểm cosine: đó là số nghiệm thu, trang admin giữ vì nó sinh ra để soi. Sinh viên
//     không có gì để làm với 0.7231, và số đó còn dễ bị đọc nhầm thành "độ chính xác";
//   · thêm trạng thái `available === false` (F2b) — tài liệu đã bị gỡ khỏi thư viện sau lượt hỏi;
//   · RENDER công thức thay vì in LaTeX thô (xem `DoanTrich` bên dưới) — trang admin cố ý giữ chữ
//     thô vì nó sinh ra để soi chuỗi embedder đã ăn, còn đây là chỗ sinh viên đối chiếu.
import { memo, useState } from "react";
import { ExternalLink } from "lucide-react";
import { fileUrl, type ChatSource } from "../lib/api";
import { RichText } from "../lib/math";
import { boNguCanh } from "./chunkText";

const EDU_BLUE = "#0056b3";

/** Một đoạn trích: chữ + công thức đã render, cao cố định và cuộn được BÊN TRONG.
 *
 *  Không dùng `line-clamp` như bản admin: tiện ích đó cần `display:-webkit-box`, không sống nổi khi
 *  con là thẻ khối (`<p>` của RichText, `<div>` của MathBlock). `max-h` + `overflow-auto` vừa thay
 *  được nó vừa lo luôn công thức inline dài hơn bề ngang thẻ (nên là `auto` chứ không phải `y-auto`).
 *  `overscroll-contain`: cuộn hết hộp thì dừng, không kéo theo cả trang.
 *
 *  Bỏ `font-mono`: KaTeX có bộ chữ riêng, chữ Việt mono vây quanh vừa lệch vừa khó đọc. 13px thay
 *  cho 12px để phân số/chỉ số đọc được, vẫn nhỏ hơn câu trả lời (`text-sm`).
 */
function DoanTrich({
  content,
  tenMon,
  nhan,
}: {
  content: string;
  tenMon?: string | null;
  // `bai_label` của các đoạn PHỤ. Đoạn khớp không cần vì nhãn của nó đã là chip trên đầu thẻ.
  nhan?: string | null;
}) {
  return (
    <div className="mt-1.5 max-h-[9.5rem] overflow-auto overscroll-contain rounded bg-gray-50 p-2.5 text-[13px] leading-relaxed text-gray-700">
      {nhan && <p className="mb-1 text-xs text-gray-400">{nhan}</p>}
      <RichText text={boNguCanh(content, tenMon)} />
    </div>
  );
}

// `anchorId` do nơi gọi cấp chứ không suy từ `source.id`: cùng một tài liệu xuất hiện ở nhiều lượt
// trong một hội thoại là chuyện thường, mà id trùng nhau thì chip của lượt dưới cuộn lên lượt trên.
//
// 🚨 Bọc `memo` KHÔNG phải tối ưu sớm. ChatPage đã phải gom `delta` theo nhịp khung hình vì "render
// lại thẳng tay trên mỗi mẩu là vài nghìn lệnh gọi KaTeX" (ChatPage.tsx:67-70); đợt này đặt KaTeX
// vào cả thẻ nguồn, mà ~8 thẻ đó đứng yên suốt luồng stream. `setLuots` giữ NGUYÊN tham chiếu
// `l.sources` nên so sánh nông của memo khớp — chặn đúng nhánh vừa mở ra.
export const SourceCard = memo(function SourceCard({
  source,
  anchorId,
  noiBat,
  luotCu,
}: {
  source: ChatSource;
  anchorId: string;
  noiBat?: boolean;
  // Lượt dựng lại từ lịch sử (F2b). Đổi đúng một thứ: câu giải thích khi không có đoạn trích nào.
  luotCu?: boolean;
}) {
  const [moRong, setMoRong] = useState(false);
  const con = source.available !== false;
  const href = source.doc_type === "link" ? (source.url ?? "#") : fileUrl(source.image_url ?? "");

  // Metadata đọc TƯƠI từ document_ocr (backend đã COALESCE bản sửa tay / bản OCR) — admin sửa nhãn
  // sau thì lượt hỏi cũ cũng hiện nhãn đã sửa.
  const meta = [source.ocr?.exam_type, source.ocr?.academic_year, source.ocr?.exam_code, source.ocr?.semester]
    .filter(Boolean)
    .join(" · ");

  // Đoạn kênh vector đã khớp; nguồn chỉ khớp metadata thì không có đoạn nào được đánh dấu → lấy đoạn
  // đầu làm đại diện.
  const doan = source.chunks ?? [];
  const chinh = doan.find((c) => c.khop) ?? doan[0] ?? null;
  const con_lai = doan.filter((c) => c !== chinh);

  // bai_label khi không nhận diện được "Câu N" sẽ rơi về dòng đầu cắt 60 ký tự → cắt lại cho gọn.
  const raw = chinh?.bai_label;
  const nhan = raw ? (raw.length > 40 ? raw.slice(0, 40) + "…" : raw) : null;

  return (
    <div
      id={anchorId}
      className={`p-3 bg-white rounded border transition-all duration-300 ${
        noiBat ? "border-[#0056b3] ring-2 ring-[#0056b3]/20" : "border-gray-100"
      } ${con ? "" : "opacity-60"}`}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            {/* `min-w-5 px-1` chứ không phải `w-5`: số nay BỀN theo hội thoại nên nó vượt 9 rất
                nhanh (một cuộc 4 lượt đã tới ~15). Chiều rộng cố định thì số hai chữ số bị bóp. */}
            {source.cite_index != null ? (
              <span
                className="text-[11px] min-w-5 h-5 px-1 flex items-center justify-center rounded font-medium flex-shrink-0"
                style={{ color: EDU_BLUE, backgroundColor: EDU_BLUE + "14" }}
                title={`Được trích dẫn bằng [^${source.cite_index}]`}
              >
                {source.cite_index}
              </span>
            ) : (
              <span
                className="text-[11px] min-w-5 h-5 px-1 flex items-center justify-center rounded bg-gray-100 text-gray-400 flex-shrink-0"
                title="Tìm được nhưng không đưa vào ngữ cảnh — trợ giảng không trích dẫn tài liệu này"
              >
                –
              </span>
            )}
            {nhan && (
              <span
                className="text-[11px] px-2 py-0.5 rounded-full"
                style={{ color: EDU_BLUE, backgroundColor: EDU_BLUE + "12" }}
              >
                {nhan}
              </span>
            )}
            {chinh?.section && (
              <span className="text-[11px] px-2 py-0.5 rounded-full bg-gray-100 text-gray-500">
                {chinh.section}
              </span>
            )}
          </div>
          <p className="text-sm text-gray-700 truncate mt-1.5">{source.file_name ?? "(không có tên)"}</p>
          <p className="text-xs text-gray-500 mt-0.5 truncate">
            {[source.course.name, source.course.code].filter(Boolean).join(" · ")}
            {meta && <span className="text-gray-400"> — {meta}</span>}
          </p>
        </div>
        {con && (
          <a
            href={href}
            target="_blank"
            rel="noopener noreferrer"
            className="text-gray-400 hover:text-[#0056b3] transition-colors flex-shrink-0"
            title="Mở tài liệu"
          >
            <ExternalLink size={15} />
          </a>
        )}
      </div>

      {!con ? (
        <p className="mt-2 text-xs text-gray-400 italic">Tài liệu này không còn trong thư viện.</p>
      ) : chinh ? (
        <>
          <DoanTrich content={chinh.content} tenMon={source.course.name} />
          {/* Các đoạn còn lại của CÙNG tài liệu. Trợ giảng đã đọc hết chúng, nên phải xem lại được
              hết — nếu không thì không có cách nào kiểm câu "đề này đã hỏi X" là đúng hay bịa. */}
          {moRong &&
            con_lai.map((c) => (
              <DoanTrich
                key={c.chunk_index}
                content={c.content}
                tenMon={source.course.name}
                nhan={c.bai_label}
              />
            ))}
          {/* Nút này TRƯỚC ĐÂY kiêm hai việc: bỏ cắt cụt đoạn chính + mở các đoạn còn lại. Đoạn chính
              nay cuộn được nên chỉ còn việc thứ hai — tài liệu một đoạn thì ẩn hẳn, đừng để lại một
              nút bấm vào không xảy ra gì. */}
          {con_lai.length > 0 && (
            <button
              onClick={() => setMoRong((v) => !v)}
              className="mt-1.5 text-xs text-gray-400 hover:text-gray-600 transition-colors"
            >
              {moRong ? "Thu gọn" : `Xem thêm ${con_lai.length} đoạn`}
            </button>
          )}
        </>
      ) : luotCu && source.cite_index == null ? (
        // Nguồn bị cổng liên quan chặn (hoặc bị ngân sách cắt): snapshot CỐ Ý chỉ giữ những gì model
        // thật sự đọc, nên ở đây không có gì — và đó là sự thật đáng nói, không phải một lỗ hổng.
        // Lượt đang chạy vẫn hiện đoạn trích của nhóm này (bằng chứng "tìm được nhưng không dùng");
        // đọc lại thì mất phần chữ, giữ lại phần khẳng định.
        <p className="mt-2 text-xs text-gray-400 italic">
          Trợ giảng không đọc tài liệu này khi trả lời.
        </p>
      ) : luotCu ? (
        // Lượt hỏi từ TRƯỚC migration 044 (08/08/2026): tài liệu CÓ vào câu trả lời (còn `cite_index`)
        // nhưng ngữ cảnh chưa được chụp lại. Cố ý KHÔNG lấy chunk hiện tại ra thay thế — chunk hôm nay
        // không phải chunk model đã đọc hôm đó, và một đoạn trích sai tệ hơn hẳn không có đoạn nào.
        <p className="mt-2 text-xs text-gray-400 italic">
          Đoạn trích của lượt này không được lưu lại.
        </p>
      ) : (
        // Không đoạn nào ở một lượt ĐANG CHẠY: tài liệu thật sự chưa được chunk (còn 20 tài liệu như
        // vậy, 08/08/2026 — 16 đề + 4 link đang `pending` OCR).
        <p className="mt-2 text-xs text-gray-400 italic">
          Chưa soi được nội dung tài liệu này — chỉ khớp theo thông tin đề.
        </p>
      )}
    </div>
  );
});
