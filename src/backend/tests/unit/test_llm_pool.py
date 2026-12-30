"""
Test cho `app/llm_pool.py` — vòng xoay key, cooldown theo loại lỗi, thang hạ cấp model.

Không gọi Gemini: mọi thứ ở đây là hàm thuần trên env + đồng hồ + hai dict trạng thái. Đó cũng là lý
do module được tách ra khỏi `answering.py` — phần quyết định "thử key nào tiếp" phải kiểm được mà
không cần mạng.

🚨 `llm_pool` giữ trạng thái ở module-level, nên MỌI test phải chạy sau `reset_state()` — fixture
`sach` lo việc đó. Thiếu nó thì thứ tự chạy test quyết định kết quả, và ca hỏng sẽ chỉ hiện ra khi
chạy cả bộ chứ không khi chạy một mình.
"""

import asyncio
import itertools
import time

import httpx
import pytest
from google.genai import errors

from app import llm_pool


MODELS = ["gemini-2.5-flash", "gemini-2.5-flash-lite"]
TEN = {"gemini-2.5-flash": "flash", "gemini-2.5-flash-lite": "lite"}


@pytest.fixture(autouse=True)
def sach(monkeypatch):
    """Xoá mọi biến key khỏi env + reset trạng thái, trước VÀ sau mỗi test."""
    for name in ["GEMINI_API_KEY", "GEMINI_API_KEY_POOL"] + [f"GEMINI_API_KEY_{i}" for i in range(1, 10)]:
        monkeypatch.delenv(name, raising=False)
    llm_pool.reset_state()
    yield
    llm_pool.reset_state()


def dat_keys(monkeypatch, *keys: str) -> None:
    monkeypatch.setenv("GEMINI_API_KEY_POOL", ",".join(keys))
    llm_pool.reset_state()


# ---------------------------------------------------------------------------
# collect_keys
# ---------------------------------------------------------------------------

def test_collect_keys_doc_ca_ba_dang(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k0")
    monkeypatch.setenv("GEMINI_API_KEY_1", "k1")
    monkeypatch.setenv("GEMINI_API_KEY_POOL", "k2, k3")
    assert llm_pool.collect_keys() == ["k0", "k1", "k2", "k3"]


def test_collect_keys_bo_trung_va_giu_thu_tu(monkeypatch):
    """Khai `GEMINI_API_KEY` rồi khai lại chính nó trong `_POOL` không được ăn hai suất."""
    monkeypatch.setenv("GEMINI_API_KEY", "k0")
    monkeypatch.setenv("GEMINI_API_KEY_POOL", "k1,k0,k1")
    assert llm_pool.collect_keys() == ["k0", "k1"]


def test_collect_keys_bo_o_trong(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY_POOL", " , ,k1, ")
    assert llm_pool.collect_keys() == ["k1"]


# ---------------------------------------------------------------------------
# classify_error
# ---------------------------------------------------------------------------

class LoiCoMa(Exception):
    """Giả `APIError` của SDK: có thuộc tính `.code`."""

    def __init__(self, code: int, message: str = ""):
        super().__init__(message or f"loi {code}")
        self.code = code


def loi_sdk(code: int, status: str, message: str, reason: str = "") -> errors.APIError:
    """`APIError` THẬT của google-genai, dựng từ body JSON giống Gemini trả về."""
    body = {"error": {"code": code, "status": status, "message": message}}
    if reason:
        body["error"]["details"] = [{"reason": reason}]
    return errors.APIError(code, body)


LOI_503 = loi_sdk(503, "UNAVAILABLE", "The model is overloaded. Please try again later.")
LOI_429 = loi_sdk(429, "RESOURCE_EXHAUSTED", "Quota exceeded for metric generate_content_requests")
LOI_500 = loi_sdk(500, "INTERNAL", "Internal error encountered.")
LOI_400 = loi_sdk(400, "INVALID_ARGUMENT", "Request contains an invalid argument.")
KEY_SAI = loi_sdk(400, "INVALID_ARGUMENT", "API key not valid. Please pass a valid API key.", "API_KEY_INVALID")


@pytest.mark.parametrize("loi, mong_doi", [
    (LoiCoMa(429), llm_pool.RATE_LIMIT),
    (Exception("429 RESOURCE_EXHAUSTED. quota exceeded"), llm_pool.RATE_LIMIT),
    (LOI_429, llm_pool.RATE_LIMIT),
    (LoiCoMa(503), llm_pool.OVERLOAD),
    (Exception("503 UNAVAILABLE"), llm_pool.OVERLOAD),
    (llm_pool.Simulated503(), llm_pool.OVERLOAD),
    (LOI_503, llm_pool.OVERLOAD),
    (LoiCoMa(403, "PERMISSION_DENIED"), llm_pool.KEY_REJECTED),
    (Exception("API key not valid"), llm_pool.KEY_REJECTED),
    (KEY_SAI, llm_pool.KEY_REJECTED),
    (loi_sdk(403, "PERMISSION_DENIED", "Your project has been denied access. Please contact support."),
     llm_pool.KEY_REJECTED),
    (LOI_500, llm_pool.SERVER_ERROR),
    (loi_sdk(504, "DEADLINE_EXCEEDED", "Deadline expired before operation could complete."),
     llm_pool.SERVER_ERROR),
    (httpx.ReadTimeout("read timed out"), llm_pool.SERVER_ERROR),
    (httpx.ConnectError("connection refused"), llm_pool.SERVER_ERROR),
    (TimeoutError(), llm_pool.SERVER_ERROR),
    (asyncio.TimeoutError(), llm_pool.SERVER_ERROR),
    (LOI_400, llm_pool.OTHER),
    (Exception("schema khong hop le"), llm_pool.OTHER),
])
def test_phan_loai_loi(loi, mong_doi):
    assert llm_pool.classify_error(loi) == mong_doi


@pytest.mark.parametrize("loi", [
    loi_sdk(400, "INVALID_ARGUMENT", "The input token count 40135 exceeds the maximum number of tokens allowed"),
    Exception("400 INVALID_ARGUMENT. token count 40135"),
])
def test_ma_nam_giua_thong_diep_khong_duoc_tinh(loi):
    """🚨 Lỗi gốc: "40135" chứa "401" ⇒ bản cũ xếp KEY_REJECTED, phạt nhầm key 10 phút."""
    assert llm_pool.classify_error(loi) == llm_pool.OTHER


def test_400_co_so_503_khong_phai_qua_tai():
    """Bản cũ dò `"503" in str(e)` ⇒ `documents._call_with_retry` thử lại nhầm một lỗi 400."""
    loi = loi_sdk(400, "INVALID_ARGUMENT", "Unsupported MIME type at part 503")
    assert llm_pool.classify_error(loi) == llm_pool.OTHER
    assert llm_pool.classify_error(LOI_503) == llm_pool.OVERLOAD
    assert llm_pool.classify_error(llm_pool.Simulated503()) == llm_pool.OVERLOAD


def test_429_thang_truoc_503_du_thong_diep_chua_chuoi_503():
    """🚨 Thứ tự xét là một phần của định nghĩa: 429 xét trước mọi loại khác."""
    loi = LoiCoMa(429, "Too Many Requests — xem https://ai.google.dev/err/503")
    assert llm_pool.classify_error(loi) == llm_pool.RATE_LIMIT


# ---------------------------------------------------------------------------
# note_failure + cooldown
# ---------------------------------------------------------------------------

def test_429_chi_phat_dung_cap_key_model(monkeypatch):
    """Hết quota `flash` của key a KHÔNG được kéo theo `flash-lite` của chính key đó."""
    dat_keys(monkeypatch, "a", "b")
    assert llm_pool.note_failure(llm_pool.Attempt(MODELS[0], "a", 0), LoiCoMa(429)) == llm_pool.RATE_LIMIT

    now = time.monotonic()
    # (flash, a) chỉ xuống cuối hàng của flash; (flash-lite, a) vẫn đứng đầu hàng của nó.
    assert llm_pool._key_order(MODELS[0], 0, now) == [1, 0]
    assert llm_pool._key_order(MODELS[1], 0, now) == [0, 1]


def test_key_hong_phat_ca_key_moi_model(monkeypatch):
    dat_keys(monkeypatch, "a", "b")
    a_flash = llm_pool.Attempt(MODELS[0], "a", 0)
    assert llm_pool.note_failure(a_flash, Exception("API key not valid")) == llm_pool.KEY_REJECTED

    now = time.monotonic()
    # Key a xuống cuối ở CẢ HAI model.
    assert llm_pool._key_order(MODELS[0], 0, now) == [1, 0]
    assert llm_pool._key_order(MODELS[1], 0, now) == [1, 0]


def test_mot_key_503_khong_day_request_sau_xuong_flash_lite(monkeypatch):
    """Bản đầu xếp lượt nghỉ dưới cả model dự phòng: 1 key + một lần 503 ⇒ 20s sau mọi request mở bằng lite."""
    dat_keys(monkeypatch, "a")
    llm_pool.note_failure(llm_pool.Attempt(MODELS[0], "a", 0), LOI_503)

    assert TEN[llm_pool.Ladder(MODELS).first().model] == "flash"


def test_loi_server_khong_phat_va_khong_xoa_phat_cu(monkeypatch):
    dat_keys(monkeypatch, "a")
    a_flash = llm_pool.Attempt(MODELS[0], "a", 0)
    assert llm_pool.note_failure(a_flash, LOI_500) == llm_pool.SERVER_ERROR
    assert not llm_pool._is_resting(0, MODELS[0], time.monotonic())

    llm_pool.note_failure(a_flash, LoiCoMa(429))
    llm_pool.note_failure(a_flash, LOI_500)      # 500 ngay sau 429 không được rút ngắn 60s quota
    llm_pool.note_failure(a_flash, LOI_503)      # 503 (20s) cũng vậy
    con_lai = llm_pool._resting_until[(0, MODELS[0])] - time.monotonic()
    assert con_lai > llm_pool.OVERLOAD_COOLDOWN_S


def test_loi_khac_khong_phat_gi(monkeypatch):
    """Lỗi lập trình lặp lại y hệt trên mọi key — phạt key chỉ che mất nguyên nhân thật."""
    dat_keys(monkeypatch, "a", "b")
    a_flash = llm_pool.Attempt(MODELS[0], "a", 0)
    assert llm_pool.note_failure(a_flash, Exception("schema khong hop le")) == llm_pool.OTHER
    assert not llm_pool._resting_until
    assert not llm_pool._key_resting_until


def test_luot_dang_nghi_bi_day_xuong_cuoi_chu_khong_bi_loai(monkeypatch):
    """🚨 Cả pool đang nghỉ thì vẫn phải còn lượt thử — cooldown chỉ là phỏng đoán."""
    dat_keys(monkeypatch, "a", "b")
    for m in MODELS:
        for i, k in enumerate(("a", "b")):
            llm_pool.note_failure(llm_pool.Attempt(m, k, i), LoiCoMa(429))

    now = time.monotonic()
    for m in MODELS:
        assert sorted(llm_pool._key_order(m, 0, now)) == [0, 1]     # không mất key nào
    assert llm_pool.Ladder(MODELS).first() is not None


def test_cooldown_het_han_thi_tro_lai_hang_san_sang(monkeypatch):
    dat_keys(monkeypatch, "a", "b")
    llm_pool.note_failure(llm_pool.Attempt(MODELS[0], "a", 0), LoiCoMa(429))

    assert llm_pool._key_order(MODELS[0], 0, time.monotonic()) == [1, 0]
    # Đẩy đồng hồ vượt QUOTA_COOLDOWN_S thay vì `sleep(60)`.
    sau = time.monotonic() + llm_pool.QUOTA_COOLDOWN_S + 1
    assert llm_pool._key_order(MODELS[0], 0, sau) == [0, 1]


# ---------------------------------------------------------------------------
# is_degraded
# ---------------------------------------------------------------------------

def test_is_degraded():
    assert not llm_pool.is_degraded(llm_pool.Attempt(MODELS[0], "a", 0), MODELS)
    assert llm_pool.is_degraded(llm_pool.Attempt(MODELS[1], "a", 0), MODELS)


# ---------------------------------------------------------------------------
# get_client
# ---------------------------------------------------------------------------

def test_get_client_co_timeout_va_khong_bat_retry_cua_sdk(monkeypatch):
    """🚨 `retry_options` của SDK lồng vào thang 4 lượt thành tối đa 20 lời gọi — không bao giờ đặt."""
    from google import genai

    da_tao: list[dict] = []

    class ClientGia:
        def __init__(self, **kw):
            da_tao.append(kw)

    monkeypatch.setattr(genai, "Client", ClientGia)
    c = llm_pool.get_client("k")
    assert llm_pool.get_client("k") is c          # cache theo key
    assert len(da_tao) == 1
    opts = da_tao[0]["http_options"]
    assert da_tao[0]["api_key"] == "k"
    assert opts.timeout == 120_000
    assert opts.retry_options is None


# ---------------------------------------------------------------------------
# Ladder — luật ở `Ladder.on_failure`
# ---------------------------------------------------------------------------

def chuoi(ladder: llm_pool.Ladder, loi) -> tuple[str, str, float]:
    """Chạy thang tới khi dừng. `loi`: một exception cho mọi lượt, hoặc list theo từng lượt.

    Trả (chuỗi lượt dạng "flash#a → 2s → flash#b", loại lỗi cuối, tổng chờ) — cùng ký hiệu với bảng D3.
    """
    nguon = iter(loi) if isinstance(loi, list) else itertools.repeat(loi)
    phan: list[str] = []
    a = ladder.first()
    kind = ""
    while a is not None:
        phan.append(f"{TEN[a.model]}#{a.api_key}")
        nxt = ladder.on_failure(a, next(nguon))
        if nxt.wait_s:
            phan.append(f"{nxt.wait_s:g}s")
        a, kind = nxt.attempt, nxt.kind
    return " → ".join(phan), kind, ladder.total_wait_s


@pytest.mark.parametrize("keys, loi, mong_doi, kind, cho", [
    (["a"], LOI_503, "flash#a → 2s → flash#a → lite#a → 2s → lite#a", llm_pool.OVERLOAD, 4),
    (["a"], LOI_429, "flash#a → lite#a", llm_pool.RATE_LIMIT, 0),
    (["a", "b", "c"], LOI_503, "flash#a → 2s → flash#b → lite#a → 2s → lite#b", llm_pool.OVERLOAD, 4),
    (["a", "b", "c", "d", "e"], LOI_429, "flash#a → flash#b → flash#c → lite#a", llm_pool.RATE_LIMIT, 0),
    (["a"], KEY_SAI, "flash#a", llm_pool.KEY_REJECTED, 0),
    (["a", "b"], LOI_400, "flash#a", llm_pool.OTHER, 0),
    (["a"], TimeoutError(), "flash#a → lite#a", llm_pool.SERVER_ERROR, 0),
    (["a", "b", "c"], [LOI_503, TimeoutError(), TimeoutError()], "flash#a → 2s → flash#b → lite#a",
     llm_pool.SERVER_ERROR, 2),
], ids=["1key-503", "1key-429", "3key-503", "5key-429", "key-sai", "400", "treo", "503-roi-treo"])
def test_bang_ket_qua_d3(monkeypatch, keys, loi, mong_doi, kind, cho):
    dat_keys(monkeypatch, *keys)
    assert chuoi(llm_pool.Ladder(MODELS), loi) == (mong_doi, kind, cho)


@pytest.mark.parametrize("so_key", [1, 2, 3, 5])
def test_so_luot_va_thoi_gian_cho_khong_phu_thuoc_so_key(monkeypatch, so_key):
    """Đối chứng bảng căn cứ D3: thang cũ ra 3/6/9/15 lượt, chờ 9/24/36/60s."""
    dat_keys(monkeypatch, *[f"k{i}" for i in range(so_key)])
    ladder = llm_pool.Ladder(MODELS)
    _, _, cho = chuoi(ladder, LOI_503)
    assert ladder.attempts_made <= 4
    assert cho <= 4


def test_500_cho_1s_thay_vi_2s(monkeypatch):
    dat_keys(monkeypatch, "a")
    assert chuoi(llm_pool.Ladder(MODELS), LOI_500)[0] == "flash#a → 1s → flash#a → lite#a → 1s → lite#a"


def test_mat_ket_noi_khong_phai_qua_gio(monkeypatch):
    """ConnectError hỏng ngay, không tốn thời gian ⇒ đi luật SERVER_ERROR thường, được thử lại cùng model."""
    dat_keys(monkeypatch, "a")
    duong, kind, _ = chuoi(llm_pool.Ladder(MODELS), httpx.ConnectError("refused"))
    assert duong == "flash#a → 1s → flash#a → lite#a → 1s → lite#a"
    assert kind == llm_pool.SERVER_ERROR


def test_httpx_read_timeout_la_qua_gio(monkeypatch):
    dat_keys(monkeypatch, "a")
    assert chuoi(llm_pool.Ladder(MODELS), httpx.ReadTimeout("slow")) == ("flash#a → lite#a", llm_pool.SERVER_ERROR, 0)


def test_qua_gio_mot_model_thi_dung_ngay(monkeypatch):
    """Embed chỉ có một model: treo một lần là báo lỗi, không thử lần hai — kể cả khi còn key khác."""
    dat_keys(monkeypatch, "a", "b")
    ladder = llm_pool.Ladder(["gemini-embedding-001"])
    nxt = ladder.on_failure(ladder.first(), TimeoutError())
    assert nxt.attempt is None
    assert nxt.kind == llm_pool.SERVER_ERROR


def test_qua_gio_lan_hai_thi_dung_du_con_model(monkeypatch):
    dat_keys(monkeypatch, "a")
    ladder = llm_pool.Ladder(["m1", "m2", "m3"])
    a = ladder.first()
    a = ladder.on_failure(a, TimeoutError()).attempt
    assert a is not None and a.model == "m2"
    assert ladder.on_failure(a, httpx.ReadTimeout("slow")).attempt is None


def test_key_bi_tu_choi_bi_loai_khoi_moi_model(monkeypatch):
    dat_keys(monkeypatch, "a", "b")
    duong, kind, _ = chuoi(llm_pool.Ladder(MODELS), [KEY_SAI, LOI_429, LOI_429])
    assert duong == "flash#a → flash#b → lite#b"
    assert kind == llm_pool.RATE_LIMIT


def test_moi_key_deu_sai_thi_dung_khong_xuong_model_du_phong(monkeypatch):
    dat_keys(monkeypatch, "a", "b")
    assert chuoi(llm_pool.Ladder(MODELS), KEY_SAI)[0] == "flash#a → flash#b"


def test_tran_so_luot(monkeypatch):
    dat_keys(monkeypatch, "a")
    ladder = llm_pool.Ladder(["gemini-2.5-flash"], max_attempts=2)
    assert chuoi(ladder, LOI_503)[0] == "flash#a → 2s → flash#a"
    assert ladder.attempts_made == 2


def test_tran_tong_thoi_gian_cho(monkeypatch):
    monkeypatch.setattr(llm_pool, "MAX_TOTAL_WAIT_S", 3.0)
    dat_keys(monkeypatch, "a")
    # Lần chờ 2s thứ hai sẽ đưa tổng lên 4s > 3s ⇒ dừng thay vì ngủ.
    assert chuoi(llm_pool.Ladder(MODELS), LOI_503) == ("flash#a → 2s → flash#a → lite#a", llm_pool.OVERLOAD, 2)


def test_models_lap_thi_bao_loi():
    """`[MODEL, MODEL, FALLBACK_MODEL]` là mẹo của thang cũ — thang mới tự thử lại cùng model."""
    with pytest.raises(ValueError):
        llm_pool.Ladder(["gemini-2.5-flash", "gemini-2.5-flash", "gemini-2.5-flash-lite"])


def test_pool_rong_thi_khong_co_luot_dau():
    assert llm_pool.Ladder(MODELS).first() is None


def test_moi_loi_goi_bat_dau_o_key_ke_tiep(monkeypatch):
    dat_keys(monkeypatch, "a", "b", "c")
    assert [llm_pool.Ladder(MODELS).first().api_key for _ in range(4)] == ["a", "b", "c", "a"]


def test_ladder_ne_key_dang_nghi_tu_loi_goi_truoc(monkeypatch):
    dat_keys(monkeypatch, "a", "b")
    llm_pool.note_failure(llm_pool.Attempt(MODELS[0], "a", 0), LOI_429)
    first = llm_pool.Ladder(MODELS).first()        # vòng xoay bắt đầu ở a, nhưng a đang nghỉ ở flash
    assert (TEN[first.model], first.api_key) == ("flash", "b")


def test_fake_503_chi_ap_khi_bat_gia_lap(monkeypatch):
    dat_keys(monkeypatch, "a")
    monkeypatch.setenv("GEMINI_FAKE_503", "2")

    ladder = llm_pool.Ladder(MODELS, simulate_overload=True)
    a = ladder.first()
    gia = [ladder.fake_503]
    for _ in range(2):
        a = ladder.on_failure(a, llm_pool.Simulated503()).attempt
        gia.append(ladder.fake_503)
    assert gia == [True, True, False]

    khong_bat = llm_pool.Ladder(MODELS)
    khong_bat.first()
    assert not khong_bat.fake_503


# ---------------------------------------------------------------------------
# call_with_pool
# ---------------------------------------------------------------------------

def fn_hong(loi_theo_luot: list, ket_qua="ok"):
    """`fn(client, model)` ném lần lượt các lỗi trong list, hết list thì trả `ket_qua`. Ghi lại mọi lượt gọi."""
    goi: list[tuple[str, str]] = []
    nguon = iter(loi_theo_luot)

    async def fn(client, model):
        goi.append((client, TEN.get(model, model)))
        loi = next(nguon, None)
        if loi is not None:
            raise loi
        return ket_qua

    return fn, goi


async def test_call_with_pool_tra_ket_qua_sau_khi_thu_lai(monkeypatch, ngu_gia):
    dat_keys(monkeypatch, "a", "b")
    fn, goi = fn_hong([LOI_429, LOI_503])
    assert await llm_pool.call_with_pool(MODELS, fn) == "ok"
    # 429 ⇒ đổi key, không chờ. 503 lần 1 ở flash, hết key chưa thử ⇒ chờ 2s rồi thử lại chính key b.
    assert goi == [("client-a", "flash"), ("client-b", "flash"), ("client-b", "flash")]
    assert ngu_gia == [2]


async def test_call_with_pool_het_luot_nem_llm_failure(monkeypatch, ngu_gia):
    dat_keys(monkeypatch, "a")
    da_bao: list[float] = []

    async def on_wait(s):
        da_bao.append(s)

    fn, goi = fn_hong([LOI_503] * 10)
    with pytest.raises(llm_pool.LlmFailure) as ei:
        await llm_pool.call_with_pool(MODELS, fn, on_wait=on_wait)
    assert ei.value.kind == llm_pool.OVERLOAD
    assert ei.value.cause is LOI_503 and ei.value.__cause__ is LOI_503
    assert len(goi) == 4
    assert ngu_gia == [2, 2]
    assert da_bao == [2, 2]


async def test_call_with_pool_loi_other_khong_thu_lai(monkeypatch, ngu_gia):
    dat_keys(monkeypatch, "a", "b")
    fn, goi = fn_hong([LOI_400])
    with pytest.raises(llm_pool.LlmFailure) as ei:
        await llm_pool.call_with_pool(MODELS, fn)
    assert ei.value.kind == llm_pool.OTHER
    assert len(goi) == 1


async def test_call_with_pool_loi_ngoai_gemini_di_thang_ra(monkeypatch, ngu_gia):
    """Parse JSON hỏng, lỗi lập trình: không bọc, không thử lại, không phạt key."""
    dat_keys(monkeypatch, "a", "b")
    fn, goi = fn_hong([ValueError("json hong")])
    with pytest.raises(ValueError):
        await llm_pool.call_with_pool(MODELS, fn)
    assert len(goi) == 1
    assert not llm_pool._resting_until and not llm_pool._key_resting_until


async def test_call_with_pool_pool_rong(ngu_gia):
    fn, goi = fn_hong([])
    with pytest.raises(llm_pool.LlmFailure) as ei:
        await llm_pool.call_with_pool(MODELS, fn)
    assert ei.value.kind == llm_pool.OTHER
    assert goi == []


async def test_call_with_pool_attempt_timeout_sang_model_ke(monkeypatch):
    """Không patch `asyncio.sleep`: lượt treo phải bị `wait_for` cắt thật."""
    monkeypatch.setattr(llm_pool, "get_client", lambda key: f"client-{key}")
    dat_keys(monkeypatch, "a")
    goi: list[str] = []

    async def fn(client, model):
        goi.append(TEN[model])
        if model == MODELS[0]:
            await asyncio.Event().wait()      # treo mãi
        return "ok"

    assert await llm_pool.call_with_pool(MODELS, fn, attempt_timeout_s=0.05) == "ok"
    assert goi == ["flash", "lite"]


async def test_call_with_pool_gia_lap_503_chi_khi_bat(monkeypatch, ngu_gia):
    dat_keys(monkeypatch, "a")
    monkeypatch.setenv("GEMINI_FAKE_503", "1")

    fn, goi = fn_hong([])
    assert await llm_pool.call_with_pool(MODELS, fn, simulate_overload=True) == "ok"
    assert goi == [("client-a", "flash")]      # lượt 1 giả 503 không gọi fn; lượt 2 gọi thật
    assert ngu_gia == [2]

    fn, goi = fn_hong([])
    assert await llm_pool.call_with_pool(MODELS, fn) == "ok"
    assert len(goi) == 1
    assert ngu_gia == [2]                       # không bật thì không giả lập, không ngủ thêm
