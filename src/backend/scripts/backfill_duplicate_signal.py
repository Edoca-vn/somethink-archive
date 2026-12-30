"""
Backfill/report CỤM TRÙNG LẶP (documents.duplicate_group_id) cho kho tài liệu có TRƯỚC khi tính năng
này tồn tại — xem migrations/local_066_duplicate_cluster.sql, app/dedup.py, app/ocr_trigger.py và
routes/documents.py::upload_document (nơi cụm hình thành tự động cho tài liệu MỚI từ giờ trở đi;
script này chỉ cần chạy cho phần cũ).

Chạy từ thư mục src/backend/:
    python -m scripts.backfill_duplicate_signal                 # gộp cụm theo hash rồi theo Jaccard
    python -m scripts.backfill_duplicate_signal --reset         # trả MỌI tài liệu về cụm một mình
                                                                  trước, rồi dựng lại từ đầu
    python -m scripts.backfill_duplicate_signal --report-only   # KHÔNG ghi gì — in mọi cặp + điểm số
                                                                  kèm cột TRÙNG HASH, để soi bằng mắt
                                                                  trước khi chốt dedup.SUSPECT_THRESHOLD
    python -m scripts.backfill_duplicate_signal --hash-only     # CHỈ lượt 1 (trùng byte), bỏ lượt Jaccard

HAI LƯỢT ở chế độ ghi, đúng thứ tự mà dedup.cluster_document dùng:
  1. gộp theo `content_hash` — trùng khít từng byte, mọi doc_type, không khoanh môn, không ngưỡng;
  2. chạy `cluster_document` cho từng 'exam' đã OCR xong — thêm phần Jaccard.

`--hash-only` (Đợt 19.1): prod chưa từng chạy script này, nên tài liệu đăng trước 11/09/2026 mà OCR lỗi
vẫn nằm lẻ dù trùng byte với bản khác. Cờ này gộp đúng các nhóm đó và KHÔNG đụng gì khác — lượt Jaccard
chưa từng chạy trên kho prod, và việc chạy nó là một quyết định riêng.

TẤT ĐỊNH, không phụ thuộc thứ tự (Đợt 12.5): `dedup.gop_cum` luôn chọn bản nộp sớm nhất làm đầu cụm,
nên chạy lại lần thứ hai ra y hệt lần đầu. Trước đợt này script phải xử lý theo `uploaded_at ASC` mới
ra kết quả ổn định — ràng buộc đó đã hết.
"""

import argparse
import asyncio

import asyncpg

from app.config import DATABASE_URL
from app.dedup import (
    SUSPECT_THRESHOLD,
    cluster_document,
    gop_cum,
    jaccard,
    khoa_cum,
    normalize_for_match,
    shingles,
)


async def _reset(conn: asyncpg.Connection) -> None:
    """Trả MỌI tài liệu về cụm một mình. Xoá luôn quyết định tay của admin về mặt hiệu lực (dấu
    `duplicate_decided_at` vẫn còn nhưng cụm thì đã bay), nên chỉ dùng khi thật sự muốn dựng lại từ
    đầu — mặc định KHÔNG chạy."""
    n = await conn.fetchval(
        "WITH x AS (UPDATE documents SET duplicate_group_id = id WHERE duplicate_group_id <> id "
        "RETURNING 1) SELECT count(*)::int FROM x"
    )
    print(f"reset: {n} tài liệu được trả về cụm một mình")


async def _gop_theo_hash(conn: asyncpg.Connection) -> int:
    """LƯỢT 1 — trùng khít TỪNG BYTE. Mọi doc_type, không lọc deleted_at, không khoanh môn: đúng
    phạm vi mà dedup.cluster_document dùng.

    Đi thẳng bằng SQL thay vì gọi `cluster_document` cho từng tài liệu, vì lượt này không cần OCR và
    chạy được cho cả kho trong một vòng lặp ngắn theo SỐ NHÓM HASH, không theo số tài liệu."""
    nhom = await conn.fetch(
        "SELECT content_hash, array_agg(id) AS ids FROM documents "
        " WHERE content_hash IS NOT NULL GROUP BY content_hash HAVING count(*) > 1"
    )
    gop = 0
    for n in nhom:
        ids = list(n["ids"])
        nhan = await conn.fetchval("SELECT duplicate_group_id FROM documents WHERE id = $1", ids[0])
        for doc_id in ids[1:]:
            nhan_kia = await conn.fetchval(
                "SELECT duplicate_group_id FROM documents WHERE id = $1", doc_id
            )
            if nhan_kia != nhan:
                nhan_truoc = nhan
                nhan = await gop_cum(conn, nhan, nhan_kia)
                gop += 1
                # Một dòng cho mỗi lượt gộp: người chạy trên prod đối chiếu được với các nhóm đã đo trước.
                print(f"  hash {n['content_hash'][:8]}: gộp cụm {nhan_truoc} với cụm {nhan_kia} "
                      f"(qua {doc_id}) → nhãn {nhan}")
    print(f"lượt 1 (hash): {len(nhom)} nhóm trùng byte, {gop} lượt gộp cụm")
    return gop


async def _write_mode(conn: asyncpg.Connection, *, reset: bool, hash_only: bool = False) -> None:
    # 🚨 Cùng một khoá mà mọi đường ghi cụm khác dùng (app/dedup.py::khoa_cum) — script này chạy
    # được trong lúc web đang phục vụ, nên nó phải xếp hàng chung chứ không đi cửa sau.
    async with conn.transaction():
        await khoa_cum(conn)
        if reset:
            await _reset(conn)
        await _gop_theo_hash(conn)

    if hash_only:
        print("lượt 2 (Jaccard): bỏ qua vì --hash-only")
    else:
        await _gop_theo_jaccard(conn)

    tong = await conn.fetchval(
        "SELECT count(DISTINCT duplicate_group_id)::int FROM documents WHERE duplicate_group_id <> id"
    )
    print(f"tổng: {tong} cụm có từ 2 thành viên trở lên")


async def _gop_theo_jaccard(conn: asyncpg.Connection) -> None:
    """LƯỢT 2 — `cluster_document` cho từng 'exam' còn sống đã OCR xong."""
    rows = await conn.fetch(
        """
        -- 🚨 Tập CHỦ THỂ của lượt Jaccard cố ý vẫn chỉ là tài liệu CÒN SỐNG: Đợt 10 cho tài liệu đã
        -- gỡ làm ỨNG VIÊN (bên trong dedup.find_best_duplicate), không làm chủ thể. Lượt 1
        -- (`_gop_theo_hash`) thì KHÔNG lọc gì — trùng byte phải lộ kể cả trên bản đã gỡ.
        SELECT d.id FROM documents d
          JOIN document_content dc ON dc.document_id = d.id
         WHERE d.doc_type = 'exam' AND d.deleted_at IS NULL AND d.content_ocr_status = 'done'
         ORDER BY d.uploaded_at ASC
        """
    )
    doi_cum = 0
    for row in rows:
        truoc = await conn.fetchval("SELECT duplicate_group_id FROM documents WHERE id = $1", row["id"])
        await cluster_document(conn, row["id"])
        sau = await conn.fetchval("SELECT duplicate_group_id FROM documents WHERE id = $1", row["id"])
        if sau != truoc:
            doi_cum += 1
    print(f"lượt 2 (Jaccard): {len(rows)} đề xét, {doi_cum} đề đổi cụm")


async def _report_mode(conn: asyncpg.Connection) -> None:
    """In phân bố điểm của MỌI cặp mà runtime thật sự đem ra so — đây là căn cứ để chốt
    dedup.SUSPECT_THRESHOLD, nên nó phải phản chiếu đúng vùng ứng viên của
    dedup.find_best_duplicate, không được đi lệch.

    🚨 Từ Đợt 10 vùng đó có HAI nhánh, và báo cáo này phải dựng cả hai:
      (A) sống × sống, khoanh trong cùng course-pool;
      (B) ĐÃ GỠ nhưng từng được xuất bản × sống, KHÔNG khoanh môn, chỉ tính khi bản đã gỡ đăng TRƯỚC.
    Chỉ dựng (A) thì bảng số này MÙ đúng lớp cặp mà Đợt 10 vừa thêm, và ngưỡng sẽ được chốt trên một
    tập khác hẳn tập mà production so khớp."""
    docs = await conn.fetch(
        """
        SELECT d.id, d.file_name, COALESCE(c.sync_group, c.id) AS pool, dc.markdown,
               d.uploaded_at, (d.deleted_at IS NOT NULL) AS da_go, d.content_hash
          FROM documents d
          JOIN document_content dc ON dc.document_id = d.id
          JOIN courses c ON c.id = d.course_id
          LEFT JOIN contribution_reward_grants g ON g.document_id = d.id
         WHERE d.doc_type = 'exam' AND d.content_ocr_status = 'done'
           AND (d.deleted_at IS NULL
                OR d.unapproved_at IS NOT NULL
                OR g.id IS NOT NULL)
         ORDER BY pool, d.uploaded_at ASC
        """
    )
    pools: dict[str, list] = {}
    da_go_docs = []
    bam: dict = {}
    for r in docs:
        item = (r["id"], r["file_name"], shingles(normalize_for_match(r["markdown"])),
                r["uploaded_at"], r["pool"])
        bam[r["id"]] = r["content_hash"]
        if r["da_go"]:
            da_go_docs.append(item)
        else:
            pools.setdefault(r["pool"], []).append(item)

    def trung_bam(a, b) -> bool:
        return bam.get(a) is not None and bam.get(a) == bam.get(b)

    song = sum(len(v) for v in pools.values())
    pairs = []
    # (A) sống × sống, trong cùng course-pool.
    for pool, items in pools.items():
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                id_a, name_a, shingles_a, _, _ = items[i]
                id_b, name_b, shingles_b, _, _ = items[j]
                score = jaccard(shingles_a, shingles_b)
                if score > 0:
                    pairs.append((score, pool, name_a, name_b, id_a, id_b, ""))

    # (B) đã gỡ × sống, MỌI course-pool, chỉ khi bản đã gỡ đăng TRƯỚC — đúng hai ràng buộc
    # `d2.uploaded_at < $3` và "không khoanh môn" ở app/dedup.py.
    for id_a, name_a, shingles_a, up_a, pool_a in da_go_docs:
        for items in pools.values():
            for id_b, name_b, shingles_b, up_b, pool_b in items:
                if up_a >= up_b:
                    continue
                score = jaccard(shingles_a, shingles_b)
                if score > 0:
                    nhan = f" [ĐÃ GỠ {pool_a}]" if pool_a != pool_b else " [ĐÃ GỠ]"
                    pairs.append((score, pool_b, name_a, name_b, id_a, id_b, nhan))

    pairs.sort(reverse=True)
    print(f"{len(pairs)} cặp có overlap (trong {len(pools)} course-pool, {song} đề sống "
          f"+ {len(da_go_docs)} đề đã gỡ từng được xuất bản) — sắp giảm dần theo điểm:\n")
    for score, pool, name_a, name_b, id_a, id_b, nhan in pairs:
        bam_nhan = " [TRÙNG HASH]" if trung_bam(id_a, id_b) else ""
        print(f"  {score:.3f}  [{pool}]{nhan}{bam_nhan}  {name_a!r} <-> {name_b!r}  ({id_a} <-> {id_b})")

    # 🚨 BẢNG SỐ CHỐT NGƯỠNG. Đây là thứ đã lật lập luận cũ (10/09/2026): 4/4 cặp vượt ngưỡng đều
    # TRÙNG HASH, 0 cặp khác hash từng vượt — nghĩa là tới giờ Jaccard chưa bắt được cặp nào mà mã
    # băm không bắt được, và ngưỡng 0,5 vẫn chưa được kiểm bằng một ca thật. Cặp khác-hash điểm cao
    # nhất là con số đáng theo dõi nhất trong bảng này: nó chính là ứng viên đầu tiên của ngưỡng.
    vuot = [x for x in pairs if x[0] >= SUSPECT_THRESHOLD]
    vuot_bam = [x for x in vuot if trung_bam(x[4], x[5])]
    khac_bam = [x for x in pairs if not trung_bam(x[4], x[5])]
    print()
    print(f"tổng kết (ngưỡng {SUSPECT_THRESHOLD}):")
    print(f"  vượt ngưỡng, trùng hash : {len(vuot_bam)}")
    print(f"  vượt ngưỡng, khác hash  : {len(vuot) - len(vuot_bam)}")
    if khac_bam:
        print(f"  cao nhất trong nhóm khác hash: {khac_bam[0][0]:.4f}")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report-only", action="store_true",
                         help="Không ghi DB — in mọi cặp trùng khớp trong từng course-pool để chọn ngưỡng.")
    parser.add_argument("--reset", action="store_true",
                         help="Trả MỌI tài liệu về cụm một mình TRƯỚC khi dựng lại (chỉ dùng khi thật "
                              "sự muốn làm lại từ đầu — nó xoá hiệu lực cả quyết định tay của admin).")
    parser.add_argument("--hash-only", action="store_true",
                        help="Chỉ gộp các tệp trùng từng byte (lượt 1), không chạy lượt Jaccard.")
    args = parser.parse_args()
    # Hai tổ hợp vô nghĩa hoặc nguy hiểm: --reset rồi chỉ dựng lại phần hash là âm thầm xoá mọi cụm do
    # Jaccard và do admin gộp tay; --report-only thì không ghi gì để mà "chỉ hash".
    if args.hash_only and (args.reset or args.report_only):
        parser.error("--hash-only không đi cùng --reset hay --report-only.")

    conn = await asyncpg.connect(DATABASE_URL)
    try:
        if args.report_only:
            await _report_mode(conn)
        else:
            await _write_mode(conn, reset=args.reset, hash_only=args.hash_only)
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
