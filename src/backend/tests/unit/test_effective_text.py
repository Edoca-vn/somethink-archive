"""
Module effective_text.py: dựng VĂN BẢN HIỆU LỰC (blocks thô ⊕ công sửa của admin) rồi cất vào
document_content.effective_text — đầu vào thứ hai của app/dedup.py từ Đợt 12.

Cần DB thật: hàm đi qua chunking.load_doc, thứ tự đọc và phép lọc non-stale nằm trong đúng câu SQL +
app/blocks.py::effective_items chứ không mock được mà vẫn kiểm được cái đáng kiểm.

🚨 Điểm sống còn của cả đợt nằm ở đây: markdown KHÔNG đổi khi admin dọn OCR (công sửa nằm ở
document_block_reviews/inserts), nên nếu văn bản dựng ra ở đây không phản ánh công sửa đó thì lượt so
trùng lại sau khi ký duyệt vẫn nhìn đúng bản thô cũ và cả vòng bù trừ vô nghĩa.
"""

import json
import uuid

import pytest

from app import effective_text

_MD_THO = "Câu 1. Tính tích phân"


@pytest.fixture
async def doc_co_blocks(conn):
    """Exam đã OCR: 3 block, block cuối là số trang (nhãn rác — effective_items tự bỏ)."""
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    blocks = json.dumps([
        {"type": "text", "text": "Câu 1. Tính tích phân", "page_idx": 0},
        {"type": "text", "text": "Câu 2. Chứng minh dãy hội tụ", "page_idx": 0},
        {"type": "page_number", "text": "1", "page_idx": 0},
    ])
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, content_ocr_status, file_name) "
        "VALUES ($1, $2, 'exam', 'done', 'de.pdf')",
        doc_id, course_id,
    )
    await conn.execute(
        "INSERT INTO document_content (document_id, blocks, page_count, markdown, model_version, source) "
        "VALUES ($1, $2::jsonb, 1, $3, 'test', 'test')",
        doc_id, blocks, _MD_THO,
    )
    try:
        yield doc_id
    finally:
        await conn.execute("DELETE FROM document_block_reviews WHERE document_id = $1", doc_id)
        await conn.execute("DELETE FROM document_block_inserts WHERE document_id = $1", doc_id)
        await conn.execute("DELETE FROM document_bai_boundaries WHERE document_id = $1", doc_id)
        await conn.execute("DELETE FROM document_content WHERE document_id = $1", doc_id)
        await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


async def _them_review(conn, doc_id, block_index: int, verdict: str, blocks_hash: str,
                       *, replacement_text=None) -> None:
    """Một dòng duyệt block. `block` NOT NULL (ảnh chụp block gốc lúc duyệt) nên phải chép sang —
    routes/ocr.py::put_reviews lấy nó từ server chứ không nhận từ client."""
    blk = await conn.fetchval(
        "SELECT blocks -> ($2::int) FROM document_content WHERE document_id = $1", doc_id, block_index
    )
    await conn.execute(
        "INSERT INTO document_block_reviews (document_id, block_index, verdict, replacement_text, "
        "block, blocks_hash) VALUES ($1, $2, $3, $4, $5::jsonb, $6)",
        doc_id, block_index, verdict, replacement_text, blk, blocks_hash,
    )


async def _hash_hien_hanh(conn, doc_id) -> str:
    return await conn.fetchval(
        "SELECT md5(blocks::text) FROM document_content WHERE document_id = $1", doc_id
    )


async def test_build_lay_text_cua_block(conn, doc_co_blocks):
    """Chưa ai sửa gì → đúng chữ của các block, theo thứ tự đọc."""
    text = await effective_text.build(conn, doc_co_blocks)
    assert "Tính tích phân" in text
    assert "Chứng minh dãy hội tụ" in text


async def test_build_ap_review_replace(conn, doc_co_blocks):
    """🚨 ĐƯỜNG CHÍNH CỦA ĐỢT 12: chữ admin gõ đè phải THAY chữ MinerU đọc sai.

    `markdown` không đổi một byte nào trong cả ca này — đó chính là lý do so trùng cần một đầu vào
    thứ hai. Test đỏ ⇒ vòng bù trừ (đề chụp xấu → dọn OCR → lộ ra bản trùng) không chạy."""
    h = await _hash_hien_hanh(conn, doc_co_blocks)
    await _them_review(conn, doc_co_blocks, 0, "replace", h, replacement_text="Câu 1. Tính giới hạn của dãy")

    text = await effective_text.build(conn, doc_co_blocks)
    assert "Tính giới hạn của dãy" in text
    assert "Tính tích phân" not in text
    # Bản thô đứng yên — chốt lại điều kiện làm cho cả đợt này có nghĩa.
    assert await conn.fetchval(
        "SELECT markdown FROM document_content WHERE document_id = $1", doc_co_blocks
    ) == _MD_THO


async def test_build_ap_insert(conn, doc_co_blocks):
    """Block admin CHÈN TAY (MinerU sót hẳn một vùng) cũng phải vào văn bản hiệu lực."""
    h = await _hash_hien_hanh(conn, doc_co_blocks)
    await conn.execute(
        "INSERT INTO document_block_inserts (document_id, after_block_index, text, blocks_hash) "
        "VALUES ($1, 0, 'Câu 1b. Phần MinerU bỏ sót', $2)",
        doc_co_blocks, h,
    )

    assert "Phần MinerU bỏ sót" in await effective_text.build(conn, doc_co_blocks)


async def test_build_ap_review_remove(conn, doc_co_blocks):
    """verdict='remove' ⇒ block rời khỏi văn bản hiệu lực."""
    h = await _hash_hien_hanh(conn, doc_co_blocks)
    await _them_review(conn, doc_co_blocks, 1, "remove", h)

    assert "Chứng minh dãy hội tụ" not in await effective_text.build(conn, doc_co_blocks)


async def test_build_bo_qua_review_gan_hash_cu(conn, doc_co_blocks):
    """Row duyệt gắn bản blocks CŨ = quyết định của lần OCR đã bị thay → phải bỏ qua.

    Cùng lá chắn non-stale mà chunker dùng: không có nó thì tài liệu vừa re-OCR sẽ được so trùng bằng
    chữ của bản OCR trước đó, và không dấu vết nào cho thấy chuyện đó xảy ra."""
    await _them_review(
        conn, doc_co_blocks, 0, "replace", "hash-cua-lan-ocr-truoc",
        replacement_text="CHỮ CỦA BẢN OCR CŨ",
    )

    text = await effective_text.build(conn, doc_co_blocks)
    assert "CHỮ CỦA BẢN OCR CŨ" not in text
    assert "Tính tích phân" in text


async def test_build_chua_ocr_tra_none(conn):
    """Chưa có document_content (chưa OCR) → None, KHÔNG lỗi. Đây là ca thường: bấm ký duyệt trên
    tài liệu mới upload là chạy đúng vào đây."""
    course_id = await conn.fetchval(
        "SELECT id FROM courses WHERE COALESCE(sync_group, id) = 'g-gt1' ORDER BY id LIMIT 1"
    )
    doc_id = uuid.uuid4()
    await conn.execute(
        "INSERT INTO documents (id, course_id, doc_type, file_name) VALUES ($1, $2, 'exam', 'de.pdf')",
        doc_id, course_id,
    )
    try:
        assert await effective_text.build(conn, doc_id) is None
    finally:
        await conn.execute("DELETE FROM documents WHERE id = $1", doc_id)


async def test_build_tai_lieu_khong_ton_tai_tra_none(conn):
    assert await effective_text.build(conn, uuid.uuid4()) is None


async def test_refresh_ghi_hai_cot(conn, doc_co_blocks):
    """refresh ghi cả `effective_text` lẫn mốc `effective_text_at`."""
    await effective_text.refresh(conn, doc_co_blocks)

    row = await conn.fetchrow(
        "SELECT effective_text, effective_text_at FROM document_content WHERE document_id = $1",
        doc_co_blocks,
    )
    assert "Tính tích phân" in row["effective_text"]
    assert row["effective_text_at"] is not None


async def test_refresh_khong_xoa_ban_cu_khi_dung_khong_duoc(conn, doc_co_blocks):
    """Dựng không được (blocks biến mất) ⇒ KHÔNG ghi gì, giữ nguyên bản đã chốt ở lần ký trước.

    Ghi NULL đè lên đây là âm thầm hạ một tài liệu đã dọn xuống lại chỉ còn phép so thô."""
    await effective_text.refresh(conn, doc_co_blocks)
    await conn.execute(
        "UPDATE document_content SET blocks = NULL WHERE document_id = $1", doc_co_blocks
    )

    assert await effective_text.refresh(conn, doc_co_blocks) is None
    assert await conn.fetchval(
        "SELECT effective_text FROM document_content WHERE document_id = $1", doc_co_blocks
    ) is not None
