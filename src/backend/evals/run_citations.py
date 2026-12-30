"""
Làn `IsSup` — chấm trích dẫn của những câu trả lời THẬT đã ghi trong `chat_answers`.

Khác hai làn kia ở đúng một điểm quyết định mọi thứ còn lại: **dữ liệu ở đây là người dùng thật, và
nó đổi mỗi ngày.** Vì thế làn này KHÔNG có baseline và KHÔNG có `--gate`. Nó báo cáo, không gác cổng
— cùng lý do README đã ghi cho `evals.run`: một cổng CI đỏ vì precision tụt 0.82 → 0.81 sẽ bị bỏ qua
sau hai tuần, rồi kéo cả bộ test mất uy tín.

Chỉ chấm được lượt có `context_chunks` (migration 044). Lượt cũ hơn thì không dựng lại được thứ model
đã ĐỌC, và chấm một trích dẫn dựa trên chunk HÔM NAY là nói dối về quá khứ — xem khối 🚨 ở
`app/routes/chat.py::_dung_lai_nguon`.

TỐN QUOTA: mỗi lượt là một lệnh gọi judge. `--gioi-han` mặc định 30 là chốt chặn, không phải gợi ý.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import datetime, timezone
from typing import Any, Mapping, Optional

import httpx

from app import answering
from app.db import close_pool, get_pool, init_pool
from app.routes import chat

from .citations import dung_ca_tu_luot, gop_tong_hop, load_citation_fixtures, tong_hop_citation
from .judge import (
    JudgeConfig,
    JudgeConfigError,
    JudgeInfraError,
    citation_judge_fingerprint,
    judge_citations,
)
from .store import CITATION_RESULTS_DIR, DatasetError, ghi

# ≥6/7 và không được trượt fixture critical. Cùng hình dạng cổng 9/10 của `run_generation`: một dụng
# cụ đo chưa tự chứng minh được thì không được phép đo cái gì cả.
# 4/7 fixture là critical, nên biên độ khoan dung thật sự chỉ nằm ở ba ca còn lại.
NGUONG_HIEU_CHUAN = 6


_LUOT_SQL = """
SELECT id, conversation_id, created_at, query, query_rewritten, answer,
       source_ids, context_ids, context_chunks, cite_map, citations, dropped
FROM chat_answers
WHERE mode = 'generate'
  AND answer IS NOT NULL
  AND context_chunks IS NOT NULL
  AND coalesce(array_length(citations, 1), 0) > 0
  AND ($1::timestamptz IS NULL OR created_at >= $1)
  AND ($2::timestamptz IS NULL OR created_at < $2)
  AND ($3::uuid IS NULL OR conversation_id = $3)
  AND ($4::uuid IS NULL OR id = $4)
ORDER BY created_at DESC
LIMIT $5
"""

# Lịch sử VĂN BẢN của hội thoại tính tới trước lượt đang chấm. Cần cho luật tầng danh tính: một
# `[^n]` trỏ nguồn không còn nội dung chỉ hợp lệ khi nó NHẮC LẠI ý đã nêu ở đây.
_LICH_SU_SQL = """
SELECT query, answer
FROM chat_answers
WHERE conversation_id = $1 AND created_at < $2 AND answer IS NOT NULL
ORDER BY created_at
"""


def _ngay(raw: Optional[str]) -> Optional[datetime]:
    if not raw:
        return None
    try:
        return datetime.strptime(raw, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise DatasetError(f"Ngày phải theo dạng YYYY-MM-DD, nhận {raw!r}") from exc


async def _lich_su(conn, row: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Các lượt trước của cùng hội thoại, cắt đúng như production đã cắt.

    🚨 `giu_marker=True`: khác đường production (ở đó cờ này chỉ bật khi lượt có bản đồ số bền).
    Có chủ ý — judge cần thấy lượt trước đã gán `[^n]` cho ý nào để phán được "claim này có phải
    nhắc lại không". Đây là dữ liệu cho GIÁM KHẢO, không phải mô phỏng lại lời nhắc.
    """
    if row["conversation_id"] is None:
        return []
    rows = await conn.fetch(_LICH_SU_SQL, row["conversation_id"], row["created_at"])
    tho: list[dict[str, Any]] = []
    for r in rows:
        tho.append({"role": "user", "content": r["query"]})
        tho.append({"role": "model", "content": r["answer"]})
    return answering._cat_lich_su(tho, giu_marker=True)


async def _dung_case(conn, row: Mapping[str, Any]) -> dict[str, Any]:
    """Một dòng `chat_answers` → case chấm được, dùng lại đường dựng nguồn của production."""
    context_ids = [str(x) for x in (row["context_ids"] or [])]
    cite_map = chat._json_cot(row["cite_map"]) or {}
    chunks = chat._json_cot(row["context_chunks"]) or {}
    # Hợp của hai tập: tài liệu model ĐỌC (`context_ids`) và tài liệu chỉ còn THẺ DANH TÍNH (có số
    # trong `cite_map` mà không có mặt ở `context_ids`). Bỏ tập thứ hai là bỏ đúng thứ đợt này đi soi.
    ids = context_ids + [d for d in cite_map if d not in set(context_ids)]
    nguon = await chat._dung_lai_nguon(conn, ids, context_ids, chunks, cite_map)
    return dung_ca_tu_luot(row, nguon, await _lich_su(conn, row))


async def _chay_hieu_chuan(
    fixtures: list[Mapping[str, Any]], *, config: JudgeConfig, client: httpx.AsyncClient,
    chi_tiet: bool,
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for fx in fixtures:
        judgment = await judge_citations(fx, fx["candidate_answer"], config, client=client)
        thuc_te = [c["status"] for c in judgment["citation_checks"]]
        loi_thuc_te = sorted(judgment["hard_errors"])
        loi_mong = sorted(fx["expected_error_types"])
        # So KHỚP HẲN cả chuỗi trạng thái lẫn tập lỗi, khác cổng của `run_generation` (ở đó
        # `expected_error_types` chỉ là tập tối thiểu). Ở đây fixture nhỏ và được viết để kiểm đúng
        # MỘT ranh giới mỗi ca, nên "gần đúng" không có nghĩa gì: lẫn wrong_target với unsupported là
        # hỏng đúng thứ đang đo.
        dat = thuc_te == list(fx["expected_statuses"]) and loi_thuc_te == loi_mong
        rows.append({
            "id": fx["id"], "critical": fx["critical"], "passed": dat,
            "expected_statuses": list(fx["expected_statuses"]), "actual_statuses": thuc_te,
            "expected_error_types": loi_mong, "actual_error_types": loi_thuc_te,
            "summary": judgment.get("summary"),
        })
        if chi_tiet:
            dau = "✓" if dat else "✗"
            print(f"  {dau} {fx['id']}: {thuc_te} {loi_thuc_te}")
    dat_so = sum(r["passed"] for r in rows)
    critical_hong = [r["id"] for r in rows if r["critical"] and not r["passed"]]
    return {
        "fixtures": rows,
        "passed": dat_so,
        "total": len(rows),
        "critical_failed": critical_hong,
        "ok": dat_so >= NGUONG_HIEU_CHUAN and not critical_hong,
    }


async def _chay_luot(
    conn, rows, *, config: JudgeConfig, client: httpx.AsyncClient, chi_tiet: bool
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    ket: list[dict[str, Any]] = []
    loi_ha_tang: list[dict[str, Any]] = []
    for row in rows:
        case = await _dung_case(conn, row)
        try:
            judgment = await judge_citations(case, row["answer"], config, client=client)
        except JudgeInfraError as exc:
            # KHÔNG tính thành precision 0: một lượt judge hỏng là hạ tầng hỏng, không phải trích dẫn
            # sai. Trộn hai thứ là làm bẩn đúng con số đang đi đo.
            loi_ha_tang.append({"luot_id": case["luot_id"], "detail": str(exc),
                                "attempts": exc.attempts, "status_code": exc.status_code})
            if chi_tiet:
                print(f"  ! {case['luot_id']}: judge hỏng — {exc}")
            continue
        tong_hop = tong_hop_citation(judgment["citation_checks"], case["contexts"])
        ket.append({
            "luot_id": case["luot_id"],
            "created_at": case["created_at"],
            "query": case["query"],
            "so_nguon": len(case["contexts"]),
            "so_nguon_danh_tinh": sum(1 for c in case["contexts"] if c["tier"] == "danh_tinh"),
            "citation": tong_hop,
            "hard_errors": judgment["hard_errors"],
            "checks": judgment["citation_checks"],
            "summary": judgment.get("summary"),
        })
        if chi_tiet:
            p = tong_hop["precision"]
            print(f"  · {case['luot_id'][:8]} {case['query'][:44]!r} "
                  f"precision={'—' if p is None else f'{p:.2f}'} {tong_hop['by_status']}")
    return ket, loi_ha_tang


def _in_tong(record: Mapping[str, Any]) -> None:
    tong = record["citation"]
    p = tong["precision"]
    print()
    print(f"Lượt chấm: {record['luot_count']} · trích dẫn: {tong['count']} "
          f"· hạ tầng hỏng: {len(record['infra_errors'])}")
    print(f"citation_precision: {'không áp dụng' if p is None else f'{p:.3f}'} "
          f"· {tong['by_status']} · ambiguous {tong['ambiguous']}")
    carry = tong["carry"]
    if carry and carry["count"]:
        cp = carry["precision"]
        print(f"  tầng danh tính: {carry['count']} trích dẫn · "
              f"precision {'—' if cp is None else f'{cp:.3f}'} · {carry['by_status']}")
    else:
        print("  tầng danh tính: chưa có trích dẫn nào trỏ tới (chưa đo được)")


async def main() -> int:
    parser = argparse.ArgumentParser(description="Chấm IsSup cho câu trả lời thật trong chat_answers.")
    parser.add_argument("--tu", metavar="YYYY-MM-DD", help="Chỉ lượt từ ngày này (UTC).")
    parser.add_argument("--den", metavar="YYYY-MM-DD", help="Chỉ lượt TRƯỚC ngày này (UTC).")
    parser.add_argument("--hoi-thoai", metavar="UUID", help="Chỉ một hội thoại.")
    parser.add_argument("--luot", metavar="UUID", help="Chỉ một lượt (smoke test).")
    parser.add_argument("--gioi-han", type=int, default=30, help="Trần số lượt mỗi lần chạy (mặc định 30).")
    parser.add_argument("--calibrate-only", action="store_true", help="Chỉ kiểm judge bằng 5 fixture.")
    parser.add_argument("--chi-tiet", action="store_true", help="In từng lượt / từng fixture.")
    args = parser.parse_args()

    if args.gioi_han < 1:
        print("--gioi-han phải ≥ 1", file=sys.stderr)
        return 2

    try:
        config = JudgeConfig.from_env()
        _, fixtures = load_citation_fixtures()
        tu, den = _ngay(args.tu), _ngay(args.den)
    except (JudgeConfigError, DatasetError) as exc:
        print(f"Lỗi cấu hình: {exc}", file=sys.stderr)
        return 2

    timeout = httpx.Timeout(config.timeout_seconds)
    async with httpx.AsyncClient(timeout=timeout) as client:
        try:
            print(f"Hiệu chuẩn judge hẹp ({len(fixtures)} fixture)…")
            hieu_chuan = await _chay_hieu_chuan(
                fixtures, config=config, client=client, chi_tiet=args.chi_tiet
            )
        except JudgeInfraError as exc:
            print(f"Hiệu chuẩn không chạy được: {exc}", file=sys.stderr)
            return 2
        print(f"  {hieu_chuan['passed']}/{hieu_chuan['total']}"
              + (f" · trượt critical: {hieu_chuan['critical_failed']}" if hieu_chuan["critical_failed"] else ""))
        if not hieu_chuan["ok"]:
            print("Judge chưa đạt hiệu chuẩn ⇒ KHÔNG chấm dữ liệu thật.", file=sys.stderr)
            return 2
        if args.calibrate_only:
            return 0

        await init_pool()
        try:
            async with get_pool().acquire() as conn:
                rows = await conn.fetch(
                    _LUOT_SQL, tu, den, args.hoi_thoai, args.luot, args.gioi_han
                )
                if not rows:
                    print("Không có lượt nào chấm được (cần mode=generate + context_chunks + citations).")
                    return 0
                print(f"Chấm {len(rows)} lượt…")
                ket, loi_ha_tang = await _chay_luot(
                    conn, rows, config=config, client=client, chi_tiet=args.chi_tiet
                )
        finally:
            await close_pool()

    record = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "judge_config": citation_judge_fingerprint(config),
        "calibration": hieu_chuan,
        "filters": {"tu": args.tu, "den": args.den, "hoi_thoai": args.hoi_thoai,
                    "luot": args.luot, "gioi_han": args.gioi_han},
        "luot_count": len(ket),
        "citation": gop_tong_hop(item["citation"] for item in ket),
        "luot": ket,
        "infra_errors": loi_ha_tang,
    }
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    duong = CITATION_RESULTS_DIR / f"{stamp}.json"
    ghi(duong, record)
    _in_tong(record)
    print(f"Báo cáo: {duong}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
