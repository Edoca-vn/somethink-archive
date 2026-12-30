"""
Auto-labeling đề thi bằng Gemini 2.5 Flash-Lite (module độc lập để test).

Pipeline tối giản:
    image.jpg ──► Gemini 2.5 Flash-Lite (đa phương thức) ──► JSON có cấu trúc

Chạy:
    python src/auto-labeling/src/labeler.py "Cuối kì khoa Lí (2023-2024).jpg"
    python src/auto-labeling/src/labeler.py path/to/de_thi.jpg --save

Yêu cầu: biến môi trường GEMINI_API_KEY (lấy ở https://aistudio.google.com/apikey).
Đặt trong file src/auto-labeling/.env hoặc export ra shell.
"""

import argparse
import json
import mimetypes
import os
import sys
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field

# Ép stdout/stderr về UTF-8 để in được tiếng Việt trên console Windows (cp1252)
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

# ---------------------------------------------------------------------------
# Đường dẫn & nạp .env
# ---------------------------------------------------------------------------

MODULE_DIR = Path(__file__).resolve().parent.parent          # src/auto-labeling
REPO_ROOT = Path(__file__).resolve().parents[3]              # gốc repo
DEFAULT_IMAGE = REPO_ROOT / "Cuối kì khoa Lí (2023-2024).jpg"
DEFAULT_MODEL = "gemini-2.5-flash-lite"
MAX_EDGE = 1568  # cạnh dài tối ưu cho Gemini vision → downscale để tiết kiệm token

try:
    from dotenv import load_dotenv

    load_dotenv(MODULE_DIR / ".env")  # ưu tiên .env trong module
    load_dotenv()                     # rồi tới .env ở cwd (nếu có)
except ImportError:
    pass  # không bắt buộc; vẫn đọc được biến môi trường hệ thống


# ---------------------------------------------------------------------------
# Schema kết quả (đồng thời là response_schema cho Gemini)
# ---------------------------------------------------------------------------

class ExamLabel(BaseModel):
    """Nhãn trích xuất từ phần header của đề thi HUS."""

    subject_name: Optional[str] = Field(
        None,
        description="Tên học phần ĐÚNG NHƯ IN trên header đề — CHỈ điền khi đề có in tên môn. LUÔN ghi bằng "
                    "TIẾNG VIỆT: header in tiếng Anh (vd 'Data Structures and Algorithms', 'Operating Systems') "
                    "thì DỊCH sang tên học phần tiếng Việt phổ biến ở ĐHQGHN/HUS (→ 'Cấu trúc dữ liệu và thuật "
                    "toán', 'Hệ điều hành'), KHÔNG chép nguyên tiếng Anh. Đề KHÔNG in tên môn (vd chỉ có mã học "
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
    exam_year: Optional[int] = Field(None, description="Năm bắt đầu của năm học, vd 2023")
    academic_year: Optional[str] = Field(None, description="Năm học đầy đủ, vd '2023-2024'")
    semester: Optional[str] = Field(None, description="Học kỳ, vd 'Học kỳ I'")
    exam_type: Optional[str] = Field(None, description="Loại đề: 'Cuối kỳ' hoặc 'Giữa kỳ'")
    credits: Optional[int] = Field(None, description="Số tín chỉ, vd 3")
    exam_code: Optional[str] = Field(None, description="Đề số (mã đề), vd '1'")
    duration_min: Optional[int] = Field(None, description="Thời gian làm bài (phút), vd 90")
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
- "NĂM HỌC 2023-2024"                    → academic_year='2023-2024', exam_year=2023
- "HỌC KỲ I" / "HỌC KỲ II"               → semester ('Học kỳ I' / 'Học kỳ II')
- "ĐỀ THI KẾT THÚC HỌC PHẦN"             → exam_type='Cuối kỳ'
- "ĐỀ THI GIỮA KỲ"                       → exam_type='Giữa kỳ'
- "Số tín chỉ"                           → credits
- "Đề số"                                → exam_code
- "Thời gian làm bài: 90 phút"           → duration_min=90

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
- Chỉ trả về JSON đúng theo schema, không thêm giải thích.
"""


# ---------------------------------------------------------------------------
# Đọc & tiền xử lý ảnh
# ---------------------------------------------------------------------------

def _load_image_bytes(path: Path) -> tuple[bytes, str]:
    """Đọc ảnh, downscale nếu quá lớn (cần Pillow). Trả về (bytes, mime_type)."""
    try:
        from PIL import Image
        import io

        with Image.open(path) as im:
            im = im.convert("RGB")
            w, h = im.size
            if max(w, h) > MAX_EDGE:
                scale = MAX_EDGE / max(w, h)
                im = im.resize((round(w * scale), round(h * scale)), Image.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=90)
            return buf.getvalue(), "image/jpeg"
    except ImportError:
        # Không có Pillow → gửi nguyên bytes
        mime = mimetypes.guess_type(str(path))[0] or "image/jpeg"
        return path.read_bytes(), mime


# ---------------------------------------------------------------------------
# Gọi Gemini
# ---------------------------------------------------------------------------

def label_image(image_path: Path, model: str = DEFAULT_MODEL) -> ExamLabel:
    """Gửi ảnh đề thi cho Gemini và trả về ExamLabel đã parse."""
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        raise SystemExit(
            "✗ Thiếu GEMINI_API_KEY.\n"
            "  Tạo file src/auto-labeling/.env với nội dung: GEMINI_API_KEY=<key>\n"
            "  (lấy key tại https://aistudio.google.com/apikey)"
        )

    from google import genai
    from google.genai import types

    img_bytes, mime = _load_image_bytes(image_path)

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model,
        contents=[
            types.Part.from_bytes(data=img_bytes, mime_type=mime),
            "Trích xuất metadata từ header của đề thi này theo schema.",
        ],
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=ExamLabel,
            temperature=0.0,
        ),
    )

    # SDK tự parse vào response.parsed; fallback sang text nếu cần
    if getattr(response, "parsed", None) is not None:
        return response.parsed
    return ExamLabel.model_validate_json(response.text)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Auto-label ảnh đề thi HUS bằng Gemini 2.5 Flash-Lite."
    )
    parser.add_argument(
        "image",
        nargs="?",
        default=str(DEFAULT_IMAGE),
        help=f"Đường dẫn ảnh đề thi (mặc định: ảnh mẫu trong repo).",
    )
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"Model Gemini (mặc định {DEFAULT_MODEL}).")
    parser.add_argument(
        "--save",
        action="store_true",
        help="Lưu kết quả JSON ra file cạnh ảnh (<tên ảnh>.label.json).",
    )
    args = parser.parse_args()

    image_path = Path(args.image)
    if not image_path.exists():
        raise SystemExit(f"✗ Không tìm thấy ảnh: {image_path}")

    print(f"→ Ảnh:   {image_path}", file=sys.stderr)
    print(f"→ Model: {args.model}", file=sys.stderr)

    label = label_image(image_path, model=args.model)
    output = json.dumps(label.model_dump(), ensure_ascii=False, indent=2)
    print(output)

    if args.save:
        out_path = image_path.with_suffix(image_path.suffix + ".label.json")
        out_path.write_text(output, encoding="utf-8")
        print(f"→ Đã lưu: {out_path}", file=sys.stderr)


if __name__ == "__main__":
    main()
