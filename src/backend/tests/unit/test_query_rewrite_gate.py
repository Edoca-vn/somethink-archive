"""
Cổng XUẤT XỨ của bước hiểu câu hỏi tiếp (`app/query_rewrite._cong_xuat_xu`).

Vì sao bộ này tồn tại riêng, tách khỏi `evals/rewrite_cases.py`: làn eval kia gọi Gemini thật nên
mỗi lần chạy là một lần trả tiền, và nó đo MODEL. Cổng thì là luật cứng thuần tuý — tất định, miễn
phí, chạy được mỗi commit. Đúng thứ đáng có một lưới hồi quy.

Ca gốc lấy nguyên từ hội thoại `6f01053c` (10/08/2026), là lỗi thật đã đo trên DB chứ không phải ca
bịa: người dùng hỏi về môn Tối ưu hóa ngay sau một câu về Giải tích 1, và model điền ra
`academic_year="2023-2024"` + `semester="I"` — hai giá trị không có trong câu hỏi, không có trong bộ
lọc lượt trước, và rò rỉ từ chính các ví dụ trong SYSTEM_PROMPT.

⚠ File có HAI thứ tên "cổng", đừng lẫn:
  · cổng XUẤT XỨ (`_cong_xuat_xu`) — luật cứng CÓ thẩm quyền, vứt ô model bịa ra khỏi đường xuống SQL;
  · cổng `Retrieve` (`_lay_can_tim`, migration 047) — dụng cụ đo KHÔNG có thẩm quyền, chỉ ghi lại
    xem model còn muốn tìm tài liệu nữa không. Khối test cuối file canh đúng chỗ "không thẩm quyền".
"""

import pytest

from app import llm_pool
from app.query_parse import build_catalog
from app.query_rewrite import _cong_xuat_xu, _lay_can_tim, hieu_cau_hoi_tiep
from tests.conftest import use_gemini_keys

# ── Trạng thái thật của hội thoại 6f01053c ────────────────────────────────────────────────────────
# Bộ lọc lượt 1 ("Đề thi giữa kỳ Giải tích 1 có những dạng bài nào?"). Chép nguyên hình dạng mà
# `/api/chat` trả ở event `filters`, kể cả các khoá null — cổng phải đọc đúng cái client gửi lên.
PREV_GT1 = {
    "course": {"key": "g-gt1", "code": "MAT1041", "name": "Giải tích 1"},
    "exam_type": "Giữa kỳ",
    "academic_year": None,
    "semester": None,
    "exam_code": None,
}

CAU_HOI_THAT = "Tìm cho tôi câu hỏi về tính gradient trong đề thi môn Tối ưu hóa"

# Đúng JSON model đã trả về ở lượt đó (cột `rewrite_slots`).
SLOTS_THAT = {
    "course": "Tối ưu hóa",
    "semantic": "tính gradient",
    "semester": "I",
    "exam_type": "Giữa kỳ",
    "academic_year": "2023-2024",
}

# Câu model tự viết lại ở lượt đó (cột `query_rewritten`). CHỨA SẴN hai giá trị bịa — đó chính là
# điều làm nó thành thuốc độc nếu ai đó đưa nhầm nó vào cổng.
CAU_VIET_LAI = ("Tìm câu hỏi về tính gradient trong đề thi giữa kỳ môn Tối ưu hóa "
                "năm học 2023-2024 học kỳ I")


@pytest.fixture
async def catalog(conn):
    """Danh mục môn thật, dựng từ `courses` như đúng cách app làm lúc chạy."""
    rows = await conn.fetch("SELECT code, name, COALESCE(sync_group, id) AS key FROM courses")
    return build_catalog(rows)


# ── Cổng, gọi thẳng ───────────────────────────────────────────────────────────────────────────────

async def test_bo_dung_hai_o_bia_giu_hai_o_co_xuat_xu(catalog):
    """Ca hồi quy chính. Hai ô có xuất xứ thì giữ, hai ô sinh từ hư không thì bỏ."""
    giu, bo = _cong_xuat_xu(SLOTS_THAT, PREV_GT1, CAU_HOI_THAT, catalog)

    assert sorted(bo) == ["academic_year", "semester"]
    # `course` có trong CÂU HỎI MỚI (vế 1); `exam_type` có trong bộ lọc lượt trước (vế 2).
    assert giu["course"] == "Tối ưu hóa"
    assert giu["exam_type"] == "Giữa kỳ"
    # `semantic` KHÔNG phải ô lọc — cổng không được đụng tới nó, nếu không câu hỏi mất phần nội dung
    # và rơi thẳng vào gotcha #23 (embed một cụm vô nghĩa).
    assert giu["semantic"] == "tính gradient"


async def test_cau_hoi_moi_co_neu_thi_nhan_du_luot_truoc_khong_co(catalog):
    """Vế 1 đứng một mình: người dùng tự gõ tiêu chí ra thì không cần lượt trước bảo lãnh."""
    giu, bo = _cong_xuat_xu(
        {"course": "Giải tích 1", "exam_type": "Cuối kỳ", "academic_year": "2023-2024"},
        None,                                   # chưa có bộ lọc nào từ lượt trước
        "đề cuối kỳ Giải tích 1 năm 2023-2024",
        catalog,
    )
    assert bo == []
    assert set(giu) == {"course", "exam_type", "academic_year"}


async def test_luot_truoc_co_nam_thi_nam_da_dich_chuyen_van_qua(catalog):
    """Hình dạng ca `nam-ngoai` của evals — luật này TUYỆT ĐỐI không được giết nó.

    "còn năm ngoái thì sao?" không chứa chuỗi "2022-2023" ở bất cứ đâu, nên nếu cổng đòi giá trị phải
    xuất hiện trong câu hỏi thì tính năng quy đổi mốc thời gian tương đối chết sạch. Vế 2 tồn tại
    chính vì ca này: lượt trước ĐÃ lọc theo năm ⇒ trường đó đang có hiệu lực ⇒ model được phép biến
    đổi giá trị của nó.
    """
    prev = {**PREV_GT1, "academic_year": "2023-2024"}
    giu, bo = _cong_xuat_xu(
        {"course": "Giải tích 1", "exam_type": "Giữa kỳ", "academic_year": "2022-2023"},
        prev, "còn năm ngoái thì sao?", catalog,
    )
    assert bo == []
    assert giu["academic_year"] == "2022-2023"


async def test_khong_o_nao_thi_khong_no(catalog):
    """`slots` rỗng, `prev_filters` None và `prev_filters` rác đều phải đi qua êm.

    `prev_filters` do CLIENT gửi lên nên nó có thể là bất cứ thứ gì — một chuỗi, một mảng, null.
    Cổng nằm trên đường đi của mọi lượt hỏi tiếp; nó ném ở đây là cả lượt chết.
    """
    assert _cong_xuat_xu({}, PREV_GT1, "hỏi gì đó", catalog) == ({}, [])
    for rac in (None, "không phải dict", [1, 2, 3], 42):
        giu, bo = _cong_xuat_xu({"academic_year": "2023-2024"}, rac, "hỏi gì đó", catalog)
        assert bo == ["academic_year"], f"prev_filters={rac!r}"
        assert giu == {}


async def test_cau_viet_lai_tu_cap_xuat_xu_cho_chinh_gia_tri_bia(catalog):
    """🚨 CA CANH CHỖ HỎNG IM LẶNG — đọc trước khi refactor `hieu_cau_hoi_tiep`.

    Cổng nhận câu hỏi GÕ NGUYÊN VĂN. Câu model tự viết lại thì ĐÃ CHỨA SẴN hai giá trị nó vừa bịa,
    nên đưa câu đó vào cổng là để cái bị chặn tự ký giấy thông hành cho chính nó. Test này khẳng định
    hai đầu vào cho hai kết quả KHÁC NHAU — nếu ai đó đổi `query` thành `cau` trong
    `hieu_cau_hoi_tiep`, mọi test khác vẫn xanh và cổng thì im lặng ngừng hoạt động.
    """
    _, bo_dung = _cong_xuat_xu(SLOTS_THAT, PREV_GT1, CAU_HOI_THAT, catalog)
    _, bo_sai = _cong_xuat_xu(SLOTS_THAT, PREV_GT1, CAU_VIET_LAI, catalog)

    assert sorted(bo_dung) == ["academic_year", "semester"]
    assert bo_sai == [], "câu viết lại nêu đủ cả năm lẫn học kỳ nên cổng không còn gì để chặn"


# ── Đấu nối thật: cổng có nằm đúng trên đường đi không ────────────────────────────────────────────

class _FakeResp:
    def __init__(self, text):
        self.text = text
        self.usage_metadata = None


class _FakeModels:
    def __init__(self, text):
        self._text = text

    async def generate_content(self, **_kw):
        return _FakeResp(self._text)


class _FakeClient:
    def __init__(self, text):
        self.aio = type("_Aio", (), {"models": _FakeModels(text)})()


async def test_duong_di_that_khong_de_bo_loc_bia_xuong_sql(catalog, monkeypatch):
    """Chạy trọn `hieu_cau_hoi_tiep` với model GIẢ trả về đúng JSON của lượt hỏng.

    Test trên `_cong_xuat_xu` chứng minh cổng đúng; test này chứng minh cổng được GỌI, và gọi với
    đúng đối số. Không có nó thì cổng có thể hoàn hảo mà vẫn không nằm trên đường đi nào.
    """
    import json

    from app import query_rewrite as qr

    # Không có `standalone_query`: từ 13/08/2026 model không còn được trả về câu văn nào (xem
    # `_SCHEMA`). JSON giả ở đây phải phản chiếu đúng hợp đồng mới, nếu không test sẽ chứng minh
    # một đường đi đã không còn tồn tại.
    tho = json.dumps(SLOTS_THAT, ensure_ascii=False)
    use_gemini_keys(monkeypatch, "khoa-gia-cho-test")
    monkeypatch.setattr(llm_pool, "get_client", lambda key: _FakeClient(tho))
    monkeypatch.delenv("GEMINI_FAKE_503", raising=False)

    vl = await hieu_cau_hoi_tiep(
        CAU_HOI_THAT, catalog,
        history=[{"role": "user", "content": "Đề thi giữa kỳ Giải tích 1 có những dạng bài nào?"}],
        prev_filters=PREV_GT1,
    )

    assert vl["status"] == "rewritten"
    p = vl["parsed"]
    # Cái đáng giá nhất của cả đợt: hai bộ lọc bịa KHÔNG xuống tới SQL.
    assert p.year_pattern is None and p.academic_year is None
    assert p.semester_key is None
    # Còn hai cái có xuất xứ thì vẫn nguyên.
    assert p.course_key == "g-toiuu"
    assert p.exam_type == "Giữa kỳ"

    assert sorted(vl["bo_cong"]) == ["academic_year", "semester"]
    # `rewrite_slots` phải giữ JSON THÔ, KỂ CẢ ô đã bị vứt: nó là thứ duy nhất chẩn đoán được model
    # đang bịa nhiều hay ít. Ghi bản đã lọc vào đó là mù đúng chỗ cần nhìn.
    assert vl["slots"]["academic_year"] == "2023-2024"
    assert vl["slots"]["semester"] == "I"

    # 🚨 Và hai giá trị bịa cũng không được lọt vào CÂU đem đi truy hồi. Trước 13/08/2026 chúng lọt,
    # vì câu đó do model viết — và từ đấy chúng chảy tiếp vào embed lẫn lời nhắc sinh, khiến model
    # tự lọc lần thứ hai trong đầu nó. Bộ lọc sạch mà câu bẩn thì cổng mới chỉ làm xong một nửa việc.
    assert "2023-2024" not in vl["query"]
    assert "học kỳ" not in vl["query"].lower()
    # `semantic` đã nằm sẵn trong câu gõ ("tính gradient") nên không có gì để ghép thêm.
    assert vl["query"] == CAU_HOI_THAT



# ── Thang thử lại của bước này (2B) ────────────────────────────────────────────────────────────────

class _ClientKichBan:
    """`generate_content` chạy lần lượt theo kịch bản: exception ⇒ ném, "treo" ⇒ treo mãi, str ⇒ trả về."""

    def __init__(self, kich_ban: list):
        self.so_lan_goi = 0
        nguon = iter(kich_ban)
        cha = self

        class _Models:
            async def generate_content(self, **_kw):
                cha.so_lan_goi += 1
                x = next(nguon)
                if isinstance(x, BaseException):
                    raise x
                if x == "treo":
                    import asyncio
                    await asyncio.Event().wait()   # không dùng asyncio.sleep: `ngu_gia` đã giả nó
                return _FakeResp(x)

        self.aio = type("_Aio", (), {"models": _Models()})()


async def _hoi_tiep(catalog):
    return await hieu_cau_hoi_tiep(
        CAU_HOI_THAT, catalog,
        history=[{"role": "user", "content": "Đề thi giữa kỳ Giải tích 1 có những dạng bài nào?"}],
        prev_filters=PREV_GT1,
    )


async def test_503_mot_lan_thi_luot_hai_cuu_duoc(catalog, monkeypatch, ngu_gia):
    import json

    from google.genai import errors

    loi_503 = errors.APIError(503, {"error": {"code": 503, "status": "UNAVAILABLE", "message": "overloaded"}})
    client = _ClientKichBan([loi_503, json.dumps(SLOTS_THAT, ensure_ascii=False)])
    use_gemini_keys(monkeypatch, "khoa-gia-cho-test")
    monkeypatch.setattr(llm_pool, "get_client", lambda key: client)
    monkeypatch.delenv("GEMINI_FAKE_503", raising=False)

    vl = await _hoi_tiep(catalog)

    assert vl["status"] == "rewritten"
    assert client.so_lan_goi == 2
    assert ngu_gia == [2]


async def test_viet_lai_cau_hoi_lay_slot_fg_moi_luot(catalog, monkeypatch, ngu_gia, ghi_slot):
    """2C, D22: nhóm `fg`, mỗi lượt lấy một lần (503 rồi thành công ⇒ hai lần)."""
    import json

    from google.genai import errors

    loi_503 = errors.APIError(503, {"error": {"code": 503, "status": "UNAVAILABLE", "message": "overloaded"}})
    client = _ClientKichBan([loi_503, json.dumps(SLOTS_THAT, ensure_ascii=False)])
    use_gemini_keys(monkeypatch, "khoa-gia-cho-test")
    monkeypatch.setattr(llm_pool, "get_client", lambda key: client)
    monkeypatch.delenv("GEMINI_FAKE_503", raising=False)

    assert (await _hoi_tiep(catalog))["status"] == "rewritten"
    assert ghi_slot == ["fg", "fg"]


async def test_treo_qua_tran_thi_failed(catalog, monkeypatch, ngu_gia):
    """Trần `TIMEOUT_S` bọc CẢ lời gọi: lượt treo không được thử lại, hết giờ là lùi về câu gốc."""
    from app import query_rewrite as qr

    client = _ClientKichBan(["treo", "treo"])
    use_gemini_keys(monkeypatch, "khoa-gia-cho-test")
    monkeypatch.setattr(llm_pool, "get_client", lambda key: client)
    monkeypatch.setattr(qr, "TIMEOUT_S", 0.05)
    monkeypatch.delenv("GEMINI_FAKE_503", raising=False)

    vl = await _hoi_tiep(catalog)

    assert vl["status"] == "failed"
    assert vl["query"] == CAU_HOI_THAT
    assert client.so_lan_goi == 1


# ── Cổng `Retrieve` (migration 047): chỉ ghi lại, KHÔNG có thẩm quyền ──────────────────────────────
# Đây là cổng 1 của Self-RAG dưới dạng dụng cụ đo. Nó tồn tại để trả lời "bao nhiêu % lượt model
# thấy không cần tìm tài liệu nữa" — một con số quyết định có nên xây tiếp tầng kiểm nào không.
# Đo được thì phải KHÔNG can thiệp, nếu không ta đang đo chính tác động của mình.

@pytest.mark.parametrize("tho, cho", [
    ({"semantic": "x", "can_tim_tai_lieu": True},  True),
    ({"semantic": "x", "can_tim_tai_lieu": False}, False),
    ({"semantic": "x"},                            None),   # model bỏ qua ô dù nó `required`
    ({"semantic": "x", "can_tim_tai_lieu": "co"},  None),   # đúng nghĩa nhưng SAI KIỂU
    ({"semantic": "x", "can_tim_tai_lieu": 1},     None),   # 🚨 isinstance(True, int) là True
    ({"semantic": "x", "can_tim_tai_lieu": None},  None),
    ("không phải dict",                            None),
])
def test_lay_can_tim_nghiem_ngat_khong_ep_kieu(tho, cho):
    """`"co"` và `1` phải ra None, KHÔNG ra True.

    Ô này khai BOOLEAN trong `_SCHEMA` và nằm trong `required`, nên model trả kiểu khác nghĩa là nó
    không theo schema — một sự kiện đáng biết. Ép kiểu sẽ giấu sự kiện đó đi, rồi cột DB trông vẫn
    đầy đủ trong khi ta đang đọc một con số không có thật.
    """
    assert _lay_can_tim(tho) is cho


async def test_o_cong_khong_doi_duoc_bat_cu_thu_gi_khac(catalog, monkeypatch):
    """🚨 TEST ĐÁNG GIÁ NHẤT CỦA ĐỢT. Cùng một JSON, chỉ khác `can_tim_tai_lieu` true/false.

    Không có ca này thì "chỉ ghi log" là một Ý ĐỊNH, không phải một TÍNH CHẤT: bất cứ ai sau này
    thêm một nhánh `if can_tim is False: ...` vào `hieu_cau_hoi_tiep` cũng sẽ thấy mọi test còn lại
    vẫn xanh. Ca này là thứ duy nhất đỏ lên.

    Dùng chính ca hội thoại 6f01053c vì nó chạm được nhiều đường nhất cùng lúc: có ô bị cổng xuất xứ
    loại, có ô sống sót, có `parsed` khác None, status `rewritten`.
    """
    import json

    from app import query_rewrite as qr

    use_gemini_keys(monkeypatch, "khoa-gia-cho-test")
    monkeypatch.delenv("GEMINI_FAKE_503", raising=False)

    async def chay(can_tim: bool) -> dict:
        tho = json.dumps({**SLOTS_THAT, "can_tim_tai_lieu": can_tim}, ensure_ascii=False)
        monkeypatch.setattr(llm_pool, "get_client", lambda key: _FakeClient(tho))
        return await hieu_cau_hoi_tiep(
            CAU_HOI_THAT, catalog,
            history=[{"role": "user", "content": "Đề thi giữa kỳ Giải tích 1 có những dạng bài nào?"}],
            prev_filters=PREV_GT1,
        )

    co = await chay(True)
    khong = await chay(False)

    # Ô cổng CÓ chở được giá trị đi — không thì ca này đạt oan vì cả hai đều None.
    assert co["can_tim"] is True
    assert khong["can_tim"] is False

    # Và KHÔNG thứ nào khác nhúc nhích. `ms` bị loại vì nó là đồng hồ, không phải quyết định.
    for khoa in ("query", "status", "slots", "bo_cong", "prompt_tokens", "output_tokens"):
        assert co[khoa] == khong[khoa], f"ô cổng đã đổi {khoa!r} — nó không được phép có thẩm quyền"
    # `ParsedQuery` là dataclass ⇒ so sánh cả 10 trường một lần, không sót trường nào khi ai đó thêm.
    assert co["parsed"] == khong["parsed"]


async def test_nhanh_khong_goi_model_thi_can_tim_la_none(catalog, monkeypatch, ngu_gia):
    """`None` chỉ được mang đúng một nghĩa: KHÔNG HỎI. Nhầm nó với `False` là đọc sai cả cột.

    Hai nhánh, hai lý do khác nhau: `skipped` là lượt đầu (cố ý không gọi model — tính chất 1 của
    `query_rewrite.py`), `failed` là model đã hỏng trước khi kịp trả lời.
    """
    from app import query_rewrite as qr

    def no_duoc_goi(key):
        raise AssertionError("lượt đầu KHÔNG được gọi model — xem tính chất 1 ở query_rewrite.py")

    use_gemini_keys(monkeypatch, "khoa-gia-cho-test")
    monkeypatch.setattr(llm_pool, "get_client", no_duoc_goi)
    vl = await hieu_cau_hoi_tiep("đề giữa kỳ Giải tích 3", catalog, history=None)
    assert vl["status"] == "skipped"
    assert vl["can_tim"] is None

    # Hai lượt đều giả 503 (thang của bước này tối đa 2 lượt) ⇒ `failed` mà không gọi client nào.
    monkeypatch.setenv("GEMINI_FAKE_503", "2")
    vl = await hieu_cau_hoi_tiep(
        CAU_HOI_THAT, catalog,
        history=[{"role": "user", "content": "Đề thi giữa kỳ Giải tích 1 có những dạng bài nào?"}],
        prev_filters=PREV_GT1,
    )
    assert vl["status"] == "failed"
    assert vl["can_tim"] is None
    assert ngu_gia == [2]
