// Trang duyệt block OCR full-screen (/admin/review/<id>) — phong cách mineru.net:
// trái = ảnh trang + box overlay, phải = Markdown/JSON; hover sync 2 CHIỀU (chỉ tab Markdown).
// Verdict AUTO-SAVE từng thao tác (PUT 1 item, optimistic + revert khi lỗi); optimistic lock bằng
// blocks_hash — 409 (doc vừa re-OCR) → banner + khoá control, admin tải lại trang.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeft, CheckCircle2, Loader2, AlertTriangle, RotateCw, Undo2 } from "lucide-react";
import { Toaster, toast } from "sonner";
import {
  ApiError,
  ocrApi,
  type OcrBaiBoundary,
  type OcrBlock,
  type OcrEditResult,
  type OcrInsert,
  type OcrReason,
  type OcrReviewData,
  type OcrReviewRow,
  type OcrSignoff,
  type OverrideTextLevel,
} from "../../lib/api";
import {
  ResizableHandle,
  ResizablePanel,
  ResizablePanelGroup,
} from "../../app/components/ui/resizable";
import { anchorKey, EDU_BLUE, type BaiAnchor, type LocalReview } from "./meta";
import { blockText } from "./blockText";
import { BlobCacheProvider, useBlobCacheRoot } from "./useAuthedImage";
import { useSyncScroll } from "./useSyncScroll";
import { PagePane } from "./PagePane";
import { BlockPane } from "./BlockPane";
import { ReplaceDialog } from "./ReplaceDialog";
import { InsertDialog } from "./InsertDialog";

const FONT = "'Inter', 'Segoe UI', system-ui, sans-serif";

// Cờ "cuộn đồng bộ 2 pane" — nhớ theo MÁY (như cờ intro ở App.tsx), mặc định BẬT: vắng khoá = bật.
const SYNC_SCROLL_KEY = "ocr-review:sync-scroll";
// Hằng số dùng chung lúc chưa tải xong: `?? []` viết thẳng sẽ sinh mảng mới mỗi lần render, kéo
// theo useSyncScroll gỡ/gắn lại listener liên tục.
const NO_BLOCKS: OcrBlock[] = [];

export default function OcrReviewPage({ documentId }: { documentId: string }) {
  const [data, setData] = useState<OcrReviewData | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  // Quyết định duyệt: local = row non-stale + thao tác mới; stale giữ riêng làm badge tham khảo.
  const [localReviews, setLocalReviews] = useState<Map<number, LocalReview>>(new Map());
  const [staleReviews, setStaleReviews] = useState<Map<number, OcrReviewRow>>(new Map());
  const [inserts, setInserts] = useState<OcrInsert[]>([]);  // block chèn thủ công (chỉ giữ non-stale)
  const [bai, setBai] = useState<OcrBaiBoundary[]>([]);     // ranh giới bài (working set)
  const baiPersistedRef = useRef(false);                    // working set đã ghi DB chưa (auto gợi ý = chưa)
  const [signoff, setSignoff] = useState<OcrSignoff | null>(null);
  const [savingIdx, setSavingIdx] = useState<Set<number>>(new Set());
  const [signoffBusy, setSignoffBusy] = useState(false);
  const [staleConflict, setStaleConflict] = useState(false);
  // Số lượt ghi chưa về. Còn lượt nào thì khoá nút "Xác nhận duyệt xong": mọi lần sửa đều huỷ chữ ký
  // (routes/ocr.py), nên một lượt lưu về SAU cú xác nhận sẽ huỷ luôn xác nhận vừa bấm.
  const [pendingWrites, setPendingWrites] = useState(0);

  const [hoveredIndex, setHoveredIndex] = useState<number | null>(null);
  const [rightTab, setRightTab] = useState<"md" | "json">("md");
  const [editing, setEditing] = useState<{ index: number } | null>(null);
  // Dialog thêm/sửa block chèn: insert=undefined → thêm mới sau afterIndex; có insert → sửa.
  const [inserting, setInserting] = useState<{ afterIndex: number; insert?: OcrInsert } | null>(null);

  // Hover sync: nguồn hover + mốc chặn (pane vừa bị cuộn tự động bỏ qua mouseenter ~400ms
  // để không ping-pong: cuộn pane kia → chuột "đè" lên phần tử khác → lại cuộn ngược...).
  const hoverSourceRef = useRef<"page" | "cards">("page");
  const suppressRef = useRef<{ page: number; cards: number }>({ page: 0, cards: 0 });
  const boxRefs = useRef<Map<number, HTMLDivElement>>(new Map());
  const cardRefs = useRef<Map<number, HTMLDivElement>>(new Map());

  // Cuộn đồng bộ: vùng cuộn của 2 pane + khung từng trang bên trái. Dùng chung `suppressRef` với
  // hover sync — cùng một ý nghĩa "pane này vừa bị code cuộn, bỏ qua sự kiện của nó".
  const pageScrollRef = useRef<HTMLDivElement | null>(null);
  const cardScrollRef = useRef<HTMLDivElement | null>(null);
  const pageRefs = useRef<Map<number, HTMLDivElement>>(new Map());
  const [syncScroll, setSyncScroll] = useState(() => localStorage.getItem(SYNC_SCROLL_KEY) !== "0");

  // Block chưa có quyết định duyệt mà chunker bỏ theo MẶC ĐỊNH nhãn (server tính bằng
  // app/blocks.py::is_rac). Chỉ đọc, chụp lúc mở trang: nó chỉ đổi khi có row duyệt mới, mà lúc đó
  // `localReviews` đã đè lên rồi (row luôn thắng mặc định — xem meta.ts::effectiveVerdict).
  const defaultRemoved = useMemo(
    () => new Set(data?.default_removed_blocks ?? []),
    [data],
  );

  const blobCache = useBlobCacheRoot();

  useEffect(() => {
    let alive = true;
    ocrApi.review(documentId).then(
      (res) => {
        if (!alive) return;
        setData(res);
        setSignoff(res.signoff);
        const local = new Map<number, LocalReview>();
        const stale = new Map<number, OcrReviewRow>();
        for (const r of res.reviews) {
          if (r.stale) stale.set(r.block_index, r);
          else
            local.set(r.block_index, {
              verdict: r.verdict,
              reason: r.reason,
              replacement_text: r.replacement_text,
              override_text_level: r.override_text_level,
            });
        }
        setLocalReviews(local);
        setStaleReviews(stale);
        setInserts(res.inserts.filter((i) => !i.stale));
        // Ranh giới bài: có bản ĐÃ LƯU non-stale → dùng (đã persist); chưa có → dùng gợi ý auto (chưa persist).
        const savedBai = res.boundaries.filter((b) => !b.stale);
        setBai(savedBai.length > 0 ? savedBai : res.bai_suggestions);
        baiPersistedRef.current = savedBai.length > 0;
      },
      (err: unknown) => {
        if (alive) setLoadError(err instanceof Error ? err.message : "Không tải được dữ liệu duyệt");
      },
    );
    return () => {
      alive = false;
    };
  }, [documentId]);

  const registerBox = useCallback((index: number, el: HTMLDivElement | null) => {
    if (el) boxRefs.current.set(index, el);
    else boxRefs.current.delete(index);
  }, []);
  const registerCard = useCallback((index: number, el: HTMLDivElement | null) => {
    if (el) cardRefs.current.set(index, el);
    else cardRefs.current.delete(index);
  }, []);
  const registerPage = useCallback((pageIdx: number, el: HTMLDivElement | null) => {
    if (el) pageRefs.current.set(pageIdx, el);
    else pageRefs.current.delete(pageIdx);
  }, []);

  const toggleSyncScroll = useCallback(() => {
    setSyncScroll((on) => {
      localStorage.setItem(SYNC_SCROLL_KEY, on ? "0" : "1");
      return !on;
    });
  }, []);

  useSyncScroll({
    // Tab JSON không có thẻ nào để neo → tắt hẳn, giống hover sync.
    enabled: syncScroll && rightTab === "md",
    blocks: data?.blocks ?? NO_BLOCKS,
    pageScrollRef,
    cardScrollRef,
    pageEls: pageRefs,
    cardEls: cardRefs,
    suppressRef,
  });

  const makeHoverHandler = (source: "page" | "cards") =>
    (index: number | null) => {
      if (index !== null && Date.now() < suppressRef.current[source]) return;
      hoverSourceRef.current = source;
      setHoveredIndex(index);
    };
  const onHoverFromPage = useCallback(makeHoverHandler("page"), []);
  const onHoverFromCards = useCallback(makeHoverHandler("cards"), []);

  // Cuộn pane ĐỐI DIỆN tới phần tử đang hover (pane nguồn giữ nguyên).
  useEffect(() => {
    if (hoveredIndex == null) return;
    const source = hoverSourceRef.current;
    const target =
      source === "page" ? cardRefs.current.get(hoveredIndex) : boxRefs.current.get(hoveredIndex);
    if (!target) return; // block không bbox / tab JSON đang mở → không có gì để cuộn
    suppressRef.current[source === "page" ? "cards" : "page"] = Date.now() + 400;
    target.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [hoveredIndex]);

  // ── Lượt ghi: đếm lượt đang chạy + báo khi lượt ghi vừa huỷ xác nhận ─────────
  const trackWrite = useCallback(async <T,>(write: Promise<T>): Promise<T> => {
    setPendingWrites((n) => n + 1);
    try {
      return await write;
    } finally {
      setPendingWrites((n) => n - 1);
    }
  }, []);

  // Sửa khi đang "Đã xác nhận" ⇒ server huỷ xác nhận. Chatbot vẫn dùng bản xác nhận trước cho tới khi
  // bấm xác nhận lại, nên phải nói rõ bước còn thiếu chứ không chỉ lặng lẽ đổi header.
  const onEditSaved = useCallback((res: OcrEditResult) => {
    if (!res.signoff_voided) return;
    setSignoff(null);
    toast.info("Đã huỷ xác nhận vì có chỉnh sửa. Bấm Xác nhận duyệt xong để cập nhật chatbot.");
  }, []);

  // ── Auto-save quyết định (merge patch lên review hiện tại) ───────────────────
  // Hợp nhất để đổi loại KHÔNG xoá mất verdict remove/replace và ngược lại. Rỗng hoàn toàn
  // (giữ + không lý do/replace/override) → xoá row (gửi verdict=null cho server).
  const saveReview = useCallback(
    async (index: number, patch: Partial<LocalReview>) => {
      if (!data || staleConflict) return;
      const prev = localReviews.get(index);
      const merged: LocalReview = {
        verdict: patch.verdict ?? prev?.verdict ?? "keep",
        reason: patch.reason !== undefined ? patch.reason : prev?.reason ?? null,
        replacement_text:
          patch.replacement_text !== undefined ? patch.replacement_text : prev?.replacement_text ?? null,
        override_text_level:
          patch.override_text_level !== undefined ? patch.override_text_level : prev?.override_text_level ?? null,
      };
      const empty =
        merged.verdict === "keep" &&
        !merged.reason &&
        !merged.replacement_text &&
        merged.override_text_level == null &&
        // …TRỪ block mặc định bị bỏ theo nhãn: 'keep' ở đó KHÔNG rỗng, nó là quyết định "MinerU gán
        // nhãn nhầm, giữ block này lại". Xoá row là rơi về mặc định ⇒ bấm "Giữ" xong, F5 phát là
        // block tối lại. Backend giữ đúng ngoại lệ này (routes/ocr.py::put_reviews).
        !defaultRemoved.has(index);

      setLocalReviews((m) => {
        const next = new Map(m);
        if (empty) next.delete(index);
        else next.set(index, merged);
        return next;
      });
      setSavingIdx((s) => new Set(s).add(index));
      try {
        const res = await trackWrite(
          ocrApi.saveReview(documentId, data.blocks_hash, {
            block_index: index,
            verdict: empty ? null : merged.verdict,
            reason: merged.reason ?? null,
            replacement_text: merged.replacement_text ?? null,
            override_text_level: merged.override_text_level ?? null,
          }),
        );
        onEditSaved(res);
      } catch (err) {
        setLocalReviews((m) => {
          const next = new Map(m);
          if (prev) next.set(index, prev);
          else next.delete(index);
          return next;
        });
        if (err instanceof ApiError && err.status === 409) {
          setStaleConflict(true);
          toast.error(err.message);
        } else {
          toast.error(err instanceof Error ? err.message : "Lưu quyết định thất bại");
        }
      } finally {
        setSavingIdx((s) => {
          const next = new Set(s);
          next.delete(index);
          return next;
        });
      }
    },
    [data, defaultRemoved, documentId, localReviews, onEditSaved, staleConflict, trackWrite],
  );

  const onVerdict = useCallback(
    (index: number, verdict: "remove" | null, reason?: OcrReason) => {
      if (verdict === null) {
        // "Giữ" = hủy Bỏ (đối nghịch của "Bỏ"), KHÔNG reset về bản MinerU gốc: nếu block từng
        // được sửa thì trở lại trạng thái 'replace' (bảo toàn replacement_text — merge tự giữ);
        // chưa từng sửa thì về 'keep' (row rỗng → xoá).
        const prev = localReviews.get(index);
        if (prev?.replacement_text) void saveReview(index, { verdict: "replace", reason: null });
        else void saveReview(index, { verdict: "keep", reason: null, replacement_text: null });
      } else {
        void saveReview(index, { verdict: "remove", reason: reason ?? null });
      }
    },
    [saveReview, localReviews],
  );

  // Đổi loại Text/H1/H2: override=null → bỏ override (về loại gốc của block).
  const onSetLevel = useCallback(
    (index: number, override: OverrideTextLevel | null) => {
      void saveReview(index, { override_text_level: override });
    },
    [saveReview],
  );

  // ── Block chèn thủ công (MinerU sót) ─────────────────────────────────────────
  const submitInsert = async (afterIndex: number, insert: OcrInsert | undefined, text: string, textLevel: 1 | 2 | null) => {
    if (!data || staleConflict) return;
    try {
      if (insert) {
        const { signoff_voided, ...updated } = await trackWrite(
          ocrApi.updateInsert(documentId, insert.id, { text, text_level: textLevel }),
        );
        setInserts((arr) => arr.map((i) => (i.id === insert.id ? updated : i)));
        onEditSaved({ signoff_voided });
      } else {
        const { signoff_voided, ...created } = await trackWrite(
          ocrApi.addInsert(documentId, {
            blocks_hash: data.blocks_hash,
            after_block_index: afterIndex,
            text,
            text_level: textLevel,
          }),
        );
        setInserts((arr) => [...arr, created]);
        toast.success("Đã thêm block");
        onEditSaved({ signoff_voided });
      }
      setInserting(null);
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setStaleConflict(true);
        setInserting(null);
      }
      toast.error(err instanceof Error ? err.message : "Lưu block chèn thất bại");
    }
  };

  const deleteInsert = async (id: string) => {
    const prev = inserts;
    const prevBai = bai;
    setInserts((arr) => arr.filter((i) => i.id !== id)); // optimistic
    // Ranh giới bài neo vào block chèn này cũng biến (DB đã ON DELETE CASCADE) → dọn khỏi working set
    // để lần saveBai sau không gửi neo mồ côi (bị 422).
    setBai((arr) => arr.filter((b) => b.insert_id !== id));
    try {
      onEditSaved(await trackWrite(ocrApi.deleteInsert(documentId, id)));
    } catch (err) {
      setInserts(prev);
      setBai(prevBai);
      toast.error(err instanceof Error ? err.message : "Xoá block chèn thất bại");
    }
  };

  // ── Ranh giới bài (segmentation) ─────────────────────────────────────────────
  // Mọi thao tác tách/gộp/sửa → ghi ĐÈ TOÀN BỘ tập ranh giới (bulk PUT, optimistic + revert khi lỗi).
  const persistBai = useCallback(
    async (next: OcrBaiBoundary[]) => {
      if (!data || staleConflict) return;
      const prev = bai;
      const prevPersisted = baiPersistedRef.current;
      setBai(next);
      baiPersistedRef.current = true;
      try {
        onEditSaved(await trackWrite(ocrApi.saveBai(documentId, data.blocks_hash, next)));
      } catch (err) {
        setBai(prev);
        baiPersistedRef.current = prevPersisted;
        if (err instanceof ApiError && err.status === 409) {
          setStaleConflict(true);
          toast.error(err.message);
        } else {
          toast.error(err instanceof Error ? err.message : "Lưu phân bài thất bại");
        }
      }
    },
    [data, documentId, bai, onEditSaved, staleConflict, trackWrite],
  );

  // Tách bài mới TẠI item (section kế thừa từ bài phía trên, do BlockPane tính rồi truyền vào).
  const onSplitBai = useCallback(
    (anchor: BaiAnchor, section: string | null) => {
      const key = anchorKey(anchor);
      if (bai.some((b) => anchorKey(b) === key)) return;
      void persistBai([
        ...bai,
        { ...anchor, label: null, section, source: "manual", dropped: false, continuation: false },
      ]);
    },
    [bai, persistBai],
  );
  // Gộp lên: xoá ranh giới tại item → bài này nhập vào bài phía trên.
  const onMergeBai = useCallback(
    (anchor: BaiAnchor) => void persistBai(bai.filter((b) => anchorKey(b) !== anchorKey(anchor))),
    [bai, persistBai],
  );
  // Sửa nhãn/section một ranh giới → chốt tay (source='manual', mất chip ᴬᵁᵀᴼ).
  const onEditBai = useCallback(
    (anchor: BaiAnchor, patch: { label?: string | null; section?: string | null }) => {
      const key = anchorKey(anchor);
      void persistBai(bai.map((b) => (anchorKey(b) === key ? { ...b, ...patch, source: "manual" } : b)));
    },
    [bai, persistBai],
  );
  // Bỏ / khôi phục một cụm: cụm bị bỏ vẫn là ranh giới (để không dính vào bài phía trên), chỉ mang
  // cờ dropped nên scripts/chunk_documents.py không ghi nó thành chunk.
  const onToggleDropBai = useCallback(
    (anchor: BaiAnchor) => {
      const key = anchorKey(anchor);
      void persistBai(
        bai.map((b) => (anchorKey(b) === key ? { ...b, dropped: !b.dropped, source: "manual" } : b)),
      );
    },
    [bai, persistBai],
  );

  // Gợi ý cụm rác cuối tài liệu mà working set chưa có. Tài liệu đã phân bài từ trước có boundaries
  // lưu sẵn → useEffect ở trên bỏ qua bai_suggestions, nên không có banner này admin sẽ không bao giờ
  // thấy gợi ý. KHÔNG dùng "Gợi ý lại" thay thế: nút đó ghi đè cả nhãn admin đã sửa tay.
  const dropSuggestion = useMemo(
    () =>
      data?.bai_suggestions.find(
        (s) => s.dropped && !bai.some((b) => anchorKey(b) === anchorKey(s)),
      ) ?? null,
    [data, bai],
  );
  const onApplyDropSuggestion = useCallback(() => {
    if (!dropSuggestion) return;
    void persistBai([...bai, { ...dropSuggestion, source: "manual" }]);
  }, [bai, dropSuggestion, persistBai]);
  // Gợi ý lại: HỎI LẠI SERVER rồi mới ghi đè. Gợi ý được tính từ TEXT HIỆU LỰC (block gốc ⊕ sửa/bỏ
  // ⊕ block chèn), mà `data` chỉ là ảnh chụp lúc MỞ TRANG — dùng thẳng data.bai_suggestions sẽ phát
  // lại phân bài cũ và nuốt mọi chỉnh sửa trong phiên.
  // Không dò được mốc nào → giữ nguyên phân bài hiện tại, KHÔNG xoá trắng.
  const onReSuggestBai = useCallback(async () => {
    if (!data || staleConflict) return;
    try {
      const fresh = await ocrApi.review(documentId);
      setData(fresh);
      if (fresh.bai_suggestions.length === 0) {
        toast.error("Không dò được mốc bài nào (Câu/Bài 1 hoặc Câu/Bài I) — giữ nguyên phân bài hiện tại");
        return;
      }
      await persistBai(fresh.bai_suggestions);
      // Gợi ý có thể kèm 1 ranh giới `dropped` (cụm rác cuối) — không tính vào số bài.
      const nBai = fresh.bai_suggestions.filter((b) => !b.dropped).length;
      const nDrop = fresh.bai_suggestions.length - nBai;
      toast.success(`Đã phân lại ${nBai} bài${nDrop > 0 ? " + 1 cụm bỏ ở cuối" : ""}`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Không lấy được gợi ý mới");
    }
  }, [data, documentId, persistBai, staleConflict]);

  // ── Sign-off ───────────────────────────────────────────────────────────────
  const doSignoff = async () => {
    if (!data || staleConflict) return;
    setSignoffBusy(true);
    try {
      // Chốt phân bài admin đang thấy (nếu mới là gợi ý auto chưa lưu) TRƯỚC khi sign-off. Lượt ghi này
      // có thể huỷ một xác nhận cũ, nhưng ngay dưới là xác nhận lại nên không báo gì.
      if (!baiPersistedRef.current) {
        await ocrApi.saveBai(documentId, data.blocks_hash, bai);
        baiPersistedRef.current = true;
      }
      const res = await ocrApi.signoff(documentId, data.blocks_hash);
      setSignoff({ reviewed_at: res.reviewed_at, stale: false });
      toast.success("Đã xác nhận duyệt xong tài liệu này");
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) setStaleConflict(true);
      toast.error(err instanceof Error ? err.message : "Xác nhận thất bại");
    } finally {
      setSignoffBusy(false);
    }
  };
  const undoSignoff = async () => {
    setSignoffBusy(true);
    try {
      await ocrApi.removeSignoff(documentId);
      setSignoff(null);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Hủy xác nhận thất bại");
    } finally {
      setSignoffBusy(false);
    }
  };

  // ── Render ─────────────────────────────────────────────────────────────────
  if (loadError) {
    return (
      <CenterShell>
        <AlertTriangle size={26} style={{ color: "#d97706" }} />
        <p className="text-sm text-gray-600 mt-3 max-w-md text-center">{loadError}</p>
        <a href="/admin?tab=ocr" className="mt-5 px-4 py-2 text-sm font-medium text-white" style={{ backgroundColor: EDU_BLUE }}>
          ← Về danh sách
        </a>
      </CenterShell>
    );
  }
  if (!data) {
    return (
      <CenterShell>
        <Loader2 size={26} className="animate-spin" style={{ color: EDU_BLUE }} />
        <p className="text-sm text-gray-500 mt-3">Đang tải dữ liệu duyệt…</p>
      </CenterShell>
    );
  }

  const fileLabel = data.image_path?.split("/").pop() ?? documentId;

  return (
    <BlobCacheProvider value={blobCache}>
      <div className="h-screen flex flex-col bg-gray-50" style={{ fontFamily: FONT }}>
        <Toaster theme="light" position="bottom-right" richColors />

        {/* Header */}
        <header className="bg-white border-b border-gray-200 px-4 flex items-center gap-4 flex-shrink-0" style={{ height: 52 }}>
          <a
            href="/admin?tab=ocr"
            className="flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-800 transition-colors flex-shrink-0"
          >
            <ArrowLeft size={15} /> Danh sách
          </a>
          <div className="h-5 w-px bg-gray-200 flex-shrink-0" />
          <span className="text-sm font-bold text-gray-800 truncate" title={data.image_path}>
            {fileLabel}
          </span>
          <span className="text-xs text-gray-400 flex-shrink-0">
            {data.page_count} trang · Đã đánh dấu {localReviews.size}/{data.blocks.length} block
          </span>

          <div className="ml-auto flex items-center gap-2 flex-shrink-0">
            {signoff && !signoff.stale ? (
              <>
                <span
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 text-xs font-medium"
                  style={{ color: "#16a34a", backgroundColor: "#dcfce7", borderRadius: 3 }}
                >
                  <CheckCircle2 size={13} />
                  Đã xác nhận · {new Date(signoff.reviewed_at).toLocaleDateString("vi-VN")}
                </span>
                <button
                  onClick={undoSignoff}
                  disabled={signoffBusy || staleConflict}
                  className="flex items-center gap-1 px-2.5 py-1 text-xs text-gray-500 border border-gray-300 hover:bg-gray-50 disabled:opacity-40"
                  style={{ borderRadius: 3 }}
                >
                  <Undo2 size={12} /> Hủy xác nhận
                </button>
              </>
            ) : (
              <>
                {signoff?.stale && (
                  <span
                    className="inline-flex items-center gap-1 px-2 py-1 text-xs font-medium"
                    style={{ color: "#b45309", backgroundColor: "#fef3c7", borderRadius: 3 }}
                    title="Xác nhận cũ gắn với bản blocks trước khi re-OCR — duyệt lại rồi xác nhận mới"
                  >
                    <AlertTriangle size={12} /> Xác nhận trên bản cũ
                  </span>
                )}
                <button
                  onClick={doSignoff}
                  disabled={signoffBusy || staleConflict || pendingWrites > 0}
                  className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-white disabled:opacity-40"
                  style={{ backgroundColor: EDU_BLUE, borderRadius: 3 }}
                  title={pendingWrites > 0 ? "Đang lưu chỉnh sửa — chờ lưu xong rồi xác nhận" : undefined}
                >
                  {signoffBusy ? <Loader2 size={12} className="animate-spin" /> : <CheckCircle2 size={13} />}
                  Xác nhận duyệt xong
                </button>
              </>
            )}
          </div>
        </header>

        {/* Banner 409: doc vừa re-OCR trong lúc đang duyệt */}
        {staleConflict && (
          <div
            className="flex items-center gap-2 px-4 py-2 text-sm flex-shrink-0"
            style={{ backgroundColor: "#fef2f2", color: "#b91c1c", borderBottom: "1px solid #fecaca" }}
          >
            <AlertTriangle size={15} className="flex-shrink-0" />
            Tài liệu đã được OCR lại trong lúc bạn duyệt — dữ liệu trên màn hình đã cũ.
            <button
              onClick={() => window.location.reload()}
              className="ml-auto flex items-center gap-1.5 px-3 py-1 text-xs font-medium text-white flex-shrink-0"
              style={{ backgroundColor: "#dc2626", borderRadius: 3 }}
            >
              <RotateCw size={12} /> Tải lại trang
            </button>
          </div>
        )}

        {/* 2 pane resize được */}
        <div className="flex-1 min-h-0">
          <ResizablePanelGroup direction="horizontal">
            <ResizablePanel defaultSize={55} minSize={30}>
              <PagePane
                documentId={documentId}
                pageCount={data.page_count}
                blocks={data.blocks}
                localReviews={localReviews}
                defaultRemoved={defaultRemoved}
                hoveredIndex={hoveredIndex}
                onHover={onHoverFromPage}
                registerBox={registerBox}
                scrollRef={pageScrollRef}
                registerPage={registerPage}
              />
            </ResizablePanel>
            <ResizableHandle withHandle />
            <ResizablePanel defaultSize={45} minSize={25}>
              {/* relative → mốc định vị cho dialog Thêm/Sửa (scrim chỉ phủ pane này, pane ảnh trái vẫn cuộn được). */}
              <div className="relative h-full">
                <BlockPane
                  documentId={documentId}
                  blocks={data.blocks}
                  localReviews={localReviews}
                  defaultRemoved={defaultRemoved}
                  staleReviews={staleReviews}
                  inserts={inserts}
                  bai={bai}
                  savingIdx={savingIdx}
                  disabled={staleConflict}
                  hoveredIndex={hoveredIndex}
                  tab={rightTab}
                  onTabChange={setRightTab}
                  onHover={onHoverFromCards}
                  registerCard={registerCard}
                  onVerdict={onVerdict}
                  onSetLevel={onSetLevel}
                  onEdit={(index) => setEditing({ index })}
                  onAddInsert={(afterIndex) => setInserting({ afterIndex })}
                  onEditInsert={(insert) => setInserting({ afterIndex: insert.after_block_index, insert })}
                  onDeleteInsert={deleteInsert}
                  onSplitBai={onSplitBai}
                  onMergeBai={onMergeBai}
                  onEditBai={onEditBai}
                  onToggleDropBai={onToggleDropBai}
                  onReSuggestBai={onReSuggestBai}
                  dropSuggestion={dropSuggestion}
                  onApplyDropSuggestion={onApplyDropSuggestion}
                  scrollRef={cardScrollRef}
                  syncScroll={syncScroll}
                  onToggleSyncScroll={toggleSyncScroll}
                />

                {editing && (
                  <ReplaceDialog
                    block={data.blocks[editing.index]}
                    index={editing.index}
                    initial={localReviews.get(editing.index)?.replacement_text ?? blockText(data.blocks[editing.index])}
                    onClose={() => setEditing(null)}
                    onSave={(text) => {
                      setEditing(null);
                      void saveReview(editing.index, { verdict: "replace", replacement_text: text });
                    }}
                  />
                )}

                {inserting && (
                  <InsertDialog
                    afterIndex={inserting.afterIndex}
                    insert={inserting.insert}
                    onClose={() => setInserting(null)}
                    onSave={(text, textLevel) => submitInsert(inserting.afterIndex, inserting.insert, text, textLevel)}
                  />
                )}
              </div>
            </ResizablePanel>
          </ResizablePanelGroup>
        </div>
      </div>
    </BlobCacheProvider>
  );
}

function CenterShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-gray-50 flex flex-col items-center justify-center p-4" style={{ fontFamily: FONT }}>
      {children}
    </div>
  );
}
