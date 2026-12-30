import http.client
import json
import threading

import pytest
from PIL import Image

from review.proposals import parse_proposals
from review.serve import ReviewApp, make_server, snap_bbox
from review.store import (DECISION_KEYS, PROPOSAL_KEYS, check_decision, clean_text, read_decisions,
                          read_proposals, write_rows)
from review.textdiff import keep_old_forms, normalize, word_diff

KEY = "aaaaaaaaaaaa"


def test_normalize_ignores_line_breaks_and_math_spaces():
    assert normalize("Câu 1.  Tính\n$x + y$") == normalize("Câu 1. Tính $x+y$")
    assert normalize("Câu 1.") != normalize("Câu1.")
    assert normalize("hoá") != normalize("hóa")


def test_spaces_inside_text_commands_count():
    assert normalize("$x ^ {2} \\quad \\text {với mọi} p$") == normalize("$x^{2}\\quad\\text{với  mọi}p$")
    assert normalize("$\\text{với mọi}$") != normalize("$\\text{vớimọi}$")


def test_keep_old_forms_only_touches_formulas_that_match():
    old = "Tính $x ^ {2}$ và $y ^ {3}$, $\\text{vớimọi} n$"
    new = "Tính $x^{2}$\nvà $y^{4}$, $\\text{với mọi} n$"
    assert keep_old_forms(old, new) == "Tính $x ^ {2}$\nvà $y^{4}$, $\\text{với mọi} n$"
    assert keep_old_forms("$$\n\\frac {a}{b}\n$$", "$$\n\\frac{a}{b}\n$$") == "$$\n\\frac {a}{b}\n$$"


def test_word_diff_keeps_the_new_layout():
    old, new = "cūng gòm vô sô phàn tử.", "cũng gồm vô số\nphần tử."
    diff = word_diff(old, new)
    assert "".join(t for kind, t in diff if kind != "del") == new
    assert [t for kind, t in diff if kind == "del"] == ["cūng gòm", "sô phàn"]
    assert [t for kind, t in diff if kind == "add"] == ["cũng gồm", "số\nphần"]
    assert word_diff("a b", "a\nb") == [("same", "a\nb")]


def test_clean_text():
    assert clean_text("\r\n  dòng 1  \r\ndòng 2\t\n\n") == "  dòng 1\ndòng 2"
    assert clean_text("ho\u0301a") == "hóa"


def test_gold_file_is_sorted_and_deterministic(tmp_path):
    rows = {}
    for i in (10, 2, 1):
        rows[f"{KEY}:0:{i}"] = {"id": f"{KEY}:0:{i}", "text": f"dòng {i}", "exclude": None, "bbox": None,
                                "note": "", "by": "claude-opus-5"}
    path = tmp_path / "proposals.jsonl"
    write_rows(path, rows, PROPOSAL_KEYS)
    first = path.read_bytes()
    write_rows(path, dict(reversed(list(rows.items()))), PROPOSAL_KEYS)
    assert path.read_bytes() == first
    lines = first.decode("utf-8").splitlines()
    assert [json.loads(line)["id"][-2:] for line in lines] == [":1", ":2", "10"]
    assert lines[0].startswith('{"id": ') and "dòng 1" in lines[0] and b"\r" not in first
    assert read_proposals(path) == rows


def test_decisions_are_validated():
    row = {"id": f"{KEY}:0:1", "image_path": "x.jpg", "blocks_hash": "h", "status": "confirmed", "label": "Câu 1",
           "exclude_reason": None, "bbox": [1, 2, 3, 4], "bbox_changed": False, "note": ""}
    assert check_decision(row) == row
    for bad in ({"status": "done"}, {"label": None}, {"status": "excluded"}, {"bbox": [5, 2, 3, 4]},
                {"status": "excluded", "label": None, "exclude_reason": "other"}, {"extra": 1}):
        with pytest.raises(ValueError):
            check_decision({**row, **bad})


def test_parse_proposals():
    text = ("# chú thích\r\n=== aaaaaaaaaaaa:0:1  text  crops/x.png\r\n"
            "Tính $\\int_0^1 f(x)\\,dx$\r\n  dòng 2  \r\n#! note: mờ\r\n\r\n"
            "=== aaaaaaaaaaaa:0:2\n#! exclude: handwriting\n"
            "=== aaaaaaaaaaaa:0:3\nCâu 3\n#! bbox: 10 20, 30 40\n")
    rows = parse_proposals(text)
    assert [r["id"] for r in rows] == [f"{KEY}:0:1", f"{KEY}:0:2", f"{KEY}:0:3"]
    assert rows[0]["text"] == "Tính $\\int_0^1 f(x)\\,dx$\n  dòng 2" and rows[0]["note"] == "mờ"
    assert rows[1]["exclude"] == "handwriting" and rows[1]["text"] == ""
    assert rows[2]["bbox"] == [10, 20, 30, 40] and rows[2]["by"] == "claude-opus-5"
    for bad in ("Câu 1\n=== aaaaaaaaaaaa:0:1\nx", "=== aaaaaaaaaaaa:0:1\n#! exclude: blurry",
                "=== aaaaaaaaaaaa:0:1\n#! exclude: handwriting\nchữ", "=== aaaaaaaaaaaa:0:1\n#! foo: 1\nx",
                "=== aaaaaaaaaaaa:0:1\nx\n=== aaaaaaaaaaaa:0:1\ny", "=== aaaaaaaaaaaa:0:1\n\n"):
        with pytest.raises(ValueError):
            parse_proposals(bad)


def test_snap_keeps_edges_that_did_not_move():
    bbox = [100, 200, 300, 400]
    width, height = 1654, 2339
    from corpus.render import bbox_to_px
    px = list(bbox_to_px(bbox, width, height))
    assert snap_bbox(bbox, px, width, height) == bbox
    moved = snap_bbox(bbox, [px[0], px[1], px[2] + 50, px[3]], width, height)
    assert moved[:2] == bbox[:2] and moved[3] == bbox[3] and moved[2] > bbox[2]


def fake_build(tmp_path):
    """Bản build giả: một đề test một trang 200 × 100 px có 2 block, và một đề train."""
    out = tmp_path / "build"
    (out / "pages" / KEY).mkdir(parents=True)
    (out / "crops" / KEY).mkdir(parents=True)
    Image.new("RGB", (200, 100), "white").save(out / "pages" / KEY / "p0.png")
    Image.new("RGB", (10, 10), "white").save(out / "crops" / KEY / "p0_b000.png")
    page = {"page_idx": 0, "dpi": 72, "width": 200, "height": 100, "native": True, "image": f"pages/{KEY}/p0.png"}
    docs = [{"doc_key": KEY, "image_path": "Môn/Đề.jpg", "split": "test", "source_kind": "photo", "pages": [page]},
            {"doc_key": "b" * 12, "image_path": "Môn/Khác.pdf", "split": "train", "source_kind": "digital_pdf",
             "pages": [{**page, "image": None}]}]

    def block(key, i, split, label):
        return {"id": f"{key}:0:{i}", "doc_key": key, "split": split, "page_idx": 0, "block_index": i,
                "type": "text", "label": label, "label_source": "mineru", "text_mineru": label,
                "remove_reason": None, "flags": [], "bbox": [100, 100, 500, 300], "bbox_px": [20, 10, 101, 31],
                "crop_box_px": [17, 7, 104, 34], "crop": f"crops/{key}/p0_b{i:03d}.png", "blocks_hash": "h"}
    blocks = [block(KEY, 0, "test", "Câu 1. Tính"), block(KEY, 1, "test", "Câu 2"), block("b" * 12, 0, "train", "x")]
    for name, rows in (("docs.jsonl", docs), ("blocks.jsonl", blocks)):
        (out / name).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return out


@pytest.fixture
def server(tmp_path):
    app = ReviewApp(fake_build(tmp_path), tmp_path / "proposals.jsonl", tmp_path / "gold" / "test.jsonl")
    srv = make_server(app, 0)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield srv
    srv.shutdown()
    srv.server_close()


def call(srv, method, path, body=None, host=None, content_type="application/json"):
    port = srv.server_address[1]
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    headers = {"Host": host or f"127.0.0.1:{port}"}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = content_type
    conn.request(method, path, body=data, headers=headers)
    res = conn.getresponse()
    payload = res.read()
    conn.close()
    return res.status, payload


def test_server_state_check_snap_and_crop(server):
    status, body = call(server, "GET", "/api/state")
    state = json.loads(body)
    assert status == 200 and [b["id"] for b in state["blocks"]] == [f"{KEY}:0:0", f"{KEY}:0:1"]
    assert [d["doc_key"] for d in state["docs"]] == [KEY] and state["decisions"] == {}

    status, body = call(server, "POST", "/api/check", {"id": f"{KEY}:0:0", "text": "Câu 1.\nNéu"})
    check = json.loads(body)
    assert status == 200 and check["syllables"] == [[7, 10]] and ["del", "Tính"] in check["diff"]

    status, body = call(server, "POST", "/api/snap", {"id": f"{KEY}:0:0", "bbox": [100, 100, 500, 300],
                                                       "box_px": [20, 10, 150, 31]})
    snap = json.loads(body)
    assert status == 200 and snap["bbox"][:2] == [100, 100] and snap["bbox"][3] == 300
    assert snap["bbox_px"][2] >= 150

    status, body = call(server, "GET", f"/api/crop?id={KEY}:0:0&bbox=100,100,500,300")
    assert status == 200 and body.startswith(b"\x89PNG")
    status, body = call(server, "GET", f"/crops/{KEY}/p0_b000.png")
    assert status == 200 and body.startswith(b"\x89PNG")


def test_server_writes_decisions(server, tmp_path):
    gold = tmp_path / "gold" / "test.jsonl"
    status, _ = call(server, "POST", "/api/decide", {"id": f"{KEY}:0:0", "status": "confirmed",
                                                      "label": "Câu 1.\r\nTính  ", "bbox": [100, 100, 520, 300],
                                                      "note": ""})
    assert status == 200
    status, _ = call(server, "POST", "/api/decide", {"id": f"{KEY}:0:1", "status": "excluded", "label": "x",
                                                      "exclude_reason": "handwriting", "bbox": [100, 100, 500, 300]})
    assert status == 200
    saved = read_decisions(gold)
    assert saved[f"{KEY}:0:0"]["label"] == "Câu 1.\nTính" and saved[f"{KEY}:0:0"]["bbox_changed"] is True
    assert saved[f"{KEY}:0:0"]["image_path"] == "Môn/Đề.jpg" and saved[f"{KEY}:0:0"]["blocks_hash"] == "h"
    assert saved[f"{KEY}:0:1"]["label"] is None and saved[f"{KEY}:0:1"]["bbox_changed"] is False
    assert [json.loads(line)["id"] for line in gold.read_text(encoding="utf-8").splitlines()] == sorted(saved)
    assert list(json.loads(gold.read_text(encoding="utf-8").splitlines()[0])) == list(DECISION_KEYS)

    before = gold.read_bytes()
    status, _ = call(server, "POST", "/api/decide", {"id": f"{KEY}:0:1", "status": "excluded", "label": None,
                                                      "exclude_reason": "other", "bbox": [100, 100, 500, 300]})
    assert status == 400 and gold.read_bytes() == before
    status, _ = call(server, "POST", "/api/decide", {"id": "b" * 12 + ":0:0", "status": "confirmed", "label": "x",
                                                      "bbox": [100, 100, 500, 300]})
    assert status == 400 and gold.read_bytes() == before


def test_server_refuses_other_hosts_paths_and_content_types(server):
    for path in ("/crops/../blocks.jsonl", "/crops/%2e%2e/blocks.jsonl", "/pages/..%2f..%2fdocs.jsonl",
                 "/static/../serve.py", "/crops/C:/Windows/win.ini"):
        status, _ = call(server, "GET", path)
        assert status == 404, path
    status, _ = call(server, "GET", "/api/state", host="evil.example:80")
    assert status == 403
    status, _ = call(server, "POST", "/api/check", {"id": f"{KEY}:0:0", "text": "x"}, content_type="text/plain")
    assert status == 415
