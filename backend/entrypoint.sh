#!/usr/bin/env bash
# One entrypoint, four roles. `docker compose up` must need no follow-up commands,
# so the api role migrates and seeds first — both operations are idempotent.
set -euo pipefail

wait_for_db() {
  python - <<'PY'
import os, sys, time
import psycopg
url = os.environ.get("DATABASE_URL", "")
for attempt in range(60):
    try:
        with psycopg.connect(url, connect_timeout=3):
            print("database ready", flush=True)
            sys.exit(0)
    except Exception as exc:  # noqa: BLE001 - any connection failure is a retry
        print(f"waiting for database ({attempt + 1}/60): {exc.__class__.__name__}", flush=True)
        time.sleep(2)
print("database never became ready", file=sys.stderr)
sys.exit(1)
PY
}

truthy() { [[ "${1,,}" =~ ^(1|true|yes|on)$ ]]; }

# WhiteNoise warns on every request if STATIC_ROOT is missing.
mkdir -p /app/staticfiles

case "${1:-api}" in
  api)
    wait_for_db
    if truthy "${AUTO_MIGRATE:-True}"; then
      echo "--> migrate"
      python manage.py migrate --noinput
    fi
    if truthy "${AUTO_SEED:-True}"; then
      echo "--> seed_demo (idempotent)"
      python manage.py seed_demo
    fi
    echo "--> runserver on 0.0.0.0:8000"
    exec python manage.py runserver 0.0.0.0:8000
    ;;
  gunicorn)
    wait_for_db
    python manage.py migrate --noinput
    python manage.py collectstatic --noinput
    exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers "${WEB_CONCURRENCY:-3}"
    ;;
  worker)
    wait_for_db
    exec celery -A config worker -l info -Q default,notifications,reports
    ;;
  beat)
    wait_for_db
    exec celery -A config beat -l info
    ;;
  test)
    wait_for_db
    exec pytest "${@:2}"
    ;;
  *)
    exec "$@"
    ;;
esac
