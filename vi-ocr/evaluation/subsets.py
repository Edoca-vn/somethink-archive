"""Thuộc tính của từng block test và các lát cắt để báo điểm.

Đề chép tay (đề 4) và 8 block có chữ tay thí sinh (quy ước 7 trong docs/labeling.md) được báo riêng,
vì chúng kéo số của cả tập lên mà không nói gì về chữ in. Lát box_kept chỉ gồm block không sửa khung
khi soát: ở đó nhãn cũ và nhãn chốt ứng với cùng một vùng ảnh, nên hiệu giữa hai bên là độ nhiễu thật
của nhãn cũ. Lát này chia theo cách soát: qua đề xuất của Claude, hay chốt thẳng từ nhãn cũ (5 đề).
"""
from evaluation.normalize import has_math
from review.store import PROPOSALS_PATH, id_key, read_proposals

HANDWRITTEN_EXAM = "9ed996c60296"
STUDENT_HANDWRITING_IDS = frozenset({
    "789bded2b837:0:3", "789bded2b837:0:7", "789bded2b837:0:17", "8ae122616de4:0:11", "c36b8af7c8df:1:22",
    "c36b8af7c8df:1:14", "c36b8af7c8df:1:24", "c36b8af7c8df:1:37",
})


def proposal_docs(path=PROPOSALS_PATH) -> set[str]:
    """Các đề có đề xuất của Claude. Đề không có đề xuất nào là đề chốt thẳng."""
    return {id_key(block_id)[0] for block_id in read_proposals(path)}


def block_attrs(block: dict, proposed: set[str]) -> dict:
    if block["type"] == "equation":
        content = "equation"
    else:
        content = "inline_math" if has_math(block["gold_label"]) else "text"
    return {
        "content": content,
        "source_kind": block["source_kind"],
        "handwritten_exam": block["doc_key"] == HANDWRITTEN_EXAM,
        "hw8": block["id"] in STUDENT_HANDWRITING_IDS,
        "box_changed": block["gold_bbox"] is not None,
        "reviewed_from": "proposal" if block["doc_key"] in proposed else "direct",
    }


def _printed(a):
    return not a["handwritten_exam"]


def _box_kept(a):
    return _printed(a) and not a["box_changed"]


SUBSETS = (
    ("all", lambda a: True),
    ("printed", _printed),
    ("printed_no_hw8", lambda a: _printed(a) and not a["hw8"]),
    ("text", lambda a: _printed(a) and a["content"] == "text"),
    ("text_photo", lambda a: _printed(a) and a["content"] == "text" and a["source_kind"] == "photo"),
    ("text_scan", lambda a: _printed(a) and a["content"] == "text" and a["source_kind"] == "scan_pdf"),
    ("inline_math", lambda a: _printed(a) and a["content"] == "inline_math"),
    ("equation", lambda a: _printed(a) and a["content"] == "equation"),
    ("handwritten_exam", lambda a: a["handwritten_exam"]),
    ("hw8", lambda a: a["hw8"]),
    ("box_kept", _box_kept),
    ("box_kept_proposal", lambda a: _box_kept(a) and a["reviewed_from"] == "proposal"),
    ("box_kept_direct", lambda a: _box_kept(a) and a["reviewed_from"] == "direct"),
)
# Các lát in hiệu CER khi so hai lượt chạy.
MAIN_SUBSETS = ("all", "printed", "printed_no_hw8", "text", "inline_math", "equation", "handwritten_exam")
