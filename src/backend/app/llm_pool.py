"""
Tầng vận chuyển cho mọi lệnh gọi Gemini: NHIỀU API key xoay vòng + thang hạ cấp model.

Vì sao là một module riêng chứ không nhét vào `answering.py`: tới trước đợt này, ba module giữ ba
`genai.Client` rời nhau (`answering._get_client`, `embedding._get_client`, `labeling._get_client`)
và cả ba đọc CÙNG một biến `GEMINI_API_KEY`. Hệ quả là toàn hệ thống có đúng MỘT hạn mức Gemini:
mùa thi vài chục sinh viên hỏi cùng lúc là 429 cho tất cả, và không có đường nào thêm key thứ hai mà
không phải sửa ba chỗ. Cái đang thiếu không phải một hàm retry — `answering.stream_answer` đã có
thang retry riêng — mà là một chỗ BIẾT hệ đang có những key nào và key nào đang bị phạt.

Port từ một dự án TypeScript khác (VLearn), bỏ chiều `provider`: Somethink chỉ gọi
Gemini, nên một "tier" ở đây rút gọn còn đúng tên model.

Thang thử lại của MỘT lời gọi là `Ladder` (luật ở `Ladder.on_failure`); `call_with_pool` là vòng lặp
dựng sẵn quanh nó cho các lời gọi không stream. Số lượt và số giây chờ KHÔNG phụ thuộc số key: thang
cũ của `answering.py` (duyệt [flash, flash, lite] với mọi key) chờ 9s với 1 key nhưng 60s với 5 key
khi Gemini 503 liên tục.

Trần số lời gọi chạy CÙNG LÚC là `llm_slot(kind)`: ba nhóm `fg` / `label` / `bg`, mỗi nhóm một semaphore,
cỡ đọc từ env `LLM_*_MAX_INFLIGHT`. `call_with_pool(slot=…)` giữ slot theo từng lượt.

🚨 BẤT BIẾN ĐÃ ĐỔI CÓ CHỦ Ý (05/10/2026). Bản đầu hứa "chỉ đặt `GEMINI_API_KEY` thì hành vi trùng
khít trước đợt này" (flash → 3s → flash → 6s → flash-lite). `Ladder` bỏ lời hứa đó: 1 key + 503 liên
tục giờ là flash → 2s → flash → lite → 2s → lite, tổng chờ 4s. Từ bước 2B mọi lời gọi Gemini đi qua
`Ladder`: chat và gắn nhãn dạng stream tự chạy vòng lặp (phải phát event giữa các lượt), còn lại dùng
`call_with_pool`.

🚨 TRẠNG THÁI SỐNG TRONG RAM, CÓ CHỦ Ý. Cooldown mất sạch khi restart backend — và điều đó đúng: nó
là phỏng đoán "key này vừa bị phạt", không phải sự thật cần bền. Restart xong thử lại từ đầu thì tệ
nhất là ăn thêm một lần 429 rồi phạt lại. Đừng đưa nó xuống DB: mỗi lệnh gọi Gemini sẽ phải chờ thêm
một vòng round-trip Postgres để biết một thứ chỉ đáng tin trong 60 giây.
"""

import asyncio
import logging
import os
import re
import time
from contextlib import asynccontextmanager, nullcontext
from contextvars import ContextVar
from typing import AsyncIterator, Awaitable, Callable, NamedTuple, Optional, Sequence

import httpx
from google.genai.errors import APIError

from .config import GEMINI_API_KEY  # noqa: F401 — import để `load_dotenv()` của config chạy trước

logger = logging.getLogger("app.llm_pool")

# ── Cooldown (giây) ───────────────────────────────────────────────────────────────────────────────
# Ba mức khác nhau vì ba kiểu hỏng có thời gian hồi khác hẳn nhau, lấy theo VLearn:
#   · 429 (hết quota phút/ngày của key+model) — quota Gemini tính theo cửa sổ phút ⇒ 60s đủ một vòng;
#   · 503 (server quá tải, không phải lỗi của key) — thoáng qua, phạt lâu là tự bỏ phí một key tốt;
#   · key sai / bị thu hồi — không tự lành, phạt dài để khỏi đốt một lượt thử vào nó mỗi lần.
QUOTA_COOLDOWN_S = 60.0
OVERLOAD_COOLDOWN_S = 20.0
DEAD_KEY_COOLDOWN_S = 600.0
# 500/504, mất kết nối, quá giờ: KHÔNG phạt. Lỗi thoáng qua phía Google hoặc trên đường truyền, không
# nói gì về key; trong cùng lời gọi thì `Ladder` đã tự đổi key/model cho lượt kế.
SERVER_ERROR_COOLDOWN_S = 0.0

# ── Thang của MỘT lời gọi (luật ở `Ladder.on_failure`) ────────────────────────────────────────────
MAX_ATTEMPTS = 4            # tổng lượt thử, KHÔNG phụ thuộc số key
MAX_TOTAL_WAIT_S = 6.0      # tổng giây ngủ. Với hai mức dưới, mỗi model chờ tối đa một lần ⇒ chốt an toàn
OVERLOAD_WAIT_S = 2.0       # chờ trước khi thử lại CÙNG model sau 503
SERVER_ERROR_WAIT_S = 1.0   # chờ trước khi thử lại cùng model sau 500/504/mất kết nối

# Timeout HTTP của mọi client (ms, `HttpOptions.timeout`). Với httpx, SDK áp nó theo TỪNG PHA (kết nối,
# mỗi lần đọc) chứ không phải tổng, nên không cắt một stream dài. Nhưng gắn nhãn vision không stream —
# cả response về một lần — nên con số này gần bằng thời gian tối đa của một lượt gắn nhãn. 120s vì chưa
# đo gắn nhãn PDF dài; access log cho thấy p99 thấp xa 60s thì hạ về 60000.
GEMINI_HTTP_TIMEOUT_MS = 120_000

# Phân loại lỗi. Cố ý là tập ĐÓNG và nhỏ: mỗi giá trị phải ứng với một cách xử lý khác nhau — thêm một
# nhãn mà không thêm cách xử lý là thêm một nhánh chết.
RATE_LIMIT = "rate_limit"
OVERLOAD = "overload"
KEY_REJECTED = "key_rejected"
SERVER_ERROR = "server_error"
OTHER = "other"


class Attempt(NamedTuple):
    """Một lượt thử = (model nào, bằng key nào). `key_index` để ghi cooldown và để log đọc được."""

    model: str
    api_key: str
    key_index: int


# ---------------------------------------------------------------------------
# Danh sách key
# ---------------------------------------------------------------------------

def collect_keys(prefix: str = "GEMINI") -> list[str]:
    """Gom mọi API key khai báo trong env, giữ nguyên thứ tự, bỏ trùng.

    Ba dạng khai báo cùng được chấp nhận, theo đúng `VLearn/src/server/llm/keys.ts`:
      · `GEMINI_API_KEY`       — dạng cũ, một key (production đang dùng dạng này)
      · `GEMINI_API_KEY_1..9`  — dạng đánh số, tiện khi mỗi key thuộc một tài khoản Google khác
      · `GEMINI_API_KEY_POOL`  — danh sách phân cách dấu phẩy, tiện cho docker-compose

    Đọc CẢ BA chứ không chọn một: người vận hành thêm `_POOL` mà quên xoá `GEMINI_API_KEY` thì key cũ
    vẫn phải nằm trong pool, không được biến mất trong im lặng. Key trùng bị loại để một key khai hai
    lần không ăn hai suất trong vòng xoay.
    """
    raw: list[str] = [os.getenv(f"{prefix}_API_KEY", "")]
    raw += [os.getenv(f"{prefix}_API_KEY_{i}", "") for i in range(1, 10)]
    raw += (os.getenv(f"{prefix}_API_KEY_POOL", "") or "").split(",")

    out: list[str] = []
    seen: set[str] = set()
    for k in raw:
        k = (k or "").strip()
        if k and k not in seen:
            seen.add(k)
            out.append(k)
    return out


_keys: Optional[list[str]] = None


def keys() -> list[str]:
    """Danh sách key, đọc env đúng MỘT lần rồi nhớ.

    Nhớ lại chứ không đọc mỗi lần vì `collect_keys` quét 11 biến môi trường; và vì env không đổi giữa
    chừng trong một container — muốn đổi key là `docker compose up -d backend` (xem khối comment ở
    docker-compose.yml: `restart` KHÔNG nạp lại env).
    """
    global _keys
    if _keys is None:
        _keys = collect_keys()
        logger.info("llm_pool.keys so_luong=%d", len(_keys))
    return _keys


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------

_clients: dict[str, object] = {}


def get_client(api_key: str):
    """`genai.Client` của một key, dùng lại giữa các lượt.

    Thay cho ba `_get_client()` rời ở `answering.py` / `embedding.py` / `labeling.py`. Cache theo KEY
    chứ không theo module: hai module dùng chung một key thì dùng chung một client, còn hai key khác
    nhau bắt buộc là hai client vì `api_key` được chốt lúc khởi tạo.

    🚨 KHÔNG BAO GIỜ đặt `retry_options`. Mặc định SDK không tự retry; bật lên thì SDK thử tới 5 lần
    cho 408/429/500/502/503/504 BÊN TRONG mỗi lượt của `Ladder` — 4 lượt thành tối đa 20 lời gọi, và
    mọi phép tính lượt/chờ ở module này sai hết.
    """
    client = _clients.get(api_key)
    if client is None:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key,
                              http_options=types.HttpOptions(timeout=GEMINI_HTTP_TIMEOUT_MS))
        _clients[api_key] = client
    return client


# ---------------------------------------------------------------------------
# Phân loại lỗi
# ---------------------------------------------------------------------------

class Simulated503(Exception):
    """503 GIẢ LẬP để test retry/fallback (bật bằng env GEMINI_FAKE_503).

    Mang `code`/`status` như `APIError` thật, nên `classify_error` đi đúng con đường của lỗi thật.
    """

    code = 503
    status = "UNAVAILABLE"

    def __init__(self):
        super().__init__("503 UNAVAILABLE (simulated for testing)")


class LlmFailure(Exception):
    """Lời gọi Gemini hỏng sau khi thang đã thử hết những gì đáng thử.

    `kind` là loại của lỗi CUỐI (RATE_LIMIT | OVERLOAD | KEY_REJECTED | SERVER_ERROR | OTHER), để nơi
    gọi chỉ bắt một kiểu exception rồi đọc `kind` chọn lời báo. `cause` là exception gốc, cũng nằm ở
    `__cause__`.
    """

    def __init__(self, kind: str, cause: BaseException):
        super().__init__(f"{kind}: {cause}")
        self.kind = kind
        self.cause = cause


# Lỗi mà thang được phép nuốt để thử lượt kế. Ngoài tập này (parse JSON, lỗi lập trình) thì đi thẳng ra
# nơi gọi: không thử lại, không phạt key.
GEMINI_ERRORS = (APIError, Simulated503, httpx.TransportError, TimeoutError)

# Mã ở ĐẦU thông điệp — đúng dạng `f'{code} {status}. {details}'` của `APIError`.
_LEADING_CODE = re.compile(r"^\s*(\d{3})\s")
# Key sai trên Gemini trả **400** INVALID_ARGUMENT kèm reason API_KEY_INVALID, nên dựa vào mã là không đủ.
# "denied access": project bị Google khoá ("Your project has been denied access").
_KEY_REJECTED_NEEDLES = ("API_KEY_INVALID", "API key not valid", "denied access")


def _code_and_status(e: BaseException) -> tuple[Optional[int], str]:
    code = getattr(e, "code", None)
    if not isinstance(code, int):
        m = _LEADING_CODE.match(str(e))
        code = int(m.group(1)) if m else None
    return code, str(getattr(e, "status", "") or "")


def classify_error(e: BaseException) -> str:
    """Lỗi này thuộc loại nào → quyết định mức phạt ở `note_failure` và lượt kế ở `Ladder`.

    Đọc `e.code` / `e.status` của `APIError` trước; đường lui chỉ nhận mã 3 số ở ĐẦU `str(e)`.
    🚨 Đừng quay lại kiểu `"401" in str(e)`: lỗi `400 … token count 40135` chứa "401" và từng bị xếp
    thành key hỏng, phạt nhầm key 10 phút. Cùng lý do, một lỗi 400 có số 503 trong thông điệp không
    còn được thử lại như quá tải.

    🚨 THỨ TỰ XÉT LÀ MỘT PHẦN CỦA ĐỊNH NGHĨA, đừng sắp lại cho gọn: 429 trước key hỏng (thông điệp 429
    có thể nhắc tới quyền truy cập), key hỏng trước 503/500 để một key sai luôn bị phạt dài dù Google
    bọc nó trong mã nào.
    """
    if isinstance(e, (TimeoutError, httpx.TransportError)):
        return SERVER_ERROR
    code, status = _code_and_status(e)
    if code == 429 or status == "RESOURCE_EXHAUSTED":
        return RATE_LIMIT
    if (code in (401, 403) or status in ("UNAUTHENTICATED", "PERMISSION_DENIED")
            or any(n in str(e) for n in _KEY_REJECTED_NEEDLES)):
        return KEY_REJECTED
    if code == 503 or status == "UNAVAILABLE":
        return OVERLOAD
    if code in (500, 502, 504) or status in ("INTERNAL", "DEADLINE_EXCEEDED"):
        return SERVER_ERROR
    return OTHER


def _is_timeout(e: BaseException) -> bool:
    """Quá giờ (TTFT, `attempt_timeout_s`, httpx). Vẫn là SERVER_ERROR, `Ladder` chỉ tách ra để chọn lượt kế."""
    return isinstance(e, (TimeoutError, httpx.TimeoutException))


# ---------------------------------------------------------------------------
# Vòng xoay + cooldown
# ---------------------------------------------------------------------------

# Nghỉ theo (key, model): hết quota của `flash` không có nghĩa là hết quota của `flash-lite`, nên
# phạt cả key là tự bỏ phí một model còn dùng được.
_resting_until: dict[tuple[int, str], float] = {}
# Nghỉ theo KEY, mọi model: key sai thì sai với tất cả.
_key_resting_until: dict[int, float] = {}
# Con trỏ round-robin, nhích MỘT nấc mỗi lời gọi — xem `_take_rotation`.
_rotation = 0


def reset_state() -> None:
    """Xoá sạch cooldown, vòng xoay, cache key, cache client và semaphore của `llm_slot`. CHỈ dùng trong test."""
    global _keys, _rotation
    _resting_until.clear()
    _key_resting_until.clear()
    _clients.clear()
    _slots.clear()
    _keys = None
    _rotation = 0


def _is_resting(key_index: int, model: str, now: float) -> bool:
    return (_key_resting_until.get(key_index, 0.0) > now
            or _resting_until.get((key_index, model), 0.0) > now)


def _rest(table: dict, slot, seconds: float, now: float) -> None:
    """Kéo dài cooldown, không bao giờ rút ngắn: một 503 ngay sau 429 không được xoá 60s quota đang nghỉ."""
    table[slot] = max(table.get(slot, 0.0), now + seconds)


def note_failure(attempt: Attempt, e: BaseException) -> str:
    """Ghi nhận một lượt thử hỏng → đặt cooldown đúng mức, trả về loại lỗi đã phân.

    Trả về loại lỗi để nơi gọi khỏi phải gọi `classify_error` lần nữa rồi tự hỏi hai lần phân loại có
    ra cùng một kết quả không.
    """
    kind = classify_error(e)
    now = time.monotonic()
    pair = (attempt.key_index, attempt.model)
    if kind == RATE_LIMIT:
        seconds = QUOTA_COOLDOWN_S
        _rest(_resting_until, pair, seconds, now)
    elif kind == OVERLOAD:
        seconds = OVERLOAD_COOLDOWN_S
        _rest(_resting_until, pair, seconds, now)
    elif kind == SERVER_ERROR:
        seconds = SERVER_ERROR_COOLDOWN_S
        _rest(_resting_until, pair, seconds, now)
    elif kind == KEY_REJECTED:
        seconds = DEAD_KEY_COOLDOWN_S
        _rest(_key_resting_until, attempt.key_index, seconds, now)
    else:
        # OTHER: KHÔNG phạt. Lỗi lập trình (prompt sai, schema sai) lặp lại y hệt trên mọi key — phạt
        # key chỉ làm che nguyên nhân thật bằng một triệu chứng "hết key".
        seconds = 0.0
    if seconds:
        logger.warning("llm_pool.phat key=#%d model=%s loai=%s nghi_s=%g",
                       attempt.key_index, attempt.model, kind, seconds)
    return kind


def _take_rotation(n_keys: int) -> int:
    """Điểm xuất phát của vòng xoay cho MỘT lời gọi; nhích con trỏ một nấc.

    Hai lời gọi liên tiếp bắt đầu ở hai key khác nhau. Đây là toàn bộ phần "round-robin": không cần
    đếm tải từng key, chỉ cần đừng để mọi yêu cầu cùng đâm vào key #0.
    """
    global _rotation
    start = _rotation % n_keys
    _rotation = (_rotation + 1) % n_keys
    return start


def _key_order(model: str, start: int, now: float) -> list[int]:
    """Chỉ số key nên thử cho MỘT model: theo vòng xoay từ `start`, key sẵn sàng trước, key đang nghỉ sau.

    🚨 Key đang NGHỈ bị đẩy xuống CUỐI chứ không bị loại. Loại hẳn thì lúc cả pool đang nghỉ (đúng lúc
    cao điểm — chính là lúc cần nhất) không còn lượt nào và người dùng ăn lỗi ngay, trong khi cooldown
    chỉ là phỏng đoán. Thà thử một key đang bị nghi hết quota còn hơn từ chối chắc chắn.

    🚨 Và chỉ xuống cuối TRONG model này. Bản đầu xếp mọi lượt nghỉ xuống dưới cả model dự phòng, nên với
    1 key, một lần 503 làm mọi request trong 20s sau bắt đầu bằng flash-lite.
    """
    n = len(keys())
    ready: list[int] = []
    resting: list[int] = []
    for offset in range(n):
        i = (start + offset) % n
        (resting if _is_resting(i, model, now) else ready).append(i)
    return ready + resting


def is_degraded(attempt: Attempt, models: Sequence[str]) -> bool:
    """Lượt trả lời được có phải đã tụt khỏi model tốt nhất không?

    Để nơi gọi ghi được vào log / sổ cái rằng câu trả lời này sinh bằng model dự phòng — một lượt
    `flash-lite` và một lượt `flash` không so chất lượng với nhau được.
    """
    return bool(models) and attempt.model != models[0]


# ---------------------------------------------------------------------------
# Trần đồng thời theo nhóm
# ---------------------------------------------------------------------------

# Số lời gọi Gemini được chạy CÙNG LÚC trong mỗi nhóm. Chia nhóm để một đợt tải lên
# hàng loạt hay embed nền không chiếm hết hạn mức của key rồi làm chat phải chờ:
#   · fg    — embed câu hỏi, viết lại câu hỏi: người dùng đang đứng chờ;
#   · label — gắn nhãn, đọc link, gợi ý môn: frontend chạy song song 3 file mỗi người, nên 4;
#   · bg    — embed tài liệu nền: không ai chờ.
# Phần sinh câu trả lời chat CỐ Ý không thuộc nhóm nào: cổng chat (chưa làm) sẽ là giới hạn
# duy nhất của nó — hai lớp giới hạn lệch số nhau chỉ thêm một chỗ phải đoán xem lớp nào đang chặn.
SLOT_DEFAULTS = {"fg": 8, "label": 4, "bg": 2}
_SLOT_ENV = {"fg": "LLM_FG_MAX_INFLIGHT", "label": "LLM_LABEL_MAX_INFLIGHT", "bg": "LLM_BG_MAX_INFLIGHT"}

# Tạo lười ở lần dùng đầu. Semaphore đã từng có người chờ thì gắn với event loop của lần đó, mà mỗi test
# chạy một loop riêng — `reset_state()` xoá để lần dùng sau tạo lại.
_slots: dict[str, tuple[asyncio.Semaphore, int]] = {}
# Các nhóm mà task hiện tại đang giữ, để `llm_slot` vào lại được (xem docstring của nó).
_held_slots: ContextVar[frozenset] = ContextVar("llm_pool_held_slots", default=frozenset())


def _slot_limit(kind: str) -> int:
    """Cỡ của nhóm, đọc env. Không phải số nguyên ≥ 1 ⇒ cảnh báo, dùng mặc định.

    Không có "0 = không giới hạn": một giá trị gõ nhầm không được lặng lẽ gỡ trần. Muốn nới thì đặt số lớn.
    """
    name, default = _SLOT_ENV[kind], SLOT_DEFAULTS[kind]
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        n = int(raw)
    except ValueError:
        n = 0
    if n < 1:
        logger.warning("llm_pool.slot_env_sai %s=%r -> dung mac dinh %d", name, raw, default)
        return default
    return n


def _semaphore(kind: str) -> tuple[asyncio.Semaphore, int]:
    if kind not in SLOT_DEFAULTS:
        raise ValueError(f"nhóm llm_slot không hợp lệ: {kind!r} (chỉ có {sorted(SLOT_DEFAULTS)})")
    entry = _slots.get(kind)
    if entry is None:
        limit = _slot_limit(kind)
        entry = _slots[kind] = (asyncio.Semaphore(limit), limit)
    return entry


@asynccontextmanager
async def llm_slot(kind: str) -> AsyncIterator[None]:
    """Giữ một chỗ trong nhóm `kind` ("fg" | "label" | "bg") suốt khối `async with`.

    Chỉ bọc đúng lời gọi Gemini, không bọc lúc chờ giữa hai lượt: một lời gọi đang ngủ mà giữ chỗ là chiếm
    phần của một lời gọi khác có thể thành công ngay. `call_with_pool(slot=…)` đã làm đúng như vậy; chỉ
    vòng tự viết (`documents._call_with_retry`) mới cần gọi thẳng hàm này. Đừng `yield` bên trong khối:
    slot sẽ bị giữ cả lúc client đọc chậm.

    🚨 VÀO LẠI ĐƯỢC trong cùng một task: đang giữ nhóm `bg` mà gọi `llm_slot("bg")` lần nữa thì không lấy
    thêm. Không vậy thì `async with llm_slot("bg"): await embed_documents(...)` — plan B viết đúng như thế,
    mà `embed_documents` tự lấy `bg` — treo vĩnh viễn khi hai việc nền chạy song song: mỗi việc giữ một
    trong hai chỗ rồi chờ chỗ thứ hai, không lỗi, không log. Giá phải trả: task con tạo bên trong khối
    (`create_task`, `gather`) thừa hưởng ContextVar nên cũng bỏ qua trần — đừng chạy song song nhiều lời
    gọi Gemini bên trong một slot.

    Không có hạn chờ: mỗi lần giữ đã có hạn riêng (embed 15s, viết lại câu hỏi trong 6s, gắn nhãn theo
    timeout HTTP). Phải chờ thì ghi `llm_pool.slot_wait` — số đo để chỉnh `SLOT_DEFAULTS` sau này.
    """
    sem, limit = _semaphore(kind)
    held = _held_slots.get()
    if kind in held:
        yield
        return
    if sem.locked():
        t0 = time.monotonic()
        await sem.acquire()
        logger.info("llm_pool.slot_wait kind=%s limit=%d waited_ms=%d",
                    kind, limit, (time.monotonic() - t0) * 1000)
    else:
        await sem.acquire()
    token = _held_slots.set(held | {kind})
    try:
        yield
    finally:
        _held_slots.reset(token)
        sem.release()


# ---------------------------------------------------------------------------
# Thang của một lời gọi
# ---------------------------------------------------------------------------

class Next(NamedTuple):
    """Quyết định của `Ladder.on_failure` sau một lượt hỏng."""

    attempt: Optional[Attempt]   # None = dừng
    wait_s: float                # ngủ bao lâu TRƯỚC lượt này (0 = thử ngay)
    kind: str                    # loại của lỗi vừa xảy ra


def _fake_503_count() -> int:
    """Env GEMINI_FAKE_503=N: N lượt ĐẦU của mỗi lời gọi có bật giả lập ném Simulated503. 0 = tắt."""
    return int(os.getenv("GEMINI_FAKE_503", "0") or "0")


class Ladder:
    """Thang thử lại của MỘT lời gọi Gemini: sau mỗi lượt hỏng, chọn lượt kế (model, key) và số giây chờ.

    Tạo mới cho mỗi lời gọi, không dùng lại. `Ladder` không tự ngủ, không tự gọi Gemini: nơi gọi chạy
    vòng lặp — `call_with_pool`, hoặc tự viết khi phải phát event giữa các lượt (`stream_answer`). Nhờ
    vậy luật kiểm được bằng test thuần, không cần mạng hay đồng hồ.
    """

    def __init__(self, models: Sequence[str], *, max_attempts: int = MAX_ATTEMPTS,
                 simulate_overload: bool = False):
        if len(set(models)) != len(models):
            # `[MODEL, MODEL, FALLBACK_MODEL]` là mẹo của thang cũ để thử flash hai lần. Thang này tự
            # thử lại cùng model sau 503/500; lặp tên chỉ làm sai phép đếm "lần 2 ở model này".
            raise ValueError(f"models không được lặp phần tử: {list(models)}")
        self._models = list(models)
        self._max_attempts = max_attempts
        self._keys = keys()
        self._start = _take_rotation(len(self._keys)) if self._keys else 0
        self._model_idx = 0
        self._tried: set[int] = set()       # key đã thử ở model đang thử
        self._server_errors = 0             # OVERLOAD + SERVER_ERROR ở model đang thử, đếm chung
        self._rejected: set[int] = set()    # key bị từ chối: loại khỏi MỌI model của lời gọi này
        self._timeouts = 0                  # số lần quá giờ trong cả lời gọi
        self._fake_n = _fake_503_count() if simulate_overload else 0
        self.attempts_made = 0              # số lượt đã phát ra, tính cả lượt đang chạy
        self.total_wait_s = 0.0

    @property
    def fake_503(self) -> bool:
        """Lượt đang chạy có phải ném Simulated503 thay vì gọi Gemini không (GEMINI_FAKE_503)."""
        return 0 < self.attempts_made <= self._fake_n

    def first(self) -> Optional[Attempt]:
        """Lượt đầu tiên; None khi pool rỗng (chưa cấu hình key) hoặc không có model."""
        if not self._keys or not self._models:
            return None
        return self._make(self._untried_key())

    def on_failure(self, attempt: Attempt, e: BaseException) -> Next:
        """Ghi nhận lượt `attempt` hỏng vì `e` (đặt cooldown qua `note_failure`), trả lượt kế.

        Xét theo thứ tự:
          1. OTHER ⇒ dừng: lỗi của request, thử lại ra y hệt.
          2. Hết `max_attempts`, hoặc quá giờ lần hai ⇒ dừng.
          3. Chọn lượt kế:
             · RATE_LIMIT / KEY_REJECTED: key chưa thử kế tiếp cùng model, không chờ; hết key thì model kế.
             · OVERLOAD / SERVER_ERROR lần 1 ở model này: cùng model, key chưa thử kế tiếp — không còn
               thì dùng lại chính key vừa lỗi (503/500 là lỗi phía Google, đổi key không phải là chữa).
               Chờ 2s / 1s. Lần 2 ở model này: model kế.
             · Quá giờ lần 1: model kế ngay. Không thử lại cùng model — mỗi lượt treo tốn đủ thời gian
               timeout, mà trần chờ không tính thời gian chạy của lượt.
          4. Chỉ còn đúng 1 lượt mà chưa ở model cuối ⇒ lượt đó sang model kế (dành cho model dự phòng).
          5. Đổi model thì không chờ; hết model ⇒ dừng.
          6. Chờ thêm làm tổng chờ vượt `MAX_TOTAL_WAIT_S` ⇒ dừng.
        """
        kind = note_failure(attempt, e)
        self._tried.add(attempt.key_index)
        if kind == KEY_REJECTED:
            self._rejected.add(attempt.key_index)
        timed_out = _is_timeout(e)
        if timed_out:
            self._timeouts += 1

        if kind == OTHER or self.attempts_made >= self._max_attempts or self._timeouts >= 2:
            return self._give_up(attempt, kind)

        key: Optional[int] = None
        wait = 0.0
        if timed_out:
            pass
        elif kind in (RATE_LIMIT, KEY_REJECTED):
            key = self._untried_key()
        else:
            self._server_errors += 1
            if self._server_errors < 2:
                key = self._untried_key()
                if key is None:
                    key = attempt.key_index
                wait = OVERLOAD_WAIT_S if kind == OVERLOAD else SERVER_ERROR_WAIT_S

        on_last_model = self._model_idx == len(self._models) - 1
        if key is not None and not on_last_model and self._max_attempts - self.attempts_made == 1:
            key = None

        if key is None:
            wait = 0.0
            key = self._switch_model()
            if key is None:
                return self._give_up(attempt, kind)

        if self.total_wait_s + wait > MAX_TOTAL_WAIT_S:
            return self._give_up(attempt, kind)
        self.total_wait_s += wait
        nxt = self._make(key)
        logger.warning("llm_pool.retry model=%s key=#%d attempt=%d/%d loai=%s -> model=%s key=#%d cho_s=%g",
                       attempt.model, attempt.key_index, self.attempts_made - 1, self._max_attempts, kind,
                       nxt.model, nxt.key_index, wait)
        return Next(nxt, wait, kind)

    def _give_up(self, attempt: Attempt, kind: str) -> Next:
        logger.warning("llm_pool.give_up model=%s key=#%d attempt=%d/%d loai=%s cho_s=%g",
                       attempt.model, attempt.key_index, self.attempts_made, self._max_attempts, kind,
                       self.total_wait_s)
        return Next(None, 0.0, kind)

    def _make(self, key_index: int) -> Attempt:
        self.attempts_made += 1
        return Attempt(self._models[self._model_idx], self._keys[key_index], key_index)

    def _untried_key(self) -> Optional[int]:
        """Key kế tiếp chưa thử ở model đang thử và chưa bị từ chối; None khi hết."""
        model = self._models[self._model_idx]
        for i in _key_order(model, self._start, time.monotonic()):
            if i not in self._tried and i not in self._rejected:
                return i
        return None

    def _switch_model(self) -> Optional[int]:
        """Sang model kế, trả key đầu tiên của nó; None khi hết model hoặc mọi key đã bị từ chối."""
        if self._model_idx + 1 >= len(self._models):
            return None
        self._model_idx += 1
        self._tried.clear()
        self._server_errors = 0
        return self._untried_key()


async def call_with_pool(models: Sequence[str], fn: Callable[[object, str], Awaitable], *,
                         on_wait: Optional[Callable[[float], Awaitable]] = None,
                         max_attempts: int = MAX_ATTEMPTS, attempt_timeout_s: Optional[float] = None,
                         simulate_overload: bool = False, slot: Optional[str] = None):
    """Gọi `fn(client, model)` qua thang `Ladder`, trả kết quả của lượt đầu tiên thành công.

    - Lượt nào cũng hỏng ⇒ `LlmFailure(kind, cause)`, kể cả OTHER: nơi gọi chỉ bắt một kiểu lỗi.
    - Lỗi ngoài `GEMINI_ERRORS` (parse JSON, lỗi lập trình) đi thẳng ra, không bọc, không phạt key.
    - `on_wait(delay_s)` (async) được gọi trước mỗi lần ngủ, để nơi gọi phát tiến trình.
    - `attempt_timeout_s`: một lượt quá giờ ⇒ `TimeoutError`, tính là quá giờ (sang model kế).
    - `simulate_overload`: lời gọi này chịu `GEMINI_FAKE_503`. Chỉ bật ở nơi người dùng chờ câu trả lời
      (trả lời, gắn nhãn, viết lại câu hỏi), để dev đặt N=2 không làm hỏng luôn bước embed.
    - `slot`: lấy `llm_slot(slot)` quanh TỪNG lượt, nhả ra trước khi chờ giữa hai lượt. Lượt giả 503 không
      lấy slot vì không gọi Gemini. `attempt_timeout_s` tính từ SAU khi có slot: tính cả lúc xếp hàng thì
      chờ lâu trông như Gemini treo — thang đổi model rồi bỏ cuộc trong khi Gemini chưa hề được gọi.

    Không dùng cho generator phát event giữa các lượt (`stream_answer`, `documents._call_with_retry`):
    chúng chỉ được thử lại khi chưa phát chữ nào, nên tự chạy vòng lặp cùng hình dạng trên `Ladder`.
    """
    ladder = Ladder(models, max_attempts=max_attempts, simulate_overload=simulate_overload)
    attempt = ladder.first()
    if attempt is None:
        raise LlmFailure(OTHER, RuntimeError("Chưa cấu hình GEMINI_API_KEY"))
    while True:
        try:
            if ladder.fake_503:
                raise Simulated503()
            async with (llm_slot(slot) if slot else nullcontext()):
                coro = fn(get_client(attempt.api_key), attempt.model)
                if attempt_timeout_s:
                    return await asyncio.wait_for(coro, attempt_timeout_s)
                return await coro
        except GEMINI_ERRORS as e:
            nxt = ladder.on_failure(attempt, e)
            if nxt.attempt is None:
                raise LlmFailure(nxt.kind, e) from e
            if nxt.wait_s:
                if on_wait is not None:
                    await on_wait(nxt.wait_s)
                await asyncio.sleep(nxt.wait_s)
            attempt = nxt.attempt
