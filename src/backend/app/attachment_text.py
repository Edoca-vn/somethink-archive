"""
Làm sạch chữ thô `pdf_render.extract_text_layer` trả về cho từng trang PDF đính kèm, và quyết trang nào dùng được
chữ đó, trang nào phải gửi vision (Plan B, B3). Hàm thuần, không đụng pdfium hay DB.

Các ngưỡng chốt bằng số đo trên 100 PDF ở `data/uploads` của dev (881 trang, 25/10/2026):
  · 639 trang có ≥ 40 ký tự không phải khoảng trắng, 225 trang 0 ký tự (scan), 17 trang 1–39 ký tự. Cả 17 trang
    đó đều chỉ có dòng tiêu đề ("GIẢI", "Multilayers Perceptron"), phần thân là ảnh hay công thức ⇒ đi vision.
  · 0 trang có tỉ lệ rác > 0,20. Ngưỡng rác chỉ là lưới an toàn cho PDF font hỏng.
  · 78 trang có chữ nghiêng toán Word xuất ra (𝑖 𝑦 𝑛, khối U+1D400–1D7FF). Để nguyên thì "𝑥" và "x" là hai chữ
    khác nhau với embedding lẫn với người đọc trích dẫn ⇒ NFKC, nhưng CHỈ trong khối đó: NFKC cả trang sẽ đổi luôn
    "½", "²", "ﬁ" của văn bản thường.
  · Ký tự điều khiển pdfium trả: `\x02` là gạch nối mềm cuối dòng ("hyper\x02boloid"), nối liền lại. Các ký tự
    `\x0c \x12 \x13 \x01 \x1a` và vùng private-use U+F8EB–F8F8 là mảnh ngoặc lớn của PDF làm bằng LaTeX: tính vào
    rác rồi bỏ.
  · Font cũ TCVN3/VNI: không gặp trường hợp thật nào (4 trang nghi đều là ký hiệu toán trong file Unicode) ⇒
    CHƯA xử lý. Trang như vậy ra chữ vô nghĩa nhưng qua ngưỡng, nên không đi vision.

Đổi luật ở đây thì tăng `EXTRACTOR_VERSION`: phiên bản trích cũ ghi số này, để sau biết file nào cần trích lại.
"""

import re
import unicodedata

EXTRACTOR_VERSION = 1
TEXT_PAGE_MIN_CHARS = 40      # ký tự không phải khoảng trắng, đếm SAU khi làm sạch
TEXT_PAGE_MAX_GARBAGE = 0.20  # rác / (rác + chữ thật), đếm TRƯỚC khi bỏ rác

_SOFT_HYPHEN = re.compile(r"\x02\n?")
_TRAILING_SPACE = re.compile(r"[ \t]+\n")
_BLANK_LINES = re.compile(r"\n{3,}")


def _is_garbage(ch: str) -> bool:
    if ch == "�":
        return True
    cat = unicodedata.category(ch)
    if cat == "Cc":
        return ch not in "\n\t"
    return cat in ("Co", "Cs")


def _is_math_alnum(ch: str) -> bool:
    # U+210E (ℎ) là chữ h nghiêng toán: khối U+1D400 chừa trống đúng chỗ đó và trỏ sang đây.
    return "\U0001d400" <= ch <= "\U0001d7ff" or ch == "ℎ"


def clean_page_text(raw: str) -> tuple[str, int, float]:
    """Chữ thô một trang → (chữ sạch, số ký tự không phải khoảng trắng, tỉ lệ rác).

    Thứ tự: xuống dòng Windows và gạch nối mềm → đếm rác → bỏ rác → NFKC chữ toán → bỏ khoảng trắng cuối dòng,
    gộp dòng trống. Tỉ lệ rác đếm trước khi bỏ: bỏ rồi mới đếm thì trang toàn rác ra 0.
    """
    s = (raw or "").replace("\r\n", "\n").replace("\r", "\n")
    s = _SOFT_HYPHEN.sub("", s)

    n_garbage = n_real = 0
    kept: list[str] = []
    for ch in s:
        if _is_garbage(ch):
            n_garbage += 1
            continue
        if not ch.isspace():
            n_real += 1
        kept.append(unicodedata.normalize("NFKC", ch) if _is_math_alnum(ch) else ch)
    garbage_ratio = n_garbage / (n_garbage + n_real) if n_garbage + n_real else 0.0

    text = _TRAILING_SPACE.sub("\n", "".join(kept))
    text = _BLANK_LINES.sub("\n\n", text).strip()
    return text, sum(1 for ch in text if not ch.isspace()), garbage_ratio


def page_ok(n_chars: int, garbage_ratio: float) -> bool:
    """Trang dùng được chữ của text layer; không thì phải gửi vision."""
    return n_chars >= TEXT_PAGE_MIN_CHARS and garbage_ratio <= TEXT_PAGE_MAX_GARBAGE
