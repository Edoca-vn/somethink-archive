"""
Hỏi AI trên trang tài liệu: `POST /api/documents/{id}/ai/chat` và `GET /api/documents/{id}/ai/conversation`
(`app/document_chat.py`, migration 093).

Gemini giả ở hai chỗ: `app.document_chat.embed_query` (ghi lại câu đem embed) và `app.document_chat.stream_answer`
(ghi lại lời nhắc, lịch sử, system prompt). Bản đọc dựng thẳng bằng SQL (`_ready_read`), không chạy `process`: đường
đọc đã có test riêng ở test_document_reads.py.

Những điều phải giữ, đừng xoá các ca khoá chúng:
  · **Mỗi lượt là một dòng `chat_answers`**: hạn mức, kho thưởng, 👍/👎 và billing chạy nguyên nhờ điều đó.
  · **/chat không bao giờ thấy hội thoại tài liệu**: không liệt kê, không đọc, không sửa, không xoá, không gửi tiếp,
    không đính kèm file.
  · **Điểm top 6 nằm trong sổ, không ra giao diện.**
  · **Hết hạn mức thì hạ cấp**: không gọi model sinh, vẫn hiện đoạn khớp nhất.
"""

import json
import math
import uuid

import pytest

from app import answering, budget, conversations
from app.embedding import EMBED_DIM, vec_literal
from tests.conftest import USER_ID
from tests.document_ai_fixtures import LINE, VEC, corpus_chunk, docs  # noqa: F401
from tests.pdf_samples import text_pdf

ANSWER = "Theo [^1], đạo hàm là giới hạn [^9]."


@pytest.fixture(autouse=True)
def _rl_reset():
    from app.ratelimit import _buckets

    _buckets.clear()
    yield
    _buckets.clear()


@pytest.fixture(autouse=True)
async def _clean(conn, user_in_db):
    """Phụ thuộc `user_in_db` để dọn sổ TRƯỚC khi xoá người dùng (`chat_answers.user_id` có FK)."""
    yield
    await conn.execute("DELETE FROM chat_feedback")
    await conn.execute("DELETE FROM contribution_reward_spend")
    await conn.execute("DELETE FROM chat_answers")
    await conn.execute("DELETE FROM chat_conversations")


@pytest.fixture
def embeds(monkeypatch):
    texts: list[str] = []

    async def fake(text):
        texts.append(text)
        return VEC

    monkeypatch.setattr("app.document_chat.embed_query", fake)
    return texts


@pytest.fixture
def gens(monkeypatch):
    """`stream_answer` giả, ghi lại mỗi lần gọi. `len(gens) == 0` là bằng chứng lượt hạ cấp không gọi model."""
    calls: list[dict] = []

    async def fake(query, khoi_nguon, history=None, *, system_instruction=None, user_prompt=None, **kw):
        calls.append({"query": query, "history": history, "system_instruction": system_instruction,
                      "user_prompt": user_prompt})
        yield {"type": "_model", "model": "test-model", "key_idx": 0}
        yield {"type": "delta", "text": "Theo [^1], đạo hàm"}
        yield {"type": "delta", "text": " là giới hạn [^9]."}
        yield {"type": "_meta", "model": "test-model", "prompt_tokens": 100, "output_tokens": 20, "ttft_ms": 50,
               "finish_reason": "STOP"}

    monkeypatch.setattr("app.document_chat.stream_answer", fake)
    return calls


def _vec(score: float) -> str:
    """Vector đơn vị có cosine đúng bằng `score` với `VEC`."""
    v = [0.0] * EMBED_DIM
    v[0], v[1] = score, math.sqrt(1 - score * score)
    return vec_literal(v)


async def _ready_read(conn, doc_id, chunks: list[tuple[str, float]]) -> uuid.UUID:
    """Bản đọc `ready`, đoạn thứ i nằm ở trang i+1, đề mục "Chương i+1", điểm cho trước."""
    ext = await conn.fetchval(
        "INSERT INTO document_read_extractions (document_id, version, extractor_version, chunker_version) "
        "VALUES ($1, 1, 1, 1) RETURNING id", doc_id,
    )
    for i, (content, score) in enumerate(chunks):
        await conn.execute(
            "INSERT INTO document_read_chunks (extraction_id, document_id, chunk_index, content, page_from, page_to, "
            "heading_path, source, embedding, embedded_at) "
            "VALUES ($1, $2, $3, $4, $5, $5, $6, 'text_layer', $7::vector, now())",
            ext, doc_id, i, content, i + 1, f"Chương {i + 1}", _vec(score),
        )
    await conn.execute(
        "INSERT INTO document_reads (document_id, status, page_count, active_extraction_id) VALUES ($1, 'ready', $2, $3)",
        doc_id, len(chunks), ext,
    )
    return ext


async def _corpus_doc(docs, conn) -> uuid.UUID:
    doc_id = await docs(doc_type="exam", data=b"x", file_name="Đề Giải tích 1")
    await corpus_chunk(conn, doc_id, 0, pages=(0,))
    await corpus_chunk(conn, doc_id, 1, pages=(1, 2))
    return doc_id


def _url(doc_id, tail: str = "/chat") -> str:
    return f"/api/documents/{doc_id}/ai{tail}"


async def _ask(client, doc_id, headers, query: str = "Đạo hàm là gì?", **body) -> list[dict]:
    r = await client.post(_url(doc_id), json={"query": query, **body}, headers=headers)
    assert r.status_code == 200, r.text
    return [json.loads(line) for line in r.text.strip().split("\n") if line.strip()]


def _ev(events: list[dict], kind: str) -> dict:
    for e in events:
        if e["type"] == kind:
            return e
    raise AssertionError(f"thiếu event {kind}: {[e['type'] for e in events]}")


async def _row(conn, answer_id: str):
    return await conn.fetchrow("SELECT * FROM chat_answers WHERE id = $1", uuid.UUID(answer_id))


# ── Một lượt hỏi ─────────────────────────────────────────────────────────────────────────────────


async def test_luot_dau_stream_du_event_va_ghi_so(client, conn, docs, user_headers, embeds, gens):
    doc_id = await _corpus_doc(docs, conn)

    events = await _ask(client, doc_id, user_headers)

    assert [e["type"] for e in events] == ["start", "excerpts", "delta", "delta", "done"]
    start, done = events[0], events[-1]
    assert start["mode"] == "generate" and start["budget"] is None
    assert _ev(events, "excerpts")["excerpts"] == [
        {"n": 1, "page_from": 1, "page_to": 1, "heading_path": "Câu 1"},
        {"n": 2, "page_from": 2, "page_to": 3, "heading_path": "Câu 2"},
    ]
    assert done["citations"] == [1] and done["dropped"] == [9] and done["finish_reason"] == "STOP"
    assert not any(k in json.dumps(events) for k in ("score", "candidates")), "điểm lộ ra giao diện"

    call = gens[0]
    assert call["system_instruction"] == answering.SYSTEM_PROMPT_DOCUMENT and call["history"] == []
    assert '<doan so="1" trang="1" muc="Câu 1">' in call["user_prompt"]
    assert 'so_trang="3"' in call["user_prompt"] and "TOÀN BỘ" in call["user_prompt"]
    assert embeds == ["Đạo hàm là gì?"]

    row = await _row(conn, done["answer_id"])
    assert row["prompt_variant"] == "tai_lieu" and row["mode"] == "generate" and row["used_vector"] is True
    assert row["source_ids"] == [doc_id] and row["context_ids"] == [doc_id]
    assert row["context_chunks"] is None and row["cite_map"] is None and row["query_rewritten"] is None
    assert row["answer"] == ANSWER and row["citations"] == [1] and row["dropped"] == [9]
    assert (row["prompt_tokens"], row["output_tokens"], row["model"]) == (100, 20, "test-model")
    assert str(row["conversation_id"]) == start["conversation_id"]

    snap = json.loads(row["document_excerpts"])
    assert snap["source"] == "corpus" and snap["extraction_id"] is None
    assert snap["whole"] is True and snap["min_sim"] == 0.63
    assert [c["chunk_index"] for c in snap["candidates"]] == [0, 1]
    assert snap["excerpts"][0]["content"].startswith("[Giải tích 1] Câu 1")

    conv = await conn.fetchrow("SELECT document_id, user_id FROM chat_conversations WHERE id = $1",
                               row["conversation_id"])
    assert conv["document_id"] == doc_id and str(conv["user_id"]) == USER_ID


async def test_luot_tiep_lich_su_tu_server_va_embed_ghep_cau_truoc(client, conn, docs, user_headers, embeds, gens):
    doc_id = await _corpus_doc(docs, conn)
    first = await _ask(client, doc_id, user_headers, "Đạo hàm là gì?")
    conv_id = first[0]["conversation_id"]

    second = await _ask(client, doc_id, user_headers, "Giải thích rõ hơn", conversation_id=conv_id)

    assert second[0]["conversation_id"] == conv_id
    assert embeds == ["Đạo hàm là gì?", "Đạo hàm là gì?\nGiải thích rõ hơn"]
    assert gens[1]["history"] == [{"role": "user", "content": "Đạo hàm là gì?"},
                                  {"role": "model", "content": ANSWER}]
    row = await _row(conn, _ev(second, "done")["answer_id"])
    assert row["query"] == "Giải thích rõ hơn"
    assert row["query_rewritten"] == "Đạo hàm là gì?\nGiải thích rõ hơn", "billing đếm embed theo cột này"


async def test_tai_lieu_lon_chon_doan_va_luu_diem_top6(client, conn, docs, user_headers, embeds, gens):
    # Mười đoạn × 1.500 ký tự > 12.000 ⇒ chọn. Hạng 1–2 (7, 2) luôn vào, hạng 3–4 (5, 0) đạt 0,63, hạng 5–6 (9, 4)
    # dưới ngưỡng thì không; láng giềng ±1 của 7 và 2 vừa đủ ngân sách.
    scores = {0: 0.64, 1: 0.3, 2: 0.85, 3: 0.2, 4: 0.55, 5: 0.70, 6: 0.15, 7: 0.9, 8: 0.1, 9: 0.60}
    doc_id = await docs(data=b"%PDF-1.4")
    ext = await _ready_read(conn, doc_id, [((f"Đoạn {i}. " + "x" * 1500)[:1500], scores[i]) for i in range(10)])

    events = await _ask(client, doc_id, user_headers)

    shown = _ev(events, "excerpts")["excerpts"]
    assert [e["n"] for e in shown] == list(range(1, 9))
    assert [e["page_from"] for e in shown] == [1, 2, 3, 4, 6, 7, 8, 9]
    prompt = gens[0]["user_prompt"]
    assert "MỘT PHẦN" in prompt and '<doan so="8" trang="9" muc="Chương 9">' in prompt

    snap = json.loads((await _row(conn, _ev(events, "done")["answer_id"]))["document_excerpts"])
    assert snap["whole"] is False and snap["source"] == "read" and snap["extraction_id"] == str(ext)
    cands = snap["candidates"]
    assert [c["chunk_index"] for c in cands] == [7, 2, 5, 0, 9, 4]
    assert [c["score"] for c in cands] == pytest.approx([0.9, 0.85, 0.70, 0.64, 0.60, 0.55], abs=1e-4)
    assert all(c["score"] == round(c["score"], 4) for c in cands)
    assert [e["chunk_index"] for e in snap["excerpts"]] == [0, 1, 2, 3, 5, 6, 7, 8]


# ── Hạn mức ──────────────────────────────────────────────────────────────────────────────────────


async def test_het_han_muc_ha_cap_khong_goi_model(client, conn, docs, user_headers, embeds, gens, monkeypatch):
    monkeypatch.setattr(budget, "NGAN_SACH_NGUOI_KY", 500)
    await conn.execute(
        "INSERT INTO chat_answers (user_id, query, used_vector, mode, prompt_tokens, output_tokens) "
        "VALUES ($1, 'bom', true, 'generate', 500, 0)", uuid.UUID(USER_ID),
    )
    doc_id = await docs(data=b"%PDF-1.4")
    await _ready_read(conn, doc_id, [(f"Nội dung đoạn {i}.", s) for i, s in enumerate([0.2, 0.9, 0.5, 0.7, 0.1])])

    events = await _ask(client, doc_id, user_headers)

    assert [e["type"] for e in events] == ["start", "excerpts", "notice", "done"]
    assert events[0]["mode"] == "list" and events[0]["budget"] == "nguoi"
    shown = _ev(events, "excerpts")["excerpts"]
    assert [(e["n"], e["page_from"]) for e in shown] == [(1, 2), (2, 4), (3, 3)], "3 đoạn khớp nhất, theo hạng"
    assert shown[0]["content"] == "Nội dung đoạn 1."
    assert "các đoạn trong tài liệu" in _ev(events, "notice")["message"]
    assert gens == [], "hết hạn mức mà model sinh vẫn được gọi"
    assert len(embeds) == 1

    row = await _row(conn, _ev(events, "done")["answer_id"])
    assert row["mode"] == "list" and row["error"] == "budget:nguoi" and row["prompt_variant"] is None
    assert row["used_vector"] is True and row["prompt_tokens"] is None and row["context_ids"] == []
    snap = json.loads(row["document_excerpts"])
    assert snap["whole"] is False and len(snap["candidates"]) == 5 and len(snap["excerpts"]) == 3

    turn = (await client.get(_url(doc_id, "/conversation"), headers=user_headers)).json()["turns"][0]
    assert turn["mode"] == "list" and turn["budget"] == "nguoi" and turn["notice"]
    assert turn["excerpts"][0]["content"] == "Nội dung đoạn 1."


@pytest.fixture
async def reward_bank(conn, user_in_db):
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, file_name, uploaded_by) VALUES ($1, $2, 'exam', 'de.pdf', $3)",
        doc_id, course_id, user_in_db,
    )
    await conn.execute(
        "INSERT INTO contribution_reward_grants (document_id, user_id, tier, reason, granted_tokens) "
        "VALUES ($1, $2, 'full', 'new_complete_metadata', 5000)",
        doc_id, user_in_db,
    )
    yield 5000
    await conn.execute("DELETE FROM contribution_reward_spend WHERE user_id = $1", user_in_db)
    await conn.execute("DELETE FROM contribution_reward_grants WHERE document_id = $1", doc_id)
    await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


async def test_kho_thuong_bi_tru_cung_luot(client, conn, docs, user_headers, embeds, gens, reward_bank):
    doc_id = await _corpus_doc(docs, conn)

    done = _ev(await _ask(client, doc_id, user_headers), "done")

    assert done["han_muc"]["thuong"]["so_du"] == reward_bank - 120
    spend = await conn.fetchrow("SELECT so_token, answer_id FROM contribution_reward_spend WHERE user_id = $1",
                                uuid.UUID(USER_ID))
    assert spend["so_token"] == 120 and str(spend["answer_id"]) == done["answer_id"]


# ── Hội thoại ────────────────────────────────────────────────────────────────────────────────────


async def test_chat_khong_thay_hoi_thoai_tai_lieu(client, conn, docs, user_headers, embeds, gens):
    doc_id = await _corpus_doc(docs, conn)
    cid = (await _ask(client, doc_id, user_headers))[0]["conversation_id"]

    listed = (await client.get("/api/chat/conversations", headers=user_headers)).json()
    assert cid not in [c["id"] for c in listed["conversations"] + listed["pinned"]]
    assert (await client.get(f"/api/chat/conversations/{cid}", headers=user_headers)).status_code == 404
    patch = await client.patch(f"/api/chat/conversations/{cid}", json={"pinned": True}, headers=user_headers)
    assert patch.status_code == 404
    assert (await client.delete(f"/api/chat/conversations/{cid}", headers=user_headers)).status_code == 404
    assert await conn.fetchval("SELECT deleted_at FROM chat_conversations WHERE id = $1", uuid.UUID(cid)) is None
    r = await client.post("/api/chat", json={"query": "đạo hàm", "conversation_id": cid}, headers=user_headers)
    assert r.status_code == 404
    up = await client.post("/api/chat/attachments", headers=user_headers, data={"conversation_id": cid},
                           files={"file": ("a.pdf", text_pdf([[LINE] * 3]), "application/pdf")})
    assert up.status_code == 404
    assert (await client.get(f"/api/chat/attachments?conversation_id={cid}", headers=user_headers)).status_code == 404


async def test_mo_lai_cuoc_gan_nhat_va_cham_diem(client, conn, docs, user_headers, embeds, gens):
    doc_id = await _corpus_doc(docs, conn)
    assert (await client.get(_url(doc_id, "/conversation"), headers=user_headers)).json() == {"id": None, "turns": []}

    old = (await _ask(client, doc_id, user_headers, "Câu cuộc cũ"))[0]["conversation_id"]
    new_events = await _ask(client, doc_id, user_headers, "Câu cuộc mới")   # không gửi id ⇒ cuộc mới (nút ✎)
    new = new_events[0]["conversation_id"]
    assert new != old

    body = (await client.get(_url(doc_id, "/conversation"), headers=user_headers)).json()
    assert body["id"] == new and [t["query"] for t in body["turns"]] == ["Câu cuộc mới"]
    turn = body["turns"][0]
    assert turn["answer"] == ANSWER and turn["citations"] == [1] and turn["feedback"] is None
    assert turn["excerpts"][0] == {"n": 1, "page_from": 1, "page_to": 1, "heading_path": "Câu 1"}
    assert turn["failed"] is False and turn["interrupted"] is False and turn["budget"] is None
    assert not any(k in json.dumps(body) for k in ("score", "candidates", "content"))

    fb = await client.post("/api/chat/feedback", json={"answer_id": turn["answer_id"], "sentiment": "up"},
                           headers=user_headers)
    assert fb.status_code == 200, fb.text
    body = (await client.get(_url(doc_id, "/conversation"), headers=user_headers)).json()
    assert body["turns"][0]["feedback"]["sentiment"] == "up"


async def test_hoi_thoai_khac_tai_lieu_hoac_cua_chat_la_404(client, conn, docs, user_headers, embeds, gens):
    doc_a = await _corpus_doc(docs, conn)
    doc_b = await _corpus_doc(docs, conn)
    cid = (await _ask(client, doc_a, user_headers))[0]["conversation_id"]
    chat_cid = await conversations.tao(conn, USER_ID, "hội thoại /chat")

    for doc_id, conv in ((doc_b, cid), (doc_a, str(chat_cid)), (doc_a, "rac")):
        r = await client.post(_url(doc_id), json={"query": "Hỏi tiếp", "conversation_id": conv}, headers=user_headers)
        assert r.status_code == 404, (doc_id, conv)
    assert len(gens) == 1


# ── Cửa vào ──────────────────────────────────────────────────────────────────────────────────────


async def test_chua_doc_xong_hoac_khong_doc_duoc_la_409(client, conn, docs, user_headers, embeds, gens):
    book = await docs(data=b"%PDF-1.4")          # chưa ai mở panel ⇒ chưa có bản đọc
    link = await docs(doc_type="link")
    updating = await docs(doc_type="exam", data=b"x")
    await corpus_chunk(conn, updating, 0, embedded=False)

    for doc_id in (book, link, updating):
        r = await client.post(_url(doc_id), json={"query": "Đạo hàm là gì?"}, headers=user_headers)
        assert r.status_code == 409, r.text
    assert embeds == [] and gens == []


async def test_khach_va_tai_lieu_da_xoa(client, conn, docs, user_headers, embeds, gens):
    doc_id = await _corpus_doc(docs, conn)
    assert (await client.post(_url(doc_id), json={"query": "Hỏi"})).status_code == 401
    assert (await client.get(_url(doc_id, "/conversation"))).status_code == 401

    await conn.execute("UPDATE documents SET deleted_at = now() WHERE id = $1", doc_id)
    assert (await client.post(_url(doc_id), json={"query": "Hỏi"}, headers=user_headers)).status_code == 404
    assert (await client.get(_url(doc_id, "/conversation"), headers=user_headers)).status_code == 404
    assert (await client.post(_url(doc_id), json={"query": "  "}, headers=user_headers)).status_code == 400
