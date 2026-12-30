"""
Sổ gọi Gemini ngoài chat (app/ai_usage.py, Đợt 18.1) — đường ghi THẬT, với Gemini giả.

Sai ở đây không nổ lỗi nào: sổ nuốt mọi lỗi của chính nó (cố ý — gắn nhãn không được hỏng vì sổ), nên một
thẻ người gọi đặt nhầm chỗ hay một câu INSERT lệch cột chỉ làm tab billing đọc ra 0 trong im lặng. Vì vậy
mỗi ca kiểm DÒNG SỔ được ghi, không chỉ kiểm endpoint trả 200.
"""

import io
import json
import uuid
from types import SimpleNamespace

import pytest
from PIL import Image

from app import ai_usage, embed_worker, labeling, llm_pool
from app.db import get_pool
from app.embedding import EMBED_DIM, EMBED_MODEL, EmbedResult
from tests.conftest import USER_ID, use_gemini_keys

_FAKE_JSON = '{"confidence": 0.5}'  # hợp lệ với ExamLabel, BookLabel lẫn CourseShortlist


class _FakeResp:
    def __init__(self):
        self.text = _FAKE_JSON
        self.parsed = None
        self.usage_metadata = SimpleNamespace(
            prompt_token_count=3100, candidates_token_count=250, thoughts_token_count=None,
        )


class _FakeModels:
    async def generate_content(self, **_kwargs):
        return _FakeResp()


class _FakeClient:
    aio = SimpleNamespace(models=_FakeModels())


@pytest.fixture(autouse=True)
def _rl_reset():
    from app.ratelimit import _buckets

    _buckets.clear()
    yield
    _buckets.clear()


@pytest.fixture(autouse=True)
async def _clean_ledger(conn):
    await conn.execute("DELETE FROM ai_usage")
    yield
    await conn.execute("DELETE FROM ai_usage")


@pytest.fixture
def fake_gemini(monkeypatch):
    use_gemini_keys(monkeypatch, "fake-key-for-test")
    monkeypatch.setattr(llm_pool, "get_client", lambda key: _FakeClient())
    monkeypatch.delenv("GEMINI_FAKE_503", raising=False)


def _jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "white").save(buf, format="JPEG")
    return buf.getvalue()


async def _ledger(conn):
    return await conn.fetch(
        "SELECT purpose, doc_type, model, user_id, document_id, input_tokens, output_tokens, "
        "thinking_tokens, items, input_chars FROM ai_usage ORDER BY created_at"
    )


# ── Gắn nhãn ──────────────────────────────────────────────────────────────────


async def test_label_stream_records_caller_doc_type_and_tokens(client, user_headers, conn, fake_gemini):
    """Đường upload thật của frontend. Thẻ người gọi đặt trong generator của StreamingResponse — đặt ở thân
    endpoint thì không bảo đảm lượt gọi Gemini còn thấy nó."""
    r = await client.post(
        "/api/documents/label/stream",
        headers=user_headers,
        files={"file": ("de-thi.jpg", _jpeg(), "image/jpeg")},
        data={"doc_type": "exam"},
    )
    assert r.status_code == 200
    events = [json.loads(line) for line in r.text.splitlines() if line]
    assert events[-1]["type"] == "result"
    assert events[-1]["result"]["confidence"] == 0.5

    rows = await _ledger(conn)
    assert len(rows) == 1
    row = rows[0]
    assert (row["purpose"], row["doc_type"], row["model"]) == ("label", "exam", labeling.MODEL)
    assert row["user_id"] == uuid.UUID(USER_ID)
    assert (row["input_tokens"], row["output_tokens"], row["thinking_tokens"]) == (3100, 250, None)
    assert row["document_id"] is None
    assert (row["items"], row["input_chars"]) == (None, None)


async def test_fallback_call_is_recorded_under_the_model_that_answered(
        client, user_headers, conn, fake_gemini, ngu_gia, monkeypatch):
    """Lượt dự phòng sau 503 chạy FALLBACK_MODEL, giá khác hẳn flash-lite: dòng sổ phải mang đúng model đó.
    GEMINI_FAKE_503=2: hai lượt flash-lite giả 503 (không gọi client, không ghi sổ), lượt ba là flash thật."""
    monkeypatch.setattr(llm_pool, "get_client", lambda key: _FakeClient())   # `ngu_gia` vừa thay nó
    monkeypatch.setenv("GEMINI_FAKE_503", "2")

    r = await client.post(
        "/api/documents/label/stream",
        headers=user_headers,
        files={"file": ("de-thi.jpg", _jpeg(), "image/jpeg")},
        data={"doc_type": "exam"},
    )
    events = [json.loads(line) for line in r.text.splitlines() if line]
    assert [e["delay"] for e in events if e["type"] == "retry"] == [2]
    assert events[-1]["result"]["confidence"] == 0.5

    rows = await _ledger(conn)
    assert [(r["purpose"], r["doc_type"], r["model"], r["user_id"]) for r in rows] == [
        ("label", "exam", labeling.FALLBACK_MODEL, uuid.UUID(USER_ID)),
    ]


async def test_call_without_caller_tag_records_null_caller(client, conn, fake_gemini):
    """Không có thẻ người gọi (như script) thì người gọi và loại tài liệu đều NULL; model là model được truyền."""
    label = await labeling.label_text(_FakeClient(), labeling.FALLBACK_MODEL, "import torch")
    assert label.confidence == 0.5

    rows = await _ledger(conn)
    assert [(r["purpose"], r["doc_type"], r["model"], r["user_id"]) for r in rows] == [
        ("label", None, labeling.FALLBACK_MODEL, None),
    ]


async def test_pick_course_records_its_own_purpose(client, user_headers, conn, fake_gemini):
    r = await client.post(
        "/api/documents/pick-course",
        headers=user_headers,
        json={"subjects": ["Giải tích"], "candidates": [{"code": "MAT1041", "name": "Giải tích 1"}]},
    )
    assert r.status_code == 200
    assert r.json() == {"courses": []}

    rows = await _ledger(conn)
    assert [(r["purpose"], r["doc_type"], r["model"], r["user_id"]) for r in rows] == [
        ("pick_course", None, labeling.MODEL, uuid.UUID(USER_ID)),
    ]
    assert (rows[0]["input_tokens"], rows[0]["output_tokens"]) == (3100, 250)


async def test_ledger_failure_does_not_break_labeling(client, user_headers, conn, fake_gemini, monkeypatch, caplog):
    monkeypatch.setattr(ai_usage, "_INSERT_GENERATION_SQL", "INSERT INTO ai_usage_missing (x) VALUES ($1)")

    r = await client.post(
        "/api/documents/label",
        headers=user_headers,
        files={"file": ("giao-trinh.jpg", _jpeg(), "image/jpeg")},
        data={"doc_type": "book"},
    )
    assert r.status_code == 200
    assert r.json()["confidence"] == 0.5
    # Lỗi phải thật sự xảy ra và được ghi log, không phải sổ lặng lẽ bị bỏ qua.
    assert "ai_usage.record_failed" in caplog.text
    assert await _ledger(conn) == []


# ── Embed chunk tài liệu ──────────────────────────────────────────────────────


async def test_embed_pending_records_chunks_and_chars_per_document(client, conn, monkeypatch):
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    contents = ["Câu 1. Tính tích phân", "Câu 2. Chứng minh", "abc"]
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, file_name) VALUES ($1, $2, 'exam', 'embed.pdf')",
        doc_id, course_id,
    )
    await conn.executemany(
        "INSERT INTO document_chunks (document_id, course_id, doc_type, chunk_index, content) "
        "VALUES ($1, $2, 'exam', $3, $4)",
        [(doc_id, course_id, i, content) for i, content in enumerate(contents)],
    )

    async def fake_embed_documents(texts):
        vector = [1.0] + [0.0] * (EMBED_DIM - 1)
        return [EmbedResult(values=vector, token_count=None, truncated=False) for _ in texts]

    monkeypatch.setattr(embed_worker, "embed_documents", fake_embed_documents)
    try:
        summary = await embed_worker.embed_pending(get_pool(), doc_id=doc_id)
        assert summary.embedded == 3

        rows = await _ledger(conn)
        assert [(r["purpose"], r["model"], r["document_id"], r["items"], r["input_chars"]) for r in rows] == [
            ("embed_document", EMBED_MODEL, doc_id, 3, sum(len(c) for c in contents)),
        ]
        assert (rows[0]["user_id"], rows[0]["input_tokens"], rows[0]["doc_type"]) == (None, None, None)
    finally:
        await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)
