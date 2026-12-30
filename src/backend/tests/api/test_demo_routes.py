"""
API công khai của trang demo OCR (routes/demo.py). Engine thay bằng hàm giả — test KHÔNG bao giờ gọi
MinerU thật (compose test để MINERU_API_TOKEN rỗng, lỡ gọi là hỏng ngay).

Ngoài mã HTTP, test chốt một bất biến: ảnh demo không để lại dấu vết — không thêm file vào uploads,
không thêm dòng nào vào documents.
"""

import asyncio
import io

import pytest
from PIL import Image

from app import config, demo_ocr

FAKE_RESULT = {
    "engine": "fake",
    "model": "test",
    "image": {"width": 64, "height": 48},
    "blocks": [{"type": "text", "text": "xin chào", "bbox": [0, 0, 500, 100], "level": None}],
}


@pytest.fixture(autouse=True)
async def _reset_state():
    """Rate limit + kho lượt chạy + Semaphore đều sống trong RAM của module — reset mỗi test.
    Semaphore phải tạo lại vì mỗi test có event loop riêng, dùng lại cái cũ là 'bound to a different
    event loop'."""
    from app.ratelimit import _buckets

    _buckets.clear()
    demo_ocr._jobs.clear()
    demo_ocr._semaphore = None
    yield
    pending = [j["task"] for j in demo_ocr._jobs.values() if j["task"] is not None]
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)
    _buckets.clear()
    demo_ocr._jobs.clear()
    demo_ocr._semaphore = None


@pytest.fixture
def fake_engine(monkeypatch):
    calls = []

    async def engine(jpeg, width, height):
        calls.append((width, height))
        return FAKE_RESULT

    monkeypatch.setattr(demo_ocr, "run_engine", engine)
    return calls


def _png(w: int = 64, h: int = 48, fmt: str = "PNG") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (255, 255, 255)).save(buf, format=fmt)
    return buf.getvalue()


def _post(client, data: bytes, name: str = "anh.png", mime: str = "image/png"):
    return client.post("/api/demo/ocr", files={"file": (name, data, mime)})


async def _wait_finished(client, job_id: str) -> dict:
    for _ in range(100):
        r = await client.get(f"/api/demo/ocr/{job_id}")
        assert r.status_code == 200
        body = r.json()
        if body["state"] in ("done", "failed"):
            return body
        await asyncio.sleep(0.01)
    raise AssertionError("lượt chạy không kết thúc")


async def test_gui_anh_hop_le_tra_202_roi_hoi_lai_duoc_ket_qua(client, fake_engine):
    r = await _post(client, _png())

    assert r.status_code == 202
    assert r.json()["pdf_pages"] is None
    body = await _wait_finished(client, r.json()["job_id"])
    assert body["state"] == "done"
    assert body["result"] == FAKE_RESULT
    assert body["error"] is None
    assert fake_engine == [(64, 48)]


async def test_gui_pdf_chi_nhan_dang_trang_1_va_tra_lai_anh_trang_do(client, fake_engine):
    pages = [Image.new("RGB", size, (255, 255, 255)) for size in [(300, 400), (400, 300), (300, 400)]]
    buf = io.BytesIO()
    pages[0].save(buf, format="PDF", save_all=True, append_images=pages[1:], resolution=72)

    r = await _post(client, buf.getvalue(), name="de-thi.pdf", mime="application/pdf")

    assert r.status_code == 202
    assert r.json()["pdf_pages"] == 3
    job_id = r.json()["job_id"]
    await _wait_finished(client, job_id)
    assert fake_engine == [(1800, 2400)]  # đúng 1 lượt engine, trang 1 khổ đứng, cạnh dài MAX_EDGE

    img = await client.get(f"/api/demo/ocr/{job_id}/image")
    assert img.status_code == 200
    assert img.headers["content-type"] == "image/jpeg"
    assert img.headers["cache-control"].startswith("private")
    with Image.open(io.BytesIO(img.content)) as shown:
        assert shown.size == (1800, 2400)  # trang hiển thị đúng ảnh engine nhận ⇒ khung bbox khớp


async def test_pdf_hong_tra_422(client, fake_engine):
    r = await _post(client, b"%PDF-1.7 hong", name="a.pdf", mime="application/pdf")

    assert r.status_code == 422
    assert fake_engine == []


async def test_anh_qua_10mb_tra_413(client, fake_engine):
    r = await _post(client, b"\0" * (10 * 1024 * 1024 + 1))

    assert r.status_code == 413
    assert fake_engine == []


async def test_gif_tra_415(client, fake_engine):
    r = await _post(client, _png(fmt="GIF"), name="a.gif", mime="image/gif")

    assert r.status_code == 415
    assert fake_engine == []


async def test_file_hong_tra_422(client, fake_engine):
    r = await _post(client, b"khong phai anh", name="a.jpg", mime="image/jpeg")

    assert r.status_code == 422


async def test_luot_thu_6_cung_ip_trong_gio_tra_429(client, fake_engine):
    for _ in range(5):
        assert (await _post(client, _png())).status_code == 202

    r = await _post(client, _png())

    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0


async def test_luot_hong_khong_tinh_vao_han_muc(client, fake_engine):
    for _ in range(5):
        assert (await _post(client, _png(fmt="GIF"), name="a.gif", mime="image/gif")).status_code == 415

    assert (await _post(client, _png())).status_code == 202


async def test_han_muc_toan_he_theo_ngay(client, fake_engine, monkeypatch):
    from app.routes import demo

    monkeypatch.setattr(demo, "GLOBAL_PER_DAY", 2)
    assert (await _post(client, _png())).status_code == 202
    assert (await _post(client, _png())).status_code == 202

    assert (await _post(client, _png())).status_code == 429


async def test_ma_la_tra_404(client):
    r = await client.get("/api/demo/ocr/khong-ton-tai")

    assert r.status_code == 404
    assert (await client.get("/api/demo/ocr/khong-ton-tai/image")).status_code == 404


async def test_engine_loi_thi_luot_chay_failed(client, monkeypatch):
    async def broken(jpeg, width, height):
        raise RuntimeError("MinerU sập")

    monkeypatch.setattr(demo_ocr, "run_engine", broken)

    r = await _post(client, _png())

    body = await _wait_finished(client, r.json()["job_id"])
    assert body["state"] == "failed"
    assert body["result"] is None
    assert body["error"] == "RuntimeError"  # chỉ tên lỗi, không lộ chi tiết nội bộ


async def test_luot_het_han_thi_404(client, fake_engine, monkeypatch):
    r = await _post(client, _png())
    job_id = r.json()["job_id"]
    await _wait_finished(client, job_id)

    monkeypatch.setattr(demo_ocr, "JOB_TTL_S", -1)

    assert (await client.get(f"/api/demo/ocr/{job_id}")).status_code == 404


async def test_anh_demo_khong_de_lai_dau_vet(client, conn, fake_engine):
    files_before = sorted(p.name for p in config.UPLOADS_DIR.iterdir())
    docs_before = await conn.fetchval("SELECT count(*) FROM documents")

    r = await _post(client, _png())
    await _wait_finished(client, r.json()["job_id"])

    assert sorted(p.name for p in config.UPLOADS_DIR.iterdir()) == files_before
    assert await conn.fetchval("SELECT count(*) FROM documents") == docs_before
