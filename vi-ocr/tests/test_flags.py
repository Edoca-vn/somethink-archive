from corpus.flags import has_greek_in_word, is_odd_letter, label_flags, ordered
from corpus.labels import BlockLabel


def bl(label, source="mineru", reason=None, mineru=None):
    return BlockLabel(label, source, reason, label if mineru is None else mineru)


def test_vietnamese_and_ascii_are_not_odd():
    text = "Tìm giới hạn của dãy số. ĐẠI HỌC QUỐC GIA HÀ NỘI, Ỹ ỵ ở ữ đ x_1 + 2"
    assert not any(is_odd_letter(c) for c in text)


def test_impossible_letters_are_odd():
    for c in "āǎǒîЗ경":
        assert is_odd_letter(c), c


def test_greek_is_not_odd():
    for c in "ασπΓλμ":
        assert not is_odd_letter(c), c


def test_greek_in_word():
    assert has_greek_in_word("cur tαp cαi")
    assert has_greek_in_word("dειn gien")
    assert not has_greek_in_word("dm = σdxdy, σ là khối lượng")
    assert not has_greek_in_word("chu kỳ 2π và α + β")


def test_rewritten_only_for_heavy_admin_edits():
    mineru = "Câu 1. Tính tích phân sau đây"
    assert label_flags("text", bl("Câu 1. Tính tích phân sau đây.", "admin_replace", mineru=mineru), False) == []
    assert "rewritten" in label_flags("text", bl("Câu 1.", "admin_replace", mineru=mineru), False)
    assert "rewritten" not in label_flags("text", bl("Câu 1.", "mineru", mineru=mineru), False)


def test_invalid_syllable_outside_math():
    assert label_flags("text", bl("Néu x > 0 thì dừng"), False) == ["invalid_syllable"]
    assert label_flags("text", bl("Nếu $Néu$ thì dừng"), False) == ["inline_math"]


def test_inline_math_skips_equation_blocks():
    assert label_flags("text", bl("Tính $x^2$"), False) == ["inline_math"]
    assert label_flags("equation", bl("$$\nx^2\n$$"), False) == []


def test_reason_and_review_flags():
    assert label_flags("text", bl("x", "mineru_removed", "handwriting"), False) == ["handwriting"]
    assert label_flags("text", bl("x", "mineru_removed", "ocr_error"), False) == ["known_bad_label"]
    assert label_flags("text", bl("x", "mineru_removed", "not_content"), False) == []
    assert label_flags("text", bl("Hình vẽ đồ thị", "admin_replace", mineru="Hình vẽ đồ thị"), True) == ["not_transcription"]


def test_empty_label_and_order():
    assert label_flags("text", bl("  "), False) == ["empty_label"]
    assert ordered({"empty_label", "handwriting", "odd_letters"}) == ["handwriting", "odd_letters", "empty_label"]
