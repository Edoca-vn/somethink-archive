"""Các khối thuần Python dùng chung cho eval tầng sinh.

Module này cố ý không biết retrieval hay DB. Một ca đã mang toàn bộ context đóng băng; đường chạy
duy nhất là formatter + stream sinh thật trong :mod:`app.answering`, sau đó mới tới deterministic
checks và LLM judge.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
import time
from collections import Counter
from pathlib import Path
from statistics import median
from typing import Any, AsyncIterator, Callable, Iterable, Mapping, Optional

from app import answering

from .citations import gop_tong_hop, tong_hop_citation
from .judge import HARD_ERROR_TYPES
from .store import (
    GENERATION_CALIBRATION_DIR,
    GENERATION_CASES_DIR,
    SCHEMA_VERSION,
    DatasetError,
    _manifest_files,
    _read_json,
)

# `DatasetError`, `SCHEMA_VERSION`, `_read_json`, `_manifest_files` nay sống ở `store.py` (xem
# docstring file đó: vòng import với `citations.py`). Import ở đây giữ nguyên mọi
# `from .generation import DatasetError` cũ — của `run_generation.py` lẫn của test.

VALID_KINDS = {
    "single_source",
    "multi_source",
    "citation_target_trap",
    "no_context",
    "partial",
    "followup",
    "stress",
}
EXPECTED_DISTRIBUTION = {
    "single_source": 8,
    # 7 từ 13/08/2026: ca thứ 37 (`multi_limit_multivariable_exams`) là ca DUY NHẤT có nhiều nguồn
    # cùng đỡ MỘT claim — hình dạng mà `evidence_usage` sinh ra để đo. Sáu ca cũ đều 1 claim ↔ 1
    # nguồn, dẫn thiếu ở đó là thiếu claim và `correctness_completeness` đã bắt rồi.
    "multi_source": 7,
    "citation_target_trap": 5,
    "no_context": 5,
    "partial": 4,
    "followup": 4,
    "stress": 4,
}
ANSWERABILITY = {"full", "partial", "none"}
SECTION_POLICY = {"required", "forbidden", "optional"}
RUBRIC_DIMENSIONS = (
    "correctness_completeness",
    "groundedness",
    "no_hallucination",
    "citation_targeting",
    "citation_coverage",
    "source_general_separation",
)
VERDICT_SEVERITY = {"pass": 0, "minor": 1, "fail": 2}


class BaselineError(ValueError):
    """Baseline không tồn tại hoặc không thể so với lần chạy hiện tại."""


def context_sources(case: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Đổi frozen contexts sang đúng shape tối thiểu mà formatter production nhận."""
    sources: list[dict[str, Any]] = []
    for index, context in enumerate(case.get("contexts") or [], 1):
        sources.append({
            "id": context.get("document_id") or context["key"],
            "cite_index": index,
            "course": dict(context.get("course") or {}),
            "ocr": dict(context.get("ocr") or {}),
            # Danh sách vì một nguồn giờ mang CẢ tài liệu (nhóm G). Bộ ca đóng băng mỗi context = một
            # đoạn, nên khối <nguon> dựng ra vẫn y hệt trước — điểm eval cũ còn so được.
            "chunks": [{"content": context["content"]}],
        })
    return sources


def build_context_block(case: Mapping[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    """Dựng prompt context bằng formatter thật và phát hiện việc formatter cắt nguồn."""
    sources = context_sources(case)
    block, _ = answering.dung_khoi_nguon(sources)
    rendered = len(re.findall(r"(?m)^<nguon\s+id=", block))
    if rendered != len(sources):
        raise DatasetError(
            f"ca {case.get('id')}: context vượt MAX_CONTEXT_CHARS; "
            f"chỉ render {rendered}/{len(sources)} nguồn"
        )
    return block, sources


def validate_case(case: Mapping[str, Any], *, source: str = "case") -> None:
    prefix = f"{source}: "
    required = {
        "schema_version", "id", "kind", "tags", "query", "original_query", "history",
        "contexts", "answerability", "reference_answer", "required_claims", "forbidden_claims",
        "expected_sections",
    }
    missing = sorted(required - set(case))
    if missing:
        raise DatasetError(prefix + f"thiếu trường {missing}")
    if case["schema_version"] != SCHEMA_VERSION:
        raise DatasetError(prefix + f"schema_version phải là {SCHEMA_VERSION}")
    if not isinstance(case["id"], str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", case["id"]):
        raise DatasetError(prefix + "id chỉ gồm chữ thường, số, '_' hoặc '-'")
    if case["kind"] not in VALID_KINDS:
        raise DatasetError(prefix + f"kind không hợp lệ: {case['kind']!r}")
    if not isinstance(case["tags"], list) or not all(isinstance(x, str) and x for x in case["tags"]):
        raise DatasetError(prefix + "tags phải là list chuỗi không rỗng")
    if not isinstance(case["query"], str) or not case["query"].strip():
        raise DatasetError(prefix + "query phải không rỗng")
    if case["original_query"] is not None and not isinstance(case["original_query"], str):
        raise DatasetError(prefix + "original_query phải là chuỗi hoặc null")
    if not isinstance(case["history"], list):
        raise DatasetError(prefix + "history phải là list")
    for turn in case["history"]:
        if not isinstance(turn, dict) or turn.get("role") not in {"user", "model"} \
                or not isinstance(turn.get("content"), str):
            raise DatasetError(prefix + "mỗi history turn cần role user/model và content chuỗi")
    if case["answerability"] not in ANSWERABILITY:
        raise DatasetError(prefix + f"answerability không hợp lệ: {case['answerability']!r}")
    if not isinstance(case["reference_answer"], str) or not case["reference_answer"].strip():
        raise DatasetError(prefix + "reference_answer phải không rỗng")
    if not isinstance(case["forbidden_claims"], list) or not all(
        isinstance(x, str) and x.strip() for x in case["forbidden_claims"]
    ):
        raise DatasetError(prefix + "forbidden_claims phải là list chuỗi")

    contexts = case["contexts"]
    if not isinstance(contexts, list):
        raise DatasetError(prefix + "contexts phải là list")
    keys: list[str] = []
    for context in contexts:
        if not isinstance(context, dict):
            raise DatasetError(prefix + "context phải là object")
        context_required = {"key", "document_id", "chunk_id", "course", "ocr", "content"}
        context_missing = sorted(context_required - set(context))
        if context_missing:
            raise DatasetError(prefix + f"context thiếu trường {context_missing}")
        key = context.get("key")
        if not isinstance(key, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", key):
            raise DatasetError(prefix + "context.key không hợp lệ")
        keys.append(key)
        for provenance_key in ("document_id", "chunk_id"):
            provenance = context[provenance_key]
            if provenance is not None and (
                not isinstance(provenance, str) or not provenance.strip()
            ):
                raise DatasetError(prefix + f"context {key!r}: {provenance_key} phải là chuỗi/null")
        if context["document_id"] is None and context["chunk_id"] is None:
            raise DatasetError(prefix + f"context {key!r}: thiếu document_id/chunk_id provenance")
        if not isinstance(context.get("content"), str) or not context["content"].strip():
            raise DatasetError(prefix + f"context {key!r} không có content")
        if not isinstance(context.get("course"), dict) or not isinstance(context.get("ocr"), dict):
            raise DatasetError(prefix + f"context {key!r} thiếu course/ocr object")
    if len(keys) != len(set(keys)):
        raise DatasetError(prefix + "context.key bị lặp")
    if case["kind"] == "single_source" and len(contexts) != 1:
        raise DatasetError(prefix + "kind=single_source phải có đúng một context")
    if case["kind"] in {"multi_source", "citation_target_trap"} and len(contexts) < 2:
        raise DatasetError(prefix + f"kind={case['kind']} phải có ít nhất hai context")
    if case["kind"] == "no_context" and (contexts or case["answerability"] != "none"):
        raise DatasetError(prefix + "kind=no_context phải có contexts rỗng và answerability=none")
    if case["kind"] == "partial" and case["answerability"] != "partial":
        raise DatasetError(prefix + "kind=partial phải có answerability=partial")
    if case["kind"] == "followup" and (
        not case["history"]
        or not isinstance(case["original_query"], str)
        or not case["original_query"].strip()
    ):
        raise DatasetError(prefix + "kind=followup phải có history và original_query")
    if case["answerability"] == "none" and case["kind"] != "no_context" and not contexts:
        raise DatasetError(prefix + "ca không có context phải dùng kind=no_context")

    claims = case["required_claims"]
    if not isinstance(claims, list) or not claims:
        raise DatasetError(prefix + "required_claims phải là list không rỗng")
    claim_ids: list[str] = []
    key_set = set(keys)
    for claim in claims:
        if not isinstance(claim, dict):
            raise DatasetError(prefix + "required claim phải là object")
        claim_id = claim.get("id")
        if not isinstance(claim_id, str) or not claim_id:
            raise DatasetError(prefix + "required claim thiếu id")
        claim_ids.append(claim_id)
        if claim.get("section") not in {"corpus", "general"}:
            raise DatasetError(prefix + f"claim {claim_id}: section phải là corpus/general")
        if not isinstance(claim.get("text"), str) or not claim["text"].strip():
            raise DatasetError(prefix + f"claim {claim_id}: text rỗng")
        supported = claim.get("supported_by")
        if not isinstance(supported, list) or not all(isinstance(x, str) for x in supported):
            raise DatasetError(prefix + f"claim {claim_id}: supported_by phải là list")
        unknown = sorted(set(supported) - key_set)
        if unknown:
            raise DatasetError(prefix + f"claim {claim_id}: nguồn không tồn tại {unknown}")
        if claim["section"] == "corpus" and not supported:
            raise DatasetError(prefix + f"claim {claim_id}: claim trong kho phải có supported_by")
        if claim["section"] == "general" and supported:
            raise DatasetError(prefix + f"claim {claim_id}: kiến thức chung không gán citation")
    if len(claim_ids) != len(set(claim_ids)):
        raise DatasetError(prefix + "required_claim.id bị lặp")

    sections = case["expected_sections"]
    if not isinstance(sections, dict):
        raise DatasetError(prefix + "expected_sections phải là object")
    for name in ("corpus", "general"):
        if sections.get(name) not in SECTION_POLICY:
            raise DatasetError(prefix + f"expected_sections.{name} không hợp lệ")
    if not isinstance(sections.get("must_disclose_corpus_limit"), bool):
        raise DatasetError(prefix + "must_disclose_corpus_limit phải là boolean")
    claim_sections = Counter(claim["section"] for claim in claims)
    for name in ("corpus", "general"):
        if sections[name] == "required" and not claim_sections[name]:
            raise DatasetError(prefix + f"expected_sections.{name}=required nhưng không có required claim")
        if sections[name] == "forbidden" and claim_sections[name]:
            raise DatasetError(prefix + f"expected_sections.{name}=forbidden nhưng vẫn có required claim")
    if case["answerability"] in {"partial", "none"} and not sections["must_disclose_corpus_limit"]:
        raise DatasetError(prefix + "answerability partial/none phải công khai giới hạn của corpus")

    build_context_block(case)


def load_generation_cases(
    *,
    case_ids: Optional[Iterable[str]] = None,
    require_approved: bool = False,
    directory: Path = GENERATION_CASES_DIR,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    manifest = _read_json(directory / "manifest.json")
    if manifest.get("schema_version") != SCHEMA_VERSION:
        raise DatasetError(f"manifest generation cần schema_version={SCHEMA_VERSION}")
    if not isinstance(manifest.get("dataset_id"), str) or not manifest["dataset_id"].strip():
        raise DatasetError("manifest generation thiếu dataset_id")
    if manifest.get("status") not in {"draft", "approved"}:
        raise DatasetError("manifest.status phải là draft hoặc approved")
    if require_approved and manifest.get("status") != "approved":
        raise DatasetError("Golden set còn ở trạng thái draft; chưa được phép chốt/rejudge baseline")

    cases: list[dict[str, Any]] = []
    seen: set[str] = set()
    for path in _manifest_files(directory, manifest):
        case = _read_json(path)
        validate_case(case, source=path.name)
        if case["id"] in seen:
            raise DatasetError(f"case id lặp: {case['id']}")
        seen.add(case["id"])
        cases.append(case)

    if manifest.get("case_count") != len(cases):
        raise DatasetError(f"manifest.case_count={manifest.get('case_count')} nhưng đọc được {len(cases)} ca")
    actual_distribution = dict(Counter(case["kind"] for case in cases))
    if manifest.get("distribution") != actual_distribution:
        raise DatasetError(
            f"manifest.distribution lệch dữ liệu: {manifest.get('distribution')} != {actual_distribution}"
        )
    # Runner production luôn dùng đúng golden v1 ở GENERATION_CASES_DIR. Khóa cứng
    # contract 37 ca tại đây để một manifest 36 ca không thể vô tình được approved và
    # chốt baseline. Custom directory chỉ dành cho unit test/tooling nhỏ.
    if directory == GENERATION_CASES_DIR:
        if len(cases) != 37:
            raise DatasetError(f"generation golden v1 phải có đúng 37 ca, hiện có {len(cases)}")
        if actual_distribution != EXPECTED_DISTRIBUTION:
            raise DatasetError(f"phân bổ 36 ca không đúng kế hoạch: {actual_distribution}")

    wanted = set(case_ids or [])
    if wanted:
        unknown = sorted(wanted - seen)
        if unknown:
            raise DatasetError(f"Không có case: {', '.join(unknown)}")
        cases = [case for case in cases if case["id"] in wanted]
    return manifest, cases


def load_calibration_fixtures(
    *, directory: Path = GENERATION_CALIBRATION_DIR,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    manifest = _read_json(directory / "manifest.json")
    if manifest.get("schema_version") != SCHEMA_VERSION:
        raise DatasetError(f"manifest calibration cần schema_version={SCHEMA_VERSION}")
    if not isinstance(manifest.get("dataset_id"), str) or not manifest["dataset_id"].strip():
        raise DatasetError("manifest calibration thiếu dataset_id")
    fixtures: list[dict[str, Any]] = []
    seen: set[str] = set()
    for path in _manifest_files(directory, manifest):
        item = _read_json(path)
        required = {
            "schema_version", "id", "case_id", "candidate_answer", "expected_verdict",
            "expected_error_types", "critical",
        }
        missing = sorted(required - set(item))
        if missing:
            raise DatasetError(f"{path.name}: thiếu {missing}")
        if item["schema_version"] != SCHEMA_VERSION:
            raise DatasetError(f"{path.name}: schema_version sai")
        if not isinstance(item["id"], str) or not item["id"] or item["id"] in seen:
            raise DatasetError(f"{path.name}: fixture id rỗng hoặc lặp")
        seen.add(item["id"])
        if not isinstance(item["case_id"], str) or not item["case_id"]:
            raise DatasetError(f"{path.name}: case_id rỗng")
        if not isinstance(item["candidate_answer"], str) or not item["candidate_answer"].strip():
            raise DatasetError(f"{path.name}: candidate_answer rỗng")
        if item["expected_verdict"] not in VERDICT_SEVERITY:
            raise DatasetError(f"{path.name}: expected_verdict sai")
        if not isinstance(item["expected_error_types"], list) or not all(
            isinstance(x, str) and x for x in item["expected_error_types"]
        ):
            raise DatasetError(f"{path.name}: expected_error_types sai")
        expected_errors = item["expected_error_types"]
        if len(expected_errors) != len(set(expected_errors)):
            raise DatasetError(f"{path.name}: expected_error_types bị lặp")
        unknown_errors = sorted(set(expected_errors) - HARD_ERROR_TYPES)
        if unknown_errors:
            raise DatasetError(
                f"{path.name}: expected_error_types ngoài vocabulary judge: {unknown_errors}"
            )
        if expected_errors and item["expected_verdict"] != "fail":
            raise DatasetError(
                f"{path.name}: có hard error thì expected_verdict bắt buộc là fail"
            )
        if item["expected_verdict"] == "pass" and expected_errors:
            raise DatasetError(f"{path.name}: fixture pass không được có expected hard error")
        if not isinstance(item["critical"], bool):
            raise DatasetError(f"{path.name}: critical phải là bool")
        fixtures.append(item)
    if manifest.get("fixture_count") != len(fixtures):
        raise DatasetError(
            f"manifest.fixture_count={manifest.get('fixture_count')} nhưng đọc được {len(fixtures)}"
        )
    if len(fixtures) != 10:
        raise DatasetError(f"Calibration v1 phải có đúng 10 fixture, hiện có {len(fixtures)}")
    return manifest, fixtures


def canonical_hash(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def dataset_descriptor(manifest: Mapping[str, Any], cases: list[Mapping[str, Any]]) -> dict[str, Any]:
    all_cases = sorted(cases, key=lambda item: item["id"])
    return {
        "id": manifest.get("dataset_id"),
        "status": manifest.get("status"),
        "case_count": len(all_cases),
        "hash": canonical_hash(all_cases),
    }


def _citation_section(answer: str, start: int) -> str:
    corpus_at = answer.find("📚 Trong kho")
    general_at = answer.find("💡 Kiến thức chung")
    if general_at >= 0 and start > general_at:
        return "general"
    if corpus_at >= 0 and start > corpus_at and (general_at < 0 or start < general_at):
        return "corpus"
    return "unknown"


def citation_occurrences(answer: str) -> list[dict[str, Any]]:
    """Một mục cho mỗi NGUỒN được trích, không phải cho mỗi cặp ngoặc.

    Cụm gộp `[^1, ^4]` cho ra hai mục dùng chung `start`/`end` — xem `answering.cac_marker()`.
    `_citation_section` chỉ đọc `start` nên vẫn xếp đúng mục 📚 / 💡 cho cả hai.
    """
    return [
        {
            "occurrence": occurrence,
            "marker": so,
            "start": start,
            "end": end,
            "section": _citation_section(answer, start),
        }
        for occurrence, (so, start, end) in enumerate(answering.cac_marker(answer), 1)
    ]


def evidence_usage(case: Mapping[str, Any], citations: list[int]) -> dict[str, Any]:
    """Bao nhiêu phần BẰNG CHỨNG DÙNG ĐƯỢC thật sự được câu trả lời trích dẫn.

    Sự thật nền lấy thẳng từ ca vàng: hợp các `supported_by` của mọi claim `corpus` chính là tập
    nguồn mà người soạn ca khẳng định "đỡ được câu hỏi này". Không phải hỏi judge, nên chỉ số này
    tất định, miễn phí, và không đụng vào `judge_fingerprint`.

    Vì sao cần: prod 13/08/2026 có 6 nguồn Giải tích 2 trong lời nhắc, dẫn đúng `{4}`, mà cả
    `groundedness`, `citation_targeting` lẫn `citation_coverage` đều 2/2 — câu trả lời ĐÚNG, có
    nguồn, chỉ NGHÈO. Không chiều nào của rubric nhìn thấy được chuyện đó.

    🚨 Điểm mù, phải biết trước khi đọc số: `ratio` thấp gộp hai chuyện khác hẳn nhau — *"có nói
    claim nhưng chỉ dẫn 1 trong 5 nguồn"* và *"không nói claim đó"*. Chuyện thứ hai đã bị
    `correctness_completeness` bắt, nên **đọc hai số cùng nhau**: correctness 2/2 kèm ratio 0.2 mới
    đúng là lỗi prod.

    `ratio = None` (KHÔNG phải 0.0) khi ca không có claim `corpus` nào — cùng quy ước null với các
    chiều của judge: *không áp dụng*, không phải *chấm 0*.
    """
    keys = [context["key"] for context in case.get("contexts") or []]
    usable = {
        key
        for claim in case.get("required_claims") or []
        if claim.get("section") == "corpus"
        for key in claim.get("supported_by") or []
    }
    # Chỉ lấy GIAO: dẫn thừa (nguồn bẫy của ca citation_target_trap) không kéo tỉ lệ lên trên 1.0, và
    # trỏ sai đích đã có `citation_targeting` lo — đừng đo cùng một lỗi ở hai chỗ. `citations` đã qua
    # `answering.tach_citation` nên số ngoài dải bị loại từ trước; điều kiện dải ở đây là chốt chặn
    # thứ hai cho các caller khác.
    used = {keys[so - 1] for so in citations if 1 <= so <= len(keys)}
    return {
        "usable": sorted(usable),
        "used": sorted(used),
        "hit": sorted(usable & used),
        "ratio": (len(usable & used) / len(usable)) if usable else None,
    }


def deterministic_checks(
    case: Mapping[str, Any],
    answer: str,
    *,
    dropped: list[int],
) -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    if dropped:
        errors.append({
            "type": "citation_out_of_range",
            "detail": f"marker ngoài dải nguồn: {dropped}",
        })
    in_general = sorted({
        item["marker"] for item in citation_occurrences(answer) if item["section"] == "general"
    })
    if in_general:
        errors.append({
            "type": "citation_in_general_knowledge",
            "detail": f"citation nằm trong mục kiến thức chung: {in_general}",
        })
    if not case.get("contexts") and answering.CITE_RE.search(answer):
        errors.append({
            "type": "citation_without_context",
            "detail": "câu trả lời có citation dù frozen context rỗng",
        })
    return errors


async def collect_generation(
    case: Mapping[str, Any],
    *,
    stream_func: Optional[Callable[..., AsyncIterator[dict[str, Any]]]] = None,
) -> dict[str, Any]:
    """Chạy đúng stream production và gom nó thành artifact có thể judge."""
    block, sources = build_context_block(case)
    stream = stream_func or answering.stream_answer
    started = time.monotonic()
    chunks: list[str] = []
    retries: list[dict[str, Any]] = []
    models: list[str] = []
    error_events: list[str] = []
    meta: dict[str, Any] = {
        "model": None,
        "prompt_tokens": None,
        "output_tokens": None,
        "ttft_ms": None,
        "finish_reason": None,
    }

    try:
        async for event in stream(
            case["query"],
            block,
            case.get("history") or None,
            query_goc=case.get("original_query") or None,
        ):
            event_type = event.get("type")
            if event_type == "delta":
                chunks.append(str(event.get("text") or ""))
            elif event_type == "retry":
                retries.append({k: v for k, v in event.items() if k != "type"})
            elif event_type == "_model":
                if event.get("model"):
                    models.append(str(event["model"]))
            elif event_type == "error":
                error_events.append(str(event.get("message") or "generation_error"))
            elif event_type == "_meta":
                meta.update({key: event.get(key) for key in meta})
    except Exception as exc:
        # Giữ lỗi bất ngờ ở đúng case thay vì làm mất artifact của cả run. Không ghi str(exc)
        # vì exception từ SDK có thể mang request/header nhạy cảm.
        error_events.append(f"stream_exception:{type(exc).__name__}")

    answer = "".join(chunks)
    citations, dropped = answering.tach_citation(answer, len(sources))
    infra_errors: list[dict[str, Any]] = []
    if error_events:
        infra_errors.append({"type": "generation_error", "detail": " | ".join(error_events)})
    if not answer.strip():
        infra_errors.append({"type": "empty_answer", "detail": "stream không sinh được chữ nào"})
    finish_reason = meta.get("finish_reason")
    if finish_reason is None:
        infra_errors.append({"type": "missing_finish_reason", "detail": "_meta không có finish_reason"})
    elif finish_reason not in answering.DUNG_BINH_THUONG:
        infra_errors.append({
            "type": "abnormal_finish_reason",
            "detail": f"finish_reason={finish_reason}",
        })
    if meta.get("model") and meta["model"] != answering.MODEL:
        infra_errors.append({
            "type": "fallback_model",
            "detail": f"mong {answering.MODEL}, nhận {meta['model']}",
        })
    if meta.get("model") is None:
        infra_errors.append({"type": "missing_model", "detail": "_meta không ghi model"})
    prompt_tokens = meta.get("prompt_tokens")
    output_tokens = meta.get("output_tokens")
    total_tokens = (
        prompt_tokens + output_tokens
        if isinstance(prompt_tokens, int) and isinstance(output_tokens, int)
        else None
    )

    return {
        "case_id": case["id"],
        "kind": case["kind"],
        "tags": case.get("tags") or [],
        "answer": answer,
        "citations": citations,
        "dropped": dropped,
        "citation_occurrences": citation_occurrences(answer),
        # Cố ý KHÔNG nằm trong `deterministic_errors`: output hàm đó chảy thẳng vào
        # `quality_error_types()` ⇒ `hard_error_count` và regression `new_hard_error`. Đây là số
        # để ĐỌC, chưa phải cổng để CHẶN.
        "evidence": evidence_usage(case, citations),
        "deterministic_errors": deterministic_checks(case, answer, dropped=dropped),
        "infra_errors": infra_errors,
        "generation": {
            **meta,
            "usage": {
                "prompt_tokens": prompt_tokens,
                "output_tokens": output_tokens,
                "total_tokens": total_tokens,
            },
            "attempt_models": models,
            "retries": retries,
            "error_events": error_events,
            "latency_ms": int((time.monotonic() - started) * 1000),
        },
        "judge": None,
    }


def _error_type(error: Any) -> str:
    if isinstance(error, str):
        return error
    if isinstance(error, Mapping):
        return str(error.get("type") or "unknown")
    return "unknown"


def quality_error_types(result: Mapping[str, Any]) -> set[str]:
    if "confirmed_error_types" in result:
        return set(result.get("confirmed_error_types") or [])
    errors = list(result.get("deterministic_errors") or [])
    judge = result.get("judge") or {}
    errors.extend(judge.get("hard_errors") or [])
    return {_error_type(error) for error in errors}


def aggregate_results(results: list[Mapping[str, Any]]) -> dict[str, Any]:
    judged = [item for item in results if item.get("judge") and not item.get("infra_errors")]
    verdicts = Counter((item.get("judge") or {}).get("verdict", "unknown") for item in judged)
    dimensions: dict[str, dict[str, Any]] = {}
    dimension_means: list[float] = []
    for name in RUBRIC_DIMENSIONS:
        values = [
            item["judge"]["dimensions"].get(name)
            for item in judged
            if item["judge"]["dimensions"].get(name) is not None
        ]
        values = [float(value) for value in values]
        mean = sum(values) / len(values) if values else None
        dimensions[name] = {
            "mean": mean,
            "percent": (mean / 2 * 100) if mean is not None else None,
            "applicable": len(values),
        }
        if mean is not None:
            dimension_means.append(mean)
    overall = sum(dimension_means) / len(dimension_means) if dimension_means else None

    # 🚨 `evidence` đứng NGOÀI `dimensions` và ngoài `overall_mean`, có chủ ý. `RUBRIC_DIMENSIONS`
    # lái ba đường một lúc: `overall_mean`, `cases_to_confirm`, và nhánh `dimension_drop` của
    # `compare_with_baseline`. Thêm tên vào đó là biến "chỉ đo" thành "chặn" sau lưng người đọc.
    ratios = [
        (item["case_id"], float(item["evidence"]["ratio"]))
        for item in judged
        if (item.get("evidence") or {}).get("ratio") is not None
    ]
    evidence_mean = sum(ratio for _, ratio in ratios) / len(ratios) if ratios else None

    # `IsSup` — xem `evals/citations.py`. Cùng lý do đứng NGOÀI `RUBRIC_DIMENSIONS` như `evidence`
    # ngay trên. Miễn phí: `citation_checks` vốn đã được judge sinh ra ở mọi lần chạy, đây chỉ là
    # phép cộng. Không truyền `contexts` ⇒ `carry = None`: ca vàng không có nguồn tầng danh tính nào.
    citation = gop_tong_hop(
        tong_hop_citation((item["judge"].get("citation_checks") or [])) for item in judged
    )
    return {
        "case_count": len(results),
        "judged_count": len(judged),
        "infra_error_count": sum(bool(item.get("infra_errors")) for item in results),
        "verdicts": dict(verdicts),
        "pass_rate": (verdicts.get("pass", 0) / len(judged) * 100) if judged else None,
        "hard_error_count": sum(len(quality_error_types(item)) for item in judged),
        "dimensions": dimensions,
        "overall_mean": overall,
        "overall_percent": (overall / 2 * 100) if overall is not None else None,
        "evidence": {
            "mean": evidence_mean,
            # Thang 0..1 nên nhân 100 là ra phần trăm — KHÁC các chiều rubric (thang 0..2, phải
            # chia đôi trước). Đừng chép công thức của `dimensions` sang đây.
            "percent": (evidence_mean * 100) if evidence_mean is not None else None,
            "applicable": len(ratios),
            "cases_below_1": [case_id for case_id, ratio in ratios if ratio < 1.0],
        },
        "citation": citation,
    }


def baseline_compatibility(current: Mapping[str, Any], baseline: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    if not baseline:
        return ["chưa có generation baseline"]
    for key, label in (("schema_version", "schema"),):
        if current.get(key) != baseline.get(key):
            errors.append(f"{label} khác: {baseline.get(key)!r} → {current.get(key)!r}")
    current_dataset = current.get("dataset") or {}
    baseline_dataset = baseline.get("dataset") or {}
    if current_dataset.get("hash") != baseline_dataset.get("hash"):
        errors.append("dataset hash khác")
    if current_dataset.get("case_count") != baseline_dataset.get("case_count"):
        errors.append("số case khác")
    if current.get("judge_config") != baseline.get("judge_config"):
        errors.append("judge model/prompt/schema khác; cần --rejudge-baseline")
    current_ids = {item.get("case_id") for item in current.get("cases") or []}
    baseline_ids = {item.get("case_id") for item in baseline.get("cases") or []}
    if current_ids != baseline_ids:
        errors.append("tập case id khác")
    return errors


def _relative_drop(old: Optional[float], new: Optional[float]) -> Optional[float]:
    if old is None or new is None or old <= 0 or new >= old:
        return None
    return (old - new) / old * 100


def compare_with_baseline(
    current: Mapping[str, Any],
    baseline: Mapping[str, Any],
    *,
    threshold_percent: float,
) -> dict[str, Any]:
    incompatible = baseline_compatibility(current, baseline)
    if incompatible:
        return {
            "compatible": False,
            "errors": incompatible,
            "regressions": [],
            "cases_to_confirm": [],
            "gate_failed": False,
        }

    regressions: list[dict[str, Any]] = []
    confirm: set[str] = set()
    baseline_cases = {item["case_id"]: item for item in baseline["cases"]}
    for item in current["cases"]:
        old = baseline_cases[item["case_id"]]
        new_errors = sorted(quality_error_types(item) - quality_error_types(old))
        if new_errors:
            regressions.append({
                "type": "new_hard_error",
                "case_id": item["case_id"],
                "errors": new_errors,
            })
            confirm.add(item["case_id"])
        new_judge, old_judge = item.get("judge") or {}, old.get("judge") or {}
        new_verdict, old_verdict = new_judge.get("verdict"), old_judge.get("verdict")
        if new_verdict in VERDICT_SEVERITY and old_verdict in VERDICT_SEVERITY:
            if VERDICT_SEVERITY[new_verdict] > VERDICT_SEVERITY[old_verdict]:
                confirm.add(item["case_id"])
                if "critical" in (item.get("tags") or []) and new_verdict == "fail":
                    regressions.append({
                        "type": "critical_case_failed",
                        "case_id": item["case_id"],
                        "old": old_verdict,
                        "new": new_verdict,
                    })
        for name in RUBRIC_DIMENSIONS:
            new_score = (new_judge.get("dimensions") or {}).get(name)
            old_score = (old_judge.get("dimensions") or {}).get(name)
            if (new_score is None) != (old_score is None):
                confirm.add(item["case_id"])
            elif new_score is not None and old_score is not None and new_score < old_score:
                confirm.add(item["case_id"])

    current_summary, baseline_summary = current["summary"], baseline["summary"]
    # ⚠ `summary["evidence"]` CỐ Ý không được so ở đây, và đó không phải chỗ bỏ sót. Chốt
    # 13/08/2026: chỉ số "dùng hết bằng chứng" mới có, chưa ai biết nó dao động bao nhiêu giữa hai
    # lần chạy cùng một prompt — dựng cổng trên một thước chưa hiểu thì cổng sẽ kêu oan và người ta
    # sẽ tắt nó đi. Muốn cho nó chặn thì phải có số liệu vài đợt trước đã.
    for name in RUBRIC_DIMENSIONS:
        new = (current_summary["dimensions"].get(name) or {}).get("percent")
        old = (baseline_summary["dimensions"].get(name) or {}).get("percent")
        drop = _relative_drop(old, new)
        if drop is not None and drop > threshold_percent:
            regressions.append({
                "type": "dimension_drop",
                "dimension": name,
                "old": old,
                "new": new,
                "relative_drop_percent": drop,
            })
    drop = _relative_drop(baseline_summary.get("overall_percent"), current_summary.get("overall_percent"))
    if drop is not None and drop > threshold_percent:
        regressions.append({
            "type": "overall_drop",
            "old": baseline_summary.get("overall_percent"),
            "new": current_summary.get("overall_percent"),
            "relative_drop_percent": drop,
        })

    return {
        "compatible": True,
        "errors": [],
        "regressions": regressions,
        "cases_to_confirm": sorted(confirm),
        "gate_failed": bool(regressions),
    }


def merge_confirmation_attempts(attempts: list[Mapping[str, Any]]) -> dict[str, Any]:
    """Gộp ba lần chạy: median score + lỗi xuất hiện ít nhất 2/3 lần."""
    if len(attempts) != 3:
        raise ValueError("confirmation cần đúng 3 attempts")
    if any(item.get("infra_errors") or not item.get("judge") for item in attempts):
        raise ValueError("không thể confirmation khi một attempt lỗi hạ tầng")

    severities = sorted(
        (VERDICT_SEVERITY[item["judge"]["verdict"]], index)
        for index, item in enumerate(attempts)
    )
    representative = copy.deepcopy(attempts[severities[1][1]])
    verdict_counts = Counter(item["judge"]["verdict"] for item in attempts)
    max_count = max(verdict_counts.values())
    leaders = [name for name, count in verdict_counts.items() if count == max_count]
    # Ba verdict khác nhau không tạo được đa số; dùng mức ở giữa thay vì vô tình
    # ưu tiên pass. Với hai verdict giống nhau, nhánh này chính là majority 2/3.
    verdict = sorted(leaders, key=VERDICT_SEVERITY.__getitem__)[len(leaders) // 2]
    representative["judge"]["verdict"] = verdict

    for name in RUBRIC_DIMENSIONS:
        values = [item["judge"]["dimensions"].get(name) for item in attempts]
        applicable = [float(value) for value in values if value is not None]
        representative["judge"]["dimensions"][name] = (
            None
            if values.count(None) >= 2
            else int(median(applicable))
        )
    error_counts = Counter(error for item in attempts for error in quality_error_types(item))
    confirmed_errors = sorted(error for error, count in error_counts.items() if count >= 2)
    representative["confirmed_error_types"] = confirmed_errors
    representative["confirmation"] = {
        "policy": "majority_2_of_3",
        "attempts": [
            {
                "answer": item.get("answer"),
                "verdict": item["judge"]["verdict"],
                "dimensions": item["judge"]["dimensions"],
                "error_types": sorted(quality_error_types(item)),
                "generation": item.get("generation"),
                "judge_meta": item["judge"].get("meta"),
            }
            for item in attempts
        ],
    }
    return representative
