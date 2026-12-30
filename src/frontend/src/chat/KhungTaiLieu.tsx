// Khung bên phải ở /chat: bằng chứng của cả hội thoại, MẶC ĐỊNH ĐÓNG, mở khi bấm số trích dẫn.
//
// Thay chỗ cho stack `SourceCard` từng nằm trong cột chat ở mỗi lượt `generate`. Ba thứ nó sửa:
//   · câu trả lời không còn bị ~8 thẻ đẩy xuống dưới màn hình;
//   · đoạn trích đọc LIỀN MẠCH — `SourceCard.DoanTrich` phải nhốt chữ trong hộp `max-h-9.5rem`
//     cuộn-trong-cuộn vì cột chat không đủ chỗ, mà việc sinh viên cần làm với một câu đề là đọc hết;
//   · một tài liệu = MỘT mục cho cả cuộc, thay vì vẽ lại ở từng lượt (xem `nguonTaiLieu.ts`).
// File người dùng gửi (Plan B) xếp chung dãy số với đề kho, vẽ bằng `MucFile`.
//
// 🚨 `SourceCard.tsx` KHÔNG bị đụng tới và vẫn là đường vẽ duy nhất cho lượt `mode='list'` và lượt bị
// trần chặn — ở đó danh sách nguồn CHÍNH LÀ sản phẩm (history.ts::tomTatNguon), không có câu trả lời
// nào khác, nên không được giấu sau một khung đóng. Hai đường vẽ cho cùng dữ liệu là cái giá đã biết
// và chấp nhận có ý thức.
//
// 🚨 ĐÂY LÀ VỎ TAB, không phải một khung tài liệu. Tab thứ hai (sandbox tới kho tài liệu để người dùng
// thêm tài liệu trực tiếp) sẽ chỉ là thêm một phần tử vào `TAB` + một nhánh trong `noiDung`.
//
// Thanh tab tự viết thay vì lấy `@radix-ui/react-tabs`: cả thư mục `chat/` không import một dòng nào
// từ `app/components/ui`, nó viết Tailwind tay. Kéo shadcn vào đây là mở một tiền lệ để đổi lấy ~20
// dòng flex.
//
// Mép trái kéo được (03/10/2026): khung ≥320px, cột chat ≥400px, độ rộng nhớ theo máy
// (`docPanelPreference.ts`). Mép kéo dùng chung với panel Hỏi AI ở trang tài liệu
// (`lib/resizablePanel.tsx`, giải thích vì sao tự viết và vì sao khung không `flex-shrink-0`); ở đây
// `<main>` giữ `lg:min-w-[25rem]` để CSS co khung trước.
import { memo, useEffect, useState, type RefObject } from "react";
import { ExternalLink, Paperclip, X } from "lucide-react";
import { fileUrl } from "../lib/api";
import { RichText } from "../lib/math";
import { boNguCanh } from "./chunkText";
import { ResizeHandle, useResizablePanel } from "../lib/resizablePanel";
import { DOC_PANEL, DOC_PANEL_MIN } from "./docPanelPreference";
import type { DoanGop, MucTaiLieu } from "./nguonTaiLieu";

const EDU_BLUE = "#0056b3";

const TAB = [{ khoa: "tai-lieu", nhan: "Tài liệu" }] as const;

/** Ô cần cuộn tới khi người dùng bấm `[^n]`. Nơi gọi phải dựng object MỚI mỗi lần bấm, kể cả khi bấm
 *  lại đúng chip cũ — nếu không thì lần bấm thứ hai không cuộn và trông như nút chết. */
export type TieuDiem = { id: string; chunkIndex: number | null };

/** `true` = đang ở bề ngang có chỗ cho một cột bên phải (`lg` của Tailwind = 1024px).
 *
 *  🚨 Có hook này vì khung PHẢI render đúng MỘT bản. Thanh bên trái được phép vẽ hai bản
 *  (`hidden lg:block` + ngăn kéo) vì hai bản đó không dùng `id` nào; ở đây thì có — `getElementById`
 *  sẽ bắt trúng bản đầu tiên trong DOM, mà bản đó đang `display:none` trên mobile, và
 *  `scrollIntoView` trên một nút ẩn thì im lặng không làm gì.
 *
 *  ChatPage cũng dùng nó: dưới 1024px thanh bên là ngăn kéo phủ lên, nên màn trống luôn giữ dáng 1a.
 */
// Tiền tố `use` là bắt buộc dù tên còn lại là tiếng Việt: `react-hooks/rules-of-hooks` nhận diện hook
// bằng đúng tiền tố đó, thiếu nó thì mọi `useState` bên trong thành lỗi lint.
export function useManHinhRong(): boolean {
  const [rong, setRong] = useState(
    () => typeof window !== "undefined" && window.matchMedia("(min-width: 1024px)").matches,
  );
  useEffect(() => {
    const mq = window.matchMedia("(min-width: 1024px)");
    const doi = (e: MediaQueryListEvent) => setRong(e.matches);
    setRong(mq.matches);
    mq.addEventListener("change", doi);
    return () => mq.removeEventListener("change", doi);
  }, []);
  return rong;
}

const idDoan = (idTaiLieu: string, chunkIndex: number) => `doan-${idTaiLieu}-${chunkIndex}`;

/** Một đoạn (= 1 bài). Khác `SourceCard.DoanTrich` ở đúng một điểm quan trọng: KHÔNG có `max-h` và
 *  KHÔNG cuộn bên trong — cả khung mới là thứ cuộn. Đó là lý do đợt này tồn tại. */
function Doan({
  d,
  idTaiLieu,
  tenMon,
  noiBat,
  hienNhanLuot,
}: {
  d: DoanGop;
  idTaiLieu: string;
  tenMon?: string | null;
  noiBat: boolean;
  // Chỉ bật khi tài liệu góp mặt ở ≥2 lượt — một lượt thì không có gì để phân biệt, và nhãn thừa là
  // đúng thứ làm khung mất "sạch".
  hienNhanLuot: boolean;
}) {
  const nhanLuot = hienNhanLuot && d.khopO.length > 0;
  return (
    <div
      id={idDoan(idTaiLieu, d.chunk_index)}
      className={`rounded px-3 py-2.5 transition-all duration-300 ${
        noiBat ? "bg-[#0056b3]/[0.05] ring-2 ring-[#0056b3]/25" : "bg-gray-50"
      }`}
    >
      {(d.bai_label || d.section || nhanLuot) && (
        <div className="flex items-center gap-2 flex-wrap mb-1.5">
          {d.bai_label && (
            <span
              className="text-[11px] px-2 py-0.5 rounded-full"
              style={{ color: EDU_BLUE, backgroundColor: EDU_BLUE + "12" }}
            >
              {d.bai_label}
            </span>
          )}
          {d.section && (
            <span className="text-[11px] px-2 py-0.5 rounded-full bg-gray-100 text-gray-500">
              {d.section}
            </span>
          )}
          {/* `khopO` đếm từ 0; người đọc đếm từ 1. */}
          {nhanLuot && (
            <span className="text-[11px] text-gray-400">
              khớp ở lượt {d.khopO.map((i) => i + 1).join(", ")}
            </span>
          )}
        </div>
      )}
      {/* `boNguCanh` bỏ dòng khoá chỉ mục mà `_context_prefix` gắn vào đầu mọi chunk — nó là thứ cho
          embedding đọc, không phải nội dung đề, và đầu mục đã in y hệt thông tin ấy. */}
      <div className="text-[13px] leading-relaxed text-gray-700">
        <RichText text={boNguCanh(d.content, tenMon)} />
      </div>
    </div>
  );
}

/** Ô số `[^n]` đầu mỗi mục. `min-w-5 px-1` chứ không `w-5`: số bền theo hội thoại nên nó vượt 9 rất nhanh. */
function OSo({ citeIndex }: { citeIndex: number | null }) {
  return citeIndex != null ? (
    <span
      className="text-[11px] min-w-5 h-5 px-1 flex items-center justify-center rounded font-medium flex-shrink-0"
      style={{ color: EDU_BLUE, backgroundColor: EDU_BLUE + "14" }}
      title={`Được trích dẫn bằng [^${citeIndex}]`}
    >
      {citeIndex}
    </span>
  ) : (
    <span
      className="text-[11px] min-w-5 h-5 px-1 flex items-center justify-center rounded bg-gray-100 text-gray-400 flex-shrink-0"
      title="Tìm được nhưng không đưa vào ngữ cảnh — trợ giảng không trích dẫn tài liệu này"
    >
      –
    </span>
  );
}

/** File người dùng gửi (Plan B). Đoạn trích là đúng các đoạn đã vào lời nhắc; PDF gốc cần Bearer nên nút
 *  mở là một nút bấm (ChatPage tải blob rồi mở tab mới), không phải `<a href>` như đề kho. */
const MucFile = memo(function MucFile({
  m,
  noiBat,
  daGo,
  onMoFile,
}: {
  m: MucTaiLieu & { kind: "file" };
  noiBat: string | null;
  // File vừa gỡ trong phiên này: thẻ của các lượt đã chạy vẫn mang `deleted: false` cho tới khi tải lại.
  daGo: boolean;
  onMoFile: (id: string) => void;
}) {
  const f = m.nguon;
  const con = !f.deleted && !daGo;
  const ten = f.file_name ?? "(không có tên)";
  return (
    <div id={`muc-${m.id}`} className={`rounded border border-gray-100 bg-white p-3 ${con ? "" : "opacity-60"}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          {/* Bọc flex: `OSo` là `display:flex`, đứng trần thì giãn hết bề ngang. */}
          <div className="flex">
            <OSo citeIndex={m.citeIndex} />
          </div>
          <p className="text-sm text-gray-700 truncate mt-1.5">{ten}</p>
          <p className="text-xs text-gray-500 mt-0.5 flex items-center gap-1">
            <Paperclip size={12} className="flex-shrink-0" />
            File bạn gửi
          </p>
        </div>
        {con && (
          <button
            type="button"
            onClick={() => onMoFile(m.id)}
            className="text-gray-400 hover:text-[#0056b3] transition-colors flex-shrink-0"
            title="Mở file gốc"
            aria-label={`Mở file gốc ${ten}`}
          >
            <ExternalLink size={15} />
          </button>
        )}
      </div>

      {!con ? (
        <p className="mt-2 text-xs text-gray-400 italic">File này đã được gỡ khỏi hội thoại.</p>
      ) : m.doan.length === 0 ? (
        // Chỉ xảy ra khi mọi lượt nhắc file đều chỉ qua thẻ danh tính — không có chữ nào để hiện.
        <p className="mt-2 text-xs text-gray-400 italic">Không có đoạn nào của file được trích ở các lượt này.</p>
      ) : (
        <div className="mt-2.5 space-y-2">
          {m.doan.map((d) => (
            <Doan
              key={d.chunk_index}
              d={d}
              idTaiLieu={m.id}
              // Dòng ngữ cảnh của file mở đầu bằng tên file (`attachment_chunking`), nên luật đối chiếu
              // của `boNguCanh` vẫn đúng khi đưa tên file vào chỗ tên môn.
              tenMon={f.file_name}
              noiBat={noiBat === idDoan(m.id, d.chunk_index)}
              hienNhanLuot={m.luots.length > 1}
            />
          ))}
        </div>
      )}
    </div>
  );
});

// `memo`: lúc kéo mép, khung vẽ lại theo từng nhịp con trỏ. `mucs` giữ nguyên danh tính trong lúc đó
// nên danh sách tài liệu, cùng công thức KaTeX trong nó, không phải vẽ lại theo.
const Muc = memo(function Muc({ m, noiBat }: { m: MucTaiLieu & { kind: "kho" }; noiBat: string | null }) {
  const s = m.nguon;
  const con = s.available !== false;
  const href = s.doc_type === "link" ? (s.url ?? "#") : fileUrl(s.image_url ?? "");
  const meta = [s.ocr?.exam_type, s.ocr?.academic_year, s.ocr?.exam_code, s.ocr?.semester]
    .filter(Boolean)
    .join(" · ");

  return (
    <div id={`muc-${m.id}`} className={`rounded border border-gray-100 bg-white p-3 ${con ? "" : "opacity-60"}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <OSo citeIndex={m.citeIndex} />
            {/* KHÔNG có nhãn "từ lượt trước" ở đây (bỏ 18/08/2026). `mang_sang` là cờ của MỘT lượt,
                còn mục này là tài liệu của CẢ hội thoại: `gopNguon` giữ `nguon` của lượt CUỐI CÙNG tài
                liệu góp mặt, nên nhãn bật/tắt tuỳ lượt đó truy hồi lại được nó hay mang sang — cùng
                một tài liệu, cùng một cuộc, hai kết quả, và người đọc không có mốc "lượt này" nào để
                suy ra nghĩa. Thông tin theo lượt mà khung cần đã có chỗ đúng: nhãn "khớp ở lượt …". */}
          </div>
          <p className="text-sm text-gray-700 truncate mt-1.5">{s.file_name ?? "(không có tên)"}</p>
          <p className="text-xs text-gray-500 mt-0.5 truncate">
            {[s.course.name, s.course.code].filter(Boolean).join(" · ")}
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
      ) : m.doan.length === 0 ? (
        m.citeIndex != null ? (
          // Lượt hỏi từ TRƯỚC migration 044: tài liệu CÓ vào câu trả lời nhưng ngữ cảnh chưa được
          // chụp lại. Cố ý không lấy chunk hôm nay ra thay — nó không phải chunk model đã đọc hôm đó.
          <p className="mt-2 text-xs text-gray-400 italic">Đoạn trích của lượt này không được lưu lại.</p>
        ) : (
          // Hai ca dồn vào đây và ta KHÔNG phân biệt được: tài liệu thật sự chưa được chunk, hay lượt
          // đọc lại có snapshot rỗng vì model không đọc nó. Đoán bừa một trong hai rồi in ra là đúng
          // kiểu nói dối mà cột `rewrite_slots`/`cite_map` sinh ra để chống — nên nói cả hai.
          <p className="mt-2 text-xs text-gray-400 italic">
            Không có đoạn nội dung nào — tài liệu chưa được bóc nội dung, hoặc trợ giảng không đọc nó.
          </p>
        )
      ) : (
        <div className="mt-2.5 space-y-2">
          {m.doan.map((d) => (
            <Doan
              key={d.chunk_index}
              d={d}
              idTaiLieu={m.id}
              tenMon={s.course.name}
              noiBat={noiBat === idDoan(m.id, d.chunk_index)}
              hienNhanLuot={m.luots.length > 1}
            />
          ))}
        </div>
      )}
    </div>
  );
});

export function KhungTaiLieu({
  mucs,
  tieuDiem,
  chatRef,
  onDong,
  onMoFile,
  fileDaGo,
}: {
  mucs: MucTaiLieu[];
  tieuDiem: TieuDiem | null;
  // Cột chat đứng cạnh (`<main>` của ChatPage). Đo nó để biết khung còn kéo rộng được tới đâu.
  chatRef: RefObject<HTMLElement | null>;
  onDong: () => void;
  // Mở PDF gốc của file đính kèm (cần Bearer nên ChatPage lo).
  onMoFile: (id: string) => void;
  // Id file đã gỡ trong phiên này, xem `MucFile`.
  fileDaGo: ReadonlySet<string>;
}) {
  const [tab, setTab] = useState<string>(TAB[0].khoa);
  const [noiBat, setNoiBat] = useState<string | null>(null);
  const rong = useManHinhRong();

  const panel = useResizablePanel(DOC_PANEL, chatRef);

  // Cuộn tới ô vừa bấm. `setTimeout(0)` để nội dung kịp gắn vào DOM ở lần render mở khung đầu tiên —
  // không có nó thì cú bấm `[^n]` ĐẦU TIÊN của một hội thoại không cuộn đi đâu cả.
  useEffect(() => {
    if (!tieuDiem) return;
    const id = tieuDiem.chunkIndex == null ? `muc-${tieuDiem.id}` : idDoan(tieuDiem.id, tieuDiem.chunkIndex);
    const hen = window.setTimeout(() => {
      // Mục mờ (file đã gỡ, đề không còn trong thư viện) không vẽ đoạn nào, dù lịch sử vẫn chở đoạn của nó
      // nên `doanCuonToi` vẫn trả một `chunk_index`. Không thấy ô đoạn thì cuộn tới chính mục — nếu không,
      // chip `[^n]` của mục đó thành cú bấm chết.
      const o = document.getElementById(id) ?? document.getElementById(`muc-${tieuDiem.id}`);
      o?.scrollIntoView({ behavior: "smooth", block: "center" });
      setNoiBat(id);
    }, 0);
    const tat = window.setTimeout(() => setNoiBat((cu) => (cu === id ? null : cu)), 1600);
    return () => {
      window.clearTimeout(hen);
      window.clearTimeout(tat);
    };
  }, [tieuDiem]);

  const noiDung = (
    <>
      <div className="flex items-center border-b border-gray-200 flex-shrink-0 bg-white">
        <div className="flex-1 flex items-end gap-1 px-2 pt-2 min-w-0">
          {TAB.map((t) => (
            <button
              key={t.khoa}
              onClick={() => setTab(t.khoa)}
              className={`px-3 py-1.5 text-xs border-b-2 -mb-px transition-colors ${
                tab === t.khoa ? "font-medium" : "border-transparent text-gray-400 hover:text-gray-600"
              }`}
              style={tab === t.khoa ? { color: EDU_BLUE, borderColor: EDU_BLUE } : undefined}
            >
              {t.nhan}
              {mucs.length > 0 && <span className="ml-1.5 text-gray-400">{mucs.length}</span>}
            </button>
          ))}
        </div>
        <button
          onClick={onDong}
          className="p-2 mr-1 rounded text-gray-400 hover:text-gray-600 hover:bg-gray-100 transition-colors flex-shrink-0"
          title="Đóng"
        >
          <X size={16} />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto overscroll-contain min-h-0 px-3 py-3">
        {mucs.length === 0 ? (
          <p className="text-xs text-gray-400 py-6 text-center">Hội thoại này chưa có tài liệu nào.</p>
        ) : (
          <div className="space-y-2.5">
            {mucs.map((m, i) => (
              <div key={m.id}>
                {/* Vạch ngăn nhóm "tìm được nhưng không dùng" — `gopNguon` đã xếp chúng xuống cuối. */}
                {m.citeIndex == null && (i === 0 || mucs[i - 1].citeIndex != null) && (
                  <p className="text-[11px] text-gray-400 mb-1.5 mt-1">Tìm được nhưng không dùng</p>
                )}
                {m.kind === "file" ? (
                  <MucFile m={m} noiBat={noiBat} daGo={fileDaGo.has(m.id)} onMoFile={onMoFile} />
                ) : (
                  <Muc m={m} noiBat={noiBat} />
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </>
  );

  // Đúng khuôn ngăn kéo mobile của thanh bên trái (ChatPage), chỉ đảo bên: scrim TRƯỚC, tấm SAU.
  return rong ? (
    // Không `flex-shrink-0`: chỗ không đủ thì khung co trước, `<main>` giữ đủ CHAT_MIN (xem đầu file).
    // `minWidth` thắng `width`, nên khung không bao giờ hẹp hơn DOC_PANEL_MIN.
    <aside
      ref={panel.panelRef}
      id={panel.panelId}
      className="relative flex flex-col bg-white border-l border-gray-200"
      style={{ width: panel.width, minWidth: DOC_PANEL_MIN }}
    >
      <ResizeHandle panel={panel} label="Độ rộng khung tài liệu" />
      {noiDung}
    </aside>
  ) : (
    <div className="fixed inset-0 z-30 flex">
      <div className="flex-1 bg-black/30" onClick={onDong} />
      <div className="w-[92vw] max-w-md shadow-xl flex flex-col bg-white">{noiDung}</div>
    </div>
  );
}
