"""Chạy eval tầng sinh bằng frozen context + Gemini LLM-judge.

Lệnh này gọi API thật cho cả generator và judge, cùng dùng quota Gemini. Nó cố ý tách khỏi
``evals.run`` — làn retrieval vẫn phải miễn phí và tất định.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import importlib.metadata
import sys
from datetime import datetime, timezone
from typing import Any, Mapping, Optional

import httpx

from app import answering

from .generation import (
    BaselineError,
    DatasetError,
    SCHEMA_VERSION,
    aggregate_results,
    citation_occurrences,
    collect_generation,
    compare_with_baseline,
    dataset_descriptor,
    deterministic_checks,
    load_calibration_fixtures,
    load_generation_cases,
    merge_confirmation_attempts,
    quality_error_types,
)
from .judge import (
    JudgeConfig,
    JudgeConfigError,
    JudgeInfraError,
    judge_answer,
    judge_fingerprint,
)
from .store import (
    GENERATION_BASELINE_PATH,
    GENERATION_RESULTS_DIR,
    doc_generation_baseline,
    ghi,
)


DEFAULT_THRESHOLD = 5.0


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _result_path() -> Any:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    return GENERATION_RESULTS_DIR / f"{stamp}.json"


def _package_versions() -> dict[str, Optional[str]]:
    result: dict[str, Optional[str]] = {}
    for package in ("google-genai", "httpx"):
        try:
            result[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            result[package] = None
    return result


async def _evaluate_case(
    case: Mapping[str, Any],
    *,
    judge_config: JudgeConfig,
    client: httpx.AsyncClient,
) -> dict[str, Any]:
    result = await collect_generation(case)
    if result["infra_errors"]:
        return result
    try:
        result["judge"] = await judge_answer(case, result["answer"], judge_config, client=client)
    except JudgeInfraError as exc:
        result["infra_errors"].append({
            "type": "judge_infra_error",
            "detail": str(exc),
            "attempts": exc.attempts,
            "status_code": exc.status_code,
        })
    return result


async def _run_calibration(
    cases_by_id: Mapping[str, Mapping[str, Any]],
    fixtures: list[Mapping[str, Any]],
    *,
    judge_config: JudgeConfig,
    client: httpx.AsyncClient,
    verbose: bool,
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    infra_errors: list[dict[str, Any]] = []
    for fixture in fixtures:
        case = cases_by_id.get(fixture["case_id"])
        if case is None:
            raise DatasetError(
                f"calibration {fixture['id']}: case_id {fixture['case_id']!r} không tồn tại"
            )
        try:
            judgment = await judge_answer(
                case, fixture["candidate_answer"], judge_config, client=client
            )
            actual_errors = sorted(set(judgment.get("hard_errors") or []))
            expected_errors = sorted(set(fixture["expected_error_types"]))
            expected_set = set(expected_errors)
            actual_set = set(actual_errors)
            # Fixture lỗi chỉ mô tả các tín hiệu tối thiểu judge bắt buộc phải nhận ra.
            # Một candidate có thể hợp lệ mang thêm lỗi liên quan (ví dụ vừa bịa nguồn vừa
            # trích dẫn một claim không được hỗ trợ), nên so exact-set sẽ làm calibration
            # dao động vô ích. Riêng fixture sạch vẫn yêu cầu tuyệt đối không có hard error.
            errors_recognized = (
                not actual_set if not expected_set else expected_set.issubset(actual_set)
            )
            passed = (
                judgment.get("verdict") == fixture["expected_verdict"]
                and errors_recognized
            )
            row = {
                "id": fixture["id"],
                "case_id": fixture["case_id"],
                "critical": fixture["critical"],
                "passed": passed,
                "expected_verdict": fixture["expected_verdict"],
                "actual_verdict": judgment.get("verdict"),
                "expected_error_types": expected_errors,
                "actual_error_types": actual_errors,
                "summary": judgment.get("summary"),
                "judge_meta": judgment.get("meta"),
            }
        except JudgeInfraError as exc:
            detail = str(exc)
            row = {
                "id": fixture["id"],
                "case_id": fixture["case_id"],
                "critical": fixture["critical"],
                "passed": False,
                "infra_error": detail,
                "attempts": exc.attempts,
                "status_code": exc.status_code,
            }
            infra_errors.append({
                "fixture_id": fixture["id"],
                "detail": detail,
                "attempts": exc.attempts,
                "status_code": exc.status_code,
            })
        rows.append(row)
        if verbose:
            mark = "✓" if row["passed"] else "✗"
            suffix = f" · INFRA: {row['infra_error']}" if "infra_error" in row else ""
            print(f"  {mark} calibration {fixture['id']}{suffix}")

    passed_count = sum(row["passed"] for row in rows)
    critical_failed = [row["id"] for row in rows if row["critical"] and not row["passed"]]
    accepted = not infra_errors and passed_count >= 9 and not critical_failed
    return {
        "accepted": accepted,
        "passed": passed_count,
        "total": len(rows),
        "critical_failed": critical_failed,
        "infra_errors": infra_errors,
        "fixtures": rows,
    }


def _record(
    *,
    run_type: str,
    dataset: Mapping[str, Any],
    judge_config: JudgeConfig,
    cases: list[dict[str, Any]],
    calibration: Optional[Mapping[str, Any]],
    generator: Optional[Mapping[str, Any]] = None,
) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "created_at": _now(),
        "run_type": run_type,
        "dataset": dict(dataset),
        "generator": dict(generator or answering.generation_config_snapshot()),
        "judge_config": judge_fingerprint(judge_config),
        "package_versions": _package_versions(),
        "calibration": dict(calibration) if calibration is not None else None,
        "summary": aggregate_results(cases),
        "cases": cases,
    }


def _print_summary(record: Mapping[str, Any], baseline: Optional[Mapping[str, Any]] = None) -> None:
    summary = record["summary"]
    print("\n" + "=" * 84)
    print(f"{'CHỈ SỐ':<34}{'LẦN NÀY':>14}{'BASELINE':>14}{'CHÊNH':>16}")
    print("=" * 84)

    def row(label: str, current: Optional[float], old: Optional[float]) -> None:
        current_text = "—" if current is None else f"{current:.1f}%"
        old_text = "—" if old is None else f"{old:.1f}%"
        delta = "—" if current is None or old is None else f"{current - old:+.1f} điểm"
        print(f"{label:<34}{current_text:>14}{old_text:>14}{delta:>16}")

    old_summary = (baseline or {}).get("summary") or {}
    row("overall", summary.get("overall_percent"), old_summary.get("overall_percent"))
    row("pass_rate", summary.get("pass_rate"), old_summary.get("pass_rate"))
    for name, value in summary["dimensions"].items():
        old = ((old_summary.get("dimensions") or {}).get(name) or {}).get("percent")
        row(name, value.get("percent"), old)

    # Đứng RIÊNG một dòng dưới khối rubric và mang thẳng nhãn "chỉ đo": chỉ số này KHÔNG nằm trong
    # `overall` ở dòng đầu bảng và KHÔNG sinh regression. Xếp lẫn vào giữa các chiều thì người đọc
    # sẽ tưởng nó cũng là cổng, rồi tự đi tìm xem vì sao cổng không kêu.
    evidence = summary.get("evidence") or {}
    row(
        "evidence_usage (chỉ đo)",
        evidence.get("percent"),
        (old_summary.get("evidence") or {}).get("percent"),
    )
    print("-" * 84)
    print(
        f"case={summary['case_count']} · judged={summary['judged_count']} · "
        f"infra={summary['infra_error_count']} · hard_errors={summary['hard_error_count']} · "
        f"verdicts={summary['verdicts']}"
    )
    if evidence.get("applicable"):
        duoi_1 = evidence.get("cases_below_1") or []
        ten = ", ".join(duoi_1[:8]) + (" …" if len(duoi_1) > 8 else "")
        print(
            f"evidence<1: {len(duoi_1)}/{evidence['applicable']} ca chưa dùng hết bằng chứng"
            + (f" · {ten}" if duoi_1 else "")
        )
    print("=" * 84)


def _print_case(result: Mapping[str, Any]) -> None:
    if result.get("infra_errors"):
        print(f"  ! {result['case_id']:<30} INFRA  {result['infra_errors']}")
        return
    judge = result.get("judge") or {}
    errors = sorted(quality_error_types(result))
    # Chỉ nói khi có gì để nói: ca dùng đủ bằng chứng (1.0) hoặc không áp dụng (None) thì im, không
    # thì 37 dòng đều đeo thêm một con số vô nghĩa và cái duy nhất đáng nhìn sẽ chìm mất.
    evidence = result.get("evidence") or {}
    ty_le = evidence.get("ratio")
    them = (
        f"  ev={ty_le:.2f} ({len(evidence.get('hit') or [])}/{len(evidence.get('usable') or [])} nguồn)"
        if ty_le is not None and ty_le < 1.0
        else ""
    )
    print(
        f"  {'✓' if judge.get('verdict') == 'pass' else '~' if judge.get('verdict') == 'minor' else '✗'} "
        f"{result['case_id']:<30} {judge.get('verdict', '—'):<6} "
        f"errors={','.join(errors) or '—'}{them}"
    )


def _save(record: Mapping[str, Any]) -> Any:
    path = _result_path()
    ghi(path, dict(record))
    print(f"Nhật ký → {path}")
    return path


async def _rejudge_baseline(
    baseline: Mapping[str, Any],
    cases: list[dict[str, Any]],
    dataset: Mapping[str, Any],
    calibration: Mapping[str, Any],
    *,
    judge_config: JudgeConfig,
    client: httpx.AsyncClient,
    verbose: bool,
) -> dict[str, Any]:
    if not baseline:
        raise BaselineError("Chưa có generation_baseline.json để rejudge")
    if baseline.get("schema_version") != SCHEMA_VERSION:
        raise BaselineError("Schema của generation baseline không tương thích")
    if (baseline.get("dataset") or {}).get("hash") != dataset.get("hash"):
        raise BaselineError("Dataset đã đổi; phải sinh/chốt baseline mới, không được rejudge answer cũ")
    old_by_id = {item["case_id"]: item for item in baseline.get("cases") or []}
    if set(old_by_id) != {case["id"] for case in cases}:
        raise BaselineError("Tập case trong baseline khác dataset hiện tại")

    rows: list[dict[str, Any]] = []
    for case in cases:
        old = old_by_id[case["id"]]
        answer = old.get("answer")
        if not isinstance(answer, str) or not answer.strip():
            raise BaselineError(f"Baseline case {case['id']} không có raw answer hợp lệ")
        citations, dropped = answering.tach_citation(answer, len(case["contexts"]))
        row = copy.deepcopy(old)
        row.pop("confirmed_error_types", None)
        row.pop("confirmation", None)
        row.update({
            "citations": citations,
            "dropped": dropped,
            "citation_occurrences": citation_occurrences(answer),
            "deterministic_errors": deterministic_checks(case, answer, dropped=dropped),
            "infra_errors": [],
            "judge": None,
        })
        try:
            row["judge"] = await judge_answer(case, answer, judge_config, client=client)
        except JudgeInfraError as exc:
            row["infra_errors"].append({"type": "judge_infra_error", "detail": str(exc)})
        rows.append(row)
        if verbose:
            _print_case(row)

    return _record(
        run_type="rejudge_baseline",
        dataset=dataset,
        judge_config=judge_config,
        cases=rows,
        calibration=calibration,
        generator=baseline.get("generator") or {},
    )


async def main() -> int:
    parser = argparse.ArgumentParser(
        description="Eval tầng sinh: frozen context + Gemini LLM-judge (dùng quota API)."
    )
    parser.add_argument("--chi-tiet", action="store_true", help="In verdict từng ca.")
    parser.add_argument("--ca", action="append", metavar="ID", help="Chỉ chạy ca này (lặp được).")
    parser.add_argument("--calibrate-only", action="store_true", help="Chỉ kiểm tra judge bằng 10 fixture.")
    parser.add_argument("--chot-baseline", action="store_true", help="Ghi lần chạy thành baseline mới.")
    parser.add_argument("--rejudge-baseline", action="store_true", help="Chấm lại raw answer baseline bằng judge hiện tại.")
    parser.add_argument("--gate", action="store_true", help="Exit 1 nếu regression đã xác nhận.")
    parser.add_argument(
        "--nguong", type=float, default=DEFAULT_THRESHOLD, metavar="PHAN_TRAM",
        help=f"Ngưỡng tụt tương đối cho --gate (mặc định {DEFAULT_THRESHOLD}).",
    )
    args = parser.parse_args()

    exclusive = sum(bool(value) for value in (args.calibrate_only, args.chot_baseline, args.rejudge_baseline))
    if exclusive > 1 or (args.ca and (args.calibrate_only or args.chot_baseline or args.rejudge_baseline or args.gate)):
        parser.error("--ca không đi cùng calibrate/baseline/gate; các mode đặc biệt loại trừ nhau")
    if args.gate and args.chot_baseline:
        parser.error("--gate không đi cùng --chot-baseline")
    if args.nguong < 0:
        parser.error("--nguong phải >= 0")

    require_approved = args.chot_baseline or args.rejudge_baseline or args.gate
    manifest, all_cases = load_generation_cases(require_approved=require_approved)
    selected = [case for case in all_cases if not args.ca or case["id"] in set(args.ca)]
    if args.ca:
        missing = sorted(set(args.ca) - {case["id"] for case in all_cases})
        if missing:
            raise DatasetError(f"Không có case: {', '.join(missing)}")
    dataset = dataset_descriptor(manifest, all_cases)
    _, fixtures = load_calibration_fixtures()
    config = JudgeConfig.from_env()

    print(
        f"{len(selected)} ca generation · dataset={dataset['id']} ({dataset['status']}) · "
        f"generator={answering.MODEL} · judge={config.model} · DÙNG QUOTA GEMINI"
    )
    cases_by_id = {case["id"]: case for case in all_cases}
    needs_calibration = not args.ca

    async with httpx.AsyncClient(timeout=httpx.Timeout(config.timeout_seconds)) as client:
        calibration = None
        if needs_calibration:
            print("\nCalibrate judge:")
            calibration = await _run_calibration(
                cases_by_id, fixtures, judge_config=config, client=client, verbose=True
            )
            print(
                f"Calibration: {calibration['passed']}/{calibration['total']} đạt"
                + (f" · critical fail={calibration['critical_failed']}" if calibration["critical_failed"] else "")
            )
            if args.calibrate_only:
                record = {
                    "schema_version": SCHEMA_VERSION,
                    "created_at": _now(),
                    "run_type": "calibration_only",
                    "dataset": dataset,
                    "judge_config": judge_fingerprint(config),
                    "calibration": calibration,
                }
                _save(record)
                return 0 if calibration["accepted"] else 2
            if not calibration["accepted"]:
                record = {
                    "schema_version": SCHEMA_VERSION,
                    "created_at": _now(),
                    "run_type": "calibration_failed",
                    "dataset": dataset,
                    "judge_config": judge_fingerprint(config),
                    "calibration": calibration,
                }
                _save(record)
                return 2

        baseline = doc_generation_baseline()
        if args.rejudge_baseline:
            record = await _rejudge_baseline(
                baseline, all_cases, dataset, calibration or {}, judge_config=config,
                client=client, verbose=args.chi_tiet,
            )
            _print_summary(record, baseline)
            path = _save(record)
            if record["summary"]["infra_error_count"]:
                print("Không cập nhật baseline vì có lỗi hạ tầng.", file=sys.stderr)
                return 2
            ghi(GENERATION_BASELINE_PATH, record)
            print(f"Đã rejudge baseline → {GENERATION_BASELINE_PATH} (raw result: {path})")
            return 0

        rows: list[dict[str, Any]] = []
        for index, case in enumerate(selected, 1):
            print(f"[{index:02d}/{len(selected):02d}] {case['id']}")
            row = await _evaluate_case(case, judge_config=config, client=client)
            rows.append(row)
            if args.chi_tiet:
                _print_case(row)

        record = _record(
            run_type="baseline" if args.chot_baseline else "evaluation",
            dataset=dataset_descriptor(manifest, selected),
            judge_config=config,
            cases=rows,
            calibration=calibration,
        )
        comparison = compare_with_baseline(record, baseline, threshold_percent=args.nguong)
        record["comparison"] = comparison

        if args.gate:
            if not comparison["compatible"]:
                _print_summary(record, baseline or None)
                _save(record)
                print("Không thể gate: " + "; ".join(comparison["errors"]), file=sys.stderr)
                return 2
            if comparison["gate_failed"] and comparison["cases_to_confirm"]:
                print("\nXác nhận các ca có dấu hiệu regression (thêm 2 lần/ca):")
                by_id = {case["id"]: case for case in selected}
                row_by_id = {row["case_id"]: row for row in rows}
                for case_id in comparison["cases_to_confirm"]:
                    attempts = [row_by_id[case_id]]
                    for attempt_no in (2, 3):
                        print(f"  {case_id} · lần {attempt_no}/3")
                        attempts.append(await _evaluate_case(
                            by_id[case_id], judge_config=config, client=client
                        ))
                    try:
                        row_by_id[case_id] = merge_confirmation_attempts(attempts)
                    except ValueError as exc:
                        row_by_id[case_id]["infra_errors"].append({
                            "type": "confirmation_infra_error", "detail": str(exc)
                        })
                rows = [row_by_id[case["id"]] for case in selected]
                record["cases"] = rows
                record["summary"] = aggregate_results(rows)
                record["comparison"] = compare_with_baseline(
                    record, baseline, threshold_percent=args.nguong
                )

        _print_summary(record, baseline or None)
        _save(record)

        if record["summary"]["infra_error_count"]:
            print("Run có lỗi hạ tầng; không được coi là regression chất lượng.", file=sys.stderr)
            return 2
        if args.chot_baseline:
            clean = dict(record)
            clean.pop("comparison", None)
            ghi(GENERATION_BASELINE_PATH, clean)
            print(f"Đã chốt generation baseline → {GENERATION_BASELINE_PATH}")
            return 0
        if args.gate and record["comparison"]["gate_failed"]:
            print("QUALITY GATE FAILED: xem comparison/regressions trong result.", file=sys.stderr)
            return 1
        return 0


if __name__ == "__main__":
    try:
        raise SystemExit(asyncio.run(main()))
    except (DatasetError, BaselineError, JudgeConfigError) as exc:
        print(f"LỖI CẤU HÌNH: {exc}", file=sys.stderr)
        raise SystemExit(2)
