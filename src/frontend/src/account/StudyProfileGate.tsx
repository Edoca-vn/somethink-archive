// Thẻ bắt buộc khai thông tin học tập, hiện sau khi đăng nhập khi users.school còn NULL (migration 092).
// Thay ô Khoa ở form đăng ký cũ, và hỏi được cả người đăng nhập bằng Google.
//
//   Bước 1: HUS hay trường khác. HUS thì chọn Khoa rồi Ngành. Trường khác thì xong luôn.
//   Bước 2 (chỉ HUS): năm nhập học.
// Gửi API một lần ở cuối. Không có lối thoát (người dùng chốt): không nút đóng, Esc và bấm nền không làm gì.
//
// 🚨 KHÔNG gọi `useAuth()` ở đây: nhận `user` và `onSave` qua prop từ trang cha. Trang có thể đang giữ
// `?code=` của Google, mà mã đó chỉ đổi được MỘT lần (xem chú thích prop `user` của ConversationList).
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { ArrowLeft, Check, GraduationCap, Loader2, School as SchoolIcon } from "lucide-react";
import type { School } from "../lib/api";
import type { AuthUser } from "../lib/hooks";
import { EntryYearField, FacultyMajorFields, useStudyCatalog } from "./StudyFields";
import { draftComplete, initialDraft, placeDone, type StudyDraft } from "./studyProfile";

const EDU_BLUE = "#0056b3";

/** Thẻ chỉ hiện khi đã nạp xong /auth/me và chưa khai. Trước khi nạp xong, school null chỉ là giá trị tạm. */
export function needsStudyProfile(user: AuthUser | null): user is AuthUser {
  return !!user && user.profileLoaded && user.school === null;
}

export function StudyProfileGate({
  user,
  onSave,
}: {
  user: AuthUser;
  onSave: (school: School, majorId: string | null, entryYear: number | null) => Promise<void>;
}) {
  const { catalog, error: catalogError, retry } = useStudyCatalog();
  const [draft, setDraft] = useState<StudyDraft>(() => initialDraft(user));
  const [step, setStep] = useState<1 | 2>(1);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const card = useRef<HTMLDivElement | null>(null);

  // Chặn cuộn trang phía sau trong lúc thẻ mở.
  useEffect(() => {
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { document.body.style.overflow = prev; };
  }, []);

  // Đưa focus vào thẻ mỗi lần sang bước, để phím Tab bắt đầu từ trong thẻ.
  useEffect(() => {
    card.current?.focus();
  }, [step]);

  // Giữ phím Tab quanh quẩn trong thẻ: không có lối thoát thì bàn phím cũng không được lọt ra trang sau.
  function trapTab(e: KeyboardEvent<HTMLDivElement>) {
    if (e.key !== "Tab" || !card.current) return;
    const items = Array.from(
      card.current.querySelectorAll<HTMLElement>("button:not([disabled]), select:not([disabled]), [tabindex='0']"),
    );
    if (items.length === 0) { e.preventDefault(); return; }
    const first = items[0];
    const last = items[items.length - 1];
    const active = document.activeElement;
    if (e.shiftKey && (active === first || active === card.current)) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && active === last) { e.preventDefault(); first.focus(); }
  }

  async function submit(final: StudyDraft) {
    if (!draftComplete(final)) return;
    setSaving(true);
    setError(null);
    try {
      await onSave(final.school!, final.majorId, final.entryYear);
      // Thành công: trang cha thấy school khác null và gỡ thẻ.
    } catch (e) {
      setError(e instanceof Error ? e.message : "Lưu thất bại, vui lòng thử lại.");
      setSaving(false);
    }
  }

  function pickSchool(school: School) {
    setError(null);
    // Quay lại HUS thì khoa cũ (tài khoản mật khẩu từng chọn ở form đăng ký) lại được chọn sẵn.
    setDraft((d) => (school === d.school ? d : school === "hus"
      ? { school: "hus", facultyId: user.facultyId, majorId: null, entryYear: null }
      : { school: "other", facultyId: null, majorId: null, entryYear: null }));
  }

  const faculty = catalog?.faculties.find((f) => f.id === draft.facultyId) ?? null;
  const major = catalog?.majors.find((m) => m.id === draft.majorId) ?? null;

  return (
    <div className="fixed inset-0 z-[60] bg-gray-900/50 backdrop-blur-[2px] overflow-y-auto">
      <div className="min-h-full flex items-center justify-center p-4">
        <div
          ref={card}
          role="dialog"
          aria-modal="true"
          aria-labelledby="study-gate-title"
          tabIndex={-1}
          onKeyDown={trapTab}
          className="w-full max-w-md bg-white rounded-2xl shadow-xl p-6 sm:p-7 focus:outline-none"
          style={{ fontFamily: "'Inter', 'Segoe UI', system-ui, sans-serif" }}
        >
          {step === 1 ? (
            <>
              <h2 id="study-gate-title" className="text-lg font-semibold text-gray-900">Bạn đang học ở đâu?</h2>
              <p className="text-sm text-gray-500 mt-1">
                Somethink dùng thông tin này để gợi ý đúng khoa và môn học cho bạn. Bạn sửa lại được trong Cài đặt
                tài khoản.
              </p>

              <div role="radiogroup" aria-label="Trường" className="grid grid-cols-2 gap-3 mt-5">
                <SchoolChoice
                  selected={draft.school === "hus"}
                  onSelect={() => pickSchool("hus")}
                  label="ĐH Khoa học Tự nhiên"
                >
                  <img src="/hus-logo.png" alt="" className="w-[72%] h-[72%] object-contain" draggable={false} />
                </SchoolChoice>
                <SchoolChoice
                  selected={draft.school === "other"}
                  onSelect={() => pickSchool("other")}
                  label="Trường khác"
                >
                  <SchoolIcon size={34} strokeWidth={1.6} className="text-gray-400" />
                </SchoolChoice>
              </div>

              {draft.school === "hus" && (
                <div className="mt-5">
                  {catalog ? (
                    <FacultyMajorFields draft={draft} onChange={setDraft} catalog={catalog} idPrefix="study-gate" />
                  ) : catalogError ? (
                    <p className="text-sm text-red-500">
                      Không tải được danh sách khoa.{" "}
                      <button type="button" onClick={retry} className="text-sm underline hover:text-red-600">
                        Thử lại
                      </button>
                    </p>
                  ) : (
                    <div className="flex justify-center py-4">
                      <Loader2 size={20} className="animate-spin" style={{ color: EDU_BLUE }} />
                    </div>
                  )}
                </div>
              )}

              {error && <p className="text-sm text-red-500 mt-4">{error}</p>}

              <div className="flex items-center justify-between gap-3 mt-6">
                {draft.school === "other" ? <span /> : <StepDots step={1} />}
                {draft.school === "other" ? (
                  <PrimaryButton disabled={saving} busy={saving} onClick={() => submit(draft)}>
                    Hoàn tất
                  </PrimaryButton>
                ) : (
                  <PrimaryButton disabled={!placeDone(draft)} onClick={() => { setError(null); setStep(2); }}>
                    Tiếp tục
                  </PrimaryButton>
                )}
              </div>
            </>
          ) : (
            <>
              <h2 id="study-gate-title" className="text-lg font-semibold text-gray-900">Bạn nhập học năm nào?</h2>
              <p className="text-sm text-gray-500 mt-1">Năm bạn vào trường, dùng để tính khoá.</p>

              <div className="flex items-start gap-2 mt-5 px-3.5 py-2.5 rounded-lg bg-gray-50 border border-gray-100">
                <GraduationCap size={16} className="shrink-0 mt-0.5" style={{ color: EDU_BLUE }} />
                <p className="text-sm text-gray-700 min-w-0">
                  {faculty?.name}
                  {major && <span className="text-gray-400"> · </span>}
                  {major?.name}
                </p>
              </div>

              <div className="mt-4">
                <EntryYearField draft={draft} onChange={setDraft} idPrefix="study-gate" />
              </div>

              {error && <p className="text-sm text-red-500 mt-4">{error}</p>}

              <div className="flex items-center justify-between gap-3 mt-6">
                <div className="flex items-center gap-3">
                  <button
                    type="button"
                    disabled={saving}
                    onClick={() => { setError(null); setStep(1); }}
                    className="inline-flex items-center gap-1 text-sm text-gray-500 hover:text-gray-800 disabled:opacity-50 transition-colors"
                  >
                    <ArrowLeft size={15} />
                    Quay lại
                  </button>
                  <StepDots step={2} />
                </div>
                <PrimaryButton disabled={!draftComplete(draft) || saving} busy={saving} onClick={() => submit(draft)}>
                  Hoàn tất
                </PrimaryButton>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

function SchoolChoice({
  selected,
  onSelect,
  label,
  children,
}: {
  selected: boolean;
  onSelect: () => void;
  label: string;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      role="radio"
      aria-checked={selected}
      onClick={onSelect}
      className={`group flex flex-col items-center gap-2 rounded-xl px-2 py-3 text-sm transition-colors ${
        selected ? "bg-[#0056b3]/5" : "hover:bg-gray-50"
      }`}
    >
      <span
        className={`relative w-24 h-24 rounded-full bg-white flex items-center justify-center border-2 transition-all ${
          selected ? "border-[#0056b3] ring-4 ring-[#0056b3]/15" : "border-gray-200 group-hover:border-gray-300"
        }`}
      >
        {children}
        {selected && (
          <span className="absolute right-0 bottom-0.5 w-6 h-6 rounded-full bg-[#0056b3] text-white flex items-center justify-center ring-2 ring-white">
            <Check size={14} strokeWidth={3} />
          </span>
        )}
      </span>
      <span className={`text-sm text-center leading-snug ${selected ? "font-semibold text-[#0056b3]" : "font-medium text-gray-700"}`}>
        {label}
      </span>
    </button>
  );
}

function StepDots({ step }: { step: 1 | 2 }) {
  return (
    <span className="flex items-center gap-1.5" aria-label={`Bước ${step}/2`}>
      {[1, 2].map((n) => (
        <span
          key={n}
          className={`h-1.5 rounded-full transition-all ${n === step ? "w-5 bg-[#0056b3]" : "w-1.5 bg-gray-300"}`}
        />
      ))}
    </span>
  );
}

function PrimaryButton({
  disabled,
  busy = false,
  onClick,
  children,
}: {
  disabled: boolean;
  busy?: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      className="inline-flex items-center gap-1.5 px-5 py-2.5 text-sm font-medium text-white bg-[#0056b3] rounded-lg hover:bg-[#004494] disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
    >
      {busy && <Loader2 size={15} className="animate-spin" />}
      {children}
    </button>
  );
}
