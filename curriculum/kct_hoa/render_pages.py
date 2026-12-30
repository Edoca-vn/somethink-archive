# -*- coding: utf-8 -*-
"""Render trang PDF khung CTĐT Khoa Hóa (bản scan) ra PNG để đọc bằng mắt.

python curriculum/kct_hoa/render_pages.py <first> <last>             # pNN_full.png + pNN_top.png + pNN_bot.png
python curriculum/kct_hoa/render_pages.py zoom <page> <y0%> <y1%>    # crop 300 DPI -> zoom_pNN_y0-y1.png

PDF nguồn đặt cạnh script này. Trang tính theo PDF, 1-based, gồm cả 2 đầu. Ảnh ra ở curriculum/kct_hoa/pages/.
"""
import sys
from pathlib import Path

import fitz

HERE = Path(__file__).resolve().parent
PAGES_DIR = HERE / "pages"

FULL_DPI = 130
HALF_DPI = 200
ZOOM_DPI = 300
HALVES = {"top": (0.0, 0.55), "bot": (0.45, 1.0)}


def find_pdf():
    # Tên file có chữ tiếng Việt: dò bằng glob để khỏi vướng NFC/NFD.
    matches = sorted(HERE.glob("Khung CT*Khoa H*.pdf"))
    if not matches:
        raise SystemExit("PDF not found in %s" % HERE)
    return matches[0]


def clip_rect(page, y0, y1):
    rect = page.rect
    return fitz.Rect(rect.x0, rect.y0 + rect.height * y0, rect.x1, rect.y0 + rect.height * y1)


def render_range(doc, first, last):
    PAGES_DIR.mkdir(parents=True, exist_ok=True)
    for number in range(first, last + 1):
        page = doc[number - 1]
        stem = "p%02d" % number
        page.get_pixmap(dpi=FULL_DPI).save(str(PAGES_DIR / (stem + "_full.png")))
        for name, (y0, y1) in HALVES.items():
            pixmap = page.get_pixmap(dpi=HALF_DPI, clip=clip_rect(page, y0, y1))
            pixmap.save(str(PAGES_DIR / ("%s_%s.png" % (stem, name))))
        print("rendered %s (rotation=%d)" % (stem, page.rotation), flush=True)


def render_zoom(doc, number, y0_pct, y1_pct):
    PAGES_DIR.mkdir(parents=True, exist_ok=True)
    page = doc[number - 1]
    pixmap = page.get_pixmap(dpi=ZOOM_DPI, clip=clip_rect(page, y0_pct / 100.0, y1_pct / 100.0))
    out = PAGES_DIR / ("zoom_p%02d_%d-%d.png" % (number, y0_pct, y1_pct))
    pixmap.save(str(out))
    print(out)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    doc = fitz.open(str(find_pdf()))
    if len(args) == 4 and args[0] == "zoom":
        render_zoom(doc, int(args[1]), int(args[2]), int(args[3]))
    elif len(args) == 2:
        render_range(doc, int(args[0]), int(args[1]))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
