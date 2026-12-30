"""
Auto-labeling đề thi bằng Gemini 2.5 Flash-Lite (dùng trong backend).

Gửi thẳng ảnh đề thi cho Gemini (đa phương thức) → JSON có cấu trúc khớp bảng document_ocr.
Logic phản chiếu module test độc lập src/auto-labeling/src/labeler.py, nhưng chạy async
(client.aio) để không chặn event loop của FastAPI.
"""

import asyncio
import hashlib
import io
import mimetypes
import unicodedata
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, Field

from . import ai_usage, llm_pool

MODEL = "gemini-2.5-flash-lite"
FALLBACK_MODEL = "gemini-2.5-flash"  # model dự phòng khi flash-lite quá tải (503) — pool dung lượng rộng hơn
# Thang model cho MỌI lời gọi gắn nhãn và `pick_course`, gửi cho `llm_pool.Ladder` / `call_with_pool`.
# Các hàm gọi Gemini ở file này nhận `(client, model)` TƯỜNG MINH từ thang — không tự chọn key, không tự
# thử lại. Trước 2B, model đi qua ContextVar `ACTIVE_MODEL` và key qua `_get_client()`, nên lời gọi nào
# quên đặt ContextVar thì lặng lẽ chạy model mặc định. `pick_course` từng chỉ chạy flash-lite, một lượt.
LABEL_MODELS = [MODEL, FALLBACK_MODEL]
# Tắt thinking ở CẢ HAI model (16/09/2026). Flash-lite vốn mặc định không nghĩ, nên mọi nhãn người dùng
# thấy tới nay đều sinh không thinking; flash thì mặc định BẬT thinking động, khiến lượt dự phòng sau 503
# đắt gấp 4–20 lần (thinking tính theo giá đầu ra) và chậm thêm đúng lúc người dùng vừa chờ retry.
# Flash không thinking vẫn không kém flash-lite. Khớp answering.py và query_rewrite.py. Sổ ai_usage vẫn
# ghi thoughts_token_count để tab billing báo nếu con số này khác 0.
THINKING_BUDGET = 0
MAX_EDGE = 1568  # cạnh dài tối ưu cho Gemini vision → downscale để tiết kiệm token

# Client nay do `app/llm_pool.py` giữ, cache theo API KEY chứ không theo module. Phân loại lỗi (503,
# 429, key hỏng) cũng ở đó: `llm_pool.classify_error`.


# Trường lưu 3 lớp (ocr gốc + user override + admin chốt tay) và dùng làm "vân tay" phát hiện trùng.
# Đây là nguồn duy nhất để routes/documents.py dựng INSERT/SELECT/fingerprint.
# THÊM FIELD MỚI: thêm tên vào đây + migration thêm BA cột {f}_ocr/{f}_user/{f}_admin (migration 067
# thêm lớp thứ ba; trước đó chỉ có hai). Giá trị hiệu lực đọc qua hieu_luc_mot/hieu_luc_sql bên dưới.
DUAL_FIELDS = ["subject_name", "academic_year", "semester", "exam_type", "exam_code", "duration_min", "student_track"]

# Giá trị hợp lệ của exam_type — nguồn gốc phía backend, phải khớp frontend/src/app/components/
# courseMatch.ts::EXAM_TYPES. Dùng để chấm metadata khi tính thưởng (app/contribution_reward.py) và để
# dựng dropdown (app/routes/catalog.py). So khớp đi qua norm_text() nên hoa/thường/dấu không thành vấn đề.
# Enum KỲ HỌC nằm ở app/academic_year.py::SEMESTERS (module đó vốn đã phải đặt tên từng kỳ cho lịch).
EXAM_TYPES = ["Giữa kỳ", "Cuối kỳ"]


# ---------------------------------------------------------------------------
# Giá trị HIỆU LỰC của một trường DUAL_FIELDS — NGUỒN DUY NHẤT của biểu thức SQL
# ---------------------------------------------------------------------------
# Ba lớp, xếp theo quyền: {f}_admin (admin chốt tay, migration 067) che {f}_user (người đăng sửa lúc
# nộp) che {f}_ocr (Gemini đọc được). Lớp admin bật/tắt bằng MỘT cổng chung `metadata_edited_at` chứ
# không phải NULL của từng ô — có thế admin mới XOÁ được một giá trị sai; COALESCE ba tầng thì
# `{f}_admin IS NULL` luôn có nghĩa "rơi xuống tầng dưới" và ô vừa xoá sẽ hiện lại giá trị cũ.
#
# 🚨 Đừng chép tay chuỗi này ở nơi khác. Trước migration 067 nó là COALESCE hai tầng và bị chép ở 6
# tệp; thêm một tầng mà vẫn chép tay thì lần sau sẽ có tệp bị bỏ quên, rồi nó ĐỌC SAI trong im lặng.


def hieu_luc_mot(field: str, alias: str = "o") -> str:
    """Biểu thức SQL trả giá trị hiệu lực của MỘT trường. `alias` là bí danh của document_ocr."""
    return (
        f"CASE WHEN {alias}.metadata_edited_at IS NOT NULL THEN {alias}.{field}_admin "
        f"ELSE COALESCE({alias}.{field}_user, {alias}.{field}_ocr) END"
    )


def hieu_luc_sql(alias: str = "o", fields=None) -> str:
    """Nhiều trường kèm `AS {f}` — dùng thẳng trong danh sách SELECT.

    `fields=None` là cả 7 trường; truyền tập con cho những truy vấn chỉ cần vài trường
    (cổng thưởng cần 3, chunking cần 5)."""
    return ", ".join(f"{hieu_luc_mot(f, alias)} AS {f}" for f in (fields or DUAL_FIELDS))


# ---------------------------------------------------------------------------
# Schema kết quả (đồng thời là response_schema cho Gemini)
# ---------------------------------------------------------------------------

# Dự đoán "loại tài liệu trông giống gì" — dùng chung cho ExamLabel lẫn BookLabel. KHÔNG gồm 'link' (cơ chế
# phân tích khác hẳn — text trích từ Drive, không phải ảnh trang — và luồng nhập liệu dán URL không có nguy
# cơ "nhầm tab" như kéo-thả file). CŨNG KHÔNG gồm 'note' — Notes/Code không tham gia tính năng phân loại +
# cảnh báo chuyển tab (chốt sau khi thấy tính năng ít giá trị với loại tài liệu này); tab Notes/Code vẫn
# tái dùng schema BookLabel để trích metadata khác (subject_name/topic/author...), chỉ field
# predicted_doc_type luôn bị chốt None ở routes/documents.py (xem NOTE_SYSTEM_PROMPT bên dưới).
DocTypeGuess = Literal["exam", "book", "slides"]

_DOC_TYPE_GUESS_HINT = """\
Ngoài các trường trên, còn field predicted_doc_type: xem mô tả chi tiết trong schema — LUÔN điền loại tài \
liệu bạn thấy GIỐNG NHẤT (kể cả khi nó khớp đúng danh nghĩa đang phân tích), CHỈ để null khi ảnh/trang \
THỰC SỰ không đủ manh mối để nhận dạng bất kỳ loại nào (mờ, trắng, hỏng). Đừng để trống chỉ vì hơi lưỡng lự."""

# Mô tả field predicted_doc_type — NGUỒN DUY NHẤT, dùng chung cho ExamLabel VÀ BookLabel (trước đây là 2
# chuỗi viết tay riêng, gần giống hệt nhau nhưng câu mở đầu khác nhau — dễ trôi lệch mỗi lần sửa 1 bản mà
# quên bản kia, đúng như đã xảy ra). Không có danh nghĩa/giả định nào được ưu tiên sẵn cho bất kỳ tab nào.
_DOC_TYPE_TAXONOMY = """\
Xác định loại tài liệu trông GIỐNG NHẤT dựa HOÀN TOÀN vào nội dung/hình dạng thực tế đọc được từ trang — \
KHÔNG có danh nghĩa/giả định nào được ưu tiên sẵn, đánh giá khách quan như thể chưa biết trước gì cả. Phân \
biệt theo hình dạng: 'exam' = có các mục ĐÁNH SỐ (dạng 'Câu X'/'Bài X' hoặc số trần '1.'/'2.'/'3.'...) mà \
MỖI mục là một YÊU CẦU làm bài cụ thể — mở đầu bằng động từ mệnh lệnh (Tính, Giải, Chứng minh, Trình bày, \
Vẽ, So sánh, Nêu, Phân tích...) nhắm vào một bài toán/đối tượng cụ thể cần xử lý, thường có thang điểm hoặc \
chỗ trống để trả lời; CÓ THỂ có hoặc KHÔNG có header hành chính trường/khoa/mã đề (nhiều đề thật KHÔNG in \
header — đừng loại trừ 'exam' chỉ vì thiếu header); PHÂN BIỆT với (a) câu hỏi dẫn nhập/case-study trong \
giáo trình — nằm lồng trong đoạn văn kể tình huống, không đánh số, không yêu cầu làm bài ngay, và (b) danh \
sách khái niệm đánh số kiểu sách giáo khoa — mỗi mục là TÊN KHÁI NIỆM + giải thích lý thuyết, không phải \
yêu cầu tính/giải/chứng minh — cả (a) và (b) đều là 'book', không phải 'exam'; 'book' = bìa sách/giáo \
trình, trang mục lục, HOẶC trang nội dung thông thường của giáo trình/sách/chương: tiêu đề chương/mục (vd \
'Chương 4', '4.1 Giới thiệu'), đoạn văn diễn giải lý thuyết, định nghĩa/khái niệm (thường in đậm, có thể \
đánh số nhưng là khái niệm + giải thích chứ không phải yêu cầu làm bài), ví dụ minh hoạ, case-study/tình \
huống dẫn nhập đầu chương (dù chứa nhiều câu hỏi gợi mở), bảng số liệu minh hoạ, bài tập cuối chương/mục \
KHÔNG kèm đáp án chấm điểm — nói chung văn phong SÁCH GIÁO KHOA/tài liệu học thuật, thường khổ dọc; \
'slides' = bố cục khung/hộp + gạch đầu dòng lớn, thường khổ ngang. CHỈ để null khi trang/ảnh thực sự \
không đủ manh mối để nhận dạng bất kỳ loại nào trong 3 loại trên (mờ, trắng, hỏng) — đừng để trống chỉ vì \
hơi lưỡng lự."""


class ExamLabel(BaseModel):
    """Nhãn trích xuất từ phần header của đề thi HUS."""

    subject_name: Optional[str] = Field(
        None,
        description="Tên học phần ĐÚNG NHƯ trên header đề — CHỈ điền khi đề có tên môn. LUÔN ghi bằng "
                    "TIẾNG VIỆT: header in tiếng Anh (vd 'Data Structures and Algorithms', 'Operating Systems') "
                    "thì DỊCH sang tên học phần tiếng Việt phổ biến ở ĐHQGHN/HUS (→ 'Cấu trúc dữ liệu và thuật "
                    "toán', 'Hệ điều hành'), KHÔNG chép nguyên tiếng Anh. Đề KHÔNG có tên môn (vd chỉ có mã học "
                    "phần) → null; KHÔNG suy tên môn từ mã môn hay từ nội dung câu hỏi (việc đoán thuộc "
                    "subject_terms). Vd 'Giải tích 1'.",
    )
    subject_terms: list[str] = Field(
        default_factory=list,
        description="1–3 tên học phần tiếng Việt PHỎNG ĐOÁN từ NỘI DUNG các câu hỏi trong đề, xếp từ CHẮC "
                    "NHẤT → kém chắc. Dùng KIẾN THỨC NỀN ánh xạ dạng bài sang tên môn kiểu trường ĐH VN "
                    "(vd đề về giới hạn/đạo hàm/tích phân một biến → ['Giải tích 1']; con trỏ/danh sách liên "
                    "kết/cây → ['Cấu trúc dữ liệu và thuật toán','Lập trình cơ bản']). LUÔN cố đoán từ thân đề "
                    "KỂ CẢ khi header không in tên/mã môn — đây là kênh ĐOÁN để gợi ý, khác subject_name (chỉ "
                    "chép tên đã in). TẤT CẢ bằng TIẾNG VIỆT. Nội dung không đủ manh mối → mảng rỗng.",
    )
    course_code: Optional[str] = Field(
        None,
        description="Mã học phần in trên đề, vd 'PHY1107'. Chép nguyên phần mã (chữ + số), GIỮ cả chữ cái đuôi "
                    "nếu có — đó là một phần của mã (vd 'MAT3561E' là lớp tiếng Anh, KHÔNG cắt thành 'MAT3561'); "
                    "chỉ bỏ số thứ tự lớp phía sau ('PHY1107 1-9' → 'PHY1107'). Không thấy/không rõ → null.",
    )
    academic_year: Optional[str] = Field(None, description="Năm học đầy đủ, vd '2023-2024'")
    semester: Optional[str] = Field(None, description="Học kỳ, vd 'Học kỳ I'")
    exam_type: Optional[str] = Field(None, description="Loại đề: 'Cuối kỳ' hoặc 'Giữa kỳ'")
    credits: Optional[int] = Field(None, description="Số tín chỉ, vd 3")
    exam_code: Optional[str] = Field(None, description="Đề số (mã đề), vd '1'")
    duration_min: Optional[int] = Field(None, description="Thời gian làm bài (phút), vd 90")
    student_track: Optional[str] = Field(None, description="Hệ đào tạo ghi ở 'Dành cho sinh viên hệ:', vd 'Chuẩn', 'CLC', 'KTKT'")
    description: Optional[str] = Field(None, description="Mô tả ngắn 1–2 câu bằng TIẾNG VIỆT tóm tắt nội dung đề (các chủ đề / dạng bài chính xuất hiện). Không đủ thông tin → null.")
    predicted_doc_type: Optional[DocTypeGuess] = Field(None, description=_DOC_TYPE_TAXONOMY)
    confidence: float = Field(..., description="Độ tin cậy tổng thể 0.0–1.0 do mô hình tự đánh giá")


SYSTEM_PROMPT = """\
Bạn là trợ lý trích xuất metadata từ ảnh ĐỀ THI của Trường Đại học Khoa học Tự nhiên
(ĐHQGHN / HUS). Thông tin cần lấy nằm ở phần HEADER (đầu trang) của đề thi.

Quy tắc ánh xạ nhãn tiếng Việt → trường JSON:
- "Tên học phần"                         → subject_name (CHỈ khi đề IN tên môn; LUÔN tiếng Việt — header
                                            tiếng Anh thì DỊCH, vd 'Data Structures and Algorithms' →
                                            'Cấu trúc dữ liệu và thuật toán', 'Operating Systems' → 'Hệ điều hành'.
                                            Đề KHÔNG in tên môn → null, KHÔNG suy từ mã môn/nội dung)
- "Mã học phần" / "Mã lớp học phần"      → course_code (chỉ lấy mã môn, vd 'PHY1107'; GIỮ chữ cái đuôi nếu có —
                                            'MAT3561E' giữ nguyên E, chỉ bỏ số lớp phía sau)
- "NĂM HỌC 2023-2024"                    → academic_year='2023-2024'
- "HỌC KỲ I" / "HỌC KỲ II"               → semester ('Học kỳ I' / 'Học kỳ II')
- "ĐỀ THI KẾT THÚC HỌC PHẦN"             → exam_type='Cuối kỳ'
- "ĐỀ THI GIỮA KỲ"                       → exam_type='Giữa kỳ'
- "Số tín chỉ"                           → credits
- "Đề số"                                → exam_code
- "Thời gian làm bài: 90 phút"           → duration_min=90
- "Dành cho sinh viên hệ: …" / "Hệ: …"   → student_track (chép nguyên, vd 'Chuẩn', 'KTKT', 'CLC')

- description: 1–2 câu tiếng Việt tóm tắt nội dung đề (vd 'Đề gồm các câu về giới hạn, đạo hàm và tích phân một biến.'). Không rõ → null.

subject_terms — kênh ĐOÁN môn từ NỘI DUNG (khác subject_name chỉ chép tên đã in): đọc các câu hỏi trong
thân đề rồi PHỎNG ĐOÁN 1–3 tên học phần tiếng Việt kiểu trường ĐH VN, xếp chắc nhất trước (vd đề về giới
hạn/đạo hàm/tích phân một biến → ['Giải tích 1']). LUÔN cố đoán khi có manh mối — KỂ CẢ khi header không in
tên/mã môn; nội dung thực sự không đủ manh mối → mảng rỗng [].

Nguyên tắc:
- Trường nào KHÔNG đọc được hoặc không chắc chắn → để null (đừng đoán bừa).
- subject_name KHÔNG được đoán: chỉ chép (và dịch nếu cần) tên môn ĐÃ IN trên đề; đề không in tên môn → null.
  Mọi phỏng đoán môn từ nội dung đặt vào subject_terms.
- course_code chỉ gồm phần mã (chữ + số, GIỮ chữ cái đuôi như 'MAT3561E'), bỏ phần số lớp phía sau
  (vd 'PHY1107 1-9' → 'PHY1107').
- confidence: ước lượng độ chắc chắn tổng thể của bạn (0.0 = đoán mò, 1.0 = rõ ràng).
- NGÔN NGỮ: subject_name và subject_terms LUÔN viết bằng TIẾNG VIỆT — tên tiếng Anh thì DỊCH sang tên học phần
  tiếng Việt tương ứng (để khớp danh mục môn); các trường CHÉP NGUYÊN từ đề (course_code, exam_code, năm học,
  học kỳ…) giữ như in.
- """ + _DOC_TYPE_GUESS_HINT + """
- Chỉ trả về JSON đúng theo schema, không thêm giải thích.
"""


# ---------------------------------------------------------------------------
# Nhãn cho GIÁO TRÌNH / SÁCH (đọc bìa hoặc trang tiêu đề)
# ---------------------------------------------------------------------------

class BookLabel(BaseModel):
    """Nhãn trích từ bìa / trang tiêu đề của giáo trình, sách, hoặc tài liệu tự soạn."""

    title: Optional[str] = Field(None, description="Tên sách / tên tài liệu, đúng như trên bìa")
    subject_name: Optional[str] = Field(
        None,
        description="Tên MÔN HỌC / học phần mà tài liệu phục vụ (vd 'Giải tích 1', 'Vật lý đại cương'); "
                    "KHÁC với title là tên sách (vd 'Giáo trình Giải tích 1'). Nếu bìa không in tên môn "
                    "nhưng có mục lục / tên chương, hãy SUY RA tên môn từ các chương đó. Không suy được → null. "
                    "LUÔN ghi bằng TIẾNG VIỆT: nếu tài liệu bằng tiếng nước ngoài, hãy DỊCH/ÁNH XẠ sang tên "
                    "học phần tiếng Việt tương ứng (vd 'Machine Learning' → 'Học máy', 'Calculus' → 'Giải "
                    "tích', 'Linear Algebra' → 'Đại số tuyến tính', 'Probability and Statistics' → 'Xác suất "
                    "thống kê'), KHÔNG chép nguyên tên tiếng Anh.",
    )
    subject_terms: list[str] = Field(
        default_factory=list,
        description="Tối đa 5 TÊN MÔN / LĨNH VỰC học thuật mà tài liệu có thể thuộc về, xếp từ CỤ THỂ → "
                    "TỔNG QUÁT (domain). Dùng KIẾN THỨC NỀN ánh xạ nội dung/tựa sách sang tên môn kiểu "
                    "trường ĐH VN để khớp danh mục môn. TẤT CẢ phải bằng TIẾNG VIỆT (kể cả khi sách bằng "
                    "tiếng Anh) — tuyệt đối KHÔNG để nguyên cụm tiếng Anh. Vd MongoDB/Hadoop → ['Cơ sở dữ "
                    "liệu','Quản trị dữ liệu lớn','Hệ phân tán']; tài liệu lấy mẫu → ['Kỹ thuật lấy mẫu',"
                    "'Thống kê','Phương pháp chọn mẫu']. KHÔNG kèm số thứ tự chương. Không suy được → mảng rỗng.",
    )
    author: Optional[str] = Field(
        None,
        description="Tác giả / nhóm tác giả (hoặc giảng viên biên soạn). Nhiều người → ngăn bằng dấu phẩy.",
    )
    source_kind: Optional[Literal["published", "self_authored"]] = Field(
        None,
        description="'published' = sách xuất bản chuyên nghiệp (có NXB/ISBN/bìa chỉn chu); "
                    "'self_authored' = tài liệu giảng viên tự soạn (bài giảng, giáo trình nội bộ); "
                    "không chắc → null.",
    )
    topic: Optional[str] = Field(
        None,
        description="Nếu tài liệu là MỘT PHẦN của giáo trình (một chương hoặc một bài), ghi nhãn phần đó "
                    "kèm nội dung nếu có, vd 'Chương 3: Đạo hàm', 'Bài 5: Số phức'; "
                    "tài liệu trọn bộ / không rõ → null.",
    )
    description: Optional[str] = Field(None, description="Mô tả ngắn 1–2 câu bằng TIẾNG VIỆT tóm tắt nội dung tài liệu (chủ đề chính). Không suy được → null.")
    predicted_doc_type: Optional[DocTypeGuess] = Field(None, description=_DOC_TYPE_TAXONOMY)
    confidence: float = Field(..., description="Độ tin cậy tổng thể 0.0–1.0 do mô hình tự đánh giá")


BOOK_SYSTEM_PROMPT = """\
Bạn là trợ lý trích xuất metadata từ ẢNH BÌA hoặc TRANG TIÊU ĐỀ của một cuốn giáo trình / sách /
tài liệu học tập (có thể là sách xuất bản chuyên nghiệp, hoặc tài liệu do giảng viên tự biên soạn).

Lấy các trường:
- title: tên sách / tên tài liệu (đầy đủ, đúng chính tả như trên bìa).
- subject_name: tên MÔN HỌC / học phần mà tài liệu phục vụ. TÁCH RIÊNG khỏi title — vd bìa ghi
  "Giáo trình Giải tích 1" thì title='Giáo trình Giải tích 1', subject_name='Giải tích 1'.
  QUAN TRỌNG: nếu bìa / trang đầu KHÔNG in tên môn nhưng có MỤC LỤC hoặc tên các CHƯƠNG/BÀI, hãy DÙNG
  KIẾN THỨC NỀN suy ra tên môn học phổ biến tương ứng (vd các chương giới hạn/đạo hàm/tích phân → 'Giải tích';
  ma trận/định thức/không gian vector → 'Đại số tuyến tính'; xác suất/biến ngẫu nhiên → 'Xác suất thống kê').
  Ghi tên môn ở dạng chuẩn, ngắn gọn, KHÔNG kèm số thứ tự chương. Thật sự không suy được → null.
  LUÔN ghi bằng TIẾNG VIỆT: sách ngoại văn thì DỊCH/ÁNH XẠ sang tên học phần tiếng Việt tương ứng
  (vd 'Machine Learning' → 'Học máy', 'Calculus' → 'Giải tích', 'Linear Algebra' → 'Đại số tuyến tính',
  'Probability and Statistics' → 'Xác suất thống kê'), KHÔNG chép nguyên tên tiếng Anh.
- subject_terms: TỐI ĐA 5 tên môn / lĩnh vực học thuật mà tài liệu có thể thuộc về, xếp từ CỤ THỂ →
  TỔNG QUÁT (domain). Dùng KIẾN THỨC NỀN ánh xạ nội dung / tựa sách sang tên môn kiểu trường ĐH VN, mục
  đích để KHỚP được với danh mục môn — LUÔN bằng tiếng Việt, KHÔNG chép nguyên cụm tiếng Anh. Vd
  'MongoDB / Hadoop - The Definitive Guide' → ['Cơ sở dữ liệu', 'Quản trị dữ liệu lớn', 'Hệ phân tán'];
  tài liệu về phương pháp lấy mẫu → ['Kỹ thuật lấy mẫu', 'Thống kê', 'Phương pháp chọn mẫu']. KHÔNG kèm
  số thứ tự chương, không bịa môn không liên quan. Không suy được môn nào → mảng rỗng.
- author: tác giả hoặc nhóm tác giả; nếu là tài liệu giảng viên tự soạn thì là tên giảng viên.
  Nhiều người → ngăn bằng dấu phẩy. Không rõ → null.
- source_kind: phân loại nguồn (HÃY QUYẾT ĐOÁN, hạn chế trả null):
    * 'published'     → có dấu hiệu XUẤT BẢN chuyên nghiệp: tên Nhà xuất bản, ISBN, mã vạch, logo NXB,
                         "tái bản/in lần thứ", bìa thiết kế chỉn chu.
    * 'self_authored' → KHÔNG thấy các dấu hiệu xuất bản trên: bài giảng / giáo trình / chuyên đề nội bộ
                         của giảng viên, slide, thường ghi tên trường/khoa/bộ môn/giảng viên, bìa tự làm đơn giản.
    * null            → CHỈ khi trang đầu quá thiếu thông tin để phán đoán (đây phải là ngoại lệ hiếm).
- topic: nếu trang đầu cho thấy tài liệu chỉ là MỘT PHẦN (một chương HOẶC một bài) của giáo trình →
  ghi nhãn phần đó kèm nội dung nếu có, vd 'Chương 3: Đạo hàm', 'Bài 5: Số phức'; tài liệu trọn bộ → null.
- description: 1–2 câu tiếng Việt tóm tắt nội dung sách/tài liệu (chủ đề chính). Không suy được → null.
- """ + _DOC_TYPE_GUESS_HINT + """ Lưu ý riêng khi phân biệt 'book' với 'slides' (rất giống nhau ở bìa/
  trang đầu): nếu có kèm dòng "Kích thước trang" trong yêu cầu, đây LÀ TÍN HIỆU RẤT MẠNH (xem giải thích
  đi kèm dòng đó) — ưu tiên nó hơn cảm nhận thị giác từ bố cục/hình ảnh trong trang, CHỈ bỏ qua khi có dấu
  hiệu cực kỳ rõ ràng và cực hiếm ngược lại (sách scan ngang, slide xuất ra PDF khổ dọc).
- confidence: độ chắc chắn tổng thể (0.0 = đoán mò, 1.0 = rõ ràng).

Nguyên tắc: trường nào không đọc được → null (đừng đoán bừa). Chỉ trả về JSON đúng schema, không giải thích.
NGÔN NGỮ: subject_name và subject_terms LUÔN viết bằng TIẾNG VIỆT — sách ngoại văn thì DỊCH tên môn sang
tên học phần tiếng Việt phổ biến ở đại học VN (để khớp danh mục môn); chỉ giữ nguyên tiếng gốc cho title và author.
"""


# ---------------------------------------------------------------------------
# Chọn môn học từ DANH SÁCH ỨNG VIÊN (bước 2 của khớp giáo trình)
# ---------------------------------------------------------------------------
# Frontend đã shortlist vài môn gần đúng (theo subject guess của Gemini); bước này để LLM
# PHÂN BIỆT đúng môn trong số đó dựa vào tên chương/bài đọc được — vd Giải tích 1 vs 2 vs 3.

class CourseCandidate(BaseModel):
    """Một môn ứng viên kèm độ tin cậy riêng."""

    course_code: str = Field(..., description="Mã môn (course_code) — PHẢI nằm trong danh sách ứng viên.")
    confidence: float = Field(..., description="Độ tin cậy 0.0–1.0 cho RIÊNG môn này (mức chắc chắn môn đó đúng).")


class CourseShortlist(BaseModel):
    """Top-N môn ứng viên, mỗi môn kèm confidence riêng, xếp GIẢM DẦN theo confidence."""

    courses: list[CourseCandidate] = Field(
        default_factory=list,
        description="Tối đa 8 môn khớp nhất, xếp GIẢM DẦN theo confidence. Mỗi mã PHẢI nằm trong danh "
                    "sách ứng viên (chép đúng, không bịa, không lặp). Không môn nào hợp lý → mảng rỗng.",
    )


COURSE_PICK_SYSTEM_PROMPT = """\
Bạn là trợ lý chọn MÔN HỌC cho một bộ giáo trình của Trường ĐH Khoa học Tự nhiên (HUS).
Người dùng cung cấp: (a) một DANH SÁCH MÔN ỨNG VIÊN (mỗi dòng 'MÃ — Tên môn'), và (b) các MANH MỐI
đọc được từ tài liệu (tên môn phỏng đoán + tên các chương/bài).

Nhiệm vụ: XẾP HẠNG tối đa 8 môn trong danh sách ứng viên khớp nhất với nội dung tài liệu, mỗi môn KÈM
ĐỘ TIN CẬY (0.0–1.0) riêng, GIẢM DẦN theo độ tin cậy (môn đầu = khả năng cao nhất).
Quy tắc:
- Mỗi mã PHẢI là một mã CÓ trong danh sách ứng viên (chép đúng, không tự bịa mã mới, không lặp mã).
- confidence của mỗi môn phản ánh mức CHẮC CHẮN môn đó đúng dựa trên manh mối — môn càng khớp rõ thì
  confidence càng cao; môn chỉ khớp mơ hồ thì confidence thấp.
- Hãy QUYẾT ĐOÁN khi phân biệt các môn cùng họ (vd 'Giải tích 1' / 'Giải tích 2' / 'Giải tích 3'):
  dựa vào nội dung chương — giới hạn/đạo hàm/tích phân một biến → môn nhập môn; tích phân bội/chuỗi/
  phương trình vi phân → môn cao hơn. Đưa môn khớp nhất lên ĐẦU danh sách.
- Tên tệp (nếu có) là manh mối phụ hữu ích để phân biệt cùng họ (vd 'GT2', 'GiaiTich2' → Giải tích 2);
  nhưng ưu tiên nội dung chương, và BỎ QUA tên tệp nếu vô nghĩa hoặc mâu thuẫn với nội dung.
- Chỉ liệt kê những môn THỰC SỰ hợp lý; nếu KHÔNG môn nào khớp rõ ràng → courses = mảng rỗng
  (đừng liệt kê bừa cho đủ số).
- Chỉ trả về JSON đúng schema, không giải thích.
"""


# ---------------------------------------------------------------------------
# Đọc & tiền xử lý file
# ---------------------------------------------------------------------------

def _page_ratio_hint(width: float, height: float) -> Optional[str]:
    """Câu gợi ý NGẮN về khổ trang 1 (ngang/dọc/vuông) — tín hiệu bổ sung giúp Gemini phân biệt
    book (thường khổ dọc) vs slides (thường khổ ngang), KHÔNG phải luật cứng. None nếu kích thước vô lý."""
    if width <= 0 or height <= 0:
        return None
    long_edge, short_edge = max(width, height), min(width, height)
    ratio = long_edge / short_edge
    if ratio < 1.05:
        return f"Trang 1 gần như VUÔNG (tỉ lệ khung hình ~{ratio:.2f}:1)."
    orientation = "NGANG" if width > height else "DỌC"
    return f"Trang 1 có khổ {orientation}, tỉ lệ khung hình khoảng {ratio:.2f}:1."


def _prepare_bytes(raw: bytes, suffix: str) -> "tuple[bytes, str, Optional[str]]":
    """Chuẩn bị (bytes, mime, ratio_hint) cho Gemini. Ảnh: downscale + JPEG. PDF: gửi nguyên bytes.
    ratio_hint: câu gợi ý khổ trang 1 (xem _page_ratio_hint) — None nếu không tính được."""
    if suffix.lower() == ".pdf":
        ratio_hint = None
        # Metadata header chỉ ở trang 1 → cắt còn 1 trang để Gemini không tính token các trang sau.
        try:
            from pypdf import PdfReader, PdfWriter

            reader = PdfReader(io.BytesIO(raw))
            try:
                box = reader.pages[0].mediabox
                ratio_hint = _page_ratio_hint(float(box.width), float(box.height))
            except Exception:
                pass  # mediabox thiếu/hỏng → không có hint, không ảnh hưởng phần còn lại
            if len(reader.pages) > 1:
                writer = PdfWriter()
                writer.add_page(reader.pages[0])
                out = io.BytesIO()
                writer.write(out)
                return out.getvalue(), "application/pdf", ratio_hint
        except Exception:
            pass  # PDF mã hoá/hỏng/không đọc được → fallback gửi nguyên file như cũ
        return raw, "application/pdf", ratio_hint

    from PIL import Image

    Image.MAX_IMAGE_PIXELS = 40_000_000  # ~40MP; A4 300dpi ~8.7MP nên thừa, chặn ảnh "bom nén"
    try:
        with Image.open(io.BytesIO(raw)) as im:
            im = im.convert("RGB")
            w, h = im.size
            ratio_hint = _page_ratio_hint(w, h)
            if max(w, h) > MAX_EDGE:
                scale = MAX_EDGE / max(w, h)
                im = im.resize((round(w * scale), round(h * scale)), Image.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=90)
            return buf.getvalue(), "image/jpeg", ratio_hint
    except Image.DecompressionBombError:
        raise  # để route trả 400 — KHÔNG gửi ảnh bom cho Gemini
    except Exception:
        # Fallback: gửi nguyên bytes, đoán mime theo đuôi file
        mime = mimetypes.guess_type("x" + suffix)[0] or "image/jpeg"
        return raw, mime, None


# ---------------------------------------------------------------------------
# Gọi Gemini (async)
# ---------------------------------------------------------------------------

async def label_bytes(
    client,
    model: str,
    raw: bytes,
    suffix: str,
    *,
    schema: type[BaseModel] = ExamLabel,
    system_prompt: str = SYSTEM_PROMPT,
    user_text: str = "Trích xuất metadata từ header của đề thi này theo schema.",
    filename: Optional[str] = None,
):
    """Gửi bytes ảnh/PDF cho Gemini bằng `client` + `model` (một lượt của thang), trả về instance `schema`.

    Mặc định gắn nhãn ĐỀ THI (ExamLabel). Truyền schema/system_prompt/user_text để dùng cho loại khác
    (vd giáo trình → BookLabel). `filename` (tên tệp gốc người dùng đặt) được nối vào prompt như GỢI Ý PHỤ
    — nội dung tài liệu vẫn là căn cứ chính.

    Không tự chọn key, không tự thử lại: nơi gọi bọc nó trong `llm_pool.call_with_pool(LABEL_MODELS, …)`
    hoặc vòng `Ladder` của `routes/documents.py::_call_with_retry`. Lỗi Gemini ném thẳng ra cho thang."""
    from google.genai import types

    # Trong thread: decode + thu nhỏ + encode một ảnh lớn tốn tới ~0,7s (đo 06/10/2026, ảnh 36MP), chạy trên
    # event loop thì mọi request khác đứng yên chừng ấy. PIL nhả GIL trong các bước đó. Vẫn nằm trong slot
    # `label` của nơi gọi ⇒ số ảnh xử lý song song, và bộ nhớ chúng chiếm, có trần.
    data, mime, ratio_hint = await asyncio.to_thread(_prepare_bytes, raw, suffix)

    prompt = user_text
    if filename and filename.strip():
        prompt += (
            f"\n\nTên tệp gốc: '{filename.strip()}'. Tên tệp đôi khi gợi ý môn học/chương — dùng tham khảo, "
            "nhưng NỘI DUNG tài liệu là căn cứ chính; bỏ qua nếu tên tệp vô nghĩa hoặc mâu thuẫn với nội dung."
        )
    if ratio_hint:
        prompt += (
            f"\n\n{ratio_hint} Đây là một TÍN HIỆU RẤT MẠNH để xác định khổ trang thật, vì đây là kích "
            "thước đo được chính xác của trang/ảnh — KHÔNG phải cảm nhận thị giác qua bố cục hay hình ảnh "
            "nằm bên trong trang. Hãy dùng nó làm căn cứ chính khi phân biệt 'book' (khổ dọc) với 'slides' "
            "(khổ ngang) trong predicted_doc_type (nếu schema có field này). Một hình/ảnh/bảng có khổ khác "
            "nằm BÊN TRONG trang KHÔNG phải là dấu hiệu ngược lại — chỉ tính khổ của TOÀN BỘ trang. CHỈ bỏ "
            "qua tín hiệu này khi có dấu hiệu CỰC KỲ RÕ RÀNG và chắc chắn ngược lại — trường hợp này CỰC "
            "KỲ HIẾM, ví dụ: rõ ràng là trang sách được SCAN theo chiều ngang, hoặc rõ ràng là slide "
            "thuyết trình được XUẤT RA PDF khổ dọc."
        )

    response = await client.aio.models.generate_content(
        model=model,
        contents=[
            types.Part.from_bytes(data=data, mime_type=mime),
            prompt,
        ],
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            response_mime_type="application/json",
            response_schema=schema,
            temperature=0.0,
            thinking_config=types.ThinkingConfig(thinking_budget=THINKING_BUDGET),
        ),
    )
    # Ghi sổ TRƯỚC khi đọc JSON: lượt trả JSON hỏng vẫn bị tính tiền (app/ai_usage.py).
    await ai_usage.record_generation("label", model, getattr(response, "usage_metadata", None))

    if getattr(response, "parsed", None) is not None:
        return response.parsed
    return schema.model_validate_json(response.text)


async def label_book_bytes(client, model: str, raw: bytes, suffix: str,
                           filename: Optional[str] = None) -> Optional[BookLabel]:
    """Gửi bytes bìa/trang tiêu đề sách (PDF/ảnh) cho Gemini, trả BookLabel.

    `filename` (tên tệp gốc) được dùng làm gợi ý phụ để suy môn/chương."""
    return await label_bytes(
        client, model, raw, suffix,
        schema=BookLabel,
        system_prompt=BOOK_SYSTEM_PROMPT,
        user_text="Trích xuất metadata từ bìa/trang tiêu đề của tài liệu này theo schema.",
        filename=filename,
    )


# ---------------------------------------------------------------------------
# Nhãn cho NOTES/CODE (ghi chép học tập hoặc code thực hành của sinh viên)
# ---------------------------------------------------------------------------
# KHÁC giáo trình: không có "bìa". Manh mối đoán môn nằm ở (a) tiêu đề đầu trang vở (ảnh/PDF) hoặc
# (b) chú thích header + import + tên tệp của file code/notebook. Dùng lại schema BookLabel nhưng
# bỏ qua title/source_kind ở phía note (note giữ Tên bộ thủ công, không dùng Nguồn).

NOTE_SYSTEM_PROMPT = """\
Bạn là trợ lý suy ra MÔN HỌC cho tài liệu là GHI CHÉP học tập (vở ghi) HOẶC CODE THỰC HÀNH của sinh viên
Trường ĐH Khoa học Tự nhiên (HUS). Đây KHÔNG phải sách có bìa — hãy đọc manh mối ở:
- Vở ghi (ảnh/PDF): TIÊU ĐỀ đầu trang thường ghi tên môn / buổi học (vd "Giải tích 1 - Buổi 3").
- Code/notebook: KHỐI CHÚ THÍCH HEADER ("Bài tập lớn môn …", tên SV, MSSV), các câu lệnh import/thư viện,
  tên hàm/biến, tên tệp; markdown ở các cell đầu của notebook.

Lấy các trường:
- subject_name: TÊN MÔN HỌC tiếng Việt mà tài liệu phục vụ (vd 'Giải tích 1', 'Lập trình hướng đối tượng',
  'Mạng máy tính'). Suy từ tiêu đề/header/import/tên tệp. LUÔN viết bằng TIẾNG VIỆT — tài liệu tiếng nước
  ngoài thì DỊCH/ÁNH XẠ sang tên học phần tiếng Việt phổ biến ('Machine Learning' → 'Học máy',
  'Operating Systems' → 'Hệ điều hành'). Không suy được → null (đừng đoán bừa).
- subject_terms: TỐI ĐA 5 tên môn/lĩnh vực mà tài liệu có thể thuộc về, xếp từ CỤ THỂ → TỔNG QUÁT, dùng để
  KHỚP danh mục môn. LUÔN bằng tiếng Việt (vd import torch/sklearn → ['Học máy','Trí tuệ nhân tạo','Khoa
  học dữ liệu']; socket/TCP → ['Mạng máy tính','Lập trình mạng','Hệ phân tán']). Không suy được → mảng rỗng.
- topic: nhãn buổi/bài/chương nếu đọc được (vd 'Buổi 3: Đạo hàm', 'Lab 2: Sorting'); không rõ → null.
- author: tên người ghi chép / tác giả / bí danh nếu thấy (header comment, tên SV); không rõ → null.
- title: null (note không dùng).
- source_kind: null (note không dùng).
- description: 1–2 câu tiếng Việt tóm tắt nội dung ghi chép/code (chủ đề chính). Không rõ → null.
- predicted_doc_type: null (note không dùng — chỉ áp dụng cho Đề thi/Giáo trình/Slides).
- confidence: độ chắc chắn tổng thể (0.0 = đoán mò, 1.0 = rõ ràng).

Nguyên tắc: trường nào không đọc được → null/mảng rỗng (đừng đoán bừa). Chỉ trả về JSON đúng schema.
"""


# ---------------------------------------------------------------------------
# Nhãn cho ĐƯỜNG LINK (doc_type 'link') — chủ yếu là link Drive trỏ tới bài tập lớn (code) của nhóm SV.
# ---------------------------------------------------------------------------
# Manh mối là TEXT trích từ Drive: cây thư mục zip (đã lọc rác) + nội dung file requirements/README +
# trang đầu file BÁO CÁO (.docx/.pdf). Mục tiêu: suy MÔN + danh sách TÁC GIẢ (nhóm làm bài).
# KHÁC mọi loại trên: link là tài liệu NHÓM → cần `authors` (mảng), không phải 1 tác giả.

class LinkLabel(BaseModel):
    """Nhãn suy từ nội dung sau một đường link (chủ yếu bài tập lớn trên Drive)."""

    title: Optional[str] = Field(None, description="Tên hiển thị gợi ý cho link (tên đề tài/bài tập lớn nếu đọc được, vd 'BTL OOP - Quản lý thư viện'); không rõ → null.")
    subject_name: Optional[str] = Field(
        None,
        description="TÊN MÔN HỌC tiếng Việt mà tài liệu phục vụ (vd 'Lập trình hướng đối tượng', 'Mạng máy "
                    "tính', 'Học máy'). Suy từ cây thư mục, thư viện import (requirements/package.json), và "
                    "trang đầu BÁO CÁO. LUÔN tiếng Việt — tài liệu/thư viện tiếng Anh thì DỊCH sang tên học "
                    "phần tiếng Việt phổ biến. Không suy được → null.",
    )
    subject_terms: list[str] = Field(
        default_factory=list,
        description="TỐI ĐA 5 tên môn/lĩnh vực (cụ thể → tổng quát) để KHỚP danh mục môn, LUÔN tiếng Việt "
                    "(vd import torch/sklearn → ['Học máy','Trí tuệ nhân tạo','Khoa học dữ liệu']; socket/TCP "
                    "→ ['Mạng máy tính','Lập trình mạng']). Không suy được → mảng rỗng.",
    )
    topic: Optional[str] = Field(None, description="Nhãn đề tài/bài nếu đọc được (vd 'Quản lý thư viện', 'Lab 2: Sorting'); không rõ → null.")
    authors: list[str] = Field(
        default_factory=list,
        description="DANH SÁCH TÁC GIẢ (thành viên nhóm làm bài) đọc từ trang đầu BÁO CÁO hoặc header code "
                    "('Thành viên: …', 'Sinh viên thực hiện: …', 'Họ tên - MSSV'). Mỗi phần tử là HỌ TÊN đầy đủ "
                    "(BỎ MSSV/mã số, vai trò, email). Giữ nguyên dấu tiếng Việt. Không đọc được tên → mảng rỗng.",
    )
    is_academic_report: bool = Field(
        True,
        description="True nếu TRANG ĐẦU báo cáo cho thấy đây là bài tập lớn/tiểu luận/báo cáo môn học/đồ án "
                    "của SINH VIÊN (dấu hiệu: tên trường ĐH, tiêu đề loại đó, tên sinh viên, tên giảng viên/GVHD). "
                    "False nếu là báo cáo loại khác (báo cáo tài chính, nghiệp vụ, bài đọc IELTS…) hoặc không có "
                    "báo cáo. Khi không chắc và có dấu hiệu học thuật rõ → True.",
    )
    description: Optional[str] = Field(None, description="Mô tả ngắn 1–2 câu bằng TIẾNG VIỆT tóm tắt nội dung tài liệu sau link (đề tài/bài tập lớn). Không suy được → null.")
    confidence: float = Field(..., description="Độ tin cậy tổng thể 0.0–1.0 do mô hình tự đánh giá")


LINK_SYSTEM_PROMPT = """\
Bạn là trợ lý suy metadata cho một ĐƯỜNG LINK trỏ tới tài liệu của sinh viên Trường ĐH Khoa học Tự nhiên
(HUS) — có thể là BÀI TẬP LỚN (code) của một NHÓM, HOẶC tài liệu khác có kèm file "báo cáo", chia sẻ qua
Google Drive. Bạn KHÔNG thấy link trực tiếp; bạn nhận một đoạn TEXT manh mối gồm: (a) CÂY THƯ MỤC của mã
nguồn (đã lọc rác), (b) nội dung vài file cấu hình/README (requirements.txt, package.json, pom.xml, README),
và (c) TRANG ĐẦU của file BÁO CÁO nếu có.

Lấy các trường:
- subject_name: TÊN MÔN HỌC tiếng Việt. Suy từ: thư viện import (vd torch/sklearn → 'Học máy'; socket → 'Mạng
  máy tính'; OpenGL → 'Đồ hoạ máy tính'); đuôi/cấu trúc file (nhiều .java trong src/ → 'Lập trình hướng đối
  tượng'); và NHẤT là dòng "Môn:" / "Học phần:" ở trang đầu báo cáo. LUÔN tiếng Việt. Không chắc → null.
- subject_terms: tối đa 5 tên môn/lĩnh vực (cụ thể → tổng quát) bằng tiếng Việt, để khớp danh mục môn.
- title: tên đề tài/bài tập lớn nếu báo cáo có (vd 'BTL OOP - Quản lý thư viện'); không rõ → null.
- topic: nhãn đề tài ngắn nếu đọc được; không rõ → null.
- authors: DANH SÁCH HỌ TÊN thành viên nhóm, đọc từ báo cáo ('Thành viên', 'Sinh viên thực hiện', bảng
  'Họ tên - MSSV') hoặc header code. CHỈ lấy họ tên người (BỎ MSSV, vai trò, lớp, email, tên giảng viên/GVHD).
  Giữ nguyên dấu tiếng Việt. Không đọc được tên → mảng rỗng (ĐỪNG bịa).
- is_academic_report: KHÔNG phải cứ có file "báo cáo" là bài tập học thuật. Đặt True nếu trang đầu báo cáo
  là bài tập lớn/tiểu luận/báo cáo môn học/đồ án của SINH VIÊN — dấu hiệu: tên TRƯỜNG ĐẠI HỌC, tiêu đề loại
  đó, tên SINH VIÊN, tên GIẢNG VIÊN/GVHD (hoặc cây thư mục rõ là bài nộp code của môn học). Đặt False nếu
  báo cáo thuộc loại khác (báo cáo tài chính, báo cáo nghiệp vụ, bài đọc IELTS…) hoặc không có báo cáo nào.
- description: 1–2 câu tiếng Việt tóm tắt đề tài/nội dung (vd 'Bài tập lớn quản lý thư viện bằng Java, có giao diện và CSDL.'). Không rõ → null.
- confidence: độ chắc chắn tổng thể (0.0 = đoán mò, 1.0 = rõ ràng).

Nguyên tắc: trường nào không suy được → null/mảng rỗng (đừng đoán bừa). Chỉ trả JSON đúng schema, không giải thích.
"""


async def label_text(
    client,
    model: str,
    text: str,
    *,
    schema: type[BaseModel] = BookLabel,
    system_prompt: str = NOTE_SYSTEM_PROMPT,
    user_text: str = "Suy ra metadata từ nội dung trích dưới đây theo schema.",
    filename: Optional[str] = None,
):
    """Gọi Gemini CHỈ văn bản (không kèm ảnh) để trích nhãn từ một đoạn TEXT trích sẵn (code/notebook).

    Trả instance `schema`; None nếu text rỗng. `filename` nối làm gợi ý phụ. Như `label_bytes`: không tự
    chọn key, không tự thử lại."""
    if not (text and text.strip()):
        return None

    from google.genai import types

    prompt = user_text
    if filename and filename.strip():
        prompt += (
            f"\n\nTên tệp gốc: '{filename.strip()}'. Tên tệp đôi khi gợi ý môn học — dùng tham khảo, "
            "nhưng NỘI DUNG là căn cứ chính; bỏ qua nếu tên tệp vô nghĩa hoặc mâu thuẫn."
        )
    prompt += "\n\n--- NỘI DUNG TRÍCH ---\n" + text

    response = await client.aio.models.generate_content(
        model=model,
        contents=[prompt],
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            response_mime_type="application/json",
            response_schema=schema,
            temperature=0.0,
            thinking_config=types.ThinkingConfig(thinking_budget=THINKING_BUDGET),
        ),
    )
    await ai_usage.record_generation("label", model, getattr(response, "usage_metadata", None))
    if getattr(response, "parsed", None) is not None:
        return response.parsed
    return schema.model_validate_json(response.text)


async def label_note_bytes(client, model: str, raw: bytes, suffix: str,
                           filename: Optional[str] = None) -> Optional[BookLabel]:
    """Đường VISION cho note: đọc trang đầu vở/ảnh (PDF/ảnh) → BookLabel (prompt note)."""
    return await label_bytes(
        client, model, raw, suffix,
        schema=BookLabel,
        system_prompt=NOTE_SYSTEM_PROMPT,
        user_text="Suy ra môn học và nhãn buổi/bài từ trang ghi chép này theo schema.",
        filename=filename,
    )


async def label_note_text(client, model: str, text: str, filename: Optional[str] = None) -> Optional[BookLabel]:
    """Đường TEXT cho note: từ đoạn code/notebook trích sẵn → BookLabel (prompt note)."""
    return await label_text(client, model, text, schema=BookLabel, system_prompt=NOTE_SYSTEM_PROMPT,
                            filename=filename)


async def label_link_text(client, model: str, text: str, filename: Optional[str] = None) -> Optional[LinkLabel]:
    """Đường TEXT cho link: từ manh mối Drive (cây thư mục + README + báo cáo) → LinkLabel (môn + tác giả)."""
    return await label_text(
        client, model, text,
        schema=LinkLabel,
        system_prompt=LINK_SYSTEM_PROMPT,
        user_text="Suy ra môn học và danh sách tác giả từ manh mối Drive dưới đây theo schema.",
        filename=filename,
    )


async def label_link_bytes(client, model: str, raw: bytes, suffix: str,
                           filename: Optional[str] = None) -> Optional[LinkLabel]:
    """Đường VISION cho link: báo cáo PDF bản scan (không bóc được text) → đọc trang đầu → LinkLabel."""
    return await label_bytes(
        client, model, raw, suffix,
        schema=LinkLabel,
        system_prompt=LINK_SYSTEM_PROMPT,
        user_text="Suy ra môn học và danh sách tác giả từ trang đầu báo cáo này theo schema.",
        filename=filename,
    )


# Số dòng / byte / cell tối đa trích từ file code-notebook gửi LLM (đủ header + import, chặn token).
NOTE_TEXT_MAX_LINES = 40
NOTE_TEXT_MAX_BYTES = 8192
NOTE_IPYNB_MAX_CELLS = 4


def _ipynb_clue_text(raw: bytes) -> Optional[str]:
    """Trích markdown + code source của tối đa NOTE_IPYNB_MAX_CELLS cell đầu của .ipynb. None nếu hỏng."""
    import json

    try:
        nb = json.loads(raw.decode("utf-8-sig", errors="strict"))
    except (UnicodeDecodeError, ValueError):
        return None
    cells = nb.get("cells")
    if not isinstance(cells, list):
        return None
    parts: list[str] = []
    for cell in cells[: NOTE_IPYNB_MAX_CELLS]:
        if not isinstance(cell, dict):
            continue
        src = cell.get("source", "")
        if isinstance(src, list):
            src = "".join(s for s in src if isinstance(s, str))
        if isinstance(src, str) and src.strip():
            parts.append(f"[{cell.get('cell_type', 'code')}]\n{src}")
    text = "\n\n".join(parts).strip()
    return text[:NOTE_TEXT_MAX_BYTES] if text else None


def extract_clue_text(raw: bytes, ext: str) -> Optional[str]:
    """Trích đoạn TEXT manh mối từ file code/notebook để gửi LLM. None nếu nhị phân/zip/không đọc được.

    .ipynb → 4 cell đầu; file văn bản khác → 40 dòng đầu, cắt ≤8KB; nhị phân (có NUL / decode lỗi) → None."""
    if ext.lower() == ".ipynb":
        text = _ipynb_clue_text(raw)
        if text:
            return text
        # JSON cắt cụt (slice 64KB) → thử như file text thường bên dưới.

    head = raw[:NOTE_TEXT_MAX_BYTES]
    if b"\x00" in head:
        return None  # có NUL → nhị phân (zip/ảnh/exe…)
    try:
        decoded = head.decode("utf-8-sig", errors="strict")
    except UnicodeDecodeError:
        return None
    lines = decoded.splitlines()[:NOTE_TEXT_MAX_LINES]
    text = "\n".join(lines).strip()
    return text or None


async def pick_course(
    client,
    model: str,
    subjects: list[str],
    topics: list[str],
    candidates: list[dict],
    filenames: Optional[list[str]] = None,
) -> Optional[CourseShortlist]:
    """Xếp hạng tối đa 8 môn trong `candidates` khớp nhất với manh mối (subject guess + tên chương + tên tệp), mỗi môn kèm confidence.

    Gọi Gemini CHỈ văn bản (không kèm ảnh) bằng `client` + `model` của một lượt thang (`LABEL_MODELS`,
    tức có model dự phòng flash từ 2B). Trả None nếu không có ứng viên.
    `candidates`: list[{'code': str, 'name': str}]. Người gọi NÊN validate các mã trả về có ∈ candidates."""
    if not candidates:
        return None

    from google.genai import types

    lines = "\n".join(f"{c.get('code', '')} — {c.get('name', '')}" for c in candidates)
    subj = ", ".join(s for s in subjects if s) or "(không có)"
    chap = "; ".join(t for t in topics if t) or "(không có)"
    files = "; ".join(f for f in (filenames or []) if f) or "(không có)"
    user_text = (
        "DANH SÁCH MÔN ỨNG VIÊN:\n" + lines +
        "\n\nMANH MỐI ĐỌC ĐƯỢC:\n"
        f"- Tên môn phỏng đoán: {subj}\n"
        f"- Tên chương/bài: {chap}\n"
        f"- Tên tệp các phần: {files}\n\n"
        "Xếp hạng tối đa 8 mã môn khớp nhất trong danh sách trên, mỗi môn kèm độ tin cậy (0–1), giảm dần; "
        "mảng rỗng nếu không có môn nào hợp lý."
    )

    response = await client.aio.models.generate_content(
        model=model,
        contents=[user_text],
        config=types.GenerateContentConfig(
            system_instruction=COURSE_PICK_SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=CourseShortlist,
            temperature=0.0,
            thinking_config=types.ThinkingConfig(thinking_budget=THINKING_BUDGET),
        ),
    )
    await ai_usage.record_generation("pick_course", model, getattr(response, "usage_metadata", None))
    if getattr(response, "parsed", None) is not None:
        return response.parsed
    return CourseShortlist.model_validate_json(response.text)


async def label_file(path: Path) -> Optional[ExamLabel]:
    """Đọc file từ đĩa rồi gắn nhãn qua thang của pool (tiện cho script/test). None nếu pool rỗng."""
    if not llm_pool.keys():
        return None
    raw = path.read_bytes()
    return await llm_pool.call_with_pool(LABEL_MODELS, lambda c, m: label_bytes(c, m, raw, path.suffix),
                                         slot="label")


# ---------------------------------------------------------------------------
# Vân tay phát hiện trùng (so trên lớp OCR đã chuẩn hóa)
# ---------------------------------------------------------------------------

def norm_text(value) -> str:
    """Chuẩn hóa để so khớp: bỏ dấu tiếng Việt, đ→d, lowercase, gộp khoảng trắng. None → ''."""
    if value is None:
        return ""
    s = unicodedata.normalize("NFD", str(value))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")  # bỏ dấu kết hợp
    s = s.replace("đ", "d").replace("Đ", "D")
    return " ".join(s.lower().split())


def fingerprint(ocr_values: list) -> Optional[str]:
    """sha256 từ các giá trị OCR (đã chuẩn hóa). None nếu tất cả đều rỗng → không tính trùng."""
    normed = [norm_text(v) for v in ocr_values]
    if not any(normed):
        return None
    return hashlib.sha256("|".join(normed).encode("utf-8")).hexdigest()
