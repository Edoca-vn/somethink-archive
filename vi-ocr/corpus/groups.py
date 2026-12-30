"""Gom các đề thành nhóm, để cùng một đề không nằm ở hai tập một lúc.

Một đề có thể được tải lên nhiều lần: chụp lại, tách từng trang, hay bản "(1)". Chia theo từng file
thì model sẽ được train trên chính đề đang nằm trong test. Hai đề chung nhóm nếu thỏa MỘT trong hai:
  1. cùng thư mục môn và cùng tên, sau khi bỏ hậu tố "(n)" và phần mở rộng;
  2. mức chứa nhau (containment) của 5-gram từ ≥ 0,30. Chữ MinerU được chuẩn hóa như app/dedup.py,
     và bỏ các 5-gram có ở hơn 5 đề, tức chữ mẫu đầu đề như "ĐẠI HỌC QUỐC GIA HÀ NỘI...".
Đo 21/09/2026 trên 99 đề: 79 nhóm (67 đề đứng riêng, 5 cặp, 6 bộ ba, 1 bộ bốn).
"""
import collections
import posixpath
import re
import unicodedata

SHINGLE_K = 5
CONTAINMENT_MIN = 0.30
BOILERPLATE_MAX_DOCS = 5
SEED_SUBJECT = "seed"

# Cùng bộ ký tự markdown mà app/dedup.py bỏ trước khi so.
_MD_NOISE_RE = re.compile(r"[#|*`$]")
# Chỉ bắt số đếm bản sao "(1)", "(2)". Không bắt năm "(2023)", vì đó là đề khác.
_COPY_SUFFIX_RE = re.compile(r"(\(\d{1,2}\))+$")


def normalize_text(s: str) -> str:
    """Bỏ ký tự markdown, bỏ dấu, đổi đ thành d, chữ thường, gộp khoảng trắng."""
    s = unicodedata.normalize("NFD", _MD_NOISE_RE.sub(" ", s or ""))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").replace("đ", "d").replace("Đ", "D")
    return " ".join(s.lower().split())


def shingles(text: str, k: int = SHINGLE_K) -> set[str]:
    w = text.split()
    return {" ".join(w[i:i + k]) for i in range(len(w) - k + 1)}


def doc_text(blocks: list) -> str:
    """Chữ MinerU của mọi block (trường 'text'), đúng như lúc đo."""
    return "\n".join(b.get("text") or "" for b in blocks)


def name_key(image_path: str) -> tuple[str, str]:
    """(thư mục môn, tên file đã bỏ phần mở rộng và hậu tố '(n)')."""
    parts = image_path.split("/")
    subject = parts[-2] if len(parts) > 1 else ""
    stem = posixpath.splitext(parts[-1])[0]
    return subject, _COPY_SUFFIX_RE.sub("", stem).strip()


def containment(a: set, b: set) -> float:
    return len(a & b) / min(len(a), len(b)) if a and b else 0.0


def group_docs(texts: dict[str, str]) -> list[list[str]]:
    """texts: image_path → chữ của đề. Trả về các nhóm image_path.

    Trong mỗi nhóm, đề xếp theo tên. Các nhóm xếp theo đề đầu tiên, nên lần chạy nào cũng ra cùng thứ tự.
    """
    paths = sorted(texts)
    sets = [shingles(normalize_text(texts[p])) for p in paths]
    df = collections.Counter(g for s in sets for g in s)
    sets = [{g for g in s if df[g] <= BOILERPLATE_MAX_DOCS} for s in sets]
    parent = list(range(len(paths)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        parent[find(a)] = find(b)

    first_by_name = {}
    for i, p in enumerate(paths):
        union(i, first_by_name.setdefault(name_key(p), i))
    for i in range(len(paths)):
        for j in range(i + 1, len(paths)):
            if containment(sets[i], sets[j]) >= CONTAINMENT_MIN:
                union(i, j)
    groups = collections.defaultdict(list)
    for i, p in enumerate(paths):
        groups[find(i)].append(p)
    return sorted(groups.values())


def pick_duplicates(docs) -> dict[str, str]:
    """docs: các bộ (image_path, sha256 của origin.pdf, số quyết định duyệt).

    Đề trùng từng byte chỉ giữ một bản: bản có nhiều quyết định duyệt hơn, hòa thì lấy image_path nhỏ
    hơn. Trả về {bản bỏ: bản giữ}.
    """
    by_digest = collections.defaultdict(list)
    for path, digest, n_reviews in docs:
        by_digest[digest].append((-n_reviews, path))
    dropped = {}
    for copies in by_digest.values():
        copies.sort()
        for _, path in copies[1:]:
            dropped[path] = copies[0][1]
    return dropped


def group_subject(paths) -> str:
    """Môn của nhóm: thư mục môn gặp nhiều nhất. Bỏ qua 'seed', vì đề nạp sẵn không mang tên môn."""
    counts = collections.Counter(name_key(p)[0] for p in paths)
    real = {s: n for s, n in counts.items() if s != SEED_SUBJECT} or counts
    return min(real, key=lambda s: (-real[s], s))
