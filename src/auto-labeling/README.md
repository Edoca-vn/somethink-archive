# Auto-labeling (Gemini 2.5 Flash-Lite)

Module **độc lập** để test khả năng tự gắn nhãn metadata cho ảnh đề thi HUS bằng
Gemini 2.5 Flash-Lite. Gửi thẳng ảnh gốc cho mô hình đa phương thức → nhận JSON có cấu trúc.
Chưa tích hợp vào backend.

```
image.jpg ──► Gemini 2.5 Flash-Lite ──► JSON
```

## Cài đặt

```bash
# 1. Cài thư viện (vào venv hiện có của dự án)
pip install -r src/auto-labeling/requirements.txt

# 2. Tạo file .env và điền API key (lấy ở https://aistudio.google.com/apikey)
cp src/auto-labeling/.env.example src/auto-labeling/.env
#   rồi sửa GEMINI_API_KEY=... trong file đó
```

> File `.env` đã được `.gitignore` bỏ qua nên key sẽ không bị commit.

## Chạy thử

```bash
# Ảnh mẫu sẵn có trong repo
python src/auto-labeling/src/labeler.py "Cuối kì khoa Lí (2023-2024).jpg"

# Ảnh bất kỳ + lưu kết quả ra file <tên ảnh>.label.json
python src/auto-labeling/src/labeler.py path/to/de_thi.jpg --save

# Đổi model
python src/auto-labeling/src/labeler.py de_thi.jpg --model gemini-2.5-flash
```

## Kết quả mong đợi (ảnh mẫu)

```json
{
  "subject_name": "Giải tích 1",
  "course_code": "PHY1107",
  "exam_year": 2023,
  "academic_year": "2023-2024",
  "semester": "Học kỳ I",
  "exam_type": "Cuối kỳ",
  "credits": 3,
  "exam_code": "1",
  "duration_min": 90,
  "confidence": 0.95
}
```

## Các trường

| Trường          | Kiểu  | Ý nghĩa                              | Khớp cột `document_ocr` |
|-----------------|-------|--------------------------------------|-------------------------|
| `subject_name`  | str?  | Tên học phần                         | ✅ subject_name         |
| `course_code`   | str?  | Mã học phần                          | ✅ course_code          |
| `exam_year`     | int?  | Năm bắt đầu của năm học              | ✅ exam_year            |
| `academic_year` | str?  | Năm học đầy đủ (`2023-2024`)         | —                       |
| `semester`      | str?  | Học kỳ                               | ✅ semester             |
| `exam_type`     | str?  | Cuối kỳ / Giữa kỳ                    | —                       |
| `credits`       | int?  | Số tín chỉ                           | —                       |
| `exam_code`     | str?  | Đề số                                | —                       |
| `duration_min`  | int?  | Thời gian làm bài (phút)             | —                       |
| `confidence`    | float | Độ tin cậy do mô hình tự đánh giá    | —                       |

Trường không đọc được → `null`. 4 trường đầu trùng schema bảng `document_ocr`, thuận tiện
khi tích hợp vào backend sau này.
