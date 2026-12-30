import json

from fastapi import APIRouter

from .. import academic_year
from ..db import get_pool
from ..labeling import EXAM_TYPES

router = APIRouter()


@router.get("/exam-options")
async def exam_options():
    """Giá trị hợp lệ cho 3 trường metadata quyết định mức thưởng đề thi (năm học / kỳ / loại đề).

    BACKEND LÀ NGUỒN SỰ THẬT, frontend KHÔNG tự tính cửa sổ năm học. Nếu để hai bên cùng tính, quanh mốc
    chuyển năm học (26/08) lệch múi giờ sẽ khiến người dùng chọn được một năm mà backend từ chối, rồi âm
    thầm tụt mức thưởng mà không hiểu vì sao — đúng loại lỗi không ai debug được từ phía người dùng.

    `semesters_by_year` là bảng tra kỳ theo năm học (dropdown lồng nhau): năm học đã qua thì đủ 3 kỳ,
    năm học hiện tại chỉ liệt kê kỳ ĐÃ DIỄN RA — không nộp được đề của kỳ chưa xảy ra.

    Không đụng DB nên không cần pool; cũng không cần đăng nhập (chỉ là danh mục tra cứu, giống
    /faculties). Cửa sổ năm học chỉ đổi mỗi năm một lần nên client cache thoải mái."""
    hom_nay = academic_year.hom_nay_vn()
    nam_hocs = academic_year.cac_nam_hoc_hop_le(hom_nay)
    return {
        "academic_years": nam_hocs,
        "semesters_by_year": {
            nam: academic_year.cac_ky_da_dien_ra(nam, hom_nay) for nam in nam_hocs
        },
        # ĐỦ ba kỳ, KHÔNG cắt theo kỳ đã diễn ra. Form nộp bài dùng `semesters_by_year` (không cho
        # khai kỳ chưa xảy ra); form SỬA của admin cần cả ba, vì nó khai lại sự thật của đề cũ —
        # "kỳ chưa diễn ra" ở đó là một nhãn CHẤM ĐIỂM, không phải một giá trị bị cấm.
        "semesters": academic_year.SEMESTERS,
        "exam_types": EXAM_TYPES,
    }


@router.get("/faculties")
async def list_faculties():
    pool = get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT f.id, f.name, f.short_name, f.icon, f.section,
                   COUNT(c.id)::int AS count
            FROM faculties f
            -- Môn hiện ở mọi khoa có học nó (khoa phụ trách ∪ khoa của các ngành học nó). Môn chung
            -- chỉ đếm ở 'chung': frontend tự cộng số môn chung vào từng khoa, đếm ở đây là thành 2 lần.
            LEFT JOIN course_faculties cf ON cf.faculty_id = f.id
            LEFT JOIN courses c ON c.id = cf.course_id AND (f.id = 'chung' OR c.faculty_id <> 'chung')
            -- Khoa ẩn (section 'an', migration 089) không hiện ở đâu ngoài Bảng tin/trang chi tiết.
            WHERE f.section <> 'an'
            GROUP BY f.id
            ORDER BY f.sort_order
            """
        )
    return [dict(r) for r in rows]


@router.get("/majors")
async def list_majors():
    """Ngành học cho ô Ngành ở thẻ thông tin học tập (PUT /auth/me/study-profile). Bỏ ngành giả 'chung'
    (khối kiến thức chung, không ai học ngành đó) và ngành của khoa không phải khoa thật."""
    pool = get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT m.id, m.name, m.faculty_id
            FROM majors m
            JOIN faculties f ON f.id = m.faculty_id
            WHERE m.id <> 'chung' AND f.section = 'khoa'
            ORDER BY f.sort_order, m.sort_order, m.name
            """
        )
    return [dict(r) for r in rows]


@router.get("/courses")
async def list_courses():
    pool = get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT
              c.id, c.name, c.code, c.credits, c.faculty_id, c.description, c.sync_group,
              -- Mọi khoa có học môn (luôn chứa faculty_id = khoa phụ trách); tab khoa lọc theo cột này.
              ARRAY(SELECT cf.faculty_id FROM course_faculties cf
                     WHERE cf.course_id = c.id ORDER BY cf.faculty_id) AS faculty_ids,
              COALESCE(
                (SELECT array_agg(t.tag ORDER BY t.tag)
                 FROM course_tags t WHERE t.course_id = c.id),
                ARRAY[]::text[]
              ) AS tags,
              -- Đếm theo "kho dùng chung", DEDUP trùng khít theo content_hash để khớp danh sách hiển thị:
              -- mỗi nhóm trùng (COALESCE(content_hash, d.id)) chỉ tính 1 — đúng như list_documents.
              -- docs = tổng mọi kho khoa; thẻ môn đọc docs_by_faculty.
              (SELECT COUNT(DISTINCT COALESCE(d.content_hash, d.id::text))::int
                 FROM documents d
                 JOIN courses cc ON cc.id = d.course_id
                WHERE COALESCE(cc.sync_group, cc.id) = COALESCE(c.sync_group, c.id)
                  AND d.deleted_at IS NULL) AS docs,
              -- Số tài liệu của từng kho khoa (migration 079), cùng cách đếm với docs. Khoá = các khoa có
              -- học môn: kho đang xem luôn là một trong số đó (document_faculty), kho thiếu khoá = 0.
              (SELECT COALESCE(jsonb_object_agg(x.faculty_id, x.n), '{}'::jsonb)
                 FROM (SELECT d.faculty_id, COUNT(DISTINCT COALESCE(d.content_hash, d.id::text))::int AS n
                         FROM documents d
                         JOIN courses cc ON cc.id = d.course_id
                        WHERE COALESCE(cc.sync_group, cc.id) = COALESCE(c.sync_group, c.id)
                          AND d.deleted_at IS NULL
                          AND d.faculty_id IN (SELECT cf.faculty_id FROM course_faculties cf
                                                WHERE cf.course_id = c.id)
                        GROUP BY d.faculty_id) x) AS docs_by_faculty
            FROM courses c
            -- Môn thuộc khoa ẩn (migration 089) không có kho: form đăng, gợi ý môn, tab khoa đều đọc
            -- danh sách này nên ẩn ở đây là đủ. Đề trong môn đó vẫn hiện trên Bảng tin.
            JOIN faculties f ON f.id = c.faculty_id
            WHERE f.section <> 'an'
            ORDER BY c.name
            """
        )
    # asyncpg trả JSONB dạng chuỗi.
    return [{**dict(r), "docs_by_faculty": json.loads(r["docs_by_faculty"])} for r in rows]
