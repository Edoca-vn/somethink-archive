"""
Truy cập DB ĐỘC LẬP (asyncpg) — chia sẻ Postgres với backend nhưng KHÔNG import db.py backend.
Đọc tài liệu đang chờ OCR toàn văn (documents.content_ocr_status='pending'), ghi document_content,
set status. Hàng đợi lọc theo doc_type, mặc định chỉ 'exam' — xem docstring `fetch_pending`.
Schema: src/backend/migrations/local_029_document_content_ocr.sql.
"""
from __future__ import annotations

import json
from typing import Optional
from uuid import UUID

import asyncpg

from . import config
from .client.models import ParsedDoc


async def connect() -> asyncpg.Connection:
    return await asyncpg.connect(config.DATABASE_URL)


async def fetch_pending(
    conn: asyncpg.Connection,
    *,
    limit: Optional[int] = None,
    path_prefix: Optional[str] = None,
    include_failed: bool = False,
    doc_types: Optional[list[str]] = None,
) -> list[asyncpg.Record]:
    """Tài liệu đang chờ OCR toàn văn, còn sống. include_failed → nhặt lại cả bản 'failed' (retry).

    `doc_types` MẶC ĐỊNH ['exam'] — cố ý, và mặc định này là một cái van chứ không phải sự tiện tay:
    mở hàng đợi sang loại khác phải là hành động TƯỜNG MINH ở dòng lệnh. Đo 14/08/2026: một giáo
    trình là 92 trang trong khi đề thi trung bình 1,2 trang, mà MinerU tính tiền theo TRANG — nên một
    lượt `--queue` trần lỡ nuốt cả kho sách là một hoá đơn, không phải một lỗi lập trình.

    Tài liệu doc_type='link' không bao giờ lọt vào đây dù có truyền: `image_path IS NULL`.
    """
    statuses = ["pending", "failed"] if include_failed else ["pending"]
    sql = """
        SELECT d.id, d.image_path
        FROM documents d
        WHERE d.doc_type = ANY($3::text[])
          AND d.content_ocr_status = ANY($2::text[])
          AND d.image_path IS NOT NULL
          AND d.deleted_at IS NULL
          AND ($1::text IS NULL OR d.image_path LIKE $1 || '%')
        ORDER BY d.image_path
    """
    types = list(doc_types) if doc_types else ["exam"]
    if limit:
        sql += " LIMIT $4"
        return await conn.fetch(sql, path_prefix, statuses, types, limit)
    return await conn.fetch(sql, path_prefix, statuses, types)


async def save_content(
    conn: asyncpg.Connection,
    document_id: UUID,
    parsed: ParsedDoc,
    *,
    model_version: str,
    source: str = "mineru.net",
) -> None:
    """Ghi document_content (upsert) + set documents.content_ocr_status='done' trong 1 transaction.

    Re-OCR làm blocks ĐỔI → reset sign-off duyệt (reviewed_*) vì mọi quyết định duyệt gắn với bản
    blocks cũ (hash lệch → row document_block_reviews tự stale, xem migration local_031). Blocks
    không đổi thì giữ nguyên sign-off.

    Re-OCR làm blocks ĐỔI còn XOÁ LUÔN chunk cũ và đưa embed_status về 'pending' (chốt 17/09/2026).
    Bốn câu truy hồi của chatbot không kiểm chữ ký, nên để chunk cũ lại là chatbot tiếp tục trả lời bằng
    bản OCR đã bị thay. Tài liệu chỉ vào lại chatbot sau khi admin duyệt và xác nhận lại. So bằng
    md5(blocks::text), đúng khoá mà chunk (metadata.blocks_hash) và chữ ký dùng. SQL viết thẳng ở đây vì
    package `ocr/` không import `app/`.

    Lượt chunk đang chạy dở: nếu nó chưa ghi, lượt kiểm hash `FOR SHARE` trong app/chunking.py bỏ ghi;
    nếu nó đã ghi xong, câu DELETE dưới đây xoá. Lượt embed đang dở có thể roll-up thành 'done' với 0
    chunk — vô hại: chữ ký đã mất nên tab Duyệt OCR không hiện badge embed, và lần xác nhận sau đặt lại
    'pending'.

    text_aspect_median đi cùng blocks (migration 036): nó tả CHÍNH bản OCR này, nên re-OCR phải ghi
    đè chứ không được giữ số cũ — nếu không, đề đã xoay lại và OCR sạch vẫn đeo cảnh báo cũ.
    """
    blocks_json = json.dumps(
        [b.model_dump(exclude_none=True) for b in parsed.blocks], ensure_ascii=False
    )
    async with conn.transaction():
        # FOR UPDATE: xếp hàng với endpoint sửa duyệt (cũng khoá FOR UPDATE) và lượt ghi chunk (FOR SHARE).
        old_hash = await conn.fetchval(
            "SELECT md5(blocks::text) FROM document_content WHERE document_id = $1 FOR UPDATE",
            document_id,
        )
        new_hash = await conn.fetchval(
            """
            INSERT INTO document_content
                (document_id, markdown, blocks, model_version, source, page_count,
                 text_aspect_median, updated_at)
            VALUES ($1, $2, $3::jsonb, $4, $5, $6, $7, now())
            ON CONFLICT (document_id) DO UPDATE SET
                markdown      = EXCLUDED.markdown,
                blocks        = EXCLUDED.blocks,
                model_version = EXCLUDED.model_version,
                source        = EXCLUDED.source,
                page_count    = EXCLUDED.page_count,
                text_aspect_median = EXCLUDED.text_aspect_median,
                updated_at    = now(),
                reviewed_at          = CASE WHEN document_content.blocks IS DISTINCT FROM EXCLUDED.blocks
                                            THEN NULL ELSE document_content.reviewed_at END,
                reviewed_by          = CASE WHEN document_content.blocks IS DISTINCT FROM EXCLUDED.blocks
                                            THEN NULL ELSE document_content.reviewed_by END,
                reviewed_blocks_hash = CASE WHEN document_content.blocks IS DISTINCT FROM EXCLUDED.blocks
                                            THEN NULL ELSE document_content.reviewed_blocks_hash END
            RETURNING md5(blocks::text)
            """,
            document_id, parsed.markdown, blocks_json, model_version, source, parsed.page_count,
            parsed.text_aspect_median,
        )
        if old_hash is not None and old_hash != new_hash:
            await conn.execute("DELETE FROM document_chunks WHERE document_id = $1", document_id)
            await conn.execute(
                "UPDATE documents SET embed_status = 'pending', embed_claimed_at = NULL WHERE id = $1",
                document_id,
            )
        await conn.execute(
            "UPDATE documents SET content_ocr_status = 'done' WHERE id = $1", document_id
        )


async def save_text_aspect(
    conn: asyncpg.Connection, document_id: UUID, value: Optional[float]
) -> bool:
    """
    Điền RIÊNG text_aspect_median cho tài liệu đã OCR từ trước khi có migration 036 (đường backfill).
    Không đụng blocks/markdown ⇒ không phá sign-off duyệt. False = chưa có row document_content.
    """
    tag = await conn.execute(
        "UPDATE document_content SET text_aspect_median = $2 WHERE document_id = $1",
        document_id, value,
    )
    return tag.split()[-1] != "0"


async def mark_failed(conn: asyncpg.Connection, document_id: UUID) -> None:
    await conn.execute(
        "UPDATE documents SET content_ocr_status = 'failed' WHERE id = $1", document_id
    )
