"""
Tóm tắt + câu gợi ý của tài liệu (`app/document_study.py`, bảng `document_study`, migration 093).

Fixture `docs` / `fake_gemini` ở tests/document_ai_fixtures.py. Tài liệu ở đây đều có chunk kho (nguồn
`corpus`) để khỏi phải chạy bản đọc.
"""

import asyncio
import uuid

import pytest

from app import document_study
from tests.conftest import USER_ID
from tests.document_ai_fixtures import corpus_chunk, docs, fake_gemini  # noqa: F401


@pytest.fixture
async def corpus_doc(conn, docs):  # noqa: F811
    async def make(description=None):
        doc_id = await docs(doc_type="exam", description=description)
        for i in range(3):
            await corpus_chunk(conn, doc_id, i, pages=(i,))
        return doc_id
    return make


async def _study_rows(conn, doc_id):
    return await conn.fetch("SELECT * FROM ai_usage WHERE document_id = $1 AND purpose = 'document_study'", doc_id)


async def test_nhieu_yeu_cau_cung_luc_chi_mot_luot_sinh(client, conn, corpus_doc, fake_gemini, user_in_db):  # noqa: F811
    doc_id = await corpus_doc()
    gate = asyncio.Event()
    fake_gemini["study_gate"] = gate
    user = uuid.UUID(USER_ID)

    tasks = [asyncio.create_task(document_study.ensure_study(doc_id, user)) for _ in range(3)]
    await asyncio.sleep(0.05)
    gate.set()
    await asyncio.gather(*tasks)

    assert fake_gemini["study"] == ["StudyWithSummary"]
    rows = await _study_rows(conn, doc_id)
    assert len(rows) == 1 and str(rows[0]["user_id"]) == USER_ID
    assert (rows[0]["input_tokens"], rows[0]["output_tokens"]) == (1000, 300)
    study = await conn.fetchrow("SELECT * FROM document_study WHERE document_id = $1", doc_id)
    assert study["status"] == "ready" and study["based_on"] == "corpus" and study["summary"]


async def test_co_mo_ta_thi_khong_xin_tom_tat(client, conn, corpus_doc, fake_gemini, user_in_db):  # noqa: F811
    doc_id = await corpus_doc(description="Đề thi cuối kỳ Giải tích 1, năm 2024.")

    await document_study.ensure_study(doc_id, uuid.UUID(USER_ID))

    assert fake_gemini["study"] == ["StudyQuestions"]
    state = await document_study.study_state(conn, doc_id)
    assert state == {"status": "ready", "summary": None,
                     "questions": ["Đạo hàm là gì?", "Tích phân xác định?", "Chuỗi hội tụ khi nào?"]}


async def test_loi_thi_failed_roi_thu_lai_sau_han(client, conn, corpus_doc, fake_gemini, user_in_db,  # noqa: F811
                                                 monkeypatch):
    doc_id = await corpus_doc()

    async def hong(client, model, prompt, schema):
        raise ValueError("JSON hỏng")

    goc = document_study._generate
    monkeypatch.setattr(document_study, "_generate", hong)
    await document_study.ensure_study(doc_id, None)
    assert (await document_study.study_state(conn, doc_id))["status"] == "failed"

    # Chưa quá hạn: không sinh lại.
    monkeypatch.setattr(document_study, "_generate", goc)
    await document_study.ensure_study(doc_id, None)
    assert fake_gemini["study"] == []

    await conn.execute("UPDATE document_study SET updated_at = now() - interval '7 hours' WHERE document_id = $1",
                       doc_id)
    await document_study.ensure_study(doc_id, None)
    assert (await document_study.study_state(conn, doc_id))["status"] == "ready"


async def test_tai_lieu_chua_doc_thi_khong_sinh(client, conn, docs, fake_gemini, user_in_db):  # noqa: F811
    from tests.pdf_samples import text_pdf

    doc_id = await docs(data=text_pdf([["Một dòng chữ đủ dài để qua ngưỡng lớp chữ của trang PDF này."]]))

    await document_study.ensure_study(doc_id, uuid.UUID(USER_ID))

    assert fake_gemini["study"] == []
    assert await conn.fetchval("SELECT count(*) FROM document_study WHERE document_id = $1", doc_id) == 0
