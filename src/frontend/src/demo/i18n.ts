// Song ngữ Việt/Anh cho trang demo OCR. Trang này dành cho nhà tuyển dụng nên phải đọc được bằng
// tiếng Anh — cả site còn lại chỉ có tiếng Việt, nên bảng chữ nằm riêng ở đây, không dựng hệ i18n chung.
import { useCallback, useEffect, useState } from "react";

export type Lang = "vi" | "en";

const STORAGE_KEY = "ocr-demo:lang";

const vi = {
  pageTitle: "Demo OCR tài liệu chụp bằng điện thoại · Somethink",
  backHome: "Về Somethink",
  heroLine1: "Demo Fine-tuned PaddleOCR",
  heroLine2: "cho tài liệu chụp bằng điện thoại",
  invite: "Xin mời Quý nhà tuyển dụng (hoặc Engineer muốn tải xuống mô hình) tham khảo liên kết sau:",
  huggingFace: "Mô hình trên Hugging Face",
  comingSoon: "Sắp có",
  samplesTitle: "Ảnh mẫu",
  samplesHint: "Đề thi thật do sinh viên chụp bằng điện thoại. Bấm vào một ảnh để xem kết quả OCR tính sẵn.",
  imagePanel: "Ảnh",
  resultPanel: "Nội dung OCR",
  dropTitle: "Kéo thả ảnh hoặc PDF vào đây, hoặc bấm để chọn",
  dropHint: "JPG, PNG, WEBP, PDF · tối đa 10 MB · PDF chỉ nhận dạng trang 1",
  uploadOwn: "Tải file của bạn",
  emptyResult: "Chọn một ảnh mẫu hoặc tải ảnh/PDF của bạn lên để xem nội dung OCR ở đây.",
  loadingSample: "Đang tải ảnh mẫu…",
  uploading: "Đang tải lên…",
  preparingPdf: "Đang tải PDF lên và dựng trang 1…",
  pdfFirstPageOnly: (n: number) => `PDF có ${n} trang · chỉ nhận dạng trang 1.`,
  queued: "Đang xếp hàng chờ…",
  running: "Đang nhận dạng…",
  seconds: (s: number) => `${s} giây`,
  waitHint: "Có thể mất tới vài phút.",
  precomputed: "Kết quả tính sẵn",
  tabText: "Văn bản",
  tabJson: "JSON",
  copy: "Chép",
  copied: "Đã chép",
  noBlocks: "Không nhận ra chữ nào trong ảnh.",
  figure: "[Hình]",
  blockType: {
    text: "Chữ",
    title: "Tiêu đề",
    equation: "Công thức",
    table: "Bảng",
    image: "Hình",
    chart: "Biểu đồ",
    code: "Mã",
    list: "Danh sách",
    other: "Khác",
  },
  errTooLarge: "File lớn hơn 10 MB. Hãy chọn file nhỏ hơn.",
  errType: "Chỉ nhận ảnh JPG, PNG, WEBP hoặc file PDF.",
  errUnreadable: "Không đọc được file này (file hỏng, PDF có mật khẩu, hoặc ảnh có độ phân giải quá lớn).",
  errRateLimited: (when: string) =>
    `Đã hết lượt thử lúc này (mỗi người 5 lượt/giờ, cả trang 50 lượt/ngày). Hãy thử lại sau ${when}, hoặc xem các ảnh mẫu ở trên.`,
  inMinutes: (m: number) => `khoảng ${m} phút`,
  inHours: (h: number) => `khoảng ${h} giờ`,
  aWhile: "ít phút",
  errFailed: "Nhận dạng thất bại. Hãy thử lại với file khác.",
  errTimeout: "Quá 5 phút vẫn chưa có kết quả. Hãy thử lại sau.",
  errExpired: "Lượt nhận dạng này đã hết hạn. Hãy tải lên lại.",
  errNetwork: "Không kết nối được máy chủ. Hãy kiểm tra mạng rồi thử lại.",
  errSample: "Không tải được ảnh mẫu.",
  footerPrivacy:
    "File bạn tải lên không được lưu trên Somethink. Để nhận dạng, ảnh (với PDF là ảnh trang 1) được gửi tới dịch vụ bên thứ ba MinerU (mineru.net).",
  footerLimits: "Giới hạn: 10 MB mỗi file, 5 lượt mỗi giờ cho mỗi người.",
};

export type Strings = typeof vi;

const en: Strings = {
  pageTitle: "Phone-captured document OCR demo · Somethink",
  backHome: "Back to Somethink",
  heroLine1: "Fine-tuned PaddleOCR demo",
  heroLine2: "for phone-captured documents",
  invite: "Recruiters (or engineers who want to download the model), please see the link below:",
  huggingFace: "Model on Hugging Face",
  comingSoon: "Coming soon",
  samplesTitle: "Samples",
  samplesHint: "Real exam papers photographed by students on their phones. Click one to see its precomputed OCR result.",
  imagePanel: "Image",
  resultPanel: "OCR output",
  dropTitle: "Drag a photo or PDF here, or click to choose",
  dropHint: "JPG, PNG, WEBP, PDF · up to 10 MB · only page 1 of a PDF is recognized",
  uploadOwn: "Upload your own",
  emptyResult: "Pick a sample or upload your own photo or PDF to see the OCR output here.",
  loadingSample: "Loading sample…",
  uploading: "Uploading…",
  preparingPdf: "Uploading the PDF and rendering page 1…",
  pdfFirstPageOnly: (n: number) => `This PDF has ${n} pages · only page 1 is recognized.`,
  queued: "Waiting in queue…",
  running: "Recognizing…",
  seconds: (s: number) => `${s}s`,
  waitHint: "This can take up to a few minutes.",
  precomputed: "Precomputed result",
  tabText: "Text",
  tabJson: "JSON",
  copy: "Copy",
  copied: "Copied",
  noBlocks: "No text was found in this image.",
  figure: "[Figure]",
  blockType: {
    text: "Text",
    title: "Title",
    equation: "Formula",
    table: "Table",
    image: "Figure",
    chart: "Chart",
    code: "Code",
    list: "List",
    other: "Other",
  },
  errTooLarge: "The file is larger than 10 MB. Please choose a smaller one.",
  errType: "Only JPG, PNG or WEBP images and PDF files are accepted.",
  errUnreadable: "This file could not be read (corrupted file, password-protected PDF, or image resolution too high).",
  errRateLimited: (when: string) =>
    `No tries left right now (5 tries per hour per person, 50 per day for the whole page). Please try again in ${when}, or browse the samples above.`,
  inMinutes: (m: number) => `about ${m} minute${m === 1 ? "" : "s"}`,
  inHours: (h: number) => `about ${h} hour${h === 1 ? "" : "s"}`,
  aWhile: "a while",
  errFailed: "Recognition failed. Please try another file.",
  errTimeout: "No result after 5 minutes. Please try again later.",
  errExpired: "This run has expired. Please upload the file again.",
  errNetwork: "Could not reach the server. Please check your connection and try again.",
  errSample: "Could not load the sample.",
  footerPrivacy:
    "Files you upload are not stored on Somethink. To recognize them, the image (page 1 for a PDF) is sent to the third-party service MinerU (mineru.net).",
  footerLimits: "Limits: 10 MB per file, 5 tries per hour per person.",
};

export const STRINGS: Record<Lang, Strings> = { vi, en };

function asLang(v: string | null | undefined): Lang | null {
  return v === "vi" || v === "en" ? v : null;
}

/** Thứ tự ưu tiên: ?lang= trên URL (link chia sẻ) → lựa chọn đã lưu → ngôn ngữ trình duyệt.
 *  Trình duyệt tiếng Việt thì ra 'vi', còn lại 'en'; không biết gì thì 'vi'. */
export function pickLang(search: string, stored: string | null, browserLang: string | undefined): Lang {
  const fromUrl = asLang(new URLSearchParams(search).get("lang"));
  if (fromUrl) return fromUrl;
  const fromStore = asLang(stored);
  if (fromStore) return fromStore;
  if (!browserLang) return "vi";
  return browserLang.toLowerCase().startsWith("vi") ? "vi" : "en";
}

function readStored(): string | null {
  try {
    return localStorage.getItem(STORAGE_KEY);
  } catch {
    return null; // chế độ ẩn danh / chặn lưu trữ
  }
}

export function useLang(): { lang: Lang; t: Strings; setLang: (lang: Lang) => void } {
  const [lang, setLangState] = useState<Lang>(() =>
    pickLang(window.location.search, readStored(), navigator.language),
  );

  useEffect(() => {
    document.documentElement.lang = lang;
    document.title = STRINGS[lang].pageTitle;
  }, [lang]);

  const setLang = useCallback((next: Lang) => {
    setLangState(next);
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch {
      /* không lưu được thì thôi — URL vẫn mang ngôn ngữ */
    }
    // Ghi vào URL để link copy từ thanh địa chỉ mở ra đúng ngôn ngữ người gửi đang xem.
    const url = new URL(window.location.href);
    url.searchParams.set("lang", next);
    window.history.replaceState(null, "", url);
  }, []);

  return { lang, t: STRINGS[lang], setLang };
}
