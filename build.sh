#!/usr/bin/env bash
set -o errexit
pip install -r requirements.txt
python -m pip check
python manage.py makemigrations --check --dry-run
if [ "${ETG_RUN_MIGRATIONS:-false}" = "true" ]; then
    python manage.py migrate --noinput
fi
python manage.py collectstatic --no-input
