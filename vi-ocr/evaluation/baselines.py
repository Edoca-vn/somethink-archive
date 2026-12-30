"""Hai mốc có sẵn trong bản build, ghi thành lượt chạy để chấm như một model.

    python -m evaluation.baselines
    python -m evaluation.score old_labels mineru

    old_labels   cột label: nhãn train cũ, tức chữ MinerU sau khi admin Somethink sửa. Cho biết độ
                 nhiễu của nhãn train.
    mineru       cột text_mineru: chữ MinerU gốc, trước khi admin sửa.

Cả hai ứng với khung MinerU, không phải khung đã sửa khi soát (gold_bbox). Ở block sửa khung, chữ
thừa hay thiếu vì khung cũng tính là lỗi; lát box_kept loại các block này.
"""
import argparse
import json
import sys

from corpus.build import git_state, write_jsonl
from evaluation.score import CODE_PATHS, add_build_args, build_dir_of, load_gold

BASELINES = {
    "old_labels": ("label", "Nhãn train cũ: chữ MinerU sau khi admin Somethink sửa, ứng với khung MinerU."),
    "mineru": ("text_mineru", "Chữ MinerU gốc, trước khi admin sửa, ứng với khung MinerU."),
}


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Ghi nhãn cũ và chữ MinerU gốc của các block test thành lượt chạy.")
    add_build_args(ap)
    a = ap.parse_args(argv)
    info, gold, _ = load_gold(build_dir_of(a), a.gold)
    a.results_dir.mkdir(parents=True, exist_ok=True)
    code = git_state(*CODE_PATHS)
    for run, (field, description) in BASELINES.items():
        write_jsonl(a.results_dir / f"{run}.jsonl", ({"id": b["id"], "text": b[field] or ""} for b in gold))
        meta = {
            "run": run,
            "source": f"blocks.jsonl, cột {field}",
            "description": description,
            "build": {"version": info["version"], "commit": info["code"]["commit"],
                      "gold_sha256": info["inputs"]["gold_test"]["sha256"]},
            "code": code,
            "blocks": len(gold),
            "box_changed_blocks": sum(b["gold_bbox"] is not None for b in gold),
        }
        (a.results_dir / f"{run}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n",
                                                         encoding="utf-8", newline="\n")
        print(f"Đã ghi {a.results_dir / run}.jsonl ({len(gold)} block) và {run}.meta.json")


if __name__ == "__main__":
    main()
