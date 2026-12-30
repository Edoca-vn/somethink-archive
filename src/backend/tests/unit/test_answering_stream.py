"""
Test vòng thử lại của `answering.stream_answer` trên `llm_pool.Ladder` (bước 2B).

Không gọi Gemini: hoặc `GEMINI_FAKE_503` ném Simulated503 trước lệnh gọi thật, hoặc `llm_pool.get_client`
bị thay bằng `ClientGia` phát chunk dựng tay. `asyncio.sleep` giả qua fixture `ngu_gia` (tests/conftest.py).

Phần lời nhắc, cắt lịch sử, đánh số trích dẫn ở tests/unit/test_answering.py.
"""

import asyncio
import time
from types import SimpleNamespace

import pytest
from google.genai import errors

from app import answering, llm_pool
from tests.conftest import use_gemini_keys

FLASH = answering.MODEL
LITE = answering.FALLBACK_MODEL

QUA_TAI = "AI đang quá tải, chưa sinh được câu trả lời. Vui lòng thử lại sau."
SU_CO = "AI đang gặp sự cố tạm thời, chưa sinh được câu trả lời. Vui lòng thử lại sau."


def loi_sdk(code: int, status: str, message: str, reason: str = "") -> errors.APIError:
    body = {"error": {"code": code, "status": status, "message": message}}
    if reason:
        body["error"]["details"] = [{"reason": reason}]
    return errors.APIError(code, body)


LOI_503 = loi_sdk(503, "UNAVAILABLE", "The model is overloaded. Please try again later.")
LOI_500 = loi_sdk(500, "INTERNAL", "Internal error encountered.")
LOI_400 = loi_sdk(400, "INVALID_ARGUMENT", "Request contains an invalid argument.")
KEY_SAI = loi_sdk(400, "INVALID_ARGUMENT", "API key not valid. Please pass a valid API key.", "API_KEY_INVALID")

TREO = "treo"   # phần tử kịch bản: treo mãi ở chỗ này


def chunk(text: str = "", finish: str | None = None):
    """Chunk stream tối thiểu mà `_chunk_text` / `_ly_do_dung` đọc được."""
    part = SimpleNamespace(text=text, thought=False)
    cand = SimpleNamespace(content=SimpleNamespace(parts=[part]),
                           finish_reason=SimpleNamespace(name=finish) if finish else None)
    return SimpleNamespace(candidates=[cand], usage_metadata=None)


class ClientGia:
    """Client stream giả. `kich_ban` có một phần tử cho mỗi lượt gọi THẬT (lượt giả 503 không tới đây):
      · một exception ⇒ ném ngay khi mở stream;
      · một list ⇒ phát lần lượt; gặp exception thì ném, gặp `TREO` thì treo mãi.
    """

    def __init__(self, kich_ban: list):
        self.goi: list[tuple[str, object]] = []    # (model, config) của từng lượt
        self._kich_ban = iter(kich_ban)
        self.aio = SimpleNamespace(models=SimpleNamespace(generate_content_stream=self._mo))

    async def _mo(self, *, model, contents, config):
        self.goi.append((model, config))
        kb = next(self._kich_ban)
        if isinstance(kb, BaseException):
            raise kb

        async def gen():
            for x in kb:
                if isinstance(x, BaseException):
                    raise x
                if x == TREO:
                    await asyncio.Event().wait()   # không dùng asyncio.sleep: nó đã bị giả
                yield x

        return gen()


def dung_client(monkeypatch, kich_ban: list) -> ClientGia:
    c = ClientGia(kich_ban)
    monkeypatch.setattr(llm_pool, "get_client", lambda key: c)
    return c


async def chay(**kw) -> list[dict]:
    return [e async for e in answering.stream_answer("cau hoi", "", **kw)]


def loai(events: list[dict], t: str) -> list[dict]:
    return [e for e in events if e["type"] == t]


# ---------------------------------------------------------------------------
# Hồi quy thời gian chờ
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("so_key", [1, 2, 3, 5])
async def test_503_lien_tuc_luon_4_luot_cho_4s(monkeypatch, ngu_gia, so_key):
    """🚨 Thang cũ ra 3/6/9/15 lượt và chờ 9/24/36/60s với 1/2/3/5 key (bảng căn cứ D3). Giờ không
    phụ thuộc số key."""
    use_gemini_keys(monkeypatch, *[f"k{i}" for i in range(so_key)])
    monkeypatch.setenv("GEMINI_FAKE_503", "99")

    events = await chay()

    assert [e["model"] for e in loai(events, "_model")] == [FLASH, FLASH, LITE, LITE]
    assert [e["delay"] for e in loai(events, "retry")] == [2, 2]
    assert ngu_gia == [2, 2]
    assert [e["message"] for e in loai(events, "error")] == [QUA_TAI]
    assert events[-1]["type"] == "_meta"
    assert events[-1]["model"] == LITE


async def test_fake_503_bang_2_thi_tra_loi_bang_model_du_phong(monkeypatch, ngu_gia):
    use_gemini_keys(monkeypatch, "k0")
    monkeypatch.setenv("GEMINI_FAKE_503", "2")
    client = dung_client(monkeypatch, [[chunk("Xin "), chunk("chào", finish="STOP")]])

    events = await chay()

    assert [e["model"] for e in loai(events, "_model")] == [FLASH, FLASH, LITE]
    assert [e["delay"] for e in loai(events, "retry")] == [2]
    assert "".join(e["text"] for e in loai(events, "delta")) == "Xin chào"
    assert not loai(events, "error")
    assert [m for m, _ in client.goi] == [LITE]           # hai lượt giả không gọi client
    assert events[-1]["model"] == LITE
    assert events[-1]["finish_reason"] == "STOP"


async def test_thanh_cong_ngay_khong_retry(monkeypatch, ngu_gia):
    use_gemini_keys(monkeypatch, "k0")
    monkeypatch.delenv("GEMINI_FAKE_503", raising=False)
    dung_client(monkeypatch, [[chunk("ok", finish="STOP")]])

    events = await chay()

    assert [(e["model"], e["key_idx"]) for e in loai(events, "_model")] == [(FLASH, 0)]
    assert not loai(events, "retry") and not loai(events, "error")
    assert ngu_gia == []


async def test_luot_sinh_khong_lay_slot_nao(monkeypatch, ngu_gia, ghi_slot):
    """Lượt sinh không thuộc nhóm trần nào; cổng chat (chưa làm) sẽ là giới hạn duy nhất."""
    use_gemini_keys(monkeypatch, "k0")
    monkeypatch.delenv("GEMINI_FAKE_503", raising=False)
    dung_client(monkeypatch, [[chunk("ok", finish="STOP")]])

    await chay()

    assert ghi_slot == []


# ---------------------------------------------------------------------------
# Chỉ thử lại khi chưa ra chữ
# ---------------------------------------------------------------------------

async def test_hong_sau_khi_da_ra_chu_thi_khong_thu_lai(monkeypatch, ngu_gia):
    use_gemini_keys(monkeypatch, "k0")
    monkeypatch.delenv("GEMINI_FAKE_503", raising=False)
    client = dung_client(monkeypatch, [[chunk("Một nửa"), LOI_503]])

    events = await chay()

    assert len(loai(events, "_model")) == 1
    assert len(client.goi) == 1
    assert not loai(events, "retry")
    assert [e["text"] for e in loai(events, "delta")] == ["Một nửa"]
    assert [e["message"] for e in loai(events, "error")] == ["Câu trả lời bị ngắt giữa chừng do AI quá tải."]
    # Không thử lại, nhưng key vẫn bị phạt như mọi lượt 503 khác.
    assert llm_pool._is_resting(0, FLASH, time.monotonic())


async def test_chunk_rong_truoc_chu_dau_van_duoc_thu_lai(monkeypatch, ngu_gia):
    """Chunk đầu không có chữ (chỉ usage) thì chưa có gì chảy ra ngoài ⇒ vẫn được thử lại."""
    use_gemini_keys(monkeypatch, "k0")
    monkeypatch.delenv("GEMINI_FAKE_503", raising=False)
    dung_client(monkeypatch, [[chunk(""), LOI_503], [chunk("ok", finish="STOP")]])

    events = await chay()

    assert [e["model"] for e in loai(events, "_model")] == [FLASH, FLASH]
    assert [e["delay"] for e in loai(events, "retry")] == [2]
    assert not loai(events, "error")


# ---------------------------------------------------------------------------
# Hạn tới chunk đầu (TTFT) và timeout HTTP
# ---------------------------------------------------------------------------

async def test_treo_truoc_chunk_dau_thi_sang_model_du_phong_ngay(monkeypatch, ngu_gia):
    use_gemini_keys(monkeypatch, "k0")
    monkeypatch.delenv("GEMINI_FAKE_503", raising=False)
    monkeypatch.setattr(answering, "STREAM_TTFT_TIMEOUT_S", 0.05)
    dung_client(monkeypatch, [[TREO], [chunk("ok", finish="STOP")]])

    events = await chay()

    assert [e["model"] for e in loai(events, "_model")] == [FLASH, LITE]
    assert not loai(events, "retry")
    assert [e["text"] for e in loai(events, "delta")] == ["ok"]


async def test_treo_hai_lan_thi_dung(monkeypatch, ngu_gia):
    use_gemini_keys(monkeypatch, "k0")
    monkeypatch.delenv("GEMINI_FAKE_503", raising=False)
    monkeypatch.setattr(answering, "STREAM_TTFT_TIMEOUT_S", 0.05)
    dung_client(monkeypatch, [[TREO], [TREO]])

    events = await chay()

    assert [e["model"] for e in loai(events, "_model")] == [FLASH, LITE]
    assert [e["message"] for e in loai(events, "error")] == [SU_CO]


async def test_luot_sinh_co_timeout_http_rieng(monkeypatch, ngu_gia):
    use_gemini_keys(monkeypatch, "k0")
    monkeypatch.delenv("GEMINI_FAKE_503", raising=False)
    client = dung_client(monkeypatch, [[chunk("ok", finish="STOP")]])

    await chay()

    assert client.goi[0][1].http_options.timeout == answering.ANSWER_HTTP_TIMEOUT_MS == 180_000
    # Hàm khớp với snapshot của eval không mang http_options: hash cấu hình sinh không đổi.
    assert answering._generation_config().http_options is None


async def test_duong_tai_lieu_thay_system_prompt_va_loi_nhac(monkeypatch, ngu_gia):
    """Panel tài liệu (migration 093) truyền lời nhắc dựng sẵn và system prompt riêng; thang, timeout giữ nguyên."""
    use_gemini_keys(monkeypatch, "k0")
    monkeypatch.delenv("GEMINI_FAKE_503", raising=False)
    client = dung_client(monkeypatch, [[chunk("ok", finish="STOP")]])
    gui: list = []
    mo_that = answering._mo_stream

    async def ghi_lai(c, model, contents, config):
        gui.append(contents)
        return await mo_that(c, model, contents, config)

    monkeypatch.setattr(answering, "_mo_stream", ghi_lai)

    events = await chay(history=[{"role": "user", "content": "câu trước [^2]"}],
                        system_instruction=answering.SYSTEM_PROMPT_DOCUMENT, user_prompt="LỜI NHẮC TÀI LIỆU")

    config = client.goi[0][1]
    assert config.system_instruction == answering.SYSTEM_PROMPT_DOCUMENT
    assert config.http_options.timeout == answering.ANSWER_HTTP_TIMEOUT_MS
    # Lịch sử vẫn đi qua `_cat_lich_su`: không có bản đồ số bền nên marker cũ bị bóc.
    assert [c.parts[0].text.strip() for c in gui[0]] == ["câu trước", "LỜI NHẮC TÀI LIỆU"]
    assert [e["text"] for e in loai(events, "delta")] == ["ok"]
    assert answering._generation_config().system_instruction == answering.SYSTEM_PROMPT


# ---------------------------------------------------------------------------
# Lời báo theo loại lỗi (D11)
# ---------------------------------------------------------------------------

async def test_500_lien_tuc_bao_su_co_tam_thoi(monkeypatch, ngu_gia):
    use_gemini_keys(monkeypatch, "k0")
    monkeypatch.delenv("GEMINI_FAKE_503", raising=False)
    dung_client(monkeypatch, [LOI_500] * 4)

    events = await chay()

    assert len(loai(events, "_model")) == 4
    assert [e["delay"] for e in loai(events, "retry")] == [1, 1]
    assert [e["message"] for e in loai(events, "error")] == [SU_CO]


async def test_key_sai_bao_loi_cau_hinh(monkeypatch, ngu_gia):
    use_gemini_keys(monkeypatch, "k0")
    monkeypatch.delenv("GEMINI_FAKE_503", raising=False)
    dung_client(monkeypatch, [KEY_SAI])

    events = await chay()

    assert len(loai(events, "_model")) == 1     # key duy nhất bị loại khỏi mọi model ⇒ hết lượt
    assert [e["message"] for e in loai(events, "error")] == [
        "Trợ giảng đang lỗi cấu hình AI. Vui lòng báo quản trị viên."]


async def test_loi_400_khong_thu_lai(monkeypatch, ngu_gia):
    use_gemini_keys(monkeypatch, "k0", "k1")
    monkeypatch.delenv("GEMINI_FAKE_503", raising=False)
    dung_client(monkeypatch, [LOI_400])

    events = await chay()

    assert len(loai(events, "_model")) == 1
    assert [e["message"] for e in loai(events, "error")] == ["Lỗi khi sinh câu trả lời."]


async def test_loi_ngoai_gemini_khong_thu_lai(monkeypatch, ngu_gia):
    use_gemini_keys(monkeypatch, "k0")
    monkeypatch.delenv("GEMINI_FAKE_503", raising=False)
    dung_client(monkeypatch, [ValueError("lỗi lập trình")])

    events = await chay()

    assert len(loai(events, "_model")) == 1
    assert [e["message"] for e in loai(events, "error")] == ["Lỗi khi sinh câu trả lời."]
    assert events[-1]["type"] == "_meta"


async def test_pool_rong_khong_goi_model(monkeypatch, ngu_gia):
    use_gemini_keys(monkeypatch)

    events = await chay()

    assert not loai(events, "_model")
    assert loai(events, "error")[0]["message"].startswith("Chưa cấu hình GEMINI_API_KEY")
