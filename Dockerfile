FROM python:3.14.8-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DOCUMIND_ENV=production \
    DOCUMIND_DEBUG=false \
    DOCUMIND_ALLOW_REGISTRATION=false \
    DOCUMIND_COOKIE_SECURE=true \
    DOCUMIND_DATABASE_PATH=/data/documind.db \
    DOCUMIND_UPLOAD_DIR=/uploads

WORKDIR /app
COPY backend/requirements.txt /app/backend/requirements.txt
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr passwd \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip install --no-cache-dir -r /app/backend/requirements.txt \
    && groupadd --system --gid 10001 documind \
    && useradd --system --uid 10001 --gid documind --home-dir /nonexistent --shell /usr/sbin/nologin documind \
    && mkdir -p /data /uploads /app/backend/data \
    && chown -R 10001:10001 /data /uploads /app/backend/data

COPY --chown=10001:10001 . /app
USER 10001:10001

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)" || exit 1
CMD ["python", "-m", "uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
