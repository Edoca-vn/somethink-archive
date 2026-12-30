"""Đọc bản xuất của Somethink: corpus.json và các ZIP của MinerU nằm trong mineru_zips.tgz.

Chỉ đọc. Email người duyệt nằm ở 3 trường: content.reviewed_by_email, reviews[].reviewed_by_email và
inserts[].created_by_email. Doc và Review ở đây chỉ nhận các trường được chọn đích danh, nên không
trường *_email nào lọt được ra file.
"""
import io
import json
import posixpath
import tarfile
import zipfile
from dataclasses import dataclass

import pypdfium2.raw as pdfium_c

PHOTO_EXTS = (".jpg", ".jpeg", ".png")
SOURCE_KINDS = ("photo", "scan_pdf", "digital_pdf")
# Bản scan phủ ít nhất trong bản xuất chiếm 39% trang (ảnh scan nhỏ đặt giữa trang A4).
RASTER_COVER_MIN = 0.3


@dataclass(frozen=True)
class Review:
    """Quyết định duyệt còn hiệu lực của một block (review.blocks_hash == doc.blocks_hash)."""
    verdict: str                    # keep | replace | remove
    reason: str | None              # lý do bỏ: handwriting, ocr_error, not_content, other...
    replacement_text: str | None
    image_name: str | None          # admin đã cắt vùng này thành ảnh (scripts/crop_block.py)


@dataclass(frozen=True)
class Doc:
    image_path: str
    zip: str
    blocks_hash: str
    blocks: list                    # content_list của MinerU: type, bbox (0–1000), page_idx, text...
    reviews: dict                   # block_index -> Review
    n_inserts: int                  # block admin chèn tay: không có bbox nên không xuất

    @property
    def subject(self) -> str:
        """Thư mục chứa file: tên môn, hoặc 'seed' với đề nạp sẵn."""
        parts = self.image_path.split("/")
        return parts[-2] if len(parts) > 1 else ""


def load_corpus(path) -> tuple[dict, list[Doc]]:
    """Trả (meta của bản xuất, các Doc xếp theo image_path). Review và insert lỗi thời bị bỏ qua."""
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    docs = []
    for d in raw["documents"]:
        h = d["blocks_hash"]
        reviews = {}
        for r in d["reviews"]:
            if r["blocks_hash"] != h:
                continue
            i = r["block_index"]
            if i in reviews:
                raise ValueError(f"{d['image_path']}: block {i} có hai quyết định duyệt")
            reviews[i] = Review(r["verdict"], r.get("reason"), r.get("replacement_text"), r.get("image_name"))
        n_inserts = sum(1 for x in d["inserts"] if x["blocks_hash"] == h)
        docs.append(Doc(d["image_path"], d["zip"], h, json.loads(d["content"]["blocks"]), reviews, n_inserts))
    docs.sort(key=lambda doc: doc.image_path)
    return {"version": raw["version"], "exported_at": raw["exported_at"]}, docs


def iter_origin_pdfs(tgz_path, zip_names):
    """Sinh (tên zip, bytes của *_origin.pdf) cho các ZIP cần đọc, theo thứ tự nằm trong tgz.

    origin.pdf là đúng thứ MinerU đã nhìn, bbox tính trên nó. Không lấy file trong uploads/ vì
    2 đề ở đó là bản CHƯA xoay (handover mục 2.1).
    """
    wanted = set(zip_names)
    with tarfile.open(tgz_path, "r:gz") as tf:
        for m in tf:
            name = posixpath.basename(m.name)
            if not m.isfile() or name not in wanted:
                continue
            with zipfile.ZipFile(io.BytesIO(tf.extractfile(m).read())) as zf:
                pdfs = [n for n in zf.namelist() if n.endswith("_origin.pdf")]
                if len(pdfs) != 1:
                    raise ValueError(f"{name}: cần đúng 1 file *_origin.pdf, thấy {len(pdfs)}")
                pdf_bytes = zf.read(pdfs[0])
            wanted.discard(name)
            yield name, pdf_bytes
    if wanted:
        raise FileNotFoundError(f"{tgz_path} thiếu {len(wanted)} ZIP, ví dụ {sorted(wanted)[:3]}")


def dominant_image(page):
    """Ảnh lớn nhất trên trang nếu nó phủ ≥ RASTER_COVER_MIN diện tích trang, không thì None.

    Có ảnh như vậy nghĩa là nội dung trang là ảnh chụp hoặc ảnh scan. Không xét chữ vector: bản scan
    có thể mang lớp chữ ẩn, hoặc watermark vector như "TailieuVNU.com" trên 2 đề của bản xuất.
    """
    width, height = page.get_size()
    best, best_area = None, 0.0
    for obj in page.get_objects(filter=(pdfium_c.FPDF_PAGEOBJ_IMAGE,)):
        left, bottom, right, top = obj.get_bounds()
        area = (right - left) * (top - bottom)
        if area > best_area:
            best, best_area = obj, area
    return best if best_area >= RASTER_COVER_MIN * width * height else None


def source_kind(image_path: str, pdf) -> str:
    """photo | scan_pdf | digital_pdf.

    PDF có một trang không phải ảnh là PDF soạn trên máy: chữ sạch, không phải miền đích nên không
    vào test hay val.
    """
    if image_path.lower().endswith(PHOTO_EXTS):
        return "photo"
    if all(dominant_image(pdf[i]) is not None for i in range(len(pdf))):
        return "scan_pdf"
    return "digital_pdf"
