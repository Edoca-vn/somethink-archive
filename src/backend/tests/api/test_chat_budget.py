"""
Nhóm E — mở `/api/chat` cho người dùng thường, có trần chi tiêu token và có nút 👍/👎.

Ba thứ được đo ở đây, đều là DÂY NỐI chứ không phải chất lượng câu trả lời:
  · phân quyền mới — `/chat` mở, `/chat/search` vẫn đóng;
  · trần chi tiêu đọc từ sổ cái `chat_answers` — chạm trần thì HẠ CẤP chứ không chết;
  · phản hồi gắn được vào đúng câu trả lời nhờ `answer_id` sinh trước khi stream.

🚨 Ba cái bẫy của file này:

  · **`stream_answer` KHÔNG ĐƯỢC GỌI là điều phải assert, không phải điều suy ra.** Trần chi tiêu mà
    hỏng thì triệu chứng duy nhất là hoá đơn — không có exception, không có event lạ. Nên fake ở đây
    đếm số lần bị gọi và test so bằng 0, thay vì chỉ kiểm "không có event delta" (một câu trả lời
    rỗng cũng cho ra đúng như vậy).
  · **Trần đọc DB, nên test phải BƠM DÒNG THẬT vào `chat_answers`**, không monkeypatch được `da_dung`
    — patch nó đi thì câu SQL tính ngày (chỗ dễ sai nhất, xem ca múi giờ) không còn được chạy.
  · **`user_in_db` là bắt buộc** cho mọi ca user thường: `chat_answers.user_id` có FK về `users`,
    thiếu thì `_ghi_log` nuốt lỗi và sổ cái trống mà test vẫn xanh.
"""

import json
import uuid
from datetime import date

import pytest

from app import budget
from app.embedding import EMBED_DIM, vec_literal
from tests.conftest import USER_ID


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
    """Dọn cả hai bảng sau mỗi ca — trần cộng dồn theo ngày nên rác của ca trước sẽ chặn ca sau."""
    yield
    await conn.execute("DELETE FROM chat_feedback")
    await conn.execute("DELETE FROM chat_answers")
    await conn.execute("DELETE FROM chat_conversations")   # nhóm F1: mỗi lượt hỏi đẻ ra một hội thoại


@pytest.fixture
async def de_chat(conn):
    """Một đề có chunk + embedding khớp `VEC` ⇒ cosine = 1.0, chắc chắn qua cổng liên quan."""
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name) "
        "VALUES ($1, $2, 'exam', 'done', 'Budget test')",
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
def gia_lap_embed(monkeypatch):
    async def _fake(q):
        return VEC

    monkeypatch.setattr("app.routes.chat.embed_query", _fake)


@pytest.fixture
def dem_sinh(monkeypatch):
    """Thay `stream_answer` bằng fake ĐẾM SỐ LẦN GỌI.

    Trả về list; `len(...) == 0` là bằng chứng trực tiếp rằng trần đã chặn được lệnh gọi tốn tiền —
    thứ mà "không có event delta" KHÔNG chứng minh được.
    """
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
def dem_rewrite(monkeypatch):
    """Thay `hieu_cau_hoi_tiep` bằng fake ĐẾM SỐ LẦN GỌI, có trả token.

    Bước này cũng gọi model và cũng tính vào sổ, nên lượt quá hạn phải BỎ HẲN nó — đếm ở đây là cách
    duy nhất chứng minh điều đó (nó không để lại event nào trên stream).
    """
    goi: list[str] = []

    async def _fake(q, cat, history, prev_filters):
        goi.append(q)
        return {"query": q, "status": "rewritten" if history else "skipped", "parsed": None,
                "ms": 3, "slots": None,
                "prompt_tokens": 600 if history else None,
                "output_tokens": 60 if history else None,
                "bo_cong": [], "can_tim": None}

    monkeypatch.setattr("app.routes.chat.hieu_cau_hoi_tiep", _fake)
    return goi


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


async def _bom(conn, user_id, vao: int, ra: int, khi=None):
    """Bơm một dòng `chat_answers` đã tiêu sẵn `vao`/`ra` token.

    `user_id=None` = "người nào đó đã tiêu" — đúng thứ cần cho ca trần CHUNG, và tránh phải kéo thêm
    fixture chỉ để thoả khoá ngoại. Ca trần THEO NGƯỜI thì bắt buộc truyền id thật (kèm `user_in_db`).
    `khi` = biểu thức SQL cho `created_at` (mặc định now()). Dùng cho ca ranh giới ngày.
    """
    cot_khi = khi or "now()"
    await conn.execute(
        "INSERT INTO chat_answers "
        "(user_id, query, used_vector, mode, prompt_tokens, output_tokens, created_at) "
        f"VALUES ($1, 'bom', true, 'generate', $2, $3, {cot_khi})",
        user_id, vao, ra,
    )


# ── Phân quyền: cửa nào mở, cửa nào vẫn đóng ─────────────────────────────────────────────────────


async def test_user_thuong_hoi_duoc(
    client, user_headers, user_in_db, de_chat, gia_lap_embed, dem_sinh, dem_rewrite
):
    """Đây LÀ nhóm E: trước 06/08/2026 câu này trả 403."""
    events = await _hoi(client, user_headers)
    assert [e["type"] for e in events][0] == "filters"
    assert _ev(events, "filters")["mode"] == "generate"
    assert len(dem_sinh) == 1


async def test_search_van_chi_danh_cho_admin(client, user_headers, user_in_db):
    """`/chat/search` CỐ Ý vẫn đóng — nó phơi điểm cosine + nguồn chưa qua cổng liên quan."""
    r = await client.post("/api/chat/search", json={"query": "đạo hàm"}, headers=user_headers)
    assert r.status_code == 403


async def test_khach_van_bi_chan(client):
    """Không token → 401. Mở cho người ĐÃ ĐĂNG NHẬP, không phải mở cho tất cả."""
    r = await client.post("/api/chat", json={"query": "đạo hàm"})
    assert r.status_code == 401


# ── Trần chi tiêu ────────────────────────────────────────────────────────────────────────────────


async def test_tran_chung_ha_cap_khong_giet(
    client, user_headers, user_in_db, conn, de_chat, gia_lap_embed, dem_sinh, dem_rewrite
):
    """Chạm trần CHUNG ⇒ vẫn 200, vẫn có nguồn, nhưng KHÔNG gọi model sinh và KHÔNG gọi rewrite."""
    await _bom(conn, None, budget.NGAN_SACH_CHUNG_VAO, 0)

    events = await _hoi(client, user_headers, history=[{"role": "user", "content": "trước đó"}])

    loc = _ev(events, "filters")
    assert loc["budget"] == "chung"
    assert loc["mode"] == "list"
    # `used_vector` vẫn true: truy hồi ngữ nghĩa VẪN chạy — đó là điều phân biệt "hạ cấp" với "chết".
    assert loc["used_vector"] is True
    assert _ev(events, "sources")["sources"], "hạ cấp vẫn phải trả tài liệu"
    assert "delta" not in [e["type"] for e in events]

    assert len(dem_sinh) == 0, "trần thủng: model sinh vẫn được gọi"
    assert len(dem_rewrite) == 0, "trần thủng: bước rewrite (cũng gọi model) vẫn được gọi"

    row = await conn.fetchrow(
        "SELECT mode, used_vector, error, prompt_tokens, rewrite_prompt_tokens "
        "FROM chat_answers WHERE user_id = $1", uuid.UUID(USER_ID)
    )
    assert row["error"] == "budget:chung"
    assert row["mode"] == "list" and row["used_vector"] is True
    assert row["prompt_tokens"] is None and row["rewrite_prompt_tokens"] is None, \
        "lượt quá hạn phải tốn đúng 0 token đếm được"


async def test_admin_khong_bi_tran_chan(
    client, admin_headers, admin_in_db, conn, de_chat, gia_lap_embed, dem_sinh, dem_rewrite
):
    """Cùng trạng thái vượt trần, admin vẫn sinh — nghiệm thu không được phép bị khoá cửa."""
    await _bom(conn, None, budget.NGAN_SACH_CHUNG_VAO * 5, 0)

    events = await _hoi(client, admin_headers)
    assert _ev(events, "filters")["budget"] is None
    assert _ev(events, "filters")["mode"] == "generate"
    assert len(dem_sinh) == 1


async def test_tran_moi_nguoi_khong_lan_sang_nguoi_khac(
    client, user_headers, user_in_db, conn,
    de_chat, gia_lap_embed, dem_sinh, dem_rewrite, monkeypatch,
):
    """Người A hết hạn mức RIÊNG thì chỉ A bị hạ cấp; người khác vẫn hỏi được.

    Ca này là lý do hạn mức phải có tầng THEO NGƯỜI chứ không chỉ trần chung: trần chung ~51 lượt/ngày
    mà không chia phần thì ai vào trước ăn hết.
    """
    # Hạ trần free-KỲ xuống thật thấp để một dòng là đủ chạm, mà trần CHUNG vẫn còn nguyên.
    monkeypatch.setattr(budget, "NGAN_SACH_NGUOI_KY", 500)
    await _bom(conn, uuid.UUID(USER_ID), 500, 0)

    events = await _hoi(client, user_headers)
    assert _ev(events, "filters")["budget"] == "nguoi"
    assert len(dem_sinh) == 0

    # Người thứ hai (chưa tiêu gì) vẫn phải đi qua — kiểm thẳng tầng quyết định, vì client fixture chỉ
    # ký được token cho hai danh tính có sẵn.
    nguoi_khac = {"sub": str(uuid.uuid4()), "email": "khac@test.local"}
    assert await budget.kiem_tra(conn, nguoi_khac) is None, \
        "hạn mức riêng của người này lại chặn nhầm người khác"


async def test_ranh_gioi_ngay_theo_gio_viet_nam(client, conn, user_in_db):
    """🚨 Dòng lúc 23:59 hôm qua (giờ VN) KHÔNG được tính vào hôm nay.

    DB chạy TimeZone=UTC, nên `date_trunc('day', now())` trần trụi sẽ cắt ngày lúc 07:00 giờ VN —
    một dòng của 23:59 tối qua sẽ bị đếm nhầm sang hôm nay suốt cả buổi sáng. Đây là ca DUY NHẤT bắt
    được lỗi đó; bỏ nó đi thì trần mở/đóng sai giờ mà không ai biết.
    """
    hom_qua = ("(date_trunc('day', now() AT TIME ZONE 'Asia/Ho_Chi_Minh') "
               "AT TIME ZONE 'Asia/Ho_Chi_Minh' - interval '1 minute')")
    await _bom(conn, uuid.UUID(USER_ID), 99999, 99999, khi=hom_qua)

    dung = await budget.da_dung(conn, None)
    assert dung["vao"] == 0 and dung["luot"] == 0, \
        f"dòng của hôm qua bị tính sang hôm nay: {dung}"

    # Và một dòng của hôm nay thì phải được tính — nếu không thì assert trên đúng vì lý do sai.
    await _bom(conn, uuid.UUID(USER_ID), 7, 3)
    dung = await budget.da_dung(conn, None)
    assert (dung["vao"], dung["ra"], dung["luot"]) == (7, 3, 1)


async def test_moc_dau_ky_mien_phi_la_nua_dem_gio_viet_nam(conn, user_in_db, monkeypatch):
    """🚨 Lượt lúc 00:30 giờ VN ngày đầu kỳ PHẢI bị trừ vào miễn phí kỳ; lượt 23:30 hôm trước thì không.

    Bắt lỗi đã chạy thật từ 21/08 tới 16/09/2026: `$2::date AT TIME ZONE` (thiếu `::timestamp`) đặt mốc
    lúc 14:00 giờ VN, nên 14 tiếng đầu mỗi kỳ không bị trừ hạn mức — xem khối BẪY MÚI GIỜ ở app/budget.py.
    Ngày cố định bằng monkeypatch để ca này đúng mãi, không phụ thuộc đồng hồ lúc chạy test.
    """
    monkeypatch.setattr(budget, "_hom_nay_vn", lambda: date(2026, 8, 21))
    monkeypatch.setattr(budget, "NGAY_TRIEN_KHAI_KY", date(2026, 8, 21))
    await _bom(conn, uuid.UUID(USER_ID), 400, 0, khi="'2026-08-20 23:30:00+07'::timestamptz")
    await _bom(conn, uuid.UUID(USER_ID), 30, 5, khi="'2026-08-21 00:30:00+07'::timestamptz")

    assert await budget.da_dung_ky(conn, USER_ID) == {"da_dung": 35, "moc": date(2026, 8, 21)}


async def test_token_rewrite_vao_so_cai(
    client, user_headers, user_in_db, conn, de_chat, gia_lap_embed, dem_sinh, dem_rewrite
):
    """Token của bước hiểu câu hỏi tiếp phải nằm trong cùng dòng — nếu không thì trần đếm thiếu."""
    await _hoi(client, user_headers, history=[{"role": "user", "content": "câu trước"}])

    row = await conn.fetchrow(
        "SELECT prompt_tokens, output_tokens, rewrite_prompt_tokens, rewrite_output_tokens "
        "FROM chat_answers WHERE user_id = $1", uuid.UUID(USER_ID)
    )
    assert (row["prompt_tokens"], row["output_tokens"]) == (100, 20)
    assert (row["rewrite_prompt_tokens"], row["rewrite_output_tokens"]) == (600, 60)

    dung = await budget.da_dung(conn, None)
    assert dung["vao"] == 700 and dung["ra"] == 80, "trần phải cộng CẢ HAI bước gọi model"


async def test_budget_endpoint_chi_admin(client, user_headers, admin_headers, conn):
    await _bom(conn, None, 1234, 567)

    assert (await client.get("/api/chat/budget", headers=user_headers)).status_code == 403

    r = await client.get("/api/chat/budget", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["da_dung"]["vao"] == 1234 and d["da_dung"]["ra"] == 567
    assert d["con_lai"]["vao"] == budget.NGAN_SACH_CHUNG_VAO - 1234
    assert d["tran_moi_ky"] == budget.NGAN_SACH_NGUOI_KY


# ── Hạn mức CÒN LẠI của chính mình (thanh ở thanh bên /chat) ─────────────────────────────────────
#
# 🚨 Viết lại 21/08/2026: không còn %, mà là `ky` (free-kỳ, 1 số gộp vào+ra) + `thuong` (kho). Ba ca
# dưới đây khoá ba tính chất khiến con số đáng tin: nó theo NGƯỜI, nó không rò số liệu vận hành, và
# nó khớp với cổng chặn.


async def test_han_muc_cua_toi_theo_dung_nguoi_dang_hoi(
    client, user_headers, user_in_db, conn, monkeypatch
):
    """Người khác tiêu thì thanh của tôi không tụt; tôi tiêu thì nó tụt."""
    monkeypatch.setattr(budget, "NGAN_SACH_NGUOI_KY", 1000)

    r = await client.get("/api/chat/budget/me", headers=user_headers)
    assert r.status_code == 200
    assert r.json()["ky"] == {"con_lai": 1000, "tran": 1000}

    # Một người KHÁC tiêu (user_id=None = "ai đó"): chỉ ăn vào trần chung, không phải hạn mức của tôi.
    await _bom(conn, None, 100, 0)
    assert (await client.get("/api/chat/budget/me", headers=user_headers)).json()["ky"]["con_lai"] == 1000

    await _bom(conn, uuid.UUID(USER_ID), 400, 0)
    d = (await client.get("/api/chat/budget/me", headers=user_headers)).json()
    assert d["ky"]["con_lai"] == 600, f"phải là phần còn lại của CHÍNH tôi, nhận {d}"


async def test_han_muc_cua_toi_khong_ro_so_lieu_van_hanh(client, user_headers, user_in_db, conn):
    """🚨 `GET /chat/budget` đóng với người thường vì token thô là số liệu vận hành.

    Cửa này mở cho mọi người, nên nó mà mang theo token thô (`chung`) thì phân quyền kia bị vô hiệu
    bằng cửa sau — và chẳng có gì báo động.
    """
    await _bom(conn, None, 5000, 1000)
    d = (await client.get("/api/chat/budget/me", headers=user_headers)).json()
    assert set(d) == {"khong_gioi_han", "ky", "thuong", "thong_bao_gan_day"}


async def test_han_muc_cua_admin_la_khong_gioi_han(client, admin_headers, conn):
    """Admin không bị `kiem_tra` chặn, nên hiện cho họ `ky`/`thuong` thật là hứa sai — phải nói thẳng."""
    await _bom(conn, None, budget.NGAN_SACH_CHUNG_VAO, 0)   # cả hệ đã cạn
    d = (await client.get("/api/chat/budget/me", headers=admin_headers)).json()
    assert d["khong_gioi_han"] is True
    assert d["ky"] is None and d["thuong"] is None


async def test_han_muc_cua_toi_khong_phan_anh_tran_chung_dang_bi_chan(
    client, user_headers, user_in_db, conn
):
    """🚨 CỐ Ý: `ky`/`thuong` chỉ phản ánh sổ CỦA CHÍNH người này — trần CHUNG cạn không làm 2 số này
    tụt, dù lúc đó gửi câu hỏi thật sự SẼ bị chặn (`qua_han == "chung"`, xem `filters`/`notice` lúc
    hỏi thật, `test_tran_chung_ha_cap_khong_giet`). Sidebar không đoán trước trần chung."""
    await _bom(conn, None, budget.NGAN_SACH_CHUNG_VAO, 0)   # cả hệ đã cạn
    d = (await client.get("/api/chat/budget/me", headers=user_headers)).json()
    assert d["ky"]["con_lai"] == d["ky"]["tran"], "free-kỳ của tôi chưa đụng gì, phải còn nguyên"


async def test_done_mang_han_muc_da_tru_chinh_luot_vua_xong(
    client, user_headers, user_in_db, conn, de_chat, gia_lap_embed, dem_sinh, dem_rewrite,
    monkeypatch,
):
    """🚨 Con số ở `done` phải ĐÃ TRỪ lượt vừa chạy, chứ không phải ảnh chụp lúc bắt đầu.

    Dòng sổ cái của lượt này chỉ được INSERT ở khối `finally` — tức SAU khi `done` đã bay đi. Nếu ai
    đó "đơn giản hoá" bằng cách đọc lại DB tại chỗ, con số sẽ thiếu đúng lượt vừa xong và test này là
    thứ duy nhất bắt được: mọi event khác vẫn đúng y nguyên.

    Không có kho (không seed grant nào) ⇒ toàn bộ tính vào free-kỳ. Fake tiêu 100+20 (sinh) +
    600+60 (viết lại) = 780 trên trần 1000 ⇒ còn 220.
    """
    monkeypatch.setattr(budget, "NGAN_SACH_NGUOI_KY", 1000)

    events = await _hoi(client, user_headers, history=[{"role": "user", "content": "câu trước"}])
    hm = _ev(events, "done")["han_muc"]
    assert hm["ky"]["con_lai"] == 220, f"chưa trừ lượt vừa xong: {hm}"

    # Và sổ cái đọc lại phải ra ĐÚNG con số đó — chứng minh phép cộng tay không trôi khỏi phép đếm thật.
    sau = (await client.get("/api/chat/budget/me", headers=user_headers)).json()
    assert sau["ky"]["con_lai"] == hm["ky"]["con_lai"]


# ── Phản hồi 👍/👎 ───────────────────────────────────────────────────────────────────────────────


async def test_done_mang_answer_id_khop_so_cai(
    client, user_headers, user_in_db, conn, de_chat, gia_lap_embed, dem_sinh, dem_rewrite
):
    """`answer_id` phải ra tới client VÀ phải bằng đúng id dòng đã ghi — không có nó thì nút 👎 vô dụng."""
    events = await _hoi(client, user_headers)
    answer_id = _ev(events, "done")["answer_id"]

    ghi = await conn.fetchval("SELECT id FROM chat_answers WHERE user_id = $1", uuid.UUID(USER_ID))
    assert str(ghi) == answer_id


async def test_doi_y_khong_tao_dong_thu_hai(
    client, user_headers, user_in_db, conn, de_chat, gia_lap_embed, dem_sinh, dem_rewrite
):
    """👍 rồi đổi sang 👎 ⇒ vẫn đúng MỘT dòng, và snapshot đọc từ DB chứ không từ client."""
    events = await _hoi(client, user_headers)
    answer_id = _ev(events, "done")["answer_id"]

    r1 = await client.post("/api/chat/feedback",
                           json={"answer_id": answer_id, "sentiment": "up"}, headers=user_headers)
    assert r1.status_code == 200, r1.text

    r2 = await client.post(
        "/api/chat/feedback",
        json={"answer_id": answer_id, "sentiment": "down",
              "reasons": ["trích dẫn sai đề"], "comment": "  bịa nguồn  "},
        headers=user_headers,
    )
    assert r2.status_code == 200, r2.text

    rows = await conn.fetch("SELECT * FROM chat_feedback")
    assert len(rows) == 1, "upsert hỏng — bấm lại tạo dòng mới"
    fb = rows[0]
    assert fb["sentiment"] == "down"
    assert fb["reasons"] == ["trích dẫn sai đề"]
    assert fb["comment"] == "bịa nguồn"
    assert fb["answer"] == "Theo [^1], quy tắc dây chuyền.", "snapshot phải đọc từ chat_answers"
    assert len(fb["context_ids"]) == 1, "phải snapshot nguồn thật sự vào prompt"


async def test_khong_cham_duoc_luot_cua_nguoi_khac(
    client, admin_headers, admin_in_db, user_headers, user_in_db, conn,
    de_chat, gia_lap_embed, dem_sinh, dem_rewrite,
):
    """Admin hỏi, user thường cầm đúng id đó đi chấm → 404. Vừa là riêng tư, vừa chặn bơm 👎."""
    events = await _hoi(client, admin_headers)
    answer_id = _ev(events, "done")["answer_id"]

    r = await client.post("/api/chat/feedback",
                          json={"answer_id": answer_id, "sentiment": "down"}, headers=user_headers)
    assert r.status_code == 404
    assert await conn.fetchval("SELECT count(*) FROM chat_feedback") == 0


# ── Kho thưởng điểm-đóng-góp — kho tiêu TRƯỚC, miễn trừ hẳn trần CHUNG (21/08/2026) ────────────────


@pytest.fixture
async def kho_thuong(conn, user_in_db):
    """Cấp thẳng 5.000 token vào kho của USER_ID, bỏ qua gate `app/contribution_reward.py` (đã test
    riêng ở test_contribution_reward.py) — ở đây chỉ cần MỘT document hợp lệ để thoả FK."""
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, file_name, uploaded_by) "
        "VALUES ($1, $2, 'exam', 'de.pdf', $3)",
        doc_id, course_id, uuid.UUID(USER_ID),
    )
    await conn.execute(
        "INSERT INTO contribution_reward_grants "
        "(document_id, user_id, tier, reason, granted_tokens) "
        "VALUES ($1, $2, 'full', 'new_complete_metadata', 5000)",
        doc_id, uuid.UUID(USER_ID),
    )
    try:
        yield 5000
    finally:
        await conn.execute("DELETE FROM contribution_reward_spend WHERE user_id = $1", uuid.UUID(USER_ID))
        await conn.execute("DELETE FROM contribution_reward_grants WHERE document_id = $1", doc_id)
        await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


async def test_kho_thuong_mo_khoa_luot_du_tran_chung_da_can(
    client, user_headers, user_in_db, conn, de_chat, gia_lap_embed, dem_sinh, dem_rewrite,
    kho_thuong,
):
    """🚨 End-to-end đúng ví dụ đã chốt: trần CHUNG đã cạn (không có kho thì phải hạ cấp — xem
    `test_tran_chung_ha_cap_khong_giet`), mà có kho thưởng ⇒ lượt vẫn SINH bình thường, KHÔNG kiểm
    trần chung, trừ THẲNG vào kho — free-kỳ không suy suyển. Hai sổ cái (`chat_answers` +
    `contribution_reward_spend`) phải khớp nhau vì cùng ghi trong MỘT transaction
    (`app/routes/chat.py::_ghi_log`)."""
    await _bom(conn, None, budget.NGAN_SACH_CHUNG_VAO, 0)   # trần CHUNG đã cạn

    events = await _hoi(client, user_headers)   # KHÔNG kèm history ⇒ bước rewrite bị skip, 0 token

    loc = _ev(events, "filters")
    assert loc["budget"] is None, "kho thưởng phải mở khoá — không kiểm trần chung khi còn kho"
    assert loc["mode"] == "generate"
    assert len(dem_sinh) == 1, "kho thưởng không mở khoá được lượt sinh thật sự"

    done = _ev(events, "done")
    assert done["han_muc"]["thuong"]["so_du"] == kho_thuong - 120, "kho phải trừ đúng 100+20 (fake sinh)"
    assert done["han_muc"]["ky"]["con_lai"] == done["han_muc"]["ky"]["tran"], \
        "free-kỳ không được suy suyển khi kho còn đủ trả cho lượt này"

    row = await conn.fetchrow(
        "SELECT so_token, answer_id FROM contribution_reward_spend WHERE user_id = $1",
        uuid.UUID(USER_ID),
    )
    assert row is not None, "lượt tiêu kho mà không ghi sổ — 2 sổ cái đã lệch nhau"
    assert row["so_token"] == 120, "kho tiêu TRƯỚC nên trừ CẢ lượt (100+20), không phải chỉ phần vượt"
    assert str(row["answer_id"]) == done["answer_id"], "dòng tiêu kho phải gắn đúng answer_id vừa sinh"

    assert await budget.kho_con_lai(conn, USER_ID) == kho_thuong - 120
