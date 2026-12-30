# -*- coding: utf-8 -*-
"""Test của gen_catalog.py trên dữ liệu giả nhỏ (khung + baseline + decisions dựng trong thư mục tạm).

python -I -m unittest discover -s curriculum/catalog -p "test_*.py"

Chỉ test_real_sources_smoke đọc nguồn thật (curriculum/hus_web + baseline.json + decisions.py).
"""
import copy
import importlib.util
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("gen_catalog_under_test", str(HERE / "gen_catalog.py"))
gc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gc)

HEADER = ("| STT | Mã học phần | Học phần | Tên tiếng Anh | Số TC | LT | TH | Tự học | Tiên quyết | Ghi chú |\n"
          "|-----|-------------|----------|---------------|:-----:|:--:|:--:|:------:|------------|---------|\n")


def khung(sections):
    """sections: [(STT khối, [(mã, tên, TC) hoặc (mã, tên, TC, tiên quyết)])] -> nội dung file khung."""
    lines = ["# Khung chương trình đào tạo - Ngành giả", "", HEADER.rstrip("\n")]
    number = 0
    for stt, courses in sections:
        lines.append("| %s |  | Khối %s |  |  |  |  |  |  |  |" % (stt, stt))
        for course in courses:
            number += 1
            code, name, credits = course[:3]
            prereq = course[3] if len(course) > 3 else ""
            lines.append("| %d | %s | %s | En | %d | 10 | 10 | 10 | %s |  |" % (number, code, name, credits, prereq))
    return "\n".join(lines) + "\n"


def course(code, name, faculty, group=None, cid=None, credits=3):
    return {"id": cid or code.lower(), "name": name, "code": code, "credits": credits, "faculty_id": faculty,
            "sync_group": group}


def base_baseline():
    courses = [
        course("PHI1006", "Triết học Mác - Lênin", "chung"),
        course("HUS1011", "Tin học cơ sở", "chung", "g-thcs"),
        course("INM1000", "Tin học cơ sở", "chung", "g-thcs"),
        course("MAT1041", "Giải tích 1", "toan-co-tin", "g-gt1", cid="gt1"),
        course("MAT2501", "Giải tích 1 (KHMT)", "toan-co-tin", "g-gt1"),
        course("MAT2300", "Đại số tuyến tính 1", "toan-co-tin", "g-dstt1"),
        course("MAT9000", "Khóa luận tốt nghiệp (Toán học)", "toan-co-tin"),
        course("PHY3201", "Cơ học lượng tử", "vat-ly", cid="co-luong-tu", credits=4),
        course("PHY1100", "Cơ - Nhiệt", "toan-co-tin"),
    ]
    links = [("phi1006", "chung"), ("hus1011", "chung"), ("inm1000", "chung"), ("gt1", "TH"),
             ("mat2501", "KHMT"), ("mat2300", "TH"), ("mat9000", "TH"), ("phy1100", "TH")]
    return {
        "courses": courses,
        "majors": [{"id": "chung", "name": "Khối kiến thức chung", "sort_order": 0, "faculty_id": "chung"},
                   {"id": "TH", "name": "Toán học", "sort_order": 1, "faculty_id": "toan-co-tin"},
                   {"id": "KHMT", "name": "Khoa học máy tính", "sort_order": 4, "faculty_id": "toan-co-tin"}],
        "course_majors": [{"course_id": c, "major": m} for c, m in links],
        "faculties": [{"id": f, "name": f, "short_name": f, "section": "khoa", "sort_order": i}
                      for i, f in enumerate(("chung", "toan-co-tin", "vat-ly", "sinh-hoc"))],
        "migrations": [],
        "fingerprint": "x",
        "course_count": len(courses),
    }


def base_decisions():
    return SimpleNamespace(
        COMMON_MAJOR="chung", COMMON_FACULTY="chung", COMMON_SECTIONS=("I", "II"),
        UNITS=[
            {"id": "vat-ly", "faculty": "vat-ly", "migration": 82, "kind": "faculty", "prefix": "g-vl-",
             "majors": [("vat-li-hoc", "VLH"), ("khoa-hoc-vat-lieu", "KHVL")]},
            {"id": "sinh-hoc", "faculty": "sinh-hoc", "migration": 83, "kind": "faculty", "prefix": "g-sinh-",
             "majors": [("sinh-hoc", "SH")]},
        ],
        NEW_MAJORS={"VLH": ("Vật lý học", "Vật lý học", 12), "KHVL": ("Khoa học vật liệu", "Khoa học vật liệu", 13),
                    "SH": ("Sinh học", "Sinh học", 17)},
        EXISTING_MAJOR_LABELS={"TH": "Toán học", "KHMT": "KHMT"},
        KNOWN_SUFFIX_LABELS=["KHMT", "Khoa học vật liệu", "Sinh học", "Toán học", "Vật lý học"],
        BASE_GROUPS=("g-gt1", "g-thcs"),
        SHARED_OWNERS={"CHE1080": "vat-ly"},
        CHUNG_CODES={"INM1001": ("Tin học cơ sở", "g-thcs")},
        EXPECTED_CROSS_JOINS={},
        CODE_FIXES={("khoa-hoc-vat-lieu", "G304E"): "PHY1500"},
        SPELLING_FIXES=[(r"\bHoá\b", "Hóa"), (r"oà\b", "òa"), (r"(?<![qQ])uý\b", "úy")],
    )


# Nguồn mặc định: đủ mọi tình huống các test dưới cần.
VAT_LI_HOC = [
    ("I", [("PHI1006", "Triết học Mác - Lênin", 3), ("INM1001", "Tin học cơ sở", 3)]),
    ("III", [("PHY1107", "Giải tích 1", 3), ("CHE1080", "Hoá học đại cương", 3),
             ("MAT2300", "Đại số tuyến tính 1", 4)]),
    ("V", [("PHY2306", "Cơ học lượng tử", 4), ("PHY4050", "Khóa luận tốt nghiệp", 7), ("PHY1201", "Quang học", 3),
           ("PHY1300", "Đại số tuyến tính 1", 3), ("PHY1100", "Cơ - Nhiệt", 3), ("PHY1600", "Hoà tan hoàn toàn", 2),
           ("PHY1601", "Kim loại quý", 2), ("PHY1602", "Thuý văn", 2)]),
]
KHOA_HOC_VAT_LIEU = [
    ("III", [("CHE1080", "Hóa học đại cương", 3)]),
    ("V", [("PHY1202", "Quang học", 3), ("G304E", "Vật liệu từ", 3, "PHY1201"), ("PHY4050", "Khóa luận tốt nghiệp", 7),
           ("PHY1100E", "Cơ học - Nhiệt", 3)]),
]
SINH_HOC = [
    ("II", [("INM1001", "Tin học cơ sở", 3)]),
    ("III", [("CHE1080", "Hóa học đại cương", 3)]),
    ("V", [("BIO1001", "Sinh học tế bào", 3), ("BIO1002", "Sinh học tế bào", 2)]),
]


class Fixture:
    """Thư mục tạm chứa curriculum/hus_web giả + world dựng từ đó."""

    def __init__(self, sources=None, baseline=None, decisions=None):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.hus = self.root / "hus_web"
        sources = sources or {"vat-ly/vat-li-hoc": VAT_LI_HOC, "vat-ly/khoa-hoc-vat-lieu": KHOA_HOC_VAT_LIEU,
                              "sinh-hoc/sinh-hoc": SINH_HOC}
        for folder, sections in sources.items():
            path = self.hus / folder / gc.KHUNG_FILE
            path.parent.mkdir(parents=True)
            path.write_text(khung(sections), encoding="utf-8")
        self.dec = decisions or base_decisions()
        self.baseline = baseline or base_baseline()
        try:
            self.world = gc.World(self.dec, self.baseline, self.hus)
        except Exception:
            self.tmp.cleanup()
            raise

    def results(self, configs=None):
        results, warnings = gc.collect_results(self.world, configs or {})
        assert not warnings, warnings
        return results

    def close(self):
        self.tmp.cleanup()


class GeneratorTest(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture()
        self.results = self.fx.results()
        self.vl = self.results["vat-ly"]
        self.sinh = self.results["sinh-hoc"]

    def tearDown(self):
        self.fx.close()

    def group_of(self, res, code):
        for group in res.groups:
            if code in group["codes"]:
                return group
        return None

    def test_suffix_tie_gives_every_own_code_a_suffix(self):
        # Quang học: PHY1201 (VLH) và PHY1202 (KHVL) mỗi mã một ngành -> hòa -> cả hai mang hậu tố.
        self.assertEqual(self.vl.codes["PHY1201"]["name"], "Quang học (Vật lý học)")
        self.assertEqual(self.vl.codes["PHY1202"]["name"], "Quang học (Khoa học vật liệu)")
        self.assertEqual(self.group_of(self.vl, "PHY1201")["slug"], "g-vl-quang-hoc")
        # Sinh học tế bào: hai mã cùng một ngành SH -> hòa -> hậu tố trùng nhau -> phải chờ NAME_OVERRIDES.
        self.assertTrue(any("Sinh học tế bào" in item for item in self.sinh.pending))

    def test_name_override_resolves_duplicate(self):
        config = gc.empty_config()
        config["NAME_OVERRIDES"] = {"BIO1002": "Sinh học tế bào (2 TC)"}
        res = self.fx.results({"sinh-hoc": config})["sinh-hoc"]
        self.assertEqual(res.pending, [])
        self.assertEqual(res.codes["BIO1002"]["name"], "Sinh học tế bào (2 TC)")

    def test_fixed_names_are_never_suffixed(self):
        # MAT2300 (có sẵn, khoa Toán) hiện tên trần trong tab Vật lý -> mã mới PHY1300 mang hậu tố dù dùng ở 1 ngành.
        self.assertEqual(self.vl.codes["MAT2300"]["name"], "Đại số tuyến tính 1")
        self.assertEqual(self.vl.codes["PHY1300"]["name"], "Đại số tuyến tính 1 (Vật lý học)")
        # Mã nhiều đơn vị và mã khối chung giữ đúng tên chung.
        self.assertEqual(self.vl.codes["CHE1080"]["name"], "Hóa học đại cương")
        self.assertEqual(self.vl.codes["INM1001"]["name"], "Tin học cơ sở")

    def test_most_majors_keeps_bare_name(self):
        # Khóa luận: PHY4050 ở cả VLH và KHVL; tập một mã -> giữ tên trần, không nhóm.
        self.assertEqual(self.vl.codes["PHY4050"]["name"], "Khóa luận tốt nghiệp")
        self.assertIsNone(self.group_of(self.vl, "PHY4050"))

    def test_reuse_existing_group(self):
        group = self.group_of(self.vl, "PHY1300")
        self.assertEqual(group["slug"], "g-dstt1")
        self.assertEqual(group["kind"], gc.GROUP_CROSS)
        self.assertEqual(self.vl.codes["MAT2300"]["links"], ["VLH"])

    def test_two_existing_groups_in_one_set_is_an_error(self):
        baseline = base_baseline()
        baseline["courses"].append(course("MAT2999", "Đại số tuyến tính 1", "toan-co-tin", "g-khac"))
        baseline["course_majors"].append({"course_id": "mat2999", "major": "TH"})
        baseline["course_count"] += 1
        # MAT2999 (nhóm g-khac) chưa ở tab Vật lý; khung VLH dùng nó nên nó vào tab cùng MAT2300 (g-dstt1).
        sources = {"vat-ly/vat-li-hoc": VAT_LI_HOC[:2] + [("V", VAT_LI_HOC[2][1] + [("MAT2999", "x", 3)])],
                   "vat-ly/khoa-hoc-vat-lieu": KHOA_HOC_VAT_LIEU, "sinh-hoc/sinh-hoc": SINH_HOC}
        fx = Fixture(sources=sources, baseline=baseline)
        try:
            with self.assertRaises(gc.CatalogError) as caught:
                gc.analyze_unit(fx.world, "vat-ly")
            self.assertIn("nhiều nhóm", str(caught.exception))
        finally:
            fx.close()

    def test_existing_course_moves_from_null_into_group(self):
        group = self.group_of(self.vl, "PHY2306")
        self.assertEqual(group["slug"], "g-vl-co-hoc-luong-tu")
        self.assertEqual([m["code"] for m in self.vl.moves], ["PHY3201"])
        self.assertEqual(self.vl.codes.get("PHY3201"), None)  # không có trong khung, chỉ ở tab
        self.assertEqual(self.vl.codes["PHY2306"]["name"], "Cơ học lượng tử (Vật lý học)")
        sql = gc.build_sql(self.fx.world, self.vl.unit, gc.parse_md(gc.render_md(self.vl)), "x.md")
        self.assertIn("UPDATE document_chunks dc SET course_id = c.sync_group", sql)

    def test_e_code_with_different_name_is_not_joined(self):
        self.assertIsNone(self.group_of(self.vl, "PHY1100E"))
        self.assertEqual(self.vl.codes["PHY1100E"]["name"], "Cơ học - Nhiệt")
        self.assertEqual(self.vl.codes["PHY1100"]["kind"], "existing")

    def test_common_block_links_chung_only_and_new_code_is_faculty_chung(self):
        self.assertEqual(self.vl.codes["PHI1006"]["links"], ["chung"])
        inm = self.vl.codes["INM1001"]
        self.assertEqual((inm["kind"], inm["faculty"], inm["links"]), ("chung", "chung", ["chung"]))
        self.assertEqual(self.fx.world.chung_group["INM1001"], "g-thcs")
        self.assertEqual(self.group_of(self.vl, "INM1001")["slug"], "g-thcs")
        # Ba mã "Tin học cơ sở" cùng khoa chung, cùng nhóm: không bị coi là trùng tên.
        self.assertFalse(any("Tin học cơ sở" in item for item in self.vl.pending))

    def test_base_group_join_and_non_whitelisted_name_not_joined(self):
        self.assertEqual(self.group_of(self.vl, "PHY1107")["slug"], "g-gt1")
        self.assertIn(("PHY1107", "g-gt1"), self.vl.cross_joins)
        self.assertEqual(self.vl.codes["PHY1107"]["name"], "Giải tích 1")
        # Khóa luận trùng tên trần với MAT9000 (Toán, không thuộc nhóm nền): không nối, chỉ báo ứng viên.
        unjoined = {name: found for name, _codes, found in self.vl.unjoined}
        self.assertIn(("MAT9000", "toan-co-tin"), unjoined["Khóa luận tốt nghiệp"])

    def test_shared_code_gives_identical_rows(self):
        self.assertEqual(self.fx.world.shared_owners(), {"CHE1080": "vat-ly"})
        rows = []
        for unit_id in ("vat-ly", "sinh-hoc"):
            res = self.results[unit_id]
            sql = gc.build_sql(self.fx.world, res.unit, gc.parse_md(gc.render_md(res)), "x.md")
            rows.append([line.rstrip(",") for line in sql.splitlines() if "('che1080'" in line])
        self.assertEqual(rows[0], ["  ('che1080', 'Hóa học đại cương', 'CHE1080', 3, 'vat-ly')"])
        self.assertEqual(rows[0], rows[1])
        errors, _lines = gc.cross_check(self.fx.world, self.results)
        self.assertEqual([e for e in errors if "dòng chèn" in e or "SHARED" in e], [])

    def test_code_fix(self):
        self.assertIn("PHY1500", self.vl.codes)
        self.assertNotIn("G304E", self.vl.codes)
        self.assertEqual(self.fx.world.fix_hits[("khoa-hoc-vat-lieu", "G304E")], 1)

    def test_spelling_rules(self):
        rules = gc.compile_rules(self.fx.dec.SPELLING_FIXES)
        self.assertEqual(gc.apply_rules("Hoà tan hoàn toàn", rules), "Hòa tan hoàn toàn")
        self.assertEqual(gc.apply_rules("Kim loại quý", rules), "Kim loại quý")
        self.assertEqual(gc.apply_rules("Thuý văn", rules), "Thúy văn")
        self.assertEqual(self.vl.codes["PHY1600"]["name"], "Hòa tan hoàn toàn")
        self.assertEqual(self.vl.codes["PHY1601"]["name"], "Kim loại quý")

    def test_spelling_rule_without_hits_is_rejected(self):
        dec = base_decisions()
        dec.SPELLING_FIXES = dec.SPELLING_FIXES + [(r"\bKí\b", "Ký")]
        with self.assertRaises(gc.CatalogError):
            Fixture(decisions=dec)

    def test_config_locks(self):
        names = {"EXPECTED_" + key: self.vl.counts[key] for key in gc.COUNT_KEYS}
        config = gc.config_from_names(names, "test")
        res = self.fx.results({"vat-ly": config})["vat-ly"]
        self.assertEqual(res.lock_errors, [])
        names["EXPECTED_SUFFIXED"] += 1
        res = self.fx.results({"vat-ly": gc.config_from_names(names, "test")})["vat-ly"]
        self.assertEqual(len(res.lock_errors), 1)
        with self.assertRaises(gc.CatalogError):
            gc.config_from_names(dict(names, EXPECTED_TYPO=1), "test")

    def test_two_runs_are_byte_identical(self):
        outputs = []
        for _ in range(2):
            fx = Fixture()
            try:
                res = fx.results()["vat-ly"]
                md = gc.render_md(res)
                outputs.append((md, gc.build_sql(fx.world, res.unit, gc.parse_md(md), "x.md")))
            finally:
                fx.close()
        self.assertEqual(outputs[0], outputs[1])

    def test_crlf_checkout_is_not_stale(self):
        # core.autocrlf=true checkout file gộp đã commit thành CRLF: vẫn phải bằng bản merge sinh lúc này.
        text = gc.render_md(self.vl)
        path = self.fx.root / "crlf.md"
        path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
        self.assertEqual(gc.read_text(path), text)
        gc.write_text(path, text)
        self.assertNotIn(b"\r", path.read_bytes())

    def test_verify_round_trip(self):
        units = self.fx.world.units
        mds = {res.unit["id"]: gc.render_md(res) for res in self.results.values()}
        courses, links, majors, errors, _parsed = gc.expected_state(self.fx.world, units, lambda u: mds[u["id"]])
        self.assertEqual(errors, [])
        snapshot = {
            "migrations": [gc.migration_name(unit) for unit in units],
            "courses": [dict(row) for row in courses.values()],
            "course_majors": [{"course_id": c, "major": m} for c, m in sorted(links)],
            "majors": list(majors.values()),
        }
        read = lambda unit: mds[unit["id"]]  # noqa: E731
        self.assertEqual(gc.verify(self.fx.world, ["vat-ly", "sinh-hoc"], snapshot, read, whole=True), [])
        broken = copy.deepcopy(snapshot)
        next(row for row in broken["courses"] if row["code"] == "PHY3201")["name"] = "Đổi tên"
        self.assertTrue(gc.verify(self.fx.world, ["vat-ly"], broken, read, whole=True))


class RealSourcesSmokeTest(unittest.TestCase):
    def test_real_sources_smoke(self):
        dec = gc.load_module("catalog_decisions_smoke", HERE / "decisions.py")
        world = gc.World(dec, gc.load_baseline(gc.BASELINE_FILE, dec))
        configs = {unit["id"]: gc.load_config(unit["id"]) for unit in world.units}
        results, warnings = gc.collect_results(world, configs)
        self.assertEqual(warnings, [])
        errors, _lines = gc.cross_check(world, results)
        self.assertEqual(errors, [])
        self.assertEqual(world.shared_owners(), dec.SHARED_OWNERS)


if __name__ == "__main__":
    unittest.main()
