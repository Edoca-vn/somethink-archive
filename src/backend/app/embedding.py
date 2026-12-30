"""
Lớp gọi Gemini embedding cho RAG (pha 2 của pipeline: "chunk trước, embed sau").

Tách riêng khỏi `labeling.py` (vốn lo trích metadata bằng model SINH): đây là model EMBED
`gemini-embedding-001`, dùng biến `document_chunks.content` → vector `vector(768)`.

Dùng `task_type=RETRIEVAL_DOCUMENT` khi embed CHUNK (`embed_documents`), `RETRIEVAL_QUERY` khi embed
CÂU HỎI lúc tìm kiếm (`embed_query`). Hai nhánh gọi chung `_embed()` để mô hình/chiều/chuẩn-hoá
KHÔNG BAO GIỜ lệch nhau — lệch thì không có lỗi nào nổ, chỉ tụt chất lượng ngầm (docs/RAG.md §3.2, §10.1).
"""

import math
from typing import NamedTuple, Optional

from . import llm_pool

EMBED_MODEL = "gemini-embedding-001"
EMBED_DIM = 768  # output_dimensionality qua MRL — khớp cột vector(768) (migration 030)

# Client nay do `app/llm_pool.py` giữ, cache theo API KEY chứ không theo module — trước đợt này
# embedding/labeling/answering mỗi module ôm một `genai.Client` riêng của CÙNG một key.

# Hạn của MỘT lượt embed (giây). Trước 2B không có hạn nào ngoài timeout HTTP 120s của client: một lần
# treo giữ nguyên request `/api/chat` (embed câu hỏi) hay vòng embed nền tới hết hai phút.
# ⚠ Lô 32 chunk của embed nền dùng chung hạn này với một câu hỏi, và thời gian embed một lô CHƯA đo.
# Log có `llm_pool.give_up … loai=server_error` ở embed nền thì tách hạn riêng cho lô.
EMBED_TIMEOUT_S = 15.0


class EmbedResult(NamedTuple):
    """Kết quả embed 1 text: vector đã L2-normalize + thống kê từ response."""

    values: list[float]
    token_count: Optional[int]
    truncated: bool


def _l2_normalize(v: list[float]) -> list[float]:
    """Chuẩn hoá L2. gemini-embedding-001 ở chiều <3072 (MRL) trả vector CHƯA chuẩn hoá — Google
    khuyến nghị tự normalize. Cosine index (<=>) không đổi thứ hạng, nhưng chuẩn hoá để an toàn nếu
    sau này đổi sang dot-product/halfvec, và để khoảng cách nhất quán."""
    norm = math.sqrt(sum(x * x for x in v))
    return [x / norm for x in v] if norm else v


def vec_literal(values: list[float]) -> str:
    """list[float] → text literal '[v1,v2,…]' cho cast ::vector.

    Package `pgvector` của python KHÔNG được cài, nên cả bên GHI (scripts/embed_chunks.py) lẫn bên
    ĐỌC (routes/chat.py) đều gửi vector dưới dạng chuỗi rồi để Postgres cast `$n::vector`. Để ở đây
    (không phải trong scripts/) để hai bên không thể lệch định dạng."""
    return "[" + ",".join(repr(x) for x in values) + "]"


async def _embed(texts: list[str], task_type: str, slot: str) -> Optional[list[EmbedResult]]:
    """Lõi dùng chung cho cả 2 task_type (contents=list → 1 request cho cả lô).

    Trả list cùng thứ tự & độ dài `texts`; None nếu thiếu GEMINI_API_KEY. Gemini hỏng sau khi thang
    đã thử hết ⇒ `llm_pool.LlmFailure`. Ném RuntimeError nếu API trả về số embedding không khớp số
    text (để caller cô lập cả lô, không ghi lệch vector).

    `slot`: nhóm trần đồng thời của `llm_pool.llm_slot` — câu hỏi có người đứng chờ (`fg`), chunk nền
    thì không (`bg`). Cùng một hàm nên nhóm phải do nơi gọi chọn."""
    if not llm_pool.keys():
        return None
    if not texts:
        return []

    from google.genai import types

    config = types.EmbedContentConfig(task_type=task_type, output_dimensionality=EMBED_DIM)

    async def _goi(client, model):
        return await client.aio.models.embed_content(model=model, contents=texts, config=config)

    # Thang của `llm_pool` với MỘT model: 503 ⇒ chờ 2s, thử lại một lần; 429 ⇒ key kế, hết key thì dừng;
    # quá `EMBED_TIMEOUT_S` ⇒ dừng. Không bật `simulate_overload`: dev đặt GEMINI_FAKE_503 để thử
    # đường lùi của bước SINH, không phải để làm hỏng luôn bước embed câu hỏi đứng trước nó.
    # `embed_worker._embed_with_retry` bọc thêm đúng MỘT nấc cho embed nền — hai vòng thử lại lồng nhau
    # nhân số lời gọi theo tích, nên vòng ngoài cố ý chỉ có một nấc.
    response = await llm_pool.call_with_pool([EMBED_MODEL], _goi, attempt_timeout_s=EMBED_TIMEOUT_S, slot=slot)

    embeddings = response.embeddings or []
    if len(embeddings) != len(texts):
        raise RuntimeError(f"embed trả {len(embeddings)} vector cho {len(texts)} text (lệch)")

    # LƯU Ý: ở Gemini DEVELOPER API mode, `statistics` LUÔN None (token_count/truncated chỉ có ở
    # Vertex/Enterprise — như auto_truncate) → thực tế token_count ghi vào DB là NULL. Đọc thủ phòng
    # bằng getattr để (a) không lỗi, (b) tự sáng nếu sau này đổi sang Vertex, mà không phải sửa lại đây.
    out: list[EmbedResult] = []
    for emb in embeddings:
        stats = getattr(emb, "statistics", None)
        out.append(EmbedResult(
            values=_l2_normalize(emb.values),
            token_count=getattr(stats, "token_count", None) if stats else None,
            truncated=bool(getattr(stats, "truncated", False)) if stats else False,
        ))
    return out


async def embed_documents(texts: list[str]) -> Optional[list[EmbedResult]]:
    """Embed 1 BATCH chunk để LƯU vào document_chunks.embedding (pha ingest). Nhóm trần `bg`."""
    return await _embed(texts, "RETRIEVAL_DOCUMENT", "bg")


async def embed_query(text: str) -> Optional[list[float]]:
    """Embed 1 CÂU HỎI để TÌM KIẾM. Trả vector trần (None nếu thiếu GEMINI_API_KEY).

    Không trả EmbedResult vì `token_count`/`truncated` luôn None ở Developer API (xem chú thích
    trong `_embed`) — caller sẽ phải bóc một trường chết theo thiết kế. Nhóm trần `fg`: chat và tìm
    kiếm Bảng tin đều có người đứng chờ."""
    res = await _embed([text], "RETRIEVAL_QUERY", "fg")
    return res[0].values if res else None
