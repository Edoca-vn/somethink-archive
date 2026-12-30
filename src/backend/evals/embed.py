"""
Đóng băng vector câu hỏi cho bộ đo — BƯỚC DUY NHẤT TỐN TIỀN của làn eval.

    docker compose exec backend python -m evals.embed            # chỉ embed câu còn thiếu
    docker compose exec backend python -m evals.embed --all      # embed lại TẤT CẢ

Vì sao đóng băng: `evals/run.py` chỉ cần một vector cho mỗi câu hỏi, mà vector đó không đổi
trừ khi đổi mô hình embedding. Lưu lại một lần rồi dùng mãi ⇒ đo chất lượng truy hồi trở thành
việc MIỄN PHÍ và TẤT ĐỊNH, chạy bao nhiêu lần cũng được, so được chéo giữa các máy. Đó là điều
kiện để eval bám sát vòng phát triển thay vì thành nghi lễ nửa năm một lần.

Chỉ embed lại khi: đổi EMBED_MODEL/EMBED_DIM, hoặc sửa chữ trong `query` của một ca (sửa
`expect` thì KHÔNG cần). `run.py` tự phát hiện lệch và bắt chạy lại.

Số làm tròn 6 chữ số thập phân để file đỡ phình — sai số đó nằm dưới mức ảnh hưởng thứ hạng
(khoảng cách cosine giữa các chunk khác nhau ở hàng phần trăm, xem RAG.md §10.11).
"""

import argparse
import asyncio
import json
from datetime import datetime, timezone

from app.embedding import EMBED_DIM, EMBED_MODEL, embed_query

from .queries import QUERIES
from .store import VECTORS_PATH, doc_vectors

LAM_TRON = 6


async def main() -> None:
    ap = argparse.ArgumentParser(description="Đóng băng vector câu hỏi cho evals (TỐN TIỀN API).")
    ap.add_argument("--all", action="store_true", help="Embed lại tất cả, kể cả câu đã có vector.")
    args = ap.parse_args()

    cu = doc_vectors()
    cu_vecs = cu.get("vectors", {}) if cu.get("model") == EMBED_MODEL else {}
    if cu and not cu_vecs:
        print(f"Mô hình đã đổi ({cu.get('model')} → {EMBED_MODEL}) — embed lại toàn bộ.")

    can_lam = [
        q for q in QUERIES
        if args.all or cu_vecs.get(q["id"], {}).get("query") != q["query"]
    ]
    print(f"{len(QUERIES)} câu trong bộ đo, cần gọi API cho {len(can_lam)}.")
    if not can_lam:
        print("Không có gì phải làm.")
        return

    moi = dict(cu_vecs)
    for i, q in enumerate(can_lam, 1):
        print(f"  [{i}/{len(can_lam)}] {q['id']}")
        vec = await embed_query(q["query"])
        if vec is None:
            raise SystemExit("embed_query trả None — thiếu GEMINI_API_KEY?")
        if len(vec) != EMBED_DIM:
            raise SystemExit(f"chiều vector {len(vec)} lệch EMBED_DIM={EMBED_DIM}")
        moi[q["id"]] = {"query": q["query"], "vec": [round(x, LAM_TRON) for x in vec]}

    # Bỏ vector của những ca đã xoá khỏi bộ đo, tránh file phình theo thời gian.
    con_dung = {q["id"] for q in QUERIES}
    moi = {k: v for k, v in moi.items() if k in con_dung}

    VECTORS_PATH.write_text(
        json.dumps(
            {
                "model": EMBED_MODEL,
                "dim": EMBED_DIM,
                "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "vectors": moi,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(f"\nĐã ghi {len(moi)} vector → {VECTORS_PATH}")
    print("Nhớ commit file này: nó là thứ khiến evals/run.py chạy miễn phí và tất định.")


if __name__ == "__main__":
    asyncio.run(main())
