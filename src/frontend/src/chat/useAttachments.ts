// File đính kèm của hội thoại đang mở (Plan B): danh sách, hàng đợi gửi, poll tới khi xử lý xong, gỡ, mở PDF gốc.
//
// File gắn với cả HỘI THOẠI chứ không với một tin nhắn: gửi lên là nằm đó cho mọi lượt sau, tới khi gỡ. Nên hook
// này theo `convId`, không theo lượt.
//
// 🚨 Hai đường cùng tạo được hội thoại: gửi file khi chưa có hội thoại (backend tạo, tên = tên file) và hỏi câu đầu.
// Chạy song song là ra hai hội thoại cho một mạch. Hook chặn một chiều bằng `blocksSend` (đang gửi file mà chưa có
// id thì chưa cho hỏi); chiều kia ChatPage chặn bằng cách khoá nút đính kèm khi lượt hỏi đang chạy.
import { useEffect, useRef, useState, type MutableRefObject } from "react";
import {
  ApiError,
  deleteChatAttachment,
  fetchChatAttachmentFile,
  listChatAttachments,
  uploadChatAttachment,
  type ChatAttachment,
} from "../lib/api";
import { isProcessing } from "./attachments";

/** Nhịp hỏi lại trạng thái khi còn file đang xử lý. B3 đo: file có chữ xong trong vài giây, file scan ~10 giây/trang. */
export const ATTACH_POLL_MS = 1500;
/** Mỗi lần gửi file hay mở hội thoại thì poll thêm tối đa chừng này giây. Quá hạn mà vẫn chưa xong thì thôi hỏi và
 *  nói ra: backend tự quét file kẹt mỗi 5 phút, tải lại trang sau đó là thấy trạng thái thật. */
export const ATTACH_POLL_MAX_S = 180;

export type UploadingFile = { key: number; name: string };
export type AttachMessage = { key: number; text: string; tone: "error" | "info" };

const LOGIN_URL = `/login?next=${encodeURIComponent("/chat")}`;

export function useAttachments({
  convRef,
  convId,
  onConversationCreated,
}: {
  convRef: MutableRefObject<string | null>;
  convId: string | null;
  // Backend vừa tạo hội thoại cho file đầu tiên. ChatPage đặt id và sửa URL, như lúc câu hỏi đầu tạo hội thoại.
  onConversationCreated: (id: string) => void;
}) {
  const [files, setFiles] = useState<ChatAttachment[]>([]);
  const [uploading, setUploading] = useState<UploadingFile[]>([]);
  const [messages, setMessages] = useState<AttachMessage[]>([]);
  // File gỡ trong phiên này. Thẻ nguồn của các lượt đã chạy vẫn mang `deleted: false` tới khi tải lại hội thoại,
  // khung tài liệu đọc tập này để làm mờ chúng ngay.
  const [removed, setRemoved] = useState<ReadonlySet<string>>(() => new Set());
  const [slow, setSlow] = useState(false);
  const [pollTick, setPollTick] = useState(0);

  const queue = useRef<{ key: number; file: File }[]>([]);
  const running = useRef(false);
  const seq = useRef(0);
  const deadline = useRef(0);
  // Hội thoại mà `files` đang thuộc về. `undefined` = chưa nạp lần nào.
  const loadedFor = useRef<string | null | undefined>(undefined);
  // Tăng mỗi lần `files` đổi tại chỗ (vừa gửi xong, vừa gỡ). Kết quả danh sách đã gửi đi TRƯỚC lần đổi đó là bản
  // cũ: áp vào là file vừa gửi biến mất, và nếu không còn file nào đang xử lý thì poll dừng luôn, nó không hiện lại.
  const version = useRef(0);
  const createdCb = useRef(onConversationCreated);
  createdCb.current = onConversationCreated;

  const say = (text: string, tone: AttachMessage["tone"] = "error") =>
    setMessages((ms) => [...ms, { key: ++seq.current, text, tone }]);

  const extendPolling = () => {
    deadline.current = Date.now() + ATTACH_POLL_MAX_S * 1000;
    setSlow(false);
  };

  // Đổi hội thoại ⇒ danh sách của hội thoại mới. Không dùng cờ huỷ trong cleanup: StrictMode chạy effect hai lần,
  // lần hai trả về sớm vì `loadedFor` đã khớp, cờ huỷ của lần một sẽ vứt mất kết quả duy nhất. Kết quả về muộn thì
  // đã có phép so `convRef` chặn.
  useEffect(() => {
    if (loadedFor.current === convId) return;
    loadedFor.current = convId;
    setFiles([]);
    setMessages([]);
    setRemoved(new Set());
    setSlow(false);
    if (!convId) return;
    const v = version.current;
    listChatAttachments(convId)
      .then((ds) => {
        if (convRef.current !== convId || version.current !== v) return;
        setFiles(ds);
        extendPolling();
      })
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) window.location.replace(LOGIN_URL);
        // 404 (hội thoại không còn): ChatPage đã báo ở chỗ mở hội thoại, ở đây im lặng.
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [convId]);

  // Poll bằng chuỗi setTimeout chứ không setInterval: mỗi lần `files` đổi thì hẹn lần sau, không bao giờ có hai lần
  // hỏi chồng nhau khi mạng chậm.
  useEffect(() => {
    if (!convId || !files.some(isProcessing)) return;
    if (Date.now() > deadline.current) {
      setSlow(true);
      return;
    }
    const t = window.setTimeout(() => {
      const v = version.current;
      listChatAttachments(convId)
        .then((ds) => {
          if (convRef.current !== convId || version.current !== v) return;
          setFiles(ds);
        })
        .catch((err) => {
          if (err instanceof ApiError && err.status === 401) {
            window.location.replace(LOGIN_URL);
            return;
          }
          // Lỗi mạng thoáng qua: hẹn lại lần sau, vẫn trong hạn.
          setPollTick((n) => n + 1);
        });
    }, ATTACH_POLL_MS);
    return () => window.clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [convId, files, pollTick]);

  async function pump() {
    if (running.current) return;
    running.current = true;
    try {
      while (queue.current.length) {
        const { key, file } = queue.current.shift()!;
        // Đọc id lúc BẮT ĐẦU gửi từng file: file đầu tạo hội thoại thì các file sau vào đúng hội thoại đó.
        const conv = convRef.current;
        try {
          const r = await uploadChatAttachment(file, conv);
          if (conv == null) {
            // Trong lúc gửi, người dùng đã sang hội thoại khác: file nằm lại ở hội thoại backend vừa tạo.
            if (convRef.current != null) continue;
            loadedFor.current = r.conversation_id;
            createdCb.current(r.conversation_id);
          } else if (convRef.current !== conv) {
            continue;
          }
          version.current++;
          extendPolling();
          setFiles((fs) =>
            fs.some((a) => a.id === r.attachment.id)
              ? fs.map((a) => (a.id === r.attachment.id ? r.attachment : a))
              : [...fs, r.attachment],
          );
          if (r.duplicate) say(`“${r.attachment.file_name}” đã có trong hội thoại.`, "info");
        } catch (err) {
          if (err instanceof ApiError && err.status === 401) {
            window.location.replace(LOGIN_URL);
            return;
          }
          if (convRef.current === conv) {
            say(`“${file.name}”: ${err instanceof Error ? err.message : "Không gửi được file."}`);
          }
        } finally {
          setUploading((u) => u.filter((x) => x.key !== key));
        }
      }
    } finally {
      running.current = false;
    }
  }

  /** Đưa file vào hàng đợi, gửi lần lượt từng file. */
  function add(list: FileList | File[]) {
    const items = Array.from(list).map((file) => ({ key: ++seq.current, file }));
    if (!items.length) return;
    queue.current.push(...items);
    setUploading((u) => [...u, ...items.map((i) => ({ key: i.key, name: i.file.name }))]);
    void pump();
  }

  /** Rời hội thoại: bỏ các file chưa bắt đầu gửi. File đang gửi dở vẫn tới server, kết quả bị bỏ qua ở `pump`. */
  function cancelQueue() {
    queue.current = [];
    setUploading([]);
  }

  async function remove(id: string) {
    const ten = files.find((a) => a.id === id)?.file_name ?? "file này";
    if (
      !window.confirm(
        `Gỡ “${ten}” khỏi hội thoại? Trợ giảng sẽ không đọc file này ở các câu hỏi sau. Lượt gửi file hôm nay vẫn được tính.`,
      )
    ) {
      return;
    }
    try {
      await deleteChatAttachment(id);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        window.location.replace(LOGIN_URL);
        return;
      }
      // 404 = đã gỡ ở tab khác: kết cục đúng như ý người bấm, cứ bỏ khỏi danh sách.
      if (!(err instanceof ApiError && err.status === 404)) {
        say("Không gỡ được file, thử lại nhé.");
        return;
      }
    }
    version.current++;
    setFiles((fs) => fs.filter((a) => a.id !== id));
    setRemoved((s) => new Set(s).add(id));
  }

  /** PDF gốc ở tab mới. Mở tab NGAY trong cú bấm rồi mới tải: mở sau một lần `await` là trình duyệt chặn popup. */
  async function openFile(id: string) {
    const tab = window.open("", "_blank");
    try {
      const url = URL.createObjectURL(await fetchChatAttachmentFile(id));
      if (tab) tab.location.href = url;
      else say("Trình duyệt đã chặn cửa sổ mới. Cho phép cửa sổ bật lên của trang này rồi thử lại.");
      window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (err) {
      tab?.close();
      if (err instanceof ApiError && err.status === 401) {
        window.location.replace(LOGIN_URL);
        return;
      }
      say(err instanceof Error ? err.message : "Không mở được file.");
    }
  }

  function dismiss(key: number) {
    setMessages((ms) => ms.filter((m) => m.key !== key));
  }

  return {
    files,
    uploading,
    messages,
    removed,
    slow,
    // Đang gửi file mà hội thoại chưa có id: câu hỏi gửi lúc này sẽ tạo hội thoại thứ hai, xem đầu file.
    blocksSend: uploading.length > 0 && convId == null,
    add,
    cancelQueue,
    remove,
    openFile,
    dismiss,
  };
}
