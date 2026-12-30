"""
Canh danh mục môn sau mỗi đợt nạp khoa (curriculum/catalog/gen_catalog.py sinh migration local_080+).

Hai thứ hỏng IM LẶNG mà test fingerprint không nói được là hỏng ở đâu:

1. Tên môn trùng nhau trong MỘT tab khoa. Tab = đúng thứ giao diện hiện (App.tsx): môn có khoa đó trong
   course_faculties (khoa phụ trách ∪ khoa của ngành học môn), cộng mọi môn khoa 'chung' nếu là khoa học thuật
   (section='khoa'). Hai thẻ cùng tên trong một tab thì sinh viên không biết bấm thẻ nào.
2. Parser hòa trên tên môn của nhóm nền (Giải tích 1, Đại số tuyến tính…). build_catalog sắp theo (-số token,
   tên): hai môn cùng tên mà khác khóa gộp COALESCE(sync_group, id) thì môn thắng phụ thuộc thứ tự dòng DB
   ⇒ câu hỏi "đề Giải tích 1" lúc về g-gt1, lúc về môn khác, test parser chập chờn.
"""

from collections import defaultdict

from app.query_parse import build_catalog, norm_q

# Bộ được miễn của luật 1: các mã cùng tên đều thuộc khoa 'chung' và cùng một nhóm (vd Tin học cơ sở HUS1011 /
# INM1000 / INM1001 — mỗi khung ghi một mã, cùng một môn). Ngoài ra là các bộ trùng ĐÃ CÓ ở main (2e995d0,
# trước đợt nạp khoa), đều là cặp cùng nhóm trong tab Toán do các migration cũ để lại. Đo 10/10/2026.
# Sửa được bộ nào thì xoá khỏi đây; test đỏ nếu danh sách lệch thực tế ở cả hai chiều.
TRUNG_SAN_CO = {
    ("toan-co-tin", ("MAT1044", "MAT2400")),             # Đại số tuyến tính, g-dstt
    ("toan-co-tin", ("MAT3327", "MAT4101")),             # Điều khiển tối ưu, g-dktoiuu
    ("toan-co-tin", ("MAT1041", "MAT2302")),             # Giải tích 1, g-gt1
    ("toan-co-tin", ("MAT1042", "MAT2303")),             # Giải tích 2, g-gt2
    ("toan-co-tin", ("MAT1043", "MAT2304")),             # Giải tích 3, g-gt3
    ("toan-co-tin", ("MAT2034", "MAT2701")),             # Giải tích số, g-gtso
    ("toan-co-tin", ("INT3601", "MAT3539")),             # Mật mã và an toàn dữ liệu, g-matma
    ("toan-co-tin", ("HUS1023", "INT2601", "MAT1060")),  # Nhập môn phân tích dữ liệu, g-nmptdl
    ("toan-co-tin", ("MAT1206E", "MAT3508")),            # Nhập môn Trí tuệ nhân tạo, g-nmttnt
    ("toan-co-tin", ("MAT2407", "MAT3601")),             # Tối ưu hóa, g-toiuu
}

# Nhóm nền được phép nối liên khoa — giữ khớp curriculum/catalog/decisions.py:BASE_GROUPS.
NHOM_NEN = (
    "g-gt1", "g-gt2", "g-gt3", "g-dstt", "g-dstt1", "g-dstt2", "g-ptvp", "g-xstk", "g-lt-python", "g-thcs",
    "g-vldc1", "g-vldc2", "g-khtdss", "g-nmiot", "g-nmrobotic", "g-nmptdl",
)


async def test_ten_mon_khong_trung_trong_tab_khoa(conn):
    courses = await conn.fetch("SELECT id, code, name, faculty_id, sync_group FROM courses")
    faculties = await conn.fetch("SELECT id, section FROM faculties WHERE id <> 'chung'")
    khoa_cua = defaultdict(set)
    for r in await conn.fetch("SELECT course_id, faculty_id FROM course_faculties"):
        khoa_cua[r["course_id"]].add(r["faculty_id"])

    trung = set()
    for f in faculties:
        tab = [c for c in courses
               if f["id"] in khoa_cua[c["id"]] or (f["section"] == "khoa" and c["faculty_id"] == "chung")]
        theo_ten = defaultdict(list)
        for c in tab:
            theo_ten[norm_q(c["name"])].append(c)
        for bo in theo_ten.values():
            if len(bo) < 2:
                continue
            nhom = {c["sync_group"] for c in bo}
            if all(c["faculty_id"] == "chung" for c in bo) and len(nhom) == 1 and None not in nhom:
                continue
            trung.add((f["id"], tuple(sorted(c["code"] for c in bo))))

    assert trung - TRUNG_SAN_CO == set(), "tên môn trùng trong tab khoa (thêm NAME_OVERRIDES ở config đơn vị)"
    assert TRUNG_SAN_CO - trung == set(), "bộ trùng sẵn có đã hết: xoá khỏi TRUNG_SAN_CO"


async def test_ten_mon_nhom_nen_chi_tro_ve_nhom_do(conn):
    rows = await conn.fetch("SELECT code, name, COALESCE(sync_group, id) AS key FROM courses")
    catalog = build_catalog(rows)

    nhom_cua_token = defaultdict(set)
    for e in catalog.by_len:
        if e.key in NHOM_NEN:
            nhom_cua_token[e.tokens].add(e.key)
    assert {g for keys in nhom_cua_token.values() for g in keys} == set(NHOM_NEN), "nhóm nền thiếu trong DB"
    hai_nhom = {t: k for t, k in nhom_cua_token.items() if len(k) > 1}
    assert not hai_nhom, f"một tên thuộc hai nhóm nền: {hai_nhom}"

    hoa = sorted(
        (" ".join(e.tokens), e.code, e.key, next(iter(nhom_cua_token[e.tokens])))
        for e in catalog.by_len
        if e.tokens in nhom_cua_token and e.key not in nhom_cua_token[e.tokens]
    )
    assert hoa == [], f"môn trùng tên môn nhóm nền mà khác khóa gộp (tên, mã, khóa, nhóm nền): {hoa}"
