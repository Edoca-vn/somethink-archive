"""
Plan B, B3 — xử lý nền PDF đính kèm chat (`app/attachment_pipeline.py`): lớp chữ, vision, chunk, embed, `ready`.

`httpx.ASGITransport` chạy xong `BackgroundTasks` trước khi trả response, nên ngay sau POST là đọc được kết quả.
Gemini giả ở hai chỗ: `embed_worker.embed_documents` (embedding) và `pdf_vision._generate` (vision). Vision giả
ở tầng thấp nhất nên thang, slot và dòng sổ `ai_usage` vẫn chạy thật; vì vậy fixture vision đặt một key giả.

Ba điều phải giữ, đừng xoá các ca khoá chúng:
  · **Xoá file giữa chừng là dừng** (`test_xoa_file_giua_chung_thi_dung`): lease theo `updated_at` là thứ duy
    nhất chặn việc tốn tiền tiếp tục chạy cho một file người dùng đã bỏ.
  · **Trần vision đếm từ sổ `ai_usage`**: chèn sẵn dòng sổ là chạm trần, không cần gọi Gemini thật.
  · **Hai lượt cùng một file chỉ một lượt chạy** (`test_hai_luot_cung_file_chi_mot_luot_claim`).
"""

import asyncio
import json
import shutil
import uuid
from types import SimpleNamespace

import pytest
from google.genai import errors

from app import attachment_pipeline, embed_worker, llm_pool, pdf_vision
from app.config import CHAT_UPLOADS_DIR
from app.embedding import EMBED_DIM, EmbedResult
from tests.conftest import ADMIN_ID, USER_ID, use_gemini_keys
from tests.pdf_samples import text_pdf

URL = "/api/chat/attachments"
LINE = "Đây là một dòng nội dung của giáo trình, đủ dài để trang này qua ngưỡng lớp chữ."


@pytest.fixture(autouse=True)
def _rl_reset():
    from app.ratelimit import _buckets

    _buckets.clear()
    yield
    _buckets.clear()


@pytest.fixture(autouse=True)
def _pipeline_state():
    attachment_pipeline.reset_state()
    yield
    attachment_pipeline.reset_state()


@pytest.fixture(autouse=True)
async def _don_bang(conn):
    """Xoá theo chiều khoá ngoại: chunk → phiên bản trích → sổ → file → hội thoại."""
    yield
    await conn.execute("DELETE FROM chat_attachment_chunks")
    await conn.execute("DELETE FROM chat_attachment_extractions")
    await conn.execute("DELETE FROM ai_usage WHERE purpose IN ('extract_chat_attachment', 'embed_chat_attachment')")
    await conn.execute("DELETE FROM chat_attachments")
    await conn.execute("DELETE FROM chat_conversations")
    for uid in (USER_ID, ADMIN_ID):
        shutil.rmtree(CHAT_UPLOADS_DIR / uid, ignore_errors=True)


@pytest.fixture
def fake_embed(monkeypatch):
    """Embedding giả; trả danh sách cỡ từng lô đã gọi."""
    calls: list[int] = []

    async def fake(texts):
        calls.append(len(texts))
        return [EmbedResult([1.0] + [0.0] * (EMBED_DIM - 1), None, False) for _ in texts]

    monkeypatch.setattr(embed_worker, "embed_documents", fake)
    return calls


def _scan_text(page: int) -> str:
    return (f"# Trang scan {page}\n\nNội dung chép từ ảnh của trang {page}, đủ dài để thành một đoạn văn.\n\n"
            "$$\n\\int_0^1 x^2 \\, dx = \\frac{1}{3}\n$$\n\n[Hình: đồ thị hàm số bậc hai.]")


@pytest.fixture
def fake_vision(monkeypatch):
    """Gemini vision giả ở `pdf_vision._generate`. `state["page_text"]` đổi được chữ trả về cho từng trang,
    `state["finish"]` đổi `finish_reason` theo trang, `state["fail"]` làm mọi lượt hỏng (400 ⇒ thang dừng ngay),
    `state["during"]` chạy trong lúc "gọi". `calls` ghi danh sách trang của từng lời gọi."""
    use_gemini_keys(monkeypatch, "khoa-gia-cho-test")
    state = {"calls": [], "fail": False, "page_text": _scan_text, "finish": lambda p: "STOP", "during": None}

    async def generate(client, model, contents, config):
        pages = [int(c.split()[1].rstrip(">")) for c in contents if isinstance(c, str) and c.startswith("<<<PAGE")]
        state["calls"].append(pages)
        if state["during"] is not None:
            await state["during"]()
        if state["fail"]:
            raise errors.APIError(400, {"error": {"code": 400, "status": "INVALID_ARGUMENT", "message": "hỏng"}})
        text = "\n".join(f"<<<PAGE {p}>>>\n{state['page_text'](p)}" for p in pages)
        return SimpleNamespace(
            text=text,
            usage_metadata=SimpleNamespace(prompt_token_count=1000, candidates_token_count=300,
                                           thoughts_token_count=None),
            candidates=[SimpleNamespace(finish_reason=SimpleNamespace(name=state["finish"](pages[0])))],
        )

    monkeypatch.setattr(pdf_vision, "_generate", generate)
    return state


def _text_page(title: str = "", n: int = 6) -> list[str]:
    return ([title] if title else []) + [LINE] * n


async def _gui(client, headers, data: bytes, name: str = "tai-lieu.pdf"):
    r = await client.post(URL, headers=headers, files={"file": (name, data, "application/pdf")})
    assert r.status_code == 202, r.text
    return r.json()["attachment"]["id"]


async def _xem(client, headers, aid: str) -> dict:
    r = await client.get(f"{URL}/{aid}", headers=headers)
    assert r.status_code == 200
    return r.json()["attachment"]


async def _extractions(conn, aid: str):
    rows = await conn.fetch(
        "SELECT * FROM chat_attachment_extractions WHERE attachment_id = $1 ORDER BY version", uuid.UUID(aid),
    )
    return [{**dict(r), "stats": json.loads(r["stats"]) if r["stats"] else None} for r in rows]


def _vdir(aid: str, version: int = 1):
    return CHAT_UPLOADS_DIR / USER_ID / aid / f"v{version}"


# ── Thành công ───────────────────────────────────────────────────────────────────────────────────


async def test_pdf_co_chu_thanh_ready(client, conn, user_headers, fake_embed):
    data = text_pdf([_text_page("Chương 1. Giới hạn"), _text_page()])

    aid = await _gui(client, user_headers, data, name="Giải tích.pdf")

    a = await _xem(client, user_headers, aid)
    assert a["status"] == "ready"
    assert a["error_code"] is None and a["error_message"] is None
    assert a["stats"]["pages"] == 2 and a["stats"]["pages_text_layer"] == 2 and a["stats"]["pages_vision"] == 0
    assert a["stats"]["error"] is None and a["stats"]["truncated"] is False

    (ext,) = await _extractions(conn, aid)
    assert (ext["version"], ext["extractor_version"], ext["chunker_version"]) == (1, 1, 1)
    assert ext["n_chunks"] >= 1 and ext["pages_text_layer"] == 2 and ext["pages_skipped"] == 0
    assert await conn.fetchval("SELECT active_extraction_id FROM chat_attachments WHERE id = $1",
                               uuid.UUID(aid)) == ext["id"]

    chunks = await conn.fetch(
        "SELECT * FROM chat_attachment_chunks WHERE attachment_id = $1 ORDER BY chunk_index", uuid.UUID(aid),
    )
    assert len(chunks) == ext["n_chunks"]
    conv = await conn.fetchval("SELECT conversation_id FROM chat_attachments WHERE id = $1", uuid.UUID(aid))
    for c in chunks:
        assert c["embedding"] is not None and c["embedded_at"] is not None
        assert c["conversation_id"] == conv and c["extraction_id"] == ext["id"]
        assert c["source"] == "text_layer"
    assert chunks[0]["content"].startswith("[Giải tích.pdf · tr. 1")
    assert chunks[0]["heading_path"] == "Chương 1. Giới hạn"

    assert sorted(p.name for p in _vdir(aid).iterdir()) == ["chunks.json", "merged.md", "text_layer.json",
                                                             "vision.json"]
    assert "<<<PAGE 2>>>" in (_vdir(aid) / "merged.md").read_text(encoding="utf-8")

    usage = await conn.fetch("SELECT * FROM ai_usage WHERE attachment_id = $1", uuid.UUID(aid))
    assert [u["purpose"] for u in usage] == ["embed_chat_attachment"]
    assert str(usage[0]["user_id"]) == USER_ID
    assert usage[0]["items"] == len(chunks) and usage[0]["input_chars"] == sum(len(c["content"]) for c in chunks)


async def test_pdf_scan_doc_bang_vision(client, conn, user_headers, fake_vision, fake_embed):
    aid = await _gui(client, user_headers, text_pdf([[], []]))

    a = await _xem(client, user_headers, aid)
    assert a["status"] == "ready"
    assert a["stats"]["pages_vision"] == 2 and a["stats"]["pages_text_layer"] == 0
    assert a["stats"]["vision_models"] == ["gemini-2.5-flash-lite"]
    assert fake_vision["calls"] == [[1], [2]]          # mỗi trang một lời gọi

    chunks = await conn.fetch("SELECT source, content FROM chat_attachment_chunks WHERE attachment_id = $1",
                              uuid.UUID(aid))
    assert {c["source"] for c in chunks} == {"vision"}
    noi_dung = "\n".join(c["content"] for c in chunks)
    assert "[Hình: đồ thị hàm số bậc hai.]" in noi_dung and "\\frac{1}{3}" in noi_dung

    usage = await conn.fetch(
        "SELECT * FROM ai_usage WHERE attachment_id = $1 AND purpose = 'extract_chat_attachment'", uuid.UUID(aid),
    )
    assert [(u["items"], u["input_tokens"], u["output_tokens"], u["model"]) for u in usage] == [
        (1, 1000, 300, "gemini-2.5-flash-lite"),
    ] * 2
    assert {str(u["user_id"]) for u in usage} == {USER_ID}

    vision = json.loads((_vdir(aid) / "vision.json").read_text(encoding="utf-8"))
    assert [c["page"] for c in vision["calls"]] == [1, 2]
    assert vision["pages"]["1"].startswith("# Trang scan 1")      # dòng <<<PAGE n>>> đã bóc


async def test_trang_cham_tran_token_bi_bo(client, conn, user_headers, fake_vision, fake_embed):
    """Một trang chạm max_output_tokens là model đang lặp: bỏ cả trang, không giữ phần đã chép; lời gọi vẫn vào sổ."""
    fake_vision["finish"] = lambda p: "MAX_TOKENS" if p == 2 else "STOP"
    fake_vision["page_text"] = lambda p: _scan_text(p) if p == 1 else "Iphone 1 12000\n" * 50

    aid = await _gui(client, user_headers, text_pdf([[], []]))

    a = await _xem(client, user_headers, aid)
    assert a["status"] == "ready"
    assert a["stats"]["skipped"]["vision_truncated"] == [2]
    assert (a["stats"]["pages_vision"], a["stats"]["pages_skipped"]) == (1, 1)
    chunks = await conn.fetch("SELECT content FROM chat_attachment_chunks WHERE attachment_id = $1", uuid.UUID(aid))
    noi_dung = "\n".join(c["content"] for c in chunks)
    assert "Iphone" not in noi_dung
    assert await conn.fetchval("SELECT count(*) FROM ai_usage WHERE attachment_id = $1 "
                               "AND purpose = 'extract_chat_attachment'", uuid.UUID(aid)) == 2
    vision = json.loads((_vdir(aid) / "vision.json").read_text(encoding="utf-8"))
    assert "2" not in vision["pages"]
    assert vision["calls"][1]["max_tokens"] is True and "Iphone" in vision["calls"][1]["text"]


async def test_pdf_lai_chi_gui_vision_trang_khong_dat(client, conn, user_headers, fake_vision, fake_embed):
    """Trang chỉ có chữ "GIẢI" (dưới 40 ký tự) là trang có thân là ảnh: phải đi vision."""
    aid = await _gui(client, user_headers, text_pdf([_text_page("Câu 1. Đề bài"), ["GIẢI"], _text_page()]))

    a = await _xem(client, user_headers, aid)
    assert a["status"] == "ready"
    assert fake_vision["calls"] == [[2]]
    assert (a["stats"]["pages_text_layer"], a["stats"]["pages_vision"]) == (2, 1)


# ── Trần vision ──────────────────────────────────────────────────────────────────────────────────


async def _da_dung_vision(conn, user_id, items: int):
    await conn.execute(
        "INSERT INTO ai_usage (purpose, model, user_id, items) VALUES ('extract_chat_attachment', 'x', $1, $2)",
        uuid.UUID(user_id) if user_id else None, items,
    )


async def test_het_tran_vision_nguoi(client, conn, user_headers, fake_vision, fake_embed, monkeypatch):
    monkeypatch.setattr(pdf_vision, "PAGES_PER_USER_DAY", 40)
    await _da_dung_vision(conn, USER_ID, 40)

    aid = await _gui(client, user_headers, text_pdf([[], []]))

    a = await _xem(client, user_headers, aid)
    assert (a["status"], a["error_code"]) == ("failed", "no_text_and_vision_quota")
    assert "40 trang" in a["error_message"]
    assert fake_vision["calls"] == []
    (ext,) = await _extractions(conn, aid)
    assert ext["stats"]["skipped"]["vision_user_day"] == [1, 2]
    assert ext["stats"]["error"] == "no_text_and_vision_quota"


async def test_tran_nguoi_con_mot_phan_thi_thu_lo(client, conn, user_headers, fake_vision, fake_embed, monkeypatch):
    monkeypatch.setattr(pdf_vision, "PAGES_PER_USER_DAY", 40)
    await _da_dung_vision(conn, USER_ID, 39)

    aid = await _gui(client, user_headers, text_pdf([[], [], []]))

    a = await _xem(client, user_headers, aid)
    assert a["status"] == "ready"                      # còn chữ của trang 1 ⇒ vẫn ready, kèm cảnh báo trong stats
    assert fake_vision["calls"] == [[1]]
    assert a["stats"]["skipped"]["vision_user_day"] == [2, 3]
    assert a["stats"]["pages_skipped"] == 2


async def test_het_tran_vision_toan_he(client, conn, user_headers, fake_vision, fake_embed, monkeypatch):
    monkeypatch.setattr(pdf_vision, "PAGES_GLOBAL_DAY", 5)
    await _da_dung_vision(conn, None, 5)

    aid = await _gui(client, user_headers, text_pdf([[]]))

    a = await _xem(client, user_headers, aid)
    assert a["error_code"] == "no_text_and_vision_quota"
    (ext,) = await _extractions(conn, aid)
    assert ext["stats"]["skipped"]["vision_global_day"] == [1]


async def test_tran_trang_vision_moi_file(client, user_headers, fake_vision, fake_embed, monkeypatch):
    monkeypatch.setattr(pdf_vision, "MAX_PAGES_PER_FILE", 2)

    aid = await _gui(client, user_headers, text_pdf([_text_page(), [], [], []]))

    a = await _xem(client, user_headers, aid)
    assert a["status"] == "ready"
    assert fake_vision["calls"] == [[2], [3]]
    assert a["stats"]["skipped"]["vision_file_cap"] == [4]


# ── Hỏng ─────────────────────────────────────────────────────────────────────────────────────────


async def test_vision_loi_thi_extract_failed(client, conn, user_headers, fake_vision, fake_embed):
    fake_vision["fail"] = True

    aid = await _gui(client, user_headers, text_pdf([[], []]))

    a = await _xem(client, user_headers, aid)
    assert (a["status"], a["error_code"]) == ("failed", "extract_failed")
    assert a["stats"] is None                          # chưa có phiên bản trích nào thành công
    (ext,) = await _extractions(conn, aid)
    assert ext["stats"]["skipped"]["vision_failed"] == [1, 2]
    assert await conn.fetchval("SELECT count(*) FROM ai_usage WHERE attachment_id = $1", uuid.UUID(aid)) == 0


async def test_embed_loi_thi_embed_failed(client, conn, user_headers, monkeypatch):
    async def hong(texts):
        raise llm_pool.LlmFailure(llm_pool.OTHER, RuntimeError("400"))

    monkeypatch.setattr(embed_worker, "embed_documents", hong)

    aid = await _gui(client, user_headers, text_pdf([_text_page()]))

    a = await _xem(client, user_headers, aid)
    assert (a["status"], a["error_code"]) == ("failed", "embed_failed")
    assert a["error_message"]
    assert await conn.fetchval("SELECT count(*) FROM chat_attachment_chunks WHERE attachment_id = $1",
                               uuid.UUID(aid)) == 0
    assert await conn.fetchval("SELECT active_extraction_id FROM chat_attachments WHERE id = $1",
                               uuid.UUID(aid)) is None


async def test_pdf_trang_tinh_thi_no_text(client, user_headers, fake_vision, fake_embed):
    fake_vision["page_text"] = lambda p: ""

    aid = await _gui(client, user_headers, text_pdf([[], []]))

    a = await _xem(client, user_headers, aid)
    assert (a["status"], a["error_code"]) == ("failed", "no_text")
    assert fake_embed == []


async def test_tran_ky_tu_cat_va_khong_gui_vision_trang_sau_tran(client, conn, user_headers, fake_vision, fake_embed,
                                                                   monkeypatch):
    monkeypatch.setattr(attachment_pipeline, "MAX_CHARS_PER_FILE", 600)

    aid = await _gui(client, user_headers, text_pdf([_text_page(), _text_page(), []]))

    a = await _xem(client, user_headers, aid)
    assert a["status"] == "ready"
    assert a["stats"]["truncated"] is True
    assert a["stats"]["total_chars"] <= 600
    assert a["stats"]["skipped"]["over_char_cap"] == [3]
    assert fake_vision["calls"] == []


# ── Lease, quét nền, claim ───────────────────────────────────────────────────────────────────────


async def test_xoa_file_giua_chung_thi_dung(client, conn, user_headers, fake_vision, fake_embed):
    """Người dùng xoá file trong lúc vòng vision đầu đang chạy: vòng sau không được gọi, không chunk nào vào DB."""
    async def xoa():
        fake_vision["during"] = None          # các trang trong vòng gọi song song: chỉ xoá một lần trên `conn`
        await conn.execute("UPDATE chat_attachments SET deleted_at = now(), updated_at = now()")

    fake_vision["during"] = xoa

    aid = await _gui(client, user_headers, text_pdf([[] for _ in range(6)]))

    assert fake_vision["calls"] == [[1], [2], [3], [4]]
    assert fake_embed == []
    assert await conn.fetchval("SELECT count(*) FROM chat_attachment_chunks") == 0
    row = await conn.fetchrow("SELECT status, active_extraction_id FROM chat_attachments WHERE id = $1",
                              uuid.UUID(aid))
    assert (row["status"], row["active_extraction_id"]) == ("extracting", None)
    (ext,) = await _extractions(conn, aid)
    assert ext["stats"]["error"] == "lease_lost"


async def test_xoa_hoi_thoai_giua_chung_cung_dung(client, conn, user_headers, fake_vision, fake_embed):
    async def xoa():
        fake_vision["during"] = None
        await conn.execute("UPDATE chat_conversations SET deleted_at = now()")

    fake_vision["during"] = xoa

    await _gui(client, user_headers, text_pdf([[] for _ in range(6)]))

    assert fake_vision["calls"] == [[1], [2], [3], [4]]
    assert await conn.fetchval("SELECT count(*) FROM chat_attachment_chunks") == 0


async def _gui_khong_xu_ly(client, headers, monkeypatch, data: bytes) -> str:
    goc = attachment_pipeline.process_safe

    async def bo_qua(_id):
        return None

    monkeypatch.setattr(attachment_pipeline, "process_safe", bo_qua)
    try:
        return await _gui(client, headers, data)
    finally:
        monkeypatch.setattr(attachment_pipeline, "process_safe", goc)


async def test_quet_nen_nhan_file_ket_bo_qua_file_moi(client, conn, user_headers, fake_embed, monkeypatch):
    ket = await _gui_khong_xu_ly(client, user_headers, monkeypatch, text_pdf([_text_page()]))
    moi = await _gui_khong_xu_ly(client, user_headers, monkeypatch, text_pdf([_text_page()]))
    await conn.execute(
        "UPDATE chat_attachments SET status = 'extracting', updated_at = now() - interval '11 minutes' WHERE id = $1",
        uuid.UUID(ket),
    )

    assert await attachment_pipeline.sweep_stale() == 1

    assert (await _xem(client, user_headers, ket))["status"] == "ready"
    assert (await _xem(client, user_headers, moi))["status"] == "uploaded"


async def test_quet_nen_bo_qua_file_dang_xu_ly_trong_tien_trinh(client, conn, user_headers, fake_embed, monkeypatch):
    aid = await _gui_khong_xu_ly(client, user_headers, monkeypatch, text_pdf([_text_page()]))
    await conn.execute("UPDATE chat_attachments SET updated_at = now() - interval '11 minutes'")
    attachment_pipeline._inflight.add(uuid.UUID(aid))

    assert await attachment_pipeline.sweep_stale() == 0
    assert (await _xem(client, user_headers, aid))["status"] == "uploaded"


async def test_hai_luot_cung_file_chi_mot_luot_claim(client, conn, user_headers, fake_embed, monkeypatch):
    aid = await _gui_khong_xu_ly(client, user_headers, monkeypatch, text_pdf([_text_page()]))

    await asyncio.gather(attachment_pipeline.process(uuid.UUID(aid)), attachment_pipeline.process(uuid.UUID(aid)))

    assert len(await _extractions(conn, aid)) == 1
    assert (await _xem(client, user_headers, aid))["status"] == "ready"


async def test_file_trung_khong_xu_ly_lai(client, conn, user_headers, fake_embed):
    data = text_pdf([_text_page()])
    aid = await _gui(client, user_headers, data)
    conv = (await _xem(client, user_headers, aid))["conversation_id"]

    r = await client.post(URL, headers=user_headers, files={"file": ("x.pdf", data, "application/pdf")},
                          data={"conversation_id": conv})

    assert r.status_code == 200 and r.json()["duplicate"] is True
    assert len(await _extractions(conn, aid)) == 1
