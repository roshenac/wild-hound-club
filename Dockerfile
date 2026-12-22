FROM node:22-alpine AS frontend-build
WORKDIR /frontend
COPY frontend/package.json frontend/yarn.lock ./
RUN yarn install --frozen-lockfile --network-timeout 600000 && yarn cache clean
COPY frontend/ ./
RUN yarn build

FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DJANGO_SETTINGS_MODULE=config.settings.dev \
    STORAGE_LOCAL_DIR=/data/storage

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends nginx supervisor \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system app \
    && useradd --system --gid app --home-dir /app --shell /usr/sbin/nologin app

COPY backend/requirements.txt ./requirements.txt
RUN pip install -r requirements.txt

COPY backend/ ./
COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=frontend-build /frontend/dist /usr/share/nginx/html

RUN chmod +x docker/entrypoint.sh \
    && mkdir -p /data/storage /app/staticfiles /tmp/nginx-client /tmp/nginx-proxy \
    && chown -R app:app /data /app/staticfiles /tmp/nginx-client /tmp/nginx-proxy

COPY backend/docker/nginx.conf /etc/nginx/nginx.conf
COPY backend/docker/supervisord-web.conf /app/docker/supervisord-web.conf
COPY backend/docker/run-gunicorn.sh /app/docker/run-gunicorn.sh
RUN chmod +x /app/docker/run-gunicorn.sh

USER app
EXPOSE 8080

HEALTHCHECK --interval=15s --timeout=5s --start-period=40s --retries=5 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/', timeout=4).status == 200 else 1)"

ENTRYPOINT ["/app/docker/entrypoint.sh"]
CMD ["web"]
