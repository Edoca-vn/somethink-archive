"""
Phép remap của gói corpus (`scripts/corpus_bundle.py`) — thuần, không đụng DB.

Vì sao đáng test riêng: cả ba cách hỏng ở đây đều IM LẶNG. Khoá nối sai thì lớp duyệt của đề này
dán sang đề khác; email không tra ra mà hạ ngầm về NULL thì mất dấu người duyệt; `blocks` bị
round-trip qua JSON của Python thì `md5(blocks::text)` đổi và TOÀN BỘ lớp duyệt stale cùng lúc —
triệu chứng duy nhất là "chunk = 0". Không có test thì không cái nào ném lỗi cả.
"""

from datetime import datetime, timezone
from uuid import UUID

import pytest

from scripts.corpus_bundle import (
    BOUNDARIES,
    CONTENT,
    INSERTS,
    REVIEWS,
    BundleError,
    check_transit_integrity,
    check_version,
    decode_bundle_bytes,
    entry_to_params,
    insert_sql,
    md5_text,
    resolve_documents,
    row_to_entry,
    select_sql,
    zip_rename_pairs,
)

DEV_DOC = UUID("a2c0cd38-6667-43aa-a28e-a18b49f7e5d5")
PROD_DOC = UUID("d68aeab5-7809-4e2d-b7ee-84e6b4e46ec0")
DEV_USER = UUID("43b41116-3541-4852-923a-7e37502e6615")
PROD_USER = UUID("30cd31f9-13a9-464f-a33f-7a669a03122e")
EMAIL = "somethink.services@gmail.com"
PATH = "Toán-Cơ-Tin học/Đề thi khoa Toán-Cơ-Tin học/Giải tích 1/Cuối kì hè (2023-2024).jpg"

# Bản jsonb THÔ như Postgres in ra (khoá đã sắp, khoảng trắng đã chuẩn hoá). Cả gói dựa vào việc
# chuỗi này đi nguyên vẹn từ đầu này sang đầu kia.
BLOCKS_TEXT = '[{"bbox": [102, 84, 908, 126], "text": "Bài 1", "type": "text", "page_idx": 0}]'
LUC = datetime(2026, 7, 28, 9, 30, tzinfo=timezone.utc)


def _row(**kw) -> dict:
    """Dòng như asyncpg trả về — dict tra được bằng [] là đủ cho `row_to_entry`."""
    return kw


def _content_row(**over) -> dict:
    return _row(**{
        "document_id": DEV_DOC, "markdown": "# Đề\n\nBài 1", "blocks": BLOCKS_TEXT,
        "model_version": "vlm", "source": "mineru.net", "page_count": 1,
        "created_at": LUC, "updated_at": LUC, "reviewed_at": LUC,
        "reviewed_blocks_hash": md5_text(BLOCKS_TEXT), "reviewed_by": DEV_USER, **over,
    })


def _bundle(**over) -> dict:
    doc = {
        "image_path": PATH,
        "file_name": "Cuối kì hè (2023-2024)",
        "blocks_hash": md5_text(BLOCKS_TEXT),
        "content": row_to_entry(CONTENT, _content_row(), {DEV_USER: EMAIL}),
        "reviews": [], "inserts": [], "boundaries": [],
        "zip": f"{DEV_DOC}.zip",
    }
    doc.update(over)
    return {"version": 1, "exported_at": LUC.isoformat(), "documents": [doc]}


# ── Khoá ngoại rời máy dưới dạng danh tính bền ────────────────────────────────────────────────────

def test_khoa_ngoai_doi_sang_danh_tinh_ben():
    """Mục bundle KHÔNG được mang uuid của máy gửi — id hai bên khác nhau nên nó vô nghĩa ở bên kia."""
    e = row_to_entry(CONTENT, _content_row(), {DEV_USER: EMAIL})
    assert e["reviewed_by_email"] == EMAIL
    assert "reviewed_by" not in e
    assert str(DEV_USER) not in repr(e)


def test_remap_ra_id_cua_may_nhan():
    e = row_to_entry(CONTENT, _content_row(), {DEV_USER: EMAIL})
    params = entry_to_params(CONTENT, e, PROD_DOC, {EMAIL: PROD_USER})
    assert params[0] == PROD_DOC                       # document_id luôn là $1
    assert params[-1] == PROD_USER                     # user_cols nằm cuối
    assert DEV_DOC not in params and DEV_USER not in params


def test_email_khong_tra_ra_thi_nem_loi_chu_khong_ha_ve_null():
    """Hạ ngầm về NULL là mất dấu ai duyệt mà không ai biết — phải dừng để người xử lý."""
    e = row_to_entry(CONTENT, _content_row(), {DEV_USER: EMAIL})
    with pytest.raises(BundleError, match=EMAIL):
        entry_to_params(CONTENT, e, PROD_DOC, {})


def test_khong_co_nguoi_duyet_thi_van_di_qua():
    """FK là ON DELETE SET NULL ⇒ DB đã coi 'không rõ ai duyệt' là hợp lệ, đừng chặn."""
    e = row_to_entry(CONTENT, _content_row(reviewed_by=None), {})
    assert e["reviewed_by_email"] is None
    assert entry_to_params(CONTENT, e, PROD_DOC, {})[-1] is None


# ── blocks: text thô, không round-trip qua JSON của Python ────────────────────────────────────────

def test_blocks_giu_nguyen_tung_byte():
    """
    Đây là chốt của cả gói: `blocks` phải sang bên kia y hệt CHUỖI mà Postgres in ra. Parse rồi
    dump lại bằng Python thì số thực đổi cách in và md5 đổi theo — 882 dòng duyệt stale một lượt.
    """
    e = row_to_entry(CONTENT, _content_row(), {DEV_USER: EMAIL})
    assert e["blocks"] == BLOCKS_TEXT
    assert md5_text(e["blocks"]) == md5_text(BLOCKS_TEXT)
    # và đi tiếp sang tham số INSERT vẫn là chuỗi đó (SQL tự cast ::jsonb)
    assert entry_to_params(CONTENT, e, PROD_DOC, {EMAIL: PROD_USER})[2] == BLOCKS_TEXT


def test_sql_cast_jsonb_dung_cot():
    """Cột jsonb phải có `::jsonb` tường minh; không cast thì asyncpg gửi text và Postgres từ chối."""
    sql = insert_sql(CONTENT)
    i = CONTENT.all_cols.index("blocks") + 1
    assert f"${i}::jsonb" in sql
    assert f"${CONTENT.all_cols.index('markdown') + 1}::jsonb" not in sql
    # chiều đọc đối xứng: jsonb lấy ra bằng ::text
    assert "blocks::text AS blocks" in select_sql(CONTENT)


def test_thu_tu_cot_hai_chieu_khop_nhau():
    """`insert_sql` và `entry_to_params` phải dựng từ cùng một danh sách, nếu không là lệch cột."""
    for spec in (CONTENT, REVIEWS, INSERTS, BOUNDARIES):
        e = {f"{c}_email": None for c in spec.user_cols}
        n = len(entry_to_params(spec, e, PROD_DOC, {}))
        assert n == len(spec.all_cols)
        assert f"${n}" in insert_sql(spec)
        assert f"${n + 1}" not in insert_sql(spec)


# ── Kiểu dữ liệu đặc biệt ─────────────────────────────────────────────────────────────────────────

def test_anh_crop_tay_di_bang_hex_va_ve_dung_bytes():
    """`image_data` là bytea (ảnh admin cắt tay, migration 035) — JSON không chở bytes thẳng được."""
    raw = b"\x89PNG\r\n\x1a\n\xff\x00"
    row = _row(document_id=DEV_DOC, block_index=3, verdict="replace",
               replacement_text="x", reason="unparsed_image", block="{}",
               blocks_hash="h", reviewed_at=LUC, override_text_level=None,
               image_name="a" * 64 + ".jpg", image_data=raw, image_page=0,
               image_bbox="[1, 2, 3, 4]", reviewed_by=DEV_USER)
    e = row_to_entry(REVIEWS, row, {DEV_USER: EMAIL})
    assert e["image_data"] == raw.hex()
    params = entry_to_params(REVIEWS, e, PROD_DOC, {EMAIL: PROD_USER})
    assert params[REVIEWS.all_cols.index("image_data")] == raw
    assert params[REVIEWS.all_cols.index("reviewed_at")] == LUC


def test_uuid_cua_block_chen_giu_nguyen():
    """
    Boundary neo vào block chèn qua `insert_id` (migration 033). Sinh id mới lúc nhập là đứt neo,
    mà đứt neo thì chunker chỉ thấy ít mốc bài hơn — không lỗi, chỉ sai.
    """
    ins_id = UUID("11111111-2222-3333-4444-555555555555")
    ins = row_to_entry(INSERTS, _row(
        document_id=DEV_DOC, id=ins_id, after_block_index=2, text="vá",
        text_level=None, blocks_hash="h", created_at=LUC, created_by=DEV_USER,
    ), {DEV_USER: EMAIL})
    bnd = row_to_entry(BOUNDARIES, _row(
        document_id=DEV_DOC, id=UUID("66666666-7777-8888-9999-000000000000"),
        block_index=None, insert_id=ins_id, label="Câu 2", section=None,
        source="manual", dropped=False, continuation=False, blocks_hash="h", created_at=LUC,
        created_by=DEV_USER,
    ), {DEV_USER: EMAIL})

    p_ins = entry_to_params(INSERTS, ins, PROD_DOC, {EMAIL: PROD_USER})
    p_bnd = entry_to_params(BOUNDARIES, bnd, PROD_DOC, {EMAIL: PROD_USER})
    assert p_ins[INSERTS.all_cols.index("id")] == ins_id
    assert p_bnd[BOUNDARIES.all_cols.index("insert_id")] == ins_id


# ── Cổng chặn của bên nhận ────────────────────────────────────────────────────────────────────────

def test_thieu_image_path_thi_abort_va_ke_ten():
    """Bỏ qua ngầm = corpus lên thiếu mà mọi con số vẫn trông hợp lệ. Phải dừng và nói thiếu cái gì."""
    with pytest.raises(BundleError, match="Cuối kì hè"):
        resolve_documents(_bundle(), {})


def test_ghep_dung_id_cua_may_nhan():
    (doc, doc_id), = resolve_documents(_bundle(), {PATH: PROD_DOC})
    assert doc_id == PROD_DOC and doc["image_path"] == PATH


def test_doi_ten_zip_theo_id_may_nhan():
    """Không đổi tên thì DB đủ nhưng trang duyệt trắng ảnh — backend mở `<document_id>.zip`."""
    assert zip_rename_pairs(_bundle(), {PATH: PROD_DOC}) == [
        (f"{DEV_DOC}.zip", f"{PROD_DOC}.zip")
    ]


def test_de_khong_co_zip_thi_bo_qua_chu_khong_hong():
    assert zip_rename_pairs(_bundle(zip=None), {PATH: PROD_DOC}) == []


def test_goi_sai_version_thi_dung():
    check_version({"version": 1})
    with pytest.raises(BundleError):
        check_version({"version": 99})


# ── Encoding: gói đi qua một cái shell Windows trước khi tới đây ───────────────────────────────────

@pytest.mark.parametrize("enc", ["utf-8", "utf-8-sig", "utf-16", "utf-16-le", "utf-16-be",
                                 "utf-32", "utf-32-le", "utf-32-be"])
def test_nhan_dung_encoding_theo_bom(enc):
    """
    PowerShell 5.1 của Windows: `>` là alias `Out-File`, mặc định UTF-16LE + BOM. Cùng một lệnh chạy
    trong Git Bash ra UTF-8. Bên nhận không được phụ thuộc vào việc người chạy dùng shell nào.
    """
    goc = '{"version": 1, "documents": [{"image_path": "Giải tích 1/Cuối kì hè.jpg"}]}'
    assert decode_bundle_bytes(goc.encode(enc)) == goc


def test_utf32_khong_bi_doc_nham_thanh_utf16():
    """BOM của UTF-32LE mở đầu bằng đúng BOM của UTF-16LE — kiểm sai thứ tự là ra chuỗi rác."""
    raw = '{"a": 1}'.encode("utf-32")
    assert raw[:2] == b"\xff\xfe"          # đúng là trùng tiền tố với UTF-16LE
    assert decode_bundle_bytes(raw) == '{"a": 1}'


def test_bat_mojibake_bang_blocks_hash():
    """
    Ca thật 06/08/2026: PowerShell decode đầu ra UTF-8 của container qua codepage OEM rồi ghi lại ⇒
    `Toán-Cơ-Tin học` thành `To├ín-C╞í-Tin hß╗ìc`. JSON VẪN HỢP LỆ, vẫn parse trót lọt. Chỉ có
    `blocks_hash` là bắt được, vì nó do Postgres bên gửi băm trên đúng chuỗi gốc.
    """
    check_transit_integrity(_bundle())          # gói lành thì im lặng đi qua

    hong = _bundle()
    hong["documents"][0]["content"]["blocks"] = BLOCKS_TEXT.replace("Bài", "B├ái")
    with pytest.raises(BundleError, match="hỏng trên đường đi"):
        check_transit_integrity(hong)


def test_goi_rong_bao_dung_nguyen_nhan():
    """`> file` của PowerShell tạo file TRƯỚC khi lệnh chạy ⇒ lệnh fail vẫn để lại 0 byte."""
    with pytest.raises(BundleError, match="RỖNG"):
        decode_bundle_bytes(b"")
    with pytest.raises(BundleError, match="RỖNG"):
        decode_bundle_bytes(b"\n  \n")
