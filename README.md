![](banner.png)

# Somethink — Kho chia sẻ đề thi HUS

> **Dự án đã dừng.** Somethink được thay bằng **Edoca**: <https://edoca.vn>. Code ở đây được giữ lại để tham khảo,
> không còn được phát triển tiếp.

Web chia sẻ tài liệu học tập cho sinh viên HUS (ĐHQGHN): AI gắn nhãn tài liệu, OCR toàn văn và Trợ giảng AI.
README này chỉ hướng dẫn **triển khai production lần đầu**.

## Kiến trúc production

```
Internet ─HTTPS─▶ Cloudflare ─tunnel─▶ cloudflared ─▶ caddy:80 ─┬─ /api /auth /files /health /docs ─▶ backend ─▶ db
                                                                └─ mọi path khác ───────────────────▶ frontend
```

Toàn bộ stack nằm trong `docker-compose.prod.yml` (db là PostgreSQL 16 + pgvector). Server **không cần IP
công khai và không mở cổng vào**: Cloudflare lo HTTPS, `cloudflared` chỉ kết nối từ trong ra.

## Yêu cầu

- Server Linux có **Docker Engine + Docker Compose plugin** và `git`.
- Một **domain đã thêm vào Cloudflare** (nameserver trỏ về Cloudflare).

## 1. Chuẩn bị bên ngoài

1. **Cloudflare Tunnel**: Zero Trust → Networks → Tunnels → *Create a tunnel* (Cloudflared).
   - Copy token trong lệnh `cloudflared ... run <TOKEN>`, dùng cho `TUNNEL_TOKEN`.
   - Tab *Public Hostnames*: hostname = domain của bạn, Service = `http://caddy:80`.
2. **Google OAuth** (nếu bật đăng nhập Google): trong Google Cloud Console, thêm vào OAuth client
   - Authorized redirect URI: `https://your-domain.com/auth/google/callback`
   - Authorized JavaScript origin: `https://your-domain.com`

## 2. Lấy code và tạo file env

```bash
git clone https://github.com/Edoca-vn/somethink-archive.git
cd somethink-archive
cp .env.production.example .env.production
openssl rand -hex 32    # chạy 2 lần: một chuỗi cho JWT_SECRET, một chuỗi cho POSTGRES_PASSWORD
```

Mở `.env.production` rồi điền các biến dưới đây.

**Bắt buộc**

| Biến | Giá trị |
|---|---|
| `TUNNEL_TOKEN` | Token tunnel lấy ở bước 1 |
| `POSTGRES_PASSWORD` | Chuỗi ngẫu nhiên. Chỉ có tác dụng lúc DB được tạo lần đầu, sửa về sau không đổi được mật khẩu DB |
| `JWT_SECRET` | Chuỗi ngẫu nhiên. Để trống hoặc giữ giá trị mặc định thì backend từ chối khởi động |
| `FRONTEND_URL`, `BACKEND_URL`, `CORS_ORIGINS`, `VITE_API_URL` | Cả bốn đều là `https://your-domain.com`, không có `/` ở cuối |
| `ADMIN_EMAILS` | Các email được vào `/admin`, cách nhau bằng dấu phẩy. **File mẫu chưa có dòng này, phải tự thêm.** Để trống thì không có admin nào |

**Tùy chọn**: thiếu biến nào thì chỉ tắt tính năng tương ứng, phần còn lại vẫn chạy.

| Biến | Dùng cho | Nếu để trống |
|---|---|---|
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Đăng nhập Google | Đăng nhập Google trả lỗi 503 |
| `GEMINI_API_KEY` | AI gắn nhãn tài liệu, embedding, Trợ giảng AI | Người dùng tự điền nhãn; Trợ giảng AI không trả lời được |
| `MINERU_API_TOKEN` | OCR toàn văn ([mineru.net](https://mineru.net/apiManage), miễn phí) | Tài liệu rơi trạng thái `failed`; cấu hình xong thì admin bấm "Chạy OCR ngay" |
| `SMTP_*` | Email xác nhận đăng ký (vd Resend) | Không gửi mail, link xác nhận chỉ in ra log backend. File mẫu đang để giá trị giả: điền giá trị thật hoặc xoá trống `SMTP_HOST` |
| `VITE_GA_MEASUREMENT_ID` | Google Analytics 4 | Không nạp Analytics. File mẫu có sẵn một ID, hãy đổi thành ID của bạn |
| `GOOGLE_DRIVE_API_KEY`, `GOOGLE_SERVICE_ACCOUNT_FILE` | Tự điền thông tin cho link Google Drive. Đặt key JSON vào `src/backend/secrets/`, biến trỏ tới `/app/secrets/<tên-file>.json`. File mẫu chưa có hai dòng này | Người dùng tự điền thông tin link |

Các biến `CHAT_BUDGET_*` (trần token), `CONTRIB_*` (rubric thưởng) và `GEMINI_PRICE_*` (bảng giá) giữ nguyên mặc
định là chạy được. Biến `DOMAIN` trong file mẫu hiện không được đọc ở đâu.

## 3. Cấp quyền thư mục dữ liệu

```bash
mkdir -p src/backend/data/uploads src/backend/data/mineru_zips src/backend/ocr/data/dumps
sudo chown -R 10001:10001 src/backend/data src/backend/ocr/data
```

Backend chạy bằng user non-root UID `10001`. Bỏ bước này thì Docker tự tạo các thư mục mount với chủ sở hữu root,
và upload sẽ lỗi `PermissionError: [Errno 13]`.

## 4. Khởi động

```bash
docker compose --env-file .env.production -f docker-compose.prod.yml up -d --build
```

Lần build đầu mất vài phút vì phải biên dịch pgvector và build frontend. Mỗi lần khởi động, backend tự chạy
migrations (tạo schema và dữ liệu khoa/môn), import tài liệu có sẵn trong `src/backend/data/uploads`, rồi mới
mở API.

> Caddy publish cổng `80` ra host để test bằng `curl`, tunnel không cần cổng này. Nếu cổng 80 của server đã có
> dịch vụ khác chiếm, hãy xoá khối `ports` của service `caddy` trong `docker-compose.prod.yml`.

## 5. Kiểm tra

```bash
docker compose --env-file .env.production -f docker-compose.prod.yml ps
docker compose --env-file .env.production -f docker-compose.prod.yml logs -f backend    # chờ dòng "Application startup complete"
docker compose --env-file .env.production -f docker-compose.prod.yml logs cloudflared   # phải có "Registered tunnel connection"
curl http://localhost/health                                                              # {"status":"ok"}
```

Sau đó mở `https://your-domain.com`, đăng nhập bằng tài khoản có email nằm trong `ADMIN_EMAILS` và vào `/admin`.

## Cập nhật phiên bản mới

```bash
# 1. Sao lưu DB trước, vì migration mới tự chạy khi backend khởi động lại
docker compose --env-file .env.production -f docker-compose.prod.yml exec -T db pg_dump -U postgres somethink > prod_backup_$(date +%Y%m%d).sql

# 2. Kéo code mới và build lại
git pull
docker compose --env-file .env.production -f docker-compose.prod.yml up -d --build
```

Lưu ý khi vận hành:

- **Đổi env của backend**: sửa `.env.production` rồi chạy `up -d backend`. Lệnh `restart` **không** nạp lại env.
  Biến mới chỉ tới được container khi có dòng tương ứng trong khối `environment` của `docker-compose.prod.yml`.
- **Đổi `VITE_API_URL` hoặc `VITE_GA_MEASUREMENT_ID`**: hai biến này được nung vào bundle lúc build, phải chạy
  `up -d --build frontend`.
- **Không bao giờ chạy `down -v`**: lệnh này xoá volume `pgdata`, tức mất toàn bộ DB.
- Luôn chạy lệnh compose từ cùng một thư mục repo. Compose lấy tên thư mục làm tên project, nên đổi thư mục là
  nó dựng một stack mới với DB trống.

## Tài liệu khác

- [docs/RAG.md](docs/RAG.md): pipeline OCR → chunk → embedding; §7.1 hướng dẫn chuyển corpus từ dev lên prod.
