"""
XUẤT corpus đã duyệt (OCR toàn văn + lớp duyệt tay) thành một gói JSON chuyển được sang máy khác.

Xuất 4 bảng — `document_content`, `document_block_reviews`, `document_block_inserts`,
`document_bai_boundaries` — với mọi khoá ngoại đã đổi sang danh tính bền (`image_path` thay
`document_id`, email thay `users.id`). Luật remap + lý do nằm trong `scripts/corpus_bundle.py`.

CỐ Ý KHÔNG xuất `document_chunks`. Chunk là thứ SINH LẠI được và phải sinh lại ở bên nhận: cả cột
`metadata` lẫn dòng prefix ngữ cảnh nằm TRONG text được embed đều dựng từ `document_ocr` + `courses`
của chính máy đó (scripts/chunk_documents.py `_context_prefix`). Bê chunk sang là nhét nhãn của máy
này vào máy kia rồi để nó lệch âm thầm với nhãn đang hiển thị. Bên nhận chạy
`chunk_documents` + `embed_chunks` là xong.

Chỉ lấy đề ĐÃ SIGN-OFF và sign-off còn TƯƠI (`reviewed_blocks_hash` khớp `md5(blocks::text)`) —
đúng cổng mà `chunk_documents.py` dùng. Đề đã re-OCR mà chưa duyệt lại thì lớp duyệt của nó đã vô
hiệu ở đây rồi, gửi sang chỉ tổ dựng lại đống stale ở bên kia.

Chạy TRONG container backend (chỉ ĐỌC DB, không tốn tiền, chạy lại bao nhiêu lần cũng được):
    docker compose exec -T backend python -m scripts.export_corpus > corpus.json
    docker compose exec -T backend python -m scripts.export_corpus --thong-ke   # chỉ đếm, không xuất
"""

import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone

import asyncpg

from app.config import DATABASE_URL, MINERU_ZIPS_DIR

from scripts.corpus_bundle import (
    BUNDLE_VERSION,
    CONTENT,
    SPECS,
    md5_text,
    row_to_entry,
    select_sql,
)

# Cổng chọn đề: y hệt chunk_documents.py — đã sign-off VÀ hash còn tươi.
_DOCS_SQL = """
SELECT d.id, d.image_path, d.file_name, md5(dc.blocks::text) AS blocks_hash
FROM documents d
JOIN document_content dc ON dc.document_id = d.id
WHERE d.deleted_at IS NULL
  AND dc.reviewed_at IS NOT NULL
  AND dc.reviewed_blocks_hash = md5(dc.blocks::text)
ORDER BY d.image_path
"""


def log(msg: str = "") -> None:
    """Nhật ký ra STDERR — stdout dành riêng cho gói JSON, lẫn vào là hỏng file."""
    print(msg, file=sys.stderr, flush=True)


async def main() -> None:
    ap = argparse.ArgumentParser(description="Xuất corpus đã duyệt thành gói JSON (ra stdout).")
    ap.add_argument("--thong-ke", action="store_true",
                    help="Chỉ in thống kê ra stderr, KHÔNG xuất gói ra stdout.")
    ap.add_argument("--limit", type=int, default=None, help="Chỉ xuất N đề đầu (chạy thử).")
    args = ap.parse_args()

    conn = await asyncpg.connect(DATABASE_URL)

    docs = await conn.fetch(_DOCS_SQL)
    if args.limit is not None:
        docs = docs[: args.limit]
    if not docs:
        await conn.close()
        raise SystemExit("Không có đề nào đã sign-off + hash còn tươi — không có gì để xuất.")

    doc_ids = [d["id"] for d in docs]
    log(f"Đề qua cổng (sign-off, hash tươi): {len(docs)}")

    # users.id → email, tra một lần cho cả gói (thực tế chỉ 1 admin duyệt, nhưng đừng giả định thế).
    email_of = {
        r["id"]: r["email"] for r in await conn.fetch("SELECT id, email FROM users")
    }

    content_rows = {r["document_id"]: r for r in await conn.fetch(select_sql(CONTENT), doc_ids)}
    per_table: dict[str, dict] = {}
    for key, spec in SPECS.items():
        rows = await conn.fetch(select_sql(spec), doc_ids)
        grouped: dict = {}
        for r in rows:
            grouped.setdefault(r["document_id"], []).append(r)
        per_table[key] = grouped
        log(f"  {spec.table:28s} {len(rows)} dòng")

    await conn.close()

    out_docs = []
    khong_zip: list[str] = []
    tally = dict.fromkeys(SPECS, 0)
    for d in docs:
        doc_id = d["id"]
        entry = {
            "image_path": d["image_path"],
            "file_name": d["file_name"],
            "blocks_hash": d["blocks_hash"],
            "content": row_to_entry(CONTENT, content_rows[doc_id], email_of),
        }
        for key, spec in SPECS.items():
            rows = per_table[key].get(doc_id, [])
            entry[key] = [row_to_entry(spec, r, email_of) for r in rows]
            tally[key] += len(rows)

        # Kiểm ngay tại nguồn: md5 của text jsonb mà ta ĐANG GỬI phải khớp hash Postgres tính. Lệch
        # ở đây nghĩa là bước lấy ::text đã sai — bắt tại chỗ còn hơn để bên nhận đoán mò.
        gui = md5_text(entry["content"]["blocks"])
        if gui != d["blocks_hash"]:
            raise SystemExit(
                f"LỖI NỘI BỘ: md5 của blocks gửi đi ({gui}) khác hash Postgres ({d['blocks_hash']}) "
                f"ở {d['image_path']!r}. Dừng — gói này sẽ làm stale toàn bộ lớp duyệt bên nhận."
            )

        zip_name = f"{doc_id}.zip"
        if (MINERU_ZIPS_DIR / zip_name).is_file():
            entry["zip"] = zip_name
        else:
            khong_zip.append(d["image_path"])
        out_docs.append(entry)

    bundle = {
        "version": BUNDLE_VERSION,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "documents": out_docs,
    }

    log()
    log("===== TỔNG KẾT =====")
    log(f"Tài liệu       : {len(out_docs)}")
    for key in SPECS:
        log(f"{key:15s}: {tally[key]}")
    log(f"Có file ZIP    : {len(out_docs) - len(khong_zip)}/{len(out_docs)}")
    if khong_zip:
        # Không phải lỗi chặn: DB vẫn đủ để chunk + embed. Chỉ trang duyệt bên nhận là trắng ảnh.
        log(f"\n⚠ {len(khong_zip)} đề KHÔNG có ZIP MinerU — bên nhận sẽ không xem lại được ảnh trang:")
        for p in khong_zip:
            log(f"  - {p}")

    if args.thong_ke:
        log("\n>>> --thong-ke: KHÔNG xuất gói. Bỏ cờ này rồi chuyển hướng stdout vào file. <<<")
        return

    json.dump(bundle, sys.stdout, ensure_ascii=False)
    sys.stdout.flush()


# Guard BẮT BUỘC (mọi script trong thư mục này đều có): thiếu nó thì chỉ `import` module là đã chạy
# cả job — argparse nuốt sys.argv của tiến trình gọi và asyncio.run() nối thẳng vào DB.
if __name__ == "__main__":
    asyncio.run(main())
