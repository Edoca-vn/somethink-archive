"""
app/routes/documents.py::_max_bytes: trần upload theo loại tài liệu. Test thuần trên hàm/hằng, không
qua HTTP thật — xem docstring tests/api/test_documents_routes.py (upload multipart cố ý không test ở
tầng route vì cần file thật + drive mock phức tạp).
"""

from app.routes.documents import _max_bytes


def test_book_slides_note_tran_200mb_khop_dung_luong_that_cua_mineru():
    for doc_type in ("book", "slides", "note"):
        assert _max_bytes(doc_type) == 200 * 1024 * 1024


def test_loai_khac_giu_nguyen_tran_mac_dinh():
    assert _max_bytes("exam") == 20 * 1024 * 1024
    assert _max_bytes("other") == 20 * 1024 * 1024
