"""Dóng hai danh sách đơn vị (nhãn chốt và kết quả OCR), đếm số sửa và phân loại từng chỗ sai.

Phép dóng là Levenshtein chi phí 1/1/1. Khi hòa, thứ tự ưu tiên cố định là thay, xóa, chèn, nên cùng
đầu vào luôn cho cùng phép dóng. Chỗ sai chia thành:

    tone        cùng chữ gốc, chỉ sai thanh (sắc, huyền, hỏi, ngã, nặng)
    mark        cùng chữ gốc, chỉ sai mũ hoặc móc (ă â ê ô ơ ư đ)
    tone_mark   cùng chữ gốc, sai cả hai
    letter      thay bằng chữ hay ký hiệu khác
    space       thêm hoặc bớt dấu cách, hoặc dấu cách bị đọc thành ký tự khác
    insert      thừa một đơn vị
    delete      thiếu một đơn vị

Chữ gốc là chữ đã bỏ mọi dấu kết hợp và đổi đ thành d. CER bỏ dấu so lại trên chữ gốc ở cả hai phía.
"""
import unicodedata
from collections import Counter

from corpus.syllables import strip_tone
from evaluation.normalize import SPACE

ERROR_CLASSES = ("tone", "mark", "tone_mark", "letter", "space", "insert", "delete")


def _table(ref, hyp) -> list[list[int]]:
    dp = [list(range(len(hyp) + 1))]
    for i, r in enumerate(ref, 1):
        prev, row = dp[-1], [i]
        for j, h in enumerate(hyp, 1):
            row.append(min(prev[j - 1] + (r != h), prev[j] + 1, row[j - 1] + 1))
        dp.append(row)
    return dp


def distance(ref, hyp) -> int:
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        row = [i]
        for j, h in enumerate(hyp, 1):
            row.append(min(prev[j - 1] + (r != h), prev[j] + 1, row[j - 1] + 1))
        prev = row
    return prev[-1]


def align(ref: list[str], hyp: list[str]) -> list[tuple[str, str | None, str | None]]:
    """Các thao tác (op, đơn vị nhãn, đơn vị đoán) theo thứ tự; op là equal, sub, delete hay insert."""
    dp = _table(ref, hyp)
    ops, i, j = [], len(ref), len(hyp)
    while i or j:
        if i and j and dp[i][j] == dp[i - 1][j - 1] + (ref[i - 1] != hyp[j - 1]):
            ops.append(("equal" if ref[i - 1] == hyp[j - 1] else "sub", ref[i - 1], hyp[j - 1]))
            i, j = i - 1, j - 1
        elif i and dp[i][j] == dp[i - 1][j] + 1:
            ops.append(("delete", ref[i - 1], None))
            i -= 1
        else:
            ops.append(("insert", None, hyp[j - 1]))
            j -= 1
    ops.reverse()
    return ops


def base_letter(unit: str) -> str:
    """Chữ gốc: bỏ mọi dấu kết hợp, đổi đ thành d. Đơn vị nhiều ký tự (lệnh LaTeX) giữ nguyên."""
    if len(unit) != 1:
        return unit
    stripped = "".join(c for c in unicodedata.normalize("NFD", unit) if not unicodedata.combining(c))
    return stripped.replace("đ", "d").replace("Đ", "D")


def classify(op: str, ref: str | None, hyp: str | None) -> str | None:
    if op == "equal":
        return None
    if op == "insert":
        return "space" if hyp == SPACE else "insert"
    if op == "delete":
        return "space" if ref == SPACE else "delete"
    if SPACE in (ref, hyp):
        return "space"
    if len(ref) == 1 == len(hyp) and base_letter(ref) == base_letter(hyp):
        (ref_base, ref_tones), (hyp_base, hyp_tones) = strip_tone(ref), strip_tone(hyp)
        tone, mark = ref_tones != hyp_tones, ref_base != hyp_base
        return "tone_mark" if tone and mark else "tone" if tone else "mark"
    return "letter"


def words(seq: list[str]) -> list[tuple[str, ...]]:
    """Chuỗi đơn vị liền nhau không có dấu cách. Một công thức không có dấu cách là một từ."""
    out, cur = [], []
    for u in seq:
        if u == SPACE:
            if cur:
                out.append(tuple(cur))
            cur = []
        else:
            cur.append(u)
    if cur:
        out.append(tuple(cur))
    return out


def block_stats(ref: list[str], hyp: list[str]) -> dict:
    errors = Counter(c for c in (classify(*op) for op in align(ref, hyp)) if c)
    ref_words = words(ref)
    return {
        "units": len(ref),
        "edits": sum(errors.values()),
        "edits_nodiac": distance([base_letter(u) for u in ref], [base_letter(u) for u in hyp]),
        "words": len(ref_words),
        "word_edits": distance(ref_words, words(hyp)),
        "errors": {c: errors[c] for c in ERROR_CLASSES},
    }
