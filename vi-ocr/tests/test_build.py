from types import SimpleNamespace

from corpus.build import gold_fields

DOC = SimpleNamespace(image_path="Môn/Đề.jpg", blocks_hash="h")
NULL = {"gold_status": None, "gold_label": None, "gold_exclude_reason": None, "gold_bbox": None}


def decision(**changes):
    row = {"id": "aaaaaaaaaaaa:0:1", "image_path": "Môn/Đề.jpg", "blocks_hash": "h", "status": "confirmed",
           "label": "Câu 1", "exclude_reason": None, "bbox": [1, 2, 3, 4], "bbox_changed": False, "note": ""}
    return {**row, **changes}


def test_gold_fields_are_null_outside_test():
    assert gold_fields(DOC, "train", decision()) == NULL
    assert gold_fields(DOC, "val", None) == NULL


def test_confirmed_and_excluded_are_applied():
    assert gold_fields(DOC, "test", decision()) == {**NULL, "gold_status": "confirmed", "gold_label": "Câu 1"}
    assert gold_fields(DOC, "test", decision(bbox_changed=True))["gold_bbox"] == [1, 2, 3, 4]
    excluded = decision(status="excluded", label=None, exclude_reason="handwriting")
    assert gold_fields(DOC, "test", excluded) == {**NULL, "gold_status": "excluded", "gold_exclude_reason": "handwriting"}


def test_pending_and_stale():
    assert gold_fields(DOC, "test", None) == {**NULL, "gold_status": "pending"}
    assert gold_fields(DOC, "test", decision(status="flagged", label="Câu 1?")) == {**NULL, "gold_status": "pending"}
    # Quyết định lập trên bản OCR khác thì không áp, kể cả khi đang cần xem lại.
    assert gold_fields(DOC, "test", decision(blocks_hash="cũ")) == {**NULL, "gold_status": "stale"}
    assert gold_fields(DOC, "test", decision(blocks_hash="cũ", status="flagged"))["gold_status"] == "stale"
    assert gold_fields(DOC, "test", decision(image_path="Môn/Khác.jpg"))["gold_status"] == "stale"
