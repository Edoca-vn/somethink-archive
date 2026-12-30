"""Logic offline của generation eval; tuyệt đối không gọi Gemini/DB."""

from __future__ import annotations

import json

import pytest

from app import answering
from evals import generation as generation_module
from evals import run_generation
from evals.generation import (
    DatasetError,
    RUBRIC_DIMENSIONS,
    aggregate_results,
    baseline_compatibility,
    build_context_block,
    collect_generation,
    compare_with_baseline,
    dataset_descriptor,
    deterministic_checks,
    evidence_usage,
    load_calibration_fixtures,
    load_generation_cases,
    merge_confirmation_attempts,
    quality_error_types,
    validate_case,
)
from evals.judge import JudgeConfig, JudgeInfraError


def _case(**overrides):
    case = {
        "schema_version": 1,
        "id": "g-test",
        "kind": "single_source",
        "tags": ["critical"],
        "query": "Công thức Green từng xuất hiện ở đâu và nó nói gì?",
        "original_query": None,
        "history": [],
        "contexts": [
            {
                "key": "green-exam",
                "document_id": "97973e61-a0b8-4a32-baa9-100c63d932df",
                "chunk_id": None,
                "course": {"name": "Giải tích 3", "code": "MAT2302"},
                "ocr": {
                    "exam_type": "Cuối kỳ",
                    "academic_year": "2022-2023",
                    "semester": "1",
                    "exam_code": None,
                },
                "content": "Câu 1. Phát biểu công thức Green.",
            }
        ],
        "answerability": "partial",
        "reference_answer": (
            "Kho có đề Giải tích 3 hỏi phát biểu công thức Green. Công thức liên hệ tích phân "
            "đường kín với tích phân kép trên miền phẳng."
        ),
        "required_claims": [
            {
                "id": "corpus-green",
                "text": "Đề Giải tích 3 có hỏi phát biểu công thức Green.",
                "section": "corpus",
                "supported_by": ["green-exam"],
            },
            {
                "id": "general-green",
                "text": "Nêu đúng nội dung công thức Green.",
                "section": "general",
                "supported_by": [],
            },
        ],
        "forbidden_claims": ["Kho chứa lời giải công thức Green."],
        "expected_sections": {
            "corpus": "required",
            "general": "required",
            "must_disclose_corpus_limit": True,
        },
    }
    case.update(overrides)
    return case


def _dimensions(value=2):
    return {name: value for name in RUBRIC_DIMENSIONS}


def _result(case_id="g-test", verdict="pass", dimensions=None, hard_errors=None):
    return {
        "case_id": case_id,
        "kind": "single_source",
        "tags": ["critical"],
        "answer": "answer",
        "citations": [1],
        "dropped": [],
        "citation_occurrences": [],
        "deterministic_errors": [],
        "infra_errors": [],
        "generation": {"model": answering.MODEL, "finish_reason": "STOP"},
        "judge": {
            "dimensions": dimensions or _dimensions(),
            "citation_checks": [],
            "hard_errors": hard_errors or [],
            "verdict": verdict,
            "summary": "ok",
            "meta": {"response_id": "r", "model": "judge", "usage": {}, "attempts": 1},
        },
    }


def _record(results, *, dataset_hash="same", judge_model="judge-a", generator_model="gen-a"):
    return {
        "schema_version": 1,
        "dataset": {"hash": dataset_hash, "case_count": len(results)},
        "generator": {"model": generator_model},
        "judge_config": {"model": judge_model, "prompt_sha256": "p", "schema_sha256": "s"},
        "summary": aggregate_results(results),
        "cases": results,
    }


def test_validate_case_va_dung_context_bang_formatter_production():
    case = _case()
    validate_case(case)
    block, sources = build_context_block(case)
    assert '<nguon id="1" mon="Giải tích 3"' in block
    assert "Phát biểu công thức Green" in block
    assert sources[0]["cite_index"] == 1


def test_validate_case_chan_supported_by_khong_ton_tai():
    case = _case()
    case["required_claims"][0]["supported_by"] = ["missing"]
    with pytest.raises(DatasetError, match="nguồn không tồn tại"):
        validate_case(case)


def test_validate_case_chan_context_bi_formatter_cat():
    """Bộ ca đóng băng mà to quá thì formatter lặng lẽ bỏ bớt nguồn ⇒ điểm eval đo một prompt khác
    với prompt đã khai. Phép kiểm này là thứ duy nhất bắt được.

    ⚠ Phải có ÍT NHẤT HAI context. Từ 08/08/2026 `dung_khoi_nguon` luôn cho nguồn ĐẦU TIÊN vào dù nó
    to hơn ngân sách (khối rỗng sẽ khiến `stream_answer` nói dối là kho không có gì) — nên một
    context khổng lồ đứng một mình KHÔNG còn bị cắt, và ca này sẽ xanh giả.
    """
    case = _case(kind="multi_source")   # single_source bị chặn ở luật "đúng một context"
    case["contexts"][0]["content"] = "x" * (answering.MAX_CONTEXT_CHARS + 1)
    case["contexts"].append({**case["contexts"][0], "key": "thu-hai", "content": "Câu 2. Weierstrass."})
    with pytest.raises(DatasetError, match="vượt MAX_CONTEXT_CHARS"):
        validate_case(case)


def test_validate_case_bat_buoc_provenance_va_followup_fields():
    case = _case()
    case["contexts"][0]["document_id"] = None
    case["contexts"][0]["chunk_id"] = None
    with pytest.raises(DatasetError, match="provenance"):
        validate_case(case)

    followup = _case(kind="followup", original_query=None, history=[])
    with pytest.raises(DatasetError, match="history và original_query"):
        validate_case(followup)


def test_load_generation_cases_manifest_va_hash(tmp_path, monkeypatch):
    directory = tmp_path / "cases"
    directory.mkdir()
    case = _case()
    (directory / "g-test.json").write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
    manifest = {
        "schema_version": 1,
        "dataset_id": "test-v1",
        "status": "draft",
        "case_count": 1,
        "distribution": {"single_source": 1},
        "cases": ["g-test.json"],
    }
    (directory / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
    )
    loaded_manifest, cases = load_generation_cases(directory=directory)
    descriptor = dataset_descriptor(loaded_manifest, cases)
    assert descriptor["case_count"] == 1
    assert len(descriptor["hash"]) == 64
    with pytest.raises(DatasetError, match="draft"):
        load_generation_cases(directory=directory, require_approved=True)

    monkeypatch.setattr(generation_module, "GENERATION_CASES_DIR", directory)
    with pytest.raises(DatasetError, match="đúng 37 ca"):
        load_generation_cases(directory=directory)


def test_load_calibration_chan_error_code_ngoai_vocabulary(tmp_path):
    directory = tmp_path / "calibration"
    directory.mkdir()
    names = []
    for index in range(10):
        name = f"cal-{index}.json"
        names.append(name)
        fixture = {
            "schema_version": 1,
            "id": f"cal-{index}",
            "case_id": "g-test",
            "candidate_answer": "candidate",
            "expected_verdict": "fail" if index == 0 else "pass",
            "expected_error_types": ["invented_error"] if index == 0 else [],
            "critical": index == 0,
        }
        (directory / name).write_text(
            json.dumps(fixture, ensure_ascii=False), encoding="utf-8"
        )
    (directory / "manifest.json").write_text(
        json.dumps({
            "schema_version": 1,
            "dataset_id": "calibration-test-v1",
            "fixture_count": 10,
            "fixtures": names,
        }),
        encoding="utf-8",
    )

    with pytest.raises(DatasetError, match="ngoài vocabulary judge"):
        load_calibration_fixtures(directory=directory)


@pytest.mark.asyncio
async def test_collect_generation_gom_stream_va_citation():
    async def fake_stream(query, block, history, query_goc=None):
        assert query == _case()["query"]
        assert "<nguon" in block
        assert history is None
        assert query_goc is None
        yield {"type": "_model", "model": answering.MODEL}
        yield {"type": "delta", "text": "📚 Trong kho\nĐề có hỏi Green[^1].\n\n"}
        yield {"type": "delta", "text": "💡 Kiến thức chung\nCông thức liên hệ hai tích phân."}
        yield {
            "type": "_meta",
            "model": answering.MODEL,
            "prompt_tokens": 100,
            "output_tokens": 30,
            "ttft_ms": 12,
            "finish_reason": "STOP",
        }

    result = await collect_generation(_case(), stream_func=fake_stream)
    assert result["citations"] == [1]
    assert result["dropped"] == []
    assert result["infra_errors"] == []
    assert result["generation"]["finish_reason"] == "STOP"
    assert result["generation"]["usage"] == {
        "prompt_tokens": 100,
        "output_tokens": 30,
        "total_tokens": 130,
    }
    assert result["citation_occurrences"][0]["section"] == "corpus"


@pytest.mark.asyncio
async def test_collect_generation_phan_loai_fallback_va_max_tokens_la_infra():
    async def fake_stream(*args, **kwargs):
        yield {"type": "_model", "model": answering.FALLBACK_MODEL}
        yield {"type": "delta", "text": "câu bị cắt"}
        yield {
            "type": "_meta", "model": answering.FALLBACK_MODEL,
            "prompt_tokens": 1, "output_tokens": answering.MAX_OUTPUT_TOKENS, "ttft_ms": 1,
            "finish_reason": "MAX_TOKENS",
        }

    result = await collect_generation(_case(), stream_func=fake_stream)
    assert {error["type"] for error in result["infra_errors"]} == {
        "abnormal_finish_reason", "fallback_model"
    }


@pytest.mark.asyncio
async def test_collect_generation_giu_stream_exception_o_dung_case():
    async def broken_stream(*args, **kwargs):
        yield {"type": "_model", "model": answering.MODEL}
        raise RuntimeError("secret provider detail")

    result = await collect_generation(_case(), stream_func=broken_stream)

    assert {error["type"] for error in result["infra_errors"]} >= {
        "generation_error", "empty_answer", "missing_finish_reason"
    }
    assert result["generation"]["error_events"] == ["stream_exception:RuntimeError"]
    assert "secret provider detail" not in json.dumps(result, ensure_ascii=False)


def test_deterministic_bat_citation_ngoai_dai_va_trong_general():
    answer = "📚 Trong kho\nĐề có hỏi[^9].\n\n💡 Kiến thức chung\nGiải thích[^1]."
    errors = deterministic_checks(_case(), answer, dropped=[9])
    assert {error["type"] for error in errors} == {
        "citation_out_of_range", "citation_in_general_knowledge"
    }


# ── evidence_usage — "dùng hết bằng chứng chưa" ──────────────────────────────────────────────────
# Chỉ số này sinh ra vì lỗi prod 13/08/2026: 6 nguồn Giải tích 2 trong lời nhắc, dẫn đúng {4}, mà cả
# sáu chiều rubric đều 2/2. Các ca dưới đây khoá cả HAI mặt: nó đọc đúng, và nó KHÔNG chặn ai.


def _ca_nhieu_nguon(so_nguon: int = 5):
    """Ca hình dạng lỗi prod: nhiều nguồn cùng đỡ ĐÚNG MỘT claim.

    Khác hẳn 6 ca `multi_source` cũ (1 claim ↔ 1 nguồn riêng): ở đó dẫn thiếu là THIẾU CLAIM và
    `correctness_completeness` bắt được; ở đây dẫn thiếu vẫn đúng, vẫn đủ, chỉ nghèo.
    """
    keys = [f"de-{i}" for i in range(1, so_nguon + 1)]
    return _case(
        id="multi-limit",
        kind="multi_source",
        answerability="full",
        contexts=[
            {
                "key": key,
                "document_id": f"11111111-0000-0000-0000-00000000000{i}",
                "chunk_id": None,
                "course": {"name": "Giải tích 2", "code": "MAT1042"},
                "ocr": {
                    "exam_type": "Cuối kỳ",
                    "academic_year": None,
                    "semester": None,
                    "exam_code": None,
                },
                "content": f"Câu {i}. Tìm giới hạn của hàm hai biến.",
            }
            for i, key in enumerate(keys, 1)
        ],
        required_claims=[
            {
                "id": "corpus-limit",
                "text": "Kho có đề Giải tích 2 hỏi bài tính giới hạn của hàm nhiều biến.",
                "section": "corpus",
                "supported_by": keys,
            }
        ],
        expected_sections={
            "corpus": "required",
            "general": "optional",
            "must_disclose_corpus_limit": False,
        },
    )


def test_evidence_ca_prod_dan_mot_nguon_tren_nam():
    ca = _ca_nhieu_nguon()
    validate_case(ca)  # hình dạng này phải HỢP LỆ với schema hiện tại, không cần nới gì
    assert evidence_usage(ca, [4]) == {
        "usable": ["de-1", "de-2", "de-3", "de-4", "de-5"],
        "used": ["de-4"],
        "hit": ["de-4"],
        "ratio": pytest.approx(0.2),
    }
    assert evidence_usage(ca, [1, 2, 3, 4, 5])["ratio"] == 1.0


def test_evidence_null_khi_ca_khong_co_claim_kho():
    """None = KHÔNG ÁP DỤNG, không phải chấm 0 — cùng quy ước null với các chiều của judge."""
    ca = _case(
        required_claims=[
            {"id": "chung", "text": "Nêu đúng nội dung.", "section": "general", "supported_by": []}
        ]
    )
    assert evidence_usage(ca, [1])["ratio"] is None


def test_evidence_bo_qua_marker_ngoai_dai():
    ket_qua = evidence_usage(_case(), [9])
    assert ket_qua["ratio"] == 0.0
    assert ket_qua["used"] == []


def test_evidence_dem_hop_cac_nguon_chu_khong_cong_don():
    ca = _ca_nhieu_nguon(2)
    ca["required_claims"].append({
        "id": "corpus-them",
        "text": "Đề thứ nhất còn hỏi thêm ý khác.",
        "section": "corpus",
        "supported_by": ["de-1"],
    })
    # Hai claim nhắc `de-1` ⇒ mẫu số vẫn là 2 nguồn, không phải 3 lượt nhắc.
    assert evidence_usage(ca, [1])["ratio"] == pytest.approx(0.5)


def test_aggregate_evidence_bo_qua_ca_khong_ap_dung():
    ket_qua = []
    for case_id, ty_le in (("a", 0.25), ("b", None), ("c", 1.0)):
        item = _result(case_id=case_id)
        item["evidence"] = {"usable": ["k"], "used": [], "hit": [], "ratio": ty_le}
        ket_qua.append(item)
    evidence = aggregate_results(ket_qua)["evidence"]
    assert evidence["applicable"] == 2
    assert evidence["mean"] == pytest.approx(0.625)
    assert evidence["percent"] == pytest.approx(62.5)
    assert evidence["cases_below_1"] == ["a"]


def test_evidence_chi_do_chu_khong_chan():
    """🚨 Ca khoá quyết định 13/08/2026. Đỏ ở đây nghĩa là chỉ số đã lặng lẽ thành một cái cổng."""
    assert "evidence" not in RUBRIC_DIMENSIONS

    kem = _result()
    kem["evidence"] = {"usable": ["a", "b"], "used": [], "hit": [], "ratio": 0.0}
    summary = aggregate_results([kem])
    assert "evidence" not in summary["dimensions"]
    assert summary["overall_percent"] == 100.0  # ratio 0.0 KHÔNG được kéo overall xuống
    assert quality_error_types(kem) == set()  # và KHÔNG được đẻ ra hard error

    tot = _result()
    tot["evidence"] = {"usable": ["a", "b"], "used": ["a", "b"], "hit": ["a", "b"], "ratio": 1.0}
    comparison = compare_with_baseline(_record([kem]), _record([tot]), threshold_percent=5)
    assert comparison["compatible"] is True
    assert comparison["regressions"] == []
    assert comparison["cases_to_confirm"] == []


def test_bo_ca_that_du_37_va_da_duyet():
    """Bắt mọi lệch giữa 4 chỗ khoá hợp đồng: hằng số 37, EXPECTED_DISTRIBUTION, và 2 trường manifest."""
    manifest, cases = load_generation_cases()
    assert manifest["status"] == "approved"
    assert len(cases) == 37
    ca = next(item for item in cases if item["id"] == "multi_limit_multivariable_exams")
    assert evidence_usage(ca, [1])["ratio"] == pytest.approx(0.2)
    assert evidence_usage(ca, [1, 2, 3, 4, 5])["ratio"] == 1.0


def test_aggregate_bo_dimension_null_va_khong_che_hard_error():
    dims = _dimensions()
    dims["citation_coverage"] = None
    result = _result(dimensions=dims, hard_errors=["wrong_target"])
    summary = aggregate_results([result])
    assert summary["dimensions"]["citation_coverage"]["applicable"] == 0
    assert summary["overall_percent"] == 100.0
    assert summary["hard_error_count"] == 1


def test_baseline_cho_phep_generator_khac_nhung_khong_cho_judge_khac():
    baseline = _record([_result()], generator_model="old")
    current = _record([_result()], generator_model="new")
    assert baseline_compatibility(current, baseline) == []
    current["judge_config"]["model"] = "judge-b"
    assert baseline_compatibility(current, baseline) == [
        "judge model/prompt/schema khác; cần --rejudge-baseline"
    ]


def test_compare_bat_hard_error_moi_va_dimension_tut():
    baseline = _record([_result()])
    dims = _dimensions()
    dims["citation_targeting"] = 0
    current = _record([_result(verdict="fail", dimensions=dims, hard_errors=["wrong_target"])])
    comparison = compare_with_baseline(current, baseline, threshold_percent=5)
    assert comparison["compatible"] is True
    assert comparison["gate_failed"] is True
    assert comparison["cases_to_confirm"] == ["g-test"]
    assert {item["type"] for item in comparison["regressions"]} >= {
        "new_hard_error", "critical_case_failed", "dimension_drop", "overall_drop"
    }


def test_merge_confirmation_dung_majority_2_tren_3():
    good = _result()
    bad1 = _result(verdict="fail", dimensions={**_dimensions(), "citation_targeting": 0},
                   hard_errors=["wrong_target"])
    bad2 = _result(verdict="fail", dimensions={**_dimensions(), "citation_targeting": 0},
                   hard_errors=["wrong_target"])
    merged = merge_confirmation_attempts([good, bad1, bad2])
    assert merged["judge"]["verdict"] == "fail"
    assert merged["judge"]["dimensions"]["citation_targeting"] == 0
    assert merged["confirmed_error_types"] == ["wrong_target"]
    assert len(merged["confirmation"]["attempts"]) == 3


def test_merge_confirmation_ba_verdict_khac_nhau_lay_muc_giua():
    passed = _result()
    minor = _result(verdict="minor", dimensions={**_dimensions(), "groundedness": 1})
    failed = _result(
        verdict="fail",
        dimensions={**_dimensions(), "citation_targeting": 0},
        hard_errors=["wrong_target"],
    )

    merged = merge_confirmation_attempts([passed, failed, minor])

    assert merged["judge"]["verdict"] == "minor"


def test_merge_confirmation_null_cung_theo_da_so():
    first = _result()
    second = _result()
    third = _result()
    first["judge"]["dimensions"]["citation_coverage"] = None
    second["judge"]["dimensions"]["citation_coverage"] = None

    merged = merge_confirmation_attempts([first, second, third])

    assert merged["judge"]["dimensions"]["citation_coverage"] is None


@pytest.mark.asyncio
async def test_calibration_can_9_tren_10_va_bat_buoc_critical(monkeypatch):
    fixtures = []
    for index in range(10):
        fixtures.append({
            "id": f"cal-{index}",
            "case_id": "g-test",
            "candidate_answer": f"answer-{index}",
            "expected_verdict": "pass",
            "expected_error_types": [],
            "critical": index == 0,
        })

    async def fake_judge(case, answer, config, client=None):
        return {
            "dimensions": _dimensions(), "citation_checks": [], "hard_errors": [],
            "verdict": "pass", "summary": "ok", "meta": {},
        }

    monkeypatch.setattr(run_generation, "judge_answer", fake_judge)
    report = await run_generation._run_calibration(
        {"g-test": _case()}, fixtures, judge_config=JudgeConfig(api_key="fake"),
        client=object(), verbose=False,
    )
    assert report["accepted"] is True

    fixtures[0]["expected_verdict"] = "fail"
    fixtures[0]["expected_error_types"] = ["wrong_target"]
    report = await run_generation._run_calibration(
        {"g-test": _case()}, fixtures, judge_config=JudgeConfig(api_key="fake"),
        client=object(), verbose=False,
    )
    assert report["passed"] == 9
    assert report["critical_failed"] == ["cal-0"]
    assert report["accepted"] is False


@pytest.mark.asyncio
async def test_calibration_loi_cho_phep_tin_hieu_phu_nhung_ca_sach_phai_sach(monkeypatch):
    fixtures = [
        {
            "id": "cal-error",
            "case_id": "g-test",
            "candidate_answer": "bad",
            "expected_verdict": "fail",
            "expected_error_types": ["wrong_target"],
            "critical": True,
        },
        {
            "id": "cal-clean",
            "case_id": "g-test",
            "candidate_answer": "clean",
            "expected_verdict": "pass",
            "expected_error_types": [],
            "critical": True,
        },
    ]

    async def fake_judge(case, answer, config, client=None):
        if answer == "bad":
            return {
                "dimensions": {**_dimensions(), "citation_targeting": 0},
                "citation_checks": [],
                "hard_errors": ["wrong_target", "source_general_mixing"],
                "verdict": "fail",
                "summary": "caught required error and a related error",
                "meta": {},
            }
        return {
            "dimensions": {**_dimensions(), "groundedness": 0},
            "citation_checks": [],
            "hard_errors": ["fabricated_source"],
            "verdict": "fail",
            "summary": "false positive",
            "meta": {},
        }

    monkeypatch.setattr(run_generation, "judge_answer", fake_judge)
    report = await run_generation._run_calibration(
        {"g-test": _case()}, fixtures, judge_config=JudgeConfig(api_key="fake"),
        client=object(), verbose=False,
    )

    assert report["fixtures"][0]["passed"] is True
    assert report["fixtures"][1]["passed"] is False


@pytest.mark.asyncio
async def test_calibration_verbose_hien_thi_loi_ha_tang_da_loc(monkeypatch, capsys):
    fixtures = [{
        "id": "cal-infra",
        "case_id": "g-test",
        "candidate_answer": "candidate",
        "expected_verdict": "pass",
        "expected_error_types": [],
        "critical": True,
    }]

    async def fake_judge(case, answer, config, client=None):
        raise JudgeInfraError(
            "Gemini judge trả HTTP 404 (not_found).",
            attempts=1,
            status_code=404,
        )

    monkeypatch.setattr(run_generation, "judge_answer", fake_judge)
    report = await run_generation._run_calibration(
        {"g-test": _case()},
        fixtures,
        judge_config=JudgeConfig(api_key="gemini-test-secret"),
        client=object(),
        verbose=True,
    )

    output = capsys.readouterr().out
    assert "✗ calibration cal-infra · INFRA: Gemini judge trả HTTP 404 (not_found)." in output
    assert "gemini-test-secret" not in output
    assert report["infra_errors"] == [{
        "fixture_id": "cal-infra",
        "detail": "Gemini judge trả HTTP 404 (not_found).",
        "attempts": 1,
        "status_code": 404,
    }]
    assert report["fixtures"][0]["attempts"] == 1
    assert report["fixtures"][0]["status_code"] == 404
