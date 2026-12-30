"""
`seconds_until_next_batch` — phần thuần của app/ocr_scheduler.py, không cần DB/event loop thật.

Lượt quét batch book/slides chạy 1 LẦN/NGÀY lúc 23:00 giờ VN (xem docstring module) — sai giờ ở đây
không nổ exception nào, chỉ âm thầm đợi sai (chạy sớm/muộn một ngày, hoặc quay vòng liên tục).
"""
from datetime import datetime
from zoneinfo import ZoneInfo

from app.ocr_scheduler import seconds_until_next_batch

VN = ZoneInfo("Asia/Ho_Chi_Minh")


def test_truoc_gio_batch_cung_ngay():
    now = datetime(2026, 8, 19, 10, 0, 0, tzinfo=VN)
    assert seconds_until_next_batch(now, hour=23) == 13 * 3600


def test_dung_luc_gio_batch_lui_sang_ngay_mai():
    """== chứ không phải > — bằng giờ chốt PHẢI đợi đủ 1 vòng, không chạy lại ngay lập tức."""
    now = datetime(2026, 8, 19, 23, 0, 0, tzinfo=VN)
    assert seconds_until_next_batch(now, hour=23) == 24 * 3600


def test_sau_gio_batch_lui_sang_ngay_mai():
    now = datetime(2026, 8, 19, 23, 30, 0, tzinfo=VN)
    assert seconds_until_next_batch(now, hour=23) == 23.5 * 3600


def test_qua_nua_dem_van_tinh_dung():
    now = datetime(2026, 8, 20, 0, 30, 0, tzinfo=VN)
    assert seconds_until_next_batch(now, hour=23) == 22.5 * 3600
