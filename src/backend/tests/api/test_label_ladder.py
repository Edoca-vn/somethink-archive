"""
Gắn nhãn chạy trên thang chung của `llm_pool` (bước 2B).

Ba hành vi đổi theo 2B, mỗi cái có ca riêng ở đây:
  · route stream không còn ĐỨT khi gặp 429/400/500 — trước đó chỉ 503 được bắt, lỗi khác ném ra giữa
    stream và frontend gọi lại cả lượt qua route không stream (một lần bấm, hai lần gọi Gemini);
  · route không stream (đường BatchUploadQueue luôn dùng) nay có thử lại, hết lượt thì 503;
  · `pick-course` có model dự phòng flash, và `inspect-link` giữ dữ kiện Drive khi Gemini hỏng.

Không gọi Gemini: `GEMINI_FAKE_503` hoặc `llm_pool.get_client` giả. `asyncio.sleep` giả qua `ngu_gia`.
"""

import io
import json

import pytest
from google.genai import errors
from PIL import Image

from app import drive, labeling, llm_pool
from app.drive import DriveClues
from tests.conftest import use_gemini_keys

LITE = labeling.MODEL
FLASH = labeling.FALLBACK_MODEL
_FAKE_JSON = '{"confidence": 0.5}'


def _loi(code: int, status: str) -> errors.APIError:
    return errors.APIError(code, {"error": {"code": code, "status": status, "message": status}})


LOI_503 = _loi(503, "UNAVAILABLE")
LOI_429 = _loi(429, "RESOURCE_EXHAUSTED")
LOI_400 = _loi(400, "INVALID_ARGUMENT")


class _Resp:
    def __init__(self, text: str):
        self.text = text
        self.parsed = None
        self.usage_metadata = None


class _ClientKichBan:
    """`generate_content` chạy lần lượt theo kịch bản: exception ⇒ ném, chuỗi ⇒ trả JSON đó. Ghi model từng lượt."""

    def __init__(self, kich_ban: list):
        self.models: list[str] = []
        nguon = iter(kich_ban)
        cha = self

        class _Models:
            async def generate_content(self, *, model, **_kw):
                cha.models.append(model)
                x = next(nguon)
                if isinstance(x, BaseException):
                    raise x
                return _Resp(x)

        self.aio = type("_Aio", (), {"models": _Models()})()


@pytest.fixture(autouse=True)
def _rl_reset():
    from app.ratelimit import _buckets

    _buckets.clear()
    yield
    _buckets.clear()


@pytest.fixture(autouse=True)
async def _clean_ledger(conn):
    """Lượt gọi thành công ghi sổ `ai_usage` kèm user_id; dọn trước khi fixture người dùng xoá user."""
    await conn.execute("DELETE FROM ai_usage")
    yield
    await conn.execute("DELETE FROM ai_usage")


@pytest.fixture
def mot_key(monkeypatch, ngu_gia):
    use_gemini_keys(monkeypatch, "k0")
    monkeypatch.delenv("GEMINI_FAKE_503", raising=False)
    return ngu_gia


def dung_client(monkeypatch, kich_ban: list) -> _ClientKichBan:
    c = _ClientKichBan(kich_ban)
    monkeypatch.setattr(llm_pool, "get_client", lambda key: c)
    return c


def _jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "white").save(buf, format="JPEG")
    return buf.getvalue()


async def _gan_nhan(client, headers, path: str = "/api/documents/label/stream"):
    return await client.post(path, headers=headers,
                             files={"file": ("de-thi.jpg", _jpeg(), "image/jpeg")}, data={"doc_type": "exam"})


def _events(r) -> list[dict]:
    assert r.status_code == 200
    return [json.loads(line) for line in r.text.splitlines() if line]


def _so_lan_nhan_dien(events: list[dict]) -> int:
    return sum(1 for e in events if e == {"type": "progress", "step": "recognizing"})


# ── Route stream ──────────────────────────────────────────────────────────────

async def test_stream_het_luot_bao_overloaded_roi_ket_thuc_tu_te(client, user_headers, mot_key, monkeypatch):
    monkeypatch.setenv("GEMINI_FAKE_503", "4")

    events = _events(await _gan_nhan(client, user_headers))

    assert _so_lan_nhan_dien(events) == 4
    assert [e["delay"] for e in events if e["type"] == "retry"] == [2, 2]
    assert mot_key == [2, 2]
    assert {"type": "overloaded"} in events
    assert events[-1] == {"type": "result", "result": None}


async def test_stream_429_doi_sang_model_du_phong_khong_dut(client, user_headers, mot_key, monkeypatch):
    """1 key + 429 ⇒ hết key chưa thử ở flash-lite ⇒ sang flash ngay, không chờ."""
    gemini = dung_client(monkeypatch, [LOI_429, _FAKE_JSON])

    events = _events(await _gan_nhan(client, user_headers))

    assert gemini.models == [LITE, FLASH]
    assert not [e for e in events if e["type"] in ("retry", "overloaded")]
    assert events[-1]["type"] == "result"
    assert events[-1]["result"]["confidence"] == 0.5


async def test_stream_loi_400_tra_result_null_khong_bao_qua_tai(client, user_headers, mot_key, monkeypatch):
    """Lỗi request không phải chuyện chờ là khỏi: một lượt, không `overloaded`, form điền tay."""
    gemini = dung_client(monkeypatch, [LOI_400])

    events = _events(await _gan_nhan(client, user_headers))

    assert gemini.models == [LITE]
    assert {"type": "overloaded"} not in events
    assert events[-1] == {"type": "result", "result": None}


# ── Route không stream ────────────────────────────────────────────────────────

async def test_label_khong_stream_het_luot_tra_503(client, user_headers, mot_key, monkeypatch):
    """503 chứ không phải 429: BatchUploadQueue đọc 429 là người dùng hết lượt gắn nhãn trong ngày."""
    monkeypatch.setenv("GEMINI_FAKE_503", "4")

    r = await _gan_nhan(client, user_headers, "/api/documents/label")

    assert r.status_code == 503
    assert "quá tải" in r.json()["detail"]
    assert mot_key == [2, 2]


async def test_label_khong_stream_nay_co_thu_lai(client, user_headers, mot_key, monkeypatch):
    gemini = dung_client(monkeypatch, [LOI_503, _FAKE_JSON])

    r = await _gan_nhan(client, user_headers, "/api/documents/label")

    assert r.status_code == 200
    assert r.json()["confidence"] == 0.5
    assert gemini.models == [LITE, LITE]
    assert mot_key == [2]


# ── pick-course ───────────────────────────────────────────────────────────────

_PICK_BODY = {"subjects": ["Giải tích"], "candidates": [{"code": "MAT1041", "name": "Giải tích 1"}]}


async def test_pick_course_co_model_du_phong(client, user_headers, mot_key, monkeypatch):
    gemini = dung_client(monkeypatch, [LOI_429, '{"courses": [{"course_code": "MAT1041", "confidence": 0.9}]}'])

    r = await client.post("/api/documents/pick-course", headers=user_headers, json=_PICK_BODY)

    assert r.status_code == 200
    assert r.json() == {"courses": [{"course_code": "MAT1041", "confidence": 0.9}]}
    assert gemini.models == [LITE, FLASH]


async def test_pick_course_503_lien_tuc_tra_503(client, user_headers, mot_key, monkeypatch):
    gemini = dung_client(monkeypatch, [LOI_503] * 4)

    r = await client.post("/api/documents/pick-course", headers=user_headers, json=_PICK_BODY)

    assert r.status_code == 503
    assert gemini.models == [LITE, LITE, FLASH, FLASH]


# ── Trần đồng thời (2C, D22) ──────────────────────────────────────────────────

async def test_gan_nhan_stream_lay_slot_label_moi_luot(client, user_headers, mot_key, monkeypatch, ghi_slot):
    dung_client(monkeypatch, [LOI_429, _FAKE_JSON])

    events = _events(await _gan_nhan(client, user_headers))

    assert events[-1]["type"] == "result"
    assert ghi_slot == ["label", "label"]


async def test_gan_nhan_khong_stream_va_pick_course_lay_slot_label(client, user_headers, mot_key, monkeypatch,
                                                                   ghi_slot):
    dung_client(monkeypatch, [_FAKE_JSON, '{"courses": [{"course_code": "MAT1041", "confidence": 0.9}]}'])

    assert (await _gan_nhan(client, user_headers, "/api/documents/label")).status_code == 200
    r = await client.post("/api/documents/pick-course", headers=user_headers, json=_PICK_BODY)
    assert r.status_code == 200
    assert ghi_slot == ["label", "label"]


# ── inspect-link không stream ─────────────────────────────────────────────────

async def test_inspect_link_gemini_hong_van_tra_du_kien_drive(client, user_headers, mot_key, monkeypatch):
    """Trước 2B lỗi Gemini ở đây thành 500 và người dùng mất luôn cả phần đọc được không cần AI."""
    clues = DriveClues(title="BTL Giải tích", clue_text="Cây thư mục:\n- bao_cao.docx",
                       course_codes=["MAT1041"], owners=["Nguyễn An"])
    monkeypatch.setattr(drive, "resolve", lambda url, *a, **kw: clues)
    dung_client(monkeypatch, [LOI_503] * 4)

    r = await client.post("/api/documents/inspect-link", headers=user_headers,
                          json={"url": "https://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOp"})

    assert r.status_code == 200
    body = r.json()
    assert body["title"] == "BTL Giải tích"
    assert body["course_codes"] == ["MAT1041"]
    assert body["authors"] == ["Nguyễn An"]
    assert body["subject_name"] is None and body["confidence"] == 0.0
