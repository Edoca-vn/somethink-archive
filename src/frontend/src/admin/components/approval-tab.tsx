import { useEffect, useState } from "react";
import {
  Binary,
  CheckCircle,
  XCircle,
  Eye,
  FileText,
  BookOpen,
  Monitor,
  Code,
  Link2,
  FileQuestion,
  Copy,
  Flag,
  Coins,
  Clock,
  X,
  AlertCircle,
  User,
  Calendar,
  ChevronDown,
  ChevronRight,
  Loader2,
  Download,
  ExternalLink,
  Undo2,
  ScanText,
  BadgeCheck,
  EyeOff,
  Plus,
  Zap,
  Pencil,
  RotateCcw,
  Check,
  Mail,
} from "lucide-react";
import {
  approvalApi,
  fileUrl,
  layExamOptions,
  type AppealOutcome,
  type ApprovalAppeal,
  type ApprovalDocListItem,
  type ApprovalView,
  type DocumentMetadataBody,
  type ExamOptions,
  type CumTrung,
  type CumTrungMember,
  type ConTroTrung,
  type RewardPreview,
  type RewardRubric,
  type RewardTruc,
} from "../../lib/api";
import { IMAGE_EXTS } from "../../app/components/docTypeMeta";
import { EXAM_TYPES, SEMESTERS } from "../../app/components/courseMatch";
import { APPEAL_RECIPIENT } from "../../profile/appeal";

const EDU_BLUE = "#0056b3";

// Dạng UUID chuẩn — chặn ngay ở ô nhập mã đề trùng (xem `DuplicatePanel`).
const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

// Bảng màu của icon trạng thái. STATUS_MUTED (gray-400) không đạt WCAG AA nên CHỈ dùng cho icon
// "chưa làm" — nghĩa của nó do thuộc tính `title` gánh, không phải do màu.
const STATUS_DONE = "#16a34a";
const STATUS_MUTED = "#9ca3af";
const STATUS_WARN = "#b45309";
const STATUS_DANGER = "#dc2626";

// Khớp CHECK constraint thật của documents.doc_type (migrations local_014/local_018) — KHÔNG phải
// schema bịa của bản UI mẫu trước đây (từng có "notes" không tồn tại, thiếu "link"/"other").
const DOC_TYPE_CONFIG: Record<string, { label: string; icon: React.ElementType; color: string; bg: string }> = {
  exam:   { label: "Đề thi",             icon: FileText,     color: "#0056b3", bg: "#e8f0fe" },
  book:   { label: "Giáo trình / Sách",  icon: BookOpen,     color: "#16a34a", bg: "#dcfce7" },
  slides: { label: "Slides",             icon: Monitor,      color: "#9333ea", bg: "#f3e8ff" },
  note:   { label: "Notes & Code",       icon: Code,         color: "#b45309", bg: "#fef3c7" },
  link:   { label: "Link",               icon: Link2,        color: "#0891b2", bg: "#cffafe" },
  other:  { label: "Khác",               icon: FileQuestion, color: "#6b7280", bg: "#f3f4f6" },
};

// Nhãn tiếng Việt cho các khoá metadata QUEN THUỘC (DUAL_FIELDS của exam + field Gemini hay gặp ở
// book/slides/note/link). Khoá lạ không có trong bảng này thì hiện NGUYÊN TÊN KHOÁ — metadata thật đa
// dạng theo loại tài liệu và không có schema cố định (xem app/labeling.py).
const META_LABELS: Record<string, string> = {
  subject_name: "Môn học",
  academic_year: "Năm học",
  semester: "Học kỳ",
  exam_type: "Loại đề",
  exam_code: "Mã đề / Đề số",
  duration_min: "Thời gian (phút)",
  student_track: "Hệ / Chương trình",
  title: "Tiêu đề",
  author: "Tác giả",
  source_kind: "Nguồn",
  topic: "Chủ đề / Chương",
  description: "Mô tả",
  subject_terms: "Lĩnh vực liên quan",
  confidence: "Độ tin cậy (AI)",
};

// Bảy trường metadata của ĐỀ THI, đúng thứ tự app/labeling.py::DUAL_FIELDS. Panel liệt kê ĐỦ bảy
// dòng kể cả dòng trống: ô trống bị ẩn thì admin không thấy chỗ đang thiếu, mà "thiếu trường bắt
// buộc" lại là nhãn hay phải sửa nhất của trục metadata — và nay đã sửa được.
const EXAM_META_FIELDS = [
  "subject_name", "academic_year", "semester", "exam_type",
  "exam_code", "duration_min", "student_track",
] as const;

// Coerce an toàn cho giá trị metadata: có thể là chuỗi, số (duration_min), mảng (subject_terms), hoặc
// thiếu hẳn — KHÔNG được giả định luôn là string (khác bản UI mẫu cũ).
function fmtMetaValue(v: unknown): string | null {
  if (v === null || v === undefined || v === "") return null;
  if (Array.isArray(v)) return v.length ? v.join(", ") : null;
  return String(v);
}

function timeAgo(dateStr: string): string {
  const diff = Date.now() - new Date(dateStr).getTime();
  const hours = Math.floor(diff / 3600000);
  if (hours < 1) return "vừa xong";
  if (hours < 24) return `${hours} giờ trước`;
  const days = Math.floor(hours / 24);
  return `${days} ngày trước`;
}

// Nhãn tiếng Việt cho MÃ mà backend trả về (app/contribution_reward.py::chua_du_dieu_kien). Backend
// cố ý trả mã chứ không trả câu — cùng nếp duplicate/school_match. Mã lạ (backend thêm mà FE chưa
// theo kịp) hiện NGUYÊN MÃ, không nuốt im lặng.
const LY_DO_TRUOT: Record<string, string> = {
  da_go: "Tài liệu đã bị gỡ",
  khong_ro_nguoi_dang: "Không rõ người đăng — duyệt được nhưng không có ai để thưởng",
  ocr_chua_xong: "Chưa có kết quả OCR toàn văn",
  ocr_chua_sign_off: "Đã OCR nhưng chưa duyệt xong nội dung",
};

// Từ vựng của cây quyết định CŨ (trước Đợt 11). Chỉ còn dùng để đọc LỊCH SỬ các khoản đã cấp — dòng
// mới không ghi tier/reason nữa, chúng kể chuyện bằng tags + score + suggested_tokens.
const LY_DO_TIER: Record<string, string> = {
  new_complete_metadata: "đề mới, metadata đầy đủ",
  new_incomplete_metadata: "thiếu năm học / kỳ / loại đề",
  new_invalid_metadata: "metadata sai định dạng hoặc ngoài cửa sổ năm học",
  new_over_quota: "đã hết suất đề mức đầy đủ của kỳ",
  duplicate_in_window: "trùng đề nhưng nộp trong cửa sổ 24h",
  duplicate_window_expired: "trùng đề, ngoài cửa sổ 24h",
};

const OCR_SIGNOFF_NHAN: Record<string, string> = {
  chua_ocr: "chưa có kết quả OCR",
  chua_sign_off: "đã OCR, chưa duyệt xong",
  stale: "đã duyệt trên bản OCR cũ — phải duyệt lại",
  xong: "đã duyệt xong",
};

// Loại tài liệu CÓ hàng đợi OCR (khớp app/routes/ocr.py::REVIEW_DOC_TYPES). note/link/other không
// nằm trong lượt quét nào nên không có gì để duyệt — hiện link sang trang duyệt OCR cho chúng chỉ
// dẫn admin tới một trang trống.
const DOC_TYPES_CO_OCR = ["exam", "book", "slides"];

const fmtToken = (n: number) => n.toLocaleString("vi-VN");

/** Quyết định thưởng mà modal gửi lên cùng cú bấm "Phê duyệt". */
export type QuyetDinhThuong = {
  tags: string[];
  granted_tokens: number;
  approval_message: string;
  suggested: number | null;
  loi: string | null;   // null = hợp lệ, gửi được
  // Điều kiện chặn duyệt tính theo bộ tag ĐANG TICK — null khi chưa có lượt xem trước nào, lúc đó
  // modal dùng con số của danh sách. Xem `RewardPreview.chan_duyet`.
  chanDuyet: string[] | null;
  // Cụm trùng mà backend vừa tính THỬ cho bộ dữ liệu đang xem. `undefined` = chưa có lượt xem
  // trước nào thành công ⇒ modal vẽ theo `doc.thuong.cum_trung` như cũ.
  cumTrung: CumTrung | undefined;
  // Lỗi của riêng cú gộp cụm (mã lạ, tự gắn vào mình, đã ở sẵn trong cụm) — hiện ngay dưới ô nhập
  // UUID chứ không lẫn vào dòng lỗi của khối thưởng.
  loiConTro: string | null;
};

/** Một ô tick trên panel. Không tự giữ trạng thái BẬT/TẮT — cha nắm toàn bộ tập tag đang bật.
 *
 *  Riêng hover phải giữ state ở đây chứ không viết bằng lớp `hover:` của Tailwind: màu ô đi theo
 *  `mauBat`, mà `mauBat` là xanh hay hổ phách còn tuỳ nhãn đó có nằm trong bộ chặn thưởng không —
 *  một giá trị chỉ biết lúc chạy. Lớp tĩnh không diễn được. */
function TagChip({
  nhan, moTa, bat, doiTrang, khoa, mauBat,
}: {
  nhan: string; moTa?: string; bat: boolean; doiTrang: () => void; khoa: boolean; mauBat: string;
}) {
  const [dangRe, setDangRe] = useState(false);
  const sang = dangRe && !khoa;
  return (
    <button
      type="button"
      onClick={doiTrang}
      onMouseEnter={() => setDangRe(true)}
      onMouseLeave={() => setDangRe(false)}
      disabled={khoa}
      title={moTa}
      className="px-2.5 py-1 text-xs font-medium border transition-all duration-150 cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed"
      style={
        bat
          ? {
              borderColor: mauBat,
              backgroundColor: mauBat,
              color: "#fff",
              // Ô đang bật thì hover nghĩa là "bấm để BỎ tick". Đậm thêm một nấc và nhấc nhẹ chứ
              // không đổi màu: đổi màu ở đây sẽ đọc thành một nhãn khác.
              filter: sang ? "brightness(0.85)" : undefined,
              boxShadow: sang ? "0 1px 4px rgba(0,0,0,0.18)" : undefined,
            }
          : {
              // Ô đang tắt thì hover MẶC THỬ đúng màu nhãn sẽ mang khi bật. Admin thấy trước ô này
              // sắp thành xanh hay hổ phách, tức là nhãn có chặn thưởng hay không, trước khi bấm.
              borderColor: sang ? mauBat : "#e5e7eb",
              backgroundColor: sang ? `${mauBat}14` : "#fff",
              color: sang ? mauBat : "#4b5563",
            }
      }
    >
      {nhan}
    </button>
  );
}

/** Nơi admin RA QUYẾT ĐỊNH trong modal duyệt (Đợt 11, 09/09/2026).
 *
 *  Trước đợt này khối ở đây chỉ BÁO TRƯỚC một khoản chi mà backend sắp tự quyết theo cây điều kiện
 *  cứng. Nay: các trục nhãn của loại tài liệu (máy tick sẵn phần nó biết, admin sửa thoải mái), mức đề
 *  xuất do backend tính lại sau mỗi lần đổi tag, và một ô nhập mức thực cấp. Từ Đợt 19 mỗi loại một
 *  thang và một trần (`rubric.theo_loai`).
 *
 *  Render ra HAI khối viền rời (10/09/2026): "Đánh giá chất lượng" và "Thưởng điểm đóng góp". Vẫn là
 *  MỘT component vì state tag, effect gọi `rewardPreview` và phép tính `loi` đan vào nhau — tách đôi
 *  chỉ đẩy nguyên khối state đó lên cha mà không được gì.
 *
 *  🚨 Danh sách trục/tag/trọng số đọc TỪ BACKEND (`approvalApi.rewardRubric`), không hardcode ở đây:
 *  chúng còn là số tạm và sẽ chỉnh bằng .env.
 *
 *  🚨 Mức đề xuất cũng TÍNH Ở BACKEND. Viết lại công thức ở FE là mở đúng cửa cho hai bản sao trôi ra
 *  khỏi nhau rồi panel hứa một đằng cấp một nẻo.
 */
function PanelThuong({
  doc, rubric, canDecide, conTro, metaVersion, onChange,
}: {
  doc: ApprovalDocListItem;
  rubric: RewardRubric | null;
  canDecide: boolean;
  // Tăng lên MỖI LẦN admin lưu metadata thành công. Effect nạp lại nhãn chỉ bám `doc.id` (cố ý —
  // không giật số dưới tay người đang gõ), nên thiếu mốc này thì sửa metadata xong panel vẫn tick
  // theo bộ nhãn của metadata cũ. Đặt lại tick + ô tiền lúc đó là ĐÚNG: căn cứ chấm vừa đổi.
  metaVersion: number;
  // Con trỏ trùng admin vừa bấm ở `DuplicatePanel`. `undefined` = chưa đụng vào ⇒ không gửi trường
  // này lên backend, xem `ConTroTrung`.
  conTro: ConTroTrung | undefined;
  onChange: (q: QuyetDinhThuong) => void;
}) {
  const t = doc.thuong;
  const [tags, setTags] = useState<string[]>(t?.tags_goi_y ?? []);
  // null = admin chưa gõ gì ⇒ ô nhập bám theo mức đề xuất. Gõ rồi thì giữ nguyên số của họ, kể cả
  // khi đề xuất đổi — không giật số dưới tay người đang gõ.
  const [soTien, setSoTien] = useState<number | null>(null);
  const [message, setMessage] = useState("");
  const [preview, setPreview] = useState<RewardPreview | null>(null);
  const [loiConTro, setLoiConTro] = useState<string | null>(null);

  // Thang của CHÍNH loại tài liệu này (Đợt 19) — vắng mặt là loại chưa có thang (`other`).
  const loai = rubric?.theo_loai[doc.doc_type];
  const coDeXuat = !!loai;
  const tran = loai?.tran_tokens ?? rubric?.tran_mac_dinh ?? 50000;
  const daCap = t?.da_cap?.con_hieu_luc ?? 0;
  const khoaTick = !canDecide;

  useEffect(() => {
    setTags(t?.tags_goi_y ?? []);
    setSoTien(null);
    setMessage("");
    setPreview(null);
    setLoiConTro(null);
  }, [doc.id, metaVersion]);   // eslint-disable-line react-hooks/exhaustive-deps

  // Gọi lại backend mỗi lần đổi tag HOẶC đổi con trỏ trùng, có hoãn — admin tick liên tiếp vài ô là
  // chuyện thường. Con trỏ đi cùng lượt này chứ không có đường riêng: nó đổi trục độ mới, mà trục đó
  // đổi thì mức đề xuất đổi theo, nên tách ra là mời hai con số lệch nhau trong vài trăm mili-giây.
  const khoaTag = tags.slice().sort().join("|");
  const khoaConTro = conTro === undefined ? "" : `#${conTro.duplicate_of ?? "null"}`;
  useEffect(() => {
    // Loại chưa có thang không có nhãn nào để chấm, nhưng danh sách trùng mở cho MỌI loại (Đợt 19): khi
    // admin bấm + hay Tách khỏi cụm thì vẫn phải xem trước để thấy lỗi mã và cụm sau khi gộp thử.
    if (!canDecide || (!coDeXuat && conTro === undefined)) return;
    const hen = setTimeout(() => {
      approvalApi
        .rewardPreview(doc.id, tags, conTro)
        .then((p) => {
          setPreview(p);
          setLoiConTro(null);
        })
        .catch((err) => {
          setPreview(null);
          // Chỉ cú gắn con trỏ mới sinh lỗi 400 ở endpoint này (mọi phép kiểm khác đã qua từ trước),
          // nên thông báo của backend thuộc về ô nhập UUID. Nuốt nó là admin dán mã sai rồi ngồi
          // nhìn một danh sách không đổi mà không biết vì sao.
          setLoiConTro(conTro === undefined ? null : (err instanceof Error ? err.message : "Không gắn được"));
        });
    }, 300);
    return () => clearTimeout(hen);
  }, [doc.id, khoaTag, khoaConTro, coDeXuat, canDecide]);   // eslint-disable-line react-hooks/exhaustive-deps

  const deXuat = preview ? preview.suggested_tokens : (t?.du_kien?.tokens ?? null);
  const diem = preview ? preview.score : (t?.du_kien?.score ?? null);
  const mucThucCap = soTien ?? deXuat ?? 0;
  const lech = deXuat !== null && mucThucCap !== deXuat;

  // Tên các trục chưa có giá trị — đúng lý do chưa có mức đề xuất. Backend đã trả sẵn mã ở
  // `breakdown.thieu`, tên hiển thị tra ngược từ thang của loại để không giữ bản sao từ vựng.
  const maThieu = (preview?.breakdown?.thieu ?? t?.du_kien?.breakdown?.thieu ?? []) as string[];
  const tenTrucThieu = maThieu.map((m) => loai?.truc.find((x) => x.key === m)?.nhan ?? m);

  // Có thang chấm mà chưa chấm xong, vẫn chi tiền ⇒ phải giải thích, cùng luật với `lech` và backend
  // chặn lại lần nữa. Thiếu nó là luật "cấp lệch phải ghi lý do" tự thủng: `deXuat === null` làm điều
  // kiện của nó luôn sai, admin cấp trọn trần mà không để lại chữ nào làm căn cứ đối chứng.
  //
  // `coDeXuat` là phần KHÔNG bỏ được: loại tài liệu chưa có tầng gợi ý thì không bao giờ có mức để
  // so, đòi lý do ở đó là bắt viết một câu vô nghĩa cho mọi lượt duyệt.
  const canLyDo = lech || (coDeXuat && deXuat === null && mucThucCap > 0);

  // 🚨 KHÔNG chặn nút vì "chưa chấm xong" (10/09/2026). Từ Đợt 11 bấm Phê duyệt không còn là chi
  // tiền, nên việc máy chưa tính nổi mức đề xuất là chuyện để BÁO chứ không phải để cấm — dòng xám
  // dưới ô đề xuất đã nêu đích danh trục còn thiếu, và cấp token lúc đó thì phải ghi lý do. Trước Đợt
  // 17 trục `ocr` còn là trục ĐO không có ô nào để tick, nên khoá nút từng dồn admin vào ngõ cụt: thứ
  // duy nhất bấm được để gỡ khoá là một nhãn chặn. Backend cũng chưa bao giờ có luật này.
  const loi = !rubric
    ? "Đang tải thang chấm điểm…"
    : mucThucCap < 0 || mucThucCap > tran
      ? `Mức thưởng phải nằm trong 0…${fmtToken(tran)} token.`
      : mucThucCap < daCap
        ? `Không hạ được mức đã cấp (${fmtToken(daCap)} token).`
        : canLyDo && !message.trim()
          ? lech
            ? "Cấp khác mức đề xuất thì phải ghi lý do."
            : "Chưa có mức đề xuất — cấp token thì phải ghi lý do."
          : null;

  const chanDuyetMoi = preview?.chan_duyet ?? null;
  const chuaDuDieuKien = preview?.chua_du_dieu_kien ?? t?.chua_du_dieu_kien ?? [];

  // Bộ tag GỬI ĐI là bộ backend vừa chốt (trục độ mới suy từ con trỏ), không phải bộ đang tick — nếu
  // không, một lượt xem trước vừa đổi nhãn trùng xong sẽ bị cú Phê duyệt gửi lại nhãn cũ.
  const tagsGui = preview?.tags ?? tags;
  const khoaTagGui = tagsGui.slice().sort().join("|");

  // Bản trùng không duyệt OCR nên trục OCR tính 0 điểm, và backend bỏ luôn nhãn OCR khỏi bộ tag (Đợt
  // 17). Đọc theo `tagsGui` — bộ backend vừa chốt — nên bấm + gắn vào cụm là ba ô khoá ngay sau lượt
  // xem trước; tách khỏi cụm thì nhãn admin đã chọn hiện lại và được gửi lại, vì `tags` vẫn giữ nó.
  const isDuplicate = tagsGui.some((k) => (rubric?.tags_trung ?? []).includes(k));
  const ocrSignoff = preview?.ocr_signoff ?? t?.ocr_signoff ?? "";

  useEffect(() => {
    onChange({
      tags: tagsGui, granted_tokens: mucThucCap, approval_message: message, suggested: deXuat, loi,
      chanDuyet: chanDuyetMoi, cumTrung: preview ? preview.cum_trung : undefined, loiConTro,
    });
  }, [onChange, khoaTagGui, mucThucCap, message, deXuat, loi, chanDuyetMoi, preview, loiConTro]);   // eslint-disable-line react-hooks/exhaustive-deps

  const doiTag = (truc: RewardTruc, key: string, laBoNghia: boolean) => {
    setSoTien(null);   // đổi nhãn ⇒ quay lại bám theo đề xuất mới
    setTags((truoc) => {
      const dangBat = truoc.includes(key);
      // Trục "chọn một": bật một ô là tắt các ô anh em. Tag bổ nghĩa (vd "đề cũ") đứng ngoài luật đó.
      if (laBoNghia || truc.kieu !== "chon_mot") {
        return dangBat ? truoc.filter((x) => x !== key) : [...truoc, key];
      }
      const anhEm = truc.tags.map((x) => x.key);
      const conLai = truoc.filter((x) => !anhEm.includes(x));
      return dangBat ? conLai : [...conLai, key];
    });
  };

  // Khối B chỉ có nghĩa khi có ÍT NHẤT một trong ba thứ để nói: sổ đã cấp, quyền quyết, hoặc lý do
  // chưa duyệt được. Thiếu cả ba thì đừng để lại một ô viền rỗng.
  const coKhoiThuong = !!t?.da_cap || canDecide || chuaDuDieuKien.length > 0;

  return (
    <>
      {/* ── Khối A: chấm chất lượng ─────────────────────────────────────────────────────────────
          Tách khỏi khối thưởng (10/09/2026): tick nhãn là việc ĐÁNH GIÁ, gõ số token là việc CHI
          TIỀN — nhốt chung một đường viền thì admin đọc thành một việc. Chỉ hiện khi loại tài liệu
          này đã có tầng gợi ý VÀ đang ở tab pending; ngoài đó không có nhãn nào để tick. */}
      {canDecide && coDeXuat && (
        <div>
          <p className="text-xs text-gray-500 uppercase tracking-wide mb-3">Đánh giá chất lượng</p>
          <div className="border border-gray-100 p-3.5 space-y-3.5">
            {loai?.truc.map((truc) => {
              const gop = (preview?.breakdown as Record<string, { gop: number | null }> | undefined)?.[truc.key]?.gop;
              // Màu cảnh báo đi theo BẢN CHẤT của từng nhãn, không theo trục chứa nó: 'trung_ngoai_24h'
              // đứng trong hàng Độ mới (nó là một trong ba đáp án loại trừ nhau của câu hỏi đó) nhưng
              // vẫn đưa toàn bộ điểm về 0 như bốn nhãn ở hàng Chặn thưởng.
              const mauCua = (key: string) =>
                rubric?.tags_chan.includes(key) ? STATUS_WARN : EDU_BLUE;
              const ocrLocked = truc.key === "ocr" && isDuplicate;
              return (
                <div key={truc.key}>
                  <p className="text-xs text-gray-500 mb-1.5">
                    {truc.nhan}
                    {truc.trong_so > 0 && (
                      <span className="text-gray-300"> · {Math.round(truc.trong_so * 100)}%</span>
                    )}
                    {truc.ai_tick === "admin" && truc.key !== "chan" && (
                      <span style={{ color: STATUS_WARN }}> · admin tự tick</span>
                    )}
                    {/* Trục trọng số 0 (độ mới của notes/link) chỉ để chặn, không cộng điểm — in "+0.000"
                        cạnh nó là đọc thành "tài liệu mới chẳng được gì". */}
                    {typeof gop === "number" && truc.trong_so > 0 && (
                      <span style={{ color: EDU_BLUE }}> · +{gop.toFixed(3)}</span>
                    )}
                  </p>
                  {/* Trục ĐỘ MỚI: hiển thị, KHÔNG tick được (Đợt 12). Danh sách "Tài liệu trùng" ở
                      trên là chỗ điều khiển duy nhất — nút + gắn, nút x gỡ — và nhãn ở đây suy ra từ
                      con trỏ đó. Giữ cả hai đường điều khiển cho cùng một sự thật là để lại một tài
                      liệu vừa có con trỏ vừa mang nhãn "Đề mới", rồi luật "bản trùng khỏi duyệt OCR"
                      nghe theo cái nào cũng sai. Riêng ô bổ nghĩa "Đề cũ" vẫn tick được: nó nói về
                      CỬA SỔ NĂM HỌC, không liên quan gì tới chuyện trùng. */}
                  {truc.key === "do_moi" ? (
                    <div>
                      <p className="text-sm text-gray-700">
                        {truc.tags.find((x) => tagsGui.includes(x.key))?.nhan ?? (
                          <span className="text-gray-400">chưa xác định</span>
                        )}{" "}
                        <span className="text-gray-400 text-xs">
                          — suy từ danh sách &ldquo;Tài liệu trùng&rdquo; ở trên
                        </span>
                      </p>
                      {truc.bo_nghia.length > 0 && (
                        <div className="flex flex-wrap gap-1.5 mt-1.5">
                          {truc.bo_nghia.map((tag) => (
                            <TagChip
                              key={tag.key}
                              nhan={tag.nhan}
                              moTa={tag.mo_ta}
                              bat={tags.includes(tag.key)}
                              khoa={khoaTick}
                              mauBat={mauCua(tag.key)}
                              doiTrang={() => doiTag(truc, tag.key, true)}
                            />
                          ))}
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="flex flex-wrap gap-1.5">
                      {truc.tags.map((tag) => (
                        <TagChip
                          key={tag.key}
                          nhan={tag.nhan}
                          moTa={tag.mo_ta}
                          bat={!ocrLocked && tags.includes(tag.key)}
                          khoa={khoaTick || ocrLocked}
                          mauBat={mauCua(tag.key)}
                          doiTrang={() => doiTag(truc, tag.key, false)}
                        />
                      ))}
                      {truc.bo_nghia.map((tag) => (
                        <TagChip
                          key={tag.key}
                          nhan={tag.nhan}
                          moTa={tag.mo_ta}
                          bat={tags.includes(tag.key)}
                          khoa={khoaTick}
                          mauBat={mauCua(tag.key)}
                          doiTrang={() => doiTag(truc, tag.key, true)}
                        />
                      ))}
                    </div>
                  )}
                  {/* Trục OCR (Đợt 17): admin tự chọn mức sau khi duyệt xong nội dung, theo hướng dẫn
                      chấm ở `truc.mo_ta`. Trạng thái duyệt OCR đứng ngay cạnh để admin biết mình đã
                      đọc hết nội dung chưa — nhưng KHÔNG khoá ô trước sign-off: cổng chặn phê duyệt ở
                      backend đã giữ luật đó. */}
                  {truc.key === "ocr" && (
                    <p className="mt-1.5 text-xs text-gray-500">
                      {isDuplicate
                        ? "Bản trùng không duyệt OCR nên trục này tính 0 điểm."
                        : `Duyệt OCR: ${OCR_SIGNOFF_NHAN[ocrSignoff] ?? ocrSignoff}. ${truc.mo_ta}`}
                    </p>
                  )}
                  {/* Trường người đăng gõ đè lên gợi ý của Gemini — chỉ để đối chiếu với tờ đề,
                      KHÔNG trừ điểm. `*_user IS NOT NULL` đúng bằng "đã đổi gợi ý AI". */}
                  {truc.key === "metadata" && (t?.truong_da_doi.length ?? 0) > 0 && (
                    <p className="mt-1.5 text-xs text-gray-400">
                      Người đăng đã đổi:{" "}
                      {t!.truong_da_doi.map((f) => META_LABELS[f] ?? f).join(", ")}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* ── Khối B: quyết định chi tiền ────────────────────────────────────────────────────── */}
      {coKhoiThuong && (
        <div>
          <p className="text-xs text-gray-500 uppercase tracking-wide mb-3">Thưởng điểm đóng góp</p>
          <div className="border border-gray-100 p-3.5 space-y-3.5">
            {/* Đã cấp — cộng dồn nhiều lượt quyết (Đợt 11). `con_hieu_luc` mới là số người đăng đang
                thật sự giữ; `tong_ghi_so` gồm cả khoản đã thu hồi. Lẫn hai số là panel nói dối. */}
            {t?.da_cap && (
              <div className="text-sm text-gray-700">
                <p>
                  Đã cấp{" "}
                  <span className="font-semibold">{fmtToken(t.da_cap.con_hieu_luc)} token</span>
                  {t.da_cap.so_luot > 1 && (
                    <span className="text-gray-400"> qua {t.da_cap.so_luot} lượt quyết</span>
                  )}
                </p>
                {t.da_cap.co_thu_hoi && (
                  <p className="mt-1 text-xs font-medium" style={{ color: STATUS_WARN }}>
                    Có khoản ĐÃ THU HỒI (ghi sổ {fmtToken(t.da_cap.tong_ghi_so)}).
                  </p>
                )}
                <ul className="mt-1.5 space-y-1 text-xs text-gray-500">
                  {t.da_cap.lich_su.map((g, i) => (
                    <li key={i} style={g.revoked_at ? { textDecoration: "line-through" } : undefined}>
                      {g.granted_tokens >= 0 ? "+" : ""}{fmtToken(g.granted_tokens)} ·{" "}
                      {new Date(g.granted_at).toLocaleString("vi-VN")}
                      {g.suggested_tokens !== null && g.suggested_tokens !== g.granted_tokens && (
                        <> · đề xuất {fmtToken(g.suggested_tokens)}</>
                      )}
                      {g.reason && <> · {LY_DO_TIER[g.reason] ?? g.reason}</>}
                      {g.approval_message && <> — {g.approval_message}</>}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {/* Mức đề xuất + mức thực cấp */}
            {canDecide && (
              <div>
                <p className="text-sm text-gray-700 mb-2">
                  {!coDeXuat ? (
                    <span className="text-gray-400">
                      Loại tài liệu này chưa có mức đề xuất — admin tự quyết.
                    </span>
                  ) : deXuat === null ? (
                    // Nêu ĐÍCH DANH trục còn thiếu thay vì "còn trục chưa có nhãn nào": câu chung chung
                    // bắt admin dò lại từng hàng của khối đánh giá để tìm trục mình quên tick.
                    <span className="text-gray-400">
                      {tenTrucThieu.length > 0
                        ? `Chưa chấm xong: ${tenTrucThieu.join(", ")} — chưa có mức đề xuất.`
                        : "Chưa đủ nhãn để đề xuất mức thưởng."}
                    </span>
                  ) : (
                    <>
                      Hệ thống đề xuất{" "}
                      <span className="font-semibold" style={{ color: EDU_BLUE }}>
                        {fmtToken(deXuat)} token
                      </span>
                      {diem !== null && <span className="text-gray-400"> (điểm {diem.toFixed(3)})</span>}
                    </>
                  )}
                </p>

                {/* Số tiền và lý do đứng CÙNG MỘT HÀNG (10/09/2026): chúng là hai nửa của một quyết
                    định, và khi mức thực cấp lệch mức đề xuất thì lý do là bắt buộc — xếp dọc khiến
                    ô bắt buộc rơi khỏi tầm mắt. Dưới `lg` thì wrap về một cột (DESIGN.md §5). */}
                <div className="flex gap-3 items-start flex-wrap">
                  <label className="text-xs text-gray-500 flex-shrink-0">
                    Thực cấp (token)
                    <input
                      type="number"
                      min={0}
                      max={tran}
                      step={1000}
                      value={mucThucCap}
                      onChange={(e) => setSoTien(Math.trunc(Number(e.target.value) || 0))}
                      className="mt-1 block w-32 text-sm border border-gray-200 px-2 py-1.5 focus:outline-none focus:border-gray-400"
                    />
                    <span className="block mt-1 text-xs text-gray-400">
                      trần {fmtToken(tran)}
                      {daCap > 0 && <> · đã cấp {fmtToken(daCap)}, không hạ được</>}
                    </span>
                  </label>
                  <label className="text-xs text-gray-500 flex-1 min-w-[15rem]">
                    Lý do gửi người đóng góp{" "}
                    {canLyDo ? <span className="text-red-600">(bắt buộc)</span> : "(tuỳ chọn)"}
                    <textarea
                      value={message}
                      onChange={(e) => setMessage(e.target.value)}
                      rows={2}
                      placeholder={
                        lech
                          ? "Vì sao mức thực cấp khác mức đề xuất..."
                          : canLyDo
                            ? "Vì sao cấp token khi chưa chấm xong..."
                            : "Ghi chú cho người đóng góp..."
                      }
                      className="mt-1 w-full text-sm border border-gray-200 p-2 resize-none focus:outline-none focus:border-gray-400"
                    />
                  </label>
                </div>

                {loi && (
                  <p className="mt-1.5 text-xs flex items-start gap-1" style={{ color: STATUS_WARN }}>
                    <AlertCircle size={12} className="mt-0.5 flex-shrink-0" />
                    {loi}
                  </p>
                )}
              </div>
            )}

            {/* Điều kiện chưa đạt — `chanDuyet` là tập con THẬT SỰ khoá nút, phần còn lại chỉ là
                cảnh báo. Đọc từ lượt xem trước khi có: bỏ tick nghi trùng là luật "phải duyệt OCR
                trước" bật lại, và dòng này phải hiện ra ngay chứ không đợi một cú 400. */}
            {chuaDuDieuKien.length > 0 && (
              <ul className="text-xs space-y-0.5" style={{ color: STATUS_WARN }}>
                {chuaDuDieuKien.map((m) => (
                  <li key={m}>
                    {LY_DO_TRUOT[m] ?? m}
                    {(chanDuyetMoi ?? t?.chan_duyet ?? []).includes(m) && (
                      <strong> — chặn phê duyệt</strong>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}
    </>
  );
}

// Thư kháng nghị ĐANG MỞ của một tài liệu (Đợt 14) — mỗi tài liệu có nhiều nhất một thư như vậy.
function openAppeal(doc: ApprovalDocListItem): ApprovalAppeal | null {
  return doc.appeals?.find((a) => a.outcome === null) ?? null;
}

// Câu tooltip của huy hiệu "Kháng nghị", hoặc null nếu không có huy hiệu. Hai ca: thư đang chờ trả lời,
// hoặc tài liệu đang CHỜ DUYỆT mà thư cuối đã được chấp nhận — nó về hàng chờ chính vì lá thư đó, và
// admin phải đọc thư trước khi duyệt lại. Ở view khác, một thư đã chấp nhận từ lâu chỉ là lịch sử.
function appealBadgeTitle(doc: ApprovalDocListItem, view: ApprovalView): string | null {
  if (openAppeal(doc)) return "Người đăng đã gửi kháng nghị — đang chờ trả lời.";
  const letters = doc.appeals ?? [];
  if (view === "pending" && letters[letters.length - 1]?.outcome === "accepted") {
    return "Đã chấp nhận kháng nghị — tài liệu về hàng chờ để duyệt lại. Mở Kiểm tra để đọc thư trước khi quyết.";
  }
  return null;
}

function SignalBadges({ doc, view }: { doc: ApprovalDocListItem; view: ApprovalView }) {
  const appealTitle = appealBadgeTitle(doc, view);
  return (
    <>
      {/* Đứng ĐẦU hàng huy hiệu: kháng nghị là việc có một người thật đang chờ. */}
      {appealTitle && (
        <span
          className="inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium"
          style={{ color: EDU_BLUE, backgroundColor: "#e7f0fa", borderRadius: 3 }}
          title={appealTitle}
        >
          <Mail size={11} /> Kháng nghị
        </span>
      )}
      {/* Huy hiệu bật khi tài liệu này NẰM TRONG một cụm có người khác — không phân biệt vào cụm
          bằng đường nào. `da_go` của thành viên được nói ra vì bản đã gỡ KHÔNG nằm trong danh sách
          nào, admin đi tìm không ra rồi tưởng dữ liệu hỏng; nó cũng là tín hiệu mạnh rằng đây có thể
          là bản đăng lại của thứ vừa bị hạ. */}
      {(doc.thuong?.cum_trung.members.length ?? 0) > 0 && (
        <span
          className="inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium"
          style={{ color: "#b45309", backgroundColor: "#fef3c7", borderRadius: 3 }}
          title={
            `Nằm cùng cụm trùng với ${doc.thuong!.cum_trung.members.length} tài liệu khác` +
            (doc.thuong!.cum_trung.members.some((x) => x.da_go)
              ? " (có bản ĐÃ BỊ GỠ — mở Kiểm tra để xem, có thể là bản đăng lại)"
              : "") +
            ` — mở Kiểm tra để so hai bản gốc. Ngưỡng còn tạm, cần soi bằng mắt trước khi xử lý.`
          }
        >
          {/* Mọi loại đều có cụm trùng từ Đợt 19 — "đề" chỉ đúng với đề thi. */}
          <Copy size={11} /> {doc.doc_type === "exam" ? "Nghi trùng đề" : "Nghi trùng"}
        </span>
      )}
      {doc.school_match?.result === "other" && (
        <span
          className="inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium"
          style={{ color: "#b45309", backgroundColor: "#fef3c7", borderRadius: 3 }}
          title={
            `Header đọc được không khớp tên trường HUS` +
            (doc.school_match.snippet ? `: "${doc.school_match.snippet}"` : "") +
            `. Tín hiệu còn mới, chưa có ca thật nào kiểm chứng — cần soi bằng mắt trước khi xử lý.`
          }
        >
          <Flag size={11} /> Nghi trường khác
        </span>
      )}
      {/* ── Thưởng điểm đóng góp (28/08/2026) ────────────────────────────────────────────────
          Xếp theo mức cần chú ý giảm dần. Huy hiệu "Trùng tệp đã thưởng" phải đứng ĐẦU vì đó là tín
          hiệu farm duy nhất admin có: phép so Jaccard KHÔNG nhận mọi tài liệu đã gỡ làm ứng viên,
          nên vòng "được thưởng → tự gỡ → đăng lại" chỉ lộ ra qua mã băm. Xem `CumTrungMember.qua_hash`
          trong lib/api.ts. */}
      {doc.thuong?.cum_trung.members.some((x) => x.qua_hash && x.da_tung_thuong) && (
        <span
          className="inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium"
          style={{ color: "#b45309", backgroundColor: "#fef3c7", borderRadius: 3 }}
          title={
            "Trùng khít TỪNG BYTE với một tệp ĐÃ ĐƯỢC THƯỞNG (kể cả bản đã gỡ). Phép so OCR " +
            // KHÔNG hứa "duyệt tiếp là thưởng lần nữa": từ Đợt 11 bấm Phê duyệt không tự chi tiền,
            // mức token do admin gõ trong modal. Huy hiệu chỉ nêu sự việc, không nêu hệ quả.
            "không nhận mọi bản đã gỡ làm ứng viên — mở Kiểm tra để xem bản kia đã nhận bao nhiêu."
          }
        >
          <Copy size={11} /> Trùng tệp đã thưởng
        </span>
      )}
      {/* Cùng tín hiệu cho link (Đợt 19): link không có tệp nên không có mã băm, vòng "được thưởng → tự
          gỡ → đăng lại" chỉ lộ ra qua khoá link. Xem `CumTrungMember.qua_link`. */}
      {doc.thuong?.cum_trung.members.some((x) => x.qua_link && x.da_tung_thuong) && (
        <span
          className="inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium"
          style={{ color: "#b45309", backgroundColor: "#fef3c7", borderRadius: 3 }}
          title={
            "Cùng đường link với một link ĐÃ ĐƯỢC THƯỞNG (kể cả bản đã gỡ) — mở Kiểm tra để xem bản kia " +
            "đã nhận bao nhiêu."
          }
        >
          <Link2 size={11} /> Trùng link đã thưởng
        </span>
      )}
      {/* Mức ĐỀ XUẤT, không phải khoản sắp chi: từ Đợt 11 bấm "Phê duyệt" không tự trả tiền nữa,
          admin gõ con số trong modal. Huy hiệu chỉ để lướt danh sách mà ước lượng. */}
      {typeof doc.thuong?.du_kien?.tokens === "number" && (
        <span
          className="inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium"
          style={{ color: EDU_BLUE, backgroundColor: "#e7f0fa", borderRadius: 3 }}
          title={
            `Hệ thống đề xuất ${fmtToken(doc.thuong.du_kien.tokens)} token. Admin quyết mức thực cấp ` +
            "trong modal Chi tiết — đây là tiền thật trả cho Gemini, không phải điểm nội bộ."
          }
        >
          <Coins size={11} /> đề xuất {fmtToken(doc.thuong.du_kien.tokens)}
        </span>
      )}
      {doc.thuong?.da_cap && (
        <span
          className="inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium"
          style={{ color: "#4b5563", backgroundColor: "#f3f4f6", borderRadius: 3 }}
          title={
            `Đã cấp ${fmtToken(doc.thuong.da_cap.con_hieu_luc)} token cho người đăng` +
            (doc.thuong.da_cap.so_luot > 1 ? ` qua ${doc.thuong.da_cap.so_luot} lượt quyết` : "") +
            (doc.thuong.da_cap.co_thu_hoi ? ", trong đó có khoản đã thu hồi" : "") + "."
          }
        >
          <Coins size={11} /> Đã thưởng {fmtToken(doc.thuong.da_cap.con_hieu_luc)}
        </span>
      )}
      {(doc.thuong?.chan_duyet.length ?? 0) > 0 && (
        <span
          className="inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium"
          style={{ color: "#b45309", backgroundColor: "#fef3c7", borderRadius: 3 }}
          title={doc.thuong!.chan_duyet.map((m) => LY_DO_TRUOT[m] ?? m).join(" · ")}
        >
          <AlertCircle size={11} /> Chưa duyệt được
        </span>
      )}
    </>
  );
}

// `px-3.5` khớp `p-3.5` của mọi panel viền gray-100 khác trong modal. Đặt lề lên HÀNG chứ không lên
// khung ngoài, để đường kẻ `border-b` giữa các dòng vẫn chạy hết chiều ngang.
function MetaFieldRow({ label, value }: { label: string; value: string | null }) {
  return (
    <div className="flex gap-3 px-3.5 py-2 border-b border-gray-50 last:border-b-0">
      <span className="text-xs text-gray-500 w-36 flex-shrink-0">{label}</span>
      <span className="text-sm text-gray-800 font-medium">
        {value ?? <span className="text-gray-300 italic">—</span>}
      </span>
    </div>
  );
}

const O_NHAP = "w-full text-sm border border-gray-200 px-2 py-1 focus:outline-none focus:border-gray-400";

/** Khối "Metadata tài liệu": xem, và với ĐỀ THI thì sửa được (lớp admin, migration 067).
 *
 *  Trước lượt này bốn nhãn của trục metadata là "tick không dính": admin bỏ tick "thiếu trường bắt
 *  buộc" thì mức đề xuất lên, nhưng ô metadata vẫn trống — nhãn nói một đằng, dữ liệu một nẻo.
 *
 *  🚨 Lưu là gửi ĐỦ BẢY trường. Backend bật lớp admin bằng MỘT cổng chung che cả bảy (không phải bảy
 *  cờ riêng), nên trường nào không gửi là ngầm xoá. Đổi lại, admin XOÁ được một giá trị sai — với
 *  COALESCE ba tầng thì xoá ô rồi lưu là giá trị cũ hiện lại ngay.
 *
 *  Sửa được ở MỌI trạng thái duyệt: kho có 99 đề đã ký từ đợt nhập cũ và đó đúng là phần metadata
 *  bẩn nhất. Tiền đã cấp không tính lại; nhãn và mức đề xuất thì cập nhật ngay.
 */
function MetadataEditor({
  doc, onSaved,
}: {
  doc: ApprovalDocListItem;
  onSaved: (metadata: Record<string, unknown>, tagsGoiY: string[], at: string | null, by: string | null) => void;
}) {
  const laExam = doc.doc_type === "exam";
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [loi, setLoi] = useState<string | null>(null);
  const [options, setOptions] = useState<ExamOptions | null>(null);

  useEffect(() => { setEditing(false); setLoi(null); }, [doc.id]);

  // Tải danh mục KHI bấm Sửa, không phải lúc mở modal — phần lớn lượt duyệt không sửa metadata.
  useEffect(() => {
    if (!editing || options) return;
    layExamOptions().then(setOptions).catch(() => setOptions(null));
  }, [editing, options]);

  // Đề thi hiện đủ bảy dòng; loại khác đọc documents.metadata (khoá không cố định) nên vẫn lọc ô trống.
  const rows: (readonly [string, string | null])[] = laExam
    ? EXAM_META_FIELDS.map((f) => [f, fmtMetaValue(doc.metadata[f])] as const)
    : Object.entries(doc.metadata)
        .map(([k, v]) => [k, fmtMetaValue(v)] as const)
        .filter(([, v]) => v !== null);

  const moEdit = () => {
    const d: Record<string, string> = {};
    EXAM_META_FIELDS.forEach((f) => { d[f] = fmtMetaValue(doc.metadata[f]) ?? ""; });
    setDraft(d);
    setLoi(null);
    setEditing(true);
  };

  const ghi = (p: Promise<{ metadata: Record<string, unknown>; tags_goi_y: string[]; metadata_edited_at?: string | null; metadata_edited_by?: string | null }>, thatBai: string) => {
    setSaving(true);
    setLoi(null);
    p.then((res) => {
      onSaved(res.metadata, res.tags_goi_y, res.metadata_edited_at ?? null, res.metadata_edited_by ?? null);
      setEditing(false);
    })
      .catch((err) => setLoi(err instanceof Error ? err.message : thatBai))
      .finally(() => setSaving(false));
  };

  const luu = () => {
    const chu = (f: string) => (draft[f] ?? "").trim() || null;
    const phut = (draft.duration_min ?? "").trim();
    if (phut !== "" && !Number.isFinite(Number(phut))) {
      setLoi("Thời gian làm bài phải là một số phút.");
      return;
    }
    const body: DocumentMetadataBody = {
      subject_name: chu("subject_name"),
      academic_year: chu("academic_year"),
      semester: chu("semester"),
      exam_type: chu("exam_type"),
      exam_code: chu("exam_code"),
      duration_min: phut === "" ? null : Number(phut),
      student_track: chu("student_track"),
    };
    ghi(approvalApi.setMetadata(doc.id, body), "Lưu metadata thất bại");
  };

  const hoanTac = () => ghi(approvalApi.resetMetadata(doc.id), "Hoàn tác metadata thất bại");

  // Giá trị đang có mà KHÔNG nằm trong danh mục vẫn phải hiện ra (kho đang có 9 biến thể học kỳ);
  // bỏ nó đi là lặng lẽ đổi dữ liệu của admin ngay lúc họ mở ô chọn.
  const chon = (f: string, danhMuc: string[]) => {
    const hienTai = draft[f] ?? "";
    const ds = danhMuc.includes(hienTai) || hienTai === "" ? danhMuc : [hienTai, ...danhMuc];
    return (
      <select
        value={hienTai}
        onChange={(e) => setDraft({ ...draft, [f]: e.target.value })}
        className={O_NHAP}
      >
        <option value="">— để trống —</option>
        {ds.map((v) => <option key={v} value={v}>{v}</option>)}
      </select>
    );
  };

  const oNhap = (f: string) => {
    if (f === "semester") return chon(f, options?.semesters ?? [...SEMESTERS]);
    if (f === "exam_type") return chon(f, options?.exam_types ?? [...EXAM_TYPES]);
    if (f === "academic_year") {
      // Ô CHỮ chứ không phải ô chọn: đề ngoài cửa sổ 5 năm vẫn phải khai được. "Đề cũ" là một nhãn
      // CHẤM ĐIỂM (`de_cu`), không phải một giá trị bị cấm — xem app/routes/admin.py.
      return (
        <>
          <input
            list="nam-hoc-goi-y" value={draft[f] ?? ""} placeholder="2023-2024"
            onChange={(e) => setDraft({ ...draft, [f]: e.target.value })}
            className={O_NHAP}
          />
          <datalist id="nam-hoc-goi-y">
            {(options?.academic_years ?? []).map((v) => <option key={v} value={v} />)}
          </datalist>
        </>
      );
    }
    return (
      <input
        type={f === "duration_min" ? "number" : "text"}
        min={f === "duration_min" ? 1 : undefined}
        value={draft[f] ?? ""}
        onChange={(e) => setDraft({ ...draft, [f]: e.target.value })}
        className={O_NHAP}
      />
    );
  };

  return (
    <div>
      <div className="flex items-center gap-2 mb-3">
        <p className="text-xs text-gray-500 uppercase tracking-wide">Metadata tài liệu</p>
        {laExam && !editing && (
          <button
            onClick={moEdit}
            className="ml-auto flex items-center gap-1 text-xs font-medium"
            style={{ color: EDU_BLUE }}
          >
            <Pencil size={12} /> Sửa
          </button>
        )}
      </div>

      {editing ? (
        <>
          <div className="border border-gray-100">
            {EXAM_META_FIELDS.map((f) => (
              <div key={f} className="flex items-center gap-3 px-3.5 py-2 border-b border-gray-50 last:border-b-0">
                <span className="text-xs text-gray-500 w-36 flex-shrink-0">{META_LABELS[f] ?? f}</span>
                {oNhap(f)}
              </div>
            ))}
          </div>
          <div className="flex items-center gap-2 mt-2 flex-wrap">
            <button
              onClick={luu}
              disabled={saving}
              className="flex items-center gap-1.5 px-3 py-1.5 text-xs text-white font-medium transition-colors disabled:opacity-50"
              style={{ backgroundColor: EDU_BLUE }}
            >
              {saving ? <Loader2 size={12} className="animate-spin" /> : <Check size={12} />}
              Lưu metadata
            </button>
            <button
              onClick={() => { setEditing(false); setLoi(null); }}
              disabled={saving}
              className="flex items-center gap-1.5 px-3 py-1.5 text-xs text-gray-500 border border-gray-300 hover:bg-gray-50 disabled:opacity-50"
            >
              <X size={12} /> Hủy
            </button>
            {doc.metadata_edited_at && (
              <button
                onClick={hoanTac}
                disabled={saving}
                className="flex items-center gap-1.5 px-3 py-1.5 text-xs border disabled:opacity-50"
                style={{ color: STATUS_WARN, borderColor: "#fde68a", backgroundColor: "#fffbeb" }}
                title="Xoá lớp admin, trả metadata về đúng giá trị AI đọc được / người đăng khai"
              >
                <RotateCcw size={12} /> Hoàn tác về giá trị gốc
              </button>
            )}
          </div>
        </>
      ) : (
        <div className="border border-gray-100">
          {rows.length === 0 ? (
            <p className="text-sm text-gray-400 italic px-3.5 py-2">Không trích được metadata nào.</p>
          ) : (
            rows.map(([k, v]) => <MetaFieldRow key={k} label={META_LABELS[k] ?? k} value={v} />)
          )}
        </div>
      )}

      {doc.metadata_edited_at && (
        <p className="text-xs text-gray-400 mt-2">
          admin <span className="font-medium text-gray-500">{doc.metadata_edited_by ?? "—"}</span>
          {" "}sửa {timeAgo(doc.metadata_edited_at)}
        </p>
      )}
      {loi && <p className="text-xs text-red-600 mt-1">{loi}</p>}
    </div>
  );
}

/** Icon trạng thái nhỏ, dùng chung cho hàng tài liệu và danh sách nghi trùng (10/09/2026).
 *
 *  Bọc trong `<span title>` chứ không đặt `title` lên chính SVG: thuộc tính `title` trên `<svg>` KHÔNG
 *  bật tooltip của trình duyệt (SVG cần phần tử con `<title>`), nên icon sẽ câm. Icon trần không tự
 *  nói được nghĩa — mọi icon ở đây bắt buộc có câu giải thích.
 */
function StatusIcon({
  icon: Icon, color, title, size = 14,
}: {
  icon: React.ElementType; color: string; title: string; size?: number;
}) {
  return (
    <span title={title} aria-label={title} role="img" className="inline-flex flex-shrink-0">
      <Icon size={size} style={{ color }} />
    </span>
  );
}

// Phân nhánh loại tệp — cùng cách nhận diện isImage/isPdf/link/download đã có ở
// documents/DocumentDetailPage.tsx (trang public). Tách ra vì phần xem trước và hàng hành động nay là
// hai component, cả hai cần cùng một kết luận về loại tệp.
function docFileKind(doc: ApprovalDocListItem): {
  kind: "link" | "none" | "image" | "pdf" | "download";
  src: string | null;
} {
  if (doc.doc_type === "link") return { kind: "link", src: doc.url };
  if (!doc.image_url) return { kind: "none", src: null };
  const lowerUrl = doc.image_url.toLowerCase();
  const src = fileUrl(doc.image_url);
  if (IMAGE_EXTS.some((ext) => lowerUrl.endsWith(ext))) return { kind: "image", src };
  if (lowerUrl.endsWith(".pdf")) return { kind: "pdf", src };
  return { kind: "download", src };
}

// Phần NHÌN của khối "Xem tài liệu" — trước đây trang duyệt hoàn toàn không có cách nào mở file/link
// thật, admin chỉ thấy metadata AI trích ra. Giới hạn chiều cao (modal chỉ cao tối đa 90vh, không
// full-viewport như trang public); PDF nhiều trang không đọc được trong khung nhỏ nên hàng hành động
// bên dưới có link mở tab mới. Loại không xem trước được thì trả null — hàng hành động nói nốt.
function DocumentPreview({ doc }: { doc: ApprovalDocListItem }) {
  const { kind, src } = docFileKind(doc);
  if (kind === "image") {
    return <img src={src!} alt="" className="w-full h-64 object-contain bg-gray-50 border border-gray-100" />;
  }
  if (kind === "pdf") {
    return <iframe src={src!} title="Xem trước PDF" className="w-full h-64 border border-gray-100" />;
  }
  return null;
}

/** Hai icon trạng thái OCR, thay cho hai câu chữ cũ (10/09/2026).
 *
 *  `ScanText` = máy đã đọc được chữ chưa · `BadgeCheck` = admin đã duyệt xong nội dung đó chưa. Cố ý
 *  KHÔNG dùng cùng hình tick với danh sách nghi trùng: ở đây nói về tài liệu ĐANG XEM, dưới kia nói
 *  về bản khác.
 *
 *  `stale` là bẫy dễ đọc nhầm: đã có chữ ký duyệt, nhưng ký trên bản OCR cũ ⇒ huy hiệu hổ phách chứ
 *  không phải xanh lá.
 */
function OcrStatusIcons({ doc }: { doc: ApprovalDocListItem }) {
  const trangThai = doc.thuong?.ocr_signoff;
  // Giáo trình/slides chỉ được quét lúc 23:00 giờ VN — nói rõ là "chưa tới lượt", không báo như lỗi.
  const chuaToiLuot = trangThai === "chua_ocr" && doc.doc_type !== "exam";
  const daOcr = trangThai === "chua_sign_off" || trangThai === "stale" || trangThai === "xong";

  return (
    <>
      <StatusIcon
        icon={ScanText}
        color={daOcr ? STATUS_DONE : STATUS_MUTED}
        title={
          daOcr
            ? "Đã có kết quả OCR toàn văn"
            : chuaToiLuot
              ? "Chưa tới lượt OCR (quét lúc 23:00 giờ VN)"
              : "Chưa có kết quả OCR"
        }
      />
      <StatusIcon
        icon={BadgeCheck}
        color={trangThai === "xong" ? STATUS_DONE : trangThai === "stale" ? STATUS_WARN : STATUS_MUTED}
        title={
          trangThai === "xong"
            ? "Admin đã duyệt xong nội dung OCR"
            : trangThai === "stale"
              ? "Đã duyệt nhưng trên bản OCR cũ — phải duyệt lại"
              : trangThai === "chua_sign_off"
                ? "Đã OCR, admin chưa duyệt xong nội dung"
                : "Chưa duyệt nội dung OCR"
        }
      />
    </>
  );
}

/** Hàng hành động dưới phần xem trước: mở tệp gốc, rồi NGAY BÊN PHẢI là link sang trang duyệt OCR và
 *  hai icon trạng thái (10/09/2026 — trước đó hai link nằm hai dòng khác nhau).
 *
 *  Link Duyệt OCR chỉ hiện cho loại CÓ hàng đợi OCR: note/link/other không nằm trong lượt quét nào
 *  nên link chỉ dẫn admin tới một trang trống.
 *
 *  Nối hai tab "Phê duyệt" và "Duyệt OCR" là chủ ý từ Đợt 11: thủ tục là xem có nghi trùng không
 *  TRƯỚC; trùng thì khỏi duyệt OCR, và nút Phê duyệt cũng không đòi.
 */
function DocumentActions({ doc }: { doc: ApprovalDocListItem }) {
  const { kind, src } = docFileKind(doc);
  const coOcr = DOC_TYPES_CO_OCR.includes(doc.doc_type);

  return (
    <div className="mt-2 flex items-center gap-3 flex-wrap">
      {kind === "link" &&
        (src ? (
          <a
            href={src}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-2 px-4 py-2 text-sm text-white font-medium"
            style={{ backgroundColor: EDU_BLUE }}
          >
            <ExternalLink size={14} />
            Mở liên kết
          </a>
        ) : (
          <p className="text-sm text-gray-400 italic">Không có URL đính kèm.</p>
        ))}

      {kind === "none" && <p className="text-sm text-gray-400 italic">Không có tệp đính kèm.</p>}

      {(kind === "image" || kind === "pdf") && (
        <a
          href={src!}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1.5 text-xs font-medium"
          style={{ color: EDU_BLUE }}
        >
          <ExternalLink size={12} /> Mở tài liệu gốc
        </a>
      )}

      {/* Đuôi không xem trước được (docx/zip/code...) — backend ép Content-Disposition: attachment,
          chỉ tải. */}
      {kind === "download" && (
        <a
          href={src!}
          className="inline-flex items-center gap-2 px-4 py-2 text-sm text-white font-medium"
          style={{ backgroundColor: EDU_BLUE }}
        >
          <Download size={14} />
          Tải file
        </a>
      )}

      {coOcr && (
        <>
          <span className="w-px h-4 bg-gray-200" />
          <a
            href={`/admin/review/${doc.id}`}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 text-xs font-medium"
            style={{ color: EDU_BLUE }}
          >
            <ExternalLink size={12} /> Duyệt OCR
          </a>
          <OcrStatusIcons doc={doc} />
        </>
      )}
    </div>
  );
}

/** Một dòng trong danh sách cụm trùng: tên bản (mở tab mới), mức giống, rồi tới chuỗi icon cờ.
 *
 *  TÊN TỆP LÀ LINK (Đợt 12). Đây là thao tác chính của admin ở panel này: mở hai tệp RAW cạnh nhau
 *  rồi tự mắt so xem có phải cùng một tờ đề không. So văn bản OCR không thay được việc đó — OCR chỉ
 *  là cách để máy nghi ngờ. `/files` không lọc `deleted_at` nên bản đã gỡ cũng mở được, và đó là chủ
 *  ý: bản gốc bị gỡ vẫn phải xem lại được.
 *
 *  Thành viên là LINK (Đợt 19) không có tệp — tên mở chính đường link.
 *
 *  🚨 CỘT MỨC GIỐNG có bốn trạng thái, đừng gộp lại:
 *    · `qua_hash` ⇒ icon 1010 (`Binary`), KHÔNG có số. Trùng byte không đi qua phép đo nào, và
 *      con số Jaccard ở đó từng nói sai — 0,9621 trên hai tệp giống hệt nhau, vì MinerU đọc cùng
 *      chuỗi byte ra hai kết quả khác nhau. Nhãn nói mạnh hơn mọi con số.
 *    · `qua_link` ⇒ icon link, KHÔNG có số — cùng khoá link, cũng không có phép đo nào.
 *    · có `score` ⇒ in phần trăm; đó là phép đo THẬT giữa đúng cặp đang hiển thị.
 *    · còn lại ⇒ "—". Cùng cụm mà chưa ai đo đúng cặp này (vào chung qua một thành viên thứ ba, hoặc
 *      admin gắn tay). In 0% ở đây sẽ đọc thành "đo được là không giống chút nào", ngược hẳn sự thật.
 */
function DuplicateRow({ m }: { m: CumTrungMember }) {
  const trangThai =
    m.approval_status === "approved"
      ? { icon: CheckCircle, color: STATUS_DONE, title: "Bản này đã được phê duyệt" }
      : m.approval_status === "rejected"
        ? { icon: XCircle, color: STATUS_DANGER, title: "Bản này đã bị từ chối" }
        : m.approval_status === "pending"
          ? { icon: Clock, color: STATUS_WARN, title: "Bản này còn chờ duyệt" }
          : null;
  const ten = m.file_name ?? m.id;

  return (
    <li className="flex items-center gap-1.5">
      {m.image_url ? (
        <a
          href={fileUrl(m.image_url)}
          target="_blank"
          rel="noopener noreferrer"
          className="truncate min-w-0 hover:underline"
          style={{ color: EDU_BLUE }}
          title="Mở tệp gốc ở tab mới để so hai ảnh"
        >
          {ten}
        </a>
      ) : m.url ? (
        <a
          href={m.url}
          target="_blank"
          rel="noopener noreferrer"
          className="truncate min-w-0 hover:underline"
          style={{ color: EDU_BLUE }}
          title="Mở đường link ở tab mới để so hai link"
        >
          {ten}
        </a>
      ) : (
        <span className="truncate min-w-0" title="Bản này không còn tệp trên đĩa">{ten}</span>
      )}
      {m.qua_hash ? (
        <StatusIcon
          icon={Binary}
          color={EDU_BLUE}
          title="Cùng là một tệp trùng khít byte"
          size={13}
        />
      ) : m.qua_link ? (
        <StatusIcon
          icon={Link2}
          color={EDU_BLUE}
          title="Cùng một đường link (trùng mã Drive/Docs hoặc cùng địa chỉ sau khi bỏ tham số chia sẻ)"
          size={13}
        />
      ) : (
        <span
          className="flex-shrink-0 font-medium tabular-nums"
          title={
            m.score === null
              ? "Cùng cụm trùng, nhưng chưa có phép đo nào giữa đúng hai bản này"
              : "Giống bao nhiêu phần trăm nội dung (so khớp OCR toàn văn)"
          }
        >
          {m.score === null ? "—" : `${Math.round(m.score * 100)}%`}
        </span>
      )}
      {m.la_dau_cum && (
        <StatusIcon
          icon={Zap}
          color={EDU_BLUE}
          title={
            m.khong_tinh_do_moi
              ? "Bản nộp sớm nhất trong cụm, nhưng không tính khi xét độ mới"
              : "Bản nộp sớm nhất trong cụm — đây là bản gốc"
          }
          size={13}
        />
      )}
      {trangThai && (
        <StatusIcon icon={trangThai.icon} color={trangThai.color} title={trangThai.title} size={13} />
      )}
      {m.da_tung_thuong && (
        <>
          <span className="text-gray-300">·</span>
          <StatusIcon icon={Coins} color={STATUS_WARN} title="Bản này đã từng được thưởng token" size={13} />
        </>
      )}
      {m.thuong_da_thu_hoi && (
        <StatusIcon icon={Undo2} color={STATUS_MUTED} title="Khoản thưởng của bản này đã bị thu hồi" size={13} />
      )}
      {m.da_go && (
        <StatusIcon
          icon={EyeOff}
          color={STATUS_MUTED}
          title={
            m.khong_tinh_do_moi
              ? "Bản này đã bị gỡ khi chưa từng được duyệt — không tính khi xét độ mới"
              : "Bản này đã bị gỡ khỏi thư viện"
          }
          size={13}
        />
      )}
    </li>
  );
}

const CUM_RONG: CumTrung = {
  members: [], toi_la_dau_cum: true, tinh_la_ban_dau: true, co_ban_trung_byte: false, co_ban_trung_link: false,
};

/** Khối "Tài liệu trùng", đặt NGAY DƯỚI metadata (10/09/2026).
 *
 *  MỘT MẢNG DUY NHẤT (Đợt 12.5). Trước đợt này panel phải tự gộp ba nguồn rời — `trung_hash` (trùng
 *  byte), `duplicate` (con trỏ Jaccard) và `duplicate_nguoc` (chiều ngược) — và đó chính là thứ người
 *  dùng báo: trong một cụm ba tệp giống hệt nhau chỉ MỘT hàng có nút x, vì hàng kia đến từ đường hash
 *  còn hàng này đến từ đường OCR. Quan hệ nay nằm ở documents.duplicate_group_id, backend trả về một
 *  danh sách thành viên đã đủ cờ, và ở đây chỉ còn việc vẽ.
 *
 *  🚨 NÚT x RỜI KHỎI TỪNG HÀNG, lên thành MỘT nút "Tách khỏi cụm" ở đầu panel. Với cụm, "không trùng"
 *  là lời nói về TÀI LIỆU ĐANG MỞ, không phải về một hàng: cụm không có chiều, nên bấm x trên hàng
 *  của người khác chính là "ghi lén sang tài liệu không nằm trên màn hình" mà Đợt 12 đã cấm.
 */
function DuplicatePanel({
  doc, cum, conTro, onChangeConTro, loi, canDecide,
}: {
  doc: ApprovalDocListItem;
  // Cụm HIỆN HÀNH sau lượt xem trước gần nhất — `doc.thuong.cum_trung` khi admin chưa đụng gì.
  cum: CumTrung | null;
  conTro: ConTroTrung | undefined;
  onChangeConTro: (c: ConTroTrung | undefined) => void;
  loi: string | null;
  canDecide: boolean;
}) {
  const [dangThem, setDangThem] = useState(false);
  const [maNhap, setMaNhap] = useState("");
  // Lỗi do CHÍNH ô nhập bắt được (chuỗi không phải UUID). Phải chặn ở đây chứ không để backend trả
  // 422: `detail` của pydantic là một MẢNG lỗi validation, mà `buildApiError` thì chờ một chuỗi —
  // admin sẽ nhận về một dòng vô nghĩa. Lỗi nghiệp vụ (mã lạ, tự gắn vào mình, đã ở sẵn trong cụm)
  // vẫn là 400 kèm câu tiếng Việt, đi qua prop `loi`.
  const [loiCucBo, setLoiCucBo] = useState<string | null>(null);

  useEffect(() => {
    setDangThem(false);
    setMaNhap("");
    setLoiCucBo(null);
  }, [doc.id]);

  // MỌI loại tài liệu đều có cụm trùng (Đợt 19) — backend chỉ cho gộp với tài liệu CÙNG LOẠI. Chỉ ở
  // tab chờ duyệt mới sửa được; ngoài đó panel là bản đọc.
  const suaDuoc = canDecide;

  // Bấm "Tách khỏi cụm" thì danh sách trống NGAY, không đợi lượt xem trước quay về (300ms hoãn + một
  // vòng mạng). Server rồi cũng trả cụm rỗng cho đúng thao tác đó nên hai bên không thể lệch nhau.
  const daTach = conTro !== undefined && conTro.duplicate_of === null;
  const hienThi: CumTrung = daTach ? CUM_RONG : (cum ?? CUM_RONG);
  const rows = hienThi.members;

  if (rows.length === 0 && !suaDuoc) return null;

  const themMa = () => {
    const ma = maNhap.trim();
    if (!ma) return;
    if (!UUID_RE.test(ma)) {
      setLoiCucBo("Mã không đúng dạng UUID. Chép từ ô mã của tài liệu bên tab kia.");
      return;
    }
    setLoiCucBo(null);
    onChangeConTro({ duplicate_of: ma });
    setDangThem(false);
    setMaNhap("");
  };

  return (
    <div>
      <div className="flex items-center gap-2 mb-3">
        <p className="text-xs text-gray-500 uppercase tracking-wide">Tài liệu trùng</p>
        {/* Từ Đợt 12 mục này KHÔNG còn thuần là báo cáo của máy: nó là chỗ admin XÁC NHẬN. Nút cộng
            mở ô dán UUID — admin tự tìm tài liệu đó ở tab khác rồi chép mã sang. Từ Đợt 19 đây cũng là
            đường gộp thư mục Drive với file bên trong, hay trang chủ với trang con, mà máy không tự gộp. */}
        {suaDuoc && (
          <button
            type="button"
            onClick={() => setDangThem((x) => !x)}
            title="Gộp thêm một tài liệu CÙNG LOẠI vào cụm này — dán mã UUID của bất kỳ bản nào trong cụm của nó"
            className="flex items-center justify-center w-5 h-5 rounded transition-colors"
            style={{ color: EDU_BLUE, backgroundColor: `${EDU_BLUE}14` }}
          >
            <Plus size={13} />
          </button>
        )}
        {suaDuoc && rows.length > 0 && (
          <button
            type="button"
            onClick={() => onChangeConTro({ duplicate_of: null })}
            disabled={hienThi.co_ban_trung_byte || hienThi.co_ban_trung_link}
            title={
              hienThi.co_ban_trung_byte
                ? "Cụm này có bản trùng khít từng byte — đó là sự thật tính thẳng từ mã băm hai tệp, không có cờ nào để xoá"
                : hienThi.co_ban_trung_link
                  ? "Cụm này có link cùng đường dẫn — đó là sự thật tính thẳng từ hai URL, không có cờ nào để xoá"
                  : "Tài liệu đang mở KHÔNG thuộc cụm này — tách nó ra"
            }
            className="ml-auto flex items-center gap-1 px-1.5 py-0.5 text-xs text-gray-400 hover:text-red-600 transition-colors disabled:opacity-40 disabled:cursor-not-allowed disabled:hover:text-gray-400"
          >
            <X size={12} /> Tách khỏi cụm
          </button>
        )}
      </div>

      {dangThem && (
        <div className="mb-2 flex items-center gap-1.5">
          <input
            value={maNhap}
            onChange={(e) => setMaNhap(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && themMa()}
            placeholder="Dán UUID của một tài liệu cùng loại…"
            autoFocus
            className="flex-1 min-w-0 text-xs border border-gray-200 px-2 py-1.5 focus:outline-none focus:border-gray-400 font-mono"
          />
          <button
            type="button"
            onClick={themMa}
            className="px-2.5 py-1.5 text-xs text-white font-medium transition-colors"
            style={{ backgroundColor: EDU_BLUE }}
          >
            Gộp
          </button>
        </div>
      )}

      {(loiCucBo ?? loi) && (
        <p className="mb-2 text-xs" style={{ color: STATUS_DANGER }}>{loiCucBo ?? loi}</p>
      )}

      {rows.length === 0 ? (
        <p className="p-2.5 text-xs italic" style={{ color: "#9ca3af", backgroundColor: "#f9fafb" }}>
          Máy không tìm thấy bản trùng nào.
        </p>
      ) : (
        <div className="p-2.5 text-xs" style={{ color: "#6b7280", backgroundColor: "#f9fafb" }}>
          <ul className="space-y-0.5">
            {rows.map((m) => (
              <DuplicateRow key={m.id} m={m} />
            ))}
          </ul>
          {/* Cụm không có chiều, nên "ai là bản gốc" là một sự thật SUY RA từ mốc nộp chứ không phải
              một mũi tên ai đó vẽ. Nói ra để admin không đi tìm nút đảo chiều. Đợt 19.1: đứng sau đầu
              cụm mà trục độ mới vẫn "mới" là chuyện lạ mắt — nói luôn lý do. */}
          {!hienThi.toi_la_dau_cum && (
            <p className="mt-1.5 text-gray-400">
              {hienThi.tinh_la_ban_dau
                ? "Các bản nộp trước đều đã gỡ khi chưa từng được duyệt, nên tài liệu đang mở vẫn tính là bản đăng đầu tiên."
                : "Tài liệu đang mở nộp sau bản nộp sớm nhất của cụm này."}
            </p>
          )}
        </div>
      )}

      {/* Nói ra rằng quyết định này CHƯA được ghi: nó đi cùng cú bấm Phê duyệt, trong đúng một
          transaction — cùng nếp với mọi thứ khác trên panel. */}
      {suaDuoc && conTro !== undefined && (
        <p className="mt-1.5 text-xs text-gray-400">Thay đổi này được ghi khi bấm Phê duyệt.</p>
      )}
    </div>
  );
}

// Câu chữ cho MÃ trạng thái trong snapshot — cùng bảng với thẻ người đóng góp
// (profile/ContributionsTab.tsx::TRANG_THAI), trừ `ban_tu_go` nói ở ngôi thứ ba.
const SNAPSHOT_STATUS: Record<string, string> = {
  cho_duyet: "Đang chờ duyệt",
  da_duyet: "Đã vào thư viện",
  tu_choi: "Không được duyệt",
  da_go_sau_duyet: "Đã gỡ khỏi thư viện",
  ban_tu_go: "Người đăng đã ngừng chia sẻ",
};

const APPEAL_OUTCOME_LABEL: Record<AppealOutcome, string> = {
  upheld: "Đã giữ nguyên quyết định",
  accepted: "Đã chấp nhận — đưa về Chờ duyệt",
};

// Quyết định BỊ KIỆN, dựng từ thẻ người đăng đã thấy LÚC GỬI — không phải trạng thái hiện tại. Admin có thể
// đã đổi quyết định kể từ đó, và thư "tôi chỉ được 20.000" phải đọc được cạnh đúng con số lúc viết.
// Vẽ phòng thủ từng trường: snapshot là JSON đã lưu, không phải kiểu được bảo đảm.
function AppealSnapshot({ snapshot }: { snapshot: ApprovalAppeal["snapshot"] }) {
  const t = snapshot.thuong;
  const rounds = t?.luot ?? [];
  const last = rounds[rounds.length - 1];
  return (
    <div className="border border-gray-100 bg-gray-50 px-3 py-2 text-xs text-gray-600 space-y-1">
      <p className="text-gray-400 uppercase tracking-wide">Quyết định bị kháng nghị</p>
      <p className="font-medium text-gray-700">
        {SNAPSHOT_STATUS[snapshot.trang_thai ?? ""] ?? snapshot.trang_thai ?? "—"}
      </p>
      {snapshot.ly_do_tu_choi && (
        <p className="whitespace-pre-wrap break-words">Lý do đã báo: {snapshot.ly_do_tu_choi}</p>
      )}
      {t && (
        <p>
          Thưởng còn hiệu lực {fmtToken(t.tong_da_cap)} token
          {t.da_thu_hoi > 0 && <> · đã thu hồi {fmtToken(t.da_thu_hoi)}</>}
          {rounds.length > 1 && <> · {rounds.length} lượt</>}
        </p>
      )}
      {last && last.nhan.length > 0 && <p>Nhãn lượt cuối: {last.nhan.map((n) => n.nhan).join(" · ")}</p>}
      {last?.message && <p className="whitespace-pre-wrap break-words">Lời nhắn lượt cuối: {last.message}</p>}
    </div>
  );
}

function AppealLetterCard({ letter }: { letter: ApprovalAppeal }) {
  const answered = letter.outcome !== null;
  // Thư đang chờ mở sẵn — đó là lý do admin mở modal này. Thư cũ thu gọn.
  const [open, setOpen] = useState(!answered);
  return (
    <div className="border p-3.5" style={{ borderColor: answered ? "#e5e7eb" : EDU_BLUE }}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="w-full flex items-center justify-between gap-3 text-left"
      >
        <span className="min-w-0">
          <span className="block text-sm font-medium text-gray-800 truncate">{letter.subject}</span>
          <span className="block text-xs text-gray-400 mt-0.5">
            Gửi {new Date(letter.sent_at).toLocaleString("vi-VN")} ·{" "}
            {letter.outcome ? APPEAL_OUTCOME_LABEL[letter.outcome] : "Đang chờ trả lời"}
          </span>
        </span>
        {open
          ? <ChevronDown size={14} className="flex-none text-gray-400" />
          : <ChevronRight size={14} className="flex-none text-gray-400" />}
      </button>

      {open && (
        <div className="mt-3 space-y-3">
          <div className="text-xs text-gray-500 space-y-0.5">
            <p><span className="text-gray-400">Người nhận:</span> {APPEAL_RECIPIENT}</p>
            <p className="break-words"><span className="text-gray-400">Tiêu đề:</span> {letter.subject}</p>
          </div>
          <p className="text-sm text-gray-700 whitespace-pre-wrap break-words">{letter.body}</p>
          <AppealSnapshot snapshot={letter.snapshot} />
          {answered && (
            <div className="border-l-2 border-gray-200 pl-3">
              <p className="text-xs text-gray-400">
                Trả lời{letter.replied_by ? ` bởi ${letter.replied_by}` : ""}
                {letter.replied_at ? ` · ${new Date(letter.replied_at).toLocaleString("vi-VN")}` : ""}
                {" "}— người đăng đọc dưới tên {APPEAL_RECIPIENT}
              </p>
              <p className="mt-1 text-sm text-gray-600 whitespace-pre-wrap break-words">{letter.reply}</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// Mọi thư kháng nghị của tài liệu đang mở (Đợt 14), đặt ĐẦU vùng cuộn của modal. Thư đang chờ lên đầu,
// rồi tới thư cũ, mới trước cũ sau.
function AppealSection({ doc }: { doc: ApprovalDocListItem }) {
  const letters = doc.appeals ?? [];
  if (letters.length === 0) return null;
  const ordered = [...letters]
    .reverse()
    .sort((a, b) => Number(a.outcome !== null) - Number(b.outcome !== null));
  return (
    <div>
      <p className="text-xs text-gray-500 uppercase tracking-wide mb-3">Kháng nghị ({letters.length})</p>
      <div className="space-y-2">
        {ordered.map((l) => <AppealLetterCard key={l.id} letter={l} />)}
      </div>
    </div>
  );
}

interface DetailModalProps {
  doc: ApprovalDocListItem;
  busy: boolean;
  canDecide: boolean;
  // Định nghĩa thang chấm điểm, tải một lần ở tab cha. null = chưa tải xong ⇒ panel chưa dựng được
  // ô tick nào, và nút Phê duyệt tạm khoá (thà chờ còn hơn duyệt mù).
  rubric: RewardRubric | null;
  // Tab đang xem. `canDecide` chỉ nói "có phải pending không"; Huỷ duyệt cần biết CỤ THỂ là 'approved'
  // (backend unapprove_document lọc `approval_status = 'approved'`, bấm ở tab 'rejected' sẽ ra 404).
  dangXem: ApprovalView;
  onClose: () => void;
  onApprove: (id: string, quyetDinh: QuyetDinhThuong, conTro: ConTroTrung | undefined) => void;
  onReject: (id: string, reason: string) => void;
  onUnapprove: (id: string, reason: string) => void;
  onAnswerAppeal: (id: string, outcome: AppealOutcome, reply: string) => void;
  onMetadataSaved: (
    id: string, metadata: Record<string, unknown>, tagsGoiY: string[],
    at: string | null, by: string | null,
  ) => void;
}

function DetailModal({
  doc, busy, canDecide, rubric, dangXem, onClose, onApprove, onReject, onUnapprove, onAnswerAppeal,
  onMetadataSaved,
}: DetailModalProps) {
  // Quyết định thưởng do PanelThuong đẩy lên. `setQuyetDinh` có định danh ổn định nên truyền thẳng
  // xuống làm `onChange` được, không sinh vòng lặp render.
  const [quyetDinh, setQuyetDinh] = useState<QuyetDinhThuong | null>(null);
  // Con trỏ trùng admin đang chọn. `undefined` = chưa đụng vào danh sách ⇒ cú Phê duyệt KHÔNG gửi
  // trường `duplicate_of`, kết luận của máy giữ nguyên và những lượt so trùng sau vẫn đổi được nó.
  // Gửi kèm mọi lượt (kể cả khi chỉ echo lại con trỏ đang có) là mỗi cú duyệt đều đóng dấu người
  // quyết, và tài liệu đó vĩnh viễn nằm ngoài tầm của so trùng tự động — xem app/dedup.py.
  const [conTro, setConTro] = useState<ConTroTrung | undefined>(undefined);
  const [rejectMode, setRejectMode] = useState(false);
  const [rejectReason, setRejectReason] = useState("");
  const [unapproveMode, setUnapproveMode] = useState(false);
  const [unapproveReason, setUnapproveReason] = useState("");
  // Trả lời kháng nghị (Đợt 14) — chỉ ở hộp thư kháng nghị, và chỉ khi còn thư đang mở.
  const [appealReply, setAppealReply] = useState("");
  const answering = dangXem === "appeal" && openAppeal(doc) !== null;
  // Mốc "metadata vừa đổi" cho PanelThuong nạp lại nhãn máy — xem prop `metaVersion` ở đó.
  const [metaVersion, setMetaVersion] = useState(0);
  const cfg = DOC_TYPE_CONFIG[doc.doc_type] ?? DOC_TYPE_CONFIG.other;
  // Ưu tiên con số panel vừa tính theo bộ tag ĐANG TICK; danh sách chỉ tính một lần bằng tag máy
  // tick sẵn nên nó đứng yên khi admin bỏ tick nghi trùng — mà chính nhãn đó là lối thoát của luật
  // "đề thi phải duyệt OCR trước khi phê duyệt".
  const chanDuyet = quyetDinh?.chanDuyet ?? doc.thuong?.chan_duyet ?? [];
  // Cụm mà backend vừa tính thử — chưa có lượt xem trước nào thì vẽ theo dữ liệu của danh sách.
  const cumHienTai = quyetDinh?.cumTrung ?? doc.thuong?.cum_trung ?? null;
  // Modal thường unmount khi đóng, nhưng đặt lại theo `doc.id` cho chắc — cùng nếp `PanelThuong`.
  // Mang một con trỏ của tài liệu khác sang là ghi vào đúng hồ sơ không nằm trên màn hình.
  useEffect(() => setConTro(undefined), [doc.id]);

  const handleReject = () => {
    if (rejectReason.trim()) onReject(doc.id, rejectReason.trim());
  };

  const handleUnapprove = () => {
    if (unapproveReason.trim()) onUnapprove(doc.id, unapproveReason.trim());
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ backgroundColor: "rgba(0,0,0,0.4)" }}>
      <div className="bg-white w-full max-w-2xl max-h-[90vh] flex flex-col shadow-2xl">
        <div className="flex items-start justify-between p-5 border-b border-gray-100">
          <div className="flex items-start gap-3">
            <div className="p-2.5" style={{ backgroundColor: cfg.bg }}>
              <cfg.icon size={18} style={{ color: cfg.color }} />
            </div>
            <div>
              <p className="text-xs text-gray-400 mb-0.5">{cfg.label}</p>
              <p className="font-semibold text-gray-800 text-sm leading-snug max-w-md">{doc.file_name ?? "(không có tên tệp)"}</p>
              {/* Ngày giờ ĐẦY ĐỦ, không phải "3 ngày trước" (10/09/2026): hàng danh sách bên ngoài đã
                  nói khoảng cách thời gian rồi, còn ở đây admin cần con số thật để đối chiếu với năm
                  học ghi trên tờ đề. */}
              <p className="text-xs text-gray-400 mt-1">
                Gửi bởi <span className="font-medium text-gray-600">{doc.uploaded_by?.name ?? doc.uploaded_by?.username ?? "—"}</span>
                {" "}· {new Date(doc.uploaded_at).toLocaleString("vi-VN")}
              </p>
              <p className="text-xs text-gray-400 mt-0.5">
                Môn: <span className="font-medium text-gray-600">{doc.course.name} ({doc.course.code})</span>
              </p>
              <div className="flex items-center gap-1.5 mt-1.5">
                <SignalBadges doc={doc} view={dangXem} />
              </div>
            </div>
          </div>
          <button onClick={onClose} className="p-1 text-gray-400 hover:text-gray-600 transition-colors">
            <X size={18} />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-5">
          <AppealSection doc={doc} />

          <div>
            <p className="text-xs text-gray-500 uppercase tracking-wide mb-3">Xem tài liệu</p>
            <DocumentPreview doc={doc} />
            <DocumentActions doc={doc} />
          </div>

          {doc.description && (
            <div>
              <p className="text-xs text-gray-500 uppercase tracking-wide mb-2">Mô tả</p>
              <p className="text-sm text-gray-700">{doc.description}</p>
            </div>
          )}

          <MetadataEditor
            doc={doc}
            onSaved={(metadata, tagsGoiY, at, by) => {
              onMetadataSaved(doc.id, metadata, tagsGoiY, at, by);
              setMetaVersion((v) => v + 1);
            }}
          />

          {/* Ngay dưới metadata: bản trùng là thứ phải soi TRƯỚC khi quyết chi tiền, không phải sau.
              Từ Đợt 12 đây cũng là chỗ ĐIỀU KHIỂN trục độ mới, nên nó phải đứng trên panel thưởng. */}
          <DuplicatePanel
            doc={doc}
            cum={cumHienTai}
            conTro={conTro}
            onChangeConTro={setConTro}
            loi={quyetDinh?.loiConTro ?? null}
            canDecide={canDecide}
          />

          {/* Sát ngay trên vùng nút bấm, và SAU khối metadata — vì metadata là một trong bốn trục. */}
          <PanelThuong
            doc={doc} rubric={rubric} canDecide={canDecide} conTro={conTro}
            metaVersion={metaVersion} onChange={setQuyetDinh}
          />

          {rejectMode && (
            <div className="border border-red-100 bg-red-50 p-4">
              <p className="text-xs text-red-700 font-semibold uppercase tracking-wide mb-2">Lý do từ chối</p>
              <textarea
                value={rejectReason}
                onChange={(e) => setRejectReason(e.target.value)}
                placeholder="Nhập lý do từ chối tài liệu này..."
                rows={3}
                className="w-full text-sm border border-red-200 p-2.5 resize-none focus:outline-none focus:border-red-400 bg-white"
              />
            </div>
          )}

          {/* Huỷ duyệt là MỘT CHIỀU — nói thẳng ra trước khi admin gõ lý do, đừng để họ biết sau. */}
          {unapproveMode && (
            <div className="border p-4" style={{ borderColor: "#fde68a", backgroundColor: "#fffbeb" }}>
              <p className="text-xs font-semibold uppercase tracking-wide mb-2" style={{ color: "#b45309" }}>
                Lý do huỷ duyệt
              </p>
              <textarea
                value={unapproveReason}
                onChange={(e) => setUnapproveReason(e.target.value)}
                placeholder="Vì sao tài liệu này không còn được duyệt..."
                rows={3}
                className="w-full text-sm p-2.5 resize-none focus:outline-none bg-white"
                style={{ borderWidth: 1, borderStyle: "solid", borderColor: "#fcd34d" }}
              />
              <p className="mt-2 text-xs leading-snug" style={{ color: "#b45309" }}>
                Tài liệu sẽ bị ẩn khỏi thư viện và <strong>chỉ quay lại được nếu người đăng kháng nghị và
                được chấp nhận</strong>. Thưởng đã cấp bị thu hồi.
              </p>
            </div>
          )}

          {answering && (
            <div className="border p-4" style={{ borderColor: `${EDU_BLUE}40`, backgroundColor: "#f5f9fd" }}>
              <p className="text-xs font-semibold uppercase tracking-wide mb-2" style={{ color: EDU_BLUE }}>
                Trả lời kháng nghị
              </p>
              <textarea
                value={appealReply}
                onChange={(e) => setAppealReply(e.target.value)}
                placeholder={`Người đăng đọc câu này trên thẻ tài liệu, dưới tên ${APPEAL_RECIPIENT}...`}
                rows={4}
                className="w-full text-sm p-2.5 resize-none focus:outline-none bg-white"
                style={{ borderWidth: 1, borderStyle: "solid", borderColor: `${EDU_BLUE}40` }}
              />
              <p className="mt-2 text-xs leading-snug text-gray-500">
                <strong>Giữ nguyên</strong>: tài liệu không đổi, và người đăng không kháng nghị lại được quyết
                định này. <strong>Chấp nhận</strong>: tài liệu về Chờ duyệt kèm nhãn Kháng nghị (hiện lại trong
                thư viện nếu đang bị gỡ) để bạn duyệt lại ở đó; thưởng còn hiệu lực được giữ nguyên.
              </p>
            </div>
          )}
        </div>

        <div className="p-5 border-t border-gray-100 flex flex-wrap items-center justify-end gap-3">
          {answering ? (
            <>
              <button
                onClick={onClose}
                className="px-4 py-2 text-sm border border-gray-200 text-gray-600 hover:bg-gray-50 transition-colors"
              >
                Đóng
              </button>
              <button
                onClick={() => onAnswerAppeal(doc.id, "upheld", appealReply.trim())}
                disabled={!appealReply.trim() || busy}
                className="flex items-center gap-2 px-4 py-2 text-sm border border-gray-300 text-gray-700 hover:bg-gray-50 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {busy ? <Loader2 size={14} className="animate-spin" /> : <XCircle size={14} />}
                Giữ nguyên quyết định
              </button>
              <button
                onClick={() => onAnswerAppeal(doc.id, "accepted", appealReply.trim())}
                disabled={!appealReply.trim() || busy}
                className="flex items-center gap-2 px-4 py-2 text-sm text-white font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                style={{ backgroundColor: EDU_BLUE }}
              >
                {busy ? <Loader2 size={14} className="animate-spin" /> : <Undo2 size={14} />}
                Chấp nhận · đưa về Chờ duyệt
              </button>
            </>
          ) : !canDecide ? (
            // Đang xem danh sách approved/rejected (không phải pending) — Duyệt/Từ chối chỉ hợp lệ
            // trên tài liệu pending (backend approve_document/reject_document đều lọc approval_status
            // = 'pending', bấm ở đây sẽ ra 404).
            //
            // Đợt 9: tab 'approved' có thêm "Huỷ duyệt" — ĐƯỜNG GỠ DUY NHẤT qua giao diện cho tài liệu
            // đã duyệt, vì Đợt 8 đã khoá luôn quyền tự gỡ của chủ đề thi.
            !unapproveMode ? (
              <>
                {dangXem === "approved" && (
                  <button
                    onClick={() => setUnapproveMode(true)}
                    disabled={busy}
                    className="flex items-center gap-2 px-4 py-2 text-sm border transition-colors disabled:opacity-50"
                    style={{ borderColor: "#fcd34d", color: "#b45309" }}
                  >
                    <Undo2 size={14} />
                    Huỷ duyệt
                  </button>
                )}
                <button
                  onClick={onClose}
                  className="px-4 py-2 text-sm border border-gray-200 text-gray-600 hover:bg-gray-50 transition-colors"
                >
                  Đóng
                </button>
              </>
            ) : (
              <>
                <button
                  onClick={() => setUnapproveMode(false)}
                  disabled={busy}
                  className="px-4 py-2 text-sm border border-gray-200 text-gray-600 hover:bg-gray-50 transition-colors disabled:opacity-50"
                >
                  Hủy
                </button>
                <button
                  onClick={handleUnapprove}
                  disabled={!unapproveReason.trim() || busy}
                  className="flex items-center gap-2 px-4 py-2 text-sm text-white font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                  style={{ backgroundColor: "#b45309" }}
                >
                  {busy ? <Loader2 size={14} className="animate-spin" /> : <Undo2 size={14} />}
                  Xác nhận huỷ duyệt
                </button>
              </>
            )
          ) : !rejectMode ? (
            <>
              <button
                onClick={() => setRejectMode(true)}
                disabled={busy}
                className="flex items-center gap-2 px-4 py-2 text-sm border border-red-200 text-red-600 hover:bg-red-50 transition-colors disabled:opacity-50"
              >
                <XCircle size={14} />
                Từ chối
              </button>
              {/* Chặn ở FE cho admin biết TRƯỚC vì sao chưa bấm được; backend chặn lại lần nữa
                  (mọi phép kiểm ở đó nằm trong cùng transaction với cú duyệt). */}
              <button
                onClick={() => quyetDinh && onApprove(doc.id, quyetDinh, conTro)}
                disabled={
                  busy || !quyetDinh || quyetDinh.loi !== null || quyetDinh.loiConTro !== null
                  || chanDuyet.length > 0
                }
                title={
                  chanDuyet.length > 0
                    ? chanDuyet.map((m) => LY_DO_TRUOT[m] ?? m).join(" · ")
                    : (quyetDinh?.loi ?? quyetDinh?.loiConTro ?? undefined)
                }
                className="flex items-center gap-2 px-4 py-2 text-sm text-white font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                style={{ backgroundColor: EDU_BLUE }}
              >
                {busy ? <Loader2 size={14} className="animate-spin" /> : <CheckCircle size={14} />}
                {quyetDinh && quyetDinh.granted_tokens > 0
                  ? `Phê duyệt + ${fmtToken(quyetDinh.granted_tokens)} token`
                  : "Phê duyệt"}
              </button>
            </>
          ) : (
            <>
              <button
                onClick={() => setRejectMode(false)}
                disabled={busy}
                className="px-4 py-2 text-sm border border-gray-200 text-gray-600 hover:bg-gray-50 transition-colors disabled:opacity-50"
              >
                Hủy
              </button>
              <button
                onClick={handleReject}
                disabled={!rejectReason.trim() || busy}
                className="flex items-center gap-2 px-4 py-2 text-sm text-white font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                style={{ backgroundColor: "#dc2626" }}
              >
                {busy ? <Loader2 size={14} className="animate-spin" /> : <XCircle size={14} />}
                Xác nhận từ chối
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

/**
 * Tab "Phê duyệt Tài liệu": gate "admin xác nhận tay" cho việc TÍNH ĐIỂM ĐÓNG GÓP sau này (CHƯA làm —
 * chỉ ghi trạng thái duyệt, xem migration local_055, app/routes/admin.py). Tài liệu 'pending' VẪN hiển
 * thị/tìm kiếm được bình thường cho sinh viên khác — đây KHÔNG phải hàng đợi kiểm duyệt chặn hiển thị.
 *
 * Trước đây file này là UI mẫu 100% (mảng hardcode, không gọi backend nào) — nay nối vào
 * approvalApi thật, cùng khuôn ocr-review-tab.tsx đang dùng.
 */
export function ApprovalTab() {
  const [docs, setDocs] = useState<ApprovalDocListItem[] | null>(null);
  const [counts, setCounts] = useState<Record<ApprovalView, number>>({
    pending: 0, approved: 0, rejected: 0, appeal: 0,
  });
  const [error, setError] = useState<string | null>(null);
  // Tài liệu vừa huỷ duyệt RỜI khỏi tab đang xem ngay lập tức, nên nếu không báo một dòng thì admin
  // không nhận được phản hồi nào về khoản token vừa thu hồi.
  const [thongBao, setThongBao] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [filterType, setFilterType] = useState<string>("all");
  // Trạng thái đang xem: mặc định "pending" (hàng đợi duyệt), nhưng tài liệu đã quyết cũng cần mở lại
  // được — xem các thẻ số liệu bên dưới, bấm được để đổi statusFilter thay vì chỉ hiển thị.
  const [statusFilter, setStatusFilter] = useState<ApprovalView>("pending");
  // id đang chờ phản hồi approve/reject — chặn double-click + hiện spinner đúng chỗ.
  const [busyId, setBusyId] = useState<string | null>(null);
  // Thang chấm điểm — tải MỘT LẦN cho cả tab. Nguồn duy nhất là backend (app/reward_rubric.py);
  // hardcode ở đây nghĩa là mỗi lần chỉnh trọng số bằng .env phải deploy lại frontend.
  const [rubric, setRubric] = useState<RewardRubric | null>(null);

  useEffect(() => {
    approvalApi.rewardRubric().then(setRubric).catch(() => setRubric(null));
  }, []);

  const load = () => {
    setDocs(null);
    setError(null);
    approvalApi
      .documents(statusFilter)
      .then((res) => { setDocs(res.documents); setCounts(res.counts); })
      .catch((err) => setError(err instanceof Error ? err.message : "Không tải được danh sách"));
  };

  useEffect(load, [statusFilter]);

  const selectedDoc = docs?.find((d) => d.id === selectedId) ?? null;

  const handleApprove = (id: string, q: QuyetDinhThuong, conTro: ConTroTrung | undefined) => {
    setBusyId(id);
    setThongBao(null);
    approvalApi
      .approve(id, {
        tags: q.tags,
        granted_tokens: q.granted_tokens,
        approval_message: q.approval_message.trim() || null,
        // Trải `conTro` chứ không gán thẳng `duplicate_of`: bỏ trống thì khoá này KHÔNG có trong
        // body, đúng nghĩa "admin không đụng vào danh sách trùng" — xem `ConTroTrung`.
        ...conTro,
      })
      .then((res) => {
        setDocs((prev) => (prev ?? []).filter((d) => d.id !== id));
        setCounts((c) => ({ ...c, pending: Math.max(0, c.pending - 1), approved: c.approved + 1 }));
        setSelectedId(null);
        // Tài liệu vừa duyệt RỜI khỏi tab đang xem ngay, nên nếu không báo một dòng thì admin không
        // nhận được phản hồi nào về khoản token vừa quyết.
        setThongBao(
          res.granted_tokens > 0
            ? `Đã duyệt và cấp ${fmtToken(res.granted_tokens)} token cho người đăng.`
            : "Đã duyệt, không cấp thưởng.",
        );
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Duyệt thất bại"))
      .finally(() => setBusyId(null));
  };

  const handleReject = (id: string, reason: string) => {
    setBusyId(id);
    setThongBao(null);
    approvalApi
      .reject(id, reason)
      .then((res) => {
        setDocs((prev) => (prev ?? []).filter((d) => d.id !== id));
        setCounts((c) => ({ ...c, pending: Math.max(0, c.pending - 1), rejected: c.rejected + 1 }));
        setSelectedId(null);
        // Chỉ xảy ra với tài liệu về hàng chờ sau khi chấp nhận kháng nghị mà vẫn đang mang thưởng.
        if (res.thu_hoi_ghi_so > 0) {
          setThongBao(`Đã từ chối và thu hồi ${res.thu_hoi_ghi_so.toLocaleString()} token.`);
        }
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Từ chối thất bại"))
      .finally(() => setBusyId(null));
  };

  const handleUnapprove = (id: string, reason: string) => {
    setBusyId(id);
    setThongBao(null);
    approvalApi
      .unapprove(id, reason)
      .then((res) => {
        setDocs((prev) => (prev ?? []).filter((d) => d.id !== id));
        setCounts((c) => ({ ...c, approved: Math.max(0, c.approved - 1), rejected: c.rejected + 1 }));
        setSelectedId(null);
        setThongBao(
          res.thu_hoi_ghi_so > 0
            ? `Đã huỷ duyệt và thu hồi ${res.thu_hoi_ghi_so.toLocaleString()} token.`
            :"Đã huỷ duyệt. Tài liệu này chưa từng được cấp thưởng nên không có gì để thu hồi.",
        );
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Huỷ duyệt thất bại"))
      .finally(() => setBusyId(null));
  };

  // Trả lời kháng nghị (Đợt 14). Chấp nhận thì tài liệu đổi view (sang Chờ duyệt) và số đếm của ba ô
  // cùng đổi, nên tải lại cả danh sách thay vì tự vá từng ô.
  const handleAnswerAppeal = (id: string, outcome: AppealOutcome, reply: string) => {
    setBusyId(id);
    setThongBao(null);
    approvalApi
      .answerAppeal(id, outcome, reply)
      .then(() => {
        setSelectedId(null);
        setThongBao(
          outcome === "accepted"
            ? "Đã chấp nhận kháng nghị. Tài liệu đã về Chờ duyệt — duyệt lại ở đó."
            : "Đã trả lời người đăng và giữ nguyên quyết định.",
        );
        load();
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Trả lời kháng nghị thất bại"))
      .finally(() => setBusyId(null));
  };

  // Gộp tại chỗ sau khi lưu metadata. 🚨 KHÔNG gọi `load()`: nó mở đầu bằng `setDocs(null)` nên
  // `selectedDoc` thành null và modal đang mở đóng ngay dưới tay admin.
  const handleMetadataSaved = (
    id: string, metadata: Record<string, unknown>, tagsGoiY: string[],
    at: string | null, by: string | null,
  ) => {
    setDocs((prev) =>
      (prev ?? []).map((d) =>
        d.id === id
          ? {
              ...d, metadata, metadata_edited_at: at, metadata_edited_by: by,
              thuong: d.thuong ? { ...d.thuong, tags_goi_y: tagsGoiY } : d.thuong,
            }
          : d,
      ),
    );
  };

  const filtered = (docs ?? []).filter((d) => filterType === "all" || d.doc_type === filterType);
  const docTypeCounts: Record<string, number> = { all: (docs ?? []).length };
  (docs ?? []).forEach((d) => { docTypeCounts[d.doc_type] = (docTypeCounts[d.doc_type] ?? 0) + 1; });

  return (
    <div className="space-y-5">
      {selectedDoc && (
        <DetailModal
          doc={selectedDoc}
          busy={busyId === selectedDoc.id}
          canDecide={statusFilter === "pending"}
          rubric={rubric}
          dangXem={statusFilter}
          onClose={() => setSelectedId(null)}
          onApprove={handleApprove}
          onReject={handleReject}
          onUnapprove={handleUnapprove}
          onAnswerAppeal={handleAnswerAppeal}
          onMetadataSaved={handleMetadataSaved}
        />
      )}

      {error && (
        <div className="flex items-center gap-2 bg-red-50 border border-red-200 text-red-700 text-sm px-4 py-3">
          <AlertCircle size={14} /> {error}
        </div>
      )}

      {thongBao && (
        <div
          className="flex items-center justify-between gap-2 text-sm px-4 py-3"
          style={{ backgroundColor: "#fffbeb", border: "1px solid #fde68a", color: "#b45309" }}
        >
          <span className="flex items-center gap-2">
            <Undo2 size={14} /> {thongBao}
          </span>
          <button onClick={() => setThongBao(null)} className="text-xs underline">
            Ẩn
          </button>
        </div>
      )}

      {/* Stats row — số THẬT từ backend (counts.pending/approved/rejected), không phải đếm mảng local.
          Bấm được để đổi statusFilter (chốt 24/08/2026) — cần mở lại tài liệu ĐÃ duyệt/từ chối. */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        {(
          [
            { key: "pending", label: "Chờ duyệt", value: counts.pending, color: "#f59e0b" },
            { key: "approved", label: "Đã phê duyệt", value: counts.approved, color: "#16a34a" },
            { key: "rejected", label: "Đã từ chối", value: counts.rejected, color: "#dc2626" },
            // Hộp thư kháng nghị (Đợt 14): số thư ĐANG MỞ, bất kể trạng thái duyệt của tài liệu.
            { key: "appeal", label: "Kháng nghị", value: counts.appeal, color: EDU_BLUE },
          ] as const
        ).map((s) => (
          <button
            key={s.key}
            onClick={() => setStatusFilter(s.key)}
            className="text-left bg-white border p-4 transition-colors"
            style={{ borderColor: statusFilter === s.key ? s.color : "#e5e7eb" }}
          >
            <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">{s.label}</p>
            <p className="text-2xl font-bold" style={{ color: s.color }}>{s.value}</p>
          </button>
        ))}
      </div>

      <div className="bg-white border border-gray-200">
        <div className="flex items-center gap-1 p-4 border-b border-gray-100 flex-wrap">
          <span className="text-xs text-gray-500 uppercase tracking-wide mr-2">Lọc:</span>
          {(["all", "exam", "book", "slides", "note", "link", "other"] as const).map((type) => {
            const count = docTypeCounts[type] ?? 0;
            const label = type === "all" ? "Tất cả" : DOC_TYPE_CONFIG[type].label;
            return (
              <button
                key={type}
                onClick={() => setFilterType(type)}
                className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium border transition-all"
                style={{
                  borderColor: filterType === type ? EDU_BLUE : "#e5e7eb",
                  backgroundColor: filterType === type ? EDU_BLUE : "transparent",
                  color: filterType === type ? "white" : "#6b7280",
                }}
              >
                {label}
                <span
                  className="inline-flex items-center justify-center w-4 h-4 text-xs"
                  style={{
                    backgroundColor: filterType === type ? "rgba(255,255,255,0.25)" : "#f3f4f6",
                    color: filterType === type ? "white" : "#6b7280",
                    borderRadius: 2,
                  }}
                >
                  {count}
                </span>
              </button>
            );
          })}
        </div>

        {docs === null ? (
          <div className="flex flex-col items-center justify-center py-16 text-gray-400">
            <Loader2 size={28} className="animate-spin mb-3" />
            <p className="text-sm">Đang tải...</p>
          </div>
        ) : filtered.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-16 text-gray-400">
            <CheckCircle size={40} className="mb-3 text-green-400" />
            <p className="text-sm font-medium text-gray-500">
              {statusFilter === "pending"
                ? "Không có tài liệu nào cần duyệt"
                : statusFilter === "appeal"
                  ? "Không có kháng nghị nào đang chờ trả lời"
                  : "Không có tài liệu nào ở trạng thái này"}
            </p>
            <p className="text-xs text-gray-400 mt-1">Tất cả tài liệu trong danh mục này đã được xử lý</p>
          </div>
        ) : (
          <div className="divide-y divide-gray-50">
            {filtered.map((doc) => {
              const cfg = DOC_TYPE_CONFIG[doc.doc_type] ?? DOC_TYPE_CONFIG.other;

              return (
                <div key={doc.id} className="transition-colors hover:bg-gray-50/60">
                  <div className="flex items-center gap-4 px-4 py-3.5">
                    <div className="flex-shrink-0 p-2" style={{ backgroundColor: cfg.bg }}>
                      <cfg.icon size={16} style={{ color: cfg.color }} />
                    </div>

                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 mb-0.5 flex-wrap">
                        <span
                          className="text-xs font-medium px-1.5 py-0.5"
                          style={{ backgroundColor: cfg.bg, color: cfg.color }}
                        >
                          {cfg.label}
                        </span>
                        <SignalBadges doc={doc} view={statusFilter} />
                      </div>
                      <p className="text-sm font-semibold text-gray-800 truncate">{doc.file_name ?? "(không có tên tệp)"}</p>
                      {statusFilter === "appeal" && openAppeal(doc) && (
                        <p className="text-xs text-gray-500 truncate mt-0.5">“{openAppeal(doc)!.subject}”</p>
                      )}
                      <div className="flex items-center gap-3 mt-0.5">
                        <span className="flex items-center gap-1 text-xs text-gray-400">
                          <BookOpen size={10} />
                          {doc.course.code}
                        </span>
                        <span className="flex items-center gap-1 text-xs text-gray-400">
                          <User size={10} />
                          {doc.uploaded_by?.name ?? doc.uploaded_by?.username ?? "—"}
                        </span>
                        <span className="flex items-center gap-1 text-xs text-gray-400">
                          <Clock size={10} />
                          {timeAgo(doc.uploaded_at)}
                        </span>
                        <span className="flex items-center gap-1 text-xs text-gray-400">
                          <Calendar size={10} />
                          {new Date(doc.uploaded_at).toLocaleDateString("vi-VN")}
                        </span>
                      </div>
                    </div>

                    <div className="flex items-center gap-2 flex-shrink-0">
                      {/* Đường DUY NHẤT tới quyết định duyệt/từ chối (10/09/2026). Hàng danh sách
                          từng có nút Duyệt/Từ chối riêng, nhưng từ Đợt 11 một cú duyệt kèm cả quyết
                          định thưởng (nhãn chất lượng + mức token thực cấp + lý do khi lệch mức đề
                          xuất) — hàng danh sách không có chỗ nhập những thứ đó. */}
                      <button
                        onClick={() => setSelectedId(doc.id)}
                        className="flex items-center gap-1 px-2.5 py-1.5 text-xs border transition-colors"
                        style={{ borderColor: EDU_BLUE, color: EDU_BLUE }}
                      >
                        <Eye size={12} />
                        Kiểm tra
                      </button>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
