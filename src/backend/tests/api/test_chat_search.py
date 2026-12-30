"""
`POST /api/chat/search` — đường ống 2 kênh của GĐ1b, gọi qua ASGI.

Phạm vi CỐ Ý hẹp: ở đây chỉ hỏi *"đường ống có chạy đúng không"* — auth, tách bộ lọc, kênh nào
được bật, hình dạng response, thang nới lỏng. Câu hỏi *"xếp hạng có tốt không"* KHÔNG thuộc về
đây: nó cần corpus thật 455 chunk và là việc của `evals/` (xem evals/README.md).

`embed_query` bị thay bằng hàm giả ở mọi ca — GEMINI_API_KEY trong compose test để rỗng, nên nếu
có đường nào lọt xuống gọi API thật thì test hỏng ngay chứ không âm thầm đốt tiền.
"""

import json
import uuid

import pytest

from app.embedding import EMBED_DIM, vec_literal

# Vector đơn vị. Giá trị không quan trọng — mọi ca ở đây chỉ hỏi "kênh vector có chạy không",
# chứ không hỏi "xếp hạng ra sao".
VEC = [0.0] * EMBED_DIM
VEC[0] = 1.0


@pytest.fixture
async def de_gt1(conn):
    """
    Một đề Giải tích 1 đã chunk. Dọn sạch sau mỗi test để các ca không ảnh hưởng nhau.

    Hai cột `course_id` KHÁC NHAU một cách có chủ đích, đúng như dữ liệu thật (RAG.md §10.12):
    `documents.course_id` là id môn (có FK sang `courses`), còn `document_chunks.course_id` là
    KHOÁ GỘP `COALESCE(sync_group, id)`. Tra id từ DB thay vì viết cứng — 'g-gt1' gộp 3 môn và
    môn nào đại diện là chuyện của migration.
    """
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name)"
        " VALUES ($1, $2, 'exam', 'done', 'Giữa kỳ (2024-2025)')",
        doc_id,
        course_id,
    )
    await conn.execute(
        "INSERT INTO document_chunks (document_id, course_id, doc_type, chunk_index, content,"
        " embedding, metadata) VALUES ($1, 'g-gt1', 'exam', 0, $2, $3::vector, '{}'::jsonb)",
        doc_id,
        "[Giải tích 1] Bài 1. Tính đạo hàm của hàm số.",
        vec_literal(VEC),
    )
    try:
        yield doc_id
    finally:
        await conn.execute("DELETE FROM document_chunks WHERE document_id = $1", doc_id)
        await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


@pytest.fixture
def gia_lap_embed(monkeypatch):
    """Đếm số lần kênh vector thật sự xin embedding — cách chắc chắn nhất để biết kênh có chạy."""
    goi = []

    async def _fake(q):
        goi.append(q)
        return VEC

    monkeypatch.setattr("app.routes.chat.embed_query", _fake)
    return goi


async def test_thieu_token_thi_khong_vao_duoc(client):
    r = await client.post("/api/chat/search", json={"query": "giải tích 1"})
    assert r.status_code in (401, 403)


async def test_cau_rong_bi_tu_choi_truoc_khi_ton_quota(client, admin_headers, gia_lap_embed):
    r = await client.post("/api/chat/search", json={"query": "   "}, headers=admin_headers)
    assert r.status_code == 400
    assert gia_lap_embed == [], "câu rỗng mà vẫn đi xin embedding"


async def test_cau_thuan_metadata_khong_ton_mot_dong_nao(
    client, admin_headers, gia_lap_embed, de_gt1
):
    """
    Trụ cột chi phí của GĐ1b: có bộ lọc MÔN và không còn phần dư ngữ nghĩa ⇒ KHÔNG gọi Gemini.
    """
    r = await client.post(
        "/api/chat/search", json={"query": "đề thi giữa kỳ Giải tích 1"}, headers=admin_headers
    )
    assert r.status_code == 200
    body = r.json()

    assert body["used_vector"] is False
    assert gia_lap_embed == []
    assert body["filters"]["course"]["key"] == "g-gt1"
    assert body["filters"]["exam_type"] == "Giữa kỳ"

    # Không so cả danh sách: `local_002_seed.sql` seed sẵn một tài liệu GT1 mẫu, nên kênh metadata
    # (quét TOÀN thư viện) đúng ra phải trả cả nó. Chỉ chốt đề của fixture có mặt.
    assert str(de_gt1) in {s["id"] for s in body["sources"]}
    assert {s["match"] for s in body["sources"]} == {"metadata"}
    # 🚨 KHÔNG có điểm — và đó là điều đáng chốt ở đây: kênh vector chưa hề chạy (`gia_lap_embed == []`
    # ở trên), nên không có gì để chấm. Đừng đổi thành "score is not None" khi thấy nhóm G cấp điểm
    # cho nguồn metadata: `_cham_diem_metadata` chỉ chạy khi `vec_lit is not None`.
    assert all(s["score"] is None for s in body["sources"])
    # Nội dung thì CÓ (đổi 08/08/2026, nhóm G). Trước đó nguồn metadata luôn rỗng đoạn trích vì
    # `_source(..., with_chunk=False)` — kể cả khi tài liệu đã được chunk hẳn hoi, như `de_gt1` đây.
    de = next(s for s in body["sources"] if s["id"] == str(de_gt1))
    assert [c["content"] for c in de["chunks"]] == ["[Giải tích 1] Bài 1. Tính đạo hàm của hàm số."]


async def test_cau_noi_dung_bat_kenh_vector(client, admin_headers, gia_lap_embed, de_gt1):
    """Không tách được bộ lọc nào ⇒ kênh vector phải chạy, nếu không câu hỏi nội dung trả rỗng."""
    r = await client.post(
        "/api/chat/search", json={"query": "tính đạo hàm của hàm hợp"}, headers=admin_headers
    )
    assert r.status_code == 200
    body = r.json()

    assert body["used_vector"] is True
    assert body["filters"]["course"] is None
    # Embed NGUYÊN câu gốc, không phải phần dư — xem chat.py:272.
    assert gia_lap_embed == ["tính đạo hàm của hàm hợp"]
    assert body["sources"] and body["sources"][0]["match"] == "vector"
    assert body["sources"][0]["score"] is not None


async def test_vua_loc_vua_noi_dung_thi_trung_ca_hai_kenh(
    client, admin_headers, gia_lap_embed, de_gt1
):
    r = await client.post(
        "/api/chat/search",
        json={"query": "đề Giải tích 1 có bài tính đạo hàm"},
        headers=admin_headers,
    )
    body = r.json()

    assert body["used_vector"] is True
    assert body["sources"][0]["match"] == "both", "cùng một đề mà 2 kênh không gộp lại"


async def test_reocr_hides_old_chunks_from_search(client, admin_headers, gia_lap_embed, de_gt1, conn):
    """
    🚨 OCR lại mà nội dung đổi thì chatbot KHÔNG được trả lời bằng chunk của bản OCR cũ (17/09/2026).

    Câu truy hồi không kiểm chữ ký (và `_VEC_SQL` đang bị evals/ khoá MRR), nên chặn ở đường GHI:
    `ocr/store.py::save_content` xoá chunk cũ trong cùng transaction với bản OCR mới. Test đi qua đúng
    endpoint tìm kiếm để khoá kết quả mà người hỏi nhìn thấy, không chỉ số dòng trong bảng.
    """
    from ocr import store
    from ocr.client.models import Block, ParsedDoc

    await conn.execute(
        "INSERT INTO document_content (document_id, blocks, page_count, markdown, model_version, source)"
        " VALUES ($1, $2::jsonb, 1, 'Bài 1', 'test', 'test')",
        de_gt1,
        json.dumps([{"type": "text", "text": "Bài 1. Tính đạo hàm của hàm số.", "page_idx": 0}]),
    )
    query = {"query": "tính đạo hàm của hàm hợp"}

    r = await client.post("/api/chat/search", json=query, headers=admin_headers)
    assert str(de_gt1) in {s["id"] for s in r.json()["sources"]}

    await store.save_content(
        conn,
        de_gt1,
        ParsedDoc(
            markdown="Bài 1",
            blocks=[Block(type="text", text="Bài 1. Tính tích phân suy rộng.", page_idx=0)],
            page_count=1,
        ),
        model_version="test",
    )

    r = await client.post("/api/chat/search", json=query, headers=admin_headers)
    body = r.json()
    assert body["used_vector"] is True
    assert str(de_gt1) not in {s["id"] for s in body["sources"]}


async def test_thang_noi_long_bo_dan_bo_loc_yeu(client, admin_headers, gia_lap_embed, de_gt1):
    """
    Lọc chặt tới mức rỗng thì nới dần theo RELAX_ORDER và khai báo đã nới gì.

    Đề trong fixture không có năm học, nên lọc theo năm chắc chắn rỗng ở vòng đầu.
    """
    r = await client.post(
        "/api/chat/search",
        json={"query": "đề thi Giải tích 1 năm 2019-2020"},
        headers=admin_headers,
    )
    body = r.json()

    assert "academic_year" in body["relaxed"]
    assert body["sources"], "nới lỏng xong vẫn rỗng"


async def test_khong_bao_gio_noi_long_bo_loc_mon(client, admin_headers, gia_lap_embed):
    """
    Thà nói 'kho chưa có tài liệu môn X' còn hơn trả một đống vô nghĩa — nên MÔN không bao giờ
    bị bỏ khỏi bộ lọc, kể cả khi kết quả rỗng.
    """
    r = await client.post(
        "/api/chat/search", json={"query": "đề thi Mật mã và an toàn dữ liệu"}, headers=admin_headers
    )
    body = r.json()

    assert body["sources"] == []
    assert "course" not in body["relaxed"]
    assert body["notice"] and "Mật mã" in body["notice"]
