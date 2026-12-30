"""
OCR bù cho đề thi pre-upload (v2).

Sinh bản ghi `document_ocr` cho các đề `doc_type='exam'` đang `ocr_status='pending'` mà CHƯA có OCR
(vd lô import qua `import_documents.py`). Gọi Gemini (`label_bytes`/`ExamLabel`) rồi ghi `document_ocr`
GIỐNG HỆT nhánh upload đề của `app/routes/documents.py` — kèm `ocr_fingerprint`. KHÔNG đụng runtime
của app, KHÔNG gán `uploaded_by` (giữ NULL).

v2 bổ sung:
  - KHỚP MÔN như app: port `resolveCourse` (norm bỏ dấu + gộp i↔y, token-match name+code, fuzzy ≥0.72)
    từ frontend `courseMatch.ts` sang Python + khớp theo mã môn. Dùng để PHÂN LOẠI validation (khớp / LỆCH /
    chưa xác thực), KHÔNG sửa course_id (đề lệch vẫn ghi theo môn thư mục, chỉ báo cáo).
  - LOG real-time (line-buffered + flush, có timestamp + tally chạy) để theo dõi qua `docker exec`.
  - RESUME chỉ đề lỗi: đề thành công commit ngay (transaction từng đề) nên bị loại ở lần chạy sau; đề
    503/lỗi giữ `pending` → chạy lại tự làm tiếp. Cuối chạy in danh sách đề CÒN LỖI.

Chạy TRONG container backend (có sẵn GEMINI_API_KEY + pypdf/PIL/google-genai + mount uploads):
    python -m scripts.backfill_exam_ocr [--dry-run] [--limit N] [--sleep S] [--path-prefix P]
"""

import argparse
import asyncio
import sys
import time
import unicodedata
from pathlib import Path

import asyncpg

from app import ai_usage, llm_pool
from app.config import DATABASE_URL, UPLOADS_DIR
from app.db import close_pool, init_pool
from app.labeling import (
    DUAL_FIELDS,
    LABEL_MODELS,
    fingerprint,
    label_bytes,
)

# Cột đơn của document_ocr (khớp SINGLE_OCR_COLS trong routes/documents.py).
SINGLE_OCR_COLS = ["course_code", "credits", "confidence"]
LOW_CONF = 0.5  # ngưỡng cảnh báo confidence thấp (chỉ để IN, vẫn ghi)


# ── Khớp môn: port faithful từ frontend courseMatch.ts ──────────────────────────
# Mục đích: từ tên môn Gemini đọc được, map về môn CÓ SẴN trong catalog (như UploadModal/BatchUploadQueue),
# để phân loại validation. KHÔNG dùng để sửa course_id.

def _norm(s: str) -> str:
    """NFD bỏ dấu + đ→d + lower + gộp y→i + trim (đúng norm() của courseMatch.ts)."""
    if not s:
        return ""
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = s.replace("đ", "d").replace("Đ", "D")
    return s.lower().replace("y", "i").strip()


def _levenshtein(a: str, b: str) -> int:
    m, n = len(a), len(b)
    if m == 0:
        return n
    if n == 0:
        return m
    prev = list(range(n + 1))
    cur = [0] * (n + 1)
    for i in range(1, m + 1):
        cur[0] = i
        for j in range(1, n + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
        prev = cur[:]
    return prev[n]


def _fuzzy_rank(courses: list[dict], q: str) -> list[dict]:
    """Xếp môn theo độ tương tự (1 − dist/maxLen) trên tên đã chuẩn hóa; giữ ≥ 0.72."""
    nq = _norm(q)
    if not nq:
        return []
    scored = []
    for c in courses:
        nc = _norm(c["name"])
        sim = 1 - _levenshtein(nq, nc) / max(len(nq), len(nc), 1)
        if sim >= 0.72:
            scored.append((sim, c))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [c for _, c in scored]


def _match_courses(courses: list[dict], q: str) -> list[dict]:
    """AND-token trên norm(name+code); rỗng → fuzzy; cắt 8."""
    tokens = [t for t in _norm(q).split() if t]
    if not tokens:
        return courses[:8]
    pool = [c for c in courses if all(t in _norm(f"{c['name']} {c['code']}") for t in tokens)]
    if pool:
        return pool[:8]
    return _fuzzy_rank(courses, q)[:8]


def _resolve_course(courses: list[dict], subject: str, current_id: str | None) -> tuple[str, list[dict]]:
    """Trùng khít tên → match_courses; giữ môn hiện tại nếu nằm trong ứng viên, else ứng viên đầu.
    Trả (course_id, candidates) — đúng resolveCourse() của courseMatch.ts."""
    if not subject or not subject.strip():
        return "", []
    ns = _norm(subject)
    exact = [c for c in courses if _norm(c["name"]) == ns]
    candidates = exact if exact else _match_courses(courses, subject)
    current = next((c for c in courses if c["id"] == current_id), None) if current_id else None
    if current and any(c["id"] == current["id"] for c in candidates):
        chosen = current
    else:
        chosen = candidates[0] if candidates else None
    return (chosen["id"] if chosen else ""), candidates


def _match_by_code(courses: list[dict], code: str | None) -> dict | None:
    """Khớp CHÍNH XÁC mã môn (case-insensitive) — tín hiệu tin cậy cao khi tên khớp rỗng."""
    if not code or not code.strip():
        return None
    cc = code.strip().upper()
    return next((c for c in courses if (c["code"] or "").upper() == cc), None)


# ── Log real-time ──────────────────────────────────────────────────────────────

def log(msg: str = "") -> None:
    print(msg, flush=True)


def _ts() -> str:
    return time.strftime("%H:%M:%S")


# ── Gọi Gemini có retry ─────────────────────────────────────────────────────────

async def _label_with_retry(raw: bytes, ext: str, filename: str | None):
    """label_bytes qua thang chung của `llm_pool` (như route gắn nhãn): 503 liên tục với 1 key là
    flash-lite → 2s → flash-lite → flash → 2s → flash. Từng lượt thử lại in ở log `llm_pool.retry`.
    Hết lượt ⇒ `llm_pool.LlmFailure` (vòng lặp chính bắt theo từng đề). Trả ExamLabel, hoặc None nếu
    thiếu GEMINI_API_KEY."""
    if not llm_pool.keys():
        return None
    # slot của tiến trình script, không chia trần với backend (semaphore sống trong từng tiến trình).
    return await llm_pool.call_with_pool(
        LABEL_MODELS, lambda c, m: label_bytes(c, m, raw, ext, filename=filename), slot="label")


# ── Ghi document_ocr (giống hệt upload_document) ────────────────────────────────

async def _write_ocr(conn, doc_id, label) -> None:
    """Ghi document_ocr cho 1 đề GIỐNG HỆT nhánh has_meta của upload_document (không có lớp _user).
    Bọc trong 1 transaction cùng UPDATE ocr_status='done'."""
    columns = ["document_id"]
    values = [doc_id]
    ocr_vals = []
    for f in DUAL_FIELDS:
        o = getattr(label, f, None)
        columns += [f"{f}_ocr", f"{f}_user"]
        values += [o, None]  # backfill không có bản sửa tay → _user = NULL
        ocr_vals.append(o)

    columns += SINGLE_OCR_COLS
    values += [
        getattr(label, "course_code", None),
        getattr(label, "credits", None),
        getattr(label, "confidence", None),
    ]

    fp = fingerprint(ocr_vals)
    columns += ["ocr_fingerprint"]
    values += [fp]

    placeholders = ", ".join(f"${i + 1}" for i in range(len(values)))
    async with conn.transaction():
        await conn.execute(
            f"INSERT INTO document_ocr ({', '.join(columns)}) VALUES ({placeholders})",
            *values,
        )
        await conn.execute("UPDATE documents SET ocr_status = 'done' WHERE id = $1", doc_id)


async def main() -> None:
    # Log hiện NGAY từng dòng khi chạy qua docker exec (tránh buffer gom cuối).
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except Exception:  # noqa: BLE001
        pass

    ap = argparse.ArgumentParser(description="OCR bù cho đề thi pre-upload (sinh document_ocr).")
    ap.add_argument("--dry-run", action="store_true",
                    help="Gắn nhãn + in, KHÔNG ghi document_ocr (sổ ai_usage vẫn ghi lượt gọi Gemini: tiền đã tiêu).")
    ap.add_argument("--limit", type=int, default=None, help="Chỉ xử lý N đề đầu (chạy thử).")
    ap.add_argument("--sleep", type=float, default=0.5, help="Giãn cách (giây) giữa các call Gemini.")
    ap.add_argument("--path-prefix", default=None, help="Chỉ đề có image_path bắt đầu bằng tiền tố này.")
    args = ap.parse_args()

    conn = await asyncpg.connect(DATABASE_URL)
    # labeling.py ghi sổ ai_usage qua pool của app; script không có người gọi nên thẻ để user NULL.
    await init_pool()
    ai_usage.tag_request(None, "exam")

    rows = await conn.fetch(
        """
        SELECT d.id, d.course_id, d.image_path, d.file_name
        FROM documents d
        WHERE d.doc_type = 'exam' AND d.ocr_status = 'pending'
          AND d.image_path IS NOT NULL AND d.deleted_at IS NULL
          AND NOT EXISTS (SELECT 1 FROM document_ocr o WHERE o.document_id = d.id)
          AND ($1::text IS NULL OR d.image_path LIKE $1 || '%')
        ORDER BY d.image_path
        """,
        args.path_prefix,
    )
    if args.limit is not None:
        rows = rows[: args.limit]

    # Catalog đầy đủ để khớp môn (id/name/code) — như courses của frontend.
    catalog = [
        {"id": r["id"], "name": r["name"], "code": r["code"] or ""}
        for r in await conn.fetch("SELECT id, name, code FROM courses")
    ]
    cname = {c["id"]: c["name"] for c in catalog}

    total = len(rows)
    log(f"[{_ts()}] Đề cần OCR bù: {total}" + (f" (prefix={args.path_prefix!r})" if args.path_prefix else ""))
    log("           (chạy lại lệnh sẽ chỉ xử lý đề CHƯA có OCR — đề đã xong được bỏ qua)")
    if args.dry_run:
        log(">>> DRY-RUN: KHÔNG ghi DB <<<")

    ok = missing = errors = mism = unver = 0
    low_conf: list[tuple] = []
    mismatches: list[tuple] = []
    unverified: list[tuple] = []
    failed: list[tuple] = []

    def tally() -> str:
        return f"ok={ok} lệch={mism} chưa_xác_thực={unver} lỗi={errors} thiếu={missing}"

    interrupted = False
    try:
        for idx, row in enumerate(rows, 1):
            doc_id, course_id = row["id"], row["course_id"]
            image_path, file_name = row["image_path"], row["file_name"]
            path = UPLOADS_DIR / image_path
            log(f"[{idx}/{total}] {_ts()} {image_path}")

            if not path.is_file():
                missing += 1
                failed.append((str(doc_id), image_path, "thiếu file trên đĩa"))
                log(f"    ✗ THIẾU FILE trên đĩa | {tally()}")
                continue

            try:
                if idx > 1 and args.sleep:
                    await asyncio.sleep(args.sleep)
                label = await _label_with_retry(path.read_bytes(), Path(image_path).suffix, filename=file_name)
            except Exception as e:  # noqa: BLE001
                errors += 1
                failed.append((str(doc_id), image_path, f"lỗi gắn nhãn: {e}"))
                log(f"    ✗ LỖI gắn nhãn: {e} — giữ pending | {tally()}")
                continue

            if label is None:
                log("    ✗ label=None (thiếu GEMINI_API_KEY?) — DỪNG (đề còn lại giữ pending).")
                break

            conf = getattr(label, "confidence", None) or 0.0
            subj = label.subject_name or "—"

            # Khớp môn như app (chỉ để phân loại; KHÔNG sửa course_id).
            matched_id, _ = _resolve_course(catalog, label.subject_name or "", course_id)
            if not matched_id and label.course_code:
                by_code = _match_by_code(catalog, label.course_code)
                if by_code:
                    matched_id = by_code["id"]

            if not matched_id:
                verdict = "chưa xác thực"
                unver += 1
                unverified.append((str(doc_id), subj, image_path))
            elif matched_id == course_id:
                verdict = f"KHỚP ({course_id})"
            else:
                verdict = f"LỆCH (thư mục={course_id} ≠ nội dung={matched_id})"
                mism += 1
                mismatches.append((course_id, cname.get(course_id, course_id), matched_id,
                                   cname.get(matched_id, matched_id), str(doc_id), subj))

            if conf < LOW_CONF:
                low_conf.append((conf, str(doc_id), image_path))

            log(f"    ✓ {subj} | {label.exam_type or '—'} | {label.academic_year or '—'} "
                f"| mã đề {label.exam_code or '—'} | conf={conf:.2f} | môn: {verdict}")

            if args.dry_run:
                ok += 1
                log(f"    (dry-run) | {tally()}")
                continue

            try:
                await _write_ocr(conn, doc_id, label)
                ok += 1
                log(f"    ↳ đã ghi document_ocr | {tally()}")
            except Exception as e:  # noqa: BLE001
                errors += 1
                failed.append((str(doc_id), image_path, f"lỗi ghi DB: {e}"))
                log(f"    ✗ LỖI ghi DB: {e} — giữ pending | {tally()}")
    except KeyboardInterrupt:
        interrupted = True
        log(f"\n! Nhận Ctrl-C — dừng sớm. Đề đã ghi vẫn giữ; chạy lại để làm tiếp. | {tally()}")

    await conn.close()
    await close_pool()

    log("\n===== TỔNG KẾT" + (" (DỪNG SỚM)" if interrupted else "") + " =====")
    log(f"Tổng đề xét : {total}")
    log(f"Gắn nhãn/ghi: {ok}" + (" (dry-run: không ghi)" if args.dry_run else ""))
    log(f"Chưa xác thực môn: {unver}   |   Lệch môn: {mism}")
    log(f"Thiếu file  : {missing}   |   Lỗi: {errors}")

    if low_conf:
        log(f"\n--- Confidence thấp (<{LOW_CONF}) — nên soát tay ({len(low_conf)}): ---")
        for c, did, p in sorted(low_conf):
            log(f"  conf={c:.2f}  {did}  {p}")

    if mismatches:
        log(f"\n--- LỆCH môn (thư mục ≠ môn khớp từ nội dung) — CHỈ cảnh báo, KHÔNG tự sửa ({len(mismatches)}): ---")
        for cid, cn, mid, mn, did, subj in mismatches:
            log(f"  thư mục={cid} ('{cn}')  vs  nội dung={mid} ('{mn}')  | Gemini='{subj}'  [{did}]")

    if unverified:
        log(f"\n--- Chưa xác thực được môn từ nội dung (vd Gemini trả tên tiếng Anh) ({len(unverified)}): ---")
        for did, subj, p in unverified:
            log(f"  Gemini='{subj}'  {did}  {p}")

    if failed:
        log(f"\n--- ĐỀ CÒN LỖI/THIẾU — vẫn pending, CHẠY LẠI LỆNH để làm tiếp ({len(failed)}): ---")
        for did, p, why in failed:
            log(f"  {did}  {p}  — {why}")


if __name__ == "__main__":
    asyncio.run(main())
