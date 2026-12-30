"""
Plan B, B4 — chọn đoạn file đính kèm và cấp số file cho một lượt chat (`app/attachment_context.py`).

Hai điều phải giữ, đừng xoá các ca khoá chúng:
  · **Đoạn được chọn in theo thứ tự đọc**, không theo điểm: đảo thứ tự là đưa cho model một tài liệu bị xáo đoạn.
  · **Số file không bao giờ trùng số tài liệu kho**, kể cả số kho vừa bị thu hồi trong lượt.
"""

from app.attachment_context import (
    ATTACH_ALWAYS_TOP,
    ATTACH_CONTEXT_CHARS,
    ATTACH_MIN_SIM,
    ATTACH_SMALL_FILE_CHARS,
    budget_notice,
    number_files,
    processing_notice,
    select_chunks,
)


def _row(att: str, idx: int, score, n_chars: int = 1500) -> dict:
    return {"attachment_id": att, "chunk_index": idx, "score": score, "n_chars": n_chars}


def _keys(rows) -> list:
    return [(r["attachment_id"], r["chunk_index"]) for r in rows]


# ── select_chunks ────────────────────────────────────────────────────────────────────────────────


def test_tong_nho_thi_lay_tron_ke_ca_diem_thap():
    rows = [_row("a", 0, 0.1, 2000), _row("a", 1, 0.2, 2000), _row("b", 0, -0.3, 2000)]
    assert sum(r["n_chars"] for r in rows) <= ATTACH_SMALL_FILE_CHARS

    assert _keys(select_chunks(rows)) == [("a", 0), ("a", 1), ("b", 0)]


def test_rong_thi_rong():
    assert select_chunks([]) == []


def test_hai_doan_cao_nhat_luon_vao_du_diem_duoi_nguong():
    rows = [_row("a", i, 0.10 + i * 0.01) for i in range(10)]

    chon = select_chunks(rows)

    assert ATTACH_ALWAYS_TOP == 2
    # 9 và 8 cao nhất; láng giềng của chúng là 7 (của 8) và 10 không tồn tại.
    assert _keys(chon) == [("a", 7), ("a", 8), ("a", 9)]


def test_nguong_chi_ap_tu_doan_thu_ba():
    diem = {0: 0.80, 5: 0.75, 9: ATTACH_MIN_SIM, 12: ATTACH_MIN_SIM - 0.01, 15: 0.30}
    rows = [_row("a", i, diem.get(i, 0.0), 1000) for i in range(20)]

    chon = _keys(select_chunks(rows))

    assert ("a", 9) in chon                    # đúng bằng ngưỡng thì vào
    assert ("a", 12) not in chon               # dưới ngưỡng, không phải láng giềng
    assert ("a", 15) not in chon


def test_lang_gieng_cua_hai_doan_cao_nhat():
    rows = [_row("a", i, 0.9 if i == 4 else 0.0, 1000) for i in range(10)]
    rows[7]["score"] = 0.85

    chon = _keys(select_chunks(rows))

    assert chon == [("a", 3), ("a", 4), ("a", 5), ("a", 6), ("a", 7), ("a", 8)]


def test_lang_gieng_khong_vuot_ranh_gioi_file():
    rows = [_row("a", 0, 0.0), _row("a", 1, 0.0), _row("a", 2, 0.0), _row("b", 0, 0.9), _row("b", 1, 0.0)]

    chon = _keys(select_chunks(rows))

    # ("a", 2) đứng ngay trước ("b", 0) trong danh sách nhưng là đoạn CUỐI của file khác: không phải láng giềng.
    assert chon == [("a", 0), ("a", 1), ("b", 0), ("b", 1)]


def test_doan_khong_vua_ngan_sach_bi_bo_qua_doan_sau_van_xet():
    rows = [
        _row("a", 0, 0.95, 5000),
        _row("a", 10, 0.90, 2500),
        _row("a", 20, 0.85, 4000),   # ứng viên thứ 3: không vừa (5000 + 2500 + 4000 > 8000) ⇒ bỏ qua
        _row("a", 30, 0.80, 400),    # ứng viên thứ 4: vừa ⇒ vẫn vào
    ]

    chon = select_chunks(rows)

    assert _keys(chon) == [("a", 0), ("a", 10), ("a", 30)]
    assert sum(r["n_chars"] for r in chon) <= ATTACH_CONTEXT_CHARS


def test_doan_dau_to_hon_ca_ngan_sach_van_vao():
    rows = [_row("a", 0, 0.9, ATTACH_CONTEXT_CHARS + 500), _row("a", 5, 0.8, 1000)]

    assert _keys(select_chunks(rows)) == [("a", 0)]


def test_thu_tu_in_la_thu_tu_doc_khong_phai_diem():
    rows = [_row("a", 0, 0.2), _row("a", 1, 0.9), _row("b", 0, 0.95), _row("b", 1, 0.1), _row("b", 2, 0.6)]

    chon = _keys(select_chunks(rows))

    assert chon == sorted(chon, key=lambda k: (k[0], k[1]))
    assert chon[0][0] == "a"


def test_doan_chua_co_vector_xep_cuoi():
    rows = [_row("a", i, None) for i in range(6)] + [_row("a", 6, 0.3), _row("a", 7, 0.2)]

    chon = _keys(select_chunks(rows))

    assert ("a", 6) in chon and ("a", 7) in chon


# ── number_files ─────────────────────────────────────────────────────────────────────────────────


def test_file_moi_nhan_so_sau_moi_so_dang_co():
    assert number_files(["f2"], {"f1": 3}, {"d1": 1, "d2": 5}) == {"f1": 3, "f2": 6}


def test_file_da_co_so_giu_so():
    assert number_files(["f1"], {"f1": 2}, {"d1": 1, "d3": 4}) == {"f1": 2}


def test_file_da_xoa_khong_trong_prompt_van_giu_so():
    # f1 đã xoá ⇒ không còn trong prompt, nhưng `[^1]` ở các câu trả lời cũ vẫn phải trỏ được tới nó.
    assert number_files(["f2"], {"f1": 1}, {}) == {"f1": 1, "f2": 2}


def test_nhieu_file_moi_nhan_so_theo_thu_tu():
    assert number_files(["f1", "f2"], {}, {}) == {"f1": 1, "f2": 2}


def test_khong_sua_ban_do_cu():
    cu = {"f1": 1}
    number_files(["f2"], cu, {})
    assert cu == {"f1": 1}


# ── Câu báo ──────────────────────────────────────────────────────────────────────────────────────


def _file(name: str, status: str, deleted: bool = False) -> dict:
    return {"id": name, "file_name": name, "status": status, "deleted": deleted}


def test_bao_file_dang_doc():
    msg = processing_notice([_file("a.pdf", "ready"), _file("b.pdf", "extracting"), _file("c.pdf", "embedding")])

    assert "b.pdf" in msg and "c.pdf" in msg and "a.pdf" not in msg


def test_khong_bao_file_dang_doc_da_xoa_hoac_hong():
    assert processing_notice([_file("a.pdf", "uploaded", deleted=True), _file("b.pdf", "failed")]) is None


def test_bao_het_han_muc_chi_khi_co_file_dung_duoc():
    assert budget_notice([_file("a.pdf", "ready")]) is not None
    assert budget_notice([_file("a.pdf", "ready", deleted=True), _file("b.pdf", "failed")]) is None
