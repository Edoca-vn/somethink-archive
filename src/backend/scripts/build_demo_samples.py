"""
Dựng 3 ảnh mẫu tính sẵn cho trang demo OCR (/demo/ocr) từ ZIP MinerU CÓ SẴN — không gọi MinerU,
không tốn quota.

Mỗi mẫu ra 3 file, tên theo slug (khớp src/frontend/src/demo/samples.ts):
  <slug>.jpg        trang 0 của *_origin.pdf, rộng 1400 px — ảnh lớn ở khung "Ảnh"
  <slug>.thumb.jpg  cùng trang, rộng 480 px — ô trong lưới ảnh mẫu
  <slug>.json       parse_zip + to_demo_result (CÙNG hàm endpoint demo dùng) + "sample": true

Render từ origin.pdf chứ không lấy ảnh gốc người dùng tải lên: bbox MinerU chuẩn hoá 0–1000 theo
chính trang PDF nó nhận, nên ảnh render từ đó chắc chắn khớp khung.

Chạy bằng container test (mã nguồn mount sẵn, khỏi rebuild; container backend của dev chạy mã trong
image nên có thể chưa có app/demo_ocr.py). Hai -v thêm: ZIP để đọc, thư mục public của frontend để ghi:

    docker compose -f docker-compose.test.yml run --rm --no-deps -v ./src/backend/data/mineru_zips:/zips:ro -v ./src/frontend/public/demo-assets/ocr:/out test python -m scripts.build_demo_samples --zips /zips --out /out
"""
import argparse
import io
import json
import sys
import zipfile
from pathlib import Path

from PIL import Image

from app import config, pdf_render
from app.demo_ocr import to_demo_result
from ocr.parse.zip_result import parse_zip

# slug → id tài liệu dev. Cả 3 là đề thi 1 trang chụp bằng điện thoại, nằm trong tập test của vi-ocr.
SAMPLES = {
    "giai-tich-2": "6973aea3-34d5-41b8-bfd9-257f63d76b5a",
    "dai-so-tuyen-tinh": "065d27c7-72d4-4e17-acbf-e0cd91feaa54",
    "mat-ma": "25ca65bc-dae6-42d8-bb44-71b9a60dffcf",
}

IMAGE_WIDTH = 1400
THUMB_WIDTH = 480
IMAGE_QUALITY = 85
THUMB_QUALITY = 80


def build_one(slug: str, zip_path: Path, out_dir: Path) -> dict:
    blob = zip_path.read_bytes()
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        pdf_names = [n for n in zf.namelist() if n.endswith("_origin.pdf")]
        if not pdf_names:
            raise SystemExit(f"{zip_path.name}: ZIP không có *_origin.pdf")
        pdf = zf.read(pdf_names[0])

    parsed = parse_zip(blob)
    if parsed.page_count != 1:
        # Demo chỉ hiện trang 0; mẫu nhiều trang thì phần còn lại mất lặng lẽ ⇒ chặn cho rõ.
        raise SystemExit(f"{slug}: cần tài liệu 1 trang, ZIP có {parsed.page_count} trang")

    image = pdf_render.render_page_jpeg(slug, lambda: pdf, 0, IMAGE_WIDTH, quality=IMAGE_QUALITY)
    thumb = pdf_render.render_page_jpeg(slug, lambda: pdf, 0, THUMB_WIDTH, quality=THUMB_QUALITY)
    with Image.open(io.BytesIO(image)) as im:
        width, height = im.size

    result = to_demo_result(parsed, engine="mineru", model=config.MINERU_MODEL_VERSION, width=width, height=height)
    result["sample"] = True

    (out_dir / f"{slug}.jpg").write_bytes(image)
    (out_dir / f"{slug}.thumb.jpg").write_bytes(thumb)
    (out_dir / f"{slug}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"blocks": len(result["blocks"]), "size": f"{width}x{height}", "jpg_kb": len(image) // 1024, "thumb_kb": len(thumb) // 1024}


def main() -> None:
    ap = argparse.ArgumentParser(description="Dựng ảnh mẫu tính sẵn cho trang demo OCR")
    ap.add_argument("--zips", type=Path, default=config.MINERU_ZIPS_DIR, help="thư mục chứa <document_id>.zip")
    ap.add_argument("--out", type=Path, required=True, help="thư mục ghi ra (public/demo-assets/ocr của frontend)")
    args = ap.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    for slug, doc_id in SAMPLES.items():
        zip_path = args.zips / f"{doc_id}.zip"
        if not zip_path.is_file():
            sys.exit(f"{slug}: không thấy {zip_path}")
        info = build_one(slug, zip_path, args.out)
        print(f"{slug}: {info}")


if __name__ == "__main__":
    main()
