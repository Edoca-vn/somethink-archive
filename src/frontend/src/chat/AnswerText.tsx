// Render câu trả lời chatbot: công thức + gạch đầu dòng + in đậm + chip trích dẫn.
//
// Đi theo đúng khuôn `lib/math.tsx::RichText` (duyệt splitMath, gom dòng, đóng dòng khi gặp \n hoặc
// công thức khối) nhưng thay bước "in dòng ra <p>" bằng bước hỏi `tachDong` xem dòng đó là loại gì.
// KHÔNG sửa RichText cho vừa việc này: trang /admin/review đang sống nhờ nó và ở đó nội dung là văn
// bản OCR thuần, gạch đầu dòng trong đề thi là ký tự thật chứ không phải markdown.
//
// 🚨 Thứ tự bóc là math TRƯỚC, markdown SAU (xem đầu answerBlocks.ts). Vì vậy phần chữ của một dòng
// có thể bị công thức cắt thành nhiều mẩu — dòng phải được GOM lại rồi mới phân loại, không thể
// tách khối theo \n trên chuỗi gốc.
import type { ReactNode } from "react";
import { InlineMath, MathBlock, splitMath } from "../lib/math";
import type { ChatAttachmentSource, ChatSource } from "../lib/api";
import { gomDong, tachDong, tachInline, type Manh } from "./answerBlocks";

const EDU_BLUE = "#0056b3";

// `pages`: chế độ chip trang của panel Hỏi AI trên trang tài liệu (số `[^n]` → "tr. a–b", xem `PageChips`).
type Nguon = { files: ChatAttachmentSource[]; sources: ChatSource[]; pages?: Record<number, string> };

/** Chip trang cho câu trả lời về MỘT tài liệu: số `[^n]` là thứ tự đoạn của lượt, nhãn là trang của đoạn đó. Cụm
 *  `[^1, ^2]` ra một chip cho mỗi TRANG khác nhau (hai đoạn cùng trang 3 chỉ một chip "tr. 3"). Số không có nhãn
 *  (đoạn không mang trang, hoặc số ngoài dải mà `tach_citation` đã loại) thì không vẽ gì: in `[^7]` thô ở đây chỉ
 *  là một mẩu rác giữa câu. Không có `onCite` (khung xem không nhảy trang được) thì chip chỉ là nhãn. */
function PageChips({ so, pages, onCite }: { so: number[]; pages: Record<number, string>; onCite?: (n: number) => void }) {
  const seen = new Map<string, number>();
  for (const n of so) {
    const label = pages[n];
    if (label && !seen.has(label)) seen.set(label, n);
  }
  const cls = "inline-flex items-center align-baseline mx-0.5 px-1.5 rounded text-xs leading-[1.5] font-medium";
  return (
    <>
      {[...seen].map(([label, n]) =>
        onCite ? (
          <button
            key={label}
            type="button"
            onClick={() => onCite(n)}
            title={`Xem ${label.replace("tr.", "trang")}`}
            className={`${cls} transition-colors hover:brightness-95`}
            style={{ color: EDU_BLUE, backgroundColor: "#e8f0fb" }}
          >
            {label}
          </button>
        ) : (
          <span key={label} className={cls} style={{ color: EDU_BLUE, backgroundColor: "#e8f0fb" }}>
            {label}
          </span>
        ),
      )}
    </>
  );
}

/** Chip `[^n]`. Cụm gộp `[^1, ^4]` ra ĐÚNG MỘT chip mang cả hai số — bấm vào thì cuộn tới nguồn đầu.
 *
 *  🚨 Dò nguồn bằng `cite_index`, TUYỆT ĐỐI không đếm vị trí thẻ trên màn hình: `[^3]` là số thứ 3
 *  trong `context_ids`, mà mảng đó đã bỏ hết nguồn `metadata` (tài liệu chưa chunk) và nguồn bị cổng
 *  liên quan chặn. Đếm thẻ là trỏ chip vào sai tài liệu, và sai trong im lặng.
 *
 *  Số của đề kho dò trong `sources` của LƯỢT; số của file dò trong `files` của cả HỘI THOẠI (Plan B):
 *  lượt chỉ nhắc lại file qua thẻ danh tính không chở đoạn nào nên file không có trong lượt đó, nhưng
 *  câu trả lời vẫn được viết `[^5]`.
 */
function CiteChip({
  so,
  nguon,
  onCite,
}: {
  so: number[];
  nguon: Nguon;
  onCite?: (n: number) => void;
}) {
  if (nguon.pages) return <PageChips so={so} pages={nguon.pages} onCite={onCite} />;
  const hop = so.map((n) => ({
    n,
    nguon: nguon.sources.find((s) => s.cite_index === n) ?? nguon.files.find((f) => f.cite_index === n),
  }));
  const co = hop.filter((h) => h.nguon);

  // Không số nào dò ra nguồn (về lý thuyết `dropped` ở backend đã chặn) → in như chữ thường thay vì
  // đẻ ra một ô bấm chết.
  if (co.length === 0) return <span>[^{so.join(", ")}]</span>;

  return (
    <button
      type="button"
      onClick={() => onCite?.(co[0].n)}
      title={co.map((h) => h.nguon?.file_name ?? "(không có tên)").join("\n")}
      className="inline-flex items-center align-baseline mx-0.5 px-1.5 rounded text-[11px] font-medium transition-colors hover:brightness-95"
      style={{ color: EDU_BLUE, backgroundColor: EDU_BLUE + "14" }}
    >
      {so.join(", ")}
    </button>
  );
}

/** Các mẩu trong MỘT dòng → node, đã bóc in đậm và chip. */
function noiDung(manh: Manh[], nguon: Nguon, onCite?: (n: number) => void): ReactNode[] {
  const ra: ReactNode[] = [];
  manh.forEach((m, i) => {
    if (m.kind === "math") {
      ra.push(<InlineMath key={i} latex={m.latex} />);
      return;
    }
    tachInline(m.body).forEach((seg, j) => {
      const key = `${i}-${j}`;
      if (seg.kind === "bold") {
        ra.push(
          <strong key={key} className="font-semibold text-gray-900">
            {seg.body}
          </strong>,
        );
      } else if (seg.kind === "cite") {
        ra.push(<CiteChip key={key} so={seg.so} nguon={nguon} onCite={onCite} />);
      } else {
        ra.push(<span key={key}>{seg.body}</span>);
      }
    });
  });
  return ra;
}

export function AnswerText({
  text,
  sources = [],
  files = [],
  pageCites,
  onCite,
}: {
  text: string;
  sources?: ChatSource[];
  // File đính kèm của cả hội thoại (Plan B), xem `CiteChip`.
  files?: ChatAttachmentSource[];
  // Có prop này thì chip là chip trang (`PageChips`), `sources`/`files` bỏ qua. /chat không truyền nên không đổi.
  pageCites?: Record<number, string>;
  onCite?: (n: number) => void;
}) {
  const out: ReactNode[] = [];
  const nguon: Nguon = { sources, files, pages: pageCites };

  // Gom dòng là logic THUẦN và là chỗ khó nhất — nó sống ở answerBlocks.ts để test với tới được.
  // Ở đây chỉ còn việc vẽ.
  gomDong(splitMath(text)).forEach((d) => {
    const key = out.length;
    if (d.kind === "khoi") {
      out.push(<MathBlock key={key} latex={d.latex} />);
      return;
    }
    // Hỏi `tachDong` phần chữ ĐẦU dòng xem đây là mục / gạch đầu dòng / đoạn văn, rồi render phần
    // còn lại y nguyên. Dòng mở đầu bằng công thức thì chắc chắn là đoạn văn.
    const dau = d.manh[0];
    const khoi = dau.kind === "txt" ? tachDong(dau.body) : ({ kind: "para", body: "" } as const);
    const con: Manh[] = d.manh.slice(1);

    if (khoi.kind === "section") {
      // Ranh giới "cái này kho THẬT SỰ có" ↔ "cái này model tự biết" — hợp đồng chống bịa của GĐ2,
      // 18/24 và 17/24 câu trả lời có hai mục này. Cho nó hình dạng tiêu đề, đừng để lẫn vào văn xuôi.
      out.push(
        <div key={key} className={key ? "mt-5" : undefined}>
          <div className="flex items-baseline gap-2">
            <span aria-hidden>{khoi.icon}</span>
            <h3 className="text-sm font-semibold text-gray-800">{khoi.title}</h3>
          </div>
          <div className="mt-1.5 h-px w-16 rounded" style={{ backgroundColor: EDU_BLUE }} />
        </div>,
      );
    } else if (khoi.kind === "bullet" || khoi.kind === "olist") {
      // Dùng <div> chứ không <ul>/<li>: gom các dòng liền nhau thành một danh sách đòi thêm một lượt
      // duyệt nữa, mà giữa luồng stream thì ranh giới danh sách đổi liên tục theo từng mẩu delta.
      const dauDong = khoi.kind === "olist" ? `${khoi.num}.` : "•";
      const thut = khoi.kind === "bullet" ? khoi.depth * 20 : 0;
      out.push(
        <div key={key} className="flex gap-2 mt-1.5" style={{ paddingLeft: thut }}>
          <span className="flex-shrink-0 text-gray-400 select-none">{dauDong}</span>
          <div className="min-w-0">{noiDung([{ kind: "txt", body: khoi.body }, ...con], nguon, onCite)}</div>
        </div>,
      );
    } else {
      out.push(
        <p key={key} className={key ? "mt-2" : undefined}>
          {noiDung([{ kind: "txt", body: khoi.body }, ...con], nguon, onCite)}
        </p>,
      );
    }
  });

  return <div className="text-sm text-gray-700 leading-relaxed">{out}</div>;
}
