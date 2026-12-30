"""Cờ nhiễu tự động cho nhãn. Chỉ GẮN CỜ, không bao giờ sửa nhãn.

Nhãn là chữ MinerU hoặc chữ admin gõ lại, và cả hai đều còn lỗi: đo 21/09/2026, 8/16 block soi thử
có lỗi. Cờ dùng để lọc khi train và để ưu tiên khi soát tay. Có cờ không có nghĩa là nhãn chắc chắn sai.
"""
import difflib
import unicodedata

from corpus.syllables import VI_LETTERS, invalid_syllables

FLAGS = ("handwriting", "known_bad_label", "not_transcription", "odd_letters", "greek_in_word",
         "invalid_syllable", "rewritten", "inline_math", "edge_clipped", "empty_label")
# Chữ admin khác chữ MinerU tới mức này thì có thể admin đã viết lại, chứ không chỉ sửa lỗi nhận
# dạng. Khi đó nhãn có thể không còn khớp ảnh (lúc soi có block admin xóa hẳn một dòng).
REWRITTEN_RATIO = 0.8


def _is_letter(ch: str) -> bool:
    return unicodedata.category(ch).startswith("L")


def _is_greek(ch: str) -> bool:
    return _is_letter(ch) and "GREEK" in unicodedata.name(ch, "")


def _is_latin(ch: str) -> bool:
    return _is_letter(ch) and "LATIN" in unicodedata.name(ch, "")


def is_odd_letter(ch: str) -> bool:
    """Chữ cái không thể có trong văn bản tiếng Việt: ā ǎ ǒ î, chữ Kirin З, chữ Hangul...

    Chữ Hy Lạp không tính, vì thường là ký hiệu toán thật (α, σ, π). Chữ Hy Lạp dính giữa chữ Latin
    thì đã có cờ greek_in_word lo.
    """
    if ch.isascii() or ch in VI_LETTERS or not _is_letter(ch):
        return False
    return not _is_greek(ch)


def greek_in_word_spans(s: str) -> list[tuple[int, int]]:
    """Vị trí các chuỗi chữ Hy Lạp kẹp giữa hai chữ Latin, kiểu 'tαp', 'dειn': MinerU đọc nhầm chữ Việt.

    'σdxdy' hay '2π' không tính vì chỉ dính chữ ở một phía.
    """
    spans, i, n = [], 0, len(s)
    while i < n:
        if not _is_greek(s[i]):
            i += 1
            continue
        j = i
        while j < n and _is_greek(s[j]):
            j += 1
        if i > 0 and j < n and _is_latin(s[i - 1]) and _is_latin(s[j]):
            spans.append((i, j))
        i = j
    return spans


def has_greek_in_word(s: str) -> bool:
    return bool(greek_in_word_spans(s))


def ordered(flags) -> list[str]:
    """Xếp cờ theo thứ tự cố định của FLAGS, để file xuất ra lần nào cũng giống hệt."""
    return [f for f in FLAGS if f in flags]


def label_flags(block_type: str, bl, manual_image: bool) -> list[str]:
    """Các cờ tính được từ nhãn. Riêng edge_clipped cần ảnh trang nên build.py gắn sau."""
    label = unicodedata.normalize("NFC", bl.label)
    found = set()
    if bl.remove_reason == "handwriting":
        found.add("handwriting")
    if bl.remove_reason == "ocr_error":
        found.add("known_bad_label")
    if manual_image:
        found.add("not_transcription")
    if any(is_odd_letter(ch) for ch in label):
        found.add("odd_letters")
    if has_greek_in_word(label):
        found.add("greek_in_word")
    if invalid_syllables(label):
        found.add("invalid_syllable")
    if bl.source == "admin_replace":
        ratio = difflib.SequenceMatcher(None, bl.text_mineru, bl.label, autojunk=False).ratio()
        if ratio < REWRITTEN_RATIO:
            found.add("rewritten")
    # Block equation nào cũng có $$ nên không tính; cờ này chỉ nhắm công thức lẫn trong dòng chữ (câu 7).
    if block_type != "equation" and "$" in label:
        found.add("inline_math")
    if not label.strip():
        found.add("empty_label")
    return ordered(found)
