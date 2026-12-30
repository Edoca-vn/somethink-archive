"""
Gắn nhãn lúc upload (app/labeling.py) chạy KHÔNG thinking trên cả hai model — chốt 16/09/2026.

Flash-lite mặc định không nghĩ, còn flash (model dự phòng sau 503) mặc định BẬT thinking động: quên tắt ở
đó thì lượt dự phòng đắt gấp 4–20 lần mà không có gì báo. Test chạy đủ ba lệnh gọi Gemini với client giả
và kiểm cấu hình THẬT SỰ được gửi đi. Không gọi mạng. Từ 2B các hàm nhận `(client, model)` tường minh từ
thang của `llm_pool`, nên test gọi thẳng với client giả.
"""

import io
import threading

import pytest
from PIL import Image

from app import labeling

# Hợp lệ với cả ba schema: ExamLabel/BookLabel chỉ bắt buộc confidence, CourseShortlist bỏ qua trường lạ.
_FAKE_JSON = '{"confidence": 0.5}'


class _FakeResp:
    def __init__(self, text):
        self.text = text
        self.parsed = None
        self.usage_metadata = None


class _FakeModels:
    def __init__(self, sent):
        self._sent = sent

    async def generate_content(self, **kwargs):
        self._sent.append(kwargs)
        return _FakeResp(_FAKE_JSON)


class _FakeClient:
    def __init__(self, sent):
        self.aio = type("_Aio", (), {"models": _FakeModels(sent)})()


@pytest.fixture
def sent():
    """Danh sách kwargs của từng lệnh generate_content mà labeling.py gửi đi."""
    return []


def _jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "white").save(buf, format="JPEG")
    return buf.getvalue()


@pytest.mark.parametrize("model", [labeling.MODEL, labeling.FALLBACK_MODEL])
async def test_labeling_calls_turn_off_thinking_on_every_model(sent, model):
    client = _FakeClient(sent)
    await labeling.label_text(client, model, "import numpy as np")
    await labeling.label_bytes(client, model, _jpeg(), ".jpg")
    await labeling.pick_course(client, model, ["Giải tích"], [], [{"code": "MAT1041", "name": "Giải tích 1"}])

    # Từ 2B `pick_course` cũng có lượt dự phòng flash (`LABEL_MODELS`) ⇒ chạy đúng model được truyền vào.
    assert [call["model"] for call in sent] == [model, model, model]
    for call in sent:
        assert call["config"].thinking_config.thinking_budget == 0


async def test_label_bytes_chuan_bi_file_ngoai_event_loop(sent, monkeypatch):
    """GĐ3, D30: thu nhỏ một ảnh lớn tốn tới ~0,7s ⇒ chạy trong thread, không chặn các request khác."""
    goc = labeling._prepare_bytes
    luong: list[int] = []

    def ghi_luong(raw, suffix):
        luong.append(threading.get_ident())
        return goc(raw, suffix)

    monkeypatch.setattr(labeling, "_prepare_bytes", ghi_luong)
    await labeling.label_bytes(_FakeClient(sent), labeling.MODEL, _jpeg(), ".jpg")

    assert len(luong) == 1 and luong[0] != threading.get_ident()
    assert sent[0]["contents"][0].inline_data.mime_type == "image/jpeg"


async def test_label_bytes_anh_bom_van_nem_loi(sent, monkeypatch):
    """Lỗi ném trong thread vẫn tới nơi gọi như cũ: route bắt `DecompressionBombError` để trả 400."""
    def bom(raw, suffix):
        raise Image.DecompressionBombError("qua nhieu diem anh")

    monkeypatch.setattr(labeling, "_prepare_bytes", bom)

    with pytest.raises(Image.DecompressionBombError):
        await labeling.label_bytes(_FakeClient(sent), labeling.MODEL, _jpeg(), ".jpg")
    assert sent == []  # ảnh bom không được gửi cho Gemini
