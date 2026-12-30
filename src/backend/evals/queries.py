"""
Bộ câu hỏi đo chất lượng truy hồi. Đáp án đã được người rà lại (30/07/2026) — `baseline.json`
sinh ra từ bộ này là mốc so hợp lệ.

`expect` = tập document_id được coi là ĐÚNG. Không phải "thứ hạng lý tưởng", chỉ là "tài liệu nào
trả lời được câu này". Khoá theo document_id chứ không phải chunk_id vì `chunk_documents` xoá và
tạo lại chunk mỗi lần chạy (180 → 455 hôm 30/07/2026), còn document_id thì đứng yên.

Cách soạn:
  * `metadata` — câu thuần lọc. `expect` là MỌI đề khớp bộ lọc, lấy thẳng từ DB. Không tốn API.
  * `content`  — câu hỏi nội dung, lấy từ chữ CÓ THẬT trong chunk, chọn cụm đặc trưng đủ để chỉ
                 một đề trả lời được.
  * `hybrid`   — vừa lọc vừa nội dung, phải trúng cả hai kênh.
  * `negative` — môn có trong danh mục nhưng kho KHÔNG có tài liệu. `expect` rỗng nghĩa là
                 "phải trả về rỗng"; trả bừa một đống là SAI, kể cả khi trông có vẻ liên quan.
  * `kodau`    — BẢN SAO KHÔNG DẤU của một ca `content` có sẵn, `expect` y hệt.
  * `hiem`     — thuật ngữ hiếm / danh từ riêng chỉ có ở 1–2 đề.

Hai kind cuối thêm ngày 30/07/2026 để **quyết định có làm GĐ1c (full-text) hay không**. Lý do:
lần đo đầu ra `mrr:content = 1.000`, tức kênh vector không trượt ca nội dung nào — nếu cứ thế xây
full-text thì xong cũng không có cách nào chứng minh nó có ích. Hai kind này nhắm vào đúng hai chỗ
full-text được cho là hơn vector:

  * `kodau` — `embed_query()` đưa **thẳng chuỗi thô** cho Gemini, không có bước bỏ dấu nào (khác
    parser metadata, vốn đã chuẩn hoá sẵn). Sinh viên gõ không dấu là chuyện thường. `unaccent`
    xử lý trọn vẹn việc này, vector thì về nguyên tắc không.
  * `hiem` — embedding hay **nhoè tên riêng vào vùng chủ đề** (hỏi "công thức Green" mà trả về đủ
    thứ tích phân bội). Khớp token chính xác thì không bị vậy.

⚠ Để RIÊNG kind, cố ý không gộp vào `content`: gộp thì `mrr:content` đổi và mất luôn mốc đối chứng
  0.960/1.000 của baseline cũ. Tách ra thì con số đó đứng yên, còn `mrr:kodau` / `mrr:hiem` đọc
  thẳng ra được câu trả lời "GĐ1c có việc để làm hay không".

⚠ Sửa `query` của một ca thì phải chạy lại `python -m evals.embed` (tốn tiền) — vector đóng băng
  khoá theo nội dung câu hỏi. Sửa `expect` thì không cần.
"""

# fmt: off
QUERIES: list[dict] = [

    # ══ metadata: môn hiếm, mỗi môn đúng 1 đề ⇒ đáp án không mơ hồ ══════════════════════════════
    {"id": "m-matma", "kind": "metadata",
     "query": "đề cuối kỳ Mật mã và an toàn dữ liệu",
     "expect": ["25ca65bc-dae6-42d8-bb44-71b9a60dffcf"]},

    {"id": "m-gtso", "kind": "metadata",
     "query": "đề thi Giải tích số",
     "expect": ["0bd59c55-acf8-4c09-9a55-e5df05c41215"]},

    {"id": "m-ptvp", "kind": "metadata",
     "query": "đề cuối kỳ Phương trình vi phân 2023-2024",
     "expect": ["8452687e-9951-4d68-aa54-3e1a450c9b42"]},

    {"id": "m-tkud", "kind": "metadata",
     "query": "đề cuối kỳ Thống kê ứng dụng",
     "expect": ["3528f3b5-1a39-475c-b926-c943650b28a3"]},

    {"id": "m-ctdl", "kind": "metadata",
     "query": "đề giữa kỳ Cấu trúc dữ liệu và thuật toán",
     "expect": ["7ff97c45-f458-435d-ad84-a160314e412f"]},

    # ⚠ Hai đề, KHÁC tên môn nhưng CÙNG khoá gộp ("… (KHDL)" gộp về cùng `sync_group`). Bản nháp
    #   chỉ ghi một, làm ca này ra hạng 2 và kéo `mrr:metadata` xuống 0.894 — hệ thống không sai,
    #   `expect` sai. Sửa 30/07/2026 sau khi soi lại DB.
    {"id": "m-pthq", "kind": "metadata",
     "query": "đề cuối kỳ Phân tích hồi quy và ứng dụng",
     "expect": ["6db1af7a-4bdf-4ef4-b608-06a2d47edbaf",
                "bd09eba9-b927-423e-adc7-15244bc6d2ab"]},

    {"id": "m-gth", "kind": "metadata",
     "query": "đề cuối kỳ Giải tích hàm ứng dụng",
     "expect": ["27b97c27-5393-4756-8fbd-10ea1c34e0e5"]},

    {"id": "m-dktoiuu", "kind": "metadata",
     "query": "đề cuối kỳ Điều khiển tối ưu",
     "expect": ["44ac6bd7-fc90-481c-88fe-5ec8b3dd9602"]},

    # ── Hai ca hồi quy của GĐ1a/1b (RAG.md §10.15). Lúc đo 07/2026 cả 6 đề Giữa kỳ GT1 đều CHƯA
    #    chunk nên kênh vector không thể trả đúng; giờ đã chunk hết — đây là phép thử xem việc đó
    #    có thật sự sửa được ca hỏng không.
    {"id": "m-gt1-giuaky", "kind": "metadata",
     "query": "đề thi giữa kỳ Giải tích 1",
     "expect": ["4b7846d0-c4cd-44c1-9655-234b7c835123",
                "5ff3c15b-ffb4-4c19-8a05-8c79ea2b359c",
                "9f7c92b2-1ed7-431d-93ca-ebe78aff4920",
                "bbfe3ba4-fe0c-41b7-a754-6ab6dd4f444e",
                "dc5c948e-532f-4896-ab1a-5d2483608185",
                "feae8e02-354a-494b-9cb1-fe8b279dad47"]},

    # ⚠ Câu trần, KHÔNG có bộ lọc loại đề/năm ⇒ **cả 4 đề** của khoá gộp đều là đáp án đúng. Bản
    #   nháp chỉ ghi một nên ca này ra hạng 3. Xếp theo năm giảm dần là hành vi ĐÚNG của kênh
    #   metadata (chat.py: ORDER BY _year_sort DESC) — đề mới nhất lên đầu.
    {"id": "m-ptvp-tran", "kind": "metadata",
     "query": "phương trình vi phân",
     "expect": ["8452687e-9951-4d68-aa54-3e1a450c9b42",
                "2090b974-7cf7-4e08-a11f-322fe589a207",
                "bc5f620c-e603-416b-86c2-b602e0db4be2",
                "e183e9cc-e749-4fed-941f-ebb1661dde2b"]},

    {"id": "m-nmptdl-2022", "kind": "metadata",
     "query": "đề giữa kỳ Nhập môn phân tích dữ liệu 2022-2023",
     "expect": ["388d7e6f-512b-4051-b578-e2afb6ada473"]},

    # ══ content: cụm chữ đặc trưng, chép từ chunk có thật ═══════════════════════════════════════
    {"id": "c-banach", "kind": "content",
     "query": "phát biểu và chứng minh nguyên lý ánh xạ co của Banach",
     "expect": ["27b97c27-5393-4756-8fbd-10ea1c34e0e5"]},

    {"id": "c-rsa", "kind": "content",
     "query": "hệ mã khóa công khai RSA gồm những bước tạo khóa nào",
     "expect": ["25ca65bc-dae6-42d8-bb44-71b9a60dffcf"]},

    {"id": "c-hambam", "kind": "content",
     "query": "hàm băm kháng va chạm thì có kháng tiền ảnh không",
     "expect": ["25ca65bc-dae6-42d8-bb44-71b9a60dffcf"]},

    {"id": "c-simpson", "kind": "content",
     "query": "dùng công thức Simpson tính xấp xỉ tích phân",
     "expect": ["0bd59c55-acf8-4c09-9a55-e5df05c41215"]},

    {"id": "c-dophuctap", "kind": "content",
     "query": "xác định độ phức tạp của thuật toán có vòng lặp while lồng nhau",
     "expect": ["7ff97c45-f458-435d-ad84-a160314e412f"]},

    {"id": "c-tauvutru", "kind": "content",
     "query": "con tàu vũ trụ đổ bộ xuống mặt đất từ độ cao 1000m",
     "expect": ["44ac6bd7-fc90-481c-88fe-5ec8b3dd9602"]},

    {"id": "c-ongnhua", "kind": "content",
     "query": "đo nhiệt độ biến dạng của hai loại ống nhựa khác nhau",
     "expect": ["3528f3b5-1a39-475c-b926-c943650b28a3"]},

    {"id": "c-ptvp-bac2", "kind": "content",
     "query": "giải phương trình vi phân y'' - 3y' + 2y = 3e^x",
     "expect": ["8452687e-9951-4d68-aa54-3e1a450c9b42"]},

    {"id": "c-vandongvien", "kind": "content",
     "query": "bộ dữ liệu về giới tính và các chỉ số sức khỏe của vận động viên",
     "expect": ["6db1af7a-4bdf-4ef4-b608-06a2d47edbaf"]},

    {"id": "c-inmanhinh", "kind": "content",
     "query": "cho biết kết quả in ra màn hình của đoạn lệnh",
     "expect": ["388d7e6f-512b-4051-b578-e2afb6ada473"]},

    {"id": "c-quyhoach", "kind": "content",
     "query": "anh Nam điều hành nhóm xây dựng nhận các phần xây thô",
     "expect": ["069bdd51-9a17-47e8-a6f0-3eb55b4da29b"]},

    {"id": "c-soiday", "kind": "content",
     "query": "sợi dây căng giữa hai cột điện cách nhau 90m",
     "expect": ["44ac6bd7-fc90-481c-88fe-5ec8b3dd9602"]},

    # ── Hai đề vừa cứu khỏi lỗi trang bị xoay 90° (migration 036, 29-30/07/2026). Trước khi xoay:
    #    f5073e20 ra 0 block, 788fa455 ra 7 block rác và MẤT hẳn Bài 1/2/4. Các ca này canh việc
    #    chúng có thật sự vào được RAG hay không.
    {"id": "c-cuctri-2bien", "kind": "content",
     "query": "khảo sát cực trị của hàm hai biến f(x,y) = 4x^4 + y^4/4 - 4x^2 + 4xy - y^2",
     "expect": ["f5073e20-ca1d-40e3-9feb-5d9f4f6b06d7"]},

    {"id": "c-luongcuc", "kind": "content",
     "query": "lưỡng cực điện là hệ hai điện tích trái dấu đặt cách nhau một khoảng",
     "expect": ["788fa455-f9e5-4a1b-902d-d593629d066a"]},

    {"id": "c-tichphanmat-non", "kind": "content",
     "query": "tính tích phân mặt trên phần mặt nón",
     "expect": ["788fa455-f9e5-4a1b-902d-d593629d066a"]},

    # ══ kodau: y hệt ca content ở trên, chỉ bỏ dấu ═════════════════════════════════════════════
    # Chọn đúng những ca mà bản CÓ DẤU đạt hạng 1 với `used_vector=True`, `relaxed=[]` — tức chỉ
    # kênh vector chạy, kênh metadata không dính vào. Nhờ vậy chênh lệch đo được quy hết về
    # embedding, không lẫn công của parser. Câu nào cũng KHÔNG chứa tên môn, nếu không parser sẽ
    # tách được bộ lọc và kênh metadata cứu bàn, che mất chỗ vector hụt.
    {"id": "k-banach", "kind": "kodau",
     "query": "phat bieu va chung minh nguyen ly anh xa co cua Banach",
     "expect": ["27b97c27-5393-4756-8fbd-10ea1c34e0e5"]},

    {"id": "k-hambam", "kind": "kodau",
     "query": "ham bam khang va cham thi co khang tien anh khong",
     "expect": ["25ca65bc-dae6-42d8-bb44-71b9a60dffcf"]},

    {"id": "k-tauvutru", "kind": "kodau",
     "query": "con tau vu tru do bo xuong mat dat tu do cao 1000m",
     "expect": ["44ac6bd7-fc90-481c-88fe-5ec8b3dd9602"]},

    {"id": "k-vandongvien", "kind": "kodau",
     "query": "bo du lieu ve gioi tinh va cac chi so suc khoe cua van dong vien",
     "expect": ["6db1af7a-4bdf-4ef4-b608-06a2d47edbaf"]},

    {"id": "k-quyhoach", "kind": "kodau",
     "query": "anh Nam dieu hanh nhom xay dung nhan cac phan xay tho",
     "expect": ["069bdd51-9a17-47e8-a6f0-3eb55b4da29b"]},

    {"id": "k-tichphanmat-non", "kind": "kodau",
     "query": "tinh tich phan mat tren phan mat non",
     "expect": ["788fa455-f9e5-4a1b-902d-d593629d066a"]},

    # ══ hiem: danh từ riêng / thuật ngữ chỉ có ở 1–2 đề ════════════════════════════════════════
    # Đếm trên corpus 30/07/2026: Green 1 đề · Weierstrass 1 · Jacobi 1 · Euler-Lagrange 2.
    # Green và Weierstrass đều thuộc **Giải tích 3**, nên hai ca này còn ép hệ phân biệt hai đề
    # CÙNG MÔN — thứ mà bộ câu cũ không có ca nào làm được (nên mới kịch trần hit@3 = 1.000).
    {"id": "x-green", "kind": "hiem",
     "query": "phát biểu công thức Green",
     "expect": ["97973e61-a0b8-4a32-baa9-100c63d932df"]},

    # ⚠ Hai ca dưới cố ý gõ ĐÚNG CHÍNH TẢ trong khi chunk đang mang lỗi OCR: chunk ghi "hội tự
    #   đều" (đúng: hội tụ) và "phương pháp lập Jacobi" (đúng: lặp). Vector từng chịu được lỗi
    #   kiểu này (RAG.md §10: "định thúc" vẫn trúng hạng 1). tsvector thì KHÔNG — token khác nhau
    #   là trượt sạch. Nên đây chính là hai ca phân xử tsvector và pg_trgm ở GĐ1c.
    {"id": "x-weierstrass", "kind": "hiem",
     "query": "dấu hiệu Weierstrass cho tính hội tụ đều của tích phân suy rộng",
     "expect": ["b376b58a-45e6-4647-a999-28b23db9132d"]},

    {"id": "x-jacobi", "kind": "hiem",
     "query": "phương pháp lặp Jacobi tìm xấp xỉ nghiệm",
     "expect": ["0bd59c55-acf8-4c09-9a55-e5df05c41215"]},

    {"id": "x-euler-lagrange", "kind": "hiem",
     "query": "phương trình Euler-Lagrange trong bài toán biến phân",
     "expect": ["356cbcad-ef48-48d6-aea5-9a9e0d39aaea",
                "44ac6bd7-fc90-481c-88fe-5ec8b3dd9602"]},

    # ══ hybrid: bộ lọc + nội dung, phải trúng cả hai kênh ═══════════════════════════════════════
    {"id": "h-toiuu-quyhoach", "kind": "hybrid",
     "query": "đề cuối kỳ Tối ưu hóa có bài quy hoạch tuyến tính",
     "expect": ["069bdd51-9a17-47e8-a6f0-3eb55b4da29b",
                "24dc8079-e13c-48eb-b61a-e38277b60897",
                "65f83940-2f35-4f88-a60d-dbbfeeec0ac4"]},

    {"id": "h-gt2-tichphanmat", "kind": "hybrid",
     "query": "đề cuối kỳ Giải tích 2 có bài tích phân mặt",
     "expect": ["788fa455-f9e5-4a1b-902d-d593629d066a"]},

    {"id": "h-nmptdl-cuoiky", "kind": "hybrid",
     "query": "đề cuối kỳ Nhập môn phân tích dữ liệu có câu hỏi về Python",
     "expect": ["05de1c15-4b7a-4824-bea9-276b25e89e43",
                "c48aff81-6eb6-4e5c-99a3-dd98b7981c43",
                "b017fab7-b0de-459a-a01d-ac18d3133eab"]},

    # ══ negative: môn CÓ trong danh mục nhưng kho KHÔNG có tài liệu ═════════════════════════════
    # Đúng hành vi là trả rỗng kèm notice "Kho chưa có tài liệu môn X". Trả một đống đề môn khác
    # còn tệ hơn trả rỗng — người dùng tưởng đó là đáp án.
    {"id": "n-python", "kind": "negative",
     "query": "đề thi Lập trình Python",
     "expect": []},

    {"id": "n-ttnt", "kind": "negative",
     "query": "đề cuối kỳ Nhập môn trí tuệ nhân tạo",
     "expect": []},
]
# fmt: on


def by_id() -> dict[str, dict]:
    return {q["id"]: q for q in QUERIES}


def _tu_kiem() -> None:
    """Bắt lỗi soạn thảo ngay lúc import: id trùng, kind lạ, negative mà lại có expect."""
    ids = [q["id"] for q in QUERIES]
    trung = {i for i in ids if ids.count(i) > 1}
    if trung:
        raise ValueError(f"id trùng trong QUERIES: {sorted(trung)}")
    for q in QUERIES:
        if q["kind"] not in {"metadata", "content", "hybrid", "negative", "kodau", "hiem"}:
            raise ValueError(f"{q['id']}: kind lạ {q['kind']!r}")
        if (q["kind"] == "negative") != (not q["expect"]):
            raise ValueError(f"{q['id']}: negative phải có expect rỗng, và ngược lại")

    # `k-x` phải là bản không dấu của `c-x` với ĐÚNG expect đó. Lệch một cái là phép so
    # có-dấu/không-dấu mất hết ý nghĩa, mà chẳng có gì báo — nên chốt ngay tại đây.
    goc = {q["id"]: q for q in QUERIES if q["kind"] == "content"}
    for q in QUERIES:
        if q["kind"] != "kodau":
            continue
        ten_goc = "c-" + q["id"].removeprefix("k-")
        anh = goc.get(ten_goc)
        if anh is None:
            raise ValueError(f"{q['id']}: không có ca content gốc {ten_goc!r} để đối chứng")
        if set(anh["expect"]) != set(q["expect"]):
            raise ValueError(f"{q['id']}: expect lệch với ca gốc {ten_goc}")


_tu_kiem()
