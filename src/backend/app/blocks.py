"""
TÀI LIỆU HIỆU LỰC: trộn block gốc MinerU (document_content.blocks) ⊕ quyết định duyệt
(document_block_reviews) ⊕ block chèn tay (document_block_inserts) thành MỘT danh sách item
theo đúng thứ tự đọc — và dò mốc cắt chunk trên danh sách đó.

Mốc cắt có BA luật, chọn theo doc_type ở nơi gọi (routes/ocr.py::_goi_y_moc):
  `detect_bai`   — đề thi: "Câu N"/"Bài N", mốc rời rạc trên tài liệu 1-2 trang.
  `detect_muc`   — giáo trình: Chương/mục đánh số phân cấp, trên tài liệu ~90 trang.
  `detect_slide` — slide: gom TRANG liên tiếp cùng tiêu đề slide, kèm trần/sàn ký tự.
Hai luật đầu KHÔNG dùng chung regex, vì cùng một chuỗi "1.1." vừa là tên mục vừa là số bài tập — xem
chú thích ở CHUONG_RE. Luật thứ ba không dùng regex nào cả — xem chú thích ở detect_slide.

HƯỚNG thao tác của ba luật khác nhau, đó mới là chỗ dễ nhầm: đề thi mốc nào ra chunk nấy, giáo trình
CẮT một quyển to ra, còn slide phải GỘP nhiều trang lại (mỗi trang chỉ ~620 ký tự). `_build_chunks`
của chunker chỉ biết CẮT, nên phép gộp của slide nằm TRỌN trong `detect_slide` — xem docstring ở đó.

Đây là NGUỒN CHÂN LÝ DÙNG CHUNG: routes/ocr.py (UI duyệt: GET /review) và scripts/chunk_documents.py
(cắt chunk cho RAG) PHẢI thấy y hệt nhau. Tách khỏi route để chunker không phải import FastAPI và
để không ai fork lại logic rồi trôi lệch khỏi cái admin nhìn thấy trên màn hình.

Người gọi có trách nhiệm lọc NON-STALE trước khi truyền vào (chỉ giữ row có
blocks_hash == md5(blocks::text) hiện hành) — xem docstring routes/ocr.py.
"""
import html
import re
from typing import Optional

# ── Đọc text của một block ───────────────────────────────────────────────────
# MinerU KHÔNG để nội dung ở cùng một chỗ cho mọi loại block — có tới 4 đường:
#   text/header/equation/footer/page_number/aside_text → "text"
#   table                             → "table_body" (HTML <table>), "text" RỖNG
#   code                              → "code_body" (đã bọc ```lang…```), KHÔNG có key "text"
#   image/chart                       → không có text (nội dung nằm trong ảnh crop)
# NGOÀI RA block table/image/chart/code còn 2 MẢNG string riêng — và ta CHỈ đọc một trong hai:
#   <type>_caption  — đoạn văn ngay TRÊN. Tên gọi đánh lừa: MinerU hút cả ĐỀ BÀI vào đây
#                     ("Câu 3. X là đại lượng ngẫu nhiên tuân theo phân phối Poisson…"). ĐỌC.
#   <type>_footnote — đoạn văn ngay DƯỚI. KHÔNG đọc: đo 28/07/2026 trên 99 đề, 15/21 chuỗi footnote
#                     đã có sẵn nguyên văn ở một block "text" cùng tài liệu → nạp vào chỉ nhân đôi
#                     nội dung ngay trong chunk. Caption thì ngược lại, chỉ 4/18 trùng.
# Vì sao vẫn phải đọc caption dù có 4 ca trùng: 7 mốc bài trên 99 đề CHỈ tồn tại ở table_caption
# (không có block text nào chứa), thiếu nó là chunk còn mỗi cái bảng không kèm câu hỏi. Với
# image/chart thì caption là thứ DUY NHẤT vào được chunk (crop không có text).
# CA DỄ NHẦM đã biết: MinerU vơ cả cột chữ phía trên bảng, nên caption của bảng ở "Câu 5" có thể
# chứa ý con "a/ b/ c/" của Câu 4 → text lọt sang sai bài. Hiếm (1 ca / 99 đề), và caption hiện rõ
# trên trang duyệt để admin thấy mà xử lý.
_TR_RE = re.compile(r"<tr[^>]*>(.*?)</tr>", re.IGNORECASE | re.DOTALL)
_TD_RE = re.compile(r"<t[dh][^>]*>(.*?)</t[dh]>", re.IGNORECASE | re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")


def _clean_cell(raw: str) -> str:
    # Bỏ tag lồng (<br>, <b>…) TRƯỚC rồi mới unescape — ngược lại thì "&lt;div&gt;" trong dữ liệu
    # sẽ biến thành tag thật và bị xoá oan.
    return re.sub(r"\s+", " ", html.unescape(_TAG_RE.sub(" ", raw))).strip()


def table_to_text(table_body: str) -> str:
    """HTML <table> của MinerU → text phẳng, mỗi dòng một <tr>, các ô nối bằng ' | '."""
    rows = []
    for tr in _TR_RE.findall(table_body or ""):
        cells = [c for c in (_clean_cell(td) for td in _TD_RE.findall(tr)) if c]
        if cells:
            rows.append(" | ".join(cells))
    if rows:
        return "\n".join(rows)
    return _clean_cell(table_body or "")  # bảng lạ không khớp <tr>/<td> → vớt bằng strip tag


_FENCE_RE = re.compile(r"\A```[^\n]*\n(.*?)\n?```\Z", re.DOTALL)


def strip_code_fence(body: str) -> str:
    """```lang\\n…\\n``` → phần thân.

    Bỏ fence vì nhãn ngôn ngữ MinerU đoán SAI hết (code R gắn 'julia', pseudo-code Java gắn
    'solidity', bảng số gắn 'csv') — nhét nhãn sai vào vector chỉ thêm nhiễu. Không khớp mẫu
    (MinerU đổi format) → trả nguyên chuỗi: xấu chứ không mất dữ liệu.
    """
    s = (body or "").strip()
    m = _FENCE_RE.match(s)
    return m.group(1).strip() if m else s


def _joined(blk: dict, key: str) -> str:
    """Mảng string phụ của MinerU (<type>_caption / <type>_footnote) → text, mỗi phần tử một dòng."""
    v = blk.get(key)
    if isinstance(v, list):
        return "\n".join(s.strip() for s in v if isinstance(s, str) and s.strip())
    return v.strip() if isinstance(v, str) else ""


def block_text(blk: dict) -> str:
    """Text hiệu lực của block gốc (CHƯA áp verdict/replacement — xem effective_items)."""
    t = blk.get("type") or ""
    if t == "table":
        core = table_to_text(blk.get("table_body") or "") or (blk.get("text") or "")
    elif t == "code":
        core = strip_code_fence(blk.get("code_body") or "")
    elif t in ("image", "chart"):
        # Nội dung nằm trong ảnh crop → không có text để embed (chỉ còn caption/footnote bên dưới).
        # Admin gõ lại qua nút "Sửa" (verdict='replace', reason='unparsed_image').
        core = ""
    else:
        core = blk.get("text") or ""
    # caption đứng TRƯỚC thân, đúng thứ tự đọc trên giấy (đề bài dẫn vào bảng/hình). Nhờ vậy
    # first_line() thấy được "Câu 3." → detect_bai dò ra mốc bài nằm trên một block 'table', chuyện
    # trước đây không thể xảy ra. (footnote cố ý KHÔNG đọc — xem đầu file.)
    caption = _joined(blk, f"{t}_caption")
    return f"{caption}\n{core}" if caption and core else (caption or core)


# ── Auto-detect ranh giới BÀI (segmentation, migration 033) ──────────────────
# Lớp nguyên âm tiếng Việt để bắt mốc dù OCR sai dấu nhẹ (IGNORECASE là unicode-aware ở Py3).
_VN_A = "aàáảãạăằắẳẵặâầấẩẫậ"
_VN_E = "eèéẻẽẹêềếểễệ"
_VN_O = "oòóỏõọôồốổỗộơờớởỡợ"
_VN_U = "uùúủũụưừứửữự"
# Số bài: Ả-rập ("Câu 1") hoặc LA MÃ ("Câu I", "Câu IV" — đo 28/07/2026: 18 dòng ở 4 đề, và cả 4 đề
# đó trước đây dò ra 0 bài nên chunker bỏ qua sạch).
# La Mã siết chặt hơn Ả-rập ở 2 chỗ, vì chữ cái vừa là số La Mã vừa là nhãn ý con:
#   • (?-i:...) — CHỈ chữ HOA, kể cả khi regex ngoài đang IGNORECASE. Ý con luôn viết thường
#     ("c)", "d.", "i.", "ii.").
#   • chỉ I/V/X (tới 39, thừa sức cho một đề thi) — bỏ L/C/D/M, đúng các chữ hay làm nhãn ý con.
#   • \b ở cuối để "Câu Việt" / "Bài Ivan" không khớp phần đầu chữ.
_ROMAN = r"(?-i:[IVX]{1,5})\b"
# Mốc mở đầu bài: "Câu N" / "Bài N" / "Bài tập N" / "Question N", có thể kèm "số" ("Câu số 1",
# "Bài số 2") — tín hiệu mạnh, gần như không nhầm.
# KHÔNG tự cắt theo "N." / "N)" — sẽ xé nhầm ý con (1) 2)…), danh sách đánh số. Đề chỉ-đánh-số (số ít)
# → admin tách tay. Số La Mã TRƠ (không có "Câu"/"Bài" dẫn) cũng KHÔNG cắt, cùng lý do và có số đo:
# 36/36 dòng bắt đầu bằng số La Mã trơ trên 99 đề đều là ý con (C ×28, D ×6, i/ii ×2).
BAI_RE = re.compile(
    rf"^\s*(c[{_VN_A}]u|b[{_VN_A}]i(?:\s*t[{_VN_A}]p)?|question)\s*(?:s[{_VN_O}]\s*)?"
    rf"(?:\d+|{_ROMAN})",
    re.IGNORECASE,
)
# Header phần: "PHẦN …" kèm TRẮC NGHIỆM / TỰ LUẬN → set metadata section, KHÔNG thành bài.
SECTION_RE = re.compile(rf"^\s*ph[{_VN_A}]n\b", re.IGNORECASE)
TN_RE = re.compile(rf"tr[{_VN_A}]c\s*nghi[{_VN_E}]m", re.IGNORECASE)
TL_RE = re.compile(rf"t[{_VN_U}]\s*lu[{_VN_A}]n", re.IGNORECASE)

# ── Auto-detect mốc CHƯƠNG/MỤC cho GIÁO TRÌNH (doc_type='book') ──────────────
# Vì sao KHÔNG dùng chung BAI_RE: "Câu N"/"Bài N" là tín hiệu gần như không thể nhầm, còn cấu trúc
# sách nằm ở ĐÁNH SỐ PHÂN CẤP ("2.3.1.") — mà chính kiểu đánh số đó cũng là cách đánh số BÀI TẬP.
# Đo 14/08/2026 trên GT ĐSTT (1.557 block): regex "^N.M." đơn độc khớp 161 dòng trong khi chỉ có 53
# heading thật. 108 dòng thừa là bài tập ("1.1. Xác định xem các ma trận dưới đây…") và dòng mục lục
# ("1.1. Hệ phương trình tuyến tính ..... 6 1.2. Phương pháp khử Gauss ..... 12") — không có cách nào
# phân biệt chúng với tên mục BẰNG TEXT.
# Nên luật ở đây là GIAO chứ không phải hợp: phải VỪA đang là header (text_level 1/2, đã áp
# override_text_level của admin) VỪA khớp mẫu. Giao cho 46 mốc trên quyển đo: đủ 6/6 chương (kể cả
# Chương 3 bị MinerU gán nhầm cấp 2), loại sạch 5 heading nhiễu và 6 dòng mục lục, sót đúng 1 mốc
# ("3.3.3. Hạng của một ma trận" — MinerU bỏ trống text_level) → admin tách tay 1 nhát.
CHUONG_RE = re.compile(rf"^\s*ch[{_VN_U}][{_VN_O}]ng\s+(?:\d+|{_ROMAN})", re.IGNORECASE)
BAI_TAP_CHUONG_RE = re.compile(
    rf"^\s*b[{_VN_A}]i\s*t[{_VN_A}]p\s+ch[{_VN_U}][{_VN_O}]ng\s+(?:\d+|{_ROMAN})", re.IGNORECASE
)
# "1.1." / "2.3.1." — dấu chấm cuối tuỳ chọn, nhưng SAU đó phải là khoảng trắng hoặc hết dòng, để
# "3.14 là số pi" không bị nuốt nửa vời.
MUC_RE = re.compile(r"^\s*\d+\.\d+(?:\.\d+)*\.?(?=\s|$)")
# Phụ lục đánh chữ: "A.1.", "A.1.1." — chữ HOA (không IGNORECASE), nếu không "a.1" của một ý con
# viết thường cũng lọt.
PHU_LUC_RE = re.compile(r"^\s*[A-Z]\.\d+(?:\.\d+)*\.?(?=\s|$)")


# Type MinerU gán cho phần KHÔNG phải nội dung bài. Dùng để gợi ý "cụm bỏ" ở cuối tài liệu
# (migration 034): MinerU xếp header trang ("ĐẠI HỌC QUỐC GIA…"), footer, số trang xuống CUỐI thứ tự
# đọc, nên chúng rơi hết vào chunk của câu cuối. Đo 27/07/2026: 38/44 tài liệu đã phân bài dính, và ở
# 37/38 tài liệu rác nằm LIỀN MỘT MẠCH ở cuối → quét ngược từ cuối là bắt trọn.
# ĐỪNG nhầm với RAC_TYPES bên dưới: bộ này chỉ GỢI Ý cho admin nhìn rồi duyệt, nên rộng tay được.
DROP_TYPES = {"header", "footer", "page_number", "page_footnote", "aside_text"}

# Tập CON của DROP_TYPES: nhãn khiến block MẶC ĐỊNH bị bỏ khỏi nội dung — xem `is_rac`. Là MẶC ĐỊNH
# chứ không phải bộ lọc: có row duyệt là admin đã nói, và admin thắng tuyệt đối (chốt 19/08/2026).
# Vẫn phải HẸP dù nay lật được, vì mặc định sai là admin phải bấm lại từng block — đo 18/08/2026 trên
# toàn kho book+slides, ba loại còn lại của DROP_TYPES là NỘI DUNG THẬT chứ không phải rác:
#   header        — slide: 3 TIÊU ĐỀ SLIDE ('Notes: Layers', 'Notes', 'Notes: Weights & Biases');
#                   giáo trình: 'Tài liệu tham khảo', 'Phó Đức Tài'. Bỏ là mất tiêu đề, mà
#                   effective_items còn coi type='header' là is_header ⇒ mất luôn mốc cắt.
#   page_footnote — giáo trình: 12 chú thích học thuật (Gauss, Jordan, Cramer, Vandermonde, Descartes).
#   aside_text    — 0 block trên cả hai loại; không có bằng chứng để đưa vào.
RAC_TYPES = {"footer", "page_number"}
# Loại tài liệu áp mặc định trên. 'exam' KHÔNG có ở đây: cơ chế `dropped` (034) + curate tay đã bắt
# 227/230 block rác, chỉ 3 block (98 ký tự) lọt vào 455 chunk — sửa cho đề thi là chunk lại cả 99 đề
# để thu về 98 ký tự, mà 1 đề còn hồi quy vì ranh giới dropped của nó neo đúng vào một page_number.
RAC_DOC_TYPES = {"book", "slides"}


def is_rac(doc_type: str, block: dict) -> bool:
    """Block MANG NHÃN rác của loại tài liệu có mặc định bỏ — CHƯA xét quyết định duyệt.

    Chỉ là MẶC ĐỊNH khi admin chưa nói gì: `effective_items` bỏ nó, còn trang duyệt hiện nó y như
    đang 'Bỏ' để admin bấm "Giữ" là lật được. Trước 19/08/2026 đây là một BỘ LỌC chạy sau lưng admin
    (`bo_block_rac`, gọi ở chunker + chỗ gợi ý mốc): không ai lật được, mà MinerU thì gán nhầm nội
    dung chính thành 'footer' được — nên quyền quyết đã trả về bảng duyệt.

    Vì sao slide cần mặc định này: đo trên bộ 49 trang, rác chiếm 92/409 block (2.226 ký tự) và nằm
    LIỀN MẠCH ở CUỐI 48/49 trang, 0 trang có rác xen giữa — mỗi trang một thanh điều hướng Beamer
    '◀ □ ▶ ◁ □ ▶' + một dòng 'MACHINE LEARNING - HUS 2021'. Để nguyên thì mỗi chunk gánh 3-7 bản sao
    của CÙNG một chuỗi, mà chuỗi đó giống hệt nhau ở MỌI chunk của tài liệu → kéo cả bộ vector về
    một điểm. Đây là nhiễu CÓ HỆ THỐNG, hại hơn nhiễu ngẫu nhiên. Giáo trình gần như không có
    (1/1.557 block, đúng dòng phụ đề bìa) — nó ở đây làm lưới cho các quyển sau.

    Vì sao KHÔNG dùng cơ chế `dropped` (migration 034) có sẵn: ranh giới dropped CẮT tài liệu tại
    mốc, mà rác slide nằm rải giữa các trang TRONG cùng một cụm → đánh dấu bỏ là xé cụm làm đôi,
    đúng thứ mà `detect_slide` đang cố gộp lại.
    """
    return doc_type in RAC_DOC_TYPES and block.get("type") in RAC_TYPES


def first_line(text: str) -> str:
    """Dòng đầu đã trim của text hiệu lực — dùng để dò mốc bài."""
    s = (text or "").strip()
    return s.splitlines()[0] if s else ""


def is_natural_header(blk: dict) -> bool:
    """Header 'tự nhiên' theo MinerU, CHƯA áp override admin — dùng ở effective_items() và school_check.py."""
    return blk.get("type") == "header" or blk.get("text_level") in (1, 2)


def effective_items(blocks: list, reviews_eff: dict, inserts_eff: dict, doc_type: str) -> list[dict]:
    """
    Danh sách item theo ĐÚNG THỨ TỰ ĐỌC hiệu lực (khớp BlockPane): inserts(after=-1) → block i →
    inserts(after=i). Mỗi item: anchor (block_index|insert_id), text hiệu lực, is_header, và
    type/img_path/page_idx (chunker dùng để gom ảnh + số trang).
    reviews_eff/inserts_eff chỉ chứa NON-stale.

    HAI đường khiến một block KHÔNG vào danh sách, và thứ tự ưu tiên giữa chúng là luật chính của
    tệp này: (1) admin để verdict='remove'; (2) block CHƯA có quyết định nào mà mang nhãn rác
    (`is_rac`). CÓ ROW DUYỆT = ADMIN ĐÃ NÓI = mặc định (2) TẮT — kể cả row 'keep' hay 'replace' đặt
    trên đúng một block nhãn 'footer'. Đó là đường cứu block MinerU gán nhãn nhầm, và là lý do phép
    bỏ theo nhãn phải nằm ở ĐÂY: chunker chỉ được nghe quyết định duyệt, không có bộ lọc riêng.
    `doc_type` bắt buộc truyền (không có default) — quên là phải gãy ngay, chứ mất mặc định trong im
    lặng thì cả bộ slide lại gánh thanh Beamer ở mọi chunk mà log vẫn sạch.

    LƯU Ý cho ảnh cắt tay (migration 035): ảnh đi theo ITEM, nên block verdict='remove' bị loại ở đây
    là mất luôn ảnh. Vùng MinerU gán nhầm loại phải để verdict='replace' (mô tả bằng chữ + giữ ảnh),
    không được để 'remove' — xem scripts/crop_block.py. Ảnh cắt tay tự thoát mặc định (2) mà không
    cần luật riêng: có ảnh tức là có row duyệt.
    """
    def block_item(i: int, blk: dict, rv: Optional[dict]) -> dict:
        if rv and rv["verdict"] == "replace" and rv.get("replacement_text"):
            text = rv["replacement_text"]
        else:
            text = block_text(blk)
        natural = is_natural_header(blk)
        o = rv.get("override_text_level") if rv else None
        is_header = natural if o is None else (o in (1, 2))
        # Ảnh CẮT TAY (035) thắng img_path của MinerU — nó tồn tại chính vì MinerU không cắt crop
        # nào cho vùng này. Báo type 'image' luôn, nếu không metadata.images sẽ ghi ra bản ghi tự
        # mâu thuẫn: {"type": "text"} mà lại kèm ảnh.
        manual_img = rv.get("image_name") if rv else None
        return {
            "block_index": i,
            "insert_id": None,
            "text": text,
            "is_header": is_header,
            "type": "image" if manual_img else blk.get("type"),
            "img_path": manual_img or blk.get("img_path"),
            "page_idx": blk.get("page_idx"),
        }

    def insert_item(ins: dict) -> dict:
        return {
            "block_index": None,
            "insert_id": str(ins["id"]),
            "text": ins["text"] or "",
            "is_header": ins["text_level"] in (1, 2),
            "type": "insert",
            "img_path": None,
            "page_idx": None,
        }

    items: list[dict] = []
    for ins in inserts_eff.get(-1, []):
        items.append(insert_item(ins))
    for i, blk in enumerate(blocks):
        rv = reviews_eff.get(i)
        bo = (rv["verdict"] == "remove") if rv else is_rac(doc_type, blk)
        if not bo:
            items.append(block_item(i, blk, rv))
        for ins in inserts_eff.get(i, []):
            items.append(insert_item(ins))
    return items


def detect_bai(items: list[dict]) -> list[dict]:
    """Gợi ý ranh giới bài (source='auto') từ danh sách item hiệu lực. Section header set metadata
    cho các bài kế tiếp, không tự thành bài. Kèm gợi ý MỘT ranh giới dropped=True mở đầu dải rác
    cuối tài liệu (xem _detect_tail_drop). KHÔNG ghi DB — chỉ trả gợi ý cho UI."""
    out: list[dict] = []
    section: Optional[str] = None
    for it in items:
        line = first_line(it["text"])
        if not line:
            continue
        if SECTION_RE.match(line) and (TN_RE.search(line) or TL_RE.search(line)):
            section = "trắc nghiệm" if TN_RE.search(line) else "tự luận"
            continue  # header phần → chỉ set section
        m = BAI_RE.match(line)
        if not m:
            continue
        label = re.sub(r"\s+", " ", m.group(0).strip())
        out.append({
            "block_index": it["block_index"],
            "insert_id": it["insert_id"],
            "label": label,
            "section": section,
            "source": "auto",
            "dropped": False,
            "continuation": False,
        })
    tail = _detect_tail_drop(items, out)
    if tail is not None:
        out.append(tail)
    return out


def _detect_tail_drop(items: list[dict], bai: list[dict]) -> Optional[dict]:
    """
    Dò dải rác LIỀN MẠCH ở cuối tài liệu → gợi ý 1 ranh giới dropped=True mở đầu dải đó (migration 034).

    Quét NGƯỢC từ cuối, chỉ nhận item có type thuộc DROP_TYPES; gặp bất kỳ type nào khác
    (text/equation/table/image/insert) là DỪNG NGAY → không thể nuốt nội dung câu cuối. Cũng dừng khi
    chạm một mốc bài đã dò (MinerU thi thoảng gán "Câu 5" là header — không được nuốt mốc bài).

    Dùng `type` thô của MinerU chứ không dùng `is_header` hiệu lực: `is_header` đã bị
    override_text_level của admin can thiệp cho mục đích HIỂN THỊ, ở đây cần tín hiệu phân loại gốc.

    Trả None khi: chưa dò được bài nào (tài liệu này chunker bỏ qua sẵn), không có rác ở cuối, hoặc
    dải phủ luôn cả tài liệu (dò sai — thà không gợi ý còn hơn gợi ý xoá sạch).
    """
    if not bai:
        return None
    anchors = {(b["block_index"], b["insert_id"]) for b in bai}
    start = len(items)
    while start > 0:
        it = items[start - 1]
        if it["type"] not in DROP_TYPES:
            break
        if (it["block_index"], it["insert_id"]) in anchors:
            break
        start -= 1
    if not 0 < start < len(items):
        return None
    it = items[start]
    return {
        "block_index": it["block_index"],
        "insert_id": it["insert_id"],
        "label": None,
        "section": None,
        "source": "auto",
        "dropped": True,
        "continuation": False,
    }


def _nhan_moc(line: str, gioi_han: int = 80) -> str:
    """Nhãn hiển thị của mốc chương/mục: gộp khoảng trắng, cắt cho vừa thanh tiêu đề cụm.

    Khác `detect_bai` (chỉ giữ phần khớp regex, "Câu 1"): với sách thì CẢ DÒNG mới có nghĩa
    ("3.3.2. Tọa độ và chuyển cơ sở") — riêng mỗi "3.3.2." thì admin không đối chiếu nổi với sách giấy.
    """
    return re.sub(r"\s+", " ", (line or "").strip())[:gioi_han].rstrip()


def detect_muc(items: list[dict]) -> list[dict]:
    """Gợi ý ranh giới CHƯƠNG/MỤC cho giáo trình (source='auto') — song song `detect_bai` của đề thi.

    Luật GIAO (xem chú thích khối ở CHUONG_RE): chỉ item ĐANG là header mới được xét, và phải khớp
    một trong bốn mẫu — Chương N · Bài tập chương N · N.M[.K] · A.N (phụ lục). Header không khớp mẫu
    nào thì KHÔNG thành mốc: 5 heading nhiễu MinerU tự gán ("Định lý 1.12. Mỗi ma trận chỉ có…",
    "Phương pháp khử Gauss gồm các bước sau", "Tiếng Việt"…) rơi hết vào đây và trở lại làm văn bản
    thường, đúng bản chất của chúng.

    NGOẠI LỆ CÓ CHỦ ĐÍCH — bài tập: BÊN TRONG một cụm "Bài tập chương N", mỗi dòng đánh số "N.M."
    thành mốc riêng DÙ KHÔNG phải header. Đây là chỗ duy nhất luật giao được nới, và nới được vì ngữ
    cảnh đã khoá: đang ở trong cụm bài tập thì "3.14." chỉ có thể là số bài tập. Đổi lại mỗi bài tập
    là một chunk (~300 ký tự, đúng cỡ chunk đề thi) thay vì 20 bài dồn vào một vector nhoè.

    `section` của MỌI mốc là TÊN CHƯƠNG đang mở — chunk mang theo ngữ cảnh chương trong metadata,
    y như "trắc nghiệm"/"tự luận" đi vào chunk đề.

    KHÔNG kèm gợi ý cụm bỏ ở cuối như `detect_bai`: header/footer của sách nằm RẢI theo trang chứ
    không dồn về cuối thứ tự đọc (đo: 1.557 block chỉ có 2 block rác ở đầu, 1 ở cuối), nên phép quét
    ngược của `_detect_tail_drop` không có dải liền mạch nào để bắt.

    TRẦN + CHỒNG LẤN (chốt 20/08/2026, mirror SLIDE_TRAN/_cat_tran của detect_slide): mục/chương nào
    có tổng ký tự vượt MUC_TRAN bị cắt tiếp thành nhiều mảnh tại ranh giới ITEM (không xé giữa một
    item — sách không có khái niệm "trang" như slide để gom qua, item ĐÃ LÀ đơn vị nguyên tử). Mảnh
    k≥2 mang nhãn "{label} (k)" (giống hệt slide) và cờ continuation=True — chunker (app/chunking.py)
    đọc cờ này để chèn đuôi ~MUC_CHONG_LAN ký tự của mảnh liền trước vào đầu mảnh, bù ngữ cảnh bị cắt
    ngang. Cắt trần chạy như POST-PROCESS sau vòng quét GIAO ở trên (xem _ap_tran_muc ngay dưới đây,
    và _cat_tran_muc/MUC_TRAN cạnh _cat_tran của slide để đối chiếu song song) — áp dụng ĐỀU cho mọi
    loại mốc (chương/mục/bài tập/phụ lục), không phân biệt.
    """
    out: list[dict] = []
    positions: list[int] = []
    chuong: Optional[str] = None
    trong_bai_tap = False

    def moc(it: dict, label: str) -> dict:
        return {
            "block_index": it["block_index"],
            "insert_id": it["insert_id"],
            "label": label,
            "section": chuong,
            "source": "auto",
            "dropped": False,
            "continuation": False,  # luôn False ở đây — chỉ _ap_tran_muc bật cho mảnh k≥2
        }

    for idx, it in enumerate(items):
        line = first_line(it["text"])
        if not line:
            continue
        if it["is_header"]:
            if CHUONG_RE.match(line):
                chuong = _nhan_moc(line)
                trong_bai_tap = False
                out.append(moc(it, chuong))
                positions.append(idx)
            elif BAI_TAP_CHUONG_RE.match(line):
                trong_bai_tap = True
                out.append(moc(it, _nhan_moc(line)))
                positions.append(idx)
            elif MUC_RE.match(line) or PHU_LUC_RE.match(line):
                trong_bai_tap = False
                out.append(moc(it, _nhan_moc(line)))
                positions.append(idx)
            # Header không khớp mẫu nào: bỏ qua HẲN — không thành mốc, mà cũng KHÔNG tắt cờ bài tập,
            # vì một heading nhiễu lọt giữa danh sách bài tập không có nghĩa là danh sách đã hết.
        elif trong_bai_tap and MUC_RE.match(line):
            out.append(moc(it, _nhan_moc(line, 60)))
            positions.append(idx)
    return _ap_tran_muc(items, out, positions)


def _ap_tran_muc(items: list[dict], out: list[dict], positions: list[int]) -> list[dict]:
    """POST-PROCESS của detect_muc: cắt TRẦN mục/chương quá MUC_TRAN — chạy SAU khi luật GIAO đã dò
    xong bộ mốc GỐC, tách biệt "dò mốc" khỏi "cắt trần" (y hệt slide tách _trang_slide/luật gom cụm
    khỏi _cat_tran). `positions[i]` = vị trí của `out[i]` trong `items`, bắt bằng enumerate() ngay
    trong vòng quét chính — dùng trực tiếp thay vì dựng lại khoá neo vì đang có sẵn từ đúng một lượt.

    Mảnh k≥2 LUÔN lấy `section` từ chính mốc GỐC `b["section"]`, KHÔNG phải biến `chuong` (đã đóng lại
    trong closure `moc()` — tại thời điểm hàm này chạy nó có thể đã trỏ sang chương cuối tài liệu).
    """
    if not out:
        return out
    final: list[dict] = []
    for i, b in enumerate(out):
        start = positions[i]
        end = positions[i + 1] if i + 1 < len(out) else len(items)
        manh = _cat_tran_muc(items[start:end])
        if len(manh) == 1:
            final.append(b)
            continue
        for k, phan in enumerate(manh, 1):
            if k == 1:
                final.append(b)  # mảnh đầu GIỮ NGUYÊN mốc gốc (neo/nhãn/continuation không đổi)
                continue
            it0 = phan[0]
            final.append({
                "block_index": it0["block_index"],
                "insert_id": it0["insert_id"],
                "label": f"{b['label']} ({k})",
                "section": b["section"],
                "source": "auto",
                "dropped": False,
                "continuation": True,
            })
    return final


# ── Gom chunk cho SLIDE (doc_type='slides') ──────────────────────────────────
# Trần/sàn ký tự. Đo 18/08/2026 trên bộ slide thật (Perceptron & Neural Networks, môn Học máy, 49
# trang, 409 block): gom theo tiêu đề ra 18 cụm, median 1.635 ký tự — mỗi ngưỡng dưới đây nổ ĐÚNG 1
# lần (trần ở 'Backpropagation' 6.091 ký tự, sàn ở slide bìa 268). Chúng là luật CHỮA NGOẠI LỆ, không
# phải luật chính; sửa số ở đây thì đo lại bằng scripts/chunk_documents.py --dry-run.
# Sàn CỐ Ý để thấp: nó sinh ra để giết chunk THOÁI HOÁ (slide bìa 46 ký tự), không phải để ép đủ cỡ.
# Đã đo hướng ngược lại: nâng lên 600 thì sàn gộp DÂY CHUYỀN, 5 chủ đề 'Notes: …' khác nhau dồn vào
# một chunk 2.770 ký tự mang một nhãn ghép — đúng thứ luật tiêu đề sinh ra để tránh.
SLIDE_TRAN = 3500
SLIDE_SAN = 300


def _trang_slide(sach: list[dict]) -> list[dict]:
    """`sach` (item hiệu lực, block rác đã bị `effective_items` bỏ) → danh sách TRANG theo thứ tự
    đọc: {dau, tieu_de, n}.

    Cắt trang mới khi `page_idx` ĐỔI so với item liền trước — gom theo RUN chứ không gom theo số
    trang. Nhờ vậy tài liệu có page_idx lặp hoặc nhảy (nhiều file slide nối lại rồi nộp một thể) vẫn
    ra đúng thứ tự đọc thay vì trộn các trang trùng số vào nhau.

    Block chèn tay (page_idx=None) KẾ THỪA trang của item liền trước: để nó tự mở một "trang" riêng
    thì phép đếm ký tự của trần/sàn lệch, và tệ hơn là nó thành điểm neo của một ranh giới.

    `tieu_de` = item ĐẦU TIÊN của trang có `is_header`. Dùng `is_header` chứ không dùng `text_level`
    thô vì effective_items đã áp `override_text_level` của admin ⇒ tiêu đề MinerU bắt sai thì admin
    bật/tắt được ngay trên trang duyệt, không phải sửa code.
    """
    trang: list[dict] = []
    hien = None
    for it in sach:
        p = it["page_idx"]
        if p is None and trang:
            p = hien
        if not trang or p != hien:
            trang.append({"dau": it, "tieu_de": None, "n": 0})
            hien = p
        t = trang[-1]
        t["n"] += len((it["text"] or "").strip())
        if t["tieu_de"] is None and it["is_header"]:
            t["tieu_de"] = _nhan_moc(first_line(it["text"]))
    return trang


def _co(cum: dict) -> int:
    return sum(t["n"] for t in cum["trang"])


def _cat_tran(trang: list[dict]) -> list[list[dict]]:
    """Cụm quá SLIDE_TRAN → cắt greedy, CHỈ tại ranh giới trang (không bao giờ xé đôi một slide).

    Một trang đơn lẻ đã vượt trần thì để nguyên — thà một chunk quá dài còn hơn nửa slide mất ngữ
    cảnh. scripts/chunk_documents.py gắn cờ '⚠ DÀI' cho ca đó.
    """
    if sum(t["n"] for t in trang) <= SLIDE_TRAN:
        return [trang]
    manh: list[list[dict]] = []
    cur: list[dict] = []
    n = 0
    for t in trang:
        if cur and n + t["n"] > SLIDE_TRAN:
            manh.append(cur)
            cur, n = [], 0
        cur.append(t)
        n += t["n"]
    if cur:
        manh.append(cur)
    return manh


def detect_slide(items: list[dict]) -> list[dict]:
    """Gợi ý ranh giới chunk cho SLIDE (source='auto') — luật thứ ba, song song detect_bai/detect_muc.

    Không có regex nào ở đây, và đó là điểm mạnh: mốc lấy từ TIÊU ĐỀ SLIDE (block đầu trang mang
    text_level HOẶC được MinerU gán type='header' — effective_items nhận cả hai), thứ mà mọi công cụ
    làm slide đều sinh ra. Đo trên bộ 49 trang: 49/49 trang có đúng một heading. Gom trang liên tiếp
    cùng tiêu đề → 18 cụm ĐÚNG NGỮ NGHĨA ('Backpropagation' 7 trang, 'Eg.1. XOR Bitwise Operator'
    5 trang); trang không mang tiêu đề (slide "(tiếp)") tự hút vào cụm phía trên.

    Luật này MIỄN NHIỄM với chuyện user nối nhiều file slide vào một PDF rồi nộp, hoặc tách một file
    ra nhiều phần — tiêu đề đi theo nội dung chứ không theo ranh giới file.

    Bốn bước, mỗi bước thuần hàm:
      1. bỏ rác → gom thành TRANG (xem _trang_slide).
      2. gom trang liên tiếp cùng tiêu đề thành CỤM. Cụm đầu luôn mở ở trang đầu ⇒ slide KHÔNG có
         front-matter bị bỏ (khác đề thi, nơi phần trước mốc đầu tiên là metadata trùng lặp).
      3. SÀN: cụm quá nhỏ gộp vào cụm liền kề.
      4. TRẦN: cụm quá to cắt tại ranh giới trang; mảnh thứ k≥2 gắn hậu tố '(k)'.

    KHÔNG chồng lấn (overlap) như dự tính cho giáo trình: cụm slide đã là đơn vị khép kín, mà
    routes/chat.py chỉ lấy MỘT chunk cho mỗi document (DISTINCT ON) nên overlap không mua được gì,
    chỉ nhân đôi nguyên một trang slide.

    BỘ SLIDE KHÔNG CÓ TIÊU ĐỀ NÀO (PowerPoint xuất phẳng) không cần nhánh riêng: không trang nào đổi
    tiêu đề ⇒ cả tài liệu là MỘT cụm ⇒ bước 4 cắt greedy theo trần. Mô phỏng trên chính bộ đo sau
    khi xoá sạch text_level: 9 chunk, 2.264-3.371 ký tự. Đây là lưới an toàn cho các bộ slide sau,
    vì luật tiêu đề mới nghiệm trên đúng MỘT bộ, của MỘT giảng viên, làm bằng Beamer.
    """
    # KHÔNG lọc rác ở đây: `items` đến từ `effective_items`, nơi mặc định `is_rac` và quyết định
    # duyệt của admin đã hoà làm một. Lọc thêm lần nữa là lật ngược lại đúng cái admin vừa bấm "Giữ".
    trang = _trang_slide(items)
    if not trang:
        return []

    # 2. Gom cụm. Mở cụm mới khi trang có tiêu đề VÀ tiêu đề đó khác cái đang mở; trang không có
    #    tiêu đề nối vào cụm đang mở.
    cum: list[dict] = []
    dang_mo: Optional[str] = None
    for t in trang:
        if not cum or (t["tieu_de"] is not None and t["tieu_de"] != dang_mo):
            cum.append({"nhan": [], "trang": []})
        c = cum[-1]
        c["trang"].append(t)
        if t["tieu_de"] is not None:
            if t["tieu_de"] not in c["nhan"]:
                c["nhan"].append(t["tieu_de"])
            dang_mo = t["tieu_de"]

    # 3. SÀN. Một vòng lặp lo cả hai ca: cụm hiện tại quá nhỏ → gộp LÙI vào cụm trước; cụm TRƯỚC quá
    #    nhỏ (điển hình là slide bìa, cụm đầu tài liệu) → cụm hiện tại gộp TỚI. Nhãn gộp theo, để
    #    admin nhìn nhãn là biết cụm này vốn là mấy cụm.
    gop: list[dict] = []
    for c in cum:
        if gop and (_co(c) < SLIDE_SAN or _co(gop[-1]) < SLIDE_SAN):
            gop[-1]["trang"] += c["trang"]
            gop[-1]["nhan"] += [n for n in c["nhan"] if n not in gop[-1]["nhan"]]
        else:
            gop.append(c)

    # 4. TRẦN + phát ranh giới, neo vào item ĐẦU TIÊN của mảnh.
    out: list[dict] = []
    for c in gop:
        for k, manh in enumerate(_cat_tran(c["trang"]), 1):
            it = manh[0]["dau"]
            # Cụm không có tiêu đề nào (bộ slide phẳng) → lấy dòng đầu làm nhãn, còn hơn để trống.
            nhan = _nhan_moc(" · ".join(c["nhan"]) or first_line(it["text"]))
            out.append({
                "block_index": it["block_index"],
                "insert_id": it["insert_id"],
                # `section` để trống: slide không có cấp "chương"/"phần" nào để chunk kế thừa như
                # giáo trình (tên chương) hay đề thi (trắc nghiệm/tự luận).
                "label": (f"{nhan} ({k})" if k > 1 else nhan) or None,
                "section": None,
                "source": "auto",
                "dropped": False,
                "continuation": False,
            })
    return out


# ── TRẦN + CHỒNG LẤN cho GIÁO TRÌNH (book) ────────────────────────────────────
# Mirror SLIDE_TRAN ở trên, thêm CHỒNG LẤN — slide không cần vì mỗi cụm đã là một chủ đề khép kín
# (routes/chat.py chỉ lấy 1 chunk/document nên overlap không mua được gì, xem docstring detect_slide).
# Sách thì khác: MUC_TRAN cắt GIỮA một mục dài, mảnh sau có thể mở đầu bằng "...như đã nói ở trên" mà
# không còn "ở trên" nào trong chunk của nó — chồng lấn ~300 ký tự chữa đúng ca đó.
#
# Trị số khớp đúng comment cũ ở app/chunking.py::CHUNK_DOC_TYPES (mục dài nhất đo được 17.629 ký tự
# trên quyển ĐSTT, vượt xa 2.048 token input của gemini-embedding-001).
MUC_TRAN = 3500
MUC_CHONG_LAN = 300


def _cat_tran_muc(nhom: list[dict]) -> list[list[dict]]:
    """Mục/chương quá MUC_TRAN → cắt greedy, CHỈ tại ranh giới ITEM (mirror _cat_tran của slide, nhưng
    sách không có khái niệm 'trang' để gom qua trước — item NGUYÊN VẸN đã là đơn vị nguyên tử, không
    có tầng trung gian như _trang_slide).

    Một item đơn lẻ đã vượt trần thì để nguyên — thà một mảnh quá dài còn hơn xé giữa câu.
    scripts/chunk_documents.py gắn cờ '⚠ DÀI' cho ca đó (LONG_CONTENT ở app/chunking.py).
    """
    if sum(len((it["text"] or "").strip()) for it in nhom) <= MUC_TRAN:
        return [nhom]
    manh: list[list[dict]] = []
    cur: list[dict] = []
    n = 0
    for it in nhom:
        c = len((it["text"] or "").strip())
        if cur and n + c > MUC_TRAN:
            manh.append(cur)
            cur, n = [], 0
        cur.append(it)
        n += c
    if cur:
        manh.append(cur)
    return manh
