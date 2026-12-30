"""
Định dạng gói CORPUS chuyển giữa hai môi trường + toàn bộ phép remap — THUẦN, không đụng DB.

Vì sao phải có lớp này: `documents.id` được sinh ĐỘC LẬP ở mỗi môi trường (`import_documents.py`
chạy riêng trên dev và trên prod, mỗi bên `gen_random_uuid()` một kiểu). Cùng một đề
`…/Giải tích 1/Cuối kì hè (2023-2024).jpg` mang id khác nhau ở hai bên, mà cả 4 bảng corpus lẫn tên
file ZIP MinerU đều khoá theo id đó ⇒ KHÔNG có đường dump-and-restore thẳng. Gói này thay mọi khoá
ngoại bằng DANH TÍNH BỀN trước khi rời máy:

    document_id  →  documents.image_path      (bên nhận tra ngược ra id của mình)
    reviewed_by / created_by  →  users.email  (FK users được thực thi; id dev sang là insert fail)

⚠ KHÔNG dùng `content_hash` làm khoá nối. Đo trên chính 99 đề đang có: 99 `image_path` phân biệt
nhưng chỉ 98 `content_hash` phân biệt (hai file trùng nội dung, `Cuối kì hè (2023-2024)` và bản
`(1)`) — khoá theo hash là gán nhầm hai đề vào nhau trong im lặng. `import_documents.py` cũng đã coi
`image_path` là danh tính liên môi trường (nó skip theo cột này), nên đây là bám thiết kế sẵn có.

🚨 **Cột jsonb đi bằng TEXT THÔ của Postgres, cố ý không parse sang object Python.** Lớp duyệt gắn
vào bản OCR qua `blocks_hash = md5(blocks::text)`; lệch một byte là 882 dòng duyệt stale cùng lúc,
sign-off mất hiệu lực, `chunk_documents` sinh 0 chunk — và KHÔNG có lỗi nào được ném ra. Round-trip
qua `json.loads`/`json.dumps` của Python thì số thực có thể in ra khác (`1e-05`, `102.0` …) và hash
đổi. Còn `blocks::text` chính LÀ dạng chuẩn hoá của jsonb: đưa lại cho `::jsonb` thì Postgres dựng
đúng giá trị cũ. Nhờ vậy hash kiểm được ở CẢ HAI đầu — xem `md5_text`.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

BUNDLE_VERSION = 1


class BundleError(Exception):
    """Gói hỏng hoặc bên nhận thiếu thứ để nối — luôn phải DỪNG, không bao giờ bỏ qua lặng lẽ."""


@dataclass(frozen=True)
class TableSpec:
    """
    Mô tả một bảng corpus. Chép cột theo mô tả thay vì viết tay hai chiều: chiều xuất và chiều nhập
    sinh ra từ CÙNG một danh sách nên không thể lệch nhau — đó là loại lỗi im lặng nhất ở đây.
    """

    table: str
    cols: tuple[str, ...]                                  # chép nguyên văn, khoá bundle = tên cột
    user_cols: tuple[str, ...] = ()                        # FK users → bundle giữ '<col>_email'
    json_cols: frozenset[str] = field(default_factory=frozenset)   # jsonb → text thô (xem docstring)
    ts_cols: frozenset[str] = field(default_factory=frozenset)     # timestamptz → ISO-8601
    uuid_cols: frozenset[str] = field(default_factory=frozenset)   # uuid → str
    bytea_cols: frozenset[str] = field(default_factory=frozenset)  # bytea → hex
    order_by: str = "document_id"   # xuất theo thứ tự cố định ⇒ hai lần xuất cho ra file giống nhau

    @property
    def all_cols(self) -> tuple[str, ...]:
        """Thứ tự cột dùng chung cho INSERT và cho tuple tham số — document_id luôn là $1."""
        return ("document_id",) + self.cols + self.user_cols


# `id` của inserts/boundaries GIỮ NGUYÊN uuid của bên gửi: bên nhận chưa có dòng nào trong hai bảng
# này nên không thể đụng, và boundary neo vào insert qua `insert_id` — đổi id là đứt neo.
CONTENT = TableSpec(
    table="document_content",
    cols=("markdown", "blocks", "model_version", "source", "page_count",
          "created_at", "updated_at", "reviewed_at", "reviewed_blocks_hash"),
    user_cols=("reviewed_by",),
    json_cols=frozenset({"blocks"}),
    ts_cols=frozenset({"created_at", "updated_at", "reviewed_at"}),
)

REVIEWS = TableSpec(
    table="document_block_reviews",
    cols=("block_index", "verdict", "replacement_text", "reason", "block", "blocks_hash",
          "reviewed_at", "override_text_level", "image_name", "image_data", "image_page",
          "image_bbox"),
    user_cols=("reviewed_by",),
    json_cols=frozenset({"block", "image_bbox"}),
    ts_cols=frozenset({"reviewed_at"}),
    bytea_cols=frozenset({"image_data"}),
    order_by="document_id, block_index",
)

INSERTS = TableSpec(
    table="document_block_inserts",
    cols=("id", "after_block_index", "text", "text_level", "blocks_hash", "created_at"),
    user_cols=("created_by",),
    ts_cols=frozenset({"created_at"}),
    uuid_cols=frozenset({"id"}),
    order_by="document_id, after_block_index, created_at",
)

BOUNDARIES = TableSpec(
    table="document_bai_boundaries",
    cols=("id", "block_index", "insert_id", "label", "section", "source", "dropped", "continuation",
          "blocks_hash", "created_at"),
    user_cols=("created_by",),
    ts_cols=frozenset({"created_at"}),
    uuid_cols=frozenset({"id", "insert_id"}),
    order_by="document_id, created_at, id",
)

# Khoá trong bundle → spec. Thứ tự này CŨNG là thứ tự INSERT: boundaries neo vào inserts nên phải
# đi sau; content đi đầu vì ba bảng kia đều nói về nó.
SPECS: dict[str, TableSpec] = {
    "reviews": REVIEWS,
    "inserts": INSERTS,
    "boundaries": BOUNDARIES,
}


def md5_text(text: str) -> str:
    """md5 của chuỗi UTF-8 — khớp `md5(blocks::text)` của Postgres khi text là bản jsonb thô."""
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def decode_bundle_bytes(raw: bytes) -> str:
    """
    Byte thô của gói → chuỗi, TỰ NHẬN ENCODING theo BOM.

    Vì sao cần: gói được dựng trên máy dev Windows rồi mới scp sang. Trong **Windows PowerShell 5.1,
    `>` là alias của `Out-File`, mặc định encoding `Unicode` = UTF-16LE kèm BOM** — cùng một lệnh
    chạy đúng trong Git Bash lại cho ra file gấp đôi dung lượng trong PowerShell. Đọc thẳng bằng
    UTF-8 thì `json.load` chết ở ký tự đầu tiên với thông báo `Expecting value: line 1 column 1`,
    tức là triệu chứng trỏ vào nội dung JSON trong khi bệnh nằm ở cái shell của ba bước trước đó.
    (Đã vấp thật 06/08/2026.) Nhận BOM thì cả hai lối đều chạy, không phải dặn ai nhớ gì.

    ⚠ Thứ tự kiểm CÓ Ý: BOM của UTF-32LE (`FF FE 00 00`) mở đầu bằng đúng BOM của UTF-16LE
    (`FF FE`) — kiểm UTF-16 trước thì file UTF-32 bị đọc nhầm thành chuỗi rỗng xen null.

    Không có BOM thì vẫn suy ra được, vì gói LUÔN mở đầu bằng `{`: byte đầu `7B 00` chỉ có thể là
    UTF-16LE, `00 7B` là UTF-16BE… Không có mẹo này thì UTF-16 thiếu BOM vẫn **decode UTF-8 trót
    lọt** (byte null là ký tự hợp lệ) và chỉ chết ở `json.loads` với đúng cái thông báo mù mờ cũ.
    """
    if not raw.strip():
        raise BundleError(
            "gói RỖNG. Trên Windows PowerShell, `... > corpus.json` tạo file trước rồi mới chạy "
            "lệnh, nên lệnh fail vẫn để lại file 0 byte — kiểm `ls -la corpus.json` ở máy dựng gói."
        )
    if raw[:4] in (b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff"):
        return raw.decode("utf-32")      # codec tự đọc BOM để biết LE hay BE, và tự bỏ BOM
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    if raw[:3] == b"\xef\xbb\xbf":
        return raw.decode("utf-8-sig")   # UTF-8 kèm BOM: 3 byte đầu phải bỏ, json không nuốt được
    for mo_dau, enc in ((b"\x7b\x00\x00\x00", "utf-32-le"), (b"\x00\x00\x00\x7b", "utf-32-be"),
                        (b"\x7b\x00", "utf-16-le"), (b"\x00\x7b", "utf-16-be")):
        if raw.startswith(mo_dau):
            return raw.decode(enc)
    return raw.decode("utf-8")


# ── Chiều XUẤT: dòng DB → mục bundle ──────────────────────────────────────────────────────────────

def _out(spec: TableSpec, col: str, value):
    if value is None:
        return None
    if col in spec.bytea_cols:
        return value.hex()
    if col in spec.ts_cols:
        return value.isoformat()
    if col in spec.uuid_cols:
        return str(value)
    return value  # json_cols đã được SELECT ra dạng text; còn lại là kiểu nguyên thuỷ


def select_sql(spec: TableSpec) -> str:
    """
    SELECT dựng TỪ spec (đối xứng với `insert_sql`). Cột jsonb lấy ra bằng `::text` — đó là bản
    chuẩn hoá của Postgres, thứ mà `md5(blocks::text)` đã băm và `::jsonb` dựng lại được y nguyên.
    """
    cols = ", ".join(
        f"{c}::text AS {c}" if c in spec.json_cols else c
        for c in spec.cols + spec.user_cols
    )
    return (f"SELECT document_id, {cols} FROM {spec.table} "
            f"WHERE document_id = ANY($1::uuid[]) ORDER BY {spec.order_by}")


def row_to_entry(spec: TableSpec, row, email_of: dict) -> dict:
    """
    Một dòng DB → một mục bundle. `email_of` tra `users.id → email`; id không tra được thì để None
    (FK là ON DELETE SET NULL, tức DB đã coi "không rõ ai duyệt" là hợp lệ).
    """
    entry = {c: _out(spec, c, row[c]) for c in spec.cols}
    for c in spec.user_cols:
        entry[f"{c}_email"] = email_of.get(row[c]) if row[c] is not None else None
    return entry


# ── Chiều NHẬP: mục bundle → tham số INSERT ───────────────────────────────────────────────────────

def _in(spec: TableSpec, col: str, value):
    if value is None:
        return None
    if col in spec.bytea_cols:
        return bytes.fromhex(value)
    if col in spec.ts_cols:
        return datetime.fromisoformat(value)
    if col in spec.uuid_cols:
        return UUID(value)
    return value  # json_cols giữ nguyên text, SQL cast ::jsonb


def insert_sql(spec: TableSpec) -> str:
    """
    INSERT dựng TỪ spec để không thể lệch với chiều xuất. Cột jsonb mang text thô nên phải cast
    tường minh `$n::jsonb`; không cast thì asyncpg gửi text và Postgres từ chối.
    """
    cols = spec.all_cols
    ph = [f"${i}::jsonb" if c in spec.json_cols else f"${i}" for i, c in enumerate(cols, 1)]
    return f"INSERT INTO {spec.table} ({', '.join(cols)}) VALUES ({', '.join(ph)})"


def entry_to_params(spec: TableSpec, entry: dict, document_id: UUID, user_id_of: dict) -> tuple:
    """
    Mục bundle → tuple tham số theo đúng `spec.all_cols`.

    Email không tra ra id trên máy nhận thì NÉM LỖI chứ không hạ về NULL: FK users được thực thi,
    hạ ngầm là đánh mất thông tin ai duyệt mà không ai biết. Bên gọi bắt lỗi này rồi abort cả gói.
    """
    params = [document_id]
    params += [_in(spec, c, entry.get(c)) for c in spec.cols]
    for c in spec.user_cols:
        email = entry.get(f"{c}_email")
        if email is None:
            params.append(None)
            continue
        if email not in user_id_of:
            raise BundleError(f"{spec.table}.{c}: không có user nào mang email {email!r} ở đây")
        params.append(user_id_of[email])
    return tuple(params)


# ── Kiểm gói ──────────────────────────────────────────────────────────────────────────────────────

def check_version(bundle: dict) -> None:
    got = bundle.get("version")
    if got != BUNDLE_VERSION:
        raise BundleError(f"gói version={got!r}, script này đọc version={BUNDLE_VERSION}")


def check_transit_integrity(bundle: dict) -> None:
    """
    Gói có bị hỏng trên đường đi không — kiểm TRƯỚC khi nối DB, bằng chính `blocks_hash` sẵn có.

    Vì sao không tin vào việc "JSON parse được là ổn": gói đi từ máy dev Windows qua scp. PowerShell
    khi hứng đầu ra của lệnh native sẽ **decode byte UTF-8 bằng codepage OEM của console rồi mã hoá
    lại** — `Toán-Cơ-Tin học` biến thành `To├ín-C╞í-Tin hß╗ìc`. JSON vẫn hợp lệ, vẫn parse trót lọt,
    chỉ có chữ là sai. Đường dẫn có dấu thì cổng `image_path` bắt được, nhưng markdown và text
    block thì KHÔNG có gì bắt — chúng đi thẳng vào corpus rồi vào vector. (Đã vấp thật 06/08/2026.)

    `blocks_hash` là md5 do Postgres bên gửi tính trên đúng chuỗi `blocks`. Nội dung lệch một byte
    là hash lệch. Nên phép kiểm này bắt được MỌI kiểu hỏng trên đường: mojibake, cắt cụt, editor tự
    ý format lại — mà không cần đoán nguyên nhân.
    """
    hong = [
        d["image_path"] for d in bundle["documents"]
        if md5_text(d["content"]["blocks"]) != d["blocks_hash"]
    ]
    if not hong:
        return
    raise BundleError(
        f"{len(hong)}/{len(bundle['documents'])} đề có nội dung KHÔNG khớp blocks_hash của bên gửi "
        "⇒ gói đã hỏng trên đường đi, KHÔNG phải lỗi dữ liệu gốc.\n"
        "Thủ phạm hay gặp nhất: dựng gói bằng `... > corpus.json` trong Windows PowerShell — nó ghi "
        "UTF-16 và bẻ luôn chữ tiếng Việt qua codepage OEM. Chạy lệnh đó trong Git Bash rồi scp lại.\n"
        "Đề đầu tiên lệch: " + hong[0]
    )


def resolve_documents(bundle: dict, id_of_path: dict) -> list[tuple[dict, UUID]]:
    """
    Ghép từng đề trong gói với `documents.id` của máy nhận theo `image_path`.

    Thiếu đường dẫn nào là NÉM LỖI kèm danh sách đầy đủ, KHÔNG bỏ qua: gói được dựng từ tập đề đã
    duyệt xong, thiếu một đề nghĩa là hai bên đã lệch kho file — im lặng bỏ qua thì corpus lên thiếu
    mà mọi con số vẫn trông hợp lệ.
    """
    missing = [d["image_path"] for d in bundle["documents"] if d["image_path"] not in id_of_path]
    if missing:
        raise BundleError(
            f"{len(missing)}/{len(bundle['documents'])} đề trong gói không có image_path tương ứng "
            "ở đây (kho file hai bên đã lệch):\n  - " + "\n  - ".join(missing)
        )
    return [(d, id_of_path[d["image_path"]]) for d in bundle["documents"]]


def zip_rename_pairs(bundle: dict, id_of_path: dict) -> list[tuple[str, str]]:
    """
    (tên ZIP bên gửi, tên ZIP bên nhận) cho từng đề có ZIP.

    Backend đọc ZIP bằng `MINERU_ZIPS_DIR / f"{document_id}.zip"` (app/routes/ocr.py) nên không đổi
    tên là trang duyệt trắng ảnh — mà DB thì vẫn đầy đủ, không có triệu chứng nào khác.
    """
    return [
        (d["zip"], f"{doc_id}.zip")
        for d, doc_id in resolve_documents(bundle, id_of_path)
        if d.get("zip")
    ]
