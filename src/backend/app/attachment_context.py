"""
Đính kèm PDF trong chat (Plan B, B4): chọn đoạn file nào đi vào một lượt hỏi, và cấp số trích dẫn cho file.

Nơi gọi duy nhất là `routes/chat.py::chat_answer`. Module này không gọi mạng: vector câu hỏi là `_vec_lit` mà
`retrieve()` đã embed sẵn, nên chọn chunk file chỉ tốn hai câu SQL trong lần acquire vốn có của lượt `generate`.
Câu thuần metadata (`list`, không embed) thì không đọc file, kể cả khi hội thoại có file: chốt 25/10/2026.

🚨 File KHÔNG đi qua `source_ids` / `context_ids` / `cite_map` / `_nguon_cu` / `_dung_lai_nguon`: các đường đó tra
bảng `documents`. File có sổ riêng ở `chat_answers` (migration 076): `attachment_chunks` (snapshot đoạn đã đọc),
`attachment_cite_map` (số bền của từng file, cùng dãy với số tài liệu kho nhưng không bao giờ trùng).
"""

import uuid
from typing import Optional

# Ngân sách chữ cho phần file mỗi lượt, NGOÀI `answering.MAX_CONTEXT_CHARS` (giống `TRAN_NHAC_LAI`): file của
# người dùng không được ăn chỗ của đề thi trong kho, và ngược lại.
ATTACH_CONTEXT_CHARS = 8000
# Tổng chữ của mọi file `ready` trong hội thoại không quá mức này ⇒ đưa TRỌN, không chọn. Đề thi vài trang rơi
# vào đây, và câu "giải câu 3" cần cả đề chứ không cần 2 đoạn khớp nhất.
ATTACH_SMALL_FILE_CHARS = 6000
ATTACH_TOPK = 6          # số ứng viên cosine xét ngưỡng
ATTACH_ALWAYS_TOP = 2    # luôn vào dù điểm thấp: câu kiểu "tóm tắt file này" khớp kém với mọi đoạn
# Ngưỡng cho ứng viên thứ 3 trở đi. Đo trên dev 25/10/2026 (2 file thống kê, 70 đoạn): câu đúng nội dung file có
# top 6 trong 0,675–0,824 (thấp nhất là câu "tóm tắt"), câu ngoài lề 0,529–0,593 ⇒ ngưỡng nằm giữa khe. Bản đầu
# ước 0,55 thì 4/7 câu ngoài lề lọt đủ 4 đoạn.
ATTACH_MIN_SIM = 0.63
ATTACH_NEIGHBORS = 1     # kèm đoạn ±1 của các đoạn luôn vào, nếu còn ngân sách

PROCESSING_STATUSES = ("uploaded", "extracting", "embedding")

# Mọi file của hội thoại, KỂ CẢ đã xoá: file đã xoá mà từng có số vẫn cần tên cho thẻ danh tính rỗng.
_FILES_SQL = """
SELECT id, file_name, status, deleted_at
FROM chat_attachments
WHERE conversation_id = $1
ORDER BY created_at, id
"""

# Chỉ điểm và độ dài, KHÔNG kéo `content`: file 150 trang có vài trăm chunk mà một lượt chỉ dùng vài cái.
# `ch.extraction_id = a.active_extraction_id`: phiên bản đang dùng, bản trích cũ của lần xử lý lại không lọt vào.
_SCORE_SQL = """
SELECT ch.id, ch.attachment_id, ch.extraction_id, ch.chunk_index, a.file_name,
       length(ch.content) AS n_chars,
       1 - (ch.embedding <=> $2::vector) AS score
FROM chat_attachment_chunks ch
JOIN chat_attachments a ON a.id = ch.attachment_id AND ch.extraction_id = a.active_extraction_id
WHERE ch.conversation_id = $1 AND a.conversation_id = $1
  AND a.status = 'ready' AND a.deleted_at IS NULL
ORDER BY a.created_at, a.id, ch.chunk_index
"""

_CONTENT_SQL = """
SELECT id, content, page_from, page_to, heading_path
FROM chat_attachment_chunks
WHERE id = ANY($1::uuid[])
"""


async def load_files(conn, conv_id: uuid.UUID) -> list[dict]:
    """Mọi file của hội thoại theo thứ tự gửi → `[{id, file_name, status, deleted}]`."""
    rows = await conn.fetch(_FILES_SQL, conv_id)
    return [
        {"id": str(r["id"]), "file_name": r["file_name"], "status": r["status"],
         "deleted": r["deleted_at"] is not None}
        for r in rows
    ]


def select_chunks(rows: list[dict], budget: Optional[int] = None, small_total: Optional[int] = None) -> list[dict]:
    """Chọn chunk cho lượt này. Thuần, không đụng DB.

    `rows` theo thứ tự đọc (file rồi `chunk_index`), mỗi dòng cần `attachment_id`, `chunk_index`, `n_chars`,
    `score` (None = chunk chưa có vector). Trả các dòng được chọn, vẫn theo thứ tự đọc: đảo thứ tự là đưa cho
    model một tài liệu bị xáo đoạn.

    Tổng nhỏ (≤ `small_total`, mặc định `ATTACH_SMALL_FILE_CHARS`) thì lấy hết. Ngược lại xét theo ưu tiên:
    `ATTACH_ALWAYS_TOP` đoạn cao điểm nhất, rồi phần còn lại của top `ATTACH_TOPK` đạt `ATTACH_MIN_SIM`, rồi láng
    giềng ±`ATTACH_NEIGHBORS` của các đoạn luôn vào. Đổ vào `budget` (mặc định `ATTACH_CONTEXT_CHARS`): đoạn không
    vừa thì bỏ qua và xét đoạn sau (khác `answering._do_nguon` dừng hẳn: ở đây thứ tự ưu tiên không phải thứ hạng
    của cùng một danh sách). Đoạn đầu luôn vào dù to hơn cả ngân sách, để file có mặt thì luôn có chữ.

    Panel tài liệu (`document_chat`) truyền ngân sách riêng; file đính kèm chat dùng mặc định. Mặc định đọc hằng
    lúc gọi chứ không lúc định nghĩa hàm, để test monkeypatch hằng vẫn có tác dụng.
    """
    if not rows:
        return []
    budget = ATTACH_CONTEXT_CHARS if budget is None else budget
    small_total = ATTACH_SMALL_FILE_CHARS if small_total is None else small_total
    if sum(r["n_chars"] for r in rows) <= small_total:
        return list(rows)

    # `reverse=True` vẫn giữ ổn định: hai đoạn bằng điểm thì đoạn đứng trước trong file xếp trước.
    xep = sorted(rows, key=lambda r: r["score"] if r["score"] is not None else -1.0, reverse=True)
    luon = xep[:ATTACH_ALWAYS_TOP]
    dat = [r for r in xep[ATTACH_ALWAYS_TOP:ATTACH_TOPK]
           if r["score"] is not None and r["score"] >= ATTACH_MIN_SIM]
    vi_tri = {(r["attachment_id"], r["chunk_index"]): r for r in rows}
    lang_gieng = []
    for r in luon:
        for d in range(1, ATTACH_NEIGHBORS + 1):
            for idx in (r["chunk_index"] - d, r["chunk_index"] + d):
                if (n := vi_tri.get((r["attachment_id"], idx))) is not None:
                    lang_gieng.append(n)

    chon: list[dict] = []
    da_xet: set = set()
    tong = 0
    for r in (*luon, *dat, *lang_gieng):
        khoa = (r["attachment_id"], r["chunk_index"])
        if khoa in da_xet:
            continue
        da_xet.add(khoa)
        if chon and tong + r["n_chars"] > budget:
            continue
        chon.append(r)
        tong += r["n_chars"]
    thu_tu = {id(r): i for i, r in enumerate(rows)}
    return sorted(chon, key=lambda r: thu_tu[id(r)])


async def pick_chunks(conn, conv_id: uuid.UUID, vec_lit: str) -> list[dict]:
    """Đoạn file cho lượt này → `[{attachment_id, file_name, extraction_id, chunks: [...]}]`, theo thứ tự gửi file.

    Mỗi chunk: `{chunk_index, page_from, page_to, heading_path, content}`, cũng là hình dạng snapshot ghi vào
    `chat_answers.attachment_chunks`. File không có đoạn nào được chọn thì không có mặt.
    """
    rows = [dict(r) for r in await conn.fetch(_SCORE_SQL, conv_id, vec_lit)]
    chon = select_chunks(rows)
    if not chon:
        return []
    noi_dung = {r["id"]: r for r in await conn.fetch(_CONTENT_SQL, [r["id"] for r in chon])}
    ra: list[dict] = []
    for r in chon:
        fid = str(r["attachment_id"])
        if not ra or ra[-1]["attachment_id"] != fid:
            ra.append({"attachment_id": fid, "file_name": r["file_name"],
                       "extraction_id": str(r["extraction_id"]), "chunks": []})
        c = noi_dung[r["id"]]
        ra[-1]["chunks"].append({
            "chunk_index": r["chunk_index"], "page_from": c["page_from"], "page_to": c["page_to"],
            "heading_path": c["heading_path"], "content": c["content"],
        })
    return ra


def number_files(in_prompt: list[str], old_map: dict[str, int], ban_do: dict[str, int]) -> dict[str, int]:
    """Bản đồ số của file sau lượt này. Thuần; `old_map` không bị sửa.

    File đã có số giữ số đó mãi, kể cả khi đã xoá. File lần đầu vào prompt nhận số kế tiếp sau MỌI số đang có, của
    file lẫn của tài liệu kho (`ban_do`), theo thứ tự `in_prompt`. Gọi SAU vòng thu hồi số của `chat_answer`: số kho
    vừa bị thu hồi thì chưa ai thấy, nên file lấy lại số đó cũng không trùng với thứ gì.
    """
    ra = dict(old_map)
    ke_tiep = max([*ban_do.values(), *ra.values()], default=0) + 1
    for fid in in_prompt:
        if fid not in ra:
            ra[fid] = ke_tiep
            ke_tiep += 1
    return ra


def _ten(files: list[dict]) -> str:
    return ", ".join(f"“{f['file_name']}”" for f in files)


def processing_notice(files: list[dict]) -> Optional[str]:
    """Câu báo cho file chưa xử lý xong lúc hỏi. Lượt vẫn chạy như không có các file đó."""
    dang_doc = [f for f in files if f["status"] in PROCESSING_STATUSES and not f["deleted"]]
    if not dang_doc:
        return None
    return f"File {_ten(dang_doc)} đang được đọc, câu trả lời này chưa dùng tới nó."


def budget_notice(files: list[dict]) -> Optional[str]:
    """Câu báo khi lượt bị trần chặn mà hội thoại có file dùng được: file chỉ đi vào lượt `generate`."""
    if any(f["status"] == "ready" and not f["deleted"] for f in files):
        return "File đính kèm chỉ dùng được khi còn hạn mức."
    return None
