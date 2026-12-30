"""
Nhóm F1 — hội thoại chatbot sống vĩnh viễn (`chat_conversations`, migration 043).

🚨 CA QUAN TRỌNG NHẤT CỦA CẢ FILE là `test_xoa_hoi_thoai_KHONG_hoan_lai_tran`. Sổ cái `chat_answers`
vừa là nội dung hội thoại vừa là TRẦN CHI TIÊU (`app/budget.py`), nên một đường xoá làm đúng "nghĩa
đen" — xoá luôn các lượt — sẽ mở ra: hỏi tới khi chạm trần → xoá hội thoại → sổ cái về 0 → hỏi tiếp,
vô hạn. Triệu chứng duy nhất là hoá đơn: không exception, không event lạ, không dòng log nào. Ca đó
là thứ duy nhất bắt được, nên nếu có ai đó xoá bớt test ở file này thì đừng xoá nó.

Hai cái bẫy khác:
  · **Của người khác phải ra 404, KHÔNG phải 403.** 403 là xác nhận rằng cái id họ đoán có thật.
  · **Thứ hạng nguồn phải khớp `source_ids`.** `WHERE id = ANY($1)` mất thứ tự trong im lặng, mà
    `[^n]` thì đánh số 1-based TRÊN CHÍNH mảng đó ⇒ sai thứ tự là trích dẫn trỏ nhầm tài liệu.
    Test dựng thẳng một dòng `chat_answers` với `source_ids` xáo trộn thay vì trông vào xếp hạng
    truy hồi — xếp hạng đổi theo corpus, còn cái cần khoá ở đây là "trả đúng thứ tự đã ghi".
"""

import asyncio
import json
import uuid

import pytest

from app import budget
from app.embedding import EMBED_DIM, vec_literal
from tests.conftest import ADMIN_ID, USER_ID

VEC = [0.0] * EMBED_DIM
VEC[0] = 1.0


@pytest.fixture(autouse=True)
def _rl_reset():
    from app.ratelimit import _buckets

    _buckets.clear()
    yield
    _buckets.clear()


@pytest.fixture(autouse=True)
async def _don_bang(conn):
    """Trần cộng dồn theo ngày ⇒ rác của ca trước sẽ chặn ca sau. Xoá lượt TRƯỚC hội thoại."""
    yield
    await conn.execute("DELETE FROM chat_feedback")
    await conn.execute("DELETE FROM chat_answers")
    await conn.execute("DELETE FROM chat_conversations")


@pytest.fixture
async def de_chat(conn):
    """Một đề có chunk + embedding khớp `VEC` ⇒ cosine = 1.0, chắc chắn qua cổng liên quan."""
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name) "
        "VALUES ($1, $2, 'exam', 'done', 'Conv test')",
        doc_id, course_id,
    )
    await conn.execute(
        "INSERT INTO document_chunks (document_id, course_id, doc_type, chunk_index, content, "
        "embedding, metadata) VALUES ($1, 'g-gt1', 'exam', 0, $2, $3::vector, $4::jsonb)",
        doc_id,
        "[Giải tích 1] Bài 1. Tính đạo hàm hàm hợp f(x) = sin(x^2).",
        vec_literal(VEC),
        json.dumps({"bai_label": "Bài 1"}),
    )
    try:
        yield doc_id
    finally:
        await conn.execute("DELETE FROM document_chunks WHERE document_id = $1", doc_id)
        await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


@pytest.fixture
async def ba_de(conn):
    """Ba tài liệu trần (không cần chunk) — chỉ để kiểm THỨ HẠNG khi dựng lại nguồn."""
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    ids = [uuid.uuid4() for _ in range(3)]
    for i, did in enumerate(ids):
        await conn.execute(
            "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name) "
            "VALUES ($1, $2, 'exam', 'done', $3)",
            did, course_id, f"Đề số {i + 1}",
        )
    try:
        yield ids
    finally:
        await conn.execute("DELETE FROM documents WHERE id = ANY($1)", ids)


@pytest.fixture
def gia_lap_embed(monkeypatch):
    async def _fake(q):
        return VEC

    monkeypatch.setattr("app.routes.chat.embed_query", _fake)


@pytest.fixture
def dem_sinh(monkeypatch):
    """`stream_answer` giả, ĐẾM SỐ LẦN GỌI — `len(...) == 0` là bằng chứng trực tiếp trần đã chặn."""
    goi: list[str] = []

    async def _fake_stream(query, khoi_nguon, history=None, query_goc=None, pham_vi=None,
                           giu_marker=False, khoi_dinh_kem=""):
        goi.append(query)
        yield {"type": "_model", "model": "test-model"}
        yield {"type": "delta", "text": "Theo [^1], quy tắc dây chuyền."}
        yield {"type": "_meta", "model": "test-model", "prompt_tokens": 100,
               "output_tokens": 20, "ttft_ms": 50, "finish_reason": "STOP"}

    monkeypatch.setattr("app.routes.chat.stream_answer", _fake_stream)
    return goi


@pytest.fixture
def gia_lap_rewrite(monkeypatch):
    async def _fake(q, cat, history, prev_filters):
        return {"query": q, "status": "skipped", "parsed": None, "ms": 0, "slots": None,
                "prompt_tokens": None, "output_tokens": None, "bo_cong": [], "can_tim": None}

    monkeypatch.setattr("app.routes.chat.hieu_cau_hoi_tiep", _fake)


def _parse_ndjson(content: bytes) -> list[dict]:
    return [json.loads(l) for l in content.decode().strip().split("\n") if l.strip()]


def _ev(events: list[dict], loai: str) -> dict:
    for e in events:
        if e["type"] == loai:
            return e
    raise AssertionError(f"stream thiếu event '{loai}'; có: {[e['type'] for e in events]}")


async def _hoi(client, headers, query="tính đạo hàm hàm hợp", **body) -> list[dict]:
    r = await client.post("/api/chat", json={"query": query, **body}, headers=headers)
    assert r.status_code == 200, r.text
    return _parse_ndjson(r.content)


async def _bom_tran(conn):
    """Bơm một dòng đã tiêu vượt trần CHUNG. `user_id=None` = 'người nào đó đã tiêu'.

    ⚠ Suy TỪ HẰNG SỐ chứ không viết số cứng: bản cũ ghi thẳng 200000 và im lặng chết khi trần được
    nhân 3 (08/08/2026) — 200000 < 300000 nên không còn chạm trần, và ca quan trọng nhất của file
    này (`test_xoa_hoi_thoai_KHONG_hoan_lai_tran`) chuyển sang đo một thứ khác hẳn ý định.
    """
    await conn.execute(
        "INSERT INTO chat_answers (user_id, query, used_vector, mode, prompt_tokens, output_tokens) "
        "VALUES (NULL, 'bom tran', true, 'generate', $1, $2)",
        budget.NGAN_SACH_CHUNG_VAO * 2, budget.NGAN_SACH_CHUNG_RA * 2,
    )


# ── 🚨 Ca chính: xoá hội thoại không được hoàn lại trần ──────────────────────────────────────────


async def test_xoa_hoi_thoai_KHONG_hoan_lai_tran(
    client, conn, user_headers, user_in_db, de_chat, gia_lap_embed, dem_sinh, gia_lap_rewrite
):
    """🚨 Lỗ hổng đắt nhất của nhóm F1, và nó chỉ hiện ra trên hoá đơn.

    Nếu `DELETE /conversations/{id}` xoá luôn các dòng `chat_answers` thì "hết hạn mức" trở thành một
    nút bấm để đặt lại hạn mức. Ca này khoá cả hai đầu: trần vẫn cắn SAU khi xoá, và các dòng chi phí
    vẫn nằm nguyên trong sổ cái.
    """
    await _bom_tran(conn)

    ev1 = await _hoi(client, user_headers)
    conv_id = _ev(ev1, "filters")["conversation_id"]
    assert _ev(ev1, "filters")["budget"] == "chung"      # đã chạm trần từ trước
    assert len(dem_sinh) == 0

    r = await client.delete(f"/api/chat/conversations/{conv_id}", headers=user_headers)
    assert r.status_code == 200, r.text

    # 1. Dòng chi phí PHẢI còn nguyên — xoá là xoá khỏi tầm mắt, không xoá khỏi sổ cái.
    con_lai = await conn.fetchval(
        "SELECT count(*) FROM chat_answers WHERE conversation_id = $1", uuid.UUID(conv_id)
    )
    assert con_lai == 1

    # 2. Và trần vẫn phải cắn ở lượt sau. Hỏi KHÔNG kèm conversation_id (hội thoại cũ đã xoá) —
    #    đúng đường mà một người đi khai thác lỗ hổng sẽ đi.
    ev2 = await _hoi(client, user_headers, query="còn tích phân thì sao")
    assert _ev(ev2, "filters")["budget"] == "chung"
    assert _ev(ev2, "filters")["mode"] == "list"
    assert len(dem_sinh) == 0                            # KHÔNG lần gọi model nào, cả hai lượt


# ── Gắn lượt vào hội thoại ───────────────────────────────────────────────────────────────────────


async def test_khong_gui_id_thi_mo_hoi_thoai_moi(
    client, conn, user_headers, user_in_db, de_chat, gia_lap_embed, dem_sinh, gia_lap_rewrite
):
    events = await _hoi(client, user_headers, query="tính đạo hàm hàm hợp")
    f = _ev(events, "filters")
    conv_id = f["conversation_id"]
    assert conv_id                                       # có mặt ở event ĐẦU TIÊN

    r = await conn.fetchrow(
        "SELECT conversation_id FROM chat_answers WHERE query = 'tính đạo hàm hàm hợp'"
    )
    assert str(r["conversation_id"]) == conv_id

    tieu_de = await conn.fetchval("SELECT title FROM chat_conversations WHERE id = $1",
                                  uuid.UUID(conv_id))
    assert tieu_de == "tính đạo hàm hàm hợp"             # cắt từ câu hỏi đầu, không gọi model


async def test_gui_lai_id_thi_noi_vao_cung_hoi_thoai(
    client, conn, user_headers, user_in_db, de_chat, gia_lap_embed, dem_sinh, gia_lap_rewrite
):
    ev1 = await _hoi(client, user_headers, query="câu một")
    conv_id = _ev(ev1, "filters")["conversation_id"]

    ev2 = await _hoi(client, user_headers, query="câu hai", conversation_id=conv_id)
    assert _ev(ev2, "filters")["conversation_id"] == conv_id

    assert await conn.fetchval("SELECT count(*) FROM chat_conversations") == 1
    assert await conn.fetchval(
        "SELECT count(*) FROM chat_answers WHERE conversation_id = $1", uuid.UUID(conv_id)
    ) == 2


async def test_luot_bi_tran_chan_van_thuoc_hoi_thoai(
    client, conn, user_headers, user_in_db, de_chat, gia_lap_embed, dem_sinh, gia_lap_rewrite
):
    """Lượt hạ cấp có nguồn thật và người dùng ĐÃ ĐỌC nó ⇒ nó là một phần của hội thoại.

    Đặt đường tạo hội thoại vào trong nhánh `mode == 'generate'` sẽ đục lỗ trong lịch sử đúng vào
    những ngày chạm trần — tức đúng những ngày đáng đọc lại nhất.
    """
    await _bom_tran(conn)
    events = await _hoi(client, user_headers)
    conv_id = _ev(events, "filters")["conversation_id"]

    r = await client.get(f"/api/chat/conversations/{conv_id}", headers=user_headers)
    assert r.status_code == 200
    luot = r.json()["turns"]
    assert len(luot) == 1
    assert luot[0]["budget"] == "chung"                  # cùng bảng mã với event `filters`
    assert luot[0]["answer"] is None
    assert luot[0]["sources"]                            # vẫn còn nguồn để tra


async def test_hoi_thoai_cua_nguoi_khac_thi_404(
    client, conn, user_headers, user_in_db, admin_in_db, de_chat, gia_lap_embed,
    dem_sinh, gia_lap_rewrite
):
    """404 chứ không 403 — 403 là xác nhận rằng cái id họ đoán có thật."""
    cua_admin = await conn.fetchval(
        "INSERT INTO chat_conversations (user_id, title) VALUES ($1, 'của admin') RETURNING id",
        uuid.UUID(ADMIN_ID),
    )

    r = await client.post(
        "/api/chat",
        json={"query": "đạo hàm", "conversation_id": str(cua_admin)},
        headers=user_headers,
    )
    assert r.status_code == 404
    # Và KHÔNG được ghi lượt nào vào hội thoại của người ta.
    assert await conn.fetchval(
        "SELECT count(*) FROM chat_answers WHERE conversation_id = $1", cua_admin
    ) == 0

    assert (await client.get(f"/api/chat/conversations/{cua_admin}",
                             headers=user_headers)).status_code == 404
    assert (await client.delete(f"/api/chat/conversations/{cua_admin}",
                                headers=user_headers)).status_code == 404
    # Xoá hụt thì hội thoại của người ta vẫn phải còn sống.
    assert await conn.fetchval(
        "SELECT deleted_at FROM chat_conversations WHERE id = $1", cua_admin
    ) is None


async def test_hoi_thoai_da_xoa_mem_thi_404(
    client, user_headers, user_in_db, de_chat, gia_lap_embed, dem_sinh, gia_lap_rewrite
):
    ev = await _hoi(client, user_headers)
    conv_id = _ev(ev, "filters")["conversation_id"]
    assert (await client.delete(f"/api/chat/conversations/{conv_id}",
                                headers=user_headers)).status_code == 200

    for goi in (
        client.get(f"/api/chat/conversations/{conv_id}", headers=user_headers),
        client.post("/api/chat", json={"query": "hỏi tiếp", "conversation_id": conv_id},
                    headers=user_headers),
        client.delete(f"/api/chat/conversations/{conv_id}", headers=user_headers),
    ):
        assert (await goi).status_code == 404


async def test_id_rac_thi_404_chu_khong_500(client, user_headers, user_in_db):
    r = await client.get("/api/chat/conversations/khong-phai-uuid", headers=user_headers)
    assert r.status_code == 404


# ── Danh sách ────────────────────────────────────────────────────────────────────────────────────


async def test_danh_sach_chi_cua_minh_va_bo_hoi_thoai_rong(
    client, conn, user_headers, user_in_db, admin_in_db, de_chat, gia_lap_embed,
    dem_sinh, gia_lap_rewrite
):
    ev = await _hoi(client, user_headers, query="câu của tôi")
    cua_toi = _ev(ev, "filters")["conversation_id"]

    await conn.execute(
        "INSERT INTO chat_conversations (user_id, title) VALUES ($1, 'của admin')",
        uuid.UUID(ADMIN_ID),
    )
    # Hội thoại RỖNG của chính mình: tạo được (lượt hỏng ngay từ đầu) nhưng không có gì để đọc.
    await conn.execute(
        "INSERT INTO chat_conversations (user_id, title) VALUES ($1, 'rỗng')",
        uuid.UUID(USER_ID),
    )

    ds = (await client.get("/api/chat/conversations", headers=user_headers)).json()["conversations"]
    assert [c["id"] for c in ds] == [cua_toi]
    assert ds[0]["so_luot"] == 1
    assert ds[0]["title"] == "câu của tôi"


async def test_danh_sach_xep_theo_LUOT_CUOI_chu_khong_phai_ngay_tao(
    client, conn, user_headers, user_in_db, de_chat, gia_lap_embed, dem_sinh, gia_lap_rewrite
):
    """Hội thoại tạo tuần trước mà vừa hỏi tiếp sáng nay phải nằm TRÊN CÙNG — đó mới là thứ đang tìm."""
    cu = _ev(await _hoi(client, user_headers, query="hội thoại cũ"), "filters")["conversation_id"]
    moi = _ev(await _hoi(client, user_headers, query="hội thoại mới"), "filters")["conversation_id"]

    # Đẩy hội thoại "cũ" lùi hẳn về quá khứ, cả ngày tạo lẫn lượt của nó.
    await conn.execute(
        "UPDATE chat_conversations SET created_at = now() - interval '7 days' WHERE id = $1",
        uuid.UUID(cu),
    )
    ds = (await client.get("/api/chat/conversations", headers=user_headers)).json()["conversations"]
    assert [c["id"] for c in ds] == [moi, cu]            # lượt cuối của cả hai đều là hôm nay

    # Giờ hỏi tiếp vào hội thoại cũ ⇒ nó phải nhảy lên đầu dù created_at vẫn là 7 ngày trước.
    await _hoi(client, user_headers, query="hỏi tiếp", conversation_id=cu)
    ds = (await client.get("/api/chat/conversations", headers=user_headers)).json()["conversations"]
    assert [c["id"] for c in ds] == [cu, moi]


async def test_khach_khong_doc_duoc_danh_sach(client):
    assert (await client.get("/api/chat/conversations")).status_code == 401


# ── Dựng lại nguồn của lượt cũ ───────────────────────────────────────────────────────────────────


async def test_nguon_dung_lai_giu_dung_thu_hang_source_ids(client, conn, user_in_db, user_headers, ba_de):
    """🚨 `WHERE id = ANY($1)` mất thứ tự trong im lặng, mà `[^n]` đánh số 1-based trên mảng đó."""
    conv = await conn.fetchval(
        "INSERT INTO chat_conversations (user_id, title) VALUES ($1, 't') RETURNING id",
        uuid.UUID(USER_ID),
    )
    xao_tron = [ba_de[2], ba_de[0], ba_de[1]]
    await conn.execute(
        "INSERT INTO chat_answers (user_id, conversation_id, query, used_vector, mode, "
        "source_ids, context_ids) "
        "VALUES ($1, $2, 'câu cũ', true, 'generate', $3::uuid[], $3::uuid[])",
        uuid.UUID(USER_ID), conv, xao_tron,
    )

    r = await client.get(f"/api/chat/conversations/{conv}", headers=user_headers)
    assert r.status_code == 200
    nguon = r.json()["turns"][0]["sources"]
    assert [s["id"] for s in nguon] == [str(x) for x in xao_tron]
    assert [s["file_name"] for s in nguon] == ["Đề số 3", "Đề số 1", "Đề số 2"]
    assert all(s["available"] for s in nguon)
    # `context_ids` = `source_ids` ở lượt này ⇒ cả ba đều có số, theo đúng thứ tự đã lưu.
    assert [s["cite_index"] for s in nguon] == [1, 2, 3]
    # Dòng này KHÔNG có `context_chunks` (chèn tay, cột để trống = lượt trước migration 044) ⇒ không
    # đoạn trích. Đây là ca "lượt cũ" và nó phải chạy được, không lỗi.
    assert all(s["chunks"] == [] for s in nguon)


async def test_tai_lieu_bi_go_sau_do_van_giu_cho(client, conn, user_in_db, user_headers, ba_de):
    """Lượt cũ vẫn dựng lại được; nguồn đã gỡ mang `available=false` thay vì biến mất.

    Biến mất là làm lệch luôn cách đánh số của các nguồn phía sau — tức trích dẫn trỏ nhầm tài liệu.
    """
    conv = await conn.fetchval(
        "INSERT INTO chat_conversations (user_id, title) VALUES ($1, 't') RETURNING id",
        uuid.UUID(USER_ID),
    )
    await conn.execute(
        "INSERT INTO chat_answers (user_id, conversation_id, query, used_vector, mode, "
        "source_ids, context_ids) "
        "VALUES ($1, $2, 'câu cũ', true, 'generate', $3::uuid[], $3::uuid[])",
        uuid.UUID(USER_ID), conv, list(ba_de),
    )
    await conn.execute("UPDATE documents SET deleted_at = now() WHERE id = $1", ba_de[1])

    nguon = (await client.get(f"/api/chat/conversations/{conv}",
                              headers=user_headers)).json()["turns"][0]["sources"]
    assert [s["id"] for s in nguon] == [str(x) for x in ba_de]     # vẫn đủ 3, đúng chỗ
    assert [s["available"] for s in nguon] == [True, False, True]
    # Nguồn đã gỡ VẪN giữ số: `[^2]` trong câu trả lời cũ phải bấm được, nếu không thì đúng cái thẻ
    # giữ chỗ ta vừa cất công dựng lại trở thành cú bấm chết.
    assert [s["cite_index"] for s in nguon] == [1, 2, 3]


# ── Snapshot đoạn trích (migration 044) ──────────────────────────────────────────────────────────


async def _luot_cu(conn, **cot):
    """Chèn tay một hội thoại + một lượt. Trả về (conv_id, answer_id).

    Chèn tay chứ không đi qua `/api/chat` vì phần lớn ca dưới đây cần dựng những tổ hợp mà đường thật
    không tạo ra được trong một lượt (nguồn bị cổng chặn, lượt trước migration 044, phản hồi của
    người khác).
    """
    conv = await conn.fetchval(
        "INSERT INTO chat_conversations (user_id, title) VALUES ($1, 't') RETURNING id",
        uuid.UUID(USER_ID),
    )
    cot.setdefault("query", "câu cũ")
    cot.setdefault("used_vector", True)
    cot.setdefault("mode", "generate")
    ten = ", ".join(cot)
    o = ", ".join(f"${i + 3}" for i in range(len(cot)))
    aid = await conn.fetchval(
        f"INSERT INTO chat_answers (user_id, conversation_id, {ten}) "
        f"VALUES ($1, $2, {o}) RETURNING id",
        uuid.UUID(USER_ID), conv, *cot.values(),
    )
    return conv, aid


async def test_snapshot_duoc_ghi_khi_hoi_va_doc_lai_nguyen_ven(
    client, conn, user_headers, user_in_db, de_chat, gia_lap_embed, dem_sinh, gia_lap_rewrite
):
    """Vòng tròn đầy đủ: hỏi → snapshot vào DB → mở lại thấy đúng đoạn model đã đọc.

    Đây là lý do tồn tại của migration 044. Trước nó, mở lại hội thoại hôm qua sẽ thấy các thẻ nguồn
    TRỐNG dưới một câu trả lời đầy trích dẫn — nhóm G đưa trung bình 4,6 đoạn vào mỗi nguồn nên hố đó
    rộng gấp mấy lần trước.
    """
    ev = await _hoi(client, user_headers)
    conv_id = _ev(ev, "filters")["conversation_id"]
    assert len(dem_sinh) == 1                      # thật sự đã đi đường sinh, không phải nhánh 'list'

    # 1. Cột đã có chữ, và khoá của nó ĐÚNG BẰNG context_ids — không thừa nguồn nào bị cổng chặn.
    row = await conn.fetchrow(
        "SELECT context_ids, context_chunks FROM chat_answers WHERE conversation_id = $1",
        uuid.UUID(conv_id),
    )
    snap = json.loads(row["context_chunks"])
    assert set(snap) == {str(x) for x in row["context_ids"]}
    assert str(de_chat) in snap

    # 2. Mở lại: đoạn trích quay về nguyên văn, kèm số để chip [^1] bấm được.
    turns = (await client.get(f"/api/chat/conversations/{conv_id}",
                              headers=user_headers)).json()["turns"]
    s = next(s for s in turns[0]["sources"] if s["id"] == str(de_chat))
    assert s["cite_index"] == 1
    assert [c["content"] for c in s["chunks"]] == [
        "[Giải tích 1] Bài 1. Tính đạo hàm hàm hợp f(x) = sin(x^2)."
    ]
    assert s["chunks"][0]["bai_label"] == "Bài 1"   # giữ NGUYÊN hình dạng chunk của lượt đang chạy
    # 3. `context_chunks` là chi tiết nội bộ để dựng `sources` — không rò ra payload thành bản thứ hai.
    assert "context_chunks" not in turns[0]


# ── Ngữ cảnh đi suốt hội thoại (14/08/2026) ──────────────────────────────────────────────────────
# Đo trước đợt này: chỉ 2,40 trong 5,50 tài liệu của lượt trước quay lại được ở lượt sau, 1/10 lượt
# mất sạch. Ba ca dưới đây khoá ba nửa của đường chữa: mang nguyên văn sang, số bền qua các lượt, và
# tài liệu trôi chủ đề rớt xuống thẻ danh tính mà KHÔNG mất số.

VEC2 = [0.0] * EMBED_DIM
VEC2[1] = 1.0          # trực giao với VEC ⇒ cosine 0 ⇒ chắc chắn bị cổng liên quan chặn


@pytest.fixture
async def de_khac(conn):
    """Đề thứ hai, embedding TRỰC GIAO với `de_chat` — mỗi lượt hỏi nhắm trúng đúng một đề."""
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name) "
        "VALUES ($1, $2, 'exam', 'done', 'Conv test 2')",
        doc_id, course_id,
    )
    await conn.execute(
        "INSERT INTO document_chunks (document_id, course_id, doc_type, chunk_index, content, "
        "embedding, metadata) VALUES ($1, 'g-gt1', 'exam', 0, $2, $3::vector, $4::jsonb)",
        doc_id,
        "[Giải tích 1] Bài 9. Phát biểu công thức Green.",
        vec_literal(VEC2),
        json.dumps({"bai_label": "Bài 9"}),
    )
    try:
        yield doc_id
    finally:
        await conn.execute("DELETE FROM document_chunks WHERE document_id = $1", doc_id)
        await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


@pytest.fixture
def embed_theo_luot(monkeypatch):
    """`embed_query` giả, trả vector theo THỨ TỰ GỌI — lượt sau nhắm sang đề khác lượt trước.

    Vector cuối cùng được giữ lại cho mọi lệnh gọi sau, để test không phải đếm chính xác số lượt.
    """
    hang: list[list[float]] = [VEC]

    async def _fake(q):
        return hang.pop(0) if len(hang) > 1 else hang[0]

    monkeypatch.setattr("app.routes.chat.embed_query", _fake)
    return hang


@pytest.fixture
def bat_sinh(monkeypatch):
    """`stream_answer` giả, GIỮ LẠI cả lời gọi — khối <nguon> mới là thứ cần soi ở nhóm ca này."""
    goi: list[dict] = []

    async def _fake_stream(query, khoi_nguon, history=None, query_goc=None, pham_vi=None,
                           giu_marker=False, khoi_dinh_kem=""):
        goi.append({"query": query, "khoi_nguon": khoi_nguon, "history": history,
                    "giu_marker": giu_marker})
        yield {"type": "_model", "model": "test-model"}
        yield {"type": "delta", "text": "Theo [^1], quy tắc dây chuyền."}
        yield {"type": "_meta", "model": "test-model", "prompt_tokens": 100,
               "output_tokens": 20, "ttft_ms": 50, "finish_reason": "STOP"}

    monkeypatch.setattr("app.routes.chat.stream_answer", _fake_stream)
    return goi


async def test_tai_lieu_luot_truoc_duoc_mang_nguyen_van_sang_luot_sau(
    client, conn, user_headers, user_in_db, de_chat, gia_lap_embed, bat_sinh, gia_lap_rewrite
):
    """🚨 Ca chính của đợt này. Lượt 2 phải còn nhìn thấy CHỮ của tài liệu lượt 1.

    Dựng ca "lượt sau truy hồi trượt" bằng cách bỏ embedding của đề sau lượt 1 — đúng hình dạng thật
    khi corpus được đánh chỉ mục lại. `_VEC_SQL` lọc `embedding IS NOT NULL` nên đề rơi khỏi kết quả
    truy hồi, còn ngữ cảnh thì phải đi tiếp bằng snapshot của lượt trước.
    """
    ev = await _hoi(client, user_headers)
    conv_id = _ev(ev, "filters")["conversation_id"]
    assert str(de_chat) in bat_sinh[0]["khoi_nguon"] or "sin(x^2)" in bat_sinh[0]["khoi_nguon"]

    await conn.execute("UPDATE document_chunks SET embedding = NULL WHERE document_id = $1", de_chat)
    ev2 = await _hoi(client, user_headers, "giải thích rõ hơn ý đầu", conversation_id=conv_id)

    # 1. Chữ của lượt 1 có mặt trong lời nhắc lượt 2 — trước đợt này chỗ này rỗng.
    assert "Tính đạo hàm hàm hợp f(x) = sin(x^2)" in bat_sinh[1]["khoi_nguon"]
    assert 'da_doc="lượt trước"' not in bat_sinh[1]["khoi_nguon"]   # tầng 1, không phải thẻ rỗng

    # 2. Người dùng vẫn thấy thẻ nguồn cho nó, kèm nhãn "mang sang" và ĐÚNG số cũ.
    s = next(s for s in _ev(ev2, "sources")["sources"] if s["id"] == str(de_chat))
    assert (s["cite_index"], s["mang_sang"]) == (1, True)

    # 3. Sổ cái ghi nó là tài liệu model ĐÃ ĐỌC ở lượt 2, và số không đổi.
    row = await conn.fetchrow(
        "SELECT context_ids, cite_map FROM chat_answers WHERE conversation_id = $1 "
        "ORDER BY created_at DESC LIMIT 1",
        uuid.UUID(conv_id),
    )
    assert [str(x) for x in row["context_ids"]] == [str(de_chat)]
    assert json.loads(row["cite_map"]) == {str(de_chat): 1}


async def test_so_trich_dan_ben_qua_cac_luot_va_tai_lieu_moi_nhan_so_tiep(
    client, conn, user_headers, user_in_db, de_chat, de_khac,
    embed_theo_luot, bat_sinh, gia_lap_rewrite,
):
    """🚨 Đề của lượt 1 giữ số 1; đề MỚI của lượt 2 nhận số 2, không phải số 1.

    Trước đợt này `gan_cite_index` cấp lại từ 1 mỗi lượt, nên `[^1]` ở lượt 2 trỏ sang một đề khác
    hẳn `[^1]` ở lượt 1 — mà không có lỗi nào nổ, chỉ có một trích dẫn sai đích.
    """
    embed_theo_luot[:] = [VEC, VEC2]

    ev = await _hoi(client, user_headers)
    conv_id = _ev(ev, "filters")["conversation_id"]
    ev2 = await _hoi(client, user_headers, "còn công thức Green thì sao", conversation_id=conv_id)

    nguon2 = {s["id"]: s for s in _ev(ev2, "sources")["sources"]}
    assert nguon2[str(de_khac)]["cite_index"] == 2      # ĐỀ MỚI, số tiếp theo — không phải 1

    row = await conn.fetchrow(
        "SELECT cite_map FROM chat_answers WHERE conversation_id = $1 ORDER BY created_at DESC LIMIT 1",
        uuid.UUID(conv_id),
    )
    assert json.loads(row["cite_map"]) == {str(de_chat): 1, str(de_khac): 2}


async def test_tai_lieu_troi_chu_de_rot_xuong_the_danh_tinh_nhung_KHONG_mat_so(
    client, conn, user_headers, user_in_db, de_chat, de_khac,
    embed_theo_luot, bat_sinh, gia_lap_rewrite,
):
    """Lượt 2 hỏi sang chủ đề khác ⇒ đề của lượt 1 tụt dưới `SAN_LIEN_QUAN` và mất phần nội dung.

    Nhưng nó phải còn một thẻ <nguon> RỖNG mang đúng số cũ: số đã cấp thì không bao giờ mất hiệu lực,
    nếu không thì `[^1]` mà model nhắc lại từ lịch sử sẽ bị `tach_citation` xếp vào nhóm bịa.
    """
    embed_theo_luot[:] = [VEC, VEC2]

    ev = await _hoi(client, user_headers)
    conv_id = _ev(ev, "filters")["conversation_id"]
    await _hoi(
        client, user_headers, "còn công thức Green thì sao", conversation_id=conv_id,
        history=[{"role": "user", "content": "tính đạo hàm hàm hợp"},
                 {"role": "model", "content": "Đề này có hỏi đạo hàm hàm hợp[^1]."}],
    )

    khoi = bat_sinh[1]["khoi_nguon"]
    assert 'id="1"' in khoi and 'da_doc="lượt trước"' in khoi
    assert "sin(x^2)" not in khoi                       # mất CHỮ — đó là chỗ tiết kiệm
    assert "Phát biểu công thức Green" in khoi          # đề của lượt này thì có nguyên văn
    # `[^1]` trong lịch sử nay trỏ ĐÚNG đề cũ, nên lượt này bảo `stream_answer` đừng bóc nó. Phần cắt
    # thật do `answering._cat_lich_su` làm và đã có test đơn vị riêng; ở đây khoá đúng CỜ và việc
    # route vẫn chuyển tiếp lịch sử của client.
    assert bat_sinh[1]["giu_marker"] is True
    assert any("[^1]" in t["content"] for t in bat_sinh[1]["history"])


async def test_luot_dau_khong_doc_nguoc_va_khong_ghi_cite_map(
    client, conn, user_headers, user_in_db, de_chat, gia_lap_embed, bat_sinh, gia_lap_rewrite
):
    """Lượt ĐẦU của một hội thoại phải đi đúng đường trước đợt này, bit-đối-bit.

    Đây là thứ giữ cho `evals/` còn đo được cái nó tưởng đang đo: bộ ca vàng không có lượt trước nào.
    """
    ev = await _hoi(client, user_headers)
    conv_id = _ev(ev, "filters")["conversation_id"]

    assert bat_sinh[0]["giu_marker"] is False           # không có bản đồ ⇒ vẫn bóc marker cũ
    assert "da_doc=" not in bat_sinh[0]["khoi_nguon"]
    row = await conn.fetchrow(
        "SELECT cite_map FROM chat_answers WHERE conversation_id = $1", uuid.UUID(conv_id)
    )
    assert row["cite_map"] is None


async def test_mang_sang_bi_tran_cat_thi_mat_so_tren_the_NHUNG_giu_so_hoi_thoai(
    client, conn, user_headers, user_in_db, de_chat, gia_lap_embed, bat_sinh, gia_lap_rewrite,
    monkeypatch,
):
    """🚨 Tài liệu mang sang bị `TRAN_MANG_SANG` cắt thì VẮNG MẶT trong lời nhắc dưới mọi dạng.

    `_nguon_cu` loại khỏi `nhac_lai` theo CẢ `mang_sang` chứ không theo phần `_do_nguon` thật sự lấy,
    nên phần bị trần cắt rơi ra ngoài cả hai tầng — không thẻ nội dung, không cả thẻ danh tính rỗng.
    Tới 18/08/2026 vòng thu hồi số chỉ duyệt `co_text` nên nó vẫn giữ số và vẫn hiện một thẻ ĐÁNH SỐ:
    giao diện khoe một trích dẫn bấm được trỏ vào tài liệu model không đọc lấy một chữ ở lượt đó.

    ⚠ Nhưng số của CẢ CUỘC thì tuyệt đối không được đụng. Thu hồi nó là để lượt sau cấp lại đúng số
    ấy cho một tài liệu khác, và `[^1]` trong câu trả lời cũ lặng lẽ đổi đích.
    """
    monkeypatch.setattr("app.answering.TRAN_MANG_SANG", 10)   # nguồn đầu đã vượt ⇒ hồ mang sang rỗng

    ev = await _hoi(client, user_headers)
    conv_id = _ev(ev, "filters")["conversation_id"]
    await conn.execute("UPDATE document_chunks SET embedding = NULL WHERE document_id = $1", de_chat)
    ev2 = await _hoi(client, user_headers, "giải thích rõ hơn ý đầu", conversation_id=conv_id)

    # 1. Vắng mặt THẬT: không nguyên văn, và cũng không có thẻ danh tính nào đỡ cho nó.
    assert "sin(x^2)" not in bat_sinh[1]["khoi_nguon"]
    assert 'da_doc="lượt trước"' not in bat_sinh[1]["khoi_nguon"]

    # 2. Thẻ vẫn hiện kèm nhãn "từ lượt trước" — nhưng KHÔNG mang số.
    s = next(s for s in _ev(ev2, "sources")["sources"] if s["id"] == str(de_chat))
    assert (s["cite_index"], s["mang_sang"]) == (None, True)

    # 3. Sổ cái: không khai là đã đọc, mà số của cả cuộc vẫn nguyên.
    row = await conn.fetchrow(
        "SELECT context_ids, cite_map FROM chat_answers WHERE conversation_id = $1 "
        "ORDER BY created_at DESC LIMIT 1",
        uuid.UUID(conv_id),
    )
    assert [str(x) for x in row["context_ids"]] == []
    assert json.loads(row["cite_map"]) == {str(de_chat): 1}


async def test_cite_index_suy_tu_context_ids_chu_khong_phai_source_ids(
    client, conn, user_in_db, user_headers, ba_de
):
    """🚨 Nguồn bị cổng liên quan chặn (hoặc bị ngân sách cắt) nằm trong `source_ids` NHƯNG không nằm
    trong `context_ids` — model chưa từng đọc nó, nên nó KHÔNG được mang số.

    Cùng bất biến mà nhóm G vừa chữa ở lượt đang chạy (`cite_index` mồ côi), lần này ở đường đọc lại.
    """
    conv, _ = await _luot_cu(
        conn,
        source_ids=list(ba_de),          # cả ba đều hiện ra dưới câu trả lời
        context_ids=[ba_de[0], ba_de[2]],  # nhưng chỉ hai cái vào prompt
    )
    nguon = (await client.get(f"/api/chat/conversations/{conv}",
                              headers=user_headers)).json()["turns"][0]["sources"]
    assert [s["cite_index"] for s in nguon] == [1, None, 2]


async def test_cite_map_046_van_bi_gioi_han_trong_context_ids(
    client, conn, user_in_db, user_headers, ba_de
):
    """🚨 Cặp đối xứng của ca ngay trên, cho nhánh migration 046 — nhánh ca trên KHÔNG chạm tới.

    `cite_map` là bản đồ CẤP HỘI THOẠI: nó chứa mọi tài liệu từng vào lời nhắc của BẤT KỲ lượt nào.
    Dán nguyên nó lên `source_ids` là trả số lại cho tài liệu mà lượt NÀY chỉ truy hồi được rồi bị
    cổng liên quan chặn. Fixture của ca trên để `cite_map` NULL nên nó đi nhánh lùi — vì thế suốt từ
    14/08 tới 18/08/2026 bất biến phát biểu ở đó vẫn đúng ở một nhánh và sai ở nhánh kia.

    Số 4/7/9 cố ý không liền mạch và không bắt đầu từ 1: rơi nhầm xuống nhánh lùi thì kết quả thành
    [1, None, 2] và ca này bắt ngay. Khoá hai việc trong một — đúng PHẠM VI và đúng NHÁNH.
    """
    conv, _ = await _luot_cu(
        conn,
        source_ids=list(ba_de),             # cả ba đều hiện ra dưới câu trả lời
        context_ids=[ba_de[0], ba_de[2]],   # nhưng chỉ hai cái vào prompt
        cite_map=json.dumps({str(ba_de[0]): 4, str(ba_de[1]): 7, str(ba_de[2]): 9}),
    )
    nguon = (await client.get(f"/api/chat/conversations/{conv}",
                              headers=user_headers)).json()["turns"][0]["sources"]
    assert [s["cite_index"] for s in nguon] == [4, None, 9]


async def test_luot_khong_doc_tai_lieu_nao_thi_doc_lai_cung_im_lang(
    client, conn, user_in_db, user_headers, ba_de
):
    """Ca đã gặp thật 17/08/2026 — lý do phép lọc theo `context_ids` tồn tại.

    Câu "xin chào": cổng liên quan chặn sạch 10/10 nguồn ⇒ `context_ids` rỗng ⇒ lúc hỏi thì giao diện
    im hoàn toàn (`history.ts::tomTatNguon` trả null khi không nguồn nào có số). Mở lại hội thoại thì
    `cite_map` của cả cuộc cấp số cho 6 tài liệu từng được dẫn ở các lượt TRƯỚC, và dòng
    "10 tài liệu (6 được trích dẫn)" hiện ra dưới một câu chào — đúng thứ luật im lặng đo ngày
    08/08/2026 sinh ra để chặn, bị vô hiệu chỉ bằng một lần tải lại trang.
    """
    conv, _ = await _luot_cu(
        conn,
        source_ids=list(ba_de),
        context_ids=[],
        cite_map=json.dumps({str(d): i + 4 for i, d in enumerate(ba_de)}),
    )
    nguon = (await client.get(f"/api/chat/conversations/{conv}",
                              headers=user_headers)).json()["turns"][0]["sources"]
    assert [s["cite_index"] for s in nguon] == [None, None, None]


async def test_luot_truoc_migration_044_khong_lo_ra_loi(
    client, conn, user_in_db, user_headers, ba_de
):
    """`context_chunks IS NULL` = lượt cũ, KHÔNG phải lượt không có nguồn. Phải xuống thang êm.

    Cố ý không backfill: không có nguồn dữ liệu nào dựng lại đúng ngữ cảnh cũ, mà đoán một cái rồi ghi
    vào đúng là thứ cột này sinh ra để chống.
    """
    conv, _ = await _luot_cu(conn, source_ids=list(ba_de), context_ids=list(ba_de))
    turns = (await client.get(f"/api/chat/conversations/{conv}",
                              headers=user_headers)).json()["turns"]
    assert all(s["chunks"] == [] for s in turns[0]["sources"])
    assert [s["cite_index"] for s in turns[0]["sources"]] == [1, 2, 3]   # số vẫn có


async def test_filters_doc_ra_dict_chu_khong_phai_chuoi_json(
    client, conn, user_in_db, user_headers
):
    """🚨 `db.py` không đặt codec jsonb ⇒ asyncpg trả về CHUỖI. Quên `json.loads` là hỏng im lặng:
    client vẫn nhận "một cái gì đó" ở đúng khoá `filters`, rồi gửi ngược lên làm `prev_filters` và
    câu hỏi tiếp mất trạng thái đã giải ("năm ngoái" không còn suy ra được 2022-2023).
    """
    conv, _ = await _luot_cu(
        conn, filters=json.dumps({"course_group": "g-gt1", "academic_year": "2022-2023"})
    )
    t = (await client.get(f"/api/chat/conversations/{conv}",
                          headers=user_headers)).json()["turns"][0]
    assert t["filters"] == {"course_group": "g-gt1", "academic_year": "2022-2023"}


async def test_phan_hoi_cua_nguoi_khac_khong_lot_sang(client, conn, user_in_db, user_headers):
    """👍/👎 đọc lại phải là của CHÍNH người đang xem.

    `chat_feedback` là con trỏ MỀM (không FK) và upsert theo `(answer_id, created_by)`, nên một câu
    trả lời có thể mang nhiều dòng phản hồi. JOIN thiếu `created_by` là hiện ý kiến người khác lên
    nút của mình.
    """
    conv, aid = await _luot_cu(conn, answer="Theo [^1], quy tắc dây chuyền.")

    async def _cham(nguoi, sentiment):
        await conn.execute(
            "INSERT INTO chat_feedback (id, answer_id, sentiment, reasons, comment, created_by) "
            "VALUES ($1, $2, $3, $4::text[], $5, $6)",
            uuid.uuid4(), aid, sentiment, ["Sai kiến thức"], "ghi chú", uuid.UUID(nguoi),
        )

    async def _doc():
        r = await client.get(f"/api/chat/conversations/{conv}", headers=user_headers)
        return r.json()["turns"][0]["feedback"]

    assert await _doc() is None                 # chưa ai chấm
    await _cham(ADMIN_ID, "down")
    assert await _doc() is None                 # người khác chấm — không phải việc của mình
    await _cham(USER_ID, "up")
    fb = await _doc()
    assert fb["sentiment"] == "up"
    assert fb["reasons"] == ["Sai kiến thức"]
    assert fb["comment"] == "ghi chú"


# ── Đổi tên, ghim (Đợt B, 02/10/2026) ───────────────────────────────────────────────────────────────


async def _sua(client, headers, conv, **body):
    return await client.patch(f"/api/chat/conversations/{conv}", json=body, headers=headers)


async def _ds(client, headers, **params) -> dict:
    r = await client.get("/api/chat/conversations", params=params, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


async def test_doi_ten_gop_khoang_trang_va_danh_sach_tra_ten_moi(client, conn, user_in_db, user_headers):
    conv, _ = await _luot_cu(conn)

    r = await _sua(client, user_headers, conv, title="  Ôn   thi\tcuối kỳ \n ")
    assert r.status_code == 200, r.text
    assert r.json()["conversation"]["title"] == "Ôn thi cuối kỳ"   # cùng luật gộp với `dat_ten`
    assert r.json()["conversation"]["pinned_at"] is None            # đổi tên không đụng ghim

    ds = (await _ds(client, user_headers))["conversations"]
    assert [(c["id"], c["title"]) for c in ds] == [(str(conv), "Ôn thi cuối kỳ")]


async def test_hoi_tiep_KHONG_ghi_de_ten_da_doi(
    client, conn, user_headers, user_in_db, de_chat, gia_lap_embed, dem_sinh, gia_lap_rewrite
):
    """Tên đặt tay là của người dùng. Một lượt hỏi sau mà đặt lại `title` (vd ai đó đổi `tao` thành
    upsert) thì tên họ đặt biến mất ở câu hỏi kế tiếp, không báo gì."""
    conv_id = _ev(await _hoi(client, user_headers, query="câu một"), "filters")["conversation_id"]
    assert (await _sua(client, user_headers, conv_id, title="Ôn đạo hàm")).status_code == 200

    await _hoi(client, user_headers, query="câu hai", conversation_id=conv_id)

    assert await conn.fetchval(
        "SELECT title FROM chat_conversations WHERE id = $1", uuid.UUID(conv_id)
    ) == "Ôn đạo hàm"


@pytest.mark.parametrize("body", [
    {"title": "   "},               # chỉ khoảng trắng: giao diện coi là "giữ tên cũ", server không lưu rỗng
    {"title": "a" * 81},            # quá trần: báo lỗi chứ không âm thầm cắt phần người dùng đã gõ
    {"title": "a\x00b"},            # NUL: Postgres ném lỗi ⇒ 500 nếu để lọt
    {"title": "a\x07b"},            # ký tự điều khiển khác: vô hình trên thanh bên
    {},                             # không có gì để sửa
    {"title": None, "pinned": None},
])
async def test_than_khong_hop_le_thi_400_va_khong_doi_gi(client, conn, user_in_db, user_headers, body):
    conv, _ = await _luot_cu(conn)

    r = await _sua(client, user_headers, conv, **body)
    assert r.status_code == 400, r.text
    dong = await conn.fetchrow("SELECT title, pinned_at FROM chat_conversations WHERE id = $1", conv)
    assert (dong["title"], dong["pinned_at"]) == ("t", None)


async def test_ten_dung_80_ky_tu_thi_qua(client, conn, user_in_db, user_headers):
    """Trần 80 khớp tiêu đề tự động và `maxLength` của ô nhập (CONVERSATION_TITLE_MAX ở lib/api.ts)."""
    conv, _ = await _luot_cu(conn)
    ten = "ă" * 80                                  # chữ có dấu vẫn là MỘT ký tự

    r = await _sua(client, user_headers, conv, title=ten)
    assert r.status_code == 200, r.text
    assert r.json()["conversation"]["title"] == ten


async def test_ghim_chi_di_kem_trang_dau(client, conn, user_in_db, user_headers):
    """Trang sau mà cũng trả `pinned` thì giao diện phải tự khử trùng, quên một lần là nhóm "Đã ghim" hiện
    hai lần."""
    a, _ = await _luot_cu(conn)
    await _luot_cu(conn)

    r = await _sua(client, user_headers, a, pinned=True)
    assert r.status_code == 200, r.text
    assert r.json()["conversation"]["pinned_at"] is not None

    trang_dau = await _ds(client, user_headers)
    assert [c["id"] for c in trang_dau["pinned"]] == [str(a)]
    # Cuộc ghim VẪN ở trong danh sách thời gian, đúng chỗ: con trỏ "Xem thêm" phải đi qua nó như thường.
    assert [c["id"] for c in trang_dau["conversations"]][1] == str(a)

    moc = trang_dau["conversations"][0]["luot_cuoi"]
    trang_sau = await _ds(client, user_headers, before=moc)
    assert [c["id"] for c in trang_sau["conversations"]] == [str(a)]
    assert trang_sau["pinned"] == []


async def test_ghim_lai_giu_nguyen_moc_va_ghim_sau_dung_tren(client, conn, user_in_db, user_headers):
    """Thứ tự nhóm là thứ tự GHIM. Bấm Ghim lần hai trên cuộc đang ghim không được đẩy nó lên đầu."""
    a, _ = await _luot_cu(conn)
    b, _ = await _luot_cu(conn)

    lan_1 = (await _sua(client, user_headers, a, pinned=True)).json()["conversation"]["pinned_at"]
    assert (await _sua(client, user_headers, b, pinned=True)).status_code == 200
    lan_2 = (await _sua(client, user_headers, a, pinned=True)).json()["conversation"]["pinned_at"]
    assert lan_2 == lan_1

    assert [c["id"] for c in (await _ds(client, user_headers))["pinned"]] == [str(b), str(a)]

    r = await _sua(client, user_headers, b, pinned=False)
    assert r.status_code == 200, r.text
    assert r.json()["conversation"]["pinned_at"] is None
    assert [c["id"] for c in (await _ds(client, user_headers))["pinned"]] == [str(a)]


async def test_cuoc_ghim_cu_hon_trang_dau_van_hien(client, conn, user_in_db, user_headers):
    """Lý do `pinned` đi riêng: cuộc ghim từ tháng trước không được biến mất chỉ vì trang đầu đã đầy."""
    cu, _ = await _luot_cu(conn)
    await conn.execute(
        "UPDATE chat_answers SET created_at = now() - interval '30 days' WHERE conversation_id = $1", cu
    )
    moi, _ = await _luot_cu(conn)
    assert (await _sua(client, user_headers, cu, pinned=True)).status_code == 200

    trang = await _ds(client, user_headers, limit=1)
    assert [c["id"] for c in trang["conversations"]] == [str(moi)]
    assert [c["id"] for c in trang["pinned"]] == [str(cu)]


async def test_tran_10_cuoc_ghim_va_hai_cach_nha_cho(client, conn, user_in_db, user_headers):
    """Cuộc thứ 11 ⇒ 409 và KHÔNG ghi gì, kể cả phần đổi tên đi cùng. Hai cách nhả chỗ: bỏ ghim, và xoá
    một cuộc đang ghim (cuộc đã xoá không còn hiện thì không được giữ chỗ)."""
    c = [(await _luot_cu(conn))[0] for _ in range(12)]
    for x in c[:10]:
        assert (await _sua(client, user_headers, x, pinned=True)).status_code == 200

    r = await _sua(client, user_headers, c[10], title="tên mới", pinned=True)
    assert r.status_code == 409
    assert "10" in r.json()["detail"]
    dong = await conn.fetchrow("SELECT title, pinned_at FROM chat_conversations WHERE id = $1", c[10])
    assert (dong["title"], dong["pinned_at"]) == ("t", None)
    # Ghim lại một cuộc ĐANG ghim khi đã đủ thì vẫn qua — luỹ đẳng, không phải ghim thêm.
    assert (await _sua(client, user_headers, c[0], pinned=True)).status_code == 200

    # Cách 1: bỏ ghim.
    assert (await _sua(client, user_headers, c[0], pinned=False)).status_code == 200
    assert (await _sua(client, user_headers, c[10], pinned=True)).status_code == 200
    assert (await _sua(client, user_headers, c[11], pinned=True)).status_code == 409

    # Cách 2: xoá một cuộc đang ghim.
    r = await client.delete(f"/api/chat/conversations/{c[1]}", headers=user_headers)
    assert r.status_code == 200
    assert (await _sua(client, user_headers, c[11], pinned=True)).status_code == 200

    ghim = [g["id"] for g in (await _ds(client, user_headers))["pinned"]]
    assert len(ghim) == 10
    assert str(c[1]) not in ghim


async def test_hai_tab_ghim_cung_luc_khong_vuot_tran(client, conn, user_in_db, user_headers):
    """Đang 9 cuộc ghim, hai lần ghim tới cùng lúc: thiếu khoá advisory thì cả hai cùng đếm thấy 9 và cùng
    ghi, thành 11."""
    c = [(await _luot_cu(conn))[0] for _ in range(11)]
    for x in c[:9]:
        assert (await _sua(client, user_headers, x, pinned=True)).status_code == 200
    # Mở sẵn vài kết nối trong pool (min_size=1). Lần ghim thứ hai mà phải chờ mở kết nối mới thì lần
    # đầu đã commit xong trước khi nó kịp đếm, và ca này xanh cả khi thiếu khoá (đã thử 02/10/2026).
    await asyncio.gather(*(_ds(client, user_headers) for _ in range(4)))

    r1, r2 = await asyncio.gather(
        _sua(client, user_headers, c[9], pinned=True),
        _sua(client, user_headers, c[10], pinned=True),
    )
    assert sorted([r1.status_code, r2.status_code]) == [200, 409]
    assert await conn.fetchval(
        "SELECT count(*) FROM chat_conversations WHERE pinned_at IS NOT NULL AND user_id = $1",
        uuid.UUID(USER_ID),
    ) == 10


async def test_sua_cuoc_khong_hien_thi_404_va_khong_doi_gi(
    client, conn, user_in_db, admin_in_db, user_headers
):
    """Một câu trả lời 404 cho mọi cuộc mà danh sách không hiện: của người khác (403 là xác nhận id có
    thật), đã xoá mềm, hội thoại rỗng, id rác."""
    cua_admin = await conn.fetchval(
        "INSERT INTO chat_conversations (user_id, title) VALUES ($1, 't') RETURNING id",
        uuid.UUID(ADMIN_ID),
    )
    await conn.execute(
        "INSERT INTO chat_answers (user_id, conversation_id, query, used_vector, mode) "
        "VALUES ($1, $2, 'câu của admin', true, 'generate')",
        uuid.UUID(ADMIN_ID), cua_admin,
    )
    da_xoa, _ = await _luot_cu(conn)
    await conn.execute("UPDATE chat_conversations SET deleted_at = now() WHERE id = $1", da_xoa)
    rong = await conn.fetchval(
        "INSERT INTO chat_conversations (user_id, title) VALUES ($1, 't') RETURNING id",
        uuid.UUID(USER_ID),
    )

    for conv in (cua_admin, da_xoa, rong, "khong-phai-uuid", uuid.uuid4()):
        r = await _sua(client, user_headers, conv, title="đổi trộm", pinned=True)
        assert r.status_code == 404, (conv, r.text)

    dong = await conn.fetch(
        "SELECT title, pinned_at FROM chat_conversations WHERE id = ANY($1)", [cua_admin, da_xoa, rong]
    )
    assert {(d["title"], d["pinned_at"]) for d in dong} == {("t", None)}


async def test_khach_khong_sua_duoc(client, conn, user_in_db):
    conv, _ = await _luot_cu(conn)
    r = await client.patch(f"/api/chat/conversations/{conv}", json={"pinned": True})
    assert r.status_code == 401
    assert await conn.fetchval("SELECT pinned_at FROM chat_conversations WHERE id = $1", conv) is None
