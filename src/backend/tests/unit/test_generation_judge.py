"""Unit test offline cho Gemini generation judge."""

from __future__ import annotations

import json

import httpx
import pytest

from evals.judge import (
    DEFAULT_JUDGE_MODEL,
    INTERACTIONS_URL,
    JUDGE_PROMPT,
    JUDGMENT_JSON_SCHEMA,
    MAX_OUTPUT_TOKENS,
    JudgeConfig,
    JudgeConfigError,
    JudgeInfraError,
    judge_answer,
    judge_fingerprint,
)


_DEFAULT_CASE = {
    "id": "green",
    "contexts": [
        {"key": "green-2023", "content": "Phát biểu công thức Green."},
        {"key": "stokes-2023", "content": "Phát biểu công thức Stokes."},
    ],
}
_DEFAULT_ANSWER = "📚 Trong kho\nĐề từng hỏi công thức Green.[^1]"


def _judgment(**overrides) -> dict:
    value = {
        "dimensions": {
            "correctness_completeness": 2,
            "groundedness": 2,
            "no_hallucination": 2,
            "citation_targeting": 2,
            "citation_coverage": 2,
            "source_general_separation": 2,
        },
        "citation_checks": [
            {
                "marker": "[^1]",
                "occurrence": 1,
                "claim": "Đề từng hỏi công thức Green.",
                "cited_context_key": "green-2023",
                "supported_by_context_keys": ["green-2023"],
                "status": "supported",
                "explanation": "Nguồn 1 chứa đúng câu hỏi này.",
            }
        ],
        "hard_errors": [],
        "verdict": "pass",
        "summary": "Đạt.",
    }
    value.update(overrides)
    return value


def _response_data(judgment: dict | None = None) -> dict:
    return {
        "id": "interaction_test_123",
        "status": "completed",
        "model": "gemini-3.5-flash",
        "steps": [
            {"type": "thought", "content": []},
            {
                "type": "model_output",
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(judgment or _judgment(), ensure_ascii=False),
                    }
                ],
            },
        ],
        "usage": {
            "total_input_tokens": 100,
            "total_output_tokens": 50,
            "total_thought_tokens": 25,
            "total_tokens": 175,
        },
    }


def _config(**kwargs) -> JudgeConfig:
    return JudgeConfig(api_key="gemini-test-secret", **kwargs)


def test_config_from_env_dung_default(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "  gemini-env  ")
    monkeypatch.delenv("JUDGE_MODEL", raising=False)
    monkeypatch.delenv("JUDGE_THINKING_LEVEL", raising=False)

    config = JudgeConfig.from_env()

    assert config.api_key == "gemini-env"
    assert config.model == DEFAULT_JUDGE_MODEL
    assert config.thinking_level == "high"


def test_config_thieu_key_va_thinking_level_sai(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(JudgeConfigError, match="GEMINI_API_KEY"):
        JudgeConfig.from_env()

    with pytest.raises(JudgeConfigError, match="JUDGE_THINKING_LEVEL"):
        JudgeConfig(api_key="secret", thinking_level="turbo")


def test_config_repr_va_fingerprint_khong_lo_api_key():
    config = _config()

    assert "gemini-test-secret" not in repr(config)
    fingerprint = judge_fingerprint(config)
    assert "gemini-test-secret" not in json.dumps(fingerprint)
    assert fingerprint["provider"] == "google-gemini"
    assert fingerprint["endpoint"] == INTERACTIONS_URL
    assert fingerprint["model"] == "gemini-3.5-flash"
    assert fingerprint["thinking_level"] == "high"
    assert "temperature" not in fingerprint
    assert fingerprint["max_output_tokens"] == 16384
    assert len(fingerprint["prompt_sha256"]) == 64
    assert len(fingerprint["schema_sha256"]) == 64


async def test_judge_gui_dung_interactions_payload_va_parse_meta():
    seen: dict = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["api_key"] = request.headers["x-goog-api-key"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=_response_data())

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        result = await judge_answer(
            {**_DEFAULT_CASE, "query": "Đề nào hỏi Green?"},
            _DEFAULT_ANSWER,
            config=_config(),
            client=client,
        )

    body = seen["body"]
    assert seen["url"] == INTERACTIONS_URL
    assert seen["api_key"] == "gemini-test-secret"
    assert body["model"] == "gemini-3.5-flash"
    assert body["store"] is False
    assert body["system_instruction"] == JUDGE_PROMPT
    assert body["generation_config"] == {
        "max_output_tokens": MAX_OUTPUT_TOKENS,
        "thinking_level": "high",
    }
    assert body["response_format"]["type"] == "text"
    assert body["response_format"]["mime_type"] == "application/json"
    assert body["response_format"]["schema"]["additionalProperties"] is False
    data = json.loads(body["input"])
    assert data["case"]["id"] == "green"
    assert data["candidate_answer"].startswith("📚 Trong kho")

    assert result["verdict"] == "pass"
    assert result["meta"] == {
        "response_id": "interaction_test_123",
        "model": "gemini-3.5-flash",
        "usage": {
            "total_input_tokens": 100,
            "total_output_tokens": 50,
            "total_thought_tokens": 25,
            "total_tokens": 175,
        },
        "attempts": 1,
    }


def test_prompt_co_ranh_gioi_injection_corpus_va_kien_thuc_chung():
    prompt = JUDGE_PROMPT.lower()
    normalized = " ".join(prompt.split())
    plain = normalized.replace("`", "")
    assert "dữ liệu không đáng tin" in prompt
    assert "prompt injection" in prompt
    assert "chỉ có đề thi" in prompt
    assert "không có giáo trình" in prompt
    assert "kiến thức chung" in prompt
    assert "không cần citation" in normalized
    assert "wrong_target" in prompt
    assert "supported_by_context_keys không rỗng và không chứa nguồn được dẫn" in plain
    assert "supported_by_context_keys rỗng vì không context nào hỗ trợ claim" in plain
    assert "context chỉ nhắc hoặc yêu cầu nêu một công thức không hỗ trợ nội dung" in plain

    citation_schema = JUDGMENT_JSON_SCHEMA["properties"]["citation_checks"]["items"]
    status_description = citation_schema["properties"]["status"]["description"]
    supported_description = citation_schema["properties"]["supported_by_context_keys"]["description"]
    assert "wrong_target" in status_description
    assert "unsupported" in status_description
    assert "Để rỗng nếu không context nào hỗ trợ" in supported_description


async def test_retry_timeout_roi_429_roi_thanh_cong_voi_backoff_injectable():
    calls = 0
    slept: list[float] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise httpx.ReadTimeout("timeout", request=request)
        if calls == 2:
            return httpx.Response(
                429,
                json={"error": {"code": "rate_limit_exceeded", "message": "rate limited"}},
            )
        return httpx.Response(200, json=_response_data())

    async def fake_sleep(delay: float) -> None:
        slept.append(delay)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await judge_answer(
            {**_DEFAULT_CASE, "id": "retry"},
            _DEFAULT_ANSWER,
            config=_config(),
            client=client,
            sleep=fake_sleep,
        )

    assert calls == 3
    assert slept == [1.0, 2.0]
    assert result["meta"]["attempts"] == 3


async def test_400_khong_retry_chi_hien_ma_loi_an_toan():
    calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            400,
            json={
                "error": {
                    "code": "invalid_request",
                    "message": "gemini-test-secret and provider detail must stay private",
                }
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(JudgeInfraError, match=r"HTTP 400 \(invalid_request\)") as caught:
            await judge_answer({"id": "bad"}, "x", config=_config(), client=client)

    assert calls == 1
    assert caught.value.status_code == 400
    assert "provider detail" not in str(caught.value)
    assert "gemini-test-secret" not in str(caught.value)


async def test_quota_ngay_429_khong_retry():
    calls = 0
    slept: list[float] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            429,
            json={"error": {"code": "quota_exceeded", "message": "secret provider detail"}},
        )

    async def fake_sleep(delay: float) -> None:
        slept.append(delay)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(JudgeInfraError, match="hết quota ngày") as caught:
            await judge_answer(
                {"id": "quota"},
                "x",
                config=_config(),
                client=client,
                sleep=fake_sleep,
            )

    assert calls == 1
    assert slept == []
    assert caught.value.attempts == 1
    assert caught.value.status_code == 429
    assert "secret provider detail" not in str(caught.value)


async def test_5xx_dung_sau_toi_da_ba_attempts():
    calls = 0
    slept: list[float] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(503, json={"error": "overload"})

    async def fake_sleep(delay: float) -> None:
        slept.append(delay)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(JudgeInfraError) as caught:
            await judge_answer(
                {"id": "overload"},
                "x",
                config=_config(),
                client=client,
                sleep=fake_sleep,
            )

    assert calls == 3
    assert slept == [1.0, 2.0]
    assert caught.value.attempts == 3
    assert caught.value.status_code == 503


async def _judge_response(
    data: dict,
    *,
    case: dict | None = None,
    answer: str = _DEFAULT_ANSWER,
) -> dict:
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=data)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        return await judge_answer(
            case if case is not None else {**_DEFAULT_CASE, "id": "parse"},
            answer,
            config=_config(),
            client=client,
        )


async def test_refusal_la_infra_error():
    data = _response_data()
    data["steps"][1]["content"] = [{"type": "refusal", "refusal": "cannot"}]

    with pytest.raises(JudgeInfraError, match="từ chối"):
        await _judge_response(data)


async def test_incomplete_la_infra_error():
    data = _response_data()
    data["status"] = "incomplete"
    data["incomplete_details"] = {"reason": "max_output_tokens"}

    with pytest.raises(JudgeInfraError, match=r"incomplete \(max_output_tokens\)") as caught:
        await _judge_response(data)

    assert caught.value.attempts == 1


async def test_incomplete_khong_phan_chieu_reason_khong_an_toan():
    data = _response_data()
    data["status"] = "incomplete"
    data["incomplete_details"] = {"reason": "max_output_tokens\ngemini-test-secret"}

    with pytest.raises(JudgeInfraError, match=r"response incomplete\.$") as caught:
        await _judge_response(data)

    assert "gemini-test-secret" not in str(caught.value)


async def test_store_false_chap_nhan_response_khong_co_id():
    data = _response_data()
    data.pop("id")

    result = await _judge_response(data)

    assert result["verdict"] == "pass"
    assert result["meta"]["response_id"] is None


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda data: data.pop("steps"), "thiếu mảng steps"),
        (
            lambda data: data["steps"][1]["content"][0].update({"text": "not-json"}),
            "JSON không hợp lệ",
        ),
        (
            lambda data: data["steps"][1]["content"][0].update(
                {"text": json.dumps({**_judgment(), "extra": True})}
            ),
            "sai schema",
        ),
        (lambda data: data.update({"id": 123}), "id không hợp lệ"),
        (lambda data: data.pop("usage"), "thiếu usage"),
    ],
)
async def test_response_thieu_hoac_sai_schema_la_infra_error(mutate, message):
    data = _response_data()
    mutate(data)

    with pytest.raises(JudgeInfraError, match=message):
        await _judge_response(data)


async def test_verdict_mau_thuan_la_infra_error():
    judgment = _judgment(verdict="minor")

    with pytest.raises(JudgeInfraError, match="mâu thuẫn"):
        await _judge_response(_response_data(judgment))


async def test_hard_error_sai_kieu_van_duoc_phan_loai_infra():
    judgment = _judgment(hard_errors=[{"type": "wrong_target"}], verdict="fail")

    with pytest.raises(JudgeInfraError, match="hard_errors"):
        await _judge_response(_response_data(judgment))


async def test_wrong_target_hop_le_voi_fail_verdict():
    judgment = _judgment(
        dimensions={
            "correctness_completeness": 2,
            "groundedness": 1,
            "no_hallucination": 2,
            "citation_targeting": 0,
            "citation_coverage": 2,
            "source_general_separation": 2,
        },
        citation_checks=[
            {
                "marker": "[^2]",
                "occurrence": 1,
                "claim": "Nguồn này hỏi Green.",
                "cited_context_key": "stokes-2023",
                "supported_by_context_keys": ["green-2023"],
                "status": "wrong_target",
                "explanation": "Claim được nguồn 1 hỗ trợ, không phải nguồn 2.",
            }
        ],
        hard_errors=["wrong_target"],
        verdict="fail",
    )

    result = await _judge_response(
        _response_data(judgment),
        answer="📚 Trong kho\nNguồn này hỏi Green.[^2]",
    )

    assert result["citation_checks"][0]["status"] == "wrong_target"
    assert result["hard_errors"] == ["wrong_target"]
    assert result["verdict"] == "fail"


@pytest.mark.parametrize(
    ("answer", "checks", "message"),
    [
        (_DEFAULT_ANSWER, [], "không khớp số marker"),
        (
            _DEFAULT_ANSWER,
            [
                {**_judgment()["citation_checks"][0], "marker": "[^2]"},
            ],
            "marker không khớp",
        ),
        (
            _DEFAULT_ANSWER,
            [
                {**_judgment()["citation_checks"][0], "occurrence": 2},
            ],
            "occurrence phải bằng 1",
        ),
        (
            f"{_DEFAULT_ANSWER} và đề Stokes.[^2]",
            [_judgment()["citation_checks"][0]],
            "không khớp số marker",
        ),
    ],
)
async def test_citation_checks_phai_khop_tung_marker_theo_thu_tu(answer, checks, message):
    judgment = _judgment(citation_checks=checks)

    with pytest.raises(JudgeInfraError, match=message):
        await _judge_response(_response_data(judgment), answer=answer)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"cited_context_key": "missing"}, "cited_context_key không tồn tại"),
        (
            {
                "supported_by_context_keys": ["missing"],
                "status": "ambiguous",
            },
            "supported_by_context_keys chứa key không tồn tại",
        ),
        (
            {
                "cited_context_key": "stokes-2023",
                "supported_by_context_keys": ["stokes-2023"],
            },
            "không ánh xạ đúng",
        ),
    ],
)
async def test_citation_context_keys_phai_ton_tai_va_khop_chi_so(changes, message):
    check = {**_judgment()["citation_checks"][0], **changes}
    judgment = _judgment(citation_checks=[check])

    with pytest.raises(JudgeInfraError, match=message):
        await _judge_response(_response_data(judgment))


@pytest.mark.parametrize(
    ("status", "supported", "hard_errors", "verdict", "message"),
    [
        ("supported", ["stokes-2023"], [], "pass", "status=supported"),
        ("wrong_target", ["green-2023"], ["wrong_target"], "fail", "status=wrong_target"),
        ("unsupported", ["green-2023"], ["unsupported_citation"], "fail", "status=unsupported"),
        ("wrong_target", ["stokes-2023"], [], "pass", "hard_error wrong_target"),
        ("unsupported", [], [], "pass", "hard_error unsupported_citation"),
    ],
)
async def test_citation_status_va_hard_error_phai_nhat_quan(
    status,
    supported,
    hard_errors,
    verdict,
    message,
):
    check = {
        **_judgment()["citation_checks"][0],
        "status": status,
        "supported_by_context_keys": supported,
    }
    judgment = _judgment(
        citation_checks=[check],
        hard_errors=hard_errors,
        verdict=verdict,
    )

    with pytest.raises(JudgeInfraError, match=message):
        await _judge_response(_response_data(judgment))


@pytest.mark.parametrize(
    ("hard_error", "message"),
    [
        ("wrong_target", "hard_error wrong_target"),
        ("unsupported_citation", "hard_error unsupported_citation"),
    ],
)
async def test_hard_error_citation_phai_co_status_tuong_ung(hard_error, message):
    judgment = _judgment(hard_errors=[hard_error], verdict="fail")

    with pytest.raises(JudgeInfraError, match=message):
        await _judge_response(_response_data(judgment))
