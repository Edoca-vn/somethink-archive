"""Unit test offline cho làn `IsSup` (citation precision).

Không gọi mạng, không đụng DB — transport giả bằng `httpx.MockTransport`, y hệt
`test_generation_judge.py`.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

import httpx
import pytest

from evals.citations import (
    TANG_DANH_TINH,
    TANG_NOI_DUNG,
    dung_ca_tu_luot,
    gop_tong_hop,
    load_citation_fixtures,
    tong_hop_citation,
)
from evals.judge import (
    CITATION_JSON_SCHEMA,
    CITATION_PROMPT,
    JudgeConfig,
    JudgeInfraError,
    _context_map,
    citation_judge_fingerprint,
    judge_citations,
    judge_fingerprint,
)
from evals.store import DatasetError


# ---------------------------------------------------------------------------
# Chỉ số
# ---------------------------------------------------------------------------

def _check(status: str, key: str = "doc-a") -> dict:
    return {
        "marker": "[^1]", "occurrence": 1, "claim": "…",
        "cited_context_key": key, "supported_by_context_keys": [],
        "status": status, "explanation": "…",
    }


def test_precision_dung_cong_thuc_alce():
    ra = tong_hop_citation([_check("supported"), _check("supported"), _check("wrong_target")])
    assert ra["precision"] == pytest.approx(2 / 3)
    assert ra["count"] == 3


def test_ambiguous_dung_ngoai_ca_TU_LAN_MAU():
    """Bất biến quan trọng nhất của chỉ số: `ambiguous` không cứu ai và không hại ai.

    Cho vào tử ⇒ judge chọn `ambiguous` là precision tự đẹp lên. Cho vào mẫu ⇒ một câu trả lời đúng
    bị hạ điểm vì judge lười. Đứng ngoài cả hai, nhưng phải hiện ra để người đọc biết mẫu số đã mỏng.
    """
    khong_co = tong_hop_citation([_check("supported"), _check("unsupported")])
    co = tong_hop_citation([_check("supported"), _check("unsupported"), _check("ambiguous")])

    assert khong_co["precision"] == co["precision"] == pytest.approx(0.5)
    assert co["ambiguous"] == 1
    assert co["count"] == 3          # vẫn đếm đủ, chỉ không tham gia phép chia


def test_khong_co_trich_dan_nao_thi_precision_la_None_chu_khong_phai_0():
    """`None` = không áp dụng. `0.0` = dẫn sai hết. Lẫn hai thứ là kéo trung bình xuống oan."""
    ra = tong_hop_citation([])
    assert ra["precision"] is None
    assert ra["count"] == 0


def test_carry_chi_dem_trich_dan_tro_tang_danh_tinh():
    contexts = [
        {"key": "doc-noidung", "tier": TANG_NOI_DUNG},
        {"key": "doc-danhtinh", "tier": TANG_DANH_TINH},
    ]
    checks = [
        _check("supported", "doc-noidung"),
        _check("unsupported", "doc-danhtinh"),
        _check("supported", "doc-danhtinh"),
    ]
    ra = tong_hop_citation(checks, contexts)

    assert ra["precision"] == pytest.approx(2 / 3)
    assert ra["carry"]["count"] == 2
    assert ra["carry"]["precision"] == pytest.approx(0.5)


def test_khong_truyen_contexts_thi_carry_la_None():
    """Làn 37 ca vàng không có nguồn tầng danh tính nào ⇒ *không áp dụng*, không phải 0."""
    assert tong_hop_citation([_check("supported")])["carry"] is None


def test_gop_cong_so_dem_chu_khong_lay_trung_binh_cua_ti_le():
    """Một lượt dẫn 1 nguồn không được nặng bằng một lượt dẫn 3 nguồn — 3 nguồn mới là chỗ dễ sai."""
    mot = tong_hop_citation([_check("supported")])
    ba = tong_hop_citation([_check("wrong_target")] * 3)

    gop = gop_tong_hop([mot, ba])

    assert gop["precision"] == pytest.approx(0.25)       # 1/4, KHÔNG phải (1.0 + 0.0)/2
    assert gop["count"] == 4


# ---------------------------------------------------------------------------
# `_context_map` — tính chất no-op cho ca vàng
# ---------------------------------------------------------------------------

def test_context_map_khong_co_cite_index_thi_van_la_vi_tri():
    """🚨 Tính chất giữ cho 37 ca vàng không đổi một bit nào sau refactor."""
    case = {"contexts": [{"key": "a"}, {"key": "b"}, {"key": "c"}]}
    assert _context_map(case) == {1: "a", 2: "b", 3: "c"}


def test_context_map_doc_cite_index_roi_rac():
    case = {"contexts": [{"key": "a", "cite_index": 2},
                         {"key": "b", "cite_index": 7},
                         {"key": "c", "cite_index": 9}]}
    assert _context_map(case) == {2: "a", 7: "b", 9: "c"}


def test_context_map_tron_hai_cach_danh_so_thi_no_HAN():
    """Trộn là dựng ra lỗi im lặng: một nửa số đọc theo vị trí, nửa kia đọc theo số bền."""
    case = {"contexts": [{"key": "a", "cite_index": 2}, {"key": "b"}]}
    with pytest.raises(JudgeInfraError, match="trộn context"):
        _context_map(case)


def test_context_map_cite_index_lap_thi_no():
    case = {"contexts": [{"key": "a", "cite_index": 3}, {"key": "b", "cite_index": 3}]}
    with pytest.raises(JudgeInfraError, match="cite_index bị lặp"):
        _context_map(case)


def test_judge_fingerprint_cua_hai_lan_khac_nhau():
    """Sửa `CITATION_PROMPT` KHÔNG được phép làm baseline của làn 37 ca hết hiệu lực."""
    day_du = judge_fingerprint(JudgeConfig(api_key="x"))
    hep = citation_judge_fingerprint(JudgeConfig(api_key="x"))
    assert day_du["prompt_sha256"] != hep["prompt_sha256"]
    assert day_du["schema_sha256"] != hep["schema_sha256"]
    assert hep["prompt_version"] == "citation-judge-v1"


# ---------------------------------------------------------------------------
# Dựng case từ một lượt đã ghi
# ---------------------------------------------------------------------------

def _luot(**kw) -> dict:
    row = {
        "id": "11111111-1111-1111-1111-111111111111",
        "created_at": datetime(2026, 8, 14, tzinfo=timezone.utc),
        "query": "công thức Green ở đề nào?",
        "query_rewritten": None,
    }
    row.update(kw)
    return row


def _nguon(doc_id: str, cite_index, chunks) -> dict:
    return {
        "id": doc_id, "cite_index": cite_index, "chunks": chunks,
        "course": {"name": "Giải tích 3", "code": "MAT1043"},
        "ocr": {"exam_type": "Giữa kỳ"},
    }


def test_nguon_khong_con_doan_nao_thanh_TANG_DANH_TINH():
    """Đây là hình dạng mà `<nguon … da_doc='lượt trước' />` để lại trong sổ cái."""
    case = dung_ca_tu_luot(
        _luot(),
        [_nguon("aaaaaaaa-0000-0000-0000-000000000000", 7, []),
         _nguon("bbbbbbbb-0000-0000-0000-000000000000", 2, [{"content": "Phát biểu công thức Green."}])],
    )

    assert [c["cite_index"] for c in case["contexts"]] == [2, 7]   # xếp theo SỐ, không theo đầu vào
    theo_so = {c["cite_index"]: c for c in case["contexts"]}
    assert theo_so[2]["tier"] == TANG_NOI_DUNG
    assert theo_so[2]["content"] == "Phát biểu công thức Green."
    assert theo_so[7]["tier"] == TANG_DANH_TINH
    assert theo_so[7]["content"] is None


def test_nguon_chua_bao_gio_vao_prompt_thi_bi_loai():
    """`cite_index = None` ⇒ model chưa từng đọc ⇒ không `[^n]` nào trỏ tới được."""
    case = dung_ca_tu_luot(
        _luot(),
        [_nguon("aaaaaaaa-0000-0000-0000-000000000000", None, [{"content": "x"}]),
         _nguon("bbbbbbbb-0000-0000-0000-000000000000", 1, [{"content": "y"}])],
    )
    assert [c["cite_index"] for c in case["contexts"]] == [1]


def test_case_khong_bao_gio_mang_user_id():
    """Báo cáo đi kèm câu hỏi thật; định danh người hỏi không cần cho phép đo nào ở đây."""
    case = dung_ca_tu_luot(
        _luot(user_id="deadbeef-0000-0000-0000-000000000000"),
        [_nguon("aaaaaaaa-0000-0000-0000-000000000000", 1, [{"content": "x"}])],
    )
    assert "user_id" not in json.dumps(case)


def test_khoa_context_khong_ma_hoa_so_trich_dan():
    """Nhét `cite_index` vào tên khoá là mở đường tắt cho judge tự xác nhận chính nó."""
    case = dung_ca_tu_luot(
        _luot(), [_nguon("abcd1234-0000-0000-0000-000000000000", 7, [{"content": "x"}])]
    )
    assert case["contexts"][0]["key"] == "doc-abcd1234"


# ---------------------------------------------------------------------------
# Judge hẹp
# ---------------------------------------------------------------------------

_CASE = {
    "query": "Đề nào hỏi Green?",
    "history": [],
    "contexts": [
        {"key": "doc-green001", "cite_index": 7, "tier": TANG_NOI_DUNG, "content": "Phát biểu công thức Green."},
        {"key": "doc-carry002", "cite_index": 9, "tier": TANG_DANH_TINH, "content": None},
    ],
}
_ANSWER = "📚 Trong kho\nĐề từng hỏi công thức Green [^7]."


def _judgment(**overrides) -> dict:
    value = {
        "citation_checks": [{
            "marker": "[^7]", "occurrence": 1, "claim": "Đề từng hỏi công thức Green.",
            "cited_context_key": "doc-green001", "supported_by_context_keys": ["doc-green001"],
            "status": "supported", "explanation": "Nguồn chứa đúng câu hỏi này.",
        }],
        "hard_errors": [],
        "summary": "Đạt.",
    }
    value.update(overrides)
    return value


def _response(judgment: dict | None = None) -> dict:
    return {
        "id": "interaction_test", "status": "completed", "model": "gemini-3.5-flash",
        "steps": [{"type": "model_output",
                   "content": [{"type": "text", "text": json.dumps(judgment or _judgment(), ensure_ascii=False)}]}],
        "usage": {"total_input_tokens": 10, "total_output_tokens": 5, "total_tokens": 15},
    }


async def _chay(judgment: dict, case: dict = _CASE, answer: str = _ANSWER) -> dict:
    seen: dict = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=_response(judgment))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        ra = await judge_citations(case, answer, JudgeConfig(api_key="secret"), client=client)
    ra["_body"] = seen["body"]
    return ra


async def test_judge_hep_gui_dung_prompt_va_schema_rieng():
    ra = await _chay(_judgment())
    body = ra.pop("_body")

    assert body["system_instruction"] == CITATION_PROMPT
    assert body["response_format"]["schema"] == CITATION_JSON_SCHEMA
    # Không hỏi 6 chiều rubric: lượt thật không có đáp án vàng để chấm chúng.
    assert "dimensions" not in body["response_format"]["schema"]["properties"]
    assert ra["citation_checks"][0]["status"] == "supported"
    assert ra["hard_errors"] == []


async def test_marker_doc_theo_cite_index_chu_khong_theo_vi_tri():
    """`[^7]` phải khớp context có cite_index 7 — dù nó đứng ở vị trí THỨ NHẤT trong mảng."""
    sai = _judgment(citation_checks=[{
        **_judgment()["citation_checks"][0], "cited_context_key": "doc-carry002",
    }])
    with pytest.raises(JudgeInfraError, match="không ánh xạ đúng"):
        await _chay(sai)


async def test_unsupported_tro_tang_danh_tinh_thi_SUY_RA_unsupported_carry():
    """🚨 Ca Sergei Bodrov: model viết tiếp trên bằng chứng nó không còn nhìn thấy.

    Judge chỉ khai `unsupported_citation`; mã `unsupported_carry` do Python suy ra từ `tier` — luật
    cứng giữ thẩm quyền, model không được giao thêm một phán đoán nào nó không cần làm.
    """
    ra = await _chay(
        _judgment(
            citation_checks=[{
                "marker": "[^9]", "occurrence": 1, "claim": "Đề đó còn hỏi chuỗi Fourier.",
                "cited_context_key": "doc-carry002", "supported_by_context_keys": [],
                "status": "unsupported", "explanation": "Không nhìn thấy nội dung.",
            }],
            hard_errors=["unsupported_citation"],
        ),
        answer="📚 Trong kho\nĐề đó còn hỏi chuỗi Fourier [^9].",
    )
    assert ra["hard_errors"] == ["unsupported_carry", "unsupported_citation"]


async def test_unsupported_tro_tang_NOI_DUNG_thi_khong_suy_ra_carry():
    ra = await _chay(
        _judgment(
            citation_checks=[{
                **_judgment()["citation_checks"][0],
                "supported_by_context_keys": [], "status": "unsupported",
            }],
            hard_errors=["unsupported_citation"],
        )
    )
    assert ra["hard_errors"] == ["unsupported_citation"]


async def test_judge_hep_khong_duoc_tu_phat_ma_loi_suy_ra():
    """`unsupported_carry` là kết luận của Python. Judge khai nó ⇒ response sai schema."""
    with pytest.raises(JudgeInfraError, match="hard_errors sai schema"):
        await _chay(_judgment(hard_errors=["unsupported_carry"]))


# ---------------------------------------------------------------------------
# Fixture hiệu chuẩn
# ---------------------------------------------------------------------------

def test_bo_fixture_hieu_chuan_hop_le():
    manifest, fixtures = load_citation_fixtures()
    assert manifest["dataset_id"] == "citation-judge-calibration-v1"
    assert len(fixtures) == 7
    assert {f["id"] for f in fixtures if f["critical"]} == {
        "cit_wrong_target",
        "cit_carry_new_claim",
        "cit_ghep_thieu_ve",
        "cit_ghep_du_ve",
    }
    # Mỗi fixture kiểm đúng MỘT ranh giới ⇒ đúng một marker.
    assert all(len(f["expected_statuses"]) == 1 for f in fixtures)


def test_cap_fixture_claim_ghep_doi_xung():
    """06 và 07 chỉ được khác nhau ở SỐ được dẫn.

    Hai lần chạy 14/08 trên cùng dữ liệu cho 0.625 và 1.0 vì prompt không nói claim ghép nhiều
    thuộc tính thì xử ra sao. Cặp này khoá cả hai phía: 06 giữ luật đủ chặt để bắt lỗi gán thuộc
    tính, 07 giữ nó không chặt tới mức mọi claim ghép đều thành sai. Sửa lệch một trong hai file là
    biến cặp thành hai ca rời rạc và mất hẳn tính đối xứng đó, nên khoá tại đây.
    """
    _, fixtures = load_citation_fixtures()
    theo_id = {f["id"]: f for f in fixtures}
    thieu, du = theo_id["cit_ghep_thieu_ve"], theo_id["cit_ghep_du_ve"]

    assert thieu["contexts"] == du["contexts"]
    assert thieu["query"] == du["query"]
    assert thieu["candidate_answer"].replace("[^6]", "[^3]") == du["candidate_answer"]
    assert thieu["expected_statuses"] == ["wrong_target"]
    assert du["expected_statuses"] == ["supported"]


def test_fixture_tang_danh_tinh_khong_duoc_co_content(tmp_path):
    (tmp_path / "manifest.json").write_text(json.dumps({
        "schema_version": 1, "dataset_id": "x", "fixture_count": 1, "fixtures": ["a.json"],
    }), encoding="utf-8")
    (tmp_path / "a.json").write_text(json.dumps({
        "schema_version": 1, "id": "a", "critical": True, "query": "q", "history": [],
        "contexts": [{"key": "k", "cite_index": 1, "tier": "danh_tinh", "content": "có chữ"}],
        "candidate_answer": "x [^1]", "expected_statuses": ["supported"], "expected_error_types": [],
    }), encoding="utf-8")

    with pytest.raises(DatasetError, match="tầng danh tính không được có content"):
        load_citation_fixtures(directory=tmp_path)


def test_fixture_so_trang_thai_phai_khop_so_marker(tmp_path):
    (tmp_path / "manifest.json").write_text(json.dumps({
        "schema_version": 1, "dataset_id": "x", "fixture_count": 1, "fixtures": ["a.json"],
    }), encoding="utf-8")
    (tmp_path / "a.json").write_text(json.dumps({
        "schema_version": 1, "id": "a", "critical": True, "query": "q", "history": [],
        "contexts": [{"key": "k", "cite_index": 1, "tier": "noi_dung", "content": "x"}],
        "candidate_answer": "x [^1] y [^1]",
        "expected_statuses": ["supported"], "expected_error_types": [],
    }), encoding="utf-8")

    with pytest.raises(DatasetError, match="nhưng câu trả lời có 2 marker"):
        load_citation_fixtures(directory=tmp_path)
