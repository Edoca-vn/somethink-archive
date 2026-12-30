"""
Thang chấm điểm đóng góp — MỘT PHỄU DUY NHẤT cho cả đường xem trước lẫn đường cấp thật (Đợt 11,
09/09/2026). Thuần: không chạm DB, không đọc đồng hồ (mọi hàm nhận mốc thời gian tường minh).

CÚ LẬT CỦA ĐỢT NÀY: trước đây `contribution_reward.quyet_dinh_thuong` LÀ NGƯỜI QUYẾT — một cây điều
kiện cứng chọn thẳng ra 50.000 / 10.000 / 0 và admin không sửa được. Từ nay hệ thống chỉ GỢI Ý: mỗi
trục cho một điểm 0..1, gộp theo trọng số, rồi scale về thang token. Admin tick/bỏ tick từng nhãn và
nhập mức thực cấp; con số ở đây chỉ là đề xuất.

    diem    = (w1·s1 + w2·s2 + w3·s3 + w4·s4) × (0 nếu dính bộ chặn, ngược lại 1)
    de_xuat = lam_tron_xuong_nghin(min(diem, 1) × MAX_TOKENS)

Hai mốc lịch sử phải tái tạo ĐÚNG (khoá lại ở tests/unit/test_reward_rubric.py):
  · đề mới, ảnh rõ ràng, OCR gần như không phải sửa → 1,00 → 50.000
  · trùng trong 24h, ảnh rõ ràng                    → 0,20 → 10.000
    (bản trùng KHÔNG duyệt OCR nên mất trắng trục 3 — xem dòng `s3` trong `tinh_diem`)

🚨 "Trùng ngoài 24h" là BỘ CHẶN (nhân toàn bộ với 0), KHÔNG phải điểm 0 của trục độ mới. Đặt nhầm chỗ
thì tài liệu đó vẫn ăn điểm trục chất lượng + metadata và ra đúng 10.000 — y hệt bản trùng trong cửa
sổ, tức là xoá sạch ý nghĩa của cửa sổ 24h.

🚨 Số trong file này là MỨC TẠM. Chốt CẤU TRÚC trước, hiệu chỉnh sau khi chạy thật (quyết định người
dùng 09/09/2026). Mọi trọng số đều env-hoá đúng nếp `CONTRIB_REWARD_*`/`NGAN_SACH_*`: đổi số là sửa
.env rồi restart, không phải deploy lại code.

══ ĐỢT 19 (17/09/2026): GIÁO TRÌNH, SLIDES, NOTES/CODE, LINK ══════════════════════════════════════════
Thang đề thi ở trên GIỮ NGUYÊN từng dòng. Mỗi loại mới có catalog riêng (`MATERIAL_CATALOG` cho book và
slides, `NOTE_CATALOG`, `LINK_CATALOG`) và dùng chung một bộ chấm nhỏ (`_score_catalog`):

    diem = Σ trọng số × điểm trục "chọn một"  ×  tích hệ số trục `giam`   (0 nếu dính nhãn chặn)

  · Giáo trình/slides: độ mới 0,5 (máy) + chất lượng bản tài liệu 0,5 (admin); trần MỖI PHẦN 20.000.
    "Chia nhỏ bất thường" nhân CẢ điểm với 0,5. Không có trục OCR, không so trùng nội dung.
  · Notes/code và link: độ mới trọng số 0 (chỉ để chặn bản đã có trong kho) + giá trị 1,0 (ba mức admin
    chọn); trần 10.000.
  · Độ mới của các loại mới KHÔNG có cửa sổ 24h: đăng sau bản đã có trong kho là "đã có trong kho", chặn.

🚨 MỌI LOẠI DÙNG CHUNG MỘT KHÔNG GIAN MÃ NHÃN. Sổ thưởng chỉ lưu mã, và trang "Đóng góp của tôi" dịch mã
bằng một bảng duy nhất. Nhãn có mặt ở nhiều catalog (`ngoai_pham_vi_thuong`, `chua_co_trong_kho`…) phải là
CÙNG MỘT ĐỐI TƯỢNG định nghĩa — vòng dựng bảng báo lỗi ngay lúc import nếu hai định nghĩa khác nhau mang
cùng một mã. Loại `other` vẫn không có thang: không đề xuất, không đòi lý do, trần `MAX_TOKENS`.
"""
import os
from datetime import date, datetime
from typing import Optional

from . import academic_year
from .labeling import EXAM_TYPES, norm_text

# ── Trọng số bốn trục ─────────────────────────────────────────────────────────
# Cộng lại đúng 1,00 — điều kiện để "đề mới hoàn hảo" ra tròn MAX_TOKENS. Đổi một số thì phải đổi số
# khác cho tổng vẫn là 1, nếu không mốc 50.000 hoặc không bao giờ đạt tới, hoặc đạt quá sớm rồi bị
# `min(diem, 1)` cắt phẳng làm mọi tài liệu tốt trông giống hệt nhau.
W_DO_MOI     = float(os.getenv("CONTRIB_W_DO_MOI",     "0.45"))
W_CHAT_LUONG = float(os.getenv("CONTRIB_W_CHAT_LUONG", "0.15"))
W_OCR        = float(os.getenv("CONTRIB_W_OCR",        "0.35"))
W_METADATA   = float(os.getenv("CONTRIB_W_METADATA",   "0.05"))

# Trần thưởng một ĐỀ THI (và của loại `other`, loại chưa có thang). Cũng là TRẦN CỨNG của ô nhập tay bên
# admin: sổ thưởng append-only và không có đường hạ mức, nên đây là lưới DUY NHẤT chặn lỗi gõ thừa một
# số 0. Từ Đợt 19 mỗi loại có trần riêng — đọc qua `max_tokens(doc_type)`, đừng đọc thẳng hằng này.
MAX_TOKENS = int(os.getenv("CONTRIB_REWARD_MAX_TOKENS", "50000"))

# ── Đợt 19: số tạm của giáo trình/slides và notes/link ────────────────────────
# Trần giáo trình/slides tính cho MỖI PHẦN (một chương, một bài). Hai trọng số cộng lại đúng 1,00 — cùng
# lý do với bốn trọng số đề thi ở trên.
BOOK_SLIDES_MAX_TOKENS = int(os.getenv("CONTRIB_BOOK_SLIDES_MAX_TOKENS", "20000"))
BOOK_SLIDES_W_DO_MOI = float(os.getenv("CONTRIB_BOOK_SLIDES_W_DO_MOI", "0.5"))
BOOK_SLIDES_W_CHAT_LUONG = float(os.getenv("CONTRIB_BOOK_SLIDES_W_CHAT_LUONG", "0.5"))
# Hệ số của nhãn "chia nhỏ bất thường" — nhân vào CẢ điểm, không vào một trục.
BOOK_SLIDES_SPLIT_FACTOR = float(os.getenv("CONTRIB_BOOK_SLIDES_HE_SO_CHIA_NHO", "0.5"))
NOTE_LINK_MAX_TOKENS = int(os.getenv("CONTRIB_NOTE_LINK_MAX_TOKENS", "10000"))

# Cửa sổ tính từ `uploaded_at` của bản GỐC. Trong cửa sổ → bản trùng vẫn còn điểm ở các trục khác;
# ngoài cửa sổ → bộ chặn, về 0.
# 🚨 TẠM thật — cùng tinh thần SUSPECT_THRESHOLD (app/dedup.py) / MATCH_THRESHOLD (app/school_check.py):
# cần soi phân bố thời gian thật (gốc → bản trùng) trước khi chốt số chính thức.
REWARD_DUPLICATE_WINDOW_HOURS = int(os.getenv("CONTRIB_REWARD_DUPLICATE_WINDOW_HOURS", "24"))

# ── Mã trục ───────────────────────────────────────────────────────────────────
TRUC_DO_MOI     = "do_moi"
TRUC_CHAT_LUONG = "chat_luong"
TRUC_OCR        = "ocr"
TRUC_METADATA   = "metadata"
TRUC_CHAN       = "chan"
# Đợt 19. Giá trị là mã trục ghi trong payload cho frontend, nên theo từ vựng sẵn có.
AXIS_REDUCTION  = "giam"       # nhãn nhân CẢ điểm với một hệ số (giáo trình/slides)
AXIS_VALUE      = "gia_tri"    # mức hữu ích admin chọn (notes/code, link)

# ── Bộ chặn (nhân toàn bộ điểm với 0) ─────────────────────────────────────────
# `trung_ngoai_24h` là tag DUY NHẤT ở đây được máy tự tick; bốn tag còn lại chỉ admin tick được, vì
# không tín hiệu nào của hệ thống đủ tin để tự kết luận.
#
# 🚨 `trung_ngoai_24h` HIỆN ở trục độ mới (10/09/2026) nhưng CHẶN từ đây. Đừng rút nó khỏi tập này
# cho "gọn": nó là một trong ba đáp án loại trừ nhau của câu hỏi độ mới nên phải đứng chung hàng với
# hai đáp án kia, còn hệ quả của nó thì lớn hơn hẳn một trục — xem `TAG_CATALOG` và
# `test_trung_ngoai_24h_ra_0_chu_khong_ra_10000`.
TAGS_CHAN = {
    "trung_ngoai_24h",
    "khong_phai_hus",
    "khong_phai_de_that",
    "gop_nhieu_de_khong_tuan_thu_a3",
    "ngoai_pham_vi_thuong",
}

# Tag trùng lặp — gọi tên vì nó điều khiển CÙNG LÚC ba thứ: điểm trục độ mới, việc có phải duyệt OCR
# trước khi phê duyệt không, và (khi admin bấm x) NHÃN CỤM `documents.duplicate_group_id`.
TAGS_TRUNG = {"trung_trong_24h", "trung_ngoai_24h"}

# Ba đáp án LOẠI TRỪ NHAU của trục độ mới. Từ Đợt 12 trục này KHÔNG tick được nữa: nó SUY RA từ CỤM
# TRÙNG (`documents.duplicate_group_id`), mà cụm đó thì admin điều khiển bằng danh sách "Tài liệu
# trùng" (nút + gộp vào, nút Tách khỏi cụm). Hai đường điều khiển cho cùng một sự thật sẽ lệch nhau —
# routes/admin.py BỎ nguyên bộ này khỏi tag client gửi lên rồi tính lại bằng `tag_do_moi`.
TAGS_DO_MOI = TAGS_TRUNG | {"moi"}

# Ba mức của trục OCR (Đợt 17). Gọi tên vì routes/admin.py BỎ cả bộ này khỏi tag của một bản trùng:
# bản trùng không duyệt OCR, nên nhãn OCR đi kèm nó chỉ là tàn dư từ lúc admin chưa gộp vào cụm — để
# lại thì sổ thưởng ghi một lời nhận xét về công sửa không hề xảy ra.
TAGS_OCR = {"ocr_gan_nhu_khong_sua", "ocr_sua_it", "ocr_sua_nhieu"}

# ── Nhãn dùng chung giữa các catalog (Đợt 19) ─────────────────────────────────
# 🚨 Mỗi nhãn dưới đây là MỘT đối tượng, đặt vào nhiều catalog bằng tham chiếu. Chép thành dict mới ở
# từng catalog là hai định nghĩa cho một mã trong sổ thưởng, và vòng dựng bảng sẽ báo lỗi lúc import.

# Tách ra từ trục "Chặn thưởng" của đề thi, nội dung KHÔNG đổi một chữ.
TAG_OUT_OF_REWARD_SCOPE = {
    "key": "ngoai_pham_vi_thuong", "nhan": "Ngoài phạm vi thưởng", "diem": 0.0,
    "nhan_nguoi_dong_gop": "Nằm ngoài phạm vi thưởng",
    "mo_ta_nguoi_dong_gop": "Tài liệu hữu ích và vẫn được giữ lại, nhưng không thuộc nhóm "
                            "được thưởng quota trong đợt này.",
}

# Hai đáp án của trục độ mới cho các loại mới. KHÔNG có cửa sổ 24h (quyết định 17/09/2026): giáo trình,
# slides, notes, link không có chuyện hai người cùng chụp một tờ đề trong giờ thi.
TAG_NEW_TO_LIBRARY = {
    "key": "chua_co_trong_kho", "nhan": "Chưa có trong kho", "diem": 1.0,
    # 🚨 "Không tìm thấy", KHÔNG phải "xác nhận mới": nội dung giáo trình/slides chưa được so, máy chỉ
    # bắt trùng tệp, trùng link và cụm do admin gộp tay.
    "mo_ta": "Máy không tìm thấy bản trùng nào (trùng tệp, trùng link, hoặc admin gộp bằng nút +). "
             "KHÔNG phải lời khẳng định đây là tài liệu mới — nội dung chưa được so.",
    "nhan_nguoi_dong_gop": "Tài liệu mới",
    "mo_ta_nguoi_dong_gop": "Hệ thống không tìm thấy bản nào trùng với tài liệu này trong kho.",
}
TAG_ALREADY_IN_LIBRARY = {
    "key": "da_co_trong_kho", "nhan": "Đã có trong kho", "diem": 0.0,
    # Đợt 19.1: bản đã gỡ khi CHƯA TỪNG được duyệt (chủ tự gỡ lúc chờ, bị từ chối ngay) không tính —
    # xem routes/admin.py::_freshness_anchor.
    "mo_ta": "Máy tick sẵn. Cùng tệp hoặc cùng link với một tài liệu đăng trước còn trong kho hoặc từng "
             "được duyệt — kể cả bản đã gỡ sau đó, khác môn. Nhãn này CHẶN toàn bộ điểm.",
    "nhan_nguoi_dong_gop": "Tài liệu đã có trong kho",
    "mo_ta_nguoi_dong_gop": "Tài liệu vẫn được nhận và vẫn hữu ích cho kho, nhưng phần thưởng dành "
                            "cho bản được đóng góp trước.",
}
TAG_NOT_STUDY_MATERIAL = {
    "key": "khong_phai_tai_lieu_hoc_tap", "nhan": "Không phải tài liệu học tập", "diem": 0.0,
    "mo_ta": "Quảng cáo, tài liệu không liên quan tới môn học, tệp rác.",
    "nhan_nguoi_dong_gop": "Không phải tài liệu học tập",
    "mo_ta_nguoi_dong_gop": "Tài liệu vẫn được giữ lại, nhưng chương trình thưởng chỉ áp dụng cho "
                            "tài liệu phục vụ việc học.",
}

TAG_CATALOG = [
    {
        "key": TRUC_DO_MOI,
        "nhan": "Độ mới",
        "trong_so": W_DO_MOI,
        "kieu": "chon_mot",
        "ai_tick": "may",
        "mo_ta": "Máy tick sẵn từ kết quả so trùng (app/dedup.py). Admin bỏ tick nghi trùng là xác "
                 "nhận đây KHÔNG phải bản trùng — con trỏ trùng cũng được gỡ theo.",
        # BA ĐÁP ÁN LOẠI TRỪ NHAU của cùng một câu hỏi: bản này mới, trùng trong cửa sổ, hay trùng
        # ngoài cửa sổ. Trước 10/09/2026 đáp án thứ ba bị đẩy sang trục `chan`, mà luật "chọn một" chỉ
        # với tới các ô trong CÙNG một trục — nên bỏ tick nó là hàng này rỗng thay vì chuyển trạng
        # thái, và admin bật được đồng thời "Đề mới" lẫn "Trùng ngoài 24h".
        #
        # 🚨 `trung_ngoai_24h` đứng ở đây nhưng KHÔNG chặn từ đây: `TAGS_CHAN` mới là nơi quyết định.
        # Chỉ cho nó 0 điểm của trục này thôi thì tài liệu VẪN ăn trọn ba trục kia (0,15 + 0,35 + 0,05)
        # và ra 27.000 token, xoá sạch ý nghĩa cửa sổ 24h — đúng cái bẫy mà
        # `test_trung_ngoai_24h_ra_0_chu_khong_ra_10000` khoá lại.
        "tags": [
            {"key": "moi", "nhan": "Đề mới", "diem": 1.0,
             "mo_ta": "Máy không tìm thấy bản trùng nào. KHÔNG phải lời khẳng định đây là đề mới.",
             # 🚨 Câu này phải nói "không tìm thấy", KHÔNG phải "xác nhận đây là đề mới": ba lỗ thoát
             # lưới dedup (chụp xấu cố ý, đề ngắn dưới MIN_SHINGLES, hai bản đăng song song) vẫn còn.
             "nhan_nguoi_dong_gop": "Đề mới",
             "mo_ta_nguoi_dong_gop": "Hệ thống không tìm thấy bản nào trùng với đề này trong kho."},
            {"key": "trung_trong_24h", "nhan": "Trùng đề, nộp trong 24h", "diem": 0.0,
             "mo_ta": "Cùng nội dung với một đề đã có, nhưng nộp sát bản gốc.",
             "nhan_nguoi_dong_gop": "Đã có người đóng góp tài liệu này trong 24h trước",
             "mo_ta_nguoi_dong_gop": "Đề này cùng nội dung với một bản đã có trong kho, nhưng bạn "
                                     "nộp trong vòng 24 giờ kể từ bản đầu tiên nên vẫn được thưởng."},
            {"key": "trung_ngoai_24h", "nhan": "Trùng đề, ngoài 24h", "diem": 0.0,
             "mo_ta": "Máy tick sẵn. Cày lại kho cũ thì không còn thưởng — nhãn này CHẶN toàn bộ "
                      "điểm, không chỉ trục độ mới.",
             "nhan_nguoi_dong_gop": "Đã có người đóng góp tài liệu này quá 24h trước",
             "mo_ta_nguoi_dong_gop": "Tài liệu vẫn được nhận và vẫn hữu ích cho kho, nhưng phần "
                                     "thưởng dành cho các bản được nộp sớm hơn."},
        ],
        "bo_nghia": [
            {"key": "de_cu", "nhan": "Đề cũ (ngoài cửa sổ năm học)", "he_so": 0.5,
             "mo_ta": "Năm học nằm ngoài cửa sổ năm gần nhất — vẫn nhận, chỉ còn nửa điểm trục này.",
             "nhan_nguoi_dong_gop": "Năm học cũ",
             "mo_ta_nguoi_dong_gop": "Năm học của đề nằm ngoài các năm gần nhất. Vẫn được nhận, "
                                     "mức thưởng thấp hơn."},
        ],
        "ghi_chu": [],
    },
    {
        "key": TRUC_CHAT_LUONG,
        "nhan": "Chất lượng tài liệu",
        "trong_so": W_CHAT_LUONG,
        "kieu": "chon_mot",
        "ai_tick": "admin",
        "mo_ta": "Máy KHÔNG đoán trục này — admin nhìn ảnh mà tick. Chưa tick thì chưa có mức đề xuất.",
        "tags": [
            {"key": "ro_rang", "nhan": "Rõ ràng, đủ trang", "diem": 1.0,
             "nhan_nguoi_dong_gop": "Ảnh rõ, đủ trang",
             "mo_ta_nguoi_dong_gop": "Admin xem tài liệu và thấy ảnh đọc tốt, không thiếu trang nào."},
            {"key": "doc_duoc_nhung_kem", "nhan": "Đọc được nhưng mờ/nghiêng", "diem": 0.5,
             "nhan_nguoi_dong_gop": "Ảnh đọc được nhưng mờ hoặc nghiêng",
             "mo_ta_nguoi_dong_gop": "Chụp thẳng và đủ sáng hơn sẽ giúp nội dung được AI đọc chính "
                                     "xác hơn."},
            {"key": "cat_cup_thieu_trang", "nhan": "Cắt cúp, thiếu trang", "diem": 0.0,
             "nhan_nguoi_dong_gop": "Ảnh bị cắt cúp hoặc thiếu trang",
             "mo_ta_nguoi_dong_gop": "Một phần nội dung không nằm trong ảnh, hoặc tài liệu thiếu "
                                     "trang so với bản gốc."},
        ],
        "bo_nghia": [],
        "ghi_chu": [],
    },
    {
        "key": TRUC_OCR,
        "nhan": "Chất lượng OCR",
        "trong_so": W_OCR,
        "kieu": "chon_mot",
        "ai_tick": "admin",
        # Đợt 11 ĐO trục này từ công sửa ở trang duyệt OCR; Đợt 17 (15/09/2026) bỏ phép đo. Đo lại trên
        # 99 đề đã ký duyệt: một lượt Sửa bị tính cả block và tính hai lần, miễn trừ ảnh không đọc được
        # chưa miễn nổi một ký tự, công biên tập bị trừ như lỗi bản chụp, và cùng một kết quả ra điểm
        # khác nhau tuỳ admin bấm nút nào. Admin vừa đọc hết nội dung lúc duyệt nên tự chọn mức.
        #
        # 🚨 Muốn làm máy GỢI Ý nhãn thì đọc ghi chú Đợt 17 trong file lộ trình trước — đừng dựng lại
        # công thức cũ từ block reviews (app/ocr_quality.py chỉ còn giữ các mã trạng thái sign-off).
        #
        # `mo_ta` của trục in ngay dưới ba ô, sau trạng thái duyệt OCR — nên nó là HƯỚNG DẪN CHẤM, không
        # nhắc lại việc phải duyệt xong trước.
        "mo_ta": "Chỉ tính phần phải sửa vì bản chụp hoặc tờ giấy: mờ, nghiêng, bị che, chữ nháp viết "
                 "đè (chữ viết đè thì chấm nặng tay). Lỗi của công cụ trên bản in rõ — công thức, bảng "
                 "đọc sai — không tính.",
        # 🚨 Câu cho người đóng góp KHÔNG nói "OCR": họ không biết bước đó là gì, và thứ họ chỉnh được
        # là tấm ảnh — nên hai mức dưới đều kết bằng cùng một lời khuyên chụp ảnh.
        "tags": [
            {"key": "ocr_gan_nhu_khong_sua", "nhan": "Gần như không phải sửa", "diem": 1.0,
             "mo_ta": "Không phải sửa, hoặc chỉ sửa lặt vặt / lỗi công cụ trên bản in rõ.",
             "nhan_nguoi_dong_gop": "Nội dung nạp vào AI gần như nguyên vẹn",
             "mo_ta_nguoi_dong_gop": "Chữ trong tài liệu được AI đọc gần như chính xác, không phải "
                                     "chỉnh gì trước khi đưa vào kho."},
            {"key": "ocr_sua_it", "nhan": "Phải sửa một ít", "diem": 0.5,
             "mo_ta": "Vài đoạn phải sửa hoặc gõ lại vì bản chụp.",
             "nhan_nguoi_dong_gop": "Nội dung nạp vào AI phải chỉnh một phần",
             "mo_ta_nguoi_dong_gop": "Một số đoạn phải chỉnh tay trước khi đưa vào AI. Ảnh chụp "
                                     "thẳng, đủ sáng, không có chữ viết đè giúp nội dung được AI đọc "
                                     "chính xác hơn."},
            {"key": "ocr_sua_nhieu", "nhan": "Phải sửa nhiều", "diem": 0.0,
             "mo_ta": "Phần lớn phải sửa hoặc gõ lại vì bản chụp, hoặc có chữ nháp viết đè.",
             "nhan_nguoi_dong_gop": "Nội dung nạp vào AI phải chỉnh nhiều",
             "mo_ta_nguoi_dong_gop": "Phần lớn nội dung phải chỉnh tay hoặc gõ lại trước khi đưa vào "
                                     "AI. Ảnh chụp thẳng, đủ sáng, không có chữ viết đè giúp nội dung "
                                     "được AI đọc chính xác hơn."},
        ],
        "bo_nghia": [],
        "ghi_chu": [],
    },
    {
        "key": TRUC_METADATA,
        "nhan": "Metadata",
        "trong_so": W_METADATA,
        "kieu": "cong_don",
        "ai_tick": "may",
        "mo_ta": "Bắt đầu từ điểm đầy đủ rồi TRỪ theo từng lỗi. Trường được phép bỏ trống mà bỏ "
                 "trống thì không trừ — rất có thể thông tin đó không có trên tờ đề.",
        "tags": [
            {"key": "thieu_truong_bat_buoc", "nhan": "Thiếu trường bắt buộc", "diem": -1.0,
             "mo_ta": "Năm học / học kỳ / loại đề bỏ trống. Form có chặn, nhưng upload bằng tool thì "
                      "lọt (routes/documents.py::_parse_label nuốt lỗi mà vẫn cho tài liệu lên).",
             "nhan_nguoi_dong_gop": "Thiếu thông tin bắt buộc",
             "mo_ta_nguoi_dong_gop": "Năm học, học kỳ hoặc loại đề chưa được điền."},
            {"key": "sai_dinh_dang", "nhan": "Sai định dạng / sai enum", "diem": -0.7,
             "mo_ta": "Có điền nhưng không đọc được: 'HK1', 'N/A', '2025-2027'.",
             "nhan_nguoi_dong_gop": "Thông tin điền chưa đúng định dạng",
             "mo_ta_nguoi_dong_gop": "Có điền nhưng hệ thống không đọc được, ví dụ 'HK1' hay 'N/A'."},
            {"key": "ky_chua_dien_ra", "nhan": "Kỳ chưa diễn ra", "diem": -1.0,
             "mo_ta": "Khai một kỳ chưa xảy ra tính tới ngày nộp.",
             "nhan_nguoi_dong_gop": "Học kỳ khai chưa diễn ra",
             "mo_ta_nguoi_dong_gop": "Học kỳ được khai chưa xảy ra tính tới ngày bạn nộp tài liệu."},
        ],
        "bo_nghia": [],
        # `da_doi_goi_y_ai` xuống đây (10/09/2026). Nó trọng số 0, mà panel đã in sẵn ngay dưới trục
        # này dòng "Người đăng đã đổi: …" kèm TÊN TỪNG TRƯỜNG — tức ô tick nói ít hơn dòng chữ nằm
        # ngay cạnh nó, lại trông như một nút chấm điểm giữa ba nút trừ điểm thật.
        #
        # 🚨 Không xoá hẳn được: `routes/admin.py::_tags_goi_y` vẫn tick nhãn này, còn `_kiem_tags`
        # trả 400 với mã lạ — rút khỏi catalog là mọi lần `reward-preview` của tài liệu có người đăng
        # sửa metadata đều gãy. Ở `ghi_chu` thì nhãn vẫn hợp lệ, vẫn vào sổ thưởng, chỉ hết là một ô
        # bấm được.
        "ghi_chu": [
            {"key": "da_doi_goi_y_ai", "nhan": "Đã sửa gợi ý của AI",
             "mo_ta": "KHÔNG tính điểm — chỉ để admin biết trường nào do người đăng gõ đè lên gợi ý "
                      "của Gemini mà đối chiếu.",
             "nhan_nguoi_dong_gop": "Bạn đã sửa thông tin AI gợi ý",
             "mo_ta_nguoi_dong_gop": "Ghi nhận để đối chiếu, không ảnh hưởng tới mức thưởng."},
        ],
    },
    {
        "key": TRUC_CHAN,
        "nhan": "Chặn thưởng",
        "trong_so": 0.0,
        "kieu": "cong_don",
        "ai_tick": "admin",
        # Bốn ô ở đây đều là KẾT LUẬN CỦA NGƯỜI, không tín hiệu nào của hệ thống tự tick được. Ô thứ
        # năm của bộ chặn — `trung_ngoai_24h` — nằm ở trục độ mới vì nó là một phép ĐO của máy, và
        # trộn một phép đo vào hàng buộc tội khiến trạng thái bình thường của một bản trùng trông như
        # án phạt đã tuyên. `TAGS_CHAN` vẫn kể đủ cả năm.
        "mo_ta": "Bất kỳ tag nào ở đây bật là toàn bộ điểm về 0, thắng mọi trục khác.",
        "tags": [
            # 🚨 Bốn câu dưới đây là những câu NẶNG NHẤT mà hệ thống nói với một người đóng góp, và
            # Đợt 13 hiện chúng ra khi CHƯA có đường kháng nghị (Đợt 14). Vì vậy bản cho người đóng
            # góp mô tả SỰ VIỆC và luôn nói rõ tài liệu vẫn được giữ lại, không kết tội người đăng.
            {"key": "khong_phai_hus", "nhan": "Không phải đề HUS", "diem": 0.0,
             "mo_ta": "Admin tự kết luận. Tín hiệu school_match chỉ là nhãn cảnh báo và KHÔNG tự tick "
                      "vào đây — nó đo ra 'unclear' trên 18/101 đề thật.",
             "nhan_nguoi_dong_gop": "Không phải đề của trường",
             "mo_ta_nguoi_dong_gop": "Tài liệu vẫn được giữ lại trong kho. Chương trình thưởng chỉ "
                                     "áp dụng cho đề thi của trường Đại học Khoa học Tự nhiên."},
            {"key": "khong_phai_de_that", "nhan": "Đề tự chế / không có thật", "diem": 0.0,
             "nhan_nguoi_dong_gop": "Chưa xác nhận được đây là đề thi thật",
             "mo_ta_nguoi_dong_gop": "Admin không xác nhận được đây là một đề thi đã thực sự được "
                                     "sử dụng. Bài tập, đề cương và đề thử không thuộc phạm vi thưởng."},
            {"key": "gop_nhieu_de_khong_tuan_thu_a3", "nhan": "Gộp nhiều đề sai quy ước", "diem": 0.0,
             "nhan_nguoi_dong_gop": "Gộp nhiều đề trong một tệp chưa đúng quy ước",
             "mo_ta_nguoi_dong_gop": "Xem mục Quy định ở trang hướng dẫn đóng góp để biết các điều "
                                     "kiện khi gộp nhiều đề vào cùng một tệp."},
            # Dùng chung với catalog các loại mới (Đợt 19) — định nghĩa ở `TAG_OUT_OF_REWARD_SCOPE`.
            TAG_OUT_OF_REWARD_SCOPE,
        ],
        "bo_nghia": [],
        "ghi_chu": [],
    },
]


# ── Catalog các loại mới (Đợt 19) ─────────────────────────────────────────────
# Cùng hình dạng trục với `TAG_CATALOG` để panel duyệt vẽ bằng đúng một nhánh render. Bộ chấm chung
# (`_score_catalog`) chỉ hiểu hai kiểu trục: "chọn một" có trọng số, và trục trọng số 0 chỉ chứa nhãn
# chặn hoặc bổ nghĩa — vòng dựng bảng từ chối mọi hình dạng khác.

def _freshness_axis(weight: float) -> dict:
    """Trục độ mới của các loại mới. Máy tick, admin điều khiển qua danh sách "Tài liệu trùng"."""
    return {
        "key": TRUC_DO_MOI,
        "nhan": "Độ mới",
        "trong_so": weight,
        "kieu": "chon_mot",
        "ai_tick": "may",
        "mo_ta": "Suy từ cụm trùng: trùng tệp, trùng link, hoặc admin gộp bằng nút +. Không có cửa sổ 24h "
                 "— bản đăng sau là đã có trong kho.",
        "tags": [TAG_NEW_TO_LIBRARY, TAG_ALREADY_IN_LIBRARY],
        "bo_nghia": [],
        "ghi_chu": [],
    }


def _blocking_axis(*tags: dict) -> dict:
    return {
        "key": TRUC_CHAN,
        "nhan": "Chặn thưởng",
        "trong_so": 0.0,
        "kieu": "cong_don",
        "ai_tick": "admin",
        "mo_ta": "Bất kỳ tag nào ở đây bật là toàn bộ điểm về 0, thắng mọi trục khác.",
        "tags": list(tags),
        "bo_nghia": [],
        "ghi_chu": [],
    }


# Giáo trình và slides: MỘT catalog cho hai loại. Cả hai là tài liệu đăng theo phần (chương, bài), cùng
# câu hỏi "bản này đọc được không, có đủ trang không".
MATERIAL_CATALOG = [
    _freshness_axis(BOOK_SLIDES_W_DO_MOI),
    {
        "key": TRUC_CHAT_LUONG,
        "nhan": "Chất lượng bản tài liệu",
        "trong_so": BOOK_SLIDES_W_CHAT_LUONG,
        "kieu": "chon_mot",
        "ai_tick": "admin",
        "mo_ta": "Admin mở tệp mà chọn. Chưa chọn thì chưa có mức đề xuất.",
        # Mã riêng, KHÔNG dùng lại `ro_rang`… của đề thi: câu cho người đóng góp nói về "ảnh", còn ở đây
        # là bản quét, bản PDF hay tệp slide.
        "tags": [
            {"key": "ban_ro_du_trang", "nhan": "Rõ ràng, đủ trang", "diem": 1.0,
             "nhan_nguoi_dong_gop": "Bản tài liệu rõ, đủ trang",
             "mo_ta_nguoi_dong_gop": "Admin xem tài liệu và thấy nội dung đọc tốt, không thiếu trang nào."},
            {"key": "ban_doc_duoc_nhung_kem", "nhan": "Đọc được nhưng mờ/nghiêng", "diem": 0.5,
             "nhan_nguoi_dong_gop": "Bản tài liệu đọc được nhưng mờ hoặc nghiêng",
             "mo_ta_nguoi_dong_gop": "Bản quét hoặc bản chụp rõ và thẳng hơn giúp người học đọc dễ hơn."},
            {"key": "ban_cat_cup_thieu_trang", "nhan": "Cắt cúp, thiếu trang", "diem": 0.0,
             "nhan_nguoi_dong_gop": "Bản tài liệu bị cắt cúp hoặc thiếu trang",
             "mo_ta_nguoi_dong_gop": "Một phần nội dung bị cắt mất, hoặc tài liệu thiếu trang so với "
                                     "bản gốc."},
        ],
        "bo_nghia": [],
        "ghi_chu": [],
    },
    {
        "key": AXIS_REDUCTION,
        "nhan": "Giảm thưởng",
        "trong_so": 0.0,
        "kieu": "cong_don",
        "ai_tick": "admin",
        "mo_ta": "Nhân CẢ điểm với hệ số, không chỉ một trục.",
        "tags": [],
        # Sách xuất bản vẫn được thưởng (17/09/2026), nên một cuốn cắt thành hai mươi phần là hai mươi lần
        # trần. Mốc chấm là "mỗi phần một chương hoặc một bài trọn vẹn"; admin tick khi phần nhỏ hơn thế.
        "bo_nghia": [
            {"key": "chia_nho_bat_thuong", "nhan": "Chia nhỏ bất thường", "he_so": BOOK_SLIDES_SPLIT_FACTOR,
             "mo_ta": "Phần nhỏ hơn một chương/bài trọn vẹn, như thể cắt ra để nhân mức thưởng.",
             "nhan_nguoi_dong_gop": "Tài liệu bị chia nhỏ hơn mức cần thiết",
             "mo_ta_nguoi_dong_gop": "Mỗi phần nên là một chương hoặc một bài trọn vẹn. Tài liệu chia nhỏ "
                                     "hơn mức đó được thưởng thấp hơn."},
        ],
        "ghi_chu": [],
    },
    _blocking_axis(TAG_NOT_STUDY_MATERIAL, TAG_OUT_OF_REWARD_SCOPE),
]

# Notes/code và link: độ mới trọng số 0 — trục đó chỉ còn để CHẶN bản đã có trong kho — và mức thưởng
# nằm trọn ở mức hữu ích admin chọn.
_VALUE_AXIS = {
    "key": AXIS_VALUE,
    "nhan": "Giá trị",
    "trong_so": 1.0,
    "kieu": "chon_mot",
    "ai_tick": "admin",
    "mo_ta": "Admin mở tài liệu mà chọn mức hữu ích cho môn học. Chưa chọn thì chưa có mức đề xuất.",
    "tags": [
        {"key": "gia_tri_cao", "nhan": "Rất hữu ích", "diem": 1.0,
         "nhan_nguoi_dong_gop": "Rất hữu ích cho môn học",
         "mo_ta_nguoi_dong_gop": "Admin đánh giá tài liệu này rất hữu ích cho người học môn này."},
        {"key": "gia_tri_vua", "nhan": "Hữu ích", "diem": 0.5,
         "nhan_nguoi_dong_gop": "Hữu ích cho môn học",
         "mo_ta_nguoi_dong_gop": "Admin đánh giá tài liệu này hữu ích cho người học môn này."},
        {"key": "gia_tri_thap", "nhan": "Ít hữu ích", "diem": 0.2,
         "nhan_nguoi_dong_gop": "Hữu ích một phần",
         "mo_ta_nguoi_dong_gop": "Tài liệu có ích cho một phần nội dung của môn học."},
    ],
    "bo_nghia": [],
    "ghi_chu": [],
}

NOTE_CATALOG = [
    _freshness_axis(0.0),
    _VALUE_AXIS,
    _blocking_axis(TAG_NOT_STUDY_MATERIAL, TAG_OUT_OF_REWARD_SCOPE),
]

LINK_CATALOG = [
    _freshness_axis(0.0),
    _VALUE_AXIS,
    _blocking_axis(
        TAG_NOT_STUDY_MATERIAL,
        {"key": "link_khong_mo_duoc", "nhan": "Link không mở được", "diem": 0.0,
         "mo_ta": "Link hỏng, hoặc phải xin quyền mới xem được.",
         "nhan_nguoi_dong_gop": "Đường link không mở được",
         "mo_ta_nguoi_dong_gop": "Admin không mở được đường link, hoặc link đòi xin quyền truy cập. Hãy "
                                 "mở quyền xem cho mọi người có đường link."},
        TAG_OUT_OF_REWARD_SCOPE,
    ),
]

CATALOG_BY_DOC_TYPE = {
    "exam": TAG_CATALOG,
    "book": MATERIAL_CATALOG,
    "slides": MATERIAL_CATALOG,
    "note": NOTE_CATALOG,
    "link": LINK_CATALOG,
}

# Loại tài liệu CÓ tầng gợi ý. `other` vẫn dùng đủ tầng cơ chế (nhập mức, message, sổ cộng dồn) nhưng
# không có mức đề xuất để so.
#
# Phân biệt này quan trọng hơn vẻ ngoài của nó: "chưa chấm xong" (có thang mà thiếu nhãn) và "chưa có
# thang" đều cho `de_xuat = None`, nhưng chỉ ca đầu mới là chuyện admin sửa được, nên chỉ ca đầu mới
# đáng bị đòi giải thích.
DOC_TYPES_CO_DE_XUAT = tuple(CATALOG_BY_DOC_TYPE)

MAX_TOKENS_BY_DOC_TYPE = {
    "exam": MAX_TOKENS,
    "book": BOOK_SLIDES_MAX_TOKENS,
    "slides": BOOK_SLIDES_MAX_TOKENS,
    "note": NOTE_LINK_MAX_TOKENS,
    "link": NOTE_LINK_MAX_TOKENS,
}

# Nhãn chặn theo loại. Viết tay như `TAGS_CHAN`, không suy từ trục: `da_co_trong_kho` đứng ở trục độ mới
# mà vẫn chặn — đúng thế đứng của `trung_ngoai_24h`.
MATERIAL_BLOCKING_TAGS = frozenset({"da_co_trong_kho", "khong_phai_tai_lieu_hoc_tap", "ngoai_pham_vi_thuong"})
LINK_BLOCKING_TAGS = MATERIAL_BLOCKING_TAGS | {"link_khong_mo_duoc"}
BLOCKING_TAGS_BY_DOC_TYPE = {
    "exam": frozenset(TAGS_CHAN),
    "book": MATERIAL_BLOCKING_TAGS,
    "slides": MATERIAL_BLOCKING_TAGS,
    "note": MATERIAL_BLOCKING_TAGS,
    "link": LINK_BLOCKING_TAGS,
}
# Hợp mọi loại. An toàn vì một mã đã chặn ở loại này thì chặn ở mọi loại có nó — `test_shared_tags_are_
# one_definition` khoá lại. Panel tô màu cảnh báo và `_anh_huong` đều đọc tập này.
ALL_BLOCKING_TAGS = frozenset().union(*BLOCKING_TAGS_BY_DOC_TYPE.values())

# Đáp án của trục độ mới ở các loại mới — routes/admin.py thay bộ này bằng mã suy từ cụm, như `TAGS_DO_MOI`.
NEW_TYPES_FRESHNESS_TAGS = frozenset({TAG_NEW_TO_LIBRARY["key"], TAG_ALREADY_IN_LIBRARY["key"]})

# Tra ngược: tag → (mã trục, điểm). Dựng một lần lúc import, và cũng là chỗ bắt lỗi gõ trùng mã tag
# giữa hai trục — thứ sẽ làm điểm nhảy lung tung mà không ai thấy.
#
# 🚨 BỔ NGHĨA ĐỂ BẢNG RIÊNG, không gộp vào `_TRA_TAG`. Gộp thì `de_cu` (hệ số 0,5 của trục độ mới) bị
# `_diem_chon_mot` đọc nhầm thành một lựa chọn 0,5 điểm của chính trục đó, rồi lại nhân 0,5 lần nữa —
# đề cũ mất 3/4 điểm trục thay vì một nửa. Đã có test khoá lại.
#
# `_TRA_GHI_CHU` là bảng thứ ba: nhãn HỢP LỆ nhưng KHÔNG chấm điểm và KHÔNG hiện thành ô bấm. Nó
# phải nằm trong `MOI_TAG` để `routes/admin.py::_kiem_tags` còn nhận, nhưng đứng ngoài `_TRA_TAG` để
# không vòng cộng điểm nào thấy nó.
#
# Từ Đợt 19 MỖI CATALOG có bộ ba bảng của riêng nó (`_INDEX_BY_DOC_TYPE`), dựng bằng cùng một hàm. Ba
# bảng dưới đây là bộ của đề thi, giữ tên cũ.


# Bảng thứ tư: bản dịch của CÙNG bộ nhãn cho NGƯỜI ĐÓNG GÓP (Đợt 13). `nhan`/`mo_ta` ở trên viết cho
# admin — chúng dẫn đường dẫn tệp mã nguồn và nói giọng nội bộ ("Cày lại kho cũ thì không còn thưởng")
# — nên không in thẳng ra trang "Đóng góp của tôi" được.
#
# 🚨 Bảng này DÙNG CHUNG cho mọi loại tài liệu (Đợt 19): sổ thưởng chỉ lưu mã, nên một mã chỉ được có
# một câu chữ. `_DEFINITION_BY_KEY` giữ đối tượng định nghĩa đã đăng ký cho từng mã để bắt hai định nghĩa
# khác nhau mang cùng một mã.
#
# `_THU_TU_TAG` giữ THỨ TỰ CATALOG. Bộ tag trong sổ thưởng là JSONB đã `sorted()` theo mã, tức thứ tự
# bảng chữ cái; in theo thứ tự đó là trộn lẫn bốn trục với nhau. Thứ tự của từng loại nằm ở
# `_INDEX_BY_DOC_TYPE[doc_type]["order"]`; bảng này là thứ tự gộp (đề thi trước, mã mới nối sau).
_TRA_NGUOI_DONG_GOP: dict[str, dict] = {}
_THU_TU_TAG: list[str] = []
_DEFINITION_BY_KEY: dict[str, dict] = {}


def _anh_huong(muc: dict, truc: dict, diem_cao_nhat: Optional[float]) -> str:
    """Nhãn này kéo mức thưởng về đâu: 'chan' | 'giam' | 'tang' | 'khong'.

    SUY từ chính catalog chứ không phải một bảng chép tay — bảng chép tay sẽ lệch khỏi điểm thật ngay
    lần đầu ai đó chỉnh một con số ở trên mà quên chỗ này.

    🚨 `trung_trong_24h` có `diem = 0.0` nhưng phải ra 'giam', KHÔNG phải 'khong': nó xoá trắng một
    trục nặng 0,45. Luật "so với lựa chọn cao nhất của CHÍNH trục đó" cho ra đúng kết quả này mà
    không cần một ngoại lệ nào.
    """
    if muc["key"] in ALL_BLOCKING_TAGS:
        return "chan"
    if "he_so" in muc:                       # bổ nghĩa (de_cu, chia_nho_bat_thuong)
        return "giam" if muc["he_so"] < 1.0 else "tang"
    if "diem" not in muc:                    # ghi_chu: hợp lệ, vào sổ, không vòng cộng điểm nào thấy
        return "khong"
    if truc["kieu"] == "chon_mot":
        return "tang" if diem_cao_nhat is not None and muc["diem"] >= diem_cao_nhat else "giam"
    return "giam" if muc["diem"] < 0 else "tang"


def _ghi_nguoi_dong_gop(muc: dict, truc: dict, diem_cao_nhat: Optional[float]) -> None:
    """Đăng ký một nhãn vào bảng dành cho người đóng góp, và CHẶN nhãn chưa có câu chữ.

    Nhãn dùng chung giữa các catalog đi qua đây nhiều lần: lần sau chỉ được phép là CÙNG đối tượng
    định nghĩa và ra CÙNG một mục — khác trục hay khác ảnh hưởng là hai nghĩa cho một mã trong sổ."""
    nhan = muc.get("nhan_nguoi_dong_gop")
    if not nhan:
        raise RuntimeError(
            f"TAG_CATALOG: nhãn {muc['key']} thiếu `nhan_nguoi_dong_gop`. Trang 'Đóng góp của tôi' "
            "in thẳng từ bảng này, bỏ trống là người đóng góp đọc được một mã máy."
        )
    entry = {
        "key": muc["key"],
        "nhan": nhan,
        "mo_ta": muc.get("mo_ta_nguoi_dong_gop"),
        "truc": truc["key"],
        "anh_huong": _anh_huong(muc, truc, diem_cao_nhat),
    }
    known = _DEFINITION_BY_KEY.get(muc["key"])
    if known is not None:
        if known is not muc or _TRA_NGUOI_DONG_GOP[muc["key"]] != entry:
            raise RuntimeError(
                f"TAG_CATALOG: mã {muc['key']} có hai định nghĩa khác nhau. Nhãn dùng chung giữa các "
                "loại tài liệu phải là cùng một đối tượng, cùng trục, cùng ảnh hưởng."
            )
        return
    _DEFINITION_BY_KEY[muc["key"]] = muc
    _THU_TU_TAG.append(muc["key"])
    _TRA_NGUOI_DONG_GOP[muc["key"]] = entry


def _index_catalog(catalog: list[dict], *, generic: bool) -> dict:
    """Bộ bảng tra của MỘT catalog: tags / modifiers / notes (ba bảng ở trên) + thứ tự catalog.

    `generic=True` là catalog chấm bằng `_score_catalog`, bộ chấm chỉ hiểu trục "chọn một" có trọng số
    và trục trọng số 0 — hình dạng nào khác thì báo lỗi ngay lúc import thay vì chấm sai âm thầm."""
    index: dict = {"tags": {}, "modifiers": {}, "notes": {}, "order": []}

    def _used(key: str) -> bool:
        return key in index["tags"] or key in index["modifiers"] or key in index["notes"]

    for _truc in catalog:
        if generic and _truc["kieu"] != "chon_mot" and _truc["trong_so"] != 0:
            raise RuntimeError(
                f"TAG_CATALOG: trục {_truc['key']} cộng dồn mà có trọng số — `_score_catalog` không chấm được."
            )
        # Lựa chọn cao nhất của trục — mốc để `_anh_huong` phân biệt 'tăng' với 'giảm' ở trục "chọn một".
        _cao_nhat = max((_t["diem"] for _t in _truc["tags"]), default=None)
        for _t in _truc["tags"]:
            if _used(_t["key"]):
                raise RuntimeError(f"TAG_CATALOG: mã tag trùng nhau — {_t['key']}")
            index["tags"][_t["key"]] = (_truc["key"], _t["diem"])
            index["order"].append(_t["key"])
            _ghi_nguoi_dong_gop(_t, _truc, _cao_nhat)
        for _b in _truc["bo_nghia"]:
            if _used(_b["key"]):
                raise RuntimeError(f"TAG_CATALOG: mã tag trùng nhau — {_b['key']}")
            index["modifiers"][_b["key"]] = (_truc["key"], _b["he_so"])
            index["order"].append(_b["key"])
            _ghi_nguoi_dong_gop(_b, _truc, _cao_nhat)
        for _g in _truc["ghi_chu"]:
            if _used(_g["key"]):
                raise RuntimeError(f"TAG_CATALOG: mã tag trùng nhau — {_g['key']}")
            index["notes"][_g["key"]] = _truc["key"]
            index["order"].append(_g["key"])
            _ghi_nguoi_dong_gop(_g, _truc, _cao_nhat)
    return index


# Đề thi dựng TRƯỚC, nên `_THU_TU_TAG` mở đầu bằng đúng thứ tự catalog đề thi như trước Đợt 19. Book và
# slides dùng chung một catalog nên chung một bộ bảng.
_INDEX_BY_DOC_TYPE: dict[str, dict] = {}
_index_by_catalog: dict[int, dict] = {}
for _doc_type, _catalog in CATALOG_BY_DOC_TYPE.items():
    if id(_catalog) not in _index_by_catalog:
        _index_by_catalog[id(_catalog)] = _index_catalog(_catalog, generic=_doc_type != "exam")
    _INDEX_BY_DOC_TYPE[_doc_type] = _index_by_catalog[id(_catalog)]

_TRA_TAG: dict[str, tuple[str, float]] = _INDEX_BY_DOC_TYPE["exam"]["tags"]
_TRA_BO_NGHIA: dict[str, tuple[str, float]] = _INDEX_BY_DOC_TYPE["exam"]["modifiers"]
_TRA_GHI_CHU: dict[str, str] = _INDEX_BY_DOC_TYPE["exam"]["notes"]

# Mọi mã HỢP LỆ của đề thi. Loại khác đọc qua `valid_tags(doc_type)`.
MOI_TAG = frozenset(_TRA_TAG) | frozenset(_TRA_BO_NGHIA) | frozenset(_TRA_GHI_CHU)

_VALID_TAGS_BY_DOC_TYPE = {
    _doc_type: frozenset(_index["tags"]) | frozenset(_index["modifiers"]) | frozenset(_index["notes"])
    for _doc_type, _index in _INDEX_BY_DOC_TYPE.items()
}

# Thứ tự in nhãn cho người đóng góp: catalog của chính loại đó trước, mọi mã có câu chữ còn lại sau.
_CONTRIBUTOR_ORDER_BY_DOC_TYPE = {
    _doc_type: _index["order"] + [k for k in _THU_TU_TAG if k not in _index["order"]]
    for _doc_type, _index in _INDEX_BY_DOC_TYPE.items()
}


def nhan_cho_nguoi_dong_gop(tags, doc_type: str = "exam") -> list[dict]:
    """Bộ tag trong sổ thưởng → danh sách [{key, nhan, mo_ta, truc, anh_huong}] để in cho người đóng
    góp, theo THỨ TỰ CATALOG CỦA LOẠI TÀI LIỆU ĐÓ (đề thi: độ mới → chất lượng → OCR → metadata → chặn).

    🚨 Xếp theo catalog của `doc_type`, không theo thứ tự gộp (Đợt 19): nhãn dùng chung như
    `ngoai_pham_vi_thuong` đứng ở hàng chặn của đề thi, tức TRƯỚC mọi mã mới trong thứ tự gộp — xếp theo
    đó thì nhãn chặn của một giáo trình nhảy lên trước trục độ mới.

    Mã có câu chữ mà không thuộc catalog của loại này (sổ ghi từ một phiên bản cũ) xếp sau, theo thứ tự
    gộp. Mã lạ — nhãn đã vào sổ từ một phiên bản catalog cũ, hoặc mã do người khác ghi — vẫn được trả về
    với `nhan = key`. Nuốt im lặng thì một nhãn ĐÃ ĐI CÙNG TIỀN sẽ biến mất khỏi lời giải thích mà
    không ai biết; cùng nếp "mã lạ hiện nguyên mã" của `LY_DO_TRUOT` bên frontend.

    Trả về BẢN SAO của từng mục: nơi gọi ghép thêm khoá vào payload thì không được sửa bảng dùng
    chung của cả tiến trình.
    """
    con_lai = set(tags)
    order = _CONTRIBUTOR_ORDER_BY_DOC_TYPE.get(doc_type, _THU_TU_TAG)
    ra = [dict(_TRA_NGUOI_DONG_GOP[k]) for k in order if k in con_lai]
    con_lai -= set(_TRA_NGUOI_DONG_GOP)
    ra += [{"key": k, "nhan": k, "mo_ta": None, "truc": None, "anh_huong": "khong"}
           for k in sorted(con_lai)]
    return ra

# Ba trường quyết định metadata của một đề — đúng bộ mà cây quyết định cũ đọc.
TRUONG_BAT_BUOC = ("academic_year", "semester", "exam_type")


def _diem_chon_mot(tags: set[str], truc_key: str) -> Optional[float]:
    """Điểm của một trục kiểu 'chọn một'. Chưa tick → None (chưa chấm xong, KHÁC hẳn 0 điểm).

    Tick nhiều tag cùng lúc (client hỏng, hoặc admin nghịch) → lấy điểm THẤP NHẤT: cần một luật xác
    định thay cho thứ tự ngẫu nhiên của set, và phía thấp là phía an toàn."""
    diem = [d for t in tags for (k, d) in [_TRA_TAG.get(t, (None, 0.0))] if k == truc_key]
    return min(diem) if diem else None


def tinh_diem(tags) -> tuple[Optional[float], dict]:
    """(điểm 0..1, breakdown từng trục). `diem` là None khi CHƯA CHẤM XONG — panel phải nói thẳng
    "chưa đủ để đề xuất" chứ không hiện một con số giả vờ đầy đủ.

    Chưa chấm xong = trục chất lượng chưa ai tick, HOẶC trục OCR chưa ai tick mà tài liệu lại không
    mang nhãn trùng.

    Bộ chặn CẮT TRƯỚC mọi phép kiểm đó: admin tick "đề tự chế" là ra 0 ngay, không bắt họ tick nốt
    trục chất lượng chỉ để nghe một câu trả lời đã biết."""
    tags = set(tags)
    chan = sorted(tags & TAGS_CHAN)

    s1 = _diem_chon_mot(tags, TRUC_DO_MOI)
    if s1 is not None:
        for t in tags:
            truc, he_so = _TRA_BO_NGHIA.get(t, (None, 1.0))
            if truc == TRUC_DO_MOI:
                s1 *= he_so
    s2 = _diem_chon_mot(tags, TRUC_CHAT_LUONG)
    # Bản trùng KHÔNG phải duyệt OCR (chatbot không cần lặp lại cùng một đề trong vector database), nên
    # không có công sửa nào để chấm — trục này bằng 0, KHÔNG phải 'chưa chấm'. Đây chính là chi tiết làm
    # mốc "trùng trong 24h, ảnh đẹp" ra đúng 10.000.
    s3 = 0.0 if tags & TAGS_TRUNG else _diem_chon_mot(tags, TRUC_OCR)
    # Trục metadata KHÔNG bao giờ None: mặc định là điểm đầy đủ rồi trừ dần, chặn dưới ở 0.
    s4 = 1.0
    for t in tags:
        truc, diem_tag = _TRA_TAG.get(t, (None, 0.0))
        if truc == TRUC_METADATA:
            s4 += diem_tag
    s4 = max(0.0, s4)

    breakdown: dict = {
        TRUC_DO_MOI:     {"diem": s1, "trong_so": W_DO_MOI},
        TRUC_CHAT_LUONG: {"diem": s2, "trong_so": W_CHAT_LUONG},
        TRUC_OCR:        {"diem": s3, "trong_so": W_OCR},
        TRUC_METADATA:   {"diem": s4, "trong_so": W_METADATA},
    }
    for khoi in breakdown.values():
        khoi["gop"] = None if khoi["diem"] is None else round(khoi["diem"] * khoi["trong_so"], 4)
    breakdown["chan"] = chan
    breakdown["thieu"] = []

    if chan:
        return 0.0, breakdown

    breakdown["thieu"] = [
        k for k in (TRUC_DO_MOI, TRUC_CHAT_LUONG, TRUC_OCR, TRUC_METADATA)
        if breakdown[k]["diem"] is None
    ]
    if breakdown["thieu"]:
        return None, breakdown

    diem = W_DO_MOI * s1 + W_CHAT_LUONG * s2 + W_OCR * s3 + W_METADATA * s4
    return round(diem, 4), breakdown


def quy_ra_token(diem: Optional[float], tran: Optional[int] = None) -> Optional[int]:
    """Điểm → mức đề xuất, làm tròn XUỐNG bội số 1.000. Dưới 1.000 ra 0.

    `tran` là trần của loại tài liệu (Đợt 19, xem `max_tokens`); bỏ trống là trần đề thi. Đọc
    `MAX_TOKENS` lúc gọi chứ không lúc định nghĩa hàm, để env đổi trong test vẫn có hiệu lực.

    Làm tròn xuống chứ không phải gần nhất: đề xuất là con số hệ thống nói ra trước và admin có quyền
    nâng, nên nghiêng về phía thấp thì mọi sai số của thang điểm đều rơi về phía không tiêu quá tay.
    Dưới 1.000 về 0 để không sinh khoản thưởng tượng trưng — vài trăm token không đủ một lượt hỏi.

    `round()` trước khi chia lấy nguyên là BẮT BUỘC: 0,20 × 50.000 trong dấu phẩy động có thể ra
    9.999,999… và phép chia lấy nguyên sẽ ném thẳng nó xuống 9.000."""
    if diem is None:
        return None
    tho = round(min(max(diem, 0.0), 1.0) * (MAX_TOKENS if tran is None else tran))
    return (tho // 1000) * 1000


def tag_do_moi(
    dau_cum_id,
    dau_cum_uploaded_at: Optional[datetime],
    uploaded_at: datetime,
) -> str:
    """Đáp án của trục độ mới, suy từ MỐC ĐỘ MỚI trong cụm trùng — đúng một trong ba mã của `TAGS_DO_MOI`.

    NGUỒN DUY NHẤT (Đợt 12): cả `tags_tu_tin_hieu` (tag máy tick sẵn lúc mở panel) lẫn
    `routes/admin.py` (lúc admin bấm + / x rồi phê duyệt) đều gọi hàm này. Trước đợt này chỉ có một
    nơi tính, nhưng đợt này thêm nơi thứ hai — và hai bản sao của cùng một luật cửa sổ 24h sẽ trôi ra
    khỏi nhau rồi panel hứa một đằng sổ thưởng ghi một nẻo.

    🚨 Từ Đợt 19.1 cặp `dau_cum_*` là MỐC ĐỘ MỚI (routes/admin.py::_freshness_anchor), không còn là đầu
    cụm: bản SỚM NHẤT trong cụm nộp trước tài liệu này mà còn sống hoặc từng xuất bản. Bản đã gỡ khi chưa
    từng xuất bản vẫn có thể làm đầu cụm, nhưng không làm mốc. Tên tham số giữ nguyên.

    `dau_cum_id` là None ⇒ 'moi'. Nghĩa của nó là "không có bản nào được tính nộp trước tài liệu này" —
    nó làm đầu cụm, đứng một mình, hoặc mọi bản trước nó đều đã gỡ khi chưa từng xuất bản. KHÔNG phải lời
    khẳng định đây là đề mới — xem TAG_CATALOG.

    🚨 BẢN SỚM NHẤT, KHÔNG PHẢI MẮT XÍCH GIỮA (Đợt 12.5). Con trỏ cũ đo cửa sổ 24h với "bản gốc của tôi",
    mà bản đó có thể tự nó là bản trùng của một bản còn sớm hơn — cửa sổ khi ấy đo trên một mốc sai.
    Nhãn cụm luôn trỏ thẳng vào bản nộp SỚM NHẤT, nên lỗi đó biến mất theo lược đồ; mốc độ mới giữ đúng
    tinh thần đó — bản được tính SỚM NHẤT, không phải bản gần nhất.

    `dau_cum_uploaded_at` là None (mốc đã bị xoá cứng, hoặc đọc không ra) ⇒ coi như NGOÀI cửa sổ.
    Phía an toàn của một ẩn số ở đây là phía chặn thưởng: cửa sổ 24h là ngoại lệ khoan hồng cho ca nộp
    gần như đồng thời, và không chứng minh được thì không được hưởng ngoại lệ."""
    if dau_cum_id is None:
        return "moi"
    trong_cua_so = (
        dau_cum_uploaded_at is not None
        and (uploaded_at - dau_cum_uploaded_at).total_seconds() <= REWARD_DUPLICATE_WINDOW_HOURS * 3600
    )
    return "trung_trong_24h" if trong_cua_so else "trung_ngoai_24h"


def tags_tu_tin_hieu(
    *,
    dau_cum_id=None,
    dau_cum_uploaded_at: Optional[datetime] = None,
    uploaded_at: datetime,
    academic_year_val: Optional[str] = None,
    semester: Optional[str] = None,
    exam_type: Optional[str] = None,
) -> set[str]:
    """Phần tag mà MÁY tự tick được, cho MỘT đề thi. Admin sửa thoải mái sau đó.

    Cố ý KHÔNG tick `khong_phai_hus` dù `school_match` có sẵn: tín hiệu đó đo ra 'unclear' trên 18/101
    đề thật, tự tick là tự nhân số oan lên. Nó ở lại làm NHÃN cảnh báo, admin nhìn rồi quyết.

    Cố ý KHÔNG tick trục chất lượng tài liệu: không tín hiệu nào của hệ thống nhìn được cái ảnh.

    Cố ý KHÔNG tick trục OCR: từ Đợt 17 mức của trục này là nhận xét của admin sau khi duyệt xong nội
    dung, và máy chưa có gợi ý nào đủ tin — phép đo công sửa cũ đã bị bỏ vì đo sai.

    Mốc chấm metadata là NGÀY NỘP, không phải hôm nay — tài liệu nằm hàng chờ vài tháng không được
    trượt oan chỉ vì cửa sổ năm học đã trôi trong lúc chờ."""
    moc: date = uploaded_at.date()
    tags: set[str] = set()

    tags.add(tag_do_moi(dau_cum_id, dau_cum_uploaded_at, uploaded_at))

    # Bỏ trống thì DỪNG: một tài liệu không mang cùng lúc "bỏ trống" và "gõ sai", mà chồng hai lần
    # trừ điểm lên cùng một sự việc là phạt hai lần cho một lỗi.
    if any(v is None or not str(v).strip() for v in (academic_year_val, semester, exam_type)):
        tags.add("thieu_truong_bat_buoc")
        return tags

    ky_hop_le = any(norm_text(semester) == norm_text(k) for k in academic_year.SEMESTERS)
    nam_hop_le = academic_year.nam_bat_dau(academic_year_val) is not None
    if not ky_hop_le or not nam_hop_le:
        tags.add("sai_dinh_dang")
    if not any(norm_text(exam_type) == norm_text(t) for t in EXAM_TYPES):
        tags.add("sai_dinh_dang")

    # 🚨 Chỉ hỏi "kỳ đã diễn ra chưa" khi CẢ HAI trường đọc được. Không tách thì 'HK1' (sai enum) sẽ
    # trượt `ky_da_dien_ra` và bị gắn nhãn "kỳ chưa diễn ra" — một lời buộc tội khác hẳn, và sai.
    if ky_hop_le and nam_hop_le:
        if not academic_year.ky_da_dien_ra(academic_year_val, semester, moc):
            tags.add("ky_chua_dien_ra")
    if nam_hop_le and not academic_year.trong_cua_so_nam(academic_year_val, moc):
        tags.add("de_cu")
    return tags


# ── Theo loại tài liệu (Đợt 19) ───────────────────────────────────────────────
# Mọi nơi gọi (routes/admin.py, routes/contributions.py, app/appeals.py) đi qua các hàm dưới đây, không
# rẽ nhánh `doc_type == "exam"` tự viết. Đề thi rơi thẳng về đúng các hàm cũ ở trên.


def valid_tags(doc_type: str) -> frozenset[str]:
    """Mọi mã hợp lệ cho loại tài liệu này. Loại chưa có thang (`other`) ⇒ rỗng: mọi nhãn đều lạ."""
    return _VALID_TAGS_BY_DOC_TYPE.get(doc_type, frozenset())


def max_tokens(doc_type: str) -> int:
    """Trần thưởng của loại tài liệu — TRẦN CỨNG của ô "Thực cấp" và mốc "đã trọn trần" của kháng nghị.

    Loại chưa có thang giữ trần cũ `MAX_TOKENS`: siết trần của nó là đổi một luật không ai bàn tới."""
    return MAX_TOKENS_BY_DOC_TYPE.get(doc_type, MAX_TOKENS)


def blocking_tags(doc_type: str) -> frozenset[str]:
    return BLOCKING_TAGS_BY_DOC_TYPE.get(doc_type, frozenset())


def freshness_tags(doc_type: str) -> frozenset[str]:
    """Các đáp án của trục độ mới — bộ mà routes/admin.py thay bằng mã suy từ cụm trùng."""
    if doc_type == "exam":
        return frozenset(TAGS_DO_MOI)
    if doc_type in CATALOG_BY_DOC_TYPE:
        return NEW_TYPES_FRESHNESS_TAGS
    return frozenset()


def freshness_tag(
    doc_type: str,
    head_id,
    head_uploaded_at: Optional[datetime],
    uploaded_at: datetime,
) -> Optional[str]:
    """Đáp án trục độ mới suy từ MỐC ĐỘ MỚI (Đợt 19.1, routes/admin.py::_freshness_anchor) — `head_id`
    None nghĩa là không có bản nào được tính nộp trước tài liệu này (xem `tag_do_moi`). Đề thi đo cửa sổ
    24h từ mốc; loại mới không có cửa sổ nào: có mốc là đã có trong kho. Loại chưa có thang ⇒ None."""
    if doc_type == "exam":
        return tag_do_moi(head_id, head_uploaded_at, uploaded_at)
    if doc_type not in CATALOG_BY_DOC_TYPE:
        return None
    return TAG_NEW_TO_LIBRARY["key"] if head_id is None else TAG_ALREADY_IN_LIBRARY["key"]


def suggested_tags(doc_type: str, **signals) -> set[str]:
    """Phần nhãn MÁY tick sẵn. Đề thi ⇒ `tags_tu_tin_hieu` (nhận đúng các tham số của hàm đó). Loại mới
    ⇒ chỉ nhãn độ mới: không tín hiệu nào của hệ thống nhìn được chất lượng bản tài liệu hay mức hữu ích."""
    if doc_type == "exam":
        return tags_tu_tin_hieu(**signals)
    tag = freshness_tag(
        doc_type, signals.get("dau_cum_id"), signals.get("dau_cum_uploaded_at"), signals["uploaded_at"]
    )
    return {tag} if tag else set()


def _pick_one_score(index: dict, tags: set[str], axis_key: str) -> Optional[float]:
    """Như `_diem_chon_mot`, trên bảng tra của một catalog bất kỳ: chưa tick ⇒ None, tick nhiều ⇒ thấp nhất."""
    scores = [score for tag in tags for (axis, score) in [index["tags"].get(tag, (None, 0.0))]
              if axis == axis_key]
    return min(scores) if scores else None


def _score_catalog(doc_type: str, tags) -> tuple[Optional[float], dict]:
    """Bộ chấm chung của các loại mới. Cùng hợp đồng với `tinh_diem`: (điểm, breakdown), điểm None là
    CHƯA CHẤM XONG, và nhãn chặn cắt trước mọi phép kiểm khác.

    Điểm = Σ trọng số × điểm của mỗi trục "chọn một", rồi nhân tích hệ số các nhãn thuộc trục `giam`. Bổ
    nghĩa thuộc một trục có điểm thì chỉ nhân trục đó, như `de_cu` của đề thi.

    `breakdown` giữ hình dạng của đề thi (mỗi trục {diem, trong_so, gop}, cùng `chan` và `thieu`) để panel
    đọc bằng một nhánh; thêm `giam: {he_so}` khi catalog có trục đó. `gop` tính TRƯỚC hệ số giảm."""
    tags = set(tags)
    index = _INDEX_BY_DOC_TYPE[doc_type]
    catalog = CATALOG_BY_DOC_TYPE[doc_type]
    scored_axes = [axis["key"] for axis in catalog if axis["kieu"] == "chon_mot"]

    breakdown: dict = {}
    for axis in catalog:
        if axis["kieu"] != "chon_mot":
            continue
        score = _pick_one_score(index, tags, axis["key"])
        if score is not None:
            for tag in tags:
                modifier_axis, factor = index["modifiers"].get(tag, (None, 1.0))
                if modifier_axis == axis["key"]:
                    score *= factor
        breakdown[axis["key"]] = {
            "diem": score,
            "trong_so": axis["trong_so"],
            "gop": None if score is None else round(score * axis["trong_so"], 4),
        }

    reduction = 1.0
    for tag in tags:
        modifier_axis, factor = index["modifiers"].get(tag, (None, 1.0))
        if modifier_axis == AXIS_REDUCTION:
            reduction *= factor
    if any(axis["key"] == AXIS_REDUCTION for axis in catalog):
        breakdown[AXIS_REDUCTION] = {"he_so": reduction}

    blocked = sorted(tags & blocking_tags(doc_type))
    breakdown["chan"] = blocked
    breakdown["thieu"] = []
    if blocked:
        return 0.0, breakdown

    breakdown["thieu"] = [key for key in scored_axes if breakdown[key]["diem"] is None]
    if breakdown["thieu"]:
        return None, breakdown

    score = sum(breakdown[key]["diem"] * breakdown[key]["trong_so"] for key in scored_axes) * reduction
    return round(score, 4), breakdown


def score_tags(doc_type: str, tags) -> tuple[Optional[float], dict]:
    """Điểm của một bộ nhãn theo thang của loại tài liệu. Loại chưa có thang ⇒ (None, {})."""
    if doc_type == "exam":
        return tinh_diem(tags)
    if doc_type not in CATALOG_BY_DOC_TYPE:
        return None, {}
    return _score_catalog(doc_type, tags)


def suggested_tokens(doc_type: str, score: Optional[float]) -> Optional[int]:
    """Điểm → mức đề xuất theo trần của loại. Loại chưa có thang ⇒ None."""
    if doc_type not in CATALOG_BY_DOC_TYPE:
        return None
    return quy_ra_token(score, max_tokens(doc_type))
