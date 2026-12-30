"""
2 vòng lặp nền chạy cùng vòng đời backend (xem app/main.py::lifespan):

  run_backstop_loop()    — mỗi ~45 phút, nhặt lại 'exam' còn 'pending'/'failed'. Lưới an toàn cho
                            trigger tức thời lúc upload (routes/documents.py): bắt các ca task nền
                            chết giữa chừng / backend restart trước khi kịp claim.
  run_daily_batch_loop() — mỗi ngày 23:00 giờ VN, nhặt 'book'/'slides'. Loại này KHÔNG trigger tức
                            thời lúc upload (cố ý — dồn vào cuối ngày để không giành slot ưu tiên cao
                            của MinerU với đề thi trong giờ cao điểm).

Cả 2 đều gọi app.ocr_trigger.claim_and_run() — không tự gọi MinerU trực tiếp ở đây.
"""
import asyncio
import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from ocr.store import fetch_pending

from . import ocr_trigger
from .db import get_pool

logger = logging.getLogger("app.ocr.scheduler")

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
BATCH_HOUR = 23          # giờ VN chạy quét batch book/slides mỗi ngày
BACKSTOP_INTERVAL_SECONDS = 45 * 60  # quét dọn-sót cho exam


def seconds_until_next_batch(now: "datetime | None" = None, hour: int = BATCH_HOUR) -> float:
    """Số giây từ `now` (mặc định giờ hiện tại) tới lần chạy batch kế tiếp lúc `hour`:00 giờ VN.
    Hàm thuần — test được bằng cách truyền `now` tường minh, không cần chờ thời gian thật."""
    now = now or datetime.now(VN_TZ)
    target = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


async def sweep_pending(doc_types: list[str]) -> None:
    """Nhặt tài liệu đang chờ OCR (pending, không lấy failed — quét nền không tự ý retry lỗi, để
    admin chủ động bấm 'Chạy OCR ngay') theo đúng doc_types, gọi claim_and_run tuần tự từng cái."""
    pool = get_pool()
    async with pool.acquire() as conn:
        rows = await fetch_pending(conn, doc_types=doc_types)
    if not rows:
        return
    logger.info("ocr.sweep_pending doc_types=%s: %d tài liệu", doc_types, len(rows))
    for row in rows:
        await ocr_trigger.claim_and_run(row["id"])


async def run_backstop_loop() -> None:
    while True:
        await asyncio.sleep(BACKSTOP_INTERVAL_SECONDS)
        try:
            await sweep_pending(["exam"])
        except Exception:
            logger.exception("ocr.run_backstop_loop: lỗi 1 vòng quét (tiếp tục vòng sau)")


async def run_daily_batch_loop() -> None:
    while True:
        await asyncio.sleep(seconds_until_next_batch())
        try:
            await sweep_pending(["book", "slides"])
        except Exception:
            logger.exception("ocr.run_daily_batch_loop: lỗi 1 vòng quét (tiếp tục vòng sau)")


def start() -> list[asyncio.Task]:
    return [
        asyncio.create_task(run_backstop_loop(), name="ocr-backstop-loop"),
        asyncio.create_task(run_daily_batch_loop(), name="ocr-daily-batch-loop"),
    ]


async def stop(tasks: list[asyncio.Task]) -> None:
    """Huỷ + CHỜ các task nền dừng hẳn — thiếu bước chờ này, event loop tắt trong lúc task còn dở
    dang (dù đang ngủ chờ vòng quét kế) có thể phát cảnh báo/lỗi 'Task was destroyed but it is pending'."""
    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
