// Sửa soạn nội dung chunk TRƯỚC KHI VẼ, cho thẻ nguồn ở /chat.
//
// Tách khỏi SourceCard.tsx vì vitest chạy môi trường `node` (vite.config.ts không khai `test`) —
// hàm thuần nằm riêng thì test với tới được, đúng lệ của `answerBlocks.ts` và `admin/review/blockText.ts`.

// `[Môn · Mã · Loại Năm · Đề n]` — 1 dòng, không chứa `]` cũng không xuống dòng.
const NGU_CANH = /^\[[^\]\n]*\]\n\n/;

/**
 * Bỏ dòng ngữ cảnh mà `scripts/chunk_documents.py::_context_prefix` gắn vào ĐẦU MỌI chunk.
 *
 * Dòng đó có để embedding "đọc" được môn — bản thân chuỗi "Câu 3" không mang thông tin môn nào
 * (docs/RAG.md §10.3). Nó là khoá chỉ mục, không phải nội dung đề. Thẻ nguồn đã in y hệt thông tin
 * ấy ở hai dòng phía trên, nên hiện lại lần nữa chỉ ăn mất chỗ của chữ thật.
 *
 * ⚠ Cắt ở TẦNG VẼ, không cắt ở backend: `routes/chat.py` lưu `context_chunks` nguyên văn để snapshot
 * đúng bằng chữ model đã đọc. Đụng vào đó là làm lệch lượt cũ với lượt mới, đổi lấy một dòng CSS.
 *
 * @param tenMon `source.course.name`. `_context_prefix` luôn đặt tên môn ở vị trí đầu, nên đối chiếu
 *   được — và nhờ vậy một chunk mà ĐỀ BÀI thật sự mở đầu bằng `[…]` không bị nuốt mất dòng đầu.
 *   Thiếu tên môn thì cắt theo hình dạng, vẫn hơn là hiện khoá chỉ mục ra cho sinh viên.
 */
export function boNguCanh(content: string, tenMon?: string | null): string {
  const dong = content.match(NGU_CANH);
  if (!dong) return content;
  if (tenMon && !dong[0].includes(tenMon)) return content;
  const con = content.slice(dong[0].length);
  // Body rỗng ⇒ `content` CHÍNH LÀ dòng ngữ cảnh (khi đó không có `\n\n` nên nhánh này hiếm khi
  // chạm tới). Thà hiện thừa một dòng còn hơn hiện ra một hộp trống.
  return con.trim() ? con : content;
}
