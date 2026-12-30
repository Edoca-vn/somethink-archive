"""
Duyệt OCR hàng loạt bằng sub-agent (scripts/ocr_review_agent.py + scripts/apply_ocr_review.py): đề thi người
dùng đăng mà chưa ai duyệt nội dung.

Luật ký, bộ kiểm draft và cách dựng dòng gói là hàm thuần, chạy trên blocks tổng hợp. Phần nạp cần DB thật vì
kiểm cổng (hash, chữ ký, dòng duyệt của người), chữ ký, hậu-ký và đường gỡ.
"""

import json
import uuid

import pytest

from app.chunking import _build_chunks, load_doc
from scripts.apply_ocr_review import apply_doc, post_sign, reverse_doc, unsign_extra_copies
from scripts.corpus_bundle import md5_text
from scripts import ocr_review_agent
from scripts.ocr_review_agent import (REVIEWER_EMAIL, SIGN, bundle_rows, evaluate, export_sql, fetch_cmd,
                                      math_problems, sign_policy, upload_path)

DOC = "0b7d8a10-0000-5000-8000-000000000001"
BLOCKS = [
    {"type": "header", "text": "ĐẠI HỌC QUỐC GIA HÀ NỘI", "bbox": [0, 0, 500, 30], "page_idx": 0},
    {"type": "text", "text": "Câu 1. Tính tích phân $\\int_0^1 x\\,dx$.", "bbox": [0, 40, 900, 80], "page_idx": 0},
    {"type": "text", "text": "nháp: = 1/2", "bbox": [700, 85, 900, 100], "page_idx": 0},
    {"type": "text", "text": "Cau 2. Tim gioi han", "bbox": [0, 110, 900, 150], "page_idx": 0},
    {"type": "image", "img_path": "images/abc.jpg", "bbox": [0, 160, 500, 400], "page_idx": 0},
    {"type": "footer", "text": "Cán bộ coi thi không giải thích gì thêm", "bbox": [0, 950, 900, 990], "page_idx": 0},
]
BLOCKS_TEXT = json.dumps(BLOCKS, ensure_ascii=False)
META = {"academic_year": "2023-2024", "semester": "Học kỳ I", "exam_type": "Cuối kỳ", "exam_code": "1",
        "duration_min": 90, "subject_name": "Giải tích 1", "student_track": None}


def _row(**kw) -> dict:
    row = {"id": DOC, "image_path": f"{DOC}.jpg", "doc_type": "exam", "blocks": BLOCKS_TEXT,
           "blocks_hash": md5_text(BLOCKS_TEXT), "course_name": "Giải tích 1", "course_code": "MAT1041",
           "faculty_id": "toan-co-tin", "part_order": None, "meta": META, "uploaded_at": "2024-01-01T00:00:00+00:00",
           "reviewed_at": None, "n_reviews": 0, "n_inserts": 0, "n_boundaries": 0, "cluster": None,
           "embed_status": "pending", "effective_text_null": True, "duplicate_group_id": DOC}
    row.update(kw)
    return row


def _draft(row: dict, **kw) -> dict:
    draft = {
        "doc": row["id"], "blocks_hash": row["blocks_hash"], "status": "ok",
        "reviews": [
            {"block": 2, "verdict": "remove", "reason": "handwriting"},
            {"block": 3, "verdict": "replace", "reason": "ocr_error", "text": "Câu 2. Tìm giới hạn $\\lim_{x\\to 0} \\frac{\\sin x}{x}$."},
        ],
        "inserts": [{"ref": "i1", "after": 4, "text": "Câu 3. Chứng minh $f$ liên tục."}],
        "bai": [{"at": 1, "label": "Câu 1"}, {"at": 3, "label": "Câu 2", "section": "tự luận"},
                {"at": "i1", "label": "Câu 3"}, {"at": 5, "dropped": True}],
    }
    draft.update(kw)
    return draft


def _member(id_: str, uploaded_at: str, *, batch=True, signed=False, deleted=False) -> dict:
    return {"id": id_, "uploaded_at": uploaded_at, "batch": batch, "signed": signed, "deleted": deleted}


# ── luật ký ──────────────────────────────────────────────────────────────────

def test_sign_policy_mot_minh_thi_ky():
    assert sign_policy(_row()) == SIGN


def test_sign_policy_trung_ban_da_ky_thi_khong_ky():
    row = _row(cluster=[_member("a", "2020-01-01T00:00:00+00:00", batch=False, signed=True)])
    assert sign_policy(row) == "no_sign_dup_signed"


def test_sign_policy_ban_da_ky_nhung_da_go_khong_chan():
    row = _row(cluster=[_member("a", "2020-01-01T00:00:00+00:00", batch=False, signed=True, deleted=True)])
    assert sign_policy(row) == SIGN


def test_sign_policy_cum_toan_ban_trong_lo_chi_ky_ban_nop_som_nhat():
    earlier = _row(cluster=[_member("z", "2024-06-01T00:00:00+00:00")])
    later = _row(cluster=[_member("a", "2023-06-01T00:00:00+00:00")])
    assert sign_policy(earlier) == SIGN
    assert sign_policy(later) == "no_sign_dup_nonhead"


def test_sign_policy_hoa_gio_thi_id_nho_hon_thang():
    same = "2024-01-01T00:00:00+00:00"
    assert sign_policy(_row(cluster=[_member("ffffffff", same)])) == SIGN
    assert sign_policy(_row(cluster=[_member("00000000", same)])) == "no_sign_dup_nonhead"


def test_sign_policy_ban_ngoai_lo_chua_ky_khong_chan():
    assert sign_policy(_row(cluster=[_member("a", "2020-01-01T00:00:00+00:00", batch=False)])) == SIGN


def test_sign_policy_da_co_cong_nguoi_thi_bo_qua():
    assert sign_policy(_row(n_reviews=1)) == "skip_existing"


@pytest.mark.parametrize("status", ["pending", "rejected"])
def test_sign_policy_de_chua_phe_duyet_thi_khong_ky(status):
    assert sign_policy(_row(approval_status=status)) == "no_sign_not_approved"
    assert sign_policy(_row(approval_status=status, n_reviews=1)) == "skip_existing"


def test_sign_policy_de_da_phe_duyet_van_theo_luat_trung():
    assert sign_policy(_row(approval_status="approved")) == SIGN
    row = _row(approval_status="approved", cluster=[_member("a", "2020-01-01T00:00:00+00:00", signed=True)])
    assert sign_policy(row) == "no_sign_dup_signed"


def test_export_sql_loc_de_co_nguoi_dang_va_co_batch_cung_vi_tu():
    sql = export_sql()
    where = sql.split("\nWHERE ", 1)[1]
    assert "d.doc_type = 'exam' AND d.uploaded_by IS NOT NULL AND d.deleted_at IS NULL" in where
    assert "'batch', COALESCE(m.doc_type = 'exam' AND m.uploaded_by IS NOT NULL, false)" in sql
    assert "'approval_status', d.approval_status" in sql
    assert sql.startswith("SET default_transaction_read_only = on;")


def test_fetch_cmd_lay_may_chu_tu_bien_moi_truong(monkeypatch):
    monkeypatch.setenv("OCR_REVIEW_HOST_WORK", "/host/work")
    monkeypatch.setenv("OCR_REVIEW_SSH", "deploy@prod.test")
    row = _row()
    cmd = fetch_cmd(row)
    assert cmd.startswith('ssh deploy@prod.test "docker exec ')
    assert cmd.endswith(f' > "/host/work/files/{row["image_path"]}"')


def test_fetch_cmd_thieu_may_chu_thi_bao_ro_ten_bien(monkeypatch):
    monkeypatch.setenv("OCR_REVIEW_HOST_WORK", "/host/work")
    monkeypatch.delenv("OCR_REVIEW_SSH", raising=False)
    with pytest.raises(SystemExit, match="OCR_REVIEW_SSH"):
        fetch_cmd(_row())


def test_upload_path_roi_ve_files_khi_dev_thieu_tep(tmp_path, monkeypatch):
    uploads, files = tmp_path / "uploads", tmp_path / "files"
    uploads.mkdir()
    files.mkdir()
    monkeypatch.setattr(ocr_review_agent, "UPLOADS_DIR", uploads)
    monkeypatch.setattr(ocr_review_agent, "FILES_DIR", files)
    row = _row()
    assert upload_path(row) == uploads / row["image_path"]          # không đâu có ⇒ báo đường dẫn uploads
    (files / row["image_path"]).write_bytes(b"x")
    assert upload_path(row) == files / row["image_path"]
    (uploads / row["image_path"]).write_bytes(b"y")
    assert upload_path(row) == uploads / row["image_path"]          # dev có thì ưu tiên dev


# ── bộ kiểm draft ────────────────────────────────────────────────────────────

def test_evaluate_draft_dung_ra_dung_chunk():
    row = _row()
    res = evaluate(row, _draft(row))
    assert res["errors"] == []
    assert [c["label"] for c in res["chunks"]] == ["Câu 1", "Câu 2", "Câu 3"]
    first = res["chunk_rows"][0]["content"]
    assert first.startswith("[Giải tích 1 · MAT1041 · Cuối kỳ 2023-2024 · Đề 1]\n\nCâu 1.")
    assert "nháp" not in "".join(r["content"] for r in res["chunk_rows"])
    assert "Cán bộ coi thi" not in res["chunk_rows"][-1]["content"]
    # Câu 2 có section tay ⇒ manual; còn lại trùng gợi ý của máy ⇒ auto
    assert [b["source"] for b in res["boundaries"]] == ["auto", "manual", "auto", "auto"]


def test_evaluate_tu_them_moc_bo_dai_rac_cuoi_khi_draft_quen():
    row = _row()
    res = evaluate(row, _draft(row, bai=[{"at": 1, "label": "Câu 1"}, {"at": 3, "label": "Câu 2"},
                                        {"at": "i1", "label": "Câu 3"}]))
    assert res["errors"] == []
    assert res["boundaries"][-1]["dropped"] and res["boundaries"][-1]["block_index"] == 5
    assert "Cán bộ coi thi" not in res["chunk_rows"][-1]["content"]
    assert any("tự thêm mốc bỏ" in w for w in res["warnings"])


def test_evaluate_replace_trung_nguyen_van_bi_bo_khi_dung_goi():
    from datetime import datetime, timezone
    row = _row()
    draft = _draft(row)
    draft["reviews"].append({"block": 1, "verdict": "replace", "reason": "ocr_error", "text": BLOCKS[1]["text"] + "  "})
    res = evaluate(row, draft)
    assert any("trùng nguyên văn" in w for w in res["warnings"])
    rows = bundle_rows(row, res, datetime(2026, 10, 14, tzinfo=timezone.utc))
    assert [r["block_index"] for r in rows["reviews"]] == [2, 3]


def test_evaluate_footer_lot_vao_chunk_la_loi_tru_khi_keep():
    row = _row()
    assert not any("footer" in e for e in evaluate(row, _draft(row))["errors"])   # mốc bỏ đã chặn footer
    blocks = BLOCKS[:5] + [BLOCKS[5], {"type": "text", "text": "Câu 4. Hết.", "bbox": [0, 0, 1, 1], "page_idx": 0}]
    text = json.dumps(blocks, ensure_ascii=False)
    row2 = _row(blocks=text, blocks_hash=md5_text(text))
    bai = [{"at": 1, "label": "Câu 1"}, {"at": 3, "label": "Câu 2"}, {"at": "i1", "label": "Câu 3"}, {"at": 6, "label": "Câu 4"}]
    res2 = evaluate(row2, _draft(row2, bai=bai))
    assert any("footer" in e and "nằm trong chunk" in e for e in res2["errors"])
    draft = _draft(row2, bai=bai)
    draft["reviews"].append({"block": 5, "verdict": "keep"})   # nội dung thật bị gán nhầm loại footer
    res3 = evaluate(row2, draft)
    assert res3["errors"] == [] and not any("keep không kèm level" in w for w in res3["warnings"])
    # needs_human: chỉ cảnh báo
    assert any("nằm trong chunk" in w for w in evaluate(row2, _draft(row2, bai=bai, status="needs_human", reason="x"))["warnings"])


def test_evaluate_phan_dau_dai_la_loi_tru_khi_front_ok_hoac_du_kien_chung():
    long_intro = {"type": "text", "text": "Dữ liệu Sales.csv lưu ở D:\\NM-PTDL gồm các biến sau. " * 40,
                  "bbox": [0, 30, 900, 39], "page_idx": 0}
    blocks = [BLOCKS[0], long_intro] + BLOCKS[1:]
    text = json.dumps(blocks, ensure_ascii=False)
    row = _row(blocks=text, blocks_hash=md5_text(text))
    base = {"reviews": [{"block": 3, "verdict": "remove", "reason": "handwriting"}],
            "inserts": [], "bai": [{"at": 2, "label": "Câu 1"}, {"at": 4, "label": "Câu 2"}]}
    assert any("phần trước mốc đầu" in e for e in evaluate(row, _draft(row, **base))["errors"])
    assert evaluate(row, _draft(row, **base, front_ok="chỉ là hướng dẫn thi"))["errors"] == []
    shared = dict(base, bai=[{"at": 1, "label": "Dữ kiện chung"}] + base["bai"])
    res = evaluate(row, _draft(row, **shared))
    assert res["errors"] == [], res["errors"]          # đường dẫn D:\NM-PTDL không bị coi là lệnh LaTeX
    assert [c["label"] for c in res["chunks"]][0] == "Dữ kiện chung"
    assert not any("không theo dạng" in w for w in res["warnings"])


def test_evaluate_bai_auto_dung_goi_y_tren_noi_dung_da_sua():
    row = _row()
    res = evaluate(row, _draft(row, bai="auto"))
    assert res["errors"] == []
    assert [c["label"] for c in res["chunks"]] == ["Câu 1", "Câu 2", "Câu 3"]


@pytest.mark.parametrize("patch, needle", [
    ({"reviews": [{"block": 9, "verdict": "remove", "reason": "other"}]}, "ngoài phạm vi"),
    ({"reviews": [{"block": 3, "verdict": "replace", "reason": "ocr_error"}]}, "bắt buộc có text"),
    ({"reviews": [{"block": 3, "verdict": "remove"}]}, "cần reason"),
    ({"bai": [{"at": 2, "label": "Câu 1"}], "reviews": [{"block": 2, "verdict": "remove", "reason": "handwriting"}]},
     "không còn trong nội dung"),
    ({"bai": []}, "0 chunk"),
    ({"bai": [{"at": "i9", "label": "Câu 1"}]}, "ref của một insert"),
    ({"status": "needs_human"}, "needs_human phải có reason"),
    ({"blocks_hash": "x"}, "blocks_hash phải là"),
    ({"bai": [{"at": 1, "label": "Câu 1"}, {"at": 3, "label": "Câu 1"}]}, "nhãn bài trùng nhau"),
    ({"inserts": [{"ref": "i1", "after": 4, "text": "Câu 3. Đo $5 \text{ cm}$."}]}, "ký tự điều khiển (\\t)"),
    ({"reviews": [{"block": 3, "verdict": "replace", "reason": "ocr_error", "text": "Câu 2. $\frac{1}{2}$"}]},
     "ký tự điều khiển (\\f)"),
])
def test_evaluate_bat_loi(patch, needle):
    row = _row()
    res = evaluate(row, _draft(row, **patch))
    assert any(needle in e for e in res["errors"]), res["errors"]


def test_evaluate_loi_cong_thuc_chan_de_ok_nhung_chi_canh_bao_needs_human():
    row = _row()
    bad = [{"block": 3, "verdict": "replace", "reason": "ocr_error", "text": "Câu 2. Tìm \\(x\\) với \\frac{1}{2}"}]
    ok = evaluate(row, _draft(row, reviews=bad))
    assert any("ngoài cặp" in e for e in ok["errors"])
    human = evaluate(row, _draft(row, reviews=bad, status="needs_human", reason="mờ"))
    assert human["errors"] == [] and any("ngoài cặp" in w for w in human["warnings"])


@pytest.mark.parametrize("text, needle", [
    ("Cho $$$$ x", "$$$$"),
    ("Giá trị $x = 1\nvà y$", "lẻ"),
    ("Tính \\frac{1}{2}", "ngoài cặp"),
    ("Tính x^{2}", "ngoài cặp"),
    ("Xét \\[x^2\\]", "\\("),
    ("với độ tin cậy 95\\%.", "ngoài cặp"),
    ("biến Item\\_Outlet\\_Type", "ngoài cặp"),
    ("với $\\alpha = 5%$ hãy kiểm định", "`%` trần"),
])
def test_math_problems_bat_cu_phap_khong_render(text, needle):
    assert any(needle in p for p in math_problems(text))


@pytest.mark.parametrize("text", [
    "Cho $f(x)=x^2$ và $$\\begin{aligned} a &= b \\\\[2pt] c &= d \\end{aligned}$$",
    "Giá vé \\$5 một người",
    "Chữ thường không có công thức",
    "độ tin cậy $95\\%$, biến Item_Type",
])
def test_math_problems_cho_qua_cu_phap_dung(text):
    assert math_problems(text) == []


# ── dòng gói ─────────────────────────────────────────────────────────────────

def test_bundle_rows_noi_insert_va_giu_thu_tu():
    from datetime import datetime, timezone
    row = _row()
    draft = _draft(row)
    draft["inserts"].append({"ref": "i2", "after": 4, "text": "Câu 4. Thêm."})
    draft["bai"].insert(3, {"at": "i2", "label": "Câu 4"})
    draft["reviews"].append({"block": 0, "verdict": "keep"})       # keep trơn ⇒ không ghi
    res = evaluate(row, draft)
    assert res["errors"] == []
    rows = bundle_rows(row, res, datetime(2026, 10, 14, tzinfo=timezone.utc))
    assert [r["block_index"] for r in rows["reviews"]] == [2, 3]
    assert json.loads(rows["reviews"][1]["block"]) == BLOCKS[3]
    ins = {r["text"][:6]: r for r in rows["inserts"]}
    assert ins["Câu 3."]["created_at"] < ins["Câu 4."]["created_at"]
    by_label = {b["label"]: b for b in rows["boundaries"]}
    assert by_label["Câu 3"]["insert_id"] == ins["Câu 3."]["id"]
    assert by_label["Câu 1"]["block_index"] == 1 and by_label["Câu 1"]["insert_id"] is None
    assert {r["reviewed_by_email"] for r in rows["reviews"]} == {REVIEWER_EMAIL}


# ── nạp (DB) ─────────────────────────────────────────────────────────────────

@pytest.fixture
async def review_db(conn, admin_in_db):
    doc_id = uuid.UUID(DOC)
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, file_name, image_path, uploaded_by, approval_status, "
        "content_hash, embed_status, content_ocr_status) "
        "VALUES ($1, 'gt1', 'exam', 'ocr review test', $2, $3, 'approved', 'ocrreviewhash', 'pending', 'done')",
        doc_id, f"{DOC}.jpg", admin_in_db)
    await conn.execute(
        "INSERT INTO document_content (document_id, markdown, blocks) VALUES ($1, '', $2::jsonb)",
        doc_id, BLOCKS_TEXT)
    blocks_text = await conn.fetchval("SELECT blocks::text FROM document_content WHERE document_id = $1", doc_id)
    try:
        yield {"row": _row(blocks=blocks_text, blocks_hash=md5_text(blocks_text)), "reviewer": admin_in_db}
    finally:
        await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


def _bundle_doc(row: dict, sign: bool = True) -> dict:
    from datetime import datetime, timezone
    res = evaluate(row, _draft(row))
    assert res["errors"] == []
    return {"id": row["id"], "image_path": row["image_path"], "blocks_hash": row["blocks_hash"], "sign": sign,
            "reviewer_email": REVIEWER_EMAIL, "rows": bundle_rows(row, res, datetime.now(timezone.utc)),
            "prev": {"embed_status": "pending", "effective_text_null": True, "duplicate_group_id": None},
            "labels": [c["label"] for c in res["chunks"]]}


async def test_apply_ky_va_chunker_doc_ra_dung_bai(conn, review_db):
    doc = _bundle_doc(review_db["row"])
    users = {REVIEWER_EMAIL: review_db["reviewer"]}
    assert await apply_doc(conn, doc, users, dry_run=False) == ("signed", None)
    await post_sign(conn, uuid.UUID(DOC))

    signed = await conn.fetchrow(
        "SELECT reviewed_by, reviewed_blocks_hash = md5(blocks::text) AS fresh, effective_text "
        "FROM document_content WHERE document_id = $1", uuid.UUID(DOC))
    assert signed["reviewed_by"] == review_db["reviewer"] and signed["fresh"]
    assert "Tìm giới hạn" in signed["effective_text"] and "nháp" not in signed["effective_text"]
    assert await conn.fetchval("SELECT embed_status FROM documents WHERE id = $1", uuid.UUID(DOC)) == "pending"
    items, boundaries, _ = await load_doc(conn, uuid.UUID(DOC), "exam")
    chunks, _, _ = _build_chunks(items, boundaries)
    assert [c["label"] for c in chunks] == doc["labels"]

    # chạy lại: đã ký ⇒ bỏ qua, không ghi đôi
    assert (await apply_doc(conn, doc, users, dry_run=False))[0] == "skipped"


async def test_apply_khong_ky_va_dry_run_khong_ghi(conn, review_db):
    users = {REVIEWER_EMAIL: review_db["reviewer"]}
    assert await apply_doc(conn, _bundle_doc(review_db["row"]), users, dry_run=True) == ("signed", None)
    assert await conn.fetchval("SELECT count(*) FROM document_block_reviews WHERE document_id = $1", uuid.UUID(DOC)) == 0
    assert await apply_doc(conn, _bundle_doc(review_db["row"], sign=False), users, dry_run=False) == ("written", None)
    assert await conn.fetchval("SELECT reviewed_at FROM document_content WHERE document_id = $1", uuid.UUID(DOC)) is None
    assert await conn.fetchval("SELECT count(*) FROM document_bai_boundaries WHERE document_id = $1", uuid.UUID(DOC)) == 4


async def test_apply_bo_qua_khi_hash_lech_hoac_nguoi_da_lam(conn, review_db):
    users = {REVIEWER_EMAIL: review_db["reviewer"]}
    stale = _bundle_doc(review_db["row"])
    stale["blocks_hash"] = "0" * 32
    assert (await apply_doc(conn, stale, users, dry_run=False))[0] == "skipped"
    await conn.execute(
        "INSERT INTO document_bai_boundaries (document_id, block_index, label, source, blocks_hash) "
        "VALUES ($1, 1, 'Câu 1', 'manual', $2)", uuid.UUID(DOC), review_db["row"]["blocks_hash"])
    outcome, reason = await apply_doc(conn, _bundle_doc(review_db["row"]), users, dry_run=False)
    assert outcome == "skipped" and "dòng duyệt" in reason


async def test_go_ky_ban_trung_lo_ra_sau_so_trung_lai(conn, review_db):
    doc_a = uuid.UUID(DOC)
    doc_b = uuid.UUID("0b7d8a10-0000-5000-8000-000000000002")
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, file_name, image_path, uploaded_by, approval_status, "
        "content_hash, embed_status, content_ocr_status, uploaded_at) "
        "VALUES ($1, 'gt1', 'exam', 'ocr review test 2', $2, $3, 'approved', 'ocrreviewhash2', 'pending', 'done', "
        "now() + interval '1 day')",
        doc_b, f"{doc_b}.jpg", review_db["reviewer"])
    await conn.execute("INSERT INTO document_content (document_id, markdown, blocks) VALUES ($1, '', $2::jsonb)",
                       doc_b, BLOCKS_TEXT)
    try:
        users = {REVIEWER_EMAIL: review_db["reviewer"]}
        row_b = dict(review_db["row"], id=str(doc_b), image_path=f"{doc_b}.jpg")
        bundle = {str(doc_a): _bundle_doc(review_db["row"]), str(doc_b): _bundle_doc(row_b)}
        for d in bundle.values():
            assert (await apply_doc(conn, d, users, dry_run=False))[0] == "signed"
        # so trùng lại gộp hai bản vào một cụm
        await conn.execute("UPDATE documents SET duplicate_group_id = $1 WHERE id = ANY($2::uuid[])", doc_a, [doc_a, doc_b])

        # cả hai đều do gói ký ⇒ giữ bản nộp sớm hơn (A), gỡ B
        out = await unsign_extra_copies(conn, [doc_a, doc_b], review_db["reviewer"], bundle)
        assert len(out) == 1 and out[0].startswith(str(doc_b)[:8])
        signed = await conn.fetch("SELECT document_id FROM document_content WHERE reviewed_at IS NOT NULL "
                                  "AND document_id = ANY($1::uuid[])", [doc_a, doc_b])
        assert [r["document_id"] for r in signed] == [doc_a]
        assert await conn.fetchval("SELECT count(*) FROM document_block_reviews WHERE document_id = $1", doc_b) > 0

        # bản ký ngoài gói thắng: B ký tay trước, A là bản gói vừa ký ⇒ gỡ A dù A nộp sớm hơn
        await conn.execute("UPDATE document_content SET reviewed_at = now(), reviewed_by = $2, "
                           "reviewed_blocks_hash = md5(blocks::text) WHERE document_id = $1", doc_b, review_db["reviewer"])
        out = await unsign_extra_copies(conn, [doc_a], review_db["reviewer"], bundle)
        assert len(out) == 1 and out[0].startswith(str(doc_a)[:8]) and "ngoài gói" in out[0]
        assert await conn.fetchval("SELECT reviewed_at FROM document_content WHERE document_id = $1", doc_a) is None
    finally:
        await conn.execute("DELETE FROM documents WHERE id = $1", doc_b)


async def test_reverse_tra_ve_trang_thai_luc_xuat(conn, review_db):
    doc = _bundle_doc(review_db["row"])
    await apply_doc(conn, doc, {REVIEWER_EMAIL: review_db["reviewer"]}, dry_run=False)
    await post_sign(conn, uuid.UUID(DOC))
    await reverse_doc(conn, doc, review_db["reviewer"])
    state = await conn.fetchrow(
        "SELECT dc.reviewed_at, dc.effective_text, d.embed_status, "
        "(SELECT count(*) FROM document_block_reviews WHERE document_id = d.id) "
        "+ (SELECT count(*) FROM document_block_inserts WHERE document_id = d.id) "
        "+ (SELECT count(*) FROM document_bai_boundaries WHERE document_id = d.id) AS n "
        "FROM documents d JOIN document_content dc ON dc.document_id = d.id WHERE d.id = $1", uuid.UUID(DOC))
    assert tuple(state) == (None, None, "pending", 0)
