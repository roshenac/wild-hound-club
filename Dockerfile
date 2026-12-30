# Only static dist files cross stages. Run Node natively even for cross-platform builds.
FROM --platform=$BUILDPLATFORM node:22-alpine AS frontend-build
WORKDIR /frontend
COPY frontend/package.json frontend/yarn.lock ./
RUN yarn install --frozen-lockfile --network-timeout 600000 && yarn cache clean
COPY frontend/ ./
RUN yarn lint && yarn build

FROM python:3.15-slim AS app-base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DJANGO_SETTINGS_MODULE=config.settings.combined \
    STORAGE_LOCAL_DIR=/data/storage

WORKDIR /app

RUN apt-get update \
    && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends nginx supervisor \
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

HEALTHCHECK --interval=20s --timeout=12s --start-period=90s --retries=4 \
    CMD ["python", "/app/docker/health.py"]

ENTRYPOINT ["/app/docker/entrypoint.sh"]
CMD ["combined"]


FROM app-base AS test
USER root
RUN pip install -r requirements-test.txt
USER app

FROM app-base AS production
# The server installs nothing at runtime. Drop pip and its vendored build dependencies.
USER root
RUN python -m pip uninstall -y pip
USER app
