"""
NẠP kết quả duyệt OCR của sub-agent (gói `ocr_review_agent build`) — chỉ ghi 3 bảng duyệt + chữ ký.

    python -m scripts.apply_ocr_review [--dry-run] [--only id8,id8] < bundle.json
    python -m scripts.apply_ocr_review --reverse [--only ...] < bundle.json

Vì sao KHÔNG dùng `import_corpus`: nó xoá-ghi lại cả dòng `document_content` (mất `text_aspect_median`,
`effective_text`) và không chạy bước hậu-ký. Ở đây blocks đã có sẵn trên máy nhận, gói chỉ mang lớp duyệt.

Mỗi đề MỘT transaction, khoá dòng content (`FOR UPDATE`) như các route duyệt. BỎ QUA (không ghi gì) khi:
đề không còn / bị gỡ / `image_path` lệch, md5(blocks) khác bản agent đã duyệt (OCR lại sau lúc xuất),
đã có chữ ký, hoặc đã có dòng ở một trong 3 bảng duyệt — tức là người đã vào làm kể từ lúc xuất, và
công của người luôn thắng công của agent.

Đề `sign=true` được ký bằng ĐÚNG câu UPDATE của `routes/ocr.py::signoff` + `request_rechunk` trong cùng
transaction; sau commit chạy hậu-ký y như nút ký (`effective_text.refresh` rồi `dedup.cluster_document`).
KHÔNG tự bắn chunk/embed: quét dọn-sót 45' của backend nhận các đề 'pending' đã ký, tuần tự từng đề.

`--reverse` gỡ đúng những gì gói này ghi (dòng do người duyệt của gói tạo, gắn đúng blocks_hash), huỷ
chữ ký nếu là chữ ký của gói, xoá chunk, trả `embed_status`/`effective_text` về lúc xuất, rồi so trùng lại.
"""

import argparse
import asyncio
import json
import sys
from typing import Optional
from uuid import UUID

import asyncpg

from app import dedup, effective_text
from app.chunk_embed_trigger import request_rechunk
from app.config import DATABASE_URL

from .corpus_bundle import SPECS, BundleError, decode_bundle_bytes, entry_to_params, insert_sql

BUNDLE_KIND = "ocr_review"

# Thứ tự ghi: boundary có thể neo vào insert nên đi sau. Thứ tự gỡ thì ngược lại.
WRITE_ORDER = ("reviews", "inserts", "boundaries")
DELETE_SQL = {
    "boundaries": "DELETE FROM document_bai_boundaries WHERE document_id = $1 AND blocks_hash = $2 AND created_by = $3",
    "inserts": "DELETE FROM document_block_inserts WHERE document_id = $1 AND blocks_hash = $2 AND created_by = $3",
    "reviews": "DELETE FROM document_block_reviews WHERE document_id = $1 AND blocks_hash = $2 AND reviewed_by = $3",
}


def log(msg: str) -> None:
    print(msg, flush=True)


async def gate(conn, doc: dict) -> Optional[str]:
    """Lý do KHÔNG được ghi đề này, hoặc None. Gọi trong transaction — khoá dòng content tới lúc commit."""
    row = await conn.fetchrow(
        """
        SELECT d.image_path, d.deleted_at IS NOT NULL AS deleted, md5(dc.blocks::text) AS h, dc.reviewed_at,
               (SELECT count(*) FROM document_block_reviews x WHERE x.document_id = d.id)
             + (SELECT count(*) FROM document_block_inserts x WHERE x.document_id = d.id)
             + (SELECT count(*) FROM document_bai_boundaries x WHERE x.document_id = d.id) AS n_rows
        FROM documents d JOIN document_content dc ON dc.document_id = d.id
        WHERE d.id = $1
        FOR UPDATE OF dc
        """,
        UUID(doc["id"]),
    )
    if row is None:
        return "không có đề / chưa có document_content"
    if row["image_path"] != doc["image_path"]:
        return f"image_path lệch ({row['image_path']})"
    if row["deleted"]:
        return "đề đã bị gỡ"
    if row["h"] != doc["blocks_hash"]:
        return "blocks đã đổi kể từ lúc xuất (OCR lại?)"
    if row["reviewed_at"] is not None:
        return "đã có chữ ký"
    if row["n_rows"]:
        return f"đã có {row['n_rows']} dòng duyệt của người"
    return None


async def apply_doc(conn, doc: dict, user_id_of: dict, dry_run: bool) -> tuple[str, Optional[str]]:
    """('signed'|'written'|'skipped', lý do bỏ qua)."""
    doc_id = UUID(doc["id"])
    async with conn.transaction():
        reason = await gate(conn, doc)
        if reason:
            return "skipped", reason
        if dry_run:
            return ("signed" if doc["sign"] else "written"), None
        for key in WRITE_ORDER:
            spec = SPECS[key]
            sql = insert_sql(spec)
            for entry in doc["rows"][key]:
                await conn.execute(sql, *entry_to_params(spec, entry, doc_id, user_id_of))
        if not doc["sign"]:
            return "written", None
        # Đúng câu của routes/ocr.py::signoff — điều kiện md5 là chốt cuối chống OCR lại chen giữa.
        ok = await conn.fetchval(
            """
            UPDATE document_content
            SET reviewed_at = now(), reviewed_by = $2, reviewed_blocks_hash = $3
            WHERE document_id = $1 AND md5(blocks::text) = $3
            RETURNING 1
            """,
            doc_id, user_id_of[doc["reviewer_email"]], doc["blocks_hash"],
        )
        if ok is None:
            raise RuntimeError(f"{doc['id']}: ký thất bại dù gate đã qua")
        await request_rechunk(conn, doc_id)
    return "signed", None


async def post_sign(conn, doc_id: UUID) -> tuple[Optional[UUID], Optional[UUID]]:
    """Hậu-ký như `effective_text.refresh_and_rematch_safe`, nhưng trả nhãn cụm trước/sau để báo cáo."""
    before = await conn.fetchval("SELECT duplicate_group_id FROM documents WHERE id = $1", doc_id)
    await effective_text.refresh(conn, doc_id)
    await dedup.cluster_document(conn, doc_id)
    after = await conn.fetchval("SELECT duplicate_group_id FROM documents WHERE id = $1", doc_id)
    return before, after


async def unsign_extra_copies(conn, signed: list[UUID], reviewer_id: UUID, docs_by_id: dict) -> list[str]:
    """
    So trùng lại trên văn bản hiệu lực (đã sạch) có thể lộ cụm mà lúc xuất chưa thấy (bản chụp lại một đề
    đã ký, hai bản cùng đề khác hash). Áp lại luật ký của đợt cho các cụm đó: cụm có bản ký NGOÀI gói ⇒
    gỡ chữ ký mọi bản gói vừa ký; cụm chỉ gồm bản gói vừa ký ⇒ giữ bản nộp sớm nhất (uploaded_at, hoà thì id
    nhỏ hơn — luật đầu cụm của app/dedup.py), gỡ phần còn lại. Lớp duyệt giữ nguyên; xoá chunk nếu quét
    dọn-sót đã kịp chạy; KHÔNG so trùng lại (bản bị gỡ vẫn là thành viên cụm, đúng ý nghĩa).
    """
    rows = await conn.fetch(
        """
        SELECT d.duplicate_group_id AS g, d.id, d.uploaded_at, d.id = ANY($1::uuid[]) AS ours
        FROM documents d JOIN document_content dc ON dc.document_id = d.id
        WHERE d.deleted_at IS NULL AND dc.reviewed_blocks_hash = md5(dc.blocks::text)
          AND d.duplicate_group_id IN (SELECT duplicate_group_id FROM documents WHERE id = ANY($1::uuid[]))
        ORDER BY d.duplicate_group_id, d.uploaded_at, d.id
        """,
        signed,
    )
    groups: dict = {}
    for r in rows:
        groups.setdefault(r["g"], []).append(r)
    out = []
    for g, members in groups.items():
        if len(members) < 2:
            continue
        ours = [m for m in members if m["ours"]]
        others = [m for m in members if not m["ours"]]
        keep = others[0] if others else ours[0]
        for m in ours:
            if m["id"] == keep["id"]:
                continue
            doc = docs_by_id[str(m["id"])]
            async with conn.transaction():
                voided = await conn.fetchval(
                    """
                    UPDATE document_content SET reviewed_at = NULL, reviewed_by = NULL, reviewed_blocks_hash = NULL
                    WHERE document_id = $1 AND reviewed_by = $2 AND reviewed_blocks_hash = $3
                    RETURNING 1
                    """,
                    m["id"], reviewer_id, doc["blocks_hash"],
                )
                if voided:
                    await conn.execute("DELETE FROM document_chunks WHERE document_id = $1", m["id"])
                    await conn.execute("UPDATE documents SET embed_status = $2 WHERE id = $1",
                                       m["id"], doc["prev"]["embed_status"])
            if voided:
                out.append(f"{str(m['id'])[:8]}: cụm {str(g)[:8]}, giữ bản {'ngoài gói ' if others else ''}"
                           f"{str(keep['id'])[:8]}")
    return out


async def reverse_doc(conn, doc: dict, reviewer_id: UUID) -> str:
    doc_id = UUID(doc["id"])
    async with conn.transaction():
        await conn.execute("SELECT 1 FROM document_content WHERE document_id = $1 FOR UPDATE", doc_id)
        n = 0
        for key in reversed(WRITE_ORDER):
            tag = await conn.execute(DELETE_SQL[key], doc_id, doc["blocks_hash"], reviewer_id)
            n += int(tag.split()[-1])
        voided = await conn.fetchval(
            """
            UPDATE document_content SET reviewed_at = NULL, reviewed_by = NULL, reviewed_blocks_hash = NULL
            WHERE document_id = $1 AND reviewed_by = $2 AND reviewed_blocks_hash = $3
            RETURNING 1
            """,
            doc_id, reviewer_id, doc["blocks_hash"],
        )
        if voided:
            await conn.execute("DELETE FROM document_chunks WHERE document_id = $1", doc_id)
            await conn.execute("UPDATE documents SET embed_status = $2 WHERE id = $1",
                               doc_id, doc["prev"]["embed_status"])
            if doc["prev"]["effective_text_null"]:
                await conn.execute(
                    "UPDATE document_content SET effective_text = NULL, effective_text_at = NULL "
                    "WHERE document_id = $1", doc_id)
    if voided:
        await dedup.cluster_document(conn, doc_id)
    return f"gỡ {n} dòng" + (", huỷ ký + xoá chunk" if voided else "")


async def main() -> None:
    ap = argparse.ArgumentParser(description="Nạp gói duyệt OCR của sub-agent (đọc JSON từ stdin).")
    ap.add_argument("--dry-run", action="store_true", help="Chỉ kiểm cổng và đếm, KHÔNG ghi DB.")
    ap.add_argument("--reverse", action="store_true", help="Gỡ những gì gói này đã ghi.")
    ap.add_argument("--only", default="", help="Chỉ xử lý các đề có id bắt đầu bằng các tiền tố này (phẩy).")
    args = ap.parse_args()

    try:
        bundle = json.loads(decode_bundle_bytes(sys.stdin.buffer.read()))
    except (BundleError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise SystemExit(f"Không đọc được gói từ stdin: {e}") from e
    if bundle.get("kind") != BUNDLE_KIND or bundle.get("version") != 1:
        raise SystemExit(f"Không phải gói {BUNDLE_KIND} v1 (kind={bundle.get('kind')!r})")
    docs = bundle["documents"]
    if args.only:
        prefixes = tuple(p.strip() for p in args.only.split(",") if p.strip())
        docs = [d for d in docs if d["id"].startswith(prefixes)]
    email = bundle["reviewer_email"]
    for d in docs:
        d["reviewer_email"] = email

    conn = await asyncpg.connect(DATABASE_URL)
    try:
        reviewer_id = await conn.fetchval("SELECT id FROM users WHERE email = $1", email)
        if reviewer_id is None:
            raise SystemExit(f"DỪNG: không có user {email} ở đây")
        log(f"Gói dựng lúc {bundle.get('built_at')}: {len(docs)} đề, ký {sum(d['sign'] for d in docs)}"
            + (" — DRY RUN" if args.dry_run else ""))

        if args.reverse:
            for d in docs:
                log(f"  {d['id'][:8]} {await reverse_doc(conn, d, reviewer_id)}")
            return

        counts = {"signed": 0, "written": 0, "skipped": 0}
        signed: list[UUID] = []
        for d in docs:
            outcome, reason = await apply_doc(conn, d, {email: reviewer_id}, args.dry_run)
            counts[outcome] += 1
            if reason:
                log(f"  BỎ QUA {d['id'][:8]}: {reason}")
            if outcome == "signed":
                signed.append(UUID(d["id"]))
        log(f"Kết quả: ký {counts['signed']}, chỉ ghi lớp duyệt {counts['written']}, bỏ qua {counts['skipped']}")
        if args.dry_run:
            return

        moved = []
        for n, doc_id in enumerate(signed, 1):
            before, after = await post_sign(conn, doc_id)
            if before != after:
                moved.append(f"{str(doc_id)[:8]}: cụm {str(before)[:8]} → {str(after)[:8]}")
            if n % 25 == 0:
                log(f"  hậu-ký {n}/{len(signed)}")
        log(f"Hậu-ký xong {len(signed)} đề; đổi cụm sau so trùng lại: {len(moved)}")
        for m in moved:
            log("  " + m)
        unsigned = await unsign_extra_copies(conn, signed, reviewer_id, {d["id"]: d for d in docs})
        log(f"Gỡ chữ ký bản trùng lộ ra sau so trùng lại: {len(unsigned)} (lớp duyệt giữ nguyên)")
        for u in unsigned:
            log("  " + u)
        # Bất biến của đợt: không cụm nào có hai bản đã ký mà một trong hai là đề vừa ký.
        rows = await conn.fetch(
            """
            SELECT d.duplicate_group_id AS g, count(*) AS n
            FROM documents d JOIN document_content dc ON dc.document_id = d.id
            WHERE d.deleted_at IS NULL AND d.duplicate_group_id IN (
                    SELECT duplicate_group_id FROM documents WHERE id = ANY($1::uuid[]))
              AND dc.reviewed_blocks_hash = md5(dc.blocks::text)
            GROUP BY 1 HAVING count(*) > 1
            """,
            signed,
        )
        for r in rows:
            log(f"  ⚠ cụm {str(r['g'])[:8]} có {r['n']} bản đã ký sau so trùng lại — xem trang duyệt trùng")
        log("Chunk + embed: quét dọn-sót của backend tự chạy (≤45 phút) cho các đề đã ký.")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
