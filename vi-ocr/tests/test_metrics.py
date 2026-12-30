import pytest

from evaluation.metrics import align, block_stats, classify, distance, words
from evaluation.normalize import units


def errors_of(ref, hyp):
    return {c: n for c, n in block_stats(units(ref), units(hyp))["errors"].items() if n}


@pytest.mark.parametrize("a, b, d", [
    ("kitten", "sitting", 3), ("", "abc", 3), ("abc", "", 3), ("", "", 0), ("abc", "abc", 0), ("ab", "ba", 2),
])
def test_distance(a, b, d):
    assert distance(list(a), list(b)) == d
    ops = align(list(a), list(b))
    assert sum(op != "equal" for op, _, _ in ops) == d


@pytest.mark.parametrize("a, b", [("kitten", "sitting"), ("Phát biểu", "Phátbiểu"), ("", "xy"), ("xy", "")])
def test_alignment_rebuilds_both_sides(a, b):
    ops = align(list(a), list(b))
    assert "".join(r for _, r, _ in ops if r is not None) == a
    assert "".join(h for _, _, h in ops if h is not None) == b


def test_alignment_is_deterministic():
    assert align(list("ab"), list("ba")) == align(list("ab"), list("ba"))
    # Hòa thì ưu tiên thay trước xóa và chèn.
    assert align(list("ab"), list("ba")) == [("sub", "a", "b"), ("sub", "b", "a")]


@pytest.mark.parametrize("ref, hyp, cls", [
    ("hóa", "hòa", "tone"),
    ("ĐỀ", "DỀ", "mark"),
    ("ố", "ồ", "tone"),
    ("ố", "o", "tone_mark"),
    ("ư", "u", "mark"),
    ("a", "b", "letter"),
    ("A", "a", "letter"),
])
def test_error_classes(ref, hyp, cls):
    assert errors_of(ref, hyp) == {cls: 1}


def test_space_insert_delete():
    assert errors_of("Phát biểu", "Phátbiểu") == {"space": 1}
    assert errors_of("Phátbiểu", "Phát biểu") == {"space": 1}
    assert errors_of("abc", "abxc") == {"insert": 1}
    assert errors_of("abc", "ac") == {"delete": 1}
    assert classify("sub", " ", "x") == "space"
    assert classify("sub", "\\alpha", "\\beta") == "letter"


def test_block_stats():
    s = block_stats(units("hóa học"), units("hoa hoc"))
    assert (s["units"], s["edits"], s["edits_nodiac"]) == (7, 2, 0)
    assert (s["words"], s["word_edits"]) == (2, 2)
    assert s["errors"]["tone"] == 2
    s = block_stats(units("một hai ba"), units("một hai bà"))
    assert (s["words"], s["word_edits"]) == (3, 1)
    assert block_stats(units("abc"), [])["edits"] == 3


def test_formula_is_one_word():
    assert len(words(units("$x + y$ là"))) == 2
