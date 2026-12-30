"""
ocr/pipeline.py::ocr_paths(): điểm DUY NHẤT mọi đường gọi MinerU đi qua (app/ocr_trigger.py, ocr/run.py).
Test bằng MineruClient giả (không gọi mạng thật) — trọng tâm: đường KHÔNG tách phải giữ nguyên hành vi
(99% traffic thật, corpus hiện tại dày nhất 92 trang), đường CÓ tách phải gộp lại thành đúng 1 entry
theo data_id GỐC mà caller không cần biết gì đã xảy ra.
"""

import io
import json
import zipfile

import pytest
from pypdf import PdfReader, PdfWriter

from ocr.client.models import FileResult
from ocr.pipeline import ocr_paths
from ocr.split import MINERU_MAX_PAGES, SPLIT_PAGES_PER_PART


def _make_pdf_bytes(n_pages: int) -> bytes:
    writer = PdfWriter()
    for _ in range(n_pages):
        writer.add_blank_page(width=100, height=100)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _make_zip_blob(markdown: str, blocks: list[dict], origin_pages: int) -> bytes:
    """parse_zip() suy page_count từ max(block.page_idx)+1 (không phải từ origin.pdf) — `blocks` truyền
    vào PHẢI có ít nhất 1 block ở page_idx=origin_pages-1 nếu test cần page_count phản ánh đúng
    origin_pages, giống MinerU thật (mỗi trang thường có ít nhất 1 block)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("full.md", markdown)
        zf.writestr("part_content_list.json", json.dumps(blocks, ensure_ascii=False))
        zf.writestr("layout.json", json.dumps({"pdf_info": []}, ensure_ascii=False))
        zf.writestr("part_origin.pdf", _make_pdf_bytes(origin_pages))
    return buf.getvalue()


class _FakeClient:
    """Thay MineruClient thật — responder(files) đóng vai mineru.net trả kết quả cho `run_batch`."""

    def __init__(self, responder):
        self._responder = responder

    async def run_batch(self, files, on_progress=None):
        return self._responder(files)


async def test_tai_lieu_nho_khong_tach_hanh_vi_y_het_truoc_khi_co_bo_tach(tmp_path):
    pdf_path = tmp_path / "doc.pdf"
    pdf_path.write_bytes(_make_pdf_bytes(3))

    def responder(files):
        assert len(files) == 1
        name, _blob, data_id = files[0]
        assert data_id == "doc-1"
        blocks = [{"type": "text", "text": "a", "page_idx": 0}, {"type": "text", "text": "c", "page_idx": 2}]
        zip_blob = _make_zip_blob("nội dung", blocks, 3)
        return [(FileResult(file_name=name, state="done", data_id=data_id), zip_blob)]

    zip_dir = tmp_path / "zips"
    out = await ocr_paths([("doc-1", pdf_path)], client=_FakeClient(responder), zip_dir=zip_dir)

    fr, parsed = out["doc-1"]
    assert fr.state == "done"
    assert parsed.page_count == 3
    assert (zip_dir / "doc-1.zip").exists()


async def test_tach_pdf_qua_kho_va_gop_lai_trong_suot(tmp_path):
    n_pages = SPLIT_PAGES_PER_PART + 50  # > 190, dưới 2×190 → đúng 2 phần
    pdf_path = tmp_path / "book.pdf"
    pdf_path.write_bytes(_make_pdf_bytes(n_pages))

    def responder(files):
        assert len(files) == 2
        results = []
        for name, blob, data_id in files:
            part_pages = len(PdfReader(io.BytesIO(blob)).pages)
            blocks = [{"type": "text", "text": data_id, "page_idx": part_pages - 1}]
            zip_blob = _make_zip_blob(f"md-{data_id}", blocks, part_pages)
            results.append((FileResult(file_name=name, state="done", data_id=data_id), zip_blob))
        return results

    zip_dir = tmp_path / "zips"
    out = await ocr_paths([("book-1", pdf_path)], client=_FakeClient(responder), zip_dir=zip_dir)

    assert list(out.keys()) == ["book-1"]
    fr, parsed = out["book-1"]
    assert fr.state == "done"
    assert parsed.page_count == n_pages
    written = sorted(p.name for p in zip_dir.glob("*"))
    assert written == ["book-1.zip"]  # ĐÚNG 1 file — không có __part nào sót lại


async def test_mot_phan_loi_thi_ca_tai_lieu_failed_khong_ghi_zip(tmp_path):
    n_pages = MINERU_MAX_PAGES + 10  # > 200 → chắc chắn tách (190 + 20)
    pdf_path = tmp_path / "book.pdf"
    pdf_path.write_bytes(_make_pdf_bytes(n_pages))

    def responder(files):
        results = []
        for i, (name, blob, data_id) in enumerate(files):
            if i == 0:
                results.append(
                    (FileResult(file_name=name, state="failed", data_id=data_id, err_msg="timeout"), None)
                )
            else:
                part_pages = len(PdfReader(io.BytesIO(blob)).pages)
                zip_blob = _make_zip_blob("md", [], part_pages)
                results.append((FileResult(file_name=name, state="done", data_id=data_id), zip_blob))
        return results

    zip_dir = tmp_path / "zips"
    out = await ocr_paths([("book-1", pdf_path)], client=_FakeClient(responder), zip_dir=zip_dir)

    fr, parsed = out["book-1"]
    assert fr.state == "failed"
    assert parsed is None
    assert "phần 1/2" in fr.err_msg
    assert not zip_dir.exists() or list(zip_dir.glob("*")) == []
