"""
Plan B, B3b — chunk chữ PDF đính kèm theo cấu trúc (`app/attachment_chunking.py`).

Hai điều phải giữ, đừng xoá các ca khoá chúng:
  · **Regex mục đứng một mình khớp dư** (dòng mục lục, dòng bài tập "1.1. Xác định …"). Luật dòng ngắn là thứ
    duy nhất chặn chúng thành tiêu đề.
  · **Không xé khối `$$…$$` hay bảng**, kể cả khi chúng dài quá CHUNK_MAX.
"""

from app.attachment_chunking import CHUNK_MAX, CHUNK_MIN, CHUNK_OVERLAP, CHUNK_TARGET, chunk_pages

LINE = "Đây là một dòng nội dung đủ dài, dài hơn hẳn mọi dòng tiêu đề trong các ca thử dưới đây nhé."


def _body(n: int) -> str:
    return "\n".join([LINE] * n)


def _tl(page: int, text: str):
    return (page, text, "text_layer")


def _vi(page: int, text: str):
    return (page, text, "vision")


def _paths(chunks) -> list:
    return [c["heading_path"] for c in chunks]


# ── Tiêu đề ──────────────────────────────────────────────────────────────────────────────────────


def test_chuong_va_muc_thanh_duong_tieu_de():
    chunks = chunk_pages("gt.pdf", [_tl(1, f"Chương 2. Đạo hàm\n2.3. Đạo hàm riêng\n{_body(5)}")])

    assert _paths(chunks) == ["Chương 2. Đạo hàm > 2.3. Đạo hàm riêng"]


def test_muc_moi_dong_muc_cu_cung_cap():
    text = f"Chương 2. Đạo hàm\n2.1. Định nghĩa\n{_body(4)}\n2.2. Tính chất\n{_body(4)}"
    chunks = chunk_pages("gt.pdf", [_tl(1, text)])

    assert _paths(chunks) == ["Chương 2. Đạo hàm > 2.1. Định nghĩa", "Chương 2. Đạo hàm > 2.2. Tính chất"]


def test_dong_muc_luc_khong_thanh_tieu_de():
    toc = "MỤC LỤC\nChương 1. Ma trận ........ 5\n1.1 Định nghĩa ma trận 5\n1.2. Phép nhân … 9"
    chunks = chunk_pages("gt.pdf", [_tl(1, f"{toc}\n{_body(5)}")])

    assert _paths(chunks) == [None]


def test_dong_bai_tap_dai_khong_thanh_tieu_de():
    """MUC_RE khớp cả bài tập đánh số "1.1." — dòng dài, kết thúc bằng dấu chấm thì không phải tiêu đề."""
    bai_tap = "1.1. Xác định xem các ma trận dưới đây có khả nghịch không, nếu có thì tìm ma trận nghịch đảo."
    chunks = chunk_pages("gt.pdf", [_tl(1, f"{bai_tap}\n{_body(5)}")])

    assert _paths(chunks) == [None]


def test_dong_ngan_khong_co_noi_dung_dai_hon_theo_sau_thi_khong_phai_tieu_de():
    chunks = chunk_pages("gt.pdf", [_tl(1, f"{_body(5)}\n2.1. Một dòng mục ngắn\nngắn")])

    assert _paths(chunks) == [None]


def test_cau_bai_nhan_ca_dong_dai_nhan_chi_la_moc():
    """Đề thi viết liền "Câu 1. Cho hàm số …" trên một dòng: vẫn là mốc, nhãn chỉ là "Câu 1", dòng vẫn là nội dung."""
    cau1 = "Câu 1. Cho hàm số f(x) = x^3 - 3x + 1, khảo sát sự biến thiên và vẽ đồ thị hàm số trên đoạn [-2, 2]."
    chunks = chunk_pages("de.pdf", [_tl(1, f"{cau1}\n{_body(3)}\nCâu 2. (3 điểm)\n{_body(3)}")])

    assert _paths(chunks) == ["Câu 1", "Câu 2"]
    assert cau1 in chunks[0]["content"]


def test_tieu_de_markdown_cua_vision():
    text = f"# ĐỀ THI CUỐI KỲ\n\n## Câu 1\n\n{LINE} {LINE}\n\n## Câu 2\n\n{LINE} {LINE} {LINE}"
    chunks = chunk_pages("de.pdf", [_vi(1, text)])

    assert _paths(chunks) == ["ĐỀ THI CUỐI KỲ > Câu 1", "ĐỀ THI CUỐI KỲ > Câu 2"]


def test_dau_thang_o_trang_text_layer_khong_phai_tieu_de():
    chunks = chunk_pages("code.pdf", [_tl(1, f"# include thư viện\n{_body(3)}")])

    assert _paths(chunks) == [None]


# ── Khối nguyên ──────────────────────────────────────────────────────────────────────────────────


def test_khoi_toan_va_bang_khong_bi_xe():
    math = "$$\n" + " + ".join(f"x_{{{i}}}^2" for i in range(400)) + "\n$$"    # dài quá CHUNK_MAX
    table = "\n".join(["| a | b |", "|---|---|"] + [f"| {i} | {i * i} |" for i in range(40)])
    assert len(math) > CHUNK_MAX

    chunks = chunk_pages("de.pdf", [_vi(1, f"{LINE}\n\n{math}\n\n{table}\n\n{LINE}")])

    assert sum(math in c["content"] for c in chunks) == 1
    assert sum(table in c["content"] for c in chunks) == 1


def test_khoi_toan_khong_dong_thi_la_dong_thuong():
    chunks = chunk_pages("de.pdf", [_vi(1, f"$$ x^2 dở dang\n\n{LINE}")])

    assert len(chunks) == 1 and "$$ x^2 dở dang" in chunks[0]["content"]


# ── Đóng gói ─────────────────────────────────────────────────────────────────────────────────────


def test_doan_qua_dai_cat_o_ranh_gioi_cau():
    para = " ".join(f"Câu văn thứ {i} nói về một ý trong đoạn rất dài này." for i in range(150))
    assert len(para) > CHUNK_MAX

    chunks = chunk_pages("gt.pdf", [_vi(1, para)])

    assert len(chunks) > 1
    for c in chunks:
        body = c["content"].split("\n\n", 1)[1]
        assert len(body) <= CHUNK_TARGET + CHUNK_OVERLAP + 2
        assert body.rstrip().endswith(".")                     # không cắt giữa câu


def test_muc_dai_chia_nhieu_chunk_co_goi_dau():
    chunks = chunk_pages("gt.pdf", [_tl(1, f"Chương 1. Giới hạn\n{_body(40)}")])

    assert len(chunks) >= 3
    assert chunks[0]["metadata"]["n_overlap_chars"] == 0
    for prev, c in zip(chunks, chunks[1:]):
        n = c["metadata"]["n_overlap_chars"]
        assert 0 < n <= CHUNK_OVERLAP
        body = c["content"].split("\n\n", 1)[1]
        assert prev["content"].endswith(body[:n])            # gối đúng phần đuôi chunk trước
        assert c["heading_path"] == "Chương 1. Giới hạn"


def test_muc_chi_co_tieu_de_gop_sang_muc_ke():
    chunks = chunk_pages("gt.pdf", [_tl(1, f"Chương 3. Tích phân\n3.1. Nguyên hàm\n{_body(4)}")])

    assert len(chunks) == 1
    assert chunks[0]["content"].split("\n\n", 1)[1].startswith("Chương 3. Tích phân\n3.1. Nguyên hàm\n")


def test_tieu_de_dung_truoc_doan_dai_khong_thanh_chunk_rieng():
    """Đề scan thật: "# BÀI THI EXCEL" rồi một đoạn ~1.600 ký tự. Trước khi sửa, tiêu đề thành một chunk 76 ký tự
    và còn bị gối lặp ở đầu chunk sau."""
    para = " ".join([LINE] * 17)
    assert CHUNK_TARGET < len(para) < CHUNK_MAX

    chunks = chunk_pages("de.pdf", [_vi(2, f"# BÀI THI EXCEL\n\n{para}")])

    assert len(chunks) == 1
    assert chunks[0]["content"].count("BÀI THI EXCEL") == 2         # dòng ngữ cảnh + tiêu đề, không lặp thêm
    assert chunks[0]["metadata"]["n_overlap_chars"] == 0


def test_cac_cau_ngan_gop_lai_va_duong_tieu_de_noi_bang_dau_phay():
    text = "# Bài tập\n\nCâu 1. Tính đạo hàm của sin x.\n\nCâu 2. Tính đạo hàm của cos x.\n\n" + f"Câu 3. {LINE} {LINE}"
    chunks = chunk_pages("de.pdf", [_vi(1, text)])

    assert len(chunks) == 1
    assert chunks[0]["heading_path"] == "Bài tập > Câu 1, Câu 2, Câu 3"


def test_muc_cuoi_ngan_gop_ve_muc_truoc():
    chunks = chunk_pages("gt.pdf", [_tl(1, f"{_body(5)}\nCâu 9. Ngắn.")])

    assert len(chunks) == 1
    assert len(chunks[0]["content"]) > CHUNK_MIN


# ── Dòng ngữ cảnh, trang, nguồn ──────────────────────────────────────────────────────────────────


def test_dong_ngu_canh_trang_va_nguon():
    chunks = chunk_pages("Giải tích.pdf", [
        _tl(2, f"Chương 1. Giới hạn\n{_body(2)}"),
        _vi(3, f"{LINE} {LINE}"),
    ])

    assert len(chunks) == 1
    c = chunks[0]
    assert c["content"].startswith("[Giải tích.pdf · tr. 2–3 · Chương 1. Giới hạn]\n\n")
    assert (c["page_from"], c["page_to"]) == (2, 3)
    assert c["source"] == "mixed"
    assert c["chunk_index"] == 0


def test_mot_trang_khong_tieu_de():
    chunks = chunk_pages("a.pdf", [_vi(7, f"{LINE} {LINE} {LINE}")])

    assert chunks[0]["content"].startswith("[a.pdf · tr. 7]\n\n")
    assert chunks[0]["source"] == "vision"
    assert chunks[0]["heading_path"] is None


def test_chunk_index_lien_tuc():
    text = "\n".join(f"Câu {i}. {LINE} {LINE}" for i in range(1, 8))
    chunks = chunk_pages("de.pdf", [_tl(1, text)])

    assert [c["chunk_index"] for c in chunks] == list(range(len(chunks)))


def test_khong_co_chu():
    assert chunk_pages("a.pdf", []) == []
    assert chunk_pages("a.pdf", [_tl(1, "")]) == []
