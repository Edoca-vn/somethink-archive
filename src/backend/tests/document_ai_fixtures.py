"""
Fixture dùng chung cho test panel Hỏi AI trên trang tài liệu (migration 093): tạo tài liệu kèm file, Gemini giả.
Import tên fixture vào module test là đủ để pytest thấy (nếp import của `tests/pdf_samples.py`).
"""

import json
import uuid
from types import SimpleNamespace

import pytest

from app import document_study, embed_worker, pdf_vision
from app.config import UPLOADS_DIR
from app.embedding import EMBED_DIM, EmbedResult, vec_literal
from tests.conftest import use_gemini_keys

LINE = "Đây là một dòng nội dung của giáo trình, đủ dài để trang này qua ngưỡng lớp chữ."
VEC = [1.0] + [0.0] * (EMBED_DIM - 1)
DOC_PURPOSES = ("extract_document_read", "embed_document_read", "document_study")


@pytest.fixture
async def docs(conn):
    """Tạo tài liệu (kèm file trên đĩa nếu có `data`). Dọn theo chiều khoá ngoại; CASCADE lo phần còn lại."""
    made: list[tuple[uuid.UUID, str | None]] = []
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )

    async def make(*, doc_type: str = "book", ext: str = ".pdf", data: bytes | None = None,
                   description: str | None = None, file_name: str = "Giáo trình Giải tích") -> uuid.UUID:
        doc_id = uuid.uuid4()
        image_path = f"{doc_id}{ext}" if data is not None else None
        if image_path:
            (UPLOADS_DIR / image_path).write_bytes(data)
        await conn.execute(
            "INSERT INTO documents (id, course_id, doc_type, file_name, image_path, description, url) "
            "VALUES ($1, $2, $3, $4, $5, $6, $7)",
            doc_id, course_id, doc_type, file_name, image_path, description,
            "https://example.com/a" if doc_type == "link" else None,
        )
        made.append((doc_id, image_path))
        return doc_id

    yield make
    await conn.execute("DELETE FROM ai_usage WHERE purpose = ANY($1::text[])", list(DOC_PURPOSES))
    await conn.execute("DELETE FROM ai_usage WHERE purpose = 'extract_chat_attachment'")
    for doc_id, image_path in made:
        await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)
        if image_path:
            (UPLOADS_DIR / image_path).unlink(missing_ok=True)


@pytest.fixture
def fake_embed(monkeypatch):
    """Embedding giả; `state["calls"]` ghi cỡ từng lô, `state["during"]` chạy trong lúc "gọi", `state["fail"]`
    làm mọi lô hỏng."""
    state = {"calls": [], "during": None, "fail": False}

    async def fake(texts):
        state["calls"].append(len(texts))
        if state["during"] is not None:
            await state["during"]()
        if state["fail"]:
            raise RuntimeError("embed hỏng")
        return [EmbedResult(VEC, None, False) for _ in texts]

    monkeypatch.setattr(embed_worker, "embed_documents", fake)
    return state


def _scan_text(page: int) -> str:
    return f"# Trang scan {page}\n\nNội dung chép từ ảnh của trang {page}, đủ dài để thành một đoạn văn hoàn chỉnh."


@pytest.fixture
def fake_gemini(monkeypatch):
    """Vision (`pdf_vision._generate`) và lượt sinh tóm tắt (`document_study._generate`) giả, cùng một key giả.
    `state["page_text"]` đổi chữ trả về cho từng trang; `state["study"]` ghi schema của từng lượt sinh."""
    use_gemini_keys(monkeypatch, "khoa-gia-cho-test")
    state = {"vision": [], "study": [], "page_text": _scan_text, "study_gate": None}
    usage = SimpleNamespace(prompt_token_count=1000, candidates_token_count=300, thoughts_token_count=None)

    async def vision(client, model, contents, config):
        pages = [int(c.split()[1].rstrip(">")) for c in contents if isinstance(c, str) and c.startswith("<<<PAGE")]
        state["vision"].append(pages)
        text = "\n".join(f"<<<PAGE {p}>>>\n{state['page_text'](p)}" for p in pages)
        return SimpleNamespace(text=text, usage_metadata=usage,
                               candidates=[SimpleNamespace(finish_reason=SimpleNamespace(name="STOP"))])

    async def study(client, model, prompt, schema):
        state["study"].append(schema.__name__)
        if state["study_gate"] is not None:
            await state["study_gate"].wait()
        out = {"questions": ["Đạo hàm là gì?", "Tích phân xác định?", "Chuỗi hội tụ khi nào?"]}
        if schema is document_study.StudyWithSummary:
            out["summary"] = "Giáo trình Giải tích 1 cho sinh viên năm nhất, gồm giới hạn, đạo hàm và tích phân."
        return SimpleNamespace(parsed=None, text=json.dumps(out, ensure_ascii=False), usage_metadata=usage)

    monkeypatch.setattr(pdf_vision, "_generate", vision)
    monkeypatch.setattr(document_study, "_generate", study)
    return state


async def corpus_chunk(conn, doc_id, idx: int, *, embedded: bool = True, pages=(0,)) -> None:
    course_id = await conn.fetchval("SELECT course_id FROM documents WHERE id = $1", doc_id)
    await conn.execute(
        "INSERT INTO document_chunks (document_id, course_id, doc_type, chunk_index, content, embedding, metadata) "
        "VALUES ($1, $2, 'exam', $3, $4, $5::vector, $6::jsonb)",
        doc_id, course_id, idx, f"[Giải tích 1] Câu {idx + 1}. Tính đạo hàm.",
        vec_literal(VEC) if embedded else None,
        json.dumps({"pages": list(pages), "bai_label": f"Câu {idx + 1}"}),
    )
