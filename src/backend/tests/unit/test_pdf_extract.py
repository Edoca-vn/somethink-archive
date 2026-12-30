"""Các bước thuần của việc đọc chữ PDF (`app/pdf_extract.py`), dùng chung cho file đính kèm chat và bản đọc tài liệu.
Trần là tham số: cùng một hàm, hai nơi gọi hai trần khác nhau."""

import json

from app import pdf_extract
from tests.pdf_samples import text_pdf

LINE = "Đây là một dòng nội dung của giáo trình, đủ dài để trang này qua ngưỡng lớp chữ."


def _page(n: int, ok: bool, text: str = "") -> dict:
    return {"page": n, "ok": ok, "chars": len(text), "garbage": 0.0, "text": text}


def _skipped() -> dict:
    return {r: [] for r in pdf_extract.SKIP_REASONS}


def test_lop_chu_tung_trang():
    pages = pdf_extract.read_text_layer(text_pdf([[LINE] * 3, []]))

    assert [p["page"] for p in pages] == [1, 2]
    assert pages[0]["ok"] and LINE in pages[0]["text"]
    assert not pages[1]["ok"] and pages[1]["text"] == ""


def test_chon_trang_vision_theo_tran_truyen_vao():
    layer = [_page(1, False), _page(2, False), _page(3, True, "x" * 50), _page(4, False)]
    skipped = _skipped()

    assert pdf_extract.pick_vision_pages(layer, skipped, max_chars=1000, max_pages=2) == [1, 2]
    assert skipped["vision_file_cap"] == [4]


def test_trang_scan_sau_tran_ky_tu_khong_gui_vision():
    layer = [_page(1, True, "x" * 600), _page(2, False), _page(3, False)]
    skipped = _skipped()

    assert pdf_extract.pick_vision_pages(layer, skipped, max_chars=600, max_pages=30) == []
    assert skipped["over_char_cap"] == [2, 3]


def test_ghep_trang_cat_o_tran_ky_tu():
    layer = [_page(1, True, "dòng một\ndòng hai"), _page(2, False), _page(3, True, "trang ba")]

    pages, truncated = pdf_extract.merge(layer, {2: "chữ vision"}, max_chars=1000)
    assert pages == [(1, "dòng một\ndòng hai", "text_layer"), (2, "chữ vision", "vision"),
                     (3, "trang ba", "text_layer")]
    assert truncated is False

    pages, truncated = pdf_extract.merge(layer, {2: "chữ vision"}, max_chars=12)
    assert pages == [(1, "dòng một", "text_layer")]
    assert truncated is True


def test_thong_ke_sau_khi_ghep():
    stats = pdf_extract.new_stats(3)
    pages = [(1, "abc", "text_layer"), (2, "de", "vision")]
    pdf_extract.note_merge(stats, pages, True)
    stats["skipped"]["vision_failed"] = [3]
    stats["n_chunks"] = 1

    cols = pdf_extract.stats_columns(stats)

    assert cols[:5] == (1, 1, 1, 5, 1)
    assert json.loads(cols[5])["truncated"] is True


def test_ma_loi_khi_khong_co_chu():
    skipped = _skipped()
    assert pdf_extract.no_text_code(skipped) == "no_text"
    skipped["vision_failed"] = [1]
    assert pdf_extract.no_text_code(skipped) == "extract_failed"
    skipped["vision_global_day"] = [2]
    assert pdf_extract.no_text_code(skipped) == "no_text_and_vision_quota"
