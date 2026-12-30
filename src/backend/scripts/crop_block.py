# -*- coding: utf-8 -*-
"""Cắt vùng của một block ra ẢNH và gắn vào quyết định duyệt — cho ca MinerU gán NHẦM LOẠI.

════════════════════════════════════════════════════════════════════════════════════════════════
VẤN ĐỀ
════════════════════════════════════════════════════════════════════════════════════════════════
MinerU chỉ cắt file crop (``images/<sha256>.jpg`` trong ZIP) cho block nó gán nhãn
image/chart/table. Gặp hình VẼ TAY, nó có thể kết luận "đây là text mà không có chữ" rồi trả về:

    {"type": "text", "bbox": [...], "page_idx": 1,
     "text": "The image contains no text. The OCR result \"4\" is a hallucination and does not
              correspond to any content in the source image. …\\n\\n(no text)"}

Không có key ``img_path`` ⇒ **không có file ảnh nào tồn tại để mà hiện**. Và text kèm theo là lời
tự thuật của VLM — rác thuần tuý.

Đo 28/07/2026: **1 / 1.539** block text trên 99 đề (đề *Tối ưu hóa, giữa kì 2023-2024* — đồ thị 8
đỉnh vẽ tay của Câu 5 "điền 8 số vào các ô tròn"). Hiếm, nhưng bế tắc thật: **Bỏ** thì sạch rác mà
mất hình, câu hỏi thành vô nghĩa; **Giữ** thì rác tiếng Anh lọt vào vector.

Ảnh KHÔNG tham gia embedding, nên **retrieval không đổi dù có ảnh hay không**. Ảnh cần cho bước
SAU truy hồi: re-rank đa phương thức (nếu có) và nhất là bước **sinh câu trả lời** — LLM không thấy
đồ thị thì chỉ bịa được.

════════════════════════════════════════════════════════════════════════════════════════════════
CÁCH LÀM
════════════════════════════════════════════════════════════════════════════════════════════════
Nguyên liệu đã có sẵn: ``*_origin.pdf`` trong ZIP + ``bbox`` của block (hệ **0–1000 mỗi trục**,
đúng hệ ``PagePane`` dùng để phủ overlay). Script render trang bằng pypdfium2 rồi cắt theo bbox —
cùng phép tính endpoint ``/api/ocr/<doc>/page/<idx>`` đang dùng.

Ảnh lưu vào **DB** (``document_block_reviews.image_data``), KHÔNG nhét vào ZIP: thư mục ZIP mount
``:ro`` cho backend (bên ghi là CLI OCR chạy trên host), và quan trọng hơn — crop tay là **dữ liệu
duyệt**, không phải artifact OCR. Nằm cùng row review thì nó thừa hưởng luôn cơ chế stale.

Tên ảnh = **SHA256 của chính bytes PNG** + ``.png``, khớp ``_CROP_NAME_RE`` (regex chống path
traversal) ⇒ phục vụ được qua **đúng endpoint sẵn có** ``/api/ocr/<doc>/crop/<name>``, không phải
nới regex. ``effective_items()`` ưu tiên ``image_name`` hơn ``block.img_path`` ⇒ chunker tự đưa vào
``metadata.images``, **không phải sửa chunker**.

════════════════════════════════════════════════════════════════════════════════════════════════
VERDICT PHẢI LÀ 'replace' — KHÔNG PHẢI 'remove'
════════════════════════════════════════════════════════════════════════════════════════════════
``effective_items()`` **bỏ hẳn** block ``verdict='remove'`` khỏi danh sách item, mà chunker gom ảnh
từ chính danh sách đó ⇒ **"Bỏ" giết luôn ảnh**. Còn ``'keep'`` thì giữ nguyên rác tiếng Anh trong
vector. Chỉ ``'replace'`` vừa thay rác bằng mô tả có ích, vừa giữ block sống để ảnh đi tiếp.

Vì vậy script **bắt buộc** trạng thái cuối là ``verdict='replace'`` kèm ``replacement_text`` không
rỗng — hoặc block đã ở trạng thái đó sẵn, hoặc phải truyền ``--text``.

Mô tả đó không phải thủ tục: nó là **text DUY NHẤT** vùng này đóng góp cho chunk (block ảnh không
sinh text). Thiếu nó thì truy hồi không bao giờ chạm tới hình.

════════════════════════════════════════════════════════════════════════════════════════════════
CÁCH CHẠY  (mọi lệnh chạy TRONG container backend)
════════════════════════════════════════════════════════════════════════════════════════════════
1. XEM TRƯỚC — **đừng bỏ bước này**. Chỉ ghi PNG ra đĩa, không đụng DB::

       docker compose exec backend python -m scripts.crop_block \
           --doc 8afbe9f9-c178-48b7-a0ed-90330b0e369a --block 8 --dry-run

       docker compose cp backend:/tmp/crop_preview.png .     # mở ra soi bằng mắt

   bbox của MinerU hay ôm sát quá, cắt cụt nét bút ở mép — nhìn rồi mới biết.

2. Hụt mép thì nới khung, mờ thì tăng độ phân giải::

       docker compose exec backend python -m scripts.crop_block \
           --doc <uuid> --block 8 --pad 12 --width 2200 --dry-run

3. Ghi thật (kèm mô tả nếu block chưa ở trạng thái "Sửa")::

       docker compose exec backend python -m scripts.crop_block \
           --doc <uuid> --block 8 --pad 12 --text "Đồ thị 8 đỉnh"

4. Mở trang duyệt ``/admin/review/<uuid>`` (Ctrl+Shift+R): card block hiện mô tả **kèm ảnh**. Ghi thật
   là một lần SỬA DUYỆT nên script **huỷ xác nhận** nếu tài liệu đang có (chốt 17/09/2026, như sửa trên
   trang). Bấm **"Xác nhận duyệt xong"** để chunk + embed lại — ảnh CHỈ vào chunk sau lượt đó. Chưa xác
   nhận lại thì chatbot vẫn dùng chunk của lần xác nhận trước.

════════════════════════════════════════════════════════════════════════════════════════════════
THAM SỐ
════════════════════════════════════════════════════════════════════════════════════════════════
--doc UUID              (bắt buộc) tài liệu.
--block N               (bắt buộc) ``block_index`` trong ``document_content.blocks``.
--pad N                 nới bbox N đơn vị (hệ 0–1000) đều 4 phía, mặc định 0. Dùng khi cắt cụt mép.
--width N               bề ngang ảnh trang khi render, mặc định 1600 (khớp endpoint ``/page``).
                        Ảnh chữ tay mờ thì tăng 2000–2400.
--bbox x0,y0,x1,y1      ghi đè bbox thủ công (hệ 0–1000) — cho ca MinerU khoanh sai hẳn, hoặc block
                        không có bbox (không có thì tool bế tắc).
--text "…"              đặt ``verdict='replace'`` + ``replacement_text``. Không truyền thì giữ
                        nguyên quyết định hiện có, và DỪNG nếu nó chưa phải 'replace'.
--force                 ghi đè khi block đã có ảnh cắt tay.
--dry-run               chỉ render + ghi file xem trước, KHÔNG đụng DB.
--out PATH              nơi ghi file xem trước, mặc định ``/tmp/crop_preview.png``.

════════════════════════════════════════════════════════════════════════════════════════════════
RE-OCR THÌ SAO
════════════════════════════════════════════════════════════════════════════════════════════════
Re-OCR đổi ``blocks_hash`` ⇒ row review thành **stale** ⇒ ``reviews_eff`` (chỉ giữ non-stale) loại
nó ⇒ ``img_path`` về ``None``. Hệ thống **tự thoái lui sạch**, không để lại tham chiếu chết. Bytes
ảnh vẫn nằm trong row cũ, và ``image_page``/``image_bbox`` lưu đúng vùng đã cắt để chạy lại script
không phải dò bbox bằng tay.
"""
import argparse
import asyncio
import hashlib
import io
import json
import sys
import zipfile
from uuid import UUID

import asyncpg
import pypdfium2 as pdfium

from app.config import DATABASE_URL, MINERU_ZIPS_DIR

MAX_BYTES = 8 * 1024 * 1024  # ảnh 1 vùng mà quá 8 MB là dấu hiệu bbox/width sai, không phải nhu cầu thật


def die(msg: str) -> None:
    print(f"LỖI: {msg}", file=sys.stderr)
    sys.exit(1)


def parse_bbox(s: str) -> list[float]:
    parts = [p.strip() for p in s.split(",")]
    if len(parts) != 4:
        die(f"--bbox cần đúng 4 số 'x0,y0,x1,y1', nhận được {s!r}")
    try:
        v = [float(p) for p in parts]
    except ValueError:
        die(f"--bbox có phần tử không phải số: {s!r}")
    if not (v[0] < v[2] and v[1] < v[3]):
        die(f"--bbox phải có x0<x1 và y0<y1, nhận được {v}")
    return v


def render_crop(pdf_bytes: bytes, page_idx: int, bbox: list[float], width: int) -> tuple[bytes, tuple]:
    """Render trang rồi cắt theo bbox (hệ 0–1000). Trả (bytes PNG, kích thước vùng cắt tính bằng px)."""
    pdf = pdfium.PdfDocument(pdf_bytes)
    if not 0 <= page_idx < len(pdf):
        die(f"page_idx {page_idx} ngoài phạm vi (0..{len(pdf) - 1})")
    page = pdf[page_idx]
    pil = page.render(scale=width / page.get_size()[0]).to_pil().convert("RGB")
    w, h = pil.size
    x0, y0, x1, y1 = bbox
    box = (
        max(0, int(x0 / 1000 * w)), max(0, int(y0 / 1000 * h)),
        min(w, int(x1 / 1000 * w)), min(h, int(y1 / 1000 * h)),
    )
    if box[0] >= box[2] or box[1] >= box[3]:
        die(f"vùng cắt rỗng sau khi quy đổi sang pixel: {box} (bbox {bbox}, ảnh {w}x{h})")
    buf = io.BytesIO()
    pil.crop(box).save(buf, "PNG")
    return buf.getvalue(), (box[2] - box[0], box[3] - box[1])


async def main() -> None:
    ap = argparse.ArgumentParser(
        description="Cắt vùng block ra ảnh cho ca MinerU gán nhầm loại (xem docstring đầu file).",
    )
    ap.add_argument("--doc", required=True, help="UUID tài liệu")
    ap.add_argument("--block", required=True, type=int, help="block_index trong document_content.blocks")
    ap.add_argument("--pad", type=float, default=0, help="nới bbox đều 4 phía, đơn vị 0–1000 (mặc định 0)")
    ap.add_argument("--width", type=int, default=1600, help="bề ngang ảnh trang khi render (mặc định 1600)")
    ap.add_argument("--bbox", help="ghi đè bbox thủ công: 'x0,y0,x1,y1' hệ 0–1000")
    ap.add_argument("--text", help="đặt verdict='replace' + replacement_text")
    ap.add_argument("--force", action="store_true", help="ghi đè ảnh cắt tay đã có")
    ap.add_argument("--dry-run", action="store_true", help="chỉ ghi file xem trước, không đụng DB")
    ap.add_argument("--out", default="/tmp/crop_preview.png", help="file xem trước của --dry-run")
    a = ap.parse_args()

    # Kiểm tham số TRƯỚC khi mở kết nối: lỗi gõ nhầm phải nổ ngay, đừng để nó núp sau một lỗi DB
    # khác rồi lần sau mới lòi ra.
    try:
        doc_id = UUID(a.doc)
    except ValueError:
        die(f"--doc không phải UUID: {a.doc!r}")
    bbox_override = parse_bbox(a.bbox) if a.bbox else None

    conn = await asyncpg.connect(DATABASE_URL)
    try:
        row = await conn.fetchrow(
            "SELECT blocks, md5(blocks::text) AS h FROM document_content WHERE document_id = $1",
            doc_id,
        )
        if row is None or row["blocks"] is None:
            die("tài liệu chưa có kết quả OCR toàn văn (document_content.blocks rỗng)")
        blocks = json.loads(row["blocks"])
        cur_hash = row["h"]
        if not 0 <= a.block < len(blocks):
            die(f"--block {a.block} ngoài phạm vi (0..{len(blocks) - 1})")
        blk = blocks[a.block]

        rv = await conn.fetchrow(
            """
            SELECT verdict, replacement_text, reason, blocks_hash, image_name
            FROM document_block_reviews WHERE document_id = $1 AND block_index = $2
            """,
            doc_id, a.block,
        )

        # ── trạng thái cuối BẮT BUỘC là replace + có text (xem docstring, mục VERDICT) ──────────
        final_text = (a.text or "").strip() or ((rv["replacement_text"] or "").strip() if rv else "")
        if not final_text:
            die(
                "block này chưa có nội dung thay thế. Ảnh đi theo item, mà item chỉ tồn tại khi\n"
                "  verdict='replace' — 'remove' bị loại khỏi chunk (mất luôn ảnh), 'keep' thì giữ\n"
                "  nguyên text rác của MinerU trong vector.\n"
                "  ⇒ chạy lại kèm --text \"<mô tả ngắn vùng hình>\" (đây cũng là text DUY NHẤT vùng\n"
                "     này đóng góp cho truy hồi)."
            )
        if rv and rv["verdict"] != "replace" and not a.text:
            die(
                f"block đang verdict={rv['verdict']!r}, không phải 'replace'. Truyền --text để chuyển\n"
                "  sang 'replace', hoặc đổi trên trang duyệt trước."
            )
        if rv and rv["image_name"] and not a.force:
            die(f"block đã có ảnh cắt tay ({rv['image_name']}). Thêm --force để ghi đè.")
        if rv and rv["blocks_hash"] != cur_hash:
            die(
                "quyết định duyệt của block này gắn bản blocks CŨ (tài liệu đã re-OCR sau khi duyệt).\n"
                "  Duyệt lại block trên trang duyệt rồi chạy lại — nếu không, ảnh gắn vào row stale sẽ\n"
                "  bị chunker bỏ qua."
            )

        # ── bbox ────────────────────────────────────────────────────────────────────────────────
        if bbox_override:
            bbox = bbox_override
        else:
            bbox = blk.get("bbox")
            if not (isinstance(bbox, list) and len(bbox) == 4):
                die(f"block không có bbox hợp lệ ({bbox!r}) — truyền --bbox x0,y0,x1,y1 (hệ 0–1000)")
            bbox = [float(v) for v in bbox]
        if a.pad:
            bbox = [bbox[0] - a.pad, bbox[1] - a.pad, bbox[2] + a.pad, bbox[3] + a.pad]
        bbox = [max(0.0, min(1000.0, v)) for v in bbox]

        page_idx = blk.get("page_idx")
        if page_idx is None:
            die("block không có page_idx — không biết cắt ở trang nào")

        # ── đọc origin.pdf từ ZIP (mount :ro, chỉ đọc) ───────────────────────────────────────────
        zip_path = MINERU_ZIPS_DIR / f"{doc_id}.zip"
        if not zip_path.is_file():
            die(f"không có ZIP MinerU: {zip_path} — chạy re-OCR để sinh")
        with zipfile.ZipFile(zip_path) as zf:
            names = [n for n in zf.namelist() if n.endswith("_origin.pdf")]
            if not names:
                die("ZIP không có *_origin.pdf — chạy re-OCR để sinh bản mới")
            pdf_bytes = zf.read(names[0])

        png, (cw, ch) = render_crop(pdf_bytes, int(page_idx), bbox, max(400, min(4000, a.width)))
        name = f"{hashlib.sha256(png).hexdigest()}.png"

        print(f"tài liệu   : {doc_id}")
        print(f"block      : #{a.block}  type={blk.get('type')!r}  page_idx={page_idx}")
        print(f"bbox dùng  : {[round(v, 1) for v in bbox]}" + (f"  (pad {a.pad})" if a.pad else ""))
        print(f"vùng cắt   : {cw}x{ch} px  (render trang rộng {a.width})")
        print(f"ảnh        : {name}  ({len(png):,} bytes)")
        print(f"mô tả      : {final_text[:80]}")

        if len(png) > MAX_BYTES:
            die(f"ảnh {len(png):,} bytes > {MAX_BYTES:,} — bbox hoặc --width nhiều khả năng sai")

        if a.dry_run:
            with open(a.out, "wb") as f:
                f.write(png)
            print(f"\n>>> DRY-RUN: đã ghi {a.out}, CHƯA đụng DB.")
            print(f">>> Xem bằng: docker compose cp backend:{a.out} .")
            print(">>> Ưng thì chạy lại, bỏ --dry-run.")
            return

        async with conn.transaction():
            await conn.execute(
                """
                INSERT INTO document_block_reviews
                    (document_id, block_index, verdict, replacement_text, reason, block, blocks_hash,
                     reviewed_by, reviewed_at, image_name, image_data, image_page, image_bbox)
                VALUES ($1, $2, 'replace', $3, $4, $5::jsonb, $6, NULL, now(), $7, $8, $9, $10::jsonb)
                ON CONFLICT (document_id, block_index) DO UPDATE SET
                    verdict          = 'replace',
                    replacement_text = EXCLUDED.replacement_text,
                    reason           = EXCLUDED.reason,
                    block            = EXCLUDED.block,
                    blocks_hash      = EXCLUDED.blocks_hash,
                    reviewed_at      = now(),
                    image_name       = EXCLUDED.image_name,
                    image_data       = EXCLUDED.image_data,
                    image_page       = EXCLUDED.image_page,
                    image_bbox       = EXCLUDED.image_bbox
                """,
                doc_id, a.block, final_text, (rv["reason"] if rv else None),
                json.dumps(blk, ensure_ascii=False), cur_hash,
                name, png, int(page_idx), json.dumps(bbox),
            )
            # Sửa duyệt ⇒ huỷ chữ ký đang có, cùng luật với trang duyệt (routes/ocr.py::_void_signoff).
            signoff_voided = await conn.fetchrow(
                """
                UPDATE document_content
                   SET reviewed_at = NULL, reviewed_by = NULL, reviewed_blocks_hash = NULL
                 WHERE document_id = $1 AND reviewed_at IS NOT NULL
                RETURNING document_id
                """,
                doc_id,
            ) is not None
        print("\n✓ Đã ghi DB (verdict='replace', ảnh gắn vào row duyệt).")
        if signoff_voided:
            print("  Đã HUỶ xác nhận duyệt của tài liệu (sửa sau khi ký phải ký lại).")
        print(f"  Xem ảnh   : /api/ocr/{doc_id}/crop/{name}")
        print(f"  Tiếp theo : mở /admin/review/{doc_id} rồi bấm 'Xác nhận duyệt xong'")
        print("  (ảnh CHỈ vào metadata.images của chunk sau lượt chunk + embed mà lần xác nhận đó kích hoạt)")
    finally:
        await conn.close()


# Guard BẮT BUỘC — xem chú thích cùng chỗ ở chunk_documents.py: thiếu nó thì `import` module là
# chạy luôn job, và argparse của nó nuốt sys.argv của tiến trình gọi.
if __name__ == "__main__":
    asyncio.run(main())
