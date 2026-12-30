"""
Module embedding.py: Gemini embedding + vector literal + L2 normalize.

Pool key rỗng = cố ý chặn gọi API thật trong test. Ở đây chỉ test phần logic thuần:
vec_literal format, L2 normalize, và kiểm tra pool rỗng trả None đúng ngữ nghĩa.
"""

import math

from app.embedding import EMBED_DIM, _l2_normalize, vec_literal
from tests.conftest import use_gemini_keys


def test_vec_literal_format():
    """Output phải đúng dạng '[v1,v2,...]' để Postgres cast ::vector. Sai format = INSERT lỗi."""
    v = [0.1, 0.2, 0.3]
    result = vec_literal(v)
    assert result.startswith("[") and result.endswith("]")
    assert "0.1" in result
    parts = result[1:-1].split(",")
    assert len(parts) == 3


def test_vec_literal_embed_dim():
    """Vector 768 chiều (EMBED_DIM) phải tạo được literal hợp lệ — chiều chính thức của model."""
    v = [0.0] * EMBED_DIM
    v[0] = 1.0
    result = vec_literal(v)
    assert result.startswith("[") and result.endswith("]")
    assert result.count(",") == EMBED_DIM - 1


def test_l2_normalize():
    """Vector sau normalize có norm ≈ 1.0. Lệch = cosine similarity tính sai → xếp hạng lệch."""
    v = [3.0, 4.0]
    normed = _l2_normalize(v)
    norm = math.sqrt(sum(x * x for x in normed))
    assert abs(norm - 1.0) < 1e-9


def test_l2_normalize_zero_vec():
    """Zero vector → trả nguyên (không chia cho 0). Crash = chunk chứa bảng rỗng bị lỗi embed."""
    v = [0.0, 0.0, 0.0]
    normed = _l2_normalize(v)
    assert normed == v


async def test_embed_khong_co_key_tra_none(monkeypatch):
    """Pool không có key → embed trả None, KHÔNG raise. Đây là cơ chế chặn gọi API thật."""
    use_gemini_keys(monkeypatch)
    from app.embedding import embed_documents, embed_query

    assert await embed_documents(["hello"]) is None
    assert await embed_query("hello") is None


async def test_embed_texts_rong(monkeypatch):
    """texts=[] → trả [] (không phải None). Sai = caller nhầm 'thiếu API key' với 'không có text'."""
    use_gemini_keys(monkeypatch, "fake-key-for-test")
    from app.embedding import _embed

    # _embed với texts=[] trả [] ngay TRƯỚC khi gọi API — không cần key thật
    result = await _embed([], "RETRIEVAL_DOCUMENT", "bg")
    assert result == []


# ── Thang thử lại (2B) ─────────────────────────────────────────────────────────────────────────────

class _ClientEmbed:
    """`embed_content` chạy lần lượt theo kịch bản: exception ⇒ ném, "treo" ⇒ treo mãi, còn lại ⇒ trả về."""

    def __init__(self, kich_ban: list):
        self.so_lan_goi = 0
        nguon = iter(kich_ban)
        cha = self

        class _Models:
            async def embed_content(self, **_kw):
                cha.so_lan_goi += 1
                x = next(nguon)
                if isinstance(x, BaseException):
                    raise x
                if x == "treo":
                    import asyncio
                    await asyncio.Event().wait()   # không dùng asyncio.sleep: `ngu_gia` đã giả nó
                return x

        self.aio = type("_Aio", (), {"models": _Models()})()


def _phan_hoi(*vectors):
    from types import SimpleNamespace

    return SimpleNamespace(embeddings=[SimpleNamespace(values=list(v), statistics=None) for v in vectors])


def _loi(code: int, status: str):
    from google.genai import errors

    return errors.APIError(code, {"error": {"code": code, "status": status, "message": status}})


async def test_embed_503_mot_lan_thi_thu_lai_sau_2s(monkeypatch, ngu_gia):
    from app import llm_pool
    from app.embedding import embed_query

    client = _ClientEmbed([_loi(503, "UNAVAILABLE"), _phan_hoi([3.0, 4.0])])
    use_gemini_keys(monkeypatch, "fake-key-for-test")
    monkeypatch.setattr(llm_pool, "get_client", lambda key: client)

    assert await embed_query("hello") == [0.6, 0.8]
    assert client.so_lan_goi == 2
    assert ngu_gia == [2]


async def test_embed_cau_hoi_vao_fg_embed_chunk_vao_bg(monkeypatch, ngu_gia, ghi_slot):
    """Cùng `_embed`, hai nhóm trần: câu hỏi có người đứng chờ, chunk nền thì không (2C, D22)."""
    from app import llm_pool
    from app.embedding import embed_documents, embed_query

    client = _ClientEmbed([_phan_hoi([1.0]), _phan_hoi([1.0], [2.0])])
    use_gemini_keys(monkeypatch, "fake-key-for-test")
    monkeypatch.setattr(llm_pool, "get_client", lambda key: client)

    await embed_query("hello")
    assert ghi_slot == ["fg"]
    await embed_documents(["a", "b"])
    assert ghi_slot == ["fg", "bg"]


async def test_embed_treo_thi_dung_sau_mot_luot(monkeypatch, ngu_gia):
    """Chỉ có một model ⇒ quá hạn một lần là dừng: trước 2B lượt treo giữ request tới hết 120s."""
    import pytest

    from app import embedding, llm_pool

    client = _ClientEmbed(["treo", _phan_hoi([1.0])])
    use_gemini_keys(monkeypatch, "fake-key-for-test")
    monkeypatch.setattr(llm_pool, "get_client", lambda key: client)
    monkeypatch.setattr(embedding, "EMBED_TIMEOUT_S", 0.05)

    with pytest.raises(llm_pool.LlmFailure) as ei:
        await embedding.embed_query("hello")
    assert ei.value.kind == llm_pool.SERVER_ERROR
    assert client.so_lan_goi == 1


async def test_embed_worker_cho_5s_roi_chay_lai_khi_qua_tai(monkeypatch, ngu_gia):
    from app import embed_worker, llm_pool

    goi: list[list[str]] = []

    async def embed_gia(texts):
        goi.append(texts)
        if len(goi) == 1:
            raise llm_pool.LlmFailure(llm_pool.OVERLOAD, _loi(503, "UNAVAILABLE"))
        return ["ok"]

    monkeypatch.setattr(embed_worker, "embed_documents", embed_gia)

    assert await embed_worker._embed_with_retry(["a"]) == ["ok"]
    assert len(goi) == 2
    assert ngu_gia == [embed_worker.EMBED_RETRY_WAIT_S] == [5.0]


async def test_embed_worker_het_quota_thi_nem_ngay(monkeypatch, ngu_gia):
    """Quota hồi theo phút: chờ 5s không chữa được 429 nên không chạy lại."""
    import pytest

    from app import embed_worker, llm_pool

    goi: list[list[str]] = []

    async def embed_gia(texts):
        goi.append(texts)
        raise llm_pool.LlmFailure(llm_pool.RATE_LIMIT, _loi(429, "RESOURCE_EXHAUSTED"))

    monkeypatch.setattr(embed_worker, "embed_documents", embed_gia)

    with pytest.raises(llm_pool.LlmFailure):
        await embed_worker._embed_with_retry(["a"])
    assert len(goi) == 1
    assert ngu_gia == []
