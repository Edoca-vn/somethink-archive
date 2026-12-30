"""
Đo chất lượng truy hồi trên corpus THẬT. Miễn phí, tất định, chạy lại bao nhiêu lần cũng được.

    docker compose exec backend python -m evals.run
    docker compose exec backend python -m evals.run --chi-tiet         # in từng ca
    docker compose exec backend python -m evals.run --chot-baseline    # ghi mốc so sánh mới

KHÔNG phải test gác cổng. Chất lượng truy hồi là một ĐIỂM SỐ trôi theo corpus, không phải
pass/fail: hôm nay thêm 20 đề thì MRR đổi mà chẳng ai sai cả. Nên mặc định script này luôn
exit 0 và chỉ BÁO CÁO. Chỉ khi truyền --nguong thì mới exit 1, và cũng chỉ khi tụt quá ngưỡng
TƯƠNG ĐỐI so với baseline — không bao giờ so với một con số tuyệt đối.

Cách nó chạy: gọi thẳng `chat.search_documents` — HÀM ROUTE THẬT — sau khi thay `embed_query`
bằng vector đóng băng. Cố ý không chép lại vòng nới lỏng/gộp 2 kênh sang đây: bản chép sẽ trôi
khỏi bản thật, và khi đó eval đo một hệ thống không tồn tại.
"""

import argparse
import asyncio
import sys
from datetime import datetime, timezone

from app.db import close_pool, get_pool, init_pool
from app.embedding import EMBED_MODEL
from app.routes import chat

from .queries import QUERIES
from .store import BASELINE_PATH, RESULTS_DIR, doc_baseline, doc_vectors, ghi

LIMIT = 10          # rộng hơn DEFAULT_DOCS=8 để còn chỗ tính hit@5 cho tử tế
NGUONG_MAC_DINH = 5.0   # % tương đối


def _nap_vector() -> dict[str, list[float]]:
    """Nạp vector đóng băng và chốt rằng nó còn khớp bộ câu hỏi hiện tại."""
    doc = doc_vectors()
    if not doc:
        raise SystemExit("Chưa có evals/vectors.json — chạy `python -m evals.embed` trước (tốn tiền).")
    if doc.get("model") != EMBED_MODEL:
        raise SystemExit(
            f"vectors.json embed bằng {doc.get('model')} nhưng cấu hình đang là {EMBED_MODEL}. "
            "So điểm giữa hai mô hình là vô nghĩa — chạy `python -m evals.embed --all`."
        )
    kho = doc.get("vectors", {})
    thieu = [q["id"] for q in QUERIES if kho.get(q["id"], {}).get("query") != q["query"]]
    if thieu:
        raise SystemExit(
            f"{len(thieu)} câu chưa có vector hoặc đã đổi chữ: {thieu}\n"
            "Chạy `python -m evals.embed`."
        )
    return {k: v["vec"] for k, v in kho.items()}


def _do_mot_ca(q: dict, ids: list[str]) -> dict:
    """
    Chấm một ca. `ids` là danh sách document_id theo THỨ HẠNG mà hệ thống trả về.

    negative: đúng khi trả về rỗng.
    còn lại : rank = vị trí (1-based) của tài liệu đúng ĐẦU TIÊN; MRR = 1/rank, 0 nếu trượt hết.
              recall tính trên toàn bộ danh sách trả về, không cắt theo k.
    """
    if q["kind"] == "negative":
        return {"id": q["id"], "kind": q["kind"], "dat": not ids, "so_tra_ve": len(ids)}

    mong = set(q["expect"])
    rank = next((i for i, d in enumerate(ids, 1) if d in mong), 0)
    return {
        "id": q["id"],
        "kind": q["kind"],
        "rank": rank,
        "mrr": (1.0 / rank) if rank else 0.0,
        "hit@1": bool(rank and rank <= 1),
        "hit@3": bool(rank and rank <= 3),
        "hit@5": bool(rank and rank <= 5),
        "recall": len(mong & set(ids)) / len(mong),
        "so_mong_doi": len(mong),
        "so_tra_ve": len(ids),
    }


def _tong_hop(cham: list[dict]) -> dict:
    xep_hang = [c for c in cham if c["kind"] != "negative"]
    am = [c for c in cham if c["kind"] == "negative"]
    n = len(xep_hang) or 1

    tong = {
        "so_ca": len(cham),
        "mrr": sum(c["mrr"] for c in xep_hang) / n,
        "hit@1": sum(c["hit@1"] for c in xep_hang) / n,
        "hit@3": sum(c["hit@3"] for c in xep_hang) / n,
        "hit@5": sum(c["hit@5"] for c in xep_hang) / n,
        "recall": sum(c["recall"] for c in xep_hang) / n,
        "negative_dat": f"{sum(c['dat'] for c in am)}/{len(am)}",
    }
    # Tách theo loại câu: MRR gộp che mất chuyện "kênh metadata ổn nhưng kênh vector tệ".
    # `kodau`/`hiem` là hai nhóm thăm dò cho GĐ1c — xem docstring queries.py.
    for kind in ("metadata", "content", "hybrid", "kodau", "hiem"):
        nhom = [c for c in xep_hang if c["kind"] == kind]
        if nhom:
            tong[f"mrr:{kind}"] = sum(c["mrr"] for c in nhom) / len(nhom)
    return tong


async def _kiem_expect() -> None:
    """
    Chốt rằng mọi document_id trong `expect` còn sống thật trong DB.

    Ca hỏng đã gặp thật (30/07/2026): một UUID gõ sai/chép nhầm thì ca đó **không đời nào đạt**,
    mà báo cáo lại hiện ra y như một cú tụt chất lượng — đi tìm bug ở tầng truy hồi là mất buổi.
    Kiểm ở đây thay vì trong `_tu_kiem` của queries.py vì chỗ đó chạy lúc import, chưa có DB.
    """
    can = sorted({d for q in QUERIES for d in q["expect"]})
    if not can:
        return
    song = {
        str(r["id"]) for r in await get_pool().fetch(
            "SELECT id FROM documents WHERE deleted_at IS NULL AND id = ANY($1::uuid[])", can
        )
    }
    thieu = [d for d in can if d not in song]
    if thieu:
        raise SystemExit(
            f"{len(thieu)}/{len(can)} document_id trong `expect` không tồn tại hoặc đã xoá:\n  "
            + "\n  ".join(thieu)
            + "\nSửa evals/queries.py — KHÔNG tốn tiền embed vì `query` không đổi."
        )


async def _chay(vectors: dict[str, list[float]], chi_tiet: bool) -> list[dict]:
    goc_embed, goc_enforce = chat.embed_query, chat.enforce
    cham: list[dict] = []

    await init_pool()
    try:
        await _kiem_expect()
        for q in QUERIES:
            # Thay embed_query bằng vector đóng băng của ĐÚNG câu này. Vá enforce vì hạn mức
            # 100 request/giờ là để chặn người dùng loạn, không phải để chặn phép đo.
            chat.embed_query = lambda _q, _v=vectors[q["id"]]: asyncio.sleep(0, result=_v)
            chat.enforce = lambda *_a, **_k: None
            try:
                res = await chat.search_documents(
                    chat.SearchBody(query=q["query"], limit=LIMIT), {"sub": "eval"}
                )
            finally:
                chat.embed_query, chat.enforce = goc_embed, goc_enforce

            ids = [s["id"] for s in res["sources"]]
            c = _do_mot_ca(q, ids)
            c["used_vector"] = res["used_vector"]
            c["relaxed"] = res["relaxed"]
            cham.append(c)

            if chi_tiet:
                if q["kind"] == "negative":
                    dau = "✓" if c["dat"] else "✗"
                    print(f"  {dau} {q['id']:<22} trả về {c['so_tra_ve']} (chờ 0)")
                else:
                    dau = "✓" if c["rank"] == 1 else ("~" if c["rank"] else "✗")
                    vt = f"hạng {c['rank']}" if c["rank"] else "TRƯỢT"
                    print(
                        f"  {dau} {q['id']:<22} {vt:<9} recall {c['recall']:.2f}"
                        f"  vector={'có' if c['used_vector'] else 'không'}"
                        + (f"  nới:{','.join(c['relaxed'])}" if c["relaxed"] else "")
                    )
    finally:
        await close_pool()
    return cham


def _in_bang(tong: dict, moc: dict | None) -> None:
    print("\n" + "=" * 66)
    print(f"{'CHỈ SỐ':<18}{'LẦN NÀY':>12}{'BASELINE':>12}{'CHÊNH':>14}")
    print("=" * 66)
    for k, v in tong.items():
        if not isinstance(v, float):
            print(f"{k:<18}{str(v):>12}{'':>12}{'':>14}")
            continue
        cu = (moc or {}).get(k)
        if isinstance(cu, float) and cu:
            delta = (v - cu) / cu * 100
            chenh = f"{delta:+.1f}%"
        else:
            chenh = "—"
        print(f"{k:<18}{v:>12.3f}{(f'{cu:.3f}' if isinstance(cu, float) else '—'):>12}{chenh:>14}")
    print("=" * 66)


async def main() -> None:
    ap = argparse.ArgumentParser(description="Đo chất lượng truy hồi (miễn phí, không gọi API).")
    ap.add_argument("--chi-tiet", action="store_true", help="In kết quả từng ca.")
    ap.add_argument("--chot-baseline", action="store_true", help="Ghi kết quả lần này thành mốc.")
    ap.add_argument(
        "--nguong", type=float, nargs="?", const=NGUONG_MAC_DINH, default=None,
        metavar="PHAN_TRAM",
        help=f"Exit 1 nếu MRR tụt quá ngần này %% so với baseline (mặc định {NGUONG_MAC_DINH}).",
    )
    args = ap.parse_args()

    vectors = _nap_vector()
    print(f"{len(QUERIES)} câu hỏi · vector đóng băng · KHÔNG gọi API\n")

    cham = await _chay(vectors, args.chi_tiet)
    tong = _tong_hop(cham)
    moc = doc_baseline()
    _in_bang(tong, moc.get("tong_hop"))

    ban_ghi = {
        "luc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "model": EMBED_MODEL,
        "tong_hop": tong,
        "tung_ca": cham,
    }
    dau_ten = ban_ghi["luc"].replace(":", "").replace("-", "")
    ghi(RESULTS_DIR / f"{dau_ten}.json", ban_ghi)
    print(f"\nNhật ký → evals/results/{dau_ten}.json")

    if args.chot_baseline:
        ghi(BASELINE_PATH, ban_ghi)
        print(f"Đã chốt baseline mới → {BASELINE_PATH}")
        return

    if args.nguong is not None and isinstance(moc.get("tong_hop", {}).get("mrr"), float):
        cu = moc["tong_hop"]["mrr"]
        if cu and (cu - tong["mrr"]) / cu * 100 > args.nguong:
            print(
                f"\nTỤT QUÁ NGƯỠNG: MRR {cu:.3f} → {tong['mrr']:.3f} "
                f"(quá {args.nguong}%). Xem --chi-tiet để biết ca nào hỏng.",
                file=sys.stderr,
            )
            sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
