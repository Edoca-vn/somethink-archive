from corpus.labels import block_label, mineru_text, strip_code_fence
from corpus.source import Review

BLOCK = {"type": "text", "text": "Tìm giới hạn của dãy số"}


def review(verdict, reason=None, text=None, image=None):
    return Review(verdict, reason, text, image)


def test_strip_code_fence():
    assert strip_code_fence("```python\nx = 1\ny = 2\n```") == "x = 1\ny = 2"
    assert strip_code_fence("```\nx\n```") == "x"
    assert strip_code_fence("  không có fence  ") == "không có fence"
    assert strip_code_fence(None) == ""


def test_mineru_text_by_type():
    assert mineru_text(BLOCK) == "Tìm giới hạn của dãy số"
    assert mineru_text({"type": "equation", "text": "$$\nx^2\n$$"}) == "$$\nx^2\n$$"
    assert mineru_text({"type": "header"}) == ""


def test_code_label_drops_fence_and_caption():
    blk = {"type": "code", "code_body": "```julia\nx <- 1\n```", "code_caption": ["Đoạn mã R"]}
    assert mineru_text(blk) == "x <- 1"


def test_no_review_uses_mineru():
    assert block_label(BLOCK, None) == (BLOCK["text"], "mineru", None, BLOCK["text"])


def test_keep():
    assert block_label(BLOCK, review("keep")) == (BLOCK["text"], "admin_keep", None, BLOCK["text"])


def test_replace_uses_admin_text():
    got = block_label(BLOCK, review("replace", text="Tìm giới hạn của dãy số sau"))
    assert got == ("Tìm giới hạn của dãy số sau", "admin_replace", None, BLOCK["text"])


def test_replace_without_text_falls_back_to_mineru():
    assert block_label(BLOCK, review("replace", text="")).source == "admin_keep"
    assert block_label(BLOCK, review("replace", text="")).label == BLOCK["text"]


def test_remove_keeps_mineru_text_and_reason():
    got = block_label(BLOCK, review("remove", reason="handwriting"))
    assert got == (BLOCK["text"], "mineru_removed", "handwriting", BLOCK["text"])
