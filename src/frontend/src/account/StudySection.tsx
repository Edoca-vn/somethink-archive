// Khối "Thông tin học tập" ở /account: sửa lại những gì đã khai ở thẻ bắt buộc sau đăng nhập
// (StudyProfileGate). Cùng ô chọn với thẻ nhưng hiện liền một khối, không chia bước.
//
// Nhận `onSave` qua prop, không tự gọi `useAuth()` (lý do ở chú thích đầu AccountSections.tsx).
import { useState } from "react";
import { GraduationCap, Loader2 } from "lucide-react";
import type { School } from "../lib/api";
import type { AuthUser } from "../lib/hooks";
import { EntryYearField, FacultyMajorFields, useStudyCatalog } from "./StudyFields";
import { draftComplete, initialDraft, type StudyDraft } from "./studyProfile";

const EDU_BLUE = "#0056b3";

const SCHOOL_CHOICES: { value: School; label: string }[] = [
  { value: "hus", label: "ĐH Khoa học Tự nhiên" },
  { value: "other", label: "Trường khác" },
];

export function StudySection({
  user,
  onSave,
}: {
  user: AuthUser;
  onSave: (school: School, majorId: string | null, entryYear: number | null) => Promise<void>;
}) {
  const { catalog, error: catalogError, retry } = useStudyCatalog();
  const [draft, setDraft] = useState<StudyDraft>(() => initialDraft(user));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedNotice, setSavedNotice] = useState(false);

  const unchanged =
    draft.school === user.school &&
    draft.majorId === user.majorId &&
    draft.entryYear === user.entryYear;

  function pickSchool(school: School) {
    setSavedNotice(false);
    // Quay lại HUS thì lấy lại giá trị đã lưu (nếu đang lưu là HUS), khỏi chọn lại từ đầu.
    setDraft((d) => (school === d.school ? d : school === "hus"
      ? user.school === "hus"
        ? { school: "hus", facultyId: user.facultyId, majorId: user.majorId, entryYear: user.entryYear }
        : { school: "hus", facultyId: null, majorId: null, entryYear: null }
      : { school: "other", facultyId: null, majorId: null, entryYear: null }));
  }

  function change(next: StudyDraft) {
    setSavedNotice(false);
    setDraft(next);
  }

  async function save() {
    if (!draftComplete(draft) || !draft.school) return;
    setSaving(true);
    setError(null);
    setSavedNotice(false);
    try {
      await onSave(draft.school, draft.majorId, draft.entryYear);
      setSavedNotice(true);
      setTimeout(() => setSavedNotice(false), 2500);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Lưu thất bại, vui lòng thử lại.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="bg-white border border-gray-200 rounded-lg p-5 mb-5">
      <div className="flex items-center gap-2 mb-1">
        <GraduationCap size={16} style={{ color: EDU_BLUE }} />
        <h2 className="text-sm font-semibold text-gray-800">Thông tin học tập</h2>
      </div>
      <p className="text-xs text-gray-500 mb-3">
        Trường, khoa, ngành và năm nhập học. Đổi khoa không chuyển các tài liệu bạn đã đăng sang khoa mới.
      </p>

      <div role="radiogroup" aria-label="Trường" className="grid grid-cols-2 gap-2 mb-4">
        {SCHOOL_CHOICES.map((c) => {
          const selected = draft.school === c.value;
          return (
            <button
              key={c.value}
              type="button"
              role="radio"
              aria-checked={selected}
              onClick={() => pickSchool(c.value)}
              className={`px-3 py-2 rounded border text-sm transition-colors ${
                selected
                  ? "border-[#0056b3] bg-[#0056b3]/5 text-[#0056b3] font-medium"
                  : "border-gray-200 text-gray-600 hover:bg-gray-50"
              }`}
            >
              {c.label}
            </button>
          );
        })}
      </div>

      {draft.school === "hus" && (
        catalog ? (
          <div className="space-y-3">
            <FacultyMajorFields draft={draft} onChange={change} catalog={catalog} idPrefix="study-account" />
            <EntryYearField draft={draft} onChange={change} idPrefix="study-account" savedYear={user.entryYear} />
          </div>
        ) : catalogError ? (
          <p className="text-xs text-red-500">
            Không tải được danh sách khoa.{" "}
            <button type="button" onClick={retry} className="text-xs underline hover:text-red-600">Thử lại</button>
          </p>
        ) : (
          <div className="flex justify-center py-3">
            <Loader2 size={18} className="animate-spin" style={{ color: EDU_BLUE }} />
          </div>
        )
      )}

      {error && <p className="text-xs text-red-500 mt-2">{error}</p>}
      {savedNotice && <p className="text-xs text-green-600 mt-2">Đã lưu.</p>}
      <div className="flex justify-end mt-3">
        <button
          type="button"
          disabled={saving || unchanged || !draftComplete(draft)}
          onClick={save}
          className="px-3.5 py-2 text-sm text-white bg-[#0056b3] rounded hover:bg-[#004494] disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
        >
          {saving ? "Đang lưu…" : "Lưu"}
        </button>
      </div>
    </div>
  );
}
