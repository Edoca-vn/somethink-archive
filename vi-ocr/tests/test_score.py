import json

import pytest

from corpus.build import sha256_file, write_jsonl
from evaluation import baselines, score
from evaluation.subsets import HANDWRITTEN_EXAM

HW8_ID = "789bded2b837:0:3"

# (id, type, source_kind, nhãn chốt, nhãn cũ, khung đã sửa). Nhãn cũ lệch nhãn chốt đúng một loại lỗi.
BLOCKS = [
    ("d1:0:0", "text", "photo", "hóa học", "hòa học", False),        # tone
    ("d2:0:0", "text", "scan_pdf", "Phát biểu", "Phátbiểu", False),  # space
    ("d3:0:0", "equation", "photo", "$x^{2}$", "$x ^ 2$", False),    # khớp sau chuẩn hóa
    ("d4:0:0", "text", "photo", "cho $x$", "cho $y$", True),         # letter, khung đã sửa
    ("d5:0:0", "text", "photo", "abc", "abc", False),
    ("d6:0:0", "text", "photo", "Đề", "Dề", False),                  # mark
    (f"{HANDWRITTEN_EXAM}:0:0", "text", "photo", "chữ tay", "chu tay", False),  # tone_mark
    (HW8_ID, "text", "photo", "ab", "", False),                      # 2 delete
]
PROPOSED = ("d1:0:0", "d3:0:0", f"{HANDWRITTEN_EXAM}:0:0")


def block_row(block_id, kind, source, gold, old, box_changed, status="confirmed"):
    return {"id": block_id, "doc_key": block_id.split(":")[0], "split": "test", "type": kind, "source_kind": source,
            "gold_status": status, "gold_label": gold, "gold_bbox": [0, 0, 10, 10] if box_changed else None,
            "label": old, "text_mineru": gold}


@pytest.fixture
def env(tmp_path):
    build, results = tmp_path / "build", tmp_path / "results"
    build.mkdir()
    rows = [block_row(*b) for b in BLOCKS]
    rows.append(block_row("d1:0:1", "text", "photo", None, "bỏ", False, status="excluded"))
    rows.append({**block_row("tr:0:0", "text", "photo", None, "x", False, status="pending"), "split": "train"})
    write_jsonl(build / "blocks.jsonl", rows)
    gold = tmp_path / "test.jsonl"
    gold.write_text("{}\n", encoding="utf-8")
    info = {"version": "vt", "inputs": {"gold_test": {"sha256": sha256_file(gold)}}, "code": {"commit": "c0"}}
    (build / "build_info.json").write_text(json.dumps(info), encoding="utf-8")
    proposals = tmp_path / "proposals.jsonl"
    write_jsonl(proposals, [{"id": i, "text": "x", "exclude": None, "bbox": None, "note": "", "by": "claude"}
                            for i in PROPOSED])
    args = ["--build-dir", str(build), "--gold", str(gold), "--results-dir", str(results)]
    baselines.main(args)
    return {"args": args + ["--proposals", str(proposals)], "results": results, "gold": gold}


def run_score(env, *runs):
    score.main([*runs, *env["args"]])
    return [json.loads((env["results"] / f"{run}.score.json").read_text(encoding="utf-8")) for run in runs]


def write_preds(env, run, rows):
    write_jsonl(env["results"] / f"{run}.jsonl", rows)


def test_baselines_write_runs(env):
    rows = [json.loads(line) for line in (env["results"] / "old_labels.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [r["id"] for r in rows] == sorted(b[0] for b in BLOCKS)
    meta = json.loads((env["results"] / "mineru.meta.json").read_text(encoding="utf-8"))
    assert meta["blocks"] == 8 and meta["box_changed_blocks"] == 1


def test_subset_numbers(env):
    report, = run_score(env, "old_labels")
    s = report["subsets"]
    got = {name: (s[name]["blocks"], s[name]["units"], s[name]["edits"]) for name in s}
    assert got == {
        "all": (8, 38, 7),
        "printed": (7, 31, 6),
        "printed_no_hw8": (6, 29, 4),
        "text": (5, 23, 5),
        "text_photo": (4, 14, 4),
        "text_scan": (1, 9, 1),
        "inline_math": (1, 5, 1),
        "equation": (1, 3, 0),
        "handwritten_exam": (1, 7, 1),
        "hw8": (1, 2, 2),
        "box_kept": (6, 26, 5),
        "box_kept_proposal": (2, 10, 1),
        "box_kept_direct": (4, 16, 4),
    }
    assert s["all"]["errors"] == {"tone": 1, "mark": 1, "tone_mark": 1, "letter": 1, "space": 1, "insert": 0,
                                  "delete": 2}
    assert s["all"]["cer"] == round(7 / 38, 6)
    assert s["printed"]["cer_nodiac"] == round(4 / 31, 6)
    assert report["missing"] == []
    assert len(report["blocks"]) == 8


def test_confidence_intervals(env):
    report, = run_score(env, "old_labels")
    s = report["subsets"]
    assert s["handwritten_exam"]["cer_ci"] is None
    assert s["equation"]["cer_ci"] is None
    lo, hi = s["all"]["cer_ci"]
    assert lo <= s["all"]["cer"] <= hi
    assert s["text"]["cer_ci"] is not None


def test_rerun_is_byte_identical(env):
    run_score(env, "old_labels", "mineru")
    first = (env["results"] / "old_labels.score.json").read_bytes()
    run_score(env, "old_labels", "mineru")
    assert (env["results"] / "old_labels.score.json").read_bytes() == first


def test_missing_prediction_counts_as_empty(env, capsys):
    write_preds(env, "partial", [{"id": b[0], "text": b[3]} for b in BLOCKS if b[0] != "d5:0:0"])
    report, = run_score(env, "partial")
    assert report["missing"] == ["d5:0:0"]
    assert report["subsets"]["all"]["edits"] == 3
    assert report["subsets"]["all"]["errors"]["delete"] == 3
    assert "d5:0:0" in capsys.readouterr().out


def test_excluded_blocks_are_ignored(env):
    write_preds(env, "extra", [{"id": b[0], "text": b[3]} for b in BLOCKS] + [{"id": "d1:0:1", "text": "x"}])
    report, = run_score(env, "extra")
    assert report["subsets"]["all"]["edits"] == 0


@pytest.mark.parametrize("rows, message", [
    ([{"id": "zz:0:0", "text": "x"}], "không phải block test"),
    ([{"id": "tr:0:0", "text": "x"}], "không phải block test"),
    ([{"id": "d1:0:0", "text": "x"}, {"id": "d1:0:0", "text": "y"}], "trùng id"),
    ([{"id": "d1:0:0"}], "id và text"),
])
def test_bad_predictions_stop(env, rows, message):
    write_preds(env, "bad", rows)
    with pytest.raises(SystemExit, match=message):
        score.main(["bad", *env["args"]])


def test_changed_gold_stops(env):
    env["gold"].write_text("{}\n{}\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="corpus.build --overwrite"):
        score.main(["old_labels", *env["args"]])


def test_paired_difference(env, capsys):
    run_score(env, "old_labels", "mineru")
    out = capsys.readouterr().out
    assert "mineru so với old_labels" in out
    assert f"{-7 / 38:+.2%}" in out


def test_explain(env, capsys):
    score.main(["old_labels", *env["args"], "--explain", "d2:0:0"])
    out = capsys.readouterr().out
    assert "[␣→∅ space]" in out
    with pytest.raises(SystemExit, match="không phải block test đã chốt"):
        score.main(["old_labels", *env["args"], "--explain", "d1:0:1"])


def test_only_scores_one_subset(env, capsys):
    write_preds(env, "formula", [{"id": "d3:0:0", "text": "$x^{2}$"}])
    score.main(["old_labels", "formula", *env["args"], "--only", "equation"])
    report = json.loads((env["results"] / "formula.equation.score.json").read_text(encoding="utf-8"))
    assert report["only"] == "equation"
    assert report["missing"] == []
    assert list(report["subsets"]) == ["equation"]
    assert [b["id"] for b in report["blocks"]] == ["d3:0:0"]
    assert report["subsets"]["equation"]["blocks"] == 1
    assert "formula so với old_labels" in capsys.readouterr().out


def test_only_keeps_the_full_report(env):
    run_score(env, "old_labels")
    full = (env["results"] / "old_labels.score.json").read_bytes()
    score.main(["old_labels", *env["args"], "--only", "equation"])
    assert (env["results"] / "old_labels.equation.score.json").exists()
    assert (env["results"] / "old_labels.score.json").read_bytes() == full


def test_unknown_subset_stops(env):
    with pytest.raises(SystemExit, match="Lát cắt equations không có"):
        score.main(["old_labels", *env["args"], "--only", "equations"])
