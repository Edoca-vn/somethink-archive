// Nhớ thanh bên hội thoại (desktop) đang mở hay đóng — chốt 28/09/2026: lần đầu vào thì ĐÓNG, sau đó
// giữ đúng lựa chọn cuối cùng của người dùng trên máy đó.
//
// Chỉ lưu khi người dùng TỰ bấm ☰. Những lần trang tự đóng thanh bên (nhường chỗ cho khung tài liệu
// trên màn hẹp) không phải lựa chọn của ai cả, lưu vào là lần sau vào trang thấy thanh bên đóng mà
// không hiểu vì sao.

import { browserStorage, type PreferenceStorage } from "../lib/preferenceStorage";

export { browserStorage, type PreferenceStorage };

export const SIDEBAR_OPEN_KEY = "chat:sidebar-open";

export function loadSidebarOpen(storage: PreferenceStorage | null = browserStorage()): boolean {
  try {
    return storage?.getItem(SIDEBAR_OPEN_KEY) === "1";
  } catch {
    return false;
  }
}

export function saveSidebarOpen(open: boolean, storage: PreferenceStorage | null = browserStorage()): void {
  try {
    storage?.setItem(SIDEBAR_OPEN_KEY, open ? "1" : "0");
  } catch {
    /* xem browserStorage() */
  }
}
