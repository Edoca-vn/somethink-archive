"""
PDF mẫu CÓ LỚP CHỮ cho test đính kèm chat (Plan B, B3). pypdf chỉ dựng được trang trắng, không vẽ chữ được, nên
ở đây tự viết byte: font Helvetica, mã một byte, kèm CMap `ToUnicode` để pdfium đọc ra đúng chữ Việt và cả ký
tự ngoài BMP (chữ nghiêng toán 𝑥, cặp surrogate trong CMap).
"""

import uuid


def _utf16_hex(ch: str) -> str:
    return ch.encode("utf-16-be").hex().upper()


def text_pdf(pages: list[list[str]]) -> bytes:
    """Mỗi phần tử là MỘT trang, liệt kê các dòng chữ; danh sách rỗng = trang trắng (như trang scan không có
    lớp chữ). Mỗi file mang một /Title ngẫu nhiên để sha256 khác nhau."""
    extra: dict[str, int] = {}
    for lines in pages:
        for ch in "".join(lines):
            if not " " <= ch <= "~" and ch not in extra:
                extra[ch] = 0x80 + len(extra)
    if len(extra) > 128:
        raise ValueError("quá 128 ký tự ngoài ASCII")

    def encode(line: str) -> str:
        return "".join(f"{extra.get(ch, ord(ch)):02X}" for ch in line)

    bfchar = "".join(f"<{code:02X}> <{_utf16_hex(ch)}>\n" for ch, code in extra.items())
    cmap = (
        "/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
        "/CMapName /Somethink-Test def /CMapType 2 def\n"
        "1 begincodespacerange <00> <FF> endcodespacerange\n"
        "1 beginbfrange <20> <7E> <0020> endbfrange\n"
        + (f"{len(extra)} beginbfchar\n{bfchar}endbfchar\n" if extra else "")
        + "endcmap CMapName currentdict /CMap defineresource pop end end\n"
    )

    objects: list[bytes] = []   # objects[i] là đối tượng số i + 1

    def add(body: str | bytes) -> int:
        objects.append(body.encode("latin-1") if isinstance(body, str) else body)
        return len(objects)

    def stream(data: str) -> bytes:
        raw = data.encode("latin-1")
        return b"<< /Length %d >>\nstream\n" % len(raw) + raw + b"\nendstream"

    catalog = add("")             # điền sau, khi biết số đối tượng của /Pages
    pages_obj = add("")
    cmap_obj = add(stream(cmap))
    font_obj = add(f"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /ToUnicode {cmap_obj} 0 R >>")
    kids = []
    for lines in pages:
        ops = []
        y = 780
        for line in lines:
            ops.append(f"BT /F1 10 Tf 20 {y} Td <{encode(line)}> Tj ET")
            y -= 14
        content_obj = add(stream("\n".join(ops)))
        kids.append(add(
            f"<< /Type /Page /Parent {pages_obj} 0 R /MediaBox [0 0 600 800] "
            f"/Resources << /Font << /F1 {font_obj} 0 R >> >> /Contents {content_obj} 0 R >>"
        ))
    objects[catalog - 1] = f"<< /Type /Catalog /Pages {pages_obj} 0 R >>".encode()
    objects[pages_obj - 1] = (
        f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] /Count {len(kids)} >>".encode()
    )
    info = add(f"<< /Title ({uuid.uuid4().hex}) >>")

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += b"trailer\n<< /Size %d /Root %d 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1, catalog, info, xref,
    )
    return bytes(out)
