"""Gom đề thành nhóm rồi khóa việc chia train/val/test vào corpus/splits.json (commit vào git).

    python -m corpus.split              # lần đầu: tính, in thành phần, ghi splits.json
    python -m corpus.split              # các lần sau: chỉ in thành phần của bản đã khóa
    python -m corpus.split --force      # tính lại và GHI ĐÈ. Cấm dùng khi đã bắt đầu soát tay tập test.

Test và val chỉ lấy nhóm gồm toàn ảnh chụp hoặc PDF scan, vì đó là miền đích. Val dùng để chọn
checkpoint nên cũng phải thuộc miền đích. Phần còn lại là train, gồm cả mọi nhóm có PDF soạn trên máy.

Cách chọn (chốt 21/09/2026): ngân sách block chia theo loại nguồn, đúng tỉ lệ của corpus (scan
chiếm khoảng 20% số block cần soát). Trong mỗi loại, nhóm được chọn xoay vòng qua các môn theo seed
cố định, cho tới khi đủ ngân sách.
- Vì sao phân tầng: một đề scan nhiều trang có khoảng 50 block. Xoay vòng không phân tầng thì scan
  chiếm 54% tập test, và riêng 2 đề đã chiếm 37%, trong khi miền chính là ảnh chụp.
- Nhóm nào làm vượt ngân sách quá `--overshoot` block thì bỏ qua: cỡ nhóm chênh từ 2 tới 91
  block, bốc mù thì lượt cuối dễ vượt xa.

Block cần soát là block được xuất, trừ chữ viết tay và vùng admin thay bằng mô tả hình. Hai loại
này không có bản chép lại để soát.
"""
import argparse
import collections
import hashlib
import json
import random
import sys
from dataclasses import dataclass, field
from pathlib import Path

import pypdfium2 as pdfium

from corpus.config import DEFAULT_CONFIG, load_config
from corpus.flags import FLAGS, label_flags
from corpus.groups import (BOILERPLATE_MAX_DOCS, CONTAINMENT_MIN, SHINGLE_K, doc_text, group_docs,
                           group_subject, pick_duplicates)
from corpus.labels import EXPORT_TYPES, LABEL_SOURCES, block_label
from corpus.source import SOURCE_KINDS, iter_origin_pdfs, load_corpus, source_kind

SPLITS_PATH = Path(__file__).resolve().parent / "splits.json"
SPLITS = ("train", "val", "test")
TEST_SOURCE_KINDS = ("photo", "scan_pdf")
NOT_REVIEWABLE = frozenset({"handwriting", "not_transcription"})


@dataclass
class DocStats:
    source_kind: str
    pdf_sha256: str
    n_reviews: int
    types: collections.Counter = field(default_factory=collections.Counter)
    sources: collections.Counter = field(default_factory=collections.Counter)
    flags: collections.Counter = field(default_factory=collections.Counter)
    reviewable: int = 0


def doc_stats(doc, kind: str, digest: str) -> DocStats:
    st = DocStats(kind, digest, len(doc.reviews))
    for i, blk in enumerate(doc.blocks):
        if blk["type"] not in EXPORT_TYPES:
            continue
        rv = doc.reviews.get(i)
        bl = block_label(blk, rv)
        flags = label_flags(blk["type"], bl, bool(rv and rv.image_name))
        st.types[blk["type"]] += 1
        st.sources[bl.source] += 1
        st.flags.update(flags)
        if not NOT_REVIEWABLE.intersection(flags):
            st.reviewable += 1
    return st


def collect(cfg):
    """Đọc bản xuất một lượt. Trả (meta, các Doc, DocStats theo image_path)."""
    meta, docs = load_corpus(cfg.corpus_json)
    by_zip = {d.zip: d for d in docs}
    stats = {}
    for zip_name, pdf_bytes in iter_origin_pdfs(cfg.mineru_zips_tgz, by_zip):
        d = by_zip[zip_name]
        pdf = pdfium.PdfDocument(pdf_bytes)
        try:
            kind = source_kind(d.image_path, pdf)
        finally:
            pdf.close()
        stats[d.image_path] = doc_stats(d, kind, hashlib.sha256(pdf_bytes).hexdigest())
    return meta, docs, stats


def make_groups(docs, stats):
    """Trả (các nhóm, {đề bỏ vì trùng: đề giữ}). Nhóm chỉ liệt kê đề được giữ."""
    dropped = pick_duplicates((d.image_path, stats[d.image_path].pdf_sha256, stats[d.image_path].n_reviews)
                              for d in docs)
    groups = []
    for paths in group_docs({d.image_path: doc_text(d.blocks) for d in docs}):
        kept = [p for p in paths if p not in dropped]
        if kept:
            groups.append({"id": f"g{len(groups) + 1:03d}", "subject": group_subject(paths), "docs": kept,
                           "size_with_duplicates": len(paths)})
    return groups, dropped


def budgets(total: int, scan_share: float) -> dict[str, int]:
    scan = round(total * scan_share)
    return {"photo": total - scan, "scan_pdf": scan}


def pick(rng, groups, budget: dict, overshoot: int) -> list:
    """Chọn nhóm cho từng loại nguồn tới khi đủ ngân sách block, xoay vòng qua các môn.

    Mỗi lượt, mỗi môn góp một nhóm vừa ngân sách. Nhóm làm vượt quá `overshoot` block thì bỏ qua.
    """
    picked = []
    for kind in TEST_SOURCE_KINDS:
        pools = collections.defaultdict(list)
        for g in sorted(groups, key=lambda g: g["id"]):
            if g["stratum"] == kind:
                pools[g["subject"]].append(g)
        subjects = sorted(pools)
        for s in subjects:
            rng.shuffle(pools[s])
        rng.shuffle(subjects)
        total, progressed = 0, True
        while total < budget[kind] and progressed:
            progressed = False
            for s in subjects:
                if total >= budget[kind]:
                    break
                fits = [i for i, g in enumerate(pools[s]) if total + g["reviewable"] <= budget[kind] + overshoot]
                if fits:
                    g = pools[s].pop(fits[-1])
                    picked.append(g)
                    total += g["reviewable"]
                    progressed = True
    return picked


def choose_splits(groups, seed: int, test_blocks: int, val_blocks: int, scan_share: float,
                  overshoot: int) -> dict[str, str]:
    """groups: các dict có id, subject, kinds (tập source_kind), stratum (loại nguồn chiếm nhiều block
    nhất), reviewable. Trả {id nhóm: tập}."""
    rng = random.Random(seed)
    eligible = [g for g in groups if set(g["kinds"]) <= set(TEST_SOURCE_KINDS)]
    test = pick(rng, eligible, budgets(test_blocks, scan_share), overshoot)
    taken = {g["id"] for g in test}
    val = pick(rng, [g for g in eligible if g["id"] not in taken], budgets(val_blocks, scan_share), overshoot)
    split_of = {g["id"]: "train" for g in groups}
    split_of.update((g["id"], "test") for g in test)
    split_of.update((g["id"], "val") for g in val)
    return split_of


def write_splits(groups, split_of, dropped, meta, a):
    data = {
        "version": 1,
        "seed": a.seed,
        "corpus_exported_at": meta["exported_at"],
        "rules": {
            "group_by": "cùng thư mục môn và cùng tên sau khi bỏ '(n)' và phần mở rộng, HOẶC containment "
                        "của 5-gram từ ≥ 0,30 sau khi bỏ các 5-gram có ở hơn 5 đề",
            "shingle_k": SHINGLE_K,
            "containment_min": CONTAINMENT_MIN,
            "boilerplate_max_docs": BOILERPLATE_MAX_DOCS,
            "duplicates": "origin.pdf trùng từng byte: giữ bản có nhiều quyết định duyệt hơn",
            "eval_source_kinds": list(TEST_SOURCE_KINDS),
            "select": "ngân sách block chia theo loại nguồn, trong mỗi loại xoay vòng qua các môn; "
                      "bỏ qua nhóm làm vượt ngân sách quá overshoot block",
            "test_blocks": a.test_blocks,
            "val_blocks": a.val_blocks,
            "scan_share": a.scan_share,
            "overshoot": a.overshoot,
            "reviewable": "block được xuất, trừ cờ " + " và ".join(sorted(NOT_REVIEWABLE)),
        },
        "excluded": [{"image_path": p, "reason": "duplicate", "duplicate_of": keep}
                     for p, keep in sorted(dropped.items())],
        "groups": [{"id": g["id"], "split": split_of[g["id"]], "subject": g["subject"], "docs": g["docs"]}
                   for g in groups],
    }
    with open(SPLITS_PATH, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def print_composition(groups, split_of, stats):
    rows = {s: [g for g in groups if split_of[g["id"]] == s] for s in SPLITS}
    docs_of = {s: [p for g in rows[s] for p in g["docs"]] for s in SPLITS}

    print("== Thành phần")
    print(f"{'tập':6}{'nhóm':>6}{'đề':>5}{'block':>7}{'cần soát':>10}" + "".join(f"{k:>13}" for k in SOURCE_KINDS))
    for s in SPLITS:
        ps = docs_of[s]
        kinds = collections.Counter(stats[p].source_kind for p in ps)
        n_blocks = sum(sum(stats[p].types.values()) for p in ps)
        n_review = sum(stats[p].reviewable for p in ps)
        print(f"{s:6}{len(rows[s]):>6}{len(ps):>5}{n_blocks:>7}{n_review:>10}" + "".join(f"{kinds[k]:>13}" for k in SOURCE_KINDS))

    print("\n== Block cần soát theo loại nguồn")
    for s in SPLITS:
        by_kind = collections.Counter()
        for p in docs_of[s]:
            by_kind[stats[p].source_kind] += stats[p].reviewable
        total = sum(by_kind.values()) or 1
        print(f"{s:6}" + "".join(f"{k:>13} {by_kind[k]:>5} ({by_kind[k] / total:>4.0%})" for k in SOURCE_KINDS))

    for title, attr, keys in (("loại", "types", EXPORT_TYPES), ("nguồn nhãn", "sources", LABEL_SOURCES),
                              ("cờ (chưa tính edge_clipped)", "flags", FLAGS)):
        totals = {s: sum((getattr(stats[p], attr) for p in docs_of[s]), collections.Counter()) for s in SPLITS}
        print(f"\n== Block theo {title}")
        print(f"{'':18}" + "".join(f"{s:>7}" for s in SPLITS))
        for k in keys:
            if any(totals[s][k] for s in SPLITS):
                print(f"{k:18}" + "".join(f"{totals[s][k]:>7}" for s in SPLITS))

    print("\n== Số đề theo môn")
    by_subject = collections.defaultdict(collections.Counter)
    for g in groups:
        by_subject[g["subject"]][split_of[g["id"]]] += len(g["docs"])
    print(f"{'':36}" + "".join(f"{s:>7}" for s in SPLITS))
    for name in sorted(by_subject):
        print(f"{name[:36]:36}" + "".join(f"{by_subject[name][s]:>7}" for s in SPLITS))

    for s in ("test", "val"):
        print(f"\n== Các nhóm của {s}")
        for g in rows[s]:
            ps = g["docs"]
            kinds = "+".join(sorted({stats[p].source_kind for p in ps}))
            print(f"{g['id']}  {g['subject'][:30]:30} {kinds:15} {len(ps)} đề, "
                  f"{sum(stats[p].reviewable for p in ps)} block cần soát")
            for p in ps:
                print(f"        {p.split('/')[-1]}  ({stats[p].reviewable})")


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Gom đề thành nhóm và khóa train/val/test vào corpus/splits.json.")
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="file config (mặc định vi-ocr/config.toml)")
    ap.add_argument("--seed", type=int, default=2026, help="seed cho việc chọn nhóm (mặc định 2026)")
    ap.add_argument("--test-blocks", type=int, default=250, help="ngân sách block cần soát của test (mặc định 250)")
    ap.add_argument("--val-blocks", type=int, default=200, help="ngân sách block cần soát của val (mặc định 200)")
    ap.add_argument("--scan-share", type=float, default=0.2,
                    help="phần ngân sách dành cho PDF scan, bằng tỉ lệ trong corpus (mặc định 0.2)")
    ap.add_argument("--overshoot", type=int, default=20,
                    help="số block tối đa được vượt ngân sách của mỗi loại nguồn (mặc định 20)")
    ap.add_argument("--force", action="store_true", help="tính lại và ghi đè splits.json đã khóa")
    a = ap.parse_args(argv)
    meta, docs, stats = collect(load_config(a.config))

    if SPLITS_PATH.exists() and not a.force:
        locked = json.loads(SPLITS_PATH.read_text(encoding="utf-8"))
        listed = {p for g in locked["groups"] for p in g["docs"]} | {x["image_path"] for x in locked["excluded"]}
        new, gone = sorted(set(stats) - listed), sorted(listed - set(stats))
        groups = [{**g, "docs": [p for p in g["docs"] if p in stats]} for g in locked["groups"]]
        print_composition(groups, {g["id"]: g["split"] for g in groups}, stats)
        if new:
            print(f"\nCẢNH BÁO: {len(new)} đề có trong bản xuất mà chưa có trong splits.json, build sẽ dừng:")
            print("\n".join(f"  {p}" for p in new))
        if gone:
            print(f"\nCẢNH BÁO: {len(gone)} đề trong splits.json không còn trong bản xuất:")
            print("\n".join(f"  {p}" for p in gone))
        print(f"\n{SPLITS_PATH.name} đã khóa ({len(groups)} nhóm), không ghi lại. Chạy --force để chia lại, "
              "nhưng CẤM làm vậy khi đã bắt đầu soát tay tập test.")
        return

    groups, dropped = make_groups(docs, stats)
    info = []
    for g in groups:
        by_kind = collections.Counter()
        for p in g["docs"]:
            by_kind[stats[p].source_kind] += stats[p].reviewable
        info.append({"id": g["id"], "subject": g["subject"], "kinds": set(by_kind),
                     "stratum": max(by_kind, key=by_kind.get), "reviewable": sum(by_kind.values())})
    split_of = choose_splits(info, a.seed, a.test_blocks, a.val_blocks, a.scan_share, a.overshoot)
    write_splits(groups, split_of, dropped, meta, a)
    print_composition(groups, split_of, stats)
    sizes = collections.Counter(g["size_with_duplicates"] for g in groups)
    print(f"\n{len(docs)} đề gom thành {len(groups)} nhóm, cỡ nhóm (tính cả đề trùng): {dict(sorted(sizes.items()))}")
    for p, keep in sorted(dropped.items()):
        print(f"Loại vì trùng từng byte: {p}  (giữ {keep})")
    print(f"Đã ghi {SPLITS_PATH}")


if __name__ == "__main__":
    main()
