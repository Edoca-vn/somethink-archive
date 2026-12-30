"""
Trang demo OCR công khai (/demo/ocr, xem routes/demo.py): ai cũng upload được 1 ảnh chụp tài liệu hoặc
1 file PDF (chỉ nhận dạng trang 1) để xem kết quả OCR. Ảnh demo KHÔNG phải tài liệu:
  - không ghi DB, không ghi đĩa (ảnh + ZIP kết quả chỉ nằm trong RAM rồi bỏ),
  - không tính thưởng, không lên feed, không đụng hàng đợi content_ocr_status.

Engine tạm thời là MinerU (cùng token/quota với OCR tài liệu thật) cho tới khi model PaddleOCR
fine-tune (nhánh vi-ocr) xong — đổi engine chỉ cần thay `run_engine`, frontend không đổi gì.

Lượt chạy nằm trong RAM của tiến trình (uvicorn 1 worker, giống app/ratelimit.py): restart là mất,
chấp nhận được vì trang chỉ hỏi lại kết quả trong vài phút.
"""
import asyncio
import io
import logging
import time
import uuid
from typing import Any, Optional

from PIL import Image, ImageOps

from ocr.client.models import ParsedDoc
from ocr.pipeline import ocr_image_bytes

from . import config, pdf_render
from .blocks import block_text
from .ocr_trigger import make_mineru_client

logger = logging.getLogger("app.demo_ocr")

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_PIXELS = 40_000_000  # ~40MP: ảnh điện thoại 200MP thì chặn, chống "bom nén" giải ra hàng GB RAM
MAX_EDGE = 2400          # thu cạnh dài về mức này trước khi gửi — thừa cho chữ, nhẹ cho MinerU
JPEG_QUALITY = 90

ENGINE_TIMEOUT_S = 240   # MinerU cho tài liệu thật chờ 900s; người xem trang demo không đợi lâu vậy
MAX_CONCURRENT = 2       # tối đa 2 ảnh demo gọi MinerU cùng lúc — phần quota còn lại dành cho OCR thật
JOB_TTL_S = 30 * 60      # kết quả giữ 30 phút rồi dọn


class UnsupportedImage(ValueError):
    """Không phải JPEG/PNG/WEBP/PDF → route trả 415."""


class BadImage(ValueError):
    """Đúng loại nhưng không đọc được, hoặc quá MAX_PIXELS → route trả 422."""


def normalize_image(data: bytes) -> tuple[bytes, int, int]:
    """
    Ảnh upload → (JPEG, rộng, cao) ĐÚNG như trình duyệt đang hiển thị.

    Ảnh điện thoại thường lưu điểm ảnh nằm ngang và để cờ EXIF Orientation cho trình duyệt tự xoay.
    bbox của MinerU chuẩn hoá 0–1000 theo từng trục của ảnh NÓ NHẬN, nên phải xoay ảnh thật theo EXIF
    trước khi gửi, không thì khung vẽ lên ảnh trình duyệt bị lệch trục.
    """
    try:
        im = Image.open(io.BytesIO(data))
    except Image.DecompressionBombError as e:
        raise BadImage("Ảnh quá lớn") from e
    except Exception as e:
        # Pillow không nhận ra định dạng nào: file hỏng hoặc không phải ảnh. Loại ảnh lạ mà Pillow
        # vẫn đọc được (GIF, BMP…) thì rơi xuống nhánh UnsupportedImage bên dưới.
        raise BadImage("Không đọc được ảnh") from e

    with im:
        if im.format not in ALLOWED_FORMATS:
            raise UnsupportedImage(f"Định dạng {im.format} không hỗ trợ")
        # im.size đọc từ header, chưa giải nén — chặn ở đây là chặn trước khi tốn RAM.
        if im.size[0] * im.size[1] > MAX_PIXELS:
            raise BadImage(f"Ảnh {im.size[0]}x{im.size[1]} vượt {MAX_PIXELS} điểm ảnh")
        try:
            out = ImageOps.exif_transpose(im).convert("RGB")
        except Exception as e:
            raise BadImage("Không đọc được ảnh") from e

    w, h = out.size
    if max(w, h) > MAX_EDGE:
        scale = MAX_EDGE / max(w, h)
        out = out.resize((round(w * scale), round(h * scale)), Image.LANCZOS)
    return _to_jpeg(out), out.size[0], out.size[1]


def normalize_pdf(data: bytes) -> tuple[bytes, int, int, int]:
    """
    PDF upload → (JPEG trang 1, rộng, cao, số trang).

    Gửi MinerU ẢNH của trang 1 chứ không gửi PDF: PDF nhiều trang thì MinerU tính quota cả file, và
    engine PaddleOCR sau này cũng chỉ nhận ảnh. Trình duyệt không tự vẽ được PDF lên thẻ <img>, nên
    trang hiển thị lại chính ảnh này (GET /api/demo/ocr/{job_id}/image) — khung bbox khớp chắc chắn.
    """
    try:
        img, pages = pdf_render.render_first_page(data, MAX_EDGE)
    except Exception as e:
        # PdfiumError (hỏng, có mật khẩu) hoặc ValueError (0 trang, trang kích thước 0).
        raise BadImage(f"Không đọc được PDF: {e}") from e
    return _to_jpeg(img), img.size[0], img.size[1], pages


def normalize_upload(data: bytes) -> tuple[bytes, int, int, Optional[int]]:
    """File upload → (JPEG, rộng, cao, số trang PDF hoặc None nếu là ảnh). Nhận loại theo nội dung,
    không tin tên file hay MIME trình duyệt gửi."""
    # Chữ ký %PDF- ở byte 0 — cùng luật dò MIME của trình duyệt. pdfium dễ tính hơn (tìm trong 1024
    # byte đầu), nhưng PDF có rác trước header thì hiếm, và chúng rơi về nhánh ảnh → 422, không sai lặng.
    if data.startswith(b"%PDF-"):
        return normalize_pdf(data)
    jpeg, w, h = normalize_image(data)
    return jpeg, w, h, None


def _to_jpeg(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=JPEG_QUALITY)
    return buf.getvalue()


def to_demo_result(parsed: ParsedDoc, *, engine: str, model: str, width: int, height: int) -> dict[str, Any]:
    """
    ParsedDoc → dạng trả cho trang demo. Chỉ lấy trang đầu (demo nhận 1 ảnh).
    text đi qua block_text: bảng HTML của MinerU đã thành chữ phẳng ở đây, nên KHÔNG có HTML nào tới
    trình duyệt. scripts/build_demo_samples.py dùng chính hàm này cho 3 ảnh mẫu tính sẵn.
    """
    blocks = []
    for b in parsed.blocks:
        if b.page_idx != 0:
            continue
        blocks.append({
            "type": b.type,
            "text": block_text(b.model_dump()),
            "bbox": b.bbox,
            "level": b.text_level,
        })
    return {
        "engine": engine,
        "model": model,
        "image": {"width": width, "height": height},
        "blocks": blocks,
    }


async def run_engine(jpeg: bytes, width: int, height: int) -> dict[str, Any]:
    """Engine OCR của trang demo. Hiện là MinerU; đổi sang PaddleOCR thì chỉ sửa hàm này."""
    client = make_mineru_client(poll_timeout=ENGINE_TIMEOUT_S)
    fr, parsed = await ocr_image_bytes("demo.jpg", jpeg, client)
    if parsed is None:
        raise RuntimeError(f"MinerU không trả kết quả (state={fr.state} {fr.err_msg})")
    return to_demo_result(parsed, engine="mineru", model=config.MINERU_MODEL_VERSION, width=width, height=height)


# ── Kho lượt chạy ────────────────────────────────────────────────────────────
# job_id -> {state, created, started, finished, result, error, task, image}
# state: queued (chờ Semaphore) → running → done | failed
# image: JPEG đã gửi engine, giữ tới khi lượt hết hạn để trang hiển thị trang 1 của PDF (get_image).
_jobs: dict[str, dict[str, Any]] = {}
_semaphore: Optional[asyncio.Semaphore] = None


def _get_semaphore() -> asyncio.Semaphore:
    # Tạo lười trong event loop đang chạy — tạo lúc import thì dính loop khác khi chạy test.
    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(MAX_CONCURRENT)
    return _semaphore


def _sweep(now: float) -> None:
    for k in [k for k, j in _jobs.items() if now - j["created"] > JOB_TTL_S]:
        _jobs.pop(k, None)


async def _run(job_id: str, jpeg: bytes, width: int, height: int) -> None:
    job = _jobs[job_id]
    try:
        async with _get_semaphore():
            job["state"] = "running"
            job["started"] = time.monotonic()
            job["result"] = await run_engine(jpeg, width, height)
            job["state"] = "done"
    except Exception as e:
        logger.exception("demo_ocr job=%s: lỗi", job_id)
        job["state"] = "failed"
        job["error"] = type(e).__name__
    finally:
        job["finished"] = time.monotonic()
        job["task"] = None


def submit(jpeg: bytes, width: int, height: int) -> str:
    """Tạo lượt chạy nền, trả job_id ngay. Gọi trong event loop (route async)."""
    now = time.monotonic()
    _sweep(now)
    job_id = uuid.uuid4().hex
    _jobs[job_id] = {
        "state": "queued", "created": now, "started": None, "finished": None,
        "result": None, "error": None, "task": None, "image": jpeg,
    }
    # Giữ tham chiếu task trong dict: event loop chỉ giữ weakref, task mồ côi có thể bị GC giữa chừng.
    _jobs[job_id]["task"] = asyncio.create_task(_run(job_id, jpeg, width, height))
    return job_id


def get(job_id: str) -> Optional[dict[str, Any]]:
    """Trạng thái công khai của lượt chạy, None nếu không có hoặc đã hết hạn."""
    now = time.monotonic()
    _sweep(now)
    job = _jobs.get(job_id)
    if job is None:
        return None
    end = job["finished"] or now
    elapsed_ms = int((end - job["started"]) * 1000) if job["started"] else 0
    return {
        "state": job["state"],
        "elapsed_ms": elapsed_ms,
        "result": job["result"],
        "error": job["error"],
    }


def get_image(job_id: str) -> Optional[bytes]:
    """JPEG của lượt chạy (đúng ảnh engine nhận), None nếu không có hoặc đã hết hạn."""
    _sweep(time.monotonic())
    job = _jobs.get(job_id)
    return job["image"] if job else None
