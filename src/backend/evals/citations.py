"""
`IsSup` — trích dẫn `[^n]` có thật sự được nguồn nó trỏ tới CHỐNG ĐỠ không.

Vì sao có file này: hệ thống BẮT BUỘC trích dẫn (`answering.SYSTEM_PROMPT` đòi `[^n]` cho mọi ý ở
mục 📚) nhưng tới 14/08/2026 chưa có chỗ nào đo trích dẫn đó đúng hay sai. Cột `chat_answers.dropped`
chỉ bắt số NGOÀI DẢI; ca `[^7]` là số có thật nhưng TRỎ SAI TÀI LIỆU thì không cơ chế nào nhìn thấy —
mà đó mới là kiểu hỏng đáng sợ, vì nó trông hoàn toàn bình thường trên giao diện.

Self-RAG (arXiv 2310.11511) gọi phép kiểm này là `IsSup` và đo nó bằng **citation precision** của
ALCE. Số của chính họ nói đây không phải lo xa: human eval cho `IsSup` đúng 90% (PopQA) / 85% (Bio),
với một model đã được fine-tune riêng cho việc đó.

🚨 KHÔNG có citation RECALL ở đây, và đó là quyết định chứ không phải thiếu sót. ALCE tính được
recall vì mỗi câu hỏi có đáp án vàng, tức có sẵn "tập nguồn đáng lẽ phải dẫn". Câu hỏi THẬT của
người dùng không có thứ đó. Bịa một mẫu số cho recall là dựng ra một con số trông như phép đo mà
không đo gì cả. Làn 37 ca vàng có `generation.evidence_usage()` làm đúng việc tương ứng, vì ở đó
`required_claims[].supported_by` chính là sự thật nền.

Module này THUẦN: không gọi mạng, không đụng DB. `run_citations.py` lo phần I/O.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional

from app import answering

from .judge import CITATION_HARD_ERRORS, CITATION_STATUSES
from .store import (
    CITATION_FIXTURES_DIR,
    SCHEMA_VERSION,
    DatasetError,
    _manifest_files,
    _read_json,
)

# Tài liệu vào lời nhắc theo hai tầng — xem `answering.TRAN_NHAC_LAI`.
TANG_NOI_DUNG = "noi_dung"   # `<nguon …>…chữ thật…</nguon>`
TANG_DANH_TINH = "danh_tinh"  # `<nguon … da_doc="lượt trước" />`, KHÔNG có nội dung
TANGS = frozenset({TANG_NOI_DUNG, TANG_DANH_TINH})

# Ba trạng thái ĐI VÀO mẫu số của precision. `ambiguous` cố ý đứng ngoài — xem `tong_hop_citation`.
_TRANG_THAI_TINH = ("supported", "wrong_target", "unsupported")


def _ti_le(dem: Mapping[str, int]) -> Optional[float]:
    """`supported / (supported + wrong_target + unsupported)`, hoặc None khi mẫu bằng 0.

    None chứ KHÔNG phải 0.0: cùng quy ước null với `generation.evidence_usage` — *không áp dụng*
    khác hẳn *chấm 0*. Một lượt không có trích dẫn nào mà bị tính 0.0 sẽ kéo trung bình xuống như
    thể nó vừa dẫn sai, trong khi nó chẳng dẫn gì.
    """
    mau = sum(dem.get(t, 0) for t in _TRANG_THAI_TINH)
    return (dem.get("supported", 0) / mau) if mau else None


def tong_hop_citation(
    checks: Iterable[Mapping[str, Any]],
    contexts: Optional[Iterable[Mapping[str, Any]]] = None,
) -> dict[str, Any]:
    """Gộp `citation_checks` của judge thành chỉ số. Thuần, 0 đồng, không hỏi lại model.

        precision = |supported| / (|supported| + |wrong_target| + |unsupported|)

    🚨 `ambiguous` KHÔNG vào tử lẫn mẫu, và được đếm riêng. Nếu cho nó vào mẫu thì một judge lười có
    thể hạ precision của một câu trả lời đúng; nếu cho vào tử thì nó thành đường thoát — chọn
    `ambiguous` là precision tự đẹp lên. Đứng ngoài cả hai, nhưng PHẢI hiện ra để người đọc biết
    mẫu số đã bị bào mỏng bao nhiêu.

    `contexts` (tuỳ chọn) cho biết mỗi nguồn thuộc tầng nào ⇒ tính thêm `carry` — precision riêng của
    các trích dẫn trỏ vào nguồn TẦNG DANH TÍNH. Đây là con số đo riêng rủi ro mà đợt 14/08 mở ra:
    tài liệu chỉ còn thẻ rỗng trong lời nhắc, model vẫn có số để dẫn nhưng không còn chữ để đọc.
    Không truyền `contexts` ⇒ `carry = None` (*không áp dụng*), đúng cho làn 37 ca vàng.
    """
    checks = list(checks)
    tang_theo_khoa: dict[str, str] = {}
    for ctx in contexts or []:
        khoa = ctx.get("key")
        if isinstance(khoa, str) and khoa:
            tang_theo_khoa[khoa] = ctx.get("tier") or TANG_NOI_DUNG

    dem = Counter(str(c.get("status")) for c in checks)
    dem_carry = Counter(
        str(c.get("status"))
        for c in checks
        if tang_theo_khoa.get(str(c.get("cited_context_key"))) == TANG_DANH_TINH
    )

    return {
        "count": len(checks),
        "by_status": {t: dem.get(t, 0) for t in sorted(CITATION_STATUSES)},
        "precision": _ti_le(dem),
        # Đọc CÙNG `precision`, đừng đọc rời: mẫu số của precision đã trừ đi đúng ngần này mục.
        "ambiguous": dem.get("ambiguous", 0),
        "carry": (
            None
            if contexts is None
            else {
                "count": sum(dem_carry.values()),
                "by_status": {t: dem_carry.get(t, 0) for t in sorted(CITATION_STATUSES)},
                "precision": _ti_le(dem_carry),
            }
        ),
    }


def gop_tong_hop(tung_luot: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Gộp nhiều `tong_hop_citation` thành một dòng tổng.

    🚨 Cộng SỐ ĐẾM rồi mới chia, không lấy trung bình của các `precision`. Trung bình-của-tỉ-lệ cho
    một lượt dẫn 1 nguồn cùng trọng số với một lượt dẫn 11 nguồn — mà 11 nguồn mới là chỗ dễ sai.
    """
    dem: Counter[str] = Counter()
    dem_carry: Counter[str] = Counter()
    for mot in tung_luot:
        dem.update(mot.get("by_status") or {})
        carry = mot.get("carry")
        if carry:
            dem_carry.update(carry.get("by_status") or {})
    return {
        "count": sum(dem.values()),
        "by_status": {t: dem.get(t, 0) for t in sorted(CITATION_STATUSES)},
        "precision": _ti_le(dem),
        "ambiguous": dem.get("ambiguous", 0),
        "carry": {
            "count": sum(dem_carry.values()),
            "by_status": {t: dem_carry.get(t, 0) for t in sorted(CITATION_STATUSES)},
            "precision": _ti_le(dem_carry),
        },
    }


# ---------------------------------------------------------------------------
# Dựng case chấm được từ một lượt đã ghi
# ---------------------------------------------------------------------------

def _khoa_nguon(doc_id: str, da_dung: set[str]) -> str:
    """Khoá ổn định cho một context. CỐ Ý không mã hoá `cite_index` vào đây.

    Khoá là thứ judge dùng để nói "nguồn nào đỡ claim này". Nhét số trích dẫn vào tên khoá là mở một
    đường tắt: judge đọc `nguon-7` rồi suy ra đích của `[^7]` mà không cần đọc nội dung, tức phép
    kiểm tự xác nhận chính nó. Lấy đầu uuid thì khoá còn BỀN giữa các lượt — tiện khi soi một tài
    liệu qua cả hội thoại.
    """
    goc = f"doc-{str(doc_id).replace('-', '')[:8]}"
    khoa, i = goc, 2
    while khoa in da_dung:
        khoa, i = f"{goc}-{i}", i + 1
    da_dung.add(khoa)
    return khoa


def dung_ca_tu_luot(
    row: Mapping[str, Any],
    nguon: list[Mapping[str, Any]],
    lich_su: Optional[list[Mapping[str, Any]]] = None,
) -> dict[str, Any]:
    """Một dòng `chat_answers` + nguồn đã dựng lại → case mà `judge_citations` chấm được.

    `nguon` là đầu ra của `app.routes.chat._dung_lai_nguon` — nó đã lo `cite_index` (kể cả nhánh lùi
    cho hàng trước migration 046) và `chunks` (snapshot 044). Đừng dựng lại bằng SQL mới: chunk HÔM
    NAY không phải chunk model đã đọc HÔM ĐÓ, và đó chính là lý do 044 tồn tại.

    Nguồn KHÔNG còn đoạn nào ⇒ `content: null` + `tier: "danh_tinh"`. Đây là tài liệu model đã đọc ở
    một lượt TRƯỚC, lượt này chỉ còn một thẻ `<nguon … da_doc="lượt trước" />` rỗng. Số của nó vẫn
    hợp lệ nên model vẫn dẫn được — và đó đúng là chỗ cần soi.

    ⚠ KHÔNG có `user_id` trong case. Báo cáo đi kèm một lượt hỏi thật; định danh người hỏi không cần
    cho phép đo nào ở đây, nên nó không được có mặt để mà rò ra file hay lên mạng.
    """
    da_dung: set[str] = set()
    contexts: list[dict[str, Any]] = []
    for s in sorted(nguon, key=lambda x: (x.get("cite_index") is None, x.get("cite_index") or 0)):
        so = s.get("cite_index")
        if so is None:
            # Nguồn hiện cho người dùng nhưng CHƯA BAO GIỜ vào lời nhắc (cổng liên quan chặn, hoặc
            # ngân sách cắt). Model chưa từng đọc nó ⇒ không có `[^n]` nào trỏ tới được ⇒ đưa vào
            # đây chỉ làm loãng danh sách judge phải đọc.
            continue
        doan = answering.text_nguon(s)
        contexts.append({
            "key": _khoa_nguon(s["id"], da_dung),
            "cite_index": int(so),
            "tier": TANG_NOI_DUNG if doan else TANG_DANH_TINH,
            "document_id": s["id"],
            "course": dict(s.get("course") or {}),
            "ocr": dict(s.get("ocr") or {}),
            "content": "\n\n".join(doan) if doan else None,
        })
    return {
        "luot_id": str(row["id"]),
        "created_at": row["created_at"].isoformat() if row.get("created_at") else None,
        # Câu người dùng GÕ. `query_rewritten` chỉ có mặt khi câu đem đi tìm thật sự khác — judge cần
        # biết cả hai để hiểu vì sao nguồn này lại nằm trong lời nhắc.
        "query": row["query"],
        "query_rewritten": row.get("query_rewritten"),
        "history": [dict(t) for t in (lich_su or [])],
        "contexts": contexts,
    }


# ---------------------------------------------------------------------------
# Fixture hiệu chuẩn
# ---------------------------------------------------------------------------

SO_FIXTURE = 7


def load_citation_fixtures(
    *, directory: Path = CITATION_FIXTURES_DIR
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Đọc + kiểm bộ fixture hiệu chuẩn cho judge hẹp.

    Fixture ở đây TỰ CHỨA (mang sẵn contexts + câu trả lời), khác `generation_calibration/` vốn trỏ
    tới một ca vàng. Lý do: làn này chấm câu trả lời THẬT, không có ca vàng nào để trỏ.

    `expected_statuses` liệt kê theo ĐÚNG THỨ TỰ marker xuất hiện — chặt hơn nhiều so với chỉ so
    verdict, và đó là điểm: đây là dụng cụ đo, sai một đích là hỏng cả phép đo.
    """
    manifest = _read_json(directory / "manifest.json")
    if manifest.get("schema_version") != SCHEMA_VERSION:
        raise DatasetError(f"manifest citation cần schema_version={SCHEMA_VERSION}")
    if not isinstance(manifest.get("dataset_id"), str) or not manifest["dataset_id"].strip():
        raise DatasetError("manifest citation thiếu dataset_id")

    fixtures: list[dict[str, Any]] = []
    seen: set[str] = set()
    for path in _manifest_files(directory, manifest):
        item = _read_json(path)
        required = {
            "schema_version", "id", "critical", "query", "history", "contexts",
            "candidate_answer", "expected_statuses", "expected_error_types",
        }
        missing = sorted(required - set(item))
        if missing:
            raise DatasetError(f"{path.name}: thiếu {missing}")
        if item["schema_version"] != SCHEMA_VERSION:
            raise DatasetError(f"{path.name}: schema_version sai")
        if not isinstance(item["id"], str) or not item["id"] or item["id"] in seen:
            raise DatasetError(f"{path.name}: fixture id rỗng hoặc lặp")
        seen.add(item["id"])
        if not isinstance(item["critical"], bool):
            raise DatasetError(f"{path.name}: critical phải là bool")
        if not isinstance(item["candidate_answer"], str) or not item["candidate_answer"].strip():
            raise DatasetError(f"{path.name}: candidate_answer rỗng")
        _kiem_contexts(item, path.name)

        trang_thai = item["expected_statuses"]
        if not isinstance(trang_thai, list) or any(t not in CITATION_STATUSES for t in trang_thai):
            raise DatasetError(f"{path.name}: expected_statuses ngoài vocabulary judge")
        marker = answering.cac_marker(item["candidate_answer"])
        if len(trang_thai) != len(marker):
            raise DatasetError(
                f"{path.name}: expected_statuses có {len(trang_thai)} mục nhưng câu trả lời có "
                f"{len(marker)} marker"
            )
        loi = item["expected_error_types"]
        if not isinstance(loi, list) or any(x not in CITATION_HARD_ERRORS for x in loi):
            raise DatasetError(f"{path.name}: expected_error_types ngoài vocabulary judge")
        if len(loi) != len(set(loi)):
            raise DatasetError(f"{path.name}: expected_error_types bị lặp")
        fixtures.append(item)

    if manifest.get("fixture_count") != len(fixtures):
        raise DatasetError(
            f"manifest.fixture_count={manifest.get('fixture_count')} nhưng đọc được {len(fixtures)}"
        )
    if directory == CITATION_FIXTURES_DIR and len(fixtures) != SO_FIXTURE:
        raise DatasetError(f"Hiệu chuẩn citation phải có đúng {SO_FIXTURE} fixture, hiện {len(fixtures)}")
    if not any(item["critical"] for item in fixtures):
        raise DatasetError("Bộ hiệu chuẩn phải có ít nhất một fixture critical")
    return manifest, fixtures


def _kiem_contexts(item: Mapping[str, Any], ten: str) -> None:
    """Contexts của fixture phải đúng hình dạng mà `judge._context_map` chấp nhận."""
    contexts = item["contexts"]
    if not isinstance(contexts, list) or not contexts:
        raise DatasetError(f"{ten}: contexts phải là list không rỗng")
    if not isinstance(item["history"], list):
        raise DatasetError(f"{ten}: history phải là list")
    for turn in item["history"]:
        if not isinstance(turn, dict) or turn.get("role") not in {"user", "model"} \
                or not isinstance(turn.get("content"), str):
            raise DatasetError(f"{ten}: mỗi history turn cần role user/model và content chuỗi")
    khoa: list[str] = []
    for ctx in contexts:
        if not isinstance(ctx, dict):
            raise DatasetError(f"{ten}: context phải là object")
        thieu = sorted({"key", "cite_index", "tier", "content"} - set(ctx))
        if thieu:
            raise DatasetError(f"{ten}: context thiếu {thieu}")
        if not isinstance(ctx["key"], str) or not ctx["key"]:
            raise DatasetError(f"{ten}: context.key rỗng")
        khoa.append(ctx["key"])
        if type(ctx["cite_index"]) is not int or ctx["cite_index"] < 1:
            raise DatasetError(f"{ten}: context.cite_index phải là số nguyên dương")
        if ctx["tier"] not in TANGS:
            raise DatasetError(f"{ten}: context.tier phải thuộc {sorted(TANGS)}")
        # Bất biến của cả làn: tầng danh tính KHÔNG có nội dung, tầng nội dung thì PHẢI có. Lẫn lộn
        # hai thứ là fixture tự nói dối về thứ nó đang kiểm.
        if ctx["tier"] == TANG_DANH_TINH and ctx["content"] is not None:
            raise DatasetError(f"{ten}: context tầng danh tính không được có content")
        if ctx["tier"] == TANG_NOI_DUNG and not (ctx["content"] or "").strip():
            raise DatasetError(f"{ten}: context tầng nội dung phải có content")
    if len(khoa) != len(set(khoa)):
        raise DatasetError(f"{ten}: context.key bị lặp")
