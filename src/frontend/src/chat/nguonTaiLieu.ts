// Gộp nguồn của MỌI lượt thành danh sách tài liệu cấp HỘI THOẠI, cho khung tài liệu bên phải.
//
// Tách khỏi KhungTaiLieu.tsx vì vitest chạy môi trường `node` (vite.config.ts không khai `test`) —
// hàm thuần nằm riêng thì test với tới được, đúng lệ của `history.ts`, `answerBlocks.ts` và
// `chunkText.ts`. Đây là chỗ dễ sai lặng lẽ nhất của đợt này: gộp nhầm khoá thì hai đề khác nhau
// dính làm một và không có lỗi nào nổ ra.
//
// 🚨 VÌ SAO GỘP CẤP HỘI THOẠI. Từ migration 046 `cite_index` là số BỀN của tài liệu trong cả cuộc,
// và `routes/chat.py::_nguon_cu` mang tài liệu của lượt trước sang lượt sau (cờ `mang_sang`).
// Tức mô hình dữ liệu đã nghĩ theo hội thoại từ 14/08/2026, chỉ có tầng vẽ là còn nghĩ theo lượt.
// Vẽ theo lượt là lý do duy nhất khiến `ChatPage.cuonToiNguon` phải dò ngược qua các lượt để tìm thẻ
// mang một con số — gộp ở đây xong thì vòng dò đó không còn lý do tồn tại.
//
// File đính kèm (Plan B) là loại mục thứ hai, xếp chung với đề kho theo số: backend cấp số file ở sổ riêng
// `attachment_cite_map` và không bao giờ trùng số kho, nên một dãy số chung là đúng thứ người đọc thấy.
import type { ChatAttachmentSource, ChatSource } from "../lib/api";
import { pageLabel } from "./attachments";
import type { Luot } from "./history";

/** Nguồn của lượt là SẢN PHẨM (vẽ thẻ ngay trong lượt) chứ không phải bằng chứng cho câu trả lời: lượt
 *  `list` (câu thuần metadata, trả bằng SQL) và lượt bị trần chặn. Xem khối 🚨 ở `ChatPage` chỗ gọi. */
export function sourcesAreInline(l: Pick<Luot, "mode" | "budget">): boolean {
  return l.mode === "list" || !!l.budget;
}

const NO_SOURCES: ChatSource[] = [];

/**
 * Nguồn của lượt mà khung tài liệu được nhận — đối số cho `gopNguon`.
 *
 * 🚨 Lượt có nguồn inline KHÔNG vào khung. `cite_index` của chúng đánh theo VỊ TRÍ 1..N (backend chỉ cấp
 * số bền cho lượt `generate`), nên gộp chung là số vị trí đè lên số bền: hội thoại `4ffb303a` từng có
 * `[^5]` (file đã gỡ) mở ra đề kho vốn là `[^4]`. Bỏ đi cũng không mất gì — khung chỉ mở từ chip `[^n]`
 * và dải nguồn của lượt `generate`, còn lượt inline đã tự vẽ thẻ của nó.
 *
 * Trả về CÙNG một mảng rỗng cho mọi lượt inline: kết quả làm khoá cache ở `ChatPage`, mảng mới mỗi lần
 * gọi là gộp lại trên từng mẩu delta.
 */
export function panelSources(l: Pick<Luot, "mode" | "budget" | "sources">): ChatSource[] {
  return sourcesAreInline(l) ? NO_SOURCES : l.sources;
}

/** Một đoạn (= 1 bài) của tài liệu, đã gộp qua mọi lượt. */
export type DoanGop = {
  chunk_index: number;
  bai_label: string | null;
  section: string | null;
  content: string;
  /** Các lượt mà ĐÚNG ĐOẠN NÀY mang cờ `khop` (kênh vector đã khớp vào nó).
   *
   *  Đây là thứ DUY NHẤT thật sự đổi theo lượt. Ở lượt đang chạy `source.chunks` là TOÀN BỘ đoạn của
   *  tài liệu — giống hệt nhau ở mọi lượt — nên nhóm đoạn "theo lượt" đúng nghĩa đen sẽ in lại cùng
   *  một đoạn ở mọi lượt tài liệu xuất hiện. Cờ khớp thì không: lượt 2 khớp Câu 1, lượt 4 khớp Câu 3c.
   */
  khopO: number[];
};

type MucChung = {
  /** 🚨 KHOÁ GỘP là document id (hoặc attachment id), KHÔNG phải `cite_index`. Nhiều tài liệu KHÁC
   *  NHAU cùng mang `cite_index == null` (bị cổng liên quan chặn / chưa chunk / bị ngân sách ngữ cảnh
   *  cắt) — gộp theo số là trộn chúng làm một. */
  id: string;
  /** Số trong marker `[^n]`. Lấy bản non-null MỚI NHẤT: một tài liệu bị chặn ở lượt 2 (`null`) rồi
   *  được dùng ở lượt 4 (`7`) là ca có thật, và lúc đó mục phải mang số 7. */
  citeIndex: number | null;
  doan: DoanGop[];
  /** Các lượt tài liệu góp mặt, tăng dần. `length > 1` mới có gì để phân biệt ⇒ tầng vẽ chỉ hiện
   *  nhãn lượt khi đó; ca một lượt (đại đa số) để sạch. */
  luots: number[];
};

/** Một tài liệu trong cả hội thoại: đề trong kho, hoặc file người dùng gửi. */
export type MucTaiLieu =
  | (MucChung & {
      kind: "kho";
      /** Bản mới nhất của nguồn — metadata backend đọc TƯƠI từ `document_ocr`, admin sửa nhãn giữa
       *  chừng thì bản sau mới là bản đúng. */
      nguon: ChatSource;
    })
  | (MucChung & {
      kind: "file";
      /** Bản mới nhất. Lượt đọc lại tính cờ `deleted` lúc đọc nên mọi lượt như nhau; lượt đang chạy thì
       *  bản sau mới biết file vừa bị gỡ. */
      nguon: ChatAttachmentSource;
    });

/**
 * Gộp `sources` của từng lượt thành danh sách tài liệu của cả hội thoại.
 *
 * @param nguonTheoLuot `luots.map(panelSources)` — nhận thẳng mảng-của-mảng chứ không nhận `Luot[]`
 *   để chính đối số này làm được KHOÁ CACHE ở nơi gọi (xem `ChatPage`): danh sách phải bền tham
 *   chiếu, nếu không thì mở khung rồi hỏi câu tiếp là vẽ lại toàn bộ KaTeX theo từng mẩu delta.
 *
 * @param fileTheoLuot `luots.map(l => l.attachments)`, cũng làm khoá cache. Mọi đoạn file của một lượt
 *   đều tính là khớp ở lượt đó: file không qua cổng vector như đề kho, đoạn nào có mặt là model đã đọc.
 *
 * Thứ tự trả về: mục CÓ `cite_index` trước, tăng dần theo số (số đó là thứ người đọc vừa bấm nên nó
 * phải dò được bằng mắt); mục không có số xuống cuối, giữ thứ tự gặp — chúng là nhóm "tìm được nhưng
 * không dùng", đúng nghĩa dấu "–" trên thẻ nguồn hôm nay.
 */
export function gopNguon(
  nguonTheoLuot: ChatSource[][],
  fileTheoLuot: ChatAttachmentSource[][] = [],
): MucTaiLieu[] {
  const theoId = new Map<string, MucTaiLieu & { kind: "kho" }>();

  nguonTheoLuot.forEach((nguons, iLuot) => {
    for (const s of nguons ?? []) {
      let m = theoId.get(s.id);
      if (!m) {
        m = { kind: "kho", id: s.id, citeIndex: null, nguon: s, doan: [], luots: [] };
        theoId.set(s.id, m);
      }
      m.nguon = s;
      if (s.cite_index != null) m.citeIndex = s.cite_index;
      if (!m.luots.includes(iLuot)) m.luots.push(iLuot);

      for (const c of s.chunks ?? []) {
        let d = m.doan.find((x) => x.chunk_index === c.chunk_index);
        if (!d) {
          // ⚠ Lượt ĐỌC LẠI có `chunks` là TẬP CON (snapshot migration 044 cố ý chỉ giữ thứ model
          // thật sự đọc). Gộp là phép HỢP: lượt đọc lại được thêm đoạn vào, không bao giờ được xoá
          // đoạn đã biết từ lượt khác.
          d = {
            chunk_index: c.chunk_index,
            bai_label: c.bai_label,
            section: c.section,
            content: c.content,
            khopO: [],
          };
          m.doan.push(d);
        }
        // Cố ý KHÔNG ghi đè `content` bằng bản của lượt sau. Chunk là bất biến (`chunk_documents`
        // xoá + tạo lại chứ không update) nên hai lượt không lệch nhau được; nhỡ có lệch thì giữ bản
        // gặp trước — đó là bản người đọc có thể đang nhìn.
        if (c.khop && !d.khopO.includes(iLuot)) d.khopO.push(iLuot);
      }
    }
  });

  // Map riêng: id file và id đề nằm ở hai bảng khác nhau, gộp chung một Map là đặt cược vào chuyện hai
  // uuid không bao giờ trùng.
  const fileTheoId = new Map<string, MucTaiLieu & { kind: "file" }>();
  fileTheoLuot.forEach((files, iLuot) => {
    for (const f of files ?? []) {
      let m = fileTheoId.get(f.attachment_id);
      if (!m) {
        m = { kind: "file", id: f.attachment_id, citeIndex: null, nguon: f, doan: [], luots: [] };
        fileTheoId.set(f.attachment_id, m);
      }
      m.nguon = f;
      if (f.cite_index != null) m.citeIndex = f.cite_index;
      if (!m.luots.includes(iLuot)) m.luots.push(iLuot);

      for (const c of f.chunks ?? []) {
        let d = m.doan.find((x) => x.chunk_index === c.chunk_index);
        if (!d) {
          // Chung khuôn `DoanGop` với đề kho để `KhungTaiLieu.Doan` vẽ được không phải sửa: số trang vào
          // chỗ nhãn bài, đường mục vào chỗ section.
          d = {
            chunk_index: c.chunk_index,
            bai_label: pageLabel(c.page_from, c.page_to),
            section: c.heading_path,
            content: c.content,
            khopO: [],
          };
          m.doan.push(d);
        }
        if (!d.khopO.includes(iLuot)) d.khopO.push(iLuot);
      }
    }
  });

  const mucs = [...theoId.values(), ...fileTheoId.values()];
  for (const m of mucs) m.doan.sort((a, b) => a.chunk_index - b.chunk_index);

  // `sort` của JS ổn định (ES2019) ⇒ nhóm không có số giữ nguyên thứ tự gặp mà không phải xử tay.
  return mucs.sort((a, b) => {
    if (a.citeIndex == null && b.citeIndex == null) return 0;
    if (a.citeIndex == null) return 1;
    if (b.citeIndex == null) return -1;
    return a.citeIndex - b.citeIndex;
  });
}

/** Mục mang số `[^n]`. `undefined` = số đó không thuộc hội thoại này (chip thành cú bấm chết). */
export function timMuc(mucs: MucTaiLieu[], citeIndex: number): MucTaiLieu | undefined {
  return mucs.find((m) => m.citeIndex === citeIndex);
}

/**
 * Bấm `[^7]` ở lượt `iLuot` thì cuộn tới đoạn nào? → `chunk_index`, hoặc `null` nếu mục không có đoạn.
 *
 * Ưu tiên đoạn đã khớp ở CHÍNH lượt đó — đó là câu trả lời cho "câu này lấy ở đâu ra". Không có thì
 * lùi về lượt gần nhất TRƯỚC đó có đoạn khớp: ca tầng danh tính (`[^7]` được nhắc lại ở một lượt mà
 * tài liệu không còn nằm trong kết quả truy hồi) và ca nguồn chỉ khớp metadata đều rơi vào đây.
 * Cố ý KHÔNG lấy đoạn khớp của lượt SAU — cuộn tới một bằng chứng chưa tồn tại lúc đó là nói dối.
 */
export function doanCuonToi(muc: MucTaiLieu, iLuot: number): number | null {
  let tot: DoanGop | null = null;
  let totLuot = -1;
  for (const d of muc.doan) {
    for (const j of d.khopO) {
      if (j <= iLuot && j > totLuot) {
        totLuot = j;
        tot = d;
      }
    }
  }
  return tot ? tot.chunk_index : (muc.doan[0]?.chunk_index ?? null);
}
