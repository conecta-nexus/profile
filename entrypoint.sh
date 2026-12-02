#!/usr/bin/env bash
set -e

# Run Django database migrations with bounded retries
echo "[profile-entrypoint] Applying Django database migrations..."
attempt=1
until python manage.py migrate --noinput; do
    if [ "$attempt" -ge 3 ]; then
        echo "[profile-entrypoint] ERROR: Django migrate failed after $attempt attempts." >&2
        exit 1
    fi
    echo "[profile-entrypoint] Migration attempt $attempt failed; retrying in 2s..." >&2
    attempt=$((attempt + 1))
    sleep 2
done
echo "[profile-entrypoint] Database migrations applied successfully."

exec "$@"
