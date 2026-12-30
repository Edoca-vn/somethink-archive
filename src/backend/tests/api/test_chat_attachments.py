"""
Plan B, B2 — đính kèm PDF trong chat: lưu file, các trần, API `/api/chat/attachments`.

Ba điều phải giữ, đừng xoá các ca khoá chúng:
  · **Trần ngày và trần dung lượng đếm CẢ file đã xoá mềm.** Không đếm thì xoá rồi gửi lại là lách được trần, và
    triệu chứng duy nhất là ổ đĩa đầy dần.
  · **Hai upload song song không cùng lọt trần** (`test_hai_upload_song_song_chi_mot_lot`). Khoá advisory theo
    người là thứ duy nhất chặn ca này; gỡ nó thì các test tuần tự vẫn xanh.
  · **Của người khác, đã xoá, id rác đều 404 như nhau**, không phải 403 (xem test_chat_conversations.py).

PDF mẫu dựng bằng pypdf; mỗi file mang một metadata ngẫu nhiên để sha256 khác nhau.
"""

import asyncio
import io
import shutil
import time
import unicodedata
import uuid

import pytest
from pypdf import PdfWriter

from app import chat_attachments
from app.config import CHAT_UPLOADS_DIR
from tests.conftest import ADMIN_ID, USER_ID

URL = "/api/chat/attachments"


@pytest.fixture(autouse=True)
def _rl_reset():
    from app.ratelimit import _buckets

    _buckets.clear()
    yield
    _buckets.clear()


@pytest.fixture(autouse=True)
def _khong_xu_ly_nen(monkeypatch):
    """Từ B3, upload xếp xử lý nền ngay, và `httpx.ASGITransport` chạy xong nó trước khi trả response. Các ca ở đây
    kiểm bước LƯU file (trạng thái `uploaded`), nên tắt nó; xử lý nền có file riêng
    `test_chat_attachment_processing.py`."""
    from app import attachment_pipeline

    async def _bo_qua(_attachment_id):
        return None

    monkeypatch.setattr(attachment_pipeline, "process_safe", _bo_qua)


@pytest.fixture(autouse=True)
async def _don_bang(conn):
    """Các trần cộng dồn theo người ⇒ rác của ca trước sẽ chặn ca sau. Xoá theo chiều khoá ngoại: chunk → phiên bản
    trích → file → hội thoại."""
    yield
    await conn.execute("DELETE FROM chat_attachment_chunks")
    await conn.execute("DELETE FROM chat_attachment_extractions")
    await conn.execute("DELETE FROM ai_usage WHERE purpose IN ('extract_chat_attachment', 'embed_chat_attachment')")
    await conn.execute("DELETE FROM chat_attachments")
    await conn.execute("DELETE FROM chat_conversations")
    for uid in (USER_ID, ADMIN_ID):
        shutil.rmtree(CHAT_UPLOADS_DIR / uid, ignore_errors=True)


def _pdf(pages: int = 1, *, user_password: str | None = None, owner_password: str | None = None) -> bytes:
    w = PdfWriter()
    for _ in range(pages):
        w.add_blank_page(width=200, height=200)
    w.add_metadata({"/Title": uuid.uuid4().hex})
    if user_password is not None:
        w.encrypt(user_password=user_password, owner_password=owner_password)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


async def _gui(client, headers, data: bytes, *, name: str = "de.pdf", conv=None):
    form = {"conversation_id": str(conv)} if conv is not None else {}
    return await client.post(URL, headers=headers, files={"file": (name, data, "application/pdf")}, data=form)


async def _hoi_thoai(conn, user_id: str = USER_ID) -> uuid.UUID:
    return await conn.fetchval(
        "INSERT INTO chat_conversations (user_id, title) VALUES ($1, 'có sẵn') RETURNING id", uuid.UUID(user_id),
    )


async def _so_dong(conn, user_id: str = USER_ID) -> int:
    return await conn.fetchval("SELECT count(*) FROM chat_attachments WHERE user_id = $1", uuid.UUID(user_id))


def _ma(r) -> str:
    return r.json()["detail"]["code"]


# ── Upload thành công ────────────────────────────────────────────────────────────────────────────


async def test_upload_khong_kem_hoi_thoai_thi_tao_hoi_thoai_ten_file(client, conn, user_headers):
    data = _pdf(3)
    ten_nfd = unicodedata.normalize("NFD", "Đề cuối kỳ Giải tích.pdf")   # macOS/iOS gửi tên ở dạng NFD

    r = await _gui(client, user_headers, data, name=ten_nfd)

    assert r.status_code == 202
    body = r.json()
    a = body["attachment"]
    assert body["duplicate"] is False
    assert a["conversation_id"] == body["conversation_id"]
    assert a["status"] == "uploaded"
    assert a["page_count"] == 3
    assert a["size_bytes"] == len(data)
    assert a["file_name"] == "Đề cuối kỳ Giải tích.pdf"                 # đã về NFC
    assert a["stats"] is None and a["error_code"] is None

    conv = await conn.fetchrow(
        "SELECT title, title_source, user_id FROM chat_conversations WHERE id = $1",
        uuid.UUID(body["conversation_id"]),
    )
    assert conv["title"] == "Đề cuối kỳ Giải tích.pdf"
    assert conv["title_source"] == "file"
    assert str(conv["user_id"]) == USER_ID

    storage_dir = await conn.fetchval("SELECT storage_dir FROM chat_attachments WHERE id = $1", uuid.UUID(a["id"]))
    assert storage_dir == f"{USER_ID}/{a['id']}"
    assert (CHAT_UPLOADS_DIR / storage_dir / "original.pdf").read_bytes() == data


async def test_upload_vao_hoi_thoai_san_co(client, conn, user_headers):
    cid = await _hoi_thoai(conn)

    r = await _gui(client, user_headers, _pdf(), conv=cid)

    assert r.status_code == 202
    assert r.json()["conversation_id"] == str(cid)
    # Hội thoại có sẵn giữ nguyên tên và nguồn tên.
    conv = await conn.fetchrow("SELECT title, title_source FROM chat_conversations WHERE id = $1", cid)
    assert (conv["title"], conv["title_source"]) == ("có sẵn", "question")


async def test_pdf_chi_co_mat_khau_chu_van_nhan(client, user_headers):
    """Mật khẩu người dùng rỗng thì ai cũng mở được, nên không phải PDF "có mật khẩu"."""
    r = await _gui(client, user_headers, _pdf(2, user_password="", owner_password="chu"))
    assert r.status_code == 202
    assert r.json()["attachment"]["page_count"] == 2


# ── Quyền ────────────────────────────────────────────────────────────────────────────────────────


async def test_khach_bi_401(client):
    r = await _gui(client, {}, _pdf())
    assert r.status_code == 401


async def test_hoi_thoai_cua_nguoi_khac_da_xoa_hoac_id_rac_thi_404(client, conn, user_headers, admin_in_db):
    cua_admin = await _hoi_thoai(conn, ADMIN_ID)
    da_xoa = await _hoi_thoai(conn)
    await conn.execute("UPDATE chat_conversations SET deleted_at = now() WHERE id = $1", da_xoa)

    for conv in (cua_admin, da_xoa, "khong-phai-uuid"):
        r = await _gui(client, user_headers, _pdf(), conv=conv)
        assert r.status_code == 404, conv
        assert _ma(r) == "not_found"
    assert await _so_dong(conn) == 0
    assert await conn.fetchval("SELECT count(*) FROM chat_attachments") == 0


async def test_chi_chu_doc_tai_xoa_duoc(client, conn, user_headers, admin_headers):
    data = _pdf()
    a = (await _gui(client, user_headers, data)).json()["attachment"]
    cid = a["conversation_id"]

    for method, path in (
        ("GET", f"{URL}/{a['id']}"),
        ("GET", f"{URL}/{a['id']}/file"),
        ("GET", f"{URL}?conversation_id={cid}"),
        ("DELETE", f"{URL}/{a['id']}"),
    ):
        r = await client.request(method, path, headers=admin_headers)
        assert r.status_code == 404, (method, path)
        assert _ma(r) == "not_found"

    r = await client.get(f"{URL}/{a['id']}", headers=user_headers)
    assert r.status_code == 200
    assert r.json()["attachment"]["id"] == a["id"]

    r = await client.get(f"{URL}/{a['id']}/file", headers=user_headers)
    assert r.status_code == 200
    assert r.content == data
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith("inline")
    assert r.headers["cache-control"] == "private"

    r = await client.get(URL, params={"conversation_id": cid}, headers=user_headers)
    assert [x["id"] for x in r.json()["attachments"]] == [a["id"]]

    # Admin không xoá được ⇒ file vẫn còn nguyên.
    assert await conn.fetchval(
        "SELECT deleted_at IS NULL FROM chat_attachments WHERE id = $1", uuid.UUID(a["id"])
    )


async def test_xoa_mem_roi_moi_duong_doc_deu_404(client, conn, user_headers):
    a = (await _gui(client, user_headers, _pdf())).json()["attachment"]
    cid = a["conversation_id"]

    assert (await client.delete(f"{URL}/{a['id']}", headers=user_headers)).status_code == 200
    # Xoá MỀM: dòng và file trên đĩa vẫn còn.
    dong = await conn.fetchrow(
        "SELECT deleted_at, storage_dir FROM chat_attachments WHERE id = $1", uuid.UUID(a["id"])
    )
    assert dong["deleted_at"] is not None
    assert (CHAT_UPLOADS_DIR / dong["storage_dir"] / "original.pdf").is_file()

    assert (await client.delete(f"{URL}/{a['id']}", headers=user_headers)).status_code == 404
    assert (await client.get(f"{URL}/{a['id']}", headers=user_headers)).status_code == 404
    assert (await client.get(f"{URL}/{a['id']}/file", headers=user_headers)).status_code == 404
    r = await client.get(URL, params={"conversation_id": cid}, headers=user_headers)
    assert r.status_code == 200
    assert r.json()["attachments"] == []


async def test_hoi_thoai_da_xoa_thi_file_trong_do_cung_404(client, conn, user_headers):
    a = (await _gui(client, user_headers, _pdf())).json()["attachment"]
    await conn.execute(
        "UPDATE chat_conversations SET deleted_at = now() WHERE id = $1", uuid.UUID(a["conversation_id"])
    )

    assert (await client.get(f"{URL}/{a['id']}", headers=user_headers)).status_code == 404
    assert (await client.get(f"{URL}/{a['id']}/file", headers=user_headers)).status_code == 404
    assert (await client.delete(f"{URL}/{a['id']}", headers=user_headers)).status_code == 404
    r = await client.get(URL, params={"conversation_id": a["conversation_id"]}, headers=user_headers)
    assert r.status_code == 404


async def test_id_rac_thi_404(client, user_headers):
    for path in (f"{URL}/abc", f"{URL}/abc/file", f"{URL}?conversation_id=abc"):
        assert (await client.get(path, headers=user_headers)).status_code == 404, path
    assert (await client.delete(f"{URL}/abc", headers=user_headers)).status_code == 404


async def test_danh_sach_cu_truoc_va_bo_file_da_xoa(client, conn, user_headers):
    cid = await _hoi_thoai(conn)
    ids = [(await _gui(client, user_headers, _pdf(), conv=cid)).json()["attachment"]["id"] for _ in range(3)]
    await client.delete(f"{URL}/{ids[1]}", headers=user_headers)

    r = await client.get(URL, params={"conversation_id": str(cid)}, headers=user_headers)
    assert [x["id"] for x in r.json()["attachments"]] == [ids[0], ids[2]]


# ── Kiểm file ────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("data", [b"", b"hello world", b"\x89PNG\r\n\x1a\n" + b"0" * 100, b"%PDF-1.4 hong roi"])
async def test_khong_phai_pdf_hoac_pdf_hong(client, conn, user_headers, data):
    r = await _gui(client, user_headers, data)
    assert r.status_code == 415
    assert _ma(r) == "not_pdf"
    assert await _so_dong(conn) == 0


async def test_file_qua_lon(client, conn, user_headers, monkeypatch):
    monkeypatch.setattr(chat_attachments, "MAX_MB", 1)
    data = _pdf() + b"\0" * (1024 * 1024)
    r = await _gui(client, user_headers, data)
    assert r.status_code == 413
    assert _ma(r) == "too_large"
    assert "1 MB" in r.json()["detail"]["message"]


async def test_pdf_co_mat_khau(client, conn, user_headers):
    r = await _gui(client, user_headers, _pdf(user_password="pw"))
    assert r.status_code == 422
    assert _ma(r) == "encrypted"


async def test_qua_nhieu_trang(client, user_headers, monkeypatch):
    monkeypatch.setattr(chat_attachments, "MAX_PAGES", 2)
    r = await _gui(client, user_headers, _pdf(3))
    assert r.status_code == 422
    assert _ma(r) == "too_many_pages"
    assert (await _gui(client, user_headers, _pdf(2))).status_code == 202


# ── Các trần ─────────────────────────────────────────────────────────────────────────────────────


async def test_tran_file_moi_hoi_thoai_chi_dem_file_chua_xoa(client, conn, user_headers, monkeypatch):
    monkeypatch.setattr(chat_attachments, "MAX_FILES_PER_CONV", 2)
    cid = await _hoi_thoai(conn)
    ids = [(await _gui(client, user_headers, _pdf(), conv=cid)).json()["attachment"]["id"] for _ in range(2)]

    r = await _gui(client, user_headers, _pdf(), conv=cid)
    assert r.status_code == 409
    assert _ma(r) == "too_many_files"

    # Hội thoại khác vẫn gửi được: trần này tính theo hội thoại.
    assert (await _gui(client, user_headers, _pdf())).status_code == 202

    await client.delete(f"{URL}/{ids[0]}", headers=user_headers)
    assert (await _gui(client, user_headers, _pdf(), conv=cid)).status_code == 202


async def test_tran_ngay_tinh_ca_file_da_xoa_va_khong_tinh_hom_qua(client, conn, user_headers, monkeypatch):
    monkeypatch.setattr(chat_attachments, "UPLOADS_PER_USER_DAY", 2)
    # Một file từ hôm qua: không tính vào hôm nay.
    await conn.execute(
        "INSERT INTO chat_attachments (user_id, file_name, size_bytes, sha256, status, storage_dir, created_at) "
        "VALUES ($1, 'cu.pdf', 10, 'x', 'uploaded', 'x', now() - interval '25 hours')",
        uuid.UUID(USER_ID),
    )
    a = (await _gui(client, user_headers, _pdf())).json()["attachment"]
    await client.delete(f"{URL}/{a['id']}", headers=user_headers)
    assert (await _gui(client, user_headers, _pdf())).status_code == 202

    so_hoi_thoai = await conn.fetchval("SELECT count(*) FROM chat_conversations")
    r = await _gui(client, user_headers, _pdf())
    assert r.status_code == 429
    assert _ma(r) == "daily_limit"
    # Upload hỏng khi chưa có hội thoại: hội thoại vừa tạo lùi lại theo transaction, không để lại hội thoại rỗng.
    assert await conn.fetchval("SELECT count(*) FROM chat_conversations") == so_hoi_thoai


async def test_tran_dung_luong_tinh_ca_file_da_xoa(client, conn, user_headers, monkeypatch):
    monkeypatch.setattr(chat_attachments, "STORAGE_PER_USER_MB", 1)
    data = _pdf()
    await conn.execute(
        "INSERT INTO chat_attachments (user_id, file_name, size_bytes, sha256, status, storage_dir, deleted_at) "
        "VALUES ($1, 'da-xoa.pdf', $2, 'x', 'uploaded', 'x', now())",
        uuid.UUID(USER_ID), 1024 * 1024 - len(data) + 1,
    )
    r = await _gui(client, user_headers, data)
    assert r.status_code == 409
    assert _ma(r) == "storage_limit"
    assert "liên hệ admin" in r.json()["detail"]["message"]

    # Vừa khít trần thì vẫn nhận.
    await conn.execute("UPDATE chat_attachments SET size_bytes = size_bytes - 1 WHERE file_name = 'da-xoa.pdf'")
    assert (await _gui(client, user_headers, data)).status_code == 202


async def test_hai_upload_song_song_chi_mot_lot(client, conn, user_headers, monkeypatch):
    """Hội thoại còn đúng 1 chỗ, hai upload cùng lúc: đúng một cái lọt. Gỡ khoá advisory thì ca này hỏng."""
    monkeypatch.setattr(chat_attachments, "MAX_FILES_PER_CONV", 1)
    cid = await _hoi_thoai(conn)
    # Nới rộng khe giữa lúc đếm và lúc INSERT. Không có nó thì thiếu khoá cũng chỉ hỏng khoảng 1/3 số lần chạy.
    ghi_that = chat_attachments._ghi_goc

    def ghi_cham(thu_muc, data):
        time.sleep(0.3)
        ghi_that(thu_muc, data)

    monkeypatch.setattr(chat_attachments, "_ghi_goc", ghi_cham)

    r1, r2 = await asyncio.gather(
        _gui(client, user_headers, _pdf(), conv=cid),
        _gui(client, user_headers, _pdf(), conv=cid),
    )

    assert sorted([r1.status_code, r2.status_code]) == [202, 409]
    assert await conn.fetchval("SELECT count(*) FROM chat_attachments WHERE conversation_id = $1", cid) == 1


async def test_upload_hong_sau_khi_ghi_file_thi_khong_de_lai_thu_muc(client, conn, user_headers, monkeypatch):
    """Lỗi sau lúc ghi `original.pdf` (ở đây: INSERT hỏng) phải xoá thư mục vừa tạo và lùi hội thoại mới."""
    monkeypatch.setattr(chat_attachments, "_THEM_SQL", "SELECT 1/0")

    try:
        r = await _gui(client, user_headers, _pdf())
    except Exception:   # ASGITransport ném lại lỗi của app thay vì trả 500
        r = None
    assert r is None or r.status_code == 500

    assert not any((CHAT_UPLOADS_DIR / USER_ID).glob("*"))
    assert await conn.fetchval("SELECT count(*) FROM chat_conversations") == 0


# ── Gửi trùng file ───────────────────────────────────────────────────────────────────────────────


async def test_gui_trung_file_tra_ban_cu_va_khong_tinh_tran(client, conn, user_headers, monkeypatch):
    monkeypatch.setattr(chat_attachments, "MAX_FILES_PER_CONV", 1)
    monkeypatch.setattr(chat_attachments, "UPLOADS_PER_USER_DAY", 1)
    data = _pdf()
    dau = (await _gui(client, user_headers, data)).json()
    cid = dau["conversation_id"]

    r = await _gui(client, user_headers, data, conv=cid, name="ten-khac.pdf")
    assert r.status_code == 200
    assert r.json()["duplicate"] is True
    assert r.json()["attachment"]["id"] == dau["attachment"]["id"]
    assert await _so_dong(conn) == 1


async def test_xoa_roi_gui_lai_cung_file_thi_thanh_dong_moi(client, conn, user_headers):
    data = _pdf()
    dau = (await _gui(client, user_headers, data)).json()
    cid = dau["conversation_id"]
    await client.delete(f"{URL}/{dau['attachment']['id']}", headers=user_headers)

    r = await _gui(client, user_headers, data, conv=cid)
    assert r.status_code == 202
    assert r.json()["attachment"]["id"] != dau["attachment"]["id"]
    assert await _so_dong(conn) == 2


async def test_cung_file_o_hai_hoi_thoai_khong_phai_trung(client, conn, user_headers):
    data = _pdf()
    await _gui(client, user_headers, data)
    r = await _gui(client, user_headers, data)
    assert r.status_code == 202
    assert r.json()["duplicate"] is False


# ── Hàm thuần ────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("raw, mong", [
    ("C:\\fakepath\\de thi.pdf", "de thi.pdf"),
    ("a/b/c.pdf", "c.pdf"),
    (unicodedata.normalize("NFD", "Đề.pdf"), "Đề.pdf"),
    ("\x00ab\t\tc.pdf ", "ab c.pdf"),
    ("", "tai-lieu.pdf"),
    (None, "tai-lieu.pdf"),
    ("x" * 300 + ".pdf", "x" * 200),
])
def test_clean_file_name(raw, mong):
    assert chat_attachments.clean_file_name(raw) == mong


def test_bao_loi_khi_thu_muc_khong_ghi_duoc(tmp_path, monkeypatch, caplog):
    khoa = tmp_path / "chat_uploads"
    khoa.mkdir(mode=0o500)
    monkeypatch.setattr(chat_attachments, "CHAT_UPLOADS_DIR", khoa)
    chat_attachments.warn_if_storage_not_writable()
    assert "chat_attach.storage_not_writable" in caplog.text

    caplog.clear()
    monkeypatch.setattr(chat_attachments, "CHAT_UPLOADS_DIR", tmp_path)
    chat_attachments.warn_if_storage_not_writable()
    assert "storage_not_writable" not in caplog.text
