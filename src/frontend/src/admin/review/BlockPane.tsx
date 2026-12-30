// Pane phải: tab "Markdown | JSON". Markdown = danh sách BlockCard theo thứ tự block (hover sync
// 2 chiều với pane ảnh) ĐAN XEN block chèn thủ công + LỚP PHÂN BÀI (segmentation, migration 033).
// JSON = dump blocks + reviews + inserts + boundaries chỉ-đọc, KHÔNG sync.
//
// Phân bài: mỗi "ranh giới" đánh dấu một bài BẮT ĐẦU tại một item (block gốc | block chèn). Mọi item
// từ ranh giới tới ngay trước ranh giới kế = 1 bài = 1 chunk (bước embed sau). Auto gợi ý (chip ᴬᵁᵀᴼ),
// admin tách/gộp/đổi nhãn; thu gọn để xem trước nội dung chunk.
// Cụm BỊ BỎ (dropped, migration 034): vẫn là một cụm, nhưng KHÔNG thành chunk — dùng cho header/footer/
// số trang MinerU dồn xuống cuối thứ tự đọc. Hiện xám, không đánh số "Chunk N", bật/tắt được.
import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import type { MutableRefObject } from "react";
import {
  Plus, Pencil, Trash2, Scissors, CornerLeftUp, ChevronDown, ChevronRight, Wand2, Check, X,
  Ban, Undo2, ChevronsDownUp, ChevronsUpDown, Link2, Link2Off,
} from "lucide-react";
import type { OcrBaiBoundary, OcrBlock, OcrInsert, OcrReason, OcrReviewRow, OverrideTextLevel } from "../../lib/api";
import { anchorKey, EDU_BLUE, effectiveVerdict, wordCount, type BaiAnchor, type LocalReview } from "./meta";
import { blockText } from "./blockText";
import { BlockCard } from "./BlockCard";
import { RichText } from "../../lib/math";

const BAI_RAIL = "#6366f1";  // rail trái đánh dấu các item cùng một bài
const DROP_RAIL = "#94a3b8"; // …cụm bị bỏ: xám đá, tách hẳn khỏi màu bài để nhìn lướt là thấy

// Trên ngần này cụm thì MẶC ĐỊNH thu gọn hết khi mở trang. Cụm thu gọn KHÔNG render BlockCard con
// (xem nhánh ChunkPreview cuối file), nên đây là cách rẻ nhất để trang duyệt giáo trình mở nổi:
// đo 14/08/2026 một quyển là 1.557 block / 158 cụm, mở phanh hết là ngần ấy card cùng lúc và mỗi
// card còn tự đi tải ảnh crop riêng (useAuthedImage). Đề thi (4-5 cụm) không chạm ngưỡng → hành vi
// cũ giữ nguyên: mở sẵn, admin không phải bấm thêm nhát nào.
const NGUONG_THU_GON_MAC_DINH = 20;

// Mirror MUC_CHONG_LAN của app/blocks.py (giáo trình, migration 053) — backend chưa expose qua API,
// khoá cứng ở đây bằng đúng giá trị backend. Đổi 1 bên mà quên bên kia thì preview lệch số item
// chồng lấn (không lệch chỗ CẮT — cắt là server tính, chỉ lệch chỗ HIỂN THỊ overlap dày/mỏng bao nhiêu).
const MUC_CHONG_LAN = 300;

type BlockPaneProps = {
  documentId: string;
  blocks: OcrBlock[];
  localReviews: Map<number, LocalReview>;
  defaultRemoved: Set<number>;   // block chưa duyệt mà chunker bỏ theo mặc định nhãn (meta.ts)
  staleReviews: Map<number, OcrReviewRow>;
  inserts: OcrInsert[];
  bai: OcrBaiBoundary[];
  savingIdx: Set<number>;
  disabled: boolean;
  hoveredIndex: number | null;
  tab: "md" | "json";
  onTabChange: (tab: "md" | "json") => void;
  onHover: (index: number | null) => void;
  registerCard: (index: number, el: HTMLDivElement | null) => void;
  onVerdict: (index: number, verdict: "remove" | null, reason?: OcrReason) => void;
  onSetLevel: (index: number, override: OverrideTextLevel | null) => void;
  onEdit: (index: number) => void;
  onAddInsert: (afterIndex: number) => void;
  onEditInsert: (insert: OcrInsert) => void;
  onDeleteInsert: (id: string) => void;
  onSplitBai: (anchor: BaiAnchor, section: string | null) => void;
  onMergeBai: (anchor: BaiAnchor) => void;
  onEditBai: (anchor: BaiAnchor, patch: { label?: string | null; section?: string | null }) => void;
  onToggleDropBai: (anchor: BaiAnchor) => void;
  onReSuggestBai: () => void;
  // Gợi ý cụm rác cuối tài liệu mà working set CHƯA có (null = không có gì để gợi ý).
  dropSuggestion: OcrBaiBoundary | null;
  onApplyDropSuggestion: () => void;
  // Cuộn đồng bộ với pane ảnh (useSyncScroll) — chỉ tab Markdown mới có vùng cuộn để neo.
  scrollRef: MutableRefObject<HTMLDivElement | null>;
  syncScroll: boolean;
  onToggleSyncScroll: () => void;
};

// Một phần tử trong thứ tự đọc hiệu lực: block gốc hoặc block chèn.
type FlatItem =
  | { kind: "block"; index: number; block: OcrBlock }
  | { kind: "insert"; insert: OcrInsert };

// Một bài (hoặc "đầu tài liệu" khi boundary=null) + các item thuộc về nó.
type Group = { boundary: OcrBaiBoundary | null; section: string | null; items: FlatItem[] };

// Đuôi NGUYÊN ITEM của rawItems, đi ngược từ cuối, dừng khi đạt/vượt `budget` ký tự — mirror
// _overlap_head của app/chunking.py. Dùng cho preview cụm continuation (giáo trình, migration 053).
function overlapHead(rawItems: FlatItem[], effText: (it: FlatItem) => string, budget: number): FlatItem[] {
  const picked: FlatItem[] = [];
  let n = 0;
  for (let i = rawItems.length - 1; i >= 0; i--) {
    picked.unshift(rawItems[i]);
    n += effText(rawItems[i]).trim().length;
    if (n >= budget) break;
  }
  return picked;
}

export function BlockPane(props: BlockPaneProps) {
  const {
    documentId, blocks, localReviews, defaultRemoved, staleReviews, inserts, bai, savingIdx, disabled,
    hoveredIndex, tab, onTabChange, onHover, registerCard, onVerdict, onSetLevel, onEdit,
    onAddInsert, onEditInsert, onDeleteInsert, onSplitBai, onMergeBai, onEditBai, onToggleDropBai,
    onReSuggestBai, dropSuggestion, onApplyDropSuggestion, scrollRef, syncScroll, onToggleSyncScroll,
  } = props;

  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  const toggleCollapse = (key: string) =>
    setCollapsed((s) => {
      const next = new Set(s);
      next.has(key) ? next.delete(key) : next.add(key);
      return next;
    });

  // Gom block chèn theo neo after_block_index (-1 = đầu tài liệu), sắp theo created_at.
  const insertsByAfter = useMemo(() => {
    const m = new Map<number, OcrInsert[]>();
    for (const ins of inserts) {
      const list = m.get(ins.after_block_index) ?? [];
      list.push(ins);
      m.set(ins.after_block_index, list);
    }
    for (const list of m.values()) list.sort((a, b) => a.created_at.localeCompare(b.created_at));
    return m;
  }, [inserts]);

  // Thứ tự đọc hiệu lực (khớp backend): inserts(after=-1) → block i → inserts(after=i).
  const items = useMemo<FlatItem[]>(() => {
    const out: FlatItem[] = [];
    (insertsByAfter.get(-1) ?? []).forEach((ins) => out.push({ kind: "insert", insert: ins }));
    blocks.forEach((block, index) => {
      out.push({ kind: "block", index, block });
      (insertsByAfter.get(index) ?? []).forEach((ins) => out.push({ kind: "insert", insert: ins }));
    });
    return out;
  }, [blocks, insertsByAfter]);

  const itemAnchor = (it: FlatItem): BaiAnchor =>
    it.kind === "block"
      ? { block_index: it.index, insert_id: null }
      : { block_index: null, insert_id: it.insert.id };

  const baiByKey = useMemo(() => new Map(bai.map((b) => [anchorKey(b), b])), [bai]);

  // Item có bị loại khỏi nội dung không — quyết định của admin, hoặc mặc định bỏ theo nhãn khi
  // block chưa được duyệt. Cùng hàm với BlockCard/PagePane nên ba chỗ không thể lệch nhau.
  const biBo = (it: FlatItem): boolean =>
    it.kind === "block" &&
    effectiveVerdict(it.index, localReviews.get(it.index), defaultRemoved) === "remove";

  // Text hiệu lực của một item (áp verdict replace/remove) — dùng cho nhãn bài + preview chunk.
  // Phải khớp `effective_items` bên backend, nếu không "Nội dung chunk" hiện một đằng còn chunker
  // ghi một nẻo — mà đó chính là thứ trang duyệt sinh ra để cho xem trước.
  const effText = (it: FlatItem): string => {
    if (it.kind === "insert") return it.insert.text ?? "";
    if (biBo(it)) return "";
    const rv = localReviews.get(it.index);
    if (rv?.verdict === "replace" && rv.replacement_text) return rv.replacement_text;
    return blockText(it.block); // KHÔNG đọc thẳng .text: bảng để nội dung ở table_body, .text rỗng
  };

  // Cắt items thành các nhóm theo ranh giới (nhóm đầu boundary=null = "đầu tài liệu"). Ranh giới
  // continuation=true (chỉ sách, mảnh k≥2 do trần MUC_TRAN cắt — xem app/blocks.py) được CHÈN THÊM
  // đuôi (~MUC_CHONG_LAN ký tự cuối, NGUYÊN item) của nhóm liền trước vào ĐẦU items của chính nó —
  // nhân đôi vật lý y hệt app/chunking.py::_build_chunks, để ChunkPreview/wordTotal "tự nhiên đúng"
  // mà không cần biết gì thêm về luật sách.
  //
  // Nguồn chồng lấn LUÔN là bản RAW của nhóm liền trước (trước khi CHÍNH nhóm đó được chồng lấn) —
  // tránh chồng lấn DỒN TÍCH khi 3+ mảnh liên tiếp. Mirror y hệt quyết định ở _build_chunks.
  const groups = useMemo<Group[]>(() => {
    const raw: Group[] = [];
    let cur: Group = { boundary: null, section: null, items: [] };
    for (const it of items) {
      const b = baiByKey.get(anchorKey(itemAnchor(it)));
      if (b) {
        if (cur.items.length || cur.boundary) raw.push(cur);
        cur = { boundary: b, section: b.section, items: [it] };
      } else {
        cur.items.push(it);
      }
    }
    if (cur.items.length || cur.boundary) raw.push(cur);

    return raw.map((g, i) => {
      if (!g.boundary?.continuation || i === 0) return g;
      const overlap = overlapHead(raw[i - 1].items, effText, MUC_CHONG_LAN);
      return { ...g, items: [...overlap, ...g.items] };
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [items, baiByKey]);

  const chunkCount = groups.filter((g) => g.boundary && !g.boundary.dropped).length;
  const dropCount = groups.filter((g) => g.boundary?.dropped).length;

  const groupKeys = useMemo(
    () => groups.filter((g) => g.boundary).map((g) => anchorKey(g.boundary!)),
    [groups],
  );
  const setAllCollapsed = (on: boolean) => setCollapsed(on ? new Set(groupKeys) : new Set());

  // Đặt trạng thái thu gọn ban đầu MỘT lần, ngay khi biết tài liệu có bao nhiêu cụm (lượt render
  // đầu boundaries còn rỗng nên chưa quyết được). Chốt bằng ref chứ không bằng groups.length: sau
  // đó admin tách/gộp bài làm groups đổi liên tục, mà mỗi lần đổi lại tự thu gọn thì đúng cụm họ
  // vừa mở ra để sửa sẽ đóng sập lại ngay trước mắt.
  const daDatThuGonMacDinh = useRef(false);
  useEffect(() => {
    if (daDatThuGonMacDinh.current || groupKeys.length <= NGUONG_THU_GON_MAC_DINH) return;
    daDatThuGonMacDinh.current = true;
    setCollapsed(new Set(groupKeys));
  }, [groupKeys]);

  // Số item sẽ bị bỏ nếu áp gợi ý — để banner nói con số thật thay vì "một ít".
  const suggestionSize = useMemo(() => {
    if (!dropSuggestion) return 0;
    const key = anchorKey(dropSuggestion);
    const at = items.findIndex((it) => anchorKey(itemAnchor(it)) === key);
    return at < 0 ? 0 : items.length - at;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [items, dropSuggestion]);

  // Gap sau mỗi item: afterIndex (block gần nhất) + item kế có phải ranh giới không (để ẩn nút "tách").
  const gapAfter = useMemo(() => {
    const m = new Map<FlatItem, { afterIndex: number; next: FlatItem | null; nextIsBoundary: boolean }>();
    let lb = -1;
    items.forEach((it, i) => {
      if (it.kind === "block") lb = it.index;
      const next = items[i + 1] ?? null;
      const nb = next ? baiByKey.has(anchorKey(itemAnchor(next))) : false;
      m.set(it, { afterIndex: lb, next, nextIsBoundary: nb });
    });
    return m;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [items, baiByKey]);

  const leadingNext = items[0] ?? null;
  const leadingNextIsBoundary = leadingNext ? baiByKey.has(anchorKey(itemAnchor(leadingNext))) : false;

  const json = useMemo(() => {
    if (tab !== "json") return "";
    const reviews = Array.from(localReviews.entries())
      .sort(([a], [b]) => a - b)
      .map(([block_index, r]) => ({ block_index, ...r }));
    return JSON.stringify({ blocks, reviews, inserts, boundaries: bai }, null, 2);
  }, [tab, blocks, localReviews, inserts, bai]);

  // Số thứ tự chunk (1-based theo thứ tự đọc) cho mỗi bài — tiêu đề hiển thị "Chunk N".
  // Cụm bị bỏ KHÔNG được đánh số: con số này phải khớp đúng chunk_index sẽ ghi vào document_chunks,
  // nếu không admin sẽ đối chiếu nhầm với log của scripts/chunk_documents.py.
  const chunkNoByKey = useMemo(() => {
    const m = new Map<string, number>();
    let n = 0;
    for (const g of groups) if (g.boundary && !g.boundary.dropped) m.set(anchorKey(g.boundary), ++n);
    return m;
  }, [groups]);

  const renderItem = (it: FlatItem) => {
    if (it.kind === "insert") {
      return (
        <InsertedCard
          key={`i-${it.insert.id}`}
          insert={it.insert}
          disabled={disabled}
          onEdit={onEditInsert}
          onDelete={onDeleteInsert}
        />
      );
    }
    return (
      <BlockCard
        key={`b-${it.index}`}
        documentId={documentId}
        block={it.block}
        index={it.index}
        review={localReviews.get(it.index)}
        defaultRemoved={defaultRemoved}
        staleReview={staleReviews.get(it.index)}
        saving={savingIdx.has(it.index)}
        disabled={disabled}
        hovered={hoveredIndex === it.index}
        onHover={onHover}
        registerCard={registerCard}
        onVerdict={onVerdict}
        onSetLevel={onSetLevel}
        onEdit={onEdit}
      />
    );
  };

  // Dải mỏng giữa 2 item: ＋ tách bài (nếu item kế chưa là ranh giới) · ＋ chèn block.
  const gapStrip = (afterIndex: number, splitAnchor: BaiAnchor | null, section: string | null) => {
    if (disabled) return null;
    return (
      <div className="relative h-4 group/gap flex items-center justify-center gap-3">
        {splitAnchor && (
          <button
            type="button"
            onClick={() => onSplitBai(splitAnchor, section)}
            title="Tách thành bài mới bắt đầu từ đây"
            className="opacity-0 group-hover/gap:opacity-100 inline-flex items-center gap-1 px-2 text-[11px] font-medium bg-white border transition-opacity"
            style={{ color: BAI_RAIL, borderColor: "#c7d2fe", borderRadius: 3 }}
          >
            <Scissors size={12} /> Tách bài
          </button>
        )}
        <button
          type="button"
          onClick={() => onAddInsert(afterIndex)}
          title={afterIndex < 0 ? "Chèn block ở đầu tài liệu" : `Chèn block sau block #${afterIndex}`}
          className="opacity-0 group-hover/gap:opacity-100 inline-flex items-center gap-1 px-2 text-[11px] font-medium bg-white border transition-opacity"
          style={{ color: EDU_BLUE, borderColor: "#bfdbfe", borderRadius: 3 }}
        >
          <Plus size={12} /> Chèn block
        </button>
      </div>
    );
  };

  const renderGroupBody = (g: Group) => (
    <div
      className={g.boundary?.dropped ? "opacity-50" : undefined}
      style={{
        borderLeft: `3px solid ${g.boundary ? (g.boundary.dropped ? DROP_RAIL : BAI_RAIL) : "transparent"}`,
      }}
    >
      {g.items.map((it) => {
        const info = gapAfter.get(it)!;
        // Không cho tách bài NGAY TRƯỚC một item bị loại: item đó không có mặt trong `effective_items`
        // nên ranh giới neo vào nó thành MỒ CÔI — chunker bỏ qua trong im lặng, hai bài dính làm một.
        const splitAnchor =
          info.next && !info.nextIsBoundary && !biBo(info.next) ? itemAnchor(info.next) : null;
        return (
          <Fragment key={anchorKey(itemAnchor(it))}>
            {renderItem(it)}
            {gapStrip(info.afterIndex, splitAnchor, g.section)}
          </Fragment>
        );
      })}
    </div>
  );

  return (
    <div className="h-full flex flex-col bg-white">
      {/* Tab bar */}
      <div className="flex items-center gap-1 px-3 py-2 border-b border-gray-200 flex-shrink-0">
        {(["md", "json"] as const).map((key) => {
          const active = tab === key;
          return (
            <button
              key={key}
              onClick={() => onTabChange(key)}
              className="px-3 py-1 text-xs font-medium transition-colors"
              style={{ color: active ? "#fff" : "#6b7280", backgroundColor: active ? EDU_BLUE : "transparent", borderRadius: 3 }}
            >
              {key === "md" ? "Markdown" : "JSON"}
            </button>
          );
        })}
        {/* Luôn hiện: nút tự hỏi server, nên vẫn đúng cả khi lúc mở trang chưa dò ra mốc nào
            (OCR bẩn → admin sửa text xong mới có "Câu N"). */}
        {tab === "md" && !disabled && (
          <button
            onClick={onReSuggestBai}
            title="Phân bài lại tự động (ghi đè các ranh giới hiện tại)"
            className="ml-2 inline-flex items-center gap-1 px-2 py-1 text-[11px] font-medium border border-gray-300 text-gray-600 hover:bg-gray-50"
            style={{ borderRadius: 3 }}
          >
            <Wand2 size={12} /> Gợi ý lại
          </button>
        )}
        {/* Chỉ hiện khi có cụm để thao tác. Với giáo trình (~158 cụm) thì bấm mũi tên từng cụm là
            không dùng được, còn với đề thi 4-5 cụm thì nút này thừa nhưng vô hại. */}
        {tab === "md" && groupKeys.length > 0 && (
          <button
            onClick={() => setAllCollapsed(collapsed.size < groupKeys.length)}
            title={
              collapsed.size < groupKeys.length
                ? "Thu gọn tất cả (xem trước nội dung từng chunk)"
                : "Mở rộng tất cả"
            }
            className="inline-flex items-center gap-1 px-2 py-1 text-[11px] font-medium border border-gray-300 text-gray-600 hover:bg-gray-50"
            style={{ borderRadius: 3 }}
          >
            {collapsed.size < groupKeys.length ? (
              <><ChevronsDownUp size={12} /> Thu gọn tất cả</>
            ) : (
              <><ChevronsUpDown size={12} /> Mở tất cả</>
            )}
          </button>
        )}
        {/* Cuộn đồng bộ: mặc định bật, tắt khi admin cần đối chiếu hai chỗ xa nhau. Lựa chọn nhớ
            theo máy (localStorage ở OcrReviewPage). Tab JSON không có gì để neo nên không hiện nút. */}
        {tab === "md" && (
          <button
            onClick={onToggleSyncScroll}
            title={syncScroll ? "Tắt cuộn đồng bộ 2 pane" : "Bật cuộn đồng bộ 2 pane"}
            className="inline-flex items-center gap-1 px-2 py-1 text-[11px] font-medium border transition-colors"
            style={{
              borderRadius: 3,
              borderColor: syncScroll ? "#c7d2fe" : "#d1d5db",
              backgroundColor: syncScroll ? "#eef2ff" : "transparent",
              color: syncScroll ? EDU_BLUE : "#6b7280",
            }}
          >
            {syncScroll ? <Link2 size={12} /> : <Link2Off size={12} />} Cuộn đồng bộ
          </button>
        )}
        <span className="ml-auto text-[11px] text-gray-400">
          {blocks.length} block{inserts.length > 0 ? ` · +${inserts.length}` : ""} · {chunkCount} chunk
          {dropCount > 0 ? ` · ${dropCount} bỏ` : ""}
        </span>
      </div>

      {tab === "md" ? (
        <div ref={scrollRef} className="flex-1 overflow-y-auto" onMouseLeave={() => onHover(null)}>
          {/* Gợi ý cụm rác cuối tài liệu. Cần thiết vì tài liệu đã phân bài từ trước có boundaries
              lưu sẵn → OcrReviewPage bỏ qua bai_suggestions, không thì admin không bao giờ thấy. */}
          {!disabled && dropSuggestion && suggestionSize > 0 && (
            <div
              className="flex items-center gap-2 px-4 py-2 text-[11px] border-b"
              style={{ backgroundColor: "#f8fafc", borderColor: "#e2e8f0", color: "#475569" }}
            >
              <Ban size={13} className="flex-shrink-0" style={{ color: DROP_RAIL }} />
              <span>
                Máy thấy <b>{suggestionSize} item</b> header/footer/số trang ở cuối tài liệu — chúng
                đang nằm trong chunk của câu cuối.
              </span>
              <button
                onClick={onApplyDropSuggestion}
                className="ml-auto inline-flex items-center gap-1 px-2 py-0.5 font-medium text-white flex-shrink-0"
                style={{ backgroundColor: "#64748b", borderRadius: 3 }}
              >
                <Ban size={11} /> Bỏ khỏi RAG
              </button>
            </div>
          )}
          {/* Gap đầu tài liệu: tách bài / chèn block ở vị trí đầu tiên */}
          {gapStrip(
            -1,
            leadingNext && !leadingNextIsBoundary && !biBo(leadingNext) ? itemAnchor(leadingNext) : null,
            null,
          )}
          {groups.map((g, gi) => {
            const prevSection = gi > 0 ? groups[gi - 1].section : null;
            const key = g.boundary ? anchorKey(g.boundary) : "front";
            return (
              <Fragment key={key}>
                {g.section && g.section !== prevSection && <SectionBand section={g.section} />}
                {g.boundary && (
                  <BaiHeader
                    title={g.boundary.dropped ? "Bỏ khỏi RAG" : `Chunk ${chunkNoByKey.get(key)}`}
                    label={g.boundary.label}
                    section={g.section}
                    source={g.boundary.source}
                    dropped={g.boundary.dropped}
                    collapsed={collapsed.has(key)}
                    disabled={disabled}
                    wordTotal={g.items.reduce((n, it) => n + wordCount(effText(it)), 0)}
                    onToggleCollapse={() => toggleCollapse(key)}
                    onMerge={() => onMergeBai(g.boundary!)}
                    onToggleDrop={() => onToggleDropBai(g.boundary!)}
                    onSaveEdit={(label, section) => onEditBai(g.boundary!, { label, section })}
                  />
                )}
                {collapsed.has(key) ? (
                  <ChunkPreview texts={g.items.map(effText)} dropped={!!g.boundary?.dropped} />
                ) : (
                  renderGroupBody(g)
                )}
              </Fragment>
            );
          })}
        </div>
      ) : (
        <pre className="flex-1 overflow-auto text-[11px] leading-relaxed text-gray-700 bg-gray-50 p-3 font-mono">
          {json}
        </pre>
      )}
    </div>
  );
}

/** Band "PHẦN — …" khi metadata section đổi (không phải bài, chỉ nhãn nhóm). */
function SectionBand({ section }: { section: string }) {
  return (
    <div
      className="px-4 py-1.5 text-[11px] font-semibold uppercase tracking-wide text-gray-500 bg-gray-100 border-y border-gray-200"
    >
      Phần — {section}
    </div>
  );
}

/** Header một bài: "Chunk N" (hoặc "Bỏ khỏi RAG") + nhãn tay + section + chip ᴬᵁᵀᴼ + thu gọn +
 *  bỏ/khôi phục + gộp lên + sửa nhãn/section. */
function BaiHeader({
  title, label, section, source, dropped, collapsed, disabled, wordTotal,
  onToggleCollapse, onMerge, onToggleDrop, onSaveEdit,
}: {
  title: string;
  label: string | null;
  section: string | null;
  source: "auto" | "manual";
  dropped: boolean;
  collapsed: boolean;
  disabled: boolean;
  wordTotal: number;
  onToggleCollapse: () => void;
  onMerge: () => void;
  onToggleDrop: () => void;
  onSaveEdit: (label: string | null, section: string | null) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [labelDraft, setLabelDraft] = useState("");
  const [sectionDraft, setSectionDraft] = useState("");

  const openEdit = () => {
    setLabelDraft(label ?? "");
    setSectionDraft(section ?? "");
    setEditing(true);
  };
  const save = () => {
    onSaveEdit(labelDraft.trim() || null, sectionDraft.trim() || null);
    setEditing(false);
  };

  if (editing) {
    return (
      <div className="flex items-center gap-2 px-4 py-2 bg-indigo-50 border-y" style={{ borderColor: "#c7d2fe" }}>
        <input
          autoFocus
          value={labelDraft}
          onChange={(e) => setLabelDraft(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && save()}
          placeholder="Nhãn bài (vd Câu 1)"
          className="w-40 border border-gray-300 px-2 py-1 text-xs focus:outline-none"
          style={{ borderRadius: 3 }}
        />
        <input
          value={sectionDraft}
          onChange={(e) => setSectionDraft(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && save()}
          placeholder="Phần (vd tự luận)"
          className="w-32 border border-gray-300 px-2 py-1 text-xs focus:outline-none"
          style={{ borderRadius: 3 }}
        />
        <button onClick={save} className="inline-flex items-center gap-1 px-2 py-1 text-[11px] font-medium text-white" style={{ backgroundColor: EDU_BLUE, borderRadius: 3 }}>
          <Check size={12} /> Lưu
        </button>
        <button onClick={() => setEditing(false)} className="inline-flex items-center gap-1 px-2 py-1 text-[11px] text-gray-500 border border-gray-300 hover:bg-white" style={{ borderRadius: 3 }}>
          <X size={12} /> Hủy
        </button>
      </div>
    );
  }

  return (
    <div
      className="group/bai flex items-center gap-2 px-4 py-1.5 border-y"
      style={
        dropped
          ? { backgroundColor: "#f1f5f9", borderColor: "#cbd5e1" }
          : { backgroundColor: "#eef2ff", borderColor: "#c7d2fe" }
      }
    >
      <button
        onClick={onToggleCollapse}
        className={dropped ? "text-slate-400 hover:text-slate-600" : "text-indigo-500 hover:text-indigo-700"}
        title={collapsed ? "Mở rộng bài" : "Thu gọn (xem trước nội dung chunk)"}
      >
        {collapsed ? <ChevronRight size={15} /> : <ChevronDown size={15} />}
      </button>
      <span
        className={`text-xs font-bold ${dropped ? "text-slate-500" : "text-indigo-900"}`}
        title={dropped ? "Cụm này không thành chunk — block vẫn còn, chỉ không đưa vào RAG" : title}
      >
        {dropped && <Ban size={11} className="inline mr-1 -mt-px" />}
        {title}
      </span>
      {label && source === "manual" && (
        <span className="text-[11px] text-gray-600 truncate max-w-[35%]" title={label}>· {label}</span>
      )}
      {section && !dropped && <span className="text-[11px] text-gray-500">· {section}</span>}
      {source === "auto" && !dropped && (
        <span className="text-[9px] font-bold text-white px-1 py-px" style={{ backgroundColor: "#a5b4fc", borderRadius: 2 }} title="Ranh giới do máy gợi ý — kiểm tra lại">
          AUTO
        </span>
      )}
      {collapsed && <span className="text-[11px] text-gray-400">~{wordTotal} từ</span>}
      <div className="ml-auto flex items-center gap-1 opacity-0 group-hover/bai:opacity-100 transition-opacity">
        {!disabled && (
          <>
            {dropped ? (
              <button onClick={onToggleDrop} title="Khôi phục cụm này thành chunk" className="inline-flex items-center gap-1 px-1.5 py-0.5 text-[11px] font-medium border border-gray-300 text-gray-600 hover:bg-white" style={{ borderRadius: 3 }}>
                <Undo2 size={11} /> Khôi phục
              </button>
            ) : (
              <>
                <button onClick={openEdit} title="Đổi nhãn / phần" className="inline-flex items-center gap-1 px-1.5 py-0.5 text-[11px] font-medium border border-gray-300 text-gray-600 hover:bg-white" style={{ borderRadius: 3 }}>
                  <Pencil size={11} /> Sửa
                </button>
                <button onClick={onToggleDrop} title="Bỏ cụm này khỏi RAG (không thành chunk; block vẫn giữ nguyên)" className="inline-flex items-center gap-1 px-1.5 py-0.5 text-[11px] font-medium border border-gray-300 text-gray-600 hover:bg-white" style={{ borderRadius: 3 }}>
                  <Ban size={11} /> Bỏ chunk
                </button>
              </>
            )}
            <button onClick={onMerge} title="Gộp bài này vào bài phía trên (xoá ranh giới)" className="inline-flex items-center gap-1 px-1.5 py-0.5 text-[11px] font-medium border border-gray-300 text-gray-600 hover:bg-white" style={{ borderRadius: 3 }}>
              <CornerLeftUp size={11} /> Gộp lên
            </button>
          </>
        )}
      </div>
    </div>
  );
}

/** Xem trước nội dung chunk (bài đã thu gọn): nối text hiệu lực các item theo thứ tự đọc. */
function ChunkPreview({ texts, dropped }: { texts: string[]; dropped: boolean }) {
  const parts = texts.filter((t) => t.trim());
  return (
    <div
      className={`px-4 py-2.5 bg-white border-b border-gray-100${dropped ? " opacity-50" : ""}`}
      style={{ borderLeft: `3px solid ${dropped ? DROP_RAIL : BAI_RAIL}` }}
    >
      <p className="text-[10px] text-gray-400 uppercase tracking-wide mb-1">
        {dropped ? "Nội dung bị bỏ" : "Nội dung chunk"}
      </p>
      <div className="text-sm text-gray-700 leading-relaxed">
        {parts.length === 0 ? (
          <span className="text-gray-400 italic">(trống)</span>
        ) : (
          parts.map((t, i) => <RichText key={i} text={t} />)
        )}
      </div>
    </div>
  );
}

/** Block admin thêm thủ công (MinerU sót) — không có ô trên ảnh; render heading/đoạn + nút Sửa/Xóa. */
function InsertedCard({
  insert,
  disabled,
  onEdit,
  onDelete,
}: {
  insert: OcrInsert;
  disabled: boolean;
  onEdit: (insert: OcrInsert) => void;
  onDelete: (id: string) => void;
}) {
  const header = insert.text_level != null; // level 1 hoặc 2 đều coi là Header
  const levelLabel = header ? "Tiêu đề" : "Text";

  return (
    <div
      className="group/card border-b border-gray-100 px-4 py-2.5"
      style={{ backgroundColor: "#f0f9ff", borderLeft: "3px solid #38bdf8" }}
    >
      <div className="flex items-center gap-2 mb-1 min-h-[22px]">
        <span
          className="inline-flex items-center gap-1 px-1.5 py-px text-[10px] font-semibold uppercase tracking-wide text-white"
          style={{ backgroundColor: "#0ea5e9", borderRadius: 2 }}
        >
          <Plus size={10} /> Thêm thủ công
        </span>
        <span className="text-[11px] text-gray-400">{levelLabel}</span>
        <div className="ml-auto flex items-center gap-1 opacity-0 group-hover/card:opacity-100 transition-opacity">
          <button
            onClick={() => onEdit(insert)}
            disabled={disabled}
            title="Sửa block chèn"
            className="flex items-center gap-1 px-1.5 py-0.5 text-[11px] font-medium border border-gray-300 text-gray-600 hover:bg-gray-50 disabled:opacity-40"
            style={{ borderRadius: 3 }}
          >
            <Pencil size={12} /> Sửa
          </button>
          <button
            onClick={() => onDelete(insert.id)}
            disabled={disabled}
            title="Xóa block chèn"
            className="flex items-center gap-1 px-1.5 py-0.5 text-[11px] font-medium border border-gray-300 text-gray-600 hover:bg-red-50 hover:text-red-600 disabled:opacity-40"
            style={{ borderRadius: 3 }}
          >
            <Trash2 size={12} /> Xóa
          </button>
        </div>
      </div>
      <div className={header ? "text-base font-bold text-gray-900" : "text-sm text-gray-700 leading-relaxed"}>
        <RichText text={insert.text} />
      </div>
    </div>
  );
}
