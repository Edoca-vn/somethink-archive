"""Render trang, cắt ảnh từng block và ghi bộ dữ liệu (ảnh cắt, nhãn) cho OCR.

    python -m corpus.build                  # ghi <data_dir>/corpus/v1/
    python -m corpus.build --overwrite      # dựng lại v1 đã có (XÓA SẠCH thư mục đó rồi ghi lại)
    python -m corpus.build --version v1-try --gold C:/tmp/test.jsonl   # thử với một file gold khác

Kết quả trong <data_dir>/corpus/<version>/:
  crops/<doc_key>/p<trang>_b<block>.png   ảnh cắt PNG (nén không mất dữ liệu)
  pages/<doc_key>/p<trang>.png            ảnh cả trang, chỉ lưu cho đề test (công cụ soát cần)
  blocks.jsonl      mỗi dòng một block: nhãn, nguồn nhãn, cờ, khung cắt, tập
  docs.jsonl        mỗi dòng một đề: nhóm, tập, loại nguồn, DPI và kích thước từng trang
  build_info.json   sha256 đầu vào, tham số, phiên bản thư viện, git commit, số đếm

Block của tập test mang thêm nhãn đã soát tay, đọc từ gold/test.jsonl (xem review/store.py):
  gold_status          confirmed | excluded | pending (chưa soát, hoặc đang cần xem lại) | stale
  gold_label           nhãn đã chốt
  gold_exclude_reason  lý do loại
  gold_bbox            khung sửa tay, thang 0–1000; null nếu giữ khung MinerU
Khung sửa tay thì ảnh cắt, bbox_px và crop_box_px theo khung đó, còn bbox vẫn là khung MinerU. Quyết
định lập trên bản OCR khác (blocks_hash lệch) là stale: không áp, build in cảnh báo. Ngoài tập test,
các trường gold_* là null.

Cùng đầu vào và cùng code thì chạy lại ra y hệt từng byte: thứ tự cố định, không ghi mốc thời gian.
Build dừng nếu chưa có splits.json, hoặc bản xuất có đề chưa nằm trong đó.
"""
import argparse
import collections
import hashlib
import importlib.metadata
import json
import platform
import shutil
import subprocess
import sys
from pathlib import Path

import pypdfium2 as pdfium

from corpus.config import DEFAULT_CONFIG, ROOT, load_config
from corpus.flags import FLAGS, label_flags, ordered
from corpus.labels import EXPORT_TYPES, block_label
from corpus.render import MAX_DPI, PAD_PT, VECTOR_DPI, bbox_to_px, crop_box, pad_px, page_image
from corpus.source import RASTER_COVER_MIN, iter_origin_pdfs, load_corpus, source_kind
from corpus.split import SPLITS_PATH
from review.store import DECISIONS_PATH, read_decisions

LABEL_RULE = "src/backend/app/blocks.py@d4e33af: luật chọn chữ của block_item + strip_code_fence"


def doc_key(image_path: str) -> str:
    """Khóa ổn định của đề, tính từ image_path. Không dùng tên zip: đó là id của DB dev, xuất lại từ prod sẽ đổi."""
    return hashlib.sha1(image_path.encode("utf-8")).hexdigest()[:12]


def gold_fields(doc, split: str, decision) -> dict:
    """Các trường gold_* của một block, từ quyết định soát tay của nó (None nếu chưa có)."""
    fields = {"gold_status": None, "gold_label": None, "gold_exclude_reason": None, "gold_bbox": None}
    if split != "test":
        return fields
    if decision is None:
        return {**fields, "gold_status": "pending"}
    if decision["blocks_hash"] != doc.blocks_hash or decision["image_path"] != doc.image_path:
        return {**fields, "gold_status": "stale"}
    if decision["status"] == "flagged":
        return {**fields, "gold_status": "pending"}
    return {"gold_status": decision["status"], "gold_label": decision["label"],
            "gold_exclude_reason": decision["exclude_reason"],
            "gold_bbox": decision["bbox"] if decision["bbox_changed"] else None}


def export_doc(doc, pdf_bytes: bytes, group: str, split: str, out_dir: Path, gold: dict):
    """Dựng ảnh từng trang, lưu ảnh cắt của các block được xuất. Trả (các dòng block, dòng đề).

    gold là {id: quyết định} đọc từ gold/test.jsonl.
    """
    key = doc_key(doc.image_path)
    by_page = collections.defaultdict(list)
    for i, blk in enumerate(doc.blocks):
        if blk["type"] in EXPORT_TYPES:
            by_page[blk["page_idx"]].append(i)
    pdf = pdfium.PdfDocument(pdf_bytes)
    try:
        if by_page and max(by_page) >= len(pdf):
            raise ValueError(f"{doc.image_path}: có block ở trang {max(by_page)}, origin.pdf chỉ có {len(pdf)} trang")
        kind = source_kind(doc.image_path, pdf)
        pages, rows = [], []
        for page_idx in range(len(pdf)):
            img, dpi, native = page_image(pdf[page_idx])
            width, height = img.size
            image = None
            if split == "test":
                # Công cụ soát cần cả trang: để xem khung trong ngữ cảnh và cắt lại khi khung bị sửa.
                image = f"pages/{key}/p{page_idx}.png"
                (out_dir / image).parent.mkdir(parents=True, exist_ok=True)
                img.save(out_dir / image, format="PNG")
            pages.append({"page_idx": page_idx, "dpi": dpi, "width": width, "height": height, "native": native,
                          "image": image})
            pad = pad_px(dpi)
            for i in by_page.get(page_idx, []):
                blk, rv = doc.blocks[i], doc.reviews.get(i)
                bl = block_label(blk, rv)
                block_id = f"{key}:{page_idx}:{i}"
                g = gold_fields(doc, split, gold.get(block_id))
                bbox_px = bbox_to_px(g["gold_bbox"] or blk["bbox"], width, height)
                box, clipped = crop_box(bbox_px, pad, width, height)
                flags = label_flags(blk["type"], bl, bool(rv and rv.image_name))
                if clipped:
                    flags = ordered(set(flags) | {"edge_clipped"})
                crop = f"crops/{key}/p{page_idx}_b{i:03d}.png"
                (out_dir / crop).parent.mkdir(parents=True, exist_ok=True)
                img.crop(box).save(out_dir / crop, format="PNG")
                rows.append({
                    "id": block_id, "doc_key": key, "split": split, "group": group,
                    "source_kind": kind, "page_idx": page_idx, "block_index": i, "type": blk["type"],
                    "label": bl.label, "label_source": bl.source, "text_mineru": bl.text_mineru,
                    "remove_reason": bl.remove_reason, "flags": flags, **g,
                    "bbox": [int(v) for v in blk["bbox"]], "bbox_px": list(bbox_px), "crop_box_px": list(box),
                    "crop": crop, "blocks_hash": doc.blocks_hash,
                })
    finally:
        pdf.close()
    doc_row = {
        "doc_key": key, "image_path": doc.image_path, "zip": doc.zip, "subject": doc.subject, "group": group,
        "split": split, "source_kind": kind, "pages": pages, "n_blocks": len(doc.blocks), "n_exported": len(rows),
        "n_reviews": len(doc.reviews), "n_inserts": doc.n_inserts,
    }
    return rows, doc_row


def write_jsonl(path: Path, rows) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git_state(*paths: str) -> dict:
    """Commit cuối chạm vào chính các thư mục đó (mặc định cả vi-ocr/), và chúng có đang sửa dở không.

    Cố ý KHÔNG lấy HEAD. Con số trong score.json chỉ phụ thuộc code đo, nên một commit tài liệu không
    được làm đổi trường này: nếu lấy HEAD thì chấm lại sau mỗi commit lại ra file khác dù mọi con số y
    hệt, và file kết quả bẩn mà không nói lên điều gì. commit là None khi chưa có commit nào chạm vào.
    """
    def git(*args):
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    try:
        dirty = git("status", "--porcelain", "--", *(paths or (".",))) != ""
        return {"commit": git("log", "-1", "--format=%H", "--", *(paths or (".",))) or None, "dirty": dirty}
    except (OSError, subprocess.CalledProcessError):
        return {"commit": None, "dirty": None}


def build_info(a, cfg, meta, splits, splits_bytes, gold, block_rows, doc_rows) -> dict:
    def count(key, rows=block_rows):
        return dict(sorted(collections.Counter(r[key] for r in rows).items()))
    flags = collections.Counter(f for r in block_rows for f in r["flags"])
    test_rows = [r for r in block_rows if r["split"] == "test"]
    gold_file = None
    if a.gold.exists():
        path = a.gold.resolve()
        gold_file = {"file": path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(a.gold),
                     "sha256": sha256_file(a.gold), "entries": len(gold)}
    return {
        "version": a.version,
        "inputs": {
            "corpus_json": {"file": cfg.corpus_json.name, "sha256": sha256_file(cfg.corpus_json),
                            "exported_at": meta["exported_at"]},
            "mineru_zips_tgz": {"file": cfg.mineru_zips_tgz.name, "sha256": sha256_file(cfg.mineru_zips_tgz)},
            "splits_json": {"sha256": hashlib.sha256(splits_bytes).hexdigest(), "seed": splits["seed"]},
            "gold_test": gold_file,
        },
        "params": {
            "export_types": list(EXPORT_TYPES),
            "label_rule": LABEL_RULE,
            "pad_pt": PAD_PT,
            "dpi": f"DPI gốc của ảnh phủ từ {RASTER_COVER_MIN:.0%} trang trở lên, trần {MAX_DPI}; "
                   f"trang vector {VECTOR_DPI}",
            "native_pages": "trang chỉ gồm một ảnh JPEG phủ kín thì giải mã thẳng ảnh, không render",
        },
        "software": {"python": platform.python_version(), "pypdfium2": importlib.metadata.version("pypdfium2"),
                     "pdfium": str(pdfium.PDFIUM_INFO), "pillow": importlib.metadata.version("Pillow")},
        "code": git_state(),
        "counts": {
            "docs": len(doc_rows),
            "pages": sum(len(d["pages"]) for d in doc_rows),
            "native_pages": sum(p["native"] for d in doc_rows for p in d["pages"]),
            "blocks": len(block_rows),
            "by_split": count("split"),
            "by_source_kind": count("source_kind"),
            "by_type": count("type"),
            "by_label_source": count("label_source"),
            "flags": {f: flags[f] for f in FLAGS if flags[f]},
            "gold": {**count("gold_status", test_rows),
                     "bbox_changed": sum(r["gold_bbox"] is not None for r in test_rows)},
            "inserts_not_exported": sum(d["n_inserts"] for d in doc_rows),
            "excluded_docs": [x["image_path"] for x in splits["excluded"]],
        },
    }


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Render trang và xuất cặp (ảnh cắt, nhãn) của các block.")
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="file config (mặc định vi-ocr/config.toml)")
    ap.add_argument("--version", default="v1", help="tên thư mục của bản build (mặc định v1)")
    ap.add_argument("--overwrite", action="store_true", help="xóa bản build cùng tên rồi dựng lại")
    ap.add_argument("--gold", type=Path, default=DECISIONS_PATH,
                    help="nhãn soát tay của tập test (mặc định gold/test.jsonl; chưa có file thì mọi block là pending)")
    a = ap.parse_args(argv)
    cfg = load_config(a.config)
    if not SPLITS_PATH.exists():
        raise SystemExit("Chưa có corpus/splits.json: chạy python -m corpus.split trước.")
    splits_bytes = SPLITS_PATH.read_bytes()
    splits = json.loads(splits_bytes)
    placement = {p: (g["id"], g["split"]) for g in splits["groups"] for p in g["docs"]}
    excluded = {x["image_path"] for x in splits["excluded"]}
    meta, docs = load_corpus(cfg.corpus_json)
    gold = read_decisions(a.gold)
    unknown = [d.image_path for d in docs if d.image_path not in placement and d.image_path not in excluded]
    if unknown:
        raise SystemExit(f"{len(unknown)} đề trong bản xuất chưa có trong splits.json, ví dụ {unknown[:3]}")
    gone = sorted(set(placement) - {d.image_path for d in docs})
    if gone:
        raise SystemExit(f"{len(gone)} đề trong splits.json không còn trong bản xuất, ví dụ {gone[:3]}")

    out = cfg.data_dir / "corpus" / a.version
    if out.exists() and not a.overwrite:
        raise SystemExit(f"{out} đã có: thêm --overwrite để dựng lại.")
    tmp = out.with_name(out.name + ".tmp")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)

    kept = {d.zip: d for d in docs if d.image_path in placement}
    results = {}
    for zip_name, pdf_bytes in iter_origin_pdfs(cfg.mineru_zips_tgz, kept):
        d = kept[zip_name]
        results[d.image_path] = export_doc(d, pdf_bytes, *placement[d.image_path], tmp, gold)
        if len(results) % 10 == 0 or len(results) == len(kept):
            print(f"  {len(results)}/{len(kept)} đề")
    block_rows = [r for p in sorted(results) for r in results[p][0]]
    doc_rows = [results[p][1] for p in sorted(results)]
    write_jsonl(tmp / "blocks.jsonl", block_rows)
    write_jsonl(tmp / "docs.jsonl", doc_rows)
    info = build_info(a, cfg, meta, splits, splits_bytes, gold, block_rows, doc_rows)
    (tmp / "build_info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n",
                                         encoding="utf-8", newline="\n")
    if out.exists():
        shutil.rmtree(out)
    tmp.rename(out)

    c = info["counts"]
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    print(f"\nĐã ghi {out}  ({size / 2**20:.0f} MB)")
    print(f"{c['docs']} đề, {c['pages']} trang ({c['native_pages']} trang giải mã thẳng), {c['blocks']} block")
    for key in ("by_split", "by_source_kind", "by_type", "by_label_source", "flags", "gold"):
        print(f"  {key}: {c[key]}")
    stale = [r["id"] for r in block_rows if r["gold_status"] == "stale"]
    if stale:
        print(f"CHÚ Ý: {len(stale)} quyết định soát tay lập trên bản OCR khác, không áp: {', '.join(stale[:10])}")
    unused = sorted(set(gold) - {r["id"] for r in block_rows if r["split"] == "test"})
    if unused:
        print(f"CHÚ Ý: {len(unused)} quyết định trong {a.gold} không khớp block test nào: {', '.join(unused[:10])}")
    if info["code"]["dirty"]:
        print("CHÚ Ý: vi-ocr/ đang có thay đổi chưa commit, build_info ghi dirty = true.")


if __name__ == "__main__":
    main()
