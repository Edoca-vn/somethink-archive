// Trang hỏi đáp AI (/chat) — F2a dựng khung, F2b mở cửa.
//
// F2b thêm: thanh bên hội thoại + mở lại cuộc cũ (`?c=`) + xoá + 👍/👎 + đường cho khách chưa đăng
// nhập. Từ đợt này `/chat` CÓ link ở header (app/App.tsx) — trước đó cố ý chưa gắn, vì người lạ đi
// vào lúc chưa xem lại được cuộc cũ sẽ tưởng hỏi xong là mất.
//
// Hợp đồng NDJSON: xem `ChatStreamEvent` trong lib/api.ts và `routes/chat.py::gen()`.
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import {
  ArrowLeft, ArrowUp, Check, FileText, Loader2, LogIn, Menu, Mic, Paperclip, Square, SquarePen, X,
} from "lucide-react";
import {
  ApiError,
  CONVERSATION_PAGE_SIZE,
  chatStream,
  deleteConversation,
  getConversation,
  layHanMuc,
  listConversations,
  updateConversation,
  type ChatAttachmentSource,
  type ChatConversation,
  type ChatFeedback,
  type ChatHanMuc,
  type ChatSource,
  type ChatThongBaoGanDay,
} from "../lib/api";
import { useAuth } from "../lib/hooks";
import { StudyProfileGate, needsStudyProfile } from "../account/StudyProfileGate";
import { AnswerText } from "./AnswerText";
import { AttachmentBar } from "./AttachmentBar";
import { ChatBubbles } from "./ChatBubbles";
import { ChatSettingsDialog, type SettingsTab } from "./ChatSettingsDialog";
import { ChipBoLoc, TEN_TIEU_CHI } from "./ChipBoLoc";
import { ConversationList, GOI_MAC_DINH } from "./ConversationList";
import { DictationWave } from "./DictationWave";
import { FeedbackButtons } from "./FeedbackButtons";
import { KhungTaiLieu, useManHinhRong, type TieuDiem } from "./KhungTaiLieu";
import { SourceCard } from "./SourceCard";
import { appendOlderPage, mergeFirstPage, pinLocally, unpinLocally } from "./conversationGroups";
import { lichSuGui, luotMoi, tomTatNguon, tuLichSu, type Luot } from "./history";
import { doanCuonToi, gopNguon, panelSources, sourcesAreInline, timMuc, type MucTaiLieu } from "./nguonTaiLieu";
import { loadSidebarOpen, saveSidebarOpen } from "./sidebarPreference";
import { useAttachments } from "./useAttachments";
import { useDictation } from "./useDictation";

const EDU_BLUE = "#0056b3";
const FONT = "'Inter', 'Segoe UI', system-ui, sans-serif";

const GOI_Y = [
  "Đề thi giữa kỳ Giải tích 1 có những dạng bài nào?",
  "Phát biểu quy tắc chuỗi khi tính đạo hàm hàm hợp",
  "Đề cuối kỳ Xác suất thống kê 2023-2024",
  "Cho X ~ B(3; 0.5), tính kỳ vọng và phương sai",
];

// Ô nhập tự giãn theo số dòng tới 8 dòng (8 × 24px leading + 16px đệm dọc), quá nữa thì cuộn bên trong
// ô — để viên thuốc không nuốt mất vùng lượt trên màn thấp.
const COMPOSER_MAX_HEIGHT_PX = 208;

// Khổ 1024–1279px: đủ chỗ cho thanh bên HOẶC khung tài liệu, không đủ cho cả hai — mở cả hai ở 1024px
// thì cột chat chỉ còn ~350px. Ở khổ này mở cái này thì cái kia tự đóng. Dưới 1024px thanh bên là
// ngăn kéo và khung tài liệu là lớp phủ, không tranh chỗ nhau.
const NARROW_DESKTOP = "(min-width: 1024px) and (max-width: 1279.98px)";
const isNarrowDesktop = () => window.matchMedia(NARROW_DESKTOP).matches;

export default function ChatPage() {
  const { user, setAlias, markPasswordSet, saveStudyProfile } = useAuth();
  const [luots, setLuots] = useState<Luot[]>([]);
  const [nhap, setNhap] = useState("");
  const [dangChay, setDangChay] = useState(false);
  // Mic của ô nhập (07/10/2026): chữ nghe được ghi thẳng vào `nhap`, không tự gửi — xem useDictation.
  // Trong lúc nghe ô bị ẩn, viên thuốc chỉ còn sóng + ✕ ✓ (DictationWave).
  const dictation = useDictation(setNhap);

  // Khung tài liệu bên phải. MẶC ĐỊNH ĐÓNG — nó ăn bề ngang của cột chat, mà cột chat là nơi câu trả
  // lời và công thức sống. `tieuDiem` là ô cần cuộn tới; nó phải là object MỚI mỗi lần bấm, kể cả khi
  // bấm lại đúng chip cũ, nếu không lần bấm thứ hai không cuộn và trông như nút chết.
  const [moKhung, setMoKhung] = useState(false);
  const [tieuDiem, setTieuDiem] = useState<TieuDiem | null>(null);

  const [danhSach, setDanhSach] = useState<ChatConversation[]>([]);
  // Nhóm "Đã ghim", server trả kèm trang đầu. Giữ RIÊNG khỏi `danhSach` có chủ ý: con trỏ "Xem thêm" là
  // `luot_cuoi` của cuộc CUỐI trong `danhSach`, trộn một cuộc ghim cũ vào đó là nhảy cóc qua mọi cuộc ở
  // giữa. Cuộc đang ghim vẫn có thể nằm ở cả hai — mọi chỗ sửa một cuộc phải sửa cả hai (`suaTaiCho`).
  const [ghim, setGhim] = useState<ChatConversation[]>([]);
  const [dangTaiDanhSach, setDangTaiDanhSach] = useState(false);
  // Còn cuộc cũ hơn chưa nạp không. Khởi đầu `true` = CHƯA BIẾT; nút "Xem thêm" chỉ hiện khi danh
  // sách đã có ít nhất một cuộc, nên lần nạp đầu mà hỏng thì cũng không hiện một nút lơ lửng. Chỉ
  // một trang nhận về THIẾU mới được kết luận là hết (xem `mergeFirstPage`).
  const [hasMore, setHasMore] = useState(true);
  const [dangTaiCuoc, setDangTaiCuoc] = useState(false);
  const [loiCuoc, setLoiCuoc] = useState<string | null>(null);
  // Hai trạng thái thanh bên KHÁC nhau, có chủ ý:
  //   · `sidebarOpen` — thanh bên đẩy nội dung trên màn ≥1024px. Nhớ lựa chọn cuối trên máy này, lần
  //     đầu vào thì đóng (chốt 28/09/2026). Chỉ LƯU khi người dùng tự bấm ☰ — xem sidebarPreference.
  //   · `moThanhBen` — ngăn kéo phủ lên trên màn hẹp. Đóng sau mỗi lần chọn, không nhớ gì.
  const [sidebarOpen, setSidebarOpen] = useState(() => loadSidebarOpen());
  const [moThanhBen, setMoThanhBen] = useState(false);
  // Hộp "Tài khoản & cài đặt": null = đóng.
  const [settingsTab, setSettingsTab] = useState<SettingsTab | null>(null);
  // Băng 🎉: bấm ✕ thì ẩn tới lần tải trang sau. KHÔNG lưu — luật cũ "mỗi lần tải trang trong cửa sổ
  // 12h lại hiện" giữ nguyên (xem `thongBaoThuong`).
  const [rewardNoticeDismissed, setRewardNoticeDismissed] = useState(false);
  // Hạn mức token còn lại. Nạp MỘT lần lúc vào trang, sau đó chỉ cập nhật từ event `done` — backend
  // gửi kèm con số đã trừ chính lượt vừa xong, nên không cần (và không được) hỏi lại: xem `ChatHanMuc`.
  const [hanMuc, setHanMuc] = useState<ChatHanMuc | null>(null);
  // Thông báo "vừa được cấp thưởng" — CHỈ đọc lúc nạp trang (không có ở event `done`), hiện lại mỗi
  // lần tải trang nếu còn trong cửa sổ 12h, không lưu trạng thái đã xem (xem `layHanMuc`).
  const [thongBaoThuong, setThongBaoThuong] = useState<ChatThongBaoGanDay>(null);

  // Hội thoại đang mở, giữ ở HAI chỗ có chủ ý: ref cho đường gửi (đọc trong hàm async, state ở đó là
  // giá trị cũ của closure), state cho đường render (thanh bên phải tô sáng mục đang mở). Chỉ ghi qua
  // `datConv` để hai bản không bao giờ lệch.
  const convRef = useRef<string | null>(null);
  const [convId, setConvId] = useState<string | null>(null);
  const datConv = (id: string | null) => {
    convRef.current = id;
    setConvId(id);
  };

  // File đính kèm (Plan B) của hội thoại đang mở — xem useAttachments. Gửi file khi chưa có hội thoại thì
  // backend tạo hội thoại, ở đây gắn id và sửa URL đúng như lúc câu hỏi đầu tạo hội thoại (event `filters`).
  const attach = useAttachments({
    convRef,
    convId,
    onConversationCreated: (id) => {
      datConv(id);
      window.history.replaceState({}, "", `/chat?c=${id}`);
    },
  });

  const huy = useRef<AbortController | null>(null);
  const cuoiTrang = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLTextAreaElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  // Cột chat (`<main>`): khung tài liệu đo nó để biết còn được kéo rộng tới đâu.
  const chatRef = useRef<HTMLElement | null>(null);

  // Gom `delta` vào ref rồi mới đẩy vào state theo nhịp khung hình. Đo 07/08/2026: một câu trả lời
  // ~1667 ký tự / 33 dấu $ được stream thành ~100 mẩu; render lại thẳng tay trên mỗi mẩu là vài nghìn
  // lệnh gọi KaTeX. Cùng với cache trong lib/math.tsx, đây là hai thứ giữ cho luồng không giật.
  const dem = useRef("");
  const raf = useRef<number | null>(null);

  const dayChu = () => {
    raf.current = null;
    const them = dem.current;
    dem.current = "";
    if (!them) return;
    setLuots((ls) => ls.map((l, i) => (i === ls.length - 1 ? { ...l, answer: l.answer + them } : l)));
  };

  // 🚨 KHÔNG còn đá khách sang /login (F2a làm vậy). `useAuth` đọc token ĐỒNG BỘ nên `user === null`
  // là kết luận chắc chắn chứ không phải "đang tải" — hiện được trang cho khách xem, chỉ khoá ô nhập.
  // Từ đợt này header có link tới đây, nên người bấm vào phải thấy mình vừa bấm vào cái gì.
  const khach = !user;
  // Đã có ít nhất một lượt. Dùng `luots.length` chứ không phải `convId`: mở lại một cuộc cũ cũng phải
  // tính là có lượt ngay, mà lúc đó chưa hỏi câu nào.
  const coLuot = luots.length > 0;
  // Bố cục đang chat (2a: ô nhập neo đáy, nền xám) hay màn trống (2b: căn giữa, nền trắng) — xem chú
  // thích ở <main>. Đang mở một cuộc cũ (hoặc mở hỏng) cũng tính là đang chat: nếu không, bấm vào một
  // cuộc trong thanh bên sẽ nháy qua màn chào rồi mới nhảy sang hội thoại.
  const anchored = coLuot || dangTaiCuoc || loiCuoc != null;
  // Dáng 1a (người dùng chốt 02/10/2026): màn trống lúc mới vào, khi bên cạnh chưa mở sidebar nào —
  // bong bóng màu phủ cả trang, header trong suốt. Mở sidebar (≥1024px) thì CHỈ bong bóng dịu về bộ 2b;
  // ô nhập viên thuốc viền quay và chip bo tròn giữ nguyên trên toàn màn trống. Dưới 1024px sidebar
  // là ngăn kéo phủ lên nên không tính; khách không có sidebar.
  const wideScreen = useManHinhRong();
  const hero = !anchored && (khach || !wideScreen || !sidebarOpen);

  // Nạp danh sách hội thoại + cuộc đang mở trong URL. Phụ thuộc `user?.sub` chứ không phải `user`:
  // useAuth ghi đè `user` một lần nữa sau khi /auth/me trả bí danh, mà `sub` thì không đổi.
  useEffect(() => {
    if (!user) return;
    let huyBo = false;

    setDangTaiDanhSach(true);
    listConversations()
      .then(({ conversations: ds, pinned }) => {
        if (huyBo) return;
        setDanhSach(ds);
        setGhim(pinned);
        setHasMore(ds.length >= CONVERSATION_PAGE_SIZE);
      })
      .catch(() => { /* thanh bên trống — không đáng làm hỏng trang hỏi đáp */ })
      .finally(() => { if (!huyBo) setDangTaiDanhSach(false); });

    // Hỏng thì để `null` ⇒ tab Mức sử dụng nói "chưa tải được". Thà không biết còn hơn hiện một con
    // số không có nguồn.
    layHanMuc()
      .then(({ thong_bao_gan_day, ...h }) => {
        if (huyBo) return;
        setHanMuc(h);
        setThongBaoThuong(thong_bao_gan_day);
      })
      .catch(() => { /* giữ null */ });

    const c = new URLSearchParams(window.location.search).get("c");
    if (c) moCuoc(c, false);

    return () => { huyBo = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user?.sub]);

  useEffect(() => {
    cuoiTrang.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [luots.length, dangChay]);

  // Ô nhập cao theo nội dung: về "auto" trước để `scrollHeight` co lại được khi xoá bớt dòng, rồi đặt
  // lại theo nội dung, chạm trần thì cuộn trong ô. Layout effect để không nháy một khung hình sai cỡ.
  // Theo `nhap` nên gửi xong (`setNhap("")`) ô tự về một dòng. Mở/đóng thanh bên hay kéo khung tài liệu
  // làm đổi bề ngang mà không đổi `nhap` ⇒ chiều cao chỉ tính lại ở lần gõ kế tiếp — chấp nhận.
  // Theo cả `dictation.listening`: mic ghi chữ vào lúc ô đang ẩn (đo ra 0) ⇒ phải đo lại khi ô hiện ra.
  useLayoutEffect(() => {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, COMPOSER_MAX_HEIGHT_PX)}px`;
    el.style.overflowY = el.scrollHeight > COMPOSER_MAX_HEIGHT_PX ? "auto" : "hidden";
  }, [nhap, dictation.listening]);

  // Nghe xong (✓, ✕ hay trình duyệt tự dừng) thì đưa con trỏ về cuối ô để sửa rồi gửi — trừ điện
  // thoại: focus ở đó bật bàn phím che nửa màn hình. Gửi giữa lúc nghe thì ô đang khoá, focus trượt.
  const wasListening = useRef(false);
  useEffect(() => {
    const el = inputRef.current;
    if (wasListening.current && !dictation.listening && el && !window.matchMedia("(pointer: coarse)").matches) {
      el.focus();
      el.setSelectionRange(el.value.length, el.value.length);
    }
    wasListening.current = dictation.listening;
  }, [dictation.listening]);

  // Esc lúc đang nghe = ✕.
  const { listening: dictating, discard: discardDictation } = dictation;
  useEffect(() => {
    if (!dictating) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") discardDictation();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [dictating, discardDictation]);

  // Dọn khung hình còn treo khi rời trang.
  useEffect(() => () => {
    if (raf.current != null) cancelAnimationFrame(raf.current);
    huy.current?.abort();
  }, []);

  const sua = (v: Partial<Luot>) =>
    setLuots((ls) => ls.map((l, i) => (i === ls.length - 1 ? { ...l, ...v } : l)));

  async function moCuoc(id: string, doiUrl = true) {
    if (dangChay) return;
    huy.current?.abort();
    attach.cancelQueue();
    setMoThanhBen(false);
    // Khung tài liệu đang chỉ vào tài liệu của cuộc CŨ — để nguyên là trỏ vào một mục sắp biến mất.
    setMoKhung(false);
    setTieuDiem(null);
    setLoiCuoc(null);
    setDangTaiCuoc(true);
    // 🚨 Đặt id NGAY, trước cả khi tải xong: người dùng gõ câu hỏi trong lúc chờ thì lượt đó vẫn phải
    // nối vào ĐÚNG hội thoại này. Không đặt sớm là đẻ ra hội thoại thứ hai cho cùng một mạch.
    datConv(id);
    if (doiUrl) window.history.replaceState({}, "", `/chat?c=${id}`);
    try {
      const turns = await getConversation(id);
      setLuots(turns.map(tuLichSu));
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        window.location.replace(`/login?next=${encodeURIComponent("/chat")}`);
        return;
      }
      setLuots([]);
      setLoiCuoc(
        err instanceof ApiError && err.status === 404
          ? "Không tìm thấy hội thoại này — có thể nó đã bị xoá."
          : "Không mở được hội thoại này.",
      );
    } finally {
      setDangTaiCuoc(false);
    }
  }

  function cuocMoi() {
    if (dangChay) return;
    huy.current?.abort();
    dictation.cancel();
    attach.cancelQueue();
    datConv(null);
    setLuots([]);
    setLoiCuoc(null);
    setMoThanhBen(false);
    setMoKhung(false);
    setTieuDiem(null);
    window.history.replaceState({}, "", "/chat");
  }

  // Nút mic: nghe tiếp SAU chữ đang có trong ô. Dừng/huỷ là ✓ ✕ thế chỗ nút trong lúc nghe.
  const startDictation = () => dictation.start(nhap);

  async function xoaCuoc(id: string) {
    if (!window.confirm("Xoá hội thoại này? Phần token đã dùng vẫn tính vào hạn mức.")) return;
    try {
      await deleteConversation(id);
    } catch {
      setLoiCuoc("Không xoá được, thử lại nhé.");
      return;
    }
    setDanhSach((ds) => ds.filter((c) => c.id !== id));
    // Xoá một cuộc đang ghim là nhả chỗ ghim — server cũng không đếm cuộc đã xoá.
    setGhim((g) => unpinLocally(g, id));
    // Đang đứng trong chính cuộc vừa xoá thì phải rời đi — để lại là một màn hình trỏ vào thứ 404.
    if (convRef.current === id) cuocMoi();
  }

  /** Sửa một cuộc trên CẢ HAI danh sách: cuộc đang ghim nằm ở cả `ghim` lẫn `danhSach` (nếu đã nạp tới). */
  function suaTaiCho(id: string, patch: Partial<ChatConversation>) {
    const sua = (list: ChatConversation[]) => list.map((c) => (c.id === id ? { ...c, ...patch } : c));
    setDanhSach(sua);
    setGhim(sua);
  }

  /** Câu báo khi ghim / đổi tên hỏng. 400 và 409 mang sẵn câu tiếng Việt của server, đủ nghĩa để hiện
   *  thẳng; còn lại (mạng, 404, 429, 500…) thì nói chung. */
  function loiThaoTac(e: unknown, macDinh: string): Error {
    if (e instanceof ApiError && (e.status === 400 || e.status === 409)) return new Error(e.message);
    return new Error(macDinh);
  }

  /** Đổi tên trên thanh bên NGAY rồi mới gọi server; hỏng thì trả tên cũ và ném lỗi cho ConversationList
   *  hiện. Tên lưu là bản server trả về (đã gộp khoảng trắng), không phải bản vừa gõ. */
  async function doiTenCuoc(id: string, title: string) {
    const cu = danhSach.find((c) => c.id === id) ?? ghim.find((c) => c.id === id);
    if (!cu) return;
    suaTaiCho(id, { title });
    try {
      suaTaiCho(id, await updateConversation(id, { title }));
    } catch (e) {
      suaTaiCho(id, { title: cu.title });
      throw loiThaoTac(e, "Không đổi được tên, thử lại nhé.");
    }
  }

  /** Ghim / bỏ ghim, cùng nếp với `doiTenCuoc`. Bỏ ghim một cuộc cũ hơn phần đã nạp thì nó rời thanh bên
   *  tới khi "Xem thêm" chạm tới — không mất gì: nạp hết rồi thì mọi cuộc đều nằm trong `danhSach`. */
  async function ghimCuoc(id: string, pinned: boolean) {
    const cu = ghim.find((c) => c.id === id) ?? danhSach.find((c) => c.id === id);
    if (!cu) return;
    const viTriCu = ghim.findIndex((c) => c.id === id);
    if (pinned) {
      // Mốc tạm của máy, chỉ để khác null cho tới khi server trả mốc thật.
      const tam = { ...cu, pinned_at: new Date().toISOString() };
      suaTaiCho(id, { pinned_at: tam.pinned_at });
      setGhim((g) => pinLocally(g, tam));
    } else {
      suaTaiCho(id, { pinned_at: null });
      setGhim((g) => unpinLocally(g, id));
    }
    try {
      suaTaiCho(id, await updateConversation(id, { pinned }));
    } catch (e) {
      suaTaiCho(id, { pinned_at: cu.pinned_at });
      setGhim((g) => (pinned ? unpinLocally(g, id) : pinLocally(g, cu, viTriCu)));
      throw loiThaoTac(e, pinned ? "Không ghim được, thử lại nhé." : "Không bỏ ghim được, thử lại nhé.");
    }
  }

  /** Nút "Xem thêm" cuối thanh bên: nạp những cuộc CŨ HƠN cuộc cuối đang có. Lỗi để nổi lên —
   *  ConversationList bắt và đổi nút thành "thử lại". */
  async function loadMoreConversations() {
    const last = danhSach[danhSach.length - 1];
    if (!last) return;
    // Trang sau không mang `pinned` (luôn `[]`), nhóm ghim chỉ đến từ trang đầu.
    const { conversations: page } = await listConversations(last.luot_cuoi);
    setDanhSach((ds) => appendOlderPage(ds, page));
    setHasMore(page.length >= CONVERSATION_PAGE_SIZE);
  }

  /** Nút ☰ trên màn ≥1024px. Lựa chọn của người dùng ⇒ lưu lại cho lần sau. */
  function toggleSidebar() {
    const next = !sidebarOpen;
    setSidebarOpen(next);
    saveSidebarOpen(next);
    if (next && isNarrowDesktop()) setMoKhung(false);
  }

  /** Mở khung tài liệu. Khổ 1024–1279px thì thanh bên nhường chỗ — lần đóng này do trang tự làm,
   *  KHÔNG lưu vào lựa chọn của người dùng. */
  function openDocPanel() {
    setMoKhung(true);
    if (isNarrowDesktop()) setSidebarOpen(false);
  }

  /** `boQua` = tên các tiêu chí người dùng vừa bấm ✕ để bỏ. Xem `ChipBoLoc`.
   *
   *  Chỉ cần gửi ĐÚNG tiêu chí vừa bấm, không phải cả danh sách tích luỹ: backend bỏ nó khỏi
   *  `filters` của lượt này ⇒ `prev_filters` của lượt sau cũng trống ô đó ⇒ cổng xuất xứ chặn model
   *  điền lại. Việc bỏ lọc tự sống tiếp mà client không phải giữ state nào.
   */
  async function hoi(cauHoi: string, boQua: string[] = []) {
    const q = cauHoi.trim();
    // `blocksSend`: file đầu tiên đang lên mà chưa có hội thoại — hỏi lúc này là đẻ ra hội thoại thứ hai.
    if (!q || dangChay || attach.blocksSend) return;
    // Gửi giữa lúc đang nghe (Enter, ↑, chip): tắt mic và bỏ phần chữ còn đang chờ — câu gửi đi là
    // đúng chữ đang thấy trong ô.
    dictation.cancel();
    if (khach) {
      window.location.href = `/login?next=${encodeURIComponent("/chat")}`;
      return;
    }

    const history = lichSuGui(luots);
    // Trạng thái bộ lọc ĐÃ GIẢI của lượt trước ("năm ngoái" đã thành 2022-2023) — thứ không đọc lại
    // được từ văn xuôi mà không suy lại cả chuỗi. Lượt đọc lại cũng mang theo nó (`luot_cua.filters`),
    // nên hỏi tiếp trong một cuộc mở lại vẫn giải được câu hỏi tiếp.
    const prevFilters = luots.length ? luots[luots.length - 1].filters : null;

    setNhap("");
    setLuots((ls) => [...ls, luotMoi(q, boQua)]);
    setDangChay(true);

    const ac = new AbortController();
    huy.current = ac;
    let coChu = false; // đã nhận mẩu chữ đầu tiên chưa — để xoá thông báo "đang quá tải" đúng MỘT lần

    try {
      await chatStream(
        {
          query: q,
          history: history.length ? history : undefined,
          prev_filters: prevFilters ?? undefined,
          conversation_id: convRef.current,
          bo_qua: boQua.length ? boQua : undefined,
        },
        (ev) => {
          switch (ev.type) {
            case "filters":
              // Sự kiện ĐẦU TIÊN — mang conversation_id vì người dùng ngắt giữa chừng thì `done`
              // không bao giờ tới, mà lượt dở vẫn đã được gắn vào hội thoại này.
              if (!convRef.current) {
                datConv(ev.conversation_id);
                // replaceState chứ không pushState: trang này chỉ gắn id đúng một lần cho cả phiên,
                // đẩy thêm một mục lịch sử chỉ khiến nút Back của trình duyệt đứng yên tại chỗ.
                window.history.replaceState({}, "", `/chat?c=${ev.conversation_id}`);
              }
              sua({
                filters: ev.filters, relaxed: ev.relaxed, phamVi: ev.pham_vi,
                mode: ev.mode, budget: ev.budget, rewritten: ev.rewritten,
              });
              break;
            case "sources":
              // Tới TRƯỚC mọi `delta` (đo được: TTFT ~1,07s) ⇒ hiện ngay, lấp chỗ chờ bằng thứ có thật.
              sua({
                sources: ev.sources, notice: ev.notice,
                attachments: ev.attachments ?? [], attachmentNotice: ev.attachment_notice ?? null,
              });
              break;
            case "retry":
              sua({ retryDelay: ev.delay });
              break;
            case "delta":
              if (!coChu) {
                coChu = true;
                sua({ retryDelay: null });
              }
              dem.current += ev.text;
              if (raf.current == null) raf.current = requestAnimationFrame(dayChu);
              break;
            case "error":
              sua({ loi: ev.message });
              break;
            case "done":
              dayChu();
              // `answer_id` là khoá để chấm 👍/👎 — F2a nhận rồi vứt, giờ phải giữ.
              sua({
                finishReason: ev.finish_reason, retryDelay: null, xong: true,
                answerId: ev.answer_id,
              });
              // Đã trừ chính lượt này rồi (backend cộng tại chỗ). Người dùng bấm Dừng thì `done`
              // không tới và thanh trễ một nhịp — chấp nhận: lượt bị ngắt VẪN tính tiền, nhưng
              // đoán số ở client thì sai hẳn, còn hỏi lại backend thì đua với `_ghi_log`.
              setHanMuc(ev.han_muc);
              break;
          }
        },
        ac.signal,
      );
      // Người dùng bấm Dừng: chatStream trả về êm, không có `done`.
      if (ac.signal.aborted) {
        dayChu();
        sua({ daNgat: true, xong: true });
      }
    } catch (err) {
      dayChu();
      if (err instanceof ApiError && err.status === 401) {
        window.location.replace(`/login?next=${encodeURIComponent("/chat")}`);
        return;
      }
      sua({ loi: err instanceof Error ? err.message : "Không hỏi được trợ giảng.", xong: true });
    } finally {
      if (raf.current != null) {
        cancelAnimationFrame(raf.current);
        raf.current = null;
      }
      dayChu();
      huy.current = null;
      setDangChay(false);
      // Nạp lại trang đầu sau MỌI lượt, không riêng cuộc mới: cuộc vừa hỏi tiếp phải nhảy lên nhóm
      // "Hôm nay" với đúng số lượt, còn cuộc mới sinh ra thì chưa có trong thanh bên. Nạp lại chứ KHÔNG
      // tự dựng nhan đề ở client: `conversations.dat_ten` là bản duy nhất, chép sang JS là để hai bản
      // trôi lệch. Ghép bằng `mergeFirstPage` để không mất những trang đã bấm "Xem thêm".
      listConversations()
        .then(({ conversations: page, pinned }) => {
          setDanhSach((ds) => mergeFirstPage(page, ds, CONVERSATION_PAGE_SIZE));
          // Nhóm ghim thay nguyên bản: nó luôn đủ trong một lần trả (tối đa MAX_PINNED).
          setGhim(pinned);
          // Trang đầu thiếu ⇒ đó là toàn bộ danh sách. Đủ ⇒ phần đuôi vẫn là phần đuôi cũ, giữ nguyên.
          if (page.length < CONVERSATION_PAGE_SIZE) setHasMore(false);
        })
        .catch(() => { /* thanh bên trễ một nhịp, chấp nhận */ });
    }
  }

  // Tài liệu của CẢ hội thoại, mỗi tài liệu một mục — xem `nguonTaiLieu.ts`.
  //
  // 🚨 Danh sách này phải BỀN THAM CHIẾU. `SourceCard` bọc `memo` không phải tối ưu sớm: nó chặn vài
  // nghìn lệnh gọi KaTeX trong lúc stream, và nó chỉ hiệu quả vì `setLuots` giữ nguyên tham chiếu
  // `l.sources`. Khung tài liệu cũng đầy KaTeX, nên nó cần đúng tính chất đó — mở khung rồi hỏi câu
  // tiếp mà danh sách đổi tham chiếu là vẽ lại toàn bộ theo từng mẩu delta.
  //
  // Không dùng được `useMemo`: mảng deps phải cố định độ dài, mà số lượt thì tăng. Nên so tay danh
  // tính TỪNG mảng `sources` (và `attachments`, Plan B). Tuyệt đối không so theo `luots` — nó là object
  // mới trên mỗi delta, memo theo nó là memo giả.
  //
  // Nguồn của lượt `list` và lượt bị trần chặn không vào khung (số của chúng là vị trí, không phải số bền) —
  // xem `panelSources`. Lượt đó trả cùng một mảng rỗng từ lúc event `filters` đặt `mode`, nên `sources` tới
  // sau cũng không đổi khoá.
  //
  // `files`: file đính kèm của cả hội thoại, cho chip `[^n]` của file (xem `AnswerText.CiteChip`). Mang
  // `citeIndex` của mục chứ không `cite_index` của bản mới nhất: mục giữ số non-null mới nhất.
  const cacheNguon = useRef<{
    khoa: ChatSource[][]; khoaFile: ChatAttachmentSource[][]; gia: MucTaiLieu[]; files: ChatAttachmentSource[];
  } | null>(null);
  const khoaNguon = luots.map(panelSources);
  const khoaFile = luots.map((l) => l.attachments);
  const doiKhoa = <T,>(cu: T[], moi: T[]) => cu.length !== moi.length || cu.some((x, i) => x !== moi[i]);
  if (
    !cacheNguon.current ||
    doiKhoa(cacheNguon.current.khoa, khoaNguon) ||
    doiKhoa(cacheNguon.current.khoaFile, khoaFile)
  ) {
    const gia = gopNguon(khoaNguon, khoaFile);
    const files = gia.flatMap((m) => (m.kind === "file" ? [{ ...m.nguon, cite_index: m.citeIndex }] : []));
    cacheNguon.current = { khoa: khoaNguon, khoaFile, gia, files };
  }
  const mucs = cacheNguon.current.gia;
  const cacFile = cacheNguon.current.files;

  /** Bấm chip `[^n]` ở lượt `iLuot` → mở khung, cuộn tới đúng đoạn đã khớp Ở LƯỢT ĐÓ.
   *
   *  🚨 Dò bằng `cite_index`, KHÔNG đếm vị trí — xem chú thích ở CiteChip.
   *
   *  Bản trước phải dò NGƯỢC qua từng lượt để tìm thẻ mang số đó, vì cùng một tài liệu được vẽ lại ở
   *  nhiều lượt (số trích dẫn bền theo hội thoại từ migration 046, và `_nguon_cu` mang tài liệu cũ
   *  sang lượt sau). Nay mục đã là cấp hội thoại nên tra thẳng một phát; `iLuot` chỉ còn dùng để chọn
   *  ĐOẠN nào cuộn tới — xem `doanCuonToi`.
   */
  function moTaiLieu(iLuot: number, n: number) {
    const m = timMuc(mucs, n);
    if (!m) return;
    setTieuDiem({ id: m.id, chunkIndex: doanCuonToi(m, iLuot) });
    openDocPanel();
  }

  /** Bấm dải mỏng dưới một lượt → mở khung ở đầu tài liệu đầu tiên của lượt đó (không nhắm đoạn nào:
   *  người dùng chưa chỉ vào câu nào cả). Lượt chỉ hỏi về file gửi kèm thì không có đề kho nào: lấy file. */
  function moKhungTuLuot(iLuot: number) {
    const l = luots[iLuot];
    const dau = l?.sources[0]?.id ?? l?.attachments[0]?.attachment_id;
    setTieuDiem(dau ? { id: dau, chunkIndex: null } : null);
    openDocPanel();
  }

  function datFeedback(iLuot: number, fb: ChatFeedback) {
    setLuots((ls) => ls.map((l, i) => (i === iLuot ? { ...l, feedback: fb } : l)));
  }

  // `user &&` chứ không phải `user!`: hai chỗ gọi đều nằm sau `!khach` nên thực tế luôn có user,
  // nhưng TypeScript không thu hẹp được kiểu xuyên qua closure, và dấu `!` ở đây là lời hứa suông.
  const thanhBen = (dongDuoc: boolean) => user && (
    <ConversationList
      user={user}
      danhSach={danhSach}
      ghim={ghim}
      dangMo={convId}
      dangTai={dangTaiDanhSach}
      hasMore={hasMore && danhSach.length > 0}
      onLoadMore={loadMoreConversations}
      onMo={moCuoc}
      onMoi={cuocMoi}
      onXoa={xoaCuoc}
      onRename={doiTenCuoc}
      onTogglePin={ghimCuoc}
      // Mở từ ngăn kéo mobile thì đóng ngăn kéo trước, để hộp không nằm đè lên một lớp phủ khác.
      onOpenSettings={() => {
        setMoThanhBen(false);
        setSettingsTab("usage");
      }}
      onDong={dongDuoc ? () => setMoThanhBen(false) : undefined}
    />
  );

  return (
    // `h-dvh`: cao đúng phần màn hình trình duyệt đang cho thấy. `h-screen` (100vh) trên điện thoại
    // tính theo lúc thanh địa chỉ đã thu lại, nên khi thanh còn hiện thì ô nhập ở đáy bị đẩy xuống
    // dưới mép màn hình. `h-screen` ở lại làm dự phòng cho trình duyệt chưa hiểu dvh.
    <div
      className="relative isolate h-screen supports-[height:100dvh]:h-dvh flex flex-col bg-gray-50"
      style={{ fontFamily: FONT }}
    >
      {/* Bong bóng 1a phủ CẢ trang, kể cả phía sau header (đang trong suốt). `-z-10` trong `isolate`:
          vẽ ngay trên nền thẻ gốc, dưới mọi thứ khác — sidebar trượt ra không bị lớp bóng đang mờ dần
          đè lên. Nền trắng đi cùng lớp này nên mờ cùng nó, lúc header và cột chat lấy lại nền riêng. */}
      <ChatBubbles variant="hero" visible={hero} className="-z-10 bg-white" />
      <header
        className={`border-b z-20 flex-shrink-0 transition-colors duration-700 motion-reduce:transition-none ${
          hero ? "bg-white/0 border-[rgba(16,24,40,0.07)]" : "bg-white border-gray-200"
        }`}
      >
        <div className="px-4 h-14 flex items-center gap-3">
          {!khach && (
            <>
              {/* Hai nút ☰ cho hai kiểu thanh bên: đẩy nội dung (≥1024px, nhớ lựa chọn) và ngăn kéo
                  (màn hẹp). Chung một nút thì một lần bấm ở khổ này đổi trạng thái của khổ kia. */}
              <button
                type="button"
                onClick={toggleSidebar}
                aria-expanded={sidebarOpen}
                aria-label="Hội thoại đã lưu"
                title="Hội thoại đã lưu"
                className="hidden lg:flex w-8 h-8 -ml-1.5 items-center justify-center rounded text-gray-500 hover:bg-gray-100 transition-colors"
              >
                <Menu size={18} />
              </button>
              <button
                type="button"
                onClick={() => setMoThanhBen(true)}
                aria-expanded={moThanhBen}
                aria-label="Hội thoại đã lưu"
                title="Hội thoại đã lưu"
                className="lg:hidden flex w-8 h-8 -ml-1.5 items-center justify-center rounded text-gray-500 hover:bg-gray-100 transition-colors"
              >
                <Menu size={18} />
              </button>
              {/* Đang ở trong một hội thoại mà thanh bên đóng thì nút "Hội thoại mới" nằm khuất sau ☰
                  — thêm lối tắt một chạm. Thanh bên đang mở (≥1024px) thì đã có nút to trong đó. */}
              {(convId != null || coLuot) && (
                <button
                  type="button"
                  onClick={cuocMoi}
                  disabled={dangChay}
                  aria-label="Hội thoại mới"
                  title="Hội thoại mới"
                  className={`flex w-8 h-8 -ml-1.5 items-center justify-center rounded text-gray-500 hover:bg-gray-100 disabled:opacity-40 disabled:hover:bg-transparent transition-colors ${
                    sidebarOpen ? "lg:hidden" : ""
                  }`}
                >
                  <SquarePen size={16} />
                </button>
              )}
            </>
          )}
          <a
            href="/"
            className="inline-flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-700 transition-colors"
          >
            <ArrowLeft size={15} />
            <span className="hidden sm:inline">Thư viện</span>
          </a>
          <div className="flex-1" />
          {/* Chữ cầu vồng như link "Trợ giảng AI" trên header chung (SiteHeader). 🚨 Không thêm
              `style={{ color }}` hay class `text-*` màu vào đây — màu chữ của `.chu-cau-vong` là xanh ở
              alpha 0, ghi đè là chữ thành một màu phẳng. Không phải link nên không có hover (theme.css). */}
          <span className="chu-cau-vong text-sm font-semibold">Trợ giảng AI</span>
        </div>
      </header>

      {/* `overflow-hidden`: thanh bên đóng là thanh bên trượt ra ngoài mép trái (margin âm). */}
      <div className="flex-1 flex min-h-0 overflow-hidden">
        {/* Thanh bên chỉ có nghĩa khi đã đăng nhập — khách không có hội thoại nào để liệt kê.
            ĐẨY nội dung chứ không đè lên (design 2a): trượt `margin-left` 200ms, cột chat co giãn theo.
            Đóng rồi thì thêm `invisible` — nhưng chỉ SAU khi trượt xong (`visibility` đổi ở cuối
            transition khi ẩn, ở đầu khi hiện) — để phím Tab không lọt vào các nút đã khuất. Chưa dùng
            được thuộc tính `inert`: React 18.3 chưa nhận nó. */}
        {!khach && (
          <aside
            aria-label="Hội thoại đã lưu"
            className={`hidden lg:block w-64 flex-shrink-0 transition-[margin-left,visibility] duration-200 ease-out motion-reduce:transition-none ${
              sidebarOpen ? "ml-0 visible" : "-ml-64 invisible"
            }`}
          >
            {thanhBen(false)}
          </aside>
        )}
        {!khach && moThanhBen && (
          <div className="lg:hidden fixed inset-0 z-30 flex">
            <div className="w-72 max-w-[80vw] shadow-xl">{thanhBen(true)}</div>
            <div className="flex-1 bg-black/30" onClick={() => setMoThanhBen(false)} />
          </div>
        )}

        {/* Hai bố cục theo design chốt 28/09/2026, một cây JSX:
            · Màn trống (`!anchored`): lời chào + chip + ô nhập CĂN GIỮA theo chiều dọc. Căn bằng
              `mt-auto` (khối nội dung) + `mb-auto` (khối ô nhập) trong một cột tự cuộn, KHÔNG bằng
              `justify-center`: màn thấp mà nội dung tràn thì `justify-center` cắt mất phần đầu, còn
              margin tự co về 0 và cột cuộn được. Chip, ô nhập và dòng chân theo 1a (chốt 02/10/2026);
              nền thì theo `hero`: trong suốt cho bóng 1a của thẻ gốc lộ ra, hoặc trắng + bóng 2b khi
              sidebar đang mở bên cạnh.
            · Đang chat (2a, `anchored`): nền xám, vùng lượt `flex-1 overflow-y-auto`, ô nhập là em kề
              `flex-shrink-0` ⇒ dính đáy khung nhìn dù hội thoại dài hay ngắn.
            Từ 07/10/2026 hai màn dùng chung MỘT dáng ô nhập — viên thuốc kiểu ChatGPT — chỉ khác lớp
            viền, bóng đổ và dòng chữ dưới ô (xem chú thích ở thanh đáy).
            Bong bóng nền nằm dưới cùng, mỗi màn một bộ, chỉ hoà qua lại bằng opacity (ChatBubbles).
            Mọi khối nội dung phải `relative` — khối thường bị vẽ DƯỚI lớp bóng `absolute`.

            🚨 Chuyển bằng className, KHÔNG tách thành hai nhánh JSX. `<form>`/`<textarea>` phải giữ
            nguyên vị trí trong cây React; dựng lại nó là mất focus giữa lúc gõ và đá vỡ trạng thái
            ghép chữ của bộ gõ tiếng Việt — đang gõ dở một từ có dấu thì mất chữ, mà lỗi kiểu này
            không nổ ra ở đâu để ai đó nhận ra. Phần tử trang trí thì bật/tắt bằng `{cond && …}` được:
            nó vẫn giữ nguyên số ô con, các em kề phía sau không bị dịch chỗ. */}
        <main
          ref={chatRef}
          // `lg:min-w-[25rem]` = CHAT_MIN (docPanelPreference.ts): khung tài liệu mở bên cạnh thì khung co
          // trước, cột chat giữ tối thiểu 400px. Dưới `lg` khung là lớp phủ, không chia bề ngang.
          className={`relative flex-1 min-w-0 lg:min-w-[25rem] flex flex-col overflow-hidden transition-colors duration-700 motion-reduce:transition-none ${
            anchored ? "bg-gray-50" : hero ? "bg-white/0" : "bg-white"
          }`}
        >
          <ChatBubbles variant="chat" visible={anchored} />
          <ChatBubbles variant="empty" visible={!anchored && !hero} />
          {/* Thông báo cấp thưởng gần đây — chỉ hiện khi CÓ, cửa sổ 12h tính ở backend
              (`thuong_gan_day`), hiện lại MỖI lần tải trang trong cửa sổ đó. Trước Đợt A nằm ở chân
              thanh bên; nay thành băng trên đầu cột chat vì thanh bên mặc định đóng. Bấm được từ Đợt
              13: con số cộng gộp cả 12h nên không kể được tài liệu nào, lời giải thích nằm ở tab Tài
              liệu của trang hồ sơ. */}
          {thongBaoThuong && !rewardNoticeDismissed && (
            <div className="relative flex-none bg-emerald-50 border-b border-emerald-100">
              <div className="max-w-3xl mx-auto px-4 py-1.5 flex items-center gap-2">
                <p className="flex-1 min-w-0 text-xs text-emerald-800 leading-snug">
                  🎉 +{thongBaoThuong.tong.toLocaleString("vi-VN")} token vừa được cấp từ đóng góp của bạn!{" "}
                  <a href="/profile?tab=tai-lieu" className="font-medium text-emerald-700 hover:underline">
                    Xem chi tiết →
                  </a>
                </p>
                <button
                  type="button"
                  onClick={() => setRewardNoticeDismissed(true)}
                  aria-label="Ẩn thông báo"
                  title="Ẩn thông báo"
                  className="flex-none w-6 h-6 flex items-center justify-center rounded text-emerald-700/70 hover:bg-emerald-100 hover:text-emerald-800 transition-colors"
                >
                  <X size={13} />
                </button>
              </div>
            </div>
          )}

          {/* Thân trang. Màn trống: chính nó là cột cuộn. Đang chat: nó chỉ chia chỗ, vùng lượt bên
              trong mới cuộn. */}
          <div
            className={`relative flex-1 min-h-0 flex flex-col ${anchored ? "" : "overflow-y-auto"}`}
          >
            {/* Vùng lượt. Khi đang chat, lớp bọc này là vùng cuộn — nó phải rộng hết bề ngang để thanh
                cuộn nằm ở mép màn hình, nên KHÔNG gộp được với lớp `max-w-3xl` bên trong. Màn trống:
                768px = khối 720px của design (1a và 2b) + lề 24px mỗi bên — ô nhập và dòng chân dùng
                cùng số đó để thẳng mép. Đáy 32px khi đang chat = đúng chiều cao dải mờ phía trên ô
                nhập: cuộn hết xuống thì lượt cuối nằm trọn ngoài dải mờ. */}
            <div className={anchored ? "flex-1 overflow-y-auto min-h-0" : "mt-auto"}>
              <div className={anchored ? "max-w-3xl mx-auto px-4 pt-6 pb-8" : "max-w-[768px] mx-auto px-6 pt-10"}>
                {dangTaiCuoc && (
                  <p className="text-xs text-gray-400 flex items-center gap-1.5 py-8">
                    <Loader2 size={13} className="animate-spin" />
                    Đang mở hội thoại…
                  </p>
                )}
                {loiCuoc && <p className="text-xs text-red-600 py-4">{loiCuoc}</p>}
                {!anchored && <ManHinhTrong onChon={hoi} khach={khach} />}

                <div className="space-y-8">
                  {luots.map((l, i) => (
                    <KhungLuot
                      key={i}
                      luot={l}
                      iLuot={i}
                      files={cacFile}
                      dangChay={dangChay && i === luots.length - 1}
                      onCite={(n) => moTaiLieu(i, n)}
                      onMoKhung={() => moKhungTuLuot(i)}
                      onFeedback={(fb) => datFeedback(i, fb)}
                      // Hỏi lại chính câu của LƯỢT ĐÓ, không phải câu cuối cùng: người dùng có thể
                      // cuộn ngược lên bỏ lọc ở một lượt cũ hơn.
                      onBoLoc={(khoa) => hoi(l.hoi, [khoa])}
                    />
                  ))}
                </div>
                <div ref={cuoiTrang} />
              </div>
            </div>

            {/* Đang chat: thanh đáy nền đặc, KHÔNG viền trên — ô nhập nổi trên vùng lượt, và dải mờ
                (`bottom-full`, cao 32px) phủ lên mép dưới vùng cuộn cho tin nhắn nhạt dần trước khi lặn
                xuống dưới ô, như ChatGPT. Dải mờ là em kề đứng trước form chứ không đo chiều cao ô để
                đệm vùng lượt — ô tự giãn tới 8 dòng mà vùng lượt không phải biết. `from-gray-50` khớp
                đúng nền thanh đáy (gray của Tailwind v4 là oklch, đừng viết hex). */}
            <div className={anchored ? "relative flex-shrink-0 bg-gray-50 pb-3" : "mb-auto pb-10"}>
              {anchored && (
                <div
                  aria-hidden="true"
                  className="pointer-events-none absolute inset-x-0 bottom-full h-8 bg-linear-to-t from-gray-50 to-transparent"
                />
              )}
              {/* Ô nhập viên thuốc (chốt 07/10/2026), MỘT cây `form > shell > inner > field > textarea`
                  (theo 🚨 ở trên) cho cả hai màn:
                  · `shell` bo 30px, đệm 1,6px, cắt `overflow-hidden`: lớp nằm dưới chỉ lộ ra đúng một
                    vành — đó là viền. Màn trống: viền quay xanh→chàm→tím suốt (`.chat-hero-orbit`) +
                    bóng xanh của 1a. Đang chat: viền xám, đậm lên khi ô được focus; AI đang trả lời thì
                    vệt xanh (`.chat-composer-orbit`) quay ĐÈ lên lớp xám — hình nón đó trong suốt gần nửa
                    vòng, thiếu lớp xám là nửa viền biến mất trên nền xám.
                  · `inner` là lòng trắng; `items-end` để nút bám đáy khi ô đã giãn nhiều dòng.
                  · Nút gửi tròn chỉ có icon ↑ — bỏ luật cũ của 1a "nút Hỏi luôn sáng, bấm khi ô trống thì
                    đưa con trỏ vào ô".
                  · Mic (07/10/2026, Web Speech API của trình duyệt — xem useDictation): màn trống chỉ có
                    MỘT nút tròn, ô trống thì là mic, có chữ thì thành ↑ (người dùng thấy ↑ mờ ở màn trống
                    mất thẩm mĩ). Đang chat thì tách hai nút như ChatGPT: mic xám rồi ↑, ↑ mờ khi ô trống.
                    Trình duyệt không nhận giọng (Firefox) thì không có mic nào, màn trống quay về ↑ mờ.
                  · Đang nghe, cả hai màn như ảnh ChatGPT: ô ẩn đi, chỗ của nó là sóng âm (DictationWave),
                    nút bên phải thành ✕ (bỏ phần vừa nói) và ✓ (giữ). Chữ chỉ hiện khi nghe xong.
                  · Kẹp giấy bên trái (Plan B, 25/10/2026) mở hộp chọn PDF; hàng chip file nằm NGOÀI viên
                    thuốc, ngay trên nó (AttachmentBar) — em kề đứng trước form, bật/tắt bằng `{cond && …}`. */}
              {!khach &&
                (attach.files.length > 0 || attach.uploading.length > 0 || attach.messages.length > 0 ||
                  attach.slow) && (
                  <AttachmentBar
                    files={attach.files}
                    uploading={attach.uploading}
                    messages={attach.messages}
                    slow={attach.slow}
                    className={anchored ? "mx-auto max-w-3xl px-4" : "mx-auto max-w-[768px] px-6"}
                    onOpen={attach.openFile}
                    onRemove={attach.remove}
                    onDismiss={attach.dismiss}
                  />
                )}
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  hoi(nhap);
                }}
                className={anchored ? "mx-auto max-w-3xl px-4" : "mx-auto max-w-[768px] px-6"}
              >
                <div
                  className={`group/composer relative rounded-[30px] p-[1.6px] overflow-hidden ${
                    anchored
                      ? "shadow-[0_6px_20px_-10px_rgba(16,24,40,0.18),0_1px_3px_rgba(16,24,40,0.06)]"
                      : "shadow-[0_18px_40px_-22px_rgba(37,99,235,0.45),0_2px_6px_rgba(16,24,40,0.04)]"
                  }`}
                >
                  {!anchored && <div aria-hidden="true" className="chat-hero-orbit" />}
                  {anchored && (
                    <div
                      aria-hidden="true"
                      className="absolute inset-0 bg-gray-200 transition-colors group-focus-within/composer:bg-gray-300"
                    />
                  )}
                  {anchored && dangChay && <div aria-hidden="true" className="chat-composer-orbit" />}
                  {/* Đã đăng nhập thì kẹp giấy đứng sát mép trái, thế chỗ phần đệm 20px của ô chữ. Lúc nghe
                      kẹp giấy ẩn đi, đệm cũ quay lại cho sóng âm. */}
                  <div
                    className={`relative flex items-end gap-2 rounded-[28.4px] bg-white py-2 pr-2 ${
                      khach ? "pl-5 max-sm:pl-2" : dictation.listening ? "pl-5 max-sm:pl-4" : "pl-2"
                    }`}
                  >
                    {/* Hộp chọn file ẩn, nút kẹp giấy mở nó. Xoá `value` sau mỗi lần chọn để chọn lại đúng
                        file vừa gửi (vd sau khi gỡ) vẫn ra sự kiện `change`. */}
                    {!khach && (
                      <input
                        ref={fileInputRef}
                        type="file"
                        accept="application/pdf,.pdf"
                        multiple
                        hidden
                        onChange={(e) => {
                          if (e.target.files) attach.add(e.target.files);
                          e.target.value = "";
                        }}
                      />
                    )}
                    {/* Khoá khi AI đang trả lời: lượt đầu chưa có hội thoại thì gửi file lúc này là đẻ ra
                        hội thoại thứ hai (xem useAttachments). Ẩn lúc nghe để sóng âm có chỗ. */}
                    {!khach && !dictation.listening && (
                      <button
                        type="button"
                        onClick={() => fileInputRef.current?.click()}
                        disabled={dangChay}
                        aria-label="Đính kèm PDF"
                        title="Đính kèm PDF"
                        className="flex-none w-10 h-10 rounded-full flex items-center justify-center text-gray-500 hover:bg-gray-100 hover:text-gray-700 transition-colors disabled:opacity-40 disabled:cursor-not-allowed disabled:hover:bg-transparent"
                      >
                        <Paperclip size={19} />
                      </button>
                    )}
                    {/* Khách dưới 640px: ẩn hẳn ô (vốn đã bị khoá, câu gợi ý lại lặp đúng chữ của nút bên
                        cạnh) để nút "Đăng nhập để hỏi" dài hết hàng. Đang nghe thì ẩn để sóng thế chỗ. Cả
                        hai đều ẩn bằng class, theo 🚨 ở trên. */}
                    <div
                      className={`relative flex-1 min-w-0 ${khach ? "max-sm:hidden" : ""} ${
                        dictation.listening ? "hidden" : ""
                      }`}
                    >
                      <textarea
                        ref={inputRef}
                        value={nhap}
                        onChange={(e) => setNhap(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter" && !e.shiftKey) {
                            e.preventDefault();
                            hoi(nhap);
                          }
                        }}
                        rows={1}
                        // 🚨 Khoá trong lúc chạy. Điều KIỆN CỨNG là không được gửi lượt sau khi chưa có
                        // conversation_id (nó chỉ tới ở sự kiện đầu) — gửi sớm là đẻ ra hội thoại thứ hai
                        // cho cùng một mạch trò chuyện. Khoá cả luồng thì chặt hơn yêu cầu đó, và đó là ý đồ.
                        disabled={dangChay || khach}
                        // Câu gợi ý phải lọt trong ô ở khổ điện thoại, nơi ô nhập hiện 16px: câu cũ "Hỏi về
                        // đề thi, công thức, cách giải…" dài 271px, không vừa khổ nào tới 390px; câu này
                        // 194px, vừa từ 360px (đo 19/09/2026). Nút nằm trong viên thuốc nên ô hẹp hơn bề
                        // ngang thanh đáy; dưới 640px đệm trái thu còn 16px cho đủ chỗ đó. Đang chat có thêm
                        // mic (40px + khe 8px) ⇒ ước còn ~205px ở 360px, ~235px ở 390px; ở 320px (~165px) thì
                        // câu bị cắt — chấp nhận, mốc vẫn là "vừa từ 360px". Màn trống ở 360px còn ~237px.
                        // Kẹp giấy (Plan B) lấy thêm 48px, trả lại 12px đệm trái ⇒ đang chat còn ~199px ở
                        // 390px (vừa), ~169px ở 360px (cắt) — mốc lùi về "vừa từ 390px".
                        placeholder={
                          khach
                            ? "Đăng nhập để hỏi trợ giảng…"
                            : dangChay
                              ? "Đang trả lời…"
                              : attach.blocksSend
                                ? "Đang tải file lên…"
                                : "Hỏi về đề thi, công thức…"
                        }
                        // `min-h-10`: khách dưới 640px ẩn ô bằng `max-sm:hidden` ⇒ layout effect đo được
                        // scrollHeight 0 và ghi `height: 0px`; sàn này giữ ô đủ một dòng khi hiện lại.
                        className="block w-full min-h-10 resize-none bg-transparent py-2 text-[15px] leading-6 text-gray-700 placeholder:text-[#98a2b3] focus:outline-none disabled:cursor-not-allowed"
                      />
                    </div>
                    {/* Sóng thế chỗ ô trong lúc nghe — đứng SAU ô (🚨 ở trên), ô chỉ ẩn bằng class. */}
                    {dictation.listening && <DictationWave readLevel={dictation.readLevel} />}
                    {/* Mic phụ, CHỈ khi đang chat — đứng SAU ô nên bật/tắt nó không dịch chỗ ô (🚨 ở trên).
                        Khoá khi AI đang trả lời: ô cũng đang khoá, nói vào cũng không gửi được. */}
                    {anchored && !khach && dictation.supported && !dictation.listening && (
                      <button
                        type="button"
                        onClick={startDictation}
                        disabled={dangChay}
                        aria-label="Nhập bằng giọng nói"
                        title="Nhập bằng giọng nói"
                        className="flex-none w-10 h-10 rounded-full flex items-center justify-center text-gray-500 hover:bg-gray-100 hover:text-gray-700 transition-colors disabled:opacity-40 disabled:cursor-not-allowed disabled:hover:bg-transparent"
                      >
                        <Mic size={20} />
                      </button>
                    )}
                    {/* Màu nền bằng class chứ không bằng `style`: style inline thắng `hover:`, nên nền đặt
                        kiểu đó không bao giờ đổi màu khi rê chuột. Cỡ chữ của link khách đặt ngay trên nó.
                        Mic tròn và ↑ mang `key` riêng: cùng là <button> ở cùng chỗ, không có key thì React
                        dùng lại một nút và chỉ đổi `type`; nếu `type` đổi ngay trong cú bấm thì trình duyệt
                        coi cú bấm mic đó là bấm gửi form. */}
                    {khach ? (
                      <a
                        href={`/login?next=${encodeURIComponent("/chat")}`}
                        className="flex-none h-10 px-4 rounded-full flex items-center justify-center gap-1.5 whitespace-nowrap text-sm font-medium text-white bg-[#0056b3] hover:bg-[#004c9e] transition-colors max-sm:flex-1"
                      >
                        <LogIn size={15} />
                        Đăng nhập để hỏi
                      </a>
                    ) : dangChay ? (
                      <button
                        type="button"
                        onClick={() => huy.current?.abort()}
                        aria-label="Dừng"
                        title="Dừng — phần token đã dùng vẫn tính vào hạn mức"
                        className="flex-none w-10 h-10 rounded-full flex items-center justify-center text-white bg-[#0056b3] hover:bg-[#004c9e] transition-colors"
                      >
                        <Square size={14} fill="currentColor" />
                      </button>
                    ) : dictation.listening ? (
                      // ✓ nhận focus ngay: nút mic vừa bấm đã biến mất, không có chỗ này thì focus rơi về
                      // <body> và Enter/Space chẳng làm gì. Bấm ✓ thì nó quay vòng tới lúc trình duyệt chốt
                      // xong chữ cuối; ✕ vẫn bấm được trong lúc đó.
                      <>
                        <button
                          type="button"
                          onClick={dictation.discard}
                          aria-label="Huỷ"
                          title="Huỷ — bỏ phần vừa nói (Esc)"
                          className="flex-none w-10 h-10 rounded-full flex items-center justify-center text-gray-700 hover:bg-gray-100 transition-colors"
                        >
                          <X size={20} />
                        </button>
                        <button
                          type="button"
                          onClick={dictation.stop}
                          disabled={dictation.stopping}
                          autoFocus
                          aria-label="Xong"
                          title="Xong — đưa chữ vào ô"
                          className="flex-none w-10 h-10 rounded-full flex items-center justify-center text-gray-700 hover:bg-gray-100 transition-colors disabled:cursor-wait disabled:hover:bg-transparent"
                        >
                          {dictation.stopping ? <Loader2 size={18} className="animate-spin" /> : <Check size={20} />}
                        </button>
                      </>
                    ) : !anchored && dictation.supported && !nhap.trim() ? (
                      <button
                        key="mic"
                        type="button"
                        onClick={startDictation}
                        aria-label="Nhập bằng giọng nói"
                        title="Nhập bằng giọng nói"
                        className="flex-none w-10 h-10 rounded-full flex items-center justify-center text-white bg-[#0056b3] hover:bg-[#004c9e] transition-colors"
                      >
                        <Mic size={20} />
                      </button>
                    ) : (
                      <button
                        key="send"
                        type="submit"
                        disabled={!nhap.trim() || attach.blocksSend}
                        aria-label="Gửi"
                        title="Gửi"
                        className="flex-none w-10 h-10 rounded-full flex items-center justify-center text-white bg-[#0056b3] hover:bg-[#004c9e] disabled:opacity-40 disabled:hover:bg-[#0056b3] disabled:cursor-not-allowed transition-colors"
                      >
                        <ArrowUp size={20} strokeWidth={2.25} />
                      </button>
                    )}
                  </div>
                </div>
              </form>
              {/* Lời nhắc dưới ô, CHỈ khi đang chat — màn trống giữ dòng chân "Somethink · gói" như 1a
                  (chốt 07/10/2026). gray-500 chứ không gray-400: trên nền gray-50, 400 nhạt tới khó đọc.
                  Mic lỗi thì câu lỗi đứng TẠM vào chỗ lời nhắc (thanh đáy không cao thêm), tới lần bấm mic
                  kế tiếp hoặc lúc gửi. `key` riêng để câu lỗi là phần tử mới — `role="alert"` chỉ được đọc
                  lên khi phần tử xuất hiện. */}
              {anchored &&
                (dictation.error ? (
                  <p key="mic-error" role="alert" className="max-w-3xl mx-auto px-4 pt-2 text-center text-xs text-red-600">
                    {dictation.error}
                  </p>
                ) : (
                  <p key="disclaimer" className="max-w-3xl mx-auto px-4 pt-2 text-center text-xs text-gray-500">
                    Trợ giảng AI có thể mắc lỗi. Hãy kiểm tra các thông tin quan trọng.
                  </p>
                ))}
              {!anchored && dictation.error && (
                <p role="alert" className="max-w-[768px] mx-auto px-6 mt-3.5 text-[12.5px] text-red-600">
                  {dictation.error}
                </p>
              )}
              {/* Dòng chân màn trống: CHỈ tên + gói, không hiện con số (chốt 28/09/2026) — số hạn mức
                  chỉ nằm ở tab Mức sử dụng. Khách không có gói nào để nói. Màu theo 1a. */}
              {!anchored && !khach && (
                <p className="max-w-[768px] mx-auto px-6 mt-3.5 flex items-center gap-2 text-[12.5px] text-[#98a2b3]">
                  <span className="font-medium text-[#667085]">Somethink</span>
                  <span aria-hidden="true">·</span>
                  <span>{GOI_MAC_DINH}</span>
                </p>
              )}
            </div>
          </div>
        </main>

        {/* Khung tài liệu. Em kề của <main> nên nó CHIA bề ngang chứ không đè lên — cột chat
            `max-w-3xl` tự co lại. Công thức khối sống được vì `MathBlock` đã có `overflow-x-auto`.
            Mép trái của khung kéo được (03/10/2026), `chatRef` để khung đo cột chat.
            Dưới `lg` thì chính KhungTaiLieu đổi sang lớp phủ toàn màn (xem `useManHinhRong` trong đó). */}
        {moKhung && (
          <KhungTaiLieu
            mucs={mucs}
            tieuDiem={tieuDiem}
            chatRef={chatRef}
            onDong={() => setMoKhung(false)}
            onMoFile={attach.openFile}
            fileDaGo={attach.removed}
          />
        )}
      </div>

      {/* Số hạn mức đọc thẳng từ state `hanMuc` — KHÔNG gọi lại `layHanMuc()` lúc mở hộp (xem chú
          thích đầu ChatSettingsDialog). `setAlias`/`markPasswordSet` đi từ useAuth DUY NHẤT của trang. */}
      {settingsTab && user && (
        <ChatSettingsDialog
          user={user}
          hanMuc={hanMuc}
          tab={settingsTab}
          onTabChange={setSettingsTab}
          onClose={() => setSettingsTab(null)}
          onSaveAlias={setAlias}
          onPasswordChanged={markPasswordSet}
        />
      )}

      {needsStudyProfile(user) && <StudyProfileGate user={user} onSave={saveStudyProfile} />}
    </div>
  );
}

/** Lời chào màn trống. Chữ theo design 2b (chốt 28/09/2026), nhãn và chip theo 1a (chốt 02/10/2026); dưới
 *  640px tiêu đề xuống 26px (chưa có design mobile).
 *
 *  Câu "chỉ có đề thi" vẫn ĐÚNG dù kho đã nhận giáo trình/slides/notes từ Đợt 19: chatbot vẫn chỉ đọc
 *  đề thi. Đổi câu này thì phải đổi cùng lúc với phạm vi truy hồi. */
function ManHinhTrong({ onChon, khach }: { onChon: (q: string) => void; khach: boolean }) {
  return (
    <div>
      <h1 className="text-[26px] sm:text-[34px] font-semibold leading-[1.22] tracking-[-0.6px] text-[#101828]">
        Hỏi về kho đề thi HUS
      </h1>
      <p className="mt-3 text-[15.5px] leading-[1.65] text-[#475467] [text-wrap:pretty]">
        Trợ giảng tìm trong kho rồi trả lời kèm trích dẫn. Kho hiện{" "}
        <strong className="font-semibold text-[#101828]">chỉ có đề thi</strong> — không có giáo trình và
        không có lời giải, nên phần giải thích là kiến thức chung của mô hình.
      </p>
      {!khach && (
        <p className="mt-3 text-[15.5px] leading-[1.65] text-[#475467] [text-wrap:pretty]">
          Bạn cũng có thể đính kèm PDF (nút kẹp giấy cạnh ô nhập) để hỏi về nội dung của nó.
        </p>
      )}
      {khach && (
        // Không còn "mỗi ngày": hạn mức miễn phí tính theo KỲ từ 21/08/2026 (xem `ChatHanMuc`).
        <p className="mt-3 text-[15.5px] leading-[1.65] text-[#475467] [text-wrap:pretty]">
          Cần <strong className="font-semibold text-[#101828]">đăng nhập</strong> để hỏi — mỗi người có
          một hạn mức riêng, và hội thoại của bạn được lưu lại để mở xem sau.
        </p>
      )}
      <p className="mt-[30px] mb-3 text-[13px] leading-none text-[#98a2b3]">
        {khach ? "Những câu hỏi được:" : "Thử một câu:"}
      </p>
      {/* Chip là nút outline cỡ sm của bộ SomethinkUI mà 1a dùng, bo tròn hẳn. `min-h-8` chứ không `h-8`:
          màn hẹp thì chip dài phải được xuống dòng bên trong. */}
      <div className="flex flex-wrap gap-[9px] mb-[44px]">
        {GOI_Y.map((s) => (
          <button
            key={s}
            type="button"
            onClick={() => onChon(s)}
            className="inline-flex items-center min-h-8 px-3 py-1 rounded-full bg-white border border-black/10 shadow-sm text-sm font-normal text-[#0a0a0a] text-left hover:bg-[#e9ebef] hover:text-[#030213] transition-colors"
          >
            {s}
          </button>
        ))}
      </div>
    </div>
  );
}

function KhungLuot({
  luot,
  iLuot,
  files,
  dangChay,
  onCite,
  onMoKhung,
  onFeedback,
  onBoLoc,
}: {
  luot: Luot;
  iLuot: number;
  // File đính kèm của cả hội thoại — chip `[^n]` của file tra ở đây, không ở lượt (xem AnswerText).
  files: ChatAttachmentSource[];
  dangChay: boolean;
  onCite: (n: number) => void;
  onMoKhung: () => void;
  onFeedback: (fb: ChatFeedback) => void;
  onBoLoc: (khoa: string) => void;
}) {
  const l = luot;
  // Trần chi tiêu cắn ⇒ sẽ KHÔNG có dòng chữ nào tới. Hiện khung chờ ở đây là bắt người dùng ngồi
  // đợi một thứ không bao giờ đến. Ca này khác hẳn ca `mode === 'list'` thường (câu thuần metadata,
  // trả bằng SQL trên toàn thư viện) — đừng suy một cái từ cái kia.
  const choTraLoi = dangChay && !l.answer && l.mode === "generate" && !l.budget;
  const chiTraTaiLieu = l.mode === "list" && !l.budget;
  // Chấm được khi có câu model VIẾT RA. Lượt 'list' và lượt bị trần chặn không có gì để chấm, mà hiện
  // nút ở đó là mời người dùng chấm 👎 cho chính cái trần — tín hiệu rác cho bảng phản hồi.
  const chamDuoc = l.xong && !!l.answerId && !!l.answer;

  // 🚨 Nguồn của lượt này là SẢN PHẨM hay là BẰNG CHỨNG?
  //
  // Lượt `list` (câu thuần metadata, trả bằng SQL) và lượt bị trần chặn KHÔNG có câu trả lời nào —
  // danh sách nguồn là thứ duy nhất chúng giao được, nên nó ở lại inline. Đẩy nó vào một khung đang
  // đóng là để người dùng hỏi "đề cuối kỳ XSTK 2023-2024" rồi nhận về một khoảng trắng. Xem khối 🚨
  // trong `history.ts::tomTatNguon` — cùng một ràng buộc, hai chỗ khác nhau.
  //
  // Lượt `generate` thì nguồn là bằng chứng cho câu trả lời ⇒ vào khung bên phải.
  const nguonLaSanPham = sourcesAreInline(l);

  // Deps đúng hai trường `tomTatNguon` đọc, không phải cả `l` — `luot` là object mới mỗi lần stream
  // nhả một delta, memo theo nó là memo giả. `null` = lượt này không hiện nguồn (xem `tomTatNguon`).
  const tomTat = useMemo(() => tomTatNguon(l), [l.sources, l.attachments, l.mode]);

  return (
    <div>
      <div className="flex justify-end">
        <p className="max-w-[85%] px-3.5 py-2.5 rounded-lg text-sm text-white whitespace-pre-wrap break-words"
           style={{ backgroundColor: EDU_BLUE }}>
          {l.hoi}
        </p>
      </div>

      {/* Lượt sinh ra do bấm ✕ mang đúng câu hỏi cũ. Không gắn nhãn thì nó trông như người dùng gõ
          trùng câu — nhất là khi lượt trước còn nằm ngay trên. */}
      {l.boQua.length > 0 && (
        <p className="mt-1.5 text-[11px] text-gray-400 text-right">
          hỏi lại — bỏ lọc theo {l.boQua.map((k) => TEN_TIEU_CHI[k] ?? k).join(", ")}
        </p>
      )}

      {/* "Tìm thêm theo" chứ không còn "Hiểu thành" (đổi 13/08/2026): backend thôi để model viết lại
          câu hỏi: câu đem đi tìm nay là câu người dùng gõ, cộng thêm phần nội dung ghép vào để giải
          đại từ ("ý đầu tiên của bạn" → "công thức Green ở câu 1c"). Nhãn cũ mô tả một cơ chế đã bị
          xoá — và chính cơ chế đó từng in ra những tiêu chí model bịa mà hệ thống chưa bao giờ áp.
          Lượt không ghép gì thì `rewritten` là null ⇒ cả dòng biến mất, không phải lặp lại câu hỏi. */}
      {l.rewritten && (
        <p className="mt-2 text-xs text-gray-400">
          Tìm thêm theo: <i>{l.rewritten}</i>
        </p>
      )}

      {/* Chỉ cho bấm ✕ khi lượt đã XONG: bấm giữa lúc stream đang chảy thì `hoi()` bị chặn bởi
          `dangChay` và nút thành ra vô hiệu một cách khó hiểu. Hiện thì vẫn hiện đủ. */}
      <ChipBoLoc
        filters={l.filters}
        relaxed={l.relaxed}
        phamVi={l.phamVi}
        onBo={l.xong && !l.daDocLai ? onBoLoc : undefined}
      />

      {l.budget && l.notice && (
        <p className="mt-3 text-xs px-3 py-2 rounded" style={{ color: "#b45309", backgroundColor: "#fffbeb" }}>
          {l.notice}
        </p>
      )}
      {!l.budget && l.notice && (
        <p className="mt-3 text-xs text-gray-500 px-3 py-2 bg-gray-100 rounded">{l.notice}</p>
      )}
      {/* Hội thoại có file mà lượt này không đọc file (hết hạn mức, câu thuần metadata…). Chỉ lượt đang
          chạy có câu này — lịch sử không lưu nó. */}
      {l.attachmentNotice && (
        <p className="mt-3 text-xs text-gray-500 px-3 py-2 bg-gray-100 rounded flex items-start gap-1.5">
          <Paperclip size={13} className="flex-none mt-px" />
          <span>{l.attachmentNotice}</span>
        </p>
      )}

      {tomTat &&
        (nguonLaSanPham ? (
          <div className="mt-3">
            <p className="text-xs text-gray-400">{tomTat}</p>
            <div className="space-y-1.5 mt-1.5">
              {l.sources.map((s) => {
                // `anchorId` vẫn mang `iLuot`: cùng một tài liệu xuất hiện ở nhiều lượt là chuyện
                // thường, id trùng nhau thì hai thẻ cùng đeo một id trên DOM.
                const anchor = `nguon-${iLuot}-${s.id}`;
                return <SourceCard key={anchor} source={s} anchorId={anchor} luotCu={l.daDocLai} />;
              })}
            </div>
          </div>
        ) : (
          // Dải mỏng thay cho cả stack thẻ. Nó gánh hai việc: (1) event `sources` tới TRƯỚC mọi
          // `delta` (~1,07s) nên dòng này là thứ CÓ THẬT lấp vào chỗ chờ, đúng ý đồ cũ của stack thẻ;
          // (2) là cửa thứ hai vào khung — cửa chính là chip `[^n]` trong câu trả lời.
          <button
            type="button"
            onClick={onMoKhung}
            className="mt-3 inline-flex items-center gap-1.5 text-xs text-gray-500 hover:text-[#0056b3] transition-colors"
          >
            <FileText size={13} className="flex-shrink-0" />
            {tomTat}
            <span className="text-gray-400">· xem đoạn trích</span>
          </button>
        ))}

      {chiTraTaiLieu && l.xong && (
        <p className="mt-3 text-xs text-gray-400">
          Câu này trả bằng thông tin đề trong thư viện — <b>không gọi AI</b>.
        </p>
      )}

      {l.retryDelay != null && (
        <p className="mt-3 text-xs text-gray-500 flex items-center gap-1.5">
          <Loader2 size={13} className="animate-spin" />
          AI đang quá tải, thử lại sau {l.retryDelay}s…
        </p>
      )}

      {choTraLoi && !l.retryDelay && (
        <p className="mt-3 text-xs text-gray-400 flex items-center gap-1.5">
          <Loader2 size={13} className="animate-spin" />
          Đang soạn câu trả lời…
        </p>
      )}

      {l.answer && (
        <div className="mt-3 p-4 bg-white rounded border border-gray-100">
          <AnswerText text={l.answer} sources={l.sources} files={files} onCite={onCite} />
        </div>
      )}

      {l.finishReason === "MAX_TOKENS" && (
        // Câu bị cắt ở trần độ dài nhìn không khác gì một câu viết xong — phải nói ra.
        <p className="mt-2 text-xs" style={{ color: "#b45309" }}>
          Câu trả lời bị cắt vì chạm giới hạn độ dài. Hỏi lại một ý nhỏ hơn để xem tiếp.
        </p>
      )}
      {l.daNgat && (
        <p className="mt-2 text-xs text-gray-400">
          Đã dừng. Phần đã sinh vẫn tính vào hạn mức hôm nay.
        </p>
      )}
      {l.loi && <p className="mt-2 text-xs text-red-600">{l.loi}</p>}

      {chamDuoc && (
        <FeedbackButtons answerId={l.answerId!} daCham={l.feedback} onCham={onFeedback} />
      )}
    </div>
  );
}
