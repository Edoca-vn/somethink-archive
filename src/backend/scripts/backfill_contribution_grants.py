"""
BẢN IN "những tài liệu admin cần quay lại quyết thưởng" — CHỈ ĐỌC, không ghi một dòng nào.

🚨 SCRIPT NÀY TỪNG CHI TIỀN THẬT. Trước Đợt 11 nó có chế độ ghi: quét mọi exam đã duyệt chưa có grant
rồi gọi `contribution_reward.try_grant_for_document` hàng loạt. Nhánh đó đã bị GỠ HẲN (09/09/2026) —
giữ lại nó là giữ một đường cấp token không qua admin, đúng thứ Đợt 11 sinh ra để chấm dứt. Từ nay
token chỉ rời kho khi admin bấm duyệt và gõ một con số (app/routes/admin.py::approve_document).

Vẫn còn ích: sau mỗi lần một TÍN HIỆU đầu vào được tính lại sau lưng (dedup, school_check, OCR chạy
lại), tài liệu đã duyệt từ trước có thể đáng được xem lại — mà không có màn hình nào liệt kê chúng.
Bản in này là danh sách đó, kèm mức đề xuất để admin ước lượng khối lượng việc.

Mức đề xuất in ra là mức TỐI ĐA CÓ THỂ: trục "chất lượng tài liệu" chỉ admin nhìn ảnh mới tick được,
trục "chất lượng OCR" chỉ admin duyệt xong nội dung mới tick được (Đợt 17), nên script giả định mức cao
nhất của cả hai — `ro_rang` và `ocr_gan_nhu_khong_sua`. Con số thật sẽ bằng hoặc thấp hơn.

Chạy từ thư mục src/backend/:
    python -m scripts.backfill_contribution_grants
"""

import argparse
import asyncio

import asyncpg

from app import reward_rubric
from app.labeling import hieu_luc_mot
from app.config import DATABASE_URL

# Tài liệu ĐÃ DUYỆT, còn sống, chưa từng có một đồng nào. Không lọc doc_type: từ Đợt 11 tầng cơ chế
# mở cho mọi loại (tầng gợi ý thì vẫn riêng 'exam' — cột `de_xuat` bên dưới để trống với loại khác).
_QUET_SQL = f"""
SELECT d.id, d.file_name, d.doc_type, d.uploaded_by, d.uploaded_at,
       o.school_match,
       -- ĐẦU CỤM (Đợt 12.5) — cùng lý do đã ghi ở app/contribution_reward.py::_GATE_SQL.
       (CASE WHEN d.duplicate_group_id = d.id THEN NULL ELSE d.duplicate_group_id END)
         AS duplicate_of_document_id,
       dup.uploaded_at                                        AS goc_uploaded_at,
       {hieu_luc_mot('academic_year')} AS academic_year_val,
       {hieu_luc_mot('semester')}      AS semester,
       {hieu_luc_mot('exam_type')}     AS exam_type
  FROM documents d
  LEFT JOIN document_ocr o      ON o.document_id = d.id
  LEFT JOIN documents dup       ON dup.id = d.duplicate_group_id AND dup.id <> d.id
 WHERE d.approval_status = 'approved'
   AND d.deleted_at IS NULL
   AND coalesce((SELECT sum(cg.granted_tokens) FROM contribution_reward_grants cg
                  WHERE cg.document_id = d.id AND cg.revoked_at IS NULL), 0) = 0
 ORDER BY d.uploaded_at ASC
"""


def _de_xuat(row) -> tuple[list[str], int | None]:
    """(tag máy tick sẵn, mức đề xuất tối đa) — dùng ĐÚNG hai hàm mà panel duyệt và đường cấp thật
    dùng, để bản in không thể trôi lệch khỏi con số admin sẽ nhìn thấy.

    Đề thi luôn ra một con số: trục độ mới luôn có đáp án, hai trục admin tick đã được giả định, và
    trục metadata không bao giờ thiếu. Chỉ loại chưa có tầng gợi ý mới ra None."""
    if row["doc_type"] != "exam":
        return [], None

    tags = reward_rubric.tags_tu_tin_hieu(
        dau_cum_id=row["duplicate_of_document_id"],
        dau_cum_uploaded_at=row["goc_uploaded_at"],
        uploaded_at=row["uploaded_at"],
        academic_year_val=row["academic_year_val"],
        semester=row["semester"],
        exam_type=row["exam_type"],
    )
    # Giả định hai trục admin tick ở mức cao nhất — xem docstring đầu file.
    diem, _ = reward_rubric.tinh_diem(tags | {"ro_rang", "ocr_gan_nhu_khong_sua"})
    return sorted(tags), reward_rubric.quy_ra_token(diem)


async def _in_bao_cao(conn: asyncpg.Connection) -> None:
    rows = await conn.fetch(_QUET_SQL)
    tong = 0
    co_de_xuat = 0
    print(f"{len(rows)} tài liệu đã duyệt mà chưa có đồng thưởng nào còn hiệu lực.\n")
    for row in rows:
        tags, de_xuat = _de_xuat(row)
        if de_xuat is None:
            print(f"  [{row['doc_type']:6s}]        —  {'chưa có mức đề xuất':28s} {row['file_name']!r} ({row['id']})")
            continue
        co_de_xuat += 1
        tong += de_xuat
        print(f"  [{row['doc_type']:6s}] {de_xuat:>7,}  {','.join(tags):28s} {row['file_name']!r} ({row['id']})")

    print(f"\n{co_de_xuat} tài liệu có mức đề xuất, tổng tối đa {tong:,} token.")
    print("KHÔNG ghi gì — script này chỉ đọc. Muốn cấp thì vào tab Phê duyệt và quyết từng tài liệu.")


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    # Giữ cờ cũ để lệnh trong runbook/tài liệu cũ không gãy — nay nó không đổi gì, mọi lần chạy đều
    # chỉ đọc.
    parser.add_argument("--report-only", action="store_true",
                        help="Không còn tác dụng: script luôn ở chế độ chỉ đọc từ Đợt 11.")
    parser.parse_args()

    conn = await asyncpg.connect(DATABASE_URL)
    try:
        await _in_bao_cao(conn)
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
