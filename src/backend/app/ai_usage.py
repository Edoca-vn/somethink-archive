"""
Sổ gọi Gemini NGOÀI chat (bảng `ai_usage`, migration 069) — Đợt 18.1.

Đo hai khoản mà tab "Quota & Chi phí" trước đây ghi "chưa đo":
  · gắn nhãn lúc upload (app/labeling.py): mỗi lệnh generate_content có kết quả ghi một dòng `label` hoặc
    `pick_course`, token đúng như `usage_metadata` Google trả, thinking tách riêng;
  · embed chunk tài liệu (app/embed_worker.py): mỗi lô ghi mỗi tài liệu một dòng `embed_document` gồm số
    chunk và số KÝ TỰ. Developer API không trả token; app/billing.py quy ra token lúc đọc.

Từ Plan B (migration 075) thêm hai khoản của PDF đính kèm chat, đều gắn `attachment_id`:
  · `extract_chat_attachment`: một lô trang scan gửi vision (app/pdf_vision.py), `items` = số trang của lô. Trần
    vision theo ngày đếm `sum(items)` của chính các dòng này;
  · `embed_chat_attachment`: một lô embed chunk của một file (app/attachment_pipeline.py), cùng hình dạng
    `embed_document`.
Hai hàm này nhận người dùng TƯỜNG MINH, không qua `USAGE_TAG`: chúng chạy trong việc nền, không có request.

Từ panel Hỏi AI trên trang tài liệu (migration 093) thêm ba khoản, đều gắn `document_id` + người kích hoạt, cũng
nhận người dùng tường minh vì chạy nền:
  · `extract_document_read`: một trang scan của bản đọc gửi vision (app/document_reader.py). Trần vision ngày
    của bản đọc đếm `sum(items)` của chính các dòng này, tách khỏi trần của file đính kèm;
  · `embed_document_read`: một lô embed chunk của bản đọc, cùng hình dạng `embed_document`;
  · `document_study`: một lượt sinh tóm tắt + câu gợi ý (app/document_study.py).

Cố ý KHÔNG ghi: chat (đã có sổ `chat_answers`, phần embed câu hỏi suy lại được từ đó), tìm kiếm trên Bảng
tin (không đáng kể) và eval (chạy tay, dùng chung khoá API).

Hai luật của sổ:
  1. Ghi NGAY khi Gemini trả về, TRƯỚC bước đọc JSON: lượt trả JSON hỏng vẫn bị tính tiền. Lượt lỗi (503,
     lỗi mạng) không có dòng nào.
  2. Ghi sổ KHÔNG BAO GIỜ ném lỗi ra ngoài. Hỏng ở đây chỉ để lại dòng log `ai_usage.record_failed`; người
     dùng vẫn nhận nhãn, chunk vẫn có vector.

Người gọi gắn qua ContextVar `USAGE_TAG`: route đặt thẻ trước khi gọi, labeling.py không phải biết
request là gì. Không có thẻ (script, test) thì dòng ghi người gọi NULL. Model ghi vào sổ là model của lượt
thang vừa chạy (labeling nhận `model` tường minh), nên lượt dự phòng ghi đúng flash.
"""

import logging
from contextvars import ContextVar
from typing import Iterable, NamedTuple, Optional
from uuid import UUID

import asyncpg

from .db import get_pool

logger = logging.getLogger("app.ai_usage")


class UsageTag(NamedTuple):
    user_id: Optional[str]
    doc_type: Optional[str]


USAGE_TAG: ContextVar[UsageTag] = ContextVar("usage_tag", default=UsageTag(None, None))


def tag_request(user_id: Optional[str], doc_type: Optional[str]) -> None:
    """Đặt người gọi và loại tài liệu cho các lượt gọi Gemini tiếp theo trong CÙNG context.

    Route stream phải gọi hàm này bên trong generator của StreamingResponse: lượt gọi Gemini chạy ở đó."""
    USAGE_TAG.set(UsageTag(user_id, doc_type))


# ── Hàm thuần ─────────────────────────────────────────────────────────────────


def generation_counts(usage) -> tuple[Optional[int], Optional[int], Optional[int]]:
    """(token vào, token ra, token thinking) từ `usage_metadata`. Thiếu trường nào thì trường đó None."""
    if usage is None:
        return None, None, None
    return (
        getattr(usage, "prompt_token_count", None),
        getattr(usage, "candidates_token_count", None),
        getattr(usage, "thoughts_token_count", None),
    )


def embedding_rows(pairs: Iterable[tuple[UUID, str]]) -> list[tuple[UUID, int, int]]:
    """Gom (document_id, content) của một lô thành (document_id, số chunk, số ký tự), giữ thứ tự gặp.

    Ký tự đếm bằng len() của Python (code point), khớp char_length của Postgres."""
    grouped: dict[UUID, list[int]] = {}
    for document_id, content in pairs:
        counts = grouped.setdefault(document_id, [0, 0])
        counts[0] += 1
        counts[1] += len(content or "")
    return [(document_id, items, chars) for document_id, (items, chars) in grouped.items()]


# ── Ghi sổ ────────────────────────────────────────────────────────────────────

_INSERT_GENERATION_SQL = """
INSERT INTO ai_usage (purpose, doc_type, model, user_id, input_tokens, output_tokens, thinking_tokens)
VALUES ($1, $2, $3, $4, $5, $6, $7)
"""

_INSERT_EMBEDDING_SQL = """
INSERT INTO ai_usage (purpose, model, document_id, items, input_chars)
VALUES ('embed_document', $1, $2, $3, $4)
"""


async def record_generation(purpose: str, model: str, usage) -> None:
    """Ghi một lượt sinh (`label` hoặc `pick_course`) cho người gọi trong `USAGE_TAG`. Không ném lỗi.

    `usage` None (response không kèm usage_metadata) vẫn ghi dòng: đếm được lượt, token để NULL."""
    try:
        tag = USAGE_TAG.get()
        input_tokens, output_tokens, thinking_tokens = generation_counts(usage)
        async with get_pool().acquire() as conn:
            await conn.execute(
                _INSERT_GENERATION_SQL,
                purpose,
                tag.doc_type if purpose == "label" else None,
                model,
                UUID(tag.user_id) if tag.user_id else None,
                input_tokens,
                output_tokens,
                thinking_tokens,
            )
    except Exception as e:  # noqa: BLE001 — sổ đo không được làm hỏng việc gắn nhãn
        logger.warning("ai_usage.record_failed purpose=%s model=%s: %s", purpose, model, e)


_INSERT_ATTACHMENT_VISION_SQL = """
INSERT INTO ai_usage
  (purpose, model, user_id, attachment_id, items, input_tokens, output_tokens, thinking_tokens)
VALUES ('extract_chat_attachment', $1, $2, $3, $4, $5, $6, $7)
"""

_INSERT_ATTACHMENT_EMBEDDING_SQL = """
INSERT INTO ai_usage (purpose, model, user_id, attachment_id, items, input_chars)
VALUES ('embed_chat_attachment', $1, $2, $3, $4, $5)
"""


async def record_attachment_vision(model: str, usage, user_id: Optional[UUID], attachment_id: UUID,
                                   pages: int) -> None:
    """Ghi một lời gọi vision của file đính kèm: `pages` trang (hiện luôn là 1, xem `pdf_vision`). Không ném lỗi.

    Dòng này còn là bộ đếm của trần vision ngày, nên lời gọi trả về rồi là ghi, kể cả khi bước đọc kết quả sau đó hỏng."""
    try:
        input_tokens, output_tokens, thinking_tokens = generation_counts(usage)
        async with get_pool().acquire() as conn:
            await conn.execute(
                _INSERT_ATTACHMENT_VISION_SQL,
                model, user_id, attachment_id, pages, input_tokens, output_tokens, thinking_tokens,
            )
    except Exception as e:  # noqa: BLE001 — sổ đo không được làm hỏng việc đọc trang
        logger.warning("ai_usage.record_failed purpose=extract_chat_attachment model=%s: %s", model, e)


async def record_attachment_embedding(pool: asyncpg.Pool, model: str, user_id: Optional[UUID],
                                      attachment_id: UUID, items: int, chars: int) -> None:
    """Ghi một lô embed chunk của file đính kèm: `items` chunk, `chars` ký tự. Không ném lỗi."""
    try:
        async with pool.acquire() as conn:
            await conn.execute(_INSERT_ATTACHMENT_EMBEDDING_SQL, model, user_id, attachment_id, items, chars)
    except Exception as e:  # noqa: BLE001 — sổ đo không được làm hỏng việc ghi vector
        logger.warning("ai_usage.record_failed purpose=embed_chat_attachment model=%s: %s", model, e)


async def record_embedding(pool: asyncpg.Pool, model: str, rows: list[tuple[UUID, int, int]]) -> None:
    """Ghi các dòng `embed_document` của MỘT lô, mỗi tài liệu một dòng (xem `embedding_rows`). Không ném lỗi."""
    if not rows:
        return
    try:
        async with pool.acquire() as conn:
            await conn.executemany(
                _INSERT_EMBEDDING_SQL,
                [(model, document_id, items, chars) for document_id, items, chars in rows],
            )
    except Exception as e:  # noqa: BLE001 — sổ đo không được làm hỏng việc ghi vector
        logger.warning("ai_usage.record_failed purpose=embed_document model=%s: %s", model, e)


_INSERT_DOCUMENT_GENERATION_SQL = """
INSERT INTO ai_usage (purpose, model, user_id, document_id, items, input_tokens, output_tokens, thinking_tokens)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
"""

_INSERT_DOCUMENT_READ_EMBEDDING_SQL = """
INSERT INTO ai_usage (purpose, model, user_id, document_id, items, input_chars)
VALUES ('embed_document_read', $1, $2, $3, $4, $5)
"""


async def _record_document_generation(purpose: str, model: str, usage, user_id: Optional[UUID],
                                      document_id: UUID, items: Optional[int]) -> None:
    try:
        input_tokens, output_tokens, thinking_tokens = generation_counts(usage)
        async with get_pool().acquire() as conn:
            await conn.execute(
                _INSERT_DOCUMENT_GENERATION_SQL,
                purpose, model, user_id, document_id, items, input_tokens, output_tokens, thinking_tokens,
            )
    except Exception as e:  # noqa: BLE001 — sổ đo không được làm hỏng việc đọc tài liệu
        logger.warning("ai_usage.record_failed purpose=%s model=%s: %s", purpose, model, e)


async def record_document_read_vision(model: str, usage, user_id: Optional[UUID], document_id: UUID) -> None:
    """Ghi một lời gọi vision (một trang) của bản đọc tài liệu. Không ném lỗi. Cũng là bộ đếm trần vision ngày."""
    await _record_document_generation("extract_document_read", model, usage, user_id, document_id, 1)


async def record_document_study(model: str, usage, user_id: Optional[UUID], document_id: UUID) -> None:
    """Ghi một lượt sinh tóm tắt + câu gợi ý của tài liệu. Không ném lỗi."""
    await _record_document_generation("document_study", model, usage, user_id, document_id, None)


async def record_document_read_embedding(pool: asyncpg.Pool, model: str, user_id: Optional[UUID],
                                         document_id: UUID, items: int, chars: int) -> None:
    """Ghi một lô embed chunk của bản đọc tài liệu: `items` chunk, `chars` ký tự. Không ném lỗi."""
    try:
        async with pool.acquire() as conn:
            await conn.execute(_INSERT_DOCUMENT_READ_EMBEDDING_SQL, model, user_id, document_id, items, chars)
    except Exception as e:  # noqa: BLE001 — sổ đo không được làm hỏng việc ghi vector
        logger.warning("ai_usage.record_failed purpose=embed_document_read model=%s: %s", model, e)
