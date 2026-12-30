"""Hàm thuần của bản đọc tài liệu (`app/document_reader.py`): loại file, đổi ảnh sang PDF, file chữ và notebook."""

import io
import json

from PIL import Image

from app import attachment_chunking, document_reader, pdf_render


def test_loai_file_theo_duoi_file_da_luu():
    kind = document_reader.file_kind
    assert kind("book", "abc.pdf") == "pdf"
    assert kind("exam", "abc.JPG") == "image"
    assert kind("slides", "abc.pptx") == "office"
    assert kind("note", "abc.md") == "prose"
    assert kind("note", "abc.py") == "code"
    assert kind("note", "abc.ipynb") == "notebook"
    assert kind("note", "abc.zip") is None
    assert kind("note", "abc") is None
    assert kind("link", "abc.pdf") is None
    assert kind("other", None) is None


def test_anh_thanh_pdf_mot_trang():
    buf = io.BytesIO()
    Image.new("RGBA", (40, 30), (255, 0, 0, 128)).save(buf, "PNG")

    pdf = document_reader.image_to_pdf(buf.getvalue())

    assert pdf.startswith(b"%PDF")
    assert pdf_render.count_pages(pdf) == 1


def test_notebook_lay_chu_cac_o_bo_output():
    nb = {"cells": [
        {"cell_type": "markdown", "source": ["# Hồi quy\n", "Mô tả bài."]},
        {"cell_type": "code", "source": "x = 1\nprint(x)", "outputs": [{"text": "1"}]},
        {"cell_type": "code", "source": ""},
    ]}

    text = document_reader.notebook_text(json.dumps(nb).encode())

    assert text == "# Hồi quy\nMô tả bài.\n\n```\nx = 1\nprint(x)\n```"


def test_file_chu_la_mot_trang_cat_o_tran(monkeypatch):
    monkeypatch.setattr(document_reader, "MAX_CHARS", 10)

    pages, truncated = document_reader.text_pages("code", b"print(1)\r\nprint(2)\x00")
    assert pages == [(1, "print(1)\np", "text_layer")] and truncated is True

    pages, truncated = document_reader.text_pages("prose", "Một đoạn.".encode())
    assert pages == [(1, "Một đoạn.", "vision")] and truncated is False

    assert document_reader.text_pages("notebook", b"{hong") == ([], False)


def test_chunk_file_chu_khong_co_trang():
    pages = [(1, "# Mở đầu\n\n" + "Nội dung giáo trình. " * 30, "vision")]
    chunks = document_reader.strip_text_pages("Ghi chú", attachment_chunking.chunk_pages("Ghi chú", pages))

    assert chunks
    for c in chunks:
        assert c["page_from"] is None and c["page_to"] is None and c["source"] == "text_file"
        assert "tr. 1" not in c["content"].split("\n", 1)[0]
    assert chunks[0]["content"].startswith("[Ghi chú · Mở đầu]")
