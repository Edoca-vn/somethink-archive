"""
Duyệt OCR + chia bài hàng loạt bằng sub-agent Claude Code, mỗi đề một agent mới. Lô việc là các đề thi người
dùng đăng mà chưa ai duyệt nội dung.

    export-sql → <work>/export.sql          SQL CHỈ ĐỌC, người dùng chạy trên prod (lệnh ở dưới)
    prepare    → <work>/docs/<id>/          packet.md + p<k>.png (khung block), p/<id8>.md, tools.sh, index.tsv
    check <id> → <work>/check/<id>.json     kiểm draft/<id>.json + dựng chunk thật (tools.sh check thêm KaTeX)
    zoom <id> <block> | zoom <id> p<k> x0 y0 x1 y1   ảnh cắt sát một block / một vùng (hệ 0–1000)
    status                                  đếm đề xong / ok / needs_human / còn thiếu
    build      → <work>/bundle.json         gói cho scripts.apply_ocr_review + needs_human.md
    seed-dev                                chép blocks prod vào DB dev (đề chưa có OCR trên dev) + ZIP trang

Chạy bằng container một lần, thư mục làm việc gắn vào /work; mỗi lô một thư mục việc riêng, truyền đường dẫn
phía máy qua env (packet và tools.sh in đường dẫn cho agent chạy trên máy). OCR_REVIEW_SSH=<user>@<host> là máy
chủ prod, chỉ cần khi phải kéo tệp gốc về. Vd:
    docker compose -p somethink run --rm --no-deps -e OCR_REVIEW_HOST_WORK=<work> -e OCR_REVIEW_REPO=<repo> -v <repo>/src/backend/scripts:/app/scripts -v <work>:/work backend python -m scripts.ocr_review_agent prepare

Blocks lấy ở prod (dev không OCR các đề này), bằng một lệnh chỉ đọc chạy trên máy người dùng:
    cat <work>/export.sql | ssh <prod> "docker exec -i somethink-db-1 psql -U postgres -d somethink -q -At" > <work>/export/prod_ocr.jsonl
Mỗi dòng một đề. `blocks` đi dưới dạng CHUỖI `blocks::text` nên md5 tính lại ở đây khớp từng byte với prod
— mọi dòng duyệt gắn `blocks_hash` này, lệch một byte là dòng duyệt thành stale trong im lặng.
Tệp gốc đọc ở uploads của dev, thiếu thì ở <work>/files/<image_path> (prepare in lệnh kéo từ prod).

Agent chỉ ghi `draft/<id>.json`; `tools.sh check <id>` qua sạch thì chép sang `decisions/<id>.json`
(tồn tại tệp = đề xong, nên bị ngắt giữa chừng thì chạy tiếp từ đề chưa có). Luật duyệt: ocr_review_rubric.md.
Chunk xem trước dựng bằng ĐÚNG các hàm chunker và trang duyệt dùng (blocks.effective_items/detect_bai,
chunking._build_chunks/_chunk_row) nên khớp với chunk mà quét 45' sẽ sinh sau khi ký.
"""

import argparse
import asyncio
import hashlib
import io
import json
import os
import re
import sys
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from app.blocks import BAI_RE, DROP_TYPES, block_text, detect_bai, effective_items
from app.chunking import _build_chunks, _chunk_row
from app.config import DATABASE_URL, MINERU_ZIPS_DIR, UPLOADS_DIR
from app.labeling import DUAL_FIELDS, hieu_luc_mot
from app.routes.ocr import _REASONS, _VERDICTS

from .corpus_bundle import BOUNDARIES, INSERTS, REVIEWS, md5_text

WORK = Path("/work")
EXPORT_PATH = WORK / "export" / "prod_ocr.jsonl"
FILES_DIR = WORK / "files"   # tệp gốc kéo từ prod cho đề dev không có
TOOLS_CONTAINER = "ocr-review-tools"
PROD_BACKEND = "somethink-backend-1"   # tệp gốc ở /app/data/uploads trong container (chủ 10001)
REVIEWER_EMAIL = "somethink.services@gmail.com"   # người ký 99 đề cũ — cùng một tài khoản dịch vụ
BUNDLE_KIND = "ocr_review"

PAGE_EDGE = 1400          # ảnh trang cho agent: đủ đọc chữ đề in, ~1,9k token mỗi trang
ZOOM_EDGE = 1400          # ảnh cắt: phóng tới cạnh dài này (không quá 3 lần độ phân giải gốc)
ZOOM_SRC_EDGE = 3000      # PDF render nét tới cạnh này trước khi cắt
ZOOM_MARGIN = 15          # lề quanh bbox, hệ 0–1000
BIG_IMAGE_AREA = 0.08     # block ảnh chiếm từ 8% trang trở lên ⇒ cờ "xem có chữ không"
CHUNK_MIN = 30
CHUNK_MAX = 4000
FRONT_MAX = 1200          # phần trước mốc bài đầu (bị loại khỏi chunk) dài quá ⇒ nghi đặt mốc muộn
SHARED_LABEL = "Dữ kiện chung"   # đoạn đề bài/bảng số liệu dùng chung cho nhiều câu, đứng trước câu 1
SECTIONS = {"trắc nghiệm", "tự luận"}
STATUSES = {"ok", "needs_human"}
SIGN = "sign"

_TYPE_COLORS = {
    "text": (30, 100, 230), "title": (220, 40, 40), "header": (150, 150, 150), "footer": (150, 150, 150),
    "page_number": (150, 150, 150), "equation": (20, 150, 60), "interline_equation": (20, 150, 60),
    "image": (240, 130, 0), "chart": (240, 130, 0), "table": (140, 60, 200), "list": (30, 100, 230),
}


# ---------------------------------------------------------------------------
# Cấu hình phía máy — đọc lúc dùng, thiếu thì báo rõ biến nào
# ---------------------------------------------------------------------------

def _required_env(name: str, meaning: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(f"thiếu biến môi trường {name} ({meaning})")
    return value


def host_work() -> str:
    return _required_env("OCR_REVIEW_HOST_WORK", "đường dẫn phía máy của thư mục việc")


def host_repo() -> str:
    return _required_env("OCR_REVIEW_REPO", "đường dẫn phía máy của repo chứa script")


def prod_ssh() -> str:
    return _required_env("OCR_REVIEW_SSH", "máy chủ prod để kéo tệp gốc, dạng <user>@<host>")


# ---------------------------------------------------------------------------
# export-sql
# ---------------------------------------------------------------------------

def _in_scope(alias: str) -> str:
    """Lô việc: đề thi có người đăng."""
    return f"{alias}.doc_type = 'exam' AND {alias}.uploaded_by IS NOT NULL"


def export_sql() -> str:
    """Một dòng JSON mỗi đề còn sống thuộc lô. CHỈ ĐỌC (`default_transaction_read_only`), chạy bằng
    `psql -q -At`. Cờ `batch` của thành viên cụm dùng cùng vị từ — luật ký chọn đầu cụm trong lô."""
    meta = ", ".join(f"'{f}', {hieu_luc_mot(f, 'o')}" for f in DUAL_FIELDS)
    fresh = "mc.reviewed_blocks_hash IS NOT NULL AND mc.reviewed_blocks_hash = md5(mc.blocks::text)"
    return f"""SET default_transaction_read_only = on;
SELECT json_build_object(
  'id', d.id, 'image_path', d.image_path, 'file_name', d.file_name, 'description', d.description,
  'content_hash', d.content_hash, 'uploaded_at', d.uploaded_at, 'doc_type', d.doc_type,
  'group_id', d.group_id, 'part_order', d.part_order, 'approval_status', d.approval_status,
  'content_ocr_status', d.content_ocr_status, 'embed_status', d.embed_status,
  'duplicate_group_id', d.duplicate_group_id,
  'course_id', c.id, 'course_name', c.name, 'course_code', c.code, 'faculty_id', c.faculty_id,
  'meta', json_build_object({meta}),
  'has_content', dc.document_id IS NOT NULL,
  'blocks', dc.blocks::text, 'blocks_hash', md5(dc.blocks::text),
  'markdown', dc.markdown, 'model_version', dc.model_version, 'content_source', dc.source,
  'page_count', dc.page_count, 'text_aspect_median', dc.text_aspect_median,
  'reviewed_at', dc.reviewed_at, 'reviewed_blocks_hash', dc.reviewed_blocks_hash,
  'effective_text_null', dc.effective_text IS NULL,
  'n_reviews', (SELECT count(*) FROM document_block_reviews x WHERE x.document_id = d.id),
  'n_inserts', (SELECT count(*) FROM document_block_inserts x WHERE x.document_id = d.id),
  'n_boundaries', (SELECT count(*) FROM document_bai_boundaries x WHERE x.document_id = d.id),
  'n_chunks', (SELECT count(*) FROM document_chunks x WHERE x.document_id = d.id),
  'cluster', (
    SELECT json_agg(json_build_object(
             'id', m.id, 'uploaded_at', m.uploaded_at, 'deleted', m.deleted_at IS NOT NULL,
             'batch', COALESCE({_in_scope('m')}, false),
             'signed', COALESCE({fresh}, false))
           ORDER BY m.uploaded_at, m.id)
      FROM documents m LEFT JOIN document_content mc ON mc.document_id = m.id
     WHERE d.duplicate_group_id IS NOT NULL AND m.duplicate_group_id = d.duplicate_group_id AND m.id <> d.id)
)::text
FROM documents d
JOIN courses c ON c.id = d.course_id
LEFT JOIN document_ocr o ON o.document_id = d.id
LEFT JOIN document_content dc ON dc.document_id = d.id
WHERE {_in_scope('d')} AND d.deleted_at IS NULL
ORDER BY d.id;
"""


def cmd_export_sql(_args) -> None:
    (WORK / "export").mkdir(parents=True, exist_ok=True)
    path = WORK / "export.sql"
    path.write_text(export_sql(), encoding="utf-8", newline="\n")
    print(f"wrote {path}; xuất prod về {EXPORT_PATH}")


# ---------------------------------------------------------------------------
# Luật ký: đề chưa phê duyệt thì không ký; đề trùng bản đã ký thì không ký; cụm chỉ gồm đề chưa ký thì ký
# đúng bản trong lô nộp sớm nhất
# ---------------------------------------------------------------------------

NO_SIGN_REASONS = {
    "no_sign_not_approved": "đề CHƯA được admin phê duyệt (chatbot đọc mọi đề đã ký, kể cả đề chưa duyệt)",
    "no_sign_dup_signed": "trùng một bản khác đã ký",
    "no_sign_dup_nonhead": "trùng bản khác cùng lô nộp sớm hơn (bản đó được ký)",
}


def _ts(value: str) -> datetime:
    return datetime.fromisoformat(value)


def sign_policy(row: dict) -> str:
    """'sign' | 'no_sign_not_approved' | 'no_sign_dup_signed' | 'no_sign_dup_nonhead' | 'skip_existing'.

    Chatbot (`routes/chat.py::_VEC_SQL`) không lọc `approval_status`, nên ký một đề còn chờ duyệt là đưa
    nó vào chatbot trước admin. Dòng xuất không có `approval_status` ⇒ không xét luật này.
    Thứ tự đầu cụm bám luật `app/dedup.py` (uploaded_at sớm nhất, hoà thì id nhỏ hơn), nhưng chỉ xét
    các bản cùng lô còn sống: bản đã gỡ không vào chatbot, còn bản ngoài lô chưa ký thì không chặn được ai.
    Bất biến giữ được: mỗi cụm có tối đa MỘT bản trong lô được ký, và không bản nào được ký cạnh một bản đã ký."""
    if row["reviewed_at"] is not None or row["n_reviews"] or row["n_inserts"] or row["n_boundaries"]:
        return "skip_existing"
    if row.get("approval_status", "approved") != "approved":
        return "no_sign_not_approved"
    others = [m for m in (row.get("cluster") or []) if not m["deleted"]]
    if any(m["signed"] for m in others):
        return "no_sign_dup_signed"
    batch = [(_ts(m["uploaded_at"]), m["id"]) for m in others if m.get("batch")]
    batch.append((_ts(row["uploaded_at"]), row["id"]))
    return SIGN if min(batch)[1] == row["id"] else "no_sign_dup_nonhead"


# ---------------------------------------------------------------------------
# Nạp dữ liệu
# ---------------------------------------------------------------------------

def load_export(path: Optional[Path] = None) -> dict[str, dict]:
    path = path or EXPORT_PATH
    rows: dict[str, dict] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("{"):
            row = json.loads(line)
            rows[row["id"]] = row
    return rows


def doc_dir(doc_id: str) -> Path:
    return WORK / "docs" / doc_id


def load_row(doc_id: str) -> dict:
    """Dòng export rút gọn (không markdown) mà prepare cất cạnh packet — check gọi nhiều lần, đọc nhẹ."""
    path = doc_dir(doc_id) / "row.json"
    if not path.is_file():
        raise SystemExit(f"không có {path} — id sai hoặc chưa chạy prepare")
    return json.loads(path.read_text(encoding="utf-8"))


def chunk_meta(row: dict) -> dict:
    """Đúng các khoá `_context_prefix`/`_chunk_row` đọc (chunking._fetch_doc_meta)."""
    m = row["meta"] or {}
    return {
        "course_name": row["course_name"], "course_code": row["course_code"], "faculty_id": row["faculty_id"],
        "part_order": row["part_order"], "academic_year": m.get("academic_year"), "semester": m.get("semester"),
        "exam_type": m.get("exam_type"), "exam_code": m.get("exam_code"), "duration_min": m.get("duration_min"),
    }


# ---------------------------------------------------------------------------
# Ảnh trang
# ---------------------------------------------------------------------------

def upload_path(row: dict) -> Path:
    """Tệp gốc ở uploads của dev; đề dev không có (đăng sau lần kéo DB) thì ở <work>/files/ kéo từ prod."""
    path = UPLOADS_DIR / row["image_path"]
    fallback = FILES_DIR / row["image_path"]
    return fallback if not path.is_file() and fallback.is_file() else path


def fetch_cmd(row: dict) -> str:
    """Lệnh người dùng chạy (`! ...`) để kéo tệp gốc từ prod về <work>/files/ — chỉ đọc."""
    return (f'ssh {prod_ssh()} "docker exec {PROD_BACKEND} cat /app/data/uploads/{row["image_path"]}"'
            f' > "{host_work()}/files/{row["image_path"]}"')


def is_pdf(row: dict) -> bool:
    return row["image_path"].lower().endswith(".pdf")


def page_count_of_file(row: dict) -> int:
    if not is_pdf(row):
        return 1
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(str(upload_path(row)))
    try:
        return len(pdf)
    finally:
        pdf.close()


def render_page(row: dict, page_idx: int, edge: int):
    """Trang `page_idx` thành ảnh PIL RGB, cạnh dài ~`edge` (ảnh gốc nhỏ hơn thì giữ nguyên cỡ ảnh)."""
    from PIL import Image
    if is_pdf(row):
        import pypdfium2 as pdfium
        pdf = pdfium.PdfDocument(str(upload_path(row)))
        try:
            page = pdf[page_idx]
            w, h = page.get_size()
            img = page.render(scale=edge / max(w, h)).to_pil().convert("RGB")
        finally:
            pdf.close()
        return img
    if page_idx != 0:
        raise ValueError(f"tệp ảnh chỉ có trang 0, hỏi trang {page_idx}")
    img = Image.open(upload_path(row)).convert("RGB")
    if max(img.size) > edge:
        img.thumbnail((edge, edge))
    return img


def _box(bbox, size, margin: int = 0) -> tuple[int, int, int, int]:
    """bbox hệ 0–1000 mỗi trục → pixel của ảnh cỡ `size`."""
    w, h = size
    x0, y0, x1, y1 = bbox
    x0, y0 = max(0, x0 - margin), max(0, y0 - margin)
    x1, y1 = min(1000, x1 + margin), min(1000, y1 + margin)
    return int(x0 * w / 1000), int(y0 * h / 1000), int(x1 * w / 1000), int(y1 * h / 1000)


def draw_overlay(img, blocks: list[dict], page_idx: int):
    from PIL import ImageDraw, ImageFont
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=max(16, img.size[0] // 60))
    except TypeError:
        font = ImageFont.load_default()
    for i, blk in enumerate(blocks):
        if blk.get("page_idx") != page_idx or not blk.get("bbox"):
            continue
        color = _TYPE_COLORS.get(blk.get("type"), (90, 90, 90))
        x0, y0, x1, y1 = _box(blk["bbox"], img.size)
        draw.rectangle((x0, y0, x1, y1), outline=color, width=2)
        label = str(i)
        tb = draw.textbbox((0, 0), label, font=font)
        tw, th = tb[2] - tb[0] + 6, tb[3] - tb[1] + 6
        lx, ly = max(0, x0 - tw), max(0, y0)
        draw.rectangle((lx, ly, lx + tw, ly + th), fill=color)
        draw.text((lx + 3, ly + 1), label, fill=(255, 255, 255), font=font)
    return img


# ---------------------------------------------------------------------------
# prepare
# ---------------------------------------------------------------------------

def _one_line(text: str, limit: int = 0) -> str:
    s = re.sub(r"\s+", " ", text or "").strip()
    return s[:limit] + "…" if limit and len(s) > limit else s


def _block_line(i: int, blk: dict) -> str:
    t = blk.get("type") or "?"
    lvl = f" L{blk['text_level']}" if blk.get("text_level") in (1, 2) else ""
    text = block_text(blk)
    if t in ("image", "chart") and not text:
        text = "(ảnh — chữ trong ảnh KHÔNG có trong text; xem ảnh trang)"
    elif t in ("image", "chart"):
        text = "(ảnh) chú thích: " + text
    lines = (text or "(rỗng)").splitlines() or ["(rỗng)"]
    head = f"[{i}] p{blk.get('page_idx')} {t}{lvl} | {lines[0]}"
    return "\n".join([head] + ["    " + ln for ln in lines[1:]])


def _flags(row: dict, blocks: list[dict], n_pages: int) -> list[str]:
    out = []
    pages_with = {b.get("page_idx") for b in blocks}
    for p in range(n_pages):
        if p not in pages_with:
            out.append(f"trang p{p} KHÔNG có block nào (MinerU sót cả trang? xem ảnh, gõ lại bằng insert)")
    for i, b in enumerate(blocks):
        if b.get("type") in ("image", "chart") and b.get("bbox"):
            x0, y0, x1, y1 = b["bbox"]
            if (x1 - x0) * (y1 - y0) / 1e6 >= BIG_IMAGE_AREA:
                out.append(f"block [{i}] là ảnh lớn — nếu trong ảnh có chữ/công thức thì replace (unparsed_image)")
    chars = sum(len(block_text(b)) for b in blocks)
    if chars < 80:
        out.append(f"OCR gần như rỗng ({chars} ký tự) — đọc ảnh, gõ lại bằng insert")
    return out


def write_packet(row: dict, blocks: list[dict], n_pages: int, policy: str) -> str:
    m = row["meta"] or {}
    raw_items = effective_items(blocks, {}, {}, row["doc_type"])
    auto = detect_bai(raw_items)
    meta_bits = [m.get("exam_type"), m.get("semester"), m.get("academic_year"),
                 f"Đề {m['exam_code']}" if m.get("exam_code") else None,
                 f"{m['duration_min']} phút" if m.get("duration_min") else None, m.get("student_track")]
    work = host_work()
    d = f"{work}/docs/{row['id']}"
    lines = [
        f"# Đề {row['id'][:8]} — {row['course_code']} {row['course_name']}",
        "",
        f"- id: `{row['id']}`",
        f"- blocks_hash: `{row['blocks_hash']}`",
        f"- metadata: {' · '.join(str(b) for b in meta_bits if b) or '(trống)'}"
        f" (môn trên hệ thống: {m.get('subject_name') or '—'})",
        f"- mô tả lúc nạp: {row.get('description') or '(không có)'}",
        f"- tệp gốc: {'PDF' if is_pdf(row) else 'ảnh'}, {n_pages} trang; tên: {row.get('file_name') or ''}",
        "- ảnh trang (khung màu + số block ở góc trái trên mỗi khung): "
        + ", ".join(f"`{d}/p{p}.png`" for p in range(n_pages)),
        f"- draft ghi vào: `{work}/draft/{row['id']}.json`",
        f"- kiểm: `bash {work}/tools.sh check {row['id']}` · phóng: "
        f"`bash {work}/tools.sh zoom {row['id']} <block>` hoặc `... zoom {row['id']} p<k> x0 y0 x1 y1`",
    ]
    if policy in NO_SIGN_REASONS:
        lines.append(f"- (đề này sẽ KHÔNG được ký: {NO_SIGN_REASONS[policy]} — vẫn duyệt đầy đủ như thường)")
    flags = _flags(row, blocks, n_pages)
    if flags:
        lines += ["", "## Cờ máy", *[f"- {f}" for f in flags]]
    lines += ["", f"## Blocks MinerU ({len(blocks)} block, theo thứ tự đọc)", ""]
    lines += [_block_line(i, b) for i, b in enumerate(blocks)]
    lines += ["", "## Mốc bài máy gợi ý (detect_bai trên blocks CHƯA sửa)", ""]
    if not auto:
        lines.append("- (không dò được mốc nào — phải tự đặt `bai`)")
    for b in auto:
        at = b["block_index"]
        if b["dropped"]:
            lines.append(f"- [{at}] dropped (dải rác cuối)")
        else:
            lines.append(f"- [{at}] {b['label']}" + (f" ({b['section']})" if b["section"] else ""))
    return "\n".join(lines) + "\n"


def tools_sh() -> str:
    return f"""#!/usr/bin/env bash
# Sinh bởi `ocr_review_agent prepare` — đừng sửa tay.
#   bash tools.sh check <id>                      kiểm draft/<id>.json; sạch thì chép sang decisions/ và in PASS
#   bash tools.sh zoom <id> <block>               ảnh cắt sát một block
#   bash tools.sh zoom <id> p<k> x0 y0 x1 y1      ảnh cắt một vùng trang k (hệ 0–1000)
set -u
WORK="{host_work()}"
REPO="{host_repo()}"
KATEX="$REPO/src/frontend/scripts/ocr_review_katex.mjs"
C={TOOLS_CONTAINER}
ensure() {{
  # container dựng cho thư mục việc khác (lô trước) thì bỏ, dựng lại
  if docker inspect $C >/dev/null 2>&1 && \\
     ! docker inspect -f '{{{{range .Config.Env}}}}{{{{println .}}}}{{{{end}}}}' $C | grep -qx "OCR_REVIEW_HOST_WORK=$WORK"; then
    docker rm -f $C >/dev/null
  fi
  if [ "$(docker inspect -f '{{{{.State.Running}}}}' $C 2>/dev/null)" = "true" ]; then return; fi
  if docker inspect $C >/dev/null 2>&1; then docker start $C >/dev/null; return; fi
  (cd "$REPO" && MSYS_NO_PATHCONV=1 docker compose -p somethink run -d --name $C --no-deps \\
     -e OCR_REVIEW_HOST_WORK="$WORK" -e OCR_REVIEW_REPO="$REPO" \\
     -v "$REPO/src/backend/scripts:/app/scripts" -v "$WORK:/work" backend sleep infinity) >/dev/null 2>&1
  sleep 2
}}
py() {{ docker exec -e PYTHONIOENCODING=utf-8 $C python -m scripts.ocr_review_agent "$@"; }}
ensure
case "${{1:-}}" in
  check)
    id="$2"
    py check "$id" || {{ echo "FAIL $id (sửa draft rồi chạy lại)"; exit 1; }}
    node "$KATEX" "$WORK/check/$id.json" || {{ echo "FAIL $id (lỗi KaTeX — sửa công thức rồi chạy lại)"; exit 1; }}
    mkdir -p "$WORK/decisions" && cp "$WORK/draft/$id.json" "$WORK/decisions/$id.json" && echo "PASS $id"
    ;;
  zoom) shift; py zoom "$@" ;;
  status) py status ;;
  *) echo "dùng: tools.sh check <id> | zoom <id> <block> | zoom <id> p<k> x0 y0 x1 y1 | status"; exit 2 ;;
esac
"""


def cmd_prepare(_args) -> None:
    host_work(), host_repo()   # thiếu env thì dừng trước khi dựng gói nào
    rows = load_export()
    if not rows:
        raise SystemExit(f"{EXPORT_PATH} rỗng — chạy lệnh xuất prod trước")
    for sub in ("docs", "draft", "check", "decisions", "p", "files"):
        (WORK / sub).mkdir(parents=True, exist_ok=True)
    problems: list[str] = []
    missing: list[dict] = []
    policies: dict[str, int] = {}
    index = ["id\tid8\tkind\tpages\tblocks\tchars\tpolicy\tcourse\tdescription"]
    for n, (doc_id, row) in enumerate(sorted(rows.items()), 1):
        if not row["has_content"] or row["blocks"] is None:
            problems.append(f"{doc_id}: prod chưa có document_content (content_ocr_status={row['content_ocr_status']})")
            continue
        if md5_text(row["blocks"]) != row["blocks_hash"]:
            problems.append(f"{doc_id}: md5(blocks) lệch hash prod — tệp xuất hỏng trên đường (mojibake?)")
            continue
        policy = sign_policy(row)
        if policy == "skip_existing":
            # đã ký hoặc người đã duyệt dở trên trang — không giao agent, apply cũng sẽ bỏ qua
            policies[policy] = policies.get(policy, 0) + 1
            continue
        src = upload_path(row)
        if not src.is_file():
            problems.append(f"{doc_id}: dev thiếu tệp {row['image_path']} — kéo từ prod (lệnh ở cuối)")
            missing.append(row)
            continue
        if hashlib.sha256(src.read_bytes()).hexdigest() != row["content_hash"]:
            problems.append(f"{doc_id}: sha256 tệp {src} ≠ content_hash prod")
            continue
        blocks = json.loads(row["blocks"])
        policies[policy] = policies.get(policy, 0) + 1
        n_pages = max(page_count_of_file(row), 1 + max((b.get("page_idx") or 0 for b in blocks), default=0))
        out = doc_dir(doc_id)
        out.mkdir(parents=True, exist_ok=True)
        slim = {k: v for k, v in row.items() if k != "markdown"}
        slim["sign_policy"] = policy
        slim["n_pages"] = n_pages
        (out / "row.json").write_text(json.dumps(slim, ensure_ascii=False), encoding="utf-8")
        packet = write_packet(row, blocks, n_pages, policy)
        (out / "packet.md").write_text(packet, encoding="utf-8")
        (WORK / "p" / f"{doc_id[:8]}.md").write_text(packet, encoding="utf-8")   # đường dẫn ngắn cho prompt agent
        for p in range(n_pages):
            target = out / f"p{p}.png"
            if not target.exists():
                draw_overlay(render_page(row, p, PAGE_EDGE), blocks, p).save(target, optimize=True)
        chars = sum(len(block_text(b)) for b in blocks)
        index.append("\t".join(str(x) for x in (
            doc_id, doc_id[:8], "pdf" if is_pdf(row) else "img", n_pages, len(blocks), chars, policy,
            row["course_code"], _one_line(row.get("description") or "", 120))))
        if n % 20 == 0:
            print(f"  {n}/{len(rows)}", flush=True)
    (WORK / "index.tsv").write_text("\n".join(index) + "\n", encoding="utf-8")
    (WORK / "tools.sh").write_text(tools_sh(), encoding="utf-8", newline="\n")
    print(f"prepare: {len(index) - 1}/{len(rows)} đề sẵn sàng; chính sách ký: {policies}")
    for p in problems:
        print("  ⚠ " + p)
    if missing:
        commands = [fetch_cmd(row) for row in missing]
        print("Kéo tệp gốc từ prod (chỉ đọc) rồi chạy lại prepare:")
        for cmd in commands:
            print("  ! " + cmd)


# ---------------------------------------------------------------------------
# check
# ---------------------------------------------------------------------------

# 🚨 GIỮ ĐỒNG BỘ với src/frontend/src/lib/math.tsx::MATH_RE — đó là bộ tách công thức của trang duyệt,
# thẻ nguồn và câu trả lời /chat. Bộ kiểm KaTeX (src/frontend/scripts/ocr_review_katex.mjs) chép cùng regex.
MATH_RE = re.compile(r"\$\$([\s\S]+?)\$\$|\$([^$\n]+?)\$")
# `\%`, `\_`… là ký tự thoát của LaTeX: ngoài `$` giao diện in nguyên dấu `\` (vd "95\%", "Item\_Type")
_LATEX_CMD_RE = re.compile(r"\\[A-Za-z]+|\\\\|\\[%&_#{}]|[\^_]\{")
_BAD_DELIM_RE = re.compile(r"(?<!\\)\\[()\[\]]")
_WIN_PATH_RE = re.compile(r"\b[A-Za-z]:\\[^\s$]*")   # "D:\NM-PTDL\Sales.csv" là đường dẫn trong đề, không phải LaTeX


def math_problems(text: str) -> list[str]:
    """Lỗi cú pháp công thức mà KaTeX không tự bắt được (vì nằm NGOÀI cặp $ nên hiện thô)."""
    out = []
    if "$$$$" in text:
        out.append("có `$$$$`")
    rest = _WIN_PATH_RE.sub(" ", MATH_RE.sub(" ", text))
    if _BAD_DELIM_RE.search(rest):
        out.append("dùng `\\(…\\)`/`\\[…\\]` — giao diện KHÔNG render, đổi sang `$…$`/`$$…$$`")
    if "$" in rest.replace("\\$", ""):
        out.append("dấu `$` lẻ không khép cặp (inline `$…$` phải nằm trên MỘT dòng)")
    m = _LATEX_CMD_RE.search(rest)
    if m:
        out.append(f"lệnh LaTeX `{m.group(0)}` nằm ngoài cặp `$` — sẽ hiện thô")
    for mm in MATH_RE.finditer(text):
        body = mm.group(1) if mm.group(1) is not None else mm.group(2)
        if not body.strip():
            out.append("công thức rỗng")
        if re.search(r"(?<!\\)%", body):
            # KaTeX coi `%` là chú thích: nuốt im lặng phần sau, không báo lỗi nên bộ kiểm KaTeX không bắt được
            out.append("dấu `%` trần trong công thức — LaTeX coi là chú thích, nuốt phần sau; viết `\\%`")
    return out


def _err_where(where: str, msgs: list[str]) -> list[str]:
    return [f"{where}: {m}" for m in msgs]


# JSON nuốt dấu `\` của LaTeX viết đơn: "\text" → TAB+"ext", "\frac" → FF+"rac", "\beta" → BS+"eta",
# "\rho" → CR+"ho". KaTeX vẫn render được (ra chữ trơn) nên phải chặn riêng.
_SWALLOWED_ESCAPES = {"\t": "\\t", "\x0c": "\\f", "\x08": "\\b", "\r": "\\r"}


def swallowed_escapes(text: str) -> list[str]:
    out = []
    for ch, esc in _SWALLOWED_ESCAPES.items():
        k = text.find(ch)
        if k >= 0:
            out.append(f"có ký tự điều khiển ({esc}) gần {_one_line(text[max(0, k - 15):k + 15], 40)!r} — trong JSON "
                       f"lệnh LaTeX phải viết `\\\\` (vd \"\\\\text\", \"\\\\frac\"), viết `{esc}…` là JSON hiểu thành ký tự khác")
    return out


def evaluate(row: dict, draft: dict) -> dict:
    """Kiểm draft + dựng chunk. Trả {errors, warnings, items, boundaries, chunks, front, dropped, reviews_eff,
    inserts}. Dùng chung cho `check` (agent) và `build` (dựng gói) — một luật, hai nơi gọi."""
    errors: list[str] = []
    warnings: list[str] = []
    blocks = json.loads(row["blocks"])
    n = len(blocks)

    if draft.get("doc") != row["id"]:
        errors.append(f"doc phải là {row['id']}")
    if draft.get("blocks_hash") != row["blocks_hash"]:
        errors.append(f"blocks_hash phải là {row['blocks_hash']}")
    status = draft.get("status")
    if status not in STATUSES:
        errors.append("status phải là 'ok' hoặc 'needs_human'")
    if status == "needs_human" and not (draft.get("reason") or "").strip():
        errors.append("needs_human phải có reason")
    strict = status == "ok"   # needs_human: chỉ lỗi cấu trúc chặn, lỗi công thức hạ thành cảnh báo

    reviews_eff: dict[int, dict] = {}
    for k, rv in enumerate(draft.get("reviews") or []):
        where = f"reviews[{k}]"
        if not isinstance(rv, dict):
            errors.append(f"{where}: phải là object")
            continue
        i = rv.get("block")
        if not isinstance(i, int) or not 0 <= i < n:
            errors.append(f"{where}: block {i!r} ngoài phạm vi 0..{n - 1}")
            continue
        if i in reviews_eff:
            errors.append(f"{where}: block {i} bị duyệt hai lần")
            continue
        verdict, reason, text, level = rv.get("verdict"), rv.get("reason"), rv.get("text"), rv.get("level")
        if verdict not in _VERDICTS:
            errors.append(f"{where}: verdict phải thuộc {sorted(_VERDICTS)}")
            continue
        if verdict in ("remove", "replace") and reason not in _REASONS:
            errors.append(f"{where}: {verdict} cần reason thuộc {sorted(_REASONS)}")
        elif reason is not None and reason not in _REASONS:
            errors.append(f"{where}: reason {reason!r} không hợp lệ")
        if verdict == "replace" and not (text or "").strip():
            errors.append(f"{where}: replace bắt buộc có text")
        if verdict != "replace" and text:
            errors.append(f"{where}: chỉ replace mới mang text (block {i})")
        errors.extend(_err_where(where, swallowed_escapes(text or "")))
        if level is not None and level not in (0, 1, 2):
            errors.append(f"{where}: level phải là 0/1/2")
        if verdict == "keep" and level is None and blocks[i].get("type") not in DROP_TYPES:
            warnings.append(f"{where}: keep không kèm level là thừa (mặc định đã giữ) — sẽ bị bỏ")
        noop = verdict == "replace" and level is None and _one_line(text) == _one_line(block_text(blocks[i]))
        if noop:
            warnings.append(f"{where}: replace trùng nguyên văn block {i} — block đúng thì đừng ghi (dòng này sẽ bị bỏ)")
        reviews_eff[i] = {"verdict": verdict, "override_text_level": level,
                          "replacement_text": text if verdict == "replace" else None,
                          "image_name": None, "reason": reason, "noop": noop}

    inserts: list[dict] = []
    inserts_eff: dict[int, list] = {}
    refs: set[str] = set()
    for k, ins in enumerate(draft.get("inserts") or []):
        where = f"inserts[{k}]"
        if not isinstance(ins, dict):
            errors.append(f"{where}: phải là object")
            continue
        ref, after, text, level = ins.get("ref"), ins.get("after"), ins.get("text"), ins.get("level")
        if not isinstance(ref, str) or not ref.strip() or ref.strip().lstrip("-").isdigit():
            errors.append(f"{where}: ref phải là chuỗi không phải số (vd 'i1')")
            continue
        if ref in refs:
            errors.append(f"{where}: ref {ref!r} trùng")
            continue
        if not isinstance(after, int) or not -1 <= after < n:
            errors.append(f"{where}: after {after!r} ngoài phạm vi -1..{n - 1}")
            continue
        if not (text or "").strip():
            errors.append(f"{where}: text rỗng")
            continue
        if level is not None and level not in (1, 2):
            errors.append(f"{where}: level của insert chỉ là 1/2 (hoặc bỏ trống)")
        errors.extend(_err_where(where, swallowed_escapes(text)))
        refs.add(ref)
        rec = {"id": ref, "after_block_index": after, "text": text, "text_level": level}
        inserts.append(rec)
        inserts_eff.setdefault(after, []).append(rec)

    items = effective_items(blocks, reviews_eff, inserts_eff, row["doc_type"])
    anchors = {(it["block_index"], it["insert_id"]) for it in items}
    auto = detect_bai(items)
    auto_keys = {(b["block_index"], b["insert_id"], b["label"], b["section"], b["dropped"]) for b in auto}

    bai = draft.get("bai")
    boundaries: list[dict] = []
    if bai == "auto":
        boundaries = [dict(b) for b in auto]
    elif not isinstance(bai, list):
        errors.append("bai phải là danh sách mốc hoặc chuỗi 'auto'")
    else:
        seen = set()
        for k, b in enumerate(bai):
            where = f"bai[{k}]"
            if not isinstance(b, dict):
                errors.append(f"{where}: phải là object")
                continue
            at = b.get("at")
            if isinstance(at, int):
                key = (at, None)
            elif isinstance(at, str) and at in refs:
                key = (None, at)
            else:
                errors.append(f"{where}: at {at!r} phải là số block hoặc ref của một insert")
                continue
            if key not in anchors:
                errors.append(f"{where}: at {at!r} không còn trong nội dung (block đã remove / nhãn rác)")
                continue
            if key in seen:
                errors.append(f"{where}: hai mốc cùng neo {at!r}")
                continue
            seen.add(key)
            dropped = bool(b.get("dropped"))
            label = (b.get("label") or "").strip() or None
            section = b.get("section")
            if not dropped and not label:
                errors.append(f"{where}: thiếu label")
            if section is not None and section not in SECTIONS:
                errors.append(f"{where}: section chỉ là {sorted(SECTIONS)} hoặc bỏ trống")
            if label and not dropped and not BAI_RE.match(label) and not label.startswith(("Lời giải", "Đề ", SHARED_LABEL)):
                warnings.append(f"{where}: nhãn {label!r} không theo dạng 'Câu N'/'Bài N'/'Lời giải Câu N'")
            src = "auto" if (key[0], key[1], label, section, dropped) in auto_keys else "manual"
            boundaries.append({"block_index": key[0], "insert_id": key[1], "label": None if dropped else label,
                               "section": None if dropped else section, "source": src,
                               "dropped": dropped, "continuation": False})
        # Dải header/footer/số trang MinerU dồn xuống CUỐI thứ tự đọc (máy gợi ý mốc bỏ) mà draft tự liệt kê
        # mốc rồi quên mốc bỏ ⇒ "ĐẠI HỌC QUỐC GIA HÀ NỘI…" dính vào chunk câu cuối. Tự thêm, báo ra.
        tail = next((b for b in auto if b["dropped"]), None)
        pos = {(it["block_index"], it["insert_id"]): n for n, it in enumerate(items)}
        last = max((pos[(b["block_index"], b["insert_id"])] for b in boundaries), default=-1)
        if (tail and not any(b["dropped"] for b in boundaries)
                and pos[(tail["block_index"], tail["insert_id"])] > last >= 0):
            boundaries.append(dict(tail))
            at = tail["block_index"] if tail["block_index"] is not None else tail["insert_id"]
            warnings.append(f"tự thêm mốc bỏ dải header/footer cuối ở {at} (máy gợi ý)")

    labels = [b["label"] for b in boundaries if not b["dropped"] and b["label"]]
    dup = sorted({lb for lb in labels if labels.count(lb) > 1})
    if dup:
        errors.append(f"nhãn bài trùng nhau {dup} — hai phần cùng đánh số từ 1 thì thêm tiền tố phần, "
                      "vd 'Lý thuyết · Câu 1', 'Bài tập · Câu 1'")

    chunks, front, dropped_groups = _build_chunks(items, boundaries)
    meta = chunk_meta(row)
    chunk_rows = [_chunk_row(meta, ch, k, row["blocks_hash"]) for k, ch in enumerate(chunks)]

    if status == "ok" and not chunk_rows:
        errors.append("0 chunk — chưa đặt mốc bài nào (đề sẽ không vào chatbot)")
    math_items = []
    for ci, ch in enumerate(chunks):
        texts = []
        for it in ch["items"]:
            where = f"block {it['block_index']}" if it["block_index"] is not None else f"insert {it['insert_id']}"
            text = it["text"] or ""
            if it["type"] in DROP_TYPES and it["block_index"] not in reviews_eff and text.strip():
                (errors if strict else warnings).append(
                    f"{where} ({it['type']}: {_one_line(text, 40)}) nằm trong chunk #{ci} — header/footer/số trang "
                    "(kể cả header trang đầu bị MinerU xếp xuống sau câu cuối) thì remove (not_content); MinerU gán "
                    "nhầm loại cho nội dung thật thì ghi review verdict keep cho block đó")
            math_items.append({"where": where, "chunk": ci, "text": text})
            probs = _err_where(where, math_problems(text))
            (errors if strict else warnings).extend(probs)
            if text.strip():
                texts.append(text.strip())
        body = "\n\n".join(texts)
        if len(body) < CHUNK_MIN:
            warnings.append(f"chunk #{ci} ({ch['label']}) chỉ {len(body)} ký tự")
        if len(body) > CHUNK_MAX:
            warnings.append(f"chunk #{ci} ({ch['label']}) dài {len(body)} ký tự — có gộp nhầm nhiều câu?")
    front_chars = sum(len((it["text"] or "").strip()) for it in front)
    if chunks and front_chars > FRONT_MAX and not draft.get("front_ok"):
        (errors if strict else warnings).append(
            f"phần trước mốc đầu dài {front_chars} ký tự và bị LOẠI khỏi chunk — đoạn dữ kiện/bảng số liệu dùng chung "
            f"thì đặt mốc riêng nhãn '{SHARED_LABEL}'; nếu toàn là header/hướng dẫn thi thật thì ghi \"front_ok\": \"<lý do>\"")
    return {
        "status": status, "errors": errors, "warnings": warnings, "items": items, "boundaries": boundaries,
        "chunks": chunks, "chunk_rows": chunk_rows, "front": front, "dropped": dropped_groups,
        "reviews_eff": reviews_eff, "inserts": inserts, "math_items": math_items, "blocks": blocks,
    }


def _read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as e:
        raise SystemExit(f"{path.name}: JSON hỏng — {e}")


def cmd_check(args) -> None:
    doc_id = args.id
    row = load_row(doc_id)
    draft_path = WORK / "draft" / f"{doc_id}.json"
    if not draft_path.is_file():
        raise SystemExit(f"chưa có {draft_path}")
    res = evaluate(row, _read_json(draft_path))
    out = {
        "doc": doc_id, "status": res["status"], "errors": res["errors"], "warnings": res["warnings"],
        "math_items": res["math_items"],
        "chunks": [{"label": ch["label"], "section": ch["section"], "content": r["content"]}
                   for ch, r in zip(res["chunks"], res["chunk_rows"])],
    }
    (WORK / "check").mkdir(exist_ok=True)
    (WORK / "check" / f"{doc_id}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"CHECK {doc_id[:8]} [{res['status']}]: {len(res['chunks'])} chunk, "
          f"{len(res['errors'])} lỗi, {len(res['warnings'])} cảnh báo")
    front = " ".join(_one_line(it["text"]) for it in res["front"])
    print(f"  trước mốc đầu (không vào chunk): {len(front)} ký tự | {_one_line(front, 90)}")
    for k, (ch, r) in enumerate(zip(res["chunks"], res["chunk_rows"])):
        body = r["content"].split("\n\n", 1)[-1]
        sec = f" [{ch['section']}]" if ch["section"] else ""
        print(f"  #{k} {ch['label']}{sec} {len(body)} ký tự | {_one_line(body, 90)}")
    for g in res["dropped"]:
        print(f"  (bỏ) {len(g['items'])} item | {_one_line(' '.join(it['text'] or '' for it in g['items']), 70)}")
    for e in res["errors"]:
        print("  LỖI: " + e)
    for w in res["warnings"]:
        print("  cảnh báo: " + w)
    n_pages = len(list(doc_dir(doc_id).glob("p*.png")))
    if n_pages > 1:
        print(f"  nhắc: đề có {n_pages} trang ảnh p0..p{n_pages - 1} — phải mở và đối chiếu ĐỦ từng trang")
    if res["errors"]:
        sys.exit(1)


# ---------------------------------------------------------------------------
# zoom
# ---------------------------------------------------------------------------

def cmd_zoom(args) -> None:
    row = load_row(args.id)
    blocks = json.loads(row["blocks"])
    rest = args.rest
    if len(rest) == 1 and rest[0].isdigit():
        i = int(rest[0])
        if not 0 <= i < len(blocks) or not blocks[i].get("bbox"):
            raise SystemExit(f"block {i} không có / không có bbox")
        page, bbox, name = blocks[i].get("page_idx") or 0, blocks[i]["bbox"], f"z{i}.png"
    elif len(rest) == 5 and rest[0].startswith("p"):
        page = int(rest[0][1:])
        bbox = [max(0, min(1000, int(v))) for v in rest[1:]]
        name = f"z_p{page}_{'_'.join(str(v) for v in bbox)}.png"
    else:
        raise SystemExit("dùng: zoom <id> <block> | zoom <id> p<k> x0 y0 x1 y1")
    from PIL import Image
    img = render_page(row, page, ZOOM_SRC_EDGE)
    crop = img.crop(_box(bbox, img.size, ZOOM_MARGIN))
    scale = min(ZOOM_EDGE / max(crop.size), 3.0)
    if abs(scale - 1) > 0.05:
        crop = crop.resize((max(1, int(crop.size[0] * scale)), max(1, int(crop.size[1] * scale))), Image.LANCZOS)
    crop.save(doc_dir(args.id) / name)
    print(f"{host_work()}/docs/{args.id}/{name}")


# ---------------------------------------------------------------------------
# status
# ---------------------------------------------------------------------------

def cmd_status(_args) -> None:
    ids = sorted(p.name for p in (WORK / "docs").iterdir() if (p / "row.json").is_file())
    done, counts, missing = 0, {}, []
    for doc_id in ids:
        path = WORK / "decisions" / f"{doc_id}.json"
        if not path.is_file():
            missing.append(doc_id)
            continue
        done += 1
        st = _read_json(path).get("status")
        counts[st] = counts.get(st, 0) + 1
    print(f"xong {done}/{len(ids)} {counts}; còn {len(missing)}")
    if missing:
        print("còn: " + " ".join(missing))


# ---------------------------------------------------------------------------
# build
# ---------------------------------------------------------------------------

def bundle_rows(row: dict, res: dict, now: datetime) -> dict:
    """Kết quả evaluate → các dòng cho 3 bảng duyệt, đúng khoá của corpus_bundle (REVIEWS/INSERTS/BOUNDARIES).

    Insert nhận uuid mới; boundary neo vào insert nối qua ref. `created_at` tăng dần theo thứ tự draft vì
    chunker xếp các insert cùng `after_block_index` theo `created_at` — sai thứ tự là đảo câu."""
    h = row["blocks_hash"]
    ts = now.isoformat()
    reviews = []
    for i, rv in sorted(res["reviews_eff"].items()):
        if (rv["verdict"] == "keep" and rv["override_text_level"] is None) or rv["noop"]:
            continue
        reviews.append({
            "block_index": i, "verdict": rv["verdict"], "replacement_text": rv["replacement_text"],
            "reason": rv["reason"], "block": json.dumps(res["blocks"][i], ensure_ascii=False), "blocks_hash": h,
            "reviewed_at": ts, "override_text_level": rv["override_text_level"], "image_name": None,
            "image_data": None, "image_page": None, "image_bbox": None, "reviewed_by_email": REVIEWER_EMAIL,
        })
    id_of_ref = {}
    inserts = []
    for k, ins in enumerate(res["inserts"]):
        new_id = str(uuid.uuid4())
        id_of_ref[ins["id"]] = new_id
        inserts.append({
            "id": new_id, "after_block_index": ins["after_block_index"], "text": ins["text"],
            "text_level": ins["text_level"], "blocks_hash": h,
            "created_at": (now + timedelta(microseconds=k)).isoformat(), "created_by_email": REVIEWER_EMAIL,
        })
    boundaries = []
    for k, b in enumerate(res["boundaries"]):
        boundaries.append({
            "id": str(uuid.uuid4()), "block_index": b["block_index"],
            "insert_id": id_of_ref[b["insert_id"]] if b["insert_id"] is not None else None,
            "label": b["label"], "section": b["section"], "source": b["source"], "dropped": b["dropped"],
            "continuation": False, "blocks_hash": h,
            "created_at": (now + timedelta(microseconds=k)).isoformat(), "created_by_email": REVIEWER_EMAIL,
        })
    for name, spec, rows in (("reviews", REVIEWS, reviews), ("inserts", INSERTS, inserts),
                             ("boundaries", BOUNDARIES, boundaries)):
        for r in rows:
            want = set(spec.cols) | {f"{c}_email" for c in spec.user_cols}
            assert set(r) == want, f"{name}: khoá lệch spec {sorted(set(r) ^ want)}"
    return {"reviews": reviews, "inserts": inserts, "boundaries": boundaries}


_UNSURE_RE = re.compile(r"mờ|đoán|suy|không chắc|chưa chắc|ngữ cảnh|không rõ|khó đọc|bị che|bị cắt|bị lau|"
                        r"không đọc|theo ý|sửa theo|infer|guess|unclear", re.IGNORECASE)


def cmd_build(_args) -> None:
    now = datetime.now(timezone.utc)
    docs, human, flags, unsure, bad = [], [], [], [], []
    ids = sorted(p.stem for p in (WORK / "decisions").glob("*.json"))
    for doc_id in ids:
        row = load_row(doc_id)
        draft = _read_json(WORK / "decisions" / f"{doc_id}.json")
        res = evaluate(row, draft)
        if res["errors"]:
            bad.append(f"{doc_id}: {res['errors'][0]}")
            continue
        policy = row["sign_policy"]
        if policy == "skip_existing":
            continue
        sign = res["status"] == "ok" and policy == SIGN
        docs.append({
            "id": doc_id, "image_path": row["image_path"], "blocks_hash": row["blocks_hash"],
            "status": res["status"], "sign_policy": policy, "sign": sign,
            "expected_chunks": len(res["chunk_rows"]),
            "prev": {"embed_status": row["embed_status"], "effective_text_null": row["effective_text_null"],
                     "duplicate_group_id": row["duplicate_group_id"]},
            "rows": bundle_rows(row, res, now),
        })
        title = f"{row['course_code']} · {row.get('file_name') or ''} · `{doc_id}`"
        if res["status"] == "needs_human":
            human.append(f"- {title}\n  - lý do: {draft.get('reason')}")
        extra = []
        if draft.get("incomplete"):
            extra.append(f"thiếu: {draft['incomplete']}")
        for f in draft.get("metadata_flags") or []:
            extra.append(f"metadata: {f}")
        if extra:
            flags.append(f"- {title}\n" + "\n".join(f"  - {e}" for e in extra))
        note = draft.get("notes") or ""
        if res["status"] == "ok" and _UNSURE_RE.search(note):
            unsure.append(f"- {title}\n  - {_one_line(note, 300)}")
    if bad:
        print("build DỪNG — decisions không qua evaluate:")
        for b in bad:
            print("  " + b)
        sys.exit(1)
    bundle = {"version": 1, "kind": BUNDLE_KIND, "reviewer_email": REVIEWER_EMAIL,
              "built_at": now.isoformat(), "documents": docs}
    (WORK / "bundle.json").write_text(json.dumps(bundle, ensure_ascii=False), encoding="utf-8")
    md = ["# Đề cần người xem", "", f"Dựng lúc {now.isoformat()}", "",
          f"## needs_human ({len(human)}) — đã nạp lớp duyệt, CHƯA ký", "", *human, "",
          f"## Ghi chú thiếu trang / metadata ({len(flags)}) — đề vẫn được xử lý bình thường", "", *flags, "",
          f"## Agent gõ theo ngữ cảnh / không chắc ({len(unsure)}) — đã ký, nên soát chỗ được nêu", "", *unsure, ""]
    (WORK / "needs_human.md").write_text("\n".join(md), encoding="utf-8")
    n_sign = sum(d["sign"] for d in docs)
    by_policy: dict[str, int] = {}
    for d in docs:
        by_policy[d["sign_policy"]] = by_policy.get(d["sign_policy"], 0) + 1
    print(f"build: {len(docs)} đề trong gói ({len(ids)} decisions), ký {n_sign}, needs_human {len(human)}; "
          f"chính sách {by_policy}; chunk dự kiến {sum(d['expected_chunks'] for d in docs if d['sign'])}")


# ---------------------------------------------------------------------------
# seed-dev
# ---------------------------------------------------------------------------

def _origin_pdf(row: dict) -> bytes:
    if is_pdf(row):
        return upload_path(row).read_bytes()
    from PIL import Image
    buf = io.BytesIO()
    Image.open(upload_path(row)).convert("RGB").save(buf, "PDF", resolution=72)
    return buf.getvalue()


def write_dev_zip(row: dict, blocks: list[dict], target: Path) -> None:
    """ZIP tối thiểu cho trang duyệt dev: `<stem>_origin.pdf` (ảnh trang) + `images/<tên>` (crop block ảnh,
    cắt lại từ trang theo bbox — ZIP MinerU thật chỉ có ở prod)."""
    stem = Path(row["image_path"]).stem
    pages: dict[int, object] = {}
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{stem}/{stem}_origin.pdf", _origin_pdf(row))
        for blk in blocks:
            name = Path(blk.get("img_path") or "").name
            if not name or not blk.get("bbox"):
                continue
            p = blk.get("page_idx") or 0
            if p not in pages:
                pages[p] = render_page(row, p, 2000)
            img = pages[p]
            buf = io.BytesIO()
            img.crop(_box(blk["bbox"], img.size)).save(buf, "PNG" if name.endswith(".png") else "JPEG")
            zf.writestr(f"images/{name}", buf.getvalue())


async def cmd_seed_dev(_args) -> None:
    import asyncpg
    rows = load_export()
    conn = await asyncpg.connect(DATABASE_URL)
    seeded = skipped = zips = 0
    absent: list[str] = []
    try:
        for doc_id, row in sorted(rows.items()):
            if row["blocks"] is None:
                continue
            cur = await conn.fetchrow(
                "SELECT d.image_path, dc.document_id IS NOT NULL AS has "
                "FROM documents d LEFT JOIN document_content dc ON dc.document_id = d.id WHERE d.id = $1",
                uuid.UUID(doc_id),
            )
            if cur is None:
                absent.append(doc_id)   # đăng sau lần kéo DB prod về dev — apply trên dev cũng tự bỏ qua
                continue
            if cur["image_path"] != row["image_path"]:
                raise SystemExit(f"{doc_id}: image_path dev {cur['image_path']} ≠ prod {row['image_path']}"
                                 " — không phải dev?")
            if cur["has"]:
                skipped += 1
            else:
                async with conn.transaction():
                    await conn.execute(
                        "INSERT INTO document_content (document_id, markdown, blocks, model_version, source, "
                        "page_count, text_aspect_median) VALUES ($1, $2, $3::jsonb, $4, $5, $6, $7)",
                        uuid.UUID(doc_id), row["markdown"] or "", row["blocks"], row["model_version"],
                        row["content_source"], row["page_count"], row["text_aspect_median"],
                    )
                    h = await conn.fetchval(
                        "SELECT md5(blocks::text) FROM document_content WHERE document_id = $1", uuid.UUID(doc_id))
                    if h != row["blocks_hash"]:
                        raise SystemExit(f"{doc_id}: md5 sau khi nạp {h} ≠ prod {row['blocks_hash']}")
                    await conn.execute("UPDATE documents SET content_ocr_status = 'done' WHERE id = $1",
                                       uuid.UUID(doc_id))
                seeded += 1
            target = MINERU_ZIPS_DIR / f"{doc_id}.zip"
            if not target.exists():
                write_dev_zip(row, json.loads(row["blocks"]), target)
                zips += 1
    finally:
        await conn.close()
    print(f"seed-dev: nạp {seeded}, đã có sẵn {skipped}, ZIP mới {zips}, không có trên dev {len(absent)}")
    for doc_id in absent:
        print(f"  bỏ qua {doc_id} (không có trên dev)")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("export-sql").set_defaults(func=cmd_export_sql)
    sub.add_parser("prepare").set_defaults(func=cmd_prepare)
    p = sub.add_parser("check")
    p.add_argument("id")
    p.set_defaults(func=cmd_check)
    p = sub.add_parser("zoom")
    p.add_argument("id")
    p.add_argument("rest", nargs="+")
    p.set_defaults(func=cmd_zoom)
    sub.add_parser("status").set_defaults(func=cmd_status)
    sub.add_parser("build").set_defaults(func=cmd_build)
    sub.add_parser("seed-dev").set_defaults(func=cmd_seed_dev)
    args = ap.parse_args(argv)
    result = args.func(args)
    if asyncio.iscoroutine(result):
        asyncio.run(result)


if __name__ == "__main__":
    main(sys.argv[1:])
