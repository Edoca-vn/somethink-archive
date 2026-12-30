# -*- coding: utf-8 -*-
"""Các quyết định đã chốt cho đợt nạp danh mục môn từ khung bản web (curriculum/hus_web).

gen_catalog.py đọc file này; mọi luật ở README.md. Sửa một bảng ở đây là đổi quyết định cho MỌI đơn vị:
chạy lại `check all` rồi `merge` + `sql` cho các đơn vị bị ảnh hưởng. Quyết định riêng một đơn vị nằm ở
`curriculum/catalog/<đơn vị>/config.py`.
"""

# Commit của main mà baseline.json được chụp từ đó (DB test dựng thuần migration ≤ 079).
BASELINE_SOURCE_SHA = "2e995d00769d3fc3ac839355651337ccab640e0c"
BASELINE_FINGERPRINT = "69ecc35bb7f29472ca63031cdd3b311e"
BASELINE_COURSE_COUNT = 464

COMMON_MAJOR = "chung"        # ngành giả "Khối kiến thức chung"
COMMON_FACULTY = "chung"      # khoa của mọi môn khối chung
COMMON_SECTIONS = ("I", "II")  # khối I/II của file khung -> chỉ gắn ngành `chung`

# Đơn vị nạp, theo thứ tự số migration. kind: `faculty` = nạp cả khoa (mã có sẵn được thêm ngành);
# `extras` = khoa đã nạp từ bản PDF, chỉ thêm mã mới và ngành của chính các mã mới đó.
# majors: (thư mục ngành trong curriculum/hus_web/<khoa>/, id ngành), theo thứ tự hiển thị.
UNITS = [
    {"id": "toan-web", "faculty": "toan-co-tin", "migration": 80, "kind": "extras", "prefix": "g-toan-",
     "majors": [("toan-hoc", "TH"), ("toan-tin", "TT"), ("khoa-hoc-may-tinh-va-thong-tin", "KHMT"),
                ("khoa-hoc-du-lieu", "KHDL")]},
    {"id": "hoa-web", "faculty": "hoa-hoc", "migration": 81, "kind": "extras", "prefix": "g-hoa-",
     "majors": [("hoa-hoc", "HH"), ("cong-nghe-ki-thuat-hoa-hoc", "CNHH"), ("hoa-duoc", "HD")]},
    {"id": "vat-ly", "faculty": "vat-ly", "migration": 82, "kind": "faculty", "prefix": "g-vl-",
     "majors": [("vat-li-hoc", "VLH"), ("khoa-hoc-vat-lieu", "KHVL"), ("cong-nghe-ki-thuat-hat-nhan", "CNKTHN"),
                ("ky-thuat-dien-tu-va-tin-hoc", "KTDTTH"), ("cong-nghe-ban-dan", "CNBD")]},
    {"id": "sinh-hoc", "faculty": "sinh-hoc", "migration": 83, "kind": "faculty", "prefix": "g-sinh-",
     "majors": [("sinh-hoc", "SH"), ("cong-nghe-sinh-hoc", "CNSH"), ("sinh-duoc-hoc", "SDH")]},
    {"id": "kttv-hd", "faculty": "kttv-hd", "migration": 84, "kind": "faculty", "prefix": "g-kttv-",
     "majors": [("khi-tuong-va-khi-hau-hoc", "KTKHH"), ("hai-duong-hoc", "HDH"),
                ("tai-nguyen-va-moi-truong-nuoc", "TNMTN")]},
    {"id": "moi-truong", "faculty": "moi-truong", "migration": 85, "kind": "faculty", "prefix": "g-mt-",
     "majors": [("khoa-hoc-moi-truong", "KHMTR"), ("cong-nghe-ki-thuat-moi-truong", "CNKTMT"),
                ("khoa-hoc-va-cong-nghe-thuc-pham", "KHCNTP"), ("moi-truong-suc-khoe-va-an-toan", "MTSKAT")]},
    {"id": "dia-li", "faculty": "dia-li", "migration": 86, "kind": "faculty", "prefix": "g-dl-",
     "majors": [("dia-ly-tu-nhien", "DLTN"), ("khoa-hoc-thong-tin-dia-khong-gian", "KHTTDKG"),
                ("quan-li-dat-dai", "QLDD"), ("quan-ly-phat-trien-do-thi-va-bat-dong-san", "QLPTDT")]},
    {"id": "dia-chat", "faculty": "dia-chat", "migration": 87, "kind": "faculty", "prefix": "g-dc-",
     "majors": [("dia-chat-hoc", "DCH"), ("quan-ly-tai-nguyen-va-moi-truong", "QLTNMT")]},
]

# 21 ngành mới: id -> (tên đầy đủ, nhãn hậu tố, sort_order). Khoa của ngành = khoa của đơn vị chứa nó.
NEW_MAJORS = {
    "VLH": ("Vật lý học", "Vật lý học", 12),
    "KHVL": ("Khoa học vật liệu", "Khoa học vật liệu", 13),
    "CNKTHN": ("Công nghệ kỹ thuật hạt nhân", "CNKT hạt nhân", 14),
    "KTDTTH": ("Kỹ thuật điện tử và tin học", "KT điện tử và tin học", 15),
    "CNBD": ("Công nghệ bán dẫn", "Công nghệ bán dẫn", 16),
    "SH": ("Sinh học", "Sinh học", 17),
    "CNSH": ("Công nghệ sinh học", "Công nghệ sinh học", 18),
    "SDH": ("Sinh dược học", "Sinh dược học", 19),
    "KTKHH": ("Khí tượng và khí hậu học", "Khí tượng", 20),
    "HDH": ("Hải dương học", "Hải dương học", 21),
    "TNMTN": ("Tài nguyên và môi trường nước", "Tài nguyên nước", 22),
    "KHMTR": ("Khoa học môi trường", "Khoa học môi trường", 23),
    "CNKTMT": ("Công nghệ kỹ thuật môi trường", "CNKT môi trường", 24),
    "KHCNTP": ("Khoa học và công nghệ thực phẩm", "Công nghệ thực phẩm", 25),
    "MTSKAT": ("Môi trường, sức khỏe và an toàn", "MT, sức khỏe và an toàn", 26),
    "DLTN": ("Địa lý tự nhiên", "Địa lý tự nhiên", 27),
    "KHTTDKG": ("Khoa học thông tin địa không gian", "Thông tin địa không gian", 28),
    "QLDD": ("Quản lý đất đai", "Quản lý đất đai", 29),
    "QLPTDT": ("Quản lý phát triển đô thị và bất động sản", "Đô thị và bất động sản", 30),
    "DCH": ("Địa chất học", "Địa chất học", 31),
    "QLTNMT": ("Quản lý tài nguyên và môi trường", "Quản lý TN&MT", 32),
}

# Nhãn hậu tố của ngành đã có trong DB. Hóa: PROGRAMS của curriculum/kct_hoa/gen_kct_hoa_v2.py.
# Toán: theo tên môn có sẵn ("Giải tích 1 (KHMT/KHDL)", "Toán rời rạc (Toán học)", "Giải tích 3 (TN)").
EXISTING_MAJOR_LABELS = {
    "TH": "Toán học",
    "THTN": "TN",
    "TT": "Toán Tin",
    "KHMT": "KHMT",
    "KHDL": "KHDL",
    "HH": "Hóa học",
    "CNHH": "CNKT Hóa học",
    "CNHH_CLC": "CLC",
    "HD": "Hóa dược",
    "HHTN": "Tài năng",
    "HHTT": "Tiên tiến",
}

# Nhãn ngành nhận ra trong ngoặc cuối tên môn CÓ SẴN: "(KHMT/KHDL)", "(Hóa học, Tài năng)" bị bỏ khi lấy
# tên trần; ngoặc chứa thứ khác giữ nguyên (vd "(EN)"). = nhãn hậu tố của mọi ngành ở trên + 3 nhãn chỉ gặp
# trong tên môn có sẵn của khoa Toán. check kiểm tập này phủ mọi nhãn ở NEW_MAJORS/EXISTING_MAJOR_LABELS.
BASELINE_ONLY_LABELS = ("Khoa học dữ liệu", "Khoa học máy tính", "Toán học Tài năng")
KNOWN_SUFFIX_LABELS = sorted(
    {label for _name, label, _order in NEW_MAJORS.values()}
    | set(EXISTING_MAJOR_LABELS.values())
    | set(BASELINE_ONLY_LABELS)
)

# Nhóm nền được phép nối liên khoa (luật 8): mã mới có tên trần trùng khít tên trần một thành viên thì vào
# nhóm. Cả 16 nhóm đều có trong baseline (check kiểm).
BASE_GROUPS = (
    "g-gt1", "g-gt2", "g-gt3", "g-dstt", "g-dstt1", "g-dstt2", "g-ptvp", "g-xstk", "g-lt-python", "g-thcs",
    "g-vldc1", "g-vldc2", "g-khtdss", "g-nmiot", "g-nmrobotic", "g-nmptdl",
)

# Mã mới dùng ở >= 2 đơn vị: chủ = đơn vị có số migration nhỏ nhất. `check all` tự tính và so với bảng này.
SHARED_OWNERS = {
    "CHE1057": "sinh-hoc",
    "CHE1080": "vat-ly",
    "CHE1081": "sinh-hoc",
    "EVS1110": "moi-truong",
    "GLO3111": "dia-li",
}

# Mã mới ở khối I/II (khoa `chung`): mã -> (tên, nhóm). `check all` tự tính và so với bảng này.
CHUNG_CODES = {
    "INM1001": ("Tin học cơ sở", "g-thcs"),
}

# Mã mới vào nhóm có sẵn có thành viên khoa khác (nhóm nền, hoặc qua tập cùng tên trong tab). `check all` so
# bảng này với kết quả tính. CHE1021 (Sinh học, CNSH) không có trong danh sách dự kiến ban đầu: luật tab bắt vì
# ngành Sinh dược học dùng CHE1058 (khoa Hóa, nhóm g-hoa-thuc-tap-hoa-hoc-phan-tich) cùng tên.
EXPECTED_CROSS_JOINS = {
    "CHE1021": "g-hoa-thuc-tap-hoa-hoc-phan-tich",
    "INM1001": "g-thcs",
    "MAT1090E": "g-dstt",
    "MAT1192": "g-gt2",
    "PHY1106": "g-dstt",
    "PHY1107": "g-gt1",
    "PHY1108": "g-gt2",
    "PHY1109": "g-xstk",
    "PHY1303": "g-lt-python",
}

# Sửa mã in sai, theo (thư mục ngành, mã in) -> mã đúng. Áp vào cột mã học phần; check đếm cả số lần mã
# in sai xuất hiện ở cột Tiên quyết (cột này không nạp vào DB). Sửa nào không trúng chỗ nào thì check lỗi.
# GE02059, MAT3507MAT2323 (KNOWN_SOURCE_ERRORS của check_kct.py) chỉ nằm ở cột Tiên quyết: bỏ qua.
CODE_FIXES = {
    ("cong-nghe-ki-thuat-moi-truong", "G304E"): "EVS3402E",
    ("khoa-hoc-thong-tin-dia-khong-gian", "PHI1106"): "PHI1006",
    ("quan-li-dat-dai", "PHI1106"): "PHI1006",
    ("quan-ly-phat-trien-do-thi-va-bat-dong-san", "PHI1106"): "PHI1006",
    ("cong-nghe-ki-thuat-hoa-hoc", "CHE1079E"): "CHE1079",
    ("cong-nghe-ki-thuat-hoa-hoc", "CHE3045E"): "CHE3045",
}

# Chính tả tên môn (mọi đơn vị), áp theo thứ tự: (mẫu regex, thay bằng). Nhóm đầu là các từ như
# gen_kct_hoa_v2.py; nhóm sau dời dấu thanh kiểu cũ sang kiểu mới, CHỈ ở vần mở cuối từ (oẻ -> ỏe, uỷ -> ủy;
# không đụng "quý", "hoàn", "toán", "khoáng"). check in số tên nguồn mỗi luật đổi; luật không đổi tên nào trong
# mọi nguồn thì bỏ khỏi bảng (check báo lỗi). Đã bỏ vì 0 tên (đo 10/10/2026 trên 28 file khung): \bkhoá\b,
# \bKí\b, \bkí\b, và oá oà oả oã oạ oé oè oẽ oẹ uý uỳ uỹ uỵ ở cuối từ (mọi "hoá"/"Khoá" đã do luật từ bắt trước).
SPELLING_FIXES = [
    (r"\bHoá\b", "Hóa"),
    (r"\bhoá\b", "hóa"),
    (r"\bKhoá\b", "Khóa"),
    (r"\bKĩ\b", "Kỹ"),
    (r"\bkĩ\b", "kỹ"),
    (r"\bLí\b", "Lý"),
    (r"\blí\b", "lý"),
    (r"oẻ\b", "ỏe"),
    (r"(?<![qQ])uỷ\b", "ủy"),
]
