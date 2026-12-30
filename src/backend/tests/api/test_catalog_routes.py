"""
Routes catalog: GET /api/faculties, GET /api/courses — danh mục công khai.

Danh mục KHÔNG cần auth (ai cũng xem được). Dữ liệu đến từ migration (không seed riêng).
Sai ở đây = FE không liệt kê được môn/khoa, hoặc thiếu trường → UI hỏng.
"""


async def test_list_faculties_public(client):
    """GET /api/faculties không cần token → 200 + list non-empty. Cần auth = FE không render sidebar."""
    r = await client.get("/api/faculties")
    assert r.status_code == 200
    faculties = r.json()
    assert isinstance(faculties, list)
    assert len(faculties) > 0


async def test_faculties_co_du_truong(client):
    """Mỗi faculty phải có đủ trường FE cần. Thiếu 1 key = FE crash khi render danh sách khoa."""
    r = await client.get("/api/faculties")
    fac = r.json()[0]
    for key in ("id", "name", "short_name", "section", "count"):
        assert key in fac, f"Faculty thiếu trường '{key}'"


async def test_list_courses_public(client):
    """GET /api/courses không cần token → 200 + list > 100 (migration seed sẵn danh mục thật)."""
    r = await client.get("/api/courses")
    assert r.status_code == 200
    courses = r.json()
    assert isinstance(courses, list)
    assert len(courses) > 100, f"Chỉ {len(courses)} môn — migration chưa seed đủ danh mục?"


async def test_courses_co_du_truong(client):
    """Mỗi course phải có đủ trường FE cần: id, name, faculty_id, tags, docs, docs_by_faculty."""
    r = await client.get("/api/courses")
    course = r.json()[0]
    for key in ("id", "name", "faculty_id", "tags", "docs", "docs_by_faculty"):
        assert key in course, f"Course thiếu trường '{key}'"
    assert isinstance(course["tags"], list)
    assert isinstance(course["docs"], int)
    assert isinstance(course["docs_by_faculty"], dict)


# ── Môn hiện ở mọi khoa có học nó (migration 078) ─────────────────────────────


async def test_courses_faculty_ids_chua_khoa_phu_trach(client):
    """faculty_ids = khoa phụ trách ∪ khoa của các ngành học môn. Thiếu khoa phụ trách = môn biến mất
    khỏi chính tab của nó (FE lọc tab theo faculty_ids)."""
    courses = (await client.get("/api/courses")).json()
    for c in courses:
        assert c["faculty_id"] in c["faculty_ids"], c["id"]
        assert c["faculty_ids"] == sorted(set(c["faculty_ids"])), c["id"]


async def test_mon_nganh_khoa_khac_hien_o_ca_hai_khoa(client):
    """Xác suất thống kê (khoa phụ trách Toán) có trong khung các ngành Hóa ⇒ hiện ở cả tab Hóa. Chỉ kiểm hai khoa
    này có mặt: các khoa nạp sau (Vật lý, Môi trường, Địa lí…) cũng học MAT1101 nên danh sách còn dài thêm."""
    by_id = {c["id"]: c for c in (await client.get("/api/courses")).json()}
    assert by_id["xstk"]["faculty_id"] == "toan-co-tin"
    assert {"hoa-hoc", "toan-co-tin"} <= set(by_id["xstk"]["faculty_ids"])


async def test_mon_khoi_chung_khung_hoa_thuoc_khoa_chung(client):
    """6 mã khối chung của khung Hóa (local_077 gán nhầm hoa-hoc) là môn chung: hiện ở tab Chung và được
    chèn vào mọi tab khoa như các môn chung khác."""
    by_id = {c["code"]: c for c in (await client.get("/api/courses")).json()}
    for code in ("INM1000", "GEO1050", "PHY1070", "MAT1060", "PHY1020", "FLF1109"):
        assert by_id[code]["faculty_id"] == "chung", code
        assert by_id[code]["faculty_ids"] == ["chung"], code


async def test_mon_gan_nganh_chung_deu_thuoc_khoa_chung(conn):
    """Môn khối chung (ngành 'chung') của khoa nào cũng phải thuộc khoa 'chung'. Lệch thì môn hiện ở tab
    Chung nhưng không được chèn vào các tab khoa khác."""
    stray = await conn.fetch(
        "SELECT c.code FROM course_majors cm JOIN courses c ON c.id = cm.course_id "
        "WHERE cm.major = 'chung' AND c.faculty_id <> 'chung'"
    )
    assert [r["code"] for r in stray] == []


async def test_moi_nganh_deu_co_khoa(conn):
    """majors.faculty_id NOT NULL: ngành thiếu khoa thì môn của nó không hiện ở tab khoa nào."""
    nullable = await conn.fetchval(
        "SELECT is_nullable FROM information_schema.columns "
        "WHERE table_name = 'majors' AND column_name = 'faculty_id'"
    )
    assert nullable == "NO"


async def test_faculties_count_khop_faculty_ids(client):
    """Số môn ở sidebar = số môn hiện trong tab (không tính môn chung — FE tự cộng phần đó vào mỗi
    khoa; đếm ở đây nữa là thành 2 lần)."""
    courses = (await client.get("/api/courses")).json()
    for f in (await client.get("/api/faculties")).json():
        expected = sum(
            1 for c in courses
            if f["id"] in c["faculty_ids"] and (f["id"] == "chung" or c["faculty_id"] != "chung")
        )
        assert f["count"] == expected, f["id"]


# ── Kho tài liệu theo khoa (migration 079) ─────────────────────────────────────


async def test_docs_by_faculty_khop_danh_sach_tung_kho(client, conn):
    """Số trên thẻ môn của mỗi tab = số tài liệu trang môn hiện ở kho khoa đó. xstk có hai kho (Toán phụ
    trách, Hóa có học); khoá thiếu nghĩa là kho rỗng."""
    doc_ids = []
    for i, faculty in enumerate(("hoa-hoc", "toan-co-tin", "toan-co-tin", None)):
        doc_ids.append(await conn.fetchval(
            "INSERT INTO documents (course_id, doc_type, file_name, faculty_id) "
            "VALUES ('xstk', 'exam', $1, $2) RETURNING id",
            f"pool_count_{i}.pdf", faculty,
        ))
    try:
        courses = (await client.get("/api/courses")).json()
        for c in courses:
            assert set(c["docs_by_faculty"]) <= set(c["faculty_ids"]), c["id"]
        xstk = next(c for c in courses if c["id"] == "xstk")
        assert xstk["docs_by_faculty"].get("hoa-hoc", 0) >= 1
        assert xstk["docs_by_faculty"].get("toan-co-tin", 0) >= 3
        for faculty in xstk["faculty_ids"]:
            listed = (await client.get("/api/courses/xstk/documents", params={"faculty": faculty})).json()
            assert xstk["docs_by_faculty"].get(faculty, 0) == len(listed), faculty
    finally:
        await conn.execute("DELETE FROM documents WHERE id = ANY($1::uuid[])", doc_ids)


async def test_moi_tai_lieu_nam_trong_kho_xem_duoc(conn):
    """Bất biến của 079: khoa của tài liệu/bộ là một khoa có học môn của nó. Lệch thì tài liệu không hiện
    ở kho nào (vd đổi khoa phụ trách hay bỏ ngành khỏi course_majors mà không chuyển kho kèm theo)."""
    for table in ("documents", "document_groups"):
        stray = await conn.fetchval(
            f"SELECT COUNT(*) FROM {table} t WHERE document_faculty(t.course_id, t.faculty_id) <> t.faculty_id"
        )
        assert stray == 0, table


# ── Khoa/môn ẩn "Ngoài danh mục" (migration 089) ──────────────────────────────


async def test_faculties_khong_tra_khoa_an(client, conn):
    """Khoa ẩn có trong DB nhưng không lên thanh bên; khoa nhóm 'Khác' (Ngoại ngữ) vẫn còn."""
    assert await conn.fetchval("SELECT section FROM faculties WHERE id = 'ngoai-danh-muc'") == "an"
    ids = {f["id"] for f in (await client.get("/api/faculties")).json()}
    assert "ngoai-danh-muc" not in ids
    assert "ngoai-ngu" in ids


async def test_courses_khong_tra_mon_khoa_an(client, conn):
    """Môn 'Ngoài danh mục' có trong DB nhưng không lên danh sách môn — form đăng, gợi ý môn và tab khoa
    đều đọc danh sách này, nên người dùng không chọn được nó."""
    assert await conn.fetchval("SELECT faculty_id FROM courses WHERE id = 'ngoai-danh-muc'") == "ngoai-danh-muc"
    courses = (await client.get("/api/courses")).json()
    assert not [c["id"] for c in courses if c["id"] == "ngoai-danh-muc" or c["faculty_id"] == "ngoai-danh-muc"]


# ── Ngành học (thẻ thông tin học tập, migration 092) ──────────────────────────


async def test_list_majors_public(client, conn):
    """GET /api/majors không cần token, bỏ ngành giả 'chung', mỗi ngành mang khoa của nó. Thiếu khoa = ô
    Ngành không lọc được theo Khoa; còn 'chung' = người dùng chọn được một ngành không ai học."""
    r = await client.get("/api/majors")
    assert r.status_code == 200
    majors = r.json()
    ids = {m["id"] for m in majors}
    assert "chung" not in ids
    expected = await conn.fetchval(
        "SELECT count(*) FROM majors m JOIN faculties f ON f.id = m.faculty_id "
        "WHERE m.id <> 'chung' AND f.section = 'khoa'"
    )
    assert len(majors) == expected >= 32
    for m in majors:
        assert set(m) == {"id", "name", "faculty_id"}
        assert m["faculty_id"] != "chung"
