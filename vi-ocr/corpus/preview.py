"""Trang HTML để soi bằng mắt ảnh cắt kèm nhãn và cờ của một bản build.

    python -m corpus.preview                                    # 40 block ngẫu nhiên của tập test
    python -m corpus.preview --split all --flag rewritten --n 0
    python -m corpus.preview --doc "Giải tích 2/Giữa kì khoa ngoài" --n 0

--n 0 nghĩa là lấy hết. File ghi vào <data_dir>/corpus/<version>/preview.html. Ảnh trỏ bằng đường dẫn
tương đối, nên mở thẳng file bằng trình duyệt là xem được.
"""
import argparse
import html
import json
import random
import sys
from pathlib import Path

from corpus.config import DEFAULT_CONFIG, load_config
from corpus.flags import FLAGS

CSS = """
body { font: 14px/1.5 system-ui, sans-serif; margin: 16px; background: #fff; color: #111; }
section { border-top: 1px solid #ccc; padding: 12px 0; }
.meta { color: #555; font-size: 12px; margin-bottom: 6px; }
.flag { background: #fde68a; color: #111; border-radius: 3px; padding: 0 5px; margin-left: 4px; }
img { display: block; max-width: 100%; border: 1px solid #999; }
.k { color: #555; font-size: 12px; margin-top: 6px; }
pre { white-space: pre-wrap; margin: 2px 0; font: 15px/1.5 system-ui, sans-serif; }
pre.mineru { color: #666; }
@media (prefers-color-scheme: dark) {
  body { background: #111; color: #eee; } .meta, .k, pre.mineru { color: #aaa; } section { border-color: #444; }
}
"""


def load_jsonl(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def select(blocks, docs, a) -> list[dict]:
    rows = [r for r in blocks if a.split == "all" or r["split"] == a.split]
    if a.flag:
        rows = [r for r in rows if a.flag in r["flags"]]
    if a.doc:
        rows = [r for r in rows if a.doc in docs[r["doc_key"]]["image_path"]]
    if a.block is not None:
        rows = [r for r in rows if r["block_index"] == a.block]
    if a.n and len(rows) > a.n:
        rows = random.Random(a.seed).sample(rows, a.n)
    return sorted(rows, key=lambda r: (docs[r["doc_key"]]["image_path"], r["block_index"]))


def to_html(rows, docs, title: str) -> str:
    parts = [f"<!doctype html><html lang='vi'><head><meta charset='utf-8'><title>{html.escape(title)}</title>",
             f"<style>{CSS}</style></head><body><h1>{html.escape(title)}</h1>"]
    for r in rows:
        d = docs[r["doc_key"]]
        page = d["pages"][r["page_idx"]]
        source = r["label_source"] + (f" ({r['remove_reason']})" if r["remove_reason"] else "")
        meta = (f"{r['id']} · {d['image_path']} · block {r['block_index']} · {r['type']} · {source} · "
                f"{r['split']} · {r['source_kind']} {page['dpi']} DPI")
        flags = "".join(f"<span class='flag'>{html.escape(f)}</span>" for f in r["flags"])
        mineru = ("" if r["label"] == r["text_mineru"] else
                  f"<div class='k'>MinerU</div><pre class='mineru'>{html.escape(r['text_mineru'])}</pre>")
        parts.append(f"<section><div class='meta'>{html.escape(meta)}{flags}</div>"
                     f"<img src='{html.escape(r['crop'])}' loading='lazy' alt=''>"
                     f"<div class='k'>Nhãn</div><pre>{html.escape(r['label'])}</pre>{mineru}</section>")
    parts.append("</body></html>")
    return "\n".join(parts)


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Ghi preview.html: ảnh cắt kèm nhãn và cờ, để soi một bản build.")
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="file config (mặc định vi-ocr/config.toml)")
    ap.add_argument("--version", default="v1", help="bản build (mặc định v1)")
    ap.add_argument("--split", default="test", choices=("train", "val", "test", "all"), help="mặc định test")
    ap.add_argument("--flag", choices=FLAGS, help="chỉ lấy block mang cờ này")
    ap.add_argument("--doc", help="chỉ lấy đề có image_path chứa chuỗi này")
    ap.add_argument("--block", type=int, help="chỉ lấy block có block_index này")
    ap.add_argument("--n", type=int, default=40, help="số block lấy ngẫu nhiên, 0 là lấy hết (mặc định 40)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="preview.html", help="tên file ghi trong thư mục bản build")
    a = ap.parse_args(argv)
    build_dir = load_config(a.config).data_dir / "corpus" / a.version
    if not (build_dir / "blocks.jsonl").exists():
        raise SystemExit(f"Chưa có bản build ở {build_dir}: chạy python -m corpus.build trước.")
    docs = {d["doc_key"]: d for d in load_jsonl(build_dir / "docs.jsonl")}
    rows = select(load_jsonl(build_dir / "blocks.jsonl"), docs, a)
    title = f"vi-ocr {a.version}: {len(rows)} block ({a.split}{', ' + a.flag if a.flag else ''}{', ' + a.doc if a.doc else ''})"
    out = build_dir / a.out
    out.write_text(to_html(rows, docs, title), encoding="utf-8")
    print(f"{len(rows)} block → {out}")


if __name__ == "__main__":
    main()
