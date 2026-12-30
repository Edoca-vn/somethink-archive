import { describe, expect, it } from "vitest";
import { doanCuonToi, gopNguon, panelSources, sourcesAreInline, timMuc } from "./nguonTaiLieu";
import { luotMoi, type Luot } from "./history";
import type { ChatAttachmentChunk, ChatAttachmentSource, ChatChunk, ChatSource } from "../lib/api";

function _c(chunk_index: number, p: Partial<ChatChunk> = {}): ChatChunk {
  return { bai_label: `Câu ${chunk_index + 1}`, section: null, content: `nội dung ${chunk_index}`, chunk_index, ...p };
}

function _s(id: string, p: Partial<ChatSource> = {}): ChatSource {
  return {
    id,
    doc_type: "exam",
    file_name: `${id}.pdf`,
    description: null,
    image_url: null,
    url: null,
    uploaded_at: "2026-08-17T00:00:00+00:00",
    course: { name: "Giải tích 2", code: "MAT2034" },
    ocr: null,
    match: "both",
    score: 0.8,
    chunks: [],
    ...p,
  };
}

describe("gopNguon", () => {
  it("cùng tài liệu ở hai lượt ⇒ MỘT mục", () => {
    // Đây là cả lý do đợt này tồn tại: `_nguon_cu` mang tài liệu cũ sang lượt sau, nên vẽ theo lượt
    // là vẽ lại cùng một đề bốn lần trong một cuộc bốn lượt.
    const d1 = _s("d1", { cite_index: 3, chunks: [_c(0)] });
    const mucs = gopNguon([[d1], [], [d1]]);
    expect(mucs).toHaveLength(1);
    expect(mucs[0].id).toBe("d1");
    expect(mucs[0].luots).toEqual([0, 2]);
  });

  it("🚨 hai tài liệu cùng `cite_index == null` KHÔNG bị gộp — khoá là id", () => {
    // Gộp theo `cite_index` sẽ trộn mọi nguồn bị cổng liên quan chặn thành một mục, và đó là nhóm
    // đông nhất trên màn hình. Lỗi này không nổ ra ở đâu cả, nó chỉ hiện sai.
    const mucs = gopNguon([[_s("d1", { cite_index: null }), _s("d2", { cite_index: null })]]);
    expect(mucs.map((m) => m.id)).toEqual(["d1", "d2"]);
  });

  it("`citeIndex` lấy bản non-null MỚI NHẤT, và không bị null của lượt sau hạ xuống", () => {
    // Bị cổng chặn ở lượt 0 rồi được dùng ở lượt 1 — ca có thật.
    const len = gopNguon([[_s("d1", { cite_index: null })], [_s("d1", { cite_index: 7 })]]);
    expect(len[0].citeIndex).toBe(7);

    // Chiều ngược lại: đã có số rồi thì một lượt sau không cấp số KHÔNG được xoá số đi — người dùng
    // vẫn đang nhìn thấy `[^7]` trong câu trả lời cũ.
    const nguoc = gopNguon([[_s("d1", { cite_index: 7 })], [_s("d1", { cite_index: null })]]);
    expect(nguoc[0].citeIndex).toBe(7);
  });

  it("đoạn gộp theo `chunk_index`, không lặp dù tài liệu xuất hiện nhiều lượt", () => {
    // Ở lượt ĐANG CHẠY `chunks` là TOÀN BỘ đoạn của tài liệu, giống hệt nhau ở mọi lượt. Không gộp
    // thì mục hiện cùng một câu đề ba lần.
    const chunks = [_c(0), _c(1), _c(2)];
    const mucs = gopNguon([[_s("d1", { chunks })], [_s("d1", { chunks })], [_s("d1", { chunks })]]);
    expect(mucs[0].doan.map((d) => d.chunk_index)).toEqual([0, 1, 2]);
  });

  it("`khopO` ghi ĐÚNG lượt nào khớp vào đoạn nào", () => {
    // Thứ duy nhất thật sự đổi theo lượt. Lượt 0 khớp Câu 1, lượt 1 khớp Câu 3.
    const l0 = _s("d1", { chunks: [_c(0, { khop: true }), _c(1), _c(2)] });
    const l1 = _s("d1", { chunks: [_c(0), _c(1), _c(2, { khop: true })] });
    const [m] = gopNguon([[l0], [l1]]);
    expect(m.doan.find((d) => d.chunk_index === 0)!.khopO).toEqual([0]);
    expect(m.doan.find((d) => d.chunk_index === 1)!.khopO).toEqual([]);
    expect(m.doan.find((d) => d.chunk_index === 2)!.khopO).toEqual([1]);
  });

  it("lượt ĐỌC LẠI có `chunks` là tập con thì THÊM đoạn, không xoá đoạn đã biết", () => {
    // Snapshot migration 044 cố ý chỉ giữ thứ model thật sự đọc ⇒ lượt cũ mang ít đoạn hơn lượt đang
    // chạy. Gộp là phép hợp; lấy giao là bốc mất bằng chứng của chính lượt đang xem.
    const cu = _s("d1", { chunks: [_c(1)] });
    const moi = _s("d1", { chunks: [_c(0), _c(1), _c(2)] });
    expect(gopNguon([[cu], [moi]])[0].doan.map((d) => d.chunk_index)).toEqual([0, 1, 2]);
    expect(gopNguon([[moi], [cu]])[0].doan.map((d) => d.chunk_index)).toEqual([0, 1, 2]);
  });

  it("đoạn luôn theo thứ tự đọc dù backend trả lộn xộn", () => {
    const mucs = gopNguon([[_s("d1", { chunks: [_c(2), _c(0), _c(1)] })]]);
    expect(mucs[0].doan.map((d) => d.chunk_index)).toEqual([0, 1, 2]);
  });

  it("mục có số xếp trước theo thứ tự số; mục không có số xuống cuối, giữ thứ tự gặp", () => {
    const mucs = gopNguon([
      [_s("dx", { cite_index: null }), _s("d9", { cite_index: 9 }), _s("dy", { cite_index: null })],
      [_s("d2", { cite_index: 2 })],
    ]);
    expect(mucs.map((m) => m.id)).toEqual(["d2", "d9", "dx", "dy"]);
  });

  it("`nguon` giữ bản MỚI NHẤT — admin sửa nhãn giữa chừng thì bản sau mới đúng", () => {
    const cu = _s("d1", { file_name: "ten-cu.pdf" });
    const moi = _s("d1", { file_name: "ten-da-sua.pdf" });
    expect(gopNguon([[cu], [moi]])[0].nguon.file_name).toBe("ten-da-sua.pdf");
  });

  it("ca đối xứng: tài liệu chỉ ở MỘT lượt thì `luots` có đúng một phần tử", () => {
    // Cặp với ca đầu tiên. Tầng vẽ chỉ hiện nhãn lượt khi `luots.length > 1`, nên nếu hàm này lỡ
    // nhét lượt trùng vào thì mọi mục đều mọc nhãn — đúng thứ lời "clean" đi loại bỏ.
    const [m] = gopNguon([[_s("d1", { chunks: [_c(0)] })], [_s("d2")]]);
    expect(m.luots).toEqual([0]);
  });

  it("hội thoại chưa có nguồn nào ⇒ mảng rỗng, không nổ", () => {
    expect(gopNguon([])).toEqual([]);
    expect(gopNguon([[], []])).toEqual([]);
  });
});

describe("doanCuonToi", () => {
  const dung = () => {
    const l0 = _s("d1", { cite_index: 7, chunks: [_c(0, { khop: true }), _c(1), _c(2)] });
    const l2 = _s("d1", { cite_index: 7, chunks: [_c(0), _c(1), _c(2, { khop: true })] });
    return gopNguon([[l0], [], [l2]])[0];
  };

  it("bấm ở lượt nào thì cuộn tới đoạn đã khớp Ở CHÍNH lượt đó", () => {
    expect(doanCuonToi(dung(), 0)).toBe(0);
    expect(doanCuonToi(dung(), 2)).toBe(2);
  });

  it("lượt không có đoạn khớp ⇒ lùi về lượt GẦN NHẤT TRƯỚC đó", () => {
    // Ca tầng danh tính: `[^7]` được nhắc lại ở lượt 1 mà tài liệu không nằm trong kết quả lượt đó.
    expect(doanCuonToi(dung(), 1)).toBe(0);
  });

  it("🚨 KHÔNG lấy đoạn khớp của lượt SAU — bằng chứng đó chưa tồn tại lúc ấy", () => {
    const m = gopNguon([[_s("d1", { chunks: [_c(0), _c(1)] })], [_s("d1", { chunks: [_c(0), _c(1, { khop: true })] })]])[0];
    expect(doanCuonToi(m, 0)).toBe(0); // đoạn đầu, không phải đoạn 1 của lượt sau
  });

  it("nguồn chỉ khớp metadata (không đoạn nào mang cờ) ⇒ đoạn đầu", () => {
    const m = gopNguon([[_s("d1", { chunks: [_c(3), _c(5)] })]])[0];
    expect(doanCuonToi(m, 0)).toBe(3);
  });

  it("tài liệu chưa được chunk ⇒ null, không nổ", () => {
    expect(doanCuonToi(gopNguon([[_s("d1")]])[0], 0)).toBeNull();
  });
});

describe("timMuc", () => {
  it("dò bằng số `[^n]`, không bằng vị trí", () => {
    // Số bền theo hội thoại từ migration 046: lượt 3 có thể mang 2, 7, 9 — không liền mạch, không
    // bắt đầu từ 1. Đếm vị trí là trỏ vào sai tài liệu, và sai trong im lặng.
    const mucs = gopNguon([[_s("d2", { cite_index: 2 }), _s("d7", { cite_index: 7 }), _s("d9", { cite_index: 9 })]]);
    expect(timMuc(mucs, 7)?.id).toBe("d7");
    expect(timMuc(mucs, 1)).toBeUndefined();
  });

  it("ra được cả file đính kèm", () => {
    const mucs = gopNguon([[_s("d1", { cite_index: 1 })]], [[_f("f1", { cite_index: 2 })]]);
    expect(timMuc(mucs, 2)).toMatchObject({ kind: "file", id: "f1" });
  });
});

// ── File đính kèm (Plan B) ──────────────────────────────────────────────────

function _fc(chunk_index: number, p: Partial<ChatAttachmentChunk> = {}): ChatAttachmentChunk {
  return {
    chunk_index, page_from: chunk_index + 1, page_to: chunk_index + 1, heading_path: null,
    content: `[giao-trinh.pdf · tr. ${chunk_index + 1}]\n\nđoạn ${chunk_index}`, ...p,
  };
}

function _f(id: string, p: Partial<ChatAttachmentSource> = {}): ChatAttachmentSource {
  return { cite_index: 5, attachment_id: id, file_name: `${id}.pdf`, deleted: false, chunks: [], ...p };
}

describe("gopNguon — file đính kèm", () => {
  it("file và đề kho xếp CHUNG một dãy theo số", () => {
    // Backend cấp số file ở sổ riêng, không bao giờ trùng số kho: dãy chung là đúng thứ người đọc thấy.
    const mucs = gopNguon(
      [[_s("d1", { cite_index: 1 }), _s("d4", { cite_index: 4 }), _s("dx", { cite_index: null })]],
      [[_f("f1", { cite_index: 2 })]],
    );
    expect(mucs.map((m) => [m.kind, m.id])).toEqual([["kho", "d1"], ["file", "f1"], ["kho", "d4"], ["kho", "dx"]]);
  });

  it("đoạn của cùng file gộp qua hai lượt, theo thứ tự đọc, `khopO` đúng từng lượt", () => {
    const [m] = gopNguon([[], [], []], [[_f("f1", { chunks: [_fc(4), _fc(1)] })], [], [_f("f1", { chunks: [_fc(1), _fc(0)] })]]);
    expect(m.doan.map((d) => d.chunk_index)).toEqual([0, 1, 4]);
    // Mọi đoạn có mặt ở một lượt đều là đoạn model đã đọc ở lượt đó.
    expect(m.doan.map((d) => d.khopO)).toEqual([[2], [0, 2], [0]]);
    expect(m.luots).toEqual([0, 2]);
  });

  it("số trang vào chỗ nhãn bài, đường mục vào chỗ section", () => {
    const [m] = gopNguon([], [[_f("f1", { chunks: [_fc(0, { page_from: 3, page_to: 4, heading_path: "Chương 1 > 1.2" })] })]]);
    expect(m.doan[0]).toMatchObject({ bai_label: "tr. 3–4", section: "Chương 1 > 1.2" });
  });

  it("cờ `deleted` lấy theo bản MỚI NHẤT", () => {
    const [m] = gopNguon([], [[_f("f1", { deleted: false })], [_f("f1", { deleted: true })]]);
    expect(m.kind === "file" && m.nguon.deleted).toBe(true);
  });

  it("doanCuonToi trên mục file: đoạn đầu của lượt gần nhất không sau lượt đang bấm", () => {
    const [m] = gopNguon([], [[_f("f1", { chunks: [_fc(2), _fc(3)] })], [], [_f("f1", { chunks: [_fc(7)] })]]);
    expect(doanCuonToi(m, 0)).toBe(2);
    // Lượt 1 chỉ nhắc file qua thẻ danh tính (không chở đoạn nào) ⇒ lùi về lượt 0.
    expect(doanCuonToi(m, 1)).toBe(2);
    expect(doanCuonToi(m, 2)).toBe(7);
  });
});

// ── Lượt nào vào khung ──────────────────────────────────────────────────────

describe("sourcesAreInline / panelSources", () => {
  const luot = (p: Partial<Luot>): Luot => ({ ...luotMoi("q"), ...p });

  it("lượt 'list' và lượt bị trần chặn vẽ nguồn tại chỗ, lượt 'generate' thì không", () => {
    expect(sourcesAreInline(luot({ mode: "list" }))).toBe(true);
    expect(sourcesAreInline(luot({ mode: "list", budget: "nguoi" }))).toBe(true);
    expect(sourcesAreInline(luot({ mode: "generate" }))).toBe(false);
    // Lượt vừa gửi, event `filters` chưa tới: chưa đủ căn cứ để coi là inline.
    expect(sourcesAreInline(luot({ mode: null }))).toBe(false);
  });

  it("lượt 'generate' đưa ĐÚNG mảng `sources` của nó, không sao chép", () => {
    const l = luot({ mode: "generate", sources: [_s("d1", { cite_index: 1 })] });
    expect(panelSources(l)).toBe(l.sources);
  });

  it("🚨 mọi lượt inline trả CÙNG một mảng rỗng — kết quả là khoá cache ở ChatPage", () => {
    // Mảng mới mỗi lần gọi thì khoá đổi trên từng mẩu delta, khung gộp lại và vẽ lại toàn bộ KaTeX.
    const a = luot({ mode: "list", sources: [_s("d1")] });
    const b = luot({ mode: "list", budget: "chung", sources: [_s("d2")] });
    expect(panelSources(a)).toEqual([]);
    expect(panelSources(a)).toBe(panelSources(b));
  });

  it("🚨 số vị trí của lượt 'list' không đè lên số bền (hội thoại 4ffb303a)", () => {
    // Lượt 0 AI trả lời: đề d1 [^1], d4 [^4], file f1 [^5]. Lượt 1 là câu thuần metadata, backend đánh số
    // theo vị trí: dx = 1, d4 = 5. Gộp cả hai thì d4 mang số 5, và bấm [^5] cuộn tới đề kho thay vì file.
    const luots = [
      luot({
        mode: "generate",
        sources: [_s("d1", { cite_index: 1 }), _s("d4", { cite_index: 4 })],
        attachments: [_f("f1", { cite_index: 5 })],
      }),
      luot({ mode: "list", sources: [_s("dx", { cite_index: 1 }), _s("d4", { cite_index: 5 })] }),
    ];
    const mucs = gopNguon(luots.map(panelSources), luots.map((l) => l.attachments));
    expect(timMuc(mucs, 5)).toMatchObject({ kind: "file", id: "f1" });
    expect(timMuc(mucs, 4)?.id).toBe("d4");
    expect(mucs.map((m) => m.id)).not.toContain("dx");
  });
});
