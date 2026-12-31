#!/usr/bin/env bash
set -Eeuo pipefail

# Codespaces-only local database. Never use a production DATABASE_URL here.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

export DEBUG=True
export TIME_ZONE=Africa/Kampala
export ALLOWED_HOSTS="localhost,127.0.0.1,.app.github.dev"
export CSRF_TRUSTED_ORIGINS="https://*.app.github.dev"
export DATABASE_URL="sqlite:///$ROOT_DIR/.local-dev.sqlite3"

echo "Using isolated Codespaces database: $ROOT_DIR/.local-dev.sqlite3"
echo "Checking the local ETG development configuration..."
python manage.py check

echo "Checking migration plan for the isolated local database..."
python manage.py migrate --plan

echo "Applying migrations only to .local-dev.sqlite3..."
python manage.py migrate --noinput

# A server started manually before DATABASE_URL was set may still be using
# db.sqlite3. Stop that Codespaces-local process and relaunch with this
# script's environment so the web process and migration process share a DB.
if pgrep -f "[p]ython manage.py runserver 0.0.0.0:8000" >/dev/null 2>&1; then
  echo "Restarting the existing Codespaces Django server with the correct database..."
  pkill -f "[p]ython manage.py runserver 0.0.0.0:8000" || true
  sleep 2
fi

echo "Starting Django on port 8000..."
nohup python manage.py runserver 0.0.0.0:8000 > /tmp/etg-django.log 2>&1 < /dev/null &
SERVER_PID=$!
echo "$SERVER_PID" > /tmp/etg-django.pid

for attempt in $(seq 1 45); do
  if python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/', timeout=3)" >/dev/null 2>&1; then
    echo "Django is responding on port 8000 using .local-dev.sqlite3."
    echo "Codespaces should open the forwarded browser URL."
    exit 0
  fi
  if ! kill -0 "$SERVER_PID" 2>/dev/null; then
    echo "Django stopped during startup. Recent log output:"
    tail -n 100 /tmp/etg-django.log || true
    exit 1
  fi
  sleep 2
done

echo "Django did not become ready. Recent log output:"
tail -n 100 /tmp/etg-django.log || true
exit 1
