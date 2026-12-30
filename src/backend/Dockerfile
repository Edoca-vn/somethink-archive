# ─────────────────────────────────────────────────────────────────────────────────────────────────
# base: mọi thứ image prod cần. Stage `test` thêm đồ test lên trên, `prod` thì không thêm gì.
# ⚠ THỨ TỰ STAGE LÀ CÓ Ý: `docker build` không truyền --target sẽ lấy stage CUỐI CÙNG. Để `prod`
#   ở cuối thì docker-compose.yml / docker-compose.prod.yml (đều không truyền target) vẫn đóng
#   đúng image gầy như trước, không dính pytest. Đừng thêm stage nào xuống dưới `prod`.
# ─────────────────────────────────────────────────────────────────────────────────────────────────
FROM python:3.12-slim AS base

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Chạy bằng user non-root; /app (gồm data/uploads) thuộc về user này để ghi được.
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/data/uploads \
    && chown -R appuser:appuser /app
USER appuser


# ─────────────────────────────────────────────────────────────────────────────────────────────────
# test: image CHỈ dùng cho docker-compose.test.yml. Không bao giờ deploy stage này.
# ─────────────────────────────────────────────────────────────────────────────────────────────────
FROM base AS test

USER root
RUN pip install --no-cache-dir -r requirements-dev.txt
USER appuser

# KHÔNG chạy entrypoint.sh: nó gọi import_documents (rglob toàn uploads/) và backfill_content_hash,
# cả hai đều không được phép đụng vào DB test. conftest.py tự lo migrations.
CMD ["pytest"]


# ─────────────────────────────────────────────────────────────────────────────────────────────────
# prod: stage MẶC ĐỊNH (xem cảnh báo đầu file). Giống hệt base, chỉ thêm lệnh khởi động.
# ─────────────────────────────────────────────────────────────────────────────────────────────────
FROM base AS prod

CMD ["sh", "/app/entrypoint.sh"]
