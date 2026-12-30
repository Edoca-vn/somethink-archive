import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { ArrowLeft, Download, ExternalLink, GraduationCap, Loader2, Undo2 } from "lucide-react";
import { api, fileUrl, pdfThumbnailUrl, type RawFeedDocument } from "../lib/api";
import { useAuth } from "../lib/hooks";
import { DOC_TYPE_BADGE, DOC_TYPE_LABELS, IMAGE_EXTS, OUTSIDE_CATALOG_HINT, feedCourseLabel } from "../app/components/docTypeMeta";
import { StudyProfileGate, needsStudyProfile } from "../account/StudyProfileGate";
import { useManHinhRong } from "../chat/KhungTaiLieu";
import { IconButton } from "../profile/IconButton";
import PdfPageList, { type PageTarget } from "./PdfPageList";
import { MobileDocHeader } from "./MobileDocHeader";
import { AiPanel } from "./ai/AiPanel";
import { MobileAi } from "./ai/MobileAi";
import { headerSubtitle } from "./ai/mobileView";
import { useDocumentAi } from "./ai/useDocumentAi";
import { useDocumentChat } from "./ai/useDocumentChat";

const EDU_BLUE = "#0056b3";
const FONT = "'Inter', 'Segoe UI', system-ui, sans-serif";

// Không có metadata OCR ở đây (RawFeedDocument không mang, giống PostCard.tsx::feedDisplayName).
function documentDisplayName(doc: RawFeedDocument): string {
  if (doc.file_name) return doc.file_name;
  return `Tài liệu ${new Date(doc.uploaded_at).toLocaleDateString("vi-VN")}`;
}

/**
 * Trang /documents/:id — bấm vào 1 tài liệu (từ Bảng tin hoặc kho môn học) mở ra đây thay vì mở thẳng
 * file gốc. Bố cục 2 cột kiểu Facebook: trái xem trước nội dung, phải là panel Hỏi AI (`documents/ai/`,
 * migration 093) trên màn ≥ 1024px. Dưới 1024px: header gọn (mockup 2a) + nút nổi Hỏi AI mở sheet (MobileAi).
 * Trang standalone, không dùng Header/Sidebar của App.tsx (cùng
 * convention với AccountSettingsPage), public — không cần đăng nhập, giống Bảng tin.
 * Route con của react-router (xem main.tsx) — sibling với App, không nằm trong cây của Feed.
 *
 * 🚨 `useAuth()` gọi ĐÚNG MỘT lần ở đây rồi truyền xuống: đăng nhập Google để hỏi AI quay về trang này kèm
 * `?code=`, mà mã đó chỉ đổi được một lần (xem StudyProfileGate.tsx).
 */
export default function DocumentDetailPage() {
  const { id = "" } = useParams<{ id: string }>();
  // Đổi tài liệu = dựng lại cả trang: react-router giữ nguyên component khi chỉ đổi `:id`, mà cuộc hỏi đáp, vòng poll
  // và lượt kích hoạt đọc của tài liệu cũ không được sống sang tài liệu mới.
  return <DocumentDetail key={id} id={id} />;
}

function DocumentDetail({ id }: { id: string }) {
  const [doc, setDoc] = useState<RawFeedDocument | null>(null);
  const [error, setError] = useState(false);
  // Máy cảm ứng (điện thoại, iPad) xem PDF bằng ảnh từng trang, xem PdfPageList. Đọc một lần lúc mở
  // trang, cùng điều kiện với luật chữ 16px trong theme.css. Máy dùng chuột cũng chuyển sang ảnh từng trang
  // khi bấm chip trang (`pageView`, xem `jumpTo`).
  const isTouch = useState(() => window.matchMedia("(pointer: coarse)").matches)[0];
  const { user, saveStudyProfile } = useAuth();
  // Hai hook ở cấp trang: đổi bố cục (xoay iPad qua mốc 1024px) không làm mất cuộc đang chạy hay vòng poll.
  const docAi = useDocumentAi(id, !!user);
  const chat = useDocumentChat(id, user);
  // Chọn MỘT cây bằng JS, không ẩn bằng CSS: hai bản panel là hai lần kích hoạt đọc và hai ô hỏi.
  const wide = useManHinhRong();
  // Chip trang trong câu trả lời. `seq` tăng mỗi lần bấm để bấm lại cùng một trang vẫn nhảy về đó.
  //
  // 🚨 Máy dùng chuột KHÔNG nhảy bằng iframe `#page=N`: trình xem PDF của Chrome áp `#page` lúc iframe vừa mở không
  // ổn định (đo 29/10/2026: trượt 5/5 trên trang thật, iframe thử đúng 9/13, sai không theo cỡ khung hay kiểu dựng
  // lại; đổi hash trên iframe đã mở thì không có tác dụng). Bấm chip thì chuyển khung xem sang ảnh từng trang
  // (`pageView`), cuộn tới trang vốn đã ổn trên máy cảm ứng; nút góc trên phải đưa về lại trình xem PDF.
  const [jump, setJump] = useState<PageTarget | null>(null);
  const [pageView, setPageView] = useState(false);
  const jumpTo = useCallback((page: number) => {
    setJump((j) => ({ page, seq: (j?.seq ?? 0) + 1 }));
    setPageView(true);
  }, []);
  // Trang mở lại iframe khi rời ảnh từng trang. Chỉ là cố gắng (cùng lỗi `#page` ở trên): trượt thì về trang 1.
  const [iframePage, setIframePage] = useState<number | null>(null);
  // PdfPageList báo về cho header điện thoại ("Trang x/N"). iframe không báo gì.
  const [pageCount, setPageCount] = useState<number | null>(null);
  const [page, setPage] = useState<number | null>(null);

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    api.documentDetail(id)
      .then((res) => { if (!cancelled) setDoc(res.document); })
      .catch(() => { if (!cancelled) setError(true); });
    return () => { cancelled = true; };
  }, [id]);

  if (error) {
    return (
      <div className="h-screen supports-[height:100dvh]:h-dvh flex flex-col items-center justify-center gap-3 bg-gray-50" style={{ fontFamily: FONT }}>
        <p className="text-gray-500 text-sm">Không tìm thấy tài liệu</p>
        <Link to="/" className="inline-flex items-center gap-1.5 text-sm hover:underline" style={{ color: EDU_BLUE }}>
          <ArrowLeft size={15} />
          Về Bảng tin
        </Link>
      </div>
    );
  }

  if (!doc) {
    return (
      <div className="h-screen supports-[height:100dvh]:h-dvh flex items-center justify-center bg-gray-50" style={{ fontFamily: FONT }}>
        <Loader2 size={24} className="animate-spin" style={{ color: EDU_BLUE }} />
      </div>
    );
  }

  const badge = DOC_TYPE_BADGE[doc.doc_type];
  const BadgeIcon = badge.icon;
  const lowerUrl = doc.image_url?.toLowerCase() ?? "";
  const isImage = IMAGE_EXTS.some((e) => lowerUrl.endsWith(e));
  const isPdf = lowerUrl.endsWith(".pdf");
  const displayName = documentDisplayName(doc);
  const courseLabel = feedCourseLabel(doc);
  const pdfHref = fileUrl(doc.image_url ?? "");
  const knownPages = pageCount || docAi.ai?.read.page_count || null;
  const backToPdfViewer = () => {
    setIframePage(page);
    // iframe không báo trang: header dưới 1024px về lại "N trang" thay vì giữ "Trang x/N" cũ.
    setPage(null);
    setPageView(false);
  };

  return (
    // `h-dvh` (cả ở hai nhánh chờ/lỗi bên trên): cao đúng phần màn hình trình duyệt đang cho thấy.
    // `h-screen` (100vh) trên điện thoại tính theo lúc thanh địa chỉ đã thu lại, nên khi thanh còn
    // hiện thì đáy khung xem bị đẩy xuống dưới mép màn hình. `h-screen` ở lại làm dự phòng cho
    // trình duyệt chưa hiểu dvh.
    <div className="h-screen supports-[height:100dvh]:h-dvh flex flex-col bg-gray-100" style={{ fontFamily: FONT }}>
      {/* Thanh trên cùng: mỏng, full-width, không lề trang — thay cho header lớn kiểu trang thường */}
      {wide ? (
        <header className="flex items-center gap-3 px-4 h-14 flex-shrink-0 border-b border-gray-200 bg-white">
          <Link to="/" className="inline-flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-700 transition-colors">
            <ArrowLeft size={15} />
            Về Bảng tin
          </Link>
          <div className="w-px h-5 bg-gray-200" />
          <div className="flex items-center gap-2">
            <div className="w-7 h-7 rounded flex items-center justify-center" style={{ backgroundColor: EDU_BLUE }}>
              <GraduationCap size={15} className="text-white" />
            </div>
            <span className="font-semibold text-sm" style={{ color: EDU_BLUE }}>Some think</span>
          </div>
        </header>
      ) : (
        <MobileDocHeader
          title={displayName}
          subtitle={headerSubtitle(courseLabel.text, page, knownPages)}
          fileHref={doc.image_url ? fileUrl(doc.image_url) : null}
          // Tên lưu về máy cần đuôi file: tên dự phòng "Tài liệu <ngày>" không có.
          fileName={doc.file_name || doc.image_url?.split("/").pop() || "tai-lieu"}
          viewable={isPdf || isImage}
          linkUrl={doc.doc_type === "link" ? doc.url ?? null : null}
        />
      )}

      {/* Thân trang: phủ kín chiều cao còn lại của viewport, 2 cột áp sát mép — kiểu Facebook */}
      <div className="flex-1 min-h-0 flex flex-col lg:flex-row">
        {/* Cột trái: xem trước nội dung, chiếm hết phần còn lại. `lg:min-w-[30rem]` = VIEWER_MIN
            (aiPanelPreference.ts): panel Hỏi AI kéo rộng hay cửa sổ hẹp đi thì panel co trước, cột này giữ đủ. */}
        <div className="flex-1 min-w-0 lg:min-w-[30rem] min-h-0 flex flex-col bg-white">
          {/* Dải thông tin mỏng phía trên khung xem — không chiếm nhiều chiều cao. Điện thoại đã có header 2a. */}
          {wide && (
            <div className="flex items-center gap-2 px-4 py-2 flex-shrink-0 border-b border-gray-100 overflow-hidden">
              <span
                className="inline-flex items-center gap-1 text-[11px] leading-none px-2 py-1 rounded-full whitespace-nowrap flex-shrink-0"
                style={{ color: badge.color, backgroundColor: badge.color + "12", border: "1px solid " + badge.color + "40" }}
              >
                <BadgeIcon size={11} />
                {DOC_TYPE_LABELS[doc.doc_type]}
              </span>
              <span className="text-xs text-gray-400 flex-shrink-0" title={courseLabel.outsideCatalog ? OUTSIDE_CATALOG_HINT : doc.course.code}>{courseLabel.text}</span>
              <h1 className="text-sm font-medium text-gray-800 truncate">{displayName}</h1>
            </div>
          )}

          {/* Khung xem: ảnh/pdf render thẳng, còn lại (text/code hoãn lại + docx/pptx/zip...) chỉ có
              nút tải vì bị ép Content-Disposition: attachment (xem main.py::_file_safety — chặn
              stored-XSS, không phải thiếu sót cần sửa). */}
          <div className="relative flex-1 min-h-0 overflow-auto bg-gray-50 flex items-center justify-center">
            {isImage ? (
              <img src={fileUrl(doc.image_url ?? "")} alt="" className="max-w-full max-h-full object-contain" />
            ) : isPdf ? (
              isTouch || pageView ? (
                <>
                  <PdfPageList
                    documentId={doc.id}
                    fileHref={pdfHref}
                    targetPage={jump}
                    onPageCount={setPageCount}
                    onPageChange={setPage}
                  />
                  {/* Máy cảm ứng không có trình xem PDF nhúng nào để quay về. `right-6` né thanh cuộn của PdfPageList.
                      Bọc div vì IconButton tự mang `relative`, đè mất `absolute` nếu đặt thẳng lên nút. */}
                  {!isTouch && (
                    <div className="absolute top-3 right-6 z-10">
                      <IconButton
                        hint="Về trình xem PDF (tìm chữ, phóng to, in)"
                        hintSide="bottom"
                        hintAlign="end"
                        onClick={backToPdfViewer}
                        className="h-9 w-9 rounded-md border border-gray-200 bg-white text-gray-700 shadow-sm hover:bg-gray-100"
                      >
                        <Undo2 size={18} />
                      </IconButton>
                    </div>
                  )}
                </>
              ) : (
                <iframe
                  src={iframePage ? `${pdfHref}#page=${iframePage}` : pdfHref}
                  title={displayName}
                  className="w-full h-full border-0"
                />
              )
            ) : doc.doc_type === "link" && doc.url ? (
              <div className="flex flex-col items-center justify-center gap-3">
                <ExternalLink size={40} style={{ color: badge.color }} />
                <a
                  href={doc.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 text-sm px-4 py-2 rounded text-white"
                  style={{ backgroundColor: EDU_BLUE }}
                >
                  Mở liên kết
                </a>
              </div>
            ) : (
              <div className="flex flex-col items-center justify-center gap-3">
                <BadgeIcon size={40} style={{ color: badge.color }} />
                {doc.image_url && (
                  <a
                    href={fileUrl(doc.image_url)}
                    className="inline-flex items-center gap-1.5 text-sm px-4 py-2 rounded text-white"
                    style={{ backgroundColor: EDU_BLUE }}
                  >
                    <Download size={14} />
                    Tải file
                  </a>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Cột phải: panel Hỏi AI, áp sát mép phải viewport, cao hết phần thân trang. Chip trang chỉ nhảy
            được khi khung xem là PDF; ảnh, DOCX… thì chip chỉ là nhãn. */}
        {wide && (
          <AiPanel
            documentId={doc.id}
            description={doc.description}
            courseName={doc.course?.name ?? null}
            fileName={doc.file_name}
            loggedIn={!!user}
            docAi={docAi}
            chat={chat}
            onJump={isPdf ? jumpTo : undefined}
          />
        )}
      </div>

      {/* Dưới 1024px: nút nổi Hỏi AI → sheet → hội thoại toàn màn (mockup 2a→2c), phủ lên khung xem. */}
      {!wide && (
        <MobileAi
          documentId={doc.id}
          description={doc.description}
          courseName={doc.course?.name ?? null}
          fileName={doc.file_name}
          title={displayName}
          thumbUrl={isPdf ? pdfThumbnailUrl(doc.id) : isImage ? fileUrl(doc.image_url ?? "") : null}
          pageCount={knownPages}
          loggedIn={!!user}
          docAi={docAi}
          chat={chat}
          onJump={isPdf ? jumpTo : undefined}
        />
      )}

      {/* Chỉ khi người chưa khai bấm gửi câu đầu tiên; khai xong câu đó gửi tiếp (useDocumentChat). */}
      {chat.gateOpen && needsStudyProfile(user) && <StudyProfileGate user={user} onSave={saveStudyProfile} />}
    </div>
  );
}
