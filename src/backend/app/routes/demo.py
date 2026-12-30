"""
API công khai (KHÔNG đăng nhập) cho trang demo OCR /demo/ocr — xem app/demo_ocr.py.

OCR mất vài chục giây tới vài phút, quá mốc 100s Cloudflare cắt request, nên chạy bất đồng bộ:
POST nhận ảnh trả job_id ngay (202), trang hỏi lại bằng GET mỗi 2 giây.
PDF chỉ nhận dạng trang 1 (1 lượt như 1 ảnh); trình duyệt không vẽ được PDF lên <img>, nên trang lấy
ảnh trang 1 đã render qua GET /ocr/{job_id}/image.

Giới hạn (bảo vệ quota MinerU dùng chung với OCR tài liệu thật):
  - 10 MB mỗi file (413), chỉ JPEG/PNG/WEBP/PDF (415), file hỏng, PDF có mật khẩu hoặc ảnh quá 40MP (422);
  - 5 lượt/IP/giờ và 50 lượt/ngày toàn hệ (429) — CHỈ lượt có file hợp lệ mới bị tính;
  - trần thô 30 lần gửi/IP/giờ tính cả lượt hỏng, để gửi rác liên tục cũng không đốt CPU giải ảnh mãi.
`detail` tiếng Việt chỉ để ghi log; trang tự dịch mã HTTP sang câu thông báo hai thứ tiếng.
"""
import asyncio

from fastapi import APIRouter, File, HTTPException, Request, Response, UploadFile

from .. import demo_ocr
from ..ratelimit import enforce

router = APIRouter(prefix="/demo")

MAX_BYTES = 10 * 1024 * 1024
PER_IP_PER_HOUR = 5
GLOBAL_PER_DAY = 50
ATTEMPTS_PER_IP_PER_HOUR = 30


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post("/ocr", status_code=202)
async def submit_ocr(request: Request, file: UploadFile = File(...)):
    ip = _client_ip(request)
    enforce(f"demo-ocr-try:{ip}", ATTEMPTS_PER_IP_PER_HOUR, 3600)

    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "File vượt 10 MB")

    try:
        jpeg, width, height, pdf_pages = await asyncio.to_thread(demo_ocr.normalize_upload, data)
    except demo_ocr.UnsupportedImage as e:
        raise HTTPException(415, str(e))
    except demo_ocr.BadImage as e:
        raise HTTPException(422, str(e))

    enforce(f"demo-ocr:{ip}", PER_IP_PER_HOUR, 3600)
    enforce("demo-ocr:global", GLOBAL_PER_DAY, 86400)

    job_id = demo_ocr.submit(jpeg, width, height)
    return {"job_id": job_id, "pdf_pages": pdf_pages}


@router.get("/ocr/{job_id}")
async def get_ocr(job_id: str):
    job = demo_ocr.get(job_id)
    if job is None:
        raise HTTPException(404, "Không có lượt chạy này hoặc đã hết hạn")
    return job


@router.get("/ocr/{job_id}/image")
async def get_ocr_image(job_id: str):
    image = demo_ocr.get_image(job_id)
    if image is None:
        raise HTTPException(404, "Không có lượt chạy này hoặc đã hết hạn")
    # private: ảnh của khách, proxy/CDN không được giữ; 30 phút khớp JOB_TTL_S.
    return Response(image, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=1800"})
