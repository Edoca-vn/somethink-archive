"""
`_build_chunks` — hàm cắt bài, thuần, không đụng DB.

Đây là chỗ quyết định RAG nhìn thấy gì: cắt sai thì đề bài dính vào nhau hoặc rơi mất, mà cả hai
đều không ném lỗi. Hàm chỉ nhận list dict nên test được trực tiếp, không cần dựng tài liệu thật.
"""

from app.chunking import _build_chunks


def it(text, block_index=None, insert_id=None):
    """Một item như `_load_doc` trả về. Chỉ giữ các khoá mà `_build_chunks` thật sự đọc."""
    return {"text": text, "block_index": block_index, "insert_id": insert_id}


def bound(block_index=None, insert_id=None, label=None, dropped=False, continuation=False):
    return {
        "block_index": block_index,
        "insert_id": insert_id,
        "label": label,
        "section": None,
        "source": "auto",
        "dropped": dropped,
        "continuation": continuation,
    }


def test_khong_co_ranh_gioi_thi_khong_cat_gi():
    """Không mốc bài ⇒ 0 chunk và TOÀN BỘ rơi vào front-matter (đề chưa tách bài, không phải lỗi)."""
    items = [it("ĐỀ THI", 0), it("Câu 1...", 1)]
    chunks, front, dropped = _build_chunks(items, [])
    assert (chunks, front, dropped) == ([], items, [])


def test_phan_truoc_moc_dau_tien_la_front_matter():
    items = [it("ĐẠI HỌC QUỐC GIA", 0), it("Bài 1. Tính...", 1), it("Bài 2. Cho...", 2)]
    bounds = [bound(1, label="Bài 1"), bound(2, label="Bài 2")]

    chunks, front, _ = _build_chunks(items, bounds)
    assert [i["text"] for i in front] == ["ĐẠI HỌC QUỐC GIA"]
    assert [c["label"] for c in chunks] == ["Bài 1", "Bài 2"]


def test_moi_bai_gom_het_item_toi_moc_ke_tiep():
    items = [it("Bài 1", 0), it("a) ...", 1), it("b) ...", 2), it("Bài 2", 3)]
    bounds = [bound(0, label="Bài 1"), bound(3, label="Bài 2")]

    chunks, front, _ = _build_chunks(items, bounds)
    assert front == []
    assert [len(c["items"]) for c in chunks] == [3, 1]


def test_cum_bi_bo_van_cat_nhung_khong_thanh_chunk():
    """
    Điểm tinh tế của migration 034: cụm `dropped` VẪN cắt.

    Nếu không cắt, phần header/footer mà MinerU dồn xuống cuối thứ tự đọc sẽ dính vào đuôi bài
    cuối cùng — chunk vẫn ra, vẫn có vẻ đúng, chỉ là lẫn rác.
    """
    items = [it("Bài 1", 0), it("nội dung", 1), it("Hết", 2), it("Lưu ý: không tài liệu", 3)]
    bounds = [bound(0, label="Bài 1"), bound(2, label=None, dropped=True)]

    chunks, _, dropped = _build_chunks(items, bounds)
    assert len(chunks) == 1
    assert [i["text"] for i in chunks[0]["items"]] == ["Bài 1", "nội dung"]
    assert [i["text"] for i in dropped[0]["items"]] == ["Hết", "Lưu ý: không tài liệu"]


def test_nhan_trong_thi_lay_dong_dau_cua_item_dau():
    items = [it("Câu 3.\nGiả sử rằng...", 5)]
    chunks, _, _ = _build_chunks(items, [bound(5, label=None)])
    assert chunks[0]["label"] == "Câu 3."


def test_moc_neo_vao_block_chen_thay_vi_block_goc():
    """
    Block admin chèn tay không có `block_index`, chỉ có `insert_id`, và nằm XEN GIỮA các block gốc.

    Vì vậy `_build_chunks` map mốc theo VỊ TRÍ trong list chứ không sort theo block_index — ca này
    canh đúng chỗ đó: mốc thứ hai là block chèn nằm giữa block 0 và block 1.
    """
    items = [it("Bài 1", 0), it("Bài 2 (admin gõ tay)", insert_id="aaaa-bbbb"), it("tiếp", 1)]
    bounds = [bound(0, label="Bài 1"), bound(insert_id="aaaa-bbbb", label="Bài 2")]

    chunks, front, _ = _build_chunks(items, bounds)
    assert front == []
    assert [c["label"] for c in chunks] == ["Bài 1", "Bài 2"]
    assert [len(c["items"]) for c in chunks] == [1, 2]


def test_moc_mo_coi_bi_bo_qua_trong_im_lang():
    """
    Ranh giới neo vào item KHÔNG còn trong danh sách → không cắt được, và `_build_chunks` bỏ qua nó
    KHÔNG một tiếng động. Hai bài dính liền thành một chunk mà log vẫn sạch.

    Item biến mất là chuyện bình thường: admin để `verdict='remove'`, hoặc — với slide/giáo trình —
    block mang nhãn footer/số trang mà chưa ai duyệt nên `effective_items` bỏ theo mặc định
    (app/blocks.py::is_rac). Test này khoá đúng hành vi đó để nó không bị
    "sửa" thành ném lỗi; van an toàn nằm ở scripts/chunk_documents.py, chỗ đếm và IN RA số mốc mồ côi.
    """
    items = [it("Bài 1", 0), it("nội dung", 1)]
    bounds = [bound(0, label="Bài 1"), bound(7, label="Bài 2")]  # block 7 đã bị loại khỏi items

    chunks, front, dropped = _build_chunks(items, bounds)
    assert front == []
    assert dropped == []
    assert [c["label"] for c in chunks] == ["Bài 1"]
    assert [len(c["items"]) for c in chunks] == [2]


def test_continuation_them_duoi_manh_truoc_nguyen_item():
    """continuation=True → prepend ĐUÔI của mảnh liền trước (nguyên item, không cắt giữa), đi ngược
    tới khi đạt MUC_CHONG_LAN (300 ký tự); mảnh trước KHÔNG tự phình."""
    items = [
        it("A" * 50, 0), it("B" * 100, 1), it("C" * 200, 2),
        it("Mảnh 1 (2)", 3), it("nội dung", 4),
    ]
    bounds = [bound(0, label="Mảnh 1"), bound(3, label="Mảnh 1 (2)", continuation=True)]

    chunks, _, _ = _build_chunks(items, bounds)
    assert [i["block_index"] for i in chunks[0]["items"]] == [0, 1, 2]
    assert [i["block_index"] for i in chunks[1]["items"]] == [1, 2, 3, 4]
    assert chunks[1]["n_overlap"] == 2


def test_continuation_ba_manh_khong_chong_chat_chong_lan():
    """3 mảnh liên tiếp (2 continuation): mảnh 3 lấy đuôi từ NỘI DUNG GỐC của mảnh 2 — không kéo theo
    phần mảnh 2 mượn từ mảnh 1 (tránh chồng lấn dồn tích)."""
    items = [
        it("A" * 50, 0), it("B" * 300, 1),
        it("C" * 300, 2),
        it("D" * 10, 3), it("E" * 10, 4),
    ]
    bounds = [
        bound(0, label="X"),
        bound(2, label="X (2)", continuation=True),
        bound(3, label="X (3)", continuation=True),
    ]
    chunks, _, _ = _build_chunks(items, bounds)
    assert [i["block_index"] for i in chunks[0]["items"]] == [0, 1]
    assert [i["block_index"] for i in chunks[1]["items"]] == [1, 2]
    assert [i["block_index"] for i in chunks[2]["items"]] == [2, 3, 4]  # KHÔNG có item 1


def test_continuation_o_moc_dau_khong_co_gi_de_gop():
    """continuation=True trên ranh giới ĐẦU TIÊN (không có mảnh trước) → không crash, không overlap."""
    items = [it("Mảnh (2)", 0), it("nội dung", 1)]
    bounds = [bound(0, label="Mảnh (2)", continuation=True)]
    chunks, _, _ = _build_chunks(items, bounds)
    assert [i["block_index"] for i in chunks[0]["items"]] == [0, 1]
