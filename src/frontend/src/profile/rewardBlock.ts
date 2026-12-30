// Luật hiển thị của khối thưởng trên thẻ tài liệu (tab Tài liệu của /profile), tách khỏi
// ContributionsTab.tsx để test được mà không cần dựng component.
//
// Nguyên tắc: MỖI SỰ VIỆC IN ĐÚNG MỘT LẦN, Ở ĐÚNG CẤP CỦA NÓ. Trước lượt này (13/09/2026) thẻ của một
// tài liệu bị huỷ duyệt sau khi đã thưởng in "Không có thưởng quota" ngay trên dòng "Đã thu hồi
// 50.000 token", rồi in lý do của admin hai lần: `unapprove_document` ghi cùng một câu vào
// `approval_reject_reason` và `revoked_reason`. Ghi hai chỗ là ĐÚNG — sổ thưởng chỉ ghi thêm, mỗi
// dòng phải tự nói vì sao nó bị thu hồi. Sai là in cả hai.
//
// 🚨 Số tiền KHÔNG BAO GIỜ in trên dòng thu hồi của một lượt: thẻ một lượt thì tiêu đề đã nói, thẻ
// nhiều lượt thì dòng "Lượt i · N token" đã nói.
//
// 🚨 Lý do lượt được coi là trùng bằng SO CHUỖI với lý do của tài liệu, KHÔNG bằng trạng thái. Hôm nay
// chỉ huỷ duyệt mới thu hồi, nên "có lượt bị thu hồi" trùng khít với `da_go_sau_duyet` — nhưng Đợt 14
// phá điều đó: kháng nghị thắng thì tài liệu quay về `da_duyet` mà vẫn mang lượt cũ đã thu hồi, và
// `ly_do_tu_choi` không còn được trả về. Lúc đó lý do trên lượt cũ là dấu vết DUY NHẤT; giấu theo
// trạng thái là xoá nó. Gỡ → khôi phục → gỡ lại cũng cho hai lý do khác nhau, cả hai phải hiện.
import type { DongGopCuaToi, KhoiThuong, LuotThuong } from "../lib/api";

export type RewardHeadline =
  /** Còn token hiệu lực. */
  | { kind: "granted"; tokens: number }
  /** Không còn gì, và đã thực sự lấy lại hơn 0 token. */
  | { kind: "revoked"; tokens: number }
  /** Admin quyết cấp 0 — kể cả khi dòng 0 token đó sau này bị thu hồi theo tài liệu. */
  | { kind: "none" };

/** Dòng tiêu đề của khối thưởng.
 *
 *  🚨 `tong_da_cap = 0` có HAI nghĩa: admin quyết cấp 0, hoặc đã cấp rồi bị thu hồi hết. Rẽ nhánh
 *  theo mỗi `tong_da_cap` là in "Không có thưởng quota" cho người vừa bị lấy lại 50.000 token.
 *  Phân biệt bằng TỔNG `da_thu_hoi`, không bằng cờ của lượt: huỷ duyệt thu hồi cả dòng 0 token. */
export function rewardHeadline(t: KhoiThuong): RewardHeadline {
  if (t.tong_da_cap > 0) return { kind: "granted", tokens: t.tong_da_cap };
  if (t.da_thu_hoi > 0) return { kind: "revoked", tokens: t.da_thu_hoi };
  return { kind: "none" };
}

/** Dấu "· đã thu hồi" trên dòng "Lượt i". Lượt 0 token không có gì bị lấy lại nên không in —
 *  "Đã thu hồi 0 token" là câu vô nghĩa mà thẻ cũ từng in ra. */
export function showsRevokedMarker(round: LuotThuong): boolean {
  return round.da_thu_hoi && round.tokens > 0;
}

/** Lý do thu hồi RIÊNG của một lượt — chỉ khi nó nói điều thẻ chưa nói. */
export function separateRevokeReason(
  round: LuotThuong,
  doc: Pick<DongGopCuaToi, "ly_do_tu_choi">,
): string | null {
  if (!showsRevokedMarker(round) || !round.ly_do_thu_hoi) return null;
  return round.ly_do_thu_hoi === doc.ly_do_tu_choi ? null : round.ly_do_thu_hoi;
}
