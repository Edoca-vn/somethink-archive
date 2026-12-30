"""
NHẬP gói corpus do `scripts/export_corpus.py` dựng — ghi 4 bảng corpus, có remap khoá.

Đọc gói từ STDIN (không cần mount thêm gì vào container), tra `image_path → documents.id` và
`email → users.id` TRÊN MÁY NÀY, rồi mỗi đề một transaction: xoá sạch 4 bảng theo `document_id` →
ghi lại → `content_ocr_status='done'`. Chạy lại cùng một gói cho ra đúng trạng thái cũ (idempotent).

RANH GIỚI KHÔNG ĐƯỢC VƯỢT: script chỉ ghi 4 bảng corpus + các cột trạng thái OCR/embed trên
`documents`, và xoá `document_chunks` của đề có bản OCR đổi. Nó KHÔNG BAO GIỜ INSERT/DELETE
`documents`, `users`, `document_ocr`, `courses` — máy nhận là chủ dữ liệu người dùng và nhãn metadata
của chính nó, máy gửi chỉ là chủ corpus. Giữ đúng ranh giới này mới là thứ khiến việc chuyển lặp lại
được mà không phải nín thở.

BA CỔNG CHẶN, mỗi cổng ứng với một kiểu hỏng đã lường trước:
  1. `image_path` không có ở đây      → abort, in đủ danh sách (bỏ qua ngầm = corpus lên thiếu mà
                                        mọi con số vẫn trông hợp lệ).
  2. email không tra ra user          → abort (FK users được thực thi; hạ ngầm về NULL là mất dấu
                                        ai duyệt).
  3. md5(blocks::text) sau INSERT lệch → abort transaction. Đây là ca giết cả corpus mà KHÔNG có
                                        triệu chứng: lớp duyệt gắn vào bản OCR qua blocks_hash, lệch
                                        một byte là 882 dòng duyệt stale cùng lúc, sign-off mất hiệu
                                        lực, chunker sinh 0 chunk và chẳng ai ném lỗi gì.

CHUNK KHÔNG ĐI THEO GÓI: chunk sinh lại từ nhãn của máy này (chốt 17/09/2026, trước đó phải chạy tay
`chunk_documents` rồi `embed_chunks`):
  - Đề có bản OCR ĐỔI so với bản đang có ở đây → xoá chunk cũ ngay, cùng luật với OCR lại
    (`ocr/store.py::save_content`). Để lại thì chatbot trả lời bằng bản OCR đã bị thay.
  - MỌI đề nhập đều được `chunk_embed_trigger.request_rechunk`. Chữ ký nhập vào còn tươi, nên quét
    dọn-sót của backend tự chunk + embed. Script nhắc lại ở cuối.

Chạy TRONG container backend:
    docker compose … exec -T backend python -m scripts.import_corpus --dry-run < corpus.json
    docker compose … exec -T backend python -m scripts.import_corpus           < corpus.json
    docker compose … exec -T backend python -m scripts.import_corpus --zip-map-only < corpus.json > zips.tsv
"""

import argparse
import asyncio
import json
import sys

import asyncpg

from app import chunk_embed_trigger
from app.config import DATABASE_URL

from scripts.corpus_bundle import (
    CONTENT,
    SPECS,
    BundleError,
    check_transit_integrity,
    check_version,
    decode_bundle_bytes,
    entry_to_params,
    insert_sql,
    resolve_documents,
    zip_rename_pairs,
)


def log(msg: str = "") -> None:
    """Nhật ký ra STDERR — stdout để dành cho `--zip-map-only`, lẫn vào là hỏng file map."""
    print(msg, file=sys.stderr, flush=True)


async def _tra_cuu(conn) -> tuple[dict, dict]:
    """(image_path → documents.id, email → users.id) của MÁY NÀY. Bỏ tài liệu đã xoá mềm."""
    id_of_path = {
        r["image_path"]: r["id"]
        for r in await conn.fetch(
            "SELECT id, image_path FROM documents WHERE deleted_at IS NULL AND image_path IS NOT NULL"
        )
    }
    id_of_email = {
        r["email"]: r["id"] for r in await conn.fetch("SELECT id, email FROM users")
    }
    return id_of_path, id_of_email


async def _ghi_mot_de(conn, doc: dict, doc_id, id_of_email: dict) -> dict:
    """
    Ghi trọn một đề trong MỘT transaction. Trả số dòng từng bảng.

    Thứ tự có ý: xoá `document_content` sau cùng vì nó là dòng "chủ"; ghi nó trước vì ba bảng kia
    nói về chính bản blocks đó. `boundaries` ghi sau `inserts` — boundary neo vào insert qua
    `insert_id` (migration 033), ghi ngược là vi phạm khoá ngoại.
    """
    dem = {}
    async with conn.transaction():
        # Bản OCR đang có Ở ĐÂY, đọc trước khi xoá — chunk hiện có dựng từ chính bản này.
        hash_cu = await conn.fetchval(
            "SELECT md5(blocks::text) FROM document_content WHERE document_id = $1 FOR UPDATE", doc_id
        )
        for key in ("boundaries", "inserts", "reviews"):
            await conn.execute(f"DELETE FROM {SPECS[key].table} WHERE document_id = $1", doc_id)
        await conn.execute("DELETE FROM document_content WHERE document_id = $1", doc_id)

        await conn.execute(
            insert_sql(CONTENT), *entry_to_params(CONTENT, doc["content"], doc_id, id_of_email)
        )

        # CỔNG 3 — đối chiếu ngay khi dữ liệu đã nằm trong bảng, còn trong transaction để rollback
        # được. Hash do Postgres BÊN NÀY tính, so với hash Postgres bên gửi đã tính.
        hien = await conn.fetchval(
            "SELECT md5(blocks::text) FROM document_content WHERE document_id = $1", doc_id
        )
        if hien != doc["blocks_hash"]:
            raise BundleError(
                f"blocks_hash lệch ở {doc['image_path']!r}: bên gửi {doc['blocks_hash']}, "
                f"ghi vào đây thành {hien}. Toàn bộ lớp duyệt của đề này sẽ vô hiệu — huỷ."
            )

        # Bản OCR đổi ⇒ chunk cũ nói về một văn bản không còn nữa. Cùng luật với OCR lại.
        if hash_cu is not None and hash_cu != hien:
            await conn.execute("DELETE FROM document_chunks WHERE document_id = $1", doc_id)

        for key in ("reviews", "inserts", "boundaries"):
            spec = SPECS[key]
            rows = doc.get(key) or []
            if rows:
                await conn.executemany(
                    insert_sql(spec),
                    [entry_to_params(spec, e, doc_id, id_of_email) for e in rows],
                )
            dem[key] = len(rows)

        await conn.execute(
            "UPDATE documents SET content_ocr_status = 'done' WHERE id = $1", doc_id
        )
        # Lớp duyệt vừa thay ⇒ chunk dựng lại từ nó, kể cả khi bản OCR y hệt.
        await chunk_embed_trigger.request_rechunk(conn, doc_id)
    return dem


async def main() -> None:
    try:
        sys.stderr.reconfigure(line_buffering=True)
    except Exception:  # noqa: BLE001
        pass

    ap = argparse.ArgumentParser(description="Nhập gói corpus (đọc JSON từ stdin).")
    ap.add_argument("--dry-run", action="store_true",
                    help="Chỉ tra khoá và in đối chiếu, KHÔNG ghi DB.")
    ap.add_argument("--zip-map-only", action="store_true",
                    help="Chỉ in '<tên zip bên gửi> <tên zip bên này>' ra stdout, KHÔNG ghi DB.")
    args = ap.parse_args()

    # Đọc BYTE THÔ rồi tự nhận encoding: gói thường được dựng trên Windows, nơi `>` của PowerShell
    # cho ra UTF-16LE. Đọc thẳng `sys.stdin` (đã bị Python decode sẵn bằng UTF-8) là mất đường cứu.
    try:
        bundle = json.loads(decode_bundle_bytes(sys.stdin.buffer.read()))
    except BundleError as e:
        raise SystemExit(f"DỪNG: {e}") from e
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise SystemExit(f"Không đọc được gói từ stdin: {e}") from e

    # CỔNG 0 — gói có nguyên vẹn sau chuyến đi không. Đứng trước mọi thứ vì "JSON parse được" KHÔNG
    # đồng nghĩa "chữ còn đúng": PowerShell bẻ tiếng Việt qua codepage mà JSON vẫn hợp lệ.
    try:
        check_version(bundle)
        check_transit_integrity(bundle)
    except BundleError as e:
        raise SystemExit(f"DỪNG: {e}") from e

    conn = await asyncpg.connect(DATABASE_URL)
    id_of_path, id_of_email = await _tra_cuu(conn)

    try:
        # CỔNG 1 — ném lỗi kèm đủ danh sách nếu thiếu đường dẫn nào.
        ghep = resolve_documents(bundle, id_of_path)
    except BundleError as e:
        await conn.close()
        raise SystemExit(f"DỪNG: {e}") from e

    # `--zip-map-only` không đụng DB ngoài việc tra id → in xong là ra ngay.
    if args.zip_map_only:
        await conn.close()
        cap = zip_rename_pairs(bundle, id_of_path)
        for cu, moi in cap:
            print(f"{cu} {moi}")
        log(f"Đã in {len(cap)} cặp đổi tên ZIP.")
        return

    log(f"Gói xuất lúc : {bundle.get('exported_at')}")
    log(f"Tài liệu     : {len(ghep)} — khớp image_path 100%")

    # CỔNG 2 — quét TRƯỚC khi ghi dòng nào, để không dừng giữa chừng ở đề thứ 40 với nửa gói đã vào.
    thieu: set[str] = set()
    for doc, _ in ghep:
        for spec, rows in [(CONTENT, [doc["content"]])] + [
            (SPECS[k], doc.get(k) or []) for k in SPECS
        ]:
            for e in rows:
                for c in spec.user_cols:
                    email = e.get(f"{c}_email")
                    if email is not None and email not in id_of_email:
                        thieu.add(email)
    if thieu:
        await conn.close()
        raise SystemExit(
            "DỪNG: gói nhắc tới email không có tài khoản ở đây — tạo tài khoản rồi chạy lại:\n  - "
            + "\n  - ".join(sorted(thieu))
        )

    if args.dry_run:
        log(">>> DRY-RUN: KHÔNG ghi DB <<<")
        for doc, doc_id in ghep[:10]:
            log(f"  {doc['image_path']}\n      → {doc_id}  "
                f"(reviews={len(doc.get('reviews') or [])} "
                f"inserts={len(doc.get('inserts') or [])} "
                f"boundaries={len(doc.get('boundaries') or [])})")
        if len(ghep) > 10:
            log(f"  … và {len(ghep) - 10} đề nữa")
        await conn.close()
        log("\nBỏ --dry-run để ghi thật.")
        return

    tong = dict.fromkeys(SPECS, 0)
    ok = 0
    loi: list[tuple[str, str]] = []
    for i, (doc, doc_id) in enumerate(ghep, 1):
        try:
            dem = await _ghi_mot_de(conn, doc, doc_id, id_of_email)
        except Exception as e:  # noqa: BLE001 — đề này rollback, các đề khác vẫn nên đi tiếp
            loi.append((doc["image_path"], str(e)))
            log(f"[{i}/{len(ghep)}] ✗ {doc['image_path']}: {e}")
            continue
        for k, v in dem.items():
            tong[k] += v
        ok += 1
        log(f"[{i}/{len(ghep)}] ✓ {doc['image_path']}  "
            + " ".join(f"{k}={v}" for k, v in dem.items()))

    await conn.close()

    log()
    log("===== TỔNG KẾT =====")
    log(f"Tài liệu ghi xong : {ok}/{len(ghep)}")
    for k in SPECS:
        log(f"{k:18s}: {tong[k]}")
    if loi:
        log(f"\n--- {len(loi)} ĐỀ LỖI (đã rollback từng đề, chạy lại lệnh để làm tiếp) ---")
        for p, why in loi:
            log(f"  - {p}: {why}")
        raise SystemExit(1)

    log("\nĐã xếp mọi đề vừa nhập vào hàng chunk + embed (chunk sinh lại từ nhãn của MÁY NÀY):")
    log("  quét dọn-sót của backend tự chunk + embed trong vòng 45 phút, KHÔNG cần chạy tay gì thêm.")
    log("  Đừng chạy tay scripts.chunk_documents / embed_chunks lúc này: chạy song song với lượt quét là")
    log("  cùng một đề bị embed hai lần.")
    log("  Kiểm: tab Duyệt OCR, cột Chunk/Embed của các đề trên về 'Đã embed'.")


# Guard BẮT BUỘC (mọi script trong thư mục này đều có): thiếu nó thì chỉ `import` module là đã chạy
# cả job — argparse nuốt sys.argv của tiến trình gọi và asyncio.run() nối thẳng vào DB.
if __name__ == "__main__":
    asyncio.run(main())
