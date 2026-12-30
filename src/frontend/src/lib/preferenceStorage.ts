// Chỗ lưu các lựa chọn giao diện theo máy (thanh bên mở/đóng, độ rộng các khung kéo được).
export type PreferenceStorage = Pick<Storage, "getItem" | "setItem">;

// Cửa sổ ẩn danh hay trình duyệt chặn storage thì chỉ ĐỌC thuộc tính `localStorage` thôi cũng có thể
// ném lỗi (cùng lý do với `profile/appeal.ts`). Không nhớ được thì thôi, trang vẫn phải chạy.
export function browserStorage(): PreferenceStorage | null {
  try {
    return globalThis.localStorage ?? null;
  } catch {
    return null;
  }
}
