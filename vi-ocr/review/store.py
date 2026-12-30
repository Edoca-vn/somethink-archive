"""Đọc và ghi hai file gold. Mỗi file chỉ một bên ghi, nên không bên nào ghi đè phần của bên kia.

    gold/proposals.jsonl   Claude ghi, qua python -m review.proposals import
    gold/test.jsonl        công cụ soát ghi, mỗi lần người dùng chốt, loại hoặc đánh dấu cần xem lại

Mỗi dòng một block, xếp theo (doc_key, trang, block), khóa theo thứ tự cố định, UTF-8, xuống dòng LF.
Ghi lại cùng nội dung thì ra y hệt từng byte, nên diff trong git chỉ có những dòng thật sự đổi. Ghi
theo lối nguyên tử: ghi ra file tạm cạnh đó rồi os.replace, nên file không bao giờ bị ghi dở.
"""
import json
import os
import unicodedata
from pathlib import Path

from corpus.config import ROOT
from corpus.preview import load_jsonl

GOLD_DIR = ROOT / "gold"
PROPOSALS_PATH = GOLD_DIR / "proposals.jsonl"
DECISIONS_PATH = GOLD_DIR / "test.jsonl"

PROPOSAL_KEYS = ("id", "text", "exclude", "bbox", "note", "by")
DECISION_KEYS = ("id", "image_path", "blocks_hash", "status", "label", "exclude_reason", "bbox", "bbox_changed",
                 "note")
# flagged: chưa chắc, cần xem lại. Chưa tính là xong; ghi chú đi kèm là câu hỏi cho Claude.
STATUSES = ("confirmed", "excluded", "flagged")
EXCLUDE_REASONS = ("handwriting", "unreadable", "not_text", "other")


def read_test_build(build_dir: Path) -> tuple[dict[str, dict], list[dict]]:
    """Đề và block của tập test trong một bản build. Block xếp theo thứ tự đọc: đề, trang, block."""
    if not (build_dir / "blocks.jsonl").exists():
        raise SystemExit(f"Chưa có bản build ở {build_dir}: chạy python -m corpus.build trước.")
    docs = {d["doc_key"]: d for d in load_jsonl(build_dir / "docs.jsonl") if d["split"] == "test"}
    blocks = [b for b in load_jsonl(build_dir / "blocks.jsonl") if b["split"] == "test"]
    blocks.sort(key=lambda b: (docs[b["doc_key"]]["image_path"], b["page_idx"], b["block_index"]))
    return dict(sorted(docs.items(), key=lambda kv: kv[1]["image_path"])), blocks


def clean_text(text: str) -> str:
    """NFC, xuống dòng kiểu LF, bỏ khoảng trắng cuối mỗi dòng và các dòng trống ở đầu và cuối."""
    text = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")
    return "\n".join(line.rstrip() for line in text.split("\n")).strip("\n")


def id_key(block_id: str) -> tuple[str, int, int]:
    key, page, block = block_id.split(":")
    return key, int(page), int(block)


def check_bbox(bbox) -> list[int]:
    """bbox thang 0–1000 hợp lệ: 4 số nguyên, x0 ≤ x1, y0 ≤ y1. Sai thì ValueError."""
    if (not isinstance(bbox, (list, tuple)) or len(bbox) != 4
            or not all(isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 1000 for v in bbox)
            or bbox[0] > bbox[2] or bbox[1] > bbox[3]):
        raise ValueError(f"bbox phải là 4 số nguyên 0–1000 với x0 ≤ x1, y0 ≤ y1, nhận {bbox!r}")
    return list(bbox)


def _check_keys(row: dict, keys) -> None:
    if not isinstance(row, dict) or tuple(sorted(row)) != tuple(sorted(keys)):
        raise ValueError(f"dòng phải có đúng các khóa {', '.join(keys)}, nhận {row!r}")
    if not isinstance(row["id"], str) or row["id"].count(":") != 2:
        raise ValueError(f"id phải có dạng doc_key:trang:block, nhận {row['id']!r}")
    id_key(row["id"])


def check_proposal(row: dict) -> dict:
    _check_keys(row, PROPOSAL_KEYS)
    if not isinstance(row["text"], str) or not isinstance(row["note"], str) or not isinstance(row["by"], str):
        raise ValueError(f"{row['id']}: text, note và by phải là chuỗi")
    if row["exclude"] is None:
        if not row["text"].strip():
            raise ValueError(f"{row['id']}: đề xuất rỗng mà không loại")
    elif row["exclude"] not in EXCLUDE_REASONS:
        raise ValueError(f"{row['id']}: lý do loại phải thuộc {EXCLUDE_REASONS}, nhận {row['exclude']!r}")
    elif row["text"]:
        raise ValueError(f"{row['id']}: đề xuất loại thì không kèm chữ")
    if row["bbox"] is not None:
        check_bbox(row["bbox"])
    return {k: row[k] for k in PROPOSAL_KEYS}


def check_decision(row: dict) -> dict:
    _check_keys(row, DECISION_KEYS)
    if not isinstance(row["note"], str) or not isinstance(row["bbox_changed"], bool):
        raise ValueError(f"{row['id']}: note phải là chuỗi, bbox_changed phải là true/false")
    status, label, reason = row["status"], row["label"], row["exclude_reason"]
    if status not in STATUSES:
        raise ValueError(f"{row['id']}: trạng thái phải thuộc {STATUSES}, nhận {status!r}")
    if status == "confirmed" and not (isinstance(label, str) and label.strip() and reason is None):
        raise ValueError(f"{row['id']}: chốt thì phải có nhãn và không có lý do loại")
    if status == "excluded":
        if label is not None or reason not in EXCLUDE_REASONS:
            raise ValueError(f"{row['id']}: loại thì nhãn là null và lý do thuộc {EXCLUDE_REASONS}")
        if reason == "other" and not row["note"].strip():
            raise ValueError(f"{row['id']}: loại với lý do other thì phải có ghi chú")
    if status == "flagged" and not (reason is None and (label is None or isinstance(label, str))):
        raise ValueError(f"{row['id']}: cần xem lại thì không có lý do loại")
    check_bbox(row["bbox"])
    return {k: row[k] for k in DECISION_KEYS}


def read_rows(path: Path, check) -> dict[str, dict]:
    """Đọc file gold thành {id: dòng}. Chưa có file thì trả rỗng. Dòng sai hoặc trùng id thì dừng."""
    path = Path(path)
    if not path.exists():
        return {}
    rows = {}
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                row = check(json.loads(line))
            except ValueError as e:
                raise ValueError(f"{path}:{n}: {e}") from None
            if row["id"] in rows:
                raise ValueError(f"{path}:{n}: trùng id {row['id']}")
            rows[row["id"]] = row
    return rows


def read_proposals(path: Path = PROPOSALS_PATH) -> dict[str, dict]:
    return read_rows(path, check_proposal)


def read_decisions(path: Path = DECISIONS_PATH) -> dict[str, dict]:
    return read_rows(path, check_decision)


def write_rows(path: Path, rows: dict[str, dict], keys) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        for block_id in sorted(rows, key=id_key):
            f.write(json.dumps({k: rows[block_id][k] for k in keys}, ensure_ascii=False) + "\n")
    os.replace(tmp, path)
