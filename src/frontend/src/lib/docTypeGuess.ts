// Helper cho tính năng "Gemini dự đoán loại tài liệu trông giống gì" — dùng chung cho cả 3 luồng upload
// (đơn/batch/bộ nhiều phần). Tách khỏi courseMatch.ts vì khác mối quan tâm (khớp môn học vs phân loại
// tài liệu).
import type { DocType, PredictedDocType } from './api'

// Cụm danh từ cho câu cảnh báo 1 file: "Có vẻ như đây là <...>."
export const DOC_TYPE_NOUN: Record<PredictedDocType, string> = {
  exam: 'tài liệu đề thi',
  book: 'tài liệu giáo trình',
  slides: 'tài liệu slide',
}

// Cụm danh từ số nhiều cho banner "bộ": "Có vẻ như đây là một bộ <...>, ..."
export const DOC_TYPE_SET_NOUN: Record<PredictedDocType, string> = {
  exam: 'đề thi',
  book: 'giáo trình',
  slides: 'slide',
}

// Nhãn tab hiển thị — PHẢI khớp DOC_TYPE_OPTIONS ở UploadModal.tsx; sửa 1 chỗ thì sửa cả 2.
export const DOC_TYPE_TAB_LABEL: Record<PredictedDocType, string> = {
  exam: 'Đề thi',
  book: 'Giáo trình',
  slides: 'Slides',
}

// Đồng thuận toàn bộ dự đoán trong 1 lượt upload (bỏ qua null/undefined — Gemini không chắc):
// mảng rỗng sau khi lọc, hoặc còn ≥2 giá trị khác nhau, hoặc đồng thuận nhưng TRÙNG currentType → null.
// Chỉ khi TẤT CẢ dự đoán còn lại giống nhau và khác currentType mới trả về giá trị đó.
export function unanimousDocTypeGuess(
  predictions: Array<PredictedDocType | null | undefined>,
  currentType: DocType,
): PredictedDocType | null {
  const opinions = predictions.filter((p): p is PredictedDocType => !!p)
  if (opinions.length === 0) return null
  const first = opinions[0]
  if (!opinions.every((p) => p === first)) return null
  return first === currentType ? null : first
}

// Cảnh báo lẻ per-row/part khi 1 file lệch dự đoán nhưng cả lô KHÔNG đồng thuận.
export function docTypeWarningLine(predicted: PredictedDocType): string {
  return `Có vẻ như đây là ${DOC_TYPE_NOUN[predicted]}.`
}

// Banner tổng — chỉ gọi khi đã xác nhận đồng thuận (unanimousDocTypeGuess khác null). count=1 → câu
// "1 file"; count>1 → câu "một bộ". Tách 3 mảnh (thay vì trả 1 chuỗi) để UI chèn phần tên tab thành
// link bấm được, còn lại là chữ thường — không còn khung/nút riêng.
export function docTypeSwitchParts(
  predicted: PredictedDocType,
  tabLabel: string,
  count: number,
): { prefix: string; linkText: string; suffix: string } {
  return {
    prefix:
      count > 1
        ? `Có vẻ như đây là một bộ ${DOC_TYPE_SET_NOUN[predicted]}, chuyển đến `
        : `Có vẻ như đây là ${DOC_TYPE_NOUN[predicted]}, chuyển đến `,
    linkText: `tab ${tabLabel}`,
    suffix: ' chứ?',
  }
}
