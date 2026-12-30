"""
Module blocks.py: trộn block MinerU + duyệt + chèn → danh sách hiệu lực + dò mốc bài.

Đây là NGUỒN CHÂN LÝ DÙNG CHUNG giữa UI duyệt (routes/ocr.py) và chunker (scripts/chunk_documents.py).
Sai ở đây = UI duyệt và chunk lệch nhau → admin duyệt một thứ, RAG lại nạp thứ khác.
"""

import uuid

from app.blocks import (
    _detect_tail_drop,
    detect_bai,
    detect_muc,
    detect_slide,
    effective_items,
    first_line,
    is_rac,
    strip_code_fence,
    table_to_text,
)


def _block(text="", btype="text", **kw):
    """Helper tạo block giả với giá trị mặc định hợp lý."""
    return {"type": btype, "text": text, "page_idx": 0, **kw}


# ── effective_items ────────────────────────────────────────────────────────────


def test_effective_items_bo_remove():
    """verdict='remove' → block KHÔNG có mặt. Nếu có = chunk nuốt nội dung admin đã bỏ."""
    blocks = [_block("giữ lại"), _block("bỏ đi"), _block("cũng giữ")]
    reviews = {1: {"verdict": "remove"}}
    items = effective_items(blocks, reviews, {}, "exam")
    texts = [it["text"] for it in items]
    assert "bỏ đi" not in texts
    assert "giữ lại" in texts and "cũng giữ" in texts


def test_effective_items_bo_rac_theo_mac_dinh():
    """Slide: block nhãn footer/số trang mà CHƯA ai duyệt → mặc định bỏ.

    Đo 18/08/2026 trên bộ slide thật: 92/409 block là thanh điều hướng Beamer + dòng chân trang, lặp
    ở CUỐI 48/49 trang. Để nguyên thì mọi chunk của tài liệu gánh cùng một chuỗi → kéo cả bộ vector
    về một điểm. Nhiễu CÓ HỆ THỐNG như vậy phải bỏ ngay cả khi chưa ai bấm gì.
    """
    blocks = [
        _block("Backpropagation", btype="header"),
        _block("nội dung slide"),
        _block("MACHINE LEARNING - HUS 2021", btype="footer"),
        _block("2", btype="page_number"),
    ]
    items = effective_items(blocks, {}, {}, "slides")
    assert [it["block_index"] for it in items] == [0, 1]


def test_effective_items_keep_thang_mac_dinh_rac():
    """🚨 Lý do cơ chế này tồn tại: MinerU gán nhầm nội dung chính thành 'footer', admin bấm "Giữ"
    (row verdict='keep') → block PHẢI quay lại danh sách.

    Trước 19/08/2026 chunker tự lọc theo nhãn nên KHÔNG quyết định duyệt nào lật được: admin duyệt
    một đằng, RAG nạp một nẻo, mà trên màn hình không có dấu vết nào.
    """
    blocks = [
        _block("nội dung slide"),
        _block("Định lý 3.1 bị gán nhầm nhãn", btype="footer"),
    ]
    items = effective_items(blocks, {1: {"verdict": "keep"}}, {}, "slides")
    assert [it["block_index"] for it in items] == [0, 1]
    # Chiều ngược lại vẫn nguyên: verdict='remove' của admin bỏ được block thường.
    assert [it["block_index"] for it in effective_items(blocks, {0: {"verdict": "remove"}}, {}, "slides")] == []


def test_effective_items_de_thi_khong_co_mac_dinh_rac():
    """Đề thi KHÔNG thuộc RAC_DOC_TYPES: 99 đề đã curate tay bằng cơ chế cụm `dropped`, và 1 đề có
    ranh giới bỏ neo đúng vào một block page_number — bỏ theo nhãn là mất luôn chỗ cắt đó."""
    blocks = [_block("Câu 1."), _block("1", btype="page_number")]
    assert [it["block_index"] for it in effective_items(blocks, {}, {}, "exam")] == [0, 1]
    assert is_rac("exam", blocks[1]) is False
    assert is_rac("slides", blocks[1]) is True


def test_effective_items_thay_replace():
    """verdict='replace' → text thay bằng replacement_text. Sai = admin sửa nhưng chunk vẫn lấy gốc."""
    blocks = [_block("text gốc sai")]
    reviews = {0: {"verdict": "replace", "replacement_text": "text đã sửa lại"}}
    items = effective_items(blocks, reviews, {}, "exam")
    assert items[0]["text"] == "text đã sửa lại"


def test_effective_items_chen_insert():
    """Block chèn tay phải xuất hiện NGAY SAU block neo (after=block_index)."""
    blocks = [_block("block 0"), _block("block 1")]
    inserts = {0: [{"id": uuid.uuid4(), "text": "chèn sau block 0", "text_level": None}]}
    items = effective_items(blocks, {}, inserts, "exam")
    texts = [it["text"] for it in items]
    assert texts == ["block 0", "chèn sau block 0", "block 1"]


def test_effective_items_insert_truoc_block_0():
    """insert after=-1 → đứng đầu danh sách. Sai = mất heading admin chèn vào đầu tài liệu."""
    blocks = [_block("block 0")]
    inserts = {-1: [{"id": uuid.uuid4(), "text": "mở đầu chèn tay", "text_level": 1}]}
    items = effective_items(blocks, {}, inserts, "exam")
    assert items[0]["text"] == "mở đầu chèn tay"
    assert items[0]["is_header"] is True


def test_manual_image_override():
    """rv có image_name → type='image', img_path=image_name. Sai = ảnh cắt tay biến mất khỏi chunk."""
    blocks = [_block("text gốc", btype="text")]
    reviews = {0: {"verdict": "replace", "replacement_text": "mô tả ảnh", "image_name": "abc123.jpg"}}
    items = effective_items(blocks, reviews, {}, "exam")
    assert items[0]["type"] == "image"
    assert items[0]["img_path"] == "abc123.jpg"


# ── detect_bai ─────────────────────────────────────────────────────────────────


def _item(text, idx, btype="text"):
    """Helper tạo item cho detect_bai."""
    return {"text": text, "block_index": idx, "insert_id": None, "type": btype}


def test_detect_bai_cau_so():
    """'Câu 1', 'Câu số 2' → dò ra mốc bài. Sai = chunker không biết ranh giới bài."""
    items = [_item("Câu 1. Tính tích phân", 0), _item("Nội dung", 1), _item("Câu số 2. Chứng minh", 2)]
    bai = detect_bai(items)
    labels = [b["label"] for b in bai if not b["dropped"]]
    assert "Câu 1" in labels
    assert "Câu số 2" in labels


def test_detect_bai_bai_tap():
    """'Bài tập 3' → dò ra mốc. Pattern hay gặp ở giáo trình / bài tập lớn."""
    items = [_item("Bài tập 3. Giải hệ phương trình", 0)]
    bai = detect_bai(items)
    assert any("Bài tập 3" in b["label"] for b in bai if not b["dropped"])


def test_detect_bai_la_ma():
    """'Câu I', 'Câu IV' → dò ra La Mã. Bỏ sót = 18 dòng ở 4 đề trước đây dò ra 0 bài."""
    items = [_item("Câu I. Giải bất đẳng thức", 0), _item("Câu IV. Tìm giá trị lớn nhất", 1)]
    bai = detect_bai(items)
    labels = [b["label"] for b in bai if not b["dropped"]]
    assert len(labels) == 2


def test_detect_bai_y_con_khong_thanh_bai():
    """'a)', 'i.' → KHÔNG thành mốc bài. Nhầm = xé ý con thành bài riêng, chunk vỡ vụn."""
    items = [_item("a) Tính giới hạn", 0), _item("i. Chứng minh", 1)]
    bai = detect_bai(items)
    assert len([b for b in bai if not b["dropped"]]) == 0


def test_detect_bai_section_header():
    """'PHẦN TRẮC NGHIỆM' → set section, KHÔNG thành bài. Sai = phần header biến thành câu hỏi."""
    items = [_item("PHẦN TRẮC NGHIỆM", 0), _item("Câu 1. Chọn đáp án đúng", 1)]
    bai = detect_bai(items)
    non_dropped = [b for b in bai if not b["dropped"]]
    assert len(non_dropped) == 1
    assert non_dropped[0]["section"] == "trắc nghiệm"


# ── detect_muc (giáo trình) ────────────────────────────────────────────────────


def _hitem(text, idx, header=False):
    """Item cho detect_muc — khác _item ở chỗ BẮT BUỘC có is_header (luật dò là phép GIAO)."""
    return {"text": text, "block_index": idx, "insert_id": None, "type": "text", "is_header": header}


def test_detect_muc_chuong_va_muc():
    """Chương + mục đánh số → mốc; section của mọi mốc là tên chương đang mở."""
    items = [
        _hitem("Chương 2 Ma trận và định thức", 0, header=True),
        _hitem("Ma trận là một bảng số…", 1),
        _hitem("2.1. Ma trận và các phép toán", 2, header=True),
        _hitem("2.3.1. Giải hệ theo phương pháp Cramer", 3, header=True),
    ]
    moc = detect_muc(items)
    assert [m["label"] for m in moc] == [
        "Chương 2 Ma trận và định thức",
        "2.1. Ma trận và các phép toán",
        "2.3.1. Giải hệ theo phương pháp Cramer",
    ]
    assert {m["section"] for m in moc} == {"Chương 2 Ma trận và định thức"}


def test_detect_muc_chuong_bi_gan_nham_cap():
    """MinerU gán Chương 3 là text_level=2 (đo được trên quyển thật) — vẫn phải ra mốc.

    Luật chỉ đòi 'đang là header', không đòi cấp 1, chính vì ca này.
    """
    items = [_hitem("Chương 3 Không gian vécto", 0, header=True)]
    moc = detect_muc(items)
    assert len(moc) == 1
    assert moc[0]["section"] == "Chương 3 Không gian vécto"


def test_detect_muc_bo_header_khong_khop_mau():
    """Heading nhiễu MinerU tự gán → KHÔNG thành mốc.

    Nhận nhầm = chương bị xé thành hàng chục chunk vụn quanh mỗi định lý.
    """
    items = [
        _hitem("Định lý 1.12. Mỗi ma trận chỉ có một dạng bậc thang", 0, header=True),
        _hitem("Phương pháp khử Gauss gồm các bước sau", 1, header=True),
        _hitem("Tiếng Việt", 2, header=True),
    ]
    assert detect_muc(items) == []


def test_detect_muc_bo_dong_muc_luc_va_bai_tap_ngoai_cum():
    """Dòng mục lục và dòng đánh số KHÔNG phải header → không thành mốc.

    Đây là lý do luật là phép GIAO: regex '^N.M.' đơn độc khớp 161 dòng / 53 heading thật.
    """
    items = [
        _hitem("1.1. Hệ phương trình tuyến tính ..... 6 1.2. Phương pháp khử Gauss ..... 12", 0),
        _hitem("3.14. Một dòng đánh số giữa bài giảng", 1),
    ]
    assert detect_muc(items) == []


def test_detect_muc_bai_tap_moi_bai_mot_moc():
    """BÊN TRONG cụm 'Bài tập chương N', dòng 'N.M.' thành mốc dù KHÔNG phải header.

    Ngoại lệ có chủ đích: ngữ cảnh đã khoá nên '5.2.' chỉ có thể là số bài tập. Gộp cả 20 bài vào
    một chunk thì vector nhoè, hỏi 'bài tập chéo hóa' sẽ trả về cả cụm.
    """
    items = [
        _hitem("Chương 5 Phép biến đổi tuyến tính", 0, header=True),
        _hitem("Bài tập chương 5", 1, header=True),
        _hitem("5.1. Tính đa thức đặc trưng", 2),
        _hitem("5.2. Giả sử A là ma trận trong bài trước", 3),
    ]
    moc = detect_muc(items)
    assert [m["label"] for m in moc][1:] == ["Bài tập chương 5", "5.1. Tính đa thức đặc trưng",
                                             "5.2. Giả sử A là ma trận trong bài trước"]
    assert {m["section"] for m in moc} == {"Chương 5 Phép biến đổi tuyến tính"}


def test_detect_muc_muc_moi_tat_che_do_bai_tap():
    """Hết cụm bài tập (gặp mục/chương mới) → dòng đánh số thôi thành mốc.

    Thiếu cái tắt này thì mọi dòng 'N.M.' của các chương SAU đều bị cắt thành bài tập.
    """
    items = [
        _hitem("Bài tập chương 1", 0, header=True),
        _hitem("1.1. Xác định ma trận bậc thang", 1),
        _hitem("Chương 2 Ma trận và định thức", 2, header=True),
        _hitem("2.5 là một hằng số dùng trong ví dụ dưới đây", 3),
    ]
    labels = [m["label"] for m in detect_muc(items)]
    assert labels == ["Bài tập chương 1", "1.1. Xác định ma trận bậc thang", "Chương 2 Ma trận và định thức"]


def test_detect_muc_phu_luc():
    """Phụ lục đánh chữ 'A.1.' → mốc. Chữ phải HOA: 'a.1' của ý con viết thường không được lọt."""
    items = [
        _hitem("A.1. Số phức và đa thức", 0, header=True),
        _hitem("a.1. một ý con viết thường", 1, header=True),
    ]
    assert [m["label"] for m in detect_muc(items)] == ["A.1. Số phức và đa thức"]


def test_detect_muc_khong_goi_y_cum_bo():
    """detect_muc KHÔNG kèm ranh giới dropped — rác của sách nằm rải theo trang, không dồn về cuối."""
    items = [
        _hitem("Chương 1 Hệ phương trình tuyến tính", 0, header=True),
        {"text": "Phó Đức Tài", "block_index": 1, "insert_id": None, "type": "header", "is_header": True},
    ]
    assert all(not m["dropped"] for m in detect_muc(items))


def test_detect_muc_moc_binh_thuong_co_continuation_false():
    """Mốc không bị trần cắt → continuation=False tường minh — hợp đồng shape mà _build_chunks dựa vào."""
    items = [_hitem("Chương 1 Hệ phương trình tuyến tính", 0, header=True)]
    moc = detect_muc(items)
    assert moc[0]["continuation"] is False


def test_detect_muc_tran_cat_dat_continuation():
    """Mục quá MUC_TRAN bị cắt tại ranh giới ITEM; mảnh k≥2 mang continuation=True + hậu tố ' (k)'
    (mirror test_detect_slide_tran_cat_tai_ranh_gioi_trang)."""
    items = [
        _hitem("2.1. Không gian vécto", 0, header=True),
        _hitem("x" * 1300, 1),
        _hitem("x" * 1300, 2),
        _hitem("x" * 1300, 3),
        _hitem("x" * 1300, 4),
    ]
    moc = detect_muc(items)
    assert [(m["block_index"], m["label"], m["continuation"]) for m in moc] == [
        (0, "2.1. Không gian vécto", False),
        (3, "2.1. Không gian vécto (2)", True),
    ]


def test_detect_muc_tran_giu_section_goc_khong_phai_chuong_dang_mo():
    """Mảnh k≥2 lấy section từ MỐC GỐC, không phải `chuong` cuối tài liệu lúc post-process chạy."""
    items = [
        _hitem("Chương 1 A", 0, header=True),
        _hitem("1.1. Mục dài", 1, header=True),
        _hitem("x" * 1300, 2), _hitem("x" * 1300, 3), _hitem("x" * 1300, 4), _hitem("x" * 1300, 5),
        _hitem("Chương 2 B", 6, header=True),
    ]
    moc = detect_muc(items)
    mang2 = [m for m in moc if m["continuation"]]
    assert mang2 and all(m["section"] == "Chương 1 A" for m in mang2)


# ── _detect_tail_drop ──────────────────────────────────────────────────────────


def test_detect_tail_drop():
    """Block footer/page_number LIỀN MẠCH ở cuối → gợi ý dropped=True mở đầu dải rác."""
    items = [
        _item("Câu 1. Nội dung", 0),
        {"text": "ĐẠI HỌC QUỐC GIA", "block_index": 1, "insert_id": None, "type": "header"},
        {"text": "1", "block_index": 2, "insert_id": None, "type": "page_number"},
    ]
    bai = [{"block_index": 0, "insert_id": None, "label": "Câu 1", "section": None, "source": "auto", "dropped": False}]
    tail = _detect_tail_drop(items, bai)
    assert tail is not None
    assert tail["dropped"] is True
    assert tail["block_index"] == 1


def test_tail_drop_khong_nuot_noi_dung():
    """Block text ở cuối → KHÔNG gợi ý dropped. Sai = nuốt mất câu cuối của đề thi."""
    items = [_item("Câu 1.", 0), _item("Nội dung câu cuối", 1)]
    bai = [{"block_index": 0, "insert_id": None}]
    tail = _detect_tail_drop(items, bai)
    assert tail is None


def test_tail_drop_khong_bai_nao():
    """Chưa dò được bài nào → None (tài liệu này chunker bỏ qua sẵn, không cần gợi ý)."""
    items = [_item("Nội dung", 0)]
    tail = _detect_tail_drop(items, [])
    assert tail is None


# ── Hàm phụ ────────────────────────────────────────────────────────────────────


def test_first_line():
    """Dòng đầu trim — dò mốc bài dựa vào đây. Rỗng phải trả rỗng, không crash."""
    assert first_line("Câu 1. Tính\ndòng 2") == "Câu 1. Tính"
    assert first_line("") == ""
    assert first_line(None) == ""


def test_table_to_text():
    """HTML <table> → text phẳng. Sai = chunk chứa bảng HTML thô, embedding kém."""
    html = "<table><tr><td>A</td><td>B</td></tr><tr><td>C</td><td>D</td></tr></table>"
    result = table_to_text(html)
    assert "A | B" in result
    assert "C | D" in result


def test_strip_code_fence():
    """```lang\\n...\\n``` → bỏ fence. Nhãn ngôn ngữ MinerU sai nên bỏ để không thêm nhiễu."""
    assert strip_code_fence("```python\nprint('hi')\n```") == "print('hi')"
    assert strip_code_fence("no fence") == "no fence"
    assert strip_code_fence("") == ""


# ── detect_slide (slide) ───────────────────────────────────────────────────────
# Khác hai luật trên ở HƯỚNG: detect_bai/detect_muc chỉ CẮT, detect_slide phải GỘP nhiều trang lại
# (mỗi trang slide chỉ ~620 ký tự). Toàn bộ phép gộp nằm ở đây chứ không ở chunker, để admin duyệt
# đúng số cụm mà RAG sẽ nhận — nên các test dưới đây khoá luôn cả trần lẫn sàn.


def _sitem(text, idx, page, header=False, btype="text"):
    """Item cho detect_slide — khác _hitem ở chỗ BẮT BUỘC có page_idx (luật gom theo TRANG)."""
    return {
        "text": text, "block_index": idx, "insert_id": None,
        "type": btype, "is_header": header, "page_idx": page,
    }


def test_detect_slide_gom_trang_cung_tieu_de():
    """Trang liên tiếp cùng tiêu đề = MỘT cụm. Đây là luật chính, ba luật còn lại chỉ chữa ngoại lệ."""
    items = [
        _sitem("Backpropagation", 0, 0, header=True),
        _sitem("x" * 500, 1, 0),
        _sitem("Backpropagation", 2, 1, header=True),
        _sitem("x" * 500, 3, 1),
        _sitem("SGD", 4, 2, header=True),
        _sitem("x" * 500, 5, 2),
    ]
    moc = detect_slide(items)
    assert [(m["block_index"], m["label"]) for m in moc] == [(0, "Backpropagation"), (4, "SGD")]
    assert all(m["source"] == "auto" and not m["dropped"] for m in moc)


def test_detect_slide_trang_khong_tieu_de_noi_vao_cum_truoc():
    """Slide '(tiếp)' không mang tiêu đề → phải hút vào cụm phía trên, không tự thành chunk."""
    items = [
        _sitem("Backpropagation", 0, 0, header=True),
        _sitem("x" * 500, 1, 0),
        _sitem("x" * 500, 2, 1),
        _sitem("SGD", 3, 2, header=True),
        _sitem("x" * 500, 4, 2),
    ]
    assert [m["block_index"] for m in detect_slide(items)] == [0, 3]


def test_detect_slide_san_gop_cum_nho_vao_cum_truoc():
    """Cụm dưới SLIDE_SAN gộp LÙI — một chunk 46 ký tự không giúp gì cho RAG."""
    items = [
        _sitem("Chủ đề lớn", 0, 0, header=True),
        _sitem("x" * 900, 1, 0),
        _sitem("Ghi chú", 2, 1, header=True),
        _sitem("x" * 40, 3, 1),
    ]
    moc = detect_slide(items)
    assert len(moc) == 1
    assert moc[0]["label"] == "Chủ đề lớn · Ghi chú"


def test_detect_slide_san_cum_dau_nho_thi_gop_toi():
    """Slide BÌA đứng đầu nên không có cụm trước để gộp lùi → cụm SAU phải gộp tới. Thiếu ca này
    thì chunk đầu của mọi bộ slide chỉ có tên tác giả với ngày tháng."""
    items = [
        _sitem("Perceptron & Neural Networks", 0, 0, header=True),
        _sitem("Cao Văn Chung", 1, 0),
        _sitem("PLA", 2, 1, header=True),
        _sitem("x" * 900, 3, 1),
    ]
    moc = detect_slide(items)
    assert len(moc) == 1
    assert moc[0]["block_index"] == 0
    assert moc[0]["label"] == "Perceptron & Neural Networks · PLA"


def test_detect_slide_tran_cat_tai_ranh_gioi_trang():
    """Cụm vượt SLIDE_TRAN bị cắt, và CHỈ ở ranh giới trang — điểm neo luôn là block đầu MỘT trang."""
    items = []
    for p in range(4):
        items.append(_sitem("Backpropagation", 2 * p, p, header=True))
        items.append(_sitem("x" * 1200, 2 * p + 1, p))
    moc = detect_slide(items)
    assert [(m["block_index"], m["label"]) for m in moc] == [
        (0, "Backpropagation"),
        (4, "Backpropagation (2)"),
    ]


def test_detect_slide_bo_khong_co_tieu_de_thi_cat_theo_tran():
    """Bộ slide phẳng (PowerPoint không sinh text_level): không trang nào đổi tiêu đề ⇒ cả tài liệu
    là MỘT cụm ⇒ trần lo hết. Lưới an toàn — luật tiêu đề mới nghiệm trên đúng một bộ Beamer."""
    items = [_sitem("x" * 1000, i, i) for i in range(8)]
    moc = detect_slide(items)
    assert [m["block_index"] for m in moc] == [0, 3, 6]
    assert moc[1]["label"].endswith("(2)")


def test_detect_slide_bo_rac_khoi_cum_va_khoi_moc():
    """footer/số trang lặp trên mọi trang: không tính vào ký tự cụm, và KHÔNG được làm điểm neo —
    ranh giới neo vào block rác thì chunker mất luôn chỗ cắt.

    `detect_slide` KHÔNG tự lọc nữa (19/08/2026): item tới tay nó đã qua `effective_items`. Test đi
    qua đúng đường đó để khoá cả mạch chứ không riêng luật gom cụm.
    """
    blocks = [
        _block("MACHINE LEARNING - HUS 2021", btype="footer"),
        _block("Backpropagation", text_level=1),
        _block("x" * 400),
        _block("2", btype="page_number"),
    ]
    items = effective_items(blocks, {}, {}, "slides")
    assert [(m["block_index"], m["label"]) for m in detect_slide(items)] == [(1, "Backpropagation")]


def test_mac_dinh_rac_hep_hon_drop_types():
    """Bộ nhãn mặc-định-bỏ HẸP hơn DROP_TYPES, và phải giữ nguyên như vậy.

    Đo 18/08/2026 trên toàn kho book+slides: 'header' của MinerU là TIÊU ĐỀ SLIDE ('Notes: Layers')
    và tên mục giáo trình ('Tài liệu tham khảo'); 'page_footnote' là 12 chú thích học thuật của
    quyển đại số. Nới RAC_TYPES về DROP_TYPES cho "gọn" là bỏ thẳng nội dung thật — test này chặn.
    """
    blocks = [
        _block("Notes: Layers", btype="header"),
        _block("$^{1}$ Carl Friedrich Gauss (1777-1855)", btype="page_footnote"),
        _block("ghi chú lề", btype="aside_text"),
        _block("MACHINE LEARNING - HUS 2021", btype="footer"),
        _block("2", btype="page_number"),
    ]
    items = effective_items(blocks, {}, {}, "slides")
    assert [it["block_index"] for it in items] == [0, 1, 2]


def test_detect_slide_header_mineru_van_la_tieu_de():
    """Block MinerU gán type='header' (không có text_level) vẫn phải MỞ một cụm mới.

    Ca thật: 3 trang cuối bộ slide có tiêu đề 'Notes: Layers' / 'Notes' / 'Notes: Weights & Biases'
    được MinerU xếp type='header'. Bộ lọc cũ (DROP_TYPES) xoá chúng trước khi detect_slide kịp nhìn,
    nên 3 trang đó mất tiêu đề và bị hút vào cụm phía trên — mất cả nhãn lẫn 3 chỗ cắt.
    """
    items = [
        _sitem("Multilayers Perceptron", 0, 0, header=True),
        _sitem("x" * 500, 1, 0),
        _sitem("Notes: Layers", 2, 1, header=True, btype="header"),
        _sitem("x" * 500, 3, 1),
    ]
    assert [(m["block_index"], m["label"]) for m in detect_slide(items)] == [
        (0, "Multilayers Perceptron"),
        (2, "Notes: Layers"),
    ]


def test_goi_y_moc_book_bo_footer_truoc_khi_do():
    """Giáo trình: footer bị bỏ TRƯỚC khi dò mục, và bởi đúng hàm mà chunker cũng đi qua.

    Không bỏ thì một footer MANG text_level (MinerU gán, hoặc admin bấm nút "H") trông giống tên mục
    sẽ thành mốc — mà chunker lại không còn item để neo → mốc MỒ CÔI, bị `_build_chunks` bỏ qua trong
    im lặng: hai mục dính liền thành một chunk mà log vẫn sạch. Từ 19/08/2026 `_goi_y_moc` không tự
    lọc nữa; nó nhận thẳng kết quả `effective_items`, nên test dựng item đúng bằng đường đó.
    """
    from app.routes.ocr import _goi_y_moc

    blocks = [
        _block("1.1. Ma trận", text_level=1),
        _block("x" * 200),
        _block("1.2. Định thức", btype="footer", text_level=1),
    ]
    items = effective_items(blocks, {}, {}, "book")
    assert [m["block_index"] for m in _goi_y_moc("book", items)] == [0]

    # …và admin bấm "Giữ" trên đúng block đó thì nó trở lại làm mốc: mốc đi theo quyết định duyệt.
    giu = effective_items(blocks, {2: {"verdict": "keep"}}, {}, "book")
    assert [m["block_index"] for m in _goi_y_moc("book", giu)] == [0, 2]


def test_detect_slide_block_chen_khong_tu_mo_trang_moi():
    """Block chèn tay không có page_idx → kế thừa trang của item liền trước. Nếu nó tự mở một
    'trang' thì phép đếm ký tự của trần/sàn lệch và nó có thể thành điểm neo."""
    items = [
        _sitem("Backpropagation", 0, 0, header=True),
        _sitem("x" * 500, 1, 0),
        {"text": "công thức gõ tay", "block_index": None, "insert_id": str(uuid.uuid4()),
         "type": "insert", "is_header": False, "page_idx": None},
        _sitem("SGD", 2, 1, header=True),
        _sitem("x" * 500, 3, 1),
    ]
    assert [(m["block_index"], m["insert_id"]) for m in detect_slide(items)] == [(0, None), (2, None)]
