"""
Đo PHÂN BỐ ĐIỂM tương đồng để chọn ngưỡng cho cổng liên quan (`answering.gan_cite_index`).

    docker compose exec backend python -m evals.scores            # miễn phí, tất định
    docker compose exec backend python -m evals.scores --tham-do  # TỐN TIỀN (~6 lượt embed)

Vì sao phải có script này trước khi viết cổng: một ngưỡng cứng toàn cục chỉ dùng được khi tín hiệu
TÁCH ĐƯỢC nguồn liên quan khỏi nguồn vô can. Chọn đại một con số rồi ship thì lúc nó cắt oan sẽ
không ai biết vì sao — và cắt oan NGUY HIỂM HƠN để lỏng: để lỏng thì bot trích dẫn thừa (hiện
trạng hôm nay), còn cắt oan thì mất hẳn một câu trả lời vốn đúng.

Hai nhóm được chấm, khoá theo `expect` của `queries.py`:
  · ĐÚNG — document_id nằm trong `expect` ⇒ tài liệu này THẬT SỰ trả lời được câu hỏi.
  · SAI  — được trả về nhưng ∉ `expect`.

⚠ Nhãn SAI là nhãn YẾU và cố ý KHẮT KHE: `expect` soạn theo nghĩa "tài liệu nào trả lời được câu
  này", nên nhóm SAI ở đây gồm toàn đề CÙNG CHỦ ĐỀ, cùng môn, chỉ là không trả lời được đúng câu
  đang hỏi. Đó là nhóm âm KHÓ NHẤT có thể có. Ngưỡng tách được nhóm này thì chắc chắn tách được ca
  dễ ("hỏi Bayes trong kho toàn đề giải tích"). Ngược lại KHÔNG suy ra được — nên có `--tham-do`.

Đo ở `limit = CHAT_DOCS` (6) chứ không phải `LIMIT = 10` của `evals/run.py`: cổng nằm trên đường
`POST /api/chat`, và đó là số nguồn đường đó thật sự nhìn thấy. Đo trên một tập khác tập sẽ dùng
là tự lừa mình.

Hai luật ngưỡng được đo SONG SONG vì chúng hỏng theo hai kiểu khác nhau:
  · sàn tuyệt đối   `score < SAN`               — bắt được ca kho KHÔNG có gì liên quan (kể cả top-1)
  · biên tương đối  `score < top_score - BIEN`  — bắt được cái đuôi, bền hơn khi corpus đổi
"""

import argparse
import asyncio
import statistics

from app.db import close_pool, init_pool
from app.routes import chat

from .queries import QUERIES
from .run import _nap_vector

# Ngưỡng ứng viên. Dải rộng có chủ ý — thà thấy rõ chỗ nào bắt đầu cắt oan còn hơn dò quanh một
# con số đã trót tin.
SAN_UNG_VIEN = [0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85]
BIEN_UNG_VIEN = [0.03, 0.05, 0.08, 0.10, 0.15, 0.20]

# Câu thăm dò cho `--tham-do`: chủ đề CHẮC CHẮN không có trong kho (kho chỉ có đề thi toán của HUS).
# Đây là ca mà cổng sinh ra để chặn, nhưng `queries.py` không có ca nào như vậy đi qua kênh vector
# (kind `negative` ở đó là câu THUẦN metadata nên tắt hẳn vector, trả rỗng từ SQL).
CAU_THAM_DO = [
    "định lý Bayes là gì",                          # đã chứng kiến thật: trả 6 nguồn, model trích [^2..5]
    "cách nấu phở bò ngon",
    "quang hợp ở thực vật C4 diễn ra như thế nào",
    "hợp đồng lao động có thời hạn tối đa bao lâu",
    "cây đỏ đen tự cân bằng bằng cách nào",
    "triều đại nhà Trần chống quân Nguyên Mông năm nào",
]


def _pct(xs: list[float], p: float) -> float:
    """Phân vị theo nội suy tuyến tính. Tự viết thay vì `statistics.quantiles` vì hàm đó cần n ≥ 2
    và chia theo rổ cố định — ở đây nhóm có thể chỉ vài phần tử."""
    if not xs:
        return float("nan")
    s = sorted(xs)
    if len(s) == 1:
        return s[0]
    i = p * (len(s) - 1)
    lo, hi = int(i), min(int(i) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (i - lo)


def _bang_phan_vi(ten: str, xs: list[float]) -> str:
    if not xs:
        return f"{ten:<8}{'(rỗng)':>10}"
    return (f"{ten:<8}{len(xs):>6}"
            + "".join(f"{_pct(xs, p):>10.3f}" for p in (0.0, 0.10, 0.25, 0.50, 0.75, 0.90, 1.0)))


def _histogram(dung: list[float], sai: list[float]) -> None:
    """Cột thô theo rổ 0.05. Nhìn CHỖ CHỒNG NHAU quan trọng hơn nhìn con số tổng hợp: hai phân bố
    tách rời thì mọi ngưỡng ở giữa đều được, chồng nhau thì không ngưỡng nào cứu được."""
    print(f"\n{'rổ':<14}{'ĐÚNG':<26}{'SAI'}")
    lo = min([*dung, *sai], default=0.0)
    b = max(0, int(lo / 0.05))
    for i in range(b, 20):
        c, t = i * 0.05, (i + 1) * 0.05
        nd = sum(1 for x in dung if c <= x < t)
        ns = sum(1 for x in sai if c <= x < t)
        if not nd and not ns:
            continue
        print(f"{c:.2f}–{t:.2f}   {'█' * nd + ' ' * (25 - min(nd, 25)):<26}{'█' * ns}")


async def _thu_thap(vectors: dict[str, list[float]]) -> tuple[list[dict], list[dict]]:
    """Chạy toàn bộ QUERIES qua đường truy hồi THẬT. Trả (nguồn có điểm, ca có kênh vector)."""
    goc_embed, goc_enforce = chat.embed_query, chat.enforce
    nguon: list[dict] = []
    ca: list[dict] = []

    await init_pool()
    try:
        for q in QUERIES:
            chat.embed_query = lambda _q, _v=vectors[q["id"]]: asyncio.sleep(0, result=_v)
            chat.enforce = lambda *_a, **_k: None
            try:
                res = await chat.search_documents(
                    chat.SearchBody(query=q["query"], limit=chat.CHAT_DOCS), {"sub": "eval-scores"}
                )
            finally:
                chat.embed_query, chat.enforce = goc_embed, goc_enforce

            co_diem = [s for s in res["sources"] if s["score"] is not None]
            if not co_diem:
                continue
            dinh = max(s["score"] for s in co_diem)
            ca.append({"id": q["id"], "kind": q["kind"], "dinh": dinh, "so_nguon": len(co_diem)})
            mong = set(q["expect"])
            for s in co_diem:
                nguon.append({
                    "ca": q["id"], "kind": q["kind"], "score": s["score"],
                    "dung": s["id"] in mong, "dinh": dinh,
                })
    finally:
        await close_pool()
    return nguon, ca


async def _tham_do() -> None:
    """Embed THẬT vài câu ngoài miền rồi in điểm cao nhất kho trả về. ~6 lượt gọi API."""
    print("\n" + "=" * 74)
    print("THĂM DÒ — câu ngoài miền, kho KHÔNG có gì trả lời được (GỌI API THẬT)")
    print("=" * 74)
    await init_pool()
    goc_enforce = chat.enforce
    chat.enforce = lambda *_a, **_k: None
    try:
        for cau in CAU_THAM_DO:
            try:
                res = await chat.retrieve(cau, chat.CHAT_DOCS)
            except Exception as e:
                print(f"  ! {cau!r}: {type(e).__name__}: {e}")
                continue
            diem = [s["score"] for s in res["sources"] if s["score"] is not None]
            if not diem:
                print(f"  {cau!r:<52} không nguồn nào có điểm "
                      f"(vector={'có' if res['used_vector'] else 'KHÔNG'})")
                continue
            print(f"  {cau!r:<52} đỉnh {max(diem):.3f}  "
                  f"[{', '.join(f'{d:.3f}' for d in diem)}]")
    finally:
        chat.enforce = goc_enforce
        await close_pool()


def _bao_cao(nguon: list[dict], ca: list[dict]) -> None:
    dung = [n["score"] for n in nguon if n["dung"]]
    sai = [n["score"] for n in nguon if not n["dung"]]

    print(f"\n{len(ca)} ca có kênh vector · {len(nguon)} nguồn có điểm "
          f"({len(dung)} đúng / {len(sai)} sai)")

    print("\n" + "=" * 74)
    print(f"{'NHÓM':<8}{'N':>6}{'min':>10}{'p10':>10}{'p25':>10}{'p50':>10}{'p75':>10}{'p90':>10}{'max':>10}")
    print("=" * 74)
    print(_bang_phan_vi("ĐÚNG", dung))
    print(_bang_phan_vi("SAI", sai))
    print("=" * 74)

    _histogram(dung, sai)

    # ── Sàn tuyệt đối ────────────────────────────────────────────────────────────────────────────
    # "ca mất sạch nguồn đúng" là con số đáng sợ nhất trong bảng: cắt bớt một nguồn đúng trong khi
    # còn nguồn đúng khác thì vô hại, còn cắt hết thì câu trả lời mất hẳn phần 📚.
    print("\n" + "=" * 74)
    print("SÀN TUYỆT ĐỐI — score < SAN thì không được cấp số trích dẫn")
    print("=" * 74)
    print(f"{'SAN':>6}{'đúng bị cắt':>16}{'sai bị chặn':>16}{'ca mất sạch nguồn đúng':>26}")
    ca_co_dung = {n["ca"] for n in nguon if n["dung"]}
    for san in SAN_UNG_VIEN:
        cat = sum(1 for n in nguon if n["dung"] and n["score"] < san)
        chan = sum(1 for n in nguon if not n["dung"] and n["score"] < san)
        con = {n["ca"] for n in nguon if n["dung"] and n["score"] >= san}
        print(f"{san:>6.2f}{f'{cat}/{len(dung)}':>16}{f'{chan}/{len(sai)}':>16}"
              f"{f'{len(ca_co_dung - con)}/{len(ca_co_dung)}':>26}")

    # ── Biên tương đối ───────────────────────────────────────────────────────────────────────────
    print("\n" + "=" * 74)
    print("BIÊN TƯƠNG ĐỐI — score < (điểm cao nhất của ca đó) - BIEN")
    print("=" * 74)
    print(f"{'BIEN':>6}{'đúng bị cắt':>16}{'sai bị chặn':>16}{'ca mất sạch nguồn đúng':>26}")
    for bien in BIEN_UNG_VIEN:
        cat = sum(1 for n in nguon if n["dung"] and n["score"] < n["dinh"] - bien)
        chan = sum(1 for n in nguon if not n["dung"] and n["score"] < n["dinh"] - bien)
        con = {n["ca"] for n in nguon if n["dung"] and n["score"] >= n["dinh"] - bien}
        print(f"{bien:>6.2f}{f'{cat}/{len(dung)}':>16}{f'{chan}/{len(sai)}':>16}"
              f"{f'{len(ca_co_dung - con)}/{len(ca_co_dung)}':>26}")

    # ── Luật KẾT HỢP — cái thật sự được ship ─────────────────────────────────────────────────────
    # Hai luật bắt hai kiểu hỏng khác nhau và KHÔNG thay thế nhau được:
    #   · sàn  bắt ca "cả câu hỏi không có gì trong kho" — lúc đó điểm ĐỈNH cũng thấp, nên biên
    #     tương đối mù hoàn toàn (đo 31/07: 6 câu ngoài miền đều có 6 nguồn nằm gọn trong ±0.02).
    #   · biên bắt cái đuôi của một câu hỏi VỐN trúng — lúc đó sàn mù, vì cả đuôi vẫn trên sàn.
    print("\n" + "=" * 74)
    print("KẾT HỢP — bị chặn khi (score < SAN) HOẶC (score < đỉnh - BIEN)")
    print("=" * 74)
    print(f"{'SAN':>6}{'BIEN':>7}{'đúng bị cắt':>16}{'sai bị chặn':>16}{'ca mất sạch nguồn đúng':>26}")
    for san in (0.60, 0.65):
        for bien in (0.08, 0.10, 0.15):
            def _chan(n, _s=san, _b=bien):
                return n["score"] < _s or n["score"] < n["dinh"] - _b
            cat = sum(1 for n in nguon if n["dung"] and _chan(n))
            chan = sum(1 for n in nguon if not n["dung"] and _chan(n))
            con = {n["ca"] for n in nguon if n["dung"] and not _chan(n)}
            print(f"{san:>6.2f}{bien:>7.2f}{f'{cat}/{len(dung)}':>16}{f'{chan}/{len(sai)}':>16}"
                  f"{f'{len(ca_co_dung - con)}/{len(ca_co_dung)}':>26}")

    if dung:
        print(f"\nNguồn ĐÚNG thấp nhất: {min(dung):.3f} "
              f"(ca {min((n for n in nguon if n['dung']), key=lambda n: n['score'])['ca']}) "
              "— sàn phải nằm DƯỚI mức này thì mới không cắt oan.")


async def main() -> None:
    ap = argparse.ArgumentParser(description="Đo phân bố điểm để chọn ngưỡng cổng liên quan.")
    ap.add_argument("--tham-do", action="store_true",
                    help="Embed THẬT vài câu ngoài miền (TỐN TIỀN) để xem điểm khi kho không có gì.")
    args = ap.parse_args()

    vectors = _nap_vector()
    print(f"{len(QUERIES)} câu hỏi · limit={chat.CHAT_DOCS} (bằng đường /api/chat) · vector đóng băng")

    nguon, ca = await _thu_thap(vectors)
    _bao_cao(nguon, ca)

    if args.tham_do:
        await _tham_do()


if __name__ == "__main__":
    asyncio.run(main())
