#!/bin/sh
set -eu
set -- gunicorn config.wsgi --bind 127.0.0.1:8000 \
  --workers "${GUNICORN_WORKERS:-3}" --timeout 120 \
  --access-logfile - --access-logformat '%(m)s %(s)s %(L)s' --error-logfile -
if [ "${GUNICORN_RELOAD:-0}" = "1" ]; then set -- "$@" --reload; fi
exec "$@"
