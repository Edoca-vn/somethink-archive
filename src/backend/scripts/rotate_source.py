# -*- coding: utf-8 -*-
"""Xoay lại file nguồn của một tài liệu bị chụp NGANG, rồi đẩy nó về hàng đợi OCR.

════════════════════════════════════════════════════════════════════════════════════════════════
VẤN ĐỀ
════════════════════════════════════════════════════════════════════════════════════════════════
Bộ dò layout của MinerU học trên trang **dựng đứng**. Đưa vào ảnh chụp tờ đề nằm ngang thì nó hỏng
theo **hai kiểu**, và pipeline vẫn ghi ``content_ocr_status='done'`` cho cả hai:

1. **Trả về 0 vùng** → ``document_content.blocks = []``, trang duyệt trống trơn.
   (*Giải tích 2, giữa kì khoa ngoài 2022-2023* — ảnh ``.jpg`` 1152×2048, không có EXIF Orientation
   nên hướng xoay bị nướng thẳng vào pixel, không khâu nào trong pipeline gây ra.)

2. **Trả về vài block RÁC** — nguy hiểm hơn hẳn, vì mọi phép kiểm "có rỗng không" đều lọt.
   (*Giải tích 2, cuối kì khoa Lí 2022-2023* — 7 block: mất trắng header + Bài 1/2/4, thứ tự đọc
   đảo ngược, và một "equation" thực chất là bài giải **viết tay** của sinh viên. Không block nào
   mở đầu bằng ``Bài N`` ⇒ ``detect_bai`` không có mốc ⇒ **``chunks = 0``** dù có 7 block.)

Đo trên 99 đề (28/07/2026): **2 ca**. Hiếm, nhưng mỗi ca là một đề biến mất khỏi RAG không một lời
cảnh báo. Cổng phát hiện nằm ở ``document_content.text_aspect_median`` (migration 036) — badge đỏ
trên tab "Duyệt OCR" của admin.

════════════════════════════════════════════════════════════════════════════════════════════════
CHIỀU XOAY KHÔNG SUY RA ĐƯỢC — PHẢI NHÌN
════════════════════════════════════════════════════════════════════════════════════════════════
Hai ca trên xoay **ngược chiều nhau** (một cần ``ccw``, một cần ``cw``). Không có EXIF, không có
``/Rotate``, không có gì để đoán. Vì vậy ``--turn`` là **bắt buộc**, và luôn chạy ``--dry-run``
trước để soi bằng mắt.

════════════════════════════════════════════════════════════════════════════════════════════════
GHI ĐÈ FILE GỐC — CÓ CHỦ ĐÍCH
════════════════════════════════════════════════════════════════════════════════════════════════
Script **ghi đè đúng file cũ**, giữ nguyên ``image_path``. Lý do: ``image_path`` là khoá chống trùng
của ``scripts/import_documents.py``, mà ``entrypoint.sh`` chạy script đó **mỗi lần khởi động
backend**. Trỏ ``image_path`` sang file mới ⇒ lần khởi động sau nó thấy file gốc vẫn nằm trong
``uploads/`` và **chèn thêm một document trùng**. Ngoài ra URL công khai ``/files/<image_path>``
cũng sẽ đổi, link cũ 404.

Bản gốc được sao lưu ra ``data/originals_prerotate/<document_id><ext>`` — **NGOÀI ``uploads/``**,
vì để trong đó là ``import_documents`` nuốt luôn thành tài liệu ma. Cũng đừng trông vào
``*_origin.pdf`` trong ZIP MinerU làm bản gốc: **re-OCR ghi đè ZIP**.

════════════════════════════════════════════════════════════════════════════════════════════════
CÁCH CHẠY  (mọi lệnh chạy TRONG container backend)
════════════════════════════════════════════════════════════════════════════════════════════════
1. XEM TRƯỚC — **đừng bỏ bước này**. Không đụng file gốc lẫn DB::

       docker compose exec backend python -m scripts.rotate_source --doc <uuid> --turn ccw --dry-run
       docker compose cp backend:/tmp/rotate_preview.jpg .        # mở ra soi bằng mắt

   Sai chiều thì ảnh ra ngược đầu — thấy ngay. Đổi ``--turn`` rồi xem lại.

2. Ghi thật (sao lưu bản gốc + ghi đè + cập nhật ``content_hash`` + đặt lại hàng đợi OCR)::

       docker compose exec backend python -m scripts.rotate_source --doc <uuid> --turn ccw

3. OCR lại — 🚨 **BẮT BUỘC dùng ``--path-prefix``**. Chạy ``--queue`` trần sẽ nuốt hết mọi đề đang
   ``pending`` và **tốn tiền API thật**. Đưa ĐƯỜNG DẪN ĐẦY ĐỦ thì trúng đúng 1 đề::

       cd src/ocr
       python -m ocr.run --queue --dry-run --path-prefix "<image_path đầy đủ>"   # xác nhận đúng 1
       python -m ocr.run --queue           --path-prefix "<image_path đầy đủ>"

4. Duyệt + xác nhận trên ``/admin/review/<uuid>``, rồi đưa vào RAG::

       docker compose exec backend python -m scripts.chunk_documents --doc <uuid>
       docker compose exec backend python -m scripts.embed_chunks

════════════════════════════════════════════════════════════════════════════════════════════════
THAM SỐ
════════════════════════════════════════════════════════════════════════════════════════════════
--doc UUID          (bắt buộc) tài liệu.
--turn {ccw,cw,180} (bắt buộc) chiều xoay. ``ccw`` = ngược kim đồng hồ. Không có mặc định — đoán sai
                    chiều thì tốn thêm một lần gọi API.
--dpi N             độ phân giải khi PHẢI render lại trang PDF, mặc định 200. Không dùng ở nhánh
                    rút ảnh nhúng (nhánh đó giữ đúng dpi gốc).
--dry-run           chỉ ghi file xem trước, KHÔNG đụng file gốc lẫn DB.
--out PATH          nơi ghi file xem trước, mặc định ``/tmp/rotate_preview`` + đuôi file gốc.
--force             cho phép chạy lại khi ``originals_prerotate/`` đã có bản sao lưu (bản sao lưu cũ
                    KHÔNG bị đè — bản gốc thật luôn được giữ).

════════════════════════════════════════════════════════════════════════════════════════════════
PDF ĐƯỢC XỬ LÝ RA SAO
════════════════════════════════════════════════════════════════════════════════════════════════
Với mỗi trang: nếu trang có **đúng 1 object ảnh và 0 ký tự text layer** thì **rút thẳng ảnh nhúng**;
ngược lại render trang ở ``--dpi``. Rút ảnh nhúng tốt hơn hẳn với ảnh chụp — ví dụ đề *cuối kì khoa
Lí*: ảnh 1240×930 nằm trong khung 595×446 giữa trang A4 cao 842, tức **~47% trang là dải trắng**;
rút ra thì trang mới khít nội dung, đỡ cho bộ dò layout.

Trang PDF **có text layer thật** thì script **từ chối** — xoay kiểu này raster hoá sẽ giết mất chữ
đang máy đọc được. Ca đó cần cách khác (xoay ``/Rotate``), chưa gặp nên chưa làm.
"""
import argparse
import asyncio
import hashlib
import io
import shutil
import sys
from pathlib import Path
from uuid import UUID

import asyncpg
import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_raw
from PIL import Image

from app.config import BACKEND_DIR, DATABASE_URL, UPLOADS_DIR

# PIL.rotate() quay NGƯỢC kim đồng hồ theo góc dương.
TURNS = {"ccw": 90, "cw": -90, "180": 180}
IMAGE_EXTS = {".jpg", ".jpeg", ".png"}
BACKUP_DIR = BACKEND_DIR / "data" / "originals_prerotate"


def die(msg: str) -> None:
    print(f"LỖI: {msg}", file=sys.stderr)
    sys.exit(1)


def rotate_image_file(data: bytes, angle: int, ext: str) -> bytes:
    """Xoay 1 file ảnh, giữ nguyên định dạng (JPEG ghi lại ở quality 95 để đỡ mất nét)."""
    im = Image.open(io.BytesIO(data))
    fmt = im.format or ("PNG" if ext == ".png" else "JPEG")
    out = im.rotate(angle, expand=True)
    buf = io.BytesIO()
    if fmt == "JPEG":
        out.convert("RGB").save(buf, "JPEG", quality=95, subsampling=0)
    else:
        out.save(buf, fmt)
    return buf.getvalue()


def _page_images(pdf: pdfium.PdfDocument, dpi: int) -> tuple[list[Image.Image], float]:
    """
    Mỗi trang PDF → 1 ảnh PIL. Trang chỉ chứa đúng 1 ảnh nhúng (ảnh chụp) thì RÚT ảnh đó ra thay vì
    render — bỏ được dải trắng letterbox quanh nó. Trả (danh sách ảnh, dpi để ghi lại PDF).
    """
    pages: list[Image.Image] = []
    out_dpi = float(dpi)
    for i, page in enumerate(pdf):
        if page.get_textpage().count_chars() > 0:
            die(
                f"trang {i} của PDF có text layer thật — xoay kiểu này sẽ raster hoá làm mất chữ.\n"
                "  Ca này cần xoay bằng /Rotate, script chưa hỗ trợ (chưa gặp thực tế)."
            )
        objs = [o for o in page.get_objects() if isinstance(o, pdfium.PdfImage)]
        if len(objs) == 1 and len(list(page.get_objects())) == 1:
            obj = objs[0]
            pages.append(obj.get_bitmap(render=False).to_pil().convert("RGB"))
            md = pdfium_raw.FPDF_IMAGEOBJ_METADATA()
            pdfium_raw.FPDFImageObj_GetImageMetadata(obj, page, md)
            if i == 0 and md.horizontal_dpi > 0:
                out_dpi = float(md.horizontal_dpi)
        else:
            pages.append(page.render(scale=dpi / 72).to_pil().convert("RGB"))
    return pages, out_dpi


def rotate_pdf_file(data: bytes, angle: int, dpi: int) -> bytes:
    pdf = pdfium.PdfDocument(data)
    if len(pdf) == 0:
        die("PDF không có trang nào")
    pages, out_dpi = _page_images(pdf, dpi)
    rotated = [p.rotate(angle, expand=True) for p in pages]
    buf = io.BytesIO()
    rotated[0].save(
        buf, "PDF", save_all=True, append_images=rotated[1:], resolution=out_dpi
    )
    return buf.getvalue()


async def main() -> None:
    ap = argparse.ArgumentParser(
        description="Xoay file nguồn bị chụp ngang rồi đưa về hàng đợi OCR (xem docstring đầu file).",
    )
    ap.add_argument("--doc", required=True, help="UUID tài liệu")
    ap.add_argument("--turn", required=True, choices=sorted(TURNS), help="chiều xoay (ccw|cw|180)")
    ap.add_argument("--dpi", type=int, default=200, help="dpi khi phải render lại trang PDF (mặc định 200)")
    ap.add_argument("--dry-run", action="store_true", help="chỉ ghi file xem trước, không đụng file gốc lẫn DB")
    ap.add_argument("--out", default="/tmp/rotate_preview", help="tiền tố file xem trước của --dry-run")
    ap.add_argument("--force", action="store_true", help="chạy lại khi đã có bản sao lưu")
    a = ap.parse_args()

    # Kiểm tham số TRƯỚC khi mở kết nối: lỗi gõ nhầm phải nổ ngay, đừng để nó núp sau một lỗi DB khác.
    try:
        doc_id = UUID(a.doc)
    except ValueError:
        die(f"--doc không phải UUID: {a.doc!r}")
    angle = TURNS[a.turn]

    conn = await asyncpg.connect(DATABASE_URL)
    try:
        row = await conn.fetchrow(
            "SELECT image_path, file_name, content_hash, content_ocr_status "
            "FROM documents WHERE id = $1 AND deleted_at IS NULL",
            doc_id,
        )
        if row is None:
            die(f"không có tài liệu {doc_id} (hoặc đã xoá mềm)")
        if not row["image_path"]:
            die("tài liệu không có file nguồn (image_path NULL) — có thể là loại 'link'")

        src = UPLOADS_DIR / row["image_path"]
        if not src.is_file():
            die(f"thiếu file nguồn trên đĩa: {src}")
        ext = src.suffix.lower()

        # ── xoay (thuần tính toán, chưa ghi gì) ────────────────────────────────────────────────
        data = src.read_bytes()
        if ext in IMAGE_EXTS:
            new_data = rotate_image_file(data, angle, ext)
        elif ext == ".pdf":
            new_data = rotate_pdf_file(data, angle, a.dpi)
        else:
            die(f"chưa hỗ trợ đuôi {ext!r} (chỉ .jpg/.jpeg/.png/.pdf)")

        print(f"tài liệu : {row['file_name']}")
        print(f"file gốc : {row['image_path']}")
        print(f"xoay     : {a.turn} ({angle:+d}°)   {len(data):,} B → {len(new_data):,} B")

        if a.dry_run:
            out = Path(a.out).with_suffix(ext)
            out.write_bytes(new_data)
            print(f"\n[DRY-RUN] đã ghi bản xem trước: {out}")
            print("  Soi bằng mắt trước khi chạy thật:")
            print(f"    docker compose cp backend:{out} .")
            print("  KHÔNG đụng file gốc, KHÔNG đụng DB.")
            return

        # ── sao lưu bản gốc RA NGOÀI uploads/ (xem docstring, mục GHI ĐÈ FILE GỐC) ──────────────
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        backup = BACKUP_DIR / f"{doc_id}{ext}"
        if backup.exists():
            if not a.force:
                die(
                    f"đã có bản sao lưu {backup} — tức là tài liệu này đã xoay một lần rồi.\n"
                    "  Thêm --force nếu thật sự muốn xoay tiếp (bản sao lưu CŨ được giữ nguyên,\n"
                    "  nên bản gốc thật không mất)."
                )
            print(f"[--force] giữ nguyên bản sao lưu cũ {backup.name} (đó mới là bản gốc thật)")
        else:
            shutil.copy2(src, backup)
            print(f"đã sao lưu bản gốc → {backup}")

        src.write_bytes(new_data)
        new_hash = hashlib.sha256(new_data).hexdigest()
        await conn.execute(
            "UPDATE documents SET content_hash = $2, content_ocr_status = 'pending' WHERE id = $1",
            doc_id, new_hash,
        )
        print(f"đã ghi đè  : {src}")
        print(f"content_hash: {row['content_hash']} → {new_hash}")
        print(f"content_ocr_status: {row['content_ocr_status']} → pending")
        print("\nBước tiếp — 🚨 BẮT BUỘC --path-prefix, nếu không sẽ OCR cả hàng đợi và TỐN TIỀN:")
        print("  cd src/ocr")
        print(f'  python -m ocr.run --queue --dry-run --path-prefix "{row["image_path"]}"')
        print(f'  python -m ocr.run --queue           --path-prefix "{row["image_path"]}"')
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
