"""
Hiểu câu hỏi (GĐ1b) — tách bộ lọc metadata khỏi câu hỏi tự nhiên bằng LUẬT CỨNG, KHÔNG gọi AI.

docs/RAG.md §5.1 dự kiến dùng Gemini structured-output; đo dữ liệu thật 07/2026 cho thấy là thừa:
từ vựng đóng hết (exam_type chỉ 2 giá trị, năm học 6 giá trị, học kỳ 3), và ánh xạ TÊN MÔN → khoá
gộp là một HÀM SẠCH (đo: 0 dòng nhập nhằng trên 215 môn — 'Giải tích 1' = MAT1041+MAT2302 đều về
`g-gt1`, 'Tối ưu hóa' = MAT2407+MAT3601 đều về `g-toiuu`). Luật cứng vì thế: miễn phí, ~0ms, không
rủi ro 503, và soi/hồi-quy được bằng `scripts/check_query_parse.py`.

⚠ Từ khi nạp đủ 8 khoa (10/10/2026), "hàm sạch" không còn đúng tuyệt đối: 39 tên môn thuộc ≥ 2 khoá ở các
khoa khác nhau ("môn sinh đôi", vd "Học máy" = mat3533 của Toán + phy3638 của Vật lí). Tên sinh đôi giờ
lọc theo MỌI khoá cùng tên (`ParsedQuery.course_keys`); khoa người hỏi chỉ quyết thứ tự (`uu_tien_khoa`).

Đầu ra `ParsedQuery` gồm 5 bộ lọc + phần dư ngữ nghĩa. Router (`routes/chat.py`) dùng nó để chọn
kênh: có bộ lọc môn → kênh metadata (SQL trên TOÀN thư viện); có phần dư → kênh vector.
"""

import dataclasses
import logging
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Iterable, Optional

logger = logging.getLogger("app.query_parse")

# ── Chuẩn hoá ────────────────────────────────────────────────────────────────────────────────────

def norm_q(s: str) -> str:
    """Bỏ dấu tiếng Việt, đ→d, lowercase, gộp `y↔i`, gộp khoảng trắng. Giữ NGUYÊN dấu câu
    (regex năm học cần dấu '-', tokenizer tự bỏ dấu câu sau).

    ⚠ CỐ Ý KHÔNG dùng `labeling.py::norm_text`: hàm đó nuôi `fingerprint()` và kết quả đang được
    LƯU xuống `document_ocr.ocr_fingerprint` — thêm bước gộp `y↔i` vào đó sẽ vô hiệu toàn bộ
    fingerprint cũ. Bản này port từ FE (`courseMatch.ts::norm`), nơi đã có sẵn bước gộp `y↔i`.
    Gộp `y↔i` xử lý luôn kỳ/kì, lý/lí, quy/qui ở CẢ HAI phía (câu hỏi và danh mục môn)."""
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = s.replace("đ", "d").replace("Đ", "D")
    return " ".join(s.lower().replace("y", "i").split())


_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokens(s: str) -> list[str]:
    return _TOKEN_RE.findall(s)


# Từ đệm không mang thông tin — loại khi tính "số token có nghĩa" và khi dựng phần dư ngữ nghĩa.
# (đã qua norm_q: "của"→"cua", "về"→"ve", "gì"→"gi"…)
_STOPWORDS = {
    "de", "thi", "bai", "tai", "lieu", "cho", "minh", "toi", "tim", "kiem", "co", "khong", "nao",
    "cua", "ve", "gi", "va", "hai", "mot", "la", "the", "nay", "do", "ma", "voi", "trong", "o",
    "xin", "giup", "muon", "can", "hoi", "vui", "long", "a", "ah", "nhe", "nhi", "hay",
}

# Cụm chỉ rõ Ý ĐỊNH TÌM TÀI LIỆU. KHÔNG dùng token "de" đơn lẻ: "để" cũng chuẩn hoá thành "de",
# nên "để tính đạo hàm" sẽ bị hiểu nhầm là hỏi đề thi.
_DOC_WORDS = ("de thi", "de kiem tra", "de cuong", "de so", "bo de", "tai lieu", "bai thi",
              "dap an", "giao trinh", "slide", "bai kiem tra", "ma de")


# ── Danh mục môn ─────────────────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class CourseEntry:
    key: str        # khoá gộp COALESCE(sync_group, id) — đúng thứ nằm trong document_chunks.course_id
    name: str       # tên hiển thị
    code: str       # mã danh mục (courses.code)
    tokens: tuple[str, ...]
    faculties: tuple[str, ...] = ()  # mọi khoa có học môn (course_faculties) — chỉ dùng cho môn sinh đôi


@dataclass
class Catalog:
    by_len: list[CourseEntry] = field(default_factory=list)  # sắp theo SỐ TOKEN GIẢM DẦN
    by_code: dict[str, CourseEntry] = field(default_factory=dict)  # mã đã norm_q → môn
    # MÔN SINH ĐÔI: dãy token tên → một mục cho MỖI khoá gộp, khi cùng một tên thuộc ≥ 2 khoá (vd "Học
    # máy" = mat3533 của Toán và phy3638 của Vật lí). Sắp theo khoá để kết quả không phụ thuộc thứ tự
    # dòng DB; `faculties` của mỗi mục là hợp các dòng cùng khoá.
    twins: dict[tuple[str, ...], tuple[CourseEntry, ...]] = field(default_factory=dict)


def build_catalog(rows: Iterable) -> Catalog:
    """Dựng chỉ mục tra cứu từ các dòng `courses` (Record của asyncpg hoặc dict — để script tự kiểm
    chạy được không cần DB). Mỗi dòng cần: code, name, key; `faculties` (danh sách khoa học môn) là
    tuỳ chọn, vắng thì coi như rỗng."""
    entries: list[CourseEntry] = []
    by_code: dict[str, CourseEntry] = {}
    for r in rows:
        name = (r["name"] or "").strip()
        code = (r["code"] or "").strip()
        key = r["key"]
        if not name or not key:
            continue
        faculties = tuple(sorted(r.get("faculties") or ()))
        e = CourseEntry(key=key, name=name, code=code, tokens=tuple(_tokens(norm_q(name))),
                        faculties=faculties)
        if e.tokens:
            entries.append(e)
        if code:
            by_code.setdefault(norm_q(code), e)
    # Tên DÀI nhất khớp trước, để 'Giải tích 1 (KHMT/KHDL)' thắng 'Giải tích 1' khi câu hỏi nêu đủ.
    # Khoá + mã ở cuối chỉ để phá hoà cho cố định (hai mã cùng tên), không đổi thứ tự tên.
    entries.sort(key=lambda e: (-len(e.tokens), e.name, e.key, e.code))
    return Catalog(by_len=entries, by_code=by_code, twins=_build_twins(entries))


def _build_twins(entries: list[CourseEntry]) -> dict[tuple[str, ...], tuple[CourseEntry, ...]]:
    theo_ten: dict[tuple[str, ...], dict[str, CourseEntry]] = {}
    for e in entries:
        theo_khoa = theo_ten.setdefault(e.tokens, {})
        cu = theo_khoa.get(e.key)
        if cu is None:
            theo_khoa[e.key] = e
        else:
            # Hai mã cùng khoá gộp (bí danh): giữ mục đầu, gộp khoa của cả hai.
            gop = tuple(sorted(set(cu.faculties) | set(e.faculties)))
            theo_khoa[e.key] = dataclasses.replace(cu, faculties=gop)
    return {
        tokens: tuple(theo_khoa[k] for k in sorted(theo_khoa))
        for tokens, theo_khoa in theo_ten.items()
        if len(theo_khoa) > 1
    }


_CATALOG: Optional[Catalog] = None


async def load_catalog(conn) -> Catalog:
    """Nạp danh mục môn MỘT LẦN cho cả tiến trình rồi cache vĩnh viễn (không TTL).

    An toàn vì `courses` chỉ thay đổi qua migration — không có endpoint nào ghi vào bảng này
    (`routes/catalog.py` chỉ có GET). ⇒ Đổi danh mục môn thì phải RESTART backend.

    Bỏ môn thuộc khoa ẩn (section 'an', migration 089): môn đó không có chunk nào, khớp câu hỏi vào
    nó là lọc sạch kết quả mà không báo lỗi."""
    global _CATALOG
    if _CATALOG is None:
        rows = await conn.fetch(
            "SELECT c.code, c.name, COALESCE(c.sync_group, c.id) AS key,"
            " ARRAY(SELECT cf.faculty_id FROM course_faculties cf WHERE cf.course_id = c.id) AS faculties"
            " FROM courses c JOIN faculties f ON f.id = c.faculty_id WHERE f.section <> 'an'"
        )
        _CATALOG = build_catalog(rows)
    return _CATALOG


# ── Nhận dạng từng trường ────────────────────────────────────────────────────────────────────────

# Mã môn: MAT1101, INT2601, MAT3562E… (đã norm_q nên viết thường). Đối chiếu KHÍT với courses.code.
_CODE_RE = re.compile(r"\b[a-z]{2,4}\d{3,4}[a-z]?\b")

# Loại đề. Sau norm_q: "giữa kỳ"/"giữa kì" → "giua ki"; "cuối kỳ" → "cuoi ki".
_EXAM_TYPE_RES = (
    (re.compile(r"\b(?:giua\s*ki|giua\s*ky|gk|midterm)\b"), "Giữa kỳ"),
    (re.compile(r"\b(?:cuoi\s*ki|ket\s*thuc\s*hoc\s*phan|ck|final)\b"), "Cuối kỳ"),
)

# Năm học: dạng đủ "2023-2024" / "2023 - 2024" / "2023/2024", hoặc đơn "năm (học) 2023".
_YEAR_FULL_RE = re.compile(r"\b(20\d{2})\s*[-/]\s*(20\d{2})\b")
_YEAR_ONE_RE = re.compile(r"\bnam\s+(?:hoc\s+)?(20\d{2})\b")

# Học kỳ — PHẢI khớp theo thứ tự hè → II → I (nếu không "hoc ki ii" bị đọc thành "I").
_SEM_RES = (
    (re.compile(r"\b(?:hoc\s+)?(?:ki|hk)\s*he\b"), "HE", "Học kỳ hè"),
    (re.compile(r"\b(?:hoc\s+)?(?:ki|hk)\s*(?:ii|2)\b"), "II", "Học kỳ II"),
    (re.compile(r"\b(?:hoc\s+)?(?:ki|hk)\s*(?:i|1)\b"), "I", "Học kỳ I"),
)

# Mã đề: BẮT BUỘC có chữ số ngay sau → "đề thi" không lọt, "đề 2"/"mã đề số 3" thì có.
_EXAM_CODE_RE = re.compile(r"\b(?:ma\s+)?de\s+(?:so\s+)?(\d{1,3})\b")


@dataclass
class ParsedQuery:
    course_key: Optional[str] = None
    course_name: Optional[str] = None
    course_code: Optional[str] = None
    # MỌI khoá gộp mà bộ lọc môn phủ — thứ thật sự đi xuống SQL. Thường chỉ có `course_key`; tên môn
    # sinh đôi (cùng tên, khác khoá) thì là cả bộ, `course_key` là khoá đứng đầu. Xem `uu_tien_khoa`.
    course_keys: tuple[str, ...] = ()
    khoa_uu_tien: bool = False               # True ⇒ `course_key` là môn thuộc khoa người hỏi, xếp nguồn của nó lên trước
    exam_type: Optional[str] = None          # 'Giữa kỳ' | 'Cuối kỳ'
    academic_year: Optional[str] = None      # nhãn hiển thị, vd '2023-2024'
    year_pattern: Optional[str] = None       # mẫu LIKE cho SQL ('2023-2024' hoặc '2023%')
    semester: Optional[str] = None           # nhãn hiển thị, vd 'Học kỳ I'
    semester_key: Optional[str] = None       # 'I' | 'II' | 'HE' — khớp với biểu thức chuẩn hoá SQL
    exam_code: Optional[str] = None
    semantic: Optional[str] = None           # phần dư; None = câu hỏi THUẦN metadata

    @property
    def has_filters(self) -> bool:
        return any((self.course_key, self.exam_type, self.year_pattern,
                    self.semester_key, self.exam_code))


def _blank(work: str, start: int, end: int) -> str:
    """Xoá một span đã nhận dạng nhưng GIỮ NGUYÊN chỉ số các span sau (thay bằng khoảng trắng)."""
    return work[:start] + (" " * (end - start)) + work[end:]


def _match_course(work: str, cat: Catalog) -> Optional[tuple[CourseEntry, int, int]]:
    """Khớp tên môn theo DÃY TOKEN NGUYÊN (không phải substring thô).

    Vì sao token chứ không substring: `courseMatch.ts:100-102` đã ghi lại lỗi thật — substring làm
    token '1' của 'Giải tích 1' lọt vào mã 'mat3413' (Cơ học giải tích) → khớp NHẦM môn.
    Duyệt theo danh sách đã sắp giảm dần số token ⇒ khớp đầu tiên tìm được chính là khớp DÀI NHẤT."""
    spans = [(m.group(), m.start(), m.end()) for m in _TOKEN_RE.finditer(work)]
    toks = [s[0] for s in spans]
    for e in cat.by_len:
        n = len(e.tokens)
        if n > len(toks):
            continue
        for i in range(len(toks) - n + 1):
            if tuple(toks[i:i + n]) == e.tokens:
                return e, spans[i][1], spans[i + n - 1][2]
    return None


def parse_query(q: str, cat: Catalog) -> ParsedQuery:
    """Tách bộ lọc + phần dư ngữ nghĩa. Thứ tự các bước là CÓ Ý:
    môn (nuốt 'Giải tích 1' để '1' không thành mã đề) → loại đề (nuốt 'cuối kỳ' để không bị đọc
    thành học kỳ) → năm → học kỳ → mã đề."""
    out = ParsedQuery()
    work = norm_q(q)
    if not work:
        return out
    original = work  # bản chuẩn hoá chưa xoá span nào — dùng để hoàn tác span môn ở bước 6

    raw_tokens = _tokens(work)
    meaningful = [t for t in raw_tokens if t not in _STOPWORDS]
    n_meaningful = len(meaningful) or 1

    # 1) Môn — ưu tiên MÃ MÔN (khớp khít, thắng tuyệt đối), sau đó mới tới tên.
    # Khớp theo TÊN mà tên đó là môn sinh đôi ⇒ phủ mọi khoá cùng tên: câu hỏi không nói khoa nào, và
    # chọn bừa một khoá là trả "kho chưa có" khi tài liệu nằm ở khoá kia. Mã môn thì chỉ một khoá.
    course: Optional[CourseEntry] = None
    course_span: Optional[tuple[int, int]] = None
    twins: tuple[CourseEntry, ...] = ()
    for m in _CODE_RE.finditer(work):
        hit = cat.by_code.get(m.group())
        if hit:
            course, course_span = hit, (m.start(), m.end())
            break
    if course is None:
        found = _match_course(work, cat)
        if found:
            course, course_span = found[0], (found[1], found[2])
            twins = cat.twins.get(course.tokens, ())
            if twins:
                course = twins[0]

    if course_span:
        work = _blank(work, *course_span)

    # 2) Loại đề
    for rx, label in _EXAM_TYPE_RES:
        m = rx.search(work)
        if m:
            out.exam_type = label
            work = _blank(work, m.start(), m.end())
            break

    # 3) Năm học — dạng đủ trước, dạng đơn sau.
    m = _YEAR_FULL_RE.search(work)
    if m:
        out.academic_year = f"{m.group(1)}-{m.group(2)}"
        out.year_pattern = out.academic_year
        work = _blank(work, m.start(), m.end())
    else:
        m = _YEAR_ONE_RE.search(work)
        if m:
            # "năm 2023" nhập nhằng (2022-2023 hay 2023-2024?). Chọn mẫu tiền tố '2023%' — khớp năm
            # học BẮT ĐẦU bằng 2023, là cách hiểu thông thường. Đoán sai vẫn được thang nới lỏng gỡ.
            out.academic_year = f"{m.group(1)}-…"
            out.year_pattern = f"{m.group(1)}%"
            work = _blank(work, m.start(), m.end())

    # 4) Học kỳ (sau loại đề — nếu không "cuối kỳ" bị đọc thành học kỳ)
    for rx, key, label in _SEM_RES:
        m = rx.search(work)
        if m:
            out.semester_key, out.semester = key, label
            work = _blank(work, m.start(), m.end())
            break

    # 5) Mã đề
    m = _EXAM_CODE_RE.search(work)
    if m:
        out.exam_code = m.group(1)
        work = _blank(work, m.start(), m.end())

    # 6) Chốt chặn bộ lọc MÔN — chống dương tính giả.
    # Danh mục có 9 môn tên rất ngắn ('Tổ hợp', 'Học máy', 'IELTS'…). Không có chốt này thì
    # "tính tổ hợp chập k của n" khớp môn 'Tổ hợp' (0 tài liệu) → lọc sạch → 0 kết quả cho một câu
    # hỏi NỘI DUNG hoàn toàn hợp lệ. Chỉ nhận bộ lọc môn khi câu hỏi thật sự nói về tài liệu:
    #   (a) tên môn phủ ≥50% số token có nghĩa ("phương trình vi phân" = 4/4), HOẶC
    #   (b) câu có cụm chỉ ý định tài liệu, HOẶC
    #   (c) đã tách được một bộ lọc metadata khác — không ai nói "giữa kỳ" trong câu hỏi nội dung.
    if course:
        doc_intent = (
            any(w in original for w in _DOC_WORDS)
            or bool(out.exam_type or out.year_pattern or out.semester_key or out.exam_code)
        )
        covered = len([t for t in course.tokens if t not in _STOPWORDS]) or len(course.tokens)
        if doc_intent or covered / n_meaningful >= 0.5:
            out.course_key, out.course_name, out.course_code = course.key, course.name, course.code
            out.course_keys = tuple(t.key for t in twins) or (course.key,)
        elif course_span:
            # Bác bộ lọc → TRẢ LẠI đúng span tên môn cho phần ngữ nghĩa (nó là NỘI DUNG, không phải
            # bộ lọc). `_blank` giữ nguyên chỉ số nên ghép lại từ `original` là khớp tuyệt đối.
            s, e = course_span
            work = work[:s] + original[s:e] + work[e:]

    # 7) Xoá các cụm chỉ Ý ĐỊNH TÀI LIỆU khỏi phần dư — chúng nói "tôi muốn một tài liệu", không
    # phải nội dung cần tìm. Không xoá thì "giáo trình đại số tuyến tính" để lại phần dư "giao trinh"
    # → tưởng nhầm là có ý định ngữ nghĩa → gọi Gemini embed một cụm vô nghĩa.
    for w in _DOC_WORDS:
        start = 0
        while (i := work.find(w, start)) != -1:
            work = _blank(work, i, i + len(w))
            start = i + len(w)

    # 8) Phần dư = ý định ngữ nghĩa. <2 token có nghĩa ⇒ coi như câu hỏi THUẦN metadata.
    rest = [t for t in _tokens(work) if t not in _STOPWORDS]
    if len(rest) >= 2:
        out.semantic = " ".join(rest)
    return out


# ── Giải các Ô do model điền (câu hỏi TIẾP) ──────────────────────────────────────────────────────
# Hàm này KHÔNG gọi AI — nó chỉ nhận chuỗi model đã điền rồi GIẢI LẠI bằng đúng luật cứng ở trên.
# Đó là cả điểm mấu chốt: `app/query_rewrite.py` cho CẤU TRÚC (tiêu chí nào áp dụng), còn THẨM QUYỀN
# về giá trị vẫn nằm ở đây. Giá trị không giải được thì rơi khỏi bộ lọc chứ không xuống SQL.


def giai_slots(slots: dict, cat: Catalog) -> ParsedQuery:
    """Ô model điền → `ParsedQuery` dùng thẳng cho `retrieve()`.

    🚨 NGỮ NGHĨA TUYỆT ĐỐI, KHÔNG kế thừa: `slots` là TOÀN BỘ tiêu chí áp dụng cho lượt này. Ô vắng
    mặt = KHÔNG lọc trường đó. Hàm này cố tình không biết gì về lượt trước — việc quyết định tiêu
    chí nào còn hiệu lực là của model (nó đọc `prev_filters` trong lời nhắc), không phải của đây.

    Bản đầu (31/07/2026) làm ngược lại: ô trống = kế thừa lượt trước. Đo bằng `evals/run_rewrite`
    thì hỏng cả hai chiều — model đặt `topic_changed=true` NHƯNG vẫn chép lại môn cũ (kế thừa thừa:
    câu hỏi Bayes nhận bộ lọc Giải tích 3), và ở ca khác lại điền `__none__` khắp nơi làm mất sạch
    loại đề + năm (kế thừa hụt). Nguyên nhân là có tới BA cách diễn đạt "đừng kế thừa" (bỏ trống,
    `__none__`, `topic_changed`) chồng lên nhau. Đo thêm còn thấy model TỰ NHIÊN kê lại đủ trạng
    thái chứ không phát delta — nên ngữ nghĩa tuyệt đối vừa khớp hành vi thật của model, vừa xoá
    hẳn hai cách kia.

    Lợi ích phụ QUAN TRỌNG: nó trả lại chiều hỏng an toàn. Model quên điền một ô ⇒ mất một bộ lọc ⇒
    tìm rộng hơn, cùng lắm là kết quả loãng. Với ngữ nghĩa kế thừa thì quên điền ⇒ kéo nguyên ngữ
    cảnh cũ sang câu mới ⇒ trả đề môn khác kèm nguồn hợp lệ để trích dẫn — sai một cách tự tin.

    Giá trị giải không được thì BỎ, không đoán: model điền môn "Giải tích 7" (không có trong danh
    mục) thì kết quả là không lọc môn, chứ không phải lọc theo một môn gần giống.

    Mỗi ô được giải bằng chính `parse_query()` trên một mẩu chuẩn tắc, KHÔNG viết regex mới: có đúng
    một nơi biết "Giữa kỳ" trông như thế nào, và nó là nơi đường một lượt cũng đang dùng.
    """
    out = ParsedQuery()
    if not isinstance(slots, dict):
        return out

    def _o(khoa: str) -> Optional[str]:
        v = slots.get(khoa)
        if v is None:
            return None
        s = str(v).strip()
        return s or None

    def _bo(khoa: str, gia_tri: str) -> ParsedQuery:
        """Giải một ô qua parse_query trên mẩu chuẩn tắc của trường đó."""
        mau = {
            "course": "{}",
            "exam_type": "{}",
            # Tiền tố BẮT BUỘC: "2023-2024" trần thì _YEAR_FULL_RE bắt được, nhưng "2023" trần thì
            # _YEAR_ONE_RE cần chữ "năm" đứng trước mới nhận.
            "academic_year": "năm {}",
            "semester": "học kỳ {}",
            "exam_code": "đề {}",
        }[khoa]
        return parse_query(mau.format(gia_tri), cat)

    # 1) Môn — ba trường luôn đi thành bộ.
    if (gt := _o("course")):
        m = _bo("course", gt)
        if m.course_key:
            out.course_key, out.course_name, out.course_code = m.course_key, m.course_name, m.course_code
            out.course_keys = m.course_keys
        else:
            logger.warning("query_parse.slot_khong_giai_duoc course=%r — bỏ lọc môn", gt)

    # 2) Loại đề
    if (gt := _o("exam_type")):
        out.exam_type = _bo("exam_type", gt).exam_type
        if out.exam_type is None:
            logger.warning("query_parse.slot_khong_giai_duoc exam_type=%r", gt)

    # 3) Năm học — nhãn hiển thị và mẫu LIKE luôn đi cặp.
    if (gt := _o("academic_year")):
        m = _bo("academic_year", gt)
        out.academic_year, out.year_pattern = m.academic_year, m.year_pattern
        if m.year_pattern is None:
            logger.warning("query_parse.slot_khong_giai_duoc academic_year=%r", gt)

    # 4) Học kỳ
    if (gt := _o("semester")):
        m = _bo("semester", gt)
        out.semester, out.semester_key = m.semester, m.semester_key
        if m.semester_key is None:
            logger.warning("query_parse.slot_khong_giai_duoc semester=%r", gt)

    # 5) Mã đề
    if (gt := _o("exam_code")):
        out.exam_code = _bo("exam_code", gt).exam_code
        if out.exam_code is None:
            logger.warning("query_parse.slot_khong_giai_duoc exam_code=%r", gt)

    # 6) Phần ngữ nghĩa — chạy qua parse_query để dùng lại đúng bước bóc từ đệm + cụm chỉ ý định tài
    # liệu (bước 7-8), nhờ vậy ngưỡng "≥2 token có nghĩa mới coi là có ý định ngữ nghĩa" giống hệt
    # đường một lượt. Đây là thứ quyết định `use_vector` ⇒ quyết định câu hỏi có tốn tiền hay không.
    if (gt := _o("semantic")):
        out.semantic = parse_query(gt, cat).semantic
    return out


# ── Môn sinh đôi: khoa người hỏi ─────────────────────────────────────────────────────────────────

def uu_tien_khoa(p: ParsedQuery, cat: Catalog, faculty_id: Optional[str]) -> ParsedQuery:
    """Bộ lọc môn phủ ≥ 2 khoá cùng tên và ĐÚNG MỘT khoá thuộc khoa người hỏi ⇒ đưa khoá đó lên đầu,
    lấy tên/mã của nó, và bật `khoa_uu_tien` để `retrieve()` xếp nguồn của nó lên trước. Trả bản SAO.

    Mọi trường hợp khác giữ nguyên `p`: không có khoa (Trường khác, hoặc lời gọi không biết người hỏi
    như `/chat/search` và `evals/`), không có môn sinh đôi, khoa không học khoá nào, hoặc học ≥ 2.
    Phạm vi tìm (`course_keys`) KHÔNG bao giờ hẹp lại ở đây: khoa chỉ quyết THỨ TỰ, vì tài liệu cùng
    tên ở khoa khác vẫn có thể là thứ người hỏi cần (đo 16/10/2026: mỗi tên trùng có tài liệu thì tài
    liệu chỉ nằm ở một khoá)."""
    if not faculty_id or len(p.course_keys) < 2 or not p.course_name:
        return p
    twins = cat.twins.get(tuple(_tokens(norm_q(p.course_name))), ())
    cua_khoa = [t for t in twins if t.key in p.course_keys and faculty_id in t.faculties]
    if len(cua_khoa) != 1:
        return p
    chon = cua_khoa[0]
    return dataclasses.replace(
        p,
        course_key=chon.key, course_name=chon.name, course_code=chon.code,
        course_keys=(chon.key, *(k for k in p.course_keys if k != chon.key)),
        khoa_uu_tien=True,
    )
