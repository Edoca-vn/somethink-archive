// Header của /documents/:id dưới 1024px (mockup 2a): ← về Bảng tin · tên tài liệu một dòng + dòng phụ · ⋯ menu.
// Thay cả header logo lẫn dải thông tin của bản desktop: màn hẹp cần chỗ cho khung xem.
//
// Menu dùng thẳng Radix, màu viết thẳng, như ConversationMenu.tsx (token kiểu `bg-popover` từng không vào bản build).
import { Link } from "react-router";
import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { ArrowLeft, Download, Ellipsis, ExternalLink } from "lucide-react";
import { downloadName } from "./ai/mobileView";

const ITEM =
  "flex items-center gap-2.5 px-2.5 py-2 rounded-[3px] text-sm leading-5 text-gray-700 cursor-default select-none outline-none data-[highlighted]:bg-gray-100";

/** Tải file về máy với đúng tên gốc. Thuộc tính `download` của thẻ `<a>` bị bỏ qua khi file nằm ở origin khác
 *  (API ở cổng/miền riêng), và PDF/ảnh được phục vụ `inline` nên bấm link chỉ mở ra xem: phải tải thành blob. */
async function downloadFile(href: string, name: string) {
  try {
    const res = await fetch(href);
    if (!res.ok) throw new Error(String(res.status));
    const url = URL.createObjectURL(await res.blob());
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    a.click();
    // Safari iOS đọc blob sau khi click trả về: thu hồi muộn một chút.
    window.setTimeout(() => URL.revokeObjectURL(url), 30_000);
  } catch {
    window.location.assign(href);
  }
}

export function MobileDocHeader({
  title,
  subtitle,
  fileHref,
  fileName,
  viewable,
  linkUrl,
}: {
  title: string;
  subtitle: string;
  fileHref: string | null;   // file gốc; null với tài liệu dạng link
  fileName: string;
  viewable: boolean;         // PDF/ảnh: trình duyệt mở xem được ("Mở file gốc"); loại khác chỉ tải
  linkUrl: string | null;
}) {
  const hasMenu = !!fileHref || !!linkUrl;
  return (
    <header className="flex h-[52px] flex-none items-center gap-1 border-b border-gray-200 bg-white px-1">
      <Link
        to="/"
        aria-label="Về Bảng tin"
        title="Về Bảng tin"
        className="flex h-11 w-11 flex-none items-center justify-center rounded-md text-gray-700 transition-colors hover:bg-gray-100"
      >
        <ArrowLeft size={20} />
      </Link>
      <div className="flex min-w-0 flex-1 flex-col">
        <h1 className="truncate text-[15px] font-semibold leading-5 text-gray-900">{title}</h1>
        {subtitle && <span className="truncate text-xs leading-4 text-gray-500">{subtitle}</span>}
      </div>
      {hasMenu ? (
        <DropdownMenu.Root modal={false}>
          <DropdownMenu.Trigger asChild>
            <button
              type="button"
              aria-label="Tuỳ chọn tài liệu"
              title="Tuỳ chọn tài liệu"
              className="flex h-11 w-11 flex-none items-center justify-center rounded-md text-gray-700 transition-colors hover:bg-gray-100 data-[state=open]:bg-gray-100"
            >
              <Ellipsis size={20} />
            </button>
          </DropdownMenu.Trigger>
          <DropdownMenu.Portal>
            {/* z-30 = --z-dropdown (DESIGN.md), viết thẳng. */}
            <DropdownMenu.Content
              align="end"
              sideOffset={4}
              collisionPadding={8}
              className="z-30 w-48 p-1 rounded-md bg-white border border-gray-200 shadow-lg"
            >
              {fileHref && (
                <DropdownMenu.Item className={ITEM} onSelect={() => void downloadFile(fileHref, downloadName(fileName, fileHref))}>
                  <Download size={16} className="flex-none text-gray-500" />
                  Tải file
                </DropdownMenu.Item>
              )}
              {fileHref && viewable && (
                <DropdownMenu.Item asChild className={ITEM}>
                  <a href={fileHref} target="_blank" rel="noopener noreferrer">
                    <ExternalLink size={16} className="flex-none text-gray-500" />
                    Mở file gốc
                  </a>
                </DropdownMenu.Item>
              )}
              {linkUrl && (
                <DropdownMenu.Item asChild className={ITEM}>
                  <a href={linkUrl} target="_blank" rel="noopener noreferrer">
                    <ExternalLink size={16} className="flex-none text-gray-500" />
                    Mở liên kết
                  </a>
                </DropdownMenu.Item>
              )}
            </DropdownMenu.Content>
          </DropdownMenu.Portal>
        </DropdownMenu.Root>
      ) : (
        <span className="w-11 flex-none" aria-hidden />
      )}
    </header>
  );
}
