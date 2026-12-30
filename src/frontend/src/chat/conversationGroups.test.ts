import { describe, expect, it } from "vitest";
import {
  appendOlderPage, groupByRecency, groupConversations, matchesTitle, mergeFirstPage, pinLocally,
  replaceConversation, unpinLocally,
} from "./conversationGroups";
import type { ChatConversation } from "../lib/api";

// Dựng mốc theo giờ MÁY rồi mới đổi ra ISO: nhóm tính theo ngày lịch địa phương, nên test phải ra
// cùng một kết quả dù máy chạy test đặt múi giờ nào.
function at(y: number, m: number, d: number, h = 12): string {
  return new Date(y, m - 1, d, h).toISOString();
}

function conv(id: string, luotCuoi = at(2026, 9, 28), title = `Cuộc ${id}`): ChatConversation {
  return { id, title, created_at: luotCuoi, so_luot: 1, luot_cuoi: luotCuoi, pinned_at: null };
}

const ids = (list: ChatConversation[]) => list.map((c) => c.id);

const NOW = new Date(2026, 8, 28, 9); // 28/09/2026 09:00 giờ máy

describe("groupByRecency", () => {
  it("chia theo ngày lịch: 0 → Hôm nay, 1–7 → 7 ngày qua, 8–30 → 30 ngày qua, trên 30 → Cũ hơn", () => {
    const list = [
      conv("d0", at(2026, 9, 28, 1)),
      conv("d1", at(2026, 9, 27, 23)),
      conv("d7", at(2026, 9, 21)),
      conv("d8", at(2026, 9, 20)),
      conv("d30", at(2026, 8, 29)),
      conv("d31", at(2026, 8, 28)),
    ];
    expect(groupByRecency(list, NOW).map((g) => [g.label, ids(g.items)])).toEqual([
      ["Hôm nay", ["d0"]],
      ["7 ngày qua", ["d1", "d7"]],
      ["30 ngày qua", ["d8", "d30"]],
      ["Cũ hơn", ["d31"]],
    ]);
  });

  it("23h hôm qua xem lúc 9h sáng nay là hôm qua, dù mới cách 10 tiếng", () => {
    const [g] = groupByRecency([conv("x", at(2026, 9, 27, 23))], NOW);
    expect(g.key).toBe("week");
  });

  it("mốc trong tương lai (đồng hồ máy chậm) vẫn vào Hôm nay", () => {
    const [g] = groupByRecency([conv("x", at(2026, 9, 30))], NOW);
    expect(g.key).toBe("today");
  });

  it("bỏ nhóm rỗng, giữ nguyên thứ tự backend trong từng nhóm", () => {
    const list = [conv("b", at(2026, 9, 21)), conv("a", at(2026, 9, 27)), conv("z", at(2025, 1, 1))];
    expect(groupByRecency(list, NOW).map((g) => [g.key, ids(g.items)])).toEqual([
      ["week", ["b", "a"]],
      ["older", ["z"]],
    ]);
  });

  it("ngày không đọc được rơi xuống Cũ hơn, không làm hỏng các nhóm khác", () => {
    const groups = groupByRecency([conv("ok", at(2026, 9, 28)), conv("hong", "không-phải-ngày")], NOW);
    expect(groups.map((g) => [g.key, ids(g.items)])).toEqual([
      ["today", ["ok"]],
      ["older", ["hong"]],
    ]);
  });

  it("danh sách rỗng thì không có nhóm nào", () => {
    expect(groupByRecency([], NOW)).toEqual([]);
  });
});

describe("matchesTitle", () => {
  it("không phân biệt dấu và hoa thường", () => {
    expect(matchesTitle("Đề thi Giải tích 1", "giai tich")).toBe(true);
    expect(matchesTitle("cách tính dao ham rieng", "Đạo hàm")).toBe(true);
    expect(matchesTitle("Đề thi Giải tích 1", "GIẢI TÍCH")).toBe(true);
    expect(matchesTitle("Đề thi Giải tích 1", "de thi")).toBe(true);
  });

  it("gộp i↔y như ô tìm môn học", () => {
    expect(matchesTitle("Tính kì vọng của X", "ky vong")).toBe(true);
  });

  it("từng từ phải có mặt, không cần đúng thứ tự", () => {
    expect(matchesTitle("Giải tích 1 — đề giữa kỳ", "de giai tich")).toBe(true);
    expect(matchesTitle("Giải tích 1 — đề giữa kỳ", "de xac suat")).toBe(false);
  });

  it("ô tìm rỗng hoặc toàn khoảng trắng thì khớp tất cả; khoảng trắng thừa không làm trượt", () => {
    expect(matchesTitle("Bất kỳ", "")).toBe(true);
    expect(matchesTitle("Bất kỳ", "   ")).toBe(true);
    expect(matchesTitle("Đề thi Giải tích 1", "  giai   tich  ")).toBe(true);
  });
});

describe("appendOlderPage", () => {
  it("nối vào cuối, bỏ những cuộc đã có", () => {
    expect(ids(appendOlderPage([conv("a"), conv("b")], [conv("b"), conv("c")]))).toEqual(["a", "b", "c"]);
  });
});

describe("mergeFirstPage", () => {
  it("trang đầu đầy: ghép với phần đã nạp thêm, cuộc vừa hỏi tiếp nhảy lên đầu", () => {
    // Đã có trang đầu a,b,c và đã bấm "Xem thêm" ra d,e. Hỏi tiếp cuộc d ⇒ trang đầu mới là d,a,b.
    const loaded = [conv("a"), conv("b"), conv("c"), conv("d"), conv("e")];
    const page = [conv("d"), conv("a"), conv("b")];
    expect(ids(mergeFirstPage(page, loaded, 3))).toEqual(["d", "a", "b", "c", "e"]);
  });

  it("trang đầu đầy mà chưa từng bấm Xem thêm: cuộc bị đẩy khỏi trang đầu vẫn ở lại cuối", () => {
    const loaded = [conv("a"), conv("b"), conv("c")];
    const page = [conv("moi"), conv("a"), conv("b")];
    expect(ids(mergeFirstPage(page, loaded, 3))).toEqual(["moi", "a", "b", "c"]);
  });

  it("trang đầu chưa đầy là toàn bộ danh sách: cuộc cũ không còn trong đó là đã bị xoá nơi khác", () => {
    const loaded = [conv("a"), conv("da-xoa")];
    const page = [conv("moi"), conv("a")];
    expect(ids(mergeFirstPage(page, loaded, 3))).toEqual(["moi", "a"]);
  });

  it("giữ bản MỚI của cuộc trùng (số lượt, lượt cuối vừa đổi)", () => {
    const cu = { ...conv("a"), so_luot: 2 };
    const moi = { ...conv("a"), so_luot: 3 };
    const merged = mergeFirstPage([moi, conv("b"), conv("c")], [cu, conv("b"), conv("c")], 3);
    expect(merged[0].so_luot).toBe(3);
  });
});

describe("groupConversations", () => {
  it("nhóm Đã ghim đứng đầu theo thứ tự server; cuộc ghim rời nhóm thời gian của nó", () => {
    const loaded = [conv("a", at(2026, 9, 28, 1)), conv("b", at(2026, 9, 27)), conv("c", at(2026, 9, 1))];
    const pinned = [conv("c", at(2026, 9, 1)), conv("a", at(2026, 9, 28, 1))];
    const groups = groupConversations(loaded, pinned, NOW);
    expect(groups.map((g) => [g.key, g.label, ids(g.items)])).toEqual([
      ["pinned", "Đã ghim", ["c", "a"]],
      ["week", "7 ngày qua", ["b"]],
    ]);
  });

  it("cuộc ghim cũ hơn mọi trang đã nạp vẫn hiện trong nhóm ghim", () => {
    const groups = groupConversations([conv("a")], [conv("cu", at(2025, 1, 1))], NOW);
    expect(groups.map((g) => [g.key, ids(g.items)])).toEqual([["pinned", ["cu"]], ["today", ["a"]]]);
  });

  it("không ghim gì thì không có nhóm Đã ghim; chỉ có cuộc ghim thì không có nhóm thời gian rỗng", () => {
    expect(groupConversations([conv("a")], [], NOW).map((g) => g.key)).toEqual(["today"]);
    expect(groupConversations([conv("a")], [conv("a")], NOW).map((g) => g.key)).toEqual(["pinned"]);
  });
});

describe("replaceConversation", () => {
  it("thay theo id, giữ nguyên vị trí; không có thì để nguyên", () => {
    const list = [conv("a"), conv("b"), conv("c")];
    const doiTen = { ...conv("b"), title: "Tên mới" };
    expect(replaceConversation(list, doiTen).map((c) => c.title)).toEqual(["Cuộc a", "Tên mới", "Cuộc c"]);
    expect(replaceConversation(list, conv("x"))).toEqual(list);
  });
});

describe("pinLocally / unpinLocally", () => {
  it("cuộc mới ghim lên đầu: ghim sau đứng trên, như server", () => {
    expect(ids(pinLocally([conv("a"), conv("b")], conv("c")))).toEqual(["c", "a", "b"]);
  });

  it("ghim lại cuộc đang ghim thì giữ chỗ, chỉ thay dữ liệu: server cũng giữ mốc ghim cũ", () => {
    const out = pinLocally([conv("a"), conv("b")], { ...conv("b"), title: "Tên mới" });
    expect(ids(out)).toEqual(["a", "b"]);
    expect(out[1].title).toBe("Tên mới");
  });

  it("bỏ ghim gỡ đúng cuộc đó; bỏ ghim hỏng thì trả về đúng chỗ cũ", () => {
    const truoc = [conv("a"), conv("b"), conv("c")];
    const sau = unpinLocally(truoc, "b");
    expect(ids(sau)).toEqual(["a", "c"]);
    expect(ids(pinLocally(sau, conv("b"), 1))).toEqual(["a", "b", "c"]);
  });
});
