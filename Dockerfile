# 1. FROM: base image resmi yang minimal (Debian slim)
FROM python:3.13-slim

# Python tidak menulis .pyc dan log langsung tampil di "docker logs"
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATABASE_PATH=/app/data/isewa.db

# 2. WORKDIR: folder kerja di dalam image
WORKDIR /app

# 3. COPY + RUN: pasang dependency lebih dulu agar layer cache terpakai
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Buat user biasa tanpa hak root (least privilege)
RUN groupadd --system --gid 10001 appgroup \
    && useradd --system --uid 10001 --gid appgroup --no-create-home --shell /usr/sbin/nologin appuser

# 4. COPY: hanya file yang diperlukan. Kode tetap milik root (read-only bagi appuser)
COPY app.py db.py security.py ./
COPY templates/ templates/
COPY static/ static/

# Hanya folder database yang boleh ditulis appuser
RUN mkdir /app/data && chown appuser:appgroup /app/data

# Jalankan sebagai non-root
USER 10001:10001

# 5. EXPOSE: dokumentasi port aplikasi
EXPOSE 5000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/health')"

# 6. CMD: server produksi Gunicorn (bukan server debug Flask)
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "--preload", "--no-control-socket", "--worker-tmp-dir", "/tmp", "--access-logfile", "-", "app:create_app()"]