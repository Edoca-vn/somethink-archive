"""So nhãn mới với nhãn cũ theo từ, bỏ qua khác biệt về khoảng trắng.

Nhãn cũ của MinerU gộp các dòng của đoạn, còn nhãn soát xuống dòng như ảnh (docs/labeling.md). Nên
khi so, xuống dòng và số dấu cách không tính là khác. Công thức $...$ được coi là một từ, và dấu cách
bên trong nó cũng không tính, trừ dấu cách trong \\text{...}: đó là chữ thật.
"""
import difflib
import re
import unicodedata

_TOKEN_RE = re.compile(r"\$\$.*?\$\$|\$.*?\$|[^\s$]+|\$", re.DOTALL)
_SPACE_RE = re.compile(r"\s+")
_TEXT_CMD_RE = re.compile(r"(\\(?:text|textbf|textit|textrm|mathrm|operatorname|mbox))\s*\{([^{}]*)\}")


def _math_form(formula: str) -> str:
    """Dạng so của một công thức: bỏ mọi khoảng trắng, riêng khoảng trắng trong \\text{...} thì giữ một dấu cách."""
    kept = _TEXT_CMD_RE.sub(lambda m: m.group(1) + "{" + _SPACE_RE.sub("\0", m.group(2)) + "}", formula)
    return _SPACE_RE.sub("", kept).replace("\0", " ")


def tokens(text: str) -> list[tuple[str, int, int]]:
    """Các từ của text: (dạng dùng để so, đầu, cuối). Vị trí tính trên chính text, nên truyền text đã NFC."""
    out = []
    for m in _TOKEN_RE.finditer(text):
        word = m.group()
        out.append((_math_form(word) if word.startswith("$") else word, m.start(), m.end()))
    return out


def normalize(text: str) -> str:
    """Dạng dùng để so hai nhãn: NFC, công thức bỏ dấu cách, các từ cách nhau đúng một dấu cách."""
    return " ".join(t for t, _, _ in tokens(unicodedata.normalize("NFC", text)))


def _opcodes(a, b):
    return difflib.SequenceMatcher(None, [t for t, _, _ in a], [t for t, _, _ in b], autojunk=False).get_opcodes()


def word_diff(old: str, new: str) -> list[tuple[str, str]]:
    """Các đoạn (loại, chữ) để hiện chỗ new khác old. Ghép các đoạn same và add lại thì ra đúng new (NFC).

    same: đoạn của new giống old. add: từ chỉ new có. del: từ chỉ old có, nối bằng dấu cách.
    """
    old, new = unicodedata.normalize("NFC", old), unicodedata.normalize("NFC", new)
    a, b = tokens(old), tokens(new)
    if not b:
        return ([("del", " ".join(old[s:e] for _, s, e in a))] if a else []) + ([("same", new)] if new else [])

    def gap_after(j):  # khoảng trắng sau từ thứ j của new, tới từ kế tiếp
        return new[b[j][2]:b[j + 1][1] if j + 1 < len(b) else len(new)]

    out = [("same", new[:b[0][1]])] if b[0][1] else []
    for op, i0, i1, j0, j1 in _opcodes(a, b):
        if op in ("delete", "replace"):
            out.append(("del", " ".join(old[s:e] for _, s, e in a[i0:i1])))
        if op == "equal":
            out.append(("same", new[b[j0][1]:b[j1 - 1][2]] + gap_after(j1 - 1)))
        elif op in ("insert", "replace"):
            out.append(("add", new[b[j0][1]:b[j1 - 1][2]]))
            if gap_after(j1 - 1):
                out.append(("same", gap_after(j1 - 1)))
    return out


def keep_old_forms(old: str, new: str) -> str:
    """new (NFC), nhưng công thức nào giống công thức tương ứng của old thì lấy đúng cách viết của old.

    "Giống" là chỉ khác dấu cách, như `x^{2}` và `x ^ {2}`. Chữ ngoài công thức và cách xuống dòng
    của new giữ nguyên. Nhờ vậy nhãn đã soát giữ LaTeX của nhãn cũ ở những chỗ nó đúng.
    """
    old, new = unicodedata.normalize("NFC", old), unicodedata.normalize("NFC", new)
    a, b = tokens(old), tokens(new)
    out, pos = [], 0
    for op, i0, i1, j0, j1 in _opcodes(a, b):
        if op == "equal":
            for (_, old_start, old_end), (_, start, end) in zip(a[i0:i1], b[j0:j1]):
                out += [new[pos:start], old[old_start:old_end]]
                pos = end
    return "".join(out) + new[pos:]
