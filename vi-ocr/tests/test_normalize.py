import pytest

from evaluation.normalize import BLANK, BULLET, LEADER, has_math, split_math, units


def same(*texts):
    first = units(texts[0])
    for text in texts[1:]:
        assert units(text) == first, (texts[0], text)


def differ(a, b):
    assert units(a) != units(b), (a, b)


@pytest.mark.parametrize("a, b", [
    ("hóa học", "hoá học"),
    ("KHỎE", "KHOẺ"),
    ("thúy", "thuý"),
    ("Tối ưu hóa", "Tối ưu hoá"),
])
def test_tone_position_in_open_rhymes(a, b):
    same(a, b)


def test_tone_position_elsewhere_is_kept():
    assert units("quý") == list("quý")
    assert units("hoàn") == list("hoàn")
    differ("tìên", "tiền")


def test_whitespace_and_unicode_cleanup():
    same("a  b", "a\n\nb", "a b", " a b ", "a​ b")
    same("hoá", "hoá")


def test_line_start_bullets():
    same("• Nếu", "- Nếu", "\\- Nếu", "* Nếu", "\\* Nếu", "● Nếu")
    same("x\n- Nếu", "x\n• Nếu")
    assert units("• a")[0] == BULLET
    assert units("a - b") == ["a", " ", "-", " ", "b"]


def test_markdown_escapes_and_lookalikes():
    same("a\\*b", "a*b")
    same("50\\%", "50%")
    same("2020–2021", "2020-2021", "2020—2021", "2020−2021")
    same("“x”", '"x"')
    same("‘x’", "'x'")


def test_dots_and_blanks():
    same("...", "…")
    same("....", "........", "……")
    differ("...", "....")
    assert units("a ....") == ["a", " ", LEADER]
    same("___", "______", "\\_\\_\\_")
    assert units("___") == [BLANK]


def test_math_spacing_and_dollars():
    same("$x _ {2}$", "$x_2$", "$x_{2}$")
    same("của $Y$ thì", "của Y thì")
    same("$\\mathrm{A}$", "A")
    same("$a\\,b$", "$ab$", "$a \\quad b$")
    same("\\(x^2\\)", "$x^2$")
    same("\\[x\\]", "$$x$$", "$x$")


def test_spaces_at_formula_edges():
    same("cho $x$ .", "cho $x$.")
    same("( $x$ )", "($x$)")
    same("$a$ , $b$ ;", "$a$, $b$;")
    differ("$x$ y", "$x$y")
    differ("a ,", "a,")
    differ("$f$ (x)", "$f$(x)")
    differ("cho $x$", "cho$x$")


def test_literal_dollars():
    assert units("data \\$ charges") == list("data $ charges")
    assert units("giá 5$ một") == list("giá 5$ một")
    assert split_math("a $x$ b") == [(False, "a "), (True, "x"), (False, " b")]


def test_synonyms_and_unicode_symbols():
    same("$\\to$", "$\\rightarrow$", "→")
    same("$a \\le b$", "$a \\leq b$", "a≤b")
    same("$\\dfrac{1}{2}$", "$\\frac12$")
    same("$1, \\ldots, n$", "$1, \\dots, n$", "$1, ..., n$")
    same("$\\{x\\}$", "$\\lbrace x \\rbrace$")
    same("$\\varphi$", "$\\phi$", "φ")
    same("$\\|x\\|$", "$\\Vert x \\Vert$", "‖x‖")
    differ("$\\cdot$", "$\\dot$")


def test_unicode_math_in_text():
    same("x²", "$x^{2}$")
    same("x⁻¹", "$x^{-1}$")
    same("μ₀", "$\\mu_{0}$")
    same("$\\mathbb{R}$", "ℝ")
    same("x∈A", "$x \\in A$")
    # Phần chữ giữ dấu cách, công thức thì bỏ, nên hai cách này còn lệch 2 dấu cách.
    differ("x ∈ A", "$x \\in A$")


def test_function_names_and_fonts():
    same("$\\sin x$", "$sin x$")
    same("$\\operatorname{rank} A$", "$rank A$")
    same("$x_\\mathrm{AB}$", "$x_{AB}$", "$x_{\\mathrm{AB}}$")
    differ("$x_{AB}$", "$x_A B$")


def test_primes():
    same("$f^{\\prime}$", "$f'$", "$f^\\prime$", "f′")
    same("$f^{\\prime\\prime}$", "$f''$")


def test_text_inside_math():
    same("$\\text{với mọi}$", "$\\text{ với  mọi }$", "với mọi")
    differ("$\\text{với mọi}$", "$\\text{vớimọi}$")
    same("$\\text{hóa}$", "hoá")
    same("$m \\text{ để } f(x)$", "$m$ để $f(x)$")
    same("$a\\text{ để }b$", "$a \\text{ để } b$")
    differ("$a\\text{để}b$", "$a\\text{ để }b$")


def test_matrix_environments():
    same("$\\left(\\begin{array}{cc} 1 & 2 \\\\ 3 & 4 \\end{array}\\right)$",
         "$\\begin{pmatrix}1&2\\\\3&4\\end{pmatrix}$",
         "$\\begin{pmatrix}1&2\\\\3&4\\\\\\end{pmatrix}$")
    same("$\\begin{cases} x & y \\end{cases}$", "$\\left\\{\\begin{array}{ll} x & y \\end{array}\\right.$")
    same("$\\begin{aligned} a &= b \\end{aligned}$", "$a = b$")
    differ("$\\begin{pmatrix}1\\end{pmatrix}$", "$\\begin{bmatrix}1\\end{bmatrix}$")
    same("$\\begin{array}{cccc} 1 & 2 & & \\\\ 3 & 4 & & \\end{array}$",
         "$\\begin{matrix} 1 & 2 \\\\ 3 & 4 \\end{matrix}$")
    differ("$\\begin{matrix} & 1 \\end{matrix}$", "$\\begin{matrix} 1 \\end{matrix}$")


def test_unit_counts():
    assert units("$\\frac{a}{b}$") == ["\\frac", "a", "b"]
    assert units("$\\frac{ab}{c}$") == ["\\frac", "{", "a", "b", "}", "c"]
    assert units("$\\alpha$") == ["\\alpha"]
    assert units("$\\beta$") == ["\\beta"]
    assert units("$\\foo{x}$") == ["\\foo", "x"]
    assert units("") == [] and units(None) == []


def test_has_math():
    assert has_math("cho $x$")
    assert has_math("x ∈ A")
    assert has_math("x²")
    assert not has_math("Câu 1. Tính …")
    assert not has_math("giá 5$ một")
