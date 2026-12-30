# -*- coding: utf-8 -*-
"""Sinh danh mục môn (file KCT gộp + migration) cho từng đơn vị nạp từ khung CTĐT bản web.

python -I curriculum/catalog/gen_catalog.py check <đơn vị|all> [--draft]
python -I curriculum/catalog/gen_catalog.py merge <đơn vị> [--draft --out DIR]
python -I curriculum/catalog/gen_catalog.py sql <đơn vị> [--draft --out DIR]
python -I curriculum/catalog/gen_catalog.py verify <đơn vị|all> --snapshot FILE [--draft --out DIR]

Đầu vào: curriculum/hus_web/<khoa>/<ngành>/03_khung_chuong_trinh.md (không sửa), baseline.json (bản chụp DB
dựng từ main), decisions.py (quyết định chung), <đơn vị>/config.py (quyết định riêng + khóa số liệu).
Luật, khuôn config và quy trình: README.md cùng thư mục. Chỉ dùng stdlib, chạy được trên Python 3.9; chạy hai
lần ra file giống nhau từng byte. Bước tự kiểm nào không đạt thì dừng với mã thoát 1, không đoán.
"""
import argparse
import importlib.util
import json
import re
import sys
import unicodedata
from collections import Counter, OrderedDict, defaultdict
from pathlib import Path

CATALOG_DIR = Path(__file__).resolve().parent
ROOT = CATALOG_DIR.parents[1]
HUS_DIR = ROOT / "curriculum" / "hus_web"
MIGRATIONS_DIR = ROOT / "src" / "backend" / "migrations"
BASELINE_FILE = CATALOG_DIR / "baseline.json"
KHUNG_FILE = "03_khung_chuong_trinh.md"
CODE_RE = re.compile(r"^[A-Z]{2,4}\d{3,4}[A-Z]?$")

STATUS_EXISTING = "có sẵn"
STATUS_OWN = "mới"
STATUS_SHARED = "nhiều đơn vị"
STATUS_CHUNG = "khối chung"
STATUS_BY_KIND = {"existing": STATUS_EXISTING, "own": STATUS_OWN, "shared": STATUS_SHARED, "chung": STATUS_CHUNG}
GROUP_NEW = "mới"
GROUP_EXISTING = "có sẵn"
GROUP_CROSS = "liên khoa"
COURSE_HEADER = ["Mã lớp", "Tên môn", "Số TC", "Ngành", "Khoa phụ trách", "Trạng thái"]
GROUP_HEADER = ["Nhóm", "Tên môn", "Loại", "Mã trong tab khoa", "Mã khác cùng nhóm"]

# Số liệu của một đơn vị; config khóa từng số bằng EXPECTED_<KHÓA>.
COUNT_KEYS = (
    "MAJORS", "ROWS", "CODES", "FILE_DUPLICATES", "EXISTING", "NEW_OWN", "SHARED", "NEW_CHUNG", "LINKS",
    "SAME_NAME_SETS", "NEW_GROUPS", "SUFFIXED", "CROSS_JOINS", "MOVES", "UNJOINED",
)
COUNT_LABELS = OrderedDict([
    ("MAJORS", "ngành"), ("ROWS", "dòng học phần"), ("CODES", "mã khác nhau"),
    ("FILE_DUPLICATES", "lặp trong cùng file (đã gộp)"), ("EXISTING", "mã có sẵn"),
    ("NEW_OWN", "mã mới của khoa"), ("SHARED", "mã mới nhiều đơn vị"), ("NEW_CHUNG", "mã khối chung mới"),
    ("LINKS", "cặp (môn, ngành)"), ("SAME_NAME_SETS", "tập cùng tên"), ("NEW_GROUPS", "nhóm mới"),
    ("SUFFIXED", "tên mang hậu tố"), ("CROSS_JOINS", "mã mới nối liên khoa"),
    ("MOVES", "mã có sẵn đổi nhóm"), ("UNJOINED", "ứng viên chưa nối"),
])
OVERRIDE_TYPES = {"SPELLING_FIXES": list, "NAME_OVERRIDES": dict, "CREDIT_OVERRIDES": dict,
                  "GROUP_OVERRIDES": dict}


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check_kct = load_module("hus_web_check_kct", HUS_DIR / "check_kct.py")


class CatalogError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise CatalogError(message)


# ---------------------------------------------------------------- tên môn

def compile_rules(rules):
    return [(pattern, re.compile(pattern), replacement) for pattern, replacement in rules]


def apply_rules(name, rules, hits=None):
    for pattern, regex, replacement in rules:
        fixed = regex.sub(replacement, name)
        if hits is not None and fixed != name:
            hits[pattern] += 1
        name = fixed
    return name


def compare_key(name):
    """Khóa so trùng tên (như gen_kct_hoa_v2.py): NFC, không phân biệt hoa thường, gộp khoảng trắng và khoảng
    trắng quanh gạch nối."""
    key = unicodedata.normalize("NFC", name).casefold()
    key = re.sub(r"\s*([-–])\s*", r"\1", key)
    return re.sub(r"\s+", " ", key).strip()


def ascii_slug(name):
    text = unicodedata.normalize("NFD", name.replace("đ", "d").replace("Đ", "D"))
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def norm_q(text):
    """Bản sao app/query_parse.py:norm_q (bỏ dấu, đ->d, viết thường, y->i, gộp khoảng trắng)."""
    text = unicodedata.normalize("NFD", text or "")
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    text = text.replace("đ", "d").replace("Đ", "D")
    return " ".join(text.lower().replace("y", "i").split())


def name_tokens(name):
    """Dãy token parser dùng để khớp tên môn (query_parse._tokens(norm_q(name)))."""
    return tuple(re.findall(r"[a-z0-9]+", norm_q(name)))


def most_common_first_seen(values):
    """Giá trị xuất hiện nhiều nhất; hòa thì lấy giá trị gặp trước."""
    counts = Counter(values)
    best = max(counts.values())
    return next(value for value in values if counts[value] == best)


def strip_label_suffix(name, labels):
    """Bỏ ngoặc cuối tên nếu nội dung chỉ gồm nhãn ngành ("(KHMT/KHDL)", "(Hóa học, Tài năng)")."""
    match = re.match(r"^(.*\S)\s*\(([^()]*)\)\s*$", name)
    if not match:
        return name
    parts = [part.strip() for part in re.split(r"[/,]", match.group(2))]
    if parts and all(part in labels for part in parts):
        return match.group(1)
    return name


def sql_str(value):
    return "'%s'" % value.replace("'", "''")


# ---------------------------------------------------------------- config đơn vị

def empty_config():
    return {"present": False, "origin": None, "expected": {}, "SPELLING_FIXES": [], "NAME_OVERRIDES": {},
            "CREDIT_OVERRIDES": {}, "GROUP_OVERRIDES": {}}


def config_from_names(names, origin):
    """Dựng config từ các tên viết hoa của module config.py. Tên lạ hoặc thiếu khóa EXPECTED_* -> lỗi."""
    config = empty_config()
    config["present"] = True
    config["origin"] = origin
    for key in sorted(names):
        value = names[key]
        if key.startswith("_") or not key.isupper():
            continue
        if key.startswith("EXPECTED_"):
            count = key[len("EXPECTED_"):]
            require(count in COUNT_KEYS, "%s: %s không phải khóa số liệu (có: %s)"
                    % (origin, key, ", ".join("EXPECTED_" + k for k in COUNT_KEYS)))
            require(isinstance(value, int) and not isinstance(value, bool), "%s: %s phải là số nguyên" % (origin, key))
            config["expected"][count] = value
        elif key in OVERRIDE_TYPES:
            require(isinstance(value, OVERRIDE_TYPES[key]), "%s: %s phải là %s"
                    % (origin, key, OVERRIDE_TYPES[key].__name__))
            config[key] = value
        else:
            raise CatalogError("%s: tên lạ %s" % (origin, key))
    missing = [key for key in COUNT_KEYS if key not in config["expected"]]
    require(not missing, "%s: thiếu %s" % (origin, ", ".join("EXPECTED_" + k for k in missing)))
    for pattern, replacement in config["SPELLING_FIXES"]:
        require(isinstance(pattern, str) and isinstance(replacement, str), "%s: SPELLING_FIXES sai khuôn" % origin)
    for code, name in config["NAME_OVERRIDES"].items():
        require(isinstance(name, str) and name.strip() == name and name, "%s: NAME_OVERRIDES[%s]" % (origin, code))
    for code, credits in config["CREDIT_OVERRIDES"].items():
        require(isinstance(credits, int) and credits > 0, "%s: CREDIT_OVERRIDES[%s]" % (origin, code))
    for name, slug in config["GROUP_OVERRIDES"].items():
        require(isinstance(slug, str) and re.match(r"^g-[a-z0-9-]+$", slug), "%s: GROUP_OVERRIDES[%s]" % (origin, name))
    return config


def other_config(unit_id):
    """Config của đơn vị KHÔNG phải đơn vị đang xét: hỏng thì dùng config rỗng (chỉ cần nhóm nó gán)."""
    try:
        return load_config(unit_id)
    except CatalogError:
        return empty_config()


def load_config(unit_id, catalog_dir=CATALOG_DIR):
    path = Path(catalog_dir) / unit_id / "config.py"
    if not path.is_file():
        return empty_config()
    module = load_module("catalog_config_" + unit_id.replace("-", "_"), path)
    return config_from_names(vars(module), str(path.relative_to(ROOT)) if ROOT in path.parents else str(path))


# ---------------------------------------------------------------- baseline

def load_baseline(path, dec):
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    require(data.get("source_sha") == dec.BASELINE_SOURCE_SHA,
            "baseline.json chụp từ %s, decisions ghi %s" % (data.get("source_sha"), dec.BASELINE_SOURCE_SHA))
    require(data.get("fingerprint") == dec.BASELINE_FINGERPRINT,
            "baseline.json fingerprint %s, cần %s" % (data.get("fingerprint"), dec.BASELINE_FINGERPRINT))
    require(len(data["courses"]) == dec.BASELINE_COURSE_COUNT,
            "baseline.json có %d môn, cần %d" % (len(data["courses"]), dec.BASELINE_COURSE_COUNT))
    return data


class Baseline:
    def __init__(self, data):
        self.data = data
        self.courses = OrderedDict((row["code"], row) for row in sorted(data["courses"], key=lambda r: r["code"]))
        self.by_id = {row["id"]: row for row in data["courses"]}
        require(len(self.courses) == len(data["courses"]) == len(self.by_id), "baseline: trùng mã hoặc id")
        self.majors = {row["id"]: row for row in data["majors"]}
        self.faculties = {row["id"]: row for row in data["faculties"]}
        self.links = defaultdict(set)
        for row in data["course_majors"]:
            self.links[row["course_id"]].add(row["major"])
        self.groups = defaultdict(set)
        for row in data["courses"]:
            if row["sync_group"]:
                self.groups[row["sync_group"]].add(row["code"])

    def major_faculty(self, major):
        return self.majors[major]["faculty_id"]

    def faculties_of(self, code):
        row = self.courses[code]
        return {row["faculty_id"]} | {self.major_faculty(m) for m in self.links[row["id"]]}


# ---------------------------------------------------------------- dữ liệu chung mọi đơn vị

class World:
    """Baseline + nguồn đã đọc + những gì phải giống nhau ở mọi đơn vị (mã nhiều đơn vị, mã khối chung)."""

    def __init__(self, dec, baseline_data, hus_dir=HUS_DIR):
        self.dec = dec
        self.hus_dir = Path(hus_dir)
        self.units = sorted(dec.UNITS, key=lambda unit: unit["migration"])
        self.unit_by_id = OrderedDict((unit["id"], unit) for unit in self.units)
        self.base = Baseline(baseline_data)
        self.rules = compile_rules(dec.SPELLING_FIXES)
        self.labels = set(dec.KNOWN_SUFFIX_LABELS)
        self.validate_decisions()
        self.read_sources()
        self.classify_new_codes()
        self.build_base_index()
        self.assign_chung_groups()

    # -- decisions
    def validate_decisions(self):
        dec, base = self.dec, self.base
        ids = [u["id"] for u in self.units]
        require(len(set(ids)) == len(ids), "UNITS: trùng id đơn vị")
        require(len({u["migration"] for u in self.units}) == len(ids), "UNITS: trùng số migration")
        require(len({u["prefix"] for u in self.units}) == len(ids), "UNITS: trùng tiền tố nhóm")
        dirs = [d for u in self.units for d, _m in u["majors"]]
        require(len(set(dirs)) == len(dirs), "UNITS: trùng thư mục ngành")
        majors = [m for u in self.units for _d, m in u["majors"]]
        require(len(set(majors)) == len(majors), "UNITS: một ngành ở hai đơn vị")
        for unit in self.units:
            require(unit["kind"] in ("faculty", "extras"), "%s: kind %r" % (unit["id"], unit["kind"]))
            require(unit["faculty"] in base.faculties,
                    "%s: khoa %s không có trong baseline" % (unit["id"], unit["faculty"]))
            require(unit["prefix"].startswith("g-") and unit["prefix"].endswith("-"), "%s: tiền tố nhóm" % unit["id"])
            orders = []
            for _dir, major in unit["majors"]:
                if unit["kind"] == "faculty":
                    require(major in dec.NEW_MAJORS, "%s: ngành %s không có trong NEW_MAJORS" % (unit["id"], major))
                    require(major not in base.majors, "%s: ngành mới %s đã có trong baseline" % (unit["id"], major))
                    orders.append(dec.NEW_MAJORS[major][2])
                else:
                    require(major in base.majors and base.major_faculty(major) == unit["faculty"],
                            "%s: ngành %s không phải ngành có sẵn của khoa" % (unit["id"], major))
                    require(major in dec.EXISTING_MAJOR_LABELS, "%s: ngành %s thiếu nhãn hậu tố" % (unit["id"], major))
                    orders.append(base.majors[major]["sort_order"])
            require(orders == sorted(orders), "%s: thứ tự ngành khác sort_order" % unit["id"])
        unused = set(dec.NEW_MAJORS) - set(majors)
        require(not unused, "NEW_MAJORS không thuộc đơn vị nào: %s" % sorted(unused))
        orders = [order for _n, _l, order in dec.NEW_MAJORS.values()]
        used_orders = {row["sort_order"] for row in base.majors.values()}
        require(len(set(orders)) == len(orders) and not set(orders) & used_orders, "NEW_MAJORS: trùng sort_order")
        for major, label in dec.EXISTING_MAJOR_LABELS.items():
            require(major in base.majors, "EXISTING_MAJOR_LABELS: %s không có trong baseline" % major)
        missing = {self.label(m) for u in self.units for _d, m in u["majors"]} - self.labels
        missing |= set(dec.EXISTING_MAJOR_LABELS.values()) - self.labels
        require(not missing, "KNOWN_SUFFIX_LABELS thiếu %s" % sorted(missing))
        seen = set()
        for row in base.courses.values():
            match = re.search(r"\(([^()]*)\)\s*$", row["name"])
            if match:
                seen |= {part.strip() for part in re.split(r"[/,]", match.group(1))}
        stale = sorted(set(getattr(dec, "BASELINE_ONLY_LABELS", ())) - seen)
        require(not stale, "BASELINE_ONLY_LABELS không gặp trong tên môn nào của baseline: %s" % stale)
        for slug in dec.BASE_GROUPS:
            require(slug in base.groups, "BASE_GROUPS: %s không có trong baseline" % slug)

    def label(self, major):
        if major in self.dec.NEW_MAJORS:
            return self.dec.NEW_MAJORS[major][1]
        return self.dec.EXISTING_MAJOR_LABELS[major]

    def major_name(self, major):
        if major in self.dec.NEW_MAJORS:
            return self.dec.NEW_MAJORS[major][0]
        return self.base.majors[major]["name"]

    def bare_existing(self, name):
        return strip_label_suffix(apply_rules(name, self.rules), self.labels)

    # -- nguồn
    def read_sources(self):
        dec = self.dec
        self.occ = OrderedDict()
        self.fix_hits = Counter()
        self.fix_prereq_hits = Counter()
        self.spelling_hits = Counter()
        self.spelling_hits_by_unit = defaultdict(Counter)
        seq = 0
        for unit in self.units:
            rows = []
            for major_dir, major in unit["majors"]:
                path = self.hus_dir / unit["faculty"] / major_dir / KHUNG_FILE
                require(path.is_file(), "%s: không có file khung" % path)
                doc = check_kct.parse_document(str(path))
                require(not doc["errors"], "%s: %s" % (path, "; ".join(doc["errors"])))
                where = "%s/%s" % (unit["faculty"], major_dir)
                section = None
                for row in doc["rows"]:
                    if row["kind"] == "section":
                        section = check_kct.strip_unsure(row["stt"])
                    for printed in check_kct.split_prereqs(check_kct.strip_unsure(row["prereq"])):
                        if (major_dir, printed) in dec.CODE_FIXES:
                            self.fix_prereq_hits[(major_dir, printed)] += 1
                    if row["kind"] != "course":
                        continue
                    require(section is not None, "%s dòng %d: học phần trước dòng khối" % (where, row["line"]))
                    printed = check_kct.strip_unsure(row["code"])
                    code = dec.CODE_FIXES.get((major_dir, printed), printed)
                    if code != printed:
                        self.fix_hits[(major_dir, printed)] += 1
                    require(CODE_RE.match(code), "%s dòng %d: mã %r" % (where, row["line"], code))
                    require(code not in check_kct.KNOWN_SOURCE_ERRORS,
                            "%s dòng %d: mã in sai %s chưa có trong CODE_FIXES" % (where, row["line"], code))
                    credits = check_kct.parse_credits(row["credits"])
                    require(isinstance(credits, int) and credits > 0,
                            "%s dòng %d: số TC %r" % (where, row["line"], row["credits"]))
                    raw = check_kct.strip_unsure(row["name_vi"])
                    require(raw and "|" not in raw, "%s dòng %d: tên môn %r" % (where, row["line"], raw))
                    hits = Counter()
                    name = apply_rules(raw, self.rules, hits)
                    self.spelling_hits.update(hits)
                    self.spelling_hits_by_unit[unit["id"]].update(hits)
                    rows.append({"unit": unit["id"], "major": major, "major_dir": major_dir, "section": section,
                                 "code": code, "printed_code": printed, "raw_name": raw, "name": name,
                                 "credits": credits, "where": where, "line": row["line"], "seq": seq})
                    seq += 1
            self.occ[unit["id"]] = rows
        stale = [pattern for pattern, _r in dec.SPELLING_FIXES if not self.spelling_hits[pattern]]
        require(not stale, "luật chính tả không đổi tên nguồn nào, bỏ khỏi decisions.SPELLING_FIXES: %s" % stale)
        stale = sorted(key for key in dec.CODE_FIXES if not self.fix_hits[key] and not self.fix_prereq_hits[key])
        require(not stale, "CODE_FIXES không trúng chỗ nào: %s" % stale)

    # -- mã mới dùng chung
    def classify_new_codes(self):
        dec = self.dec
        self.usage = OrderedDict()
        occ_by_code = defaultdict(list)
        for unit_id, rows in self.occ.items():
            for row in rows:
                users = self.usage.setdefault(row["code"], [])
                if unit_id not in users:
                    users.append(unit_id)
                occ_by_code[row["code"]].append(row)
        self.occ_by_code = occ_by_code
        self.new_kind = {}
        self.owner = {}
        self.global_name = {}
        self.global_credits = {}
        self.global_credit_mismatch = {}
        for code, users in self.usage.items():
            if code in self.base.courses:
                continue
            rows = occ_by_code[code]
            if any(row["section"] in dec.COMMON_SECTIONS for row in rows):
                kind = "chung"
            elif len(users) >= 2:
                kind = "shared"
            else:
                kind = "own"
            self.new_kind[code] = kind
            if kind == "own":
                continue
            self.owner[code] = users[0]
            self.global_name[code] = most_common_first_seen([row["name"] for row in rows])
            credits = [row["credits"] for row in rows]
            self.global_credits[code] = most_common_first_seen(credits)
            if len(set(credits)) > 1:
                self.global_credit_mismatch[code] = Counter(credits)
        # Tên của mã mới theo từng đơn vị (chỉ luật chính tả chung): dùng để dò ứng viên chưa nối.
        self.unit_code_names = {}
        for unit_id, rows in self.occ.items():
            names = defaultdict(list)
            for row in rows:
                if row["code"] not in self.base.courses:
                    names[row["code"]].append(row["name"])
            self.unit_code_names[unit_id] = {
                code: self.global_name.get(code) or most_common_first_seen(values) for code, values in names.items()
            }
        self.new_ids = {code.lower() for code in self.new_kind}
        taken = self.new_ids & set(self.base.by_id)
        require(not taken, "id môn mới đã có trong baseline: %s" % sorted(taken))

    def code_faculty(self, code):
        if code in self.base.courses:
            return self.base.courses[code]["faculty_id"]
        kind = self.new_kind[code]
        if kind == "chung":
            return self.dec.COMMON_FACULTY
        if kind == "shared":
            return self.unit_by_id[self.owner[code]]["faculty"]
        return self.unit_by_id[self.usage[code][0]]["faculty"]

    def shared_owners(self):
        return {code: self.owner[code] for code, kind in self.new_kind.items() if kind == "shared"}

    def new_chung_codes(self):
        return sorted(code for code, kind in self.new_kind.items() if kind == "chung")

    # -- nhóm nền
    def build_base_index(self):
        self.base_keys = {}
        self.base_tokens = {}
        for slug in self.dec.BASE_GROUPS:
            for code in sorted(self.base.groups[slug]):
                name = self.base.courses[code]["name"]
                key = compare_key(self.bare_existing(name))
                require(self.base_keys.get(key, slug) == slug,
                        "tên trần %r thuộc hai nhóm nền %s, %s" % (key, self.base_keys.get(key), slug))
                self.base_keys[key] = slug
                tokens = name_tokens(name)
                require(self.base_tokens.get(tokens, slug) == slug,
                        "token %r thuộc hai nhóm nền %s, %s" % (tokens, self.base_tokens.get(tokens), slug))
                self.base_tokens[tokens] = slug

    # -- nhóm của mã khối chung mới (giống nhau ở mọi tab)
    def assign_chung_groups(self):
        members = defaultdict(list)
        for code, row in self.base.courses.items():
            if row["faculty_id"] == self.dec.COMMON_FACULTY:
                members[compare_key(self.bare_existing(row["name"]))].append((code, row["sync_group"]))
        for code in self.new_chung_codes():
            members[compare_key(self.global_name[code])].append((code, None))
        self.chung_group = {}
        for code in self.new_chung_codes():
            key = compare_key(self.global_name[code])
            groups = {group for _c, group in members[key] if group}
            if key in self.base_keys:
                groups.add(self.base_keys[key])
            require(len(groups) <= 1, "mã khối chung %s: tập cùng tên thuộc nhiều nhóm %s" % (code, sorted(groups)))
            if groups:
                self.chung_group[code] = groups.pop()
            else:
                others = sorted(c for c, _g in members[key] if c != code)
                require(not others, "mã khối chung %s trùng tên môn chung %s mà chưa có nhóm: cần quyết định"
                        % (code, others))
                self.chung_group[code] = None


# ---------------------------------------------------------------- phân tích một đơn vị

class UnitResult:
    def __init__(self, world, unit, config):
        self.world = world
        self.unit = unit
        self.config = config
        self.codes = OrderedDict()
        self.pending = []
        self.notes = defaultdict(list)
        self.counts = OrderedDict()
        self.lock_errors = []


def analyze_unit(world, unit_id, config=None, draft=False):
    """Toàn bộ quyết định của một đơn vị. Lỗi cứng -> CatalogError; việc cần người quyết -> res.pending."""
    config = config or empty_config()
    dec, base = world.dec, world.base
    unit = world.unit_by_id[unit_id]
    faculty = unit["faculty"]
    res = UnitResult(world, unit, config)
    unit_majors = [major for _d, major in unit["majors"]]
    rank = {major: index for index, major in enumerate(unit_majors)}
    unit_rules = compile_rules(config["SPELLING_FIXES"])
    unit_hits = Counter()
    extras = unit["kind"] == "extras"

    # 1) Gom theo mã.
    seen = set()
    file_duplicates = 0
    for row in world.occ[unit_id]:
        if (row["major"], row["code"]) in seen:
            file_duplicates += 1
            res.notes["file_duplicates"].append("%s %s (%s)" % (row["code"], row["name"], row["major"]))
        seen.add((row["major"], row["code"]))
        info = res.codes.setdefault(row["code"], {"code": row["code"], "occ": [], "majors": [], "common": False,
                                                  "first_seen": row["seq"]})
        info["occ"].append(row)
        if row["section"] in dec.COMMON_SECTIONS:
            info["common"] = True
        elif row["major"] not in info["majors"]:
            info["majors"].append(row["major"])
    for info in res.codes.values():
        info["majors"].sort(key=rank.get)
        sections = {row["section"] for row in info["occ"]}
        if sections & set(dec.COMMON_SECTIONS) and sections - set(dec.COMMON_SECTIONS):
            res.notes["mixed_sections"].append("%s: khối %s" % (info["code"], ", ".join(sorted(sections))))

    # 2) Loại, tên, số TC, khoa.
    for code, info in res.codes.items():
        credits = [row["credits"] for row in info["occ"]]
        if code in base.courses:
            row = base.courses[code]
            info.update(kind="existing", id=row["id"], name=row["name"], credits=row["credits"],
                        faculty=row["faculty_id"], group=row["sync_group"])
            if set(credits) != {row["credits"]}:
                res.notes["credits_vs_db"].append("%s %s: DB %d, khung %s" % (
                    code, row["name"], row["credits"], ", ".join(str(c) for c in sorted(set(credits)))))
            if info["common"] and not extras and row["faculty_id"] != dec.COMMON_FACULTY:
                raise CatalogError("%s (khoa %s) nằm ở khối I/II: gắn ngành chung sẽ phá bất biến 'môn ngành chung "
                                   "thuộc khoa chung', cần quyết định" % (code, row["faculty_id"]))
            continue
        kind = world.new_kind[code]
        info.update(kind=kind, id=code.lower(), group=None, faculty=world.code_faculty(code))
        if kind == "own":
            names = [apply_rules(row["name"], unit_rules, unit_hits) for row in info["occ"]]
            info["names"] = names
            info["name"] = most_common_first_seen(names)
            info["credits"] = config["CREDIT_OVERRIDES"].get(code, most_common_first_seen(credits))
            if len(set(credits)) > 1:
                res.notes["credit_mismatch"].append("%s %s: %s -> %d" % (
                    code, info["name"], dict(sorted(Counter(credits).items())), info["credits"]))
        else:
            info["names"] = [world.global_name[code]]
            info["name"] = world.global_name[code]
            info["credits"] = world.global_credits[code]
            if code in world.global_credit_mismatch:
                res.notes["credit_mismatch"].append("%s %s (mọi đơn vị): %s -> %d" % (
                    code, info["name"], dict(sorted(world.global_credit_mismatch[code].items())), info["credits"]))
        info["canonical"] = info["name"]
    stale = [pattern for pattern, _r in config["SPELLING_FIXES"] if not unit_hits[pattern]]
    require(not stale, "%s: SPELLING_FIXES riêng không đổi tên mã nào của khoa: %s" % (unit_id, stale))
    res.unit_spelling_hits = unit_hits
    own_codes = {code for code, info in res.codes.items() if info["kind"] == "own"}
    for table in ("NAME_OVERRIDES", "CREDIT_OVERRIDES"):
        stray = sorted(set(config[table]) - own_codes)
        require(not stray, "%s: %s chỉ dùng cho mã mới của khoa, không áp được cho %s" % (unit_id, table, stray))

    # 3) Ngành gắn cho từng mã (đơn vị bổ sung không động vào mã có sẵn).
    for info in res.codes.values():
        info["loaded"] = not (extras and info["kind"] == "existing")
        info["links"] = ([dec.COMMON_MAJOR] if info["common"] else []) + info["majors"] if info["loaded"] else []
    if extras:
        res.notes["extras_skipped"] = sorted(
            code for code, info in res.codes.items()
            if info["kind"] == "existing" and faculty not in base.faculties_of(code)
            and info["faculty"] != dec.COMMON_FACULTY)

    # 4) Tab của khoa = đúng thứ giao diện hiện (luật 5).
    faculty_majors = set(unit_majors) | {m for m, row in base.majors.items() if row["faculty_id"] == faculty}
    tab = OrderedDict()

    def member(code, name, bare, group, kind, touched, in_baseline_tab, info=None, target=None):
        # group = nhóm hiện có trong DB trước migration này; target = nhóm đã định sẵn (mã khối chung mới).
        target = group if target is None else target
        return {"code": code, "display": name, "bare": bare, "key": compare_key(bare), "group": group,
                "target": target, "kind": kind, "own": kind == "own", "new": kind != "existing",
                "touched": touched, "baseline_tab": in_baseline_tab, "faculty": world.code_faculty(code),
                "info": info, "final_group": target}

    for code, row in base.courses.items():
        if faculty in base.faculties_of(code) or row["faculty_id"] == dec.COMMON_FACULTY:
            tab[code] = member(code, row["name"], world.bare_existing(row["name"]), row["sync_group"],
                               "existing", False, True, res.codes.get(code))
    for code in world.new_chung_codes():
        info = res.codes.get(code)
        tab[code] = member(code, world.global_name[code], world.global_name[code], None, "chung",
                           info is not None, False, info, target=world.chung_group[code])
    for code, info in res.codes.items():
        if not info["loaded"] or code in tab:
            continue
        if info["faculty"] in (faculty, dec.COMMON_FACULTY) or set(info["majors"]) & faculty_majors:
            bare = world.bare_existing(info["name"]) if info["kind"] == "existing" else info["name"]
            tab[code] = member(code, info["name"], bare, info["group"], info["kind"], True, False, info)
    res.tab = tab

    # 5) Tập cùng tên (luật 6, 7, 8).
    group_overrides = {compare_key(name): slug for name, slug in config["GROUP_OVERRIDES"].items()}
    used_overrides = set()
    sets = defaultdict(list)
    for item in tab.values():
        sets[item["key"]].append(item)
    res.sets = []
    res.groups = []
    res.moves = []
    res.cross_joins = []
    res.suffixed = []
    for key in sorted(sets):
        members = sorted(sets[key], key=lambda m: m["code"])
        if not any(m["touched"] for m in members):
            continue
        has_new = any(m["new"] and m["touched"] for m in members)
        base_slug = world.base_keys.get(key) if has_new else None
        groups = {m["target"] for m in members if m["target"]}
        if base_slug:
            groups.add(base_slug)
        require(len(groups) <= 1, "%s: tập cùng tên %r (%s) thuộc nhiều nhóm có sẵn %s" % (
            unit_id, members[0]["bare"], ", ".join(m["code"] for m in members), sorted(groups)))
        own = [m for m in members if m["own"]]
        if own:
            group_name = most_common_first_seen([n for m in own for n in m["info"]["names"]])
        else:
            group_name = most_common_first_seen([m["bare"] for m in members])
        override = group_overrides.get(key)
        if override:
            used_overrides.add(key)
        slug, kind = None, None
        if groups:
            slug = groups.pop()
            require(override in (None, slug), "%s: GROUP_OVERRIDES %r -> %s nhưng tập đã thuộc nhóm %s" % (
                unit_id, group_name, override, slug))
            # Liên khoa = nhóm có sẵn có thành viên thuộc khoa khác (kể cả khoa chung).
            others = {base.courses[c]["faculty_id"] for c in base.groups.get(slug, ())}
            kind = GROUP_CROSS if others - {faculty} else GROUP_EXISTING
        elif len(members) >= 2:
            slug = override or unit["prefix"] + ascii_slug(group_name)
            kind = GROUP_NEW
            require(slug.startswith(unit["prefix"]),
                    "%s: nhóm mới %s phải bắt đầu bằng %s" % (unit_id, slug, unit["prefix"]))
            require(slug not in base.groups, "%s: slug %s trùng nhóm có sẵn khác thành viên (%s): cần GROUP_OVERRIDES"
                    % (unit_id, slug, ", ".join(sorted(base.groups.get(slug, ())))))
            require(slug not in base.by_id and slug not in world.new_ids, "%s: slug %s trùng id môn" % (unit_id, slug))
        else:
            require(override is None, "%s: GROUP_OVERRIDES %r cho tập chỉ một mã" % (unit_id, group_name))
        # Tên hiển thị: chỉ mã mới của khoa được mang hậu tố (luật 4, 6).
        if len(members) >= 2 and own:
            fixed_bare = any(compare_key(apply_rules(m["display"], world.rules)) == key
                             for m in members if not m["own"])
            reach = {m["code"]: len(m["info"]["majors"]) for m in own}
            top = max(reach.values())
            winners = [code for code, count in reach.items() if count == top]
            for m in own:
                if not fixed_bare and len(winners) == 1 and m["code"] == winners[0]:
                    m["display"] = group_name
                else:
                    labels = ", ".join(world.label(major) for major in m["info"]["majors"])
                    m["display"] = "%s (%s)" % (group_name, labels)
                    res.suffixed.append(m["code"])
                m["info"]["name"] = m["display"]
        record = {"key": key, "name": group_name, "members": members, "slug": slug, "kind": kind}
        if len(members) >= 2:
            res.sets.append(record)
        if slug:
            changes = [m for m in members if m["group"] != slug]
            for m in changes:
                require(m["group"] is None, "%s: %s sẽ rời nhóm %s" % (unit_id, m["code"], m["group"]))
                m["final_group"] = slug
                if m["info"] is not None:
                    m["info"]["group"] = slug
            if changes:
                res.groups.append({"slug": slug, "name": group_name, "kind": kind,
                                   "codes": [m["code"] for m in members],
                                   "others": sorted(base.groups.get(slug, set()) - {m["code"] for m in members})})
                res.moves += [m for m in changes if not m["new"]]
                if kind == GROUP_CROSS:
                    res.cross_joins += [(m["code"], slug) for m in changes if m["new"]]
    stale = sorted(set(group_overrides) - used_overrides)
    require(not stale, "%s: GROUP_OVERRIDES không khớp tập nào: %s" % (unit_id, stale))

    # 6) Đổi tên theo config.
    for code, name in sorted(config["NAME_OVERRIDES"].items()):
        info = res.codes[code]
        require(info["name"] != name, "%s: NAME_OVERRIDES[%s] trùng tên tự sinh %r" % (unit_id, code, name))
        info["name"] = name
        if code in tab:
            tab[code]["display"] = name
        res.notes["name_overrides"].append("%s: %s -> %s" % (code, info["canonical"], name))

    # 7) Tên hiển thị phải khác nhau trong tab (compare_key và norm_q của parser).
    res.preexisting_duplicates = []
    for label, key_of in (("compare_key", lambda m: compare_key(m["display"])),
                          ("norm_q", lambda m: norm_q(m["display"]))):
        by_name = defaultdict(list)
        for item in tab.values():
            by_name[key_of(item)].append(item)
        for name in sorted(by_name):
            items = by_name[name]
            if len(items) < 2:
                continue
            if (all(m["faculty"] == dec.COMMON_FACULTY for m in items)
                    and len({m["final_group"] for m in items}) == 1 and items[0]["final_group"]):
                continue
            codes = ", ".join(sorted(m["code"] for m in items))
            if all(m["baseline_tab"] and not m["touched"] for m in items):
                entry = "%s: %s" % (items[0]["display"], codes)
                if entry not in res.preexisting_duplicates:
                    res.preexisting_duplicates.append(entry)
                continue
            res.pending.append("tên hiển thị trùng trong tab (%s) %r: %s -> thêm NAME_OVERRIDES cho mã mới của khoa"
                               % (label, items[0]["display"], codes))

    # 8) Parser: mã mới trùng token với tên một môn nhóm nền thì phải vào đúng nhóm đó (guard 2).
    for item in tab.values():
        if not (item["new"] and item["touched"]):
            continue
        slug = world.base_tokens.get(name_tokens(item["display"]))
        if slug and item["final_group"] != slug:
            res.pending.append("%s %r trùng token với nhóm nền %s nhưng nằm ở %s: parser sẽ hòa"
                               % (item["code"], item["display"], slug, item["final_group"]))

    res.tab_sets = sets
    res.draft = draft

    # 9) Số liệu (UNJOINED và khóa config tính ở finalize, sau khi biết nhóm của mọi đơn vị).
    loaded = [info for info in res.codes.values() if info["loaded"]]
    counts = res.counts
    counts["MAJORS"] = len(unit_majors)
    counts["ROWS"] = len(world.occ[unit_id])
    counts["CODES"] = len(res.codes)
    counts["FILE_DUPLICATES"] = file_duplicates
    counts["EXISTING"] = sum(info["kind"] == "existing" for info in res.codes.values())
    counts["NEW_OWN"] = sum(info["kind"] == "own" for info in res.codes.values())
    counts["SHARED"] = sum(info["kind"] == "shared" for info in res.codes.values())
    counts["NEW_CHUNG"] = sum(info["kind"] == "chung" for info in res.codes.values())
    counts["LINKS"] = sum(len(info["links"]) for info in loaded)
    counts["SAME_NAME_SETS"] = len(res.sets)
    counts["NEW_GROUPS"] = sum(group["kind"] == GROUP_NEW for group in res.groups)
    counts["SUFFIXED"] = len(res.suffixed)
    counts["CROSS_JOINS"] = len(res.cross_joins)
    counts["MOVES"] = len(res.moves)
    if draft and res.pending:
        apply_draft_placeholders(res)
    return res


def group_assignments(results):
    """code -> nhóm mà một đơn vị nào đó gán (mọi đơn vị trong `results`)."""
    assigned = {}
    for res in results.values():
        for group in res.groups:
            for code in group["codes"] + group["others"]:
                assigned.setdefault(code, group["slug"])
    return assigned


def finalize(res, results):
    """Bước cần kết quả mọi đơn vị: ứng viên chưa nối (luật 8) + khóa số liệu của config."""
    world, base, unit_id = res.world, res.world.base, res.unit["id"]
    assigned = group_assignments(results)

    def final_group(code):
        if code in res.tab and res.tab[code]["final_group"]:
            return res.tab[code]["final_group"]
        if code in base.courses and base.courses[code]["sync_group"]:
            return base.courses[code]["sync_group"]
        return assigned.get(code) or world.chung_group.get(code)

    outside = defaultdict(list)
    for code, row in base.courses.items():
        if code not in res.tab:
            outside[compare_key(world.bare_existing(row["name"]))].append((code, row["faculty_id"]))
    for other in world.units:
        if other["id"] == unit_id:
            continue
        for code, name in world.unit_code_names[other["id"]].items():
            if code not in res.tab and code not in base.courses:
                outside[compare_key(name)].append((code, world.owner.get(code, other["id"])))
    res.unjoined = []
    for key in sorted(res.tab_sets):
        items = res.tab_sets[key]
        new_codes = sorted(m["code"] for m in items if m["new"] and m["touched"])
        if not new_codes:
            continue
        groups = {final_group(m["code"]) for m in items} - {None}
        found = sorted({(code, where) for code, where in outside.get(key, ())
                        if final_group(code) is None or final_group(code) not in groups})
        if found:
            own = [m for m in items if m["own"]]
            name = own[0]["info"]["canonical"] if own else items[0]["bare"]
            res.unjoined.append((name, new_codes, found))
    res.counts["UNJOINED"] = len(res.unjoined)
    res.lock_errors = []
    if res.config["present"] and not res.draft:
        for key in COUNT_KEYS:
            if res.config["expected"][key] != res.counts[key]:
                res.lock_errors.append("EXPECTED_%s = %d, tính được %d"
                                       % (key, res.config["expected"][key], res.counts[key]))


def collect_results(world, configs, focus=None, draft=False):
    """Phân tích các đơn vị rồi finalize. focus=None: mọi đơn vị theo config của chúng (lỗi thì dừng).
    focus=<đơn vị>: đơn vị đó theo config (hoặc nháp nếu draft); các đơn vị khác chạy nháp chỉ để biết nhóm chúng
    gán — đơn vị khác lỗi thì bỏ qua và ghi vào cảnh báo, không chặn đơn vị đang xét."""
    results, warnings = OrderedDict(), []
    for unit in world.units:
        unit_id = unit["id"]
        if focus is None or unit_id == focus:
            results[unit_id] = analyze_unit(world, unit_id, configs.get(unit_id), draft)
            continue
        for config in (configs.get(unit_id), empty_config()):
            try:
                results[unit_id] = analyze_unit(world, unit_id, config, True)
                break
            except CatalogError as error:
                problem = error
        else:
            warnings.append("không phân tích nháp được %s: %s" % (unit_id, problem))
    for unit_id in ([focus] if focus else list(results)):
        finalize(results[unit_id], results)
    return results, warnings


def apply_draft_placeholders(res):
    """Chỉ ở --draft: tên trùng chưa có NAME_OVERRIDES được gắn tạm mã môn để file nháp vẫn sinh được SQL."""
    res.draft_placeholders = []
    names = Counter(norm_q(m["display"]) for m in res.tab.values())
    for item in res.tab.values():
        if item["own"] and names[norm_q(item["display"])] > 1:
            item["display"] = "%s [%s]" % (item["display"], item["code"])
            item["info"]["name"] = item["display"]
            res.draft_placeholders.append(item["code"])


# ---------------------------------------------------------------- kiểm chéo mọi đơn vị

def cross_check(world, results):
    """Những gì phải đúng trên toàn đợt, không phụ thuộc thứ tự áp migration. Trả (errors, lines)."""
    dec, base = world.dec, world.base
    errors, lines = [], []
    lines.append("Nhãn hậu tố nhận ra trong ngoặc cuối tên môn có sẵn: %s" % ", ".join(sorted(world.labels)))
    kept = Counter()
    for row in base.courses.values():
        match = re.search(r"\(([^()]*)\)\s*$", row["name"])
        if match and world.bare_existing(row["name"]) == apply_rules(row["name"], world.rules):
            kept[match.group(1)] += 1
    lines.append("Ngoặc cuối tên môn có sẵn giữ nguyên (không phải nhãn ngành): %s"
                 % (", ".join("(%s) x%d" % item for item in sorted(kept.items())) or "không có"))
    owners = world.shared_owners()
    lines.append("Chủ mã nhiều đơn vị (tính được): " + ", ".join("%s -> %s" % item for item in sorted(owners.items())))
    if owners != dec.SHARED_OWNERS:
        errors.append("SHARED_OWNERS trong decisions khác kết quả tính: decisions %s, tính %s"
                      % (sorted(dec.SHARED_OWNERS.items()), sorted(owners.items())))
    chung = {code: (world.global_name[code], world.chung_group[code]) for code in world.new_chung_codes()}
    lines.append("Mã khối chung mới (tính được): " + ", ".join(
        "%s %s -> %s" % (code, name, group) for code, (name, group) in sorted(chung.items())))
    if chung != dec.CHUNG_CODES:
        errors.append("CHUNG_CODES trong decisions khác kết quả tính: %s" % sorted(chung.items()))
    # Dòng chèn của mã dùng ở nhiều đơn vị phải y hệt nhau.
    rows = defaultdict(dict)
    for unit_id, res in results.items():
        for code, info in res.codes.items():
            if info["kind"] in ("shared", "chung"):
                rows[code][unit_id] = (info["id"], info["name"], code, info["credits"], info["faculty"])
    bad = sorted(code for code, by_unit in rows.items() if len(set(by_unit.values())) > 1)
    lines.append("Dòng chèn của %d mã nhiều đơn vị/khối chung giống nhau ở mọi đơn vị: %s"
                 % (len(rows), "lệch " + ", ".join(bad) if bad else "OK"))
    if bad:
        errors.append("dòng chèn khác nhau giữa các đơn vị: %s" % bad)
    # Nhóm của từng mã: các đơn vị không được gán khác nhau; mã mới phải được mọi đơn vị chèn nó gán cùng nhóm.
    assigned = defaultdict(dict)
    for unit_id, res in results.items():
        for group in res.groups:
            for code in group["codes"] + group["others"]:
                assigned[code][unit_id] = group["slug"]
    conflicts = sorted(code for code, by_unit in assigned.items() if len(set(by_unit.values())) > 1)
    if conflicts:
        errors.append("mã bị các đơn vị gán vào nhóm khác nhau: %s" % ", ".join(
            "%s %s" % (code, sorted(assigned[code].items())) for code in conflicts))
    # INSERT không bao giờ xóa nhóm (ON CONFLICT DO NOTHING) và nhóm chỉ đi từ NULL lên, nên gán nhóm cho mã mới
    # là độc lập thứ tự nếu đơn vị gán cũng là đơn vị chèn mã đó. Đơn vị KHÔNG chèn mà vẫn gán (mã khối chung
    # của đơn vị khác hiện trong tab) chỉ an toàn khi mọi đơn vị chèn mã cũng gán đúng nhóm đó.
    for code, by_unit in sorted(assigned.items()):
        if code in base.courses:
            continue
        inserters = set(world.usage[code])
        if set(by_unit) - inserters and inserters - set(by_unit):
            errors.append("%s: %s gán nhóm %s nhưng đơn vị chèn mã này (%s) không gán -> kết quả phụ thuộc thứ tự"
                          % (code, sorted(by_unit), sorted(set(by_unit.values())), sorted(inserters - set(by_unit))))
    lines.append("Nhóm của từng mã không mâu thuẫn giữa các đơn vị: %s" % ("lệch" if conflicts else "OK"))
    created = defaultdict(set)
    for unit_id, res in results.items():
        for group in res.groups:
            if group["kind"] == GROUP_NEW:
                created[group["slug"]].add(unit_id)
    dup = sorted(slug for slug, units in created.items() if len(units) > 1)
    if dup:
        errors.append("nhóm mới do hai đơn vị cùng tạo: %s" % dup)
    # Nối liên khoa so với bảng kỳ vọng.
    joins = {}
    for res in results.values():
        joins.update(dict(res.cross_joins))
    lines.append("Nối liên khoa (tính được): " + ", ".join("%s -> %s" % item for item in sorted(joins.items())))
    if joins != dec.EXPECTED_CROSS_JOINS:
        errors.append("EXPECTED_CROSS_JOINS khác kết quả tính: thiếu %s, thừa %s" % (
            sorted(set(dec.EXPECTED_CROSS_JOINS.items()) - set(joins.items())),
            sorted(set(joins.items()) - set(dec.EXPECTED_CROSS_JOINS.items()))))
    # Parser trên danh mục sau khi nạp đủ: token tên môn nhóm nền chỉ được trỏ về đúng nhóm đó (guard 2).
    final = final_catalog(world, results)
    by_tokens = defaultdict(set)
    for code, row in final.items():
        by_tokens[name_tokens(row["name"])].add(row["sync_group"] or row["id"])
    ties = []
    for tokens, slug in sorted(world.base_tokens.items()):
        keys = by_tokens.get(tokens, set())
        if keys - {slug}:
            ties.append("%s: %s" % (" ".join(tokens), sorted(keys)))
    lines.append("Parser: tên nhóm nền chỉ trỏ về nhóm của nó: %s" % ("lệch" if ties else "OK"))
    if ties:
        errors.append("parser sẽ hòa trên tên nhóm nền: %s" % ties)
    tie_count = sum(1 for keys in by_tokens.values() if len(keys) > 1)
    lines.append("Tên hiển thị trùng token mà khác khóa nhóm trên toàn danh mục (parser hòa, ngoài nhóm nền): %d"
                 % tie_count)
    return errors, lines


def final_catalog(world, results):
    """courses sau khi áp mọi đơn vị (code -> dòng), tính từ kết quả phân tích."""
    final = OrderedDict((code, dict(row)) for code, row in world.base.courses.items())
    for res in results.values():
        for code, info in res.codes.items():
            if info["loaded"] and info["kind"] != "existing" and code not in final:
                final[code] = {"id": info["id"], "name": info["name"], "code": code, "credits": info["credits"],
                               "faculty_id": info["faculty"], "sync_group": None}
    for res in results.values():
        for group in res.groups:
            for code in group["codes"] + group["others"]:
                if code in final:
                    final[code]["sync_group"] = group["slug"]
    return final


# ---------------------------------------------------------------- file KCT gộp

def unit_tag(unit):
    return unit["id"].replace("-", "_")


def md_path(unit, out=None):
    name = "KCT_%s_v2.md" % unit_tag(unit)
    return Path(out) / name if out else CATALOG_DIR / unit["id"] / name


def sql_path(unit, out=None):
    name = migration_name(unit)
    return Path(out) / name if out else MIGRATIONS_DIR / name


def migration_name(unit):
    return "local_%03d_%s_courses.sql" % (unit["migration"], unit_tag(unit))


def course_rows(res):
    world, unit = res.world, res.unit
    rows = []
    for code, info in res.codes.items():
        if not info["loaded"]:
            continue
        rows.append({"code": code, "name": info["name"], "credits": info["credits"], "links": info["links"],
                     "faculty": "" if info["faculty"] == unit["faculty"] else info["faculty"],
                     "status": STATUS_BY_KIND[info["kind"]], "first_seen": info["first_seen"],
                     "common": world.dec.COMMON_MAJOR in info["links"]})
    return rows


def md_table(rows):
    lines = ["| %s |" % " | ".join(COURSE_HEADER),
             "|--------|---------|:-----:|-------|----------------|------------|"]
    lines += ["| %s | %s | %d | %s | %s | %s |" % (r["code"], r["name"], r["credits"], ", ".join(r["links"]),
                                                   r["faculty"], r["status"]) for r in rows]
    return lines


def render_md(res):
    world, unit, dec, base = res.world, res.unit, res.world.dec, res.world.base
    faculty = base.faculties[unit["faculty"]]
    majors = [major for _d, major in unit["majors"]]
    legend = " · ".join("`%s` = %s" % (major, world.major_name(major)) for major in majors)
    rows = course_rows(res)
    common = sorted((r for r in rows if r["common"]), key=lambda r: r["first_seen"])
    specific = sorted((r for r in rows if not r["common"]), key=lambda r: r["code"])
    kind_text = ("đơn vị bổ sung: chỉ thêm mã mới và ngành của chính các mã đó" if unit["kind"] == "extras"
                 else "nạp cả khoa: mã có sẵn được thêm ngành")
    lines = [
        "# Tổng hợp các môn học cần insert vào database",
        "# Khoa %s (`%s`), đơn vị `%s`, migration %03d — %s" % (faculty["name"], unit["faculty"], unit["id"],
                                                                 unit["migration"], kind_text),
        "# %d ngành: %s" % (len(majors), ", ".join(world.major_name(m) for m in majors)),
        "",
        "> **Chú thích cột Ngành:** %s · `%s` = khối kiến thức chung/theo lĩnh vực" % (legend, dec.COMMON_MAJOR),
        ">",
        "> **Khoa phụ trách** chỉ ghi khi khác `%s`. **Trạng thái:** `%s` = chèn mới vào khoa này; `%s` = đã có "
        "trong DB, giữ nguyên tên, khoa, id, số TC (chỉ thêm ngành và nhóm); `%s` = mã mới dùng ở nhiều đơn vị, "
        "khoa phụ trách là đơn vị số migration nhỏ nhất, mọi đơn vị chèn cùng một dòng; `%s` = mã mới ở khối "
        "I/II, khoa `%s`." % (unit["faculty"], STATUS_OWN, STATUS_EXISTING, STATUS_SHARED, STATUS_CHUNG,
                              dec.COMMON_FACULTY),
        ">",
        "> File này được sinh tự động bởi `curriculum/catalog/gen_catalog.py merge %s` từ các file "
        "`curriculum/hus_web/%s/<ngành>/%s`, `baseline.json`, `decisions.py` và `%s/config.py`; đừng sửa tay."
        % (unit["id"], unit["faculty"], KHUNG_FILE, unit["id"]),
    ]
    if getattr(res, "draft_placeholders", None):
        lines += [">", "> **BẢN NHÁP:** %d tên trùng chưa có NAME_OVERRIDES được gắn tạm mã môn trong ngoặc vuông: %s."
                  % (len(res.draft_placeholders), ", ".join(res.draft_placeholders))]
    lines += ["", "## I. Khối kiến thức chung & theo lĩnh vực", ""]
    lines += md_table(common)
    lines += ["", "## II. Môn theo ngành", ""]
    lines += md_table(specific)
    lines += [
        "",
        "## III. Nhóm dùng chung tài liệu",
        "",
        "Mỗi dòng là một `sync_group` mà migration này thêm thành viên. Cột Mã trong tab khoa: mọi mã cùng tên trần "
        "trong tab khoa (gồm mã có sẵn, mã khoa khác, mã khối chung). Cột cuối: thành viên có sẵn khác của nhóm, "
        "giữ nguyên tên và khoa.",
        "",
        "| %s |" % " | ".join(GROUP_HEADER),
        "|------|---------|------|-------------------|-------------------|",
    ]
    for group in sorted(res.groups, key=lambda g: g["slug"]):
        lines.append("| %s | %s | %s | %s | %s |" % (group["slug"], group["name"], group["kind"],
                                                     ", ".join(group["codes"]), ", ".join(group["others"])))
    lines += ["", "## Ghi chú", ""]
    lines += md_notes(res)
    return "\n".join(lines) + "\n"


def md_notes(res):
    world, unit, dec = res.world, res.unit, res.world.dec
    lines = [
        "- **Luật:** một mã = một môn, id = mã viết thường. Khối I/II chỉ gắn ngành `%s`. Tên môn có sẵn, mã nhiều "
        "đơn vị, mã khối chung không đổi và không mang hậu tố. Trong tab khoa (môn của khoa ∪ môn gắn ngành của khoa "
        "∪ mọi môn khoa `%s`), các mã cùng tên trần là một nhóm; mã mới của khoa dùng ở nhiều ngành nhất giữ tên "
        "trần, các mã còn lại mang hậu tố ngành (hòa, hoặc đã có môn cố định mang tên trần, thì mọi mã mới đều mang "
        "hậu tố). Chỉ nối liên khoa qua nhóm nền (decisions.BASE_GROUPS)." % (dec.COMMON_MAJOR, dec.COMMON_FACULTY),
    ]

    def bullet(title, items):
        if items:
            lines.append("- **%s** (%d):" % (title, len(items)))
            lines.extend("  - %s" % item for item in items)

    bullet("Tên mang hậu tố", ["%s: %s" % (code, res.codes[code]["name"]) for code in sorted(res.suffixed)])
    bullet("Đổi tên theo config (NAME_OVERRIDES)", res.notes["name_overrides"])
    bullet("Mã có sẵn đổi nhóm (NULL -> nhóm)", ["%s (id `%s`, khoa `%s`) %s -> `%s`" % (
        m["code"], world.base.courses[m["code"]]["id"], m["faculty"], m["display"], m["final_group"])
        for m in sorted(res.moves, key=lambda m: m["code"])])
    bullet("Mã mới nối liên khoa", ["%s -> `%s`" % item for item in sorted(res.cross_joins)])
    bullet("Ứng viên chưa nối (trùng tên trần với môn ngoài tab, cố ý không nối)", [
        "%s: %s ↔ %s" % (name, ", ".join(codes), ", ".join("%s (%s)" % item for item in found))
        for name, codes, found in res.unjoined])
    fixes = ["%s `%s` -> `%s`: %d dòng học phần, %d ô tiên quyết" % (
        key[0], key[1], code, world.fix_hits[key], world.fix_prereq_hits[key])
        for key, code in sorted(dec.CODE_FIXES.items()) if key[0] in {d for d, _m in unit["majors"]}]
    bullet("Sửa mã (decisions.CODE_FIXES; ô tiên quyết không nạp vào DB)", fixes)
    spelling = ["`%s` -> `%s`: %d tên" % (pattern, replacement, world.spelling_hits_by_unit[unit["id"]][pattern])
                for pattern, replacement in dec.SPELLING_FIXES if world.spelling_hits_by_unit[unit["id"]][pattern]]
    spelling += ["`%s` -> `%s` (riêng đơn vị): %d tên" % (pattern, replacement, res.unit_spelling_hits[pattern])
                 for pattern, replacement in res.config["SPELLING_FIXES"]]
    bullet("Chính tả", spelling)
    bullet("Lệch số TC trong khung", res.notes["credit_mismatch"])
    bullet("Lệch số TC so với DB (mã có sẵn giữ số cũ)", res.notes["credits_vs_db"])
    bullet("Mã vừa ở khối I/II vừa ở khối ngành", res.notes["mixed_sections"])
    if unit["kind"] == "extras":
        bullet("Mã có sẵn trong khung chưa gắn ngành khoa (đơn vị bổ sung không thêm)", [
            "%s %s (khoa `%s`)" % (code, world.base.courses[code]["name"], world.base.courses[code]["faculty_id"])
            for code in res.notes["extras_skipped"]])
        skipped = sum(1 for info in res.codes.values() if not info["loaded"])
        lines.append("- **Mã có sẵn không đổi:** %d mã của khung đã có trong DB, đơn vị bổ sung không ghi gì cho chúng."
                     % skipped)
    return lines


# ---------------------------------------------------------------- đọc lại file KCT gộp

def split_row(line):
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def split_codes(cell):
    return [part.strip() for part in cell.split(",") if part.strip()]


def parse_md(text):
    """{courses: [...], groups: [...]} từ file KCT gộp."""
    tables, current = [], None
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            current = None
            continue
        cells = split_row(line)
        if current is None:
            current = (cells, [])
            tables.append(current)
        elif not all(re.fullmatch(r"[-:]*", cell) for cell in cells):
            current[1].append(cells)
    courses, groups, seen = [], [], set()
    for header, rows in tables:
        if header == COURSE_HEADER:
            for cells in rows:
                require(len(cells) == len(COURSE_HEADER), "dòng môn sai số ô: %s" % cells)
                code, name, credits, links, faculty, status = cells
                require(CODE_RE.match(code) and code not in seen, "mã %r sai hoặc lặp" % code)
                require(status in STATUS_BY_KIND.values(), "%s: trạng thái %r" % (code, status))
                seen.add(code)
                courses.append({"code": code, "name": name, "credits": int(credits), "links": split_codes(links),
                                "faculty": faculty, "status": status})
        elif header == GROUP_HEADER:
            for cells in rows:
                require(len(cells) == len(GROUP_HEADER), "dòng nhóm sai số ô: %s" % cells)
                slug, name, kind, codes, others = cells
                groups.append({"slug": slug, "name": name, "kind": kind, "codes": split_codes(codes),
                               "others": split_codes(others)})
        else:
            raise CatalogError("bảng lạ trong file gộp: %s" % header)
    return {"courses": courses, "groups": groups}


# ---------------------------------------------------------------- migration

def build_sql(world, unit, parsed, md_rel, draft=False):
    dec, base = world.dec, world.base
    faculty = unit["faculty"]
    courses = parsed["courses"]
    by_code = {row["code"]: row for row in courses}
    for row in courses:
        require((row["status"] == STATUS_EXISTING) == (row["code"] in base.courses),
                "%s: trạng thái %r không khớp baseline" % (row["code"], row["status"]))
        valid = {dec.COMMON_MAJOR} | {major for _d, major in unit["majors"]}
        require(row["links"] and set(row["links"]) <= valid, "%s: ngành %s" % (row["code"], row["links"]))
    new_rows = [row for row in courses if row["status"] != STATUS_EXISTING]
    skipped = [row["code"] for row in courses if row["status"] == STATUS_EXISTING]
    faculty_name = base.faculties[faculty]["name"]
    head = [
        "-- Migration %03d: Nạp môn học khoa %s (đơn vị %s, %d ngành) + ngành + nhóm dùng chung tài liệu"
        % (unit["migration"], faculty_name, unit["id"], len(unit["majors"])),
        "-- ĐƯỢC SINH TỰ ĐỘNG bởi curriculum/catalog/gen_catalog.py từ %s." % md_rel,
        "-- Đừng sửa tay: sửa decisions.py hoặc %s/config.py rồi chạy lại merge + sql. Muốn đổi dữ liệu đã áp DB"
        % unit["id"],
        "-- thì tạo migration số mới (migrate.py chạy mỗi file 1 lần).",
    ]
    if draft:
        head.append("-- BẢN NHÁP (--draft): không commit.")
    out = head + [""]
    if unit["kind"] == "faculty":
        majors = [(major, dec.NEW_MAJORS[major][0], dec.NEW_MAJORS[major][2]) for _d, major in unit["majors"]]
        out += [
            "-- (a) %d ngành của khoa %s (majors.faculty_id NOT NULL từ 078)" % (len(majors), faculty),
            "INSERT INTO majors (id, name, sort_order, faculty_id) VALUES",
            ",\n".join("  (%s, %s, %d, %s)" % (sql_str(m), sql_str(n), o, sql_str(faculty)) for m, n, o in majors),
            "ON CONFLICT (id) DO NOTHING;",
            "",
        ]
    else:
        out += ["-- (a) Không thêm ngành: các ngành của khoa %s đã có." % faculty, ""]
    out.append("-- (b) %d môn mới, id = mã viết thường. Mã nhiều đơn vị và mã khối chung: mọi đơn vị chèn cùng một"
               % len(new_rows))
    out.append("-- dòng (ON CONFLICT DO NOTHING), nên thứ tự áp migration không đổi kết quả.")
    if skipped:
        out.append("-- Bỏ qua %d mã đã có (giữ nguyên tên, khoa, id, số TC): %s" % (len(skipped), ", ".join(skipped)))
    if new_rows:
        out += [
            "INSERT INTO courses (id, name, code, credits, faculty_id) VALUES",
            ",\n".join("  (%s, %s, %s, %d, %s)" % (
                sql_str(row["code"].lower()), sql_str(row["name"]), sql_str(row["code"]), row["credits"],
                sql_str(row["faculty"] or faculty)) for row in new_rows),
            "ON CONFLICT DO NOTHING;",
        ]
    out.append("")
    linked = [row for row in courses if row["links"]]
    out.append("-- (c) Ngành của môn. JOIN theo courses.code: mã đã có cũng được gán ngành.")
    out += [
        "INSERT INTO course_majors (course_id, major)",
        "SELECT c.id, v.major",
        "FROM (VALUES",
        ",\n".join("  " + ", ".join("(%s,%s)" % (sql_str(row["code"]), sql_str(m)) for m in row["links"])
                   for row in linked),
        ") AS v(code, major)",
        "JOIN courses c ON c.code = v.code",
        "ON CONFLICT DO NOTHING;",
        "",
    ]
    groups = sorted(parsed["groups"], key=lambda g: g["slug"])
    rekey = False
    if groups:
        out.append("-- (d) Nhóm dùng chung tài liệu, dò theo MÃ. Nhóm có sẵn chỉ nhận thêm thành viên.")
        for group in groups:
            members = group["codes"] + group["others"]
            out.append("UPDATE courses SET sync_group = %s WHERE code IN (%s);  -- %s" % (
                sql_str(group["slug"]), ", ".join(sql_str(code) for code in members), group["name"]))
            for code in members:
                if code in base.courses:
                    rekey = rekey or base.courses[code]["sync_group"] is None
                elif by_code.get(code, {}).get("status") != STATUS_OWN:
                    rekey = True
        out.append("")
    if rekey:
        out += [
            "-- (e) document_chunks.course_id lưu khóa COALESCE(sync_group, id) từ lúc chunk: môn có thể đã có",
            "-- tài liệu (mã có sẵn, hoặc mã nhiều đơn vị/khối chung do migration khác chèn trước) vừa vào nhóm thì",
            "-- đổi khóa, nên đoạn đã chunk phải đi theo. Chạy lại vẫn an toàn.",
            "UPDATE document_chunks dc SET course_id = c.sync_group",
            "FROM courses c",
            "WHERE dc.course_id = c.id AND c.sync_group IS NOT NULL;",
            "",
        ]
    return "\n".join(out)


# ---------------------------------------------------------------- verify

def expected_state(world, applied, read_md):
    """Danh mục chờ đợi sau khi áp baseline + các đơn vị `applied` theo thứ tự migration, mô phỏng đúng SQL."""
    dec, base = world.dec, world.base
    courses = OrderedDict((code, dict(row)) for code, row in base.courses.items())
    links = {(row["course_id"], row["major"]) for row in base.data["course_majors"]}
    majors = {major: dict(row) for major, row in base.majors.items()}
    errors = []
    unit_codes = {}
    for unit in applied:
        parsed = parse_md(read_md(unit))
        unit_codes[unit["id"]] = parsed
        if unit["kind"] == "faculty":
            for _d, major in unit["majors"]:
                name, _label, order = dec.NEW_MAJORS[major]
                majors.setdefault(major, {"id": major, "name": name, "sort_order": order,
                                          "faculty_id": unit["faculty"]})
        for row in parsed["courses"]:
            code = row["code"]
            if row["status"] == STATUS_EXISTING:
                if code not in base.courses:
                    errors.append("%s: %s ghi có sẵn nhưng không có trong baseline" % (unit["id"], code))
                    continue
            else:
                new = {"id": code.lower(), "name": row["name"], "code": code, "credits": row["credits"],
                       "faculty_id": row["faculty"] or unit["faculty"], "sync_group": None}
                if code in courses:
                    old = courses[code]
                    if code in base.courses or any(old[k] != new[k] for k in ("id", "name", "credits", "faculty_id")):
                        errors.append("%s: dòng chèn %s khác dòng đã có %s" % (unit["id"], new, old))
                else:
                    courses[code] = new
            for major in row["links"]:
                links.add((courses[code]["id"], major))
        for group in parsed["groups"]:
            for code in group["codes"] + group["others"]:
                if code not in courses:
                    continue
                current = courses[code]["sync_group"]
                if current not in (None, group["slug"]):
                    errors.append("%s: nhóm của %s bị ghi đè %s -> %s" % (unit["id"], code, current, group["slug"]))
                courses[code]["sync_group"] = group["slug"]
    return courses, links, majors, errors, unit_codes


def verify(world, unit_ids, snapshot, read_md, whole):
    """So bản chụp DB với các file KCT gộp. Trả danh sách lỗi (rỗng = khớp)."""
    base = world.base
    applied_names = set(snapshot["migrations"])
    applied = [unit for unit in world.units if migration_name(unit) in applied_names]
    errors = []
    for unit_id in unit_ids:
        if world.unit_by_id[unit_id] not in applied:
            errors.append("%s: bản chụp chưa áp %s" % (unit_id, migration_name(world.unit_by_id[unit_id])))
    if errors:
        return errors
    courses, links, majors, sim_errors, unit_codes = expected_state(world, applied, read_md)
    errors += sim_errors
    got_courses = OrderedDict((row["code"], row) for row in snapshot["courses"])
    got_links = {(row["course_id"], row["major"]) for row in snapshot["course_majors"]}
    got_majors = {row["id"]: row for row in snapshot["majors"]}
    columns = ("id", "name", "code", "credits", "faculty_id", "sync_group")
    if whole:
        codes = set(courses) | set(got_courses)
        link_scope = links | got_links
        major_scope = set(majors) | set(got_majors)
    else:
        codes, link_scope, major_scope = set(), set(), set()
        for unit_id in unit_ids:
            parsed = unit_codes[unit_id]
            for row in parsed["courses"]:
                codes.add(row["code"])
                link_scope |= {(courses[row["code"]]["id"], major) for major in row["links"]}
            for group in parsed["groups"]:
                codes |= set(group["codes"]) & set(courses)
            if world.unit_by_id[unit_id]["kind"] == "faculty":
                major_scope |= {major for _d, major in world.unit_by_id[unit_id]["majors"]}
    for code in sorted(codes):
        want, got = courses.get(code), got_courses.get(code)
        if want is None:
            errors.append("môn thừa trong DB: %s" % {k: got[k] for k in columns})
        elif got is None:
            errors.append("thiếu môn: %s" % {k: want[k] for k in columns})
        else:
            diff = ["%s: chờ %r, có %r" % (k, want[k], got[k]) for k in columns if want[k] != got[k]]
            if diff:
                errors.append("%s lệch: %s" % (code, "; ".join(diff)))
    for link in sorted(link_scope):
        if link in links and link not in got_links:
            errors.append("thiếu ngành: %s" % (link,))
        elif link not in links and link in got_links:
            errors.append("ngành thừa: %s" % (link,))
    for major in sorted(major_scope):
        want, got = majors.get(major), got_majors.get(major)
        keys = ("id", "name", "sort_order", "faculty_id")
        if want is None or got is None or any(want[k] != got[k] for k in keys):
            errors.append("ngành lệch %s: chờ %s, có %s" % (major, want, got))
    if whole:
        for code, row in base.courses.items():
            got = got_courses.get(code)
            if got is None:
                continue
            for key in ("id", "name", "credits", "faculty_id"):
                if got[key] != row[key]:
                    errors.append("môn có sẵn %s đổi %s: %r -> %r" % (code, key, row[key], got[key]))
            if got["sync_group"] != row["sync_group"] and row["sync_group"] is not None:
                errors.append("môn có sẵn %s rời nhóm %s -> %s" % (code, row["sync_group"], got["sync_group"]))
    return errors


# ---------------------------------------------------------------- báo cáo check

def report_unit(res):
    world, unit, dec = res.world, res.unit, res.world.dec
    out = []
    add = out.append
    add("=== Đơn vị %s (khoa %s, migration %03d, %s) ===" % (
        unit["id"], unit["faculty"], unit["migration"], unit["kind"]))
    config = res.config
    add("Config: %s" % (config["origin"] if config["present"] else "chưa có (bản nháp, không khóa số liệu)"))
    add("Số liệu:")
    for key, label in COUNT_LABELS.items():
        add("  %-32s %5d" % (label, res.counts[key]))
    add("Ngành:")
    for major_dir, major in unit["majors"]:
        count = sum(major in info["majors"] for info in res.codes.values())
        add("  %-8s %-45s %3d mã ngoài khối I/II  (%s)" % (major, world.major_name(major), count, major_dir))
    add("Chính tả (luật chung -> số tên đổi trong đơn vị / mọi nguồn):")
    for pattern, replacement in dec.SPELLING_FIXES:
        add("  %-22s -> %-6s %4d / %4d" % (pattern, replacement, world.spelling_hits_by_unit[unit["id"]][pattern],
                                          world.spelling_hits[pattern]))
    for pattern, replacement in config["SPELLING_FIXES"]:
        add("  (riêng) %-14s -> %-6s %4d" % (pattern, replacement, res.unit_spelling_hits[pattern]))

    def block(title, items):
        add("%s: %d" % (title, len(items)))
        for item in items:
            add("  " + item)

    majors_dirs = {d for d, _m in unit["majors"]}
    block("Sửa mã", ["%s %s -> %s: %d dòng học phần, %d ô tiên quyết" % (
        key[0], key[1], code, world.fix_hits[key], world.fix_prereq_hits[key])
        for key, code in sorted(dec.CODE_FIXES.items()) if key[0] in majors_dirs])
    block("Lặp trong cùng file (đã gộp)", res.notes["file_duplicates"])
    block("Lệch số TC trong khung", res.notes["credit_mismatch"])
    block("Lệch số TC so với DB (mã có sẵn giữ số cũ)", res.notes["credits_vs_db"])
    block("Mã vừa ở khối I/II vừa ở khối ngành", res.notes["mixed_sections"])
    block("Mã nhiều đơn vị", ["%s %s (%d TC) — chủ %s, khoa %s; đơn vị dùng: %s" % (
        code, info["name"], info["credits"], world.owner[code], info["faculty"], ", ".join(world.usage[code]))
        for code, info in res.codes.items() if info["kind"] == "shared"])
    block("Mã khối chung mới", ["%s %s (%d TC) -> nhóm %s" % (code, info["name"], info["credits"],
                                                              world.chung_group[code])
                                for code, info in res.codes.items() if info["kind"] == "chung"])
    if unit["kind"] == "extras":
        block("Mã có sẵn trong khung chưa gắn ngành khoa (không thêm)", [
            "%s %s (khoa %s)" % (c, world.base.courses[c]["name"], world.base.courses[c]["faculty_id"])
            for c in res.notes["extras_skipped"]])
    add("Tập cùng tên trong tab: %d" % len(res.sets))
    for record in res.sets:
        add("  [%s] %s%s" % (record["slug"] or "không nhóm", record["name"],
                             " (%s)" % record["kind"] if record["kind"] else ""))
        for m in record["members"]:
            tag = STATUS_BY_KIND[m["kind"]]
            majors = ", ".join(m["info"]["majors"]) if m["own"] else m["faculty"]
            add("      %-9s %-13s %-28s -> %s" % (m["code"], tag, majors, m["display"]))
    block("Mã mới nối liên khoa", ["%s -> %s" % item for item in sorted(res.cross_joins)])
    block("Mã có sẵn đổi nhóm (NULL -> nhóm)", ["%s (id %s, khoa %s) %s -> %s" % (
        m["code"], world.base.courses[m["code"]]["id"], m["faculty"], m["display"], m["final_group"])
        for m in sorted(res.moves, key=lambda m: m["code"])])
    block("Ứng viên chưa nối", ["%s: %s <-> %s" % (name, ", ".join(codes), ", ".join("%s (%s)" % i for i in found))
                                for name, codes, found in res.unjoined])
    block("Trùng tên sẵn có ở main trong tab (không do đơn vị này)", res.preexisting_duplicates)
    block("Đổi tên theo config", res.notes["name_overrides"])
    if getattr(res, "draft_placeholders", None):
        block("Tên tạm của bản nháp", res.draft_placeholders)
    block("Cần quyết định", res.pending)
    if config["present"]:
        block("Khóa số liệu (config) lệch", res.lock_errors)
    return out


# ---------------------------------------------------------------- dòng lệnh

def write_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def read_text(path):
    """Đọc file sinh ra với xuống dòng chuẩn hóa về LF: máy có core.autocrlf=true checkout file đã commit thành
    CRLF, không được vì thế mà coi file gộp là cũ. File ghi ra luôn là LF (write_text)."""
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def rel(path):
    path = Path(path).resolve()
    return path.relative_to(ROOT).as_posix() if ROOT in path.parents else path.as_posix()


def main(argv=None, dec=None, baseline_file=BASELINE_FILE):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    parser = argparse.ArgumentParser(description="Sinh danh mục môn từ khung CTĐT bản web (README.md).")
    parser.add_argument("command", choices=["check", "merge", "sql", "verify"])
    parser.add_argument("unit", help="id đơn vị trong decisions.UNITS, hoặc all (check, verify)")
    parser.add_argument("--draft", action="store_true", help="bỏ qua config, ghi ra --out thay vì đường dẫn repo")
    parser.add_argument("--out", help="thư mục ghi file nháp (bắt buộc với merge/sql --draft)")
    parser.add_argument("--snapshot", help="bản chụp DB (export_catalog_snapshot) cho verify")
    args = parser.parse_args(argv)
    try:
        dec = dec or load_module("catalog_decisions", CATALOG_DIR / "decisions.py")
        world = World(dec, load_baseline(baseline_file, dec))
        if args.unit != "all":
            require(args.unit in world.unit_by_id, "đơn vị lạ %r (có: %s)" % (args.unit, ", ".join(world.unit_by_id)))
        require(args.unit != "all" or args.command in ("check", "verify"), "%s chỉ chạy cho một đơn vị" % args.command)
        require(not args.draft or args.out or args.command == "check",
                "--draft cần --out cho %s" % args.command)
        require(args.out is None or args.draft, "--out chỉ dùng với --draft")
        unit_ids = list(world.unit_by_id) if args.unit == "all" else [args.unit]
        configs = {u: empty_config() if args.draft else other_config(u) for u in world.unit_by_id}
        if args.unit != "all" and not args.draft:
            configs[args.unit] = load_config(args.unit)
        if args.command == "check":
            return run_check(world, unit_ids, configs, args.unit == "all", args.draft)
        if args.command == "verify":
            return run_verify(world, unit_ids, args)
        return run_write(world, args.unit, configs[args.unit], args)
    except CatalogError as error:
        print("LỖI: %s" % error)
        return 1


def run_check(world, unit_ids, configs, whole, draft):
    failed = False
    results, warnings = collect_results(world, configs, None if whole else unit_ids[0])
    for unit_id in unit_ids:
        res = results[unit_id]
        print("\n".join(report_unit(res)))
        print()
        if res.config["present"] and not draft and (res.pending or res.lock_errors):
            failed = True
    for warning in warnings:
        print("CẢNH BÁO: %s" % warning)
    if whole:
        errors, lines = cross_check(world, results)
        print("=== Toàn đợt ===")
        print("\n".join(lines))
        print("Sửa mã (mọi nguồn):")
        for key, code in sorted(world.dec.CODE_FIXES.items()):
            print("  %s %s -> %s: %d dòng học phần, %d ô tiên quyết" % (
                key[0], key[1], code, world.fix_hits[key], world.fix_prereq_hits[key]))
        print("Cần quyết định (mọi đơn vị): %d" % sum(len(r.pending) for r in results.values()))
        if errors:
            for error in errors:
                print("LỖI: %s" % error)
            failed = True
    return 1 if failed else 0


def run_write(world, unit_id, config, args):
    unit = world.unit_by_id[unit_id]
    if not args.draft:
        require(config["present"], "%s: chưa có %s/config.py (chạy --draft --out DIR để xem bản nháp)"
                % (unit_id, unit_id))
    configs = {other: other_config(other) for other in world.unit_by_id if other != unit_id}
    configs[unit_id] = config
    results, warnings = collect_results(world, configs, unit_id, draft=args.draft)
    for warning in warnings:
        print("CẢNH BÁO: %s" % warning)
    require(args.draft or not warnings, "đơn vị khác lỗi nên ứng viên chưa nối có thể thiếu: sửa trước")
    res = results[unit_id]
    if not args.draft:
        require(not res.pending, "%s: còn việc cần quyết định: %s" % (unit_id, "; ".join(res.pending)))
        require(not res.lock_errors, "%s: khóa số liệu lệch: %s" % (unit_id, "; ".join(res.lock_errors)))
    md_file = md_path(unit, args.out)
    text = render_md(res)
    if args.command == "merge":
        write_text(md_file, text)
        print("Đã ghi: %s" % rel(md_file))
        return 0
    require(md_file.is_file(), "chưa có %s: chạy merge trước" % rel(md_file))
    require(read_text(md_file) == text, "%s đã cũ so với nguồn/decisions/config: chạy lại merge" % rel(md_file))
    sql = build_sql(world, unit, parse_md(read_text(md_file)), rel(md_path(unit)), draft=args.draft)
    out_file = sql_path(unit, args.out)
    write_text(out_file, sql)
    print("Đã ghi: %s" % rel(out_file))
    return 0


def run_verify(world, unit_ids, args):
    require(args.snapshot, "verify cần --snapshot FILE")
    with open(args.snapshot, encoding="utf-8") as handle:
        snapshot = json.load(handle)

    def read_md(unit):
        path = md_path(unit, args.out if args.draft else None)
        require(path.is_file(), "chưa có %s" % rel(path))
        return read_text(path)

    errors = verify(world, unit_ids, snapshot, read_md, whole=args.unit == "all")
    applied = [u["id"] for u in world.units if migration_name(u) in set(snapshot["migrations"])]
    print("Đơn vị đã áp trong bản chụp: %s" % (", ".join(applied) or "không có"))
    if errors:
        for error in errors[:200]:
            print("LỆCH: %s" % error)
        print("Tổng cộng %d chỗ lệch." % len(errors))
        return 1
    print("OK: bản chụp khớp file gộp (%s, %d môn)." % (", ".join(unit_ids), len(snapshot["courses"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
