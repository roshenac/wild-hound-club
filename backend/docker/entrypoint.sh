#!/bin/sh
# Default deployment runs all processes. Separate roles remain available for development.
set -eu

case "${1:-combined}" in
  stripe)
    shift
    exec python /app/stripe_config.py "$@"
    ;;
  combined)
    python docker/wait_services.py
    "$0" migrate
    exec supervisord -n -c /app/docker/supervisord-combined.conf
    ;;
  web)
    # One production container serves both Django and the built React app.
    exec supervisord -n -c /app/docker/supervisord-web.conf
    ;;
  api)
    # Development keeps Vite separate for fast frontend hot reload.
    set -- gunicorn config.wsgi --bind 0.0.0.0:8000 \
      --workers "${GUNICORN_WORKERS:-3}" --timeout 120 \
      --access-logfile - --access-logformat '%(m)s %(s)s %(L)s' --error-logfile -
    if [ "${GUNICORN_RELOAD:-0}" = "1" ]; then set -- "$@" --reload; fi
    exec "$@"
    ;;
  worker)
    exec celery -A config worker --loglevel "${LOG_LEVEL:-INFO}" --concurrency "${CELERY_CONCURRENCY:-2}"
    ;;
  beat)
    exec celery -A config beat --loglevel "${LOG_LEVEL:-INFO}" \
      --schedule /data/celerybeat-schedule --pidfile /tmp/celerybeat.pid
    ;;
  migrate)
    # Safe to run on every start: migrations apply once, the catalogue seed only inserts what is missing.
    python manage.py migrate --noinput
    python manage.py shell -c "from apps.data.private import verify_key; verify_key()"
    python manage.py seed
    python manage.py collectstatic --noinput --verbosity 0
    ;;
  *)
    exec "$@"
    ;;
esac
