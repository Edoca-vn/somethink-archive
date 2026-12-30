"""
Test cho `llm_pool.llm_slot` và tham số `slot` của `call_with_pool` — trần số lời gọi Gemini chạy cùng
lúc theo nhóm.

Không gọi Gemini: `fn(client, model)` là hàm giả, chặn bằng `asyncio.Event` để giữ nhiều lời gọi "đang
chạy" cùng lúc. Phần lớn test KHÔNG dùng `ngu_gia`, vì `asyncio.sleep` giả không nhường event loop — mà
các ca ở đây cần các task khác chạy xen vào.
"""

import asyncio
import logging

import pytest
from google.genai import errors

from app import llm_pool
from tests.conftest import use_gemini_keys

MODELS = ["gemini-2.5-flash", "gemini-2.5-flash-lite"]
EMBED = ["gemini-embedding-001"]
LOI_503 = errors.APIError(503, {"error": {"code": 503, "status": "UNAVAILABLE", "message": "overloaded"}})


@pytest.fixture(autouse=True)
def pool_mot_key(monkeypatch):
    """Một key, client giả, env trần về mặc định."""
    for name in llm_pool._SLOT_ENV.values():
        monkeypatch.delenv(name, raising=False)
    use_gemini_keys(monkeypatch, "a")
    monkeypatch.setattr(llm_pool, "get_client", lambda key: f"client-{key}")


def tra(ket_qua="ok"):
    """`fn(client, model)` trả ngay `ket_qua`."""
    async def fn(client, model):
        return ket_qua
    return fn


async def cho_toi(dieu_kien, so_vong: int = 100) -> None:
    """Nhường event loop tới khi `dieu_kien()` đúng."""
    for _ in range(so_vong):
        if dieu_kien():
            return
        await asyncio.sleep(0)
    raise AssertionError("điều kiện không bao giờ đúng")


async def test_tran_n_loi_goi_cung_luc(monkeypatch):
    monkeypatch.setenv("LLM_LABEL_MAX_INFLIGHT", "2")
    dang_chay = cao_nhat = 0
    mo = asyncio.Event()

    async def fn(client, model):
        nonlocal dang_chay, cao_nhat
        dang_chay += 1
        cao_nhat = max(cao_nhat, dang_chay)
        await mo.wait()
        dang_chay -= 1
        return "ok"

    tasks = [asyncio.create_task(llm_pool.call_with_pool(MODELS, fn, slot="label")) for _ in range(3)]
    await cho_toi(lambda: dang_chay == 2)
    for _ in range(10):
        await asyncio.sleep(0)
    assert dang_chay == 2          # lời gọi thứ ba đang xếp hàng, chưa vào `fn`

    mo.set()
    assert await asyncio.gather(*tasks) == ["ok"] * 3
    assert cao_nhat == 2


async def test_nha_slot_khi_cho_giua_hai_luot(monkeypatch, ngu_gia):
    """Trần 1: A gặp 503 rồi chờ 2s. Trong lúc A chờ, B phải vào được.

    B là task tạo TRƯỚC khi A chạy, để không thừa hưởng ContextVar của A: nếu B chạy ngay trong `on_wait`
    (cùng task với A) thì nhờ "vào lại được", B lọt qua dù A còn giữ chỗ — test sẽ xanh oan.
    """
    monkeypatch.setenv("LLM_LABEL_MAX_INFLIGHT", "1")
    luot_a = iter([LOI_503, None])

    async def fn_a(client, model):
        loi = next(luot_a)
        if loi is not None:
            raise loi
        return "a"

    a_dang_cho = asyncio.Event()

    async def chay_b():
        await a_dang_cho.wait()
        return await llm_pool.call_with_pool(MODELS, tra("b"), slot="label")

    b = asyncio.create_task(chay_b())

    async def on_wait(s):
        a_dang_cho.set()
        assert await asyncio.wait_for(b, 1) == "b"

    assert await llm_pool.call_with_pool(MODELS, fn_a, slot="label", on_wait=on_wait) == "a"
    assert ngu_gia == [2]


async def test_han_moi_luot_khong_tinh_luc_cho_slot(monkeypatch):
    """B xếp hàng lâu gấp 4 lần `attempt_timeout_s` mà vẫn thành công: hạn chỉ tính lúc gọi Gemini."""
    monkeypatch.setenv("LLM_BG_MAX_INFLIGHT", "1")
    a_vao, tha = asyncio.Event(), asyncio.Event()

    async def giu_cho():
        async with llm_pool.llm_slot("bg"):
            a_vao.set()
            await tha.wait()

    a = asyncio.create_task(giu_cho())
    await a_vao.wait()
    b = asyncio.create_task(llm_pool.call_with_pool(EMBED, tra(), slot="bg", attempt_timeout_s=0.05))
    await asyncio.sleep(0.2)
    assert not b.done()

    tha.set()
    assert await b == "ok"
    await a


async def test_vao_lai_trong_cung_task_khong_treo(monkeypatch):
    monkeypatch.setenv("LLM_BG_MAX_INFLIGHT", "1")

    async def long_nhau():
        async with llm_pool.llm_slot("bg"):
            async with llm_pool.llm_slot("bg"):
                return "ok"

    assert await asyncio.wait_for(long_nhau(), 1) == "ok"
    sem, _ = llm_pool._slots["bg"]
    assert not sem.locked()        # ra khỏi khối ngoài thì chỗ đã được trả


async def test_hai_viec_nen_boc_ngoai_khong_treo():
    """Ca của plan B: `async with llm_slot("bg")` bọc một lời gọi tự lấy `bg`, hai việc song song, trần 2.

    Không cho vào lại thì mỗi việc giữ một chỗ ở khối ngoài rồi chờ chỗ thứ hai ở khối trong: treo vĩnh viễn.
    """
    vao = 0
    du_hai = asyncio.Event()

    async def fn(client, model):
        nonlocal vao
        vao += 1
        if vao == 2:
            du_hai.set()
        await du_hai.wait()
        return "ok"

    async def viec():
        async with llm_pool.llm_slot("bg"):
            return await llm_pool.call_with_pool(EMBED, fn, slot="bg")

    assert await asyncio.wait_for(asyncio.gather(viec(), viec()), 1) == ["ok", "ok"]


async def test_task_bi_huy_thi_nha_slot(monkeypatch):
    monkeypatch.setenv("LLM_LABEL_MAX_INFLIGHT", "1")
    vao = asyncio.Event()

    async def treo(client, model):
        vao.set()
        await asyncio.Event().wait()

    t = asyncio.create_task(llm_pool.call_with_pool(MODELS, treo, slot="label"))
    await vao.wait()
    t.cancel()
    with pytest.raises(asyncio.CancelledError):
        await t

    assert await asyncio.wait_for(llm_pool.call_with_pool(MODELS, tra(), slot="label"), 1) == "ok"


async def test_khong_truyen_slot_thi_khong_lay_slot():
    assert await llm_pool.call_with_pool(MODELS, tra()) == "ok"
    assert not llm_pool._slots


async def test_luot_gia_503_khong_lay_slot(monkeypatch, ngu_gia, ghi_slot):
    """GEMINI_FAKE_503=2: hai lượt đầu không gọi Gemini nên không xếp hàng; chỉ lượt thật lấy slot."""
    monkeypatch.setenv("GEMINI_FAKE_503", "2")
    assert await llm_pool.call_with_pool(MODELS, tra(), slot="label", simulate_overload=True) == "ok"
    assert ghi_slot == ["label"]


@pytest.mark.parametrize("gia_tri, mong", [("3", 3), (" 5 ", 5), ("", 2), ("0", 2), ("-1", 2), ("abc", 2)])
def test_doc_env(monkeypatch, caplog, gia_tri, mong):
    monkeypatch.setenv("LLM_BG_MAX_INFLIGHT", gia_tri)
    with caplog.at_level(logging.WARNING, logger="app.llm_pool"):
        assert llm_pool._semaphore("bg")[1] == mong
    sai = gia_tri.strip() not in ("", "3", "5")
    assert ("llm_pool.slot_env_sai" in caplog.text) == sai


async def test_chi_ghi_slot_wait_khi_phai_cho(monkeypatch, caplog):
    monkeypatch.setenv("LLM_FG_MAX_INFLIGHT", "1")
    caplog.set_level(logging.INFO, logger="app.llm_pool")
    async with llm_pool.llm_slot("fg"):
        pass
    assert "slot_wait" not in caplog.text

    a_vao, tha = asyncio.Event(), asyncio.Event()

    async def giu_cho():
        async with llm_pool.llm_slot("fg"):
            a_vao.set()
            await tha.wait()

    async def xep_hang():
        async with llm_pool.llm_slot("fg"):
            return "ok"

    a = asyncio.create_task(giu_cho())
    await a_vao.wait()
    b = asyncio.create_task(xep_hang())
    await asyncio.sleep(0.05)
    tha.set()
    assert await b == "ok"
    await a
    assert "llm_pool.slot_wait kind=fg limit=1" in caplog.text


async def test_nhom_la_bao_loi():
    with pytest.raises(ValueError):
        async with llm_pool.llm_slot("chat"):
            pass
