import { describe, expect, it } from "vitest";
import { lichSuGui, luotMoi, tomTatNguon, tuLichSu, type Luot } from "./history";
import type { ChatAttachmentSource, ChatHistoryTurn, ChatSource } from "../lib/api";

function _turn(p: Partial<ChatHistoryTurn> = {}): ChatHistoryTurn {
  return {
    answer_id: "a1",
    query: "quy tắc chuỗi là gì",
    answer: "Theo [^1], quy tắc dây chuyền.",
    citations: [1],
    dropped: [],
    source_ids: ["d1"],
    context_ids: ["d1"],
    filters: null,
    relaxed: [],
    mode: "generate",
    used_vector: true,
    budget: null,
    ngat_giua_chung: false,
    model: "gemini-2.5-flash",
    created_at: "2026-08-08T03:00:00+00:00",
    sources: [],
    feedback: null,
    ...p,
  };
}

describe("tuLichSu", () => {
  it("lượt cũ luôn ở trạng thái XONG và mang khoá để chấm 👍/👎", () => {
    const l = tuLichSu(_turn());
    expect(l.xong).toBe(true);
    expect(l.answerId).toBe("a1");
    expect(l.daDocLai).toBe(true);
    expect(l.answer).toBe("Theo [^1], quy tắc dây chuyền.");
  });

  it("answer null (lượt 'list' / lượt hỏng) thành chuỗi rỗng, không phải chữ 'null'", () => {
    expect(tuLichSu(_turn({ answer: null, mode: "list" })).answer).toBe("");
  });

  it("🚨 lượt bị trần chặn KHÔNG được nhìn giống lượt 'list' thật", () => {
    // Backend phân biệt hai ca bằng `mode='list' + used_vector=true + budget`; câu thuần metadata thì
    // `used_vector=false` và không có `budget`. Gộp chúng là nói với sinh viên rằng kho không có gì,
    // trong khi sự thật là hôm nay hết hạn mức.
    const tran = tuLichSu(_turn({ answer: null, mode: "list", used_vector: true, budget: "nguoi" }));
    const that = tuLichSu(_turn({ answer: null, mode: "list", used_vector: false }));
    expect(tran.budget).toBe("nguoi");
    expect(tran.notice).toBeTruthy();
    expect(that.budget).toBeNull();
    expect(that.notice).toBeNull();
  });

  it("giữ filters để câu hỏi TIẾP trong cuộc mở lại còn giải được", () => {
    const f = { course: null, exam_type: "Cuối kỳ", academic_year: "2022-2023",
                semester: null, exam_code: null };
    expect(tuLichSu(_turn({ filters: f })).filters).toEqual(f);
  });

  it("chở nguyên nguồn và phản hồi đã chấm", () => {
    const s = { id: "d1", cite_index: 1, chunks: [] } as unknown as ChatSource;
    const l = tuLichSu(_turn({
      sources: [s],
      feedback: { sentiment: "down", reasons: ["Sai kiến thức"], comment: null },
    }));
    expect(l.sources).toEqual([s]);
    expect(l.feedback?.sentiment).toBe("down");
  });

  it("ngắt giữa chừng được dựng lại đúng trạng thái", () => {
    expect(tuLichSu(_turn({ ngat_giua_chung: true })).daNgat).toBe(true);
  });

  it("🚨 `relaxed` phải đi CÙNG `filters`, không được rơi ở đường đọc lại", () => {
    // Chip bộ lọc dựng "tiêu chí đã tự bỏ" từ đúng mảng này. Rơi nó thì mở lại một cuộc cũ sẽ hiện
    // "Học kỳ I" như thể nó đang có hiệu lực, trong khi thang nới lỏng đã bỏ từ lúc hỏi — tức giao
    // diện nói dối đúng cái kiểu mà đợt 10/08/2026 đi chữa.
    const f = { course: null, exam_type: "Giữa kỳ", academic_year: "2023-2024",
                semester: "Học kỳ I", exam_code: null };
    const l = tuLichSu(_turn({ filters: f, relaxed: ["semester"] }));
    expect(l.relaxed).toEqual(["semester"]);
    expect(l.filters).toEqual(f);
  });

  it("lượt ghi trước khi API chở `relaxed` sang thì thành mảng rỗng, không phải undefined", () => {
    // Chip lặp trên mảng này; `undefined` là màn hình trắng, mà lỗi đó chỉ nổ ở lượt đọc lại cũ.
    const t = _turn();
    delete (t as { relaxed?: string[] }).relaxed;
    expect(tuLichSu(t).relaxed).toEqual([]);
  });

  it("phamVi CỐ Ý không có ở lượt đọc lại — số cũ là một lời nói dối mới", () => {
    // Con số là trạng thái của kho LÚC HỎI, không lưu DB. Thà không hiện còn hơn hiện số đã cũ.
    expect(tuLichSu(_turn()).phamVi).toBeNull();
    expect(tuLichSu(_turn()).boQua).toEqual([]);
  });

  it("chở `attachment_sources` sang `attachments` (Plan B)", () => {
    const f: ChatAttachmentSource = {
      cite_index: 5, attachment_id: "f1", file_name: "giao-trinh.pdf", deleted: true,
      chunks: [{ chunk_index: 0, page_from: 3, page_to: 3, heading_path: "Chương 1", content: "x" }],
    };
    const l = tuLichSu(_turn({ attachment_sources: [f] }));
    expect(l.attachments).toEqual([f]);
    // Lịch sử không lưu câu báo file, giống phamVi.
    expect(l.attachmentNotice).toBeNull();
  });

  it("lượt trước Plan B không có `attachment_sources` ⇒ mảng rỗng, không phải undefined", () => {
    expect(tuLichSu(_turn()).attachments).toEqual([]);
  });
});

describe("tomTatNguon", () => {
  // `cite_index` là trường DUY NHẤT hàm này đọc trong mỗi nguồn.
  const nguon = (cite: number | null) => ({ id: `d${cite ?? "x"}`, cite_index: cite } as unknown as ChatSource);
  const luot = (p: Partial<Luot>): Luot => ({ ...luotMoi("hỏi"), ...p });

  it("không có nguồn nào ⇒ không có nhãn nào", () => {
    expect(tomTatNguon(luot({ mode: "generate" }))).toBeNull();
  });

  it("cổng chặn SẠCH ở lượt generate ⇒ im lặng hoàn toàn, không nhãn không thẻ", () => {
    // Ca "Xin chào" đo ngày 08/08/2026: 10 nguồn về, 0 nguồn qua cổng liên quan. Người dùng không
    // hỏi gì về tài liệu, nên báo cáo kết quả tìm kiếm cho họ là lạc đề — kể cả báo cáo gọn.
    expect(tomTatNguon(luot({ mode: "generate", sources: Array(10).fill(nguon(null)) }))).toBeNull();
  });

  it("🚨 lượt 'list' 0 trích dẫn thì TUYỆT ĐỐI không ẩn — nguồn chính là sản phẩm", () => {
    // Câu thuần metadata trả bằng SQL: không có câu trả lời nào khác để đọc. Ẩn là giấu sạch.
    expect(tomTatNguon(luot({ mode: "list", sources: [nguon(null), nguon(null)] })))
      .toBe("2 tài liệu (0 được trích dẫn)");
  });

  it("lượt bị trần chặn cũng không ẩn — nó đã hạ cấp xuống 'list'", () => {
    expect(tomTatNguon(luot({ mode: "list", budget: "nguoi", sources: [nguon(null)] })))
      .toBe("1 tài liệu (0 được trích dẫn)");
  });

  it("cổng chặn MỘT PHẦN vẫn hiện đủ thẻ — đó là ca hàm này KHÔNG được đụng vào", () => {
    const s = [nguon(1), nguon(2), nguon(3), ...Array(7).fill(nguon(null))];
    expect(tomTatNguon(luot({ mode: "generate", sources: s }))).toBe("10 tài liệu (3 được trích dẫn)");
  });

  it("mọi nguồn đều được trích dẫn ⇒ nhãn gọn, không có ngoặc thừa", () => {
    expect(tomTatNguon(luot({ mode: "generate", sources: [nguon(1), nguon(2)] }))).toBe("2 tài liệu");
  });

  it("lượt đang chạy chưa biết mode ⇒ vẫn HIỆN (chưa đủ căn cứ để ẩn)", () => {
    // `mode` tới ở event `filters`, TRƯỚC event `sources` — nên ca này gần như không xảy ra. Nhưng
    // mặc định phải là HIỆN: ẩn nhầm là giấu mất nguồn, hiện nhầm chỉ là thừa chỗ một nhịp.
    expect(tomTatNguon(luot({ mode: null, sources: [nguon(null)] }))).toBe("1 tài liệu (0 được trích dẫn)");
  });

  // File chỉ có mặt ở lượt khi đoạn của nó đã vào lời nhắc — đó là trường duy nhất hàm này đếm.
  const file = (id: string) => ({ attachment_id: id } as unknown as ChatAttachmentSource);

  it("lượt chỉ hỏi về file gửi kèm vẫn có dải — không có nó thì không mở được khung từ lượt này", () => {
    // Cổng liên quan chặn sạch đề kho (câu hỏi về nội dung file thường lạc khỏi kho), nhưng model đã đọc file.
    expect(tomTatNguon(luot({ mode: "generate", sources: [nguon(null)], attachments: [file("f1")] })))
      .toBe("1 file bạn gửi");
  });

  it("có cả đề kho lẫn file ⇒ nối hai phần", () => {
    expect(tomTatNguon(luot({ mode: "generate", sources: [nguon(1), nguon(2)], attachments: [file("f1"), file("f2")] })))
      .toBe("2 tài liệu · 2 file bạn gửi");
  });

  it("lượt 'list' không có file thì nhãn y như cũ", () => {
    expect(tomTatNguon(luot({ mode: "list", sources: [nguon(null)] }))).toBe("1 tài liệu (0 được trích dẫn)");
  });
});

describe("lichSuGui", () => {
  it("lượt không có câu trả lời chỉ góp phần user", () => {
    // Nhét một lượt `model` rỗng vào là dạy model rằng im lặng là một câu trả lời hợp lệ.
    const ls = [
      { ...luotMoi("câu 1"), answer: "trả lời 1" },
      { ...luotMoi("câu 2"), answer: "" },
      { ...luotMoi("câu 3"), answer: "trả lời 3" },
    ];
    expect(lichSuGui(ls)).toEqual([
      { role: "user", content: "câu 1" },
      { role: "model", content: "trả lời 1" },
      { role: "user", content: "câu 2" },
      { role: "user", content: "câu 3" },
      { role: "model", content: "trả lời 3" },
    ]);
  });

  it("giữ NGUYÊN marker [^n] — backend tự bóc (answering._cat_lich_su)", () => {
    const ls = [{ ...luotMoi("hỏi"), answer: "Theo [^1] thì vậy." }];
    expect(lichSuGui(ls)[1].content).toContain("[^1]");
  });
});
