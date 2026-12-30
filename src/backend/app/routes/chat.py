"""
Truy hồi RAG — "Finder" 2 kênh: hiểu câu hỏi (luật cứng) → lọc metadata + tìm vector.

GĐ1a chạy THUẦN vector và đo được đúng điểm hỏng: nội dung/LaTeX rất tốt, nhưng câu hỏi METADATA
thì sai ("đề giữa kỳ Giải tích 1" trả về đề Cuối kỳ). Nguyên nhân thật KHÔNG phải embedding — đo
07/2026: thư viện có 115 đề sống nhưng mới 40 đề được chunk (35%), riêng 6 đề Giữa kỳ Giải tích 1
đều CHƯA chunk ⇒ vector không thể trả đúng dù embedding hoàn hảo.

GĐ1b vì thế tách làm 2 kênh, do `app/query_parse.py` điều phối:
  · KÊNH M (metadata) — SQL thuần trên `documents`+`document_ocr`, quét TOÀN BỘ thư viện, thấy cả
    tài liệu chưa chunk. Chỉ chạy khi tách được bộ lọc MÔN (không có môn thì "danh sách 27 đề Cuối
    kỳ" không xếp hạng được và không trả lời câu gì cả).
  · KÊNH V (vector) — như 1a, thêm WHERE lọc. Chỉ chạy khi câu hỏi còn phần dư ngữ nghĩa.
Câu hỏi THUẦN metadata do đó KHÔNG gọi Gemini (`used_vector=false`) — tức thì và 0 đồng.

⚠ SỐ ĐO TRÊN ĐÃ CŨ, đọc kỹ trước khi suy luận từ nó. Đo lại 08/08/2026: **99/119 tài liệu đã chunk
(83%)**, 455 chunk, trung bình 4,6 chunk/tài liệu. Hệ quả quan trọng nhất: `match='metadata'` KHÔNG
còn đồng nghĩa với "tài liệu chưa chunk" — nó chỉ có nghĩa "khớp kênh M nhưng trượt kết quả kênh V",
và phần lớn nhóm đó CÓ nội dung nằm sẵn trong DB. Xem `_CHUNKS_SQL` / `_META_SCORE_SQL`.

GĐ2 (30/07/2026) thêm `POST /api/chat` — sinh câu trả lời có trích dẫn, stream NDJSON. Nó dùng LẠI
`retrieve()` bên dưới chứ không có đường truy hồi riêng: một bản chép thứ hai của vòng nới lỏng sẽ
trôi khỏi bản thật, và khi đó `evals/` đang đo một hệ thống không tồn tại.

NHÓM E (06/08/2026) mở `POST /api/chat` cho MỌI người dùng đã đăng nhập. Quyền vì thế KHÔNG còn đồng
nhất trong router này — đọc kỹ trước khi thêm endpoint mới:
  · `POST   /chat`               — `get_current_user`. Cửa dành cho sinh viên.
  · `POST   /chat/feedback`      — `get_current_user`. Đi kèm cửa trên.
  · `GET    /chat/conversations` — `get_current_user`. Hội thoại CỦA CHÍNH MÌNH (nhóm F1).
  · `GET    /chat/conversations/{id}` — `get_current_user`. Của người khác ⇒ 404, không phải 403.
  · `DELETE /chat/conversations/{id}` — `get_current_user`. Xoá MỀM, xem `app/conversations.py`.
  · `POST   /chat/search`        — `require_admin`, CỐ Ý GIỮ. Đây là trang nghiệm thu: nó phơi điểm
    cosine, chip parser và toàn bộ nguồn CHƯA qua cổng liên quan. Ngoài ra `evals/run.py` gọi thẳng
    hàm này.
  · `GET    /chat/budget`        — `require_admin`. Số liệu vận hành (token thô, TOÀN HỆ).
  · `GET    /chat/budget/me`     — `get_current_user`. Hạn mức còn lại của CHÍNH mình, chỉ % chứ
    không có token thô — cố ý không nới quyền cửa trên để lấy nó.
Mở cửa đồng nghĩa với việc chi phí thôi bị chặn bởi một người đáng tin, nên đường sinh có thêm TRẦN
CHI TIÊU theo ngày đọc từ `chat_answers` — xem `app/budget.py` và `chat_answer()` bên dưới.

NHÓM F1 (06/08/2026) gắn mỗi lượt vào một HỘI THOẠI sống vĩnh viễn (`app/conversations.py`, migration
043). 🚨 Đường xoá hội thoại KHÔNG được đụng tới `chat_answers`: sổ cái đó chính là trần chi tiêu, nên
xoá dòng là hoàn lại trần. Endpoint sinh vẫn STATELESS y như GĐ2 — lịch sử vào lời nhắc vẫn do client
gửi kèm, `conversation_id` chỉ là cái nhãn để gom dòng.

CHƯA làm: hybrid full-text (GĐ1c — đo 30/07/2026 cho thấy chưa có việc để làm), giao diện hội thoại
(nhóm F2).
"""
import asyncio
import contextlib
import dataclasses
import json
import logging
import time
import uuid
from datetime import datetime
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from .. import attachment_context, budget, conversations
from ..answering import (
    BIEN_LIEN_QUAN,
    SAN_LIEN_QUAN,
    ban_do_so,
    build_attachment_block,
    dung_khoi_nguon,
    gan_cite_index,
    stream_answer,
    tach_citation,
)
from ..auth import get_current_user, require_admin
from ..db import get_pool
from ..embedding import EMBED_DIM, embed_query, vec_literal
from ..labeling import DUAL_FIELDS, hieu_luc_mot, hieu_luc_sql
from ..query_parse import ParsedQuery, load_catalog, norm_q, parse_query, uu_tien_khoa
from ..query_rewrite import hieu_cau_hoi_tiep
from ..ratelimit import enforce

logger = logging.getLogger("app.chat")

# Số lượt `/api/chat` đang stream trong process này (backend chạy MỘT uvicorn worker nên đây là số của cả
# hệ). Chỉ để ĐO, không chặn gì: in ra ở dòng log `chat.turn`, và là tín hiệu để biết khi nào phải làm
# cổng chat giới hạn số lượt chạy cùng lúc (ngưỡng: thường xuyên ≥ 5).
_active_turns = 0

# 🚨 KHÔNG có `dependencies=[Depends(require_admin)]` ở router nữa (bỏ 06/08/2026, nhóm E). Quyền giờ
# khai ở TỪNG endpoint — xem bảng trong docstring đầu file. Thêm endpoint mới mà quên khai quyền thì
# nó thành CÔNG KHAI, không phải admin-only như trước.
router = APIRouter(prefix="/chat")

# /chat/search chứ không phải /chat trần: để dành POST /api/chat cho endpoint SINH câu trả lời (GĐ2).

CORPUS_DOC_TYPES = ["exam"]  # loại duy nhất đang có chunk; thêm 'book'/'slides' ở GĐ sau, SQL không đổi
CANDIDATE_CHUNKS = 60        # số chunk lấy theo vector TRƯỚC khi gộp về tài liệu (núm recall nội bộ)
DEFAULT_DOCS = 8
MAX_DOCS = 20
# Số THẺ NGUỒN, KHÔNG phải núm dung lượng prompt (đổi 6 → 10 ngày 08/08/2026, nhóm G). Dung lượng giờ
# do `answering.MAX_CONTEXT_CHARS` đóng: mỗi nguồn mang cả tài liệu nên đếm tài liệu không còn đoán
# được kích thước. Đo 30/07/2026 hit@3 = 1.000 ⇒ nguồn thứ 7-10 gần như không bao giờ là nguồn ĐÚNG;
# chúng có mặt để câu kiểu "tổng hợp các câu về X trong đề môn Y" bao phủ đủ, và ngân sách ký tự mới
# là thứ quyết định nguồn nào thật sự vào prompt.
CHAT_DOCS = 10
MAX_QUERY_CHARS = 1000       # gemini-embedding-001 nhận ~2048 token; chặn ở đây để "câu hỏi" vẫn là câu hỏi
# Chốt chặn cho MỘT chunk, không phải cho cả nguồn (ngân sách nguồn ở answering.MAX_CONTEXT_CHARS).
# 2000 → 6000 ngày 08/08/2026: đo được 5 chunk vượt 2000 (dài nhất 5160) và chúng đang bị cắt LẶNG LẼ.
# Cắt ngang một câu hỏi thi giữa công thức còn tệ hơn bỏ hẳn chunk đó — đằng nào ngân sách cũng chặn.
MAX_SNIPPET = 6000

# Thứ tự NỚI LỎNG khi không có kết quả: bỏ dần từ bộ lọc yếu nhất.
# `course` CỐ Ý không có mặt — đó là tín hiệu chắc chắn nhất; bỏ nó ra là trả về một đống vô nghĩa,
# thà nói thẳng "kho chưa có tài liệu môn X" còn hơn.
RELAX_ORDER = ["exam_code", "semester", "academic_year", "exam_type"]

# Metadata hiển thị đọc TƯƠI từ document_ocr (lớp admin che user che ocr), KHÔNG lấy từ
# document_chunks.metadata — cái đó là ảnh chụp lúc chunk, admin sửa nhãn sau là lệch.
# Dùng labeling.hieu_luc_sql thay vì _DUAL_SELECT của routes/documents.py (tên private, và
# import nó kéo cả PIL/drive vào router này chỉ để lấy 2 chuỗi).
_DUAL_SELECT = hieu_luc_sql("o")
_DUAL_NAMES = ", ".join(DUAL_FIELDS)
_OCR_KEYS = DUAL_FIELDS + ["course_code", "credits", "confidence"]

# ── Chuẩn hoá phía DB — BẮT BUỘC, metadata trong document_ocr đang bẩn ────────────────────────────
# Giá trị thật đo được 07/2026: 'Cuối Kỳ' (K hoa) lẫn 'Cuối kỳ' · '2023 - 2024' (có khoảng trắng)
# lẫn '2023-2024' · học kỳ có 9 biến thể ('Học kỳ 1', 'HK II', 'Học Kỳ II', 'Học kỳ Hè'…) và một
# dòng RÁC 'Cuối kỳ' nằm nhầm trong cột semester. So chuỗi thô sẽ ÂM THẦM rụng tài liệu.
# Định nghĩa MỘT chỗ, dùng chung cả 2 kênh, để chúng không thể lệch nhau.
# (Đã kiểm: lower() trong DB này gấp đúng cả chữ hoa có dấu — 'Cuối Kỳ' và 'Cuối kỳ' gộp về 1 nhóm.)
_N_EXAM_TYPE = f"lower(btrim({hieu_luc_mot('exam_type')}))"
_N_YEAR = (f"replace(replace({hieu_luc_mot('academic_year')}, ' ', ''), "
           "'–', '-')")
_N_EXAM_CODE = f"btrim({hieu_luc_mot('exam_code')})"
# Thứ tự hè → II → I là BẮT BUỘC (không thì 'Học kỳ II' bị đọc thành 'I').
# Giá trị rác không khớp nhánh nào → NULL → tự loại khỏi bộ lọc, đúng ý.
_N_SEMESTER = f"""CASE
    WHEN {hieu_luc_mot('semester')} ~* '(hè|he)\\s*$'  THEN 'HE'
    WHEN {hieu_luc_mot('semester')} ~* '(II|2)\\s*$'   THEN 'II'
    WHEN {hieu_luc_mot('semester')} ~* '(I|1)\\s*$'    THEN 'I'
  END"""


def _filter_sql(p_course: int, p_type: int, p_year: int, p_sem: int, p_code: int) -> str:
    """Mệnh đề lọc dùng chung 2 kênh. Mỗi tham số NULL = không lọc trường đó.
    NULL trong DB thì KHÔNG khớp (đúng ngữ nghĩa "không rõ" ≠ "khớp") — tỉ lệ NULL trên 40 đề đã
    chunk: loại đề 39/40, năm 35/40, học kỳ 29/40, mã đề 24/40 ⇒ thang nới lỏng là thứ cứu lại."""
    return f"""
    AND (${p_course}::text[] IS NULL OR {{course_expr}} = ANY(${p_course}))
    AND (${p_type}::text   IS NULL OR {_N_EXAM_TYPE} = ${p_type})
    AND (${p_year}::text   IS NULL OR {_N_YEAR}      LIKE ${p_year})
    AND (${p_sem}::text    IS NULL OR {_N_SEMESTER}  = ${p_sem})
    AND (${p_code}::text   IS NULL OR {_N_EXAM_CODE} = ${p_code})"""


# ── Kênh V: vector (chỉ 40 đề đã chunk, kèm đoạn trích + điểm) ────────────────────────────────────
_VEC_SQL = f"""
WITH cand AS (
  -- Top-N chunk theo cosine. Lọc soft-delete + metadata NGAY TRONG CTE để tài liệu không hợp lệ
  -- không chiếm suất ứng viên (lọc ở ngoài thì N chunk đầu có thể bị loại sạch → trả thiếu).
  -- Đo 07/2026 (174 chunk): planner chọn Seq Scan ~5ms, HNSW KHÔNG được dùng ⇒ kết quả là EXACT.
  -- JOIN document_ocr ở đây càng làm HNSW khó dùng; khi corpus > ~10k chunk thì phải đảo lại:
  -- over-fetch bằng HNSW trước rồi mới lọc metadata ở lớp ngoài.
  SELECT ch.document_id, ch.chunk_index,
         ch.content  AS chunk_content,
         ch.metadata AS chunk_metadata,
         ch.course_id AS course_key,      -- khoá gộp; chỉ để xếp nguồn theo khoa người hỏi (môn sinh đôi)
         ch.embedding <=> $1::vector AS dist
  FROM document_chunks ch
  JOIN documents d0        ON d0.id = ch.document_id AND d0.deleted_at IS NULL
  LEFT JOIN document_ocr o ON o.document_id = d0.id
  WHERE ch.embedding IS NOT NULL
    AND ch.doc_type = ANY($2::text[])
    {_filter_sql(5, 6, 7, 8, 9).format(course_expr='ch.course_id')}
  ORDER BY ch.embedding <=> $1::vector   -- phải là biểu thức THÔ thì pgvector mới nhận index
  LIMIT $3
),
best AS (
  -- Gộp về TÀI LIỆU: mỗi doc giữ đúng chunk khớp nhất.
  SELECT DISTINCT ON (document_id)
         document_id, chunk_index, chunk_content, chunk_metadata, course_key, dist
  FROM cand
  ORDER BY document_id, dist ASC, chunk_index ASC
),
ranked AS (
  SELECT
    d.id, d.doc_type, d.file_name, d.description, d.image_path, d.url, d.uploaded_at,
    c.name AS course_name,
    c.code AS course_code_catalog,   -- ≠ o.course_code (mã do OCR đọc được) — đừng gộp 2 cái
    {_DUAL_SELECT},
    o.course_code, o.credits, o.confidence,
    b.dist, b.chunk_index, b.chunk_content, b.chunk_metadata, b.course_key,
    -- Khử trùng cứng: 2 file trùng khít từng byte = 1 nguồn. Khác list_documents (khoanh theo
    -- doc_type+group_id): trong FINDER, trùng byte là cùng nguồn dù nằm bộ nào, hiện cả 2 là nhiễu.
    ROW_NUMBER() OVER (
      PARTITION BY COALESCE(d.content_hash, d.id::text)
      ORDER BY b.dist ASC, d.uploaded_at ASC, d.id ASC
    ) AS _rn
  FROM best b
  JOIN documents d         ON d.id = b.document_id
  LEFT JOIN courses c      ON c.id = d.course_id   -- LEFT: course_id lạ thì mất TÊN, không mất kết quả
  LEFT JOIN document_ocr o ON o.document_id = d.id
)
SELECT id, doc_type, file_name, description, image_path, url, uploaded_at,
       course_name, course_code_catalog,
       {_DUAL_NAMES}, course_code, credits, confidence,
       dist, chunk_index, chunk_content, chunk_metadata, course_key
FROM ranked
WHERE _rn = 1
ORDER BY dist ASC
LIMIT $4
"""

# ── Kênh M: metadata (TOÀN BỘ thư viện, kể cả tài liệu chưa chunk) ────────────────────────────────
# ⚠ BẪY (docs/RAG.md §10.12): KHÔNG join courses.id = document_chunks.course_id — cột đó là KHOÁ GỘP
# COALESCE(sync_group, id) ('g-xstk'…) và `courses` có 0 dòng id LIKE 'g-%' ⇒ join thẳng trả 0 dòng
# cho TOÀN BỘ corpus, im lặng không lỗi. Ở kênh này đi từ documents → courses rồi mới dựng lại khoá
# gộp bằng COALESCE(c.sync_group, c.id) để so với khoá parser tách ra.
_META_SQL = f"""
WITH ranked AS (
  SELECT
    d.id, d.doc_type, d.file_name, d.description, d.image_path, d.url, d.uploaded_at,
    c.name AS course_name,
    c.code AS course_code_catalog,
    {_DUAL_SELECT},
    o.course_code, o.credits, o.confidence,
    COALESCE(c.sync_group, c.id) AS course_key,   -- chỉ để xếp nguồn theo khoa người hỏi (môn sinh đôi)
    {_N_YEAR} AS _year_sort,
    ROW_NUMBER() OVER (
      PARTITION BY COALESCE(d.content_hash, d.id::text)
      ORDER BY d.uploaded_at ASC, d.id ASC
    ) AS _rn
  FROM documents d
  JOIN courses c           ON c.id = d.course_id
  LEFT JOIN document_ocr o ON o.document_id = d.id
  WHERE d.deleted_at IS NULL
    AND d.doc_type = ANY($1::text[])
    {_filter_sql(3, 4, 5, 6, 7).format(course_expr='COALESCE(c.sync_group, c.id)')}
)
SELECT id, doc_type, file_name, description, image_path, url, uploaded_at,
       course_name, course_code_catalog,
       {_DUAL_NAMES}, course_code, credits, confidence, course_key
FROM ranked
WHERE _rn = 1
ORDER BY _year_sort DESC NULLS LAST, uploaded_at DESC
LIMIT $2
"""


# ── Nội dung tài liệu (nhóm G, 08/08/2026) ────────────────────────────────────────────────────────
# 🚨 ĐƯỜNG RIÊNG, CỐ Ý TÁCH KHỎI `_VEC_SQL`. `DISTINCT ON (document_id)` trong `_VEC_SQL` KHÔNG phải
# để chọn nội dung — nó là thứ CHẤM ĐIỂM và XẾP HẠNG tài liệu (mỗi doc lấy chunk khớp nhất làm điểm
# đại diện). Ai định gỡ nó "cho gọn" sẽ làm xê dịch MRR mà `evals/run.py` đang khoá. Nội dung đi
# bằng câu dưới đây, sau khi thứ hạng đã chốt xong ⇒ thứ hạng đứng yên tuyệt đối.
# Không lọc `deleted_at`: tập id truyền vào đã qua bộ lọc tài liệu của cả hai kênh.
_CHUNKS_SQL = """
SELECT document_id, chunk_index, content, metadata
FROM document_chunks
WHERE document_id = ANY($1::uuid[])
ORDER BY document_id, chunk_index
"""

# Điểm cho nguồn CHỈ khớp metadata. Trước 08/08/2026 nhóm này mang `score = null`, mà cổng liên quan
# (`answering.gan_cite_index`) chặn theo `score` ⇒ chúng đi VÒNG QUA cổng. Chừng nào chúng còn không
# có nội dung thì vô hại; từ khi có `_CHUNKS_SQL` thì đó là một lỗ hổng thật, nên phải chấm điểm.
#
# 🚨 Điểm này để MỞ CỔNG, KHÔNG để xếp hạng. Trộn vào `sources.sort()` là đổi thứ tự trả về ⇒ đổi MRR
# ⇒ mất luôn `evals/run.py` làm phép thử hồi quy. Thứ tự giữ nguyên: vector trước, metadata sau.
_META_SCORE_SQL = """
SELECT DISTINCT ON (ch.document_id)
       ch.document_id, ch.embedding <=> $1::vector AS dist
FROM document_chunks ch
WHERE ch.document_id = ANY($2::uuid[]) AND ch.embedding IS NOT NULL
ORDER BY ch.document_id, ch.embedding <=> $1::vector ASC, ch.chunk_index ASC
"""


class SearchBody(BaseModel):
    query: str
    limit: Optional[int] = None


def _source(r, match: str, co_diem: bool) -> dict:
    """Dòng kết quả. `co_diem=False` (nguồn metadata-only) → `score = None` ở bước này; nếu tài liệu
    có chunk thì `_cham_diem_metadata()` điền vào sau.

    `chunks` luôn khởi tạo RỖNG và được `_gan_chunks()` điền — kể cả nguồn vector, vì chunk khớp mà
    `_VEC_SQL` trả về chỉ là chunk ĐẠI DIỆN để chấm điểm, không phải toàn bộ nội dung tài liệu."""
    ocr = None
    if any(r[k] is not None for k in _OCR_KEYS):
        ocr = {k: r[k] for k in _OCR_KEYS}
    src = {
        "id":          str(r["id"]),
        "doc_type":    r["doc_type"],
        "file_name":   r["file_name"],
        "description": r["description"],
        # quote() BẮT BUỘC: đường dẫn thật có dấu tiếng Việt + khoảng trắng, thiếu là 404.
        "image_url":   ("/files/" + quote(r["image_path"], safe="/")) if r["image_path"] else None,
        "url":         r["url"],
        "uploaded_at": r["uploaded_at"].isoformat(),
        "course":      {"name": r["course_name"], "code": r["course_code_catalog"]},
        "ocr":         ocr,
        "match":       match,
        "score":       None,
        "chunks":      [],
    }
    if co_diem:
        # Vector đã L2-normalize ⇒ dist ∈ [0,2]; đổi sang cosine SIMILARITY để "cao là tốt".
        src["score"] = round(1.0 - float(r["dist"]), 4)
    return src


def _mot_chunk(r, khop: bool) -> dict:
    """Một dòng `document_chunks` → mẩu nội dung cho client và cho prompt."""
    # asyncpg trả JSONB dạng str → parse về object.
    raw = r["metadata"]
    cmeta = json.loads(raw) if isinstance(raw, str) else (raw or {})
    return {
        # bai_label/section mô tả chính chunk → lấy từ snapshot lúc chunk là đúng nguồn nhất.
        "bai_label":   cmeta.get("bai_label"),
        "section":     cmeta.get("section"),
        "chunk_index": r["chunk_index"],
        "content":     (r["content"] or "")[:MAX_SNIPPET],
        # true = đúng đoạn mà kênh vector đã khớp. Giao diện mở sẵn đoạn này thay vì đoạn đầu tài
        # liệu; không có thì thẻ nguồn hiện câu 1 của đề trong khi sinh viên hỏi về câu 4.
        "khop":        khop,
    }


async def _gan_chunks(conn, sources: list[dict], khop_index: dict[str, int]) -> None:
    """Gắn TOÀN BỘ chunk của mỗi tài liệu vào nguồn của nó, theo `chunk_index` (thứ tự đọc của đề).

    🚨 Thứ tự đọc chứ không phải thứ tự điểm: đảo đi là đưa cho model một đề thi bị xáo câu.

    `khop_index` = {document_id: chunk_index đã khớp vector} để đánh dấu đoạn khớp. Nguồn chỉ khớp
    metadata không có mặt trong dict này ⇒ không đoạn nào được đánh dấu, đúng ý.
    """
    if not sources:
        return
    rows = await conn.fetch(_CHUNKS_SQL, [uuid.UUID(s["id"]) for s in sources])
    theo_doc: dict[str, list[dict]] = {}
    for r in rows:
        doc = str(r["document_id"])
        theo_doc.setdefault(doc, []).append(_mot_chunk(r, khop_index.get(doc) == r["chunk_index"]))
    for s in sources:
        s["chunks"] = theo_doc.get(s["id"], [])


async def _cham_diem_metadata(conn, sources: list[dict], vec_literal_str: str) -> None:
    """Chấm điểm cosine cho nguồn CHỈ khớp metadata — xem khối 🚨 ở `_META_SCORE_SQL`.

    Tài liệu chưa có chunk nào thì không có dòng nào trả về ⇒ `score` ở nguyên None ⇒ vẫn đi vòng
    qua cổng, nhưng lúc đó `chunks` cũng rỗng nên `gan_cite_index` loại nó ở luật (1). Hai luật bọc
    kín nhau, không có khe.
    """
    can = [s for s in sources if s["match"] == "metadata"]
    if not can:
        return
    rows = await conn.fetch(_META_SCORE_SQL, vec_literal_str, [uuid.UUID(s["id"]) for s in can])
    diem = {str(r["document_id"]): round(1.0 - float(r["dist"]), 4) for r in rows}
    for s in can:
        s["score"] = diem.get(s["id"])


async def _fetch(conn, vec_literal_str: Optional[str], f: dict, limit: int, run_meta: bool):
    """Chạy 2 kênh cho MỘT bộ lọc. Trả (rows_vector, rows_meta).

    `f["course"]` là bộ khoá gộp (`ParsedQuery.course_keys`) — nhiều khoá khi tên môn là môn sinh đôi."""
    keys = list(f["course"]) if f.get("course") else None
    args = (keys, f.get("exam_type"), f.get("academic_year"), f.get("semester"), f.get("exam_code"))

    v_rows = []
    if vec_literal_str is not None:
        v_rows = await conn.fetch(
            _VEC_SQL, vec_literal_str, CORPUS_DOC_TYPES, CANDIDATE_CHUNKS, limit, *args
        )
    m_rows = []
    if run_meta:
        m_rows = await conn.fetch(_META_SQL, CORPUS_DOC_TYPES, MAX_DOCS, *args)
    return v_rows, m_rows


# Đếm tài liệu của MỘT môn, có/không kèm bộ lọc. Dùng lại `_filter_sql` + biểu thức khoá môn của
# kênh M để hai bên không thể lệch nhau: con số nói "bộ lọc giữ lại 1" mà truy hồi trả 3 thì nó là
# một lời nói dối mới, đúng loại đang đi chữa.
_DEM_SQL = f"""
SELECT count(DISTINCT COALESCE(d.content_hash, d.id::text)) AS n
FROM documents d
JOIN courses c           ON c.id = d.course_id
LEFT JOIN document_ocr o ON o.document_id = d.id
WHERE d.deleted_at IS NULL
  AND d.doc_type = ANY($1::text[])
  {_filter_sql(2, 3, 4, 5, 6).format(course_expr='COALESCE(c.sync_group, c.id)')}
"""


async def _dem_pham_vi(conn, p: ParsedQuery, active: dict) -> Optional[dict]:
    """→ {"ten_mon", "tong_mon", "sau_loc"} — kho có bao nhiêu, bộ lọc giữ lại bao nhiêu.

    Vì sao cần: model chỉ nhìn thấy các `<nguon>` được đưa cho nó, nên nó phát biểu về "kho" bằng
    đúng cái tập con đã lọc. Đo được ngày 10/08/2026, hội thoại 6f01053c: bộ lọc giữ 1/7 đề Tối ưu
    hóa, và câu trả lời tuyên bố "Kho tài liệu hiện chỉ có đề thi giữa kỳ … năm học 2023-2024".
    Model KHÔNG vi phạm lời dặn nào — nó chỉ chưa bao giờ được cho biết `<nguon>` là một tập con.
    Đây là dữ kiện còn thiếu đó (`answering._dung_loi_nhac` nhận nó qua `pham_vi`).

    Không lọc theo môn ⇒ hai con số VẮNG (`None`), vì "toàn bộ kho" mới là phạm vi và một con số
    trên 115 đề chẳng nói lên điều gì cho người đọc. Nhưng khoá `co_loc` thì LUÔN có.

    🚨 VÌ SAO KHÔNG CÒN TRẢ `None` (sửa 13/08/2026). Bản cũ trả `None` khi không lọc môn ⇒
    `answering.khoi_pham_vi` trả `""` ⇒ lời nhắc IM LẶNG HOÀN TOÀN về phạm vi. Mà "không lọc môn"
    chính là trạng thái của mọi lượt bị cổng xuất xứ loại sạch ô — tức đúng những lượt model vừa
    bịa ra một bộ lọc. Đo được ngày 13/08 trên prod: model lấp chỗ im lặng đó bằng con số nó tự
    dựng — "chỉ có 1 tài liệu được tìm thấy trên tổng số 8 tài liệu của môn Giải tích 2" — trong khi
    `filters` rỗng và không có bộ lọc nào tồn tại. Im lặng không phải trung lập; nó là chỗ trống để
    model điền vào.

    Hai câu `count` (chỉ ở nhánh có môn), mỗi câu ~5ms trên corpus hiện tại, chạy TRONG lần
    `acquire()` của giai đoạn 3 — KHÔNG mở lần thứ tư (xem khối 🚨 ở docstring `retrieve`). Nhánh
    không có môn KHÔNG tốn thêm truy vấn nào.

    Khử trùng theo `content_hash` cho khớp `ROW_NUMBER()` của hai kênh: 2 file trùng khít từng byte
    là 1 nguồn, đếm 2 thì con số to hơn số thẻ người dùng nhìn thấy.
    """
    # `active` = bộ lọc SAU nới lỏng, tức đúng cái đã chạy. Tiêu chí bị thang nới lỏng bỏ thì không
    # còn là bộ lọc nữa, nên không được tính vào đây.
    co_loc = any(active.get(k) for k in RELAX_ORDER) or bool(p.course_key)
    if not p.course_key:
        return {"ten_mon": None, "tong_mon": None, "sau_loc": None, "co_loc": co_loc}
    # Môn sinh đôi: đếm trên MỌI khoá cùng tên, đúng phạm vi truy hồi vừa chạy (xem `_fetch`).
    keys = list(p.course_keys) or [p.course_key]
    tong = await conn.fetchval(_DEM_SQL, CORPUS_DOC_TYPES, keys, None, None, None, None)
    # `active` là bộ lọc SAU nới lỏng — tức đúng cái đã chạy, không phải cái ban đầu.
    sau = await conn.fetchval(
        _DEM_SQL, CORPUS_DOC_TYPES, keys, active.get("exam_type"), active.get("academic_year"),
        active.get("semester"), active.get("exam_code"),
    )
    return {"ten_mon": p.course_name, "tong_mon": tong, "sau_loc": sau, "co_loc": True}


def _xep_khoa_truoc(sources: list[dict], rows: list, course_key: Optional[str]) -> list[dict]:
    """Môn sinh đôi + biết khoa người hỏi (`ParsedQuery.khoa_uu_tien`): đưa nguồn thuộc khoá của khoa đó
    lên trước, giữ nguyên thứ tự trong từng phần (sắp ỔN ĐỊNH). Chạy TRƯỚC khi cắt về `limit`, để nguồn
    của khoa người hỏi không bị nguồn khoa khác đẩy ra ngoài.

    Khoá đọc từ cột `course_key` của các dòng SQL, không ghi vào `_source`: hình dạng nguồn trả client và
    `evals/` đang đo phải giữ nguyên."""
    khoa_cua = {str(r["id"]): r["course_key"] for r in rows}
    return sorted(sources, key=lambda s: 0 if khoa_cua.get(s["id"]) == course_key else 1)


def _lam_sach(raw: Optional[str]) -> str:
    """Chuẩn hoá + validate câu hỏi. Validate TRƯỚC rate-limit (lệch nếp documents.py một chút, cố
    ý): câu rỗng gõ nhầm thì không nên đốt một suất quota."""
    q = (raw or "").strip()
    if not q:
        raise HTTPException(400, "Câu hỏi không được để trống.")
    if len(q) > MAX_QUERY_CHARS:
        raise HTTPException(400, f"Câu hỏi quá dài (tối đa {MAX_QUERY_CHARS} ký tự).")
    return q


# Tiêu chí → các thuộc tính `ParsedQuery` phải xoá CÙNG NHAU. Nhãn hiển thị và khoá SQL luôn đi
# thành cặp; xoá một cái thôi là giao diện hiện một bộ lọc mà SQL không dùng, hoặc ngược lại.
_XOA_KEM = {
    "exam_type":     ("exam_type",),
    "academic_year": ("academic_year", "year_pattern"),
    "semester":      ("semester", "semester_key"),
    "exam_code":     ("exam_code",),
}


def _bo_tieu_chi(p: ParsedQuery, bo_qua: Optional[list[str]]) -> ParsedQuery:
    """Xoá các tiêu chí NGƯỜI DÙNG chủ động bỏ (bấm ✕ trên chip). Trả bản SAO, không sửa tại chỗ.

    Chỉ nhận đúng các tên trong `RELAX_ORDER` — tức cùng tập mà hệ thống tự cho phép mình nới lỏng.
    `course` CỐ Ý không có mặt, cùng lý do đã ghi ở `RELAX_ORDER`: bỏ môn ra là trả về một đống vô
    nghĩa. Tên lạ (kể cả "course") bị BỎ QUA IM LẶNG chứ không 400 — client cũ và mới phải sống chung
    được, và một cái tên rác không đáng làm hỏng cả lượt hỏi.

    🚨 Đây là lý do `bo_qua` chỉ chở TÊN TRƯỜNG, không bao giờ chở giá trị. Bất biến ở
    `ChatBody.prev_filters` — "client gửi lên thì không được đi vào SQL" — vẫn nguyên vẹn: danh sách
    tên không mang giá trị nào để mà tin nhầm. Đừng bao giờ đổi thành `{"exam_type": "Cuối kỳ"}` cho
    "tiện", đó chính là cái cửa đang đóng.

    ⚠ Chạy SAU cổng xuất xứ và `giai_slots`, không phải trước: thứ tự này khiến việc bỏ lọc TỰ BỀN
    sang các lượt sau mà không cần lưu state nào — lượt N có `filters.exam_type = None` ⇒
    `prev_filters` của lượt N+1 cũng None ⇒ cổng xuất xứ chặn model điền lại.
    """
    if not bo_qua:
        return p
    xoa: dict = {}
    for ten in bo_qua:
        if ten in RELAX_ORDER:
            xoa.update({thuoc_tinh: None for thuoc_tinh in _XOA_KEM[ten]})
    return dataclasses.replace(p, **xoa) if xoa else p


async def retrieve(query: str, limit: int, p_san: Optional[ParsedQuery] = None,
                   bo_qua: Optional[list[str]] = None, timing: Optional[dict] = None,
                   faculty_id: Optional[str] = None) -> dict:
    """Truy hồi 2 kênh — LÕI dùng chung của `/chat/search` (GĐ1) và `/chat` (GĐ2).

    Không có `enforce` ở đây: hạn mức thuộc về từng cửa vào, còn hàm này chỉ làm việc truy hồi.

    `p_san` = bộ lọc ĐÃ GIẢI SẴN, dùng cho câu hỏi TIẾP: `query_rewrite.hieu_cau_hoi_tiep()` đã điền
    ô và kế thừa xong nên không được phân tích lại câu chữ. `None` ⇒ tự phân tích như cũ, tức đường
    một lượt không đổi một dòng nào.

    `bo_qua` = TÊN các tiêu chí người dùng chủ động bỏ (bấm ✕ trên chip). Áp ở ĐÂY, sau khi `p` đã
    chốt, để phủ CẢ HAI đường: đường có `p_san` lẫn đường tự `parse_query` (lượt bị trần chặn, lượt
    model hỏng). Mặc định `None` ⇒ `/chat/search` và `evals/run.py` không đổi hành vi một chút nào.

    `timing` = dict để ghi `embed_ms` vào (cho dòng log `chat.turn`). Truyền dict chứ không thêm khoá vào
    kết quả: kết quả là hình dạng `/chat/search` trả ra và `evals/` đang đo, thêm khoá là đổi nó.

    `faculty_id` = khoa NGƯỜI HỎI (`users.faculty_id`), chỉ dùng cho môn sinh đôi — cùng tên, khác khoá,
    vd "Học máy" của Toán và của Vật lí. Bộ lọc môn vốn đã phủ MỌI khoá cùng tên (`course_keys`); khoa
    chỉ quyết khoá nào đứng đầu và nguồn của khoá đó xếp lên trước (`uu_tien_khoa`, `_xep_khoa_truoc`).
    Mặc định `None` ⇒ thứ tự nguồn không đổi một bit, nên `/chat/search` và `evals/run.py` đo như cũ.

    ⚠ evals/run.py gọi thẳng `search_documents` và vá `chat.embed_query` / `chat.enforce`. Cả hai
    tên vẫn được tra ở module global lúc gọi nên bản vá vẫn trúng — nhưng sau MỌI lần sửa hàm này
    phải chạy lại `python -m evals.run` (miễn phí) và đối chiếu baseline, đừng tin vào lập luận.

    🚨 BA GIAI ĐOẠN, HAI LẦN `acquire()` — và lệnh gọi mạng nằm ở KHOẢNG GIỮA, cố ý (sửa 06/08/2026).
    Bản trước giữ connection suốt `await embed_query()`, tức giữ một suất trong pool `max_size=10`
    xuyên qua một lệnh gọi Gemini. Một mình admin dùng thì không đời nào thấy; 11 người hỏi cùng lúc
    thì người thứ 11 kẹt ở `pool.acquire()` để chờ MẠNG CỦA NGƯỜI KHÁC. Nhóm E mở cửa cho sinh viên
    chính là lúc ca đó bắt đầu có thật. Đừng gộp lại thành một block `async with` cho "gọn".
    """
    pool = get_pool()

    # ── Giai đoạn 1: chỉ đọc catalog + phân tích câu (nhanh, thuần DB+CPU) rồi NHẢ connection ────
    async with pool.acquire() as conn:
        cat = await load_catalog(conn)
        p: ParsedQuery = p_san if p_san is not None else parse_query(query, cat)

    p = _bo_tieu_chi(p, bo_qua)
    p = uu_tien_khoa(p, cat, faculty_id)

    # Kênh M chỉ chạy khi có bộ lọc MÔN — xem docstring đầu file.
    run_meta = p.course_key is not None
    # Kênh V chạy khi còn phần dư ngữ nghĩa, HOẶC khi kênh M không chạy được — nếu không,
    # "đề thi cuối kỳ" (có lọc, không có môn, không có ngữ nghĩa) sẽ tắt CẢ HAI kênh và trả rỗng.
    # Nhánh "không tách được bộ lọc nào" cũng rơi vào đây ⇒ giữ nguyên hành vi GĐ1a đã nghiệm thu.
    use_vector = p.semantic is not None or not run_meta

    # ── Giai đoạn 2: gọi mạng, KHÔNG giữ connection nào ───────────────────────────────────────────
    vec_lit = None
    if use_vector:
        t_embed = time.monotonic()
        try:
            vec = await embed_query(query)  # embed NGUYÊN câu gốc, không phải phần dư: 1a đã
        except Exception as e:           # chứng minh câu đầy đủ hoạt động tốt; bộ lọc chỉ là WHERE.
            logger.warning("chat.embed_failed: %s", e)
            raise HTTPException(503, "Không tạo được vector cho câu hỏi (AI đang quá tải). Vui lòng thử lại sau.")
        if timing is not None:
            timing["embed_ms"] = int((time.monotonic() - t_embed) * 1000)
        # Phải chặn None TRƯỚC khi vào SQL: $1::vector trên None là lỗi cast asyncpg khó hiểu.
        if vec is None:
            raise HTTPException(503, "Chưa cấu hình GEMINI_API_KEY — không thể tìm kiếm ngữ nghĩa.")
        if len(vec) != EMBED_DIM:
            raise HTTPException(500, f"Chiều vector câu hỏi ({len(vec)}) lệch cấu hình ({EMBED_DIM}).")
        vec_lit = vec_literal(vec)

    # ── Giai đoạn 3: vòng nới lỏng, lấy lại connection ────────────────────────────────────────────
    async with pool.acquire() as conn:
        active = {
            "course": p.course_keys or ((p.course_key,) if p.course_key else None),
            "exam_type": p.exam_type.lower() if p.exam_type else None,
            "academic_year": p.year_pattern, "semester": p.semester_key, "exam_code": p.exam_code,
        }
        relaxed: list[str] = []

        # Thang nới lỏng: mỗi vòng chỉ là 1-2 truy vấn SQL (~5ms) và KHÔNG tốn thêm đồng nào —
        # vector đã embed xong trước vòng lặp.
        while True:
            v_rows, m_rows = await _fetch(conn, vec_lit, active, limit, run_meta)
            if v_rows or m_rows:
                break
            weakest = next((k for k in RELAX_ORDER if active.get(k)), None)
            if weakest is None:
                break
            active[weakest] = None
            relaxed.append(weakest)

        meta_ids = {str(r["id"]) for r in m_rows}
        vec_ids = {str(r["id"]) for r in v_rows}
        scored = [_source(r, "both" if str(r["id"]) in meta_ids else "vector", True) for r in v_rows]
        scored.sort(key=lambda s: (0 if s["match"] == "both" else 1, -(s["score"] or 0.0)))
        # Cắt về `limit` NGAY: hai truy vấn dưới chỉ nên chạy trên tập thật sự trả về.
        # 🚨 Thứ tự (vector trước, metadata sau) là thứ `evals/run.py` đang đo — đừng trộn lại theo
        # điểm sau khi `_cham_diem_metadata` chạy, xem khối 🚨 ở `_META_SCORE_SQL`.
        sources = scored + [_source(r, "metadata", False) for r in m_rows if str(r["id"]) not in vec_ids]
        if p.khoa_uu_tien:
            sources = _xep_khoa_truoc(sources, [*v_rows, *m_rows], p.course_key)
        sources = sources[:limit]

        # Vẫn TRONG lần acquire của giai đoạn 3, không mở lần thứ tư — xem khối 🚨 ở docstring: lệnh
        # gọi mạng nằm giữa hai lần acquire là có chủ ý, thêm một lần nữa là phá đúng thứ đó.
        if vec_lit is not None:
            await _cham_diem_metadata(conn, sources, vec_lit)
        await _gan_chunks(conn, sources, {str(r["id"]): r["chunk_index"] for r in v_rows})

        # Đếm SAU vòng nới lỏng để con số khớp bộ lọc THẬT SỰ đã chạy, không phải bộ lọc ban đầu.
        pham_vi = await _dem_pham_vi(conn, p, active)

    notice = None
    if not sources and p.course_name:
        notice = f"Kho chưa có tài liệu môn {p.course_name} khớp bộ lọc này."

    return {
        "query": query,
        "filters": {
            "course": ({"key": p.course_key, "name": p.course_name, "code": p.course_code}
                       if p.course_key else None),
            "exam_type":     p.exam_type,
            "academic_year": p.academic_year,
            "semester":      p.semester,
            "exam_code":     p.exam_code,
        },
        "relaxed":     relaxed,
        "used_vector": vec_lit is not None,
        "semantic":    p.semantic,
        "notice":      notice,
        "pham_vi":     pham_vi,
        "sources":     sources,
        # 🚨 KHÓA NỘI BỘ, `search_documents` POP nó ra trước khi trả về HTTP. Có mặt ở đây vì
        # `chat_answer` cần chấm lại điểm cho tài liệu MANG SANG từ lượt trước theo vector của câu
        # hỏi lượt NÀY (xem `_nguon_cu`), mà embed lại lần hai thì vừa tốn tiền vừa có thể ra khác.
        # Dấu gạch dưới là để không ai nhầm nó với dữ liệu trả cho client: chuỗi này ~3072 số thực.
        "_vec_lit":    vec_lit,
    }


@router.post("/search")
async def search_documents(body: SearchBody, user: dict = Depends(require_admin)):
    """Tìm tài liệu: tách bộ lọc từ câu hỏi (luật cứng) → kênh metadata + kênh vector → gộp.

    🚨 `require_admin` là CỐ Ý giữ lại sau khi nhóm E mở `POST /chat` cho sinh viên. Endpoint này trả
    điểm cosine thô, bộ lọc parser tách được, và TOÀN BỘ nguồn chưa qua cổng liên quan — nó là dụng
    cụ soi lỗi, không phải sản phẩm. Ngoài ra `evals/run.py` gọi thẳng hàm này. Không có trần chi tiêu
    ở đây vì admin vốn được miễn trần.

    Cửa sổ hạn mức tính theo GIỜ chứ không theo ngày như label: nghiệm thu là việc bùng nổ theo đợt,
    nhưng vẫn chặn được vòng lặp chạy loạn. Câu thuần metadata không tốn API nhưng vẫn tính suất
    (đơn giản hoá).
    """
    q = _lam_sach(body.query)
    enforce(f"chat:{user['sub']}", 100, 3600)
    ket = await retrieve(q, max(1, min(int(body.limit or DEFAULT_DOCS), MAX_DOCS)))
    # 🚨 POP chứ không phải bỏ qua: đây là cửa mà `evals/run.py` gọi thẳng, và cũng là API admin.
    # Để `_vec_lit` lọt ra là đẩy 3072 số thực vào mỗi response và đổi hình dạng thứ eval đang đo.
    ket.pop("_vec_lit", None)
    return ket


# ── GĐ2: POST /api/chat — sinh câu trả lời có trích dẫn, stream NDJSON ────────────────────────────

class ChatTurn(BaseModel):
    role: str      # 'user' | 'model' (giá trị lạ được coi là 'user' — xem answering._cat_lich_su)
    content: str


class ChatBody(BaseModel):
    query: str
    # Hội thoại STATELESS: client giữ lịch sử và gửi kèm. Lịch sử đi vào CẢ HAI chỗ: bước viết lại
    # câu hỏi tiếp (app/query_rewrite.py) và lời nhắc sinh.
    history: Optional[list[ChatTurn]] = None
    # Object `filters` mà lượt TRƯỚC đã trả về, client gửi ngược lên. Ở lượt thứ ba trở đi nó là
    # TRẠNG THÁI ĐÃ GIẢI ("năm ngoái" của lượt 2 đã thành 2022-2023), thứ không đọc lại được từ văn
    # xuôi mà không suy lại cả chuỗi.
    #
    # 🚨 CHỈ đi vào lời nhắc của bước hiểu câu hỏi tiếp. TUYỆT ĐỐI không đi vào SQL: bộ lọc thật do
    # `giai_slots()` dựng từ các Ô model điền, và mọi giá trị đều phải giải lại được qua `Catalog` +
    # regex của query_parse mới được dùng. ⇒ client gửi `course.key` bịa thì khoá đó không tồn tại ở
    # bất cứ đâu trong đường truy vấn. Đừng bao giờ chuyển sang đọc thẳng `course.key`/`year_pattern`
    # từ đây cho "gọn" — đó là chỗ dễ tối ưu nhầm nhất ở lần sửa sau.
    prev_filters: Optional[dict] = None
    # Hội thoại chứa lượt này (nhóm F1). None ⇒ mở hội thoại MỚI, tiêu đề cắt từ `query`.
    # Không phải của mình / đã xoá mềm / id rác ⇒ 404. Đây CHỈ là cái nhãn để gom dòng: lịch sử đi
    # vào lời nhắc vẫn là `history` do client gửi, không đọc ngược từ DB (xem docstring `chat_answer`).
    conversation_id: Optional[str] = None
    # TÊN các tiêu chí người dùng chủ động bỏ, bằng cách bấm ✕ trên chip bộ lọc. Xem `_bo_tieu_chi`.
    # 🚨 CHỈ tên trường, TUYỆT ĐỐI không phải giá trị — đó là thứ giữ nguyên bất biến ngay phía trên.
    bo_qua: Optional[list[str]] = None


# `context_chunks` ($27) đi cuối danh sách chứ không nằm cạnh `context_ids` như nghĩa của nó gợi ý:
# chèn vào giữa là đánh số lại 20 tham số phía sau, mà cột nào lệch một ô thì test cũng khó bắt.
# Cùng lý do đó, `cite_map` ($30) nối vào CUỐI chứ không nằm cạnh `citations`, và ba cột file đính kèm
# (migration 076, $32–$34) cũng vậy.
_LOG_SQL = """
INSERT INTO chat_answers (
  id, user_id, query, filters, relaxed, used_vector, mode, source_ids, context_ids,
  answer, citations, dropped, model, prompt_tokens, output_tokens, ttft_ms, latency_ms, error,
  query_rewritten, rewrite_status, rewrite_ms, rewrite_slots, finish_reason,
  rewrite_prompt_tokens, rewrite_output_tokens, conversation_id, context_chunks,
  rewrite_bo_qua, nguoi_bo_loc, cite_map, rewrite_can_tim,
  attachment_chunks, attachment_cite_map, prompt_variant
) VALUES (
  $1::uuid, $2::uuid, $3, $4::jsonb, $5::text[], $6, $7, $8::uuid[], $9::uuid[],
  $10, $11::int[], $12::int[], $13, $14, $15, $16, $17, $18,
  $19, $20, $21, $22::jsonb, $23,
  $24, $25, $26::uuid, $27::jsonb,
  $28::text[], $29::text[], $30::jsonb, $31::boolean,
  $32::jsonb, $33::jsonb, $34
)
"""


async def _ghi_log(row: dict) -> None:
    """Ghi một lượt vào `chat_answers` (migration 037) để ĐỌC TAY đánh giá chất lượng.

    Tự nuốt mọi lỗi: đây là nhật ký nghiệm thu, không phải một phần của tính năng — hỏng chỗ này
    không được phép làm hỏng câu trả lời đã gửi cho người dùng.

    ⚠ Từ nhóm E, bảng này còn là SỔ CÁI mà trần chi tiêu đọc (`app/budget.py`). Nuốt lỗi vì thế có
    thêm một hệ quả: dòng không ghi được = token của lượt đó không được tính vào trần. Vẫn giữ nguyên
    lựa chọn nuốt lỗi (câu trả lời đã gửi đi rồi thì không được phép hỏng ngược), nhưng `chat.log_failed`
    trong log giờ là dấu hiệu đáng đi xem, không còn chỉ là mất một dòng để đọc chơi.

    🚨 Từ 21/08/2026, cùng dòng chảy này còn TRỪ KHO thưởng điểm-đóng-góp nếu lượt vừa chạy vượt trần
    ngày (xem `app/budget.py::tinh_kho_tru`/`ghi_kho_tru`). Hai lệnh ghi (`chat_answers` + tiêu kho)
    BẮT BUỘC đi CÙNG một transaction — tách rời là mở cửa cho ca "ghi log thành công, trừ kho thất bại"
    (hoặc ngược lại), khiến 2 sổ cái lệch nhau vĩnh viễn mà không exception nào bắt được sau đó.
    `row["_hm"]` là bức tranh hạn mức đọc lúc ĐẦU request (gán khi dựng `nen`, xem `chat_answer()`) —
    PHẢI là ảnh chụp lúc đó, không phải đọc lại DB ở đây, để khớp đúng con số đã hiện ở event `done`
    (`budget.cong_luot`) — hai nơi tính TRÊN CÙNG một `hm`.
    """
    kho_tru = 0
    hm = row.get("_hm")
    if hm is not None:
        vao_luot = (row["prompt_tokens"] or 0) + (row["rewrite_prompt_tokens"] or 0)
        ra_luot = (row["output_tokens"] or 0) + (row["rewrite_output_tokens"] or 0)
        kho_tru = budget.tinh_kho_tru(hm, vao_luot, ra_luot)
    try:
        async with get_pool().acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    _LOG_SQL,
                    row["id"], row["user_id"], row["query"], json.dumps(row["filters"], ensure_ascii=False),
                    row["relaxed"], row["used_vector"], row["mode"],
                    row["source_ids"], row["context_ids"], row["answer"],
                    row["citations"], row["dropped"], row["model"],
                    row["prompt_tokens"], row["output_tokens"], row["ttft_ms"], row["latency_ms"],
                    row["error"], row["query_rewritten"], row["rewrite_status"], row["rewrite_ms"],
                    json.dumps(row["rewrite_slots"], ensure_ascii=False) if row["rewrite_slots"] else None,
                    row["finish_reason"],
                    row["rewrite_prompt_tokens"], row["rewrite_output_tokens"],
                    row["conversation_id"],
                    json.dumps(row["context_chunks"], ensure_ascii=False) if row["context_chunks"] else None,
                    row["rewrite_bo_qua"], row["nguoi_bo_loc"],
                    # `is not None` chứ không phải truthy: bản đồ RỖNG (`{}`) vẫn khác NULL về nghĩa — nó nói
                    # "lượt này CÓ tham gia hệ số bền, chỉ là chưa tài liệu nào được cấp số". Dùng falsy ở đây
                    # là dựng lại đúng cái bẫy NULL-hai-nghĩa mà migration 044 đã phải đi đính chính.
                    json.dumps(row["cite_map"], ensure_ascii=False) if row["cite_map"] is not None else None,
                    # Ba nghĩa, không phải hai: True/False = model đã khai · None = bước viết lại không gọi
                    # model, hoặc model trả sai kiểu. Đừng `or False` ở đây (xem migration 047).
                    row["rewrite_can_tim"],
                    json.dumps(row["attachment_chunks"], ensure_ascii=False) if row["attachment_chunks"] else None,
                    # `is not None`, cùng lý do với `cite_map` ngay trên.
                    (json.dumps(row["attachment_cite_map"], ensure_ascii=False)
                     if row["attachment_cite_map"] is not None else None),
                    row["prompt_variant"],
                )
                if kho_tru > 0:
                    await budget.ghi_kho_tru(conn, row["user_id"], row["id"], kho_tru)
    except Exception as e:
        logger.warning("chat.log_failed: %s", e)


# ── Ngữ cảnh đi suốt hội thoại (14/08/2026) ───────────────────────────────────────────────────────
# Tới 13/08, mỗi lượt truy hồi lại từ số không: đo được chỉ 2,40 trong 5,50 tài liệu của lượt trước
# quay lại được ở lượt sau, 1/10 lượt mất sạch. Ba hàm dưới đây là đường mang chúng sang.
#
# 🚨 ĐỌC TỪ SERVER, KHÔNG NHẬN TỪ CLIENT. Khối <nguon> tới nay 100% do server dựng; cho client nộp
# `chunks` kèm request là mở một kênh GIẢ MẠO XUẤT XỨ — thuộc tính `mon=`, `de=`, `nam=` sẽ bịa được,
# mà model phát biểu chúng như sự thật. Phụ thêm: 11K ký tự × 4 lượt ≈ 45KB payload mỗi lượt hỏi.
# ⇒ Endpoint `POST /chat` THÔI STATELESS từ đợt này. Xem docstring `chat_answer`.

# `mode = 'generate'` là điều kiện KHÔNG được bỏ: chỉ lượt thật sự dựng prompt mới được cấp số bền.
# Lượt `list` (câu thuần metadata) và lượt bị trần chặn (hạ cấp xuống `list`) đều có `context_ids`
# nhưng model chưa từng đọc chữ nào của chúng — cấp số cho chúng là đốt số cho tài liệu chưa ai đọc,
# đúng cái luật (1) của `gan_cite_index` đi bịt.
_LUOT_TRUOC_SQL = """
SELECT context_ids, context_chunks, cite_map, citations, attachment_cite_map
FROM chat_answers
WHERE conversation_id = $1 AND mode = 'generate'
ORDER BY created_at
LIMIT $2
"""


def _json_cot(v):
    """Cột jsonb → dict Python. asyncpg trả về CHUỖI (app/db.py không đặt codec cho jsonb)."""
    if v is None or isinstance(v, dict):
        return v
    try:
        return json.loads(v)
    except (ValueError, TypeError):
        logger.warning("chat.jsonb_hong: %.80s", v)
        return None


async def _doc_luot_truoc(conn, conv_id) -> list[dict]:
    """Các lượt SINH trước đó của hội thoại, cũ → mới. Rỗng ⇒ lượt này không có gì để mang sang."""
    rows = await conn.fetch(_LUOT_TRUOC_SQL, conv_id, conversations.MAX_LUOT)
    return [
        {
            "context_ids": [str(x) for x in r["context_ids"]],
            "context_chunks": _json_cot(r["context_chunks"]) or {},
            "cite_map": _json_cot(r["cite_map"]) or {},
            "citations": list(r["citations"] or []),
            # Số bền của file đính kèm (Plan B, migration 076). Sổ riêng, không trộn vào `cite_map`.
            "attachment_cite_map": _json_cot(r["attachment_cite_map"]) or {},
        }
        for r in rows
    ]


def _xep_nguon_cu(luot_cu: list[dict], bo_qua: set[str]) -> tuple[list[str], dict[str, list]]:
    """Ứng viên mang sang, xếp theo ĐỘ ĐÁNG GIỮ → `(thứ tự id, {id: đoạn trích snapshot})`.

    Ba luật xếp, mỗi luật một lý do:
      · lượt MỚI hơn trước — câu hỏi tiếp gần như luôn nối vào lượt liền trước;
      · trong một lượt, tài liệu ĐÃ ĐƯỢC TRÍCH DẪN đứng trước tài liệu chỉ được đọc — model đã công
        khai bám vào chúng, nên bỏ chúng đi là rút chân câu trả lời nó vừa viết;
      · tài liệu lượt NÀY vừa truy hồi lại được (`bo_qua`) thì KHÔNG mang sang — nó đã có mặt với bản
        nội dung tươi hơn. Đo được 2,40/5,50 trùng, tức luật này tự bớt ~44% tải.

    Chỉ nhận tài liệu có đoạn trích trong snapshot: lượt ghi trước migration 044 có `context_chunks`
    NULL, không có chữ nào để mang. Chúng vẫn giữ số và vẫn được nhắc lại ở tầng danh tính.
    """
    thu_tu: list[str] = []
    doan: dict[str, list] = {}
    da_xet: set[str] = set()
    for l in reversed(luot_cu):
        cids = l["context_ids"]
        cm = l["cite_map"]
        if cm:
            nguoc = {int(so): doc for doc, so in cm.items()}
            da_dan = [nguoc[n] for n in l["citations"] if n in nguoc]
        else:
            # Lượt trước 046: `citations` là VỊ TRÍ 1-based trên `context_ids` — xem migration 046.
            da_dan = [cids[n - 1] for n in l["citations"] if 1 <= n <= len(cids)]
        chunks = l["context_chunks"]
        for doc in da_dan + cids:
            if doc in bo_qua or doc in da_xet:
                continue
            da_xet.add(doc)
            if chunks.get(doc):
                thu_tu.append(doc)
                doan[doc] = chunks[doc]
    return thu_tu, doan


def _con_lien_quan(diem: Optional[float]) -> bool:
    """Tài liệu mang sang có còn đủ gần câu hỏi LƯỢT NÀY để giữ nguyên văn không.

    🚨 CHỈ áp SÀN tuyệt đối, CỐ Ý bỏ biên tương đối `BIEN_LIEN_QUAN`. Hai luật đó bắt hai kiểu hỏng
    khác nhau (xem `answering.py`): sàn bắt "cả câu hỏi không có gì trong kho", biên bắt "cái đuôi
    của một câu VỐN trúng". Biên là phép so bên trong MỘT lần truy hồi — tài liệu mang sang đến từ
    một câu hỏi khác, nên đem nó so với đỉnh của lượt này là đuổi sạch ngữ cảnh cũ mỗi khi lượt này
    vớ được một tài liệu thật khớp, tức đúng lúc hội thoại đang đi đúng hướng.
    Sàn thì vẫn cần, và nó chính là cơ chế bắt TRÔI CHỦ ĐỀ: hỏi Giải tích rồi hỏi sang RSA thì mấy đề
    giải tích rơi xuống dưới 0,65 và tự rớt xuống tầng danh tính — giữ số, mất chữ. Quay lại chủ đề
    cũ thì chúng tự lên lại. Đây là cơ chế, không phải lời dặn trong prompt.

    `None` = không chấm được điểm (tài liệu đã bị gỡ, chunk đã xoá) ⇒ KHÔNG chặn: cùng luật với
    `gan_cite_index` — cổng không có cơ sở nào để chặn thì không được đoán.
    """
    return diem is None or diem >= SAN_LIEN_QUAN


async def _nguon_cu(
    conn, luot_cu: list[dict], ban_do: dict[str, int],
    ids_trong_prompt: set[str], ids_da_hien: set[str], vec_lit: Optional[str],
) -> tuple[list[dict], list[dict]]:
    """Tài liệu của các lượt trước → `(mang_sang, nhac_lai)` — tầng 1 và tầng 2.

    Hình dạng trả về = đúng hình dạng nguồn của lượt đang chạy (dùng lại `_dung_lai_nguon`), cộng cờ
    `mang_sang` để giao diện dán nhãn được.

    🚨 HAI TẬP LOẠI TRỪ, KHÁC NHAU, và gộp chúng làm một là sinh lỗi ở hai đầu:
      · `ids_trong_prompt` (= `co_text`) loại khỏi CẢ HAI tầng — tài liệu lượt này model đọc trực tiếp
        thì không cần mang sang, cũng không cần nhắc lại;
      · `ids_da_hien` (= mọi nguồn của lượt này, kể cả nguồn bị cổng liên quan chặn) chỉ loại khỏi
        tầng 1. Dùng tập này cho tầng 1 để một tài liệu vừa hiện thẻ ở lượt này không hiện THÊM một
        thẻ thứ hai; nhưng nó vẫn phải xuống được tầng 2, nếu không thì số đã cấp cho nó ở lượt trước
        thôi hợp lệ trong im lặng — đúng thứ tầng 2 sinh ra để chống.

    `nhac_lai` vì thế gồm MỌI tài liệu đã từng được cấp số mà lượt này không chở nguyên văn — kể cả
    tài liệu không còn liên quan, kể cả tài liệu mất snapshot. Đó là điểm mấu chốt: số đã cấp thì
    không bao giờ mất hiệu lực, nên `[^3]` của lượt 1 vẫn nhắc lại được ở lượt 6.
    """
    con_lai = [d for d in sorted(ban_do, key=lambda d: ban_do[d]) if d not in ids_trong_prompt]
    if not con_lai:
        return [], []

    thu_tu, doan = _xep_nguon_cu(luot_cu, ids_da_hien)
    nguon = await _dung_lai_nguon(conn, con_lai, [], doan)
    for s in nguon:
        s["cite_index"] = ban_do.get(s["id"])
        s["mang_sang"] = True
    if vec_lit is not None:
        # Chấm lại theo vector câu hỏi LƯỢT NÀY. Một câu SQL trên index sẵn có, vector đã embed rồi
        # ⇒ không thêm một lệnh gọi mạng nào.
        await _cham_diem_metadata(conn, nguon, vec_lit)

    hang = {d: i for i, d in enumerate(thu_tu)}
    mang_sang = [s for s in nguon if s["id"] in hang and _con_lien_quan(s["score"])]
    mang_sang.sort(key=lambda s: hang[s["id"]])
    giu = {s["id"] for s in mang_sang}
    nhac_lai = sorted((s for s in nguon if s["id"] not in giu), key=lambda s: s["cite_index"] or 0)
    return mang_sang, nhac_lai


def _the_file(attachment_id: str, cite_index: Optional[int], file_name: Optional[str], deleted: bool,
              chunks: list[dict]) -> dict:
    """Thẻ nguồn của một file đính kèm (Plan B). CÙNG hình dạng cho event `sources.attachments` của lượt đang chạy
    và `attachment_sources` của lượt đọc lại, để giao diện chỉ cần một component — cùng lý do `_dung_lai_nguon`.
    `chunk_index` để khung tài liệu gộp đoạn của cùng file qua nhiều lượt và xếp theo thứ tự đọc."""
    return {
        "cite_index": cite_index, "attachment_id": attachment_id, "file_name": file_name, "deleted": deleted,
        "chunks": [
            {k: c.get(k) for k in ("chunk_index", "page_from", "page_to", "heading_path", "content")}
            for c in chunks
        ],
    }


@router.post("")
async def chat_answer(body: ChatBody, user: dict = Depends(get_current_user)):
    """Trả lời câu hỏi kèm trích dẫn — stream NDJSON (mẫu /api/documents/label/stream).

    Chuỗi event: `filters` → `sources` → (`delta`* | `retry` | `error`) → `done`.

    Quyền: `get_current_user` — MỌI người dùng đã đăng nhập (đổi từ `require_admin`, nhóm E
    06/08/2026). Bắt đăng nhập chứ không cho khách vì hạn mức cần một KHOÁ DANH TÍNH ỔN ĐỊNH: khách
    thì chỉ còn khoá theo IP, mà cả một giảng đường NAT sau vài IP — hoặc bóp cả ký túc xá như một
    người, hoặc một người bật VPN là vô hạn.

    Hai chế độ, quyết bằng `used_vector`:
      · `list`     — câu THUẦN metadata. SQL đã trả lời trọn vẹn ⇒ KHÔNG gọi model, 0 đồng, tức thì.
                     Đây chính là cổ tức của thiết kế 2 kênh ở GĐ1b, đừng bỏ.
      · `generate` — có phần dư ngữ nghĩa ⇒ gọi model. Kho không có nguồn nào liên quan thì VẪN sinh
                     (nói thẳng là kho không có rồi trả lời bằng kiến thức chung) — đó là hành vi gia
                     sư đúng, khác hẳn với việc trả về danh sách rỗng.

    ⚠ Truy hồi + cả hai `enforce` chạy TRƯỚC khi trả `StreamingResponse`: một khi thân stream đã bắt
    đầu thì HTTP status là 200 rồi, `HTTPException` không còn đường nào thành 429/503 tử tế nữa.

    Câu hỏi TIẾP đi qua `query_rewrite.viet_lai()` trước khi truy hồi — xem docstring file đó để biết
    vì sao câu như "còn năm ngoái thì sao?" nếu không viết lại sẽ hỏng theo kiểu tốn tiền.

    Nhóm F1: mỗi lượt gắn vào một hội thoại (`conversation_id`, trả ở event `filters`).

    🚨 ENDPOINT NÀY THÔI STATELESS TỪ 14/08/2026 — đọc kỹ trước khi sửa. Tới 13/08 nó chỉ nhận
    `body.history` do client gửi; lý do ghi lúc đó là "`evals/` đang đo chính đường dựng lời nhắc, F1
    không có lý do gì để vừa mở rộng lưu trữ vừa xê dịch đường đo". Lý do đó hết hiệu lực cùng với số
    đo: mỗi lượt truy hồi lại từ số không, và chỉ 2,40 trong 5,50 tài liệu của lượt trước quay lại
    được ⇒ câu "giải thích rõ hơn ý vừa rồi" mất cả nguồn lẫn đoạn văn nó trỏ tới.
    Nay lượt hỏi tiếp ĐỌC NGƯỢC `chat_answers` theo `conversation_id` để mang tài liệu cũ sang — xem
    `_doc_luot_truoc` / `_nguon_cu`. Ba tính chất vẫn phải giữ:
      · CHỈ server đọc, client không được nộp `chunks` (giả mạo xuất xứ — xem khối 🚨 ở `_LUOT_TRUOC_SQL`);
      · VĂN BẢN lịch sử vẫn do client gửi, không đọc ngược — hai chuyện tách nhau;
      · lượt ĐẦU của một hội thoại đi đúng đường cũ, bit-đối-bit, nên `evals/` vẫn đo được cái nó đo.

    Plan B, B4 (25/10/2026) — FILE ĐÍNH KÈM. Lượt `generate` trong hội thoại có file `ready` đọc thêm các đoạn
    file khớp câu hỏi (`attachment_context.pick_chunks`, dùng lại vector `retrieve()` đã embed), đưa vào lời
    nhắc thành khối `<tai_lieu_dinh_kem>` và cấp cho mỗi file một số bền ở sổ riêng `attachment_cite_map`:
    cùng dãy với số tài liệu kho, không bao giờ trùng. Lượt `list` (câu thuần metadata, hoặc hết hạn mức) không
    đọc file. Hội thoại chưa từng có file đi đúng đường cũ: cùng lời nhắc, cùng cách đánh số.
    """
    t_vao = time.monotonic()                           # mốc của `total_ms` trong dòng log `chat.turn`
    q = _lam_sach(body.query)
    enforce(f"chat:{user['sub']}", 100, 3600)          # tầng 1: chặn embed

    # 🚨 VỊ TRÍ CỦA PHÉP KIỂM TRẦN QUAN TRỌNG HƠN NỘI DUNG NÓ. Phải kiểm ở ĐÂY — trước cả bước hiểu
    # câu hỏi tiếp — chứ không phải ở chỗ `enforce(chatgen…)` phía dưới. Kiểm ở dưới thì hết hạn mức
    # rồi mà MỖI LƯỢT VẪN TỐN một lệnh gọi flash-lite, tức "hết hạn mức" vẫn là một đường tiêu tiền,
    # chỉ chậm hơn — đúng cái đang đi chặn. Tận dụng luôn lần acquire vốn có để nạp catalog.
    #
    # Hạn mức: CỐ Ý không có tầng `enforce` riêng cho bước hiểu câu hỏi tiếp. Nó đã nằm sau tầng 1, và
    # là lệnh gọi rẻ nhất hệ thống (flash-lite, ~600 token vào / ~60 ra) — rẻ hơn chính lệnh embed đi
    # kèm nó. `history` rỗng ⇒ hàm đó trả nguyên văn, `parsed=None`, và KHÔNG gọi model ⇒ đường một
    # lượt không đổi gì cả. Catalog cache vĩnh viễn ở query_parse nên lần acquire này gần như miễn phí.
    async with get_pool().acquire() as conn:
        cat = await load_catalog(conn)
        # Bức tranh hạn mức đọc MỘT LẦN, dùng cho HAI việc: chặn lượt này (`qua_han`) và vẽ thanh
        # hạn mức ở event `done`. Hai con số đó bắt buộc phải đến từ cùng một lần đọc sổ — xem
        # `budget.tinh_han_muc`.
        hm = await budget.tinh_han_muc(conn, user)
        qua_han = hm["qua_han"]                        # None | "chung" | "nguoi"
        # Khoa người hỏi — chỉ để chọn khoá đứng đầu khi tên môn là môn sinh đôi (xem `retrieve`). Đọc
        # trong lần acquire sẵn có; NULL (Trường khác) ⇒ thứ tự nguồn như cũ.
        khoa_nguoi_hoi = await conn.fetchval(
            "SELECT faculty_id FROM users WHERE id = $1", uuid.UUID(user["sub"])
        )

        # Hội thoại (nhóm F1). Nằm ở ĐÂY, TRƯỚC nhánh `qua_han`, là có chủ ý: lượt bị trần chặn vẫn
        # có nguồn thật và người dùng vẫn đọc nó, nên nó VẪN thuộc về hội thoại. Đặt đường tạo hội
        # thoại vào trong nhánh `mode == "generate"` sẽ đục một lỗ hổng trong lịch sử đúng vào những
        # ngày chạm trần — tức đúng những ngày đáng đọc lại nhất.
        files: list[dict] = []      # file đính kèm của hội thoại, kể cả đã xoá (Plan B)
        if body.conversation_id is None:
            conv_id = await conversations.tao(conn, user["sub"], q)
        else:
            conv_id = await conversations.kiem_chu(conn, body.conversation_id, user["sub"])
            if conv_id is None:
                # 404 chứ không 403: id rác, hội thoại của người khác và hội thoại đã xoá mềm phải
                # không phân biệt được từ bên ngoài. 403 là xác nhận rằng cái id họ đoán có thật.
                raise HTTPException(404, "Không tìm thấy hội thoại.")
            files = await attachment_context.load_files(conn, conv_id)
            if files:
                # Hội thoại tạo lúc gửi file mang tên tạm là tên file: câu hỏi đầu tiên đặt lại tên, đúng một
                # lần (điều kiện `title_source = 'file'` nằm trong chính câu UPDATE). Kể cả lượt bị trần chặn:
                # nó vẫn là câu hỏi đầu tiên của hội thoại.
                await conversations.retitle_from_question(conn, conv_id, q)

    if qua_han is None:
        vl = await hieu_cau_hoi_tiep(
            q, cat, [t.model_dump() for t in (body.history or [])], body.prev_filters
        )
    else:
        # Quá hạn ⇒ BỎ HẲN bước hiểu câu hỏi tiếp: nó là một lệnh gọi model và (từ migration 041) nó
        # CÓ tính vào sổ. Dựng kết quả tại chỗ đúng hình dạng `hieu_cau_hoi_tiep` trả về, trạng thái
        # `budget` để đọc log biết vì sao lượt này không được viết lại chứ không phải model hỏng.
        vl = {"query": q, "parsed": None, "slots": None, "status": "budget", "ms": 0,
              "prompt_tokens": None, "output_tokens": None, "bo_cong": [], "can_tim": None}

    # 🚨 "CÂU CÓ KHÁC" KHÔNG phải "đã viết lại" — hai chuyện tách hẳn nhau từ 13/08/2026. Câu đi
    # truy hồi nay do server ghép (`query_rewrite._dung_cau_tim`), nên phần lớn lượt `rewritten` có
    # câu BẰNG ĐÚNG câu người dùng gõ; thứ đổi chỉ là các ô lọc. Lấy `status == "rewritten"` để
    # quyết chuyện hiển thị thì dòng "Tìm thêm theo" sẽ lặp y nguyên bong bóng câu hỏi ngay trên nó,
    # và `_dung_loi_nhac` sẽ thêm dòng thừa "(Sinh viên gõ nguyên văn: …)" chép lại chính câu vừa
    # đứng phía trước nó. Cả hai chỗ dùng cờ này, không chỗ nào dùng `status`.
    cau_khac = norm_q(vl["query"]) != norm_q(q)
    # Lọc về đúng tập tên hợp lệ NGAY TẠI CỬA, để cột `nguoi_bo_loc` chỉ chứa thứ thật sự có tác
    # dụng — một cột đo mà lẫn tên rác thì không đo được gì. Tên lạ rơi im lặng (xem `_bo_tieu_chi`).
    bo_qua = [t for t in (body.bo_qua or []) if t in RELAX_ORDER]
    do_gio: dict = {}
    t_retrieve = time.monotonic()
    ket = await retrieve(vl["query"], CHAT_DOCS, vl["parsed"], bo_qua, timing=do_gio,
                         faculty_id=khoa_nguoi_hoi)
    do_gio["retrieve_ms"] = int((time.monotonic() - t_retrieve) * 1000)
    vec_lit = ket.pop("_vec_lit", None)   # khoá nội bộ — xem `retrieve()`; không được đi ra client

    # Quá hạn ⇒ HẠ CẤP xuống `list`, không phải 429: nửa truy hồi vốn là phần rẻ nhất và vẫn hữu ích,
    # "hôm nay chỉ tra được tài liệu" là sản phẩm tử tế hơn nhiều so với một màn hình chết.
    # ⚠ Lượt hạ cấp vẫn trả ĐỦ nguồn kèm đoạn trích — chỉ thiếu đúng phần văn model viết.
    # 🚨 Tính TRƯỚC `gan_cite_index` (đổi 14/08/2026): chỉ lượt `generate` mới được cấp SỐ BỀN. Lượt
    # `list` không dựng prompt nên tài liệu của nó chưa ai đọc — cấp số cho chúng là đốt số vĩnh viễn
    # cho tài liệu model chưa từng nhìn thấy, đúng cái luật (1) của `gan_cite_index` đi bịt.
    mode = "generate" if (ket["used_vector"] and qua_han is None) else "list"

    # Bản đồ số bền của hội thoại. Hai lần acquire ngắn, KHÔNG có lệnh gọi mạng nào ở giữa — khối 🚨
    # ở docstring `retrieve()` cấm giữ suất pool xuyên qua MẠNG, không cấm lấy lại lần nữa.
    luot_cu: list[dict] = []
    # Đoạn file đính kèm của lượt này (Plan B). Đọc trong CÙNG lần acquire: vector đã có sẵn từ `retrieve()`
    # (lượt `generate` luôn có, vì `generate` ⇔ `used_vector`), nên không có lệnh gọi mạng nào chen vào.
    file_doan: list[dict] = []
    if mode == "generate" and body.conversation_id is not None:
        async with get_pool().acquire() as conn:
            luot_cu = await _doc_luot_truoc(conn, conv_id)
            if any(f["status"] == "ready" and not f["deleted"] for f in files):
                file_doan = await attachment_context.pick_chunks(conn, conv_id, vec_lit)
    # Số bền của file qua mọi lượt cũ. Mỗi lượt ghi bản đồ CỘNG DỒN nên lượt cuối là đủ; hợp lại để một lượt
    # bị `_ghi_log` nuốt lỗi không làm rơi số nào.
    att_map_cu: dict[str, int] = {}
    for l in luot_cu:
        att_map_cu.update({str(k): int(v) for k, v in l["attachment_cite_map"].items()})
    # Hội thoại DÍNH file (đang có file chưa xoá, hoặc từng cấp số cho file) ⇒ ÉP số bền ngay từ lượt 1: số file
    # và số kho chung một dãy mà không trùng, điều chỉ làm được khi số kho cũng bền. Hội thoại chưa từng có file
    # giữ `None` ở lượt 1, tức đúng đường cũ.
    # ⚠ Lượt chỉ có file ghi `cite_map = {}`, mà `ban_do_so` coi `{}` như NULL và dựng lại từ `context_ids`.
    # Vô hại: lượt đó `context_ids` cũng rỗng (mọi tài liệu trong prompt đều có số).
    dinh_file = mode == "generate" and (bool(att_map_cu) or any(not f["deleted"] for f in files))
    ban_do: Optional[dict[str, int]] = (
        ban_do_so(luot_cu) if luot_cu else ({} if dinh_file else None)
    )
    # Số đã cấp TRƯỚC lượt này — mốc để thu hồi số cấp hụt ở dưới. `ban_do` bị sửa TẠI CHỖ.
    so_cu = set(ban_do or {})

    # Gán cite_index tại chỗ. Nguồn không có text, HOẶC quá xa câu hỏi, thì không có số ⇒ không vào
    # prompt ⇒ model không dẫn được. Cổng CHỈ áp ở đây; `/chat/search` không gọi hàm này nên đường
    # `evals/run.py` đang đo đứng yên tuyệt đối.
    # `san_so`: tài liệu kho mới không được lấy số mà file đính kèm đã giữ.
    co_text = gan_cite_index(ket["sources"], SAN_LIEN_QUAN, BIEN_LIEN_QUAN, ban_do,
                             san_so=max(att_map_cu.values(), default=0))
    trong_prompt = co_text          # ở mode='list' không dựng prompt ⇒ hai cái là một
    mang_sang: list[dict] = []
    nhac_lai: list[dict] = []
    khoi_nguon = ""
    att_map: Optional[dict[str, int]] = None   # bản đồ số file SAU lượt này; None = lượt không dính file
    khoi_dinh_kem = ""
    if mode == "generate":
        enforce(f"chatgen:{user['sub']}", 30, 3600)     # tầng 2: chặn request SINH (đắt hơn embed nhiều lần)
        # `if ban_do` chứ không `is not None`: bản đồ rỗng (lượt 1 của hội thoại có file) không có gì để mang
        # sang, khỏi tốn một lần acquire.
        if ban_do:
            async with get_pool().acquire() as conn:
                mang_sang, nhac_lai = await _nguon_cu(
                    conn, luot_cu, ban_do,
                    {s["id"] for s in co_text}, {s["id"] for s in ket["sources"]}, vec_lit,
                )
            # Thẻ nguồn cho tài liệu mang sang — nếu không thì `[^7]` là một chip không có thẻ nào để
            # trỏ tới. Nối SAU `gan_cite_index`: hàm đó quét `ket["sources"]` và sẽ xoá sạch số của
            # chúng rồi bắt chúng đi qua cổng liên quan của lượt này lần nữa.
            # `nhac_lai` CỐ Ý không vào đây: thẻ của chúng đã nằm ở lượt cũ trong cùng hội thoại, và
            # lượt này không có đoạn trích mới nào để khoe.
            ket["sources"].extend(mang_sang)
        khoi_nguon, trong_prompt = dung_khoi_nguon(co_text, mang_sang, nhac_lai)
        # 🚨 Ngân sách ký tự có thể cắt bớt phần đuôi của CẢ HAI hồ. Nguồn bị cắt PHẢI mất số: nó
        # không có trong prompt, nên model chưa từng đọc nó — để số lại là mời giao diện hiện một
        # trích dẫn bấm được trỏ vào tài liệu chưa ai đọc, và `context_ids` khai sai theo.
        # ⚠ So THEO DANH TÍNH, không theo lát cắt `co_text[len(trong_prompt):]`: từ 14/08/2026
        # `trong_prompt` còn chở cả nguồn mang sang nên nó THÔI là tiền tố của `co_text`.
        # 🚨 DUYỆT CẢ `mang_sang`, không riêng `co_text` (sửa 18/08/2026). Trần `TRAN_MANG_SANG` cắt
        # đuôi hồ mang sang, mà phần bị cắt KHÔNG rơi xuống `nhac_lai`: `_nguon_cu` loại theo cả
        # `mang_sang` chứ không theo phần đã lấy ⇒ nó vắng mặt trong lời nhắc dưới MỌI dạng, kể cả
        # thẻ danh tính rỗng. Bỏ sót nó ở đây là hiện một thẻ ĐÁNH SỐ cho tài liệu model không đọc
        # lấy một chữ ở lượt này, và làm lượt đọc lại lệch khỏi lượt đang chạy — xem khối 🚨 ở
        # `_dung_lai_nguon`, nơi hai đường chốt CÙNG một định nghĩa: có số = đã đọc chữ ở lượt đó.
        trong = {s["id"] for s in trong_prompt}
        for s in (*co_text, *mang_sang):
            if s["id"] in trong:
                continue
            s["cite_index"] = None
            # Số vừa cấp cho nó ở lượt NÀY thì thu hồi — chưa ai nhìn thấy, nên chưa có gì để giữ.
            # Số cấp từ lượt TRƯỚC thì tuyệt đối không đụng: đó là lời hứa cho cả hội thoại. Nguồn
            # mang sang LUÔN rơi vào vế sau (chúng sinh ra TỪ `ban_do`) nên nhánh pop không bao giờ
            # bắn cho chúng: mất số trên thẻ của lượt này, giữ nguyên số của cả cuộc.
            if ban_do is not None and s["id"] not in so_cu:
                ban_do.pop(s["id"], None)

        # Số file cấp SAU vòng thu hồi: số kho vừa bị thu hồi chưa ai thấy, file lấy lại nó cũng không trùng gì.
        # File đã có số mà lượt này không chở đoạn nào (không khớp câu hỏi, hoặc đã xoá) vẫn có thẻ RỖNG giữ số,
        # cùng luật tầng danh tính của tài liệu kho: `[^n]` đã nêu ở lượt trước không bao giờ thôi hợp lệ.
        if dinh_file:
            att_map = attachment_context.number_files(
                [f["attachment_id"] for f in file_doan], att_map_cu, ban_do
            )
            for f in file_doan:
                f["cite_index"] = att_map[f["attachment_id"]]
            co_doan = {f["attachment_id"] for f in file_doan}
            ten_file = {f["id"]: f["file_name"] for f in files}
            file_nhac_lai = [
                {"cite_index": so, "file_name": ten_file.get(fid) or "tài liệu đính kèm"}
                for fid, so in sorted(att_map.items(), key=lambda kv: kv[1]) if fid not in co_doan
            ]
            khoi_dinh_kem = build_attachment_block(file_doan, file_nhac_lai)

    # Lượt `list` không dựng lời nhắc ⇒ NULL. 'base' = lời nhắc giữ nguyên từng byte như trước khi có file.
    prompt_variant = None if mode != "generate" else ("dinh_kem" if khoi_dinh_kem else "base")
    # Đi riêng một trường chứ không trộn vào `notice`: `notice` là lời của truy hồi/trần, giao diện đặt chỗ khác.
    attachment_notice = " ".join(n for n in (
        attachment_context.processing_notice(files),
        attachment_context.budget_notice(files) if qua_han else None,
    ) if n) or None

    nen = {
        # Sinh id TỪ ĐÂY chứ không để DB tự cấp: nút 👍/👎 cần biết mình đang chấm lượt nào, mà dòng
        # log lại được INSERT trong `finally` — tức SAU khi event `done` đã bay đi. Không có id sinh
        # trước thì không có cách nào gắn phản hồi vào câu trả lời. Xem POST /chat/feedback.
        "id": uuid.uuid4(),
        "conversation_id": conv_id,
        # `query` giữ câu người dùng GÕ NGUYÊN VĂN — câu thật sự đi truy hồi nằm ở query_rewritten.
        "user_id": user["sub"], "query": q, "filters": ket["filters"],
        "relaxed": ket["relaxed"], "used_vector": ket["used_vector"], "mode": mode,
        "source_ids": [s["id"] for s in ket["sources"]],
        # `trong_prompt` chứ không phải `co_text`: cột này nghĩa là "model ĐÃ ĐỌC những tài liệu nào",
        # và `[^n]` đánh số 1-based TRÊN CHÍNH mảng này (xem `_NGUON_CU_SQL`). Ghi cả phần bị ngân
        # sách cắt là làm lệch cách đánh số của mọi lượt đọc lại về sau.
        "context_ids": [s["id"] for s in trong_prompt],
        # Snapshot CHỮ mà model đã đọc (migration 044). Cùng nguồn dữ liệu với `context_ids` ngay trên
        # — cột kia trả lời "tài liệu nào", cột này trả lời "đoạn nào của nó".
        #
        # Lưu NGUYÊN `s["chunks"]`, không map lại: `_mot_chunk` đã cắt `MAX_SNIPPET` TRƯỚC khi
        # `dung_khoi_nguon` đọc, nên nội dung ở đây CHÍNH LÀ nội dung đã vào prompt. Dựng một hình
        # dạng thứ hai chỉ để "lưu cho gọn" là tạo ra chỗ cho hai bản trôi lệch nhau.
        #
        # 🚨 `trong_prompt` chứ KHÔNG phải `ket["sources"]`. Ghi cả nguồn bị cổng liên quan chặn hoặc
        # bị ngân sách ký tự cắt là dựng lại đúng cái bẫy `cite_index` mồ côi mà nhóm G vừa chữa, lần
        # này ở tầng lưu trữ — nơi không có test nào chạy mỗi lượt để bắt nó.
        "context_chunks": {s["id"]: s["chunks"] for s in trong_prompt},
        # 🚨 RỘNG HƠN `context_ids`: chở cả tài liệu tầng DANH TÍNH — những đề model đã đọc ở lượt
        # trước, lượt này chỉ còn một thẻ <nguon> rỗng nhắc lại. Chúng không nằm trong `context_ids`
        # (model không đọc chữ nào của chúng ở lượt này) nhưng SỐ của chúng vẫn hợp lệ, nên phải có
        # mặt ở đây — nếu không thì lượt sau `ban_do_so` đọc thiếu và cấp lại số đó cho tài liệu khác.
        # None ở lượt không có bản đồ (hội thoại mới, hoặc lượt `list`) — xem migration 046.
        "cite_map": dict(ban_do) if ban_do is not None else None,
        "answer": None, "citations": [], "dropped": [],
        "model": None, "prompt_tokens": None, "output_tokens": None,
        "ttft_ms": None, "latency_ms": None,
        # Lượt bị trần chặn ĐƯỢC ĐÁNH DẤU ở cột `error` chứ không cần cột mới — cột này vốn đã mang
        # nghĩa "vì sao lượt này không trọn vẹn" (`client_disconnected` là tiền lệ). Đếm số lần trần
        # cắn: SELECT count(*) FROM chat_answers WHERE error LIKE 'budget:%'.
        # (Vẫn phân biệt được kể cả nếu ai đó xoá cột này: lượt hạ cấp có mode='list' NHƯNG
        #  used_vector=true, trong khi lượt `list` thật thì used_vector luôn false.)
        "error": f"budget:{qua_han}" if qua_han else None,
        # Vì sao có cột riêng chứ không suy từ `output_tokens == MAX_OUTPUT_TOKENS`: SAFETY /
        # RECITATION cũng dừng bất thường mà số token chẳng nói lên điều gì.
        "finish_reason": None,
        # `cau_khac` chứ KHÔNG phải `da_viet_lai`: cột này nghĩa là "câu đem đi tìm khác câu đã gõ",
        # và nó nuôi thẳng dòng hiển thị. Lượt chỉ đổi ô lọc thì câu không khác ⇒ NULL ⇒ giao diện
        # không hiện gì. `rewrite_status` bên cạnh vẫn ghi đủ để chẩn đoán.
        "query_rewritten": vl["query"] if cau_khac else None,
        "rewrite_status": vl["status"], "rewrite_ms": vl["ms"], "rewrite_slots": vl["slots"],
        "rewrite_prompt_tokens": vl["prompt_tokens"], "rewrite_output_tokens": vl["output_tokens"],
        # Hai dụng cụ ĐO của migration 045, không phải dữ liệu nghiệp vụ: cột đầu đếm model bịa bao
        # nhiêu, cột sau đếm người dùng còn phải tự sửa bao nhiêu. Cột sau gần như luôn rỗng nghĩa là
        # cổng xuất xứ đã đủ và không cần dựng hộp hỏi lại bộ lọc.
        "rewrite_bo_qua": vl["bo_cong"],
        "nguoi_bo_loc": bo_qua,
        # Cổng `Retrieve` của Self-RAG, dạng CHỈ GHI LẠI (migration 047). Model tự khai lượt này có
        # còn tìm tài liệu nữa không. 🚨 Đọc rồi ghi thẳng vào DB, KHÔNG dòng nào ở trên được dùng
        # nó: `mode` và `retrieve()` chạy y như khi chưa có cột này. Ngày nào cột này có thẩm quyền
        # thì đó là một đợt riêng, có baseline tầng sinh đi kèm — xem migration 047.
        "rewrite_can_tim": vl["can_tim"],
        # File đính kèm (migration 076). Snapshot CHỮ model đã đọc, theo đúng lý do của `context_chunks`: lịch
        # sử dựng lại từ đây, nên xử lý lại file (phiên bản mới) không viết lại quá khứ.
        "attachment_chunks": {
            f["attachment_id"]: {"extraction_id": f["extraction_id"], "chunks": f["chunks"]} for f in file_doan
        } or None,
        "attachment_cite_map": att_map,
        "prompt_variant": prompt_variant,
        # Ảnh chụp hạn mức lúc ĐẦU request (khoá `_` = nội bộ, KHÔNG phải cột `chat_answers` — `_ghi_log`
        # tự tách riêng, không đưa vào `_LOG_SQL`). Cần đúng bức tranh NÀY, không đọc lại DB, để phép
        # trừ kho ở `_ghi_log` khớp với con số đã hiện cho người dùng ở event `done` — xem `budget.cong_luot`.
        "_hm": hm,
    }

    async def gen():
        def line(ev: dict) -> str:
            return json.dumps(ev, ensure_ascii=False) + "\n"

        global _active_turns
        _active_turns += 1
        dang_chay = _active_turns      # số lượt đang chạy lúc lượt này BẮT ĐẦU, tính cả chính nó
        so_lan_thu = 0
        key_idx = None
        t0 = time.monotonic()
        manh: list[str] = []
        try:
            yield line({
                "type": "filters", "filters": ket["filters"], "relaxed": ket["relaxed"],
                "used_vector": ket["used_vector"], "semantic": ket["semantic"], "mode": mode,
                # {ten_mon, tong_mon, sau_loc, co_loc} — LUÔN là object từ 13/08/2026, nhưng ba khoá
                # đầu là null khi không lọc theo môn. Giao diện in ra cạnh chip bộ lọc — đây là kênh
                # THỨ HAI nói cho người dùng biết kho thật sự có bao nhiêu, độc lập với việc model có
                # nghe lời khối <pham_vi_tim_kiem> hay không. Chính vì độc lập nên nó mới đáng giá.
                "pham_vi": ket["pham_vi"],
                # null = câu đem đi tìm KHÔNG khác câu đã gõ (xem `cau_khac`), tức không có gì để
                # nói thêm. Đây là event ĐẦU TIÊN nên giao diện hiện được ngay phần nội dung đã ghép
                # để giải đại từ — câu hỏi tiếp mà truy hồi trượt thì người dùng phải thấy vì sao.
                "rewritten": vl["query"] if cau_khac else None,
                # null | "chung" | "nguoi". Đi kèm event ĐẦU TIÊN để giao diện dựng được băng thông
                # báo ngay, thay vì để người dùng ngồi chờ một dòng chữ không bao giờ tới.
                # ⚠ Không suy từ `mode == "list"`: câu thuần metadata cũng ra `list` mà chẳng có trần
                #   nào cắn cả — hai ca khác hẳn nhau và phải hiện khác nhau.
                "budget": qua_han,
                # Đi ở event ĐẦU TIÊN chứ không ở `done` (khác `answer_id`): người dùng ngắt giữa
                # chừng thì `done` không bao giờ tới, mà lượt dở vẫn đã được gắn vào hội thoại này —
                # giao diện phải biết ngay để lần hỏi sau còn gửi lại đúng id.
                "conversation_id": str(conv_id),
            })
            yield line({
                "type": "sources", "sources": ket["sources"],
                # Trần cắn thì lời giải thích của nó ĐÈ notice truy hồi: người dùng cần biết vì sao
                # không có câu trả lời trước đã, chuyện kho thiếu tài liệu môn nào tính sau.
                # `hm` đi kèm để phân biệt "hết sạch kho" với "chỉ hết SUẤT RÚT hôm nay" — hai câu khác
                # hẳn nhau, xem `budget.ly_do_nguoi_doc`.
                "notice": budget.ly_do_nguoi_doc(qua_han, hm) if qua_han else ket["notice"],
                # File đính kèm có đoạn trong lời nhắc lượt này (Plan B). Luôn có khoá, rỗng khi không có.
                "attachments": [
                    _the_file(f["attachment_id"], f["cite_index"], f["file_name"], False, f["chunks"])
                    for f in file_doan
                ],
                "attachment_notice": attachment_notice,
            })

            if mode == "generate":
                async for ev in stream_answer(
                    vl["query"], khoi_nguon,
                    [t.model_dump() for t in (body.history or [])],
                    query_goc=q if cau_khac else None,
                    pham_vi=ket["pham_vi"],
                    # Giữ `[^n]` trong lịch sử KHI VÀ CHỈ KHI lượt này có bản đồ số bền — lúc đó số cũ
                    # còn trỏ đúng tài liệu và tầng danh tính bảo đảm nó vẫn nằm trong <nguon>. Không
                    # có bản đồ thì tiền đề cũ còn nguyên và marker phải bị bóc — xem `bo_marker_cite`.
                    giu_marker=ban_do is not None,
                    khoi_dinh_kem=khoi_dinh_kem,
                ):
                    if ev["type"] == "_meta":
                        nen.update({k: ev[k] for k in
                                    ("model", "prompt_tokens", "output_tokens", "ttft_ms", "finish_reason")})
                        continue
                    if ev["type"] == "_model":
                        # Event NỘI BỘ, không đẩy ra client: chỉ để dòng log biết model nào đang chạy
                        # trong trường hợp người dùng ngắt trước khi có `_meta`. Mỗi lần thử phát đúng
                        # một event này ⇒ đếm nó là ra số lần thử cho `chat.turn`.
                        nen["model"] = ev["model"]
                        so_lan_thu += 1
                        key_idx = ev.get("key_idx")
                        continue
                    if ev["type"] == "delta":
                        manh.append(ev["text"])
                    elif ev["type"] == "error":
                        # Bắt cả lỗi do TẦNG SINH báo, không chỉ exception của route: ca hỏng phổ
                        # biến nhất là "AI quá tải", mà nó đi ra bằng event này — không ghi lại thì
                        # bảng log trắng đúng ở chỗ đáng đọc nhất.
                        nen["error"] = ev["message"]
                    yield line(ev)

                answer = "".join(manh)
                nen["answer"] = answer or None
                # TẬP số thật có trong lời nhắc — số bền không liền mạch nên một phép kiểm dải sẽ đóng dấu
                # hợp lệ cho mọi số ≤ max, tức mở lại đúng cửa bịa nguồn mà đánh số đóng sinh ra để bịt.
                # Tầng danh tính CÓ trong tập: model được nhắc lại `[^3]` cho ý nó đã nêu ở lượt trước.
                # Từ B4 luôn là tập, kể cả khi không có bản đồ: lúc đó số kho là 1..n nên tập trùng với dải cũ.
                # Mọi số file đều vào tập, kể cả file chỉ còn thẻ rỗng.
                hop_le = {s["cite_index"] for s in trong_prompt + nhac_lai if s["cite_index"] is not None}
                hop_le |= set((att_map or {}).values())
                nen["citations"], nen["dropped"] = tach_citation(answer, hop_le)

            yield line({
                "type": "done", "citations": nen["citations"], "dropped": nen["dropped"],
                "model": nen["model"],
                # Khoá để chấm 👍/👎 lượt này (POST /api/chat/feedback). Đi ở `done` vì tới đây câu
                # trả lời mới đủ để có ý kiến — và vì trước đó chưa chắc có gì để chấm.
                "answer_id": str(nen["id"]),
                # null ở mode="list" (không gọi model). "MAX_TOKENS" = câu trả lời BỊ CẮT ở trần
                # token — giao diện phải nói ra, vì tự nó nhìn không khác gì một câu viết xong.
                "finish_reason": nen["finish_reason"],
                "usage": {"prompt_tokens": nen["prompt_tokens"], "output_tokens": nen["output_tokens"],
                          "ttft_ms": nen["ttft_ms"]},
                # Hạn mức CÒN LẠI sau khi trừ chính lượt này — để thanh ở thanh bên khỏi phải hỏi
                # lại. 🚨 Cộng tại chỗ chứ không đọc lại DB: dòng sổ cái của lượt này mới được ghi ở
                # `finally` bên dưới, tức SAU dòng lệnh này. Xem `budget.cong_luot`.
                # Cộng đúng cặp cột mà `_DA_DUNG_SQL` cộng — cả bước sinh lẫn bước hiểu câu hỏi tiếp.
                "han_muc": budget.rut_gon(budget.cong_luot(
                    hm,
                    (nen["prompt_tokens"] or 0) + (nen["rewrite_prompt_tokens"] or 0),
                    (nen["output_tokens"] or 0) + (nen["rewrite_output_tokens"] or 0),
                )),
            })
        except asyncio.CancelledError:
            # Người dùng đóng tab / Ctrl-C giữa dòng. Giữ phần đã sinh được — đúng những lượt hỏng
            # nhất lại là những lượt đáng đọc lại nhất.
            # `or` chứ không gán đè: lượt bị trần chặn đã mang sẵn 'budget:…', mà lý do đó cụ thể hơn
            # — mất nó là mất luôn khả năng đếm xem trần cắn bao nhiêu lần.
            nen["error"] = nen["error"] or "client_disconnected"
            nen["answer"] = "".join(manh) or None
            raise
        except Exception as e:
            # Không raise: HTTP đã 200 và có thể đã đẩy byte đi rồi ⇒ raise chỉ tạo ra một stream
            # NDJSON cụt không lời giải thích. Phát `error` để client còn có event kết thúc tử tế;
            # nguyên nhân thật nằm ở log + cột chat_answers.error.
            logger.exception("chat.stream_failed: %s", e)
            nen["error"] = f"{type(e).__name__}: {e}"
            nen["answer"] = "".join(manh) or None
            yield line({"type": "error", "message": "Lỗi nội bộ khi trả lời."})
        finally:
            _active_turns -= 1
            nen["latency_ms"] = int((time.monotonic() - t0) * 1000)
            # Một dòng mỗi lượt, đủ để tách độ trễ theo từng chặng mà không phải mở DB. `-` = chặng đó
            # không chạy (câu thuần metadata không embed, lượt `list` không sinh); `rewrite_ms=0` = không
            # gọi model viết lại (câu đầu, hoặc lượt bị trần chặn). `total_ms` tính từ lúc vào endpoint,
            # còn `latency_ms` trong DB tính từ lúc bắt đầu stream. `attachments_used` = số file có đoạn
            # trong lời nhắc lượt này (không đếm thẻ rỗng).
            logger.info(
                "chat.turn conv=%s mode=%s rewrite_ms=%s embed_ms=%s retrieve_ms=%s ttft_ms=%s "
                "total_ms=%d model=%s key_idx=%s attempts=%d active_turns=%d attachments_used=%d "
                "prompt_variant=%s error=%s",
                conv_id, mode, vl["ms"],
                do_gio.get("embed_ms", "-"), do_gio["retrieve_ms"],
                nen["ttft_ms"] if nen["ttft_ms"] is not None else "-",
                int((time.monotonic() - t_vao) * 1000), nen["model"] or "-",
                key_idx if key_idx is not None else "-", so_lan_thu, dang_chay,
                len(file_doan), prompt_variant or "-",
                json.dumps(nen["error"][:80], ensure_ascii=False) if nen["error"] else "-",
            )
            # 🚨 Không `await _ghi_log(...)` trần: khi generator bị CANCEL, await trong finally lại
            # ăn ngay CancelledError và row không bao giờ được ghi. Tạo task rồi shield ⇒ dù ta bị
            # cắt ở đây, task vẫn chạy tiếp tới khi ghi xong.
            task = asyncio.create_task(_ghi_log(nen))
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.shield(task)

    return StreamingResponse(gen(), media_type="application/x-ndjson")


# ── Nhóm E: phản hồi 👍/👎 + số liệu trần chi tiêu ────────────────────────────────────────────────

# Trần chống phình, cùng số với `routes/documents.py` (autofill-feedback). CỐ Ý khai lại tại chỗ chứ
# không import: chat.py đã tránh import chéo từ documents.py một lần rồi (kéo cả PIL/drive/labeling
# vào router này chỉ để lấy vài hằng số) — xem chú thích ở `_DUAL_SELECT` đầu file.
MAX_FEEDBACK_REASONS = 30
MAX_FEEDBACK_REASON_LEN = 200
MAX_FEEDBACK_COMMENT_LEN = 2000


class ChatFeedbackBody(BaseModel):
    answer_id: str                 # lấy từ event `done`
    sentiment: str                 # 'up' | 'down'
    reasons: list[str] = []        # checklist điểm chưa tốt (chỉ 'down')
    comment: Optional[str] = None  # nhận xét tự do — đây mới là chỗ có tín hiệu thật


_FEEDBACK_SQL = """
INSERT INTO chat_feedback
  (id, answer_id, sentiment, reasons, comment, query, answer, source_ids, context_ids, model, created_by)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8::uuid[], $9::uuid[], $10, $11)
ON CONFLICT (answer_id, created_by) DO UPDATE SET
  sentiment  = EXCLUDED.sentiment,
  reasons    = EXCLUDED.reasons,
  comment    = EXCLUDED.comment,
  created_at = now()
RETURNING id
"""


@router.post("/feedback")
async def submit_chat_feedback(body: ChatFeedbackBody, user: dict = Depends(get_current_user)):
    """Chấm 👍/👎 một câu trả lời. Đổi ý được (upsert theo `answer_id` + người chấm).

    Backend TỰ ĐỌC nội dung câu trả lời từ `chat_answers` để snapshot — không nhận `answer` do client
    gửi lên. Cùng nguyên tắc với `documents.submit_autofill_feedback`, và ở đây còn thêm một lý do:
    dữ liệu này dùng để CHẨN ĐOÁN chất lượng model, mà client sửa được thì nó chẩn đoán chính client.

    Chỉ chấm được lượt của CHÍNH MÌNH (`user_id = $2`) — vừa là quyền riêng tư, vừa chặn việc dò id
    người khác để bơm 👎.

    404 khi không thấy dòng gốc: về lý thuyết có một khe đua vài mili-giây giữa lúc `done` bay đi và
    lúc `finally` ghi xong dòng log. Thực tế người đọc xong câu trả lời mới bấm nút, nên khe đó không
    với tới được; nếu có thì client chỉ cần bấm lại.
    """
    if body.sentiment not in ("up", "down"):
        raise HTTPException(400, "sentiment không hợp lệ.")
    try:
        answer_uuid = uuid.UUID(body.answer_id)
    except (ValueError, AttributeError, TypeError):
        raise HTTPException(400, "answer_id không hợp lệ.")

    enforce(f"chatfb:{user['sub']}", 120, 3600)

    reasons = [r.strip()[:MAX_FEEDBACK_REASON_LEN]
               for r in (body.reasons or []) if r and r.strip()][:MAX_FEEDBACK_REASONS]
    comment = (body.comment or "").strip()[:MAX_FEEDBACK_COMMENT_LEN] or None
    nguoi = uuid.UUID(user["sub"])

    async with get_pool().acquire() as conn:
        a = await conn.fetchrow(
            "SELECT query, answer, source_ids, context_ids, model "
            "FROM chat_answers WHERE id = $1 AND user_id = $2",
            answer_uuid, nguoi,
        )
        if not a:
            raise HTTPException(404, "Không tìm thấy câu trả lời này.")
        fb_id = await conn.fetchval(
            _FEEDBACK_SQL, uuid.uuid4(), answer_uuid, body.sentiment, reasons, comment,
            a["query"], a["answer"], a["source_ids"], a["context_ids"], a["model"], nguoi,
        )
    return {"ok": True, "id": str(fb_id)}


@router.get("/budget")
async def doc_budget(user: dict = Depends(require_admin)):
    """Trần chi tiêu hôm nay đã dùng tới đâu — dụng cụ vận hành, admin đọc.

    Không có endpoint này thì câu hỏi "100k có đúng không" mãi là phỏng đoán: trần được chọn từ số đo
    của 24 lượt admin nghiệm thu, mà sinh viên dùng khác hẳn. Đọc vài ngày rồi mới chỉnh hằng số.
    """
    async with get_pool().acquire() as conn:
        chung = await budget.da_dung(conn, None)
    return {
        "moc_dau_ngay": chung["moc"].isoformat(),
        "moc_dau_ky": budget.moc_dau_ky_hieu_luc().isoformat(),
        "mui_gio": budget.MUI_GIO,
        "da_dung": {"vao": chung["vao"], "ra": chung["ra"], "luot": chung["luot"]},
        "tran":    {"vao": budget.NGAN_SACH_CHUNG_VAO, "ra": budget.NGAN_SACH_CHUNG_RA},
        "con_lai": {"vao": max(0, budget.NGAN_SACH_CHUNG_VAO - chung["vao"]),
                    "ra":  max(0, budget.NGAN_SACH_CHUNG_RA  - chung["ra"])},
        # Từ 21/08/2026: trần cá nhân là MỘT số/KỲ (gộp vào+ra), không còn tách vao/ra theo ngày.
        "tran_moi_ky": budget.NGAN_SACH_NGUOI_KY,
    }


@router.get("/budget/me")
async def doc_han_muc_cua_toi(user: dict = Depends(get_current_user)):
    """Hạn mức CÒN LẠI của chính người đang hỏi — để thanh bên vẽ được thanh hạn mức.

    Cửa riêng chứ không nới quyền `GET /chat/budget`: cái kia trả token thô của TOÀN HỆ, là số liệu
    vận hành. Ở đây chỉ có 2 số của CHÍNH người này (xem `budget.rut_gon`).

    ⚠ CHỈ dùng cho lần NẠP TRANG. Sau mỗi lượt hỏi, con số mới đi kèm event `done` — gọi lại endpoint
    này ngay sau `done` là đua với `_ghi_log` và sẽ đọc phải sổ chưa có lượt vừa xong.

    `thong_bao_gan_day`: KHÁC hẳn `han_muc` — không phải "còn được bao nhiêu" mà là "vừa được cấp
    thêm bao nhiêu trong 12h qua" (xem `budget.thuong_gan_day`), để frontend hiện một thông báo mừng
    một lần lúc tải trang. Cố ý CHỈ có ở endpoint này, không có ở event `done`.
    """
    async with get_pool().acquire() as conn:
        han_muc = budget.rut_gon(await budget.tinh_han_muc(conn, user))
        thong_bao_gan_day = await budget.thuong_gan_day(conn, user["sub"])
    return {**han_muc, "thong_bao_gan_day": thong_bao_gan_day}


# ── Nhóm F1: hội thoại lưu vĩnh viễn ─────────────────────────────────────────────────────────────
# Cửa đọc/xoá mỏng; quy tắc và SQL nằm ở `app/conversations.py`. Phần DỰNG LẠI NGUỒN thì ở đây, cạnh
# `_source()` và `_DUAL_SELECT` — để `app/conversations.py` (tầng app) không phải import ngược từ
# tầng routes, và để đúng một định nghĩa "một nguồn trông như thế nào" tồn tại trong cả dự án.

# `WITH ORDINALITY` + `LEFT JOIN` đều BẮT BUỘC:
#   · `WHERE id = ANY($1)` sẽ MẤT THỨ HẠNG, mà thứ hạng chính là thông tin — `source_ids` được ghi
#     theo đúng thứ tự đã hiện cho người dùng, và `context_ids` thì `[^n]` đánh số 1-based TRÊN CHÍNH
#     mảng đó. Trả sai thứ tự là trích dẫn trỏ sai tài liệu, im lặng.
#   · `LEFT` để tài liệu đã bị gỡ vẫn còn một dòng giữ chỗ (`available=false`) thay vì biến mất và
#     đẩy các nguồn sau lên, làm lệch luôn cách đánh số.
# Metadata đọc TƯƠI từ `document_ocr` như mọi đường khác trong file này: admin sửa nhãn sau thì hội
# thoại cũ hiện nhãn đã sửa, không phải ảnh chụp lúc hỏi.
_NGUON_CU_SQL = f"""
SELECT t.ord,
       d.id, d.doc_type, d.file_name, d.description, d.image_path, d.url, d.uploaded_at,
       d.deleted_at,
       c.name AS course_name,
       c.code AS course_code_catalog,
       {_DUAL_SELECT},
       o.course_code, o.credits, o.confidence
FROM unnest($1::uuid[]) WITH ORDINALITY AS t(id, ord)
LEFT JOIN documents d    ON d.id = t.id
LEFT JOIN courses c      ON c.id = d.course_id
LEFT JOIN document_ocr o ON o.document_id = d.id
ORDER BY t.ord
"""


async def _dung_lai_nguon(
    conn,
    ids: list[str],
    context_ids: Optional[list[str]] = None,
    context_chunks: Optional[dict] = None,
    cite_map: Optional[dict] = None,
) -> list[dict]:
    """Dựng lại danh sách nguồn của một lượt CŨ từ `source_ids`.

    Hình dạng trả về = đúng hình dạng nguồn `match='metadata'` của lượt đang chạy, cộng thêm một khoá
    `available`. Nhờ vậy giao diện chỉ cần MỘT component thẻ nguồn cho cả lượt mới lẫn lượt đọc lại.

    **`cite_map` cho GIÁ TRỊ số, `context_ids` cho PHẠM VI — hai vai khác nhau, đừng gộp.** Từ
    14/08/2026 số trích dẫn BỀN theo hội thoại nên nó thôi là vị trí của bất cứ mảng nào (lượt 3 có
    thể mang số 2, 7, 9). Nhưng `cite_map` là bản đồ của CẢ CUỘC: nó chứa mọi tài liệu từng vào lời
    nhắc của BẤT KỲ lượt nào. Dán nguyên nó lên `source_ids` là trả số lại cho tài liệu mà lượt NÀY
    chỉ truy hồi được rồi bị cổng liên quan chặn.
    🚨 Đo thật 17/08/2026: lượt "xin chào" im lặng lúc hỏi (cổng chặn sạch 10/10, `context_ids` rỗng)
    nhưng mở lại thành "10 tài liệu (6 được trích dẫn)" — sáu tài liệu đó được dẫn ở các lượt TRƯỚC.
    Nhánh lùi (hàng ghi trước 046, `cite_map` NULL) vốn đã đúng vì nó chỉ đánh số trên `context_ids`;
    046 nới phạm vi trong im lặng. Nên lọc theo `context_ids` ở CẢ HAI nhánh, đúng một định nghĩa với
    đường đang chạy (xem `chat_answer`): có số ở một lượt = model đã ĐỌC CHỮ của nó ở lượt đó.
    Nhánh lùi là BẮT BUỘC, không phải nợ kỹ thuật: bỏ nó đi là mọi hội thoại cũ hiện sai số trong im
    lặng.
    🚨 Và `cite_index` nói chung là BẮT BUỘC: `answer` lưu trong DB còn nguyên marker `[^n]` và giao
    diện vẫn render chip. Phép lọc trên KHÔNG làm chip nào chết: mọi khoá `cite_map` đều đã từng nằm
    trong `context_ids` của một lượt nào đó (`chat_answer` thu hồi ngay số vừa cấp mà không vào được
    prompt), và `chat/nguonTaiLieu.ts::timMuc` tra trong danh sách nguồn đã gộp CẤP HỘI THOẠI nên chip
    tìm được mục của mình qua đúng lượt đã đọc tài liệu đó.

    **`chunks` lấy từ SNAPSHOT `context_chunks`** (migration 044), không truy vấn `document_chunks`.
    🚨 TỪ NHÓM G có `_CHUNKS_SQL` lấy chunk theo document_id — và đó vẫn KHÔNG phải đường đi được ở
    đây, kể cả khi nó rẻ hơn. Chunk HÔM NAY không phải chunk model đã đọc HÔM ĐÓ (corpus được chunk
    lại, admin sửa block, đề bị gỡ); hiện chúng dưới một câu trả lời cũ là nói dối về quá khứ. Chính
    lý do đó là lý do 044 tồn tại — đừng "tối ưu" nó thành một câu SELECT.

    Lượt trước 044 ⇒ `context_chunks` là None ⇒ `chunks: []`, đúng hành vi trước đợt này. Cố ý không
    backfill: không có nguồn dữ liệu nào dựng lại được ngữ cảnh cũ cho ĐÚNG.

    ⚠ Tài liệu đã bị gỡ (`available: false`) VẪN hiện đoạn trích từ snapshot. Đó là bản ghi của thứ
    người dùng đã đọc, chỉ hiện cho chính họ trong hội thoại của chính họ; giấu đi là để câu trả lời
    cũ mất căn cứ mà không nói lý do.
    """
    if not ids:
        return []
    # `cite_map` cho GIÁ TRỊ số, `context_ids` cho PHẠM VI — xem docstring. Không có `cite_map` thì
    # `[^n]` là vị trí 1-based trên `context_ids` (nghĩa cũ, trước migration 046).
    trong_luot = set(context_ids or [])
    vi_tri = (
        {str(doc): int(so) for doc, so in cite_map.items() if str(doc) in trong_luot} if cite_map
        else {cid: i + 1 for i, cid in enumerate(context_ids or [])}
    )
    doan = context_chunks or {}
    rows = await conn.fetch(_NGUON_CU_SQL, [uuid.UUID(i) for i in ids])
    ra: list[dict] = []
    for r in rows:
        if r["id"] is None:
            # Tài liệu bị xoá CỨNG (hiếm — đường xoá của người dùng là xoá mềm). Không dựng được gì
            # ngoài cái id, nhưng vẫn phải giữ chỗ để thứ hạng và cách đánh số không xô lệch.
            # ⚠ Vẫn phải nhận cite_index/chunks: chính cái thẻ giữ chỗ này mà mất số thì `[^n]` trỏ
            # vào nó thành cú bấm chết, tức đúng lỗi đang đi chữa.
            ra.append({"id": ids[len(ra)], "available": False, "file_name": None,
                       "course": {"name": None, "code": None}, "ocr": None,
                       "match": "metadata", "score": None,
                       "doc_type": None, "description": None, "image_url": None,
                       "url": None, "uploaded_at": None})
        else:
            ra.append(_source(r, "metadata", co_diem=False))
            ra[-1]["available"] = r["deleted_at"] is None
        s = ra[-1]
        s["cite_index"] = vi_tri.get(s["id"])
        s["chunks"] = doan.get(s["id"], [])
    return ra


@router.get("/conversations")
async def liet_ke_hoi_thoai(
    limit: int = conversations.MAX_DANH_SACH,
    before: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    """Hội thoại của CHÍNH MÌNH, mới nhất trước. `before` = mốc `luot_cuoi` của trang trước.

    `pinned` (nhóm "Đã ghim") chỉ đi kèm TRANG ĐẦU; các trang sau trả `[]`. Cuộc ghim vẫn có mặt cả trong
    `conversations` nếu rơi vào trang đó — xem `conversations.da_ghim` vì sao hai danh sách đi riêng.
    """
    enforce(f"chatconv:{user['sub']}", 300, 3600)
    moc = None
    if before:
        try:
            moc = datetime.fromisoformat(before)
        except ValueError:
            raise HTTPException(400, "before không hợp lệ.")
    async with get_pool().acquire() as conn:
        ds = await conversations.danh_sach(conn, user["sub"], limit, moc)
        ghim = await conversations.da_ghim(conn, user["sub"]) if moc is None else []
    return {"conversations": ds, "pinned": ghim}


class SuaHoiThoaiBody(BaseModel):
    title: Optional[str] = None     # None = không đổi tên
    pinned: Optional[bool] = None   # True ghim, False bỏ ghim, None không đụng


@router.patch("/conversations/{conv_id}")
async def sua_hoi_thoai(conv_id: str, body: SuaHoiThoaiBody, user: dict = Depends(get_current_user)):
    """Đổi tên và/hoặc ghim, bỏ ghim hội thoại của CHÍNH MÌNH → `{"conversation": dòng mới}`.

    404 cùng các ca với `doc_hoi_thoai`, cộng hội thoại rỗng (danh sách không hiện thì không sửa được).
    Cùng xô giới hạn tần suất với ba đường hội thoại kia.
    """
    enforce(f"chatconv:{user['sub']}", 300, 3600)
    if body.title is None and body.pinned is None:
        raise HTTPException(400, "Không có gì để sửa.")
    ten = None
    if body.title is not None:
        ten = conversations.chuan_hoa_ten(body.title)
        if ten is None:
            raise HTTPException(400, f"Tên hội thoại phải có 1–{conversations.MAX_TITLE} ký tự.")
    async with get_pool().acquire() as conn:
        try:
            dong = await conversations.sua(conn, conv_id, user["sub"], title=ten, pinned=body.pinned)
        except conversations.HetChoGhim:
            raise HTTPException(
                409, f"Đã ghim đủ {conversations.MAX_GHIM} hội thoại — bỏ ghim một cuộc khác trước."
            )
    if dong is None:
        raise HTTPException(404, "Không tìm thấy hội thoại.")
    return {"conversation": dong}


@router.get("/conversations/{conv_id}")
async def doc_hoi_thoai(conv_id: str, user: dict = Depends(get_current_user)):
    """Đọc lại một hội thoại: các lượt theo thứ tự thời gian, nguồn đã dựng lại.

    Không phải của mình / đã xoá mềm / id rác ⇒ **404**, không phân biệt được từ bên ngoài.
    """
    enforce(f"chatconv:{user['sub']}", 300, 3600)
    async with get_pool().acquire() as conn:
        cid = await conversations.kiem_chu(conn, conv_id, user["sub"])
        if cid is None:
            raise HTTPException(404, "Không tìm thấy hội thoại.")
        luot = await conversations.luot_cua(conn, cid, user["sub"])
        # Một truy vấn nguồn MỖI LƯỢT (N+1). Cố ý chưa gom: trần chi tiêu cho ~4-8 lượt sinh/người/
        # ngày nên một hội thoại thực tế có 20-30 lượt, và cả vòng lặp này chạy trên MỘT connection đã
        # cầm sẵn. `MAX_LUOT = 200` là chốt chặn cho ca bất thường, không phải kích thước để tối ưu.
        #
        # `da_gap` suy ra cờ `mang_sang` mà lượt ĐANG CHẠY gắn cho từng nguồn: một tài liệu đã xuất
        # hiện ở lượt TRƯỚC của cùng hội thoại thì lượt này là mang sang. Suy tại đây chứ không lưu
        # thêm cột — vòng lặp vốn đã đi qua các lượt theo đúng thứ tự thời gian, nên phép suy này
        # chính xác và miễn phí. Không có nó thì lượt đọc lại mất nhãn "từ lượt trước" mà lượt đang
        # chạy có, tức hai chế độ hiện khác nhau — đúng kiểu lệch mà F2b đã đi chữa.
        da_gap: set[str] = set()
        for l in luot:
            l["sources"] = await _dung_lai_nguon(
                conn, l["source_ids"], l["context_ids"], l.pop("context_chunks"),
                l.pop("cite_map"),
            )
            for s in l["sources"]:
                if s["id"] in da_gap:
                    s["mang_sang"] = True
            da_gap.update(l["context_ids"])

        # File đính kèm (Plan B): dựng từ SNAPSHOT `attachment_chunks` của từng lượt, số lấy từ bản đồ CỦA LƯỢT
        # ĐÓ — xử lý lại file không đổi lịch sử. Bảng file chỉ cho tên và cờ đã xoá, một câu cho cả hội thoại.
        ids_file = {fid for l in luot for fid in (l["attachment_chunks"] or {})}
        file_rows = {}
        if ids_file:
            file_rows = {
                str(r["id"]): r for r in await conn.fetch(
                    "SELECT id, file_name, deleted_at FROM chat_attachments WHERE id = ANY($1::uuid[])",
                    [uuid.UUID(i) for i in ids_file],
                )
            }
    for l in luot:
        snap = l.pop("attachment_chunks") or {}
        so = l.pop("attachment_cite_map") or {}
        the = []
        for fid, v in snap.items():
            r = file_rows.get(fid)
            the.append(_the_file(fid, so.get(fid), r["file_name"] if r else None,
                                 r is None or r["deleted_at"] is not None, v.get("chunks") or []))
        # jsonb không giữ thứ tự khoá ⇒ xếp theo số, tức thứ tự file lần đầu vào hội thoại.
        l["attachment_sources"] = sorted(the, key=lambda t: t["cite_index"] or 0)
    return {"id": conv_id, "turns": luot}


@router.delete("/conversations/{conv_id}")
async def xoa_hoi_thoai(conv_id: str, user: dict = Depends(get_current_user)):
    """Xoá hội thoại khỏi tầm mắt người dùng — XOÁ MỀM.

    🚨 KHÔNG đụng một dòng `chat_answers` nào, và đừng bao giờ đổi ý về điều đó. Sổ cái đó CHÍNH LÀ
    trần chi tiêu (`app/budget.py`): xoá dòng ⇒ hỏi tới khi chạm trần → xoá hội thoại → sổ cái về 0 →
    hỏi tiếp, vô hạn. Xem khối 🚨 ở đầu `app/conversations.py` và migration 043.
    """
    enforce(f"chatconv:{user['sub']}", 300, 3600)
    async with get_pool().acquire() as conn:
        if not await conversations.xoa_mem(conn, conv_id, user["sub"]):
            raise HTTPException(404, "Không tìm thấy hội thoại.")
    return {"ok": True}
