// Chip bộ lọc: cho người dùng THẤY hệ thống đang lọc theo cái gì, và bỏ bớt được.
//
// Vì sao cần: `filters` được backend trả về từ GĐ1b và client vẫn lưu vào state, nhưng CHƯA BAO GIỜ
// được render — người dùng không có một cửa sổ nào nhìn vào quyết định lọc. Hội thoại 6f01053c
// (10/08/2026) cho thấy cái giá: model tự thêm `academic_year=2023-2024` và `semester=I` vào một câu
// hỏi không hề nhắc tới năm nào, truy hồi trả đúng 1 trong 7 đề, và người dùng chỉ nhìn thấy một
// câu trả lời trông rất tự tin. Hai lượt sai đốt 34% hạn mức input cả ngày.
//
// Cổng xuất xứ (`app/query_rewrite._cong_xuat_xu`) chặn phần lớn ca đó ở gốc. Chip là lớp thứ hai:
// khi cổng vẫn để lọt một tiêu chí kế thừa không còn hợp, người dùng bấm ✕ là xong — không phải đoán
// xem phải diễn đạt lại câu hỏi thế nào.
import type { ChatFilters, ChatPhamVi } from "../lib/api";

// Thứ tự hiển thị = thứ tự đọc tự nhiên (môn → loại đề → năm → kỳ → mã đề), KHÔNG phải thứ tự trong
// `RELAX_ORDER` của backend (cái đó đi từ tiêu chí yếu nhất, dùng để BỎ chứ không để đọc).
const THU_TU: { khoa: keyof ChatFilters; nhan: (f: ChatFilters) => string | null }[] = [
  { khoa: "course", nhan: (f) => f.course?.name ?? null },
  { khoa: "exam_type", nhan: (f) => f.exam_type },
  { khoa: "academic_year", nhan: (f) => (f.academic_year ? `năm ${f.academic_year}` : null) },
  { khoa: "semester", nhan: (f) => f.semester },
  { khoa: "exam_code", nhan: (f) => (f.exam_code ? `đề ${f.exam_code}` : null) },
];

/** Nhãn tiếng Việt cho tên trường thô — dùng ở dòng "hỏi lại" và ở tiêu chí đã bị tự bỏ. */
export const TEN_TIEU_CHI: Record<string, string> = {
  exam_type: "loại đề",
  academic_year: "năm học",
  semester: "học kỳ",
  exam_code: "mã đề",
};

export function ChipBoLoc({
  filters,
  relaxed,
  phamVi,
  onBo,
}: {
  filters: ChatFilters | null;
  relaxed: string[];
  phamVi: ChatPhamVi | null;
  // undefined = chỉ hiện, không bấm được (lượt đọc lại, hoặc lượt đang chạy dở).
  onBo?: (khoa: string) => void;
}) {
  if (!filters) return null;

  const dangLoc = THU_TU.map(({ khoa, nhan }) => ({ khoa, nhan: nhan(filters) }))
    .filter((c): c is { khoa: keyof ChatFilters; nhan: string } => c.nhan !== null);
  // Tiêu chí thang nới lỏng đã tự bỏ. Chúng KHÔNG có trong `filters` (backend trả về bộ lọc đã
  // giải, không phải bộ lọc đã chạy), nên phải dựng riêng từ `relaxed` — nếu bỏ qua thì người dùng
  // tưởng câu hỏi của mình được lọc chặt hơn thực tế.
  const daTuBo = relaxed.filter((k) => TEN_TIEU_CHI[k]);

  if (!dangLoc.length && !daTuBo.length) return null;

  return (
    <div className="mt-2">
      {/* Dòng đếm: kênh THỨ HAI, độc lập với câu trả lời của model. Chỉ hiện khi bộ lọc THẬT SỰ cắt
          bớt — "giữ 7/7" là nhiễu. Đây là thứ khiến câu "kho chỉ có 1 đề" trở nên không thể tin nổi.
          ⚠ Kiểm `!= null` tường minh: từ 13/08/2026 `pham_vi` LUÔN là object, và ca "không lọc theo
          môn" mang `tong_mon: null`. `null < null` cho ra false một cách tình cờ — đừng dựa vào đó. */}
      {phamVi?.tong_mon != null && phamVi.sau_loc != null && phamVi.sau_loc < phamVi.tong_mon && (
        <p className="text-[11px] text-gray-500 mb-1">
          {phamVi.ten_mon ?? "Môn này"} có <b>{phamVi.tong_mon}</b> tài liệu trong kho — bộ lọc đang
          giữ lại <b>{phamVi.sau_loc}</b>.
        </p>
      )}

      <div className="flex flex-wrap items-center gap-1.5">
        <span className="text-[11px] text-gray-400">Đang lọc:</span>

        {dangLoc.map(({ khoa, nhan }) => {
          // `course` CỐ Ý không bỏ được — `RELAX_ORDER` ở backend cũng loại nó ra, cùng một lý do:
          // bỏ môn ra khỏi bộ lọc là trả về một đống vô nghĩa. Backend vẫn chặn lần nữa dù ở đây có
          // lỡ hiện nút; đừng dựa vào riêng giao diện để giữ luật đó.
          const boDuoc = onBo && khoa !== "course";
          return (
            <span
              key={khoa}
              className="inline-flex items-center gap-1 pl-2 pr-1 py-0.5 rounded-full text-[11px] bg-gray-100 text-gray-600"
            >
              {nhan}
              {boDuoc && (
                <button
                  onClick={() => onBo(khoa)}
                  className="w-4 h-4 flex items-center justify-center rounded-full text-gray-400 hover:text-red-600 hover:bg-white transition-colors"
                  title={`Hỏi lại, bỏ lọc theo ${TEN_TIEU_CHI[khoa] ?? khoa}`}
                  aria-label={`Bỏ lọc theo ${TEN_TIEU_CHI[khoa] ?? khoa}`}
                >
                  ✕
                </button>
              )}
              {/* Chỗ giữ nhịp cho chip không bấm được, để hàng chip không nhảy khi lượt xong. */}
              {!boDuoc && <span className="w-1" />}
            </span>
          );
        })}

        {daTuBo.map((k) => (
          <span
            key={k}
            className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] bg-gray-50 text-gray-400 line-through"
            title="Lọc theo tiêu chí này thì không còn kết quả nào, nên hệ thống đã tự bỏ"
          >
            {TEN_TIEU_CHI[k]}
          </span>
        ))}
      </div>
    </div>
  );
}
