import { useState } from "react";
import { ExternalLink, Eye, EyeOff, PackageOpen, Search } from "lucide-react";
import type {
  AppealLetter, AppealOutcome, DongGopCuaToi, DongGopResponse, NhanThuong, TrangThaiDongGop,
} from "../lib/api";
import { DOC_TYPE_BADGE, DOC_TYPE_LABELS } from "../app/components/docTypeMeta";
import { rewardHeadline, separateRevokeReason, showsRevokedMarker } from "./rewardBlock";
import { APPEAL_RECIPIENT } from "./appeal";
import { AppealComposer } from "./AppealComposer";
import { IconButton } from "./IconButton";

const EDU_BLUE = "#0056b3";

// Câu chữ cho MÃ trạng thái do backend quyết (app/routes/contributions.py::_trang_thai). Backend cố ý
// trả mã chứ không trả câu — cùng nếp `LY_DO_TRUOT` bên panel duyệt.
//
// 🚨 `ban_tu_go` phải đọc TRUNG TÍNH: đó là việc chính người dùng đã làm, không phải một phán quyết.
const TRANG_THAI: Record<TrangThaiDongGop, { nhan: string; mau: string; nen: string; y: string }> = {
  cho_duyet: {
    nhan: "Đang chờ duyệt", mau: "#6b7280", nen: "#6b728012",
    y: "Tài liệu đã nhận. Admin sẽ xem và quyết định trong thời gian tới.",
  },
  da_duyet: {
    nhan: "Đã vào thư viện", mau: "#16a34a", nen: "#16a34a12",
    y: "Tài liệu đang hiển thị công khai và chatbot đọc được nó.",
  },
  tu_choi: {
    nhan: "Không được duyệt", mau: "#dc2626", nen: "#dc262612",
    y: "Tài liệu không vào thư viện.",
  },
  da_go_sau_duyet: {
    nhan: "Đã gỡ khỏi thư viện", mau: "#dc2626", nen: "#dc262612",
    y: "Tài liệu từng ở trong thư viện và đã được gỡ xuống.",
  },
  ban_tu_go: {
    nhan: "Bạn đã ngừng chia sẻ", mau: "#9ca3af", nen: "#9ca3af12",
    y: "Bạn đã tự gỡ tài liệu này.",
  },
};

// Màu chip nhãn theo `anh_huong` — thứ backend suy từ chính thang điểm, không phải bảng chép tay ở đây.
const MAU_NHAN: Record<NhanThuong["anh_huong"], string> = {
  tang: "#16a34a",
  giam: "#b45309",
  chan: "#dc2626",
  khong: "#6b7280",
};

const BO_LOC: { key: "tat_ca" | TrangThaiDongGop; nhan: string }[] = [
  { key: "tat_ca", nhan: "Tất cả" },
  { key: "cho_duyet", nhan: "Đang chờ" },
  { key: "da_duyet", nhan: "Đã vào thư viện" },
  { key: "tu_choi", nhan: "Không được duyệt" },
  { key: "da_go_sau_duyet", nhan: "Đã gỡ xuống" },
  { key: "ban_tu_go", nhan: "Bạn đã gỡ" },
];

// Cùng vốn từ với thẻ Bảng tin (PostCard.tsx::relativeTime) — trang này cũng đọc theo dòng thời gian gần.
function relativeTime(iso: string): string {
  const min = Math.floor((Date.now() - new Date(iso).getTime()) / 60000);
  if (min < 1) return "vừa xong";
  if (min < 60) return `${min} phút trước`;
  const hour = Math.floor(min / 60);
  if (hour < 24) return `${hour} giờ trước`;
  const day = Math.floor(hour / 24);
  if (day < 30) return `${day} ngày trước`;
  return new Date(iso).toLocaleDateString("vi-VN");
}

// Tên hiển thị: file_name là nguồn chính, không suy từ metadata đề thi. Cùng cách của
// PostCard.tsx::feedDisplayName — bản của CourseModal suy thêm từ OCR, mà endpoint này cố ý không
// đọc document_ocr (xem ghi chú H3 ở app/routes/contributions.py).
function tenHienThi(d: DongGopCuaToi): string {
  if (d.file_name) return d.file_name;
  if (d.doc_type === "link" && d.url) return d.url;
  return `Tài liệu ${new Date(d.uploaded_at).toLocaleDateString("vi-VN")}`;
}

// `muted`: nhãn của một lượt ĐÃ THU HỒI. Giữ lại làm vật chứng của quyết định đã huỷ, nhưng không để
// chip "Đề mới" xanh nằm cạnh lý do gỡ đọc như hệ thống vẫn đang khen tài liệu.
function ChipNhan({ nhan, muted = false }: { nhan: NhanThuong; muted?: boolean }) {
  const mau = muted ? MAU_NHAN.khong : (MAU_NHAN[nhan.anh_huong] ?? MAU_NHAN.khong);
  return (
    <span
      title={nhan.mo_ta ?? undefined}
      className="inline-flex items-center px-2 py-0.5 rounded text-xs"
      style={{ color: mau, backgroundColor: mau + "12", border: `1px solid ${mau}40` }}
    >
      {nhan.nhan}
    </span>
  );
}

// Khối thưởng của MỘT tài liệu. Nhiều lượt quyết thì hiện nhiều khối con (từ Đợt 11 một tài liệu có
// thể được quyết lại, mỗi lần là một phần chênh). Luật "mỗi sự việc in một lần" nằm ở rewardBlock.ts.
function KhoiThuong({ doc }: { doc: DongGopCuaToi }) {
  const t = doc.thuong;

  // 🚨 VẮNG khối thưởng ≠ được cấp 0. Ca này là chương trình thưởng chưa từng chạm tới tài liệu —
  // phần lớn kho cũ nằm ở đây. Nói "bạn được 0 token" là nói sai.
  if (!t) {
    if (doc.trang_thai !== "da_duyet") return null;
    return (
      <p className="text-xs text-gray-400 mt-3 pt-3 border-t border-gray-100">
        Tài liệu này chưa qua vòng xét thưởng quota.
      </p>
    );
  }

  // 🚨 Ba nhánh, không phải hai: `tong_da_cap = 0` còn là "đã cấp rồi bị thu hồi hết" — nói "không có
  // thưởng" với người vừa bị lấy lại 50.000 token là nói sai.
  const tieuDe = rewardHeadline(t);

  return (
    <div className="mt-3 pt-3 border-t border-gray-100 space-y-3">
      {tieuDe.kind === "granted" ? (
        <p className="text-sm font-medium" style={{ color: "#16a34a" }}>
          + {tieuDe.tokens.toLocaleString("vi-VN")} token
        </p>
      ) : tieuDe.kind === "revoked" ? (
        <p className="text-sm font-medium" style={{ color: "#dc2626" }}>
          Đã thu hồi {tieuDe.tokens.toLocaleString("vi-VN")} token
        </p>
      ) : (
        <p className="text-sm font-medium text-gray-500">Không có thưởng quota cho tài liệu này</p>
      )}

      {t.luot.map((l, i) => {
        // Lý do thu hồi chỉ in khi thẻ CHƯA nói nó — hộp "Lý do từ admin" thường đã in đúng câu này.
        const lyDoRieng = separateRevokeReason(l, doc);
        return (
          <div key={i} className="space-y-2">
            {/* Chỉ đánh số khi THẬT SỰ có nhiều lượt — đánh số một lượt duy nhất là tự tạo câu hỏi. */}
            {t.luot.length > 1 && (
              <p className="text-xs text-gray-400">
                Lượt {i + 1} · {l.tokens.toLocaleString("vi-VN")} token · {relativeTime(l.luc)}
                {showsRevokedMarker(l) && <span style={{ color: "#dc2626" }}> · đã thu hồi</span>}
              </p>
            )}
            {l.nhan.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {l.nhan.map((n) => <ChipNhan key={n.key} nhan={n} muted={l.da_thu_hoi} />)}
              </div>
            )}
            {l.message && (
              <p
                className={`text-sm bg-gray-50 border-l-2 border-gray-200 px-3 py-2 ${
                  l.da_thu_hoi ? "text-gray-400" : "text-gray-600"
                }`}
              >
                {l.message}
              </p>
            )}
            {lyDoRieng && (
              <p className="text-xs px-3 py-2 rounded" style={{ color: "#dc2626", backgroundColor: "#dc262610" }}>
                Lý do thu hồi: {lyDoRieng}
              </p>
            )}
          </div>
        );
      })}
    </div>
  );
}

const APPEAL_OUTCOME_TEXT: Record<AppealOutcome, string> = {
  accepted: "Đã chấp nhận kháng nghị — tài liệu được đưa lại hàng chờ để xét lại.",
  upheld: "Giữ nguyên quyết định.",
};

// Lá thư đã gửi, như người gửi đọc lại: Người nhận / Tiêu đề / nội dung.
function AppealLetterBody({ letter }: { letter: AppealLetter }) {
  return (
    <div className="mt-2 space-y-1 border-l-2 border-gray-200 pl-3 text-xs text-gray-600">
      <p><span className="text-gray-400">Người nhận:</span> {APPEAL_RECIPIENT}</p>
      <p className="break-words"><span className="text-gray-400">Tiêu đề:</span> {letter.subject}</p>
      <p className="whitespace-pre-wrap break-words text-gray-700">{letter.body}</p>
    </div>
  );
}

// Nút xem/ẩn lá thư đã gửi: mắt mở khi thư đang thu gọn (bấm để xem), mắt nhắm khi thư đang mở (bấm để
// ẩn). Icon chứ không phải chữ (chốt 13/09/2026): việc phụ không nên nặng ngang dòng trạng thái đứng
// trước nó — chữ trong <button> lại còn bị theme.css đẩy lên 16px. `hintAlign="end"` cho icon sát mép phải
// thẻ: chú thích canh giữa sẽ lòi ra ngoài thẻ.
function LetterToggle({ open, onToggle, what, hintAlign }: {
  open: boolean; onToggle: () => void; what: string; hintAlign?: "center" | "end";
}) {
  return (
    <IconButton
      hint={open ? `Ẩn ${what}` : `Xem ${what}`}
      hintAlign={hintAlign}
      aria-expanded={open}
      onClick={onToggle}
      className="p-0.5 rounded text-gray-400 hover:text-[#0056b3]"
    >
      {open ? <EyeOff size={14} /> : <Eye size={14} />}
    </IconButton>
  );
}

type AnsweredLetter = AppealLetter & { outcome: AppealOutcome };

// MỘT thư ĐÃ TRẢ LỜI trên thẻ (Đợt 14): câu trả lời của "ADMIN Somethink" đứng trước, thư đã gửi thu gọn
// bên dưới. Thư đang chờ không vào đây — nó chỉ là một dòng xám ở góc phải hàng cuối (xem TheTaiLieu).
function AppealReplyView({ letter }: { letter: AnsweredLetter }) {
  const [open, setOpen] = useState(false);
  const toggle = () => setOpen((v) => !v);

  return (
    <div className="border-l-2 pl-3" style={{ borderColor: letter.outcome === "accepted" ? "#16a34a" : "#9ca3af" }}>
      <p className="flex items-center gap-1 text-xs text-gray-400">
        <span>
          Phản hồi từ <span className="font-medium text-gray-600">{APPEAL_RECIPIENT}</span>
          {letter.replied_at && <> · {relativeTime(letter.replied_at)}</>} ·
        </span>
        <LetterToggle open={open} onToggle={toggle} what="thư đã gửi" />
      </p>
      <p className="mt-1 text-sm font-medium text-gray-700">{APPEAL_OUTCOME_TEXT[letter.outcome]}</p>
      {letter.reply && (
        <p className="mt-1 text-sm text-gray-600 whitespace-pre-wrap break-words">{letter.reply}</p>
      )}
      {open && <AppealLetterBody letter={letter} />}
    </div>
  );
}

function TheTaiLieu({ doc, onCompose }: { doc: DongGopCuaToi; onCompose: (doc: DongGopCuaToi) => void }) {
  const tt = TRANG_THAI[doc.trang_thai] ?? TRANG_THAI.cho_duyet;
  const badge = DOC_TYPE_BADGE[doc.doc_type] ?? DOC_TYPE_BADGE.other;
  const Icon = badge.icon;
  // Tệp gốc phục vụ qua /files (StaticFiles, không hỏi DB) nên tài liệu đã gỡ vẫn mở được. Cố ý
  // KHÔNG link sang /documents/{id}: endpoint đó lọc deleted_at nên 404 đúng vào những thẻ cần giải
  // thích nhất.
  const link = doc.doc_type === "link" ? doc.url : doc.image_url;
  // `can_send` do backend quyết (app/appeals.py) — thẻ không tự suy ca nào kiện được.
  const appeal = doc.appeal ?? { can_send: false, letters: [] };
  const answered = appeal.letters.filter((l): l is AnsweredLetter => l.outcome !== null);
  // Mỗi tài liệu có tối đa MỘT thư đang mở (uq_document_appeals_open).
  const openLetter = appeal.letters.find((l) => l.outcome === null);
  const [openLetterShown, setOpenLetterShown] = useState(false);

  return (
    <div className="bg-white border border-gray-200 rounded-lg p-4">
      <div className="flex items-start justify-between gap-3 mb-2">
        <div className="flex items-start gap-3 min-w-0">
          <div
            className="flex-shrink-0 w-9 h-9 rounded flex items-center justify-center mt-0.5"
            style={{ color: badge.color, backgroundColor: badge.color + "12" }}
          >
            <Icon size={16} />
          </div>
          <div className="min-w-0">
            <p className="text-sm font-medium text-gray-800 break-words">
              {tenHienThi(doc)}
              {doc.part_order !== null && (
                <span className="text-gray-400 font-normal"> · Phần {doc.part_order}</span>
              )}
            </p>
            <p className="text-xs text-gray-400 mt-0.5">
              {DOC_TYPE_LABELS[doc.doc_type] ?? "Tài liệu"}
              {doc.course && <> · {doc.course.name}</>}
              {" · nộp "}{relativeTime(doc.uploaded_at)}
            </p>
          </div>
        </div>
        <span
          className="flex-shrink-0 inline-flex items-center px-2.5 py-1 rounded-full text-xs font-medium"
          style={{ color: tt.mau, backgroundColor: tt.nen, border: `1px solid ${tt.mau}33` }}
          title={tt.y}
        >
          {tt.nhan}
        </span>
      </div>

      {doc.ly_do_tu_choi && (
        <div className="mt-3 px-3 py-2.5 rounded" style={{ backgroundColor: "#dc262610" }}>
          <p className="text-xs font-medium mb-1" style={{ color: "#dc2626" }}>Lý do từ admin</p>
          <p className="text-sm text-gray-700">{doc.ly_do_tu_choi}</p>
        </div>
      )}

      <KhoiThuong doc={doc} />

      {answered.length > 0 && (
        <div className="mt-3 pt-3 border-t border-gray-100 space-y-3">
          {answered.map((l, i) => <AppealReplyView key={i} letter={l} />)}
        </div>
      )}

      {/* Hàng cuối: trái là tệp, phải là kháng nghị. Góc phải là lối kiện "Đã xảy ra nhầm lẫn?" HOẶC dấu
          vết thư đang chờ — không bao giờ cả hai, vì có thư đang mở thì backend đã tắt can_send.
          Dòng kiện CỐ Ý là chữ xám nhỏ, không phải nút (chốt 13/09/2026): trang này không mời người ta
          kiện, nó chỉ để ngỏ một lối cho người thật sự thấy quyết định sai. */}
      {(link || appeal.can_send || openLetter) && (
        <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 mt-3">
          {link ? (
            <a
              href={link}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 text-xs text-gray-400 hover:text-[#0056b3] transition-colors"
            >
              Mở tệp đã nộp <ExternalLink size={11} />
            </a>
          ) : (
            <span />
          )}
          {openLetter ? (
            <p className="ml-auto flex items-center gap-1 text-xs text-gray-400">
              <span>Đã gửi kháng nghị · {relativeTime(openLetter.sent_at)} ·</span>
              <LetterToggle
                open={openLetterShown}
                onToggle={() => setOpenLetterShown((v) => !v)}
                what="thư"
                hintAlign="end"
              />
            </p>
          ) : appeal.can_send && (
            <button
              type="button"
              onClick={() => onCompose(doc)}
              className="ml-auto text-xs text-gray-400 hover:text-[#0056b3] transition-colors"
            >
              Đã xảy ra nhầm lẫn?
            </button>
          )}
        </div>
      )}
      {/* Thư mở ra BÊN DƯỚI hàng cuối: chèn lên trên sẽ đẩy chính icon mắt khỏi con trỏ, bấm lần hai để
          ẩn là trượt. */}
      {openLetter && openLetterShown && <AppealLetterBody letter={openLetter} />}
    </div>
  );
}

// Chuẩn hoá để tìm không phân biệt dấu và hoa/thường. Bản rút gọn của `norm` trong app/App.tsx —
// hàm ở đó là module-local và import từ App.tsx sẽ kéo cả trang chủ vào chunk của trang hồ sơ.
const norm = (s: string) =>
  s.normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/g, "d").replace(/Đ/g, "D")
    .toLowerCase().trim();

/**
 * Tab "Tài liệu" của /profile — trước đây là cả trang /my-contributions (Đợt 13): người đóng góp đọc
 * quyết định của admin về tài liệu của CHÍNH mình. Đợt hồ sơ cá nhân (12/09/2026) chuyển nó vào làm
 * một tab; vỏ trang (gác đăng nhập, gọi API, header, trạng thái rỗng) chuyển lên ProfilePage, còn
 * mọi luật hiển thị ở đây giữ nguyên không đổi một dòng.
 */
export function ContributionsTab({ data, onReload }: { data: DongGopResponse; onReload: () => void }) {
  const [loc, setLoc] = useState<"tat_ca" | TrangThaiDongGop>("tat_ca");
  const [tim, setTim] = useState("");
  // Thẻ đang soạn kháng nghị. Mỗi lúc chỉ MỘT khung soạn, như một cửa sổ thư Gmail.
  const [composing, setComposing] = useState<DongGopCuaToi | null>(null);

  const tai_lieu = data.tai_lieu;
  const q = norm(tim);
  const hienThi = tai_lieu.filter(
    (d) =>
      (loc === "tat_ca" || d.trang_thai === loc) &&
      (q === "" || norm(tenHienThi(d)).includes(q)),
  );
  // Chỉ hiện những ô lọc CÓ tài liệu: một hàng chip mà bấm vào đâu cũng ra rỗng là mời người ta nghĩ
  // trang đang hỏng.
  const oLoc = BO_LOC.filter((b) => b.key === "tat_ca" || tai_lieu.some((d) => d.trang_thai === b.key));

  // Chưa đóng góp gì: giữ nguyên trạng thái rỗng của trang cũ, kèm lối đi tiếp sang /contribute.
  // KHÁC hẳn "lọc ra rỗng" bên dưới — một bên là chưa bắt đầu, một bên là tìm không thấy.
  if (tai_lieu.length === 0) {
    return (
      <div className="text-center py-16">
        <PackageOpen size={32} className="mx-auto text-gray-300 mb-3" />
        <p className="text-sm text-gray-500 mb-4">Bạn chưa đóng góp tài liệu nào.</p>
        <a
          href="/contribute"
          className="inline-block px-4 py-2 rounded text-sm border transition-colors text-[#0056b3] border-[#0056b3] hover:bg-[#0056b3] hover:text-white"
        >
          Xem hướng dẫn đóng góp
        </a>
      </div>
    );
  }

  return (
    <>
      <div className="flex flex-wrap items-center gap-2 mb-4">
        <div className="flex-1 min-w-[220px] flex items-center gap-2 border border-gray-200 bg-white rounded px-2.5 py-1.5">
          <Search size={14} className="text-gray-400 flex-none" />
          <input
            value={tim}
            onChange={(e) => setTim(e.target.value)}
            placeholder={`Tìm trong ${tai_lieu.length} tài liệu…`}
            className="w-full text-[13px] text-gray-700 placeholder:text-gray-400 outline-none"
          />
        </div>

        {oLoc.length > 2 &&
          oLoc.map((b) => (
            <button
              key={b.key}
              type="button"
              onClick={() => setLoc(b.key)}
              className={`px-3 py-1.5 rounded text-xs border transition-colors ${
                loc === b.key
                  ? "bg-[#0056b3] text-white border-[#0056b3]"
                  : "bg-white text-gray-600 border-gray-200 hover:border-gray-400"
              }`}
            >
              {b.nhan}
            </button>
          ))}
      </div>

      {hienThi.length === 0 ? (
        <p className="text-sm text-gray-500 py-10 text-center">Không có tài liệu nào khớp.</p>
      ) : (
        <div className="space-y-3">
          {hienThi.map((d) => <TheTaiLieu key={d.id} doc={d} onCompose={setComposing} />)}
        </div>
      )}

      <p className="text-xs text-gray-400 mt-6 leading-relaxed">
        Thưởng quota là phần thêm do admin quyết, không phải cam kết của hệ thống. Xem{" "}
        <a href="/contribute#quyen-loi" className="text-[#0056b3] hover:underline">
          Quyền lợi của người đóng góp
        </a>{" "}
        để biết chi tiết.
      </p>

      {composing && (
        <AppealComposer
          key={composing.id}
          doc={composing}
          documentName={tenHienThi(composing)}
          statusLabel={(TRANG_THAI[composing.trang_thai] ?? TRANG_THAI.cho_duyet).nhan}
          onClose={() => setComposing(null)}
          onSent={() => {
            setComposing(null);
            onReload();
          }}
        />
      )}
    </>
  );
}
