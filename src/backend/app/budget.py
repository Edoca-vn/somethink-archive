"""
Trần chi tiêu token cho `/api/chat` — đọc từ SỔ CÁI `chat_answers`/`contribution_reward_*`, không đếm
trong RAM.

Vì sao module riêng chứ không nhét vào route: đây là ranh giới duy nhất mà mọi logic trần phải đi qua;
đừng để nó rò ngược vào `routes/chat.py`.

🚨 THAY ĐỔI NGHIỆP VỤ LỚN (21/08/2026) — đảo NGƯỢC thiết kế "kho tiêu dần" cũ. Đọc kỹ trước khi sửa:

  1. Hạn mức CÁ NHÂN không còn reset theo NGÀY nữa — reset theo KỲ HỌC (`dau_ky`/`ky_ke_tiep`: kỳ 1
     01/01-25/07, kỳ 2 26/07-31/12). Trần free/kỳ là MỘT số duy nhất gộp CẢ vào+ra (`NGAN_SACH_NGUOI_KY`),
     không tách hai chiều như trần ngày cũ.
  2. Trần TOÀN HỆ (`NGAN_SACH_CHUNG_VAO/RA`) vẫn theo NGÀY như cũ — nó bảo vệ chi phí vận hành hằng
     ngày, không liên quan chu kỳ học tập của từng người, KHÔNG đổi.
  3. Trần toàn hệ giờ CHỈ kiểm khi lượt đó tiêu từ FREE-KỲ. Còn KHO thưởng điểm-đóng-góp (`kho_con_lai`)
     thì lượt tiêu THẲNG từ kho, KHÔNG bị trần toàn hệ chặn — đảo ngược hẳn thiết kế cũ (bản cũ: kho chỉ
     mở khoá trần NGƯỜI, không bao giờ mở khoá trần CHUNG).
  4. Thứ tự tiêu ĐẢO NGƯỢC: **KHO tiêu TRƯỚC**, free-kỳ chỉ là nơi "nhảy sang" khi kho đã cạn. Ngược hẳn
     bản cũ ("free trước, kho chỉ là lưới an toàn khi vượt trần").
  5. Không hồi tố: hạn mức free-kỳ chỉ tính phần dùng TỪ `NGAY_TRIEN_KHAI_KY` trở đi, không tính lùi về
     đầu kỳ hiện tại (kỳ có thể đã có vài tuần dữ liệu dưới trần NGÀY cũ, hồi tố sẽ khoá oan hàng loạt
     người ngay ngày đầu triển khai).

🚨 BỔ SUNG 28/08/2026 — TRẦN RÚT KHO THEO NGÀY (`TRAN_KHO_NGAY`). Mục 3 ở trên nói kho miễn trừ trần
CHUNG, và điều đó GIỮ NGUYÊN; nhưng "miễn trừ trần chung" từng được cài thành "miễn trừ MỌI trần ngày",
khiến một người có kho lớn tiêu bao nhiêu trong một ngày cũng được — chặn duy nhất còn lại là
`ratelimit.enforce("chatgen:…", 30, 3600)` theo GIỜ, tức ~276k token/giờ, xấp xỉ NỬA ngân sách CẢ NGÀY
của toàn hệ, từ một người.

  · Lý lẽ cũ ("kho là tiền TỰ KIẾM, trường không hề trả") SAI về kinh tế: không có sự kiện doanh thu nào
    khi ai đó đăng tài liệu — trường trả Gemini y hệt nhau cho token kho và token free-kỳ. Kho là KHOẢN NỢ
    trường tự hứa, ghi bằng chính thứ trường phải đi mua.
  · Nhưng ý ĐÚNG bên trong nó vẫn phải giữ: để trần CHUNG chặn người có kho là bội hứa vì MỨC TIÊU CỦA
    NGƯỜI KHÁC. Nên tách hai chuyện ra: kho vẫn miễn nhiễm trần CHUNG, nhưng có trần rút NGÀY của riêng
    mình.
  · Cạn suất ngày KHÔNG phải một trạng thái chặn mới — nó chỉ làm `con_hom_nay` về 0, và luồng cũ TỰ rơi
    về đúng nhánh free-kỳ + trần chung. Không có giá trị `qua_han` mới. Xem `_buc_tranh`.

  Xem `_buc_tranh` cho luật chặn đầy đủ, `da_dung_ky` cho cách sổ free-kỳ trừ đúng phần đã được kho gánh.

🚨 BỔ SUNG 17/09/2026 — NỢ THU HỒI (Đợt 18.2, migration 070). Đảo quyết định (a) của Đợt 9 ("không truy
thu phần đã tiêu"), vì `max(0, ...)` lúc đọc không tha thật: lần cấp sau âm thầm gánh phần đã tha.

  · Thưởng bị thu hồi sau khi người đăng đã tiêu ⇒ phần đã tiêu là NỢ, `kho_con_lai` được phép ÂM.
  · Nợ trả theo thứ tự: lần cấp thưởng mới (tự động, phép cộng trừ của sổ) → miễn phí kỳ còn lại của kỳ
    hiện tại → miễn phí các kỳ sau, mỗi kỳ tối đa trọn hạn mức kỳ.
  · Chỗ ghi DUY NHẤT là `settle_reward_debt`, gọi trong `tinh_han_muc` khi kho âm — tức ở lần đọc hạn mức
    kế tiếp của người đó. Kỳ người đó không quay lại thì không trừ gì.
  · Kho âm KHÔNG phải trạng thái chặn mới: `con_hom_nay` đã kẹp về 0, nên luồng cũ tự rơi về nhánh
    free-kỳ + trần chung.

🚨 VÌ SAO ĐỌC DB CHỨ KHÔNG ĐẾM TRONG RAM: `app/ratelimit.py` giữ bộ đếm trong RAM tiến trình, nên mỗi
lần backend restart là mọi bộ đếm về 0. Với hạn mức theo GIỜ thì mất mát đó không đáng kể. Với trần
chi tiêu theo NGÀY/KỲ thì nó là lỗ hổng chí mạng: một vòng crash-loop trở thành máy khuếch đại chi tiêu,
đúng lúc không ai đang nhìn. Sổ cái thì restart bao nhiêu lần cũng còn nguyên.
Hai tầng KHÔNG thay nhau được và cùng phải giữ:
  · `ratelimit.enforce` (RAM, theo giờ)  — chặn BÙNG NỔ tức thời của một người.
  · module này          (DB,  theo ngày/kỳ) — chặn TỔNG chi tiêu, và chia phần cho từng người.

⚠ KHÔNG ĐO ĐƯỢC token embed. `embed_query()` không trả số token vì Developer API luôn cho
`token_count = None` (xem `app/embedding.py::_embed`). Vậy trần này BẢO ĐẢM phần SINH — chiếm >90%
chi phí một lượt — còn phần embed chỉ bị chặn bởi `MAX_QUERY_CHARS = 1000` và rate-limit
`chat:{user}` 100 lượt/giờ. Ghi ra đây để người sau không tưởng trần là tuyệt đối.
"""

import os
from datetime import date, datetime
from typing import Optional
from zoneinfo import ZoneInfo

from .auth import is_admin_email

# Đọc từ env theo nếp config.py ⇒ nâng trần là sửa .env.production rồi restart, KHÔNG phải deploy lại
# code. Số mặc định chốt 06/08/2026 từ số đo thật (24 lượt sinh: TB 1.936 token vào / 633 ra):
#   · trần CHUNG 100k vào ≈ 51 lượt sinh/ngày cho TOÀN HỆ (ca xấu nhất 4.089 token/lượt ⇒ ≈ 24 lượt).
#     Ràng buộc chặt hơn là VÀO, không phải RA — 40k ra tương đương ~63 lượt.
#   · trần NGƯỜI 10k vào ≈ 5 lượt/người/ngày ⇒ cần ≥10 người khác nhau mới vét sạch được một ngày.
# 🚨 Đây là CÔNG TẮC NGẮT, không phải kế hoạch dung lượng. Mở cửa lần đầu thì thà chặn sớm còn hơn
#    cháy ví; đọc GET /api/chat/budget vài ngày rồi hãy quyết có nâng hay không.
#
# 🚨 NHÂN 3 ngày 08/08/2026 (nhóm G) — con số không đổi vì ai đó thấy chật, mà vì MỘT LƯỢT ĐÃ ĐẮT
# GẤP 3. Trước đó mỗi đề chỉ góp ĐÚNG MỘT chunk vào prompt (`DISTINCT ON` ở routes/chat.py); giờ góp
# cả tài liệu, nên phần nguồn nhảy từ ~2.200 lên tới 12.000 ký tự ⇒ prompt điển hình ~2.032 → ~5.500
# token. Giữ trần cũ thì hạn mức mỗi người tụt còn 2 câu/ngày. Nhân 3 là để MỨC PHỤC VỤ ĐỨNG YÊN
# (~50 lượt/ngày toàn hệ, ~5 lượt/người) trong khi ngữ cảnh dày lên gấp 5.
# ⇒ Sửa `MAX_CONTEXT_CHARS` (answering.py) mà quên bốn số này là tự tay bóp hạn mức người dùng.
# Tỉ lệ vào:ra giữ nguyên 2,5:1 để VÀO vẫn là ràng buộc chặt hơn — mọi tính toán ở trên dựa vào đó.
#
# 🚨 NHÂN 1,5 ở HAI SỐ VÀO ngày 14/08/2026 — cùng một lý do, lần thứ hai: một lượt HỎI TIẾP đắt hơn
# vì nó nay chở cả tài liệu của các lượt trước (`TRAN_MANG_SANG` + `TRAN_NHAC_LAI` = tối đa +9.000 ký
# tự ≈ +3.000 token). Số đo trước đợt này: TB 3.475 token vào / 846 ra trên 46 lượt sinh.
# CHỈ nâng VÀO, không nâng RA, và đó là kết luận từ số đo chứ không phải sự lười: mang ngữ cảnh sang
# không làm câu trả lời dài thêm một chữ nào. Kiểm lại rằng VÀO vẫn bó trước — giả định mà mọi tính
# toán trong khối này dựa vào: 45.000/6.500 ≈ 6,9 lượt · 12.000/846 ≈ 14,2 lượt. Đạt.
# ⚠ Nâng trần giữ cho SỐ LƯỢT/NGÀY gần như đứng yên (8,6 → ~6,9 ở ca xấu nhất); nó KHÔNG làm hội
# thoại sâu thành miễn phí — một cuộc 6 lượt tốn khoảng gấp đôi trước đợt này. Đọc
# `GET /api/chat/budget` vài ngày rồi chỉnh lại bằng env, đừng đoán.
NGAN_SACH_CHUNG_VAO = int(os.getenv("CHAT_BUDGET_DAY_INPUT",   "450000"))
NGAN_SACH_CHUNG_RA  = int(os.getenv("CHAT_BUDGET_DAY_OUTPUT",  "120000"))

# 🚨 Từ 21/08/2026: MỘT số duy nhất, gộp vào+ra, theo KỲ HỌC — thay hẳn cặp
# CHAT_BUDGET_USER_INPUT/OUTPUT theo NGÀY cũ. Xem docstring đầu file cho lý do đổi.
NGAN_SACH_NGUOI_KY = int(os.getenv("CHAT_BUDGET_TERM_USER", "45000"))

# 🚨 Trần RÚT KHO mỗi người mỗi NGÀY (giờ VN) — 28/08/2026. Kho vẫn miễn trừ trần CHUNG như cũ; đây là
# một trần KHÁC, của riêng người đó, chỉ bó TỐC ĐỘ tiêu chứ không đụng tới số dư.
# Neo vào đúng trần thưởng một tài liệu (`reward_rubric.MAX_TOKENS`, cũng 50k) để câu chuyện tự
# giải thích và đúng theo nghĩa đen: "mỗi đề bạn đóng góp = một ngày dùng thoải mái".
#   · 50k ≈ 5 lượt/NGÀY (giá thật ~9-10k/lượt) — trong khi free-kỳ 45k ≈ 5 lượt cho CẢ KỲ.
#   · 50k / 570k (trần chung gộp vào+ra) = 8,8% ⇒ phải 6 người cùng vét max mới tới 53% ngân sách ngày.
#   · Trần 30 đề mức đầy đủ mỗi kỳ ĐÃ BỎ ở Đợt 11 (G3) — không còn phanh nào cho tổng phát hành, chỉ
#     còn trần mỗi tài liệu và chính trần rút kho theo ngày này. Ghi lại để không tưởng là còn.
# CỐ Ý là env RIÊNG chứ không đọc thẳng reward_rubric.MAX_TOKENS: hai núm này sẽ có ngày cần chỉnh độc lập.
TRAN_KHO_NGAY = int(os.getenv("CHAT_BUDGET_KHO_DAY", "50000"))

# 🚨 BẪY MÚI GIỜ (đã kiểm 06/08/2026: container db chạy `TimeZone = UTC`).
# `date_trunc('day', now())` cắt ngày theo UTC ⇒ trần sẽ RESET LÚC 07:00 GIỜ VIỆT NAM, giữa buổi sáng.
# Sai kiểu này KHÔNG báo lỗi, chỉ mở/đóng sai giờ — và tới lúc có người kêu thì rất khó lần ra.
# Vì thế phải quy về giờ VN hai lượt: `now() AT TIME ZONE MUI_GIO` cho ra timestamp TRẦN (giờ treo
# tường VN) để `date_trunc` cắt đúng nửa đêm VN, rồi `AT TIME ZONE MUI_GIO` lần nữa để đưa mốc đó về
# timestamptz mà so được với `created_at`. CÙNG bẫy áp dụng cho mốc đầu KỲ ở `_DA_DUNG_KY_SQL`.
# 🚨 Bẫy thứ hai, riêng cho mốc là tham số DATE (sửa 16/09/2026): phải viết `$n::date::timestamp AT TIME
# ZONE`, không được bỏ `::timestamp`. Thiếu nó, Postgres ép date sang timestamptz (kiểu ưu tiên) theo giờ
# PHIÊN, AT TIME ZONE trả về giờ treo tường không múi, rồi phép so lại hiểu giờ đó theo UTC ⇒ mốc rơi vào
# 14:00 giờ VN. Lỗi này đã chạy thật từ 21/08/2026: 14 tiếng đầu mỗi kỳ không bị trừ miễn phí kỳ.
MUI_GIO = "Asia/Ho_Chi_Minh"

# Ngày tính năng "hạn mức theo kỳ" THẬT SỰ chạy trên prod — chặn hồi tố (xem docstring đầu file, mục 5).
# 🚨 PHẢI chỉnh env này về đúng ngày deploy thật nếu khác ngày viết code, không được để mặc định trôi.
NGAY_TRIEN_KHAI_KY = date.fromisoformat(os.getenv("CHAT_BUDGET_TERM_CUTOVER", "2026-08-21"))

_DAU_NGAY = f"date_trunc('day', now() AT TIME ZONE '{MUI_GIO}') AT TIME ZONE '{MUI_GIO}'"

_DA_DUNG_SQL = f"""
SELECT
  coalesce(sum(coalesce(prompt_tokens, 0) + coalesce(rewrite_prompt_tokens, 0)), 0)::bigint AS vao,
  coalesce(sum(coalesce(output_tokens, 0) + coalesce(rewrite_output_tokens, 0)), 0)::bigint AS ra,
  count(*)::bigint AS luot,
  {_DAU_NGAY} AS moc
FROM chat_answers
WHERE created_at >= {_DAU_NGAY}
  AND ($1::uuid IS NULL OR user_id = $1)
"""


async def da_dung(conn, user_id: Optional[str] = None) -> dict:
    """Token đã tiêu HÔM NAY (theo giờ VN). `user_id=None` ⇒ tính TOÀN HỆ.

    → {"vao": int, "ra": int, "luot": int, "moc": datetime}

    🚨 Từ 21/08/2026 hàm này CHỈ còn dùng cho trần CHUNG (`user_id=None`) — trần CÁ NHÂN đã chuyển
    sang `da_dung_ky` (theo kỳ, không phải ngày). Gọi hàm này với một `user_id` cụ thể vẫn hoạt động
    đúng (tính riêng người đó THEO NGÀY) nhưng không còn ý nghĩa nghiệp vụ nào dùng tới — đừng hồi
    sinh cách dùng cũ mà không đọc lại docstring đầu file trước.

    `moc` là mốc đầu ngày đã dùng để lọc — lấy luôn từ chính truy vấn này thay vì tính lại ở Python,
    để cái hiện ra cho người vận hành không thể lệch với cái thật sự đang chặn.

    Cộng cả cặp cột của bước sinh lẫn bước hiểu câu hỏi tiếp — xem LUẬT ở migration 041: mọi lệnh gọi
    Gemini phục vụ một lượt đều ghi token vào cùng một dòng. Thêm bước gọi model mới ở đợt sau thì
    thêm cột và cộng vào đây, không phải nghĩ lại gì.
    """
    r = await conn.fetchrow(_DA_DUNG_SQL, user_id)
    return {"vao": int(r["vao"]), "ra": int(r["ra"]), "luot": int(r["luot"]), "moc": r["moc"]}


def dau_ky(hom_nay: date) -> date:
    """Ngày bắt đầu KỲ HỌC chứa `hom_nay` (giờ VN, xem `MUI_GIO`).

    Kỳ 1: 01/01-25/07 · Kỳ 2: 26/07-31/12, lặp lại mỗi năm dương lịch. Thuần — không đụng DB, test
    trực tiếp bằng ngày biên (25/07, 26/07, 01/01, 31/12).
    """
    nam = hom_nay.year
    if date(nam, 1, 1) <= hom_nay <= date(nam, 7, 25):
        return date(nam, 1, 1)
    return date(nam, 7, 26)


def ky_ke_tiep(hom_nay: date) -> date:
    """Ngày bắt đầu KỲ liền sau kỳ chứa `hom_nay` — dùng để nói cho người dùng biết khi nào hạn mức
    free-kỳ đặt lại (xem `ly_do_nguoi_doc`). Qua năm sau khi `hom_nay` đã ở kỳ 2."""
    nam = hom_nay.year
    if hom_nay <= date(nam, 7, 25):
        return date(nam, 7, 26)
    return date(nam + 1, 1, 1)


def _hom_nay_vn() -> date:
    return datetime.now(ZoneInfo(MUI_GIO)).date()


def moc_dau_ky_hieu_luc() -> date:
    """Mốc THỰC SỰ dùng để lọc sổ free-kỳ = max(đầu kỳ hiện tại, `NGAY_TRIEN_KHAI_KY`).

    Đây chính là chỗ áp dụng "không hồi tố" (mục 5, docstring đầu file): nếu kỳ hiện tại đã bắt đầu
    từ trước ngày tính năng này chạy, KHÔNG tính phần đã tiêu trước đó vào hạn mức kỳ mới.
    """
    return max(dau_ky(_hom_nay_vn()), NGAY_TRIEN_KHAI_KY)


_DA_DUNG_KY_SQL = f"""
SELECT
  coalesce(sum(coalesce(prompt_tokens, 0) + coalesce(rewrite_prompt_tokens, 0)
             + coalesce(output_tokens, 0) + coalesce(rewrite_output_tokens, 0)), 0)::bigint
  -
  coalesce((
    SELECT sum(so_token) FROM contribution_reward_spend
    WHERE user_id = $1 AND created_at >= $2::date::timestamp AT TIME ZONE '{MUI_GIO}'
  ), 0)::bigint
  +
  coalesce((
    SELECT sum(tokens) FROM reward_debt_repayments WHERE user_id = $1 AND term_start = $3
  ), 0)::bigint
  AS da_dung
FROM chat_answers
WHERE user_id = $1 AND created_at >= $2::date::timestamp AT TIME ZONE '{MUI_GIO}'
"""


async def da_dung_ky(conn, user_id: str) -> dict:
    """Token FREE-KỲ đã dùng, TỪ `moc_dau_ky_hieu_luc()` — gộp vào+ra, MỘT số duy nhất (khác `da_dung`).

    → {"da_dung": int, "moc": date}

    🚨 Đã TRỪ phần token mà KHO gánh (`contribution_reward_spend`) trong cùng cửa sổ. Bắt buộc phải
    trừ: vì kho tiêu TRƯỚC (xem docstring đầu file), một token đã được kho trả tiền thì KHÔNG được
    tính hao thêm lần nữa vào sổ free-kỳ — nếu không, free-kỳ sẽ cạn song song với kho dù người dùng
    chưa hề "chạm" tới free-kỳ, phá đúng cái lợi ích mà thứ tự "kho trước" hứa hẹn.

    🚨 Đã CỘNG phần free-kỳ của CHÍNH kỳ này bị giữ lại để trả nợ thu hồi (`reward_debt_repayments`, xem
    `settle_reward_debt`): người dùng không được dùng số token đó nữa. Dòng trả nợ gắn với ĐẦU KỲ
    (`dau_ky(moc)`), không lọc theo `created_at` như hai sổ kia.
    """
    moc = moc_dau_ky_hieu_luc()
    raw = await conn.fetchval(_DA_DUNG_KY_SQL, user_id, moc, dau_ky(moc))
    return {"da_dung": max(0, int(raw)), "moc": moc}


async def kiem_tra(conn, user: dict) -> Optional[str]:
    """Lượt này có được phép GỌI MODEL SINH không.

    → None nếu còn hạn mức · `"chung"` nếu hết trần toàn hệ (và đang tiêu free-kỳ) · `"nguoi"` nếu hết
    CẢ kho lẫn free-kỳ.

    Admin KHÔNG bị chặn (nghiệm thu phải luôn chạy được), nhưng lượt của admin VẪN được cộng vào
    tổng — nó tiêu tiền thật, chỉ là không bị khoá cửa.

    🚨 HAI TÍNH CHẤT phải biết trước khi sửa hàm này — cả hai đều là đánh đổi CÓ CHỦ Ý:

    1. **Không đặt chỗ trước.** Không thể biết lượt sắp chạy tốn bao nhiêu, nên phép kiểm chỉ là "đã
       dùng ≥ trần thì chặn". Lượt cuối cùng vì thế được phép vượt trần tối đa đúng MỘT lượt.
       Muốn khít hơn thì phải đặt chỗ trước rồi hoàn lại — đắt hơn nhiều so với thứ nó mua được.
    2. **Có đua.** Backend chạy 1 worker asyncio, nhưng chuỗi đọc → kiểm → chạy cắt qua `await`, nên
       hai lượt đồng thời cùng thấy "còn hạn". Biên vượt = số lượt đồng thời × một lượt. Đổi lại là
       không phải khoá bảng ở đường nóng.

    KHÔNG cache kết quả: đúng một-hai truy vấn mỗi lượt sinh, có index, và với trần ~51 lượt/ngày thì
    đó là con số không đáng bàn. Cache chính là thứ tái tạo lại lỗ hổng "restart thì mất đếm" mà cả
    module này sinh ra để chữa.

    Thân hàm chỉ còn là lớp mỏng trên `tinh_han_muc()` (10/08/2026). Gộp lại vì phép QUYẾT ĐỊNH và
    phép HIỂN THỊ bắt buộc phải đọc cùng một sổ tại cùng một thời điểm — xem docstring hàm đó.
    """
    return (await tinh_han_muc(conn, user))["qua_han"]


async def tinh_han_muc(conn, user: dict) -> dict:
    """Bức tranh hạn mức ĐẦY ĐỦ của một người, ngay lúc này — vừa để chặn, vừa để hiện.

    → {"khong_gioi_han", "qua_han", "ky", "thuong", "chung"}

    🚨 VÌ SAO MỘT HÀM CHỨ KHÔNG HAI. Thanh hạn mức ở thanh bên và cái cổng chặn lượt sinh phải nói
    cùng một câu. Tính chúng ở hai chỗ là mở đúng cái cửa mà đợt 10/08/2026 vừa đi đóng: giao diện
    khoe "còn X token" trong khi backend đã chặn — hoặc ngược lại. Ai thêm chiều hạn mức mới thì sửa
    ĐÚNG hàm này, hai đầu ra tự khớp.

    Admin: KHÔNG truy vấn gì cả. Họ không bị chặn nên mọi con số đều không đổi được kết cục, và giữ
    nguyên như vậy là giữ đúng cái giá cũ của `kiem_tra()` (0 truy vấn cho admin).

    Người thường: LUÔN chạy cả BỐN truy vấn (chung, free-kỳ, số dư kho, phần kho đã rút hôm nay), kể cả
    khi kho còn suất sẽ khiến `chung` không còn ảnh hưởng tới `qua_han` — đắt thêm vài truy vấn có index,
    đổi lại `cong_luot()` luôn có đủ `chung`/`ky` để cập nhật mà không cần rẽ nhánh None.

    🚨 Từ 17/09/2026 hàm này CÓ THỂ GHI SỔ: kho âm (nợ thu hồi) thì `settle_reward_debt` chuyển phần
    free-kỳ còn trống sang trả nợ TRƯỚC khi đọc free-kỳ, để bức tranh trả về đã gồm phần bị trừ. Đặt ở
    đây chứ không ở route vì cổng chặn và thanh hạn mức đều đi qua đúng hàm này. Kho không âm thì không
    thêm truy vấn nào.
    """
    if is_admin_email(user.get("email")):
        return {"khong_gioi_han": True, "qua_han": None, "ky": None, "thuong": None, "chung": None}

    balance = await kho_con_lai(conn, user["sub"])
    if balance < 0 and await settle_reward_debt(conn, user["sub"], han_muc_nguoi(user)):
        balance = await kho_con_lai(conn, user["sub"])
    kho = {
        "so_du": balance,
        "da_rut_hom_nay": await da_rut_kho_hom_nay(conn, user["sub"]),
    }
    chung_dung = await da_dung(conn, None)
    chung = {"vao": chung_dung["vao"], "ra": chung_dung["ra"],
             "tran_vao": NGAN_SACH_CHUNG_VAO, "tran_ra": NGAN_SACH_CHUNG_RA}
    ky_dung = await da_dung_ky(conn, user["sub"])
    ky = {"da_dung": ky_dung["da_dung"], "tran": han_muc_nguoi(user)}
    return _buc_tranh(chung, ky, kho)


# 🚨 Từ 17/09/2026 (Đợt 18.2) số dư kho ĐƯỢC PHÉP ÂM — đảo quyết định (a) 28/08/2026 "không truy thu".
# `revoked_at IS NULL` (migration 062) chỉ nằm ở câu con CẤP, câu con TIÊU cố ý không có điều kiện tương
# ứng: cấp 50k → tiêu 30k → thu hồi ⇒ 0 − 30.000 = −30.000, tức người đăng NỢ 30.000. Câu con thứ ba cộng
# phần free-kỳ đã giữ lại để trả nợ (migration 070, xem `settle_reward_debt`).
# Đừng thêm lại `max(0, ...)` ở đây hay ở hàm dưới: kẹp về 0 là xoá nợ lúc ĐỌC, rồi lần cấp sau âm thầm
# gánh nó — đúng lỗi đợt này đi sửa. Nơi nào cần số không âm (`con_hom_nay`, sức rút ở billing) tự kẹp.
_KHO_CON_LAI_SQL = """
SELECT
  coalesce((SELECT sum(granted_tokens) FROM contribution_reward_grants
             WHERE user_id = $1 AND revoked_at IS NULL), 0)::bigint
  - coalesce((SELECT sum(so_token)     FROM contribution_reward_spend  WHERE user_id = $1), 0)::bigint
  + coalesce((SELECT sum(tokens)       FROM reward_debt_repayments     WHERE user_id = $1), 0)::bigint
  AS so_du
"""


async def kho_con_lai(conn, user_id: str) -> int:
    """Số dư KHO THƯỞNG điểm-đóng-góp của một người, ngay lúc này — tổng đã cấp còn hiệu lực
    (`contribution_reward_grants`) trừ tổng đã tiêu (`contribution_reward_spend`), cộng phần free-kỳ đã
    giữ lại để trả nợ (`reward_debt_repayments`). KHÔNG reset theo kỳ, KHÔNG lọc theo thời gian — kho
    tích luỹ vĩnh viễn, khác hẳn `da_dung_ky()`.

    ÂM = NỢ (Đợt 18.2): chỉ xảy ra khi một lần cấp bị thu hồi sau khi người đăng đã tiêu nó. Trên đường
    đi bình thường thì không âm được — `tinh_kho_tru()` tự chặn không cho ghi vượt số dư.
    """
    return int(await conn.fetchval(_KHO_CON_LAI_SQL, user_id))


# Khoá theo từng người, giữ tới hết transaction: hai lần đọc hạn mức đồng thời (hai tab, hai lượt hỏi)
# cùng thấy kho âm thì lần sau phải đợi lần trước ghi xong rồi đọc lại, nếu không nợ bị trừ hai lần.
_LOCK_REWARD_DEBT_SQL = "SELECT pg_advisory_xact_lock(hashtextextended('reward_debt:' || $1::text, 0))"

_INSERT_DEBT_REPAYMENT_SQL = """
INSERT INTO reward_debt_repayments (user_id, term_start, tokens) VALUES ($1, $2, $3)
"""


async def settle_reward_debt(conn, user_id: str, term_quota: int) -> int:
    """Trả nợ thu hồi bằng phần free-kỳ còn trống của kỳ hiện tại — trả số token vừa trừ (0 = không ghi).

    Ghi `min(nợ, trần kỳ − đã dùng kỳ)` vào `reward_debt_repayments`, gắn với đầu kỳ hiện tại. Sau khi chạy
    luôn đúng một trong hai: kho ≥ 0, hoặc free-kỳ đã hết — nên gọi lại không ghi thêm gì. Phần nợ còn lại
    chờ lần cấp thưởng mới hoặc kỳ sau.

    Đọc lại cả hai số SAU khi giữ khoá, không tin số người gọi đã đọc. Vẫn đua được với `_ghi_log` của một
    lượt đang chạy song song: lượt đó vào sổ free-kỳ sau khi phần trả nợ đã ghi, nên free-kỳ vượt trần thêm
    tối đa một lượt — cùng biên đã chấp nhận ở `kiem_tra`.
    """
    async with conn.transaction():
        await conn.execute(_LOCK_REWARD_DEBT_SQL, str(user_id))
        debt = -(await kho_con_lai(conn, user_id))
        if debt <= 0:
            return 0
        term = await da_dung_ky(conn, user_id)
        tokens = min(debt, term_quota - term["da_dung"])
        if tokens <= 0:
            return 0
        await conn.execute(_INSERT_DEBT_REPAYMENT_SQL, user_id, dau_ky(term["moc"]), tokens)
        return tokens


# Cùng mốc `_DAU_NGAY` mà trần CHUNG dùng — tái dùng nguyên xi để thừa hưởng luôn cú lặp múi giờ VN
# (xem khối 🚨 BẪY MÚI GIỜ ở trên). Viết lại mốc ở đây là mở đúng cái bẫy đó lần thứ hai.
_DA_RUT_KHO_SQL = f"""
SELECT coalesce(sum(so_token), 0)::bigint
  FROM contribution_reward_spend
 WHERE user_id = $1 AND created_at >= {_DAU_NGAY}
"""


async def da_rut_kho_hom_nay(conn, user_id: str) -> int:
    """Token đã RÚT TỪ KHO hôm nay (theo giờ VN) — nuôi trần `TRAN_KHO_NGAY`.

    Khác `kho_con_lai()` ở đúng một chỗ nhưng là chỗ quan trọng nhất: hàm kia đọc TỔNG cả đời (không
    lọc thời gian), hàm này chỉ đọc HÔM NAY. Số dư và tốc độ tiêu là hai đại lượng khác nhau và cả hai
    đều cần — xem `_buc_tranh`.
    """
    return int(await conn.fetchval(_DA_RUT_KHO_SQL, user_id) or 0)


def _can_chung(o: dict) -> bool:
    """Trần CHUNG (toàn hệ, theo ngày) đã cạn chưa — CHÉP NGUYÊN phép so cũ của `kiem_tra()`.

    Giữ nguyên văn `đã dùng >= trần` là có chủ ý: phép CHẶN không được đi vòng qua cách hiển thị.
    """
    return o["vao"] >= o["tran_vao"] or o["ra"] >= o["tran_ra"]


def _buc_tranh(chung: dict, ky: dict, kho: dict) -> dict:
    """Phần THUẦN của `tinh_han_muc` — tách ra để test được cả bảng ca mà không cần DB.

    `kho` = {"so_du", "da_rut_hom_nay"} — hai đại lượng KHÁC NHAU, xem `kho_con_lai`/`da_rut_kho_hom_nay`.

    🚨 LUẬT CHẶN (21/08/2026, đảo ngược thiết kế cũ; bổ sung trần rút ngày 28/08/2026):

        kho rút được hôm nay (`con_hom_nay`) > 0 ?
          CÓ  → qua_han = None LUÔN. Không kiểm trần chung, không kiểm free-kỳ — lượt tiêu THẲNG từ kho.
          KHÔNG → (kho cạn HOẶC hết suất ngày; phần token lượt này không được kho gánh sẽ tiêu từ free-kỳ)
              trần CHUNG cạn (`_can_chung`)?  → qua_han = "chung"
              free-kỳ đã dùng ≥ trần?          → qua_han = "nguoi"
              không cái nào cạn                → qua_han = None

    Vì sao trần CHUNG vẫn chỉ xét khi kho không gánh được: free-kỳ LÀ quỹ chung nên phải chịu công tắc
    ngắt chi phí vận hành, còn chặn người có kho bằng trần chung là bội hứa với họ vì MỨC TIÊU CỦA NGƯỜI
    KHÁC. (Lý lẽ cũ "kho là tiền tự kiếm nên trường không trả" thì SAI — xem docstring đầu file.)

    🚨 GIỮ CẢ `so_du` LẪN `con_hom_nay`, đừng gộp. `rut_gon()` đẩy NGUYÊN khối `thuong` này xuống người
    dùng: nhét số đã bị trần ngày cắt vào `so_du` sẽ khiến sidebar hiện "Kho đóng góp: 5.000" cho người
    thật sự có 500.000 — nói dối đúng chỗ người ta tin nhất. `con_hom_nay` tính MỘT lần ở đây rồi mọi
    hàm khác chỉ đọc, đúng nếp "một cái phễu" của module này.

    `ky["da_dung"]`/`ky["tran"]` là MỘT chiều duy nhất (gộp vào+ra, xem `da_dung_ky`/`han_muc_nguoi`) —
    khác `chung` vẫn còn 2 chiều vào/ra riêng (trần chung không đổi qua lượt sửa này).
    """
    so_du = kho["so_du"]
    da_rut = kho["da_rut_hom_nay"]
    con_hom_nay = max(0, min(so_du, TRAN_KHO_NGAY - da_rut))
    if con_hom_nay > 0:
        qua_han = None
    else:
        qua_han = "chung" if _can_chung(chung) else ("nguoi" if ky["da_dung"] >= ky["tran"] else None)
    return {
        "khong_gioi_han": False,
        "qua_han": qua_han,
        "ky": {"da_dung": ky["da_dung"], "con_lai": max(0, ky["tran"] - ky["da_dung"]), "tran": ky["tran"]},
        "thuong": {
            "so_du": so_du,
            "da_rut_hom_nay": da_rut,
            "con_hom_nay": con_hom_nay,
            "tran_ngay": TRAN_KHO_NGAY,
        },
        "chung": chung,
    }


def cong_luot(hm: dict, vao: int, ra: int) -> dict:
    """Bức tranh SAU khi cộng token của lượt vừa chạy xong — thuần, không đụng DB.

    🚨 VÌ SAO PHẢI CỘNG TAY thay vì để client gọi lại `GET /chat/budget/me` sau `done`: dòng sổ cái
    của chính lượt này chỉ được INSERT trong khối `finally` của `routes/chat.py::gen()`, tức SAU khi
    `done` đã bay ra dây. Client hỏi lại ngay lúc đó là đua với `_ghi_log` — và bên thua thì thanh
    hạn mức đứng im đúng một lượt rồi KHÔNG tự sửa cho tới câu hỏi kế.

    Trừ theo đúng thứ tự "kho trước" của `_buc_tranh`: `tru_kho = min(kho RÚT ĐƯỢC hôm nay, tổng token
    lượt)`, phần dư mới cộng vào `ky["da_dung"]`. Từ 28/08/2026 ràng buộc là `con_hom_nay` chứ không phải
    `so_du` — kho còn 500k mà suất ngày chỉ còn 5k thì lượt 9k được kho gánh 5k, 4k còn lại rơi xuống
    free-kỳ, đi đúng nhánh "kho không đủ" vốn đã có sẵn.

    Cập nhật CẢ HAI sổ kho: `so_du` giảm (tiêu thật) và `da_rut_hom_nay` tăng (suất ngày hao đi).
    """
    if hm["khong_gioi_han"]:
        return hm
    tong = vao + ra
    thuong = hm["thuong"]
    tru_kho = min(thuong["con_hom_nay"], tong)
    ky_sau = {"da_dung": hm["ky"]["da_dung"] + (tong - tru_kho), "tran": hm["ky"]["tran"]}
    kho_sau = {"so_du": thuong["so_du"] - tru_kho,
               "da_rut_hom_nay": thuong["da_rut_hom_nay"] + tru_kho}
    return _buc_tranh(_them(hm["chung"], vao, ra), ky_sau, kho_sau)


def _them(o: dict, vao: int, ra: int) -> dict:
    return {**o, "vao": o["vao"] + vao, "ra": o["ra"] + ra}


def tinh_kho_tru(hm: dict, vao: int, ra: int) -> int:
    """Phần token phải trừ kho vì CHÍNH lượt vừa chạy — thuần, không đụng DB (ghi thật ở `ghi_kho_tru`,
    gọi từ `routes/chat.py::_ghi_log` trong CÙNG transaction với dòng `chat_answers`).

    🚨 Kho tiêu TRƯỚC (21/08/2026) nên công thức chỉ còn là hấp thụ từ đầu tới hết phần kho gánh được,
    không còn khái niệm "chỉ phần vượt trần" của thiết kế cũ (đó là hệ quả của thứ tự NGƯỢC LẠI — free
    trước).

    Chặn bằng `con_hom_nay` chứ KHÔNG phải `so_du` (28/08/2026): phải khớp từng token với `cong_luot`,
    vì hai hàm này ghi hai sổ khác nhau (`contribution_reward_spend` vs con số hiện ở event `done`) mà
    lệch nhau thì không exception nào bắt được.
    """
    if hm["khong_gioi_han"]:
        return 0
    return min(hm["thuong"]["con_hom_nay"], vao + ra)


_GHI_KHO_TRU_SQL = """
INSERT INTO contribution_reward_spend (user_id, answer_id, so_token) VALUES ($1, $2, $3)
"""


async def ghi_kho_tru(conn, user_id: str, answer_id, so_token: int) -> None:
    """Ghi 1 dòng tiêu kho — gọi từ `routes/chat.py::_ghi_log`, TRONG CÙNG transaction với dòng
    `chat_answers` tương ứng (2 sổ cái không được phép lệch nhau nếu tiến trình chết giữa chừng).

    `so_token <= 0` ⇒ no-op im lặng: `contribution_reward_spend.so_token` có CHECK > 0, và lượt
    không tiêu gì từ kho thì vốn dĩ không có gì để ghi.
    """
    if so_token <= 0:
        return
    await conn.execute(_GHI_KHO_TRU_SQL, user_id, answer_id, so_token)


# 🚨 `so_luong` là SỐ LƯỢT QUYẾT, không phải số tài liệu (đổi nghĩa ở Đợt 11): sổ thưởng đã bỏ
# UNIQUE(document_id), một tài liệu có thể được quyết nhiều lần và mỗi lần là một dòng phần chênh.
# Câu SQL không phải sửa; chỉ câu chữ ở FE ("bạn vừa nhận thưởng cho N tài liệu") là sai nếu ngày nào
# đó Đợt 12/16 mở đường duyệt lại.
_THUONG_GAN_DAY_SQL = """
SELECT coalesce(sum(granted_tokens), 0)::bigint AS tong, count(*)::bigint AS so_luong
FROM contribution_reward_grants
WHERE user_id = $1 AND granted_at >= now() - interval '12 hours'
"""


async def thuong_gan_day(conn, user_id: str) -> Optional[dict]:
    """Tổng token vừa được CẤP trong 12h gần nhất — để frontend hiện thông báo mừng lúc tải trang
    (`GET /chat/budget/me`, KHÔNG ở event `done` — thông báo chỉ cần xuất hiện khi vào trang).

    → {"tong": int, "so_luong": int} · None nếu không có gì mới để báo (đừng khoe một khối rỗng).

    Cố ý KHÔNG lưu trạng thái "đã xem": cứ còn trong cửa sổ 12h kể từ `granted_at` là hiện lại, kể cả
    tải trang nhiều lần trong ngày — đơn giản hơn hẳn so với theo dõi đã-xem, và đã được chốt vậy.
    """
    r = await conn.fetchrow(_THUONG_GAN_DAY_SQL, user_id)
    if r["tong"] <= 0:
        return None
    return {"tong": int(r["tong"]), "so_luong": int(r["so_luong"])}


def rut_gon(hm: dict) -> dict:
    """Bản DÀNH CHO NGƯỜI DÙNG THƯỜNG — đúng những gì thanh bên cần để vẽ 2 con số (free-kỳ, kho).

    🚨 CỐ Ý không trả token thô của `chung`. `GET /chat/budget` là `require_admin` vì chi tiêu toàn hệ
    là số liệu vận hành; đẩy nguyên con số đó xuống mọi phiên sinh viên qua cửa sau là vô hiệu hoá
    phân quyền ấy mà không ai nhận ra.

    `ky`/`thuong` LÀ của CHÍNH người này (không phải số liệu vận hành toàn hệ), nên lộ nguyên token
    không vi phạm ranh giới phân quyền kia — khác hẳn `chung`.

    `thuong` đi qua NGUYÊN KHỐI (cả 4 số: `so_du`/`da_rut_hom_nay`/`con_hom_nay`/`tran_ngay`) — sidebar
    cần `so_du` để hiện số dư thật và `da_rut_hom_nay`/`tran_ngay` để vẽ thanh suất ngày. Đừng lọc bớt
    ở đây: cả 4 đều là số của chính người này. `so_du` có thể ÂM (nợ thu hồi, Đợt 18.2) — thanh bên chỉ
    hiện dòng kho khi số dư > 0.
    """
    if hm["khong_gioi_han"]:
        return {"khong_gioi_han": True, "ky": None, "thuong": None}
    return {
        "khong_gioi_han": False,
        "ky": {"con_lai": hm["ky"]["con_lai"], "tran": hm["ky"]["tran"]},
        "thuong": hm["thuong"],
    }


def han_muc_nguoi(user: dict) -> int:
    """Trần free-KỲ của MỘT người (gộp vào+ra) — hằng số cho mọi người, KHÔNG đổi theo điểm-đóng-góp.

    Hệ điểm-đóng-góp CỐ Ý không cắm vào đây — xem docstring đầu file. Trần free-KỲ vẫn là hằng số
    thuần tuý; phần thưởng sống ở `kho_con_lai()`/`tinh_kho_tru()` bên trên.
    """
    return NGAN_SACH_NGUOI_KY


def _so(n: int) -> str:
    """50000 → '50.000'. Dấu chấm phân nhóm nghìn theo lối Việt; KHÔNG dùng `.replace(',', '.')` trên cả
    câu — câu văn có dấu phẩy thật và sẽ bị nuốt mất."""
    return f"{n:,}".replace(",", ".")


def ly_do_nguoi_doc(qua_han: str, hm: Optional[dict] = None) -> str:
    """Câu giải thích cho người dùng. Nói rõ CÁI GÌ còn chạy được, không chỉ nói cái gì hỏng.

    🚨 Nhánh "hết suất rút kho hôm nay" phải đứng TRƯỚC cả `qua_han` (28/08/2026). Người còn nguyên
    500.000 trong kho mà bị chặn vì đã rút hết suất ngày sẽ đọc phải câu "đã dùng hết ... KHO THƯỞNG của
    mình" — một lời nói dối, và là lời nói dối khiến họ tưởng phần thưởng đã bốc hơi. Đây cũng là nhánh
    DUY NHẤT trong cả module có tin tốt để báo: đợi tới nửa đêm là dùng tiếp được.

    Nhận `hm` thay vì thêm một giá trị `qua_han` mới: `qua_han` đi thẳng xuống frontend (union type) và
    vào cột `chat_answers.error`, mở rộng nó tốn hơn hẳn việc thêm một tham số cho đúng MỘT nơi gọi.

    🚨 Nhánh "nguoi" (21/08/2026): CHỈ xảy ra khi đã hết CẢ kho lẫn free-kỳ (xem luật ở `_buc_tranh`) —
    không còn nói "đặt lại vào nửa đêm" (sai, giờ đặt lại đầu KỲ SAU, có thể cách hàng tháng).
    """
    thuong = (hm or {}).get("thuong") or {}
    if thuong.get("so_du", 0) > 0 and thuong.get("con_hom_nay", 0) <= 0:
        return (
            f"Bạn đã dùng hết suất rút kho đóng góp hôm nay ({_so(thuong['tran_ngay'])} token/ngày). "
            f"Kho của bạn vẫn còn {_so(thuong['so_du'])} token — suất mới đặt lại vào nửa đêm nay. "
            "Trong lúc chờ, bạn vẫn tra được tài liệu bên dưới."
        )
    if qua_han == "chung":
        return ("Hôm nay hệ thống đã dùng hết hạn mức trả lời tự động. "
                "Bạn vẫn tra được tài liệu bên dưới; mời quay lại vào ngày mai.")
    ke_tiep = ky_ke_tiep(_hom_nay_vn())
    return (
        "Bạn đã dùng hết hạn mức miễn phí và kho thưởng điểm-đóng-góp của mình. "
        f"Bạn vẫn tra được tài liệu bên dưới; hạn mức miễn phí đặt lại đầu kỳ sau "
        f"({ke_tiep.strftime('%d/%m/%Y')}), hoặc đóng góp thêm tài liệu để nhận token ngay."
    )
