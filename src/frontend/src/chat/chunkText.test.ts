// Lưới chặn cho `boNguCanh`. Chạy: npm --prefix src/frontend test
//
// Chuỗi trong các ca dưới đây lấy NGUYÊN VĂN từ `document_chunks` (13/08/2026) — hình dạng dòng ngữ
// cảnh do `scripts/chunk_documents.py::_context_prefix` sinh ra, đổi bên đó mà quên bên này thì tệp
// này đỏ.
import { describe, expect, it } from "vitest";
import { boNguCanh } from "./chunkText";

const THAT = `[Giải tích 2 · MAT1042 · Cuối kỳ 2019-2020]

Câu 2. Cho hàm số

$$
f (x) = \\left\\{ \\begin{array}{l l} x ^ {a} \\sin \\frac {1}{x}, & x \\neq 0, \\\\ 0, & x = 0. \\end{array} \\right.
$$

Tìm điều kiện của α để hàm số $f(x)$ có đạo hàm cấp hai trên $\\mathbb{R}$ .`;

describe("boNguCanh", () => {
  it("cắt dòng ngữ cảnh đầy đủ, giữ nguyên phần công thức", () => {
    const ra = boNguCanh(THAT, "Giải tích 2");
    expect(ra.startsWith("Câu 2. Cho hàm số")).toBe(true);
    expect(ra).not.toContain("MAT1042");
    // Phần $$…$$ phải qua được nguyên vẹn — RichText tách nó ở bước sau.
    expect(ra).toContain("\\begin{array}");
    expect(ra).toContain("$\\mathbb{R}$");
  });

  it("cắt được cả dòng ngữ cảnh chỉ có mỗi tên môn", () => {
    // `_context_prefix` bỏ qua mọi phần rỗng ⇒ tài liệu thiếu mã môn / thiếu OCR ra dòng ngắn hơn.
    expect(boNguCanh("[Giải tích 2]\n\nCâu 1. Tính $\\int x\\,dx$.", "Giải tích 2")).toBe(
      "Câu 1. Tính $\\int x\\,dx$.",
    );
  });

  // 🚨 Chốt chặn chính: đề bài thật sự mở đầu bằng `[…]` thì KHÔNG được mất dòng đầu.
  it("không cắt khi dòng ngoặc vuông không nhắc tên môn", () => {
    const de = "[Đề nghị thí sinh không sử dụng tài liệu]\n\nCâu 1. Tính giới hạn.";
    expect(boNguCanh(de, "Giải tích 2")).toBe(de);
  });

  it("trả nguyên văn khi chunk không có dòng ngữ cảnh", () => {
    const de = "Câu 1. Phát biểu công thức Green.";
    expect(boNguCanh(de, "Giải tích 2")).toBe(de);
  });

  it("trả nguyên văn khi chunk CHỈ có dòng ngữ cảnh — không ra hộp trống", () => {
    // Body rỗng ⇒ `content = prefix`, không có `\n\n` phía sau.
    const chi = "[Giải tích 2 · MAT1042 · Cuối kỳ 2019-2020]";
    expect(boNguCanh(chi, "Giải tích 2")).toBe(chi);
    // Cả biến thể có `\n\n` nhưng phần còn lại toàn khoảng trắng.
    expect(boNguCanh(`${chi}\n\n   \n`, "Giải tích 2")).toBe(`${chi}\n\n   \n`);
  });

  it("thiếu tên môn thì cắt theo hình dạng", () => {
    const ra = boNguCanh(THAT, null);
    expect(ra.startsWith("Câu 2. Cho hàm số")).toBe(true);
    expect(boNguCanh(THAT).startsWith("Câu 2. Cho hàm số")).toBe(true);
  });
});
