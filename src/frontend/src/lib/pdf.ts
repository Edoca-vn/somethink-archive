import { PDFDocument } from 'pdf-lib'

// Ghép nhiều ẢNH thành 1 file PDF ngay trên trình duyệt (mỗi ảnh = 1 trang).
// Dùng cho luồng "quét đề": camera/thư viện cho ra các ảnh JPEG → gộp lại thành 1 tài liệu PDF nhiều trang.

const MAX_EDGE = 2000      // giảm cạnh dài tối đa (ảnh điện thoại 3–12MP) để PDF không phình > 20MB
const JPEG_QUALITY = 0.8   // nén vừa phải, vẫn đọc rõ chữ

// Nạp 1 File ảnh qua <img> (tương thích rộng, kể cả Safari) — trả về element đã decode.
function loadImage(file: File): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file)
    const img = new Image()
    img.onload = () => { URL.revokeObjectURL(url); resolve(img) }
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('Không giải mã được ảnh')) }
    img.src = url
  })
}

// Ảnh bất kỳ → bytes JPEG đã giảm kích thước. Canvas vừa nén, vừa chuẩn hóa định dạng
// (pdf-lib chỉ nhúng JPG/PNG; WEBP từ thư viện sẽ được canvas chuyển sang JPEG).
async function imageToJpegBytes(file: File): Promise<Uint8Array> {
  const img = await loadImage(file)
  const scale = Math.min(1, MAX_EDGE / Math.max(img.naturalWidth, img.naturalHeight))
  const w = Math.max(1, Math.round(img.naturalWidth * scale))
  const h = Math.max(1, Math.round(img.naturalHeight * scale))

  const canvas = document.createElement('canvas')
  canvas.width = w
  canvas.height = h
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('Trình duyệt không hỗ trợ canvas 2D.')
  ctx.drawImage(img, 0, 0, w, h)

  const blob: Blob = await new Promise((resolve, reject) =>
    canvas.toBlob((b) => (b ? resolve(b) : reject(new Error('Nén ảnh thất bại'))), 'image/jpeg', JPEG_QUALITY),
  )
  return new Uint8Array(await blob.arrayBuffer())
}

// Đặt tên file PDF an toàn từ tiêu đề (bỏ ký tự không hợp lệ, cắt ngắn).
function safeBaseName(name: string): string {
  return (name || 'de-thi').replace(/[\\/:*?"<>|]+/g, ' ').trim().slice(0, 100) || 'de-thi'
}

// Ghép danh sách ảnh → 1 File PDF. Ảnh nào không giải mã được (vd HEIC) sẽ bị bỏ qua.
// Ném lỗi nếu không có trang nào hợp lệ.
export async function imagesToPdf(images: File[], baseName = 'de-thi'): Promise<File> {
  const pdf = await PDFDocument.create()
  for (const img of images) {
    let jpeg: Uint8Array
    try {
      jpeg = await imageToJpegBytes(img)
    } catch {
      continue // bỏ qua trang lỗi, tiếp tục với các trang còn lại
    }
    const embedded = await pdf.embedJpg(jpeg)
    const page = pdf.addPage([embedded.width, embedded.height])
    page.drawImage(embedded, { x: 0, y: 0, width: embedded.width, height: embedded.height })
  }
  if (pdf.getPageCount() === 0) {
    throw new Error('Không tạo được PDF — các ảnh không hợp lệ.')
  }
  const bytes = await pdf.save()
  return new File([bytes], `${safeBaseName(baseName)}.pdf`, { type: 'application/pdf' })
}

const BARE_IMAGE_EXTS = ['.jpg', '.jpeg', '.png', '.webp']

// Bộ giáo trình/slides/notes (tab "bộ nhiều phần") CHỈ nhận PDF/DOCX/PPTX — KHÔNG nhận ảnh trần, khác tab
// Đề thi vốn nhận thẳng ảnh. Dùng khi "chuyển tab" mang 1 file ảnh JPG/PNG rời (không phải camera, vốn đã
// gộp PDF từ trước) sang bộ: chuẩn hoá từng ảnh trần thành PDF 1 trang, giữ nguyên các file khác — tránh
// bị bộ lọc định dạng của bộ âm thầm loại bỏ (0 phần được tạo, không có lỗi nào nổ).
export async function normalizeImagesForGroup(files: File[]): Promise<File[]> {
  return Promise.all(
    files.map((f) =>
      BARE_IMAGE_EXTS.some((ext) => f.name.toLowerCase().endsWith(ext)) ? imagesToPdf([f], f.name) : f,
    ),
  )
}
