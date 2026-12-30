import { describe, expect, it } from "vitest";
import {
  collectTranscript,
  dictationEndMessage,
  dictationErrorMessage,
  isSilentMic,
  joinDictation,
  levelFromRms,
  rms,
  waveSlots,
  type TranscriptResults,
} from "./dictation";

// Dựng `event.results` giả: mỗi phần tử là [chữ, đã chốt chưa].
function results(...items: [string, boolean][]): TranscriptResults {
  return items.map(([transcript, isFinal]) => Object.assign([{ transcript }], { isFinal }));
}

describe("nối chữ vừa nói vào ô", () => {
  it("ô trống thì lấy đúng chữ vừa nói", () => {
    expect(joinDictation("", "đạo hàm là gì")).toBe("đạo hàm là gì");
  });

  it("ô đã có chữ thì cách một dấu cách", () => {
    expect(joinDictation("Cho hàm số", "y bằng x bình")).toBe("Cho hàm số y bằng x bình");
  });

  it("ô kết thúc bằng dấu cách hoặc xuống dòng thì không thêm dấu cách", () => {
    expect(joinDictation("Cho hàm số ", "y")).toBe("Cho hàm số y");
    expect(joinDictation("Câu 1\n", "tính tích phân")).toBe("Câu 1\ntính tích phân");
  });

  it("chưa nghe được gì thì giữ nguyên ô", () => {
    expect(joinDictation("Cho hàm số", "")).toBe("Cho hàm số");
    expect(joinDictation("", "")).toBe("");
  });
});

describe("ghép chữ nghe được", () => {
  it("chỉ có phần đã chốt", () => {
    expect(collectTranscript(results(["phương sai", true]))).toBe("phương sai");
  });

  it("phần đã chốt đứng trước phần còn tạm", () => {
    expect(collectTranscript(results(["kỳ vọng", true], [" và phương", false]))).toBe("kỳ vọng và phương");
  });

  it("nhiều kết quả thì ghép theo thứ tự, bỏ khoảng trắng hai đầu", () => {
    expect(
      collectTranscript(results([" giải tích", true], [" một", true], [" đề giữa kỳ ", false])),
    ).toBe("giải tích một đề giữa kỳ");
  });

  it("chưa có kết quả nào thì rỗng", () => {
    expect(collectTranscript(results())).toBe("");
  });
});

describe("câu báo lỗi mic", () => {
  it("trình duyệt tự ngắt (aborted) thì có báo — ô nhập tự huỷ không bao giờ tới được onerror", () => {
    expect(dictationErrorMessage("aborted")).toBe("Trình duyệt ngắt micro giữa chừng — thử lại.");
  });

  it("mã đã biết có câu riêng", () => {
    expect(dictationErrorMessage("not-allowed")).toMatch(/chặn micro/);
    expect(dictationErrorMessage("service-not-allowed")).toMatch(/chặn micro/);
    expect(dictationErrorMessage("audio-capture")).toBe("Không tìm thấy micro.");
    expect(dictationErrorMessage("network")).toMatch(/Không kết nối được/);
    expect(dictationErrorMessage("language-not-supported")).toMatch(/tiếng Việt/);
    expect(dictationErrorMessage("no-speech")).toBe("Chưa nghe thấy tiếng nói nào.");
  });

  it("mã lạ thì báo lỗi chung", () => {
    expect(dictationErrorMessage("bad-grammar")).toBe("Nhận giọng nói bị lỗi — thử lại sau.");
  });
});

describe("câu báo lúc nghe xong", () => {
  it("ra chữ, không lỗi thì không báo gì", () => {
    expect(dictationEndMessage({ error: null, gotText: true, micSilent: false })).toBeNull();
  });

  it("kết thúc êm mà không ra chữ (bấm ✓ khi chưa nói) thì báo chưa nghe thấy", () => {
    expect(dictationEndMessage({ error: null, gotText: false, micSilent: false })).toBe("Chưa nghe thấy tiếng nói nào.");
  });

  it("micro câm mà không ra chữ thì báo micro, thắng cả mã lỗi trình duyệt", () => {
    for (const error of [null, "aborted", "no-speech"]) {
      expect(dictationEndMessage({ error, gotText: false, micSilent: true })).toMatch(/^Micro đang chọn không thu được/);
    }
  });

  it("có mã lỗi thì báo theo mã, kể cả khi đã ra một phần chữ", () => {
    expect(dictationEndMessage({ error: "network", gotText: true, micSilent: false })).toMatch(/Không kết nối được/);
    expect(dictationEndMessage({ error: "aborted", gotText: false, micSilent: false })).toMatch(/ngắt micro/);
  });
});

describe("đo âm lượng cho sóng", () => {
  it("RMS của khung rỗng, khung câm và sóng vuông", () => {
    expect(rms([])).toBe(0);
    expect(rms([0, 0, 0])).toBe(0);
    expect(rms([0.5, -0.5, 0.5, -0.5])).toBeCloseTo(0.5);
  });

  it("im lặng và tiếng ồn phòng ra 0, nói to chạm 1", () => {
    expect(levelFromRms(0)).toBe(0);
    expect(levelFromRms(10 ** (-55 / 20))).toBe(0);
    expect(levelFromRms(10 ** (-20 / 20))).toBe(1);
    expect(levelFromRms(1)).toBe(1);
  });

  it("nói thường nằm giữa, càng to mức càng cao", () => {
    const quiet = levelFromRms(10 ** (-45 / 20));
    const normal = levelFromRms(10 ** (-38 / 20));
    const loud = levelFromRms(10 ** (-28 / 20));
    expect(quiet).toBeGreaterThan(0);
    expect(normal).toBeGreaterThan(quiet);
    expect(loud).toBeGreaterThan(normal);
    expect(loud).toBeLessThan(1);
  });

  it("micro câm = toàn số 0 qua đủ số lần đo; micro thật luôn có nhiễu", () => {
    expect(isSilentMic(0, 120)).toBe(true);
    expect(isSilentMic(0, 5)).toBe(false);
    expect(isSilentMic(10 ** (-50 / 20), 120)).toBe(false);
  });
});

describe("xếp mẫu vào các ô của sóng", () => {
  it("đầu lượt nghe: ô bên trái chưa có mẫu, mẫu mới nhất ở mép phải", () => {
    expect(waveSlots([0.2, 0.5], 4)).toEqual([null, null, 0.2, 0.5]);
  });

  it("nhiều mẫu hơn số ô thì chỉ giữ các mẫu mới nhất", () => {
    expect(waveSlots([0.1, 0.2, 0.3, 0.4, 0.5], 3)).toEqual([0.3, 0.4, 0.5]);
  });

  it("không có ô nào thì rỗng", () => {
    expect(waveSlots([0.1], 0)).toEqual([]);
    expect(waveSlots([], 2)).toEqual([null, null]);
  });
});
