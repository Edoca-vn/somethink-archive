import { useEffect, useRef, useState } from "react";
import { ExternalLink, Loader2 } from "lucide-react";
import { api, pdfPageUrl } from "../lib/api";

const EDU_BLUE = "#0056b3";

type PageSize = { width: number; height: number };

/**
 * PDF dạng ảnh từng trang xếp dọc — thay iframe ở /documents/:id trên máy cảm ứng: Safari iOS vẽ PDF
 * trong iframe chỉ được trang 1 và không cuộn được, Android Chrome thì không có trình xem nhúng.
 * Máy dùng chuột cũng chuyển sang đây khi bấm chip trang của panel Hỏi AI: iframe `#page=N` của Chrome
 * nhảy trang không ổn định (xem DocumentDetailPage::jumpTo).
 * Ảnh do backend dựng từ file gốc (GET /documents/{id}/pages/{n}), lười tải theo vị trí cuộn.
 *
 * Tự cuộn bên trong (`h-full overflow-y-auto`, như iframe) chứ không để khung cha cuộn: khung cha căn
 * giữa bằng flex, nội dung cao hơn nó sẽ bị cắt mất phần trên.
 */
/** Trang cần cuộn tới (đếm từ 1). `seq` tăng mỗi lần bấm, để bấm lại đúng trang đang đặt vẫn cuộn về đó. */
export type PageTarget = { page: number; seq: number };

export default function PdfPageList({
  documentId,
  fileHref,
  targetPage,
  onPageCount,
  onPageChange,
}: {
  documentId: string;
  fileHref: string;
  targetPage?: PageTarget | null;
  // Header điện thoại (mockup 2a) hiện "Trang x/N". Đếm từ 1.
  onPageCount?: (count: number) => void;
  onPageChange?: (page: number) => void;
}) {
  const [pages, setPages] = useState<PageSize[] | null>(null);
  const [error, setError] = useState(false);
  const pageRefs = useRef<(HTMLImageElement | null)[]>([]);
  const scroller = useRef<HTMLDivElement | null>(null);
  // Ref thay vì phụ thuộc effect: trang cha truyền hàm mới mỗi lần vẽ thì observer cũng không phải dựng lại.
  const report = useRef({ onPageCount, onPageChange });
  useEffect(() => {
    report.current = { onPageCount, onPageChange };
  });

  // Trang đang đọc = trang trên cùng khung còn hơn nửa chưa cuộn qua (chip trang cuộn trang đích lên mép trên, nên
  // nhảy tới trang 11 là báo đúng 11). Không lấy trang giữa khung: slide ngang trên điện thoại chỉ cao ~210px, một
  // khung xếp được 3-4 trang, đứng ở đầu tài liệu đã báo trang 2. Cũng vì thế mà cuộn chạm đáy thì là trang cuối:
  // vài trang cuối nằm gọn trong khung, trang trên cùng không bao giờ tới được N.
  useEffect(() => {
    const root = scroller.current;
    if (!pages || !root) return;
    report.current.onPageCount?.(pages.length);
    let last = 0;
    let frame = 0;
    const measure = () => {
      frame = 0;
      let page = pages.length;
      if (root.scrollTop + root.clientHeight < root.scrollHeight - 2) {
        const top = root.getBoundingClientRect().top;
        page = pageRefs.current.findIndex((el) => !!el && el.getBoundingClientRect().bottom - top > el.offsetHeight / 2) + 1 || 1;
      }
      if (page !== last) {
        last = page;
        report.current.onPageChange?.(page);
      }
    };
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(measure);
    };
    measure();
    root.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      root.removeEventListener("scroll", onScroll);
      cancelAnimationFrame(frame);
    };
  }, [pages]);

  // Chip trang của panel Hỏi AI. Ảnh đã giữ sẵn chỗ đúng tỉ lệ (aspect-ratio) nên cuộn tới trang chưa tải vẫn đúng.
  useEffect(() => {
    if (!targetPage || !pages) return;
    const i = Math.min(Math.max(targetPage.page, 1), pages.length) - 1;
    pageRefs.current[i]?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [targetPage, pages]);

  useEffect(() => {
    let cancelled = false;
    api.documentPages(documentId)
      .then((res) => { if (!cancelled) setPages(res.pages); })
      .catch(() => { if (!cancelled) setError(true); });
    return () => { cancelled = true; };
  }, [documentId]);

  if (error) {
    // PDF hỏng/mã hoá hoặc file mất: vẫn cho mở file gốc, để trình xem PDF của máy tự lo.
    return (
      <div className="flex flex-col items-center justify-center gap-3">
        <p className="text-sm text-gray-500">Không hiển thị được các trang</p>
        <a
          href={fileHref}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1.5 text-sm px-4 py-2 rounded text-white"
          style={{ backgroundColor: EDU_BLUE }}
        >
          <ExternalLink size={14} />
          Mở PDF
        </a>
      </div>
    );
  }

  if (!pages) return <Loader2 size={24} className="animate-spin" style={{ color: EDU_BLUE }} />;

  return (
    <div ref={scroller} className="w-full h-full overflow-y-auto">
      <div className="max-w-3xl mx-auto flex flex-col gap-2 p-2">
        {pages.map((p, i) => (
          // aspect-ratio giữ sẵn chỗ đúng tỉ lệ trang trước khi ảnh về (nhờ đó lazy chỉ tải các trang gần
          // màn hình, và thanh cuộn không nhảy); `auto` để ảnh đã tải dùng tỉ lệ thật của nó.
          <img
            key={i}
            ref={(el) => { pageRefs.current[i] = el; }}
            src={pdfPageUrl(documentId, i)}
            alt={`Trang ${i + 1}`}
            loading="lazy"
            decoding="async"
            className="w-full h-auto bg-white shadow-sm"
            style={{ aspectRatio: `auto ${p.width} / ${p.height}` }}
          />
        ))}
      </div>
    </div>
  );
}
