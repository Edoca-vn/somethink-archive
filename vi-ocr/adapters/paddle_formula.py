"""Đọc công thức trong ảnh cắt bằng pipeline nhận dạng công thức của PaddleOCR.

    .venv-paddle\\Scripts\\python -m adapters.paddle_formula
    .venv\\Scripts\\python -m evaluation.score mineru paddle_formula --only equation

Lượt này CỐ Ý chỉ phủ lát cắt equation (29 block, 11 đề): model chỉ nhận một công thức trên mỗi ảnh,
nên đưa cho nó block chữ là vô nghĩa. Vì vậy phải chấm bằng cờ --only equation, nếu không 221 block
còn lại tính là chuỗi rỗng.

Ảnh cắt lấy từ trường crop của blocks.jsonl, tức là khung đã sửa khi soát nếu block đó có sửa khung
(4/29 block, đều của đề 8). Hai mốc old_labels và mineru ứng với khung MinerU, nên ở đúng 4 block ấy
lượt này được lợi hơn một chút.

Pipeline tắt ba bước tiền xử lý: ảnh cắt đã là một công thức đơn, đã thẳng, nên phát hiện bố cục,
đoán chiều xoay và nắn ảnh đều chỉ tốn thời gian và thêm chỗ sai. Tắt phát hiện bố cục còn tránh tải
model layout.

Model trả LaTeX trần, còn nhãn chốt bọc trong $$...$$, nên adapter bọc lại: không bọc thì phần chuẩn
hóa đọc LaTeX thành chữ thường và CER vọt lên vì lý do không liên quan đến model.
"""
import argparse
import json
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from corpus.build import git_state, write_jsonl
from evaluation.score import CODE_PATHS, add_build_args, build_dir_of, load_gold
from evaluation.subsets import SUBSETS, block_attrs, proposal_docs
from review.store import PROPOSALS_PATH

SUBSET = "equation"
DEFAULT_MODEL = "PP-FormulaNet_plus-M"
# Ảnh cắt đã là một công thức đơn và đã thẳng.
PIPELINE_FLAGS = {"use_layout_detection": False, "use_doc_orientation_classify": False,
                  "use_doc_unwarping": False}


def package_version(name: str) -> str | None:
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def latex_of(result, crop: Path) -> str:
    """LaTeX trong kết quả của một ảnh. Ảnh nào cũng phải ra đúng một công thức."""
    data = result.json["res"] if hasattr(result, "json") else result
    formulas = data.get("formula_res_list")
    if formulas is None:
        raise SystemExit(f"{crop}: kết quả không có formula_res_list, các trường có: {sorted(data)}")
    if len(formulas) != 1:
        raise SystemExit(f"{crop}: pipeline trả {len(formulas)} công thức, mong đợi 1.")
    latex = formulas[0].get("rec_formula")
    if latex is None:
        raise SystemExit(f"{crop}: không có rec_formula, các trường có: {sorted(formulas[0])}")
    return latex


def read_formula(pipeline, crop: Path) -> str:
    results = list(pipeline.predict(str(crop)))
    if len(results) != 1:
        raise SystemExit(f"{crop}: pipeline trả {len(results)} kết quả cho một ảnh, mong đợi 1.")
    latex = latex_of(results[0], crop).strip()
    return f"$$\n{latex}\n$$" if latex else ""


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Đọc công thức của các block equation bằng PaddleOCR.")
    add_build_args(ap)
    ap.add_argument("--proposals", type=Path, default=PROPOSALS_PATH,
                    help="đề xuất của Claude, để biết đề nào chốt thẳng (mặc định gold/proposals.jsonl)")
    ap.add_argument("--run", default="paddle_formula", help="tên lượt chạy (mặc định paddle_formula)")
    ap.add_argument("--model", default=DEFAULT_MODEL, help=f"model nhận dạng công thức (mặc định {DEFAULT_MODEL})")
    ap.add_argument("--device", default="cpu", help="thiết bị chạy model (mặc định cpu)")
    ap.add_argument("--limit", type=int, help="chỉ chạy N block đầu, để thử")
    a = ap.parse_args(argv)

    build_dir = build_dir_of(a)
    info, gold, _ = load_gold(build_dir, a.gold)
    proposed = proposal_docs(a.proposals)
    keep = dict(SUBSETS)[SUBSET]
    blocks = [b for b in gold if keep(block_attrs(b, proposed))]
    if a.limit:
        blocks = blocks[:a.limit]
    if not blocks:
        raise SystemExit(f"Không có block nào ở lát {SUBSET}.")

    from paddleocr import FormulaRecognitionPipeline

    pipeline = FormulaRecognitionPipeline(formula_recognition_model_name=a.model, device=a.device, **PIPELINE_FLAGS)
    rows, empty = [], []
    for n, b in enumerate(blocks, 1):
        text = read_formula(pipeline, build_dir / b["crop"])
        if not text:
            empty.append(b["id"])
        rows.append({"id": b["id"], "text": text})
        print(f"[{n}/{len(blocks)}] {b['id']}  {text.splitlines()[1][:70] if text else '(rỗng)'}", flush=True)

    a.results_dir.mkdir(parents=True, exist_ok=True)
    write_jsonl(a.results_dir / f"{a.run}.jsonl", rows)
    meta = {
        "run": a.run,
        "source": f"PaddleOCR {a.model} đọc ảnh cắt crops/ của các block {SUBSET}",
        "description": "Nhận dạng công thức của PaddleOCR, chưa train lại, chạy trên ảnh cắt của từng block.",
        "scope": SUBSET,
        "model": a.model,
        "device": a.device,
        "pipeline": PIPELINE_FLAGS,
        "packages": {name: package_version(name) for name in ("paddleocr", "paddlepaddle", "paddlex")},
        "build": {"version": info["version"], "commit": info["code"]["commit"],
                  "gold_sha256": info["inputs"]["gold_test"]["sha256"]},
        "code": git_state(*CODE_PATHS),
        "adapter": git_state("adapters"),
        "blocks": len(rows),
        "box_changed_blocks": sum(b["gold_bbox"] is not None for b in blocks),
        "empty_blocks": empty,
    }
    (a.results_dir / f"{a.run}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n",
                                                      encoding="utf-8", newline="\n")
    print(f"\nĐã ghi {a.results_dir / a.run}.jsonl ({len(rows)} block) và {a.run}.meta.json")
    if empty:
        print(f"CHÚ Ý: {len(empty)} block model không đọc ra gì: {', '.join(empty)}")


if __name__ == "__main__":
    main()
