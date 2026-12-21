# Wild Hound Club: Django API, Celery worker and Celery beat (one image, chosen by the command).
# Multi-architecture: python:3.13-slim and every dependency has wheels for linux/arm64 (Apple Silicon) and linux/amd64.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DJANGO_SETTINGS_MODULE=config.settings.dev \
    STORAGE_LOCAL_DIR=/data/storage \
    EMAIL_FILE_DIR=/data/emails

WORKDIR /app

RUN groupadd --system app && useradd --system --gid app --home-dir /app --shell /usr/sbin/nologin app

COPY requirements-django.txt .
RUN pip install -r requirements-django.txt

COPY . .
RUN chmod +x docker/entrypoint.sh \
    && mkdir -p /data/storage /data/emails /app/staticfiles \
    && chown -R app:app /data /app/staticfiles

USER app
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=40s --retries=5 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/', timeout=4).status == 200 else 1)"

ENTRYPOINT ["/app/docker/entrypoint.sh"]
CMD ["web"]
