"""
POST /api/chat — sinh câu trả lời có trích dẫn, stream NDJSON.

Giả lập `stream_answer` + `embed_query`: hai chỗ duy nhất gọi Gemini. Phần được đo ở đây là DÂY NỐI
của route — tách trích dẫn, chuyển `finish_reason` ra `done`, ghi `chat_answers` — chứ không phải
chất lượng câu trả lời (thứ đó cần model thật và là việc của làn eval).

🚨 Hai cái bẫy mà file này từng sập, giữ lại để đừng ai sập lại:

  · **Marker là `[^n]`, KHÔNG phải `[n]`** (`answering.CITE_RE`). Fake phát `[1]` thì `tach_citation`
    trả `([], [])` và mọi assert kiểu `isinstance(citations, list)` vẫn xanh — test không còn kiểm
    gì cả. Vì thế dưới đây luôn so BẰNG một danh sách cụ thể, không bao giờ so kiểu dữ liệu.
  · **`chat_answers.user_id` có khoá ngoại về `users`.** Không có fixture `admin_in_db` thì INSERT
    hỏng, `_ghi_log` nuốt lỗi (cố ý), và cả đường ghi nhật ký chết mà bộ test không hề biết.
"""

import json
import logging
import uuid

import pytest

from app.embedding import EMBED_DIM, vec_literal


VEC = [0.0] * EMBED_DIM
VEC[0] = 1.0

# Vượt xa CHAT_DOCS = 6 nên chắc chắn ngoài dải hợp lệ, bất kể truy hồi trả về mấy nguồn.
CHI_SO_BIA = 9


@pytest.fixture(autouse=True)
def _rl_reset():
    """Reset rate-limit state giữa các test."""
    from app.ratelimit import _buckets

    _buckets.clear()
    yield
    _buckets.clear()


@pytest.fixture(autouse=True)
async def _don_nhat_ky(conn):
    """Dọn `chat_answers` sau mỗi ca — file này là chỗ DUY NHẤT ghi vào bảng đó."""
    yield
    await conn.execute("DELETE FROM chat_answers")


@pytest.fixture
async def de_chat(conn):
    """Một đề có chunk + embedding — nền cho test chat cần nguồn truy hồi.

    Embedding đặt đúng bằng `VEC` mà `gia_lap_embed` trả về ⇒ cosine = 1.0, chắc chắn qua
    `SAN_LIEN_QUAN` (0.65) và được cấp `cite_index = 1`.
    """
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name) "
        "VALUES ($1, $2, 'exam', 'done', 'Chat test')",
        doc_id,
        course_id,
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
def gia_lap_embed(monkeypatch):
    """Chặn gọi Gemini embed thật — trả vector giả."""
    goi = []

    async def _fake(q):
        goi.append(q)
        return VEC

    monkeypatch.setattr("app.routes.chat.embed_query", _fake)
    return goi


def _dat_stream(monkeypatch, text: str, finish_reason: str = "STOP"):
    """Thay `stream_answer` bằng một generator phát `text` rồi kết bằng `_meta`.

    Giữ ĐÚNG chữ ký hàm thật (`query, khoi_nguon, history, query_goc, pham_vi, giu_marker,
    khoi_dinh_kem`) — fake sai chữ ký thì route đổi cách gọi mà test vẫn xanh, tức là đã thôi đo cái nó
    tưởng đang đo. Đừng đổi sang `**kwargs` cho tiện: chính chỗ chặt chẽ này đã bắt được lượt thêm
    `pham_vi`, rồi bắt tiếp lượt thêm `giu_marker` (14/08/2026) và `khoi_dinh_kem` (25/10/2026).
    """

    async def _fake_stream(query, khoi_nguon, history=None, query_goc=None, pham_vi=None,
                           giu_marker=False, khoi_dinh_kem=""):
        yield {"type": "_model", "model": "test-model"}
        yield {"type": "delta", "text": text}
        yield {
            "type": "_meta",
            "model": "test-model",
            "prompt_tokens": 100,
            "output_tokens": 20,
            "ttft_ms": 50,
            "finish_reason": finish_reason,
        }

    monkeypatch.setattr("app.routes.chat.stream_answer", _fake_stream)


@pytest.fixture
def gia_lap_stream(monkeypatch):
    """Lượt bình thường: một trích dẫn HỢP LỆ `[^1]`, dừng đúng cách."""
    _dat_stream(monkeypatch, "Theo [^1], đạo hàm hàm hợp dùng quy tắc dây chuyền.")


@pytest.fixture
def gia_lap_rewrite(monkeypatch):
    """Giả lập hieu_cau_hoi_tiep — trả nguyên câu gốc (không viết lại).

    Phải trả ĐỦ khoá như hàm thật, kể cả `prompt_tokens`/`output_tokens` (thêm 06/08/2026 cho trần
    chi tiêu): route đọc thẳng `vl["prompt_tokens"]` chứ không `.get()`, để fake thiếu khoá thì hỏng
    ngay ở đây thay vì âm thầm ghi NULL vào sổ cái và làm trần đếm thiếu.
    """

    async def _fake(q, cat, history, prev_filters):
        # ⚠ Dict này PHẢI phản chiếu đủ hợp đồng của `hieu_cau_hoi_tiep`: `routes/chat.py` đọc theo
        # khoá, nên thiếu một khoá là KeyError chứ không phải giá trị mặc định.
        return {"query": q, "status": "first_turn", "parsed": None, "ms": 0, "slots": None,
                "prompt_tokens": None, "output_tokens": None, "bo_cong": [], "can_tim": None}

    monkeypatch.setattr("app.routes.chat.hieu_cau_hoi_tiep", _fake)


def _parse_ndjson(content: bytes) -> list[dict]:
    """Tách NDJSON → list dict."""
    lines = content.decode().strip().split("\n")
    return [json.loads(line) for line in lines if line.strip()]


def _ev(events: list[dict], loai: str) -> dict:
    """Lấy event đầu tiên thuộc `loai` — báo rõ khi thiếu thay vì ném StopIteration trần."""
    for e in events:
        if e["type"] == loai:
            return e
    raise AssertionError(f"stream thiếu event '{loai}'; có: {[e['type'] for e in events]}")


async def _hoi(client, headers, query: str, **them) -> list[dict]:
    r = await client.post("/api/chat", json={"query": query, **them}, headers=headers)
    assert r.status_code == 200
    return _parse_ndjson(r.content)


# ── bo_qua: người dùng tự bỏ một tiêu chí (bấm ✕ trên chip) ─────────────────────


async def test_bo_qua_xoa_dung_tieu_chi_khoi_bo_loc(
    client, admin_headers, admin_in_db, de_chat, gia_lap_embed, gia_lap_stream, gia_lap_rewrite
):
    """Bỏ `exam_type` thì môn phải còn nguyên — bỏ đúng một thứ, không kéo theo thứ khác.

    Ca này đi qua đường `parsed=None` (fake rewrite trả None) ⇒ `retrieve` tự `parse_query`. Đó là
    đường của lượt bị trần chặn và lượt model hỏng, và nó phải chịu `bo_qua` y như đường kia — lý do
    `_bo_tieu_chi` đặt trong `retrieve` chứ không đặt ở `chat_answer`.
    """
    co = _ev(await _hoi(client, admin_headers, "đề giữa kỳ Giải tích 1"), "filters")["filters"]
    assert co["exam_type"] == "Giữa kỳ", "ca test hỏng nếu parser không còn tách được loại đề"

    khong = _ev(
        await _hoi(client, admin_headers, "đề giữa kỳ Giải tích 1", bo_qua=["exam_type"]),
        "filters",
    )["filters"]
    assert khong["exam_type"] is None
    assert khong["course"]["key"] == "g-gt1"


async def test_bo_qua_ten_la_va_ten_cam_deu_roi_im_lang(
    client, admin_headers, admin_in_db, de_chat, gia_lap_embed, gia_lap_stream, gia_lap_rewrite
):
    """Tên rác không được làm hỏng lượt hỏi; `course` thì cố ý KHÔNG bỏ được.

    `course` vắng mặt trong `RELAX_ORDER` vì bỏ môn ra là trả về một đống vô nghĩa — luật đó áp cho
    cả hệ thống lẫn người dùng. Chọn BỎ QUA thay vì 400 để client cũ và mới sống chung được.
    """
    ket = _ev(
        await _hoi(client, admin_headers, "đề giữa kỳ Giải tích 1",
                   bo_qua=["course", "linh tinh", "", "semantic"]),
        "filters",
    )["filters"]

    assert ket["course"]["key"] == "g-gt1"
    assert ket["exam_type"] == "Giữa kỳ"


async def test_bo_qua_duoc_ghi_vao_so_cai(
    client, admin_headers, admin_in_db, de_chat, conn,
    gia_lap_embed, gia_lap_stream, gia_lap_rewrite,
):
    """Cột `nguoi_bo_loc` (migration 045) là số đo quyết định có cần hộp hỏi lại bộ lọc hay không.

    Nó chỉ chứa tên ĐÃ LỌC hợp lệ — cột đo mà lẫn tên rác thì không đo được gì.
    """
    await _hoi(client, admin_headers, "đề giữa kỳ Giải tích 1", bo_qua=["exam_type", "linh tinh"])

    ghi = await conn.fetchval(
        "SELECT nguoi_bo_loc FROM chat_answers ORDER BY created_at DESC LIMIT 1"
    )
    assert ghi == ["exam_type"]


async def test_pham_vi_dem_ca_kho_lan_phan_con_lai_sau_loc(
    client, admin_headers, admin_in_db, de_chat, conn,
    gia_lap_embed, gia_lap_stream, gia_lap_rewrite,
):
    """`pham_vi` là kênh THỨ HAI nói cho người dùng biết kho có bao nhiêu, độc lập với model.

    Chính vì độc lập nên nó mới đáng giá: model phớt lờ khối <pham_vi_tim_kiem> thì con số này vẫn
    hiện trên giao diện. Đây đúng là dữ kiện đã thiếu ở hội thoại 6f01053c, nơi bộ lọc giữ 1/7 đề mà
    câu trả lời tuyên bố kho CHỈ CÓ đúng một đề đó.

    Ca này tự dựng cả hai phía của phép so — một đề KHỚP bộ lọc và một đề KHÔNG khớp — nên nó khẳng
    định được `sau_loc < tong_mon`, tức hai con số thật sự đo hai thứ khác nhau. So với một con số
    tuyệt đối thì cách này vừa mạnh hơn vừa không phụ thuộc vào dòng nào khác đang có trong DB.
    """
    await conn.execute(
        "INSERT INTO document_ocr (document_id, exam_type_ocr) VALUES ($1, 'Cuối kỳ')", de_chat
    )
    khong_khop = uuid.uuid4()
    course_id = await conn.fetchval("SELECT course_id FROM documents WHERE id = $1", de_chat)
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name) "
        "VALUES ($1, $2, 'exam', 'done', 'Đề không rõ loại')",
        khong_khop, course_id,
    )
    try:
        pv = _ev(await _hoi(client, admin_headers, "đề cuối kỳ Giải tích 1"), "filters")["pham_vi"]

        assert pv["ten_mon"] == "Giải tích 1"
        # Đề vừa thêm không có metadata loại đề ⇒ nằm ngoài bộ lọc 'Cuối kỳ' nhưng vẫn thuộc về môn.
        # `NULL không khớp` là chủ ý của `_filter_sql`, và đây chính là chỗ nó lộ ra thành con số.
        assert pv["sau_loc"] < pv["tong_mon"], "hai con số phải đo hai phạm vi khác nhau"
        assert pv["sau_loc"] >= 1

        # Không lọc gì cả: hai con số VẮNG (trên toàn kho thì chúng vô nghĩa) nhưng `co_loc` phải
        # nói thẳng là KHÔNG có bộ lọc. Trước 13/08/2026 chỗ này trả `None` ⇒ lời nhắc im lặng hoàn
        # toàn về phạm vi ⇒ model tự bịa ra một bộ lọc rồi tự thi hành nó (đo được trên prod).
        khong_mon = _ev(await _hoi(client, admin_headers, "tính đạo hàm hàm hợp"), "filters")
        assert khong_mon["pham_vi"] == {
            "ten_mon": None, "tong_mon": None, "sau_loc": None, "co_loc": False,
        }
    finally:
        await conn.execute("DELETE FROM documents WHERE id = $1", khong_khop)
        await conn.execute("DELETE FROM document_ocr WHERE document_id = $1", de_chat)


# ── "Đã viết lại" ≠ "câu có khác" ──────────────────────────────────────────────


def _dat_rewrite(monkeypatch, cau: str):
    """Ép `hieu_cau_hoi_tiep` trả về `status="rewritten"` với đúng câu truy hồi cho trước."""

    async def _fake(q, cat, history, prev_filters):
        return {"query": cau, "status": "rewritten", "parsed": None, "ms": 1, "slots": {},
                "prompt_tokens": 10, "output_tokens": 5, "bo_cong": [], "can_tim": None}

    monkeypatch.setattr("app.routes.chat.hieu_cau_hoi_tiep", _fake)


async def test_cau_truy_hoi_trung_cau_go_thi_khong_bao_la_da_viet_lai(
    client, admin_headers, admin_in_db, de_chat, conn,
    monkeypatch, gia_lap_embed, gia_lap_stream,
):
    """🚨 Lượt `rewritten` mà câu KHÔNG đổi thì không được khoe ra là đã viết lại.

    Từ 13/08/2026 câu đi truy hồi do server ghép, nên phần lớn lượt `rewritten` có câu BẰNG ĐÚNG câu
    người dùng gõ — chỉ các ô lọc là đổi. Lấy `status` để quyết chuyện hiển thị thì giao diện sẽ in
    lại y nguyên bong bóng câu hỏi ngay bên trên, và lời nhắc sinh sẽ thêm dòng thừa "(Sinh viên gõ
    nguyên văn: …)" chép lại chính câu đứng trước nó.
    """
    cau = "tính đạo hàm hàm hợp"
    _dat_rewrite(monkeypatch, cau)

    ev = _ev(await _hoi(client, admin_headers, cau), "filters")
    assert ev["rewritten"] is None

    ghi = await conn.fetchval(
        "SELECT query_rewritten FROM chat_answers ORDER BY created_at DESC LIMIT 1"
    )
    assert ghi is None, "NULL chứ không phải chuỗi rỗng — cột này nuôi thẳng dòng hiển thị"
    # `rewrite_status` bên cạnh vẫn ghi đủ để chẩn đoán: bước hiểu câu hỏi CÓ chạy.
    trang_thai = await conn.fetchval(
        "SELECT rewrite_status FROM chat_answers ORDER BY created_at DESC LIMIT 1"
    )
    assert trang_thai == "rewritten"


async def test_cau_truy_hoi_co_ghep_them_thi_van_bao_ra(
    client, admin_headers, admin_in_db, de_chat, conn,
    monkeypatch, gia_lap_embed, gia_lap_stream,
):
    """Chiều ngược lại: có ghép `semantic` để giải đại từ thì người dùng phải thấy đã ghép gì."""
    _dat_rewrite(monkeypatch, "cái đó là gì công thức Green ở câu 1c")

    ev = _ev(await _hoi(client, admin_headers, "cái đó là gì"), "filters")
    assert ev["rewritten"] == "cái đó là gì công thức Green ở câu 1c"

    ghi = await conn.fetchval(
        "SELECT query_rewritten FROM chat_answers ORDER BY created_at DESC LIMIT 1"
    )
    assert ghi == "cái đó là gì công thức Green ở câu 1c"


# ── Hình dạng stream ───────────────────────────────────────────────────────────


async def test_chat_sse_tra_du_event(
    client, admin_headers, admin_in_db, de_chat, gia_lap_embed, gia_lap_stream, gia_lap_rewrite
):
    """Stream trả đủ event chuẩn, ĐÚNG THỨ TỰ: filters → sources → delta* → done.

    Thứ tự là một phần giao kèo, không phải tình cờ: `filters` phải ra trước để giao diện hiện được
    'đang tìm: …' ngay, và `done` phải là event cuối để client biết khi nào khoá stream.
    """
    events = await _hoi(client, admin_headers, "tính đạo hàm hàm hợp")
    types = [e["type"] for e in events]

    assert types[0] == "filters", f"event đầu phải là filters, đang là {types[0]}"
    assert types[1] == "sources", f"event thứ hai phải là sources, đang là {types[1]}"
    assert types[-1] == "done", f"event cuối phải là done, đang là {types[-1]}"
    assert "delta" in types


# ── Trích dẫn ──────────────────────────────────────────────────────────────────


async def test_chat_sse_done_co_citations(
    client, admin_headers, admin_in_db, de_chat, gia_lap_embed, gia_lap_stream, gia_lap_rewrite
):
    """`[^1]` trong câu trả lời → `citations == [1]`, không có chỉ số nào bị bỏ.

    So BẰNG danh sách cụ thể chứ không kiểm kiểu: `isinstance(…, list)` đúng cả với `[]`, tức là
    vẫn xanh kể cả khi `tach_citation` bị gỡ khỏi route.
    """
    events = await _hoi(client, admin_headers, "tính đạo hàm hàm hợp")
    done = _ev(events, "done")

    assert done["citations"] == [1]
    assert done["dropped"] == []
    # Số 1 phải trỏ tới một nguồn CÓ THẬT trong event `sources` — đánh số đóng chỉ có nghĩa khi hai
    # đầu khớp nhau.
    so_da_danh = [s["cite_index"] for s in _ev(events, "sources")["sources"] if s.get("cite_index")]
    assert 1 in so_da_danh


async def test_chat_sse_chi_so_ngoai_dai_roi_vao_dropped(
    client, admin_headers, admin_in_db, de_chat, gia_lap_embed, gia_lap_rewrite, monkeypatch
):
    """Model bịa `[^9]` (ngoài dải) → rơi vào `dropped`, KHÔNG lọt vào `citations`.

    Đây là gotcha #10 (bịa nguồn) ở dạng đo được: cột `dropped` chính là bộ đếm cho nó.
    """
    _dat_stream(monkeypatch, f"Theo [^1] và [^{CHI_SO_BIA}] thì…")
    events = await _hoi(client, admin_headers, "tính đạo hàm hàm hợp")
    done = _ev(events, "done")

    assert done["citations"] == [1]
    assert done["dropped"] == [CHI_SO_BIA]


# ── finish_reason (nhóm A) ─────────────────────────────────────────────────────


async def test_chat_sse_done_bao_stop(
    client, admin_headers, admin_in_db, de_chat, gia_lap_embed, gia_lap_stream, gia_lap_rewrite
):
    """Lượt viết xong → `finish_reason == "STOP"`."""
    done = _ev(await _hoi(client, admin_headers, "tính đạo hàm hàm hợp"), "done")
    assert done["finish_reason"] == "STOP"


async def test_chat_sse_done_bao_max_tokens(
    client, admin_headers, admin_in_db, de_chat, gia_lap_embed, gia_lap_rewrite, monkeypatch
):
    """🚨 Câu trả lời BỊ CẮT ở trần token → `done.finish_reason == "MAX_TOKENS"`.

    Ca này là toàn bộ lý do nhóm A tồn tại: đụng trần thì stream kết thúc y hệt một lượt thành công
    — không lỗi, không event lạ, `done` vẫn ra bình thường. `finish_reason` là thứ DUY NHẤT phân
    biệt được, nên nếu dây này đứt thì lỗi lại trở về im lặng như trước.
    """
    _dat_stream(monkeypatch, "Theo [^1], đạo hàm hàm hợp dùng quy tắc dây ch", finish_reason="MAX_TOKENS")
    events = await _hoi(client, admin_headers, "tính đạo hàm hàm hợp")

    assert _ev(events, "done")["finish_reason"] == "MAX_TOKENS"
    # Câu trả lời cụt vẫn là câu trả lời DÙNG ĐƯỢC: chỉ báo, KHÔNG phát `error`, không mất phần đã sinh.
    assert "error" not in [e["type"] for e in events]
    assert _ev(events, "done")["citations"] == [1]


# ── Ghi nhật ký chat_answers ───────────────────────────────────────────────────


async def test_chat_sse_ghi_log_day_du(
    client, admin_headers, admin_in_db, de_chat, gia_lap_embed, gia_lap_stream, gia_lap_rewrite, conn
):
    """Mỗi lượt để lại ĐÚNG MỘT hàng `chat_answers`, chở đủ dây từ `_meta` xuống DB.

    🚨 `_ghi_log` nuốt mọi lỗi có chủ ý (nhật ký không được làm hỏng câu trả lời đã gửi), nên nếu
    không assert thẳng vào bảng thì cả đường ghi có thể chết mà stream vẫn hoàn hảo — đúng ca đã
    xảy ra: thiếu hàng `users` ⇒ khoá ngoại chặn INSERT ⇒ 5 test vẫn xanh.
    """
    await _hoi(client, admin_headers, "tính đạo hàm hàm hợp")

    row = await conn.fetchrow(
        "SELECT mode, model, citations, dropped, finish_reason, answer, output_tokens, ttft_ms "
        "FROM chat_answers ORDER BY created_at DESC LIMIT 1"
    )
    assert row is not None, "không có hàng nào — INSERT hỏng và _ghi_log đã nuốt lỗi"
    assert row["mode"] == "generate"
    assert row["model"] == "test-model"
    assert row["citations"] == [1]
    assert row["dropped"] == []
    assert row["finish_reason"] == "STOP"
    assert row["output_tokens"] == 20 and row["ttft_ms"] == 50
    assert "[^1]" in row["answer"], "answer phải là NGUYÊN VĂN model nói, marker còn nguyên"


async def test_chat_sse_snapshot_chi_ghi_nguon_THAT_SU_vao_prompt(
    client, admin_headers, admin_in_db, de_chat, gia_lap_embed, gia_lap_stream, gia_lap_rewrite, conn
):
    """🚨 `context_chunks` (migration 044) chỉ chứa nguồn model ĐÃ ĐỌC, không phải mọi nguồn trả về.

    Ca dựng ở đây: một đề thứ hai có chunk nhưng embedding TRỰC GIAO với câu hỏi ⇒ vẫn lọt danh sách
    nguồn (người dùng thấy "cũng tìm được cái này") nhưng bị cổng liên quan chặn ⇒ không có
    `cite_index`, không vào prompt. Snapshot ghi cả nó là dựng lại đúng lỗi `cite_index` mồ côi mà
    nhóm G vừa chữa, lần này ở tầng lưu trữ — nơi không có phép kiểm nào chạy mỗi lượt để bắt.
    """
    xa = uuid.uuid4()
    vec_xa = [0.0] * EMBED_DIM
    vec_xa[1] = 1.0                      # trực giao với VEC ⇒ cosine 0, thừa sức dưới SAN_LIEN_QUAN
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name) "
        "VALUES ($1, $2, 'exam', 'done', 'Đề xa')", xa, course_id,
    )
    await conn.execute(
        "INSERT INTO document_chunks (document_id, course_id, doc_type, chunk_index, content, "
        "embedding, metadata) VALUES ($1, 'g-gt1', 'exam', 0, $2, $3::vector, '{}'::jsonb)",
        xa, "[Giải tích 1] Bài 9. Một nội dung không liên quan.", vec_literal(vec_xa),
    )
    try:
        events = await _hoi(client, admin_headers, "tính đạo hàm hàm hợp")
        nguon = _ev(events, "sources")["sources"]
        assert str(xa) in [s["id"] for s in nguon], "đề xa vẫn phải HIỆN RA cho người dùng"
        assert next(s for s in nguon if s["id"] == str(xa))["cite_index"] is None

        row = await conn.fetchrow(
            "SELECT context_ids, context_chunks FROM chat_answers ORDER BY created_at DESC LIMIT 1"
        )
        snap = json.loads(row["context_chunks"])
        assert set(snap) == {str(x) for x in row["context_ids"]} == {str(de_chat)}
        assert str(xa) not in snap
    finally:
        await conn.execute("DELETE FROM document_chunks WHERE document_id = $1", xa)
        await conn.execute("DELETE FROM documents WHERE id = $1", xa)


async def test_chat_sse_log_ghi_ca_khi_bi_cat(
    client, admin_headers, admin_in_db, de_chat, gia_lap_embed, gia_lap_rewrite, monkeypatch, conn
):
    """Lượt bị cắt cũng phải để lại vết trong DB — đây mới là chỗ đọc để quyết có nâng trần hay không."""
    _dat_stream(monkeypatch, "Theo [^1], quy tắc dây ch", finish_reason="MAX_TOKENS")
    await _hoi(client, admin_headers, "tính đạo hàm hàm hợp")

    assert await conn.fetchval(
        "SELECT finish_reason FROM chat_answers ORDER BY created_at DESC LIMIT 1"
    ) == "MAX_TOKENS"


# ── Chế độ list — không gọi model ──────────────────────────────────────────────


async def test_chat_sse_mode_list_khong_goi_model(
    client, admin_headers, admin_in_db, de_chat, gia_lap_embed, gia_lap_rewrite, conn
):
    """Câu THUẦN metadata → `mode=list`: không delta, không model, `finish_reason` NULL. 0 đồng.

    Cố ý KHÔNG nhận `gia_lap_stream`: nếu route lỡ đi vào nhánh sinh thì nó sẽ gọi `stream_answer`
    THẬT và ca này phải hỏng. Bọc assert trong `if used_vector` là cách chắc chắn nhất để test tự
    tắt tiếng đúng lúc cần nó kêu.
    """
    events = await _hoi(client, admin_headers, "đề thi giữa kỳ Giải tích 1")
    filters_ev, done = _ev(events, "filters"), _ev(events, "done")

    assert filters_ev["used_vector"] is False, "câu này phải thuần metadata — parser đổi hành vi?"
    assert filters_ev["mode"] == "list"
    assert done["model"] is None
    assert done["finish_reason"] is None, "không gọi model thì không có lý do dừng nào để ghi"
    assert not any(e["type"] == "delta" for e in events)
    assert done["citations"] == []

    assert await conn.fetchval(
        "SELECT mode FROM chat_answers ORDER BY created_at DESC LIMIT 1"
    ) == "list"


# ── Cổng vào ───────────────────────────────────────────────────────────────────


async def test_chat_sse_khong_co_token(client):
    """Không auth → 401 TRƯỚC khi mở stream. Nếu mở stream = lộ nội dung."""
    r = await client.post("/api/chat", json={"query": "test"})
    assert r.status_code in (401, 403)


async def test_chat_sse_cau_rong(client, admin_headers, admin_in_db, conn):
    """Câu rỗng → 400, và KHÔNG để lại hàng nhật ký nào — chưa vào tới thân stream thì chưa có gì để ghi."""
    r = await client.post("/api/chat", json={"query": "   "}, headers=admin_headers)
    assert r.status_code == 400
    assert await conn.fetchval("SELECT count(*) FROM chat_answers") == 0


# ── Dòng log `chat.turn` ──────────────────────────────────────────────────────────


async def test_moi_luot_ghi_mot_dong_chat_turn(
    client, admin_headers, admin_in_db, de_chat, gia_lap_embed, gia_lap_stream, gia_lap_rewrite, caplog
):
    """Mỗi lượt đúng MỘT dòng `chat.turn`, đủ các chặng — đây là số đo duy nhất cho biết lúc nào phải
    làm cổng chat (`active_turns`) và lượt chậm vì chặng nào, mà không phải mở DB.

    Fake `_model` không mang `key_idx` ⇒ dòng log phải chịu được event thiếu khoá đó (in `-`).
    """
    caplog.set_level(logging.INFO, logger="app.chat")
    await _hoi(client, admin_headers, "tính đạo hàm hàm hợp")

    dong = [r.getMessage() for r in caplog.records
            if r.name == "app.chat" and r.getMessage().startswith("chat.turn ")]
    assert len(dong) == 1, dong
    for manh in ("mode=generate", "model=test-model", "attempts=1", "key_idx=-", "ttft_ms=50",
                 "active_turns=1", "attachments_used=0", "prompt_variant=base", "error=-"):
        assert manh in dong[0], (manh, dong[0])
    assert "embed_ms=-" not in dong[0], "câu có phần ngữ nghĩa thì embed phải chạy và được đo"


async def test_luot_list_ghi_chat_turn_khong_model(
    client, admin_headers, admin_in_db, de_chat, gia_lap_embed, gia_lap_rewrite, caplog
):
    """Lượt thuần metadata cũng có dòng log, với các chặng không chạy in `-` thay vì số 0 giả."""
    caplog.set_level(logging.INFO, logger="app.chat")
    await _hoi(client, admin_headers, "đề thi giữa kỳ Giải tích 1")

    dong = [r.getMessage() for r in caplog.records
            if r.name == "app.chat" and r.getMessage().startswith("chat.turn ")]
    assert len(dong) == 1, dong
    for manh in ("mode=list", "embed_ms=-", "ttft_ms=-", "model=-", "attempts=0", "prompt_variant=-"):
        assert manh in dong[0], (manh, dong[0])
