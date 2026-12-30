"""`app/middleware.py` + `app/logging_setup.py` — lớp ngoài cùng của app.

Phần lớn chạy trên một app FastAPI tí hon lắp ĐÚNG như `app/main.py` (middleware + exception handler),
để có route ném lỗi và thư mục /files/ riêng mà không phải thêm route thử vào app thật. Hai ca cuối
kiểm chính `app.main` để chắc dây nối ở đó không bị tháo.
"""

import logging
import re

import httpx
import pytest
from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from app import logging_setup, middleware
from app.logging_setup import LOGGED_MARK, request_id_var, setup_logging
from app.middleware import RequestContextMiddleware, internal_error_handler

RID_SINH = re.compile(r"[0-9a-f]{12}")


@pytest.fixture
def mini_app(tmp_path):
    (tmp_path / "x.html").write_text("<script>alert(1)</script>", encoding="utf-8")
    (tmp_path / "a.pdf").write_bytes(b"%PDF-1.4 test")

    app = FastAPI()
    app.add_middleware(RequestContextMiddleware)
    app.add_exception_handler(Exception, internal_error_handler)

    @app.get("/ok")
    async def ok():
        return {"ok": True}

    @app.get("/boom")
    async def boom():
        raise RuntimeError("boom")

    @app.get("/who")
    async def who(request: Request):
        request.state.user_id = "u-1"   # việc `auth.get_current_user` làm ở app thật
        return {}

    @app.get("/stream")
    async def stream():
        async def gen():
            for i in range(3):
                yield f"{i}\n"
        return StreamingResponse(gen(), media_type="application/x-ndjson")

    app.mount("/files", StaticFiles(directory=tmp_path), name="files")
    return app


@pytest.fixture
async def mini(mini_app):
    # raise_app_exceptions=False: ServerErrorMiddleware gửi response 500 rồi RE-RAISE (để uvicorn biết).
    # Mặc định httpx ném lại exception đó vào test thay vì trả response mà người dùng thật nhận được.
    transport = httpx.ASGITransport(app=mini_app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


def _access_lines(caplog) -> list[logging.LogRecord]:
    return [r for r in caplog.records if r.name == "app.access"]


# ── Header ────────────────────────────────────────────────────────────────────────


async def test_response_thuong_co_nosniff_va_request_id(mini):
    r = await mini.get("/ok")
    assert r.status_code == 200
    assert r.headers["x-content-type-options"] == "nosniff"
    assert RID_SINH.fullmatch(r.headers["x-request-id"])


async def test_request_id_cua_client_duoc_dung_lai(mini):
    """Proxy/client đã gắn mã thì giữ mã đó, để log hai phía nối được với nhau."""
    r = await mini.get("/ok", headers={"X-Request-ID": "caddy-abc.123"})
    assert r.headers["x-request-id"] == "caddy-abc.123"


@pytest.mark.parametrize("xau", ["x" * 65, "có dấu", "a b", "a;b"])
async def test_request_id_sai_dang_bi_thay(mini, xau):
    """Mã client gửi đi thẳng vào log ⇒ chỉ nhận đúng dạng an toàn, còn lại sinh mã mới."""
    r = await mini.get("/ok", headers={"X-Request-ID": xau.encode("utf-8")})
    assert RID_SINH.fullmatch(r.headers["x-request-id"])


async def test_files_html_bi_ep_tai_xuong(mini):
    """Chống stored-XSS: .html người dùng tải lên không được render trong origin của trang."""
    r = await mini.get("/files/x.html")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/octet-stream"
    assert r.headers["content-disposition"] == "attachment"
    assert r.headers["x-content-type-options"] == "nosniff"


async def test_files_pdf_van_xem_inline(mini):
    r = await mini.get("/files/a.pdf")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert "content-disposition" not in r.headers


async def test_stream_di_qua_nguyen_ven(mini):
    """Middleware chỉ bọc `send`, không đệm: stream NDJSON của /api/chat phải ra đủ và đúng thứ tự."""
    r = await mini.get("/stream")
    assert r.text == "0\n1\n2\n"
    assert RID_SINH.fullmatch(r.headers["x-request-id"])


# ── Lỗi 500 ───────────────────────────────────────────────────────────────────────


async def test_loi_khong_ai_bat_tra_json_500_kem_ma_tra_cuu(mini, caplog):
    """Người dùng chụp màn hình là đủ mã để tìm log: `detail` (frontend in ra) chứa đúng mã ở header."""
    r = await mini.get("/boom")
    assert r.status_code == 500
    rid = r.headers["x-request-id"]
    assert RID_SINH.fullmatch(rid)
    assert r.json() == {"detail": f"Lỗi máy chủ (mã tra cứu {rid})."}

    loi = [x for x in caplog.records if x.name == "app.error"]
    assert len(loi) == 1 and loi[0].exc_info is not None, "traceback phải được ghi, kèm rid"
    assert getattr(loi[0].exc_info[1], LOGGED_MARK) is True

    (dong,) = _access_lines(caplog)
    assert dong.getMessage().startswith("GET /boom 500 ")
    assert "error=RuntimeError" in dong.getMessage()
    assert dong.levelno == logging.WARNING


def test_traceback_lap_cua_uvicorn_bi_bo():
    """uvicorn ghi lại exception mà handler đã ghi ⇒ bỏ bản không có rid, giữ bản của uvicorn khi handler
    chưa từng thấy exception (lỗi xảy ra sau khi đã gửi header)."""
    loc = logging_setup._DropLoggedExceptions()

    def ban_ghi(exc):
        return logging.LogRecord("uvicorn.error", logging.ERROR, __file__, 1,
                                 "Exception in ASGI application\n", None, (type(exc), exc, None))

    da_ghi = RuntimeError("x")
    setattr(da_ghi, LOGGED_MARK, True)
    assert loc.filter(ban_ghi(da_ghi)) is False
    assert loc.filter(ban_ghi(RuntimeError("y"))) is True


# ── Access log ────────────────────────────────────────────────────────────────────


async def test_access_log_ghi_nguoi_dung_va_khong_ghi_query_string(mini, caplog):
    """Query string bị bỏ: link xác nhận email / đặt lại mật khẩu chở token ở đó."""
    caplog.set_level(logging.INFO, logger="app.access")
    await mini.get("/who?token=bi-mat")

    (dong,) = _access_lines(caplog)
    msg = dong.getMessage()
    assert msg.startswith("GET /who 200 ttfb_ms=")
    assert "user=u-1" in msg
    assert "bi-mat" not in msg
    assert dong.levelno == logging.INFO


async def test_request_cham_len_warning(mini, caplog, monkeypatch):
    monkeypatch.setattr(middleware, "SLOW_REQUEST_MS", -1)
    caplog.set_level(logging.INFO, logger="app.access")
    await mini.get("/ok")

    (dong,) = _access_lines(caplog)
    assert dong.levelno == logging.WARNING


# ── logging_setup ─────────────────────────────────────────────────────────────────


@pytest.fixture
def khoi_phuc_log(monkeypatch):
    """`setup_logging()` sửa cấu hình log toàn process ⇒ dựng lại như lúc test chạy (LOG_DIR rỗng)."""
    yield
    monkeypatch.setenv("LOG_DIR", "")
    setup_logging()


def test_file_log_co_rid(tmp_path, monkeypatch, khoi_phuc_log):
    monkeypatch.setenv("LOG_DIR", str(tmp_path))
    setup_logging()

    token = request_id_var.set("abc123def456")
    try:
        logging.getLogger("app.test").info("xin chao")
    finally:
        request_id_var.reset(token)
    logging.getLogger("app.test").info("ngoai request")

    for h in logging.getLogger().handlers:
        h.flush()
    noi_dung = (tmp_path / "app.log").read_text(encoding="utf-8")
    assert "INFO app.test rid=abc123def456 | xin chao" in noi_dung
    assert "INFO app.test rid=- | ngoai request" in noi_dung


def test_goi_lai_khong_nhan_doi_handler(tmp_path, monkeypatch, khoi_phuc_log):
    """Gọi lại chỉ thay handler của chính nó — không chồng thêm, không gỡ handler của người khác."""
    monkeypatch.setenv("LOG_DIR", str(tmp_path))
    setup_logging()
    truoc = list(logging.getLogger().handlers)
    setup_logging()
    sau = logging.getLogger().handlers
    assert len(sau) == len(truoc)


def test_khong_ghi_duoc_file_van_khoi_dong(tmp_path, monkeypatch, khoi_phuc_log, caplog):
    """Thư mục mount chưa chown cho uid 10001 thì app vẫn phải lên, chỉ mất file log — và nói ra điều đó."""
    vat_can = tmp_path / "la-file"
    vat_can.write_text("")
    monkeypatch.setenv("LOG_DIR", str(vat_can / "logs"))
    setup_logging()

    assert any("logging.file_disabled" in r.getMessage() for r in caplog.records)


# ── Dây nối trong app.main ────────────────────────────────────────────────────────


def test_app_that_dang_ky_exception_handler():
    from app.main import app

    assert app.exception_handlers.get(Exception) is internal_error_handler
    assert any(m.cls is RequestContextMiddleware for m in app.user_middleware)


async def test_app_that_tra_request_id(client):
    r = await client.get("/health")
    assert r.status_code == 200
    assert r.headers["x-content-type-options"] == "nosniff"
    assert RID_SINH.fullmatch(r.headers["x-request-id"])
