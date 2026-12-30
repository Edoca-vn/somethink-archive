// Trạng thái MỘT lượt trên màn hình chat, và cách dựng nó từ hai nguồn khác nhau:
//   · `luotMoi()`  — lượt đang chạy, các trường được điền dần theo luồng NDJSON;
//   · `tuLichSu()` — lượt ĐỌC LẠI từ `GET /api/chat/conversations/{id}` (F2b).
//
// Tách khỏi ChatPage.tsx để `tuLichSu` test được mà không phải render gì — cùng lý do với
// `answerBlocks.ts`. Đây là chỗ dễ sai lặng lẽ nhất của F2b: map hụt một trường thì lượt cũ hiện
// SAI TRẠNG THÁI (vd lượt bị trần chặn trông y như lượt `list` bình thường) mà không có lỗi nào nổ.
import type {
  ChatAttachmentSource, ChatFeedback, ChatFilters, ChatHistoryTurn, ChatPhamVi, ChatSource,
} from "../lib/api";

export type Luot = {
  hoi: string;
  answer: string;
  sources: ChatSource[];
  notice: string | null;
  // File đính kèm có đoạn trong lời nhắc lượt này (Plan B). Số `[^n]` của file bền theo hội thoại, nên
  // lượt chỉ nhắc lại file qua thẻ danh tính không có file đó ở đây — chip tra trong danh sách gộp.
  attachments: ChatAttachmentSource[];
  // Vì sao lượt có file mà file không được dùng (hết hạn mức, lượt `list`). Chỉ có ở lượt ĐANG chạy:
  // lịch sử không lưu câu này, giống `phamVi`.
  attachmentNotice: string | null;
  filters: ChatFilters | null;
  // Tiêu chí thang nới lỏng đã TỰ BỎ vì lọc đủ thì 0 kết quả. Đi cùng `filters` ở mọi đường —
  // hiện chip mà thiếu nó là khoe một bộ lọc chưa từng chạy.
  relaxed: string[];
  // Kho có bao nhiêu / bộ lọc giữ bao nhiêu. Chỉ có ở lượt ĐANG chạy: xem `ChatPhamVi`.
  phamVi: ChatPhamVi | null;
  // Tiêu chí NGƯỜI DÙNG bỏ bằng nút ✕ để tạo ra lượt này. Chỉ để hiện nhãn "hỏi lại" cho khỏi
  // trông như gõ trùng câu — backend đã tự bền hoá việc bỏ lọc qua `prev_filters`.
  boQua: string[];
  mode: "generate" | "list" | null;
  budget: "chung" | "nguoi" | null;
  rewritten: string | null;
  retryDelay: number | null;
  finishReason: string | null;
  loi: string | null;
  daNgat: boolean;
  xong: boolean;
  // Khoá để chấm 👍/👎. Lượt đang chạy nhận nó ở event `done`; lượt đọc lại có sẵn từ đầu.
  answerId: string | null;
  feedback: ChatFeedback | null;
  // Lượt dựng lại từ lịch sử. Đổi đúng MỘT thứ ở giao diện: thẻ nguồn không có đoạn trích thì lời
  // giải thích khác hẳn (lượt trước migration 044 ≠ tài liệu chưa được chunk).
  daDocLai: boolean;
};

export function luotMoi(hoi: string, boQua: string[] = []): Luot {
  return {
    hoi, answer: "", sources: [], notice: null, attachments: [], attachmentNotice: null,
    filters: null, relaxed: [], phamVi: null,
    boQua, mode: null, budget: null,
    rewritten: null, retryDelay: null, finishReason: null, loi: null, daNgat: false, xong: false,
    answerId: null, feedback: null, daDocLai: false,
  };
}

// Lượt cũ bị trần chặn KHÔNG được nhìn giống lượt `list` thật (câu thuần metadata, trả bằng SQL và
// không tốn đồng nào). Backend phân biệt được hai ca nên giao diện cũng phải phân biệt —
// `conversations._LUOT_SQL` chở `mode`/`used_vector`/`error` sang chính vì việc này. Câu giải thích
// gốc thì không lưu, nên dựng lại ở đây.
const NOTICE_TRAN =
  "Lượt này đã hết hạn mức token nên trợ giảng chỉ trả tài liệu, không viết câu trả lời.";

export function tuLichSu(t: ChatHistoryTurn): Luot {
  return {
    hoi: t.query,
    answer: t.answer ?? "",
    sources: t.sources,
    notice: t.budget ? NOTICE_TRAN : null,
    // `?? []` cho lượt trước Plan B và cho API cũ.
    attachments: t.attachment_sources ?? [],
    attachmentNotice: null,
    filters: t.filters,
    // `?? []` vì lượt ghi TRƯỚC khi `_LUOT_SQL` chở cột này sang (10/08/2026) không có nó. Cột trong
    // DB là NOT NULL DEFAULT '{}' nên đây chỉ là lá chắn cho API cũ, không phải ca thường gặp.
    relaxed: t.relaxed ?? [],
    // Con số phạm vi CỐ Ý không lưu DB — xem `ChatPhamVi`. Lượt đọc lại hiện chip nhưng không hiện
    // dòng đếm; lệch nhẹ giữa hai chế độ, và đó là lựa chọn chứ không phải thiếu sót.
    phamVi: null,
    boQua: [],
    mode: t.mode,
    budget: t.budget,
    // `query_rewritten`/`finish_reason` có trong DB nhưng `luot_cua` không chở sang: câu bị cắt ở
    // trần độ dài đã nằm sẵn trong `answer` lưu lại, còn "hiểu thành …" là thông tin của lúc đang
    // hỏi. Thêm chúng vào là mở rộng hợp đồng API để hiện hai dòng chữ không ai đọc lại.
    rewritten: null,
    retryDelay: null,
    finishReason: null,
    loi: null,
    daNgat: t.ngat_giua_chung,
    xong: true,
    answerId: t.answer_id,
    feedback: t.feedback,
    daDocLai: true,
  };
}

/** Nhãn cho danh sách nguồn — `null` nghĩa là KHÔNG hiện gì cả: không nhãn, không thẻ.
 *
 *  Ca `null` đáng nói, đo thật 08/08/2026 — câu "Xin chào": cổng liên quan chặn SẠCH 10/10 nguồn
 *  (đỉnh 0,629 < `SAN_LIEN_QUAN` = 0,65, nằm gọn trong dải "ngoài miền" 0,502…0,637 mà `evals/scores`
 *  đo hôm 31/07), nên `context_ids` rỗng và model trả lời bằng kiến thức chung, không trích dẫn gì.
 *
 *  Bản 08/08 gập danh sách lại thành một dòng "Tìm được N tài liệu nhưng không đủ liên quan…". Bản
 *  này (09/08) bỏ hẳn dòng đó: nó mới sửa được nửa vấn đề. Dưới một câu chào thì chính VIỆC THÔNG BÁO
 *  mới là cái lạc lõng — người dùng có hỏi gì về tài liệu đâu mà phải báo cáo kết quả tìm kiếm. Backend
 *  vẫn gửi nguyên nguồn bị chặn sang (`answering.gan_cite_index`) và quyết định đó vẫn đúng; đây thuần
 *  tuý là tầng hiển thị chọn im lặng.
 *
 *  🚨 CHỈ im lặng khi `mode === 'generate'`. Ở lượt `list` — câu thuần metadata, và cả lượt bị trần
 *  chặn (hạ cấp xuống `list`) — danh sách nguồn CHÍNH LÀ sản phẩm, không có câu trả lời nào khác. Ẩn
 *  nó là giấu đi thứ duy nhất lượt đó giao được. Một mình điều kiện "mọi nguồn đều không có cite_index"
 *  KHÔNG phân biệt được hai ca này: lượt `list` cũng thường xuyên rơi vào đó.
 *
 *  Chip `[^n]` không bao giờ trỏ vào chỗ vừa ẩn: `ChatPage.cuonToiNguon` dò nguồn theo `cite_index`,
 *  mà ta chỉ ẩn khi KHÔNG nguồn nào có `cite_index`.
 *
 *  File đính kèm (Plan B) đếm riêng: file chỉ có mặt ở đây khi đoạn của nó đã vào lời nhắc, tức model
 *  đã đọc nó. Lượt hỏi thuần về file (không đề kho nào được trích) vẫn phải có dải này để mở khung.
 */
export function tomTatNguon(l: Luot): string | null {
  const tong = l.sources.length;
  const soDan = l.sources.filter((s) => s.cite_index != null).length;
  const kho =
    !tong || (l.mode === "generate" && soDan === 0)
      ? null
      : soDan === tong
        ? `${tong} tài liệu`
        : `${tong} tài liệu (${soDan} được trích dẫn)`;
  const soFile = (l.attachments ?? []).length;
  const file = soFile ? `${soFile} file bạn gửi` : null;
  return [kho, file].filter(Boolean).join(" · ") || null;
}

/** Lịch sử gửi kèm câu hỏi tiếp — NGUYÊN VĂN, không bóc marker `[^n]`.
 *
 *  `answering._cat_lich_su` đã gọi `bo_marker_cite` ở backend; bóc thêm ở đây chỉ tạo ra bản thứ hai
 *  để nó trôi lệch. Lượt không có câu trả lời (mode 'list', bị trần chặn, hỏng) chỉ góp phần `user`:
 *  nhét một lượt `model` rỗng vào là dạy model rằng im lặng là một câu trả lời hợp lệ.
 */
export function lichSuGui(luots: Luot[]): { role: "user" | "model"; content: string }[] {
  const ra: { role: "user" | "model"; content: string }[] = [];
  for (const l of luots) {
    ra.push({ role: "user", content: l.hoi });
    if (l.answer) ra.push({ role: "model", content: l.answer });
  }
  return ra;
}
