"""
Sổ gọi Gemini ngoài chat (app/ai_usage.py, Đợt 18.1) — phần THUẦN: đọc usage_metadata và gom ký tự embed.
Đường ghi thật (route, fallback, lỗi sổ, embed worker) ở tests/api/test_ai_usage_ledger.py.
"""

from types import SimpleNamespace
from uuid import UUID

from app import ai_usage

DOC_A = UUID("00000000-0000-0000-0000-00000000000a")
DOC_B = UUID("00000000-0000-0000-0000-00000000000b")


def test_generation_counts_read_usage_metadata():
    full = SimpleNamespace(prompt_token_count=3100, candidates_token_count=250, thoughts_token_count=40)
    assert ai_usage.generation_counts(full) == (3100, 250, 40)

    # Model không thinking: SDK để thoughts_token_count None, không phải 0.
    no_thinking = SimpleNamespace(prompt_token_count=3100, candidates_token_count=250, thoughts_token_count=None)
    assert ai_usage.generation_counts(no_thinking) == (3100, 250, None)

    # Response không kèm usage_metadata, hoặc object thiếu hẳn trường.
    assert ai_usage.generation_counts(None) == (None, None, None)
    assert ai_usage.generation_counts(SimpleNamespace(prompt_token_count=12)) == (12, None, None)


def test_embedding_rows_group_chars_per_document():
    """Lô gom xuyên tài liệu (CLI embed_chunks) phải ra mỗi tài liệu một dòng; ký tự là code point."""
    rows = ai_usage.embedding_rows([
        (DOC_A, "Câu 1. Tính đạo hàm"),   # 19 ký tự, dù UTF-8 dài hơn
        (DOC_B, "abc"),
        (DOC_A, "xyz"),
        (DOC_B, ""),
    ])
    assert rows == [(DOC_A, 2, 22), (DOC_B, 2, 3)]
    assert ai_usage.embedding_rows([]) == []
