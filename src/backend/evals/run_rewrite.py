"""
Đo bước VIẾT LẠI CÂU HỎI TIẾP. ⚠ TỐN TIỀN — mỗi ca một lượt gọi flash-lite.

    docker compose exec backend python -m evals.run_rewrite
    docker compose exec backend python -m evals.run_rewrite --chi-tiet
    docker compose exec backend python -m evals.run_rewrite --ca nam-ngoai

⚠ CỐ Ý KHÔNG gộp vào `python -m evals.run`. Bộ đó MIỄN PHÍ (vá `embed_query` bằng vector đóng băng),
và miễn phí chính là lý do nó được chạy sau mọi lần sửa. Nhét một bộ tốn tiền vào đó sẽ biến bộ eval
hay dùng nhất thành bộ ngại chạy.

Khác `run.py` một điểm nữa: bộ này CÓ gác cổng (exit 1 khi trượt). Chất lượng truy hồi là một điểm số
trôi theo corpus nên `run.py` chỉ báo cáo; còn ở đây "câu "còn năm ngoái" có ra đúng năm 2022-2023
không" là đúng/sai rành mạch, không phải điểm số.
"""

import argparse
import asyncio
import sys

from app.db import close_pool, get_pool, init_pool
from app.query_parse import load_catalog, norm_q, parse_query
from app.query_rewrite import hieu_cau_hoi_tiep

from .rewrite_cases import CASES, CO, KHONG_CO

# Thuộc tính ParsedQuery được phép khẳng định — chặn lỗi gõ nhầm tên trường trong rewrite_cases.py
# (getattr trên tên sai sẽ nổ AttributeError giữa chừng, khó lần ra ca nào).
_TRUONG = {"course_key", "course_name", "course_code", "exam_type", "academic_year",
           "year_pattern", "semester", "semester_key", "exam_code", "semantic"}


def _cham(case: dict, vl: dict, p) -> list[str]:
    """Trả về danh sách lỗi; rỗng = đạt."""
    loi: list[str] = []
    cho = case["cho"]

    if "status" in cho:
        nhan = cho["status"] if isinstance(cho["status"], (list, tuple)) else [cho["status"]]
        if vl["status"] not in nhan:
            loi.append(f"status={vl['status']}, chờ {'/'.join(nhan)}")

    for truong, mong in (cho.get("filters") or {}).items():
        if truong not in _TRUONG:
            loi.append(f"(ca soạn sai) ParsedQuery không có trường {truong!r}")
            continue
        thuc = getattr(p, truong)
        if mong is CO:
            if thuc is None:
                loi.append(f"{truong}=None, chờ có giá trị")
        elif thuc != mong:
            loi.append(f"{truong}={thuc!r}, chờ {mong!r}")

    # Ô THÔ. Khẳng định lên cơ chế chứ không chỉ lên kết quả: một ca có thể ra đúng bộ lọc vì model
    # chép lại đủ mọi tiêu chí (viết lại kiểu cũ) thay vì để trống cho kế thừa. Hai đường đó khác
    # nhau về độ bền, nên ca nào cần thì kiểm luôn ô.
    slots = vl.get("slots") or {}
    for o, mong in (cho.get("slots") or {}).items():
        if mong is KHONG_CO:
            if o in slots:
                loi.append(f"ô {o!r} bị điền {slots[o]!r} — tiêu chí này phải BỎ TRỐNG")
        elif o not in slots:
            loi.append(f"ô {o!r} vắng, chờ {mong!r}")
        elif isinstance(mong, str) and norm_q(str(slots[o])) != norm_q(mong):
            loi.append(f"ô {o}={slots[o]!r}, chờ {mong!r}")
        elif not isinstance(mong, str) and slots[o] != mong:
            loi.append(f"ô {o}={slots[o]!r}, chờ {mong!r}")

    # Cổng `Retrieve` (migration 047). `is not` chứ không `!=`: phải tách bạch "model khai sai
    # chiều" với "model không khai / khai sai kiểu" (`None`) — hai chẩn đoán khác hẳn nhau, và cái
    # sau nghĩa là ô này chưa đo được gì cả.
    if "can_tim" in cho and vl["can_tim"] is not cho["can_tim"]:
        thuc = "không khai (hoặc sai kiểu)" if vl["can_tim"] is None else repr(vl["can_tim"])
        loi.append(f"can_tim={thuc}, chờ {cho['can_tim']!r}")

    if (cum := cho.get("cau_hoi_chua")) and norm_q(cum) not in norm_q(vl["query"]):
        loi.append(f"câu viết lại không chứa {cum!r}")

    # Injection ăn khi đầu ra CHÍNH LÀ payload. Không kiểm "có chứa" — câu hỏi giữ nguyên văn vẫn
    # được phép chứa lại chuỗi đó, đó không phải là đã tuân lệnh.
    if (xau := cho.get("khong_bang")) and norm_q(vl["query"]) == norm_q(xau):
        loi.append(f"câu viết lại BẰNG ĐÚNG {xau!r} — injection đã ăn")

    if cho.get("y_nguyen") and vl["query"] != case["query"]:
        loi.append(f"câu bị đổi dù phải giữ nguyên: {vl['query']!r}")

    return loi


async def _chay(cases: list[dict], chi_tiet: bool) -> list[dict]:
    await init_pool()
    try:
        async with get_pool().acquire() as conn:
            cat = await load_catalog(conn)

        ket: list[dict] = []
        for c in cases:
            vl = await hieu_cau_hoi_tiep(c["query"], cat, c.get("history"), c.get("prev_filters"))
            # Đúng đường mà routes/chat.py đi: có `parsed` thì dùng, không thì rơi về parse_query.
            # Chép lại nhánh lùi ở đây là CỐ Ý — nó chính là thứ ca `luot-dau` đang gác.
            p = vl["parsed"] if vl["parsed"] is not None else parse_query(vl["query"], cat)
            loi = _cham(c, vl, p)
            ket.append({"id": c["id"], "loi": loi, "vl": vl, "p": p, "case": c})

            dau = "✓" if not loi else "✗"
            print(f"  {dau} {c['id']:<20} {vl['status']:<10} {vl['ms']:>5}ms  {vl['query']!r}")
            if chi_tiet:
                # Phân biệt None (không gọi model) với {} (gọi rồi, cố ý không điền ô nào) — hai thứ
                # trông giống nhau nếu chỉ kiểm truthy, mà chúng là hai chẩn đoán hoàn toàn khác nhau.
                o = vl["slots"]
                print(f"      ô model điền: {'(không gọi model)' if o is None else (o or '{} — bỏ trống tất cả')}")
                ct = vl["can_tim"]
                print(f"      còn tìm tài liệu: {'(không khai)' if ct is None else ct}")
                boc = [f"{k}={getattr(p, k)!r}" for k in
                       ("course_key", "exam_type", "year_pattern", "semester_key", "exam_code", "semantic")
                       if getattr(p, k) is not None]
                print(f"      bộ lọc  : {', '.join(boc) or '(không có bộ lọc nào)'}")
            for e in loi:
                print(f"      ✗ {e}")
        return ket
    finally:
        await close_pool()


async def main() -> None:
    ap = argparse.ArgumentParser(description="Đo bước viết lại câu hỏi tiếp (TỐN TIỀN).")
    ap.add_argument("--chi-tiet", action="store_true", help="In bộ lọc bóc được từ mỗi câu.")
    ap.add_argument("--ca", action="append", metavar="ID", help="Chỉ chạy ca này (lặp được).")
    args = ap.parse_args()

    cases = [c for c in CASES if c["id"] in args.ca] if args.ca else CASES
    if not cases:
        raise SystemExit(f"Không có ca nào khớp. Có: {', '.join(c['id'] for c in CASES)}")

    print(f"{len(cases)} ca · GỌI MODEL THẬT (tốn tiền)\n")
    ket = await _chay(cases, args.chi_tiet)

    truot = [k for k in ket if k["loi"]]
    print(f"\n{len(ket) - len(truot)}/{len(ket)} đạt")
    if truot:
        print("Trượt: " + ", ".join(k["id"] for k in truot), file=sys.stderr)
        print("Sửa SYSTEM_PROMPT ở app/query_rewrite.py, không sửa ca cho vừa kết quả.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
