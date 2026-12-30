"""
Kích hoạt OCR toàn văn (MinerU) NGAY TRONG tiến trình backend — thay cho việc gõ tay
`python -m ocr.run --queue` trên host. `claim_and_run()` là điểm gọi MinerU DUY NHẤT cho mọi đường:
upload tức thời (routes/documents.py), 2 vòng quét nền (app/ocr_scheduler.py), và nút "Chạy OCR ngay"
(routes/ocr.py::enqueue_ocr) — nhờ vậy race giữa các đường gọi chỉ cần chặn đúng 1 chỗ.

Package `ocr/` (đã chuyển từ src/ocr vào src/backend/ocr, xem migration lịch sử trong git log) giữ
nguyên ranh giới độc lập của nó: module này chỉ gọi `ocr.pipeline.ocr_paths()` + `ocr.store.*`, không
đụng thẳng vào `ocr.client.mineru_api` — đổi provider OCR sau này chỉ cần sửa trong `ocr/`.
"""
import logging
from uuid import UUID

from ocr.client.mineru_api import MineruClient
from ocr.pipeline import ocr_paths
from ocr import store as ocr_store

from . import config, dedup, school_check
from .db import get_pool

logger = logging.getLogger("app.ocr")

# Quota ưu tiên cao của MinerU (miễn phí) — vượt vẫn OCR bình thường, chỉ rơi xuống hàng đợi ưu tiên
# thấp (chậm hơn). Đây là ngưỡng CẢNH BÁO để quan sát log, KHÔNG phải trần chặn.
PAGE_WARN_THRESHOLD = 1000


def make_mineru_client(poll_timeout: float | None = None) -> MineruClient:
    """Dựng MineruClient từ app/config.py (KHÔNG từ ocr/config.py) — app.config là nguồn chân lý
    duy nhất cho mọi biến MINERU_* khi chạy trong backend; ocr/config.py chỉ còn phục vụ CLI ad-hoc.
    poll_timeout: ghi đè MINERU_POLL_TIMEOUT — trang demo (app/demo_ocr.py) chờ ngắn hơn tài liệu thật."""
    return MineruClient(
        token=config.MINERU_API_TOKEN,
        base_url=config.MINERU_BASE_URL,
        model_version=config.MINERU_MODEL_VERSION,
        is_ocr=config.MINERU_IS_OCR,
        enable_formula=config.MINERU_ENABLE_FORMULA,
        enable_table=config.MINERU_ENABLE_TABLE,
        language=config.MINERU_LANGUAGE,
        poll_timeout=config.MINERU_POLL_TIMEOUT if poll_timeout is None else poll_timeout,
        poll_interval=config.MINERU_POLL_INTERVAL,
    )


async def _log_pages_today(conn) -> None:
    """Log tổng số trang đã OCR hôm nay (giờ VN) — chỉ quan sát mức áp sát quota ưu tiên cao của
    MinerU, KHÔNG chặn gì (xem PAGE_WARN_THRESHOLD)."""
    pages = await conn.fetchval(
        """
        SELECT coalesce(sum(page_count), 0)::bigint FROM document_content
        WHERE updated_at >= date_trunc('day', now() AT TIME ZONE 'Asia/Ho_Chi_Minh')
                            AT TIME ZONE 'Asia/Ho_Chi_Minh'
        """
    )
    if pages >= PAGE_WARN_THRESHOLD:
        logger.warning("ocr.pages_today=%d — đã vượt quota ưu tiên cao %d trang/ngày của MinerU (vẫn chạy, chỉ chậm hơn)",
                        pages, PAGE_WARN_THRESHOLD)
    else:
        logger.info("ocr.pages_today=%d", pages)


async def claim_and_run(document_id: UUID) -> None:
    """
    Nhận OCR 1 tài liệu nếu chưa ai xử lý (claim atomic pending/failed -> processing), gọi MinerU,
    ghi kết quả. Không trúng claim (tài liệu đã bị người khác/lượt khác nhận trước, hoặc không tồn
    tại/đã xoá) -> no-op, KHÔNG lỗi — đây là nhánh bình thường của race, không phải sự cố.
    """
    pool = get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            UPDATE documents SET content_ocr_status = 'processing'
            WHERE id = $1 AND content_ocr_status IN ('pending', 'failed') AND deleted_at IS NULL
            RETURNING image_path
            """,
            document_id,
        )
        if row is None:
            logger.debug("ocr.claim_and_run document_id=%s: đã có người xử lý/không hợp lệ — bỏ qua", document_id)
            return
        image_path = row["image_path"]

    full_path = config.UPLOADS_DIR / image_path
    try:
        client = make_mineru_client()
        out = await ocr_paths(
            [(str(document_id), full_path)],
            client=client,
            zip_dir=config.MINERU_ZIPS_DIR,
        )
        _fr, parsed = out[str(document_id)]
        if parsed is None:
            raise RuntimeError(f"MinerU không trả kết quả dùng được cho {document_id} (state={_fr.state} {_fr.err_msg})")

        async with pool.acquire() as conn:
            await ocr_store.save_content(conn, document_id, parsed, model_version=config.MINERU_MODEL_VERSION)
        logger.info("ocr.claim_and_run document_id=%s: done (%d trang, %d block)",
                    document_id, parsed.page_count, len(parsed.blocks))
    except Exception:
        logger.exception("ocr.claim_and_run document_id=%s: lỗi — đánh dấu failed", document_id)
        async with pool.acquire() as conn:
            await ocr_store.mark_failed(conn, document_id)
        return

    # Ngoài try/except chính: lỗi ở log quan sát KHÔNG được phép đè nhầm kết quả 'done' vừa ghi thành công.
    try:
        async with pool.acquire() as conn:
            await _log_pages_today(conn)
    except Exception:
        logger.exception("ocr.claim_and_run document_id=%s: lỗi khi log số trang/ngày (bỏ qua)", document_id)

    # Xếp vào cụm trùng lặp. Cụm HASH đã hình thành từ lúc upload (routes/documents.py); lượt này
    # thêm phép so Jaccard, nay đã có văn bản OCR để so.
    # Tách try/except riêng cùng lý do trên: lỗi ở đây KHÔNG được phép đè nhầm kết quả 'done' đã ghi.
    try:
        async with pool.acquire() as conn:
            await dedup.cluster_document(conn, document_id)
    except Exception:
        logger.exception("ocr.claim_and_run document_id=%s: lỗi khi so trùng (bỏ qua)", document_id)

    # Header trường thi (chỉ có ý nghĩa cho 'exam' — school_check.classify_school tự bỏ qua loại khác).
    # Tách try/except riêng cùng lý do trên: lỗi ở đây KHÔNG được phép đè nhầm kết quả 'done' đã ghi.
    try:
        async with pool.acquire() as conn:
            await school_check.record_school_check(conn, document_id)
    except Exception:
        logger.exception("ocr.claim_and_run document_id=%s: lỗi khi kiểm header trường (bỏ qua)", document_id)

    # 🚨 KHÔNG CÒN BƯỚC CẤP THƯỞNG Ở ĐÂY (gỡ ở Đợt 11, 09/09/2026). Trước đó đây là ĐƯỜNG TỰ CẤP THỨ
    # HAI, cho ca "admin duyệt trước, OCR xong sau": OCR chạy xong là token rời kho, sau lưng admin,
    # không ai bấm gì. Gỡ mỗi lời gọi bên routes/admin.py mà để lại chỗ này thì đúng ca đó vẫn chi
    # tiền như cũ. Token nay chỉ đi cùng một quyết định có người ký — xem
    # app/contribution_reward.py::ghi_quyet_dinh_thuong.


async def trigger_ocr_safe(document_id: UUID) -> None:
    """Wrapper an toàn cho FastAPI BackgroundTasks: KHÔNG BAO GIỜ raise ra ngoài (một lỗi ở đây không
    được phép làm hỏng response đã trả về rồi) — cùng pattern với mailer.send_verification_email_safe."""
    try:
        await claim_and_run(document_id)
    except Exception:
        logger.exception("ocr.trigger_ocr_safe document_id=%s: lỗi ngoài dự kiến (đã bị nuốt)", document_id)
