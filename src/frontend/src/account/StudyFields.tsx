// Ô chọn Khoa → Ngành và ô Năm nhập học, dùng chung cho thẻ bắt buộc sau đăng nhập (StudyProfileGate)
// và khối sửa ở /account (StudySection). Logic thuần nằm ở studyProfile.ts.
//
// 🚨 Mọi <label>/<select> tự mang text-*: theme.css gán sẵn cỡ chữ base cho label, class ở thẻ cha
// không truyền xuống.
import { useEffect, useState } from "react";
import { api, type RawFaculty, type RawMajor } from "../lib/api";
import { INPUT_CLS } from "./AccountSections";
import {
  currentYearVn,
  entryYearOptions,
  facultiesWithMajors,
  majorsOfFaculty,
  withFaculty,
  type StudyDraft,
} from "./studyProfile";

export type StudyCatalog = { faculties: RawFaculty[]; majors: RawMajor[] };

/** Nạp danh sách khoa + ngành một lần. Lỗi mạng ⇒ error để nơi gọi báo và cho thử lại. */
export function useStudyCatalog(): { catalog: StudyCatalog | null; error: boolean; retry: () => void } {
  const [catalog, setCatalog] = useState<StudyCatalog | null>(null);
  const [error, setError] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setError(false);
    Promise.all([api.faculties(), api.majors()])
      .then(([faculties, majors]) => {
        if (!cancelled) setCatalog({ faculties: facultiesWithMajors(faculties, majors), majors });
      })
      .catch(() => { if (!cancelled) setError(true); });
    return () => { cancelled = true; };
  }, [attempt]);

  return { catalog, error, retry: () => setAttempt((n) => n + 1) };
}

const LABEL_CLS = "block text-sm text-gray-700 mb-1.5";
const SELECT_CLS = `${INPUT_CLS} disabled:bg-gray-50 disabled:text-gray-400 disabled:cursor-not-allowed`;

/** Khoa rồi Ngành. Ngành khoá tới khi chọn Khoa; đổi Khoa thì bỏ Ngành. Màn rộng nằm ngang, điện thoại xếp dọc. */
export function FacultyMajorFields({
  draft,
  onChange,
  catalog,
  idPrefix,
}: {
  draft: StudyDraft;
  onChange: (next: StudyDraft) => void;
  catalog: StudyCatalog;
  idPrefix: string;
}) {
  const majors = majorsOfFaculty(catalog.majors, draft.facultyId);
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
      <div className="min-w-0">
        <label htmlFor={`${idPrefix}-faculty`} className={LABEL_CLS}>Khoa</label>
        <select
          id={`${idPrefix}-faculty`}
          value={draft.facultyId ?? ""}
          onChange={(e) => onChange(withFaculty(draft, e.target.value || null))}
          className={SELECT_CLS}
        >
          <option value="">Chọn khoa</option>
          {catalog.faculties.map((f) => (
            <option key={f.id} value={f.id}>{f.name}</option>
          ))}
        </select>
      </div>
      <div className="min-w-0">
        <label htmlFor={`${idPrefix}-major`} className={LABEL_CLS}>Ngành</label>
        <select
          id={`${idPrefix}-major`}
          value={draft.majorId ?? ""}
          disabled={!draft.facultyId}
          onChange={(e) => onChange({ ...draft, majorId: e.target.value || null })}
          className={SELECT_CLS}
        >
          <option value="">{draft.facultyId ? "Chọn ngành" : "Chọn khoa trước"}</option>
          {majors.map((m) => (
            <option key={m.id} value={m.id}>{m.name}</option>
          ))}
        </select>
      </div>
    </div>
  );
}

/** Năm nhập học, nhãn "2024 · K69". */
export function EntryYearField({
  draft,
  onChange,
  idPrefix,
  savedYear = null,
}: {
  draft: StudyDraft;
  onChange: (next: StudyDraft) => void;
  idPrefix: string;
  savedYear?: number | null;
}) {
  const options = entryYearOptions(currentYearVn(), savedYear);
  return (
    <div className="min-w-0">
      <label htmlFor={`${idPrefix}-year`} className={LABEL_CLS}>Năm nhập học</label>
      <select
        id={`${idPrefix}-year`}
        value={draft.entryYear ?? ""}
        onChange={(e) => onChange({ ...draft, entryYear: e.target.value ? Number(e.target.value) : null })}
        className={SELECT_CLS}
      >
        <option value="">Chọn năm</option>
        {options.map((o) => (
          <option key={o.value} value={o.value}>{o.label}</option>
        ))}
      </select>
    </div>
  );
}
