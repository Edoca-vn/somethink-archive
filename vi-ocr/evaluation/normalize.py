"""Biến một chuỗi (nhãn chốt hay kết quả OCR) thành danh sách đơn vị để so.

Hai chuỗi cho ra cùng một hình thì phải cho ra cùng danh sách đơn vị. Luật mới chỉ được thêm khi hai
cách viết cho ra cùng một hình; ngoại lệ duy nhất là dấu cách ở ranh giới công thức (luật 3, người dùng
duyệt 22/09/2026). Mỗi lần đổi luật thì tăng NORMALIZE_VERSION, vì số đo cũ và mới không còn so được với
nhau.

Đơn vị: mỗi chữ (NFC) là một đơn vị, dấu cách là một đơn vị, mỗi token LaTeX là một đơn vị. Nên
\\alpha đọc thành \\beta tính là một lỗi, còn "hoa" đọc thành "hòa" cũng là một lỗi.

Luật, theo thứ tự áp:

1. NFC. Mọi khoảng trắng trừ xuống dòng (NBSP, thin space...) thành dấu cách. Bỏ ký tự rộng 0.
2. Dấu đầu dòng (• ● ◦ ▪ - * \\- \\*) đứng đầu dòng và theo sau là dấu cách thành một đơn vị •.
3. Tách công thức: $$…$$, $…$, \\(…\\), \\[…\\]. \\$ là ký tự đô la. $ lẻ không có cặp là ký tự thường.
   Bỏ dấu cách giữa công thức và dấu câu đứng sau (. , ; : ! ? )), và giữa ( với công thức đứng sau:
   "$x$ ." = "$x$.", "( $x$ )" = "($x$)". Luật này không hẳn cùng hình, nhưng MinerU luôn đệm dấu cách
   quanh công thức, chính nhãn chốt cũng không nhất quán (đề 2 block 15 giữ "( $…$ )"), và luật chỉ bỏ
   dấu cách nên không che lỗi đọc chữ.
4. Phần chữ:
   - mọi khoảng trắng, kể cả xuống dòng, gộp thành một dấu cách; bỏ dấu cách ở hai đầu cả chuỗi;
   - thoát markdown về ký tự: \\- \\* \\_ \\& \\% \\#;
   - ký tự trông giống nhau: – — ‐ ‑ ‒ ― − thành -, “ ” „ ‟ thành ", ‘ ’ ‚ ‛ ′ thành ';
   - ... thành …; chuỗi chấm từ 4 dấu . trở lên (… tính 3) thành một đơn vị LEADER; từ 3 dấu _ trở
     lên thành một đơn vị BLANK;
   - vị trí dấu thanh: chỉ ở ba vần mở oa, oe, uy (không âm cuối, không phải qu), thanh đặt ở nguyên
     âm thứ hai, nên hóa = hoá, khỏe = khoẻ, thúy = thuý. Chỗ đặt dấu sai khác vẫn là lỗi (tìên);
   - ký tự toán Unicode đi qua cùng bảng với phần công thức: μ₀ = \\mu_0, x² = x^2, x⁻¹ = x^{-1}.
5. Phần công thức: tách token, dựng cây ngoặc, làm phẳng.
   - \\ + chữ cái là một lệnh, \\ + ký tự khác là một ký hiệu, ký tự khác là một đơn vị, bỏ dấu cách;
   - bỏ giãn cách (\\, \\; \\: \\> \\! \\␣ ~ \\quad \\qquad \\hspace{…}), cỡ ngoặc (\\left \\right
     \\middle \\big… \\Big…; \\left. và \\right. bỏ luôn dấu chấm), kiểu hiển thị (\\limits \\nolimits
     \\displaystyle \\textstyle \\scriptstyle);
   - \\mathrm \\mathit \\mathbf \\boldsymbol \\bm \\mathsf \\mathtt \\operatorname: bỏ vỏ, giữ nội dung;
     \\text \\textrm \\textit \\textbf \\mbox: bỏ vỏ, nội dung là chữ (gộp khoảng trắng thành một dấu
     cách, kể cả ở hai đầu, rồi áp luật của phần chữ), nên "$m \\text{ để } f(x)$" = "$m$ để $f(x)$";
     \\mathbb \\mathcal \\mathfrak \\mathscr giữ, ℝ ℕ ℤ ℚ ℂ = \\mathbb + chữ;
   - tên hàm (\\sin, \\lim, \\max...) tách thành chữ cái: \\sin x = sin x;
   - lệnh cùng nghĩa và ký tự Unicode tương ứng gộp làm một (bảng _SYNONYMS và _SYMBOLS);
   - \\prime thành '; ^ mà đối số chỉ gồm ' thì bỏ ^, nên f^{\\prime} = f';
   - ... thành …;
   - môi trường: pmatrix = ( matrix ), bmatrix = [ matrix ], vmatrix = | matrix |, array = matrix,
     cases = \\{ matrix; aligned, align*, gathered, split chỉ căn dòng nên bỏ vỏ và bỏ &; \\\\ cuối
     cùng trước \\end không vẽ gì nên bỏ; & ngay trước \\\\ hay trước \\end mở một ô trống, không vẽ
     gì nên cũng bỏ;
   - nhóm {…} chỉ còn một đơn vị thì bỏ ngoặc, nhóm rỗng thì bỏ, từ hai đơn vị trở lên thì giữ;
   - lệnh lạ giữ nguyên, tính là một đơn vị.
6. Nối phần chữ và phần công thức theo thứ tự, không đặt $ nào: "của $Y$ thì" = "của Y thì".
"""
import re
import unicodedata

from corpus.syllables import ONSETS, TONE_MARKS, strip_tone

NORMALIZE_VERSION = 2

SPACE = " "
BULLET = "•"
LEADER = r"\dotfill"
BLANK = r"\hrulefill"

_SUPERSCRIPTS = dict(zip("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱᵀᵗ", "0123456789+-=()niTt"))
_SUBSCRIPTS = dict(zip("₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₙᵢⱼₖₘₚₛₜₕₗ", "0123456789+-=()aeoxnijkmpsthl"))

_GREEK = {
    **dict(zip("αβγδεζηθικλμνξπρστυφχψω", (
        r"\alpha \beta \gamma \delta \epsilon \zeta \eta \theta \iota \kappa \lambda \mu \nu \xi \pi \rho "
        r"\sigma \tau \upsilon \phi \chi \psi \omega").split())),
    **dict(zip("ΓΔΘΛΞΠΣΥΦΨΩ", r"\Gamma \Delta \Theta \Lambda \Xi \Pi \Sigma \Upsilon \Phi \Psi \Omega".split())),
    "ϵ": r"\epsilon", "ϕ": r"\phi", "ϑ": r"\vartheta", "ς": r"\varsigma", "µ": r"\mu",
}
_SYMBOLS = {
    "∈": r"\in", "∉": r"\notin", "∋": r"\ni", "∫": r"\int", "∬": r"\iint", "∭": r"\iiint", "∮": r"\oint",
    "∑": r"\sum", "∏": r"\prod", "√": r"\sqrt", "∞": r"\infty", "∂": r"\partial", "∇": r"\nabla",
    "∀": r"\forall", "∃": r"\exists", "∅": r"\emptyset", "∪": r"\cup", "∩": r"\cap", "⊂": r"\subset",
    "⊆": r"\subseteq", "⊃": r"\supset", "⊇": r"\supseteq", "≈": r"\approx", "∼": r"\sim", "≡": r"\equiv",
    "≅": r"\cong", "⊥": r"\perp", "∥": r"\parallel", "±": r"\pm", "∓": r"\mp", "×": r"\times", "÷": r"\div",
    "⇒": r"\Rightarrow", "⇔": r"\Leftrightarrow", "→": r"\to", "←": r"\leftarrow", "↔": r"\leftrightarrow",
    "↦": r"\mapsto", "≤": r"\leq", "≥": r"\geq", "≠": r"\neq", "·": r"\cdot", "⋅": r"\cdot", "∘": r"\circ",
    "∴": r"\therefore", "∧": r"\wedge", "∨": r"\vee", "¬": r"\neg", "∖": r"\setminus", "∝": r"\propto",
    "∠": r"\angle", "⟨": r"\langle", "⟩": r"\rangle", "‖": r"\|", "∣": "|", "⊕": r"\oplus", "⊗": r"\otimes",
    "≪": r"\ll", "≫": r"\gg", "⋯": "…", "⋮": r"\vdots", "⋱": r"\ddots",
}
# Ký tự toán Unicode, đổi thành đơn vị của lệnh LaTeX cùng hình.
_CHAR_UNITS = {
    **{ch: (cmd,) for ch, cmd in {**_GREEK, **_SYMBOLS}.items()},
    **{ch: (r"\mathbb", letter) for ch, letter in zip("ℝℕℤℚℂ", "RNZQC")},
}
_MATH_CHARS = frozenset(_CHAR_UNITS) | frozenset(_SUPERSCRIPTS) | frozenset(_SUBSCRIPTS)

# Lệnh cùng hình quy về một lệnh chung.
_SYNONYMS = {
    r"\rightarrow": r"\to", r"\gets": r"\leftarrow", r"\le": r"\leq", r"\leqslant": r"\leq", r"\ge": r"\geq",
    r"\geqslant": r"\geq", r"\ne": r"\neq", r"\dfrac": r"\frac", r"\tfrac": r"\frac", r"\dots": "…",
    r"\ldots": "…", r"\cdots": "…", r"\widehat": r"\hat", r"\widetilde": r"\tilde", r"\overline": r"\bar",
    r"\overrightarrow": r"\vec", r"\varphi": r"\phi", r"\varepsilon": r"\epsilon", r"\lbrace": r"\{",
    r"\rbrace": r"\}", r"\Vert": r"\|", r"\lVert": r"\|", r"\rVert": r"\|", r"\vert": "|", r"\lvert": "|",
    r"\rvert": "|", r"\mid": "|", r"\prime": "'", r"\%": "%", r"\#": "#", r"\$": "$",
}
_DROP = frozenset({
    r"\,", r"\;", r"\:", r"\>", r"\!", "\\ ", "~", r"\quad", r"\qquad", r"\enspace", r"\thinspace",
    r"\limits", r"\nolimits", r"\displaystyle", r"\textstyle", r"\scriptstyle",
})
_DROP_WITH_ARG = frozenset({r"\hspace", r"\vspace"})
_DELIMITER_SIZES = frozenset({r"\left", r"\right", r"\middle"})
_BIG_RE = re.compile(r"\\[Bb]igg?[lrm]?$")
_FONT_COMMANDS = frozenset({
    r"\mathrm", r"\mathit", r"\mathbf", r"\boldsymbol", r"\bm", r"\mathsf", r"\mathtt", r"\operatorname",
})
_TEXT_COMMANDS = frozenset({r"\text", r"\textrm", r"\textit", r"\textbf", r"\mbox"})
_FUNCTION_NAMES = frozenset(
    "\\" + name for name in
    "sin cos tan cot sec csc ln lg log lim liminf limsup max min sup inf det exp ker dim deg arg gcd mod "
    "bmod arcsin arccos arctan sinh cosh tanh coth Pr hom".split())
_MATRIX_ENVS = {
    "matrix": ((), ()), "array": ((), ()), "pmatrix": (("(",), (")",)), "bmatrix": (("[",), ("]",)),
    "Bmatrix": ((r"\{",), (r"\}",)), "vmatrix": (("|",), ("|",)), "Vmatrix": ((r"\|",), (r"\|",)),
    "cases": ((r"\{",), ()),
}
_ALIGN_ENVS = frozenset({"aligned", "align*", "gathered", "split"})

_ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍⁠﻿"))
_LOOKALIKES = str.maketrans({
    **dict.fromkeys("‐‑‒–—―−", "-"), **dict.fromkeys("“”„‟", '"'), **dict.fromkeys("‘’‚‛′", "'"),
})
_BULLET_RE = re.compile(r"^[ \t]*(?:[•●◦▪]|\\?[-*])[ \t]+", re.MULTILINE)
_ESCAPE_RE = re.compile(r"\\([-*_&%#])")
_SPACE_BEFORE_PUNCT_RE = re.compile(r"^\s+(?=[.,;:!?)])")
_SPACE_AFTER_PAREN_RE = re.compile(r"(?<=\()\s+$")
_WORD_RE = re.compile(r"[^\W\d_]+")
_TEXT_TOKEN_RE = re.compile(
    rf"[.…]+|_{{3,}}|[{re.escape(''.join(_SUPERSCRIPTS))}]+|[{re.escape(''.join(_SUBSCRIPTS))}]+|.", re.DOTALL)
_MATH_TOKEN_RE = re.compile(r"\\([A-Za-z]+)|\\(.)|(\s+)|(.)", re.DOTALL)

_TONE_BY_NAME = {name: mark for mark, name in TONE_MARKS.items()}
_OPEN_RHYMES = ("oa", "oe", "uy")


class _Group(list):
    """Một nhóm {…} trong công thức."""


class _Units(list):
    """Đơn vị đã chuẩn hóa xong (nội dung của \\text{…}), chèn thẳng vào kết quả."""


def units(text: str | None) -> list[str]:
    if not text:
        return []
    text = _BULLET_RE.sub(BULLET + " ", _clean(text))
    out = []
    for is_math, part in _formula_edges(split_math(text)):
        out.extend(_math_units(part) if is_math else _text_units(part))
    return _tidy_spaces(out)


def has_math(text: str | None) -> bool:
    """Chuỗi có công thức, hoặc có ký tự toán Unicode nằm ngoài công thức."""
    parts = split_math(_clean(text or ""))
    return any(is_math or not _MATH_CHARS.isdisjoint(part) for is_math, part in parts)


def split_math(text: str) -> list[tuple[bool, str]]:
    """Cắt chuỗi thành các đoạn (là công thức hay không, nội dung), bỏ các dấu mở và đóng công thức."""
    parts, buf, i, n = [], [], 0, len(text)

    def push(is_math, part):
        if buf:
            parts.append((False, "".join(buf)))
            buf.clear()
        parts.append((is_math, part))

    while i < n:
        if text[i] == "\\" and i + 1 < n:
            nxt = text[i + 1]
            if nxt == "$":
                buf.append("$")
                i += 2
                continue
            if nxt in "([":
                close = "\\)" if nxt == "(" else "\\]"
                j = _find_close(text, i + 2, close)
                if j >= 0:
                    push(True, text[i + 2:j])
                    i = j + 2
                    continue
            buf.append(text[i:i + 2])
            i += 2
        elif text[i] == "$":
            delim = "$$" if text.startswith("$$", i) else "$"
            j = _find_close(text, i + len(delim), delim)
            if j >= 0:
                push(True, text[i + len(delim):j])
                i = j + len(delim)
            else:
                buf.append(delim)
                i += len(delim)
        else:
            buf.append(text[i])
            i += 1
    if buf:
        parts.append((False, "".join(buf)))
    return parts


def _formula_edges(parts: list[tuple[bool, str]]) -> list[tuple[bool, str]]:
    """Bỏ dấu cách giữa công thức và dấu câu đứng sau, và giữa ( với công thức đứng sau (luật 3)."""
    out = []
    for k, (is_math, part) in enumerate(parts):
        if not is_math:
            if k > 0 and parts[k - 1][0]:
                part = _SPACE_BEFORE_PUNCT_RE.sub("", part)
            if k + 1 < len(parts) and parts[k + 1][0]:
                part = _SPACE_AFTER_PAREN_RE.sub("", part)
        out.append((is_math, part))
    return out


def _find_close(text: str, start: int, delim: str) -> int:
    j = start
    while j < len(text):
        if text.startswith(delim, j):
            return j
        j += 2 if text[j] == "\\" else 1
    return -1


def _clean(text: str) -> str:
    text = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")
    return re.sub(r"[^\S\n]", " ", text.translate(_ZERO_WIDTH))


def _tidy_spaces(seq: list[str]) -> list[str]:
    out = []
    for u in seq:
        if u == SPACE and (not out or out[-1] == SPACE):
            continue
        out.append(u)
    if out and out[-1] == SPACE:
        out.pop()
    return out


def _wrap(seq: list[str]) -> list[str]:
    return list(seq) if len(seq) <= 1 else ["{", *seq, "}"]


def _move_tone(word: str) -> str:
    """Vần mở oa, oe, uy: đặt thanh ở nguyên âm thứ hai (hóa thành hoá). Chữ khác giữ nguyên."""
    base, tones = strip_tone(word)
    if len(tones) != 1:
        return word
    low = base.lower()
    if low.endswith(_OPEN_RHYMES) and (low[:-2] == "" or (low[:-2] in ONSETS and low[:-2] != "qu")):
        return unicodedata.normalize("NFC", base + _TONE_BY_NAME[tones[0]])
    return word


def _dot_run(run: str) -> list[str]:
    dots = sum(3 if c == "…" else 1 for c in run)
    if dots >= 4:
        return [LEADER]
    return ["…"] if dots == 3 else list(run)


def _text_units(part: str) -> list[str]:
    part = re.sub(r"\s+", " ", part)
    part = _ESCAPE_RE.sub(r"\1", part).translate(_LOOKALIKES)
    part = _WORD_RE.sub(lambda m: _move_tone(m.group()), part)
    out = []
    for m in _TEXT_TOKEN_RE.finditer(part):
        tok = m.group()
        if tok[0] in ".…":
            out.extend(_dot_run(tok))
        elif tok.startswith("___"):
            out.append(BLANK)
        elif tok[0] in _SUPERSCRIPTS:
            out.extend(("^", *_wrap([_SUPERSCRIPTS[c] for c in tok])))
        elif tok[0] in _SUBSCRIPTS:
            out.extend(("_", *_wrap([_SUBSCRIPTS[c] for c in tok])))
        else:
            out.extend(_CHAR_UNITS.get(tok, (tok,)))
    return out


def _math_units(part: str) -> list[str]:
    return _flatten(_parse_math(part.translate(_LOOKALIKES)))


def _parse_math(src: str) -> list:
    """Tách token và dựng cây ngoặc: mỗi phần tử là một token (str), một _Group hay một _Units."""
    stack = [[]]
    i, n = 0, len(src)
    while i < n:
        m = _MATH_TOKEN_RE.match(src, i)
        start, i = i, m.end()
        name, symbol, space, ch = m.groups()
        top = stack[-1]
        if space:
            continue
        if name is not None:
            if "\\" + name in _TEXT_COMMANDS:
                content, i = _text_argument(src, i)
                top.append(_Units(_text_units(content)))
            else:
                top.append("\\" + name)
        elif symbol is not None:
            top.append("\\ " if symbol.isspace() else "\\" + symbol)
        elif ch == "{":
            stack.append(_Group())
        elif ch == "}":
            if len(stack) > 1:
                group = stack.pop()
                stack[-1].append(group)
            else:
                top.append("}")
        elif ch in _SUPERSCRIPTS or ch in _SUBSCRIPTS:
            table, script = (_SUPERSCRIPTS, "^") if ch in _SUPERSCRIPTS else (_SUBSCRIPTS, "_")
            while i < n and src[i] in table:
                i += 1
            top.extend((script, _Group(table[c] for c in src[start:i])))
        elif ch == ".":
            while i < n and src[i] == ".":
                i += 1
            top.extend(["…"] if i - start == 3 else ["."] * (i - start))
        else:
            top.append(ch)
    while len(stack) > 1:
        group = stack.pop()
        stack[-1].append(group)
    return stack[0]


def _text_argument(src: str, i: int) -> tuple[str, int]:
    """Đối số của \\text ở src[i:]: nội dung trong ngoặc {…}, hoặc một ký tự nếu không có ngoặc."""
    while i < len(src) and src[i].isspace():
        i += 1
    if i >= len(src):
        return "", i
    if src[i] != "{":
        return src[i], i + 1
    depth, j = 0, i
    while j < len(src):
        if src[j] == "\\":
            j += 2
            continue
        if src[j] == "{":
            depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0:
                return src[i + 1:j], j + 1
        j += 1
    return src[i + 1:], len(src)


def _argument(items: list, i: int) -> tuple[list[str], int]:
    """Một đối số bắt đầu ở items[i] (một nhóm hay một token). Trả (đơn vị, vị trí sau đối số)."""
    if i >= len(items):
        return [], i
    item = items[i]
    if isinstance(item, _Group):
        return _flatten(item), i + 1
    if isinstance(item, _Units):
        return list(item), i + 1
    if item in _FONT_COMMANDS:
        return _argument(items, i + 1)
    return _flatten([item]), i + 1


def _environment(items: list, i: int) -> tuple[list[str], int]:
    """items[i] là nhóm tên ngay sau \\begin. Trả (đơn vị, vị trí sau \\end{…})."""
    name = "".join(t for t in items[i] if isinstance(t, str))
    depth, j = 1, i + 1
    while j < len(items):
        if items[j] == r"\begin":
            depth += 1
        elif items[j] == r"\end":
            depth -= 1
            if depth == 0:
                break
        j += 1
    body = items[i + 1:j]
    after = j + 1
    if after < len(items) and isinstance(items[after], _Group):
        after += 1
    if name == "array" and body and isinstance(body[0], _Group):
        body = body[1:]
    inner = _flatten(body)
    while inner and inner[-1] == "\\\\":
        inner.pop()
    inner = _drop_empty_cells(inner)
    if name in _ALIGN_ENVS:
        return [u for u in inner if u != "&"], after
    if name in _MATRIX_ENVS:
        opening, closing = _MATRIX_ENVS[name]
        return [*opening, r"\begin{matrix}", *inner, r"\end{matrix}", *closing], after
    return [rf"\begin{{{name}}}", *inner, rf"\end{{{name}}}"], after


def _drop_empty_cells(seq: list[str]) -> list[str]:
    """Bỏ & ngay trước \\\\ hay cuối môi trường: nó chỉ mở một ô trống ở cuối hàng."""
    kept = []
    for u in reversed(seq):
        if u == "&" and (not kept or kept[-1] == "\\\\"):
            continue
        kept.append(u)
    return kept[::-1]


def _flatten(items: list) -> list[str]:
    out = []
    i = 0
    while i < len(items):
        item = items[i]
        i += 1
        if isinstance(item, _Units):
            out.extend(item)
        elif isinstance(item, _Group):
            out.extend(_wrap(_flatten(item)))
        elif item in _DROP:
            pass
        elif item in _DELIMITER_SIZES or _BIG_RE.match(item):
            if i < len(items) and items[i] == ".":
                i += 1
        elif item in _DROP_WITH_ARG:
            if i < len(items) and items[i] == "*":
                i += 1
            i += 1
        elif item in _FONT_COMMANDS:
            if i < len(items) and items[i] == "*":
                i += 1
            arg, i = _argument(items, i)
            out.extend(arg)
        elif item in _FUNCTION_NAMES:
            out.extend(item[1:])
        elif item in ("^", "_"):
            arg, i = _argument(items, i)
            if item == "^" and arg and all(u == "'" for u in arg):
                out.extend(arg)
            elif arg:
                out.append(item)
                out.extend(_wrap(arg))
        elif item == r"\begin" and i < len(items) and isinstance(items[i], _Group):
            env, i = _environment(items, i)
            out.extend(env)
        else:
            item = _SYNONYMS.get(item, item)
            out.extend(_CHAR_UNITS.get(item, (item,)))
    return out
