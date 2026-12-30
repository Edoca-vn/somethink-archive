"""
app/demo_ocr.py: chuẩn hoá ảnh upload của trang demo + đổi kết quả OCR sang dạng trả cho trang.

Trọng tâm là EXIF: ảnh điện thoại lưu điểm ảnh nằm ngang kèm cờ xoay, trình duyệt tự xoay khi hiển
thị. bbox MinerU chuẩn hoá theo ảnh NÓ NHẬN, nên ảnh gửi đi phải là ảnh đã xoay — sai chỗ này thì khung
vẽ lệch trục mà không có lỗi nào báo ra.
"""

import io
import json
import zipfile

import pypdfium2 as pdfium
import pytest
from PIL import Image

from app import demo_ocr
from app.demo_ocr import BadImage, UnsupportedImage, normalize_image, normalize_upload, to_demo_result
from ocr.client.models import Block, FileResult, ParsedDoc
from ocr.pipeline import ocr_image_bytes


def _image_bytes(w: int, h: int, fmt: str, **save_kw) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (200, 200, 200)).save(buf, format=fmt, **save_kw)
    return buf.getvalue()


def test_xoay_theo_exif_truoc_khi_gui():
    exif = Image.Exif()
    exif[0x0112] = 6  # Orientation: xoay 90° chiều kim đồng hồ khi hiển thị
    raw = _image_bytes(300, 200, "JPEG", exif=exif.tobytes())

    jpeg, w, h = normalize_image(raw)

    assert (w, h) == (200, 300)
    with Image.open(io.BytesIO(jpeg)) as out:
        assert out.size == (200, 300)
        assert out.format == "JPEG"
        assert out.getexif().get(0x0112) in (None, 1)  # không còn cờ xoay để ai xoay thêm lần nữa


def test_thu_canh_dai_ve_max_edge():
    raw = _image_bytes(demo_ocr.MAX_EDGE * 2, 100, "PNG")

    _jpeg, w, h = normalize_image(raw)

    assert (w, h) == (demo_ocr.MAX_EDGE, 50)


def test_anh_nho_giu_nguyen_kich_thuoc_va_nhan_webp():
    _jpeg, w, h = normalize_image(_image_bytes(640, 480, "WEBP"))

    assert (w, h) == (640, 480)


def test_gif_bi_tu_choi_415():
    with pytest.raises(UnsupportedImage):
        normalize_image(_image_bytes(10, 10, "GIF"))


def test_bytes_rac_bi_tu_choi_422():
    with pytest.raises(BadImage):
        normalize_image(b"%PDF-1.7 day khong phai anh")


def test_jpeg_cut_cut_bi_tu_choi_422():
    raw = _image_bytes(400, 400, "JPEG")

    with pytest.raises(BadImage):
        normalize_image(raw[: len(raw) // 2])


def test_qua_so_diem_anh_bi_chan_truoc_khi_giai_nen(monkeypatch):
    monkeypatch.setattr(demo_ocr, "MAX_PIXELS", 100 * 100)

    with pytest.raises(BadImage):
        normalize_image(_image_bytes(101, 100, "PNG"))


def _pdf_bytes(*pages: tuple[int, int]) -> bytes:
    """PDF nhiều trang, mỗi trang w x h điểm (Pillow lưu 72 dpi ⇒ 1 px = 1 pt)."""
    imgs = [Image.new("RGB", size, (255, 255, 255)) for size in pages]
    buf = io.BytesIO()
    imgs[0].save(buf, format="PDF", save_all=True, append_images=imgs[1:], resolution=72)
    return buf.getvalue()


def test_pdf_nhieu_trang_chi_render_trang_1_theo_canh_dai():
    # Trang 1 đứng, trang 2 ngang: ra khổ đứng nghĩa là đúng trang 1 được render.
    jpeg, w, h, pages = normalize_upload(_pdf_bytes((600, 800), (800, 600)))

    assert pages == 2
    assert (w, h) == (demo_ocr.MAX_EDGE * 3 // 4, demo_ocr.MAX_EDGE)
    with Image.open(io.BytesIO(jpeg)) as out:
        assert out.format == "JPEG"
        assert out.size == (w, h)


def test_anh_qua_normalize_upload_khong_co_so_trang():
    _jpeg, w, h, pages = normalize_upload(_image_bytes(640, 480, "PNG"))

    assert (w, h, pages) == (640, 480, None)


def test_pdf_hong_bi_tu_choi_422():
    with pytest.raises(BadImage):
        normalize_upload(b"%PDF-1.7 day khong phai pdf")


def test_pdf_khong_co_trang_nao_bi_tu_choi_422():
    buf = io.BytesIO()
    doc = pdfium.PdfDocument.new()
    doc.save(buf)
    doc.close()

    with pytest.raises(BadImage):
        normalize_upload(buf.getvalue())


def test_ket_qua_chi_lay_trang_dau_va_bang_thanh_chu_phang():
    parsed = ParsedDoc(
        markdown="",
        page_count=2,
        blocks=[
            Block(type="text", text="Câu 1. Tính tích phân", bbox=[10, 20, 500, 60], page_idx=0, text_level=1),
            Block(
                type="table", text="", bbox=[10, 100, 900, 300], page_idx=0,
                table_body="<table><tr><td>x</td><td><b>1</b></td></tr><tr><td>y</td><td>2</td></tr></table>",
            ),
            Block(type="equation", text="$$\\int_0^1 x\\,dx$$", bbox=[10, 320, 400, 380], page_idx=0),
            Block(type="text", text="trang hai", bbox=[0, 0, 10, 10], page_idx=1),
        ],
    )

    out = to_demo_result(parsed, engine="mineru", model="vlm", width=1200, height=1600)

    assert out["engine"] == "mineru"
    assert out["model"] == "vlm"
    assert out["image"] == {"width": 1200, "height": 1600}
    assert [b["type"] for b in out["blocks"]] == ["text", "table", "equation"]
    assert out["blocks"][0] == {"type": "text", "text": "Câu 1. Tính tích phân", "bbox": [10, 20, 500, 60], "level": 1}
    assert out["blocks"][1]["text"] == "x | 1\ny | 2"
    assert "<" not in json.dumps(out, ensure_ascii=False)  # không có HTML nào tới trình duyệt


class _FakeClient:
    def __init__(self, responder):
        self._responder = responder
        self.files = None

    async def run_batch(self, files, on_progress=None):
        self.files = files
        return self._responder(files)


def _zip_blob(blocks: list[dict]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("full.md", "md")
        zf.writestr("demo_content_list.json", json.dumps(blocks))
        zf.writestr("layout.json", json.dumps({"pdf_info": []}))
    return buf.getvalue()


async def test_ocr_image_bytes_gui_mot_anh_va_parse_trong_ram():
    blob = _zip_blob([{"type": "text", "text": "xin chào", "bbox": [1, 2, 3, 4], "page_idx": 0}])
    client = _FakeClient(lambda files: [(FileResult(file_name="demo.jpg", state="done", data_id="demo"), blob)])

    fr, parsed = await ocr_image_bytes("demo.jpg", b"jpeg-bytes", client)

    assert client.files == [("demo.jpg", b"jpeg-bytes", "demo")]
    assert fr.state == "done"
    assert [b.text for b in parsed.blocks] == ["xin chào"]


async def test_ocr_image_bytes_minerU_bao_loi_thi_khong_parse():
    client = _FakeClient(lambda files: [(FileResult(file_name="demo.jpg", state="failed", err_msg="boom"), None)])

    fr, parsed = await ocr_image_bytes("demo.jpg", b"x", client)

    assert fr.state == "failed"
    assert parsed is None
