"""
Bulk-import ảnh đề thi từ cây thư mục vào bảng documents.

Chạy từ thư mục src/backend/:
    python -m scripts.import_documents

Cấu trúc thư mục được hỗ trợ:
    data/uploads/<faculty>/<exam_folder>/<subject_folder>/<file.jpg>

Script sẽ:
  - Map tên thư mục môn học → course_id
  - Bỏ qua file đã có trong DB (theo image_path)
  - In thống kê sau khi chạy xong
"""

import asyncio
from pathlib import Path

import asyncpg

from app.config import DATABASE_URL, UPLOADS_DIR

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}

# Tên thư mục môn học → course_id trong DB
FOLDER_TO_COURSE: dict[str, str] = {
    "Cấu trúc dữ liệu & Thuật toán":  "ctdl",
    "Giải tích 1":                     "gt1",
    "Giải tích 2":                     "gt2",
    "Giải tích 3":                     "gt3",
    "Giải tích hàm ứng dụng":          "giaitich-pt",
    "Giải tích số":                    "giai-tich-so",
    "Mật mã và an toàn dữ liệu":       "mat-ma",
    "Nhập môn phân tích dữ liệu":      "nm-ptdl",
    "Phân tích hồi quy và ứng dụng":   "pt-hoiquy",
    "Phương trình vi phân":            "ptvp",
    "Thống kê ứng dụng":               "tk-ud",
    "Tối ưu hóa":                      "toi-uu",
    "Xác suất thống kê":               "xstk",
    "Điều khiển tối ưu":               "dk-toiuu",
    "Đại số tuyến tính":               "dstt",
}


async def main() -> None:
    conn = await asyncpg.connect(DATABASE_URL)

    # Lấy danh sách image_path đã có để skip duplicate
    existing: set[str] = {
        row["image_path"] for row in await conn.fetch("SELECT image_path FROM documents")
    }

    inserted = 0
    skipped_dup = 0
    skipped_unknown = 0
    unknown_folders: set[str] = set()

    for file in sorted(UPLOADS_DIR.rglob("*")):
        if not file.is_file():
            continue
        if file.suffix.lower() not in IMAGE_EXTS:
            continue

        rel = file.relative_to(UPLOADS_DIR)
        parts = rel.parts

        # Cần ít nhất 4 phần: faculty / exam_folder / subject / file
        if len(parts) < 4:
            continue

        # parts[2] là thư mục môn học
        subject_folder = parts[2]
        course_id = FOLDER_TO_COURSE.get(subject_folder)

        if course_id is None:
            unknown_folders.add(subject_folder)
            skipped_unknown += 1
            continue

        # Dùng forward slash để nhất quán trên mọi OS
        image_path = "/".join(parts)

        if image_path in existing:
            skipped_dup += 1
            continue

        await conn.execute(
            """
            INSERT INTO documents (course_id, image_path, file_name, uploaded_by)
            VALUES ($1, $2, $3, NULL)
            """,
            course_id,
            image_path,
            file.stem,  # tên file không có extension
        )
        existing.add(image_path)
        inserted += 1

    await conn.close()

    print(f"Inserted : {inserted}")
    print(f"Skipped  : {skipped_dup} duplicates, {skipped_unknown} unknown folders")
    if unknown_folders:
        print(f"Unknown  : {sorted(unknown_folders)}")


if __name__ == "__main__":
    asyncio.run(main())
