// Lưới chặn cho ba hàm thuần dựng nên cả trang /chat. Chạy: npm --prefix src/frontend test
//
// 🚨 Khối `cacMarker` dưới đây CỐ Ý chép bộ ca từ `src/backend/tests/unit/test_answering.py`.
// CITE_RE tồn tại ở hai ngôn ngữ và không có cách nào gộp lại (client cần vị trí, backend chỉ trả
// danh sách số) ⇒ cách duy nhất để phát hiện hai bản trôi lệch là hai tệp test soi cùng một bộ ca.
// Sửa regex ở một bên mà quên bên kia thì một trong hai tệp này đỏ.
import { describe, expect, it } from "vitest";
import { splitMath } from "../lib/math";
import { cacMarker, gomDong, tachDong, tachInline } from "./answerBlocks";

describe("cacMarker — cụm gộp", () => {
  // Ba dạng đầu lấy NGUYÊN VĂN từ sổ cái chat_answers (4/23 câu trả lời chứa dạng gộp, đo 06/08/2026).
  it.each([
    ["[^1, ^4]", [1, 4]],
    ["[^2, ^3, ^5, ^6]", [2, 3, 5, 6]],
    ["[^1, ^2, ^4, ^5, ^6]", [1, 2, 4, 5, 6]],
    ["[^1,^2]", [1, 2]],
    ["[^1, 4]", [1, 4]],
  ] as const)("%s → %j trong MỘT cụm", (vanBan, mongDoi) => {
    const ra = cacMarker(`Các đề đã hỏi ${vanBan}.`);
    expect(ra).toHaveLength(1);
    expect(ra[0].so).toEqual([...mongDoi]);
  });

  it("dạng cũ [^3][^1] vẫn ra hai cụm rời — không được hồi quy", () => {
    const ra = cacMarker("Đề đã hỏi [^3][^1].");
    expect(ra.map((m) => m.so)).toEqual([[3], [1]]);
  });

  it("mỗi cụm mang đúng span của mình", () => {
    const goc = "Đề đã hỏi [^1, ^4] và [^2].";
    const ra = cacMarker(goc);
    expect(goc.slice(ra[0].start, ra[0].end)).toBe("[^1, ^4]");
    expect(goc.slice(ra[1].start, ra[1].end)).toBe("[^2]");
  });
});

describe("cacMarker — dương tính giả", () => {
  // Đây là lý do CITE_RE dùng `[^n]` chứ không phải `[n]`: 62% chunk trong kho chứa $…$. Hai ca cuối
  // khoá đúng chỗ regex được NỚI ra ngày 06/08/2026 để đọc cụm gộp.
  it.each([
    "tích phân trên đoạn [0,1] hội tụ",
    "ma trận [1 2; 3 4] khả nghịch",
    "$x^{[2]}$ là ký hiệu lũy thừa",
    "chú thích [^a] không phải số",
    "[^ 1] có khoảng trắng nên không phải marker",
    "tập chỉ số [1,2,3] và vector [1, 2]",
    "[^1 2] cách nhau bằng khoảng trắng thì không phải cụm",
  ])("không khớp gì trong: %s", (goc) => {
    expect(cacMarker(goc)).toEqual([]);
  });
});

describe("tachDong", () => {
  it("nhận hai mục 📚 / 💡 do SYSTEM_PROMPT ép ra", () => {
    expect(tachDong("📚 Trong kho")).toEqual({ kind: "section", icon: "📚", title: "Trong kho" });
    expect(tachDong("💡 Kiến thức chung")).toEqual({
      kind: "section",
      icon: "💡",
      title: "Kiến thức chung",
    });
  });

  it.each([
    ["💡 **Kiến thức chung:**", "💡", "Kiến thức chung"], // gặp trên prod 29/10/2026
    ["**💡 Kiến thức chung**", "💡", "Kiến thức chung"],
    ["📚 Trong kho:", "📚", "Trong kho"],
  ] as const)("bóc dấu in đậm và dấu : cuối khỏi tiêu đề mục %s", (dong, icon, title) => {
    expect(tachDong(dong)).toEqual({ kind: "section", icon, title });
  });

  it("nhận mục 📎 của lượt có file đính kèm (SYSTEM_PROMPT_ATTACHMENTS)", () => {
    expect(tachDong("📎 Từ tài liệu bạn gửi")).toEqual({
      kind: "section",
      icon: "📎",
      title: "Từ tài liệu bạn gửi",
    });
  });

  it.each([
    ["- một", 0, "một"],
    ["*   hai", 0, "hai"],
    ["    *   ba", 1, "ba"], // dạng LỒNG, đo được trong sổ cái
  ] as const)("nhận gạch đầu dòng %s", (dong, depth, body) => {
    expect(tachDong(dong)).toEqual({ kind: "bullet", depth, body });
  });

  it("gạch đầu dòng mà phần chữ hết ngay tại dấu hiệu vẫn là bullet", () => {
    // Xảy ra khi cả nội dung dòng là công thức: "- $x = 1$" → splitMath cắt ra mẩu chữ đúng bằng "- ".
    expect(tachDong("- ")).toEqual({ kind: "bullet", depth: 0, body: "" });
  });

  it("in đậm đầu dòng KHÔNG bị nhận nhầm thành gạch đầu dòng", () => {
    // "**Phát biểu:**" mở đầu bằng * nhưng sau nó là * chứ không phải khoảng trắng.
    expect(tachDong("**Phát biểu quy tắc chuỗi:**")).toEqual({
      kind: "para",
      body: "**Phát biểu quy tắc chuỗi:**",
    });
  });

  it("nhận danh sách đánh số", () => {
    expect(tachDong("1. đầu")).toEqual({ kind: "olist", num: "1", body: "đầu" });
  });

  it("dòng thường ra đoạn văn", () => {
    expect(tachDong("Kho tài liệu hiện chưa có đề nào.")).toEqual({
      kind: "para",
      body: "Kho tài liệu hiện chưa có đề nào.",
    });
  });
});

describe("gomDong", () => {
  const chu = (t: string) => gomDong(splitMath(t));

  it("công thức khối tự đứng riêng, không dính vào dòng chữ quanh nó", () => {
    expect(chu("trước\n$$a = b$$\nsau")).toEqual([
      { kind: "dong", manh: [{ kind: "txt", body: "trước" }] },
      { kind: "khoi", latex: "a = b" },
      { kind: "dong", manh: [{ kind: "txt", body: "sau" }] },
    ]);
  });

  it("công thức GIỮA dòng không cắt dòng làm đôi", () => {
    // Nếu tách khối theo \n trên chuỗi gốc thì câu này vỡ thành hai đoạn văn.
    expect(chu("Giả sử $y = f(u)$ khả vi")).toEqual([
      {
        kind: "dong",
        manh: [
          { kind: "txt", body: "Giả sử " },
          { kind: "math", latex: "y = f(u)" },
          { kind: "txt", body: " khả vi" },
        ],
      },
    ]);
  });

  it("🚨 dòng chỉ có khoảng trắng bị bỏ, không đẻ ra đoạn văn rỗng", () => {
    // Lỗi THẬT, tìm ra khi soi luồng thật 07/08/2026: model chèn dòng chỉ chứa dấu cách giữa các
    // đoạn, mà phép thử `if (mẩu)` coi " " là có nội dung nên mỗi đoạn kéo theo một <p> trắng.
    expect(chu("một\n \n\nhai")).toEqual([
      { kind: "dong", manh: [{ kind: "txt", body: "một" }] },
      { kind: "dong", manh: [{ kind: "txt", body: "hai" }] },
    ]);
  });

  it("nhưng dấu cách GIỮA hai công thức thì phải giữ", () => {
    expect(chu("$a$ $b$")).toEqual([
      {
        kind: "dong",
        manh: [
          { kind: "math", latex: "a" },
          { kind: "txt", body: " " },
          { kind: "math", latex: "b" },
        ],
      },
    ]);
  });

  it("gạch đầu dòng mà nội dung là công thức vẫn ra bullet", () => {
    // Ca có thật trong câu trả lời đo được: "*   $\\frac{dy}{du} = \\cos(u)$".
    const d = chu("*   $x = 1$");
    expect(d).toHaveLength(1);
    const manh = (d[0] as { manh: unknown[] }).manh;
    expect(manh[0]).toEqual({ kind: "txt", body: "*   " });
    expect(tachDong("*   ")).toEqual({ kind: "bullet", depth: 0, body: "" });
  });
});

describe("tachInline", () => {
  it("bóc in đậm", () => {
    expect(tachInline("xin **chào** bạn")).toEqual([
      { kind: "text", body: "xin " },
      { kind: "bold", body: "chào" },
      { kind: "text", body: " bạn" },
    ]);
  });

  it("cụm gộp ra ĐÚNG MỘT chip mang nhiều số", () => {
    expect(tachInline("đã hỏi [^1, ^4].")).toEqual([
      { kind: "text", body: "đã hỏi " },
      { kind: "cite", so: [1, 4] },
      { kind: "text", body: "." },
    ]);
  });

  it("in đậm và chip đứng cạnh nhau", () => {
    expect(tachInline("**Green**[^2]")).toEqual([
      { kind: "bold", body: "Green" },
      { kind: "cite", so: [2] },
    ]);
  });

  it("dấu ** lẻ không khép cặp thì ở nguyên dạng chữ", () => {
    // Ca này xảy ra LIÊN TỤC giữa luồng stream: mẩu delta cắt ngang một cặp **.
    expect(tachInline("đang gõ **dở dang")).toEqual([
      { kind: "text", body: "đang gõ **dở dang" },
    ]);
  });

  it("chuỗi không có gì đặc biệt → đúng một mẩu chữ", () => {
    expect(tachInline("chỉ là chữ")).toEqual([{ kind: "text", body: "chỉ là chữ" }]);
  });
});
