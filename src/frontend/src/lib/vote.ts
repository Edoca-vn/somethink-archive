// Tính trước kết quả vote lạc quan bằng ĐÚNG logic toggle/switch mà backend dùng (bấm lại đúng chiều
// đang chọn → gỡ phiếu; bấm chiều còn lại → đổi phiếu) — để không lệch với số thật server trả về khi
// request thành công. Dùng chung cho CourseModal (trang môn) và Feed (Bảng tin).
export function optimisticVote(
  prev: { upvotes: number; downvotes: number; my_vote: "up" | "down" | null },
  vote: "up" | "down",
): { upvotes: number; downvotes: number; my_vote: "up" | "down" | null } {
  let { upvotes, downvotes, my_vote } = prev;
  if (my_vote === vote) {
    if (vote === "up") upvotes--; else downvotes--;
    my_vote = null;
  } else {
    if (my_vote === "up") upvotes--;
    if (my_vote === "down") downvotes--;
    if (vote === "up") upvotes++; else downvotes++;
    my_vote = vote;
  }
  return { upvotes, downvotes, my_vote };
}
