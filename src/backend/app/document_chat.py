"""
Hỏi AI trên trang tài liệu /documents/{id} (migration 093): một lượt hỏi, từ chọn đoạn tới ghi sổ. Cửa HTTP mỏng ở
`routes/document_ai.py`.

Đường RIÊNG, không đi qua `routes/chat.py`: không truy hồi kho, không viết lại câu hỏi, không số bền. Nhưng mỗi lượt
vẫn là một dòng `chat_answers` như /chat, nên hạn mức (`budget`), kho thưởng, 👍/👎 (`POST /api/chat/feedback`) và
billing chạy nguyên, không sửa gì.

  · Chữ của tài liệu: `document_reader.score_chunks` (chunk kho hoặc bản đọc riêng), chọn bằng
    `attachment_context.select_chunks` với ngân sách `CONTEXT_CHARS`. Tài liệu không quá ngân sách thì đưa trọn.
  · Lịch sử đọc từ sổ của chính hội thoại, phía server; client không gửi `history`.
  · LUÔN embed câu hỏi, kể cả tài liệu nhỏ đưa trọn và lượt hết hạn mức: billing đếm embed theo `used_vector`, lượt
    hạ cấp cần điểm để chọn đoạn khớp nhất, và snapshot cần điểm top 6.
  · Câu đem embed = câu hỏi trước + câu này: câu hỏi tiếp kiểu "giải thích rõ hơn" tự nó không khớp đoạn nào. Câu đó
    lưu ở `query_rewritten` để billing đếm đúng số ký tự đã embed.
  · Hết hạn mức thì HẠ CẤP chứ không chặn: không gọi model, hiện `DOWNGRADE_EXCERPTS` đoạn khớp nhất kèm câu báo
    viết riêng cho panel. Dòng sổ `mode='list'`, `error='budget:…'`, như /chat.

🚨 Snapshot `chat_answers.document_excerpts` (`build_snapshot`) lưu cả điểm top 6 (`candidates`), để sau này đo lại
ngưỡng `attachment_context.ATTACH_MIN_SIM` trên câu hỏi thật: ngưỡng đó đo trên file đính kèm, CHƯA đo trên chunk kho
hay chunk bản đọc. Điểm chỉ nằm trong sổ, không bao giờ ra giao diện (`public_excerpts`).
"""

import asyncio
import contextlib
import json
import logging
import time
import uuid
from datetime import datetime
from typing import AsyncIterator, Optional
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from . import attachment_context, budget, conversations, document_reader
from .answering import (
    MAX_HISTORY_TURNS,
    SYSTEM_PROMPT_DOCUMENT,
    build_document_block,
    build_document_prompt,
    stream_answer,
    tach_citation,
)
from .db import get_pool
from .embedding import EMBED_DIM, embed_query, vec_literal
from .ratelimit import enforce

logger = logging.getLogger("app.document_chat")

# Ngân sách chữ của tài liệu trong MỘT lượt; tài liệu không quá mức này thì đưa trọn. Bằng trần cũ của khối <nguon>
# ở /chat (`answering.SAN_NGUON_MOI`), tức một lượt panel không đắt hơn một lượt /chat.
CONTEXT_CHARS = 12_000
DOWNGRADE_EXCERPTS = 3
MAX_QUERY_CHARS = 1000       # như /chat: gemini-embedding-001 nhận ~2048 token

# Tần suất: xô riêng cho cửa này, và xô `chatgen` DÙNG CHUNG với /chat để hai cửa không cộng dồn thành gấp đôi.
RATE_PER_HOUR = 100
GEN_PER_HOUR = 30


def clean_query(raw: Optional[str]) -> str:
    """Kiểm câu hỏi TRƯỚC giới hạn tần suất, như `routes/chat.py::_lam_sach`: gõ nhầm câu rỗng không đốt suất."""
    q = (raw or "").strip()
    if not q:
        raise HTTPException(400, "Câu hỏi không được để trống.")
    if len(q) > MAX_QUERY_CHARS:
        raise HTTPException(400, f"Câu hỏi quá dài (tối đa {MAX_QUERY_CHARS} ký tự).")
    return q


# ── Hàm thuần ────────────────────────────────────────────────────────────────────────────────────


def _rank(rows: list[dict]) -> list[dict]:
    # Ổn định: hai đoạn bằng điểm thì đoạn đứng trước trong tài liệu xếp trước, như `select_chunks`.
    return sorted(rows, key=lambda r: r["score"] if r["score"] is not None else -1.0, reverse=True)


def build_snapshot(source: str, extraction_id, scored_rows: list[dict], picked: list[dict], *, whole: bool) -> dict:
    """Snapshot `chat_answers.document_excerpts` của một lượt, cả lượt thường lẫn lượt hạ cấp.

    `scored_rows`: mọi đoạn đã chấm (`document_reader.score_chunks`), `candidates` lấy thẳng từ đây nên không tốn
    thêm truy vấn hay lời gọi embed nào. `picked`: đoạn đã đưa vào prompt hoặc đã hiện, đúng thứ tự đã đưa, có
    `content` (`document_reader.load_chunks`); số `n` cấp 1..k theo thứ tự đó. `whole`: tài liệu được đưa trọn, ngưỡng
    không áp. `min_sim` ghi ngưỡng đang dùng để đổi ngưỡng sau này vẫn biết từng dòng chạy theo số nào.
    """
    return {
        "source": source,
        "extraction_id": str(extraction_id) if extraction_id else None,
        "whole": whole,
        "min_sim": attachment_context.ATTACH_MIN_SIM,
        "candidates": [
            {"chunk_index": r["chunk_index"],
             "score": round(float(r["score"]), 4) if r["score"] is not None else None}
            for r in _rank(scored_rows)[:attachment_context.ATTACH_TOPK]
        ],
        "excerpts": [
            {"n": n, "chunk_index": c["chunk_index"], "page_from": c["page_from"], "page_to": c["page_to"],
             "heading_path": c["heading_path"], "content": c["content"]}
            for n, c in enumerate(picked, 1)
        ],
    }


def public_excerpts(snapshot: Optional[dict], *, with_content: bool = False) -> list[dict]:
    """Đoạn của snapshot cho giao diện: số và trang để vẽ chip, `content` chỉ khi lượt hạ cấp (đoạn chính là câu
    trả lời). Không bao giờ có điểm hay `candidates`."""
    keys = ("n", "page_from", "page_to", "heading_path") + (("content",) if with_content else ())
    return [{k: e.get(k) for k in keys} for e in (snapshot or {}).get("excerpts") or []]


def downgrade_notice(qua_han: Optional[str], hm: Optional[dict] = None) -> str:
    """Câu báo của lượt hạ cấp. Ba nhánh của `budget.ly_do_nguoi_doc`, nhưng nói về ĐOẠN TÀI LIỆU hiện kèm chứ không
    về "tài liệu bên dưới" của /chat. `hm` None (đọc lại lịch sử) ⇒ không biết chuyện suất rút kho, bỏ nhánh đó."""
    thuong = (hm or {}).get("thuong") or {}
    if thuong.get("so_du", 0) > 0 and thuong.get("con_hom_nay", 0) <= 0:
        why = "Bạn đã dùng hết suất rút kho đóng góp hôm nay; suất mới đặt lại vào nửa đêm nay."
    elif qua_han == "chung":
        why = "Hôm nay hệ thống đã dùng hết hạn mức trả lời tự động; mời quay lại vào ngày mai."
    else:
        ke_tiep = budget.ky_ke_tiep(datetime.now(ZoneInfo(budget.MUI_GIO)).date())
        why = ("Bạn đã dùng hết hạn mức miễn phí và kho thưởng điểm-đóng-góp; hạn mức miễn phí đặt lại đầu kỳ sau "
               f"({ke_tiep.strftime('%d/%m/%Y')}).")
    return f"{why} AI chưa trả lời được câu này, đây là các đoạn trong tài liệu khớp câu hỏi nhất."


def _not_ready(state: dict) -> str:
    status = state["status"]
    if status == "updating":
        return "Tài liệu đang được cập nhật, mời hỏi lại sau ít phút."
    if status == "unsupported":
        return "AI chưa đọc được loại tài liệu này."
    if status == "failed":
        return "AI chưa đọc được tài liệu này."
    return "AI đang đọc tài liệu, mời đợi một chút."


# ── SQL ──────────────────────────────────────────────────────────────────────────────────────────

_OWN_SQL = """
SELECT 1 FROM chat_conversations
WHERE id = $1 AND user_id = $2 AND document_id = $3 AND deleted_at IS NULL
"""

# Cuộc gần nhất = lượt cuối mới nhất. Hội thoại rỗng (lượt đầu hỏng trước khi ghi sổ) vô hình, như `_CUOC_SQL`.
_LATEST_SQL = """
SELECT c.id
FROM chat_conversations c
JOIN LATERAL (SELECT max(a.created_at) AS last_at FROM chat_answers a WHERE a.conversation_id = c.id) s
  ON s.last_at IS NOT NULL
WHERE c.user_id = $1 AND c.document_id = $2 AND c.deleted_at IS NULL
ORDER BY s.last_at DESC
LIMIT 1
"""

_HISTORY_SQL = """
SELECT query, answer FROM chat_answers
WHERE conversation_id = $1
ORDER BY created_at DESC
LIMIT $2
"""

_TURNS_SQL = """
SELECT a.id, a.query, a.answer, a.citations, a.dropped, a.mode, a.error, a.finish_reason, a.document_excerpts,
       a.created_at, f.sentiment, f.reasons, f.comment
FROM chat_answers a
LEFT JOIN chat_feedback f ON f.answer_id = a.id AND f.created_by = $2
WHERE a.conversation_id = $1
ORDER BY a.created_at
LIMIT $3
"""

# `filters`, `cite_map`, `context_chunks` và các cột viết lại để NULL: lượt tài liệu không có chúng (COMMENT ở 093).
_LOG_SQL = """
INSERT INTO chat_answers (
  id, user_id, conversation_id, query, query_rewritten, used_vector, mode, source_ids, context_ids,
  answer, citations, dropped, model, prompt_tokens, output_tokens, ttft_ms, latency_ms, error,
  finish_reason, prompt_variant, document_excerpts
) VALUES (
  $1::uuid, $2::uuid, $3::uuid, $4, $5, true, $6, $7::uuid[], $8::uuid[],
  $9, $10::int[], $11::int[], $12, $13, $14, $15, $16, $17,
  $18, $19, $20::jsonb
)
"""


# ── Hội thoại ────────────────────────────────────────────────────────────────────────────────────


async def check_conversation(conn, conv_id: str, user_id: uuid.UUID, document_id: uuid.UUID) -> Optional[uuid.UUID]:
    """Hội thoại của đúng người, đúng tài liệu, chưa xoá → UUID, không thì None. Mọi ca hỏng cùng một câu 404, như
    `conversations.kiem_chu` (hàm đó lại từ chối mọi hội thoại gắn tài liệu)."""
    try:
        cid = uuid.UUID(conv_id)
    except (ValueError, AttributeError, TypeError):
        return None
    return cid if await conn.fetchval(_OWN_SQL, cid, user_id, document_id) else None


async def _history(conn, conv_id: uuid.UUID) -> tuple[list[dict], Optional[str]]:
    """→ (lịch sử cho `stream_answer`, câu hỏi gần nhất). Lượt không có câu trả lời (hạ cấp, hỏng) không vào lịch sử
    nhưng câu hỏi của nó vẫn là "câu trước" khi embed."""
    rows = list(reversed(await conn.fetch(_HISTORY_SQL, conv_id, MAX_HISTORY_TURNS)))
    history: list[dict] = []
    for r in rows:
        if r["answer"]:
            history += [{"role": "user", "content": r["query"]}, {"role": "model", "content": r["answer"]}]
    return history, (rows[-1]["query"] if rows else None)


def _turn(r) -> dict:
    snap = conversations._jsonb(r["document_excerpts"])
    code = conversations._budget(r["error"])
    return {
        "answer_id": str(r["id"]),
        "query": r["query"],
        "answer": r["answer"],
        "citations": list(r["citations"]),
        "dropped": list(r["dropped"]),
        "mode": r["mode"],
        "finish_reason": r["finish_reason"],
        # Lượt hạ cấp hiện lại đúng các đoạn đã hiện lúc hỏi, kèm nội dung.
        "excerpts": public_excerpts(snap, with_content=r["mode"] == "list"),
        "budget": code,
        "notice": downgrade_notice(code) if code else None,
        "interrupted": r["error"] == "client_disconnected",
        # Lượt sinh không ra chữ nào: lỗi model hoặc lỗi nội bộ. Không phơi thông điệp thô, như `conversations.luot_cua`.
        "failed": r["mode"] == "generate" and not r["answer"] and r["error"] != "client_disconnected",
        "feedback": {
            "sentiment": r["sentiment"], "reasons": list(r["reasons"] or []), "comment": r["comment"],
        } if r["sentiment"] else None,
        "created_at": r["created_at"].isoformat(),
    }


async def load_conversation(conn, user_id: uuid.UUID, document_id: uuid.UUID) -> dict:
    """Cuộc gần nhất của người này trên tài liệu này → `{id, turns}`; chưa có thì `{id: None, turns: []}`."""
    conv_id = await conn.fetchval(_LATEST_SQL, user_id, document_id)
    if conv_id is None:
        return {"id": None, "turns": []}
    rows = await conn.fetch(_TURNS_SQL, conv_id, user_id, conversations.MAX_LUOT)
    return {"id": str(conv_id), "turns": [_turn(r) for r in rows]}


# ── Một lượt hỏi ─────────────────────────────────────────────────────────────────────────────────


async def _embed(text: str) -> str:
    try:
        vec = await embed_query(text)
    except Exception as e:
        logger.warning("document_chat.embed_failed: %s", e)
        raise HTTPException(503, "Không tạo được vector cho câu hỏi (AI đang quá tải). Vui lòng thử lại sau.")
    if vec is None:
        raise HTTPException(503, "Chưa cấu hình GEMINI_API_KEY — không hỏi được AI.")
    if len(vec) != EMBED_DIM:
        raise HTTPException(500, f"Chiều vector câu hỏi ({len(vec)}) lệch cấu hình ({EMBED_DIM}).")
    return vec_literal(vec)


async def prepare_turn(doc: dict, user: dict, q: str, conversation_id: Optional[str]) -> dict:
    """Mọi phép kiểm và mọi việc tốn mạng trước khi stream: tần suất, bản đọc `ready`, hạn mức, quyền với hội thoại,
    embed, chọn đoạn, tạo hội thoại. Lỗi ra `HTTPException` khi HTTP status còn đổi được (như `chat_answer`).

    Hai lần acquire, lời gọi embed nằm GIỮA chứ không trong: không giữ suất pool xuyên qua mạng."""
    enforce(f"docai:{user['sub']}", RATE_PER_HOUR, 3600)
    uid = uuid.UUID(user["sub"])
    conv_id: Optional[uuid.UUID] = None
    history: list[dict] = []
    prev_query: Optional[str] = None
    async with get_pool().acquire() as conn:
        state = await document_reader.read_state(conn, doc)
        if state["status"] != "ready":
            raise HTTPException(409, _not_ready(state))
        hm = await budget.tinh_han_muc(conn, user)
        if conversation_id is not None:
            conv_id = await check_conversation(conn, conversation_id, uid, doc["id"])
            if conv_id is None:
                raise HTTPException(404, "Không tìm thấy hội thoại.")
            history, prev_query = await _history(conn, conv_id)

    qua_han = hm["qua_han"]
    mode = "generate" if qua_han is None else "list"
    if mode == "generate":
        enforce(f"chatgen:{user['sub']}", GEN_PER_HOUR, 3600)
    embed_text = f"{prev_query}\n{q}" if prev_query else q
    vec_lit = await _embed(embed_text)

    source = state["source"]
    async with get_pool().acquire() as conn:
        scored = await document_reader.score_chunks(conn, doc["id"], source, vec_lit)
        if mode == "generate":
            whole = sum(r["n_chars"] for r in scored) <= CONTEXT_CHARS
            chosen = attachment_context.select_chunks(scored, budget=CONTEXT_CHARS, small_total=CONTEXT_CHARS)
        else:
            whole = False
            chosen = _rank(scored)[:DOWNGRADE_EXCERPTS]
        picked = await document_reader.load_chunks(conn, source, [r["id"] for r in chosen]) if chosen else []
        # Tạo hội thoại SAU mọi phép kiểm, kể cả lượt hạ cấp: người dùng đã thấy các đoạn nên lượt đó thuộc về cuộc.
        if conv_id is None:
            conv_id = await conversations.tao(conn, user["sub"], q, document_id=doc["id"])

    snapshot = build_snapshot(source, picked[0]["extraction_id"] if picked else None, scored, picked, whole=whole)
    row = {
        # Sinh id trước để `done` mang được `answer_id` cho 👍/👎, dù dòng sổ chỉ ghi trong `finally`.
        "id": uuid.uuid4(), "user_id": user["sub"], "conversation_id": conv_id,
        "query": q, "query_rewritten": embed_text if embed_text != q else None,
        "mode": mode, "source_ids": [doc["id"]],
        # Lượt hạ cấp không đưa gì cho model đọc.
        "context_ids": [doc["id"]] if mode == "generate" else [],
        "answer": None, "citations": [], "dropped": [], "model": None,
        "prompt_tokens": None, "output_tokens": None, "ttft_ms": None, "latency_ms": None,
        "error": f"budget:{qua_han}" if qua_han else None, "finish_reason": None,
        "prompt_variant": "tai_lieu" if mode == "generate" else None,
        "document_excerpts": snapshot,
    }
    return {"row": row, "hm": hm, "history": history, "whole": whole,
            "doc": {**doc, "page_count": state["page_count"]}}


async def record_turn(row: dict, hm: dict) -> None:
    """Ghi dòng `chat_answers` rồi trừ kho thưởng trong CÙNG transaction, theo `routes/chat.py::_ghi_log` (INSERT
    trước vì `contribution_reward_spend.answer_id` có FK). Nuốt lỗi như ở đó: câu trả lời đã gửi đi thì không được
    hỏng ngược; `document_chat.log_failed` trong log là dấu hiệu đáng đi xem."""
    kho_tru = budget.tinh_kho_tru(hm, row["prompt_tokens"] or 0, row["output_tokens"] or 0)
    try:
        async with get_pool().acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    _LOG_SQL,
                    row["id"], row["user_id"], row["conversation_id"], row["query"], row["query_rewritten"],
                    row["mode"], row["source_ids"], row["context_ids"],
                    row["answer"], row["citations"], row["dropped"], row["model"],
                    row["prompt_tokens"], row["output_tokens"], row["ttft_ms"], row["latency_ms"], row["error"],
                    row["finish_reason"], row["prompt_variant"],
                    json.dumps(row["document_excerpts"], ensure_ascii=False),
                )
                if kho_tru > 0:
                    await budget.ghi_kho_tru(conn, row["user_id"], row["id"], kho_tru)
    except Exception as e:
        logger.warning("document_chat.log_failed: %s", e)


def _line(ev: dict) -> str:
    return json.dumps(ev, ensure_ascii=False) + "\n"


async def stream_turn(turn: dict) -> AsyncIterator[str]:
    """NDJSON của một lượt: `start` → `excerpts` → (`notice` | `delta`* `retry`* `error`?) → `done`.

    Event nội bộ `_model`/`_meta` của `stream_answer` bị lọc ở đây như `routes/chat.py`. Dòng sổ ghi trong `finally`
    qua `asyncio.shield`, để người dùng đóng tab giữa chừng vẫn còn dòng (và vẫn bị tính token)."""
    row, hm = turn["row"], turn["hm"]
    snapshot = row["document_excerpts"]
    qua_han = hm["qua_han"]
    t0 = time.monotonic()
    parts: list[str] = []
    try:
        yield _line({"type": "start", "conversation_id": str(row["conversation_id"]), "mode": row["mode"],
                     "budget": qua_han})
        yield _line({"type": "excerpts",
                     "excerpts": public_excerpts(snapshot, with_content=row["mode"] == "list")})
        if row["mode"] == "list":
            yield _line({"type": "notice", "message": downgrade_notice(qua_han, hm)})
        else:
            prompt = build_document_prompt(build_document_block(turn["doc"], snapshot["excerpts"]),
                                           row["query"], turn["whole"])
            async for ev in stream_answer(row["query"], "", turn["history"],
                                          system_instruction=SYSTEM_PROMPT_DOCUMENT, user_prompt=prompt):
                if ev["type"] == "_meta":
                    row.update({k: ev[k] for k in
                                ("model", "prompt_tokens", "output_tokens", "ttft_ms", "finish_reason")})
                    continue
                if ev["type"] == "_model":
                    row["model"] = ev["model"]
                    continue
                if ev["type"] == "delta":
                    parts.append(ev["text"])
                elif ev["type"] == "error":
                    row["error"] = ev["message"]
                yield _line(ev)
            answer = "".join(parts)
            row["answer"] = answer or None
            # Số hợp lệ là đúng 1..k của lượt này: không có số bền, không có tầng danh tính.
            row["citations"], row["dropped"] = tach_citation(answer, {e["n"] for e in snapshot["excerpts"]})
        yield _line({
            "type": "done", "answer_id": str(row["id"]), "citations": row["citations"], "dropped": row["dropped"],
            "finish_reason": row["finish_reason"],
            # Cộng tại chỗ, không đọc lại DB: dòng sổ của lượt này ghi SAU `done` (xem `budget.cong_luot`).
            "han_muc": budget.rut_gon(budget.cong_luot(hm, row["prompt_tokens"] or 0, row["output_tokens"] or 0)),
        })
    except asyncio.CancelledError:
        row["error"] = row["error"] or "client_disconnected"
        row["answer"] = "".join(parts) or None
        raise
    except Exception as e:
        logger.exception("document_chat.stream_failed: %s", e)
        row["error"] = f"{type(e).__name__}: {e}"
        row["answer"] = "".join(parts) or None
        yield _line({"type": "error", "message": "Lỗi nội bộ khi trả lời."})
    finally:
        row["latency_ms"] = int((time.monotonic() - t0) * 1000)
        logger.info(
            "document_chat.turn conv=%s doc=%s mode=%s source=%s whole=%s excerpts=%d ttft_ms=%s model=%s error=%s",
            row["conversation_id"], row["source_ids"][0], row["mode"], snapshot["source"], snapshot["whole"],
            len(snapshot["excerpts"]), row["ttft_ms"] if row["ttft_ms"] is not None else "-", row["model"] or "-",
            json.dumps(row["error"][:80], ensure_ascii=False) if row["error"] else "-",
        )
        task = asyncio.create_task(record_turn(row, hm))
        with contextlib.suppress(asyncio.CancelledError):
            await asyncio.shield(task)
