# Image aplikasi Helpdesk. Dibangun SEKALI di CI, lalu image yang sama
# (digest sama) dipakai di staging dan production demo.
FROM python:3.12-slim

# Versi & commit ditanam saat build agar /version bisa ditelusuri ke commit.
ARG APP_VERSION=dev
ARG GIT_SHA=unknown
ENV APP_VERSION=${APP_VERSION} \
    GIT_SHA=${GIT_SHA} \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATABASE_PATH=/data/helpdesk.db

LABEL org.opencontainers.image.source="https://github.com/fathur6007/sdi-helpdesk" \
      org.opencontainers.image.version="${APP_VERSION}" \
      org.opencontainers.image.revision="${GIT_SHA}" \
      org.opencontainers.image.title="sdi-helpdesk"

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY wsgi.py .

# Jalankan sebagai user non-root (keamanan).
RUN useradd --uid 10001 --create-home appuser \
    && mkdir -p /data/backups && chown -R appuser:appuser /data
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"

# 1 worker + 8 thread: metrik disimpan di memori proses, jadi cukup satu proses
# agar dashboard menghitung SEMUA request (bukan per-worker).
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "1", "--threads", "8", "wsgi:app"]
