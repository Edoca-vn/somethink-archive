"""
Tín hiệu "đề có header nhận diện được trường không" — chặn spam đề trường khác / đề chép tay không có
tiêu đề để lấy quota chatbot (điểm đóng góp CHƯA làm ở lượt này — chỉ tính + gắn cờ, xem
migrations/local_054_exam_school_signal.sql, app/ocr_trigger.py::claim_and_run).

So khớp CHUỖI KÝ TỰ (difflib.SequenceMatcher containment), KHÔNG dùng LLM — cùng lý do đã chọn cho
app/dedup.py: rẻ, xác định, không lặp lại thất bại "gọi Gemini xong crash/tốn quota" của
content_numbers_ocr cũ.

Vùng so khớp CHỈ giới hạn ở block header "tự nhiên" của MinerU (app/blocks.py::is_natural_header) —
KHÔNG quét toàn văn. Lý do: câu hỏi trong thân đề thi thoải mái nhắc "Trường Đại học X có 500 sinh
viên..." — nếu quét cả nội dung thì những câu hỏi kiểu đó bị hiểu nhầm thành header trường khác.
Ngoại lệ DUY NHẤT là cửa sổ dự phòng ở _fallback_header_text() — xem docstring hàm đó.

So bằng SUBSTRING cứng đã thử VÀ THẤT BẠI: đo trên 100 đề thật (08/2026), lỗi OCR nhẹ
("NHIÊN"→"NIHÊN", "KHOA"→"KHOL") làm anchor cứng trượt, rơi xuống nhánh "trường khác" — 2/2 ca đo được
đều là ĐỀ HUS THẬT bị gắn nhầm, đúng kiểu lỗi đã giết ocr_fingerprint trước đây (tín hiệu mềm gắn nhầm
lên nội dung thật vì OCR nhiễu). Containment ratio (difflib) chịu lỗi 1-2 ký tự tốt hơn nhiều: đo lại
cùng 100 đề → hus=73, other=0, unclear=27, không còn false positive nào.

── Đợt 7 (28/08/2026): HAI lỗi phải sửa CÙNG NHAU ───────────────────────────────────────────────
Khởi từ một ca thật: đề có masthead "TRƯỜNG ĐẠI HỌC KHOA HỌC TỰ NHIÊN" in rõ ở đầu trang mà vẫn ra
'unclear'. Hai nguyên nhân độc lập, và vá một cái mà bỏ cái kia thì TỆ HƠN là không vá gì:

1. CỬA SỔ. MinerU không phải lúc nào cũng gắn nhãn header cho masthead — masthead hai cột (tên trường
   trái / tên đề phải) thường tụt hết xuống type='text' không text_level. Đo: 16/101 đề đã OCR không
   có MỘT block header tự nhiên nào, tức bộ so khớp CHƯA TỪNG CHẠY trên chúng. Vá bằng cửa sổ dự
   phòng (FALLBACK_BLOCK_COUNT).

2. PHÉP ĐO. `_containment` cũ cộng MỌI đoạn khớp của SequenceMatcher, kể cả đoạn dài 1 ký tự. Với
   anchor ngắn (17 ký tự) so văn bản tiếng Việt đủ dài, vụn trùng ngẫu nhiên cộng lại gần như LUÔN đạt
   1.0. Đo trên văn xuôi thân đề (không phải header): 1 block → trung vị 0.696, 47/98 mẫu vượt 0.75;
   10 block → 101/101 mẫu vượt. Nói cách khác điểm số cũ chỉ có nghĩa NHỜ cửa sổ đang rất hẹp — nới
   cửa sổ mà giữ phép đo là biến nó thành sinh số ngẫu nhiên. Kiểm bằng mắt: nếu chỉ nới cửa sổ thì
   3/13 ca "cứu được" là NHIỄU THUẦN, ví dụ "-1: Một máy bay có 4 bộ phận A, B, C, D..." đạt tròn
   1.000. Vá bằng MIN_MATCH_RUN.

Lỗi (2) ĐANG gây hại chứ không chỉ là rủi ro tương lai: 1 trong 73 đề mang nhãn 'hus' là dương tính
giả sẵn — header thật của nó là "Mã môn học: MAT1091 ĐỀ THI KẾT THÚC HỌC KỲ I ... Môn thi: Giải tích
1", không có chữ "trường" nào, ăn 0.826 hoàn toàn bằng vụn ký tự. Sau đợt này nó về 0.391.

Tổng kết đo (101 đề): trước hus=73/other=0/unclear=28 → sau hus=83/other=0/unclear=18.

app/dedup.py KHÔNG dính lỗi (2) — nó dùng Jaccard trên 8-shingle TỪ, phép đo khác hẳn.
"""

import json
import re
from difflib import SequenceMatcher
from typing import Optional

import asyncpg

from .blocks import block_text, is_natural_header
from .dedup import normalize_for_match

# Chuẩn hoá qua normalize_for_match (bỏ dấu, lowercase, bóc noise markdown) — TÁI DÙNG, không viết lại.
HUS_ANCHORS = [
    "truong dai hoc khoa hoc tu nhien",
    "khoa hoc tu nhien",
    "dai hoc quoc gia ha noi",
]

# "Trường/Đại học/Học viện + tên riêng" — CHỈ xét khi HUS_ANCHORS đã trượt (xem classify_school).
_OTHER_SCHOOL_RE = re.compile(r"\b(truong|hoc vien)\s+\S+|\bdai hoc\s+\S+")

# Đoạn khớp NGẮN HƠN ngần này bị coi là trùng ngẫu nhiên, không được tính điểm — xem mục "Đợt 7" ở
# module docstring. Đây là thứ giữ cho điểm số còn nghĩa khi vùng quét rộng ra; hạ nó về 1 là quay lại
# đúng phép đo đã cấp tròn 1.000 cho "-1: Một máy bay có 4 bộ phận A, B, C, D...".
MIN_MATCH_RUN = 4

# GIỮ NGUYÊN 0.75 qua Đợt 7 — đã thử hạ và ĐO THẤY SAI. Corpus không giúp chọn ngưỡng: nó có 0 đề
# trường khác, nên phải dựng tập âm bằng tên các trường VN khác (đo 28/08/2026, MIN_MATCH_RUN=4):
#     dương thấp nhất  0.765  "TRƯỜNG ĐH KHOA HỌC TỰ NIHÊN"  (lỗi OCR THẬT, đang khoá trong test)
#     âm cao nhất      0.750  "TRƯỜNG ĐẠI HỌC KHOA HỌC XÃ HỘI VÀ NHÂN VĂN"
#     rồi mới tới      0.696  Bách Khoa HN  ·  0.652  Sư phạm HN / Y HN / Xây dựng HN
# Dải trống chỉ rộng 0.015 ⇒ ngưỡng gần như bị ghim. Hạ xuống 0.65 kéo Bách Khoa/Sư phạm/Y vào 'hus';
# nâng lên 0.76 đẩy ca lỗi OCR thật ra ngoài. Dải hẹp là do BẢN THÂN anchor: HUS và KHXH&NV dùng chung
# 24 ký tự đầu, không ngưỡng nào tách được hai cái tên đó.
#
# Ngưỡng không đổi nhưng chiều này VẪN tốt lên rõ nhờ MIN_MATCH_RUN: cùng tập âm, phép đo CŨ cho
# KHXH&NV 0.875, Sư phạm HN 0.783, Bách Khoa HN 0.750 — BA trường thật bị gắn 'hus'. Nay chỉ còn
# KHXH&NV nằm sát vạch.
#
# HẠN CHẾ đã biết, KHÔNG sửa ở đợt này: tên nào CHỨA nguyên một anchor thì mọi ngưỡng đều bó tay —
# "ĐH KHOA HỌC TỰ NHIÊN TP HỒ CHÍ MINH" và "ĐHQGHN - TRƯỜNG ĐH CÔNG NGHỆ" đều đạt 1.000. Đó là vấn đề
# THIẾT KẾ ANCHOR (HUS_ANCHORS ở trên), không phải vấn đề ngưỡng.
MATCH_THRESHOLD = 0.75

# Số block đầu tài liệu được đọc khi MinerU không gắn nhãn header cho block nào (xem
# _fallback_header_text). 2 vì masthead hai cột hay bị tách làm đôi: tên trường một block, tên đề một
# block. Đo: 3 cho kết quả Y HỆT 2 ⇒ chọn cửa sổ hẹp hơn.
FALLBACK_BLOCK_COUNT = 2

SNIPPET_MAX_LEN = 300


def _containment(anchor: str, text: str) -> float:
    """Tỉ lệ ký tự của `anchor` khớp được TRONG `text` (không đối xứng — text thường dài hơn anchor
    nhiều vì còn lẫn tên môn/năm học/ngày tháng). difflib.SequenceMatcher: chuẩn Python, không thêm
    dependency, đủ chịu lỗi OCR 1-2 ký tự (khác substring cứng, xem module docstring).

    CHỈ cộng đoạn khớp dài >= MIN_MATCH_RUN. Một mẩu trùng 1-2 ký tự không phải bằng chứng về tên
    trường — nó là thứ MỌI văn bản tiếng Việt đủ dài đều có sẵn, và cộng dồn chúng lại là cách điểm số
    cũ đạt 1.000 trên văn xuôi không liên quan. Số đo ở mục "Đợt 7" của module docstring."""
    if not text:
        return 0.0
    sm = SequenceMatcher(None, anchor, text, autojunk=False)
    matched = sum(block.size for block in sm.get_matching_blocks() if block.size >= MIN_MATCH_RUN)
    return matched / len(anchor)


def _extract_header_text(blocks: list) -> str:
    """Nối text của MỌI block header 'tự nhiên' trong tài liệu (không giới hạn N block đầu — MinerU có
    thể xếp header lặp ở nhiều vị trí, không chỉ đầu trang 1; đo thật cho thấy giới hạn 12 block đầu bỏ
    sót nhiều case)."""
    parts = [block_text(b) for b in blocks if is_natural_header(b)]
    return " ".join(p for p in parts if p.strip())


def _fallback_header_text(blocks: list) -> str:
    """Vùng quét DỰ PHÒNG: text của FALLBACK_BLOCK_COUNT block ĐẦU tài liệu.

    Chỉ dùng khi _extract_header_text() ra rỗng, tức MinerU không gắn nhãn header cho block nào —
    masthead vẫn nằm nguyên đó, chỉ bị xếp là type='text' không text_level. Đo 28/08/2026: 16/101 đề
    đã OCR rơi vào cảnh này (masthead hai cột thường bị vậy), và 11 trong số đó có tên trường nằm ngay
    2 block đầu.

    🚨 KHÔNG được gọi khi ĐÃ có header thật. Đó là thứ giữ lời hứa ở đầu module (không quét thân đề):
    đề nào có header thì header đó là câu trả lời cuối cùng, kể cả khi nó không nêu trường nào."""
    return " ".join(p for p in (block_text(b) for b in blocks[:FALLBACK_BLOCK_COUNT]) if p.strip())


async def classify_school(
    conn: asyncpg.Connection, document_id
) -> Optional[tuple[str, Optional[float], Optional[str]]]:
    """→ (school_match, score, snippet) hoặc None nếu chưa đủ điều kiện xét (không phải 'exam', hoặc
    chưa OCR xong). KHÁC dedup.find_best_duplicate: None ở đây CHỈ nghĩa "chưa xét được" — một khi đã
    xét thì LUÔN trả 1 trong 3 nhãn thật ('hus'/'other'/'unclear'), 'unclear' KHÔNG phải None vì bản
    thân "không thấy header" là một kết luận có ý nghĩa (không phải "chưa tính")."""
    row = await conn.fetchrow(
        """
        SELECT dc.blocks
          FROM documents d
          JOIN document_content dc ON dc.document_id = d.id
         WHERE d.id = $1 AND d.doc_type = 'exam' AND d.content_ocr_status = 'done'
        """,
        document_id,
    )
    if row is None:
        return None

    blocks = json.loads(row["blocks"])
    header_text = _extract_header_text(blocks)
    if not normalize_for_match(header_text).strip():
        header_text = _fallback_header_text(blocks)
    norm = normalize_for_match(header_text)
    if not norm.strip():
        return "unclear", None, None

    snippet = header_text.strip()[:SNIPPET_MAX_LEN]
    best = max(_containment(a, norm) for a in HUS_ANCHORS)
    if best >= MATCH_THRESHOLD:
        return "hus", best, snippet
    if _OTHER_SCHOOL_RE.search(norm):
        return "other", best, snippet
    return "unclear", best, snippet


async def record_school_check(conn: asyncpg.Connection, document_id) -> None:
    """UPSERT vào document_ocr — cùng lý do cluster_document (dedup.py) dùng ON CONFLICT: row
    document_ocr có thể chưa tồn tại (auto-label Gemini lúc upload có thể đã lỗi/bỏ qua)."""
    result = await classify_school(conn, document_id)
    if result is None:
        return
    school_match, score, snippet = result
    await conn.execute(
        """
        INSERT INTO document_ocr (document_id, school_match, school_match_score, school_header_snippet)
        VALUES ($1, $2, $3, $4)
        ON CONFLICT (document_id) DO UPDATE SET
          school_match           = EXCLUDED.school_match,
          school_match_score     = EXCLUDED.school_match_score,
          school_header_snippet  = EXCLUDED.school_header_snippet
        """,
        document_id, school_match, score, snippet,
    )
