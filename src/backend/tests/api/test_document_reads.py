"""
Bản đọc tài liệu cho panel Hỏi AI (`app/document_reader.py`, `app/routes/document_ai.py`, migration 093).

`httpx.ASGITransport` chạy xong `BackgroundTasks` trước khi trả response, nên ngay sau POST là đọc được kết quả.
Gemini giả ở ba chỗ: `embed_worker.embed_documents`, `pdf_vision._generate`, `document_study._generate`. Hai cái
sau giả ở tầng thấp nhất nên thang, slot và dòng sổ `ai_usage` vẫn chạy thật; vì vậy fixture đặt một key giả.

Năm điều phải giữ, đừng xoá các ca khoá chúng:
  · **Vào trang không tốn đồng nào**: GET (kể cả khách) không bao giờ tạo bản đọc.
  · **Trần vision của bản đọc tách khỏi trần file đính kèm**: hai sổ, hai bộ đếm.
  · **Xoá tài liệu giữa chừng là dừng**, không ghi chunk.
  · **Hai lượt mở cùng lúc chỉ đọc một lần.**
  · **Lỗi thử lại được sau `RETRY_AFTER_H`, `no_text` thì không bao giờ.**
"""

import asyncio
import json

import pytest

from app import document_reader
from tests.conftest import USER_ID
from tests.document_ai_fixtures import LINE, corpus_chunk, docs, fake_embed, fake_gemini  # noqa: F401
from tests.pdf_samples import text_pdf


@pytest.fixture(autouse=True)
def _reader_state():
    document_reader.reset_state()
    yield
    document_reader.reset_state()


def _url(doc_id, tail: str = "") -> str:
    return f"/api/documents/{doc_id}/ai{tail}"


async def _ai(client, doc_id, headers=None) -> dict:
    r = await client.get(_url(doc_id), headers=headers or {})
    assert r.status_code == 200, r.text
    return r.json()


async def _open(client, doc_id, headers) -> dict:
    r = await client.post(_url(doc_id, "/read"), headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def _book() -> bytes:
    return text_pdf([["Chương 1. Giới hạn"] + [LINE] * 8, [LINE] * 8])


async def _usage(conn, doc_id) -> list:
    return await conn.fetch(
        "SELECT purpose, user_id, items, input_chars FROM ai_usage WHERE document_id = $1 ORDER BY created_at",
        doc_id,
    )


# ── Vào trang không tốn đồng nào ─────────────────────────────────────────────────────────────────


async def test_get_khong_bao_gio_kich_hoat_doc(client, conn, docs, user_headers):
    doc_id = await docs(data=_book())

    guest = await _ai(client, doc_id)
    logged_in = await _ai(client, doc_id, user_headers)

    for body in (guest, logged_in):
        assert body["read"] == {"status": "none", "source": "read", "page_count": None, "reason": None,
                                "partial": False}
        assert body["study"] is None
    assert await conn.fetchval("SELECT count(*) FROM document_reads WHERE document_id = $1", doc_id) == 0


async def test_khach_khong_mo_duoc_va_tai_lieu_da_xoa_la_404(client, conn, docs, user_headers):
    doc_id = await docs(data=_book())
    assert (await client.post(_url(doc_id, "/read"))).status_code == 401

    await conn.execute("UPDATE documents SET deleted_at = now() WHERE id = $1", doc_id)
    assert (await client.get(_url(doc_id))).status_code == 404
    assert (await client.post(_url(doc_id, "/read"), headers=user_headers)).status_code == 404


# ── Đọc thành công ───────────────────────────────────────────────────────────────────────────────


async def test_pdf_co_chu_doc_xong_roi_sinh_tom_tat(client, conn, docs, user_headers, fake_embed, fake_gemini):
    doc_id = await docs(data=_book())

    opened = await _open(client, doc_id, user_headers)
    assert opened["read"]["status"] == "queued"

    body = await _ai(client, doc_id)
    assert body["read"] == {"status": "ready", "source": "read", "page_count": 2, "reason": None, "partial": False}
    assert body["study"]["status"] == "ready"
    assert body["study"]["summary"].startswith("Giáo trình Giải tích 1")
    assert len(body["study"]["questions"]) == 3
    assert fake_gemini["vision"] == []                        # có lớp chữ thì không gọi vision
    assert fake_gemini["study"] == ["StudyWithSummary"]       # không có mô tả ⇒ xin tóm tắt

    read = await conn.fetchrow("SELECT * FROM document_reads WHERE document_id = $1", doc_id)
    assert str(read["requested_by"]) == USER_ID
    ext = await conn.fetchrow("SELECT * FROM document_read_extractions WHERE id = $1", read["active_extraction_id"])
    assert ext["n_chunks"] >= 1 and ext["pages_text_layer"] == 2
    assert "<<<PAGE 2>>>" in ext["merged_md"]
    chunks = await conn.fetch("SELECT * FROM document_read_chunks WHERE document_id = $1 ORDER BY chunk_index",
                              doc_id)
    assert len(chunks) == ext["n_chunks"]
    assert all(c["embedding"] is not None and c["extraction_id"] == ext["id"] for c in chunks)
    assert chunks[0]["content"].startswith("[Giáo trình Giải tích · tr. 1")
    assert chunks[0]["page_from"] == 1

    usage = await _usage(conn, doc_id)
    assert [u["purpose"] for u in usage] == ["embed_document_read", "document_study"]
    assert {str(u["user_id"]) for u in usage} == {USER_ID}
    assert usage[0]["items"] == len(chunks)
    assert usage[0]["input_chars"] == sum(len(c["content"]) for c in chunks)


async def test_pdf_scan_doc_bang_vision_ghi_so_rieng(client, conn, docs, user_headers, fake_embed, fake_gemini):
    doc_id = await docs(data=text_pdf([[], []]))

    await _open(client, doc_id, user_headers)

    assert (await _ai(client, doc_id))["read"]["status"] == "ready"
    assert fake_gemini["vision"] == [[1], [2]]                # mỗi trang một lời gọi
    usage = await _usage(conn, doc_id)
    vision = [u for u in usage if u["purpose"] == "extract_document_read"]
    assert [u["items"] for u in vision] == [1, 1]
    assert await conn.fetchval("SELECT count(*) FROM ai_usage WHERE purpose = 'extract_chat_attachment'") == 0
    sources = {r["source"] for r in await conn.fetch(
        "SELECT source FROM document_read_chunks WHERE document_id = $1", doc_id)}
    assert sources == {"vision"}


async def test_tran_vision_tach_khoi_file_dinh_kem(client, conn, docs, user_headers, fake_embed, fake_gemini,
                                                  monkeypatch):
    monkeypatch.setattr(document_reader, "VISION_PAGES_GLOBAL_DAY", 3)
    # File đính kèm đã ăn hết trần của nó hôm nay: bản đọc vẫn đọc được.
    await conn.execute("INSERT INTO ai_usage (purpose, model, items) VALUES ('extract_chat_attachment', 'm', 999)")
    doc_a = await docs(data=text_pdf([[]]))
    await _open(client, doc_a, user_headers)
    assert (await _ai(client, doc_a))["read"]["status"] == "ready"

    # Bản đọc chạm trần của chính nó (1 + 2 = 3 trang) thì trang thứ ba trở đi bị bỏ.
    await conn.execute("INSERT INTO ai_usage (purpose, model, items) VALUES ('extract_document_read', 'm', 2)")
    doc_b = await docs(data=text_pdf([[]]))
    await _open(client, doc_b, user_headers)
    state = (await _ai(client, doc_b))["read"]
    assert state["status"] == "failed" and state["reason"] == "no_text_and_vision_quota"
    await conn.execute("DELETE FROM ai_usage WHERE model = 'm'")


async def test_tran_trang_vision_moi_tai_lieu_thi_doc_mot_phan(client, docs, user_headers, fake_embed, fake_gemini,
                                                             monkeypatch):
    monkeypatch.setattr(document_reader, "VISION_MAX_PAGES", 1)
    doc_id = await docs(data=text_pdf([[], []]))

    await _open(client, doc_id, user_headers)

    state = (await _ai(client, doc_id))["read"]
    assert state["status"] == "ready" and state["partial"] is True
    assert fake_gemini["vision"] == [[1]]


async def test_anh_thanh_pdf_roi_doc_bang_vision(client, conn, docs, user_headers, fake_embed, fake_gemini):
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (60, 80), "white").save(buf, "PNG")
    doc_id = await docs(doc_type="exam", ext=".png", data=buf.getvalue())

    await _open(client, doc_id, user_headers)

    assert (await _ai(client, doc_id))["read"]["page_count"] == 1
    assert fake_gemini["vision"] == [[1]]


async def test_file_code_doc_thang_khong_co_trang(client, conn, docs, user_headers, fake_embed, fake_gemini):
    code = "\n".join(f"def ham_{i}(x):\n    return x * {i}  # nhân hệ số" for i in range(40)).encode()
    doc_id = await docs(doc_type="note", ext=".py", data=code, file_name="bai_tap.py")

    await _open(client, doc_id, user_headers)

    state = (await _ai(client, doc_id))["read"]
    assert state["status"] == "ready" and state["page_count"] is None
    chunks = await conn.fetch("SELECT * FROM document_read_chunks WHERE document_id = $1", doc_id)
    assert chunks and all(c["page_from"] is None and c["source"] == "text_file" for c in chunks)
    assert fake_gemini["vision"] == []


async def test_link_va_duoi_la_khong_doc_duoc(client, conn, docs, user_headers):
    link = await docs(doc_type="link")
    zip_doc = await docs(doc_type="note", ext=".zip", data=b"PK\x03\x04")

    assert (await _open(client, link, user_headers))["read"]["status"] == "unsupported"
    assert (await _ai(client, link))["read"]["reason"] == "link"
    assert (await _open(client, zip_doc, user_headers))["read"]["reason"] == "format"
    assert await conn.fetchval("SELECT count(*) FROM document_reads WHERE document_id = ANY($1::uuid[])",
                               [link, zip_doc]) == 0


# ── Nguồn kho ────────────────────────────────────────────────────────────────────────────────────


async def test_tai_lieu_co_chunk_kho_ready_ngay(client, conn, docs, user_headers, fake_gemini):
    doc_id = await docs(doc_type="exam", data=_book(), description="Đề cuối kỳ 2024.")
    await corpus_chunk(conn, doc_id, 0, pages=(0,))
    await corpus_chunk(conn, doc_id, 1, pages=(1, 2))

    body = await _open(client, doc_id, user_headers)

    assert body["read"] == {"status": "ready", "source": "corpus", "page_count": 3, "reason": None,
                            "partial": False}
    assert await conn.fetchval("SELECT count(*) FROM document_reads WHERE document_id = $1", doc_id) == 0
    study = (await _ai(client, doc_id))["study"]
    assert study["status"] == "ready" and study["summary"] is None     # có mô tả ⇒ không xin tóm tắt
    assert fake_gemini["study"] == ["StudyQuestions"]
    assert await conn.fetchval("SELECT based_on FROM document_study WHERE document_id = $1", doc_id) == "corpus"


async def test_chunk_kho_chua_co_vector_la_dang_cap_nhat(client, conn, docs, user_headers):
    doc_id = await docs(doc_type="exam", data=_book())
    await corpus_chunk(conn, doc_id, 0)
    await corpus_chunk(conn, doc_id, 1, embedded=False)

    body = await _open(client, doc_id, user_headers)

    assert body["read"]["status"] == "updating"
    assert await conn.fetchval("SELECT count(*) FROM document_reads WHERE document_id = $1", doc_id) == 0


# ── Trần, đồng thời, xoá, thử lại ────────────────────────────────────────────────────────────────


async def test_tran_tai_lieu_moi_moi_nguoi_moi_ngay(client, conn, docs, user_headers, fake_embed, fake_gemini,
                                                   monkeypatch):
    monkeypatch.setattr(document_reader, "TRIGGERS_PER_USER_DAY", 1)
    first = await docs(data=_book())
    second = await docs(data=_book())

    await _open(client, first, user_headers)
    blocked = await _open(client, second, user_headers)

    assert blocked["read"]["status"] == "none" and blocked["read"]["reason"] == "user_day_cap"
    assert await conn.fetchval("SELECT count(*) FROM document_reads WHERE document_id = $1", second) == 0
    # Mở lại tài liệu đã đọc thì không tính là tài liệu mới.
    assert (await _open(client, first, user_headers))["read"]["status"] == "ready"


async def test_hai_luot_mo_cung_luc_chi_doc_mot_lan(client, conn, docs, user_headers, fake_embed, fake_gemini):
    doc_id = await docs(data=_book())

    await asyncio.gather(_open(client, doc_id, user_headers), _open(client, doc_id, user_headers))

    assert (await _ai(client, doc_id))["read"]["status"] == "ready"
    assert await conn.fetchval("SELECT count(*) FROM document_read_extractions WHERE document_id = $1", doc_id) == 1
    assert len(fake_embed["calls"]) == 1
    assert await conn.fetchval("SELECT count(*) FROM ai_usage WHERE document_id = $1 AND purpose = 'document_study'",
                               doc_id) == 1


async def test_xoa_tai_lieu_giua_chung_thi_dung(client, conn, docs, user_headers, fake_embed):
    doc_id = await docs(data=_book())

    async def xoa():
        await conn.execute("UPDATE documents SET deleted_at = now() WHERE id = $1", doc_id)

    fake_embed["during"] = xoa
    await _open(client, doc_id, user_headers)

    assert await conn.fetchval("SELECT count(*) FROM document_read_chunks WHERE document_id = $1", doc_id) == 0
    assert await conn.fetchval("SELECT status FROM document_reads WHERE document_id = $1", doc_id) == "embedding"
    stats = await conn.fetchval("SELECT stats FROM document_read_extractions WHERE document_id = $1", doc_id)
    assert json.loads(stats)["error"] == "lease_lost"


async def test_loi_thu_lai_duoc_sau_han(client, conn, docs, user_headers, fake_embed, fake_gemini):
    doc_id = await docs(data=_book())
    fake_embed["fail"] = True
    await _open(client, doc_id, user_headers)
    state = (await _ai(client, doc_id))["read"]
    assert state["status"] == "failed" and state["reason"] == "embed_failed"

    # Chưa quá hạn: mở lại không đọc lại.
    fake_embed["fail"] = False
    assert (await _open(client, doc_id, user_headers))["read"]["status"] == "failed"

    await conn.execute("UPDATE document_reads SET updated_at = now() - interval '7 hours' WHERE document_id = $1",
                       doc_id)
    await _open(client, doc_id, user_headers)
    assert (await _ai(client, doc_id))["read"]["status"] == "ready"
    assert await conn.fetchval("SELECT count(*) FROM document_read_extractions WHERE document_id = $1", doc_id) == 2


async def test_no_text_khong_bao_gio_thu_lai(client, conn, docs, user_headers, fake_embed, fake_gemini):
    fake_gemini["page_text"] = lambda p: ""                 # trang trắng thật
    doc_id = await docs(data=text_pdf([[]]))
    await _open(client, doc_id, user_headers)
    assert (await _ai(client, doc_id))["read"]["reason"] == "no_text"

    await conn.execute("UPDATE document_reads SET updated_at = now() - interval '7 hours' WHERE document_id = $1",
                       doc_id)
    await _open(client, doc_id, user_headers)
    assert (await _ai(client, doc_id))["read"]["status"] == "failed"
    assert await conn.fetchval("SELECT count(*) FROM document_read_extractions WHERE document_id = $1", doc_id) == 1
