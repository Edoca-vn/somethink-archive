"""Chấm một hay nhiều lượt chạy OCR trên các block test đã chốt.

    python -m evaluation.score old_labels mineru
    python -m evaluation.score old_labels mineru --explain 94513dfe518a:0:10

Mỗi lượt chạy là file results/<run>.jsonl, mỗi dòng {"id": ..., "text": ...}, text là đầu ra gốc của
model (adapter tự bóc phần markdown riêng của model đó). Id phải là block test. Block đã loại thì bỏ
qua. Block đã chốt mà thiếu kết quả thì tính là chuỗi rỗng và có cảnh báo.

Nhãn chốt và kết quả đều đi qua evaluation.normalize.units. CER cộng dồn: tổng số sửa chia tổng số
đơn vị của nhãn chốt. Khoảng tin cậy 95% lấy bằng bootstrap theo đề: lấy lại cả đề, vì các block
cùng đề không độc lập với nhau. Lát cắt dưới 5 đề thì không có khoảng. Khi so nhiều lượt, hiệu CER so
với lượt đầu dùng cùng mẫu đề cho cả hai lượt (bootstrap ghép cặp).

Kết quả ghi vào results/<run>.score.json: số của từng lát cắt và từng block, không chép chuỗi.

Cờ --only <lát cắt> chỉ chấm các block thuộc một lát, dùng cho lượt chạy cố ý chỉ phủ một phần tập
test (ví dụ model chỉ đọc công thức). Khi đó kết quả ghi vào results/<run>.<lát cắt>.score.json, để
không đè báo cáo đầy đủ của chính lượt đó.
"""
import argparse
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

from corpus.build import git_state, sha256_file
from corpus.config import DEFAULT_CONFIG, ROOT, load_config
from corpus.preview import load_jsonl
from evaluation.metrics import ERROR_CLASSES, align, block_stats, classify
from evaluation.normalize import NORMALIZE_VERSION, SPACE, units
from evaluation.subsets import MAIN_SUBSETS, SUBSETS, block_attrs, proposal_docs
from review.store import DECISIONS_PATH, PROPOSALS_PATH, id_key

RESULTS_DIR = ROOT / "results"
BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_SEED = 2026
MIN_DOCS_FOR_CI = 5
COUNT_KEYS = ("units", "edits", "edits_nodiac", "words", "word_edits")
# Code quyết định con số: chuẩn hóa và đo (evaluation), âm tiết (corpus), đọc gold (review).
CODE_PATHS = ("evaluation", "corpus", "review")


def add_build_args(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--build", default="v1", help="tên bản build trong data/corpus (mặc định v1)")
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="file config (mặc định vi-ocr/config.toml)")
    ap.add_argument("--build-dir", type=Path, help="thư mục bản build, dùng thay cho --build và --config")
    ap.add_argument("--gold", type=Path, default=DECISIONS_PATH, help="nhãn chốt (mặc định gold/test.jsonl)")
    ap.add_argument("--results-dir", type=Path, default=RESULTS_DIR, help="thư mục kết quả (mặc định results/)")


def build_dir_of(a) -> Path:
    return a.build_dir or load_config(a.config).data_dir / "corpus" / a.build


def load_gold(build_dir: Path, gold_path: Path) -> tuple[dict, list[dict], set[str]]:
    """(build_info, các block test đã chốt xếp theo id, id của mọi block test)."""
    info_path = build_dir / "build_info.json"
    if not info_path.exists():
        raise SystemExit(f"Chưa có bản build ở {build_dir}: chạy python -m corpus.build trước.")
    info = json.loads(info_path.read_text(encoding="utf-8"))
    recorded = (info["inputs"].get("gold_test") or {}).get("sha256")
    if not gold_path.exists() or recorded != sha256_file(gold_path):
        raise SystemExit(f"{gold_path} khác bản đã áp vào bản build {info['version']}: "
                         "chạy python -m corpus.build --overwrite rồi chấm lại.")
    test = [b for b in load_jsonl(build_dir / "blocks.jsonl") if b["split"] == "test"]
    gold = sorted((b for b in test if b["gold_status"] == "confirmed"), key=lambda b: id_key(b["id"]))
    return info, gold, {b["id"] for b in test}


def load_predictions(path: Path, test_ids: set[str]) -> dict[str, str]:
    if not path.exists():
        raise SystemExit(f"Không thấy {path}.")
    preds = {}
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            row = json.loads(line)
            if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not isinstance(row.get("text"), str):
                raise SystemExit(f"{path}:{n}: mỗi dòng phải có id và text là chuỗi")
            if row["id"] not in test_ids:
                raise SystemExit(f"{path}:{n}: {row['id']} không phải block test")
            if row["id"] in preds:
                raise SystemExit(f"{path}:{n}: trùng id {row['id']}")
            preds[row["id"]] = row["text"]
    return preds


def score_blocks(gold: list[dict], preds: dict[str, str]) -> list[dict]:
    return [{"id": b["id"], "doc_key": b["doc_key"],
             **block_stats(units(b["gold_label"]), units(preds.get(b["id"], "")))} for b in gold]


def _rate(num: int, den: int) -> float | None:
    return round(num / den, 6) if den else None


def resamples(docs: list[str], subset: str) -> list[list[str]] | None:
    """Các mẫu đề lấy lại có hoàn lại. Cùng lát cắt thì cùng mẫu, nên hai lượt chạy so ghép cặp được."""
    if len(docs) < MIN_DOCS_FOR_CI:
        return None
    rng = random.Random(f"{BOOTSTRAP_SEED}:{subset}")
    return [rng.choices(docs, k=len(docs)) for _ in range(BOOTSTRAP_RESAMPLES)]


def _sample_cers(rows: list[dict], samples: list[list[str]]) -> list[float]:
    per_doc = defaultdict(lambda: [0, 0])
    for r in rows:
        per_doc[r["doc_key"]][0] += r["edits"]
        per_doc[r["doc_key"]][1] += r["units"]
    return [sum(per_doc[d][0] for d in s) / sum(per_doc[d][1] for d in s) for s in samples]


def _interval(values: list[float]) -> list[float]:
    values = sorted(values)
    return [round(values[int(0.025 * len(values))], 6), round(values[int(0.975 * len(values))], 6)]


def _docs(rows: list[dict]) -> list[str]:
    return sorted({r["doc_key"] for r in rows})


def split_rows(rows: list[dict], attrs: dict[str, dict], only: str | None = None) -> dict[str, list[dict]]:
    return {name: [r for r in rows if keep(attrs[r["id"]])]
            for name, keep in SUBSETS if only is None or name == only}


def summarize(rows: list[dict], subset: str) -> dict:
    total = {k: sum(r[k] for r in rows) for k in COUNT_KEYS}
    samples = resamples(_docs(rows), subset)
    return {
        "blocks": len(rows),
        "docs": len(_docs(rows)),
        **total,
        "cer": _rate(total["edits"], total["units"]),
        "cer_ci": _interval(_sample_cers(rows, samples)) if samples else None,
        "cer_nodiac": _rate(total["edits_nodiac"], total["units"]),
        "wer": _rate(total["word_edits"], total["words"]),
        "errors": {c: sum(r["errors"][c] for r in rows) for c in ERROR_CLASSES},
    }


def paired_difference(base: list[dict], other: list[dict], subset: str) -> tuple[float | None, list | None]:
    """Hiệu CER (other trừ base) trên cùng các block, và khoảng 95% bootstrap ghép cặp."""
    units_total = sum(r["units"] for r in base)
    if not units_total:
        return None, None
    diff = round((sum(r["edits"] for r in other) - sum(r["edits"] for r in base)) / units_total, 6)
    samples = resamples(_docs(base), subset)
    if not samples:
        return diff, None
    return diff, _interval([b - a for a, b in zip(_sample_cers(base, samples), _sample_cers(other, samples))])


def _dump(report: dict) -> str:
    """JSON thụt lề, riêng danh sách block thì mỗi block một dòng cho diff gọn."""
    head = json.dumps({k: v for k, v in report.items() if k != "blocks"}, ensure_ascii=False, indent=2)
    body = ",\n".join("    " + json.dumps(b, ensure_ascii=False) for b in report["blocks"])
    return f'{head[:-2]},\n  "blocks": [\n{body}\n  ]\n}}\n'


def _pct(x: float | None, sign: bool = False) -> str:
    if x is None:
        return "-"
    return f"{x:+.2%}" if sign else f"{x:.2%}"


def _ci(ci: list | None, sign: bool = False) -> str:
    return f"[{_pct(ci[0], sign)}, {_pct(ci[1], sign)}]" if ci else ""


def print_table(run: str, subsets: dict[str, dict]) -> None:
    print(f"\n== {run}")
    print(f"{'lát cắt':18} {'block':>5} {'đề':>3} {'đơn vị':>7} {'CER':>7} {'khoảng 95%':>17} {'bỏ dấu':>7} "
          f"{'WER':>7}  " + " ".join(f"{c:>{max(6, len(c))}}" for c in ERROR_CLASSES))
    for name, s in subsets.items():
        print(f"{name:18} {s['blocks']:5} {s['docs']:3} {s['units']:7} {_pct(s['cer']):>7} {_ci(s['cer_ci']):>17} "
              f"{_pct(s['cer_nodiac']):>7} {_pct(s['wer']):>7}  "
              + " ".join(f"{s['errors'][c]:>{max(6, len(c))}}" for c in ERROR_CLASSES))


def print_worst(rows: list[dict], attrs: dict[str, dict], n: int = 10) -> None:
    print(f"\n{n} block sai nhiều nhất:")
    for r in sorted(rows, key=lambda r: (-r["edits"], id_key(r["id"])))[:n]:
        a = attrs[r["id"]]
        print(f"  {r['id']:22} sửa {r['edits']:4}/{r['units']:<4} {_pct(_rate(r['edits'], r['units'])):>8}  "
              f"{a['content']}{'  đề chép tay' if a['handwritten_exam'] else ''}{'  chữ tay thí sinh' if a['hw8'] else ''}")


def print_comparison(base_run: str, run: str, base: dict[str, list], other: dict[str, list],
                     only: str | None = None) -> None:
    print(f"\n== {run} so với {base_run}: hiệu CER, khoảng 95% ghép cặp theo đề")
    for name in ((only,) if only else MAIN_SUBSETS):
        diff, ci = paired_difference(base[name], other[name], name)
        print(f"  {name:18} {_pct(diff, sign=True):>8}  {_ci(ci, sign=True)}")


def _show(unit: str | None) -> str:
    return "∅" if unit is None else "␣" if unit == SPACE else unit


def explain(run: str, block: dict, pred: str) -> None:
    """In đơn vị đã chuẩn hóa của hai phía và phép dóng, để soát luật chuẩn hóa."""
    ref, hyp = units(block["gold_label"]), units(pred)
    ops = align(ref, hyp)
    edits = sum(op != "equal" for op, _, _ in ops)
    print(f"\n== {run} · {block['id']}  sửa {edits}/{len(ref)}")
    print("nhãn chốt :", block["gold_label"].replace("\n", " ⏎ "))
    print("kết quả   :", pred.replace("\n", " ⏎ "))
    print("đơn vị nhãn:", " ".join(map(_show, ref)))
    print("đơn vị đoán:", " ".join(map(_show, hyp)))
    print("dóng:", " ".join(_show(r) if op == "equal" else f"[{_show(r)}→{_show(h)} {classify(op, r, h)}]"
                            for op, r, h in ops))


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Chấm CER, CER bỏ dấu và WER của các lượt chạy OCR trên tập test.")
    ap.add_argument("runs", nargs="+", help="tên lượt chạy, đọc từ results/<run>.jsonl; lượt đầu là mốc để so")
    add_build_args(ap)
    ap.add_argument("--proposals", type=Path, default=PROPOSALS_PATH,
                    help="đề xuất của Claude, để biết đề nào chốt thẳng (mặc định gold/proposals.jsonl)")
    ap.add_argument("--explain", metavar="ID", help="in đơn vị đã chuẩn hóa và phép dóng của một block, không chấm")
    ap.add_argument("--only", metavar="SUBSET",
                    help="chỉ chấm các block của một lát cắt, cho lượt chạy chỉ phủ một phần tập test")
    a = ap.parse_args(argv)
    if a.only and a.only not in dict(SUBSETS):
        raise SystemExit(f"Lát cắt {a.only} không có. Các lát: {', '.join(name for name, _ in SUBSETS)}.")
    info, gold, test_ids = load_gold(build_dir_of(a), a.gold)
    runs = {run: load_predictions(a.results_dir / f"{run}.jsonl", test_ids) for run in a.runs}

    if a.explain:
        block = next((b for b in gold if b["id"] == a.explain), None)
        if block is None:
            raise SystemExit(f"{a.explain} không phải block test đã chốt.")
        for run, preds in runs.items():
            explain(run, block, preds.get(a.explain, ""))
        return

    proposed = proposal_docs(a.proposals)
    attrs = {b["id"]: block_attrs(b, proposed) for b in gold}
    if a.only:
        # Lọc sau khi có attrs, vì lát cắt đọc thuộc tính của block chứ không đọc nhãn.
        gold = [b for b in gold if dict(SUBSETS)[a.only](attrs[b["id"]])]
    scorer = {"normalize_version": NORMALIZE_VERSION, **git_state(*CODE_PATHS)}
    by_run = {}
    for run, preds in runs.items():
        missing = [b["id"] for b in gold if b["id"] not in preds]
        rows = score_blocks(gold, preds)
        by_run[run] = split_rows(rows, attrs, a.only)
        subsets = {name: summarize(part, name) for name, part in by_run[run].items()}
        report = {
            "run": run,
            "predictions": {"file": f"{run}.jsonl", "sha256": sha256_file(a.results_dir / f"{run}.jsonl"),
                            "rows": len(preds)},
            "gold": {"build": info["version"], "build_commit": info["code"]["commit"],
                     "sha256": info["inputs"]["gold_test"]["sha256"], "blocks": len(gold)},
            "scorer": scorer,
            "bootstrap": {"unit": "doc", "resamples": BOOTSTRAP_RESAMPLES, "seed": BOOTSTRAP_SEED,
                          "min_docs": MIN_DOCS_FOR_CI},
            "missing": missing,
            **({"only": a.only} if a.only else {}),
            "subsets": subsets,
            "blocks": [{**r, **attrs[r["id"]]} for r in rows],
        }
        out = a.results_dir / (f"{run}.{a.only}.score.json" if a.only else f"{run}.score.json")
        out.write_text(_dump(report), encoding="utf-8", newline="\n")
        print_table(run, subsets)
        if missing:
            print(f"CHÚ Ý: {len(missing)} block đã chốt không có kết quả, tính là chuỗi rỗng: {', '.join(missing[:10])}")
        print_worst(rows, attrs)
        print(f"Đã ghi {out}")
    base_run = a.runs[0]
    for run in list(by_run)[1:]:
        print_comparison(base_run, run, by_run[base_run], by_run[run], a.only)
    if scorer["dirty"]:
        print("CHÚ Ý: code đo đang có thay đổi chưa commit, score.json ghi dirty = true.")


if __name__ == "__main__":
    main()
