"""
API cho OCR toàn văn + DUYỆT BLOCK thủ công. Việc gọi MinerU thật nằm ở app/ocr_trigger.py (dùng lại
package `ocr/` cạnh `app/`) — router này chỉ đọc/ghi Postgres + đọc ZIP kết quả + kích hoạt trigger.

OCR toàn văn giờ TỰ ĐỘNG: 'exam' chạy tức thời ngay khi upload, 'book'/'slides' dồn vào lượt quét
batch 1 lần/ngày (xem app/ocr_scheduler.py) — endpoint /run ở đây chỉ còn dùng làm nút "Chạy OCR
ngay" (retry lỗi / đẩy vượt hàng đợi). documents.content_ocr_status là hàng đợi + document_content
là kết quả + document_block_reviews là kết quả duyệt (migration 031). ZIP per-document ở
MINERU_ZIPS_DIR chứa images/ (crop vùng MinerU không OCR nổi) + *_origin.pdf (MinerU chuẩn hoá MỌI
đầu vào kể cả JPG/PNG thành PDF → render trang từ đây, không phân nhánh theo đuôi file).

Chunk + embed cũng TỰ ĐỘNG: signoff() thành công là bắn app/chunk_embed_trigger.py ngay (cascade cả
2 pha trong 1 background task) — endpoint /chunk-embed chỉ còn dùng làm nút "Chunk + Embed ngay"
(retry embed_status='failed' / đẩy vượt quét dọn-sót app/chunk_embed_scheduler.py).

SỬA SAU KHI KÝ (chốt 17/09/2026):
  - Năm đường ghi của trang duyệt (put_reviews, put_bai, create/update/delete insert) tự HUỶ chữ ký
    nếu đang có; response mang `signoff_voided`. Chữ ký chỉ băm blocks gốc của MinerU, nên không huỷ
    thì trang vẫn báo "Đã xác nhận" trên một nội dung admin chưa hề xác nhận.
  - Chunk hiện có KHÔNG bị đụng: chatbot vẫn dùng bản đã xác nhận trước cho tới khi admin xác nhận lại.
    Bấm "Hủy xác nhận" cũng vậy.
  - MỖI lần "Xác nhận duyệt xong" (lần đầu hay ký lại) đều chunk + embed lại, qua
    `chunk_embed_trigger.request_rechunk` — claim không nhận tài liệu đang 'done' nếu thiếu bước đó.

HỆ TOẠ ĐỘ bbox trong blocks: chuẩn hoá 0–1000 THEO TỪNG TRỤC, gốc trên-trái
→ pixel = bbox/1000 × kích thước ảnh trang (đã kiểm chứng khớp layout.json × 1000/page_size).

Mọi quyết định duyệt gắn blocks_hash = md5(blocks::text) hiện hành (optimistic lock):
client lấy hash từ GET /review, echo lại khi ghi; doc bị re-OCR giữa chừng → 409, client reload.
Yêu cầu quyền admin (như routes/admin.py). Mount với prefix /api trong main.py → /api/ocr/...
"""
import asyncio
import json
import os
import re
import zipfile
from pathlib import Path
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .. import chunk_embed_trigger, chunking, effective_text, ocr_trigger, pdf_render
from ..auth import require_admin
from ..blocks import detect_bai, detect_muc, detect_slide, effective_items, is_rac
from ..config import MINERU_ZIPS_DIR
from ..db import get_pool

router = APIRouter(prefix="/ocr", dependencies=[Depends(require_admin)])

_VERDICTS = {"keep", "remove", "replace"}
_REASONS = {"handwriting", "not_content", "ocr_error", "unparsed_image", "other"}
# Tên file crop trong ZIP: images/<sha256 hex>.<đuôi ảnh> — regex chặt để chống path traversal.
_CROP_NAME_RE = re.compile(r"^[0-9a-f]{64}\.(jpg|jpeg|png)$")
_IMAGE_CACHE_HEADERS = {"Cache-Control": "private, max-age=3600"}

# Ngưỡng nghi TRANG BỊ XOAY 90° (migration 036). Trang dựng đứng thì dòng chữ rộng hơn cao — 95/99
# tài liệu nằm ở 3.88–16.20; xoay 90° thì tỉ lệ nghịch đảo về dải 0.06–0.26. Đặt ngưỡng ở tầng ĐỌC
# (không phải lúc đo) để chỉnh lại không cần OCR lại cũng không cần backfill lại.
TEXT_ASPECT_ROTATED_MAX = 0.35

# Loại tài liệu ĐƯỢC duyệt block. Mở thêm loại nào thì phải kèm một luật dò mốc trong `_goi_y_moc`:
# thiếu luật, trang duyệt vẫn mở ra bình thường nhưng KHÔNG có gợi ý ranh giới nào, và admin phải
# bấm "Tách bài" tay trên hàng nghìn block trước khi tài liệu có nổi một chunk.
#
# 'slides' từng mở TRƯỚC khi có luật (17/08/2026) — cố ý, để nhìn dữ liệu thật rồi mới viết luật, vì
# slide là khổ NGANG còn cả kho trước đó là A4 dọc. Đo xong thì thứ tự đọc hoá ra không thành vấn đề
# (2% cặp block đi ngược) và luật chốt được ngay trong ngày: `detect_slide`. Từ đây cả ba loại đều
# CÓ luật dò, và đó phải là điều kiện để mở loại thứ tư.
REVIEW_DOC_TYPES = ["exam", "book", "slides"]


def _goi_y_moc(doc_type: str, items: list[dict]) -> list[dict]:
    """Chọn luật dò mốc cắt chunk theo loại tài liệu (xem docstring app/blocks.py).

    Loại chưa có luật → trả rỗng thay vì đoán bừa: một gợi ý sai chỗ tốn công admin xoá hơn là
    không gợi ý gì.

    `items` phải là kết quả `effective_items` (đã áp quyết định duyệt + mặc định `is_rac`) — KHÔNG
    lọc thêm ở đây. Mốc neo vào một block mà chunker sắp bỏ sẽ thành mốc MỒ CÔI: chunker bỏ qua nó
    trong im lặng, hai bài dính liền thành một chunk mà log vẫn sạch. Trước 19/08/2026 hai đầu lọc
    riêng và phải nhắc nhau giữ cùng một bộ; nay cùng đi qua `effective_items` nên khớp bằng cấu trúc.
    """
    if doc_type == "book":
        return detect_muc(items)
    if doc_type == "exam":
        return detect_bai(items)
    if doc_type == "slides":
        return detect_slide(items)
    return []


def _ocr_warning(row) -> Optional[str]:
    """
    'empty' | 'rotated' | None — dấu hiệu MinerU đọc HỎNG cả trang dù vẫn báo done (xem migration 036).
    Chỉ xét khi OCR đã chạy xong: chưa OCR thì dòng vốn đã bị làm mờ, gắn thêm cờ chỉ gây nhiễu.
    """
    if row["content_ocr_status"] != "done":
        return None
    if row["block_count"] == 0:
        return "empty"
    aspect = row["text_aspect_median"]
    if aspect is not None and aspect < TEXT_ASPECT_ROTATED_MAX:
        return "rotated"
    return None


async def _void_signoff(conn, document_id: UUID) -> bool:
    """Huỷ chữ ký duyệt nếu đang có — gọi trong transaction của đường ghi vừa sửa nội dung duyệt.

    True = vừa huỷ một chữ ký (client đổi header về "Xác nhận duyệt xong" và báo cho admin). Không đụng
    chunk hay embed_status: chatbot giữ bản đã xác nhận trước cho tới lần xác nhận sau."""
    row = await conn.fetchrow(
        """
        UPDATE document_content
           SET reviewed_at = NULL, reviewed_by = NULL, reviewed_blocks_hash = NULL
         WHERE document_id = $1 AND reviewed_at IS NOT NULL
        RETURNING document_id
        """,
        document_id,
    )
    return row is not None


def _zip_path(document_id: UUID) -> Path:
    return MINERU_ZIPS_DIR / f"{document_id}.zip"


_THIEU_ZIP = "Chưa có ZIP kết quả MinerU cho tài liệu này — chạy re-OCR (python -m ocr.run --queue) để sinh."


def _open_zip(document_id: UUID) -> zipfile.ZipFile:
    path = _zip_path(document_id)
    if not path.is_file():
        raise HTTPException(status_code=404, detail=_THIEU_ZIP)
    return zipfile.ZipFile(path)


def _zip_stat(document_id: UUID) -> os.stat_result:
    """stat() ZIP để lấy dấu phiên bản cho cache render trang — thiếu file thì cùng 404 với _open_zip."""
    path = _zip_path(document_id)
    if not path.is_file():
        raise HTTPException(status_code=404, detail=_THIEU_ZIP)
    return path.stat()


# ───────────────────────────── endpoint sẵn có ─────────────────────────────

@router.post("/{document_id}/run", status_code=202)
async def enqueue_ocr(document_id: UUID, background_tasks: BackgroundTasks):
    """
    Nút "Chạy OCR ngay": đặt content_ocr_status='pending' (bất kể trạng thái cũ — kể cả retry tài
    liệu 'failed', đẩy vượt hàng đợi book/slides đang chờ batch cuối ngày, hay re-OCR tài liệu 'done')
    rồi kích hoạt OCR trong nền ngay lập tức qua app/ocr_trigger.py. Response trả về TRƯỚC khi OCR
    chạy xong — client tự poll GET /ocr/documents để thấy trạng thái cập nhật.
    """
    pool = get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "UPDATE documents SET content_ocr_status = 'pending' "
            "WHERE id = $1 AND deleted_at IS NULL RETURNING id",
            document_id,
        )
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu")
    background_tasks.add_task(ocr_trigger.trigger_ocr_safe, document_id)
    return {"document_id": str(document_id), "content_ocr_status": "pending"}


@router.post("/{document_id}/chunk-embed", status_code=202)
async def enqueue_chunk_embed(document_id: UUID, background_tasks: BackgroundTasks):
    """
    Nút "Chunk + Embed ngay": retry tài liệu embed_status='failed', hoặc đẩy vượt quét dọn-sót cho
    'pending'/'processing' kẹt — không cần chờ ~45 phút (app/chunk_embed_scheduler.py). KHÁC /run (OCR
    luôn hợp lệ để retry): ở đây validate tài liệu đã qua cổng sign-off VÀ thuộc CHUNK_DOC_TYPES TRƯỚC,
    trả 409 nếu không — nếu không sẽ trả 202 nhưng claim_and_process âm thầm no-op (vd 'book' hiện ký
    được nhưng CHƯA chunk được — xem comment CHUNK_DOC_TYPES trong app/chunking.py), admin bấm nút mà
    không hiểu vì sao không có gì xảy ra.

    Đi qua `request_rechunk` (17/09/2026) thay vì tự đặt 'pending': đặt thẳng là giật mất claim của lượt
    đang chạy, rồi lượt mới claim được ngay ⇒ hai lượt cùng chunk + embed một tài liệu.
    """
    pool = get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT dc.reviewed_at IS NOT NULL AND dc.reviewed_blocks_hash = md5(dc.blocks::text) AS gated,
                   d.doc_type
            FROM documents d JOIN document_content dc ON dc.document_id = d.id
            WHERE d.id = $1 AND d.deleted_at IS NULL
            """,
            document_id,
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu hoặc chưa có kết quả OCR toàn văn")
        if not row["gated"]:
            raise HTTPException(status_code=409, detail="Tài liệu chưa sign-off hoặc sign-off đã cũ — duyệt/ký lại trước khi chunk+embed")
        if row["doc_type"] not in chunking.CHUNK_DOC_TYPES:
            raise HTTPException(status_code=409, detail=f"Loại tài liệu '{row['doc_type']}' chưa hỗ trợ chunk+embed tự động")
        embed_status = await chunk_embed_trigger.request_rechunk(conn, document_id)
    background_tasks.add_task(chunk_embed_trigger.trigger_process_safe, document_id)
    return {"document_id": str(document_id), "embed_status": embed_status}


# LƯU Ý: phải đăng ký TRƯỚC GET /{document_id} — path param kiểu UUID không parse được
# chuỗi "documents" sẽ trả 422 ngay chứ không rơi xuống route sau.
@router.get("/documents")
async def list_ocr_documents():
    """
    Danh sách tài liệu cho tab "Duyệt OCR" của admin: trạng thái OCR toàn văn + tiến độ duyệt.
    Chỉ đếm review NON-stale (blocks_hash khớp bản hiện hành); row stale coi như chưa duyệt.

    Trả các loại trong REVIEW_DOC_TYPES ('exam' + 'book' + 'slides'). Lưu ý một giáo trình nặng gấp
    ~77 lần một đề thi (92 trang / 1.557 block so với 1,2 trang), nên các loại nằm chung một bảng
    nhưng KHÔNG cùng cỡ việc.

    Sắp theo VIỆC CÒN PHẢI LÀM (review_rank) chứ không theo thời gian: tài liệu cần duyệt nổi lên
    đầu bảng, tài liệu đã xác nhận chìm xuống, tài liệu chưa OCR (không bấm vào được) nằm đáy.
    """
    pool = get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT d.id, d.file_name, d.image_path, d.doc_type, d.content_ocr_status, d.uploaded_at,
                   d.embed_status, COALESCE(ch.chunk_count, 0) AS chunk_count,
                   dc.page_count, dc.updated_at, dc.reviewed_at, dc.text_aspect_median,
                   dau.id AS dau_cum_id, o.duplicate_score, dau.file_name AS dau_cum_file_name,
                   (dau.deleted_at IS NOT NULL) AS dau_cum_da_go,
                   o.school_match, o.school_match_score, o.school_header_snippet,
                   CASE WHEN dc.blocks IS NULL THEN NULL
                        ELSE jsonb_array_length(dc.blocks) END AS block_count,
                   (dc.reviewed_at IS NOT NULL
                    AND dc.reviewed_blocks_hash IS DISTINCT FROM md5(dc.blocks::text)) AS signoff_stale,
                   -- "Đã duyệt" = số block sẽ CÒN LẠI (giữ + sửa), không phải số row trong
                   -- document_block_reviews: verdict "giữ" là mặc định, không tạo row nên không
                   -- đếm được trực tiếp — suy ra bằng total - removed_count thay vì đếm row.
                   CASE WHEN dc.blocks IS NULL THEN NULL
                        ELSE jsonb_array_length(dc.blocks) - COALESCE(r.removed_count, 0) END AS reviewed_count,
                   COALESCE(r.removed_count, 0)  AS removed_count,
                   COALESCE(r.replaced_count, 0) AS replaced_count,
                   CASE
                       -- Chưa có kết quả OCR → dòng bị làm mờ, click không mở được trang duyệt.
                       -- Về mặt chữ nghĩa nó cũng "chưa duyệt", nhưng đẩy lên đầu thì admin phải
                       -- cuộn qua một đống dòng không bấm được → xếp đáy.
                       WHEN dc.blocks IS NULL THEN 2
                       -- Cần duyệt: chưa xác nhận, HOẶC đã xác nhận trên bản blocks cũ (re-OCR
                       -- xong thì quyết định cũ hết hiệu lực, phải duyệt lại từ đầu).
                       WHEN dc.reviewed_at IS NULL
                            OR dc.reviewed_blocks_hash IS DISTINCT FROM md5(dc.blocks::text) THEN 0
                       ELSE 1  -- đã xác nhận, hash còn tươi → xong việc
                   END AS review_rank
            FROM documents d
            LEFT JOIN document_content dc ON dc.document_id = d.id
            LEFT JOIN document_ocr o ON o.document_id = d.id
            -- ĐẦU CỤM trùng lặp, NULL khi tài liệu này tự làm đầu (Đợt 12.5 — quan hệ trùng
            -- nay ở documents.duplicate_group_id, xem app/dedup.py).
            LEFT JOIN documents dau ON dau.id = d.duplicate_group_id AND dau.id <> d.id
            LEFT JOIN LATERAL (
                SELECT count(*) FILTER (WHERE br.blocks_hash = md5(dc.blocks::text) AND br.verdict = 'remove')  AS removed_count,
                       count(*) FILTER (WHERE br.blocks_hash = md5(dc.blocks::text) AND br.verdict = 'replace') AS replaced_count
                FROM document_block_reviews br WHERE br.document_id = d.id
            ) r ON TRUE
            LEFT JOIN LATERAL (
                SELECT count(*) AS chunk_count FROM document_chunks c WHERE c.document_id = d.id
            ) ch ON TRUE
            WHERE d.deleted_at IS NULL
              AND d.doc_type = ANY($1::text[])
              AND (dc.document_id IS NOT NULL OR d.content_ocr_status IN ('pending', 'failed'))
            ORDER BY review_rank, dc.updated_at DESC NULLS LAST, d.uploaded_at DESC
            """,
            REVIEW_DOC_TYPES,
        )
    return {
        "documents": [
            {
                "id": str(r["id"]),
                "file_name": r["file_name"],
                "image_path": r["image_path"],
                "doc_type": r["doc_type"],
                "content_ocr_status": r["content_ocr_status"],
                "embed_status": r["embed_status"],
                "chunk_count": r["chunk_count"],
                "page_count": r["page_count"],
                "block_count": r["block_count"],
                "reviewed_count": r["reviewed_count"],
                "removed_count": r["removed_count"],
                "replaced_count": r["replaced_count"],
                # Cảnh báo OCR đọc hỏng cả trang — KHÁC content_ocr_status: OCR thật sự đã xong,
                # cái sai là nội dung. Xem _ocr_warning().
                "ocr_warning": _ocr_warning(r),
                # Tài liệu này nằm trong cụm trùng của một đề nộp TRƯỚC (xem app/dedup.py). None
                # nghĩa là nó đứng một mình, hoặc chính nó là bản sớm nhất của cụm.
                #
                # `score` là điểm Jaccard của phép so gần nhất, và có thể là None cả khi cụm có thật:
                # cụm hình thành bằng mã băm không đi qua phép đo nào.
                #
                # `of_da_go` (Đợt 10): từ đợt đó dedup nhận cả tài liệu ĐÃ GỠ làm ứng viên, nên bản gốc
                # được nêu tên ở đây có thể KHÔNG nằm trong chính danh sách này (câu trên lọc
                # d.deleted_at IS NULL). Thiếu cờ này thì admin được bảo đi đối chiếu với một tệp không
                # tìm thấy ở đâu cả, rồi kết luận nhầm là dữ liệu hỏng.
                "duplicate": (
                    {
                        "of_document_id": str(r["dau_cum_id"]),
                        "of_file_name": r["dau_cum_file_name"],
                        "of_da_go": r["dau_cum_da_go"],
                        "score": r["duplicate_score"],
                    }
                    if r["dau_cum_id"] is not None
                    else None
                ),
                # Header đề có nhận diện được trường không (so khớp CHỈ vùng header, xem
                # app/school_check.py) — None nghĩa là chưa tính (chưa OCR xong hoặc không phải 'exam').
                "school_match": (
                    {
                        "result": r["school_match"],
                        "score": r["school_match_score"],
                        "snippet": r["school_header_snippet"],
                    }
                    if r["school_match"] is not None
                    else None
                ),
                "signoff": (
                    {"reviewed_at": r["reviewed_at"].isoformat(), "stale": r["signoff_stale"]}
                    if r["reviewed_at"] is not None
                    else None
                ),
                "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
            }
            for r in rows
        ]
    }


@router.get("/{document_id}")
async def get_ocr(document_id: UUID):
    """Trạng thái + markdown OCR toàn văn của 1 tài liệu (null nếu chưa có kết quả)."""
    pool = get_pool()
    async with pool.acquire() as conn:
        doc = await conn.fetchrow(
            "SELECT content_ocr_status FROM documents WHERE id = $1", document_id
        )
        if doc is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu")
        content = await conn.fetchrow(
            "SELECT markdown, page_count, model_version, source, updated_at "
            "FROM document_content WHERE document_id = $1",
            document_id,
        )
    return {
        "document_id": str(document_id),
        "content_ocr_status": doc["content_ocr_status"],
        "content": (
            {
                "markdown": content["markdown"],
                "page_count": content["page_count"],
                "model_version": content["model_version"],
                "source": content["source"],
                "updated_at": content["updated_at"].isoformat(),
            }
            if content is not None
            else None
        ),
    }


# ───────────────────────────── duyệt block: ĐỌC ─────────────────────────────

@router.get("/{document_id}/review")
async def get_review(document_id: UUID):
    """
    Payload đầy đủ cho UI duyệt block: blocks (index = block_index) + kết quả duyệt hiện có
    + blocks_hash hiện hành (client PHẢI echo lại khi ghi) + sign-off mức document
    + default_removed_blocks (block chưa duyệt mà chunker bỏ theo mặc định nhãn — xem `is_rac`).
    Row/sign-off có cờ stale = gắn với bản blocks cũ (doc đã re-OCR) — chỉ để tham khảo.
    """
    pool = get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT d.image_path, d.doc_type, d.content_ocr_status,
                   dc.blocks, dc.page_count, dc.updated_at,
                   dc.reviewed_at, dc.reviewed_by, dc.reviewed_blocks_hash,
                   md5(dc.blocks::text) AS blocks_hash
            FROM documents d
            LEFT JOIN document_content dc ON dc.document_id = d.id
            WHERE d.id = $1 AND d.deleted_at IS NULL
            """,
            document_id,
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu")
        if row["blocks"] is None:
            raise HTTPException(status_code=404, detail="Tài liệu chưa có kết quả OCR toàn văn")
        reviews = await conn.fetch(
            """
            SELECT block_index, verdict, reason, replacement_text, override_text_level, block,
                   blocks_hash, reviewed_by, reviewed_at,
                   image_name, image_page, image_bbox   -- CỐ Ý không lấy image_data (bytes ảnh)
            FROM document_block_reviews WHERE document_id = $1 ORDER BY block_index
            """,
            document_id,
        )
        inserts = await conn.fetch(
            """
            SELECT id, after_block_index, text, text_level, blocks_hash, created_at
            FROM document_block_inserts WHERE document_id = $1
            ORDER BY after_block_index, created_at
            """,
            document_id,
        )
        boundaries = await conn.fetch(
            """
            SELECT block_index, insert_id, label, section, source, dropped, continuation, blocks_hash
            FROM document_bai_boundaries WHERE document_id = $1
            ORDER BY block_index NULLS FIRST, created_at
            """,
            document_id,
        )
    current_hash = row["blocks_hash"]

    # Gợi ý mốc cắt (auto) tính TẠI CHỖ trên tài liệu hiệu lực (non-stale) — không ghi DB. Luật dò
    # theo doc_type: đề thi dò "Câu N", giáo trình dò chương/mục (xem _goi_y_moc).
    blocks_list = json.loads(row["blocks"])
    reviews_eff = {
        r["block_index"]: {
            "verdict": r["verdict"],
            "override_text_level": r["override_text_level"],
            "replacement_text": r["replacement_text"],
            "image_name": r["image_name"],
        }
        for r in reviews if r["blocks_hash"] == current_hash
    }
    inserts_eff: dict = {}
    for r in inserts:
        if r["blocks_hash"] == current_hash:
            inserts_eff.setdefault(r["after_block_index"], []).append(r)
    bai_suggestions = _goi_y_moc(
        row["doc_type"], effective_items(blocks_list, reviews_eff, inserts_eff, row["doc_type"])
    )
    # Block CHƯA có quyết định nào mà mang nhãn rác: chunker bỏ theo mặc định (app/blocks.py::is_rac).
    # Trang duyệt vẽ chúng y như verdict='remove' để admin thấy và bấm "Giữ" lật được — cùng một hàm,
    # cùng một điều kiện "chưa có row", nên UI không thể nói khác chunker.
    default_removed = [
        i for i, blk in enumerate(blocks_list)
        if i not in reviews_eff and is_rac(row["doc_type"], blk)
    ]
    return {
        "document_id": str(document_id),
        "image_path": row["image_path"],
        "doc_type": row["doc_type"],
        "content_ocr_status": row["content_ocr_status"],
        "page_count": row["page_count"],
        "updated_at": row["updated_at"].isoformat(),
        "blocks_hash": current_hash,
        "blocks": blocks_list,
        "default_removed_blocks": default_removed,
        "signoff": (
            {
                "reviewed_at": row["reviewed_at"].isoformat(),
                "reviewed_by": str(row["reviewed_by"]) if row["reviewed_by"] else None,
                "stale": row["reviewed_blocks_hash"] != current_hash,
            }
            if row["reviewed_at"] is not None
            else None
        ),
        "reviews": [
            {
                "block_index": r["block_index"],
                "verdict": r["verdict"],
                "reason": r["reason"],
                "replacement_text": r["replacement_text"],
                "override_text_level": r["override_text_level"],
                "block": json.loads(r["block"]),
                "reviewed_by": str(r["reviewed_by"]) if r["reviewed_by"] else None,
                "reviewed_at": r["reviewed_at"].isoformat(),
                "stale": r["blocks_hash"] != current_hash,
                # Ảnh cắt tay (035): chỉ trả TÊN — bytes tải riêng qua /crop/<name> để card không
                # phải gánh vài trăm KB base64 trong JSON của cả trang.
                "image_name": r["image_name"],
                "image_page": r["image_page"],
                "image_bbox": json.loads(r["image_bbox"]) if r["image_bbox"] else None,
            }
            for r in reviews
        ],
        "inserts": [
            {
                "id": str(r["id"]),
                "after_block_index": r["after_block_index"],
                "text": r["text"],
                "text_level": r["text_level"],
                "created_at": r["created_at"].isoformat(),
                "stale": r["blocks_hash"] != current_hash,
            }
            for r in inserts
        ],
        # Ranh giới bài ĐÃ LƯU (stale nếu gắn bản blocks cũ) + gợi ý auto (tính tại chỗ, chưa lưu).
        "boundaries": [
            {
                "block_index": b["block_index"],
                "insert_id": str(b["insert_id"]) if b["insert_id"] else None,
                "label": b["label"],
                "section": b["section"],
                "source": b["source"],
                "dropped": b["dropped"],
                "continuation": b["continuation"],
                "stale": b["blocks_hash"] != current_hash,
            }
            for b in boundaries
        ],
        "bai_suggestions": bai_suggestions,
    }


def _crop_from_zip(document_id: UUID, name: str) -> Optional[bytes]:
    """Đọc crop MinerU tự cắt. None = không có (kể cả khi chưa có ZIP) → caller thử ảnh cắt tay."""
    if not _zip_path(document_id).is_file():
        return None
    with zipfile.ZipFile(_zip_path(document_id)) as zf:
        try:
            return zf.read(f"images/{name}")
        except KeyError:
            return None


@router.get("/{document_id}/crop/{name}")
async def get_crop(document_id: UUID, name: str):
    """
    Ảnh crop 1 vùng. HAI nguồn, cùng một URL để metadata.images khỏi phải phân biệt:
      1. images/ trong ZIP — crop MinerU tự cắt cho block image/chart/table;
      2. document_block_reviews.image_data — ảnh CẮT TAY (035) cho vùng MinerU gán nhầm là 'text'
         nên không cắt crop nào. Không nằm trong ZIP vì thư mục đó mount :ro và crop tay là dữ
         liệu duyệt, không phải artifact OCR.
    """
    if not _CROP_NAME_RE.fullmatch(name):
        raise HTTPException(status_code=400, detail="Tên ảnh crop không hợp lệ")
    # to_thread: đọc ZIP là I/O chặn, không được giữ event loop.
    data = await asyncio.to_thread(_crop_from_zip, document_id, name)
    if data is None:
        pool = get_pool()
        async with pool.acquire() as conn:
            data = await conn.fetchval(
                "SELECT image_data FROM document_block_reviews "
                "WHERE document_id = $1 AND image_name = $2",
                document_id, name,
            )
    if data is None:
        raise HTTPException(status_code=404, detail="Không có ảnh crop này (cả trong ZIP lẫn ảnh cắt tay)")
    media = "image/png" if name.endswith(".png") else "image/jpeg"
    return Response(content=data, media_type=media, headers=_IMAGE_CACHE_HEADERS)


@router.get("/{document_id}/page/{page_idx}")
async def get_page(document_id: UUID, page_idx: int, w: int = 1600):
    """
    Ảnh 1 trang tài liệu, render từ *_origin.pdf trong ZIP (nguồn thống nhất cho mọi loại đầu vào).
    Ảnh trả về cùng tỉ lệ trang → UI overlay bbox bằng bbox/1000 × kích thước ảnh.

    Việc nặng đẩy sang app/pdf_render (to_thread như get_crop): nó nối tiếp hoá pdfium — bắt buộc,
    vì pdfium không an toàn đa luồng và trang duyệt giáo trình bắn hàng chục request chồng nhau.
    """
    w = max(400, min(2400, w))
    # Khoá cache mang dấu đổi file: re-OCR ghi đè <id>.zip (pipeline.py) → mtime/size lệch → cache
    # tự hết hiệu lực. Không có nó, tài liệu vừa OCR lại vẫn hiện ảnh trang của bản cũ.
    st = _zip_stat(document_id)
    key = (str(document_id), st.st_mtime_ns, st.st_size)

    def nap_bytes() -> bytes:
        with _open_zip(document_id) as zf:
            pdf_names = [n for n in zf.namelist() if n.endswith("_origin.pdf")]
            if not pdf_names:
                raise HTTPException(status_code=404, detail="ZIP không có origin.pdf — chạy re-OCR để sinh bản mới")
            return zf.read(pdf_names[0])

    try:
        data = await asyncio.to_thread(pdf_render.render_page_jpeg, key, nap_bytes, page_idx, w)
    except pdf_render.PageOutOfRange as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return Response(content=data, media_type="image/jpeg", headers=_IMAGE_CACHE_HEADERS)


# ───────────────────────────── duyệt block: GHI ─────────────────────────────

class ReviewItem(BaseModel):
    block_index: int = Field(ge=0)
    verdict: Optional[str] = None  # 'keep' | 'remove' | 'replace' | null = XOÁ quyết định đã lưu
    reason: Optional[str] = None
    replacement_text: Optional[str] = None
    override_text_level: Optional[int] = None  # 0=Text / 1=Heading 1 / 2=Heading 2; null=không override


class ReviewsPayload(BaseModel):
    blocks_hash: str
    items: list[ReviewItem] = Field(min_length=1)


class SignoffPayload(BaseModel):
    blocks_hash: str


class InsertCreate(BaseModel):
    blocks_hash: str
    after_block_index: int = Field(ge=-1)  # -1 = chèn đầu tài liệu
    text: str
    text_level: Optional[int] = None       # 1|2 = heading; null = đoạn thường


class InsertUpdate(BaseModel):
    text: Optional[str] = None             # null = giữ nguyên text cũ
    text_level: Optional[int] = None       # 1|2 = heading; null = đoạn thường (LUÔN ghi đè)


class BaiItem(BaseModel):
    block_index: Optional[int] = None      # neo bài vào block gốc index này
    insert_id: Optional[UUID] = None       # HOẶC neo vào block chèn này (đúng 1 trong 2)
    label: Optional[str] = None            # "Câu 1" (null = UI tự suy)
    section: Optional[str] = None          # metadata phần (trắc nghiệm/tự luận…)
    source: str = "manual"                 # 'auto' (gợi ý máy) | 'manual' (admin chốt)
    dropped: bool = False                  # true = cụm này KHÔNG thành chunk RAG (migration 034)
    # true = mảnh này TIẾP THEO một mục/chương bị trần MUC_TRAN cắt (book, migration 053) — chunker
    # chèn đuôi ~MUC_CHONG_LAN ký tự của mảnh liền trước vào đầu nội dung mảnh này.
    continuation: bool = False


class BaiPayload(BaseModel):
    blocks_hash: str
    boundaries: list[BaiItem] = Field(default_factory=list)


@router.put("/{document_id}/reviews")
async def put_reviews(document_id: UUID, payload: ReviewsPayload, user: dict = Depends(require_admin)):
    """
    Ghi (upsert) quyết định duyệt cho nhiều block trong 1 transaction. verdict=null → xoá row,
    TRỪ block mặc định bị bỏ theo nhãn (`is_rac`) — ở đó "Giữ" là một quyết định nên phải lưu lại.
    Snapshot `block` lấy từ server (blocks hiện hành) — client không tự gửi.
    409 nếu blocks_hash lệch (doc đã re-OCR sau khi client tải trang duyệt) → client reload.
    Đang có chữ ký thì huỷ trong cùng transaction (`signoff_voided`, xem docstring đầu module).
    """
    for item in payload.items:
        if item.verdict is not None and item.verdict not in _VERDICTS:
            raise HTTPException(status_code=422, detail=f"verdict không hợp lệ: {item.verdict}")
        if item.reason is not None and item.reason not in _REASONS:
            raise HTTPException(status_code=422, detail=f"reason không hợp lệ: {item.reason}")
        if item.verdict == "replace" and not (item.replacement_text or "").strip():
            raise HTTPException(status_code=422, detail=f"verdict='replace' bắt buộc có replacement_text (block {item.block_index})")
        if item.override_text_level is not None and item.override_text_level not in (0, 1, 2):
            raise HTTPException(status_code=422, detail=f"override_text_level không hợp lệ: {item.override_text_level}")

    pool = get_pool()
    async with pool.acquire() as conn:
        async with conn.transaction():
            # FOR UPDATE: khoá row content → tuần tự với re-OCR (save_content) và PUT đồng thời.
            # Kèm doc_type (join documents) để biết block nào MẶC ĐỊNH bị bỏ theo nhãn — xem dưới.
            row = await conn.fetchrow(
                "SELECT dc.blocks, md5(dc.blocks::text) AS h, d.doc_type "
                "FROM document_content dc JOIN documents d ON d.id = dc.document_id "
                "WHERE dc.document_id = $1 FOR UPDATE OF dc",
                document_id,
            )
            if row is None:
                raise HTTPException(status_code=404, detail="Tài liệu chưa có kết quả OCR toàn văn")
            if row["h"] != payload.blocks_hash:
                raise HTTPException(status_code=409, detail="blocks đã thay đổi (tài liệu vừa re-OCR) — tải lại trang duyệt")
            blocks = json.loads(row["blocks"])
            updated = deleted = 0
            for item in payload.items:
                if item.block_index >= len(blocks):
                    raise HTTPException(status_code=422, detail=f"block_index {item.block_index} ngoài phạm vi (0..{len(blocks) - 1})")
                # Block MẶC ĐỊNH bị bỏ theo nhãn (app/blocks.py::is_rac): row 'keep' ở đây KHÔNG
                # rỗng — nó chính là quyết định "MinerU gán nhãn nhầm, giữ block này lại". Xoá đi là
                # rơi về mặc định, tức nút "Giữ" hết tác dụng ngay khi admin tải lại trang.
                mac_dinh_bo = is_rac(row["doc_type"], blocks[item.block_index])
                # Rỗng hoàn toàn (giữ + không override loại) → xoá row. Ngược lại upsert;
                # verdict rỗng nhưng CÓ override loại → lưu row 'keep' mang override.
                if item.verdict in (None, "keep") and item.override_text_level is None and not mac_dinh_bo:
                    # ...TRỪ row mang ẢNH CẮT TAY (035): xoá là mất bytes ảnh, mà admin bấm "Giữ"
                    # không hề có ý bỏ ảnh. Những row đó rơi xuống upsert 'keep' (ON CONFLICT không
                    # đụng cột image_* nên ảnh còn nguyên).
                    tag = await conn.execute(
                        "DELETE FROM document_block_reviews "
                        "WHERE document_id = $1 AND block_index = $2 AND image_name IS NULL",
                        document_id, item.block_index,
                    )
                    n = int(tag.split()[-1])
                    deleted += n
                    if n or not await conn.fetchval(
                        "SELECT 1 FROM document_block_reviews WHERE document_id = $1 AND block_index = $2",
                        document_id, item.block_index,
                    ):
                        continue  # đã xoá, hoặc vốn không có row → xong
                verdict = item.verdict if item.verdict in ("remove", "replace") else "keep"
                await conn.execute(
                    """
                    INSERT INTO document_block_reviews
                        (document_id, block_index, verdict, replacement_text, reason,
                         override_text_level, block, blocks_hash, reviewed_by, reviewed_at)
                    VALUES ($1, $2, $3, $4, $5, $6, $7::jsonb, $8, $9, now())
                    ON CONFLICT (document_id, block_index) DO UPDATE SET
                        verdict             = EXCLUDED.verdict,
                        replacement_text    = EXCLUDED.replacement_text,
                        reason              = EXCLUDED.reason,
                        override_text_level = EXCLUDED.override_text_level,
                        block               = EXCLUDED.block,
                        blocks_hash         = EXCLUDED.blocks_hash,
                        reviewed_by         = EXCLUDED.reviewed_by,
                        reviewed_at         = now()
                    """,
                    document_id, item.block_index, verdict, item.replacement_text, item.reason,
                    item.override_text_level, json.dumps(blocks[item.block_index], ensure_ascii=False),
                    payload.blocks_hash, UUID(user["sub"]),
                )
                updated += 1
            signoff_voided = await _void_signoff(conn, document_id)
    return {
        "document_id": str(document_id),
        "blocks_hash": payload.blocks_hash,
        "updated": updated,
        "deleted": deleted,
        "signoff_voided": signoff_voided,
    }


@router.post("/{document_id}/signoff")
async def signoff(
    document_id: UUID,
    payload: SignoffPayload,
    background_tasks: BackgroundTasks,
    user: dict = Depends(require_admin),
):
    """Admin xác nhận ĐÃ DUYỆT XONG bản blocks có hash này — cổng chặn cho bước chunk+embed, giờ tự
    kích hoạt NGAY qua app/chunk_embed_trigger.py (không cần gõ tay scripts/chunk_documents.py rồi
    scripts/embed_chunks.py nữa).

    Mỗi lần ký (lần đầu hay ký lại sau khi sửa) đều xếp chunk + embed lại: ghi chữ ký và
    `request_rechunk` trong CÙNG transaction, để không có lúc chữ ký đã mới mà hàng chunk chưa biết.

    Từ Đợt 12 còn kéo theo lượt CHỐT VĂN BẢN HIỆU LỰC + SO TRÙNG LẠI (app/effective_text.py). Đây là
    mắt xích cuối cùng của vòng bù trừ mà nghiệp vụ trông đợi: đề chụp xấu thoát lưới nên bị coi là đề
    mới, admin vào dọn OCR, và chính cú ký này là lúc so lại trên bản đã dọn để lộ ra bản trùng. Trước
    đợt này không có lời gọi nào ở đây, nên vòng đó chưa từng khép."""
    pool = get_pool()
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                """
                UPDATE document_content
                SET reviewed_at = now(), reviewed_by = $2, reviewed_blocks_hash = $3
                WHERE document_id = $1 AND md5(blocks::text) = $3
                RETURNING reviewed_at
                """,
                document_id, UUID(user["sub"]), payload.blocks_hash,
            )
            if row is None:
                exists = await conn.fetchval(
                    "SELECT 1 FROM document_content WHERE document_id = $1", document_id
                )
                if not exists:
                    raise HTTPException(status_code=404, detail="Tài liệu chưa có kết quả OCR toàn văn")
                raise HTTPException(status_code=409, detail="blocks đã thay đổi (tài liệu vừa re-OCR) — tải lại trang duyệt")
            await chunk_embed_trigger.request_rechunk(conn, document_id)
    background_tasks.add_task(chunk_embed_trigger.trigger_process_safe, document_id)
    background_tasks.add_task(effective_text.refresh_and_rematch_safe, document_id)
    return {"document_id": str(document_id), "reviewed_at": row["reviewed_at"].isoformat()}


@router.delete("/{document_id}/signoff")
async def remove_signoff(document_id: UUID):
    """Bỏ sign-off (mở lại trạng thái chưa-duyệt-xong cho document)."""
    pool = get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            UPDATE document_content
            SET reviewed_at = NULL, reviewed_by = NULL, reviewed_blocks_hash = NULL
            WHERE document_id = $1
            RETURNING document_id
            """,
            document_id,
        )
    if row is None:
        raise HTTPException(status_code=404, detail="Tài liệu chưa có kết quả OCR toàn văn")
    return {"document_id": str(document_id), "signoff": None}


# ─────────────────────── ranh giới BÀI (segmentation, 033) ───────────────────────

@router.put("/{document_id}/bai")
async def put_bai(document_id: UUID, payload: BaiPayload, user: dict = Depends(require_admin)):
    """
    Ghi ĐÈ TOÀN BỘ tập ranh giới bài của tài liệu (bulk replace — 1 write path duy nhất). Mỗi ranh
    giới neo vào ĐÚNG MỘT block gốc (block_index) hoặc block chèn (insert_id). Mang blocks_hash để tự
    stale khi re-OCR. 409 nếu blocks_hash lệch (doc vừa re-OCR) → client reload.

    dropped=true → cụm này KHÔNG thành chunk RAG (034). KHÔNG validate "phải còn ít nhất 1 bài": bỏ
    hết cũng là quyết định hợp lệ của admin (đề chỉ có ảnh chẳng hạn), chunker sẽ báo 0 chunk ở log.
    Đang có chữ ký thì huỷ trong cùng transaction (`signoff_voided`, xem docstring đầu module).
    """
    for b in payload.boundaries:
        if (b.block_index is None) == (b.insert_id is None):
            raise HTTPException(status_code=422, detail="mỗi ranh giới phải neo đúng 1 (block_index HOẶC insert_id)")
        if b.source not in ("auto", "manual"):
            raise HTTPException(status_code=422, detail=f"source không hợp lệ: {b.source}")

    pool = get_pool()
    async with pool.acquire() as conn:
        async with conn.transaction():
            # FOR UPDATE: tuần tự với re-OCR (save_content) — chốt blocks_hash trước khi ghi.
            row = await conn.fetchrow(
                "SELECT blocks, md5(blocks::text) AS h FROM document_content WHERE document_id = $1 FOR UPDATE",
                document_id,
            )
            if row is None:
                raise HTTPException(status_code=404, detail="Tài liệu chưa có kết quả OCR toàn văn")
            if row["h"] != payload.blocks_hash:
                raise HTTPException(status_code=409, detail="blocks đã thay đổi (tài liệu vừa re-OCR) — tải lại trang duyệt")
            n = len(json.loads(row["blocks"]))
            # insert hợp lệ = block chèn của doc gắn ĐÚNG bản blocks hiện hành (non-stale).
            ins_rows = await conn.fetch(
                "SELECT id FROM document_block_inserts WHERE document_id = $1 AND blocks_hash = $2",
                document_id, payload.blocks_hash,
            )
            valid_ins = {r["id"] for r in ins_rows}
            for b in payload.boundaries:
                if b.block_index is not None and not (0 <= b.block_index < n):
                    raise HTTPException(status_code=422, detail=f"block_index {b.block_index} ngoài phạm vi (0..{n - 1})")
                if b.insert_id is not None and b.insert_id not in valid_ins:
                    raise HTTPException(status_code=422, detail=f"insert_id {b.insert_id} không thuộc tài liệu / đã stale")

            await conn.execute("DELETE FROM document_bai_boundaries WHERE document_id = $1", document_id)
            for b in payload.boundaries:
                await conn.execute(
                    """
                    INSERT INTO document_bai_boundaries
                        (document_id, block_index, insert_id, label, section, source, dropped,
                         continuation, blocks_hash, created_by)
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
                    """,
                    document_id, b.block_index, b.insert_id, b.label, b.section, b.source, b.dropped,
                    b.continuation, payload.blocks_hash, UUID(user["sub"]),
                )
            signoff_voided = await _void_signoff(conn, document_id)
    return {
        "document_id": str(document_id),
        "blocks_hash": payload.blocks_hash,
        "count": len(payload.boundaries),
        "signoff_voided": signoff_voided,
    }


# ─────────────────────── block chèn thủ công (MinerU sót) ───────────────────────

@router.post("/{document_id}/inserts", status_code=201)
async def create_insert(document_id: UUID, payload: InsertCreate, user: dict = Depends(require_admin)):
    """
    Thêm 1 block nội dung thủ công (MinerU sót vùng). Chèn NGAY SAU block gốc after_block_index
    (-1 = đầu tài liệu). Không đụng document_content.blocks — lưu bảng riêng, mang blocks_hash để
    tự stale khi re-OCR. 409 nếu blocks_hash lệch (doc vừa re-OCR) → client reload.
    Đang có chữ ký thì huỷ trong cùng transaction (`signoff_voided`, xem docstring đầu module).
    """
    if not payload.text.strip():
        raise HTTPException(status_code=422, detail="text không được rỗng")
    if payload.text_level is not None and payload.text_level not in (1, 2):
        raise HTTPException(status_code=422, detail=f"text_level không hợp lệ: {payload.text_level}")

    pool = get_pool()
    async with pool.acquire() as conn:
        async with conn.transaction():
            # FOR UPDATE: tuần tự với re-OCR (save_content) — chốt blocks_hash trước khi ghi.
            row = await conn.fetchrow(
                "SELECT blocks, md5(blocks::text) AS h FROM document_content WHERE document_id = $1 FOR UPDATE",
                document_id,
            )
            if row is None:
                raise HTTPException(status_code=404, detail="Tài liệu chưa có kết quả OCR toàn văn")
            if row["h"] != payload.blocks_hash:
                raise HTTPException(status_code=409, detail="blocks đã thay đổi (tài liệu vừa re-OCR) — tải lại trang duyệt")
            blocks = json.loads(row["blocks"])
            if not -1 <= payload.after_block_index < len(blocks):
                raise HTTPException(status_code=422, detail=f"after_block_index ngoài phạm vi (-1..{len(blocks) - 1})")
            rec = await conn.fetchrow(
                """
                INSERT INTO document_block_inserts
                    (document_id, after_block_index, text, text_level, blocks_hash, created_by)
                VALUES ($1, $2, $3, $4, $5, $6)
                RETURNING id, after_block_index, text, text_level, created_at
                """,
                document_id, payload.after_block_index, payload.text, payload.text_level,
                payload.blocks_hash, UUID(user["sub"]),
            )
            signoff_voided = await _void_signoff(conn, document_id)
    return {
        "id": str(rec["id"]),
        "after_block_index": rec["after_block_index"],
        "text": rec["text"],
        "text_level": rec["text_level"],
        "created_at": rec["created_at"].isoformat(),
        "stale": False,
        "signoff_voided": signoff_voided,
    }


@router.patch("/{document_id}/inserts/{insert_id}")
async def update_insert(document_id: UUID, insert_id: UUID, payload: InsertUpdate):
    """Sửa nội dung/loại 1 block chèn. text=null → giữ nguyên; text_level luôn được ghi đè.
    Đang có chữ ký thì huỷ trong cùng transaction (`signoff_voided`, xem docstring đầu module)."""
    if payload.text is not None and not payload.text.strip():
        raise HTTPException(status_code=422, detail="text không được rỗng")
    if payload.text_level is not None and payload.text_level not in (1, 2):
        raise HTTPException(status_code=422, detail=f"text_level không hợp lệ: {payload.text_level}")
    pool = get_pool()
    async with pool.acquire() as conn:
        async with conn.transaction():
            rec = await conn.fetchrow(
                """
                UPDATE document_block_inserts
                SET text = COALESCE($3, text), text_level = $4
                WHERE id = $2 AND document_id = $1
                RETURNING id, after_block_index, text, text_level, created_at
                """,
                document_id, insert_id, payload.text, payload.text_level,
            )
            if rec is None:
                raise HTTPException(status_code=404, detail="Không tìm thấy block chèn")
            signoff_voided = await _void_signoff(conn, document_id)
    return {
        "id": str(rec["id"]),
        "after_block_index": rec["after_block_index"],
        "text": rec["text"],
        "text_level": rec["text_level"],
        "created_at": rec["created_at"].isoformat(),
        "stale": False,
        "signoff_voided": signoff_voided,
    }


@router.delete("/{document_id}/inserts/{insert_id}")
async def delete_insert(document_id: UUID, insert_id: UUID):
    """Xoá 1 block chèn thủ công.
    Đang có chữ ký thì huỷ trong cùng transaction (`signoff_voided`, xem docstring đầu module)."""
    pool = get_pool()
    async with pool.acquire() as conn:
        async with conn.transaction():
            rec = await conn.fetchrow(
                "DELETE FROM document_block_inserts WHERE id = $2 AND document_id = $1 RETURNING id",
                document_id, insert_id,
            )
            if rec is None:
                raise HTTPException(status_code=404, detail="Không tìm thấy block chèn")
            signoff_voided = await _void_signoff(conn, document_id)
    return {"deleted": True, "signoff_voided": signoff_voided}
