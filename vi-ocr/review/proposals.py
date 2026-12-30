"""Nạp đề xuất nhãn của Claude vào gold/proposals.jsonl, và đối chiếu đề xuất với nhãn cũ.

    python -m review.proposals template --doc bf1acc634502 > pilot.txt   # khung trống theo thứ tự đọc
    python -m review.proposals import pilot.txt                          # nạp, thay các mục cùng id
    python -m review.proposals compare --doc bf1acc634502                # chỗ đề xuất lệch nhãn cũ

--doc nhận doc_key hoặc một đoạn của image_path. File đề xuất viết UTF-8 như sau:

    === bf1acc634502:0:6
    Câu 3. (3 điểm) Xây dựng ba (03) ví dụ hàm số hai biến $W_{j}=f(x,y), j=1,2,3$
    có tập xác định ...
    #! note: dòng 2 mờ ở chữ "định"
    === c36b8af7c8df:1:15
    #! exclude: handwriting

Dòng "=== <id>" mở một block, phần sau id bị bỏ qua. Dòng bắt đầu bằng "#! " là chỉ thị: exclude
(lý do loại), note (ghi chú), bbox (4 số thang 0–1000). Các dòng còn lại là nhãn, giữ nguyên từng ký
tự: dấu \\ không phải viết đôi như trong JSON. Nhãn được làm sạch như store.clean_text. Trước dòng
=== đầu tiên chỉ được có dòng trống hoặc dòng chú thích bắt đầu bằng #.

Lúc nạp, công thức nào chỉ khác công thức tương ứng của nhãn cũ ở dấu cách thì lấy đúng cách viết của
nhãn cũ (textdiff.keep_old_forms), để LaTeX của nhãn cũ được giữ ở những chỗ nó đúng.
"""
import argparse
import collections
import sys
import unicodedata
from pathlib import Path

from corpus.config import DEFAULT_CONFIG, load_config
from corpus.syllables import invalid_syllables
from review.store import (PROPOSAL_KEYS, PROPOSALS_PATH, check_proposal, clean_text, read_proposals,
                          read_test_build, write_rows)
from review.textdiff import keep_old_forms, normalize, word_diff

DEFAULT_BY = "claude-opus-5"


def parse_proposals(text: str, by: str = DEFAULT_BY) -> list[dict]:
    """Đọc file đề xuất thành các dòng của proposals.jsonl (đã kiểm). Sai định dạng thì ValueError."""
    rows, cur, lines = [], None, []

    def flush():
        if cur is not None:
            cur["text"] = clean_text("\n".join(lines))
            rows.append(check_proposal(cur))

    for n, line in enumerate(text.replace("\r\n", "\n").replace("\r", "\n").split("\n"), 1):
        if line.startswith("=== "):
            flush()
            parts = line[4:].split()
            if not parts:
                raise ValueError(f"dòng {n}: thiếu id sau ===")
            cur, lines = {"id": parts[0], "text": "", "exclude": None, "bbox": None, "note": "", "by": by}, []
        elif cur is None:
            if line.strip() and not line.startswith("#"):
                raise ValueError(f"dòng {n}: có chữ trước dòng === đầu tiên")
        elif line.startswith("#! "):
            name, sep, value = line[3:].partition(":")
            name, value = name.strip(), value.strip()
            if not sep or name not in ("exclude", "note", "bbox"):
                raise ValueError(f"dòng {n}: chỉ thị lạ {line!r}")
            if name == "exclude":
                cur["exclude"] = value
            elif name == "note":
                cur["note"] = unicodedata.normalize("NFC", f"{cur['note']}\n{value}" if cur["note"] else value)
            else:
                try:
                    cur["bbox"] = [int(v) for v in value.replace(",", " ").split()]
                except ValueError:
                    raise ValueError(f"dòng {n}: bbox phải là 4 số nguyên, nhận {value!r}") from None
        else:
            lines.append(line)
    flush()
    seen = collections.Counter(r["id"] for r in rows)
    dup = sorted(i for i, c in seen.items() if c > 1)
    if dup:
        raise ValueError(f"id lặp lại trong file: {', '.join(dup)}")
    return rows


def pick_docs(docs: dict, query: str | None) -> list[str]:
    if query is None:
        return list(docs)
    if query in docs:
        return [query]
    keys = [k for k, d in docs.items() if query in d["image_path"]]
    if not keys:
        raise SystemExit(f"Không có đề test nào khớp {query!r}.")
    return keys


def diff_text(old: str, new: str) -> str:
    """Khác biệt dạng chữ: [-từ cũ-] {+từ mới+}, giữ nguyên xuống dòng của nhãn mới."""
    return "".join(t if kind == "same" else f"[-{t}-] " if kind == "del" else f"{{+{t}+}}"
                   for kind, t in word_diff(old, new))


def cmd_template(a, docs, blocks):
    for key in pick_docs(docs, a.doc):
        rows = [b for b in blocks if b["doc_key"] == key]
        print(f"# {docs[key]['image_path']} ({key}), {len(rows)} block")
        for b in rows:
            print(f"=== {b['id']}  {b['type']}  {b['crop']}")
        print()


def cmd_import(a, docs, blocks):
    rows = parse_proposals(Path(a.file).read_text(encoding="utf-8"), a.by)
    known = {b["id"] for b in blocks}
    unknown = [r["id"] for r in rows if r["id"] not in known]
    if unknown:
        raise SystemExit(f"{len(unknown)} id không thuộc tập test của bản build: {', '.join(unknown[:5])}")
    labels = {b["id"]: b["label"] for b in blocks}
    kept = 0
    for r in rows:
        text = keep_old_forms(labels[r["id"]], r["text"]) if r["text"] else r["text"]
        kept += text != r["text"]
        r["text"] = text
    current = read_proposals(a.proposals)
    replaced = sum(r["id"] in current for r in rows)
    current.update({r["id"]: r for r in rows})
    write_rows(a.proposals, current, PROPOSAL_KEYS)
    print(f"Nạp {len(rows)} đề xuất ({replaced} thay mục đã có) vào {a.proposals}.")
    print(f"{kept} đề xuất lấy lại cách viết LaTeX của nhãn cũ ở công thức chỉ khác dấu cách.")
    print(f"Đã có đề xuất cho {len(current)}/{len(blocks)} block test.")


def cmd_compare(a, docs, blocks):
    proposals = read_proposals(a.proposals)
    keys = set(pick_docs(docs, a.doc))
    count = collections.Counter()
    for b in blocks:
        if b["doc_key"] not in keys:
            continue
        p = proposals.get(b["id"])
        if p is None:
            count["chưa có đề xuất"] += 1
            print(f"=== {b['id']}  chưa có đề xuất\n")
            continue
        if p["exclude"]:
            count["đề xuất loại"] += 1
            print(f"=== {b['id']}  đề xuất loại: {p['exclude']}" + (f" ({p['note']})" if p["note"] else "") + "\n")
            continue
        text = unicodedata.normalize("NFC", p["text"])
        bad = [text[s:e] for s, e in invalid_syllables(text)]
        same = normalize(text) == normalize(b["label"])
        count["giống nhãn cũ" if same else "khác nhãn cũ"] += 1
        if same and not bad and not a.all:
            continue
        print(f"=== {b['id']}  {b['type']}  {b['label_source']}  {' '.join(b['flags'])}")
        print(diff_text(b["label"], text) if not same else text)
        if bad:
            print(f"--- âm tiết lạ trong đề xuất: {', '.join(bad)}")
        if p["note"]:
            print(f"--- ghi chú: {p['note']}")
        print()
    print(", ".join(f"{k}: {v}" for k, v in count.items()) or "không có block nào")


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Nạp và đối chiếu đề xuất nhãn của Claude cho tập test.")
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="file config (mặc định vi-ocr/config.toml)")
    ap.add_argument("--version", default="v1", help="bản build (mặc định v1)")
    ap.add_argument("--proposals", type=Path, default=PROPOSALS_PATH, help="mặc định gold/proposals.jsonl")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("template", help="in khung trống: id theo thứ tự đọc, kèm loại block và ảnh cắt")
    p.add_argument("--doc", help="doc_key hoặc một đoạn của image_path (mặc định mọi đề test)")
    p = sub.add_parser("import", help="nạp file đề xuất, thay các mục cùng id")
    p.add_argument("file", type=Path)
    p.add_argument("--by", default=DEFAULT_BY, help=f"ai đề xuất (mặc định {DEFAULT_BY})")
    p = sub.add_parser("compare", help="liệt kê chỗ đề xuất khác nhãn cũ, bỏ qua khác biệt khoảng trắng")
    p.add_argument("--doc", help="doc_key hoặc một đoạn của image_path (mặc định mọi đề test)")
    p.add_argument("--all", action="store_true", help="in cả block giống nhãn cũ")
    a = ap.parse_args(argv)
    docs, blocks = read_test_build(load_config(a.config).data_dir / "corpus" / a.version)
    {"template": cmd_template, "import": cmd_import, "compare": cmd_compare}[a.cmd](a, docs, blocks)


if __name__ == "__main__":
    main()
