#!/bin/sh
set -e

echo "==> Running migrations..."
python /app/scripts/migrate.py

echo "==> Importing documents..."
python -m scripts.import_documents

echo "==> Backfilling content_hash..."
python -m scripts.backfill_content_hash

echo "==> Starting backend..."
# --proxy-headers + --forwarded-allow-ips: chỉ tin X-Forwarded-For từ proxy có IP nằm trong danh sách.
# Mặc định 127.0.0.1 → inert (chưa có proxy); đặt FORWARDED_ALLOW_IPS = dải IP proxy khi deploy sau proxy.
# Keep-alive: bên NHẬN phải giữ connection rảnh lâu hơn bên GỬI. Caddy bỏ connection rảnh tới backend sau 60s
# (Caddyfile, `keepalive 60s`) ⇒ uvicorn giữ 75s. Ngược lại (uvicorn mặc định 5s) thì Caddy có thể gửi request vào
# connection uvicorn vừa đóng ⇒ 502; Go chỉ tự gửi lại GET, POST chat/gắn nhãn thì không.
# Tắt máy êm: nhận SIGTERM (deploy) thì request đang chạy được làm xong trong ≤ 20s, quá thì bị huỷ. Lượt chat chậm
# nhất trên prod là 14,8s (đo 04/10/2026). Docker phải chờ lâu hơn 20s: `stop_grace_period: 30s` ở cả hai compose.
# 🚨 GIỮ 1 TIẾN TRÌNH, không thêm `--workers`. Bốn chỗ trong code giả định một tiến trình:
#   - ratelimit._buckets nằm trong RAM ⇒ N worker là N lần trần;
#   - llm_pool: thời gian nghỉ của key và trần llm_slot ⇒ N lần trần, key đang nghỉ ở worker này vẫn bị gọi ở worker kia;
#   - routes/chat.py::_active_turns ⇒ mỗi worker chỉ đếm lượt của mình;
#   - ocr_scheduler và chunk_embed_scheduler chạy trong lifespan, KHÔNG có khoá DB ⇒ N worker chạy trùng job.
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 \
  --proxy-headers --forwarded-allow-ips="${FORWARDED_ALLOW_IPS:-127.0.0.1}" \
  --timeout-keep-alive 75 --timeout-graceful-shutdown 20
