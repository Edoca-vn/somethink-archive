"""
Plan B, B3c — đọc trang scan bằng vision (`app/pdf_vision.py`): bóc kết quả chép một trang, chia vòng theo trần
trang/ngày, mỗi trang một lời gọi. Không gọi Gemini: `_call_page` và bộ đếm trong ngày đều được thay.
"""

import uuid

import pytest

from app import llm_pool, pdf_vision
from app.pdf_vision import PageReply, page_text
from tests.pdf_samples import text_pdf


# ── page_text ────────────────────────────────────────────────────────────────────────────────────


def test_boc_dau_trang():
    assert page_text("<<<PAGE 3>>>\n# Mục\nTrang ba") == "# Mục\nTrang ba"


def test_khong_co_dau_lay_ca_ket_qua():
    assert page_text("Chữ") == "Chữ"


def test_loi_dan_truoc_dau_bi_bo():
    assert page_text("Đây là nội dung:\n<<<PAGE 1>>>\nA") == "A"


def test_so_tren_dau_sai_van_lay():
    # Model tự đánh lại số, hoặc tự thêm dấu thứ hai: chỉ có một trang nên mọi dòng dấu đều bỏ.
    assert page_text("<<<PAGE 1>>>\nA\n\n<<<PAGE 2>>>\n\nB") == "A\n\nB"


def test_boc_rao_code():
    assert page_text("```markdown\n<<<PAGE 1>>>\nA\n```") == "A"
    assert page_text("```markdown\n<<<PAGE 1>>>\nA dở") == "A dở"      # thiếu rào đóng


def test_trang_trang():
    assert page_text("<<<PAGE 4>>>\n") == ""
    assert page_text("") == ""


# ── read_pages: vòng, trần, mỗi trang một lời gọi ────────────────────────────────────────────────


class _Fake:
    """Bộ đếm trong ngày + lời gọi một trang giả. Mỗi trang "đã gọi" cộng 1 vào bộ đếm, như dòng sổ thật."""

    def __init__(self, used_user=0, used_all=0, fail_pages=(), max_token_pages=()):
        self.used_user = used_user
        self.used_all = used_all
        self.fail_pages = set(fail_pages)
        self.max_token_pages = set(max_token_pages)
        self.calls: list[int] = []
        self.beats = 0

    async def used_today(self, pool, user_id):
        return self.used_user, self.used_all

    async def call_page(self, page_no, jpeg, user_id, attachment_id):
        self.calls.append(page_no)
        if page_no in self.fail_pages:
            raise llm_pool.LlmFailure(llm_pool.OVERLOAD, RuntimeError("503"))
        self.used_user += 1
        self.used_all += 1
        if page_no in self.max_token_pages:
            return PageReply(f"<<<PAGE {page_no}>>>\nlặp lặp lặp", "gemini-2.5-flash-lite", True, "MAX_TOKENS")
        return PageReply(f"<<<PAGE {page_no}>>>\nchữ trang {page_no}\n", "gemini-2.5-flash-lite", False, "STOP")

    async def heartbeat(self):
        self.beats += 1
        return True


@pytest.fixture
def fake(monkeypatch):
    def make(**kw):
        f = _Fake(**kw)
        monkeypatch.setattr(pdf_vision, "_used_today", f.used_today)
        monkeypatch.setattr(pdf_vision, "_call_page", f.call_page)
        return f
    return make


async def _read(f, pages, data=None):
    return await pdf_vision.read_pages(
        None, data or text_pdf([[] for _ in range(12)]), pages,
        user_id=uuid.uuid4(), attachment_id=uuid.uuid4(), heartbeat=f.heartbeat,
    )


async def test_moi_trang_mot_loi_goi_chia_vong_4_trang(fake):
    f = fake()

    r = await _read(f, [1, 2, 3, 4, 5, 6])

    assert f.calls == [1, 2, 3, 4, 5, 6]
    assert r.pages == {p: f"chữ trang {p}" for p in range(1, 7)}
    assert r.skipped == {} and r.models == ["gemini-2.5-flash-lite"]
    assert f.beats == 2 and not r.lease_lost                # heartbeat sau mỗi vòng
    assert [c["page"] for c in r.calls] == [1, 2, 3, 4, 5, 6]


async def test_tran_nguoi_thu_vong_roi_dung(fake, monkeypatch):
    monkeypatch.setattr(pdf_vision, "PAGES_PER_USER_DAY", 6)
    f = fake(used_user=3)

    r = await _read(f, [1, 2, 3, 4, 5])

    assert f.calls == [1, 2, 3]                       # chỉ còn 3 trang trong ngày
    assert r.skipped == {"vision_user_day": [4, 5]}


async def test_tran_toan_he_dung_ngay(fake, monkeypatch):
    monkeypatch.setattr(pdf_vision, "PAGES_GLOBAL_DAY", 500)
    f = fake(used_all=500)

    r = await _read(f, [1, 2])

    assert f.calls == []
    assert r.skipped == {"vision_global_day": [1, 2]}
    assert f.beats == 0


async def test_trang_hong_thi_bo_trang_do_trang_khac_van_chay(fake):
    f = fake(fail_pages={2})

    r = await _read(f, [1, 2, 3, 4, 5])

    assert f.calls == [1, 2, 3, 4, 5]
    assert r.skipped == {"vision_failed": [2]}
    assert r.pages == {p: f"chữ trang {p}" for p in (1, 3, 4, 5)}
    assert r.calls[1] == {"page": 2, "error": llm_pool.OVERLOAD}


async def test_trang_cham_tran_token_bi_bo_ca_trang(fake):
    f = fake(max_token_pages={1})

    r = await _read(f, [1, 2])

    assert r.skipped == {"vision_truncated": [1]}
    assert r.pages == {2: "chữ trang 2"}
    assert r.calls[0]["max_tokens"] is True and "lặp" in r.calls[0]["text"]     # vẫn giữ để soát lại


async def test_mat_lease_thi_dung(fake):
    f = fake()

    async def mat():
        return False

    f.heartbeat = mat
    r = await _read(f, [1, 2, 3, 4, 5, 6])

    assert f.calls == [1, 2, 3, 4]
    assert r.lease_lost


async def test_loi_bat_ngo_lan_len_noi_goi(fake, monkeypatch):
    f = fake()

    async def hong(page_no, jpeg, user_id, attachment_id):
        raise RuntimeError("lỗi lập trình")

    monkeypatch.setattr(pdf_vision, "_call_page", hong)
    with pytest.raises(ExceptionGroup):
        await _read(f, [1, 2])
