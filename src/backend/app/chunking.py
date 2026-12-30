"""
Cắt CHUNK cho RAG theo đơn vị "bài" (1 bài = 1 chunk) — pha 1: CHƯA embed.

Logic dùng chung cho CẢ scripts/chunk_documents.py (CLI đa tài liệu: dry-run, batch, báo cáo) LẪN
app/chunk_embed_trigger.py (đơn tài liệu, tự động ngay sau sign-off) — chuyển từ scripts/chunk_documents.py
sang đây để app/ import được mà không phải kéo ngược scripts/ (scripts/ vốn chỉ import TỪ app/, không
bao giờ ngược lại).

Đọc tài liệu hiệu lực (document_content.blocks ⊕ document_block_reviews ⊕ document_block_inserts) qua
`app.blocks.effective_items` — DÙNG CHUNG với UI duyệt để chunk luôn khớp cái admin nhìn thấy — rồi cắt
theo `document_bai_boundaries` (migration 033: "mọi item TỪ một ranh giới tới ngay trước ranh giới kế =
một bài = một chunk") và ghi `document_chunks` với `embedding` để NULL.

"Bài" là tên gọi của ĐỀ THI; với loại khác thì cùng một cơ chế mang nghĩa khác, do luật dò mốc bên
`app/blocks.py` quyết định (`_goi_y_moc` trong routes/ocr.py chọn luật theo doc_type):
  exam   → 1 câu hỏi = 1 chunk.
  slides → 1 CỤM TRANG cùng tiêu đề slide = 1 chunk.
  book   → 1 mục/chương = 1 chunk.
File này KHÔNG biết luật nào cả và không cần biết: nó chỉ cắt tại ranh giới đã lưu, đúng cái admin đã
duyệt và ký trên màn hình.

Vì sao tách 2 pha (theo migration 030: "chunk truoc, embed sau"): chunk là tất định + miễn phí + soi
được bằng mắt; embed tốn tiền API. Chunk sai thì RAG hỏng, nên phải nhìn chunk TRƯỚC khi embed.

CỔNG: chỉ tài liệu đã sign-off và sign-off còn TƯƠI (reviewed_blocks_hash khớp md5(blocks::text)) —
đúng vai trò "cổng chặn cho bước embed sau" mà migration 031 đặt ra. `chunk_document()` ở đây KHÔNG tự
kiểm tra lại cổng — đó là trách nhiệm của caller (SELECT gate của CLI batch, hoặc câu UPDATE claim atomic
của app/chunk_embed_trigger.py::claim_and_process).

Idempotent: xoá + tạo lại toàn bộ chunk của từng doc trong 1 transaction.

KIỂM LẠI BẢN OCR LÚC GHI (chốt 17/09/2026): giữa lúc đọc và lúc ghi, tài liệu có thể vừa được OCR lại.
`ocr/store.py::save_content` đã xoá chunk cũ trong transaction của nó; nếu lượt chunk cứ ghi tiếp thì
chunk dựng từ bản OCR cũ sống lại. Nên transaction ghi đọc lại md5(blocks::text) `FOR SHARE` (xếp hàng
sau save_content và các endpoint sửa duyệt, đều khoá `FOR UPDATE`) và dừng bằng `StaleBlocksError` nếu
hash đã khác.
"""

import json
from typing import NamedTuple, Optional
from uuid import UUID

from .blocks import MUC_CHONG_LAN, effective_items, first_line
from .labeling import hieu_luc_sql

# Loại tài liệu ĐƯỢC chunk. Điều kiện để thêm loại: phải có luật dò mốc trong routes/ocr.py::_goi_y_moc
# (không thì mọi tài liệu loại đó qua cổng với 0 ranh giới → 0 chunk, im lặng). PHẢI đồng bộ tay với
# REVIEW_DOC_TYPES (routes/ocr.py) — mở loại tài liệu thứ tư cho review thì cũng phải thêm vào đây, nếu
# không tài liệu loại đó qua được cổng sign-off nhưng claim_and_process sẽ luôn no-op.
#
# 'book' BẬT tại đây từ 20/08/2026: detect_muc (app/blocks.py) nay có bộ cắt trần + chồng lấn
# (MUC_TRAN=3.500 ký tự, MUC_CHONG_LAN=300 ký tự chồng lấn, migration 053) — trước đó một mục có thể
# dài tới 17.629 ký tự, vượt xa 2.048 token input của gemini-embedding-001, và vì Gemini Developer API
# không bao giờ báo được cờ `truncated` (statistics luôn None, xem app/embedding.py), mục dài sẽ mất
# đuôi lúc embed một cách hoàn toàn im lặng. Trần cắt tại tầng dò mốc (hiện thật trên trang duyệt
# trước khi admin ký) + chồng lấn bù ngữ cảnh bị cắt ngang — xem document_bai_boundaries.continuation.
CHUNK_DOC_TYPES = ["exam", "slides", "book"]

SHORT_CONTENT = 30  # chunk ngắn hơn ngần này ký tự → nghi vấn, in cảnh báo (vẫn ghi)
# Chunk dài hơn ngần này → nghi vấn ngược lại. Với slide, đây là thứ DUY NHẤT phát hiện được ca
# "một trang slide đơn lẻ đã vượt SLIDE_TRAN" — detect_slide cố ý không xé đôi một trang, nên trần
# của nó có thể bị vượt một cách hợp lệ và cần người nhìn.
LONG_CONTENT = 4000


class NoBoundariesError(RuntimeError):
    """0 ranh giới bài non-stale cho tài liệu này — chưa tách bài (admin quên bấm 'Tách bài' trước khi
    ký) hoặc mọi ranh giới đã stale (re-OCR sau khi đã tách). Caller quyết định: CLI batch → đếm
    no_bai, bỏ qua tài liệu; trigger tự động → coi là lỗi, đánh dấu embed_status='failed' để admin
    thấy ngay trên badge thay vì kẹt âm thầm."""


class StaleBlocksError(RuntimeError):
    """Bản OCR đã đổi (OCR lại, hoặc import_corpus ghi bản khác) sau lúc đọc và trước lúc ghi chunk.
    Không ghi gì cả. Đây là nhánh bình thường của race, không phải lỗi: chữ ký đã mất theo bản OCR cũ,
    nên trigger tự động trả tài liệu về 'pending' chờ lần xác nhận sau, không đánh 'failed'."""


class ChunkInfo(NamedTuple):
    chunk_index: int
    label: Optional[str]
    n_chars: int
    n_images: int
    content_preview: str  # ~300 ký tự đầu, dùng cho CLI --dry-run
    flag: str  # "" | "short" | "long" — xem SHORT_CONTENT/LONG_CONTENT
    n_overlap_items: int = 0  # số item mượn từ mảnh trước (chỉ >0 khi continuation=True, book) — 053


class ChunkOutcome(NamedTuple):
    chunks: list[ChunkInfo]
    dropped_groups: list[tuple[int, str]]  # (số item, preview text) — cụm bị đánh dấu bỏ (migration 034)
    front_matter_preview: Optional[str]  # text bị bỏ trước ranh giới đầu tiên (None nếu rỗng)
    orphan_boundaries: int  # ranh giới neo vào item không còn trong danh sách (van an toàn)


def _anchor(block_index, insert_id) -> tuple:
    """Khoá neo dùng chung cho item và boundary — migration 033 bắt đúng 1 trong 2 là NOT NULL."""
    return ("b", block_index) if block_index is not None else ("i", str(insert_id))


def _context_prefix(doc: dict) -> str:
    """
    1 dòng ngữ cảnh gắn đầu mỗi chunk, dựng TỪ DỮ LIỆU CÓ CẤU TRÚC (courses + document_ocr), không
    phải từ text front-matter bẩn. Lý do phải nhét vào content: metadata JSONB chỉ lọc được bằng SQL,
    embedding không "đọc" nó — bản thân "Câu 3" không mang thông tin môn nào (docs/RAG.md §10.3).
    """
    parts = [p for p in (doc["course_name"], doc["course_code"]) if p]
    ky = " ".join(p for p in (doc["exam_type"], doc["academic_year"]) if p)
    if ky:
        parts.append(ky)
    if doc["exam_code"]:
        parts.append(f"Đề {doc['exam_code']}")
    return "[" + " · ".join(parts) + "]" if parts else ""


def _overlap_head(items: list[dict], budget: int) -> list[dict]:
    """Đuôi NGUYÊN ITEM của `items`, đi ngược từ cuối, dừng NGAY khi tổng ký tự đạt/vượt `budget`
    (không bao giờ cắt giữa một item). `items` rỗng → trả rỗng.

    Đơn giản hoá có chủ đích: có thể vượt `budget` một chút (item cuối cùng đẩy tổng qua ngưỡng vẫn
    được lấy trọn), không bao giờ dừng sớm hơn (nếu items không rỗng, item cuối luôn được lấy).
    """
    picked: list[dict] = []
    n = 0
    for it in reversed(items):
        picked.append(it)
        n += len((it["text"] or "").strip())
        if n >= budget:
            break
    picked.reverse()
    return picked


def _build_chunks(items: list[dict], boundaries: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    """
    Cắt items thành các bài theo boundaries. Trả (chunks, front_matter_items, dropped_groups).
    Boundary neo vào block gốc HOẶC block chèn → phải map lên VỊ TRÍ trong items (không sort theo
    block_index: block chèn nằm xen giữa và không có block_index).

    Ranh giới có dropped=true (migration 034) KHÔNG thành chunk — đó là cụm admin đánh dấu bỏ
    (header/footer/số trang MinerU dồn xuống cuối thứ tự đọc). Vẫn cắt bình thường để cụm bỏ không
    dính vào bài phía trên, chỉ không ghi ra; chunk_index đánh lại liên tục trên phần CÒN LẠI.

    Ranh giới có continuation=true (migration 053 — chỉ bộ cắt trần sách của detect_muc sinh ra) là
    mảnh MẤT NGỮ CẢNH vì bị cắt GIỮA một mục dài: PREPEND đuôi ~MUC_CHONG_LAN ký tự (nguyên item, xem
    _overlap_head) của mảnh liền trước vào đầu items của chính nó — nhân đôi VẬT LÝ, không phải ghép
    text, để mọi logic hạ nguồn (join nội dung, metadata pages/block_indexes/images, đếm ký tự) "tự
    nhiên đúng" mà không cần biết gì thêm.

    Nguồn chồng lấn LUÔN là bản RAW của mảnh liền trước (khe cắt gốc items[pos:end]), KHÔNG PHẢI bản
    đã được CHÍNH mảnh đó tự phình lên (nếu nó cũng là continuation) — nếu không, 3 mảnh liên tiếp sẽ
    chồng lấn DỒN TÍCH (mảnh 3 kéo theo cả phần mảnh 2 đã mượn từ mảnh 1).
    """
    bmap = {_anchor(b["block_index"], b["insert_id"]): b for b in boundaries}
    cuts = [
        (pos, bmap[_anchor(it["block_index"], it["insert_id"])])
        for pos, it in enumerate(items)
        if _anchor(it["block_index"], it["insert_id"]) in bmap
    ]
    if not cuts:
        return [], items, []

    front = items[: cuts[0][0]]
    raw_groups: list[list[dict]] = []
    for n, (pos, b) in enumerate(cuts):
        end = cuts[n + 1][0] if n + 1 < len(cuts) else len(items)
        raw_groups.append(items[pos:end])

    chunks: list[dict] = []
    dropped_groups: list[dict] = []
    for n, (pos, b) in enumerate(cuts):
        group = raw_groups[n]
        overlap = _overlap_head(raw_groups[n - 1], MUC_CHONG_LAN) if b.get("continuation") and n > 0 else []
        entry = {
            "label": b["label"] or first_line(group[0]["text"])[:60] or None,
            "section": b["section"],
            "source": b["source"],
            "items": overlap + group,
            "n_overlap": len(overlap),
        }
        (dropped_groups if b["dropped"] else chunks).append(entry)
    return chunks, front, dropped_groups


def _chunk_row(doc: dict, ch: dict, index: int, blocks_hash: str) -> dict:
    texts = [t for t in ((it["text"] or "").strip() for it in ch["items"]) if t]
    body = "\n\n".join(texts)
    prefix = _context_prefix(doc)
    content = f"{prefix}\n\n{body}" if prefix and body else (body or prefix)

    images = [
        {"type": it["type"], "img_path": it["img_path"], "page_idx": it["page_idx"]}
        for it in ch["items"]
        if it["img_path"]
    ]
    pages = sorted({it["page_idx"] for it in ch["items"] if it["page_idx"] is not None})
    metadata = {
        "bai_label": ch["label"],
        "section": ch["section"],
        "bai_source": ch["source"],
        "subject_name": doc["course_name"],
        "course_code": doc["course_code"],
        "faculty_id": doc["faculty_id"],
        "academic_year": doc["academic_year"],
        "semester": doc["semester"],
        "exam_type": doc["exam_type"],
        "exam_code": doc["exam_code"],
        "duration_min": doc["duration_min"],
        "part_order": doc["part_order"],
        "pages": pages,
        "block_indexes": [it["block_index"] for it in ch["items"] if it["block_index"] is not None],
        "images": images,
        # Để pha embed/re-chunk sau biết chunk này gắn với bản blocks nào (doc re-OCR → chunk cũ).
        "blocks_hash": blocks_hash,
    }
    return {"chunk_index": index, "content": content, "metadata": metadata}


async def load_doc(conn, doc_id, doc_type: str) -> tuple[list[dict], list[dict], str]:
    """Trả (items hiệu lực, boundaries non-stale, blocks_hash hiện hành) của 1 document."""
    row = await conn.fetchrow(
        "SELECT blocks, md5(blocks::text) AS blocks_hash FROM document_content WHERE document_id = $1",
        doc_id,
    )
    cur = row["blocks_hash"]
    blocks = json.loads(row["blocks"])

    reviews = await conn.fetch(
        """
        SELECT block_index, verdict, override_text_level, replacement_text, blocks_hash, image_name
        FROM document_block_reviews WHERE document_id = $1
        """,
        doc_id,
    )
    inserts = await conn.fetch(
        """
        SELECT id, after_block_index, text, text_level, blocks_hash
        FROM document_block_inserts WHERE document_id = $1
        ORDER BY after_block_index, created_at
        """,
        doc_id,
    )
    boundaries = await conn.fetch(
        """
        SELECT block_index, insert_id, label, section, source, dropped, continuation, blocks_hash
        FROM document_bai_boundaries WHERE document_id = $1
        """,
        doc_id,
    )
    # Lọc NON-STALE: row gắn bản blocks cũ = quyết định của lần OCR đã bị thay → bỏ qua, nếu không
    # sẽ embed nhầm nội dung của bản OCR cũ.
    reviews_eff = {
        r["block_index"]: {
            "verdict": r["verdict"],
            "override_text_level": r["override_text_level"],
            "replacement_text": r["replacement_text"],
            "image_name": r["image_name"],
        }
        for r in reviews if r["blocks_hash"] == cur
    }
    inserts_eff: dict = {}
    for r in inserts:
        if r["blocks_hash"] == cur:
            inserts_eff.setdefault(r["after_block_index"], []).append(r)
    bnd = [dict(b) for b in boundaries if b["blocks_hash"] == cur]
    return effective_items(blocks, reviews_eff, inserts_eff, doc_type), bnd, cur


async def _fetch_doc_meta(conn, doc_id: UUID) -> Optional[dict]:
    """Metadata 1 tài liệu (khoá, course, document_ocr) cần cho _context_prefix/_chunk_row."""
    row = await conn.fetchrow(
        f"""
        SELECT d.id, d.doc_type, d.group_id, d.part_order, d.file_name,
               COALESCE(c.sync_group, c.id) AS course_key,
               c.name AS course_name, c.code AS course_code, c.faculty_id,
               {hieu_luc_sql("o", ("academic_year", "semester", "exam_type", "exam_code", "duration_min"))}
        FROM documents d
        JOIN courses c ON c.id = d.course_id
        LEFT JOIN document_ocr o ON o.document_id = d.id
        WHERE d.id = $1 AND d.deleted_at IS NULL
        """,
        doc_id,
    )
    return dict(row) if row is not None else None


async def chunk_document(conn, doc_id: UUID, *, dry_run: bool = False) -> ChunkOutcome:
    """
    Chunk MỘT tài liệu đã qua cổng sign-off (caller đảm bảo). Idempotent: xoá + ghi lại toàn bộ
    document_chunks của riêng doc_id trong 1 transaction (bỏ qua ghi nếu dry_run=True).

    Raises NoBoundariesError nếu 0 chunk và 0 cụm bỏ (chưa tách bài). Raises LookupError nếu tài liệu
    không còn tồn tại/đã xoá (race hiếm: bị xoá giữa lúc claim và lúc gọi hàm này). Raises
    StaleBlocksError nếu bản OCR đổi trong lúc chạy (xem docstring đầu module) — không ghi gì.
    """
    doc = await _fetch_doc_meta(conn, doc_id)
    if doc is None:
        raise LookupError(f"Tài liệu {doc_id} không tồn tại hoặc đã xoá")

    # Script này KHÔNG có bộ lọc riêng nào (chốt 19/08/2026): block vào chunk hay không do bảng duyệt
    # quyết, kể cả block mang nhãn footer/số trang — `effective_items` bỏ chúng theo MẶC ĐỊNH khi admin
    # chưa quyết (app/blocks.py::is_rac, chỉ áp cho RAC_DOC_TYPES), và admin bấm "Giữ" là lật được.
    items, boundaries, blocks_hash = await load_doc(conn, doc_id, doc["doc_type"])

    # Van an toàn: ranh giới MỒ CÔI — neo trỏ vào item không còn trong danh sách (block rác vừa lọc,
    # hoặc block admin để verdict='remove'). _build_chunks bỏ qua chúng trong IM LẶNG, nên chỗ cắt biến
    # mất mà không ai hay: hai bài dính liền thành một chunk.
    neo = {_anchor(it["block_index"], it["insert_id"]) for it in items}
    orphan_boundaries = sum(
        1 for b in boundaries if _anchor(b["block_index"], b["insert_id"]) not in neo
    )

    chunks, front, dropped_groups = _build_chunks(items, boundaries)

    if not chunks and not dropped_groups:
        raise NoBoundariesError(f"Tài liệu {doc_id}: 0 ranh giới bài non-stale")

    out = [_chunk_row(doc, ch, i, blocks_hash) for i, ch in enumerate(chunks)]

    # Van an toàn: front-matter bị BỎ — soi xem có đề bài thật lọt vào không.
    front_txt = " / ".join(first_line(it["text"]) for it in front if (it["text"] or "").strip())

    # Van an toàn thứ hai: cụm admin đánh dấu BỎ (034) — phải là header/footer/số trang.
    dropped_out: list[tuple[int, str]] = []
    for g in dropped_groups:
        txt = " / ".join(first_line(it["text"]) for it in g["items"] if (it["text"] or "").strip())
        dropped_out.append((len(g["items"]), txt[:160]))

    chunk_infos: list[ChunkInfo] = []
    for ch, r in zip(chunks, out):
        n = len(r["content"])
        flag = "short" if n < SHORT_CONTENT else ("long" if n > LONG_CONTENT else "")
        chunk_infos.append(ChunkInfo(
            chunk_index=r["chunk_index"],
            label=r["metadata"]["bai_label"],
            n_chars=n,
            n_images=len(r["metadata"]["images"]),
            content_preview=r["content"][:300],
            flag=flag,
            n_overlap_items=ch.get("n_overlap", 0),
        ))

    if not dry_run:
        async with conn.transaction():
            current_hash = await conn.fetchval(
                "SELECT md5(blocks::text) FROM document_content WHERE document_id = $1 FOR SHARE",
                doc_id,
            )
            if current_hash != blocks_hash:
                raise StaleBlocksError(
                    f"Tài liệu {doc_id}: bản OCR đã đổi trong lúc chunk — bỏ ghi, chunk hiện có giữ nguyên"
                )
            await conn.execute("DELETE FROM document_chunks WHERE document_id = $1", doc_id)
            await conn.executemany(
                """
                INSERT INTO document_chunks
                  (document_id, group_id, course_id, doc_type, chunk_index, content, metadata)
                VALUES ($1, $2, $3, $4, $5, $6, $7::jsonb)
                """,
                [
                    (doc_id, doc["group_id"], doc["course_key"], doc["doc_type"],
                     r["chunk_index"], r["content"], json.dumps(r["metadata"], ensure_ascii=False))
                    for r in out
                ],
            )

    return ChunkOutcome(
        chunks=chunk_infos,
        dropped_groups=dropped_out,
        front_matter_preview=front_txt[:160] if front_txt else None,
        orphan_boundaries=orphan_boundaries,
    )
