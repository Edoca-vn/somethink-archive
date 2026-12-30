import random

from corpus.render import bbox_to_px, crop_box, pad_px, px_to_bbox, raster_scale


def test_bbox_to_px_rounds_outward():
    assert bbox_to_px([100, 200, 300, 400], 1000, 2000) == (100, 400, 301, 802)
    assert bbox_to_px([0, 0, 1000, 1000], 1654, 2339) == (0, 0, 1654, 2339)


def test_bbox_to_px_always_covers_the_true_region():
    # MinerU ghi b = int(t × 1000 / cạnh). Khung đổi ngược phải luôn bao được tọa độ thật t.
    rng = random.Random(0)
    for _ in range(2000):
        width, height = rng.randint(300, 4000), rng.randint(300, 4000)
        x0, x1 = sorted(rng.uniform(0, width) for _ in range(2))
        y0, y1 = sorted(rng.uniform(0, height) for _ in range(2))
        bbox = [int(x0 * 1000 / width), int(y0 * 1000 / height), int(x1 * 1000 / width), int(y1 * 1000 / height)]
        px = bbox_to_px(bbox, width, height)
        assert px[0] <= x0 and px[1] <= y0 and px[2] >= x1 and px[3] >= y1


def test_px_to_bbox_covers_the_box_within_one_grid_step():
    # Khung sửa tay đổi ra thang 0–1000 rồi đổi lại pixel: phải bao trọn khung, dư không quá một bước lưới.
    rng = random.Random(1)
    for _ in range(2000):
        width, height = rng.randint(300, 4000), rng.randint(300, 4000)
        x0, x1 = sorted(rng.sample(range(width + 1), 2))
        y0, y1 = sorted(rng.sample(range(height + 1), 2))
        bbox = px_to_bbox((x0, y0, x1, y1), width, height)
        assert all(0 <= v <= 999 for v in bbox) and bbox[0] <= bbox[2] and bbox[1] <= bbox[3]
        px = bbox_to_px(bbox, width, height)
        step_x, step_y = -(-width // 1000), -(-height // 1000)
        assert 0 <= x0 - px[0] <= step_x and 0 <= px[2] - x1 <= step_x
        assert 0 <= y0 - px[1] <= step_y and 0 <= px[3] - y1 <= step_y


def test_crop_box_pads_and_clamps():
    assert crop_box((100, 100, 200, 150), 8, 1000, 1000) == ((92, 92, 208, 158), False)
    assert crop_box((3, 100, 200, 995), 8, 1000, 1000) == ((0, 92, 208, 1000), True)


def test_pad_px():
    assert pad_px(200) == 8
    assert pad_px(150) == 6


def test_raster_scale_gives_native_dpi_even_when_turned():
    # Ảnh 1654 × 2339 px đặt kín trang A4 (595,44 × 842,04 pt) là ảnh 200 DPI.
    assert [round(s * 72) for s in raster_scale((1654, 2339), (0, 0, 595.44, 842.04))] == [200, 200]
    # Cùng ảnh đó nhưng đặt xoay 90° trên trang.
    assert [round(s * 72) for s in raster_scale((2339, 1654), (0, 0, 595.44, 842.04))] == [200, 200]
